// Read Aloud on QuantiSheet on the web (web-read.js, Dec 10), tried in a
// real (headless) browser:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/read_made_up.py WORK
//     node tools/web_test/read_run.js DIR WORK desktop|phone|tablet
//
// A headless browser has no voice to hear, so the browser's voice is
// stood in for by one that writes down what it was asked to say and
// answers as a voice does. What is checked: the right words are sent to
// the voice in order, the page follows, Pause holds, Stop ends, and a
// page with no words says so. No sound is checked.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = process.argv[3] || '';
const MODE = process.argv[4] || 'desktop';
const SHOTS = '';
const FILE = path.join(WORK, 'Made-up Words.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8798;
if (!WORK || !fs.existsSync(FILE)) { console.error('give a folder; the test writes its made-up PDF there with pdf-lib'); process.exit(2); }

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
  const ctx = await browser.newContext(MODE === 'phone' ? Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }) : MODE === 'tablet' ? Object.assign({}, devices['iPad (gen 7)'], { acceptDownloads: true }) : { viewport: { width: 1280, height: 800 }, acceptDownloads: true });
  await ctx.addInitScript(() => {
    const said = []; let cur = null, held = false;
    class U { constructor(t) { this.text = t; this.rate = 1; } }
    const done = () => { const u = cur; cur = null; if (u && u.onend) u.onend({}); };
    window.SpeechSynthesisUtterance = U;
    Object.defineProperty(window, 'speechSynthesis', { configurable: true, value: {
      speaking: false,
      getVoices: () => [{ name: 'Made-up Voice', lang: 'en-US' }],
      speak(u) { if (!u.text) return; said.push({ text: u.text, rate: u.rate, voice: u.voice ? u.voice.name : '' }); cur = u; this.speaking = true;
        setTimeout(() => { if (cur === u && !held) { this.speaking = false; done(); } }, 60); },
      pause() { held = true; }, resume() { held = false; if (cur) setTimeout(() => { this.speaking = false; done(); }, 60); },
      cancel() { cur = null; held = false; this.speaking = false; } } });
    window.__said = said;
  });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  const said = [];
  page.on('dialog', (d) => { said.push(d.message()); d.accept(); });
  const shot = async (name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'straighten-' + name + '.png') }); };
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  const js = (fn, a) => page.evaluate(fn, a);
  const tap = (sel) => MODE === 'desktop' ? page.click(sel) : page.tap(sel);
  if (MODE === 'phone') { await page.tap('#qsMoreTools'); await page.waitForTimeout(300); }
  if (MODE === 'tablet') await js(() => document.getElementById('qsWebPdf').click()); else await tap('#qsWebPdf');   // (an iPad reaches PDF Tools from its >> menu)
  await page.waitForSelector('#qsPdf .tabs', { timeout: 20000 });
  await tap('#qsPdf [data-t=pages]');
  await page.waitForSelector('#qsPdf [data-a=read]', { timeout: 10000 });
  await tap('#qsPdf [data-a=read]');
  await page.waitForSelector('#qsRead');
  say(await js(() => !document.getElementById('qsPdf')), 'PDF Tools > Pages > Read Aloud closes PDF Tools and shows the reading bar');
  const fit = await js(() => { const r = document.getElementById('qsRead').getBoundingClientRect();
    const small = [...document.querySelectorAll('#qsRead button, #qsRead select')].filter((x) => x.getBoundingClientRect().height < 43.5).length;
    const bot = document.getElementById('qsBottomBar'); const bt = bot && bot.offsetParent ? bot.getBoundingClientRect().top : innerHeight;
    return [r.left >= -1 && r.right <= innerWidth + 1 && r.bottom <= Math.min(innerHeight, bt) + 1, small, Math.round(r.bottom), Math.round(bt)]; });
  say(fit[0] && fit[1] === 0, 'the bar fits the screen, above the bottom tools, and its controls are finger-sized (bottom ' + fit[2] + ' of ' + fit[3] + ')');
  await tap('#qsRead [data-a=page]');
  await page.waitForFunction(() => /Finished reading/.test(document.querySelector('#qsRead .msg').textContent), null, { timeout: 20000 });
  const heard = await js(() => window.__said.map((x) => x.text));
  say(heard.length === 3 && heard[0] === "GENERAL NOTES:" && /^Verify all dimensions in the field\.$/.test(heard[1]) && /^Patch and repair/.test(heard[2]),
      'This Page sends the page\'s words to the voice, a sentence at a time: ' + heard.join(' | '));
  // a voice and a speed are used and kept
  await js(() => { const v = document.querySelector('#qsRead select'); v.value = 'Made-up Voice'; v.dispatchEvent(new Event('change'));
    const r = document.querySelector('#qsRead [data-a=rate]'); r.value = '1.25'; r.dispatchEvent(new Event('change')); window.__said.length = 0; });
  await tap('#qsRead [data-a=end]');
  await page.waitForFunction(() => window.__said.length >= 2, null, { timeout: 20000 });
  await tap('#qsRead [data-a=pause]');
  await page.waitForTimeout(500);
  const held = await js(() => window.__said.length);
  await page.waitForTimeout(500);
  say(await js(() => window.__said.length) === held && await js(() => document.querySelector('#qsRead [data-a=pause]').textContent) === 'Resume',
      'Pause holds the reading (' + held + ' pieces said, then no more) and the button says Resume');
  await tap('#qsRead [data-a=pause]');
  await page.waitForFunction(() => /Finished reading/.test(document.querySelector('#qsRead .msg').textContent), null, { timeout: 20000 });
  const all = await js(() => window.__said);
  say(all.length === 4 && all[3].text === 'Second sheet of words here.' && all.every((x) => x.rate === 1.25 && x.voice === 'Made-up Voice'),
      'To the End reads on through the next pages, with the voice and speed picked: ' + all.map((x) => x.text).slice(3).join(' | '));
  say(await js(() => window.PDFViewerApplication.page) === 3, 'the page being read is shown (page 3 at the end; page 2 has no words)');
  // Stop
  await js(() => { window.PDFViewerApplication.page = 1; window.__said.length = 0; });
  await tap('#qsRead [data-a=end]');
  await page.waitForFunction(() => window.__said.length >= 1, null, { timeout: 20000 });
  await tap('#qsRead [data-a=stop]');
  const n1 = await js(() => window.__said.length);
  await page.waitForTimeout(500);
  say(await js(() => window.__said.length) === n1 && await js(() => /Stopped/.test(document.querySelector('#qsRead .msg').textContent)) && !(await js(() => window.QSRead.reading())),
      'Stop ends it');
  // a page with no words
  await js(() => { window.PDFViewerApplication.page = 2; });
  await page.waitForTimeout(300);
  await tap('#qsRead [data-a=page]');
  await page.waitForFunction(() => /no words to read on page 2/.test(document.querySelector('#qsRead .msg').textContent), null, { timeout: 20000 });
  say(await js(() => /Make Searchable/.test(document.querySelector('#qsRead .msg').textContent)), 'a page with no words says so and points to Make Searchable');
  // still there after a reload
  await tap('#qsRead [data-a=close]');
  say(await js(() => !document.getElementById('qsRead')), 'Close puts the bar away');
  say(await js(() => { const p = JSON.parse(localStorage.getItem('qs-read-aloud')); return p.voice === 'Made-up Voice' && p.rate === 1.25; }), 'the voice and speed are kept on the device');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
