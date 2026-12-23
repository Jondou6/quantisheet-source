// QuantiSheet on the web: Takeoff Areas (Dec 23) on an iPhone, an iPad, an Android phone and
// a desktop browser.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/tareas_run.js DIR [PICTURES_DIR]
//
// Two named boxes (Building A, Building B), a slab, counts and a wall run, and the totals split
// by area in the panel and in Quantities by Area (CSV); Erase and Undo; what is sent to the
// computer carries the areas and the desktop engine splits the quantities the same way.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-tareas-test-'));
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
    const ctx = await browser.newContext({ ...dev, acceptDownloads: true });
    // the error-report question was answered before (it would cover the panel)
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
    const at = async (fx, fy) => {
      const x = box.x + box.w * fx, y = box.y + box.h * fy;
      if (touch) await page.touchscreen.tap(x, y); else await page.mouse.click(x, y);
      await page.waitForTimeout(250);
    };
    // two Takeoff Areas side by side
    await press('#qsTools button[data-tool=tarea]');
    say(await page.isVisible('#qsAreaName'), name + ': Takeoff Area asks for the area name');
    say(/name/.test(await page.textContent('#qsHint')), name + ': the hint says to type the name, then two corners');
    await at(0.05, 0.1);                 // no name yet: nothing happens
    say(await page.evaluate(() => window.QSTakeoff.areas().length) === 0, name + ': no area without a name');
    await page.fill('#qsAreaName', 'Building A');
    await at(0.05, 0.1); await at(0.35, 0.8);
    await page.fill('#qsAreaName', 'Building B');
    await at(0.37, 0.1); await at(0.6, 0.8);
    const areas = await page.evaluate(() => window.QSTakeoff.areas());
    say(areas.length === 2 && areas[0].name === 'Building A' && areas[1].name === 'Building B', name + ': two Takeoff Areas drawn');
    // a slab in A, counts in both, a wall run from A into B (its middle in B)
    await page.fill('#qsGroup', 'Slab');
    await press('#qsTools button[data-tool=rect]');
    await at(0.1, 0.3); await at(0.2, 0.5);
    await page.fill('#qsGroup', 'Outlets');
    await press('#qsTools button[data-tool=count]');
    await at(0.25, 0.6); await at(0.27, 0.6); await at(0.5, 0.6);
    await press('#qsTools button[data-tool=count]');
    await page.fill('#qsGroup', 'Wall');
    await press('#qsTools button[data-tool=length]');
    await at(0.25, 0.7); await at(0.56, 0.7);
    await press('#qsDone');
    const by = await page.evaluate(() => window.QSTakeoff.byArea());
    const L = Object.fromEntries(by.lines.map((l) => [l.group, l]));
    say(JSON.stringify(by.cols) === '["Building A","Building B"]', name + ': columns ' + JSON.stringify(by.cols));
    say(L.Slab && Object.keys(L.Slab.by).join() === 'Building A' && L.Slab.by['Building A'] > 10, name + ': Slab in Building A ' + JSON.stringify(L.Slab && L.Slab.by));
    say(L.Outlets && L.Outlets.by['Building A'] === 2 && L.Outlets.by['Building B'] === 1, name + ': Outlets 2 in A, 1 in B');
    say(L.Wall && Object.keys(L.Wall.by).join() === 'Building B', name + ': the wall run counts where its middle is (B)');
    const panelText = await page.textContent('#qsByArea');
    say(/By Takeoff Area/.test(panelText) && /Building A: .*Outlets 2 ea/.test(panelText), name + ': the panel splits the totals: ' + panelText.slice(0, 120));
    const [dl] = await Promise.all([page.waitForEvent('download'), press('#qsAreasCsv')]);
    const csv = fs.readFileSync(await dl.path(), 'utf8');
    say(/"Item","Unit","Building A","Building B","Total"/.test(csv) && /"Outlets","ea","2","1","3"/.test(csv), name + ': ' + dl.suggestedFilename() + ' downloads');
    // Erase a box by its name; Undo brings it back
    await press('#qsTools button[data-tool=erase]');
    const lab = await page.evaluate(() => { const t = [...document.querySelectorAll('svg.qsTakeoff [data-area] text')].find((x) => x.textContent === 'Building B'); const r = t.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; });
    if (touch) await page.touchscreen.tap(lab.x, lab.y); else await page.mouse.click(lab.x, lab.y);
    await page.waitForTimeout(250);
    say(await page.evaluate(() => window.QSTakeoff.areas().length) === 1, name + ': Erase takes a Takeoff Area off (tap its name)');
    await press('#qsUndo');
    say(await page.evaluate(() => window.QSTakeoff.areas().length) === 2, name + ': Undo brings it back');
    await press('#qsTools button[data-tool=erase]');
    // what goes to the computer carries the areas; the desktop engine makes them markups
    const data = await page.evaluate(() => window.QSTakeoff.data());
    say(Array.isArray(data.areas) && data.areas.length === 2, name + ': Save Job / Save for QuantiSheet carry the areas');
    if (name === 'desktop') {
      const dj = path.join(WORK, 'data.json'); fs.writeFileSync(dj, JSON.stringify(data));
      const out = require('child_process').execFileSync('python3', ['-c', `
import json, sys, fitz
sys.path.insert(0, ${JSON.stringify(path.resolve(__dirname, '..', '..'))})
from app import annotate, webmarks, takeoffareas
doc = fitz.open(${JSON.stringify(PDF)})
marks, skipped = webmarks.build(doc, json.load(open(${JSON.stringify(dj)})))
for pno, kind, pl in marks:
    annotate.apply_op(doc, annotate.new_op(kind, pno, **pl), fresh=True)
cols, lines = takeoffareas.table(doc)
print(json.dumps({"cols": cols, "lines": {l["item"]: l["by"] for l in lines}}))
`]).toString();
      const got = JSON.parse(out.trim().split('\n').pop());
      say(JSON.stringify(got.cols) === '["Building A","Building B"]' && got.lines.Outlets['Building A'] === 2 && got.lines.Outlets['Building B'] === 1 &&
          Object.keys(got.lines.Wall).join() === 'Building B', 'desktop takes them in: the same split on a computer ' + JSON.stringify(got));
    }
    // reloading the job's takeoff keeps them
    await page.evaluate((d) => window.QSTakeoff.load(d), data);
    say(await page.evaluate(() => window.QSTakeoff.areas().length) === 2, name + ': a job opened again keeps its Takeoff Areas');
    if (PICS) await page.screenshot({ path: path.join(PICS, name + '-takeoff-areas.png') });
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
