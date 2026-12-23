// Typical Sheet on QuantiSheet on the web (Dec 22): a typical floor plan
// counted N times in the totals, kept in the saved job and back on reopening,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/typical_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// A made-up two-page drawing (see rfipin_run.js): a 20 ft run on each page;
// page 1 counting 5 times makes 120 ft.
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
const PORT = 8796;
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
  const openFile = async (f) => {
    await page.setInputFiles('#fileInput', f);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
      document.querySelector('.page canvas'), null, { timeout: 30000 });
    await page.waitForTimeout(1500);
  };
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  if (MODE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await openFile(FILE);
  await page.evaluate(() => window.QSTakeoff.load({ scales: [{ page: 0, all: true, ppu: 10, unit: 'ft', name: 'made up' }],
    marks: [{ page: 0, type: 'length', pts: [[100, 300], [300, 300]], group: 'Wall' },
            { page: 1, type: 'length', pts: [[100, 300], [300, 300]], group: 'Wall' }] }));
  await page.evaluate(() => window.QSTakeoff.open());
  await page.waitForTimeout(300);
  const wall = () => page.evaluate(() => { const r = window.QSTakeoff.totals().find((x) => x.group === 'Wall'); return r ? +r.value.toFixed(2) : null; });
  say(await wall() === 40, MODE + ': two 20 ft runs, 40 ft');
  const seen = await page.evaluate(() => { const e = document.getElementById('qsTyp'); if (!e) return false; e.scrollIntoView(); const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
  say(seen, MODE + ': Typical sheet shows in the takeoff panel');
  await page.evaluate(() => { window.PDFViewerApplication.page = 1; });
  await page.waitForTimeout(300);
  if (MODE === 'phone') { await page.tap('#qsTyp'); } else { await page.click('#qsTyp'); }
  await page.fill('#qsTyp', '5');
  await page.press('#qsTyp', 'Enter');
  await page.evaluate(() => document.getElementById('qsTyp').blur());
  await page.waitForTimeout(300);
  say(await wall() === 120, MODE + ': page 1 counting 5 times makes 120 ft (' + await wall() + ')');
  const scaleNow = await page.textContent('#qsScaleNow');
  const tot = await page.textContent('#qsTotals');
  say(/typical sheet x5/.test(scaleNow) && /Wall - length: 120\.00 ft/.test(tot) && /page 1 x5/.test(tot), MODE + ': the panel says so (' + scaleNow + ' / ' + tot.slice(0, 90) + ')');
  // undo takes it back
  await page.evaluate(() => window.QSTakeoff.undo());
  say(await wall() === 40, MODE + ': Undo takes it back');
  await page.evaluate(() => window.QSTakeoff.setPageMult(0, 5));
  // the saved job keeps it on the page (as the desktop does)
  const job = await page.evaluate(async () => {
    const got = await window.QSJobs.jobBytes(window.PDFViewerApplication);
    const doc = await window.PDFLib.PDFDocument.load(got.bytes, { ignoreEncryption: true });
    const v = doc.getPages().map((p) => { const x = p.node.get(window.PDFLib.PDFName.of('PSPageMult')); return x ? x.asNumber() : null; });
    return { bytes: Array.from(got.bytes), keys: v };
  });
  say(job.keys[0] === 5 && job.keys[1] === null, MODE + ': the saved job has page 1 marked x5 (' + JSON.stringify(job.keys) + ')');
  const saved = path.join(require('os').tmpdir(), 'qs-typical-' + MODE + '.pdf');
  fs.writeFileSync(saved, Buffer.from(job.bytes));
  // the desktop's engine reads it the same way
  const py = require('child_process').execFileSync('python3', ['-c',
    'import sys; sys.path.insert(0, sys.argv[2]); from app import webapi, annotate\n' +
    'd = webapi._open(sys.argv[1]); print(annotate.page_multiplier(d, 0), round(sum(i["value"] for i in annotate.takeoff_items(d) if i["group"] == "Wall"), 2))',
    saved, path.resolve(__dirname, '..', '..')]).toString().trim();
  say(py === '5 120.0', MODE + ': QuantiSheet on a computer counts it too (' + py + ')');
  // reopened, it is back
  await openFile(saved);
  await page.waitForFunction(() => window.QSTakeoff.count() === 2, null, { timeout: 20000 });
  say(await page.evaluate(() => window.QSTakeoff.pageMult(0)) === 5 && await wall() === 120, MODE + ': reopening the job brings it back (' + await wall() + ' ft)');
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  if (SHOTS) await page.screenshot({ path: SHOTS });
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
