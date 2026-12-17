// Text & Scans in PDF Tools (Find and Replace, Enhance Scans, Read Aloud) on
// QuantiSheet on the web, in a real (headless) browser with the real Python
// engine, at desktop, phone, iPad and Android sizes:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/textscan_run.js DIR
//
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-textscan-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
let nextPrompt = null, promptAnswers = [];
const PORT = 8784, URL = 'http://127.0.0.1:' + PORT + '/';

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

const pages = (page) => page.evaluate(() => window.PDFViewerApplication.pagesCount);
const msg = (page) => page.evaluate(() => (document.querySelector('#qsPdf .msg') || {}).textContent || '');
async function shows(page, re, ms) {
  await page.waitForFunction((src) => {
    const m = document.querySelector('#qsPdf .msg'), b = document.querySelector('#qsPdf .body');
    return new RegExp(src).test(((m && m.textContent) || '') + ' ' + ((b && b.textContent) || ''));
  }, re.source, { timeout: ms || 180000 });
}

async function open(browser, opts, file, n) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (d) => {
    if (d.type() !== 'prompt') return d.accept();
    const a = promptAnswers.length ? promptAnswers.shift() : nextPrompt;
    nextPrompt = null;
    return d.accept(a != null ? a : (d.defaultValue() || 'Made-up'));
  });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), n, { timeout: 30000 });
  await page.waitForTimeout(800);
  return { ctx, page, errs };
}


// a scanned page, 5 degrees crooked with specks, made by the desktop's own
// OpenCV (python3 with opencv-python, as the desktop tests use)
function scanPng() {
  const out = WORK + '/scan.png';
  require('child_process').execFileSync('python3', ['-c', [
    'import numpy as np, cv2, sys',
    'img = np.full((1100, 850), 230, np.uint8)',
    'for i in range(18): cv2.putText(img, "LINE %02d OF THE SCANNED SPEC" % i, (60, 80 + i * 55), cv2.FONT_HERSHEY_SIMPLEX, 0.9, 20, 2)',
    'img = cv2.warpAffine(img, cv2.getRotationMatrix2D((425, 550), 5, 1), (850, 1100), borderValue=230)',
    'rng = np.random.default_rng(1)',
    'for _ in range(300): img[rng.integers(0, 1100), rng.integers(0, 850)] = 0',
    'cv2.imwrite(sys.argv[1], img)'].join('\n'), out]);
  return fs.readFileSync(out);
}

async function made() {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  let p = d.addPage([612, 792]);
  p.drawText('Bids due December 18, 2026 at 2 PM.', { x: 72, y: 700, size: 14, font: f });
  p.drawText('Walk-through on site at 10 AM.', { x: 72, y: 670, size: 14, font: f });
  d.addPage([612, 792]).drawText('Questions by December 18, 2026 to the architect.', { x: 72, y: 700, size: 14, font: f });
  const img = await d.embedPng(scanPng());
  d.addPage([612, 792]).drawImage(img, { x: 0, y: 0, width: 612, height: 792 });
  return Buffer.from(await d.save());
}
const pageText = (page, n) => page.evaluate((n) => window.PDFViewerApplication.pdfDocument.getPage(n).then((p) => p.getTextContent())
  .then((t) => t.items.map((i) => i.str).join(' ')), n);
// the device's voice, recorded instead of spoken
const VOICE = () => {
  window.__said = [];
  const sp = { speaking: false, paused: false, cancel() {}, pause() { this.paused = true; }, resume() { this.paused = false; },
    speak(u) { window.__said.push(u.text); setTimeout(() => u.onend && u.onend(), 5); } };
  Object.defineProperty(window, 'speechSynthesis', { value: sp, configurable: true });
  window.SpeechSynthesisUtterance = function (t) { this.text = t; };
};

async function textTab(page) {
  await page.evaluate(() => window.QSPdfTools.open('text'));
  await page.waitForSelector('#qsPdf [data-k=find]', { timeout: 10000 });
}

(async () => {
  const FILE = WORK + '/Made-up Bid Set.pdf';
  fs.writeFileSync(FILE, await made());
  const browser = await chromium.launch();
  const sizes = [['desktop', { viewport: { width: 1366, height: 768 } }], ['phone', devices['iPhone 13']],
    ['iPad', devices['iPad (gen 7)']], ['Android', devices['Pixel 7']]];
  for (const [name, opts] of sizes) {
    const full = name === 'desktop';
    const { ctx, page, errs } = await open(browser, opts, FILE, 3);
    await page.addInitScript(VOICE); await page.evaluate(VOICE);
    await textTab(page);
    const tabs = await page.$$eval('#qsPdf .tabs [data-t]', (t) => t.map((x) => x.textContent));
    say(tabs.includes('Text & Scans'), name + ': a Text & Scans tab in PDF Tools ' + JSON.stringify(tabs));
    if (!full) {
      const small = await page.$$eval('#qsPdf .top button, #qsPdf .body button', (bs) => bs.filter((b) => b.offsetParent && b.getBoundingClientRect().height < 40).length);
      say(small === 0, name + ': every button is at least 40px tall');
    }
    // Find and Replace
    await page.fill('#qsPdf [data-k=find]', 'December 18, 2026');
    await page.fill('#qsPdf [data-k=rep]', 'January 8, 2027');
    await page.click('#qsPdf [data-a=find]');
    await shows(page, /2 match/);
    say((await page.$$('#qsPdf [data-h]')).length === 2, name + ': find lists both matches with their pages');
    // leave the one on page 2 alone
    await page.$$eval('#qsPdf [data-h]', (cs) => { cs[1].checked = false; });
    await page.click('#qsPdf [data-a=some]');
    await shows(page, /Replaced 1 match/);
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 3, null, { timeout: 30000 });
    const p1 = await pageText(page, 1), p2 = await pageText(page, 2);
    say(/January 8, 2027/.test(p1) && !/December 18/.test(p1), name + ': the ticked one is replaced on page 1 (' + p1.slice(0, 50) + ')');
    say(/Walk-through on site/.test(p1), name + ': the rest of the page is untouched');
    say(/December 18, 2026/.test(p2), name + ': the unticked one on page 2 is left alone');
    if (full) {
      // Enhance Scans: the crooked scan on page 3 is straightened
      await page.evaluate(() => { window.PDFViewerApplication.page = 3; });
      await textTab(page);
      await page.click('#qsPdf .top [data-a=scan]');
      await page.click('#qsPdf [data-a=one]');
      await shows(page, /Enhanced 1 page|No scanned/, 400000);
      say(/Enhanced 1 page\(s\), straightened 1/.test(await msg(page)), name + ': Enhance Scans straightens the scanned page (' + await msg(page) + ')');
      await page.click('#qsPdf .top [data-a=scan]');
      await page.evaluate(() => { window.PDFViewerApplication.page = 1; });
      await page.waitForTimeout(500);
      await page.click('#qsPdf [data-a=one]');
      await shows(page, /No scanned pages/, 60000);
      say(true, name + ': a page that is not a scan is left alone');
    }
    // Read Aloud
    await page.evaluate(() => { window.PDFViewerApplication.page = 1; });
    await page.click('#qsPdf .top [data-a=read]');
    await page.click('#qsPdf [data-a=page]');
    await shows(page, /Reading page 1/);
    const said = await page.evaluate(() => window.__said.join(' '));
    say(/^Bids due January 8, 2027.*Walk-through/.test(said), name + ': Read This Page reads page 1 top to bottom (' + said.slice(0, 60) + ')');
    if (full) {
      await page.evaluate(() => { window.__said = []; });
      await page.click('#qsPdf [data-a=end]');
      await page.waitForFunction(() => /No more words/.test(document.querySelector('#qsPdf .msg').textContent) ||
        window.__said.some((t) => /architect/.test(t)), null, { timeout: 20000 });
      say(await page.evaluate(() => window.__said.some((t) => /architect/.test(t))), name + ': Read to the End goes on to page 2');
    }
    say(errs.length === 0, name + ': no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
