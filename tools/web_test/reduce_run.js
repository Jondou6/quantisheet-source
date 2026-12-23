// Reduce File Size on QuantiSheet on the web (Dec 23): PDF Tools > Pages > Reduce File Size
// saves a smaller copy (before and after shown) and opens it here,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/reduce_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up uncompressed file tests/test_web_reduce_size_dec23.py writes.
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
const PORT = 8814;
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
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1000);
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=small]', { timeout: 30000 });
  await tap('#qsPdf [data-a=small]');
  await tap('#qsPdf input[name=qsDpi][value="100"]');
  const dl = page.waitForEvent('download', { timeout: 300000 });
  await tap('#qsPdf [data-a=smgo]');
  const d = await dl;
  const size = require('fs').statSync(await d.path()).size;
  const orig = require('fs').statSync(FILE).size;
  say(/ - smaller\.pdf$/.test(d.suggestedFilename()) && size < orig / 2, MODE + ': saves ' + d.suggestedFilename() + ' at ' + Math.round(size / 1024) + ' KB (was ' + Math.round(orig / 1024) + ' KB)');
  await page.waitForSelector('#qsPdf [data-a=smopen]', { timeout: 60000 });
  const msg = await page.textContent('#qsPdf [data-k=sm]');
  say(/KB → [\d,]+ KB/.test(msg), MODE + ': ' + msg.slice(0, 80));
  if (SHOTS) await page.screenshot({ path: SHOTS });
  await tap('#qsPdf [data-a=smopen]');
  await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 2 && !document.getElementById('qsPdf'), null, { timeout: 30000 });
  await page.waitForTimeout(1000);
  const t = await page.evaluate(async () => (await (await window.PDFViewerApplication.pdfDocument.getPage(1)).getTextContent()).items.map((i) => i.str).join(' '));
  say(/made up line 5/.test(t), MODE + ': the smaller copy opens here with its text');
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
