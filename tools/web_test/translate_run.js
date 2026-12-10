// Translate Document on QuantiSheet on the web (web-translate.js), tried in
// a real (headless) browser on a desktop by mouse, and on an iPad and an
// iPhone by touch:
//
//     python3 tools/fetch_translate_models.py
//     QS_PYODIDE=... python3 tools/build_web_app.py DIR
//     node tools/web_test/translate_run.js DIR [SHOTS_DIR] [REAL.pdf]
//
// Needs the Pyodide and translation files in the build, and python3 with
// PyMuPDF and pypdf. The words really are translated here, by the engine
// in the build (English to Spanish). What was saved is read back by pypdf,
// which shares no code with PyMuPDF or PDF.js.
// REAL (optional): a real PDF; its first two pages are translated too.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { spawnSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const REAL = process.argv[4] ? path.resolve(process.argv[4]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-translate-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.gz': 'application/gzip', '.txt': 'text/plain' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8787, URL = 'http://127.0.0.1:' + PORT + '/';
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

function py(code, args) {
  const r = spawnSync('python3', ['-I', '-c', code, ...(args || [])], { encoding: 'utf8', maxBuffer: 1 << 26 });
  if (r.status) throw new Error(r.stderr);
  return r.stdout.trim();
}

// a made-up two-page spec: a heading, a paragraph, a list, a table with
// ruled lines, a dimension and a sheet number, and a markup note
py(`
import fitz, sys
d = fitz.open()
p = d.new_page()
p.insert_text((72, 80), "SECTION 09 29 00 - GYPSUM BOARD", fontsize=13)
p.insert_textbox(fitz.Rect(72, 100, 420, 170), "The Contractor shall furnish all labor, materials and equipment needed to complete the work shown on the drawings. This page is made up for a test.", fontsize=10)
p.insert_text((72, 200), "A.  Install gypsum board on metal studs.", fontsize=10)
p.insert_text((72, 214), "B.  Tape and finish all joints.", fontsize=10)
p.insert_text((72, 270), "Item", fontsize=10); p.insert_text((300, 270), "Quantity", fontsize=10)
p.insert_text((72, 290), "Gypsum board", fontsize=10); p.insert_text((300, 290), "1,250 SF", fontsize=10)
p.draw_rect(fitz.Rect(60, 256, 500, 298)); p.draw_line((60, 276), (500, 276))
p.insert_text((72, 340), "3'-6\\"", fontsize=10); p.insert_text((72, 360), "A-501", fontsize=10)
p.add_text_annot((440, 100), "a made-up markup note")
q = d.new_page()
q.insert_text((72, 80), "Bids are due at the office of the Owner.", fontsize=11)
d.save(sys.argv[1] + "/Made-up Spec.pdf")
`, [WORK]);
const SPEC = path.join(WORK, 'Made-up Spec.pdf');

function read(file) {
  return JSON.parse(py(`
import json, sys
from pypdf import PdfReader
r = PdfReader(sys.argv[1])
out = {"pages": len(r.pages), "text": [" ".join((p.extract_text() or "").split()) for p in r.pages],
       "notes": [str(a.get_object().get("/Contents", "")) for p in r.pages for a in (p.get("/Annots") or [])]}
print(json.dumps(out))
`, [file]));
}
function drawings(file) {
  return Number(py(`
import fitz, sys
print(len(fitz.open(sys.argv[1])[0].get_drawings()))
`, [file]).split('\n').pop());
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
  const errs = [], asked = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|translate:/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('request', (q) => { if (!q.url().startsWith(URL) && !/^(data|blob):/.test(q.url())) asked.push(q.url()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), pages, { timeout: 30000 });
  await page.waitForTimeout(1200);
  return { ctx, page, errs, asked };
}
async function finished(page) {
  await page.waitForFunction(() => {
    const m = document.querySelector('#qsTranslate .msg');
    return m && (m.classList.contains('good') || m.classList.contains('warn'));
  }, null, { timeout: 600000 });
  return page.evaluate(() => { const m = document.querySelector('#qsTranslate .msg'); return { text: m.textContent, cls: m.className }; });
}
async function translate(page, tap, name) {
  const act = tap ? (s) => page.tap(s) : (s) => page.click(s);
  const [d] = await Promise.all([page.waitForEvent('download', { timeout: 600000 }), act('#qsTranslate [data-a=go]')]);
  const to = path.join(WORK, name);
  await d.saveAs(to);
  return { file: to, name: d.suggestedFilename(), msg: await finished(page) };
}
function checkSpec(got, who) {
  const r = read(got.file);
  const t = r.text[0];
  say(got.name === 'Made-up Spec (Spanish).pdf', who + ': saved as "' + got.name + '"');
  say(r.pages === 2, who + ': the copy has both pages');
  say(/SECCI[ÓO]N 09 29 00/.test(t) && /YESO/i.test(t), who + ': the heading is in Spanish with its number kept: ' + t.slice(0, 60));
  say(/Contratista/.test(t) && !/The Contractor shall/.test(t), who + ': the paragraph is in Spanish and the English is gone');
  say(t.includes("3'-6\"") && t.includes('A-501') && t.includes('1,250 SF'), who + ': the dimension, sheet number and quantity are untouched');
  say(/A\.\s/.test(t) && /B\.\s/.test(t), who + ': the list letters are kept');
  say(r.notes.includes('a made-up markup note'), who + ': the markup note is still there');
  say(drawings(got.file) === drawings(SPEC), who + ': the table lines are all still there');
  say(/[Tt]raducci[óo]n/.test(t), who + ': each page is marked as a machine translation');
  say(/Las ofertas|ofertas/i.test(r.text[1]), who + ': page 2 is translated too: ' + r.text[1].slice(0, 70));
  say(/good/.test(got.msg.cls) && /Translated \d+ pieces/.test(got.msg.text) && /unchanged/.test(got.msg.text),
    who + ': it says what it did: ' + got.msg.text.split('\n')[0]);
}

(async () => {
  const browser = await chromium.launch();
  try {
    // ---- a computer, by mouse: the >> menu ------------------------------
    let s = await open(browser, { viewport: { width: 1280, height: 860 } }, SPEC, 2);
    let page = s.page;
    await page.click('#secondaryToolbarToggleButton');
    await page.waitForSelector('#qsTranslateMenu', { state: 'visible', timeout: 15000 });
    say(await page.evaluate(() => !!document.querySelector('#qsTranslateMenu .qsMenuIcon, #qsTranslateMenu svg')),
      'desktop: the menu row has its own icon');
    await page.click('#qsTranslateMenu');
    await page.waitForSelector('#qsTranslate [data-a=to] option', { state: 'attached', timeout: 15000 });
    const picks = await page.evaluate(() => ({
      from: document.querySelector('#qsTranslate [data-a=from]').value,
      to: document.querySelector('#qsTranslate [data-a=to]').value,
      langs: [...document.querySelectorAll('#qsTranslate [data-a=to] option')].map((o) => o.textContent) }));
    say(picks.from === 'en' && picks.to === 'es', 'desktop: it starts on English into Spanish (' + picks.langs.join(', ') + ')');
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'web-desktop-1-window.png') });
    let got = await translate(page, false, 'desktop.pdf');
    checkSpec(got, 'desktop');
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'web-desktop-2-done.png') });
    // the same two languages: nothing to translate into itself
    await page.selectOption('#qsTranslate [data-a=to]', 'en');
    say(await page.evaluate(() => document.querySelector('#qsTranslate [data-a=go]').disabled), 'desktop: English into English can\'t be started');
    // one page only
    await page.selectOption('#qsTranslate [data-a=to]', 'es');
    await page.check('#qsTranslate input[value=some]');
    await page.fill('#qsTranslate [data-a=pages]', '2');
    got = await translate(page, false, 'desktop-p2.pdf');
    let r = read(got.file);
    say(/The Contractor shall/.test(r.text[0]) && /ofertas/i.test(r.text[1]), 'desktop: "Pages 2" translates page 2 and leaves page 1');
    await page.fill('#qsTranslate [data-a=pages]', '9');
    await page.click('#qsTranslate [data-a=go]');
    let m = await finished(page);
    say(/warn/.test(m.cls) && /between 1 and 2/.test(m.text), 'desktop: a page that isn\'t there is refused: ' + m.text);
    say(s.errs.length === 0, 'desktop: no page errors ' + s.errs.join(' | '));
    say(s.asked.length === 0, 'desktop: nothing was asked of another site ' + s.asked.slice(0, 3).join(' '));
    // the open PDF is unchanged
    say(await page.evaluate(async () => {
      const tc = await (await window.PDFViewerApplication.pdfDocument.getPage(1)).getTextContent();
      return tc.items.map((i) => i.str).join(' ').includes('The Contractor shall');
    }), 'desktop: the PDF open in the viewer is still the original');
    await s.ctx.close();

    // ---- a real document, when one is given ------------------------------
    if (REAL) {
      const n = Number(py('import fitz, sys\nprint(fitz.open(sys.argv[1]).page_count)', [REAL]).split('\n').pop());
      s = await open(browser, { viewport: { width: 1280, height: 860 } }, REAL, n);
      page = s.page;
      await page.click('#secondaryToolbarToggleButton');
      await page.click('#qsTranslateMenu');
      await page.waitForSelector('#qsTranslate [data-a=to] option', { state: 'attached', timeout: 15000 });
      await page.check('#qsTranslate input[value=some]');
      await page.fill('#qsTranslate [data-a=pages]', process.env.QS_REAL_PAGES || '1-2');
      const t0 = Date.now();
      got = await translate(page, false, 'real.pdf');
      r = read(got.file);
      say(r.pages === n && /good/.test(got.msg.cls), 'real document: translated in ' + Math.round((Date.now() - t0) / 1000) + ' s: ' +
        got.msg.text.split('\n').join(' / '));
      if (SHOTS) fs.copyFileSync(got.file, path.join(SHOTS, 'real-translated.pdf'));
      say(s.errs.length === 0, 'real document: no page errors ' + s.errs.join(' | '));
      await s.ctx.close();
    }

    // ---- an iPad, by touch: the >> menu ----------------------------------
    s = await open(browser, Object.assign({}, devices['iPad (gen 7)']), SPEC, 2);
    page = s.page;
    await page.tap('#secondaryToolbarToggleButton');
    await page.waitForSelector('#qsTranslateMenu', { state: 'visible', timeout: 15000 });
    const row = await page.evaluate(() => { const b = document.getElementById('qsTranslateMenu').getBoundingClientRect(); return Math.round(b.height); });
    say(row >= 40, 'iPad: the menu row is finger-sized (' + row + ' px)');
    await page.tap('#qsTranslateMenu');
    await page.waitForSelector('#qsTranslate [data-a=to] option', { state: 'attached', timeout: 15000 });
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'web-ipad-1-window.png') });
    got = await translate(page, true, 'ipad.pdf');
    checkSpec(got, 'iPad');
    say(s.errs.length === 0, 'iPad: no page errors ' + s.errs.join(' | '));
    await s.ctx.close();

    // ---- an iPhone, by touch: More tools ---------------------------------
    s = await open(browser, Object.assign({}, devices['iPhone 13']), SPEC, 2);
    page = s.page;
    await page.waitForSelector('#qsWebTranslate', { state: 'attached', timeout: 20000 });
    await page.tap('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebTranslate', { state: 'visible', timeout: 10000 });
    const tall = await page.evaluate(() => Math.round(document.getElementById('qsWebTranslate').getBoundingClientRect().height));
    say(tall >= 44, 'iPhone: Translate is in More tools, finger-sized (' + tall + ' px)');
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'web-iphone-1-more-tools.png') });
    await page.tap('#qsWebTranslate');
    await page.waitForSelector('#qsTranslate [data-a=to] option', { state: 'attached', timeout: 15000 });
    const fits = await page.evaluate(() => {
      const b = document.querySelector('#qsTranslate .box').getBoundingClientRect();
      const go = document.querySelector('#qsTranslate [data-a=go]').getBoundingClientRect();
      return b.width <= window.innerWidth + 1 && go.bottom <= window.innerHeight && go.height >= 44;
    });
    say(fits, 'iPhone: the window fits the screen and its button can be reached');
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'web-iphone-2-window.png') });
    got = await translate(page, true, 'iphone.pdf');
    checkSpec(got, 'iPhone');
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'web-iphone-3-done.png') });
    say(s.errs.length === 0, 'iPhone: no page errors ' + s.errs.join(' | '));
    await s.ctx.close();
  } catch (e) {
    say(false, 'the run stopped: ' + (e && e.stack || e));
  } finally {
    await browser.close();
    srv.close();
  }
  console.log(fails ? fails + ' FAILED' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
