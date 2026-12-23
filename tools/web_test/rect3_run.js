// QuantiSheet on the web: Angled Rectangle (Dec 23) on an iPhone, an iPad, an Android phone and a
// desktop browser.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/rect3_run.js DIR [PICTURES_DIR]
//
// A box at 45 degrees taken off with three clicks (two corners of one side, then a point on
// the far side) is an ordinary 4-corner area equal to its two sides multiplied; Undo takes it back.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-rect3-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
// a made-up floor plan sheet: walls and a title block, 36 x 24 in
function plan() {
  let s = '2 w 0 0 0 RG\n';
  for (let k = 0; k < 6; k++) s += (200 + k * 300) + ' 300 m ' + (200 + k * 300) + ' 1400 l S\n';
  for (let k = 0; k < 4; k++) s += '200 ' + (300 + k * 360) + ' m 1700 ' + (300 + k * 360) + ' l S\n';
  s += 'BT /F1 40 Tf 2000 200 Td (A-101) Tj ET\nBT /F1 14 Tf 2000 260 Td (MADE-UP FLOOR PLAN  SCALE: 1/4" = 1\'-0") Tj ET\n';
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>',
    '<</Type/Page/Parent 2 0 R/MediaBox[0 0 2592 1728]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
    '<</Length ' + s.length + '>>stream\n' + s + '\nendstream', '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>'];
  let out = '%PDF-1.4\n'; const offs = [];
  objs.forEach((o, i) => { offs.push(out.length); out += (i + 1) + ' 0 obj' + o + 'endobj\n'; });
  const x = out.length;
  out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' +
    offs.map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer<</Size ' + (objs.length + 1) + '/Root 1 0 R>>\nstartxref\n' + x + '\n%%EOF\n';
  return Buffer.from(out, 'latin1');
}
const PDF = WORK + '/Made-up Floor Plan.pdf';
fs.writeFileSync(PDF, plan());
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
const RUNS = [['iphone', { ...devices['iPhone 13'] }],
              ['ipad', { ...devices['iPad Pro 11'] }],
              ['android', { ...devices['Pixel 7'] }],
              ['desktop', { viewport: { width: 1440, height: 900 } }]];


(async () => {
  const browser = await chromium.launch();
  const only = process.env.SIZE;
  for (const [name, dev] of RUNS) {
    if (only && only !== name) continue;
    const ctx = await browser.newContext({ ...dev });
    await ctx.addInitScript(() => { try { localStorage.setItem("qsTelemetry", JSON.stringify({ crash: false, usage: false })); } catch (e) { /* none */ } });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.setInputFiles('#fileInput', PDF);
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 1 && document.querySelector('.page canvas'), null, { timeout: 20000 });
    await page.waitForTimeout(700);
    const touch = !!dev.hasTouch;
    const press = async (sel) => { await page.locator(sel).scrollIntoViewIfNeeded(); return touch ? page.tap(sel) : page.click(sel); };
    if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
      await press(await page.evaluate(() => (document.getElementById('qsEditDone') || {}).offsetParent ? '#qsEditDone' : '#qsWebEdit'));
      await page.waitForTimeout(300);
    }
    await press('#qsTakeoffBtn');
    await page.waitForTimeout(600);
    await page.selectOption('#qsPreset', { label: '1/4" = 1\'-0"' });
    const box = await page.evaluate(() => {
      const c = document.querySelector('.page canvas').getBoundingClientRect();
      return { x: c.left, y: c.top, w: c.width, h: c.height };
    });
    const at = async (px, py) => {
      const x = box.x + px, y = box.y + py;
      if (touch) await page.touchscreen.tap(x, y); else await page.mouse.click(x, y);
      await page.waitForTimeout(300);
    };
    // a box at 45 degrees: side a-b, depth out to c (a point on the far side, slid along it)
    const k = Math.round(box.w * 0.09), ax = box.w * 0.2, ay = box.h * 0.7;
    const A = [ax, ay], B = [ax + k, ay - k], C = [B[0] + k * 0.6 + k * 0.2, B[1] + k * 0.6 - k * 0.2];
    await page.fill('#qsGroup', 'Slab');
    await press('#qsTools button[data-tool=rect3]');
    say(/opposite side/.test(await page.textContent('#qsHint')), name + ': Angled Rect says to click one side, then the opposite side');
    await at(A[0], A[1]);
    await at(B[0], B[1]);
    say(/opposite side/.test(await page.textContent('#qsHint')), name + ': after two corners it asks for the opposite side');
    if (!touch) { await page.mouse.move(box.x + C[0], box.y + C[1]); await page.waitForTimeout(200); }
    await at(C[0], C[1]);
    const m = await page.evaluate(() => window.QSTakeoff.data().marks);
    say(m.length === 1 && m[0].type === 'area' && m[0].pts.length === 4 && !('rect3' in m[0]), name + ': one area with four corners');
    // square corners, and the area total is the box's sides multiplied
    const P = m[0].pts, side = (i, j) => Math.hypot(P[j][0] - P[i][0], P[j][1] - P[i][1]);
    const dot = (P[1][0] - P[0][0]) * (P[2][0] - P[1][0]) + (P[1][1] - P[0][1]) * (P[2][1] - P[1][1]);
    say(Math.abs(dot) / (side(0, 1) * side(1, 2)) < 1e-6 && Math.abs(side(0, 1) - side(2, 3)) < 1e-6, name + ': the corners are square');
    say(Math.abs(side(1, 2) / side(0, 1) - 0.6) < 0.08, name + ': the depth is the far point\'s distance from the first side, not the click: ' + (side(1, 2) / side(0, 1)).toFixed(3));
    const t = await page.evaluate(() => window.QSTakeoff.totals());
    const ar = (t.find((x) => x.group === 'Slab') || {}).value || 0;
    say(ar > 10, name + ': it totals as an area (' + ar.toFixed(1) + ' sf)');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-rect3.png') });
    await press('#qsUndo');
    say(await page.evaluate(() => window.QSTakeoff.data().marks.length) === 0, name + ': Undo takes them back');
    const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    say(over <= 0, name + ': nothing runs off the side');
    say(!errs.length, name + ': no page errors' + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
