// Import Markups and Export Markups (XFDF) on QuantiSheet on the web (Dec 23): PDF Tools > Pages.
// Export saves the marked copy's markups as XFDF; Import brings them onto the plain copy from that XFDF and from the marked PDF,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/xfdf_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up files tests/test_web_markups_xfdf_dec23.py writes (FILE is the folder with plain.pdf and marked.pdf).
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
const PORT = 8815;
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
  const annots = () => page.evaluate(async () => { const d = window.PDFViewerApplication.pdfDocument; let n = 0;
    for (let i = 1; i <= d.numPages; i++) n += (await (await d.getPage(i)).getAnnotations()).filter((a) => a.subtype !== 'Link').length; return n; });
  const openFile = async (f) => {
    await page.setInputFiles('#fileInput', f);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'), null, { timeout: 30000 });
    await page.waitForTimeout(1200);
  };
  const tools = async () => { await page.evaluate(() => window.QSPdfTools.open('pages')); await page.waitForSelector('#qsPdf [data-a=mkin]', { timeout: 30000 }); };
  // 1. export the marked copy's markups
  await openFile(path.join(FILE, 'marked.pdf'));
  await tools();
  const dl = page.waitForEvent('download', { timeout: 300000 });
  await tap('#qsPdf [data-a=mkout]');
  const d = await dl;
  const xf = path.join(FILE, 'from-web-' + MODE + '.xfdf');
  await d.saveAs(xf);
  say(d.suggestedFilename() === 'marked.xfdf' && /<xfdf/.test(fs.readFileSync(xf, 'utf8')), MODE + ': saves ' + d.suggestedFilename());
  await page.waitForFunction(() => /Exported 2 markup/.test(document.querySelector('#qsPdf .msg').textContent), null, { timeout: 60000 });
  await page.evaluate(() => window.QSPdfTools.close && window.QSPdfTools.close());
  // 2. import them onto the plain copy, from the XFDF and then from the marked PDF
  await openFile(path.join(FILE, 'plain.pdf'));
  say(await annots() === 0, MODE + ': the plain copy has no markups');
  for (const [f, want] of [[xf, 2], [path.join(FILE, 'marked.pdf'), 4]]) {
    await tools();
    const fc = page.waitForEvent('filechooser', { timeout: 30000 });
    await tap('#qsPdf [data-a=mkin]');
    await (await fc).setFiles(f);
    await page.waitForFunction(() => /Imported 2 markup/.test(document.querySelector('#qsPdf .msg').textContent), null, { timeout: 300000 });
    await page.waitForTimeout(1500);
    const n = await annots();
    say(n === want, MODE + ': imported from ' + path.basename(f) + ', ' + n + ' markups now');
    if (SHOTS && want === 2) await page.screenshot({ path: SHOTS });
    await page.evaluate(() => window.QSPdfTools.close && window.QSPdfTools.close());
  }
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
