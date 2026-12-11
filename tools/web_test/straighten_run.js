// Straighten Scanned Pages on QuantiSheet on the web (Dec 10), tried in a
// real (headless) browser with the real Python engine, as a phone:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/straighten_made_up.py WORK
//     node tools/web_test/straighten_run.js DIR "WORK/Made-up Tilted Scans.pdf" [SHOTS_DIR]
//
// PDF Tools > Pages > Straighten Scanned Pages turns the two tilted pages
// level and leaves the level one; Undo in the editing tools puts the PDF
// back. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = process.argv[3];
const SHOTS = process.argv[4] || '';
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8793;
if (!FILE || !fs.existsSync(FILE)) { console.error('give the made-up tilted scan (straighten_made_up.py writes it)'); process.exit(2); }

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  const said = [];
  page.on('dialog', (d) => { said.push(d.message()); d.accept(); });
  const shot = async (name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'straighten-' + name + '.png') }); };
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  await shot('1-tilted');
  // how level the top border line of page n is, from the picture PDF.js
  // draws: the row where the border's ink starts, at the left and right
  const slope = (n) => page.evaluate(async (n) => {
    const pg = await window.PDFViewerApplication.pdfDocument.getPage(n);
    const vp = pg.getViewport({ scale: 1 });
    const c = document.createElement('canvas'); c.width = vp.width; c.height = vp.height;
    const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
    await pg.render({ canvasContext: g, viewport: vp }).promise;
    const top = (x) => { const d = g.getImageData(x, 0, 1, c.height).data;
      for (let y = 0; y < c.height; y++) if (d[y * 4] < 140) return y; return -1; };
    const xl = Math.round(vp.width * 0.2), xr = Math.round(vp.width * 0.8);
    const yl = top(xl), yr = top(xr);
    return Math.round(Math.atan2(yl - yr, xr - xl) * 1800 / Math.PI) / 10;      // degrees, up to the right is +
  }, n);
  const before = [await slope(1), await slope(2), await slope(3)];
  say(Math.abs(before[0] - 2.4) < 0.5 && Math.abs(before[1]) < 0.3 && Math.abs(before[2] + 1.6) < 0.5,
      'the made-up scans are tilted as made: ' + before.join(', ') + ' degrees');
  const bytesBefore = await page.evaluate(async () => (await window.PDFViewerApplication.pdfDocument.getData()).length);

  // PDF Tools is in More tools on a phone
  await page.tap('#qsMoreTools');
  await page.waitForTimeout(300);
  await page.tap('#qsWebPdf');
  await page.waitForSelector('#qsPdf .tabs', { timeout: 20000 });
  await page.tap('#qsPdf [data-t=pages]');
  await page.waitForSelector('#qsPdf [data-a=straight]', { timeout: 10000 });
  const size = await page.evaluate(() => { const r = document.querySelector('#qsPdf [data-a=straight]').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; });
  say(size[1] >= 36, 'Pages has a Straighten Scanned Pages button, finger-sized: ' + size.join(' x '));
  await page.tap('#qsPdf [data-a=straight]');
  try {
    await page.waitForFunction(() => /Straightened \d+ page|No scanned page/.test(
      ((document.querySelector('#qsPdf .msg') || {}).textContent || '')), null, { timeout: 240000 });
  } catch (e) {
    console.log('     still showing: ' + await page.evaluate(() => document.querySelector('#qsPdf .msg').textContent) + ' | ' + errs.join(' | '));
  }
  const msg = await page.evaluate(() => document.querySelector('#qsPdf .msg').textContent);
  const body = await page.evaluate(() => document.querySelector('#qsPdf .body').innerText);
  say(/Straightened 2 page/.test(msg), 'it says what it did: ' + msg);
  say(/Page 1: was tilted 2\.4 degrees, now 0\.\d/.test(body) && /Page 3: was tilted 1\.6 degrees, now 0\.\d/.test(body) && !/Page 2/.test(body),
      'the list names the two tilted pages with their tilt before and after, and not the level one: ' + body.replace(/\n/g, ' | ').slice(0, 220));
  say(said.length === 1 && /every scanned page/.test(said[0]), 'it asked first: every page or this page');
  await shot('2-result');
  await page.evaluate(() => { const x = document.querySelector('#qsPdf .x, #qsPdf [data-a=close], #qsPdf .close'); if (x) x.click(); });
  await page.waitForTimeout(600);
  const after = [await slope(1), await slope(2), await slope(3)];
  say(after.every((a) => Math.abs(a) < 0.3), 'all three pages are level in the open PDF: ' + after.join(', ') + ' degrees');
  const bytesAfter = await page.evaluate(async () => (await window.PDFViewerApplication.pdfDocument.getData()).length);
  say(bytesAfter < bytesBefore * 1.2, 'the pictures were turned, not re-made: the file is ' + bytesBefore + ' bytes before and ' + bytesAfter + ' after');
  await shot('3-level');
  // Undo puts the tilted pages back
  say(await page.evaluate(() => window.QSEdit.canUndo()), 'Undo is offered for it');
  await page.evaluate(() => window.QSEdit.undo());
  await page.waitForTimeout(2500);
  const undone = [await slope(1), await slope(2), await slope(3)];
  say(Math.abs(undone[0] - before[0]) < 0.2 && Math.abs(undone[2] - before[2]) < 0.2, 'Undo puts the pages back as they were: ' + undone.join(', '));
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  await browser.close();
  srv.close();
  console.log(bad ? bad + ' failed' : 'all ok');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
