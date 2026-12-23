// Replace Pages on QuantiSheet on the web (Dec 23): PDF Tools > Pages > Replace Pages swaps sheet A-2
// for the revised one from an addendum; the takeoff measured here on it is flagged Check - drawing revised,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/replace_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up files tests/test_web_replace_pages_dec23.py writes (FILE is the folder with set.pdf and addendum.pdf).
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
const PORT = 8816;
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
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  await page.setInputFiles('#fileInput', path.join(FILE, 'set.pdf'));
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 && document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForFunction(() => window.QSTakeoff && window.QSTakeoff.data().marks.length === 2, null, { timeout: 30000 });
  say(true, MODE + ': the set opens with its 2 takeoff counts');
  await page.evaluate(() => { window.PDFViewerApplication.page = 2; });
  await page.waitForTimeout(800);
  const text = (n) => page.evaluate(async (n) => (await (await window.PDFViewerApplication.pdfDocument.getPage(n)).getTextContent()).items.map((i) => i.str).join(' '), n);
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=repl]', { timeout: 30000 });
  const fc = page.waitForEvent('filechooser', { timeout: 30000 });
  await tap('#qsPdf [data-a=repl]');
  await (await fc).setFiles(path.join(FILE, 'addendum.pdf'));
  await page.waitForSelector('#qsPdf [data-k=rf]', { timeout: 30000 });
  say(await page.inputValue('#qsPdf [data-k=rf]') === '2', MODE + ': starts at the page showing (2)');
  await page.fill('#qsPdf [data-k=rs]', '2');
  await tap('#qsPdf [data-a=rgo]');
  await page.waitForFunction(() => /Replaced 1 page/.test(document.querySelector('#qsPdf .msg').textContent), null, { timeout: 300000 });
  await page.waitForTimeout(1500);
  const t = [await text(1), await text(2), await text(3)];
  say(/Old sheet A-1/.test(t[0]) && /Revised sheet A-2/.test(t[1]) && /Old sheet A-3/.test(t[2]), MODE + ': ' + t.join(' | '));
  const msg = await page.textContent('#qsPdf .body');
  say(/1 takeoff measurement\(s\) on it are flagged/.test(msg), MODE + ': ' + msg.slice(0, 90));
  await page.waitForFunction(() => window.QSTakeoff.data().marks.length === 2 && window.QSTakeoff.revised() === 1, null, { timeout: 30000 })
    .then(() => say(true, MODE + ': the count on A-2 shows Check - drawing revised, the one on A-1 does not'))
    .catch(async () => say(false, MODE + ': takeoff after replace ' + JSON.stringify(await page.evaluate(() => [window.QSTakeoff.data().marks.length, window.QSTakeoff.revised()]))));
  if (SHOTS) { await page.evaluate(() => window.QSPdfTools.close && window.QSPdfTools.close()); await page.waitForTimeout(800); await page.screenshot({ path: SHOTS }); }
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
