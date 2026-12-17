// More room for the drawing on QuantiSheet on the web (web-space.js,
// Dec 16), tried in a real (headless) browser:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/space_run.js DIR desktop|phone|tablet [shot.png]
//
// A six-sheet PDF opens at Fit Width with the side panel closed, the page
// number floats over the drawing while it scrolls, and (with a mouse)
// Space + drag pans while a Space tap still pages down. Each line is one
// check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist'), MODE = process.argv[3] || 'desktop', SHOT = process.argv[4] || '';
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.ftl': 'text/plain', '.pdf': 'application/pdf', '.wasm': 'application/wasm' };
// six landscape sheets, "SHEET n" on each, written by hand (no library)
function sixPdf() {
  const objs = ['<< /Type /Catalog /Pages 2 0 R >>', null,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'];
  const kids = [];
  for (let i = 0; i < 6; i++) {
    const text = 'BT /F1 30 Tf 40 540 Td (SHEET ' + (i + 1) + ') Tj ET';
    objs.push('<< /Length ' + text.length + ' >>\nstream\n' + text + '\nendstream');
    const content = objs.length;
    objs.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 792 612] ' +
      '/Resources << /Font << /F1 3 0 R >> >> /Contents ' + content + ' 0 R >>');
    kids.push(objs.length + ' 0 R');
  }
  objs[1] = '<< /Type /Pages /Kids [' + kids.join(' ') + '] /Count 6 >>';
  let out = '%PDF-1.4\n';
  const at = [];
  objs.forEach((o, i) => { at.push(out.length); out += (i + 1) + ' 0 obj\n' + o + '\nendobj\n'; });
  const xref = out.length;
  out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' +
    at.map((n) => String(n).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer\n<< /Size ' + (objs.length + 1) + ' /Root 1 0 R >>\nstartxref\n' + xref + '\n%%EOF\n';
  return Buffer.from(out, 'latin1');
}
let bad = 0; const say = (ok, w) => { console.log((ok ? 'ok   ' : 'FAIL ') + w); if (!ok) bad++; };
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u.endsWith('/')) u += 'index.html'; const f = path.join(DIR, u);
  if (u === '/six.pdf') { r.writeHead(200, { 'content-type': 'application/pdf' }); r.end(sixPdf()); return; }
  if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' }); r.end(fs.readFileSync(f)); }).listen(8801);
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext(MODE === 'phone' ? devices['iPhone 13'] : MODE === 'tablet' ? devices['iPad (gen 7)'] : { viewport: { width: 1400, height: 900 } });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e)));
  await p.goto('http://127.0.0.1:8801/index.html');
  await p.waitForFunction(() => window.PDFViewerApplication && PDFViewerApplication.initialized, null, { timeout: 30000 });
  say(await p.evaluate(() => !!window.QSSpace), 'web-space.js loaded');
  await p.evaluate(() => PDFViewerApplication.open({ url: '/six.pdf' }));
  await p.waitForFunction(() => PDFViewerApplication.pagesCount === 6, null, { timeout: 30000 });
  await p.waitForTimeout(800);
  const sv = await p.evaluate(() => PDFViewerApplication.pdfViewer.currentScaleValue);
  say(sv === 'page-width', 'opens at Fit Width (' + sv + ')');
  say(await p.evaluate(() => !document.getElementById('outerContainer').classList.contains('sidebarOpen')), 'side panel starts closed');
  await p.evaluate(() => document.getElementById('viewerContainer').scrollBy(0, 1800));
  await p.waitForTimeout(250);
  const tip = await p.evaluate(() => { const t = document.getElementById('qsPageTip'); return t && t.classList.contains('on') ? t.textContent : ''; });
  say(/^Page \d \/ 6$/.test(tip), 'page tip while scrolling: ' + tip);
  if (SHOT) await p.screenshot({ path: SHOT });
  if (MODE === 'desktop') {
    await p.evaluate(() => document.getElementById('viewerContainer').scrollTo(0, 400));
    await p.mouse.move(600, 500);
    await p.keyboard.down('Space');
    await p.mouse.down(); await p.mouse.move(600, 400, { steps: 5 }); await p.mouse.up();
    await p.keyboard.up('Space');
    const t = await p.evaluate(() => document.getElementById('viewerContainer').scrollTop);
    say(Math.abs(t - 500) <= 2, 'Space + drag pans (' + t + ')');
    await p.waitForTimeout(1000);
    const before = await p.evaluate(() => document.getElementById('viewerContainer').scrollTop);
    await p.keyboard.press('Space'); await p.waitForTimeout(700);
    const after = await p.evaluate(() => document.getElementById('viewerContainer').scrollTop);
    say(after > before + 300, 'a Space tap still pages down (' + before + ' -> ' + after + ')');
  }
  say(errs.length === 0, 'no page errors ' + errs.join(' | '));
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})();
