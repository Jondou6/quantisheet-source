// Buy Quantities on QuantiSheet on the web (Dec 22): sheets, boxes or rolls
// to order from a takeoff item, its size of one and waste, saved in the job and shown in the Estimate,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/buyqty_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// A made-up two-page drawing (see rfipin_run.js): a 30 x 30 ft Drywall area,
// 900 sq ft; 32 sq ft sheets with 10% waste: buy 31 sheets.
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
const PORT = 8797;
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
    marks: [{ page: 0, type: 'area', pts: [[100, 100], [400, 100], [400, 400], [100, 400]], group: 'Drywall' }] }));
  // the Estimate window's More tools list has it
  await page.evaluate(() => window.QSEstimate.open());
  await page.waitForSelector('#qsEst [data-x=more]', { timeout: 60000 });
  say(await page.evaluate(() => !!document.querySelector("#qsEst [data-x=more] option[value=buyqty]")), MODE + ': Buy Quantities is in the Estimate window\'s More tools');
  await page.selectOption('#qsEst [data-x=more]', 'buyqty');
  await page.waitForSelector('#qsCalc[data-dialog=buyqty] .rows table', { timeout: 240000 });
  const cells = () => page.$$eval('#qsCalc .rows table tr', (trs) => trs.map((t) => [...t.children].map((c) => { const i = c.querySelector('input'); return i ? i.value : c.textContent.trim(); })));
  let t = await cells();
  say(t.length === 2 && t[1][0] === 'Drywall' && /^900\.00 sq ft$/.test(t[1][1]), MODE + ': the window lists Drywall, 900 sq ft (' + JSON.stringify(t[1]) + ')');
  const put = async (col, v) => {
    const sel = "#qsCalc .rows table tr[data-i='0'] input[data-k$=':0:" + col + "']";
    await page.fill(sel, v);
    await page.evaluate((s) => document.querySelector(s).dispatchEvent(new Event('change')), sel);
    await page.waitForTimeout(600);
    await page.waitForFunction(() => !document.querySelector('#qsCalc.busy'), null, { timeout: 60000 }).catch(() => {});
  };
  await put(2, '32'); await put(3, 'sheets'); await put(4, '10');
  await page.waitForFunction(() => /31 sheets/.test((document.querySelector("#qsCalc .rows table tr[data-i='0']") || {}).textContent || ''), null, { timeout: 60000 }).catch(() => {});
  t = await cells();
  say(t[1][5] === '31 sheets', MODE + ': 900 sq ft in 32 sq ft sheets with 10% waste is 31 sheets (' + t[1][5] + ')');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  await page.click('#qsCalc .rows button:text-is("Save")');
  await page.waitForFunction(() => !document.querySelector('#qsCalc[data-dialog=buyqty]') || /closed|Saved/.test((document.querySelector('#qsCalc .msg') || {}).textContent || ''), null, { timeout: 120000 });
  // kept in the job, and the Estimate shows it
  await page.waitForTimeout(800);
  await page.evaluate(() => { const c = document.querySelector('#qsCalc [data-x=close]'); if (c) c.click(); });
  await page.evaluate(() => window.QSEstimate.open());
  await page.waitForFunction(() => /buy 31 sheets/.test((document.querySelector('#qsEst tbody') || {}).textContent || ''), null, { timeout: 120000 }).catch(() => {});
  const est = await page.textContent('#qsEst tbody').catch(() => '');
  say(/Drywall\s*buy 31 sheets/.test(est), MODE + ': the Estimate shows "buy 31 sheets" under Drywall (' + est.replace(/\s+/g, ' ').slice(0, 80) + ')');
  const inJob = await page.evaluate(async () => {
    const got = await window.QSJobs.jobBytes(window.PDFViewerApplication);
    const doc = await window.PDFLib.PDFDocument.load(got.bytes, { ignoreEncryption: true });
    return Object.keys((await (await window.pdfjsLib.getDocument({ data: got.bytes }).promise).getAttachments()) || {});
  }).catch((e) => ['error ' + e]);
  say(inJob.includes('quantisheet_buy.json'), MODE + ': the rule is saved in the job (' + inJob.join(', ') + ')');
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
