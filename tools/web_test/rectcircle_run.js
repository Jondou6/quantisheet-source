// QuantiSheet on the web: Rectangle Area and Circle Area (Dec 23) on an iPhone, an iPad, an
// Android phone and a desktop browser.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/rectcircle_run.js DIR [PICTURES_DIR]
//
// For each: open a made-up drawing, set a scale, take off a square slab by its two corners
// and a round tank pad from its center (radius half the square's side): two ordinary
// areas, the circle pi/4 of the square, and Undo takes the circle back.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-rectcircle-test-'));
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
  for (const [name, dev] of RUNS) {
    const ctx = await browser.newContext({ ...dev });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.setInputFiles('#fileInput', PDF);
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 1 && document.querySelector('.page canvas'), null, { timeout: 20000 });
    await page.waitForTimeout(700);
    const touch = !!dev.hasTouch;
    const press = (sel) => touch ? page.tap(sel) : page.click(sel);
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
    const side = Math.round(box.w * 0.2);
    // a square room by its two corners
    await page.fill('#qsGroup', 'Slab');
    await page.locator('#qsTools button[data-tool=rect]').scrollIntoViewIfNeeded();
    await press('#qsTools button[data-tool=rect]');
    say(/opposite corner/.test(await page.textContent('#qsHint')), name + ': Rectangle says to click two corners');
    await at(box.w * 0.15, box.h * 0.3);
    if (!touch) { await page.mouse.move(box.x + box.w * 0.15 + side / 2, box.y + box.h * 0.3 + side / 2); await page.waitForTimeout(200); }
    await at(box.w * 0.15 + side, box.h * 0.3 + side);
    // a round pad from its center: radius half the square's side
    await page.fill('#qsGroup', 'Tank Pad');
    await page.locator('#qsTools button[data-tool=circle]').scrollIntoViewIfNeeded();
    await press('#qsTools button[data-tool=circle]');
    await page.waitForTimeout(200);
    say(/center/.test(await page.textContent('#qsHint')), name + ': Circle says to click the center, then the edge');
    const cx = box.w * 0.15 + side / 2, cy = box.h * 0.3 + side * 1.7;   // below the square
    await at(cx, cy);
    await at(cx + side / 2, cy);
    const m = await page.evaluate(() => window.QSTakeoff.data().marks);
    const t = await page.evaluate(() => window.QSTakeoff.totals());
    const by = Object.fromEntries(t.map((r) => [r.group, r]));
    say(m.length === 2 && m[0].type === 'area' && m[0].pts.length === 4 && m[1].type === 'area' && m[1].pts.length === 72 &&
        !m.some((x) => 'start' in x), name + ': two areas: a 4-corner box and a 72-point circle');
    const sq = by.Slab ? by.Slab.value : 0, cir = by['Tank Pad'] ? by['Tank Pad'].value : 0;
    say(sq > 100 && Math.abs(cir / sq - Math.PI / 4) < 0.02, name + ': Slab ' + sq.toFixed(1) + ' sq ft, Tank Pad ' + cir.toFixed(1) +
        ' sq ft (pi/4 of the square: ' + (cir / sq).toFixed(4) + ')');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-rect-circle.png') });
    await page.locator('#qsUndo').scrollIntoViewIfNeeded();
    await press('#qsUndo');
    await page.waitForTimeout(200);
    say(await page.evaluate(() => window.QSTakeoff.data().marks.length) === 1, name + ': Undo takes the circle back');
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
