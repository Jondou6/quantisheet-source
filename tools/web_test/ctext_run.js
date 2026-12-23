// Compare Text With on QuantiSheet on the web (Dec 23): PDF Tools > Pages > Compare Text With lists the
// removed and added lines page by page and saves the report PDF,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/ctext_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up files tests/test_web_compare_text_dec23.py writes (FILE is the folder with spec-rev0.pdf and spec-rev1.pdf).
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
const PORT = 8817;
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
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  await page.setInputFiles('#fileInput', path.join(FILE, 'spec-rev0.pdf'));
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1000);
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=ctext]', { timeout: 30000 });
  const fc = page.waitForEvent('filechooser', { timeout: 30000 });
  await tap('#qsPdf [data-a=ctext]');
  await (await fc).setFiles(path.join(FILE, 'spec-rev1.pdf'));
  await page.waitForSelector('#qsPdf .ct', { timeout: 300000 });
  const head = await page.textContent('#qsPdf .body p');
  say(/1 page\(s\) with changes: 1 line\(s\) only in spec-rev0\.pdf.*1 only in spec-rev1\.pdf/.test(head), MODE + ': ' + head);
  const minus = await page.textContent('#qsPdf .ctm'), plus = await page.textContent('#qsPdf .ctp');
  say(/- Use 5\/8 in\. Type X board/.test(minus) && /\+ Use 1\/2 in\. moisture resistant board/.test(plus), MODE + ': red ' + minus + ' / green ' + plus);
  if (SHOTS) await page.screenshot({ path: SHOTS });
  const dl = page.waitForEvent('download', { timeout: 60000 });
  await tap('#qsPdf [data-a=ctsave]');
  const d = await dl;
  say(d.suggestedFilename() === 'spec-rev0 vs spec-rev1 - text changes.pdf', MODE + ': saves ' + d.suggestedFilename());
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
