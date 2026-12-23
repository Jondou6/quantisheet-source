// QuantiSheet on the web: Copy Several Times (Dec 23) on an iPhone, an iPad, an Android phone and a
// desktop browser.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/copyrep_run.js DIR [PICTURES_DIR]
//
// A run picked with Copy As and copied 3 times 10' apart to the right gives 4 runs, each 10 ft
// (at the page's scale) right of the one before; a count copied 2 times down gives 3; Undo takes
// each batch back at once.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-rep-test-'));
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
    const ax = box.w * 0.15, y = box.h * 0.3, L = box.w * 0.1;
    await page.fill('#qsGroup', 'Header');
    await press('#qsTools button[data-tool=length]');
    await at(ax, y); await at(ax + L, y);
    await press('#qsDone');
    await press('#qsTools button[data-tool=copy]');
    await at(ax + L / 2, y);
    say(!(await page.evaluate(() => document.getElementById('qsCopy').hidden)), name + ': the picked run offers Copy several');
    await page.fill('#qsRepN', '3'); await page.fill('#qsRepGap', "10'"); await page.selectOption('#qsRepDir', 'Right');
    await press('#qsRepOk');
    const r = await page.evaluate(() => {
      const d = window.QSTakeoff.data(), ms = d.marks.filter((m) => m.group === 'Header');
      const sc = window.QSTakeoff.totals();
      return { xs: ms.map((m) => m.pts[0][0]), ys: ms.map((m) => m.pts[0][1]), lens: ms.length };
    });
    const ppu = await page.evaluate(() => { const m = window.QSTakeoff.data().marks[0]; const t = window.QSTakeoff.totals().find((x) => x.group === 'Header'); return t ? t.value / 4 : 0; });
    const gaps = r.xs.slice(1).map((x, i) => x - r.xs[i]);
    say(r.lens === 4 && gaps.every((g) => Math.abs(g - gaps[0]) < 1e-6) && r.ys.every((v) => Math.abs(v - r.ys[0]) < 1e-6), name + ': 4 runs, evenly apart in a row (' + gaps.map((g) => g.toFixed(1)).join(', ') + ' pt)');
    // the gap is 10 ft at the page's scale: compare with the run's own length
    const runPts = await page.evaluate(() => { const m = window.QSTakeoff.data().marks[0]; return Math.hypot(m.pts[1][0] - m.pts[0][0], m.pts[1][1] - m.pts[0][1]); });
    say(ppu > 0 && Math.abs(gaps[0] / runPts * ppu - 10) < 0.05, name + ': each copy is 10 ft on (' + (gaps[0] / runPts * ppu).toFixed(2) + ' ft)');
    say(/3 copies/.test(await page.textContent('#qsHint')), name + ': it says what it did');
    await press('#qsUndo');
    say(await page.evaluate(() => window.QSTakeoff.data().marks.length) === 1, name + ': one Undo takes the 3 copies back');
    // a count, copied 2 times down
    await page.fill('#qsGroup', 'Pier');
    await press('#qsTools button[data-tool=count]');
    await at(ax, y + 60);
    await press('#qsTools button[data-tool=count]');
    await press('#qsTools button[data-tool=copy]');
    await at(ax, y + 60);
    say(await page.evaluate(() => document.getElementById('qsOffRow').hidden), name + ': a count offers no offset copy');
    await page.fill('#qsRepN', '2'); await page.fill('#qsRepGap', "4'"); await page.selectOption('#qsRepDir', 'Down');
    await press('#qsRepOk');
    const piers = await page.evaluate(() => window.QSTakeoff.data().marks.filter((m) => m.group === 'Pier').map((m) => m.pts[0]));
    say(piers.length === 3 && piers[1][1] < piers[0][1] && Math.abs(piers[1][0] - piers[0][0]) < 1e-6, name + ': 3 piers going down the page');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-rep.png') });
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
