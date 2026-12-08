// QuantiSheet on the web: changing the PDF's own words on a phone
// (web-edit.js in web-phone.js's layout), tried in a real (headless)
// browser as an iPhone, with real touches.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/phone_words_run.js DIR
//
// Checks: with Text on, one finger still scrolls the page; a tap a little
// off the words still picks them (a finger is not a pointer) and opens no
// keyboard yet; the picked words get a box with four corner handles and
// Edit / Delete above it, all finger-sized; dragging the box moves the
// words, dragging a corner makes them bigger; a tap on the box opens a
// readable (16 px or more) box right there, focused in the tap; the new
// words, place and size are what Save PDF writes; a tap away lets them
// go; Delete takes words out; and the website (a wide screen) still opens
// the box at once on a click. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-words-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
// a made-up three-page plan
function plan() {
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R 5 0 R 6 0 R]/Count 3>>'];
  const s = Buffer.from('BT /F1 12 Tf 72 700 Td (MADE-UP PLAN A-101) Tj ET\n2 w 100 400 m 388 400 l S\n');
  const page = '<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 7 0 R>>>>>>';
  objs.push(page, '<</Length ' + s.length + '>>stream\n' + s + '\nendstream', page, page,
            '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>');
  let out = '%PDF-1.4\n'; const offs = [];
  objs.forEach((o, i) => { offs.push(out.length); out += (i + 1) + ' 0 obj' + o + 'endobj\n'; });
  const x = out.length;
  out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' +
    offs.map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer<</Size ' + (objs.length + 1) + '/Root 1 0 R>>\nstartxref\n' + x + '\n%%EOF\n';
  return Buffer.from(out, 'latin1');
}
const PLAN = WORK + '/Made-up Clinic A-101.pdf';
fs.writeFileSync(PLAN, plan());
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  if (u.endsWith('/version.json')) {
    r.writeHead(200, { 'content-type': 'application/json' });
    r.end('{"version":"test","estimate":true}');
    return;
  }
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };

// a point of the PDF (page i) on the screen
const onScreen = (page, i, x, y) => page.evaluate(([i, x, y]) => {
  const v = window.PDFViewerApplication.pdfViewer.getPageView(i);
  const [a, b] = v.viewport.convertToViewportPoint(x, y);
  const r = v.div.querySelector('canvas').getBoundingClientRect();
  return [r.left + a, r.top + b];
}, [i, x, y]);
const rect = (page, sel) => page.evaluate((s) => { const n = document.querySelector(s);
  if (!n) return null; const r = n.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height,
    cx: r.left + r.width / 2, cy: r.top + r.height / 2 }; }, sel);
const texts = (page) => page.evaluate(() => JSON.parse(JSON.stringify(window.QSEdit.edits.texts)));

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(Object.assign({}, devices['iPhone 13'], { deviceScaleFactor: 1 }));
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  const touch = (type, x, y) => cdp.send('Input.dispatchTouchEvent',
    { type, touchPoints: type === 'touchEnd' ? [] : [{ x: Math.round(x), y: Math.round(y) }] });
  async function swipe(x0, y0, x1, y1) {
    await touch('touchStart', x0, y0);
    for (let k = 1; k <= 8; k++) { await touch('touchMove', x0 + (x1 - x0) * k / 8, y0 + (y1 - y0) * k / 8); await page.waitForTimeout(16); }
    await touch('touchEnd');
    await page.waitForTimeout(300);
  }
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto(`http://127.0.0.1:${srv.address().port}/`);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);
  // Edit starts on (1.1.60-w6c); tap it only if it is off
  if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await page.tap('#qsWebEdit');
  await page.waitForTimeout(400);
  await page.tap('#qsEditBar [data-edit=text]');
  await page.waitForTimeout(500);
  say(await page.evaluate(() => document.body.classList.contains('qsPhone')), 'the phone layout is on');

  // one finger scrolls the page with Text on
  const vc0 = await page.evaluate(() => document.getElementById('viewerContainer').scrollTop);
  const mid = await onScreen(page, 0, 300, 300);
  await swipe(mid[0], mid[1], mid[0], mid[1] - 200);
  const vc1 = await page.evaluate(() => document.getElementById('viewerContainer').scrollTop);
  say(vc1 > vc0 + 50 && !(await texts(page)).length, 'Text on: a swipe scrolls the page and adds nothing (' + vc0 + ' -> ' + vc1 + ')');
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop = 0; });
  await page.waitForTimeout(400);

  // a tap a little below the words (12 pt words are 7 px tall here)
  // CSS pixels for one PDF unit
  const scale = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.getPageView(0).viewport.scale);
  let p = await onScreen(page, 0, 100, 700);
  await page.touchscreen.tap(p[0], p[1] + 9);
  await page.waitForTimeout(500);
  let t = await texts(page);
  say(t.length === 1 && t[0].orig && t[0].str === 'MADE-UP PLAN A-101',
      'a tap 9 px under the words (page at ' + scale.toFixed(2) + 'x) still picks them');
  say(!(await page.$('#qsTextBox')), 'picking opens no keyboard yet');
  const box = await rect(page, '#qsWordSel');
  const hds = await page.evaluate(() => [...document.querySelectorAll('#qsWordSel .hd')].map((h) => {
    const r = h.getBoundingClientRect(); return { w: r.width, h: r.height, vis: getComputedStyle(h, '::after').width }; }));
  say(box && box.w > 20 && hds.length === 4 && hds.every((h) => h.w >= 32 && h.h >= 32 && h.vis === '10px'),
      'the picked words: a box with four visible corner handles, each 32 x 32 to a finger ' + JSON.stringify(box));
  const menu = await page.evaluate(() => [...document.querySelectorAll('#qsWordMenu button')].map((b) => {
    const r = b.getBoundingClientRect(); return { t: b.textContent, h: r.height, w: r.width }; }));
  const mr = await rect(page, '#qsWordMenu');
  say(menu.map((m) => m.t).join() === 'Edit,Delete' && menu.every((m) => m.h >= 44 && m.w >= 44) &&
      (mr.y + mr.h <= box.y || mr.y >= box.y + box.h) && mr.x >= 0 && mr.x + mr.w <= 390,
      'Edit and Delete beside the box (below it at the top of a page), 44 px tall, on screen');
  say(await page.evaluate(() => document.getElementById('qsEditSize').value) === '12' &&
      await page.evaluate(() => !!document.getElementById('qsEditSize').closest('#qsOptStrip')),
      'the strip shows the words\' size (12)');
  await page.screenshot({ path: WORK + '/1-picked.png' });

  // drag the box: the words move
  const before = (await texts(page))[0];
  await swipe(box.cx, box.cy, box.cx + 60, box.cy + 80);
  t = (await texts(page))[0];
  const dx = (t.x - before.x) * scale, dy = (before.y - t.y) * scale;
  say(Math.abs(dx - 60) < 8 && Math.abs(dy - 80) < 8, 'dragging the box moves the words with the finger (' +
      dx.toFixed(0) + ', ' + dy.toFixed(0) + ' px)');
  say(vc1 && await page.evaluate(() => document.getElementById('viewerContainer').scrollTop) === 0,
      'the page did not scroll under the drag');

  // drag the right-hand corner: bigger words, the left side stays
  let b2 = await rect(page, '#qsWordSel');
  await swipe(b2.x + b2.w, b2.y + b2.h, b2.x + b2.w * 1.5, b2.y + b2.h);
  const t2 = (await texts(page))[0];
  say(t2.size >= 16 && t2.size <= 20 && Math.abs(t2.x - t.x) < 0.5 &&
      await page.evaluate(() => document.getElementById('qsEditSize').value) === String(t2.size),
      'a corner dragged out half again: the words go from 12 to ' + t2.size + ', the size box says so');
  await page.screenshot({ path: WORK + '/2-moved-bigger.png' });

  // a tap on the box: a readable box, focused in the tap
  b2 = await rect(page, '#qsWordSel');
  await page.touchscreen.tap(b2.cx, b2.cy);
  await page.waitForTimeout(300);
  const ed = await page.evaluate(() => { const b = document.getElementById('qsTextBox');
    return b && { v: b.value, fs: parseFloat(b.style.fontSize), focus: document.activeElement === b,
      inPage: b.getBoundingClientRect().left >= 0 && b.getBoundingClientRect().right <= innerWidth,
      handles: !!document.getElementById('qsWordSel') }; });
  say(ed && ed.v === 'MADE-UP PLAN A-101' && ed.focus && ed.fs >= 16 && ed.inPage && !ed.handles,
      'a tap on the box: the words in a 16 px+ box, focused, on screen, handles put away ' + JSON.stringify(ed));
  await page.keyboard.press('Control+A');
  await page.keyboard.type('REVISED PLAN A-101');
  await page.screenshot({ path: WORK + '/3-typing.png' });
  await page.keyboard.press('Enter');
  await page.waitForTimeout(300);
  t = await texts(page);
  say(t.length === 1 && t[0].str === 'REVISED PLAN A-101' && !(await page.$('#qsTextBox')) && !!(await page.$('#qsWordSel')),
      'Enter: the new words kept, the box with handles back');

  // a tap on empty paper lets them go (and adds nothing)
  p = await onScreen(page, 0, 300, 200);
  await page.touchscreen.tap(p[0], p[1]);
  await page.waitForTimeout(400);
  say(!(await page.$('#qsWordSel')) && (await texts(page)).length === 1 && !(await page.$('#qsTextBox')),
      'a tap on empty paper lets the words go, adds nothing');
  // and with nothing picked, a tap on empty paper adds text, at once
  await page.touchscreen.tap(p[0], p[1]);
  await page.waitForTimeout(300);
  say(await page.evaluate(() => document.activeElement && document.activeElement.id === 'qsTextBox'),
      'with nothing picked, a tap on empty paper opens a box to add text, focused in the tap');
  await page.keyboard.type('ADDED NOTE');
  await page.keyboard.press('Enter');
  await page.waitForTimeout(300);

  // what Save PDF writes
  const out = await page.evaluate(async () => {
    const { bytes } = await window.QSEdit.bake();
    const d = await window.pdfjsLib.getDocument({ data: bytes }).promise;
    const tc = await (await d.getPage(1)).getTextContent();
    return tc.items.filter((i) => i.str.trim()).map((i) => ({ s: i.str, x: i.transform[4], y: i.transform[5], h: i.transform[3] }));
  });
  const rev = out.find((o) => o.s === 'REVISED PLAN A-101');
  say(rev && !out.some((o) => /MADE-UP/.test(o.s)) && Math.abs(rev.x - t2.x) < 1 && Math.abs(rev.y - t2.y) < 1 &&
      Math.abs(rev.h - t2.size) < 0.6 && out.some((o) => o.s === 'ADDED NOTE'),
      'Save PDF: the old words gone, the new ones where they were dragged, at the new size ' + JSON.stringify(out));

  // Delete from the menu
  const rv = await onScreen(page, 0, t2.x + 20, t2.y + 4);
  await page.touchscreen.tap(rv[0], rv[1]);
  await page.waitForTimeout(400);
  await page.tap('#qsWordMenu button:nth-child(2)');
  await page.waitForTimeout(300);
  t = await texts(page);
  say(t.find((x) => x.orig).str === '' && !(await page.$('#qsWordSel')), 'Delete takes the words out');

  // the website (a wide screen, a mouse): a click on words opens the box at once, as before
  const desk = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  desk.on('pageerror', (e) => errs.push(String(e)));
  await desk.goto(`http://127.0.0.1:${srv.address().port}/`);
  await desk.waitForSelector('#qsWelcome', { timeout: 20000 });
  await desk.setInputFiles('#fileInput', PLAN);
  await desk.waitForFunction(() => document.querySelector('.page canvas'), null, { timeout: 20000 });
  await desk.waitForTimeout(800);
  await desk.evaluate(() => { document.body.classList.contains('qsEditing') || document.getElementById('qsWebEdit').click(); });
  await desk.click('#qsEditBar [data-edit=text]');
  await desk.waitForTimeout(500);
  p = await onScreen(desk, 0, 100, 703);
  await desk.mouse.click(p[0], p[1]);
  await desk.waitForTimeout(500);
  say(await desk.evaluate(() => { const b = document.getElementById('qsTextBox');
    return !document.body.classList.contains('qsPhone') && !!b && b.value === 'MADE-UP PLAN A-101' &&
      document.activeElement === b && !document.getElementById('qsWordSel'); }),
      'the website: a click on words opens the box at once, no handles (as before)');
  await desk.screenshot({ path: WORK + '/5-website.png' });
  say(!errs.length, 'no page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));
  console.log('pictures in', WORK);
  await browser.close();
  srv.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.message); process.exit(1); });
