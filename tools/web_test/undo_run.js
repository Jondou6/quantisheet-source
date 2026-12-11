// Undo and Redo for edits in QuantiSheet on the web (Dec 10), tried in a
// real (headless) browser at desktop size, as a phone and as a tablet:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/undo_run.js DIR [phone|tablet] [SHOTS_DIR]
//
// A made-up two-page PDF is opened; a rectangle, a white-out and a change
// to the PDF's own words are made and taken back one by one, then redone;
// a stroke of PDF.js's Draw tool is undone in its turn; a page is moved
// (with a takeoff count on it) and Undo puts the pages, the edits and the
// takeoff back. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const MODE = process.argv[3] || 'desktop';
const SHOTS = process.argv[4] || '';
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-undo-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/octet-stream' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8791;

async function made() {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  const p1 = d.addPage([612, 792]);
  p1.drawText('MADE-UP PLAN  SCALE: 1/4" = 1\'-0"', { x: 72, y: 740, size: 12, font: f });
  p1.drawText('WALL TYPE A 16 FT', { x: 72, y: 700, size: 14, font: f });
  const p2 = d.addPage([612, 792]);
  p2.drawText('SECOND MADE-UP SHEET', { x: 72, y: 700, size: 14, font: f });
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

(async () => {
  const PLAN = WORK + '/Made-up Undo U-1.pdf';
  fs.writeFileSync(PLAN, await made());
  const browser = await chromium.launch();
  const dev = MODE === 'phone' ? devices['iPhone 13'] : MODE === 'tablet' ? devices['iPad (gen 7)'] : null;
  const ctx = await browser.newContext(dev ? Object.assign({}, dev, { acceptDownloads: true })
    : { viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const shot = async (name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, MODE + '-' + name + '.png') }); };
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);
  const tap = async (sel) => { if (dev) await page.tap(sel); else await page.click(sel); };
  if (!(await page.isVisible('#qsEditBar'))) await tap('#qsWebEdit');
  await page.waitForTimeout(400);
  const shown = async (id) => page.evaluate((id) => {
    const b = document.getElementById(id);
    if (!b || !b.offsetParent) return 'not shown';
    const r = b.getBoundingClientRect();
    if (r.width < 20 || r.height < 20) return 'too small ' + Math.round(r.width) + 'x' + Math.round(r.height);
    b.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    return b.disabled ? 'off' : 'on';
  }, id);
  say(await shown('qsEditUndo') === 'off' && await shown('qsEditRedo') === 'off',
      'Undo and Redo are on the edit bar, greyed while there is nothing to undo: ' +
      await shown('qsEditUndo') + ', ' + await shown('qsEditRedo'));

  const at = (pg, x, y) => page.evaluate(([pg, x, y]) => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(pg);
    const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
    const [a, b] = pv.viewport.convertToViewportPoint(x, y);
    return [r.left + a, r.top + b];
  }, [pg, x, y]);
  const dragBox = async (x1, y1, x2, y2) => {
    const a = await at(0, x1, y1), b = await at(0, x2, y2);
    await page.mouse.move(a[0], a[1]); await page.mouse.down();
    await page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, { steps: 4 });
    await page.mouse.move(b[0], b[1], { steps: 4 }); await page.mouse.up();
    await page.waitForTimeout(150);
  };
  const state = () => page.evaluate(() => JSON.stringify({
    texts: window.QSEdit.edits.texts.map((t) => [t.str, Math.round(t.x), Math.round(t.y)]),
    shapes: window.QSEdit.edits.shapes.map((s) => [s.kind, Math.round(s.x1), Math.round(s.y1), Math.round(s.x2), Math.round(s.y2)]) }));
  const setTool = (t) => page.evaluate((t) => window.QSEdit.setTool(t), t);
  const undo = async () => { await tap('#qsEditUndo'); await page.waitForTimeout(250); };
  const redo = async () => { await tap('#qsEditRedo'); await page.waitForTimeout(250); };

  // 1) three edits, one step each
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop = 0; });
  await setTool('rect');
  await dragBox(100, 560, 220, 500);
  const s1 = await state();
  await setTool('whiteout');
  await dragBox(300, 560, 420, 520);
  const s2 = await state();
  // change the PDF's own words (through the editor's own text box)
  await page.evaluate(async () => {
    const E = window.QSEdit;
    E.setTool('text');
  });
  await page.waitForTimeout(600);
  const w = await at(0, 110, 704);
  if (dev) await page.touchscreen.tap(w[0], w[1] + (MODE === 'phone' ? 9 : 0)); else await page.mouse.click(w[0], w[1]);
  await page.waitForTimeout(500);
  if (MODE === 'phone') {
    // a phone picks the words first; Edit opens them
    await page.waitForSelector('#qsWordMenu button', { timeout: 5000 });
    await page.tap('#qsWordMenu button');
  }
  await page.waitForSelector('#qsTextBox', { timeout: 5000 });
  await page.fill('#qsTextBox', 'WALL TYPE B 18 FT');
  await page.press('#qsTextBox', 'Enter');
  await page.waitForTimeout(200);
  const s3 = await state();
  say(JSON.parse(s3).shapes.length === 2 && /WALL TYPE B 18 FT/.test(s3), 'a rectangle, a white-out and changed words are on the page: ' + s3);
  say(await shown('qsEditUndo') === 'on', 'Undo is lit once there is an edit');
  await shot('1-three-edits');
  await undo();
  say(await state() === s2 || !/TYPE B/.test(await state()) && JSON.parse(await state()).shapes.length === 2,
      'Undo takes back the changed words only: ' + await state());
  await undo();
  say(await state() === s1, 'Undo again takes back the white-out: ' + await state());
  await shot('2-after-two-undos');
  await undo();
  say(JSON.parse(await state()).shapes.length === 0, 'a third Undo takes back the rectangle: ' + await state());
  say(await shown('qsEditUndo') === 'off' && await shown('qsEditRedo') === 'on', 'nothing left to undo: Undo is greyed, Redo is lit');
  await redo(); await redo(); await redo();
  say(await state() === s3, 'three Redos put all three back exactly: ' + await state());
  say(await shown('qsEditRedo') === 'off', 'Redo is greyed when everything is redone');
  // a new edit after an Undo drops the redo list
  await undo();
  await setTool('ellipse');
  await dragBox(100, 460, 200, 420);
  say(await shown('qsEditRedo') === 'off', 'a new edit after an Undo clears Redo');
  await undo();   // the ellipse
  await redo();
  const s4 = await state();
  say(/ellipse/.test(s4), 'the ellipse comes back with Redo');

  // 2) a move is one step, and the keyboard works
  await setTool('select');
  const a = await at(0, 150, 440), b = await at(0, 260, 380);
  await page.mouse.move(a[0], a[1]); await page.mouse.down();
  await page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, { steps: 5 });
  await page.mouse.move(b[0], b[1], { steps: 5 }); await page.mouse.up();
  await page.waitForTimeout(200);
  const moved = await state();
  say(moved !== s4, 'the ellipse was dragged somewhere else');
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await page.keyboard.press('Control+z');
  await page.waitForTimeout(250);
  say(await state() === s4, 'Ctrl+Z puts the dragged ellipse back where it was');
  await page.keyboard.press('Control+y');
  await page.waitForTimeout(250);
  say(await state() === moved, 'Ctrl+Y moves it again');
  await page.keyboard.press('Control+z');
  await page.waitForTimeout(250);

  // 3) PDF.js's Draw tool takes its turn in the same list
  const hasInk = () => page.evaluate(() => document.querySelectorAll('.inkEditor').length);
  await page.evaluate(() => window.PDFViewerApplication.eventBus.dispatch('switchannotationeditormode', { source: window, mode: 15 }));
  await page.waitForTimeout(500);
  const i1 = await at(0, 320, 660), i2 = await at(0, 420, 620);
  await page.mouse.move(i1[0], i1[1]); await page.mouse.down();
  await page.mouse.move((i1[0] + i2[0]) / 2, i1[1] - 10, { steps: 5 });
  await page.mouse.move(i2[0], i2[1], { steps: 5 }); await page.mouse.up();
  await page.waitForTimeout(600);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);
  const inkOn = await hasInk();
  const h1 = await page.evaluate(() => window.QSEdit.history().undo.join(''));
  say(inkOn >= 1 && /p$/.test(h1), 'a stroke of the Draw tool is a step in the same list: ' + inkOn + ' drawing, steps ' + h1);
  await page.evaluate(() => window.PDFViewerApplication.eventBus.dispatch('switchannotationeditormode', { source: window, mode: 0 }));
  await page.waitForTimeout(300);
  if (!(await page.isVisible('#qsEditUndo'))) { if (!(await page.isVisible('#qsEditBar'))) await tap('#qsWebEdit'); }
  await setTool('rect');
  await dragBox(450, 640, 520, 600);
  const s5 = await state();
  await undo();
  say(await state() === s4 && await hasInk() === inkOn, 'Undo takes the newest step first (the rectangle), the drawing stays: ' + await hasInk() + ' ' + await state() + ' ' + JSON.stringify(await page.evaluate(() => window.QSEdit.history())));
  await undo();
  await page.waitForTimeout(300);
  say(await hasInk() === inkOn - 1 && await state() === s4, 'the next Undo takes the drawing off, the earlier edits stay: ' + await hasInk());
  await redo();
  await page.waitForTimeout(300);
  await redo();
  say(await hasInk() === inkOn && await state() === s5, 'Redo twice puts the drawing and the rectangle back');
  await undo();   // the rectangle off again, the drawing stays

  // 4) a moved page: Undo puts the pages, the edits and the takeoff back
  await page.evaluate(() => window.QSTakeoff.load({ scales: [{ page: 0, ppu: 18, unit: 'ft', name: '1/4" = 1\'' }],
    marks: [{ page: 0, type: 'count', pts: [[500, 700]], group: 'Doors' }] }));
  const first = () => page.evaluate(async () => {
    const pg = await window.PDFViewerApplication.pdfDocument.getPage(1);
    return (await pg.getTextContent()).items.map((i) => i.str).join(' ');
  });
  const takeoffPage = () => page.evaluate(() => window.QSTakeoff.marksFull().map((m) => m.page).join());
  const before = await state();
  say(/MADE-UP PLAN/.test(await first()) && await takeoffPage() === '0', 'before: the plan is page 1 and the count is on it');
  const ok = await page.evaluate(() => window.QSEdit.movePage(0, 1));
  await page.waitForTimeout(800);
  say(ok && /SECOND MADE-UP SHEET/.test(await first()) && await takeoffPage() === '1' &&
      JSON.parse(await state()).shapes.length === 0,
      'page 1 moved to 2: the edits are written in and the count followed its page');
  await shot('3-page-moved');
  await undo();
  await page.waitForTimeout(1200);
  const back = await first();
  say(/MADE-UP PLAN/.test(back) && !/TYPE B/.test(back), 'Undo puts the pages back in order, as they were before the move: ' + back.slice(0, 40));
  say(await state() === before, 'the edits are edits again (they can still be moved or deleted): ' + await state());
  say(await takeoffPage() === '0', 'the takeoff count is back on page 1');
  await shot('4-page-move-undone');
  await redo();
  await page.waitForTimeout(1200);
  say(/SECOND MADE-UP SHEET/.test(await first()) && await takeoffPage() === '1', 'Redo moves the page again, takeoff with it');
  await undo();
  await page.waitForTimeout(1200);
  await undo();
  await page.waitForTimeout(300);
  say(await state() !== before && /MADE-UP PLAN/.test(await first()), 'Undo keeps going past the page move, into the edits before it');

  // 5) Save PDF writes what is on the screen after all that
  const saved = await page.evaluate(async () => {
    const { bytes } = await window.QSEdit.bake();
    return Array.from(bytes.slice(0, 5)).map((c) => String.fromCharCode(c)).join('') + ' ' + bytes.length;
  });
  say(/^%PDF-/.test(saved), 'the PDF still saves after undoing and redoing: ' + saved);

  // 6) Fill & Sign has Undo too
  await page.evaluate(() => window.QSEdit.setTool(null));
  const fsBtn = await page.$('#qsWebSign');
  if (fsBtn) {
    if (await page.isVisible('#qsEditDone')) await tap('#qsEditDone').catch(() => null);
    await page.waitForTimeout(300);
    await page.evaluate(() => document.getElementById('qsWebSign').click());
    await page.waitForTimeout(500);
    const su = await shown('qsSignUndo');
    say(su === 'on' || su === 'off', 'Fill & Sign shows Undo: ' + su);
    const n0 = await page.evaluate(() => window.QSEdit.edits.texts.length);
    await page.evaluate(() => document.querySelector('#qsSignBar [data-fs=fs_date]').click());
    const d = await at(0, 300, 620);
    if (dev) await page.touchscreen.tap(d[0], d[1]); else await page.mouse.click(d[0], d[1]);
    await page.waitForTimeout(400);
    const n1 = await page.evaluate(() => window.QSEdit.edits.texts.length);
    await page.evaluate(() => document.getElementById('qsSignUndo').click());
    await page.waitForTimeout(400);
    const n2 = await page.evaluate(() => window.QSEdit.edits.texts.length);
    say(n1 === n0 + 1 && n2 === n0, "a date placed with Fill & Sign is taken back by its Undo: " + [n0, n1, n2] + ' tool ' + await page.evaluate(() => window.QSEdit.tool()));
    await shot('5-fill-and-sign');
  } else say(false, 'Fill & Sign button not found');

  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  await browser.close();
  srv.close();
  console.log(bad ? bad + ' failed' : 'all ok');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
