// QuantiSheet on the web: Set Typical Count (Dec 23) on an iPhone, an iPad, an Android phone and a
// desktop browser.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/typcount_run.js DIR [PICTURES_DIR]
//
// A run picked with Copy As and set to count 4 times totals 4x and says "x 4 typical"; a count set to
// 200 counts 200; Undo takes it back; the job data carries mult and loads it again.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-typc-test-'));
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
    const ax = box.w * 0.15, y = box.h * 0.4, L = box.w * 0.2;
    await page.fill('#qsGroup', 'Base');
    await press('#qsTools button[data-tool=length]');
    await at(ax, y); await at(ax + L, y);
    await press('#qsDone');
    const tot = (g) => page.evaluate((g) => { const t = window.QSTakeoff.totals().find((x) => x.group === g); return t ? [t.value, t.n] : [0, 0]; }, g);
    const one = (await tot('Base'))[0];
    await press('#qsTools button[data-tool=copy]');
    await at(ax + L / 2, y);
    say(await page.inputValue('#qsMult') === '1', name + ': the picked run counts once');
    await page.fill('#qsMult', '4');
    await press('#qsMultOk');
    const four = (await tot('Base'))[0];
    say(one > 5 && Math.abs(four - 4 * one) < 1e-6, name + ': set to 4, it totals 4x (' + one.toFixed(2) + ' -> ' + four.toFixed(2) + ')');
    say((await page.$$eval('svg text', (n) => n.map((x) => x.textContent))).some((t) => /x 4 typical/.test(t)), name + ': its label says x 4 typical');
    const d = await page.evaluate(() => window.QSTakeoff.data().marks[0].mult);
    say(d === 4, name + ': the job data carries it');
    await press('#qsUndo');
    say(Math.abs((await tot('Base'))[0] - one) < 1e-6, name + ': Undo takes it back');
    // a count standing for 200 (one tub drawn in a typical room)
    await page.fill('#qsGroup', 'Tub');
    await press('#qsTools button[data-tool=count]');
    await at(ax, y + 70);
    await press('#qsTools button[data-tool=copy]');
    await at(ax, y + 70);
    await page.fill('#qsMult', '200');
    await press('#qsMultOk');
    say((await tot('Tub'))[1] === 200, name + ': the count counts 200');
    // loaded again (a saved job opened), it keeps it
    await page.evaluate(() => window.QSTakeoff.load(window.QSTakeoff.data()));
    say((await tot('Tub'))[1] === 200, name + ': a job opened again keeps it');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-typc.png') });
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
