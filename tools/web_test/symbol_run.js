// Smart Symbol Count on QuantiSheet on the web (Dec 28, chief's takeoff
// brief; Jon: "YES"): box one door and every copy on both pages is found,
// turned, at an angle and mirrored; the Exact/Loose slider; a tap on a
// copy leaves it out; Save to Tray; Count; the tray again; a polygon area.
// A computer, an iPhone, an iPad and an Android phone:
//
//     python3 tools/build_web_app.py DIR && python3 tools/web_test/symbol_plan.py PLANS &&
//     node tools/web_test/symbol_run.js DIR [SHOTS] PLANS
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip', '.pdf': 'application/pdf' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8793, URL = 'http://127.0.0.1:' + PORT + '/';
const PDF = path.join(path.resolve(process.argv[4] || '.'), 'doors.pdf');

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  // /img/ is the website's own folder (the logo), not part of the app build
  if (u.startsWith('/img/')) { r.writeHead(204); r.end(); return; }
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); } }

async function open(browser, opts) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (d) => d.accept());
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PDF);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount >= 1 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  return { ctx, page, errs };
}


const msg = (page, re, t) => page.waitForFunction((s) => new RegExp(s).test((document.querySelector('#qsCount .msg') || {}).textContent || ''),
  re.source, { timeout: t || 240000 });

// drag a box (PDF.js page units from the top left, as the made-up plan is drawn)
async function drag(page, pno, x0, y0, x1, y1, sel) {
  await page.waitForSelector(sel || '#qsPdfDrag', { timeout: 10000 });
  const r = await page.evaluate(([p, a0, b0, a1, b1]) => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(p);
    const vp = pv.viewport, d = pv.div.getBoundingClientRect(), k = d.width / vp.width;
    const a = vp.convertToViewportPoint(a0, 612 - b0), b = vp.convertToViewportPoint(a1, 612 - b1);
    return [d.left + a[0] * k, d.top + a[1] * k, d.left + b[0] * k, d.top + b[1] * k];
  }, [pno, x0, y0, x1, y1]);
  await page.mouse.move(r[0], r[1]);
  await page.mouse.down();
  await page.mouse.move((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, { steps: 4 });
  await page.mouse.move(r[2], r[3], { steps: 4 });
  await page.mouse.up();
}
const st = (page) => page.evaluate(() => { const s = window.QSCount.state(); return { n: s.hits.length, on: s.ticks.size,
  boxes: document.querySelectorAll('.qsSymHit').length, offBoxes: document.querySelectorAll('.qsSymHit.off').length,
  m: document.querySelector('#qsCount .msg').textContent }; });

async function run(page, tag, tap) {
  const press = (s) => (tap ? page.tap(s) : page.click(s));
  await page.evaluate(() => localStorage.removeItem('qsSymbolTray'));
  await page.fill('#qsCount [data-k=name]', 'Door');
  await page.selectOption('#qsCount [data-k=where]', 'all');
  await press('#qsCount [data-a=box]');
  await drag(page, 0, 116, 98, 142, 124);           // the door at (120, 120)
  await msg(page, /found|No copies/);
  let t = await st(page);
  say(t.n === 9 && t.on >= 8, tag + ': every door on both pages, turned, at 30/45 degrees and mirrored (' + t.n + ' found, ' + t.on + ' shown) ' + t.m);
  say(t.boxes >= 6, tag + ': outlined on the drawing (' + t.boxes + ' outlines)');
  await shot(page, tag + '-symbol-1-found.png');
  await page.$eval('#qsCount [data-k=tol]', (s) => { s.value = '0'; s.dispatchEvent(new Event('input')); });
  const exact = (await st(page)).on;
  await page.$eval('#qsCount [data-k=tol]', (s) => { s.value = '100'; s.dispatchEvent(new Event('input')); });
  t = await st(page);
  say(t.on === 9 && exact <= 9, tag + ': Exact shows ' + exact + ', Loose shows all ' + t.on + ', with no new search');
  // tap one outline on the drawing: left out
  const b = await page.$('.qsSymHit');
  if (tap) await b.tap(); else await b.click();
  t = await st(page);
  say(t.on === 8 && t.offBoxes === 1 && /tapped off/.test(t.m), tag + ': a tap on a copy leaves it out (' + t.on + ' left) ' + t.m);
  await shot(page, tag + '-symbol-2-tapped-off.png');
  await press('#qsCount [data-a=tray]');
  await msg(page, /in the tray/, 5000);
  const tray = await page.evaluate(() => ({ n: document.querySelectorAll('#qsCount .chip').length, saved: window.QSCount.state().tray.length }));
  say(tray.saved === 1 && tray.n >= 6, tag + ': Save to Tray keeps it; the tray shows ' + tray.n + ' places');
  await press('#qsCount [data-a=add]');
  await msg(page, /Counted 8/);
  const est = await page.evaluate(async () => {
    const app = window.PDFViewerApplication;
    const b = window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
    const e = await window.QSPy.call('estimate', { path: '/job/check.pdf' }, { '/job/check.pdf': b });
    return (e.groups || []).filter((i) => i.name === 'Door').map((i) => Number(i.quantity));
  });
  say(est.length === 1 && est[0] === 8, tag + ': the job counts 8 Door in the estimate ' + JSON.stringify(est));
  // the tray again: only the one left out is found (nothing counted twice)
  await page.evaluate(() => window.QSCount.useTray(0));
  await msg(page, /found|No copies/);
  t = await st(page);
  say(t.n === 1, tag + ': counting from the tray again finds only the one not counted yet (' + t.n + ')');
  // a polygon around the top of page 1
  await page.selectOption('#qsCount [data-k=where]', 'poly');
  await page.waitForSelector('#qsSymPoly', { timeout: 10000 });
  const pts = await page.evaluate(() => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0), vp = pv.viewport, d = pv.div.getBoundingClientRect(), k = d.width / vp.width;
    return [[60, 60], [700, 60], [700, 250], [60, 250]].map(([x, y]) => { const a = vp.convertToViewportPoint(x, 612 - y); return [d.left + a[0] * k, d.top + a[1] * k]; });
  });
  for (const [x, y] of pts) { if (tap) await page.touchscreen.tap(x, y); else await page.mouse.click(x, y); await page.waitForTimeout(80); }
  await page.click('#qsSymPoly ~ * [data-d], div [data-d]');
  await msg(page, /found|No copies/);
  t = await st(page);
  say(t.n === 1 && t.on === 1, tag + ': a polygon keeps the search to that part of the sheet (' + t.n + ' found) ' + t.m);
  await shot(page, tag + '-symbol-3-polygon.png');
}

(async () => {
  const browser = await chromium.launch();
  for (const [tag, opts, tap] of [['desktop', { viewport: { width: 1600, height: 1000 } }, false],
    ['iPhone', devices['iPhone 13'], true], ['iPad', devices['iPad (gen 7)'], true], ['Android', devices['Pixel 7'], true]]) {
    const { ctx, page, errs } = await open(browser, opts);
    await page.evaluate(() => window.QSCount.open());
    await page.waitForSelector('#qsCount');
    await run(page, tag, tap);
    say(errs.length === 0, tag + ': no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
