// Drawing Color on QuantiSheet on the web (Dec 23): the >> menu (on a phone, More tools)
// picks Full Color, Grey or Faded Grey; the PDF page goes grey on screen, the takeoff layer
// keeps its colours, and the choice is kept on the device. In a real (headless) browser at
// a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/tone_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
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
const PORT = 8820;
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
  const ctx = await browser.newContext(Object.assign({}, MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } }));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  const load = async () => {
    await page.goto('http://127.0.0.1:' + PORT + '/');
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    if (MODE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
    await page.setInputFiles('#fileInput', FILE);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount > 0 &&
      document.querySelector('.page .canvasWrapper canvas'), null, { timeout: 30000 });
    await page.waitForTimeout(800);
  };
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  const filt = () => page.evaluate(() => getComputedStyle(document.querySelector('.page .canvasWrapper canvas')).filter);
  await load();
  say(await filt() === 'none', MODE + ': opens in full colour');
  const sel = MODE === 'phone' ? '#qsTonePhone select' : '#qsToneMenu select';
  if (MODE === 'phone') { await tap('#qsMoreTools'); await page.waitForSelector('#qsToolSheet:not([hidden]) ' + sel, { state: 'visible', timeout: 10000 }); }
  else { await tap('#secondaryToolbarToggle'); await page.waitForSelector(sel, { state: 'visible', timeout: 10000 }); }
  const opts = await page.$$eval(sel + ' option', (o) => o.map((x) => x.textContent));
  say(opts.join('|') === 'Full Color|Grey|Faded Grey', MODE + ': Drawing Color offers ' + opts.join(', '));
  if (SHOTS) await page.screenshot({ path: SHOTS.replace(/\.png$/, '-menu.png') });
  await page.selectOption(sel, 'grey');
  say(/grayscale\(1\)/.test(await filt()), MODE + ': Grey greys the page: ' + await filt());
  const over = await page.evaluate(() => [...document.querySelectorAll('.page svg, .page .annotationEditorLayer')].map((e) => getComputedStyle(e).filter));
  say(over.every((f) => f === 'none'), MODE + ': the takeoff and editing layers keep their colours (' + over.length + ')');
  await page.selectOption(sel, 'faded');
  say(/grayscale\(1\) opacity\(0?\.45\)/.test(await filt()), MODE + ': Faded Grey: ' + await filt());
  await page.keyboard.press('Escape');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  await load();
  say(/opacity/.test(await filt()), MODE + ': the choice is kept after a reload');
  await page.evaluate(() => window.QSTone.set('color'));
  say(await filt() === 'none', MODE + ': Full Color puts it back');
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
