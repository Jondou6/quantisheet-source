// Base Bid & Alternates, Symbol Letters and Bar Bending (Dec 29, gaps 28
// to 30) in the copy inside the iPhone, iPad and Android apps, tried in a
// real (headless) browser with the real Python engine:
//
//     QS_WEB_TARGET=store python3 tools/build_web_app.py --store-app DIR
//     python3 tools/web_test/parts_made_up.py WORK
//     node tools/web_test/parts_run.js DIR WORK [desktop|phone|ipad] [SHOTS]
//
// Each line is a check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist-store');
const WORK = process.argv[3] || '';
const MODE = process.argv[4] || 'desktop';
const SHOTS = process.argv[5] || '';
const FILE = path.join(WORK, 'Made-up Alternates.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8799;
if (!fs.existsSync(FILE)) { console.error('give the folder parts_made_up.py wrote'); process.exit(2); }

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
  const opts = MODE === 'phone' ? Object.assign({}, devices['iPhone 13'], { acceptDownloads: true })
    : MODE === 'ipad' ? Object.assign({}, devices['iPad Pro 11'], { acceptDownloads: true })
      : { viewport: { width: 1366, height: 900 }, acceptDownloads: true };
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  const tapper = MODE === 'desktop' ? (s) => page.click(s) : (s) => page.tap(s);
  const act = (s) => page.evaluate((x) => document.querySelector(x).click(), s);
  const msg = () => page.evaluate(() => (document.querySelector('#qsAuto .msg') || {}).textContent || '');
  const shows = async (rx, ms) => { try { await page.waitForFunction((s) => new RegExp(s).test((document.querySelector('#qsAuto .msg') || {}).textContent || ''), rx.source, { timeout: ms || 300000 }); return true; } catch (e) { return false; } };
  const shot = async (name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, MODE + '-' + name + '.png') }); };
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 4 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  if (MODE === 'phone') {
    await tapper('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebAuto', { state: 'visible', timeout: 10000 });
    await tapper('#qsWebAuto');
  } else if (MODE === 'ipad') {
    await tapper('#secondaryToolbarToggleButton');
    await page.waitForSelector('#qsAutoMenu', { state: 'visible', timeout: 20000 });
    await tapper('#qsAutoMenu');
  } else {
    await page.waitForSelector('#qsWebAuto', { state: 'visible', timeout: 20000 });
    await page.click('#qsWebAuto');
  }
  await page.waitForSelector('#qsAuto .tabs');
  const tabs = await page.$$eval('#qsAuto .tabs [data-t]', (b) => b.map((x) => x.textContent));
  say(tabs.slice(-4).join('|') === 'Alternates|Symbol Letters|Bar Bending|Bid Lines', 'the four tabs are there: ' + tabs.join(', '));

  // ---- gap 28
  await tapper('#qsAuto [data-t=parts]');
  await page.waitForSelector('#qsAuto [data-a=load]');
  await act('#qsAuto [data-a=load]');
  say(await shows(/Read 3 alternate/, 600000), 'reads the three alternates from the spec page (' + await msg() + ')');
  const alts = await page.$$eval('#qsAuto [data-desc]', (i) => i.map((x) => x.value));
  say(alts.length === 3 && /standing seam/.test(alts[0]) && alts[2] === 'CANOPY AT ENTRY', 'the descriptions: ' + alts.join(' | '));
  await act('#qsAuto [data-a=find]');
  say(await shows(/2 note\(s\) found/), 'finds the canopy note and the deduct sheet (' + await msg() + ')');
  await act('#qsAuto [data-a=apply]');
  say(await shows(/Drew 1 Takeoff Area\(s\) and tagged 1 sheet/), 'draws the canopy area and tags the site plan (' + await msg() + ')');
  await page.waitForTimeout(500);
  const table = await page.evaluate(() => { const t = [...document.querySelectorAll('#qsAuto .body table')].find((x) => /Cost at the estimate/.test(x.textContent)); return t ? [...t.rows].map((r) => [...r.cells].map((c) => c.textContent.trim()).join('/')) : []; });
  say(table.some((r) => /^Light fixture\/ea\/6\/\/4\/3$/.test(r)), 'light fixtures: 6 base, 4 deduct, 3 add: ' + table.join(' | '));
  say(table.some((r) => /\$0\.00\/-\$400\.00\/\$300\.00/.test(r)), 'each alternate priced at the estimate\'s $100 each');
  await shot('1-alternates');
  await act('#qsAuto [data-a=send]');
  say(await shows(/Put 3 alternate\(s\) on the proposal: Alternate 2 \$[\d,.]+, Alternate 3 \$[\d,.]+/), 'prices go to the proposal (' + await msg() + ')');

  // ---- gap 29
  await tapper('#qsAuto [data-t=letters]');
  await act('#qsAuto [data-a=look]');
  await page.waitForSelector('#qsAuto [data-a=move]', { timeout: 300000 });
  const moves = await page.$$eval('#qsAuto .body tr', (r) => r.slice(1).map((x) => x.textContent));
  say(moves.length === 3 && moves.some((m) => /Junction box/.test(m)) && moves.some((m) => /GFCI, weatherproof/.test(m)), 'three moves: ' + moves.join(' | '));
  await shot('2-letters');
  await act('#qsAuto [data-a=move]');
  say(await shows(/Moved 3 count/), 'moves them (' + await msg() + ')');
  const names = await page.evaluate(() => window.QSTakeoff && window.QSTakeoff.items ? window.QSTakeoff.items().map((i) => i.name) : null);
  if (names) say(names.includes('Junction box'), 'the Takeoff column has a Junction box item');

  // ---- gap 30
  await tapper('#qsAuto [data-t=bbs]');
  await page.waitForSelector('#qsAuto [data-a=read]');
  await act('#qsAuto [data-a=read]');
  say(await shows(/Read 1 member/), 'reads beam B1 off the plan (' + await msg() + ')');
  await page.fill('#qsAuto [data-f=length][data-i="0"]', '5.2 m');
  await page.fill('#qsAuto [data-f=count][data-i="0"]', '4');
  await act('#qsAuto [data-a=run]');
  say(await shows(/3 bar mark\(s\), [\d.,]+ kg/), 'works out the schedule (' + await msg() + ')');
  const zones = await page.evaluate(() => { const t = [...document.querySelectorAll('#qsAuto .body table')].find((x) => /Per member/.test(x.textContent)); return t ? [...t.rows].slice(1).map((r) => r.textContent) : []; });
  say(zones.length === 2 && /end zone 1/.test(zones[0]), 'links by zone: ' + zones.join(' | '));
  const fits = await page.evaluate(() => { const b = document.querySelector('#qsAuto .box').getBoundingClientRect(); return b.right <= innerWidth + 1 && b.left >= -1; });
  say(fits, 'the window fits the screen');
  await shot('3-bar-bending');

  // ---- gap 37
  await tapper('#qsAuto [data-t=lines]');
  try { await page.waitForSelector('#qsAuto [data-f=source]', { timeout: 120000 }); } catch (e) { /* said below */ }
  const srcs = await page.$$eval('#qsAuto select[data-f=source]', (s) => s.map((x) => x.value));
  say(srcs.length === 5 && srcs[0] === 'spec' && srcs[2] === 'not ours', 'reads the 5 bid form lines with suggestions: ' + srcs.join(', '));
  await page.selectOption('#qsAuto select[data-r="3"][data-f=source]', 'sub');
  await page.fill('#qsAuto input[data-r="3"][data-f=sub]', 'ABC Fire');
  await act('#qsAuto [data-a=save]');
  say(await shows(/Saved\. 5 line\(s\): 1 by a sub, 4 not tagged or not confirmed/), 'saves the sprinkler line as by a sub (' + await msg() + ')');
  await act('#qsAuto [data-a=confirm]');
  say(await shows(/Saved\. 5 line\(s\): .*1 from spec.*1 not tagged or not confirmed/), 'confirms the suggestions, the sidewalk line stays open (' + await msg() + ')');
  const fits2 = await page.evaluate(() => { const b = document.querySelector('#qsAuto .box').getBoundingClientRect(); return b.right <= innerWidth + 1 && b.left >= -1; });
  say(fits2, 'the window still fits the screen');
  await shot('4-bid-lines');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
