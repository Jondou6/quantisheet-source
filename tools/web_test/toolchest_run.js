// QuantiSheet on the web: the Tool Chest (Dec 11, "Tool
// Chest") on an iPhone, an iPad, an Android phone and a desktop browser.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/toolchest_run.js DIR [PICTURES_DIR]
//
// For each: open a made-up drawing, open Takeoff, set a scale, tap the
// Exterior Wall tool and click out a run (it takes the tool's name and
// colour), turn on Apply to tapped and tap the run with Interior Wall (it
// becomes Interior Wall), open a .qstools file the desktop saved (its set
// shows), Save as tool (into My Tools), and Save set file (a download).
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-toolchest-test-'));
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
const SET = WORK + '/Office Tools.qstools';
fs.writeFileSync(SET, JSON.stringify({ format: 'quantisheet-tool-sets', version: 1, sets: {
  'Office Tools': [
    { name: 'Demising Wall', tool: 'measure_polylength', color: [0.2, 0.2, 0.2], subject: 'Demising Wall' },
    { name: 'Carpet', tool: 'measure_area', color: [0.6, 0.3, 0.1], subject: 'Carpet', fields: { Product: 'CPT-1' } },
    { name: 'Sprinkler Heads', tool: 'count', color: [0.8, 0.1, 0.5], subject: 'Sprinkler Heads' },
    { name: 'Gyp Board Wall Area', tool: 'measure_wall', color: [0.5, 0.5, 0.5], subject: 'GWB', height: 9 },
    { name: 'RFI Cloud', tool: 'add_cloud', color: [0.9, 0, 0], subject: 'RFI', width: 2 },
    { name: 'Field Sketch', tool: 'add_ink', color: [0, 0, 0.8], subject: 'Sketch' },
    { name: 'Slab Outline', tool: 'add_polygon', color: [0.4, 0.4, 0.4], subject: 'Slab' },
    { name: 'Approved Stamp', tool: 'add_stamp', color: [0, 0.5, 0], subject: 'Stamp' }] } }));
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
    const ctx = await browser.newContext({ ...dev, acceptDownloads: true });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    // the first-run error reports bar (Dec 18) sits over the bottom of a phone: out of the way here
    await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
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
    // a scale for the page, from the list
    await page.selectOption('#qsPreset', { label: '1/4" = 1\'-0"' });
    const chips = await page.evaluate(() => [...document.querySelectorAll('#qsChestList button')].map((b) => b.textContent));
    say(chips.includes('Exterior Wall') && chips.includes('Doors'), name + ': the Tool Chest shows the default takeoff tools (' + chips.length + ')');
    const chipSel = (n) => `#qsChestList button:text-is("${n}")`;
    await page.locator('#qsChestList button', { hasText: 'Exterior Wall' }).first().scrollIntoViewIfNeeded();
    await page.locator('#qsChestList button', { hasText: 'Exterior Wall' }).first().click();
    const box = await page.evaluate(() => {
      const c = document.querySelector('.page canvas').getBoundingClientRect();
      return { x: c.left, y: c.top, w: c.width, h: c.height };
    });
    // two points on the drawing, then Done
    const pt = (fx, fy) => [box.x + box.w * fx, box.y + box.h * fy];
    for (const [fx, fy] of [[0.2, 0.35], [0.45, 0.35]]) {
      const [x, y] = pt(fx, fy);
      if (touch) await page.touchscreen.tap(x, y); else await page.mouse.click(x, y);
      await page.waitForTimeout(250);
    }
    await page.locator('#qsDone').scrollIntoViewIfNeeded();
    await press('#qsDone');
    await page.waitForTimeout(300);
    let m = await page.evaluate(() => window.QSTakeoff.data().marks);
    say(m.length === 1 && m[0].group === 'Exterior Wall' && JSON.stringify(m[0].color) === '[0.1,0.3,0.85]',
        name + ': a run drawn with Exterior Wall takes its name and colour (' + JSON.stringify(m[0] || null) + ')');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-1-drawn-with-a-tool.png') });
    // Apply to tapped: the run becomes Interior Wall
    await page.locator('#qsApply').scrollIntoViewIfNeeded();
    await page.locator('#qsApply').check();
    await page.locator('#qsChestList button', { hasText: 'Interior Wall' }).first().click();
    const [ax, ay] = pt(0.33, 0.35);
    if (touch) await page.touchscreen.tap(ax, ay); else await page.mouse.click(ax, ay);
    await page.waitForTimeout(300);
    m = await page.evaluate(() => window.QSTakeoff.data().marks);
    say(m.length === 1 && m[0].group === 'Interior Wall' && JSON.stringify(m[0].color) === '[0.85,0.1,0.1]',
        name + ': Apply to tapped turns the run into Interior Wall, keeping its size');
    // an area tool doesn't turn the run into an area
    await page.locator('#qsChestList button', { hasText: 'Flooring' }).first().click();
    if (touch) await page.touchscreen.tap(ax, ay); else await page.mouse.click(ax, ay);
    await page.waitForTimeout(200);
    m = await page.evaluate(() => window.QSTakeoff.data().marks);
    const hint = await page.evaluate(() => document.getElementById('qsHint').textContent);
    say(m[0].group === 'Interior Wall' && /only goes on an area measurement/.test(hint),
        name + ': an area tool leaves a length alone, and says why');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-2-apply-to-tapped.png') });
    await page.locator('#qsApply').uncheck();
    // a set file the desktop saved
    await page.setInputFiles('#qsSetFile', SET);
    await page.waitForTimeout(400);
    const after = await page.evaluate(() => ({ set: document.getElementById('qsSet').value,
      chips: [...document.querySelectorAll('#qsChestList button')].map((b) => [b.textContent, b.disabled]) }));
    say(after.set === 'Office Tools' && after.chips.some((c) => c[0] === 'Carpet' && !c[1]) &&
        // Dec 22: wall area measures here, a cloud draws with the editing
        // tools, a pen with Draw, a polygon with the editing tools; a stamp
        // tool is still desktop-only
        after.chips.some((c) => c[0] === 'Gyp Board Wall Area' && !c[1]) &&
        after.chips.some((c) => c[0] === 'RFI Cloud' && !c[1]) && after.chips.some((c) => c[0] === 'Field Sketch' && !c[1]) &&
        after.chips.some((c) => c[0] === 'Slab Outline' && !c[1]) && after.chips.some((c) => c[0] === 'Approved Stamp' && c[1]),
        name + ': a .qstools file opens; its wall-area, cloud, pen and polygon tools work here, its stamp tool is shown as desktop-only');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-3-opened-a-set-file.png') });
    // Save as tool, then Save set file
    await page.locator('#qsChestList button', { hasText: 'Sprinkler Heads' }).first().click();
    await page.fill('#qsGroup', 'Smoke Detectors');
    await page.locator('#qsSaveTool').scrollIntoViewIfNeeded();
    await press('#qsSaveTool');
    await page.waitForTimeout(200);
    const mine = await page.evaluate(() => JSON.parse(localStorage.getItem('qs-toolchest'))['My Tools']);
    say(mine && mine[0].name === 'Smoke Detectors' && mine[0].tool === 'count', name + ': Save as tool keeps it in My Tools');
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }), press('#qsSaveSet')]);
    const got = JSON.parse(fs.readFileSync(await dl.path(), 'utf8'));
    say(dl.suggestedFilename() === 'My Tools.qstools' && got.format === 'quantisheet-tool-sets' && got.sets['My Tools'],
        name + ': Save set file downloads a .qstools file the desktop opens');
    const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    say(over <= 0, name + ': nothing runs off the side');
    say(!errs.length, name + ': no page errors' + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL ' + (e && e.stack || e)); srv.close(); process.exit(1); });
