// Save Job keeps takeoff details on QuantiSheet on the web (Dec 22): a job saved and opened again
// keeps each measurement's own scale, colour, wall height, depth, pitch, rise and openings, and the same totals,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/savejob_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// on the made-up two-page drawing given (any PDF with two pages).
//
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = process.argv[3];
const MODE = process.argv[4] || 'desktop';
const SHOTS = process.argv[5] || null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8807;
if (!FILE || !fs.existsSync(FILE)) { console.error('give a PDF to open'); process.exit(2); }

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (dl) => dl.accept());
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  if (MODE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1200);
  await page.evaluate(() => window.QSTakeoff.load({ scales: [{ page: 0, all: true, ppu: 10, unit: 'ft', name: 'page' }], marks: [
    { page: 0, type: 'length', group: 'Wall', pts: [[100, 100], [900, 100]], color: [1, 0, 0], sc: { ppu: 20, unit: 'ft' }, height: 9, height_unit: 'ft', openings: 12, openings_unit: 'ft' },
    { page: 0, type: 'area', group: 'Slab', pts: [[100, 200], [400, 200], [400, 500], [100, 500]], depth: 4, depth_unit: 'in' },
    { page: 1, type: 'area', group: 'Roof', pts: [[100, 100], [200, 100], [200, 200], [100, 200]], pitch: 6 },
    { page: 0, type: 'length', group: 'Stair', pts: [[100, 600], [400, 600]], rise: 10, rise_unit: 'ft' }] }));
  const snap = () => page.evaluate(() => ({ marks: window.QSTakeoff.data().marks, rows: window.QSTakeoff.totals().map((r) => r.group + '|' + r.type + '|' + r.value.toFixed(2) + ' ' + r.unit) }));
  const before = await snap();
  say(before.rows.some((r) => /^Wall\|wall area\|348\.00 sq ft/.test(r)), MODE + ': before saving, the wall is 348 sq ft at its own scale (' + before.rows.join('; ') + ')');
  const saved = await page.evaluate(async () => Array.from((await window.QSJobs.jobBytes(window.PDFViewerApplication)).bytes));
  const p2 = path.join(require('os').tmpdir(), 'qs-savejob-' + MODE + '.pdf');
  fs.writeFileSync(p2, Buffer.from(saved));
  await page.evaluate(() => window.QSTakeoff.load({ scales: [], marks: [] }));
  await page.setInputFiles('#fileInput', p2);
  await page.waitForFunction(() => window.QSTakeoff.data().marks.length === 4, null, { timeout: 60000 });
  const after = await snap();
  say(JSON.stringify(after.rows) === JSON.stringify(before.rows), MODE + ': opened again, the same totals (' + after.rows.join('; ') + ')');
  const keys = (ms) => ms.map((m) => [m.group, m.color || '', m.sc && m.sc.ppu, m.height || '', m.openings || '', m.depth || '', m.pitch || '', m.rise || ''].join(','));
  say(JSON.stringify(keys(after.marks)) === JSON.stringify(keys(before.marks)), MODE + ': and each measurement keeps its scale, colour, height, openings, depth, pitch and rise (' + keys(after.marks).join(' | ') + ')');
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
