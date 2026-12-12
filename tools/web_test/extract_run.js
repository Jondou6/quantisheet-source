// Extract in the Pages window on QuantiSheet on the web (web-protect.js,
// web-edit.js), tried in a real (headless) browser on a desktop, an iPad
// and an iPhone, by mouse and by touch:
//
//     QS_PYODIDE=... python3 tools/build_web_app.py DIR
//     node tools/web_test/extract_run.js DIR [SHOTS_DIR]
//
// Tick pages, press Extract: the ticked pages come down as a new PDF, in
// the order and turned the way the window shows them, and the PDF open in
// the page is unchanged. Each download is read with pypdf, which shares no
// code with PyMuPDF or PDF.js. Needs the Pyodide files in the build, and
// python3 with PyMuPDF and pypdf.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { spawnSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-extract-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8783, URL = 'http://127.0.0.1:' + PORT + '/';

function py(code, args) {
  const r = spawnSync('python3', ['-I', '-c', code, ...(args || [])], { encoding: 'utf8' });
  if (r.status) throw new Error(r.stderr);
  return r.stdout.trim();
}

// made-up PDFs: a 6-sheet set with two bookmarks; the same set locked by
// its owner (prints only, AES-128); one that needs a password to open
py(`
import fitz, sys
w = sys.argv[1]
def made():
    d = fitz.open()
    for k in range(6):
        d.new_page().insert_text((72, 72), f"MADE-UP SHEET A-{k + 1} page {k + 1}", fontsize=20)
    d.set_toc([[1, "Architectural", 1], [1, "Structural", 4]])
    return d
made().save(w + "/Made-up Set.pdf")
made().save(w + "/Owner Locked.pdf", encryption=fitz.PDF_ENCRYPT_AES_128, owner_pw="their-owner",
            permissions=fitz.PDF_PERM_PRINT)
made().save(w + "/Needs Password.pdf", encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="open-me",
            owner_pw="owner-me", permissions=fitz.PDF_PERM_PRINT)
`, [WORK]);

// what pypdf reads in a downloaded file
function read(file, password) {
  return JSON.parse(py(`
import json, sys
from pypdf import PdfReader
r = PdfReader(sys.argv[1])
out = {"encrypted": r.is_encrypted}
if r.is_encrypted:
    out["wrong"] = int(r.decrypt("not-it")) if sys.argv[2] else None
    r = PdfReader(sys.argv[1])
    out["unlocked"] = int(r.decrypt(sys.argv[2]))
    e = r.trailer["/Encrypt"]
    out["V"], out["R"], out["P"] = int(e["/V"]), int(e["/R"]), int(e["/P"])
try:
    out["pages"] = len(r.pages)
    out["words"] = [p.extract_text().split()[1] if p.extract_text().split() else "" for p in r.pages]
except Exception as ex:
    out["error"] = str(ex)
print(json.dumps(out))
`, [file, password || '']));
}
function zipNames(file) {
  return JSON.parse(py(`
import json, sys, zipfile, io
from pypdf import PdfReader
z = zipfile.ZipFile(sys.argv[1])
print(json.dumps([[n, [p.extract_text().split()[1] for p in PdfReader(io.BytesIO(z.read(n))).pages]] for n in z.namelist()]))
`, [file]));
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

async function open(browser, opts, file, password) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|protect:/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  if (password) {
    await page.waitForSelector('#passwordDialog[open]', { timeout: 20000 });
    await page.fill('#password', password);
    await page.click('#passwordSubmit');
  }
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 6 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  return { ctx, page, errs };
}
async function editing(page) {
  if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await page.click('#qsWebEdit');
  await page.waitForSelector('#qsEditProtect', { state: 'attached', timeout: 10000 });
}
async function ready(page) {      // the window has read the PDF (first time: loads the engine)
  await page.waitForSelector('#qsProtect .body fieldset', { timeout: 180000 });
  await page.waitForFunction(() => !document.querySelector('#qsProtect.busy'), null, { timeout: 180000 });
}
async function done(page) {
  await page.waitForTimeout(150);
  await page.waitForFunction(() => !document.querySelector('#qsProtect.busy'), null, { timeout: 180000 });
  return page.evaluate(() => { const m = document.querySelector('#qsProtect .msg'); return { text: m.textContent, cls: m.className }; });
}
async function dl(page, act) {
  const [d] = await Promise.all([page.waitForEvent('download', { timeout: 180000 }), act()]);
  const f = path.join(WORK, d.suggestedFilename());
  await d.saveAs(f);
  return f;
}
async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, name) });
}
const P = (bit, p) => !!(p & (1 << bit));


// what pypdf reads in a downloaded file: each page's sheet and rotation
function pagesOf(file) {
  return JSON.parse(py(`
import json, sys
from pypdf import PdfReader
print(json.dumps([[p.extract_text().split()[2], p.rotation] for p in PdfReader(sys.argv[1]).pages]))`, [file]));
}
async function openPages(page, touch) {
  const go = (sel) => (touch ? page.tap(sel) : page.click(sel));
  const vis = await page.evaluate(() => { const b = document.getElementById('qsEditPages'); return !!(b && b.offsetParent); });
  if (vis) await go('#qsEditPages');
  else {
    await go('#qsMoreBtn');
    await page.waitForSelector('#qsMore button.item', { state: 'visible', timeout: 10000 });
    await page.evaluate(() => [...document.querySelectorAll('#qsMore button.item')].find((x) => x.textContent === 'Pages').click());
  }
  await page.waitForSelector('#qsPages [data-a=qsextract]', { timeout: 15000 });
  await page.waitForFunction(() => document.querySelectorAll('#qsPages .pg').length === 6, null, { timeout: 30000 });
}
async function told(page) {       // wait for Extract to finish, then what it said
  await page.waitForTimeout(150);
  await page.waitForFunction(() => { const b = document.querySelector('#qsPages [data-a=qsextract]'); return b && !b.disabled; }, null, { timeout: 240000 });
  return page.evaluate(() => { const m = document.querySelector('#qsPages .xmsg'); return { text: m.textContent, cls: m.className }; });
}
const tick = (k) => '#qsPages .pg[data-k="' + k + '"] label.tick input';

(async () => {
  const SET = WORK + '/Made-up Set.pdf';
  const browser = await chromium.launch();

  // ---- desktop, by mouse -------------------------------------------------
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1280, height: 860 } }, SET);
    await editing(page);
    await openPages(page);
    say((await page.textContent('#qsPages [data-a=qsextract]')) === 'Extract picked page', 'desktop: with nothing ticked the button reads "Extract picked page"');
    // turn sheet 6 and put it first, then tick it and sheet 2 - nothing applied
    await page.click('#qsPages .pg[data-k="5"] [data-op="Rotate right"]');
    await page.click('#qsPages .pg[data-k="5"]');
    await page.fill('#qsPagesTo', '1');
    await page.click('#qsPages [data-a=moveto]');
    await page.waitForFunction(() => /Page 6/.test(document.querySelector('#qsPages .pg[data-k="0"]').textContent));
    await page.check(tick(0));
    await page.check(tick(2));                       // sheet 2 (now third)
    say((await page.textContent('#qsPages [data-a=qsextract]')) === 'Extract 2 pages', 'desktop: ticking two pages makes it "Extract 2 pages"');
    say(await page.evaluate(() => document.querySelector('#qsPages .pg[data-k="0"]').classList.contains('sel')) &&
        await page.evaluate(() => document.querySelectorAll('#qsPages .pg.ticked').length === 2), 'desktop: a tick isn\'t a pick, and ticked pages are marked');
    await shot(page, 'desktop-1-two-ticked.png');
    const f = await dl(page, () => page.click('#qsPages [data-a=qsextract]'));
    let m = await told(page);
    let r = pagesOf(f);
    say(JSON.stringify(r) === '[["A-6",90],["A-2",0]]', 'pypdf: the file has sheet 6 (turned) then sheet 2, as shown: ' + JSON.stringify(r));
    say(/Made-up Set - pages 6, 2\.pdf$/.test(f), 'desktop: it is named for its pages (' + path.basename(f) + ')');
    say(/good/.test(m.cls) && /2 pages/.test(m.text) && /unchanged/.test(m.text), 'desktop: says what it saved, and that this PDF is unchanged');
    await shot(page, 'desktop-2-saved.png');
    say(await page.evaluate(() => document.querySelectorAll('#qsPages .pg').length === 6 && document.querySelectorAll('#qsPages .pg.ticked').length === 2),
        'desktop: the Pages window is still open, ticks kept');
    // a page that isn't in the PDF yet
    await page.click('#qsPages [data-a=blank]');
    await page.waitForFunction(() => document.querySelectorAll('#qsPages .pg').length === 7);
    await page.check(tick(1));                       // the blank, after the picked first page
    await page.click('#qsPages [data-a=qsextract]');
    m = await told(page);
    say(/warn/.test(m.cls) && /Apply first/.test(m.text), 'desktop: a new blank page can\'t be extracted before Apply, and it says so');
    await page.click('#qsPages [data-a=cancel]');
    say(await page.evaluate(() => window.PDFViewerApplication.pagesCount === 6 && window.PDFViewerApplication.pdfViewer.pagesRotation === 0) &&
        !(await page.evaluate(() => window.QSEdit.has && window.QSEdit.has())), 'desktop: after Cancel the open PDF is as it was (6 pages, nothing edited)');
    // one page, nothing ticked: the picked one
    await openPages(page);
    await page.click('#qsPages .pg[data-k="3"]');
    const one = await dl(page, () => page.click('#qsPages [data-a=qsextract]'));
    await told(page);
    r = pagesOf(one);
    say(JSON.stringify(r) === '[["A-4",0]]' && /- page 4\.pdf$/.test(one), 'pypdf: with nothing ticked, Extract saves the picked page (sheet 4)');
    await page.click('#qsPages [data-a=cancel]');
    say(errs.length === 0, 'desktop: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- someone else's protection ---------------------------------------
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1280, height: 860 } }, WORK + '/Owner Locked.pdf');
    await editing(page);
    await openPages(page);
    await page.check(tick(1));
    let got = null;
    page.once('download', (d) => { got = d; });
    await page.click('#qsPages [data-a=qsextract]');
    const m = await told(page);
    say(/warn/.test(m.cls) && /Remove Security first/.test(m.text) && !got, 'owner-locked: Extract says Remove Security first and saves nothing');
    say(errs.length === 0, 'owner-locked: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- iPad and iPhone, by touch ----------------------------------------
  for (const [dev, tag] of [['iPad Pro 11 landscape', 'ipad'], ['iPad Mini', 'ipad-mini'], ['iPhone 13', 'iphone'], ['iPhone SE', 'iphone-se']]) {
    const opts = Object.assign({}, devices[dev]);
    if (!SHOTS) opts.deviceScaleFactor = 1;
    const { ctx, page, errs } = await open(browser, opts, SET);
    await editing(page);
    await openPages(page, true);
    const sizes = await page.evaluate(() => {
      const t = document.querySelector('#qsPages .pg label.tick').getBoundingClientRect();
      const b = document.querySelector('#qsPages [data-a=qsextract]').getBoundingClientRect();
      return { tick: Math.min(t.width, t.height), btn: b.height };
    });
    say(sizes.tick >= 44 && sizes.btn >= 44, tag + ': the tick and the Extract button are finger-sized (' + Math.round(sizes.tick) + ', ' + Math.round(sizes.btn) + ' px)');
    for (const k of [1, 2, 4]) {
      await page.locator('#qsPages .pg[data-k="' + k + '"] label.tick').scrollIntoViewIfNeeded();
      await page.tap('#qsPages .pg[data-k="' + k + '"] label.tick', { position: { x: 16, y: 16 } });
    }
    say((await page.textContent('#qsPages [data-a=qsextract]')) === 'Extract 3 pages' &&
        await page.evaluate(() => document.querySelector('#qsPages .pg[data-k="0"]').classList.contains('sel')),
        tag + ': three taps tick three pages (and pick none)');
    await page.locator('#qsPages [data-a=qsextract]').scrollIntoViewIfNeeded();
    await shot(page, tag + '-1-three-ticked.png');
    const f = await dl(page, () => page.tap('#qsPages [data-a=qsextract]'));
    const m = await told(page);
    const r = pagesOf(f);
    say(/good/.test(m.cls) && JSON.stringify(r) === '[["A-2",0],["A-3",0],["A-5",0]]' && /pages 2-3, 5\.pdf$/.test(f),
        tag + ': extracted by touch; pypdf reads sheets 2, 3, 5 (' + path.basename(f) + ')');
    await shot(page, tag + '-2-saved.png');
    const fits = await page.evaluate(() => { const r = document.querySelector('#qsPages .box').getBoundingClientRect();
      return r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0 && r.bottom <= innerHeight + 1; });
    say(fits, tag + ': the window fits the screen');
    say(errs.length === 0, tag + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
