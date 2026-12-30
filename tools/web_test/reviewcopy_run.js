// Review Copy (no unit prices) on QuantiSheet on the web (Dec 29, gap 32): PDF Tools > Pages >
// Review Copy (no unit prices) downloads the drawings with the takeoff, then the quantity list, with every
// unit price taken out of the file and the copy checked for them, in a real (headless) browser at a
// computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/reviewcopy_run.js DIR "a made-up.pdf" [desktop|ipad|phone] [shot.png]
//
// A made-up two-page drawing with an author and a made-up price of $7.35 on the slab, plus a slab taken
// off here. The file given is only checked to exist. KEEP=path keeps the downloaded copy.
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

const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
(async () => {
  const L = E.PDFLib;
  const d = await L.PDFDocument.create();
  const f = await d.embedFont(L.StandardFonts.Helvetica);
  d.addPage([1728, 1152]).drawText('A1.1  FLOOR PLAN', { x: 72, y: 1000, size: 28, font: f });
  d.addPage([1728, 1152]).drawText('A2.1  ELEVATIONS', { x: 72, y: 1000, size: 28, font: f });
  d.setAuthor('Pat Madeup');
  await d.attach(Buffer.from(JSON.stringify({ 'Slab|area|sq ft': { unit_cost: 7.35, code: '03 30 00' } })), 'quantisheet_estimate.json', { mimeType: 'application/json' });
  const made = path.join(require('os').tmpdir(), 'qs-review-made-up.pdf');
  fs.writeFileSync(made, Buffer.from(await d.save()));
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
  await page.setInputFiles('#fileInput', made);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1200);
  await page.evaluate(() => window.QSTakeoff.load({ scales: [{ page: 0, all: true, ppu: 10, unit: 'ft', name: 'made up' }],
    marks: [{ page: 0, type: 'area', pts: [[200, 300], [800, 300], [800, 900], [200, 900]], group: 'Slab' }] }));
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=revcopy]', { timeout: 30000 });
  const dl = page.waitForEvent('download', { timeout: 300000 });
  if (MODE === 'phone') await page.tap('#qsPdf [data-a=revcopy]'); else await page.click('#qsPdf [data-a=revcopy]');
  const got = await dl;
  const name = got.suggestedFilename();
  const bytes = fs.readFileSync(await got.path()); if (process.env.KEEP) fs.writeFileSync(process.env.KEEP, bytes);
  say(/ - review copy\.pdf$/.test(name), MODE + ': the copy is named "' + name + '"');
  await page.waitForSelector('#qsPdf ul.hid li', { timeout: 60000 });
  const head = await page.textContent('#qsPdf .hid-head');
  const rows = await page.$$eval('#qsPdf ul.hid li', (l) => l.map((x) => x.className + ' ' + x.textContent));
  say(/1 line\(s\) with quantities, no unit prices/.test(head) && rows.length === 7 && rows.every((r) => /^ok /.test(r)),
      MODE + ': every check passed (' + head.slice(0, 110) + ' | ' + rows.length + ' checks)');
  say(rows.some((r) => /1 searched for/.test(r)), MODE + ': the slab\'s unit price was searched for');
  const c = await L.PDFDocument.load(bytes, { updateMetadata: false });
  const N = L.PDFName;
  const names = c.catalog.lookup(N.of('Names'));
  const ef = names && names.lookup(N.of('EmbeddedFiles'));
  const efn = ef && ef.lookup(N.of('Names'));
  const annots = c.getPage(0).node.lookup(N.of('Annots'));
  let subj = [];
  if (annots) for (let i = 0; i < annots.size(); i++) { const a = annots.lookup(i); const s = a.lookup(N.of('Subj')); if (s) subj.push(s.decodeText ? s.decodeText() : String(s)); }
  say(c.getPageCount() === 3 && !c.getAuthor() && (!efn || efn.size() === 0) && subj.some((s) => /^Takeoff:area:.*Slab/.test(s)),
      MODE + ': the copy has both drawings and the list, the slab as a markup, no author and no job files (' + JSON.stringify(subj) + ')');
  say(!/7\.35|unit_cost|quantisheet_/.test(Buffer.from(bytes).toString('latin1')), MODE + ': no unit price or job file name anywhere in its bytes');
  const still = await page.evaluate(async () => (await window.PDFViewerApplication.pdfDocument.getMetadata()).info.Author || '');
  say(still === 'Pat Madeup', MODE + ': the PDF open here wasn\'t changed');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
