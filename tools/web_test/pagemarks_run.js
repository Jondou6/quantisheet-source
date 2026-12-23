// Header & Footer, Page Numbers, Bates Numbering and Watermark on QuantiSheet on the web (Dec 23):
// PDF Tools > Pages writes each onto every page and the page reloads with the words in its text,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/pagemarks_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up 3-page file tests/test_web_page_marks_dec23.py writes.
//
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = process.argv[3];
const MODE = process.argv[4] || 'desktop';
const SHOTS = process.argv[5] || null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8813;
if (!FILE || !fs.existsSync(FILE)) { console.error('give a PDF to open'); process.exit(2); }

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
  const ctx = await browser.newContext(MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (dl) => dl.accept());
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  if (MODE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1000);
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  const text = (n) => page.evaluate(async (n) => (await (await window.PDFViewerApplication.pdfDocument.getPage(n)).getTextContent()).items.map((i) => i.str).join(' '), n);
  const msgIs = (re) => page.waitForFunction((s) => new RegExp(s).test(document.querySelector('#qsPdf .msg').textContent), re, { timeout: 300000 });
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=pn]', { timeout: 30000 });
  // Page Numbers: Page {page} of {pages} filled in
  await tap('#qsPdf [data-a=pn]');
  say(await page.inputValue('#qsPdf [data-hf=bottom_center]') === 'Page {page} of {pages}', MODE + ': Page Numbers starts with Page {page} of {pages}');
  await tap('#qsPdf [data-a=hfgo]');
  await msgIs('Numbered 3 page');
  await page.waitForTimeout(800);
  say(/Page 2 of 3/.test(await text(2)), MODE + ': page 2 says Page 2 of 3');
  // Header & Footer with the file name
  await tap('#qsPdf [data-a=hf]');
  await page.fill('#qsPdf [data-hf=top_left]', '{file} {date}');
  await tap('#qsPdf [data-a=hfgo]');
  await msgIs('Added to 3 page');
  await page.waitForTimeout(800);
  const t1 = await text(1);
  say(/pm\.pdf \d{4}-\d\d-\d\d/.test(t1), MODE + ': the header has the file name and the date (' + t1.slice(0, 60) + ')');
  // Bates
  await tap('#qsPdf [data-a=bates]');
  await page.fill('#qsPdf [data-k=bp]', 'MADEUP-');
  await page.fill('#qsPdf [data-k=bs]', '41');
  await tap('#qsPdf [data-a=bgo]');
  await msgIs('MADEUP-000041 to MADEUP-000043');
  await page.waitForTimeout(800);
  say(/MADEUP-000043/.test(await text(3)), MODE + ': page 3 has MADEUP-000043');
  // Watermark
  await tap('#qsPdf [data-a=wm]');
  await page.fill('#qsPdf [data-k=wt]', 'NOT FOR CONSTRUCTION');
  await tap('#qsPdf [data-a=wgo]');
  await msgIs('Watermarked 3 page');
  await page.waitForTimeout(800);
  say(/NOT FOR CONSTRUCTION/.test(await text(1)), MODE + ': page 1 is watermarked');
  if (SHOTS) { await page.evaluate(() => window.QSPdfTools.close && window.QSPdfTools.close()); await page.waitForTimeout(800); await page.screenshot({ path: SHOTS }); }
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
