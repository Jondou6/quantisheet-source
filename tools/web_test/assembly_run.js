// One-click assemblies on QuantiSheet on the web (Dec 28, chief's takeoff
// brief; Jon: "YES"): a 13' x 13' room (169 sq ft) taken off as "Room 101",
// unpriced; Estimate > Assembly... offers Drywall - 1/2" Board (by Area):
// 6 boards at 10% waste, screws, mud, tape and labor, priced; 25% waste is
// 7 boards; Apply puts the room under the assembly, so the estimate shows
// the priced assembly and no $0 "Room 101" row; Undo takes it back.
// iPhone, iPad, Android and a computer:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/assembly_run.js DIR [PICS]
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PICS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-asm-test-'));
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
  if (PICS) fs.mkdirSync(PICS, { recursive: true });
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
    const press = async (sel) => { await page.locator(sel).first().scrollIntoViewIfNeeded(); return touch ? page.locator(sel).first().tap() : page.locator(sel).first().click(); };
    await page.evaluate(() => window.QSTakeoff.load({ scales: [{ page: 0, all: true, ppu: 10, unit: 'ft', name: 'made up' }],
      marks: [{ page: 0, type: 'area', pts: [[300, 400], [430, 400], [430, 530], [300, 530]], group: 'Room 101' }] }));
    await page.evaluate(() => window.QSEstimate.open());
    await page.waitForSelector('#qsEst tbody .asmb', { timeout: 240000 });
    const rows = () => page.$$eval('#qsEst > .box > .wrap > table tbody tr', (t) => t.map((r) => r.textContent.replace(/\s+/g, ' ').trim()));
    let r = await rows();
    say(r.some((x) => /Room 101/.test(x)), name + ': the unpriced room is in the estimate with an Assembly button');
    await press('#qsEst tbody .asmb');
    await page.waitForSelector('#qsEst .asm table', { timeout: 120000 });
    const lines = () => page.$$eval('#qsEst .asm tbody tr', (t) => t.map((r) => [...r.children].map((c) => c.textContent)));
    let L = await lines();
    const pick = await page.$eval('#qsEst .asm select', (s) => s.value);
    say(/Drywall - 1\/2" Board \(by Area\)/.test(pick), name + ': Drywall by area is offered first (' + pick + ')');
    const boards = (L) => (L.find((x) => x[0] === 'Drywall Boards') || [])[1];
    say(boards(L) === '6', name + ': 169 sq ft at 10% waste is 6 boards (' + boards(L) + ')');
    say(L.length === 6 && L.every((x) => x[5] !== '$0.00'), name + ': 6 priced lines, none $0 (' + L.map((x) => x[0] + ' ' + x[5]).join('; ') + ')');
    const total = await page.textContent('#qsEst .asm .t');
    say(/Total \$[1-9]/.test(total), name + ': ' + total);
    if (PICS) {
      if (touch) await page.evaluate(() => document.querySelector('#qsEst .asm table').scrollIntoView({ block: 'start' }));
      await page.screenshot({ path: PICS + '/assembly-' + name + '.png' });
    }
    await page.fill('#qsEst .asm input[data-a=waste]', '25');
    await page.evaluate(() => document.querySelector('#qsEst .asm input[data-a=waste]').dispatchEvent(new Event('change')));
    await page.waitForFunction(() => { const t = [...document.querySelectorAll('#qsEst .asm tbody tr')].find((r) => r.children[0].textContent === 'Drywall Boards'); return t && t.children[1].textContent === '7'; }, null, { timeout: 120000 }).catch(() => {});
    L = await lines();
    say(boards(L) === '7', name + ': 25% waste is 7 boards (' + boards(L) + ')');
    await press('#qsEst .asm [data-a=apply]');
    await page.waitForFunction(() => !document.querySelector('#qsEst .asm') && /Board \(by Area\)/.test((document.querySelector('#qsEst tbody') || {}).textContent || ''), null, { timeout: 180000 }).catch(() => {});
    r = await rows();
    // 7 boards: one more board ($14.50) and its hanging (0.30 hr x $55)
    say(r.some((x) => /Drywall - 1\/2" Board \(by Area\).*\$487\.42/.test(x)),
        name + ': the estimate shows the priced assembly at 25% waste (' + r.join(' | ').slice(0, 160) + ')');
    say(!r.some((x) => /Room 101/.test(x)) && !r.some((x) => /Board \(by Area\).*\$0\.00\s*$/.test(x)), name + ': no $0 duplicate row');
    const groups = await page.evaluate(() => window.QSTakeoff.marksFull().map((m) => m.group));
    say(groups.length === 1 && /by Area/.test(groups[0]), name + ': the room is under the assembly on the page');
    await page.evaluate(() => window.QSTakeoff.undo());
    const back = await page.evaluate(() => window.QSTakeoff.marksFull().map((m) => m.group));
    say(back[0] === 'Room 101', name + ': Undo puts it back as Room 101');
    say(!errs.length, name + ': no page errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
