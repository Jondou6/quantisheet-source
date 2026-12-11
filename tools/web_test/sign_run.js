// QuantiSheet on the web, Fill & Sign (web-sign.js, the page side in
// web-edit.js), tried in a real (headless) browser as an iPhone with a
// finger (real touch events, so the page's own scrolling is in play), then
// on a desktop-sized window.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/sign_run.js DIR
//
// Checks: Fill & Sign on the bottom bar after Save PDF; its sheet takes
// the bottom bar's place with the desktop's tools in the desktop's order,
// every button 44 x 44; a swipe still scrolls the page (with or without a
// tool picked) and places nothing; the signature is drawn with a finger,
// kept, and a tap puts it on the page; drag moves it, the corner resizes
// it, the x deletes; Fill Text, Check Mark and Date; Save PDF writes all
// of it into the PDF; the signature is still there after a reload; and on
// a desktop the bar sits under the toolbar, and Edit's bar comes back on
// Done. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-sign-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
// a made-up two-page form
function form() {
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R 5 0 R]/Count 2>>'];
  const s = Buffer.from('BT /F1 14 Tf 72 720 Td (MADE-UP SUBCONTRACT FORM) Tj ET\n' +
    'BT /F1 11 Tf 72 640 Td (Company:) Tj ET\n1 w 140 638 m 400 638 l S\n' +
    'BT /F1 11 Tf 72 600 Td (Insured:) Tj ET\n140 596 12 12 re S\n' +
    'BT /F1 11 Tf 72 520 Td (Signature:) Tj ET\n140 518 m 400 518 l S\n' +
    'BT /F1 11 Tf 72 480 Td (Date:) Tj ET\n140 478 m 300 478 l S\n');
  const page = '<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 6 0 R>>>>>>';
  objs.push(page, '<</Length ' + s.length + '>>stream\n' + s + '\nendstream', page,
            '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>');
  let out = '%PDF-1.4\n'; const offs = [];
  objs.forEach((o, i) => { offs.push(out.length); out += (i + 1) + ' 0 obj' + o + 'endobj\n'; });
  const x = out.length;
  out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' +
    offs.map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer<</Size ' + (objs.length + 1) + '/Root 1 0 R>>\nstartxref\n' + x + '\n%%EOF\n';
  return Buffer.from(out, 'latin1');
}
const FORM = WORK + '/Made-up Subcontract.pdf';
fs.writeFileSync(FORM, form());
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
// Edit starts on (1.1.60-w6c), but not on a phone: there Done brings the
// bottom bar back
async function editOff(page) {
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    await page.tap('#qsEditDone');
    await page.waitForTimeout(300);
  }
}
const SIGN = ['Done', 'Signature', 'Initials', 'Fill Text', 'Check Mark', 'Date', 'Delete', 'Undo', 'Redo', 'Save PDF',
  'Change Signature', 'Change Initials'];

// a finger: real touch events (the browser decides scroll or not)
async function finger(cdp, pts, ms = 16) {
  const at = (p) => [{ x: p[0], y: p[1], id: 1, radiusX: 4, radiusY: 4, force: 1 }];
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: at(pts[0]) });
  for (const p of pts.slice(1)) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: at(p) });
    await new Promise((r) => setTimeout(r, ms));
  }
  // the finger rests before it lifts (else Chrome reads a fling, and
  // swallows the next tap to stop it - a real finger on a phone doesn't)
  if (pts.length > 1) {
    await new Promise((r) => setTimeout(r, 150));
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: at(pts[pts.length - 1]) });
    await new Promise((r) => setTimeout(r, 150));
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await new Promise((r) => setTimeout(r, 60));
}
const line = (a, b, n = 12) => Array.from({ length: n + 1 }, (_, i) => [a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]);
const tap = (cdp, p) => finger(cdp, [p]);
// where a PDF point of page 1 is on the screen (inside the page's border)
const screenAt = (page, x, y) => page.evaluate(([x, y]) => {
  const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
  const v = pv.viewport.convertToViewportPoint(x, y), r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
  return [r.left + v[0], r.top + v[1]];
}, [x, y]);
const edits = (page) => page.evaluate(() => ({
  shapes: window.QSEdit.edits.shapes.map((s) => ({ kind: s.kind, what: s.what, x1: s.x1, y1: s.y1, x2: s.x2, y2: s.y2 })),
  texts: window.QSEdit.edits.texts.map((t) => ({ str: t.str, fs: !!t.fs, x: t.x, y: t.y, size: t.size })) }));
const tool = (page) => page.evaluate(() => window.QSEdit.tool());
const scrollTop = (page) => page.evaluate(() => document.getElementById('viewerContainer').scrollTop);

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(Object.assign({}, devices['iPhone 13'], { deviceScaleFactor: 1 }));
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto(`http://127.0.0.1:${srv.address().port}/`);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.waitForTimeout(800);
  await editOff(page);
  const order = await page.evaluate(() => [...document.querySelectorAll('#qsBottomBar button')].map((b) => b.textContent));
  say(order.slice(0, 5).join(',') === 'Open,Edit,Save PDF,Fill & Sign,Takeoff',
      'bottom bar: Fill & Sign after Save PDF, before Takeoff (' + order.join(', ') + ')');
  // no PDF yet: asks for one, never a dead button
  await page.tap('#qsWebSign');
  await page.waitForTimeout(300);
  say(!(await page.evaluate(() => document.body.classList.contains('qsSigning'))), 'no PDF open: Fill & Sign asks for one');

  await page.setInputFiles('#fileInput', FORM);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);

  // 1) the sheet
  await page.tap('#qsWebSign');
  await page.waitForTimeout(500);
  const bar = await page.evaluate(() => {
    const b = document.getElementById('qsSignBar'), r = b.getBoundingClientRect();
    const v = document.getElementById('viewerContainer').getBoundingClientRect();
    return { shown: getComputedStyle(b).display !== 'none', top: r.top, bottom: r.bottom, vb: v.bottom,
             bottomBar: getComputedStyle(document.getElementById('qsBottomBar')).display,
             btns: [...b.querySelectorAll('button')].map((x) => { const q = x.getBoundingClientRect(); return { t: x.textContent, w: q.width, h: q.height }; }),
             over: document.documentElement.scrollWidth - innerWidth };
  });
  say(bar.shown && bar.bottomBar === 'none' && Math.abs(bar.bottom - 664) < 2,
      'Fill & Sign: its sheet along the bottom, in the bottom bar\'s place');
  say(bar.btns.map((b) => b.t).join(',') === SIGN.join(','), 'the desktop\'s tools in its order: ' + bar.btns.map((b) => b.t).join(', '));
  say(bar.btns.every((b) => b.w >= 44 && b.h >= 44), 'every button at least 44 x 44');
  say(Math.abs(bar.vb - bar.top) < 2, 'the page ends above the sheet ' + JSON.stringify({ vb: bar.vb, top: bar.top }));
  say(bar.over <= 0, 'nothing runs off the side');
  await page.screenshot({ path: WORK + '/1-sheet.png' });

  // 2) a swipe scrolls, nothing is placed
  let s0 = await scrollTop(page);
  await finger(cdp, line([200, 500], [200, 250], 10));
  await page.waitForTimeout(600);
  let s1 = await scrollTop(page);
  say(s1 > s0 + 50, 'a finger swipe still scrolls the page (' + Math.round(s0) + ' -> ' + Math.round(s1) + ')');
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop = 0; });
  await page.waitForTimeout(300);

  // 3) Signature: drawn with a finger the first time
  await page.tap('#qsSignBar [data-fs=fs_signature]');
  await page.waitForSelector('#qsSignPad canvas', { timeout: 3000 });
  await page.waitForTimeout(200);
  await page.screenshot({ path: WORK + '/2-pad.png' });
  const pad = await page.evaluate(() => { const r = document.querySelector('#qsSignPad canvas').getBoundingClientRect();
    return { x: r.left, y: r.top, w: r.width, h: r.height }; });
  say(pad.w >= 340 && pad.h >= 150, 'the pad is wide enough to sign on (' + Math.round(pad.w) + ' x ' + Math.round(pad.h) + ')');
  const P = (u, v) => [pad.x + u * pad.w, pad.y + v * pad.h];
  const wave = Array.from({ length: 30 }, (_, i) => P(0.1 + i * 0.025, 0.6 - Math.sin(i / 3) * 0.25));
  await finger(cdp, wave);
  await finger(cdp, line(P(0.3, 0.75), P(0.85, 0.7), 10));
  await page.waitForTimeout(150);
  await page.screenshot({ path: WORK + '/3-pad-drawn.png' });
  await page.tap('#qsSignPad [data-a=save]');
  await page.waitForTimeout(300);
  const kept = await page.evaluate(() => JSON.parse(localStorage.getItem('qsSign:signature') || 'null'));
  say(kept && kept.strokes.length === 2 && kept.w === 1, 'the signature is kept on this device (2 strokes)');
  say(await tool(page) === 'fs_signature', 'Signature is picked once it is drawn');
  const hint = await page.evaluate(() => document.getElementById('qsSignNote').textContent);
  say(/Tap where your signature goes/.test(hint), 'the sheet says what to do: ' + hint);

  // a swipe with Signature picked: scrolls, places nothing
  s0 = await scrollTop(page);
  await finger(cdp, line([200, 450], [200, 300], 10));
  await page.waitForTimeout(600);
  s1 = await scrollTop(page);
  let e = await edits(page);
  say(s1 > s0 + 30 && e.shapes.length === 0, 'with Signature picked a swipe still scrolls and places nothing');
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop = 0; });
  await page.waitForTimeout(300);

  // 4) a tap puts it on the signature line
  let at = await screenAt(page, 230, 530);
  await tap(cdp, at);
  await page.waitForTimeout(300);
  e = await edits(page);
  const sig = e.shapes[0];
  // the desktop's size: 150 pt wide, at most 50 high
  const sw = sig && sig.x2 - sig.x1, sh = sig && sig.y2 - sig.y1;
  say(e.shapes.length === 1 && sig.kind === 'ink' && sig.what === 'signature' &&
      Math.abs((sig.x1 + sig.x2) / 2 - 230) < 3 && Math.abs((sig.y1 + sig.y2) / 2 - 530) < 3 &&
      sw <= 150.5 && sh <= 50.5 && (Math.abs(sw - 150) < 0.5 || Math.abs(sh - 50) < 0.5),
      'a tap puts the signature there, the desktop\'s size (' + Math.round(sw) + ' x ' + Math.round(sh) + ' pt)');
  say(await tool(page) === 'fs', 'then Signature is put down (one per tap)');
  const handles = await page.evaluate(() => ({ del: !!document.querySelector('.qsFsHits [data-fs=delete]'),
    rs: !!document.querySelector('.qsFsHits [data-fs=resize]') }));
  say(handles.del && handles.rs, 'the placed signature shows its corner and its x');
  await page.screenshot({ path: WORK + '/4-placed.png' });

  // 5) drag it with a finger: it moves, the page does not scroll
  s0 = await scrollTop(page);
  at = await screenAt(page, 230, 530);
  await finger(cdp, line(at, [at[0] + 40, at[1] - 20], 8));
  await page.waitForTimeout(300);
  e = await edits(page);
  s1 = await scrollTop(page);
  const moved = e.shapes[0];
  say(moved.x1 > sig.x1 + 20 && moved.y1 > sig.y1 + 8 && Math.abs(s1 - s0) < 2,
      'a finger drags it (' + Math.round(moved.x1 - sig.x1) + ', ' + Math.round(moved.y1 - sig.y1) + ' pt) and the page stays put');

  // 6) the corner resizes it, keeping its shape
  const corner = await page.evaluate(() => { const c = document.querySelector('.qsFsHits [data-fs=resize]'); const r = c.getBoundingClientRect();
    return [r.left + r.width / 2, r.top + r.height / 2]; });
  await finger(cdp, line(corner, [corner[0] - 40, corner[1] - 10], 8));
  await page.waitForTimeout(300);
  e = await edits(page);
  const rs = e.shapes[0];
  const ratio0 = (moved.x2 - moved.x1) / (moved.y2 - moved.y1), ratio1 = (rs.x2 - rs.x1) / (rs.y2 - rs.y1);
  say(rs.x2 - rs.x1 < moved.x2 - moved.x1 - 10 && Math.abs(ratio0 - ratio1) < 0.05,
      'the corner resizes it (' + Math.round(moved.x2 - moved.x1) + ' -> ' + Math.round(rs.x2 - rs.x1) + ' pt wide), same shape');

  // 7) Fill Text: tap, type
  await page.tap('#qsSignBar [data-fs=fs_text]');
  at = await screenAt(page, 150, 645);
  await tap(cdp, at);
  await page.waitForTimeout(200);
  const box = await page.evaluate(() => !!document.getElementById('qsTextBox') && document.activeElement.id);
  say(box === 'qsTextBox', 'Fill Text: a tap opens a box to type in');
  await page.keyboard.type('Made-up Mechanical LLC');
  await page.keyboard.press('Enter');
  await page.waitForTimeout(200);
  e = await edits(page);
  say(e.texts.some((t) => t.fs && t.str === 'Made-up Mechanical LLC'), 'the text is on the page');
  say(await tool(page) === 'fs_text', 'Fill Text stays picked for the next box');

  // 8) Check Mark: tap the box
  await page.tap('#qsSignBar [data-fs=fs_check]');
  at = await screenAt(page, 146, 602);
  await tap(cdp, at);
  await page.waitForTimeout(200);
  e = await edits(page);
  const chk = e.shapes.find((s) => s.what === 'check');
  say(chk && Math.abs(chk.x2 - chk.x1 - 12) < 1, 'Check Mark: a tap checks the box');

  // 9) Date
  await page.tap('#qsSignBar [data-fs=fs_date]');
  at = await screenAt(page, 150, 482);
  await tap(cdp, at);
  await page.waitForTimeout(200);
  e = await edits(page);
  const d = new Date(), z = (n) => String(n).padStart(2, '0');
  const todayStr = z(d.getMonth() + 1) + '/' + z(d.getDate()) + '/' + d.getFullYear();
  say(e.texts.some((t) => t.str === todayStr), 'Date: today, as the desktop writes it (' + todayStr + ')');
  await page.screenshot({ path: WORK + '/5-filled.png' });

  // 10) the x deletes; Delete with nothing picked says what to do
  await page.tap('#qsSignBar [data-fs=fs_date]');           // put Date down
  at = await screenAt(page, 450, 400);
  await tap(cdp, at);                                         // tap off: lets go
  await page.waitForTimeout(150);
  await page.tap('#qsSignBar #qsSignDelete');
  const n1 = await page.evaluate(() => document.getElementById('qsSignNote').textContent);
  say(/Tap what you placed first/.test(n1), 'Delete with nothing picked says what to do');
  const dateAt = await page.evaluate((s) => { const t = window.QSEdit.edits.texts.find((x) => x.str === s);
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0); const v = pv.viewport.convertToViewportPoint(t.x + 10, t.y + 3);
    const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect(); return [r.left + v[0], r.top + v[1]]; }, todayStr);
  await tap(cdp, dateAt);
  await page.waitForTimeout(200);
  const x = await page.evaluate(() => { const c = document.querySelector('.qsFsHits [data-fs=delete]'); if (!c) return null; const r = c.getBoundingClientRect();
    return [r.left + r.width / 2, r.top + r.height / 2]; });
  if (x) await tap(cdp, x);
  await page.waitForTimeout(200);
  e = await edits(page);
  say(x && !e.texts.some((t) => t.str === todayStr), 'tap the date, then its x: it is gone');
  // a placed text tapped twice opens to change
  const textAt = await page.evaluate(() => { const t = window.QSEdit.edits.texts.find((x) => x.fs);
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0); const v = pv.viewport.convertToViewportPoint(t.x + 10, t.y + 3);
    const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect(); return [r.left + v[0], r.top + v[1]]; });
  await tap(cdp, textAt);
  await page.waitForTimeout(150);
  const once = await page.evaluate(() => !!document.getElementById('qsTextBox'));
  await tap(cdp, textAt);
  await page.waitForTimeout(150);
  const twice = await page.evaluate(() => !!document.getElementById('qsTextBox'));
  say(!once && twice, 'a placed text: one tap picks it, a second tap opens it to change');
  await page.keyboard.press('Enter');
  // put it back for the saved file
  await page.tap('#qsSignBar [data-fs=fs_date]');
  await tap(cdp, await screenAt(page, 150, 482));
  await page.waitForTimeout(200);

  // 11) Save PDF: all of it in the file
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }), page.tap('#qsSignSave')]);
  const saved = fs.readFileSync(await dl.path());
  fs.writeFileSync(WORK + '/signed.pdf', saved);
  const read = await page.evaluate(async (b64) => {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const lib = window.pdfjsLib;
    const pdf = await lib.getDocument({ data: bytes }).promise;
    const p = await pdf.getPage(1);
    const tc = await p.getTextContent();
    const ops = await p.getOperatorList();
    const strokes = ops.fnArray.filter((f) => f === lib.OPS.stroke).length;
    const colors = ops.fnArray.map((f, i) => f === lib.OPS.setStrokeRGBColor ? JSON.stringify(ops.argsArray[i]) : null).filter(Boolean);
    return { text: tc.items.map((t) => t.str).join(' | '), strokes, colors };
  }, saved.toString('base64'));
  say(read.text.includes('Made-up Mechanical LLC') && read.text.includes(todayStr), 'saved: the text and the date are in the PDF\'s text');
  // the form's own lines are 4 strokes; the signature 2 more, the check 1
  say(read.strokes >= 7 && read.colors.some((c) => /0d1f78/i.test(c) || c === JSON.stringify({ 0: 13, 1: 31, 2: 120 })),
      'saved: the signature and the check mark are drawn in the PDF (' + read.strokes + ' strokes, ' + read.colors.join(' ') + ')');
  // the saved page, as a picture
  await page.evaluate(async (b64) => {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const pdf = await window.pdfjsLib.getDocument({ data: bytes }).promise;
    const p = await pdf.getPage(1); const vp = p.getViewport({ scale: 1.5 });
    const c = document.createElement('canvas'); c.width = vp.width; c.height = vp.height; c.id = 'qsTestOut';
    await p.render({ canvasContext: c.getContext('2d'), viewport: vp }).promise;
    window.__out = c.toDataURL('image/png');
  }, saved.toString('base64'));
  const png = await page.evaluate(() => window.__out);
  fs.writeFileSync(WORK + '/6-saved-page.png', Buffer.from(png.split(',')[1], 'base64'));

  // 12) Done: the bottom bar is back
  await page.tap('#qsSignDone');
  await page.waitForTimeout(400);
  const after = await page.evaluate(() => ({ signing: document.body.classList.contains('qsSigning'),
    bottom: getComputedStyle(document.getElementById('qsBottomBar')).display, tool: window.QSEdit.tool() }));
  say(!after.signing && after.bottom !== 'none' && after.tool === null, 'Done: the bottom bar is back');

  // 13) the signature is still there after a reload
  await page.reload();
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  say(await page.evaluate(() => !!(window.QSSign.saved('signature') || {}).strokes), 'the signature is remembered after a reload');
  await page.setInputFiles('#fileInput', FORM);
  await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(500);
  await editOff(page);
  await page.tap('#qsWebSign');
  await page.tap('#qsSignBar [data-fs=fs_signature]');
  await page.waitForTimeout(200);
  say(!(await page.$('#qsSignPad')) && await tool(page) === 'fs_signature', 'next time: Signature goes straight to the tap (no pad)');
  say(errs.length === 0, 'no page errors (phone)' + (errs.length ? ': ' + errs.join(' / ') : ''));
  await ctx.close();

  // 14) an iPad (the iPad layout, web-tablet.js), with a finger
  const ictx = await browser.newContext(Object.assign({}, devices['iPad (gen 7)'], { deviceScaleFactor: 1 }));
  const ip = await ictx.newPage();
  const icdp = await ictx.newCDPSession(ip);
  const ierrs = []; ip.on('pageerror', (e) => ierrs.push(String(e)));
  await ip.goto(`http://127.0.0.1:${srv.address().port}/`);
  await ip.waitForSelector('#qsWelcome', { timeout: 20000 });
  await ip.setInputFiles('#fileInput', FORM);
  await ip.waitForFunction(() => window.PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'), null, { timeout: 20000 });
  await ip.waitForTimeout(600);
  say(await ip.evaluate(() => document.body.classList.contains('qsTablet')), 'iPad: the iPad layout is on');
  await tap(icdp, await ip.evaluate(() => { const r = document.getElementById('qsWebSign').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }));
  await ip.waitForTimeout(300);
  const ibtn = (sel) => ip.evaluate((sel) => { const r = document.querySelector(sel).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, sel);
  say(await ip.evaluate(() => document.body.classList.contains('qsSigning')), 'iPad: a finger on Fill & Sign opens its bar');
  await tap(icdp, await ibtn('#qsSignBar [data-fs=fs_check]'));
  await tap(icdp, await screenAt(ip, 146, 602));
  await ip.waitForTimeout(200);
  await tap(icdp, await ibtn('#qsSignBar [data-fs=fs_date]'));
  await tap(icdp, await screenAt(ip, 150, 482));
  await ip.waitForTimeout(200);
  await tap(icdp, await ibtn('#qsSignBar [data-fs=fs_text]'));
  await tap(icdp, await screenAt(ip, 150, 645));
  await ip.waitForTimeout(200);
  const ibox = await ip.evaluate(() => document.activeElement && document.activeElement.id);
  await ip.keyboard.type('Made-up Mechanical LLC');
  await ip.keyboard.press('Enter');
  await ip.waitForTimeout(200);
  let ie = await edits(ip);
  say(ie.shapes.some((x) => x.what === 'check'), 'iPad: Check Mark - a finger tap checks the box');
  say(ie.texts.some((t) => t.str === todayStr), 'iPad: Date - a finger tap puts today\'s date');
  say(ibox === 'qsTextBox' && ie.texts.some((t) => t.str === 'Made-up Mechanical LLC'), 'iPad: Fill Text - a finger tap opens a box, typing fills it');
  // pick the date with a finger, then the bar's Delete
  await tap(icdp, await ibtn('#qsSignBar [data-fs=fs_text]'));          // put Fill Text down
  await ip.waitForTimeout(150);
  const idate = await ip.evaluate((s) => { const t = window.QSEdit.edits.texts.find((x) => x.str === s);
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0); const v = pv.viewport.convertToViewportPoint(t.x + 10, t.y + 3);
    const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect(); return [r.left + v[0], r.top + v[1]]; }, todayStr);
  await tap(icdp, idate);
  await ip.waitForTimeout(150);
  const ipicked = await ip.evaluate(() => (window.QSEdit.picked() || {}).str);
  await tap(icdp, await ibtn('#qsSignDelete'));
  await ip.waitForTimeout(150);
  ie = await edits(ip);
  say(ipicked === todayStr && !ie.texts.some((t) => t.str === todayStr), 'iPad: a finger picks the date and the bar\'s Delete deletes it');
  // the check mark: drag it, then its x
  const ichk = ie.shapes.find((x) => x.what === 'check');
  const c0 = await screenAt(ip, (ichk.x1 + ichk.x2) / 2, (ichk.y1 + ichk.y2) / 2);
  await finger(icdp, line(c0, [c0[0] + 60, c0[1]], 8));
  await ip.waitForTimeout(200);
  ie = await edits(ip);
  const ichk2 = ie.shapes.find((x) => x.what === 'check');
  say(ichk2 && ichk2.x1 > ichk.x1 + 20, 'iPad: a finger drags the check mark');
  const ix = await ibtn('.qsFsHits [data-fs=delete]');
  await tap(icdp, ix);
  await ip.waitForTimeout(150);
  ie = await edits(ip);
  say(!ie.shapes.some((x) => x.what === 'check'), 'iPad: its red x deletes it');
  await ip.screenshot({ path: WORK + '/8-ipad.png' });
  // Edit's own Delete on the iPad: a shape picked with Select, then Delete
  await tap(icdp, await ibtn('#qsSignDone'));
  await ip.waitForTimeout(200);
  // (Done put Edit back as it was; on if it is off)
  if (!(await ip.evaluate(() => document.body.classList.contains('qsEditing')))) await tap(icdp, await ibtn('#qsWebEdit'));
  await ip.waitForTimeout(300);
  await ip.evaluate(() => { window.QSEdit.edits.shapes.push({ id: 9999, page: 0, kind: 'rect', x1: 300, y1: 300, x2: 400, y2: 360, color: '#d32f2f', width: 1.5 }); window.QSEdit.setTool('select'); });
  await ip.waitForTimeout(150);
  await tap(icdp, await screenAt(ip, 300, 330));
  await ip.waitForTimeout(150);
  const rp = await ip.evaluate(() => (window.QSEdit.picked() || {}).kind);
  const del = await ip.evaluate(() => { const b = document.getElementById('qsEditDelete'); const r = b.getBoundingClientRect(); return r.width ? [r.left + r.width / 2, r.top + r.height / 2] : null; });
  if (del) await tap(icdp, del);
  await ip.waitForTimeout(150);
  ie = await edits(ip);
  say(rp === 'rect' && del && !ie.shapes.some((x) => x.kind === 'rect'), 'iPad: Edit\'s Delete deletes the shape picked with Select');
  say(ierrs.length === 0, 'no page errors (iPad)' + (ierrs.length ? ': ' + ierrs.join(' / ') : ''));
  await ictx.close();

  // 15) a desktop window
  const dctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const dp = await dctx.newPage();
  const derrs = []; dp.on('pageerror', (e) => derrs.push(String(e)));
  await dp.goto(`http://127.0.0.1:${srv.address().port}/`);
  await dp.waitForSelector('#qsWelcome', { timeout: 20000 });
  await dp.setInputFiles('#fileInput', FORM);
  await dp.waitForFunction(() => window.PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'), null, { timeout: 20000 });
  await dp.waitForTimeout(600);
  const ids = await dp.evaluate(() => [...document.getElementById('toolbarViewerRight').children].map((c) => c.id).filter(Boolean));
  const iS = ids.indexOf('qsWebSavePdf'), iF = ids.indexOf('qsWebSign'), iT = ids.indexOf('qsTakeoffBtn');
  say(iS >= 0 && iF === iS + 1 && (iT < 0 || iT > iF), 'desktop: Fill & Sign on the toolbar after Save PDF (' + ids.slice(0, 6).join(', ') + ')');
  const ed0 = await dp.evaluate(() => document.body.classList.contains('qsEditing'));
  await dp.click('#qsWebSign');
  await dp.waitForTimeout(400);
  const dbar = await dp.evaluate(() => {
    const b = document.getElementById('qsSignBar').getBoundingClientRect();
    const t = document.getElementById('toolbarContainer').getBoundingClientRect();
    const v = document.getElementById('viewerContainer').getBoundingClientRect();
    return { top: b.top, tb: t.bottom, bb: b.bottom, vt: v.top, editing: document.body.classList.contains('qsEditing'),
             editBar: getComputedStyle(document.getElementById('qsEditBar')).display };
  });
  say(Math.abs(dbar.top - dbar.tb) < 2 && Math.abs(dbar.vt - dbar.bb) < 2 && !dbar.editing && dbar.editBar === 'none',
      'desktop: the bar sits under the toolbar, the page under it, Edit\'s bar steps aside ' + JSON.stringify(dbar));
  await dp.screenshot({ path: WORK + '/7-desktop.png' });
  await dp.click('#qsSignDone');
  await dp.waitForTimeout(300);
  const ed1 = await dp.evaluate(() => document.body.classList.contains('qsEditing'));
  say(ed0 === ed1, 'desktop: Done puts Edit back as it was (' + ed0 + ')');
  // Edit pressed while signing: Fill & Sign gives way
  await dp.click('#qsWebSign');
  if (ed0) { await dp.waitForTimeout(200); }
  await dp.click('#qsWebEdit');
  await dp.waitForTimeout(300);
  const both = await dp.evaluate(() => document.body.classList.contains('qsSigning') && document.body.classList.contains('qsEditing'));
  say(!both, 'Edit pressed while signing: never both bars at once');
  // every width from a small tablet up: the toolbar's buttons all on screen
  await dp.click('#qsSignDone').catch(() => {});
  const off = [];
  for (const w of [700, 720, 760, 800, 900, 959, 960, 1024, 1099, 1100, 1280]) {
    await dp.setViewportSize({ width: w, height: 800 });
    await dp.waitForTimeout(150);
    const o = await dp.evaluate(() => [...document.querySelectorAll('#toolbarViewerRight button, #editorModeButtons button')]
      .filter((x) => x.offsetParent && x.getBoundingClientRect().width && x.getBoundingClientRect().right > innerWidth)
      .map((x) => x.id));
    if (o.length) off.push(w + ': ' + o.join(' '));
  }
  say(!off.length, 'desktop and tablet widths: no toolbar button pushed off the edge' + (off.length ? ' - ' + off.join('; ') : ''));
  say(derrs.length === 0, 'no page errors (desktop)' + (derrs.length ? ': ' + derrs.join(' / ') : ''));

  await browser.close();
  srv.close();
  console.log('pictures in ' + WORK);
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL ' + (e && e.message)); srv.close(); process.exit(1); });
