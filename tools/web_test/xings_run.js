// Check Pipe Crossings on QuantiSheet on the web (Dec 29), tried in a real
// (headless) browser with the real Python engine:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/xings_made_up.py WORK
//     node tools/web_test/xings_run.js DIR WORK [desktop|phone]
//
// The made-up profile is opened; PDF Tools > Pages > Check Pipe Crossings
// lists 3 crossings (1 clash, 1 too close, 1 clear) and Mark on Drawing
// clouds the clash and the close call. Each line is a check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = process.argv[3] || '';
const MODE = process.argv[4] || 'desktop';
const SHOTS = '';
const FILE = path.join(WORK, 'Made-up Profile.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8797;
if (!FILE || !fs.existsSync(FILE)) { console.error('give the folder xings_made_up.py wrote'); process.exit(2); }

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
  const ctx = await browser.newContext(MODE === 'phone' ? Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }) : { viewport: { width: 1280, height: 800 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text() + ' ' + JSON.stringify(m.location())); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  const said = [];
  page.on('dialog', (d) => { said.push(d.message()); d.accept(); });
  const shot = async (name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'straighten-' + name + '.png') }); };
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  if (MODE === 'phone') { await page.tap('#qsMoreTools'); await page.waitForTimeout(300); }
  await tap('#qsWebPdf');
  await page.waitForSelector('#qsPdf .tabs', { timeout: 20000 });
  await tap('#qsPdf [data-t=pages]');
  await page.waitForSelector('#qsPdf [data-a=xings]', { timeout: 10000 });
  say(true, 'Pages has Check Pipe Crossings');
  await tap('#qsPdf [data-a=xings]');
  await page.waitForFunction(() => /crossing\(s\)|didn't work/.test(((document.querySelector('#qsPdf .msg') || {}).textContent || '')), null, { timeout: 300000 });
  const msg = await page.evaluate(() => document.querySelector('#qsPdf .msg').textContent);
  say(/^3 crossing\(s\): 1 clash, 1 too close, 1 clear/.test(msg), 'it says what it found: ' + msg);
  say(said.length === 1 && /separation/.test(said[0]), 'it asked for the separation');
  const rows = await page.evaluate(() => [...document.querySelectorAll('#qsPdf .qsXings tr')].slice(1).map((tr) => [...tr.children].map((c) => c.textContent).join(' / ')));
  say(rows.length === 3 && /2\+00 .* clash/.test(rows[0]) && /too close/.test(rows.join('|')), 'the list: ' + rows.join(' | '));
  const fits = await page.evaluate(() => { const bx = document.querySelector('#qsPdf .box').getBoundingClientRect(); return bx.right <= innerWidth + 1 && bx.left >= -1; });
  say(fits, 'the window does not run off the side');
  await page.evaluate(() => document.querySelector('#qsPdf [data-a=xmark]').click());
  await page.waitForFunction(() => /Clouded/.test(((document.querySelector('#qsPdf .msg') || {}).textContent || '')), null, { timeout: 60000 });
  say(/Clouded 2 crossing/.test(await page.evaluate(() => document.querySelector('#qsPdf .msg').textContent)), 'Mark on Drawing clouds the clash and the close call');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
