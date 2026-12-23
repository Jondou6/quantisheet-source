// Remove Hidden Information on QuantiSheet on the web (Dec 22): PDF Tools
// > Pages > Remove Hidden Information takes out metadata and attached files, then lists what it checked,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/hidden_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// A made-up two-page drawing with an author, a title and an attached file,
// made here with pdf-lib; the file given is used only as a check that it opens.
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
const PORT = 8801;
if (!FILE || !fs.existsSync(FILE)) { console.error('give a PDF to open'); process.exit(2); }

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
(async () => {
  const d = await E.PDFLib.PDFDocument.create();
  const f = await d.embedFont(E.PDFLib.StandardFonts.Helvetica);
  d.addPage([1728, 1152]).drawText('A1.1  FLOOR PLAN', { x: 72, y: 1000, size: 28, font: f });
  d.addPage([1728, 1152]).drawText('A2.1  ELEVATIONS', { x: 72, y: 1000, size: 28, font: f });
  d.setAuthor('Pat Madeup'); d.setTitle('Made-up job'); d.setSubject('private notes');
  await d.attach(Buffer.from('bid notes, made up'), 'notes.txt', { mimeType: 'text/plain' });
  const made = path.join(require('os').tmpdir(), 'qs-hidden-made-up.pdf');
  fs.writeFileSync(made, Buffer.from(await d.save()));
  const browser = await chromium.launch();
  const ctx = await browser.newContext(MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('dialog', (dl) => { asked.push(dl.message()); dl.accept(); });
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  if (MODE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await page.setInputFiles('#fileInput', made);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1200);
  const facts = () => page.evaluate(async () => {
    const pd = window.PDFViewerApplication.pdfDocument;
    const m = await pd.getMetadata(); const a = await pd.getAttachments();
    return { author: m.info.Author || '', title: m.info.Title || '', files: a ? Object.keys(a).length : 0, pages: pd.numPages };
  });
  let b = await facts();
  say(b.author === 'Pat Madeup' && b.files === 1, MODE + ': the made-up file has an author and an attached file (' + JSON.stringify(b) + ')');
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=hidden]', { timeout: 30000 });
  if (MODE === 'phone') await page.tap('#qsPdf [data-a=hidden]'); else await page.click('#qsPdf [data-a=hidden]');
  await page.waitForSelector('#qsPdf ul.hid li', { timeout: 300000 });
  say(/Remove metadata, attached files/.test(asked[0] || ''), MODE + ': it asks first, as the desktop does');
  const rows = await page.$$eval('#qsPdf ul.hid li', (l) => l.map((x) => x.className + ' ' + x.textContent));
  const head = await page.textContent('#qsPdf .hid-head');
  say(/Hidden information removed/.test(head) && rows.length >= 5 && rows.every((r) => /^ok /.test(r)) &&
      rows.some((r) => /Attached files/.test(r)) && rows.some((r) => /Document properties/.test(r)),
      MODE + ': the checked list, every line passed (' + rows.length + ' lines: ' + rows.map((r) => r.slice(3, 25)).join(' | ') + ')');
  await page.waitForFunction(async () => { const m = await window.PDFViewerApplication.pdfDocument.getMetadata(); return !m.info.Author; }, null, { timeout: 30000 });
  b = await facts();
  say(!b.author && !b.title && b.files === 0 && b.pages === 2, MODE + ': the open PDF has no author, title or attached file left, both pages kept (' + JSON.stringify(b) + ')');
  const txt = await page.evaluate(async () => (await (await window.PDFViewerApplication.pdfDocument.getPage(1)).getTextContent()).items.map((i) => i.str).join(' '));
  say(/A1\.1/.test(txt), MODE + ': the drawing itself is untouched (' + txt.slice(0, 30) + ')');
  const raw = await page.evaluate(async () => Array.from(await window.PDFViewerApplication.pdfDocument.getData()).map((c) => String.fromCharCode(c)).join(''));
  say(!/bid notes|notes\.txt|Pat Madeup/.test(raw), MODE + ': the attached file and the author are gone from the bytes too, not only hidden');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
