// Detail regions on QuantiSheet on the web (Dec 28, chief's takeoff brief;
// Jon: "YES"): a box around a detail drawn at another scale; what is
// measured inside it uses the detail's scale, outside it the sheet's own,
// which doesn't change. iPhone, iPad, Android and a computer:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/region_run.js DIR [PICS]
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-region-test-'));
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
    // a PDF point -> the screen, on the page as shown now
    const scr = (x, y) => page.evaluate(([x, y]) => {
      const pv = window.PDFViewerApplication.pdfViewer.getPageView(0), d = pv.div.getBoundingClientRect(), k = d.width / pv.viewport.width;
      const p = pv.viewport.convertToViewportPoint(x, y); return [d.left + p[0] * k, d.top + p[1] * k];
    }, [x, y]);
    const at = async (x, y) => { const [sx, sy] = await scr(x, y); if (touch) await page.touchscreen.tap(sx, sy); else await page.mouse.click(sx, sy); await page.waitForTimeout(250); };
    // the detail region: the right part of the plan, at 1/2" = 1'-0"
    await page.selectOption('#qsRegionScale', { label: '1/2" = 1\'-0"' });
    await press('#qsTools ~ * button[data-tool=region], button[data-tool=region]');
    await at(1000, 1450); await at(1600, 250);
    const rg = await page.evaluate(() => window.QSTakeoff.regions());
    say(rg.length === 1 && rg[0].sc.name === '1/2" = 1\'-0"' && rg[0].name === 'Detail 1', name + ': a detail region at 1/2" (' + JSON.stringify(rg.map((r) => r.name + ' ' + r.sc.name)) + ')');
    // 360 points along a grid line, inside the region and outside it
    await page.fill('#qsGroup', 'Inside');
    await press('button[data-tool=length]');
    await at(1400, 300); await at(1400, 660);
    if (touch) { await press('#qsDone'); } else { const [sx, sy] = await scr(1400, 660); await page.mouse.dblclick(sx, sy); }
    await page.waitForTimeout(300);
    await page.fill('#qsGroup', 'Outside');
    await press('button[data-tool=length]');
    await press('button[data-tool=length]');
    await at(200, 300); await at(200, 660);
    if (touch) { await press('#qsDone'); } else { const [sx, sy] = await scr(200, 660); await page.mouse.dblclick(sx, sy); }
    await page.waitForTimeout(300);
    const t = await page.evaluate(() => window.QSTakeoff.totals().map((r) => ({ g: r.group, v: r.value, u: r.unit })));
    const ins = t.find((r) => r.g === 'Inside'), out = t.find((r) => r.g === 'Outside');
    say(ins && out && Math.abs(out.v - 20) < 0.3 && Math.abs(ins.v - 10) < 0.3, name + ': inside the region it measures at 1/2" (10 ft), outside at the sheet\'s 1/4" (20 ft) ' + JSON.stringify(t));
    const sc = await page.evaluate(() => window.QSTakeoff.scaleOf(0));
    say(sc && Math.abs(sc.ppu - 18) < 0.01, name + ': the sheet\'s own scale stays 1/4"');
    const d = await page.evaluate(() => window.QSTakeoff.data());
    say(d.regions && d.regions.length === 1, name + ': the region goes to QuantiSheet with the takeoff');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-region.png') });
    await press('#qsUndo'); await press('#qsUndo'); await press('#qsUndo');
    say((await page.evaluate(() => window.QSTakeoff.regions())).length === 0, name + ': Undo takes the region back too');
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
