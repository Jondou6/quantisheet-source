// Stitch Sheets at Match Lines on QuantiSheet on the web (Dec 23): PDF Tools > Pages
// > Stitch Sheets finds the run of sheets that share match lines, saves the joined strip and opens it,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/stitch_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up road tests/test_web_stitch_dec23.py writes (three sheets, cut at STA 8+00 and 16+00).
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
const PORT = 8810;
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
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } }));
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
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=stitch]', { timeout: 30000 });
  await tap('#qsPdf [data-a=stitch]');
  await page.waitForSelector('#qsPdf .st-runs label', { timeout: 300000 });
  const runs = await page.$$eval('#qsPdf .st-runs label', (l) => l.map((x) => x.textContent.trim()));
  say(runs.length === 1 && /pages 1, 2, 3/.test(runs[0]) && /8\+00/.test(runs[0]) && /16\+00/.test(runs[0]), MODE + ': finds the run: ' + runs[0]);
  const dl = page.waitForEvent('download', { timeout: 300000 });
  await tap('#qsPdf [data-a=stgo]');
  const d = await dl;
  say(/stitched pages 1-3\.pdf$/.test(d.suggestedFilename()), MODE + ': saves ' + d.suggestedFilename());
  await page.waitForSelector('#qsPdf [data-a=stopen]', { timeout: 60000 });
  const msg = await page.textContent('#qsPdf [data-k=st]');
  say(/3 sheets joined into one page/.test(msg) && /scale is set on the strip/.test(msg), MODE + ': ' + msg.slice(0, 90));
  if (SHOTS) await page.screenshot({ path: SHOTS });
  await tap('#qsPdf [data-a=stopen]');
  await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 1 && document.querySelector('.page canvas'), null, { timeout: 30000 });
  const w = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.getPageView(0).viewport.rawDims.pageWidth);
  say(w > 2000, MODE + ': the strip opens here as one long page (' + Math.round(w) + ' pt wide)');
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
