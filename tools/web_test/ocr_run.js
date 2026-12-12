// Make Searchable (OCR) on QuantiSheet on the web (web-ocr.js), tried in a
// real (headless) browser on a desktop by mouse, and on an iPad and an
// iPhone by touch:
//
//     QS_PYODIDE=... QS_OCR=... python3 tools/build_web_app.py DIR
//     node tools/web_test/ocr_run.js DIR [SHOTS_DIR] [REAL_SCAN.pdf]
//
// Needs the Pyodide and OCR files in the build, and python3 with PyMuPDF,
// Pillow, pypdf and pypdfium2. What was saved is read back by pypdf (text)
// and drawn by pypdfium2 (pixels): neither shares code with PyMuPDF, PDF.js
// or Tesseract, so a file only the app thinks is right fails here.
// REAL_SCAN (optional): a real scanned PDF whose last page has no text.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { spawnSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const REAL = process.argv[4] ? path.resolve(process.argv[4]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-ocr-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.gz': 'application/gzip', '.txt': 'text/plain' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8783, URL = 'http://127.0.0.1:' + PORT + '/';

function py(code, args) {
  const r = spawnSync('python3', ['-I', '-c', code, ...(args || [])], { encoding: 'utf8', maxBuffer: 1 << 26 });
  if (r.status) throw new Error(r.stderr);
  return r.stdout.trim();
}
const made = spawnSync('python3', ['-I', path.join(__dirname, 'ocr_made_up.py'), WORK], { encoding: 'utf8' });
if (made.status) throw new Error(made.stderr);
const SET = path.join(WORK, 'Made-up Scans.pdf');

// what independent readers see: pypdf's text and /QSOCR, pypdfium2's pixels
function read(file, orig) {
  return JSON.parse(py(`
import json, sys
from pypdf import PdfReader
import pypdfium2 as pdfium
a, b = sys.argv[1], sys.argv[2]
r = PdfReader(a)
o = PdfReader(b)
out = {"pages": len(r.pages), "text": [], "same_text": [], "marked": [], "same_look": []}
for i, p in enumerate(r.pages):
    t = p.extract_text() or ""
    out["text"].append(t)
    out["same_text"].append(t == (o.pages[i].extract_text() or ""))
    out["marked"].append("/QSOCR" in p)
da, db = pdfium.PdfDocument(a), pdfium.PdfDocument(b)
for i in range(len(da)):
    x = da[i].render(scale=0.6).to_pil().convert("L").tobytes()
    y = db[i].render(scale=0.6).to_pil().convert("L").tobytes()
    out["same_look"].append(x == y)
print(json.dumps(out))
`, [file, orig]));
}
// where PyMuPDF finds a word on a page, as shown (rotation applied)
function where(file, page, word) {
  return JSON.parse(py(`
import json, sys, fitz
d = fitz.open(sys.argv[1]); p = d[int(sys.argv[2])]
print(json.dumps({"rect": [tuple(r * p.rotation_matrix) for r in p.search_for(sys.argv[3])], "shown": tuple(p.rect)}))
`, [file, String(page), word]));
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

async function open(browser, opts, file, pages) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = [], outside = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  // nothing may leave this machine: every request is to the build itself
  page.on('request', (q) => { const u = q.url(); if (!/^(http:\/\/127\.0\.0\.1:\d+\/|blob:|data:)/.test(u)) outside.push(u); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), pages, { timeout: 30000 });
  await page.waitForTimeout(800);
  return { ctx, page, errs, outside };
}
async function planShown(page) {
  await page.waitForSelector('#qsOcr [data-a=go], #qsOcr .state.bad, #qsOcr .body p', { timeout: 240000 });
}
async function finished(page) {
  await page.waitForSelector('#qsOcr [data-a=done]', { timeout: 900000 });
  return page.evaluate(() => ({ body: document.querySelector('#qsOcr .body').innerText,
                                msg: document.querySelector('#qsOcr .msg').innerText }));
}
async function dl(page, act) {
  const [d] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), act()]);
  const f = path.join(WORK, d.suggestedFilename());
  await d.saveAs(f);
  return f;
}
async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, name) });
}
async function found(page, query) {          // the viewer's own Find
  return page.evaluate((q) => new Promise((res) => {
    const app = window.PDFViewerApplication;
    let last = 0;
    const on = (e) => { last = (e.matchesCount && e.matchesCount.total) || 0; };
    app.eventBus.on('updatefindmatchescount', on);
    app.eventBus.dispatch('find', { source: window, type: '', query: q, caseSensitive: false, entireWord: false,
                                    highlightAll: true, findPrevious: false, matchDiacritics: false });
    setTimeout(() => { app.eventBus.off('updatefindmatchescount', on); res(last); }, 4000);
  }), query);
}
async function goPage(page, n) {
  await page.evaluate((k) => { window.PDFViewerApplication.page = k; }, n);
  await page.waitForTimeout(1200);
}
async function tapTargets(page, sel) {       // buttons in the window under 44 px
  return page.evaluate((s) => [...document.querySelectorAll(s)].filter((b) => b.offsetParent)
    .map((b) => b.getBoundingClientRect()).filter((r) => r.height < 43.5).length, sel);
}

(async () => {
  const browser = await chromium.launch();

  // ---- desktop, mouse -------------------------------------------------------
  {
    const { ctx, page, errs, outside } = await open(browser, { viewport: { width: 1280, height: 860 }, deviceScaleFactor: SHOTS ? 2 : 1 }, SET, 7);
    await page.click('#secondaryToolbarToggle');
    say(await page.isVisible('#qsOcrMenu'), 'desktop: Make Searchable (OCR) is in the >> menu');
    await page.click('#qsOcrMenu');
    await planShown(page);
    const plan = await page.textContent('#qsOcr .state');
    say(/7 pages/.test(plan) && /1 page has its own text/.test(plan) && /3 scanned pages with no text: 2-3, 7/.test(plan.replace(/\s+/g, ' ')),
        'desktop: the plan names the 3 scans (2-3, 7): ' + plan.replace(/\s+/g, ' ').slice(0, 220));
    say(/like a photo/.test(plan) && /4\./.test(plan) && /blank: 5/.test(plan) && /few typed words.*6/.test(plan.replace(/\s+/g, ' ')),
        'desktop: the photo (4), the blank page (5) and the stamped scan (6) are named');
    say(await page.inputValue('#qsOcrPages') === '2-3, 6-7', 'desktop: the pages box holds 2-3, 6-7');
    await shot(page, 'desktop-1-plan.png');
    // a bad page entry is caught before anything runs
    await page.fill('#qsOcrPages', '2, 9');
    await page.click('#qsOcr [data-a=go]');
    say(/isn't in pages 1-7/.test(await page.textContent('#qsOcr .msg')), 'desktop: a page past the end is caught');
    await page.check('input[name=qsOcrWhich][value=all]');
    const t0 = Date.now();
    await page.click('#qsOcr [data-a=go]');
    await page.waitForSelector('#qsOcr .prog:not([hidden])', { timeout: 10000 });
    await page.waitForFunction(() => /Page \d/.test((document.querySelector('#qsOcrStep') || {}).textContent || ''), null, { timeout: 120000 });
    await shot(page, 'desktop-2-reading.png');
    const res = await finished(page);
    const secs = Math.round((Date.now() - t0) / 1000);
    await shot(page, 'desktop-3-done.png');
    say(/3 pages made searchable: 2-3, 6 /.test(res.body), 'desktop: 3 pages made searchable (2-3, 6) in ' + secs + ' s: ' + res.body.split('\n')[0].slice(0, 200));
    say(/unsure fragments found on 7/.test(res.body) && /still can't be searched/.test(res.body), 'desktop: page 7 (scribbles) is reported as not read, nothing added');
    say(/Checked/.test(res.msg), 'desktop: says what was checked: ' + res.msg);
    const f = await dl(page, () => page.click('#qsOcr [data-a=save]'));
    say(/Made-up Scans - searchable\.pdf$/.test(f), 'desktop: saved as "Made-up Scans - searchable.pdf"');
    const r = read(f, SET);
    say(r.pages === 7, 'pypdf: 7 pages');
    say(r.same_text[0] && r.same_text[3] && r.same_text[4] && r.same_text[6], 'pypdf: pages 1, 4, 5 and 7 read exactly as before');
    say(r.same_look.every(Boolean), 'pypdfium2: every page draws exactly as before (the OCR text is invisible)');
    const t2 = r.text[1].replace(/\s+/g, ' ');
    say(/ADDENDUM ?NO\. 3/.test(t2) && /4000/.test(t2) && /January/.test(t2) && /insurance/i.test(t2) &&
        t2.indexOf('ADDENDUM') < t2.indexOf('4000') && t2.indexOf('4000') < t2.indexOf('insurance'),
        'pypdf: page 2 reads "ADDENDUM NO. 3", "4000", "January", "insurance", top to bottom: ' + t2.slice(0, 160));
    const t3 = r.text[2].replace(/\s+/g, ' ');
    say(/WATER MAIN/.test(t3) && /C-101/.test(t3), 'pypdf: the turned sheet (page 3) reads "WATER MAIN", "C-101": ' + t3.slice(0, 100));
    const t6 = r.text[5].replace(/\s+/g, ' ');
    say(/galvanized anchor/i.test(t6) && (t6.match(/RECEIVED/g) || []).length === 1,
        'pypdf: page 6 gets its scanned words, and the typed stamp isn\'t doubled: ' + t6.slice(0, 120));
    say(JSON.stringify(r.marked) === JSON.stringify([false, true, true, false, false, true, false]), 'pypdf: /QSOCR marks pages 2, 3 and 6 only');
    const w = where(f, 2, 'WATER');
    const [sx0, sy0, sx1, sy1] = w.shown;
    say(w.rect.length === 1 && w.rect[0][0] >= sx0 && w.rect[0][2] <= sx1 && w.rect[0][1] >= sy0 && w.rect[0][3] <= sy1 &&
        (w.rect[0][2] - w.rect[0][0]) > (w.rect[0][3] - w.rect[0][1]),
        'page 3 (/Rotate 90): "WATER" is on the page as shown, reading across: ' + JSON.stringify(w.rect.map((x) => x.map(Math.round))));
    // the open PDF is the searchable one now
    say(await found(page, 'ADDENDUM') >= 1 && await found(page, 'WATER MAIN') >= 1, 'desktop: Find finds "ADDENDUM" and "WATER MAIN" on the scans');
    await page.click('#qsOcr [data-a=done]');
    await goPage(page, 2);
    say(await page.isVisible('.page[data-page-number="2"] .qsOcrChip'), 'desktop: page 2 shows "Text read by OCR"');
    await shot(page, 'desktop-4-page-marked.png');
    await goPage(page, 1);
    say(!(await page.$('.page[data-page-number="1"] .qsOcrChip')), 'desktop: page 1 (its own text) has no OCR mark');
    // asked again: the read pages are known
    await page.click('#secondaryToolbarToggle');
    await page.click('#qsOcrMenu');
    await planShown(page);
    const again = (await page.textContent('#qsOcr .state')).replace(/\s+/g, ' ');
    say(/3 pages were read by OCR before \(2-3, 6\)/.test(again), 'desktop: asked again, pages 2-3 and 6 are "read by OCR before"');
    await page.click('#qsOcr [data-a=close]');
    // an edit and Save PDF keep the OCR text and its mark (pdf-lib writes it)
    const kept = await page.evaluate(async () => {
      const bytes = await window.PDFViewerApplication.pdfDocument.getData();
      const d = await window.PDFLib.PDFDocument.load(bytes);
      d.getPage(1).drawRectangle({ x: 20, y: 20, width: 30, height: 10 });
      return Array.from(await d.save({ useObjectStreams: false }));
    });
    const ef = path.join(WORK, 'edited-after-ocr.pdf');
    fs.writeFileSync(ef, Buffer.from(kept));
    const er = read(ef, f);
    say(er.marked[1] && /ADDENDUM/.test(er.text[1]), 'pdf-lib: an edit after OCR keeps page 2\'s words and its mark');
    say(outside.length === 0, 'desktop: nothing was fetched from outside the build' + (outside.length ? ': ' + outside.slice(0, 3) : ''));
    say(errs.length === 0, 'desktop: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- iPad, touch ------------------------------------------------------------
  {
    const file = REAL || SET;
    const n = REAL ? Number(py('import fitz,sys; print(len(fitz.open(sys.argv[1])))', [REAL])) : 7;
    const { ctx, page, errs, outside } = await open(browser, devices['iPad Pro 11'], file, n);
    await page.tap('#secondaryToolbarToggle');
    say(await page.isVisible('#qsOcrMenu'), 'iPad: Make Searchable (OCR) is in the >> menu');
    const mh = await page.evaluate(() => document.getElementById('qsOcrMenu').getBoundingClientRect().height);
    say(mh >= 44, 'iPad: the menu row is ' + Math.round(mh) + ' px tall');
    await shot(page, 'ipad-1-menu.png');
    await page.tap('#qsOcrMenu');
    await planShown(page);
    say(await tapTargets(page, '#qsOcr button.b, #qsOcr label.ck') === 0, 'iPad: every button and choice is at least 44 px');
    await shot(page, 'ipad-2-plan.png');
    await page.tap('#qsOcr [data-a=go]');
    const res = await finished(page);
    await shot(page, 'ipad-3-done.png');
    say(/made searchable/.test(res.body), 'iPad: ' + res.body.split('\n')[0].slice(0, 160));
    const f = await dl(page, () => page.tap('#qsOcr [data-a=save]'));
    const r = read(f, file);
    say(r.same_look.every(Boolean), 'iPad, pypdfium2: every page draws as before');
    if (REAL) {
      const last = r.text[n - 1].replace(/\s+/g, ' ');
      say(/Consensus|President|December/.test(last), 'iPad, real scan: the last page now has words (' + last.length + ' characters): ' +
          last.replace(/[A-Z][a-z]+ [A-Z]'?[A-Z][a-z]+/g, '…').slice(0, 100));
      say(r.same_text.slice(0, n - 1).every(Boolean), 'iPad, real scan: the pages that had text read exactly as before');
    }
    await page.tap('#qsOcr [data-a=done]');
    await goPage(page, REAL ? n : 2);
    say(await page.isVisible('.page[data-page-number="' + (REAL ? n : 2) + '"] .qsOcrChip'), 'iPad: the read page shows "Text read by OCR"');
    await shot(page, 'ipad-4-page-marked.png');
    say(outside.length === 0, 'iPad: nothing fetched from outside the build');
    say(errs.length === 0, 'iPad: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- iPhone, touch -----------------------------------------------------------
  for (const name of ['iPhone 13', 'iPhone SE']) {
    const { ctx, page, errs, outside } = await open(browser, devices[name], SET, 7);
    await page.waitForSelector('#qsMoreBtn', { timeout: 10000 });
    await page.tap('#qsMoreBtn');
    await page.waitForSelector('#qsMore [data-qs-ocr]', { state: 'visible', timeout: 5000 });
    say(true, name + ': Make Searchable (OCR) is in the More sheet');
    if (name === 'iPhone 13') await shot(page, 'iphone-1-more.png');
    await page.tap('#qsMore [data-qs-ocr]');
    await planShown(page);
    const fits = await page.evaluate(() => {
      const b = document.querySelector('#qsOcr .box').getBoundingClientRect();
      return b.left >= 0 && b.right <= innerWidth + 1 && b.top >= 0 && b.bottom <= innerHeight + 1;
    });
    say(fits, name + ': the window fits the screen');
    say(await tapTargets(page, '#qsOcr button.b, #qsOcr label.ck') === 0, name + ': every button and choice is at least 44 px');
    say(await page.evaluate(() => parseFloat(getComputedStyle(document.getElementById('qsOcrPages')).fontSize)) >= 16,
        name + ': the pages box has 16 px text (no zoom when tapped)');
    if (name === 'iPhone 13') await shot(page, 'iphone-2-plan.png');
    if (name === 'iPhone SE') {             // just one page, typed
      await page.tap('#qsOcrPages');
      await page.fill('#qsOcrPages', '2');
    }
    await page.tap('#qsOcr [data-a=go]');
    const res = await finished(page);
    if (name === 'iPhone 13') await shot(page, 'iphone-3-done.png');
    const want = name === 'iPhone SE' ? /1 page made searchable: 2\b/ : /3 pages made searchable: 2-3, 6/;
    say(want.test(res.body), name + ': ' + res.body.split('\n')[0].slice(0, 160));
    await page.tap('#qsOcr [data-a=done]');
    await goPage(page, 2);
    say(await page.isVisible('.page[data-page-number="2"] .qsOcrChip'), name + ': page 2 shows "Text read by OCR"');
    if (name === 'iPhone 13') await shot(page, 'iphone-4-page-marked.png');
    say(outside.length === 0, name + ': nothing fetched from outside the build');
    say(errs.length === 0, name + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(2); });
