// 3D Model on QuantiSheet on the web (Dec 12, Jon: "build it all"): IFC
// quantities onto the estimate, Model vs Drawings and clashes between two
// models, tried in a real (headless) browser with the real Python engine,
// at a computer's size, an iPhone's and an iPad's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/ifc_run.js DIR MODELS [SHOTS]
//
// MODELS: a folder with shapes.ifc, struct.ifc and mep.ifc (the made-up
// models of tests/test_ifc_shapes_dec12.py and tests/test_ifc_clash_dec12.py:
// python3 tools/web_test/ifc_models.py MODELS). SHOTS: a folder for
// screenshots.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const MODELS = path.resolve(process.argv[3] || 'models');
const SHOTS = process.argv[4] ? path.resolve(process.argv[4]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip', '.pdf': 'application/pdf' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8791, URL = 'http://127.0.0.1:' + PORT + '/';
const PDF = path.join(DIR, 'sample', 'practice-floor-plan.pdf');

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

const msg = (page, re, t) => page.waitForFunction((s) => new RegExp(s).test((document.querySelector('#qsIfc .msg') || {}).textContent || ''),
  re.source, { timeout: t || 240000 });

async function pick(page, click, file) {
  const [fc] = await Promise.all([page.waitForEvent('filechooser', { timeout: 20000 }), click()]);
  await fc.setFiles(path.join(MODELS, file));
}

async function quantities(page, tag, tap) {
  const press = (s) => (tap ? page.tap(s) : page.click(s));
  await pick(page, () => press('#qsIfc [data-a=open]'), 'shapes.ifc');
  await msg(page, /Tick the rows/);
  const t = await page.evaluate(() => ({
    rows: document.querySelectorAll('#qsIfc tbody tr').length,
    intro: document.querySelector('#qsIfc .intro').textContent,
    body: document.querySelector('#qsIfc .body').textContent }));
  say(t.rows === 8, tag + ': the model\'s 8 groups are listed (' + t.rows + ')');
  say(/8 worked out from their shapes/.test(t.intro) && /approx/.test(t.intro), tag + ': it says the quantities came from the shapes ' + t.intro.slice(0, 140));
  say(/Walls/.test(t.body) && /322\.92|300\.31/.test(t.body), tag + ': the wall\'s side area from its shape, less its door (300.31 SF)');
  await press('#qsIfc [data-a=add]');
  await msg(page, /Added 8 line/);
  say(true, tag + ': Add Ticked to Estimate puts 8 lines on the job');
  const est = await page.evaluate(async () => {
    const app = window.PDFViewerApplication;
    const b = window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
    const e = await window.QSPy.call('estimate', { path: '/job/check.pdf' }, { '/job/check.pdf': b });
    return e.items.filter((i) => i.source === '3D Model').length;
  });
  say(est === 8, tag + ': the job\'s estimate now has the 8 model lines (' + est + ')');
  await press('#qsIfc [data-a=cmp]');
  await msg(page, /line\(s\) compared|Nothing on the drawing/);
  say(true, tag + ': Compare with Drawings answers');
}

async function clashes(page, tag, tap) {
  const press = (s) => (tap ? page.tap(s) : page.click(s));
  await press('#qsIfc .tabs [data-t=clash]');
  await pick(page, () => press('#qsIfc [data-a=ma]'), 'struct.ifc');
  await msg(page, /Tick what to check/);
  await pick(page, () => press('#qsIfc [data-a=mb]'), 'mep.ifc');
  await msg(page, /Tick what to check/);
  await press('#qsIfc [data-a=find]');
  await msg(page, /hard clash/);
  const rows = await page.$$eval('#qsIfc tbody tr', (r) => r.map((x) => x.textContent));
  say(rows.length === 2 && rows.some((x) => /Duct D1/.test(x)) && rows.some((x) => /Pipe P1/.test(x)),
      tag + ': the duct through the beam and the pipe in the wall are found ' + JSON.stringify(rows));
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), press('#qsIfc [data-a=bcf]')]);
  say(/clashes\.bcfzip$/.test(dl.suggestedFilename()), tag + ': Export BCF downloads ' + dl.suggestedFilename());
}

(async () => {
  const browser = await chromium.launch();
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1440, height: 900 } });
    await page.waitForSelector('#qsWeb3D', { state: 'attached', timeout: 20000 });
    say(true, 'desktop: a 3D Model button on the top row');
    await page.$eval('#qsWeb3D', (b) => b.click());   // under More on a mouse screen
    await page.waitForSelector('#qsIfc');
    await quantities(page, 'desktop', false);
    await shot(page, 'web-desktop-2-model-vs-drawings.png');
    await page.click('#qsIfc .tabs [data-t=qty]');
    await shot(page, 'web-desktop-1-quantities.png');
    await clashes(page, 'desktop', false);
    await shot(page, 'web-desktop-3-clashes.png');
    const wide = await page.evaluate(() => { const b = document.querySelector('#qsIfc .body'); return b.scrollWidth <= b.clientWidth + 1; });
    say(wide, 'desktop: nothing runs off the side');
    // Estimate's More tools list opens it too
    await page.click('#qsIfc .x');
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPhone 13']);
    await page.tap('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWeb3D', { state: 'visible', timeout: 10000 });
    await shot(page, 'iphone-1-more-tools.png');
    const tall = await page.evaluate(() => document.getElementById('qsWeb3D').getBoundingClientRect().height);
    say(tall >= 40, 'iPhone: 3D Model is in More tools, finger-sized (' + Math.round(tall) + 'px)');
    await page.tap('#qsWeb3D');
    await page.waitForSelector('#qsIfc');
    await quantities(page, 'iPhone', true);
    await page.tap('#qsIfc .tabs [data-t=qty]');
    await shot(page, 'iphone-2-quantities.png');
    await clashes(page, 'iPhone', true);
    await shot(page, 'iphone-3-clashes.png');
    const w = await page.evaluate(() => document.querySelector('#qsIfc .box').getBoundingClientRect().width);
    say(w >= 380, 'iPhone: the window fills the screen (' + Math.round(w) + 'px)');
    say(errs.length === 0, 'iPhone: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPad (gen 7)']);
    const row = await page.evaluate(() => { const b = document.getElementById('qsWeb3D'); return b ? b.getBoundingClientRect().width : 0; });
    say(row === 0, 'iPad: the top row is left as it was');
    await page.tap('#secondaryToolbarToggle');
    await page.waitForSelector('#qsClashMenuBtn', { state: 'visible', timeout: 10000 });
    await shot(page, 'ipad-1-menu.png');
    await page.tap('#qs3DMenuBtn');
    await page.waitForSelector('#qsIfc');
    await quantities(page, 'iPad', true);
    await page.tap('#qsIfc .tabs [data-t=qty]');
    await shot(page, 'ipad-2-quantities.png');
    await clashes(page, 'iPad', true);
    await shot(page, 'ipad-3-clashes.png');
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
