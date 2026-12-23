// Check Scan Quality on QuantiSheet on the web (Dec 22): PDF Tools > Text & Scans
// > Check Scan Quality lists each scanned page with its DPI, tilt and what to fix, and straightens the tilted ones,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/scanq_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up file tests/test_web_scan_quality_dec22.py writes (a sharp scan, a coarse tilted one, a typed page).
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
const PORT = 8809;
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
  await page.evaluate(() => window.QSPdfTools.open('text'));
  await page.waitForSelector('#qsPdf [data-a=sq]', { timeout: 30000 });
  await tap('#qsPdf [data-a=sq]');
  await page.waitForSelector('#qsPdf table.sq tr[data-p]', { timeout: 400000 });
  const rows = await page.$$eval('#qsPdf table.sq tr[data-p]', (r) => r.map((x) => [...x.children].map((c) => c.textContent)));
  const head = await page.textContent('#qsPdf .sq-head');
  say(/1 of 2 scanned page\(s\) may read badly/.test(head), MODE + ': ' + head.trim().slice(0, 70));
  say(rows.length === 2 && rows[0][1] === '300' && rows[0][3] === 'OK' && rows[1][1] === '100' && /100 DPI/.test(rows[1][3]) && /tilted/.test(rows[1][3]),
      MODE + ': page 1 OK at 300 DPI, page 2 too coarse and tilted (' + rows.map((r) => r.slice(0, 3).join('/')).join(', ') + ')');
  await tap('#qsPdf table.sq tr[data-p="1"] td');
  await page.waitForFunction(() => window.PDFViewerApplication.page === 2, null, { timeout: 10000 });
  say(true, MODE + ': tapping a row goes to that page');
  await tap('#qsPdf [data-a=sqfix]');
  await page.waitForFunction(() => /Straightened 1 page/.test(document.querySelector('#qsPdf .msg').textContent), null, { timeout: 400000 });
  say(true, MODE + ': Straighten Tilted Pages turns page 2 level');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
