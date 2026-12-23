// Coverage Map and Second Check on QuantiSheet on the web (Dec 22): Bid Tools
// > Coverage shows each sheet tinted by status with its takeoff shaded; sheets are marked reviewed and second-checked,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/coverage_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// A made-up two-page drawing (see rfipin_run.js): page 1 with a slab, page 2 empty;
// Dana reviews page 1, Dana can't check it, Lee can.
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
const PORT = 8799;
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
  const ctx = await browser.newContext(MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  if (MODE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1200);
  await page.evaluate(() => window.QSTakeoff.load({ scales: [{ page: 0, all: true, ppu: 10, unit: 'ft', name: 'made up' }],
    marks: [{ page: 0, type: 'area', pts: [[200, 300], [800, 300], [800, 900], [200, 900]], group: 'Slab' }] }));
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  await page.evaluate(() => window.QSBid.open('cov'));
  await page.waitForSelector('#qsBid .cov .sh', { timeout: 240000 });
  const sheets = () => page.$$eval('#qsBid .cov .sh', (s) => s.map((x) => ({ c: x.className.replace('sh ', '').replace(' sel', ''), t: x.querySelector('.cap').textContent, bx: x.querySelectorAll('.bx').length })));
  let s = await sheets();
  say(s.length === 2 && s[0].c === 'amber' && s[0].bx === 1 && s[1].c === 'red' && s[1].bx === 0 && /\d+% covered/.test(s[0].t),
      MODE + ': two sheets, the first amber with its slab shaded, the second red (' + JSON.stringify(s.map((x) => x.c + ' ' + x.t.slice(0, 30))) + ')');
  await page.waitForFunction(() => { const c = document.querySelector('#qsBid .cov canvas'); return c && c.width > 50; }, null, { timeout: 30000 });
  say(true, MODE + ': the sheets show as pictures');
  // Dana reviews sheet 1
  await page.fill('#qsBid .top .who', 'Dana');
  await page.dispatchEvent('#qsBid .top .who', 'change');
  await tap('#qsBid .cov .sh[data-p="0"] .cap');
  await tap('#qsBid .top [data-a=rev]');
  await page.waitForFunction(() => { const e = document.querySelector('#qsBid .cov .sh[data-p="0"]'); return e && e.classList.contains('green'); }, null, { timeout: 240000 });
  s = await sheets();
  say(/reviewed by Dana/.test(s[0].t), MODE + ': Mark Reviewed turns it green (' + s[0].t.slice(0, 60) + ')');
  // the second check required: Dana can't check her own sheet, Lee can
  await page.check('#qsBid .top .need');
  await page.waitForFunction(() => { const e = document.querySelector('#qsBid .cov .sh[data-p="0"]'); return e && e.classList.contains('amber'); }, null, { timeout: 240000 });
  say(/Second check is required: 1 reviewed/.test(await page.textContent('#qsBid .msg')), MODE + ': with the second check required it waits for one (' + (await page.textContent('#qsBid .msg')).slice(0, 90) + ')');
  if (!(await page.evaluate(() => document.querySelector('#qsBid .cov .sh[data-p="0"]').classList.contains('sel')))) await tap('#qsBid .cov .sh[data-p="0"] .cap');
  await tap('#qsBid .top [data-a=chk]');
  await page.waitForFunction(() => /someone else/.test(document.querySelector('#qsBid .msg').textContent), null, { timeout: 240000 });
  say(true, MODE + ': Dana can\'t give her own sheet its second check');
  await page.fill('#qsBid .top .who', 'Lee');
  await page.dispatchEvent('#qsBid .top .who', 'change');
  await tap('#qsBid .top [data-a=chk]');
  await page.waitForFunction(() => { const e = document.querySelector('#qsBid .cov .sh[data-p="0"]'); return e && e.classList.contains('green'); }, null, { timeout: 240000 });
  s = await sheets();
  say(/checked by Lee/.test(s[0].t) && /✓✓/.test(s[0].t), MODE + ': Lee\'s second check turns it green (' + s[0].t.slice(0, 80) + ')');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  // Pre-bid sees the review
  await page.evaluate(() => window.QSBid.showTab('prebid'));
  await page.waitForFunction(() => /not reviewed|Ready to lock/.test(document.querySelector('#qsBid .msg').textContent + document.querySelector('#qsBid .body').textContent), null, { timeout: 240000 });
  const pre = await page.textContent('#qsBid .body');
  say(/A2\.1 not reviewed/.test(pre) && !/A1\.1 not reviewed/.test(pre), MODE + ': Pre-bid lists only the unreviewed sheet (' + pre.replace(/\s+/g, ' ').slice(0, 90) + ')');
  await page.evaluate(() => { const c = document.querySelector('#qsBid .tabs .x'); if (c) c.click(); });
  await page.evaluate(() => window.QSBid.open('cov'));
  await page.uncheck('#qsBid .top .need').catch(() => {});
  await page.waitForTimeout(1500);
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
