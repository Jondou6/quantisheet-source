// Auto Takeoff (Auto Scale, Count Symbol, rooms / walls / doors, Trade
// Takeoff, AI Takeoff) on QuantiSheet on the web, tried in a real
// (headless) browser with the real Python engine:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/auto_made_up.py /tmp/auto-set.pdf --no-scale
//     node tools/web_test/auto_run.js DIR /tmp/auto-set.pdf [SHOTS_DIR]
//
// The set is made up (tools/web_test/auto_made_up.py): four sheets with
// known answers. Desktop size first, then an iPad and a phone.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = path.resolve(process.argv[3] || '/tmp/auto-set.pdf');
const SHOTS = process.argv[4] ? path.resolve(process.argv[4]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8793, URL = 'http://127.0.0.1:' + PORT + '/';
const PPF = 18;

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

const msg = (page) => page.evaluate(() => (document.querySelector('#qsAuto .msg') || {}).textContent || '');
async function shows(page, re, ms) {
  try {
    await page.waitForFunction((src) => {
      const m = document.querySelector('#qsAuto .msg');
      return new RegExp(src).test((m && m.textContent) || '');
    }, re.source, { timeout: ms || 240000 });
    return true;
  } catch (e) {
    console.log('     (waited for ' + re + '; the window says: ' + (await msg(page)) + ')');
    return false;
  }
}
const idle = (page) => page.waitForFunction(() => { const b = document.querySelector('#qsAuto'); return b && !b.classList.contains('busy'); }, null, { timeout: 600000 });
const shot = async (page, name) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name + '.png') }); } };
const marks = (page) => page.evaluate(() => window.QSTakeoff.marksFull().map((m) => ({ page: m.page, type: m.type, group: m.group, desk: !!m.desk, n: m.pts.length })));
const tally = (list) => { const t = {}; for (const m of list) { const k = m.page + '|' + m.type + '|' + m.group; t[k] = (t[k] || 0) + 1; } return t; };
const totals = (page) => page.evaluate(() => window.QSTakeoff.totals());

async function open(browser, opts, n) {
  const ctx = await browser.newContext(opts);
  await ctx.addInitScript(() => { try { localStorage.setItem("qsTelemetry", JSON.stringify({ crash: false, usage: false })); } catch (e) { /* none */ } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text() + ' ' + ((m.location() || {}).url || '')); });
  page.on('dialog', (d) => d.accept());
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction((k) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === k &&
    document.querySelector('.page canvas'), n, { timeout: 30000 });
  await page.waitForTimeout(800);
  return { ctx, page, errs };
}

// a point of the made-up floor plan (feet from its corner) on the screen
async function onSheet(page, pno, ox, oy, fx, fy) {
  return page.evaluate(([p, x, y]) => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(p);
    const r = pv.div.getBoundingClientRect();
    const h = pv.viewport.viewBox[3];
    const [vx, vy] = pv.viewport.convertToViewportPoint(x, h - y);
    const k = r.width / pv.viewport.width;
    return { x: r.left + vx * k, y: r.top + vy * k };
  }, [pno, ox + fx * PPF, oy + fy * PPF]);
}

async function desktop(browser) {
  const { ctx, page, errs } = await open(browser, { viewport: { width: 1366, height: 900 } }, 4);
  await page.waitForSelector('#qsWebAuto', { state: 'visible', timeout: 20000 });
  say(true, 'desktop: an Auto Takeoff button on the toolbar');
  await page.click('#qsWebAuto');
  await page.waitForSelector('#qsAuto .tabs');
  // Dec 29-30: Alternates, Symbol Letters, Bar Bending and Bid Lines after them (web-parts.js)
  say((await page.$$('#qsAuto .tabs [data-t]')).length === 10, 'ten tabs: Scales, Count, Rooms & Walls, Find Similar, Trades, AI Takeoff, Alternates, Symbol Letters, Bar Bending, Bid Lines');

  // ---- Auto Scale across the set
  await page.click('#qsAuto [data-a=find]');
  say(await shows(page, /4 sheets read: 4 OK/, 600000), 'scales: all four sheets read, each scale found and checked (' + (await msg(page)) + ')');
  const rows = await page.$$eval('#qsAuto tbody tr', (t) => t.map((r) => ({ cls: r.className, sc: r.querySelector('select').value, on: r.querySelector('input').checked })));
  say(rows.length === 4 && rows.every((r) => r.cls === 'ok' && r.on), 'scales: every row OK and ticked');
  await shot(page, 'desktop-1-scales');
  await page.click('#qsAuto [data-a=set]');
  await shows(page, /Scale set on 4 sheets/);
  const sc = await page.evaluate(() => [0, 1, 2, 3].map((p) => window.QSTakeoff.scaleOf(p)));
  say(sc.every((s) => s && Math.abs(s.ppu - 18) < 1e-6 && s.unit === 'ft'), 'scales: 1/4" = 1\'-0" set on all four sheets in the Takeoff column');

  // ---- Rooms & Walls on sheet 1
  await page.click('#qsAuto [data-t=rooms]');
  await page.click('#qsAuto [data-a=find]');
  say(await shows(page, /found on sheet 1/), 'rooms: sheet 1 read (' + (await msg(page)) + ')');
  const found = await page.$$eval('#qsAuto tbody tr', (t) => t.map((r) => ({ name: (r.querySelector('input[type=text]') || {}).value, qty: r.querySelector('td.n').textContent })));
  const office = found.find((r) => r.name === 'OFFICE'), storage = found.find((r) => r.name === 'STORAGE');
  say(office && Math.abs(parseFloat(office.qty) - 300) < 6, 'rooms: OFFICE found at about 300 SF (' + (office && office.qty) + ')');
  say(storage && Math.abs(parseFloat(storage.qty) - 180) < 6, 'rooms: STORAGE found at about 180 SF (' + (storage && storage.qty) + ')');
  await shot(page, 'desktop-2-rooms');
  // rename the office, add only the two rooms
  await page.evaluate(() => {
    for (const r of document.querySelectorAll('#qsAuto tbody tr')) {
      const t = r.querySelector('input[type=text]'), c = r.querySelector('input[type=checkbox]');
      if (!t || !c) continue;
      c.checked = t.value === 'OFFICE' || t.value === 'STORAGE';
      if (t.value === 'OFFICE') t.value = 'Office Carpet';
    }
  });
  await page.click('#qsAuto [data-a=add]');
  say(await shows(page, /Added 2 measurements/), 'rooms: the two ticked rooms are added');
  let t = tally(await marks(page));
  say(t['0|area|Office Carpet'] === 1 && t['0|area|STORAGE'] === 1, 'rooms: they show in the Takeoff column, the office under its new name ' + JSON.stringify(t));
  let tot = await totals(page);
  const oc = tot.find((r) => r.group === 'Office Carpet');
  say(oc && Math.abs(oc.value - 300) < 6 && oc.unit === 'sq ft', 'rooms: the column totals the office at about 300 sq ft (' + (oc && oc.value.toFixed(1)) + ')');

  // ---- walls, doors and wall paint on sheet 2
  await page.evaluate(() => { window.PDFViewerApplication.page = 2; });
  await page.waitForTimeout(500);
  await page.check('#qsAuto [data-ty=paint]');
  await page.uncheck('#qsAuto [data-ty=rooms]');
  await page.click('#qsAuto [data-a=find]');
  say(await shows(page, /found on sheet 2/), 'walls: sheet 2 read (' + (await msg(page)) + ')');
  const w2 = await page.$$eval('#qsAuto tbody tr', (r) => r.map((x) => (x.querySelector('input[type=text]') || {}).value));
  say(w2.some((n) => /Wall 8in/.test(n)) && w2.some((n) => /Wall 5in/.test(n)) && w2.some((n) => /Door 3'-0"/.test(n)) && w2.some((n) => /^Paint /.test(n)),
      'walls: 8" walls, the 5" partition, the 3\'-0" door and wall paint are listed');
  await page.evaluate(() => document.querySelector('#qsAuto [data-all]').click());
  await page.evaluate(() => { const a = document.querySelector('#qsAuto [data-all]'); if (!a.checked) a.click(); });
  await page.click('#qsAuto [data-a=add]');
  // 5 walls, 1 door and a paint line on each face of every wall (14)
  say(await shows(page, /Added 20 measurements/), 'walls: all 20 are added, paint as a line on each wall face (' + (await msg(page)) + ')');
  t = tally(await marks(page));
  say(t['1|length|Wall 8in'] === 4 && t['1|length|Wall 5in'] === 1 && t['1|count|Door 3\'-0"'] === 1, 'walls: walls and the door show in the Takeoff column');
  say(!Object.keys(t).some((k) => /Paint/.test(k)), 'walls: wall paint (worked out from length x height) is not drawn as an empty area in the column');

  // ---- Find Similar: pick an added 8" wall; every 8" wall is already measured, so none is offered twice
  await page.click('#qsAuto [data-t=similar]');
  await page.click('#qsAuto [data-a=load]');
  say(await shows(page, /Pick the room or wall to match/), 'similar: the sheet\'s measurements are listed (' + (await msg(page)) + ')');
  const opts = await page.$$eval('#qsAuto [data-x=pick] option', (o) => o.map((x) => [x.value, x.textContent]));
  const w8 = opts.find((o) => /Wall 8in/.test(o[1]));
  say(!!w8, 'similar: an 8" wall can be picked ' + JSON.stringify(opts.map((o) => o[1])));
  if (w8) await page.selectOption('#qsAuto [data-x=pick]', w8[0]);
  await page.click('#qsAuto [data-a=find]');
  say(await shows(page, /like it on sheet 2|No other wall/), 'similar: the search runs (' + (await msg(page)) + ')');
  await page.click('#qsAuto [data-t=rooms]');

  // ---- Undo the last add
  await page.click('#qsAuto .foot [data-a=undo]');
  say(await shows(page, /taken off again/), 'undo: the last add comes off');
  t = tally(await marks(page));
  say(!t['1|length|Wall 8in'] && t['0|area|Office Carpet'] === 1, 'undo: the walls are gone, the rooms added before stay');

  // ---- Auto Area: tap inside a room (sheet 1's office is taken, so tap storage... it is taken too: expect the message)
  await page.evaluate(() => { window.PDFViewerApplication.page = 1; });
  await page.waitForTimeout(600);
  await page.click('#qsAuto [data-a=tap]');
  await page.waitForSelector('.qsAutoTap', { timeout: 10000 });
  let pt = await onSheet(page, 0, 90, 90, 14, 11);
  await page.mouse.click(pt.x, pt.y);
  await page.waitForFunction(() => /already measured|Tap the next room/.test((document.querySelector('#qsAutoBar span') || {}).textContent || ''), null, { timeout: 120000 });
  say(/already measured/.test(await page.textContent('#qsAutoBar span')), 'auto area: a tap in a room that is already measured says so and adds nothing');
  await page.click('#qsAutoBar button');

  // ---- Count Symbol: box one diffuser on sheet 1
  await page.click('#qsAuto [data-t=count]');
  // no legend or sample: the six diffusers drawn alike are found and named, nothing counted yet
  await page.click('#qsAuto [data-a=nolegend]');
  say(await shows(page, /kinds? of symbol found on sheet 1/), 'no legend: sheet 1 searched (' + (await msg(page)) + ')');
  const syms = await page.$$eval('#qsAuto tbody tr', (r) => r.map((x) => [(x.querySelector('input[data-nm]') || {}).value, x.children[2].textContent]));
  say(syms.some((s) => /diffuser/i.test(s[0]) && s[1] === '6'), 'no legend: the six diffusers are found and named ' + JSON.stringify(syms));
  await page.click('#qsAuto [data-a=box]');
  await page.waitForSelector('#qsAutoDrag', { timeout: 10000 });
  const a = await onSheet(page, 0, 90, 90, 26, 3);
  const half = await page.evaluate(() => { const pv = window.PDFViewerApplication.pdfViewer.getPageView(0); return 9 * pv.div.getBoundingClientRect().width / pv.viewport.viewBox[2]; });
  await page.mouse.move(a.x - half, a.y - half);
  await page.mouse.down();
  await page.mouse.move(a.x + half, a.y + half, { steps: 6 });
  await page.mouse.up();
  say(await shows(page, /Symbol boxed/), 'count: a box dragged round one diffuser is taken as the sample');
  await page.selectOption('#qsAuto [data-x=where]', 'all');
  await page.click('#qsAuto [data-a=count]');
  say(await shows(page, /found on 4 sheets/, 900000), 'count: every sheet searched (' + (await msg(page)) + ')');
  const hits = await page.$$eval('#qsAuto .hit', (h) => h.map((x) => ({ on: x.classList.contains('on'), text: x.textContent })));
  say(hits.length === 6 && hits.every((h) => h.on && /^p1/.test(h.text)), 'count: the 6 diffusers on sheet 1 are found and ticked, nothing on the other sheets (' + hits.length + ')');
  await shot(page, 'desktop-3-count');
  await page.fill('#qsAuto [data-x=name]', 'Diffuser');
  await page.click('#qsAuto [data-a=add]');
  say(await shows(page, /Added 6 to the takeoff/), 'count: 6 added as Diffuser');
  // Count by Label
  await page.fill('#qsAuto [data-x=label]', 'WC-1');
  await page.click('#qsAuto [data-a=label]');
  say(await shows(page, /3 found/), 'count by label: WC-1 found 3 times');
  await page.click('#qsAuto [data-a=add]');
  say(await shows(page, /Added 3 to the takeoff/), 'count by label: 3 added');
  t = tally(await marks(page));
  say(t['0|count|Diffuser'] === 6 && t['0|count|WC-1'] === 3, 'count: both counts show in the Takeoff column ' + JSON.stringify(t));

  // ---- symbols with no legend or sample: sheet 1's six diffusers are drawn alike, and all six
  // were just counted, so nothing is offered twice
  await page.evaluate(() => { window.PDFViewerApplication.page = 1; });
  await page.waitForTimeout(400);
  await page.click('#qsAuto [data-a=nolegend]');
  say(await shows(page, /No symbol is drawn the same way/), 'no legend: the counted diffusers are not offered again (' + (await msg(page)) + ')');

  // ---- Trades: pipe runs on sheet 3, legend symbols on every sheet
  await page.evaluate(() => { window.PDFViewerApplication.page = 3; });
  await page.waitForTimeout(500);
  await page.click('#qsAuto [data-t=trade]');
  await page.click('#qsAuto [data-a=find]');
  await idle(page);
  const pipes = await page.$$eval('#qsAuto tbody tr', (r) => r.map((x) => ({ name: x.querySelector('input[type=text]').value, on: x.querySelector('input[type=checkbox]').checked, len: x.children[3].textContent })));
  const cw = pipes.find((p) => p.name === '2" CW'), hw = pipes.find((p) => p.name === '1" HW');
  say(cw && cw.on && /^48\.0 ft/.test(cw.len) && hw && hw.on && /^30\.0 ft/.test(hw.len), 'trades: 2" CW 48 ft and 1" HW 30 ft found and ticked ' + JSON.stringify(pipes));
  await shot(page, 'desktop-4-trades');
  await page.click('#qsAuto [data-a=add]');
  say(await shows(page, /Added 3 measurements/), 'trades: the two systems are added (3 runs)');
  await page.selectOption('#qsAuto [data-x=kind]', 'legend');
  await page.click('#qsAuto [data-a=find]');
  await idle(page);
  const leg = await page.$$eval('#qsAuto tbody tr', (r) => r.map((x) => x.querySelector('input[type=text]').value + '=' + x.children[2].textContent));
  say(leg.join(',') === 'DUPLEX RECEPTACLE=5,JUNCTION BOX=3', 'trades: the legend\'s two symbols are counted on the plans: ' + leg.join(', '));
  await page.click('#qsAuto [data-a=add]');
  say(await shows(page, /Added 8 measurements/), 'trades: 8 device counts added');
  tot = await totals(page);
  const cwT = tot.find((r) => r.group === '2" CW');
  say(cwT && Math.abs(cwT.value - 48) < 0.5, 'trades: the Takeoff column totals 2" CW at 48 ft');

  // ---- the estimate (the desktop's own code) sees what was added
  const est = await page.evaluate(async () => {
    const bytes = (await window.QSJobs.jobBytes(window.PDFViewerApplication)).bytes;
    const g = await window.QSPy.call('groups', { path: '/job/check.pdf' }, { '/job/check.pdf': bytes });
    return g;
  });
  const flat = JSON.stringify(est);
  say(/Office Carpet/.test(flat) && /Diffuser/.test(flat) && /DUPLEX RECEPTACLE/.test(flat) && /2\\" CW/.test(flat), 'estimate: the quantities reach the estimating code (rooms, counts, pipe)');

  await page.click('#qsAuto .x');
  say(errs.length === 0, 'desktop: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  await ctx.close();
}

async function aiRun(browser, opts, name, tap) {
  const { ctx, page, errs } = await open(browser, opts, 4);
  const act = async (sel) => (tap ? page.tap(sel) : page.click(sel));
  if (name === 'iPad') {
    await page.waitForSelector('#secondaryToolbarToggleButton', { state: 'visible', timeout: 20000 });
    await act('#secondaryToolbarToggleButton');
    await page.waitForSelector('#qsAutoMenu', { state: 'visible', timeout: 20000 });
    say(true, name + ': Auto Takeoff is in the >> menu');
    await act('#qsAutoMenu');
  } else {
    await page.waitForSelector('#qsMoreTools', { state: 'visible', timeout: 20000 });
    await act('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebAuto', { state: 'visible', timeout: 10000 });
    say(true, name + ': Auto Takeoff is in More tools');
    await act('#qsWebAuto');
  }
  await page.waitForSelector('#qsAuto .tabs');
  const fit = await page.evaluate(() => { const b = document.querySelector('#qsAuto .box').getBoundingClientRect(); return b.right <= innerWidth + 1 && b.bottom <= innerHeight + 1 && b.left >= -1; });
  say(fit, name + ': the window fits the screen');
  await act('#qsAuto [data-t=ai]');
  await act('#qsAuto [data-a=read]');
  say(await shows(page, /4 sheets read; 4 can be taken off/, 600000), name + ': AI Takeoff reads the set (' + (await msg(page)) + ')');
  const sheetRows = await page.$$eval('#qsAuto tbody tr', (r) => r.map((x) => x.textContent));
  say(sheetRows.some((x) => /P-101/.test(x) && /pipe runs/.test(x)) && sheetRows.some((x) => /E-101/.test(x) && /fixtures & devices/.test(x)),
      name + ': sheets are sorted by discipline (P-101 pipe runs, E-101 devices)');
  await shot(page, name.toLowerCase() + '-1-ai-sheets');
  await act('#qsAuto [data-a=run]');
  // Dec 29: what it found comes first, nothing drawn yet
  say(await shows(page, /Nothing is drawn yet/, 900000), name + ': what it found is listed before drawing (' + (await msg(page)) + ')');
  const planRows = await page.$$eval('#qsAuto input[data-p]', (r) => r.length);
  say(planRows >= 4, name + ': one row per sheet and kind (' + planRows + ')');
  await shot(page, name.toLowerCase() + '-1b-ai-plan');
  // Dec 30 (gap 8 extras): the list is the rehearsal; questions can be off
  const reh = await page.textContent('#qsAuto');
  say(/This list is the rehearsal/.test(reh) && /No AI language model is used/.test(reh), name + ': the list says it is the rehearsal and no AI model is used');
  const askBox = await page.$('#qsAuto input[data-a=ask]');
  say(!!askBox && await askBox.isChecked(), name + ': Ask about spaces it isn\'t sure of is there, on');
  await act('#qsAuto [data-a=draw]');
  say(await shows(page, /\d+ measurements? added in \d+ steps?/, 900000), name + ': the set is drawn in steps (' + (await msg(page)) + ')');
  const undoRows = await page.$$eval('#qsAuto [data-u]', (r) => r.length);
  say(undoRows === planRows, name + ': each step can be taken off again (' + undoRows + ')');
  const sum = await page.textContent('#qsAuto pre');
  say(/Rooms: 2 rooms, 4\d\d SF/.test(sum) && /2" CW: 48 ft/.test(sum) && /DUPLEX RECEPTACLE: 5/.test(sum) && /JUNCTION BOX: 3/.test(sum),
      name + ': the summary has 2 rooms (about 480 SF), 48 ft of 2" CW, 5 receptacles, 3 junction boxes');
  await shot(page, name.toLowerCase() + '-2-ai-summary');
  const t = tally(await marks(page));
  say(t['0|area|OFFICE'] === 1 && t['0|area|STORAGE'] === 1 && t['3|count|DUPLEX RECEPTACLE'] === 5 && t['2|length|2" CW'] === 2,
      name + ': the measurements are in the Takeoff column ' + JSON.stringify(t));
  const sc = await page.evaluate(() => [0, 1, 2, 3].map((p) => window.QSTakeoff.scaleOf(p)));
  say(sc.every((s) => s && Math.abs(s.ppu - 18) < 1e-6), name + ': the scales it read are set on the sheets');
  // review: deny the first line that has a quantity, accept the next
  await act('#qsAuto [data-a=review]');
  await page.waitForSelector('#qsAuto select[data-d]', { timeout: 120000 });
  const before = (await page.$$('#qsAuto select[data-d]')).length;
  say(before >= 10, name + ': the review list shows what waits (' + before + ')');
  await shot(page, name.toLowerCase() + '-3-ai-review');
  const pick = await page.evaluate(() => {
    const rows = [...document.querySelectorAll('#qsAuto tbody tr')];
    const withQty = rows.filter((r) => !r.querySelector('input[data-q]'));
    withQty[0].querySelector('select').value = 'd';
    withQty[1].querySelector('select').value = 'a';
    return [withQty[0].children[1].textContent.slice(0, 40), withQty[1].children[1].textContent.slice(0, 40)];
  });
  await act('#qsAuto [data-a=decide]');
  say(await shows(page, /1 accepted, 1 denied/, 300000), name + ': one denied, one accepted (' + pick.join(' / ') + ') - ' + (await msg(page)));
  const after = (await page.$$('#qsAuto select[data-d]')).length;
  say(after === before - 2, name + ': both are off the review list (' + before + ' -> ' + after + ')');
  // the second pass and the measuring rules
  await act('#qsAuto [data-a=second]');
  say(await shows(page, /\d+ agree, \d+ to check/, 900000), name + ': the second pass lists what to check (' + (await msg(page)) + ')');
  await shot(page, name.toLowerCase() + '-4-ai-second-pass');
  await act('#qsAuto [data-a=rules]');
  await page.waitForSelector('#qsAuto select[data-r]', { timeout: 120000 });
  const ruleRows = await page.$$eval('#qsAuto select[data-r]', (r) => r.length);
  say(ruleRows === 3, name + ': the measuring rules, three with a choice (' + ruleRows + ')');
  // the job's measurement standard (gap 31): picked here, kept with the takeoff
  const stds = await page.$$eval('#qsAuto select[data-std] option', (o) => o.map((x) => x.value));
  say(stds.join(',') === 'none,nrm2,cesmm,pomi', name + ': the standards to pick from (' + stds.join(', ') + ')');
  await page.selectOption('#qsAuto select[data-std]', 'nrm2');
  say(await shows(page, /Saved with this job: NRM2\./, 30000), name + ': NRM2 picked - ' + (await msg(page)));
  const kept = await page.evaluate(() => window.QSTakeoff.standard() + '|' + (window.QSTakeoff.data().standard || '') + '|' +
    (document.querySelector('#qsAuto .std-text') || {}).textContent);
  say(/^nrm2\|nrm2\|.*NRM2 14.*Partial/.test(kept), name + ': kept with the takeoff, and the window says what it leaves out');
  await page.evaluate(() => document.querySelector('#qsAuto select[data-std]').scrollIntoView({ block: 'center' }));
  await shot(page, name.toLowerCase() + '-5-ai-rules');
  await page.selectOption('#qsAuto select[data-std]', 'none');
  // a second run adds nothing twice (straight to the drawing this time)
  await act('#qsAuto [data-a=sheets]');
  // Dec 30 (gaps 41, 37): the AI jobs as a queue, each with stop rules
  await act('#qsAuto [data-a=jobs]');
  await page.waitForSelector('#qsAuto input[data-j]', { timeout: 300000 });
  const jobRows = await page.$$eval('#qsAuto input[data-j]', (r) => r.length);
  say(jobRows === 10, name + ': ten AI jobs to pick, ending with Review takeoff (' + jobRows + ')');
  const tick = await page.$$eval('#qsAuto tbody tr', (trs) => trs.map((tr) => tr.textContent));
  say(tick.some((t) => /Rooms and finishes.*Stops to ask.*15% off/.test(t)), name + ': each job has its ticket and its stop rules');
  await page.evaluate(() => {
    for (const c of document.querySelectorAll('#qsAuto input[data-j]')) {
      const row = c.closest('tr').textContent;
      const want = /Rooms and finishes|Structure|Review takeoff/.test(row);
      if (c.checked !== want && !c.disabled) { c.checked = want; c.dispatchEvent(new Event('change')); }
    }
  });
  await shot(page, name.toLowerCase() + '-6-ai-queue');
  await act('#qsAuto [data-a=qrun]');
  // Structure has no sheets in this set: it stops to ask
  say(await shows(page, /Stopped to ask: Structure: the set has no sheets/, 300000), name + ': a job with no sheets stops to ask - ' + (await msg(page)));
  await act('#qsAuto [data-a=jskip]');
  say(await shows(page, /Queue done/, 900000), name + ': the queue runs to the review - ' + (await msg(page)));
  const rep = await page.textContent('#qsAuto pre');
  say(/Rooms and finishes: \d+ measurement/.test(rep) && /Structure: skipped/.test(rep) && /Review takeoff: \d+ agree/.test(rep),
      name + ': the queue report lists each job');
  await act('#qsAuto [data-a=sheets]');
  await page.evaluate(() => { const c = document.querySelector('#qsAuto [data-a=first]'); c.checked = false; c.dispatchEvent(new Event('change')); });
  await act('#qsAuto [data-a=run]');
  say(await shows(page, /0 measurements added \(\d+ already on the drawing left out\)/, 900000), name + ': running again adds nothing twice (' + (await msg(page)) + ')');
  await act('#qsAuto .x');
  say(errs.length === 0, name + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await desktop(browser);
    await aiRun(browser, { ...devices['iPad Pro 11'] }, 'iPad', true);
    await aiRun(browser, { ...devices['iPhone 13'] }, 'iPhone', true);
  } catch (e) {
    console.log('FAIL the run stopped: ' + (e && e.stack || e));
    fails++;
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
