// Redaction that keeps the page as text, and Search & Redact, in a real
// (headless) browser - at desktop size with a mouse, as an iPhone and as
// an iPad by touch:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/redact_run.js DIR
//
// Needs the PDF engine in the build (the Pyodide files) and, for the made-up
// PDFs and for reading the saved files with readers that had no part in
// writing them, Python with PyMuPDF (and pypdf / pdfminer.six if present).
// Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { execFileSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-redact-test-'));
const PY = process.env.QS_PYTHON || 'python3';
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };

// made-up PDFs (nothing real): a price sheet with a rotated second page,
// and the same sheet locked by its owner
const MAKE = String.raw`
import sys, fitz
def sheet(d, rot):
    p = d.new_page(width=612, height=792)
    p.insert_text((72, 100), "UNIT PRICE 48250 DOLLARS", fontsize=12)
    p.insert_text((72, 130), "KEEP THIS LINE VISIBLE", fontsize=12)
    p.insert_text((72, 160), "Call 555-123-4567 or bob@example.com", fontsize=12)
    p.insert_text((72, 190), "SSN 123-45-6789", fontsize=12)
    if rot:
        p.set_rotation(rot)
d = fitz.open()
sheet(d, 0); sheet(d, 90)
d.save(sys.argv[1])
d.save(sys.argv[2], encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner-only", user_pw="",
       permissions=fitz.PDF_PERM_PRINT)
`;
// the saved file, read by every reader there is (none of them the browser)
const READ = String.raw`
import sys, json, fitz
p = sys.argv[1]
d = fitz.open(p)
out = {"pages": d.page_count, "rot": [pg.rotation for pg in d],
       "images": sum(len(pg.get_images()) for pg in d),
       "mupdf": "".join(pg.get_text() for pg in d)}
try:
    from pypdf import PdfReader
    out["pypdf"] = "".join(pg.extract_text() or "" for pg in PdfReader(p).pages)
except ImportError:
    pass
try:
    from pdfminer.high_level import extract_text
    out["pdfminer"] = extract_text(p)
except ImportError:
    pass
raw = open(p, "rb").read()
out["raw"] = [w for w in ("48250", "555-123-4567", "123-45-6789", "bob@example.com") if w.encode() in raw]
print(json.dumps(out))
`;
const read = (p) => JSON.parse(execFileSync(PY, ['-c', READ, p]).toString());
const flat = (t) => String(t || '').replace(/\s+/g, '');

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
const URL0 = () => `http://127.0.0.1:${srv.address().port}/`;

async function open(ctx, file, pages) {
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|save:/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = [];
  page.on('request', (q) => { const u = q.url();
    if (!u.startsWith(URL0()) && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto(URL0());
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), pages, { timeout: 20000 });
  await page.waitForTimeout(600);
  return { page, errs, asked };
}

const tell = (page) => page.evaluate(() => (document.getElementById('qsWebTell') || {}).textContent || '');

// Save PDF: the download, or null (and what the screen said) if none came
async function save(page, button, wait) {
  const before = await tell(page);
  const dl = page.waitForEvent('download', { timeout: wait || 120000 }).catch(() => null);
  if (button.tap) await page.tap(button.sel); else await page.click(button.sel);
  const got = await dl;
  await page.waitForTimeout(400);
  const t = await tell(page);
  if (!got) return { file: null, tell: t };
  const file = path.join(WORK, (button.name || 'saved') + '.pdf');
  fs.writeFileSync(file, fs.readFileSync(await got.path()));
  return { file, tell: t, before };
}

function checkSaved(file, label, gone, kept) {
  const r = read(file);
  for (const reader of ['mupdf', 'pypdf', 'pdfminer']) {
    if (!(reader in r)) continue;
    const t = flat(r[reader]);
    const left = gone.filter((w) => t.includes(flat(w)));
    say(!left.length, label + ': ' + reader + ' (a reader that had no part in it) finds none of the redacted words' +
        (left.length ? ' - found ' + left.join(', ') : ''));
  }
  say(!r.raw.length, label + ': none of them anywhere in the raw file' + (r.raw.length ? ' - ' + r.raw.join(', ') : ''));
  const t = flat(r.mupdf), missing = kept.filter((w) => !t.includes(flat(w)));
  say(!missing.length && r.images === 0, label + ': the rest of the page is still text (no picture): ' +
      (missing.length ? 'missing ' + missing.join(', ') : 'ok'));
  return r;
}

(async () => {
  const PLAN = path.join(WORK, 'Made-up Price Sheet.pdf'), LOCKED = path.join(WORK, 'Made-up Locked Sheet.pdf');
  execFileSync(PY, ['-c', MAKE, PLAN, LOCKED]);
  const browser = await chromium.launch();

  // ---- 1) desktop: a drawn box and Search & Redact, page 2 turned 90° -----
  {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
    const { page, errs, asked } = await open(ctx, PLAN, 2);
    if (!(await page.isVisible('#qsEditBar'))) await page.click('#qsWebEdit');
    say(await page.isVisible('#qsEditFindRedact'), 'desktop: Find & Redact sits on the edit bar beside Redact');
    // a Redact box dragged over the price on page 1
    const at = (pg, x, y) => page.evaluate(([pg, x, y]) => {
      const pv = window.PDFViewerApplication.pdfViewer.getPageView(pg);
      pv.div.scrollIntoView({ block: 'nearest' });
      const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
      const [a, b] = pv.viewport.convertToViewportPoint(x, y);
      return [r.left + a, r.top + b];
    }, [pg, x, y]);
    await page.click('#qsEditBar [data-edit=redact]');
    const a = await at(0, 140, 706), b = await at(0, 180, 686);
    await page.mouse.move(a[0], a[1]); await page.mouse.down();
    for (let k = 1; k <= 6; k++) await page.mouse.move(a[0] + (b[0] - a[0]) * k / 6, a[1] + (b[1] - a[1]) * k / 6);
    await page.mouse.up();
    say(await page.evaluate(() => window.QSEdit.edits.shapes.filter((s) => s.kind === 'redact').length) === 1,
        'desktop: a Redact box drawn over the price');
    // Search & Redact: phone numbers, then the SSN by regular expression
    await page.click('#qsEditFindRedact');
    await page.waitForSelector('#qsRedact:not([hidden])');
    await page.selectOption('#qsRedactKind', 'Phone numbers');
    say(await page.isDisabled('#qsRedactText'), 'desktop: a pattern needs no text (the box greys out)');
    await page.click('#qsRedact [data-a=find]');
    await page.waitForFunction(() => /match|No matches|isn't|couldn't/.test(document.getElementById('qsRedactResult').textContent),
      null, { timeout: 120000 });
    const res1 = await page.textContent('#qsRedactResult');
    say(/^2 matches on 2 pages/.test(res1), 'desktop: phone numbers found on both pages (one turned 90°): ' + res1);
    await page.click('#qsRedact [data-a=mark]');
    await page.click('#qsEditFindRedact');
    await page.selectOption('#qsRedactKind', 'Regular expression');
    await page.fill('#qsRedactText', '\\d{3}-\\d{2}-\\d{4}');
    await page.press('#qsRedactText', 'Enter');
    await page.waitForFunction(() => /match/.test(document.getElementById('qsRedactResult').textContent), null, { timeout: 30000 });
    say(/^2 matches/.test(await page.textContent('#qsRedactResult')), 'desktop: a regular expression finds the SSNs');
    await page.click('#qsRedact [data-a=mark]');
    // a bad regular expression says so, and marks nothing
    await page.click('#qsEditFindRedact');
    await page.fill('#qsRedactText', '([');
    await page.click('#qsRedact [data-a=find]');
    await page.waitForFunction(() => document.getElementById('qsRedactResult').classList.contains('bad'), null, { timeout: 30000 });
    say(/isn't valid/.test(await page.textContent('#qsRedactResult')) && await page.isDisabled('#qsRedact [data-a=mark]'),
        'desktop: a bad regular expression is explained, nothing to mark');
    await page.click('#qsRedact [data-a=cancel]');
    const boxes = await page.evaluate(() => window.QSEdit.edits.shapes.filter((s) => s.kind === 'redact')
      .map((s) => [s.page, Math.round(s.x1), Math.round(s.y1)]));
    say(boxes.length === 5, 'desktop: every match marked with a Redact box, shown before saving: ' + JSON.stringify(boxes));
    await page.screenshot({ path: WORK + '/1-desktop-marked.png' });

    // the engine says done but changed nothing: the second reader catches it
    await page.evaluate(() => {
      const real = window.QSPy.call;
      window.__realCall = real;
      window.QSPy.call = async (name, args, files) => {
        const got = await real(name, args, files);
        if (name !== 'redact_apply') return got;
        // the untouched PDF where the redacted one should be, and no words
        // reported for the second reader to look for
        const py = await window.QSPy.ready();
        py.FS.writeFile(args.out, files[args.path]);
        return Object.assign({}, got, { words: [] });
      };
    });
    let s = await save(page, { sel: '#qsWebSavePdf', name: 'faked' }, 60000);
    say(!s.file && /Nothing was saved/.test(s.tell) && /second PDF reader/.test(s.tell),
        'desktop: an engine that only says "done" is caught by the second reader - nothing saved: ' + s.tell);
    await page.evaluate(() => { window.QSPy.call = window.__realCall; });

    s = await save(page, { sel: '#qsWebSavePdf', name: 'desktop' });
    say(!!s.file, 'desktop: Save PDF downloads the redacted PDF');
    if (s.file) {
      // (the price was boxed on page 1 only: page 2 keeps its own)
      const r = checkSaved(s.file, 'desktop', ['555-123-4567', '123-45-6789'],
                           ['UNIT PRICE', 'DOLLARS', 'KEEP THIS LINE VISIBLE', 'bob@example.com']);
      say(r.pages === 2 && r.rot[1] === 90, 'desktop: 2 pages, page 2 still turned 90°: ' + JSON.stringify(r.rot));
      say(flat(r.mupdf).split('48250').length === 2, 'desktop: the boxed price is gone from page 1, page 2 keeps its own');
      say(/removed for good and checked twice/.test(s.tell), 'desktop: the screen says what was proven: ' + s.tell);
    }
    say(!asked.length, 'desktop: nothing was asked of any other site: ' + (asked.slice(0, 3).join(' ') || 'none'));
    say(!errs.length, 'desktop: no page errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  // ---- 2) a PDF locked by its owner: refused, nothing saved --------------
  {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
    const { page } = await open(ctx, LOCKED, 2);
    if (!(await page.isVisible('#qsEditBar'))) await page.click('#qsWebEdit');
    await page.click('#qsEditFindRedact');
    await page.fill('#qsRedactText', '48250');
    await page.click('#qsRedact [data-a=find]');
    await page.waitForFunction(() => document.getElementById('qsRedactResult').classList.contains('bad') ||
      /match/.test(document.getElementById('qsRedactResult').textContent), null, { timeout: 120000 });
    say(/locked/.test(await page.textContent('#qsRedactResult')), 'locked PDF: Search & Redact says it is locked: ' +
        await page.textContent('#qsRedactResult'));
    await page.click('#qsRedact [data-a=cancel]');
    await page.evaluate(() => window.QSEdit.addRedactions([{ page: 0, rect: [140, 686, 180, 706] }]));
    const s = await save(page, { sel: '#qsWebSavePdf', name: 'locked' }, 20000);
    say(!s.file && /locked/.test(s.tell) && /Nothing was saved/.test(s.tell),
        'locked PDF: Save PDF with a redaction saves nothing and says why: ' + s.tell);
    await ctx.close();
  }

  // ---- 3) iPhone, by touch ------------------------------------------------
  {
    const ctx = await browser.newContext(Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }));
    const { page, errs } = await open(ctx, PLAN, 2);
    if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await page.tap('#qsWebEdit');
    await page.waitForTimeout(300);
    const btn = await page.evaluate(() => {
      const b = document.getElementById('qsEditFindRedact');
      if (!b) return null;
      const r = b.getBoundingClientRect();
      return { w: r.width, h: r.height, inView: r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && r.top >= 0,
               icon: !!b.querySelector('svg'), name: b.textContent.trim() };
    });
    say(btn && btn.inView && btn.w >= 44 && btn.h >= 44 && btn.icon,
        'iPhone: Find & Redact is on the edit bar, an icon with its name, finger-sized and in view: ' + JSON.stringify(btn));
    await page.tap('#qsEditFindRedact');
    await page.waitForSelector('#qsRedact:not([hidden])');
    const sheet = await page.evaluate(() => {
      const r = document.querySelector('#qsRedact .box').getBoundingClientRect();
      const small = [...document.querySelectorAll('#qsRedact button, #qsRedact select, #qsRedact input[type=text]')]
        .filter((x) => x.getBoundingClientRect().height < 40).map((x) => x.textContent || x.id);
      return { bottom: Math.round(innerHeight - r.bottom), full: r.width >= innerWidth - 1, small };
    });
    say(sheet.bottom === 0 && sheet.full && !sheet.small.length,
        'iPhone: Search & Redact opens as a full-width sheet from the bottom, every control finger-sized: ' + JSON.stringify(sheet));
    await page.selectOption('#qsRedactKind', 'Email addresses');
    await page.tap('#qsRedact [data-a=find]');
    await page.waitForFunction(() => /match/.test(document.getElementById('qsRedactResult').textContent), null, { timeout: 120000 });
    say(/^2 matches on 2 pages/.test(await page.textContent('#qsRedactResult')), 'iPhone: emails found by touch');
    await page.screenshot({ path: WORK + '/3-iphone-search.png' });
    await page.tap('#qsRedact [data-a=mark]');
    await page.waitForTimeout(300);
    await page.screenshot({ path: WORK + '/3-iphone-marked.png' });
    const s = await save(page, { sel: '#qsEditSavePdf', tap: true, name: 'iphone' });
    say(!!s.file, 'iPhone: Save PDF (tapped) downloads the redacted PDF');
    if (s.file) checkSaved(s.file, 'iPhone', ['bob@example.com'], ['UNIT PRICE 48250', 'Call 555-123-4567 or', 'KEEP THIS LINE']);
    await page.screenshot({ path: WORK + '/3-iphone-saved.png' });
    say(!errs.length, 'iPhone: no page errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  // ---- 4) iPad, by touch --------------------------------------------------
  {
    const ctx = await browser.newContext(Object.assign({}, devices['iPad Pro 11 landscape'], { acceptDownloads: true }));
    const { page, errs } = await open(ctx, PLAN, 2);
    if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await page.tap('#qsWebEdit');
    await page.waitForTimeout(400);
    const btn = await page.evaluate(() => {
      const b = document.getElementById('qsEditFindRedact');
      if (!b || !b.offsetParent) return null;
      const r = b.getBoundingClientRect();
      return { w: Math.round(r.width), h: Math.round(r.height), icon: !!b.querySelector('svg') };
    });
    say(btn && btn.h >= 44 && btn.icon, 'iPad: Find & Redact on the tool rail, finger-sized: ' + JSON.stringify(btn));
    await page.tap('#qsEditFindRedact');
    await page.waitForSelector('#qsRedact:not([hidden])');
    await page.fill('#qsRedactText', '48250');
    await page.tap('#qsRedact [data-a=find]');
    await page.waitForFunction(() => /match/.test(document.getElementById('qsRedactResult').textContent), null, { timeout: 120000 });
    await page.tap('#qsRedact [data-a=mark]');
    await page.screenshot({ path: WORK + '/4-ipad-marked.png' });
    const s = await save(page, { sel: '#qsWebSavePdf', tap: true, name: 'ipad' });
    say(!!s.file, 'iPad: Save PDF (tapped) downloads the redacted PDF');
    if (s.file) checkSaved(s.file, 'iPad', ['48250'], ['UNIT PRICE', 'DOLLARS', '555-123-4567', 'bob@example.com']);
    say(!errs.length, 'iPad: no page errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  await browser.close();
  srv.close();
  console.log('files in ' + WORK);
  console.log(bad ? bad + ' FAILED' : 'all ok');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL ' + (e && e.stack || e)); process.exit(1); });
