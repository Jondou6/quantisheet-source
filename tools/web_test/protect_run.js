// Password & Split on QuantiSheet on the web (web-protect.js), tried in a
// real (headless) browser on a desktop, an iPad and an iPhone, by mouse
// and by touch:
//
//     QS_PYODIDE=... python3 tools/build_web_app.py DIR
//     node tools/web_test/protect_run.js DIR [SHOTS_DIR]
//
// Needs the Pyodide files in the build (the desktop's code does the work),
// and python3 with PyMuPDF and pypdf to make the made-up PDFs and to read
// what was downloaded - pypdf shares no code with PyMuPDF or PDF.js, so a
// file only the app thinks is right fails here.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { spawnSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-protect-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8781, URL = 'http://127.0.0.1:' + PORT + '/';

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

(async () => {
  const SET = WORK + '/Made-up Set.pdf';
  const browser = await chromium.launch();

  // ---- desktop, mouse ---------------------------------------------------
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1280, height: 860 }, deviceScaleFactor: SHOTS ? 2 : 1 }, SET);
    await editing(page);
    say(await page.isVisible('#qsEditProtect'), 'desktop: Password & Split is on the edit bar beside Pages');
    await page.click('#qsEditProtect');
    await ready(page);
    say(/isn't protected/.test(await page.textContent('#qsProtect .state')), 'desktop: says the PDF isn\'t protected');
    // the checks before anything is made
    await page.fill('#qsPrOpen', 'open-123'); await page.fill('#qsPrOpen2', 'open-12');
    await page.click('[data-a=protect]');
    let m = await done(page);
    say(/don't match/.test(m.text) && /warn/.test(m.cls), 'desktop: two different open passwords are caught');
    await page.fill('#qsPrOpen2', 'open-123');
    await page.check('#qsPrLimOn');
    await page.uncheck('#qsPrCopy');
    await page.fill('#qsPrOwner', 'open-123'); await page.fill('#qsPrOwner2', 'open-123');
    await page.click('[data-a=protect]');
    m = await done(page);
    say(/different from the open password/.test(m.text), 'desktop: the permissions password must differ from the open one');
    await page.fill('#qsPrOwner', 'owner-456'); await page.fill('#qsPrOwner2', 'owner-456');
    await shot(page, 'desktop-1-password.png');
    const f = await dl(page, () => page.click('[data-a=protect]'));
    m = await done(page);
    await shot(page, 'desktop-2-protected-saved.png');
    say(/Saved .* - protected\.pdf/.test(m.text) && /good/.test(m.cls) && /needs the password to open/.test(m.text) &&
        /copying, editing not allowed/.test(m.text), 'desktop: protected copy saved, and the screen says what was checked: ' + m.text.slice(0, 160));
    let r = read(f, 'open-123');
    say(r.encrypted && r.wrong === 0 && r.unlocked > 0 && r.V === 5 && r.R === 6,
        'pypdf: AES-256 (V5 R6), a wrong password fails, the open password opens it');
    say(P(2, r.P) && !P(4, r.P) && !P(3, r.P), 'pypdf: printing allowed, copying and editing not');
    say(r.pages === 6 && r.words.join(',') === 'SHEET,SHEET,SHEET,SHEET,SHEET,SHEET', 'pypdf: all 6 pages read after unlocking');
    say(await page.evaluate(() => [...document.querySelectorAll('#qsProtect input[type=password]')].every((i) => !i.value)),
        'desktop: the password boxes are emptied after saving');
    say(await page.evaluate(() => { const g = window.QSPy && window.QSPy.loaded(); return g; }) &&
        !(await page.evaluate(async () => String((await window.QSPy.ready()).globals.get('_qs_args') || ''))).includes('owner-456'),
        'desktop: the passwords aren\'t left in the engine');

    // Split: every 2 pages, saved one by one and as a .zip
    await page.click('#qsProtect [data-t=split]');
    await page.fill('#qsSpEvery', '2');
    say(/3 files: pages 1-2, 3-4, 5-6/.test(await page.textContent('#qsSpPlan')), 'desktop: the plan line says 3 files: 1-2, 3-4, 5-6');
    await page.click('[data-a=split]');
    m = await done(page);
    say(/3 files made/.test(m.text) && /good/.test(m.cls), 'desktop: split into 3 files, each checked: ' + m.text);
    await shot(page, 'desktop-3-split.png');
    const z = await dl(page, () => page.click('[data-a=zip]'));
    const names = zipNames(z);
    say(JSON.stringify(names.map((n) => n[0])) === JSON.stringify(['Made-up Set - 01 pages 1-2.pdf', 'Made-up Set - 02 pages 3-4.pdf', 'Made-up Set - 03 pages 5-6.pdf']),
        'pypdf: the .zip holds the 3 parts, named as on the desktop');
    // the words are "MADE-UP SHEET A-n": index 1 is SHEET; check the sheet numbers instead
    const one = await dl(page, () => page.click('#qsSpOut button[data-i="1"]'));
    r = JSON.parse(py(`
import json, sys
from pypdf import PdfReader
print(json.dumps([p.extract_text().split()[2] for p in PdfReader(sys.argv[1]).pages]))`, [one]));
    say(JSON.stringify(r) === '["A-3","A-4"]', 'pypdf: part 2 is sheets A-3 and A-4');

    // at bookmarks
    await page.check('input[value=marks]');
    say(/2 files: pages 1-3, 4-6/.test(await page.textContent('#qsSpPlan')), 'desktop: at bookmarks: 2 files, 1-3 and 4-6');
    await page.click('[data-a=split]');
    m = await done(page);
    say(/2 files made/.test(m.text), 'desktop: split at the 2 bookmarks');
    say(await page.evaluate(() => [...document.querySelectorAll('#qsSpOut li span')].map((s) => s.textContent).join('|')) ===
        'Made-up Set - 01 Architectural.pdf - 3 pages|Made-up Set - 02 Structural.pdf - 3 pages', 'desktop: the parts are named by bookmark');

    // ranges: a bad one is caught before anything runs
    await page.fill('#qsSpRanges', '1-3, 5-2');
    say(/first page comes first/.test(await page.textContent('#qsSpPlan')), 'desktop: a backwards range is caught as typed');
    await page.click('[data-a=split]');
    m = await done(page);
    say(/warn/.test(m.cls), 'desktop: Split with a bad range says so and makes nothing');
    // extract
    await page.fill('#qsSpExtract', '2, 5-6');
    say((await page.textContent('[data-a=split]')) === 'Extract', 'desktop: the button reads Extract');
    const ex = await dl(page, () => page.click('[data-a=split]'));
    r = JSON.parse(py(`
import json, sys
from pypdf import PdfReader
print(json.dumps([p.extract_text().split()[2] for p in PdfReader(sys.argv[1]).pages]))`, [ex]));
    say(JSON.stringify(r) === '["A-2","A-5","A-6"]' && /pages 2, 5-6\.pdf$/.test(ex), 'pypdf: extract made one file with sheets 2, 5, 6');
    await page.click('#qsProtect [data-a=close]');

    // from the Pages window
    await page.click('#qsEditPages');
    await page.waitForSelector('#qsPages [data-a=qssplit]', { timeout: 15000 });
    await page.click('#qsPages [data-a=qssplit]');
    await ready(page);
    say(!(await page.$('#qsPages')) && await page.evaluate(() => document.querySelector('#qsProtect [data-t=split]').classList.contains('on')),
        'desktop: Pages has "Split or extract…", which opens Split');
    await page.click('#qsProtect [data-a=close]');
    say(errs.length === 0, 'desktop: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- someone else's protection ---------------------------------------
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1280, height: 860 } }, WORK + '/Owner Locked.pdf');
    await editing(page);
    await page.click('#qsEditProtect');
    await ready(page);
    say(/protected .*printing allowed; copying, editing not allowed/.test(await page.textContent('#qsProtect .state')),
        'owner-locked: says it is protected and what is allowed');
    await page.click('#qsProtect [data-t=split]');
    say(/Remove Security first/.test(await page.textContent('#qsProtect .body')), 'owner-locked: Split says Remove Security first');
    await page.click('[data-a=split]');
    let m = await done(page);
    say(/Remove Security first/.test(m.text) && /warn/.test(m.cls), 'owner-locked: Split makes nothing');
    await page.click('#qsProtect [data-t=password]');
    await page.fill('#qsPrCur', 'a-guess');
    await page.click('[data-a=unprotect]');
    m = await done(page);
    say(/permissions password/.test(m.text) && /warn/.test(m.cls), 'owner-locked: a wrong permissions password lifts nothing');
    await page.fill('#qsPrOpen', 'mine'); await page.fill('#qsPrOpen2', 'mine');
    await page.fill('#qsPrCur', '');
    await page.click('[data-a=protect]');
    m = await done(page);
    say(/already protected/.test(m.text), 'owner-locked: re-protecting needs its permissions password');
    await shot(page, 'desktop-4-owner-locked.png');
    await page.fill('#qsPrCur', 'their-owner');
    const f = await dl(page, () => page.click('[data-a=unprotect]'));
    m = await done(page);
    const r = read(f);
    say(!r.encrypted && r.pages === 6 && /unlocked\.pdf$/.test(f), 'pypdf: with the owner\'s password, the unlocked copy has no encryption and 6 pages');
    // unlock and keep working: then Split works on it
    await page.fill('#qsPrCur', 'their-owner');
    await page.click('[data-a=unprotect-open]');
    await page.waitForFunction(() => !document.getElementById('qsProtect'), null, { timeout: 60000 });
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 6, null, { timeout: 30000 });
    await page.waitForTimeout(800);
    await editing(page);
    await page.click('#qsEditProtect');
    await ready(page);
    say(/isn't protected/.test(await page.textContent('#qsProtect .state')), 'owner-locked: after "Unlock and keep working" the open PDF is unprotected');
    await page.click('#qsProtect [data-t=split]');
    await page.fill('#qsSpRanges', '1, 2-6');
    await page.click('[data-a=split]');
    m = await done(page);
    say(/2 files made/.test(m.text), 'owner-locked: the unlocked copy splits');
    say(errs.length === 0, 'owner-locked: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- needs a password to open ----------------------------------------
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1280, height: 860 } }, WORK + '/Needs Password.pdf', 'open-me');
    await editing(page);
    await page.click('#qsEditProtect');
    await ready(page);
    say(/needs a password to open/.test(await page.textContent('#qsProtect .state')), 'open-password PDF: says it needs a password to open');
    await page.fill('#qsPrCur', 'open-me');
    await page.click('[data-a=unprotect]');
    let m = await done(page);
    say(/permissions password/.test(m.text) && /warn/.test(m.cls), 'open-password PDF: its open password alone doesn\'t remove the owner\'s limits');
    await page.fill('#qsPrCur', 'owner-me');
    const f = await dl(page, () => page.click('[data-a=unprotect]'));
    const r = read(f);
    say(!r.encrypted && r.pages === 6, 'pypdf: with the permissions password, it is unlocked');
    say(errs.length === 0, 'open-password PDF: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- iPad and iPhone, by touch ----------------------------------------
  for (const [dev, tag] of [['iPad Pro 11 landscape', 'ipad'], ['iPad Mini', 'ipad-mini'], ['iPhone 13', 'iphone'], ['iPhone SE', 'iphone-se']]) {
    const opts = Object.assign({}, devices[dev]);
    if (!SHOTS) opts.deviceScaleFactor = 1;
    const { ctx, page, errs } = await open(browser, opts, SET);
    await editing(page);
    const phone = await page.evaluate(() => document.body.classList.contains('qsPhone'));
    if (phone) {
      await page.tap('#qsMoreBtn');
      await page.waitForSelector('#qsMore [data-qs-protect]', { state: 'visible', timeout: 10000 });
      await shot(page, tag + '-1-more.png');
      await page.tap('#qsMore [data-qs-protect]');
    } else {
      const b = await page.$('#qsEditProtect');
      const box = b && await b.boundingBox();
      say(!!box && box.width >= 44 && box.height >= 44, tag + ': the rail button is finger-sized (' + (box ? Math.round(box.width) + 'x' + Math.round(box.height) : 'none') + ')');
      await shot(page, tag + '-1-rail.png');
      await page.tap('#qsEditProtect');
    }
    await ready(page);
    // every control in the window takes a finger
    const small = await page.evaluate(() => [...document.querySelectorAll('#qsProtect button, #qsProtect input:not([type=checkbox]):not([type=radio]), #qsProtect label.ck')]
      .filter((e) => e.offsetParent).map((e) => e.getBoundingClientRect()).filter((r) => r.height < 44).length);
    say(small === 0, tag + ': every button, box and choice is at least 44 px tall' + (small ? ' (' + small + ' smaller)' : ''));
    const fits = await page.evaluate(() => { const r = document.querySelector('#qsProtect .box').getBoundingClientRect();
      return r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0 && r.bottom <= innerHeight + 1; });
    say(fits, tag + ': the window fits the screen');
    const fontOk = await page.evaluate(() => [...document.querySelectorAll('#qsProtect input[type=password], #qsProtect input[type=text]')]
      .every((i) => parseFloat(getComputedStyle(i).fontSize) >= 16));
    say(fontOk, tag + ': text boxes are 16 px (an iPhone doesn\'t zoom in on them)');
    await page.tap('#qsPrOpen'); await page.keyboard.type('tap-123');
    await page.tap('#qsPrOpen2'); await page.keyboard.type('tap-123');
    await shot(page, tag + '-2-password.png');
    await page.locator('[data-a=protect]').scrollIntoViewIfNeeded();
    const f = await dl(page, () => page.tap('[data-a=protect]'));
    const m = await done(page);
    const r = read(f, 'tap-123');
    say(/good/.test(m.cls) && r.encrypted && r.unlocked > 0 && r.wrong === 0 && r.pages === 6, tag + ': protected by touch; pypdf needs the password, then reads 6 pages');
    await page.tap('#qsProtect [data-t=split]');
    await page.tap('#qsSpRanges'); await page.keyboard.type('1-2, 3-6');
    await page.locator('[data-a=split]').scrollIntoViewIfNeeded();
    await page.tap('[data-a=split]');
    const m2 = await done(page);
    say(/2 files made/.test(m2.text), tag + ': split by touch into 2 files');
    await page.locator('#qsSpOut').scrollIntoViewIfNeeded();
    await shot(page, tag + '-3-split.png');
    const z = await dl(page, () => page.tap('[data-a=zip]'));
    const names = zipNames(z);
    say(names.length === 2 && names[1][1].length === 4, tag + ': the .zip has the 2 parts (2 and 4 pages)');
    say(errs.length === 0, tag + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
