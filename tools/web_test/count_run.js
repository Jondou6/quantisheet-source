// Count Symbol on QuantiSheet on the web (Dec 12, Jon: "build it all" -
// automatic symbol detection): box one
// symbol, every copy is found by the desktop's matcher, checked, and
// counted into the job, at a computer's size, an iPhone's and an iPad's:
//
//     python3 tools/build_web_app.py DIR && python3 tools/web_test/count_plan.py PLANS &&
//     node tools/web_test/count_run.js DIR [SHOTS] PLANS
//
// PLANS: a folder with outlets.pdf (a made-up power plan with five
// outlets and one box that is not an outlet).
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
const PORT = 8792, URL = 'http://127.0.0.1:' + PORT + '/';
const PDF = path.join(path.resolve(process.argv[4] || '.'), 'outlets.pdf');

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

// drag a box around the outlet at (100, 100) from the top left of the sheet
async function boxOutlet(page) {
  await page.waitForSelector('#qsPdfDrag', { timeout: 10000 });
  const r = await page.evaluate(() => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const vp = pv.viewport, d = pv.div.getBoundingClientRect(), k = d.width / vp.width;
    const a = vp.convertToViewportPoint(86, 612 - 86), b = vp.convertToViewportPoint(114, 612 - 114);
    return [d.left + a[0] * k, d.top + a[1] * k, d.left + b[0] * k, d.top + b[1] * k];
  });
  await page.mouse.move(r[0], r[1]);
  await page.mouse.down();
  await page.mouse.move((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, { steps: 4 });
  await page.mouse.move(r[2], r[3], { steps: 4 });
  await page.mouse.up();
}

async function count(page, tag, tap) {
  const press = (s) => (tap ? page.tap(s) : page.click(s));
  await page.fill('#qsCount [data-k=name]', 'Duplex Outlet');
  await press('#qsCount [data-a=box]');
  await boxOutlet(page);
  await msg(page, /found|No copies/);
  const t = await page.evaluate(() => ({ n: document.querySelectorAll('#qsCount .hit').length,
    on: document.querySelectorAll('#qsCount .hit.on').length, m: document.querySelector('#qsCount .msg').textContent }));
  say(t.n === 5 && t.on === 5, tag + ': the five outlets are found and ticked, the box is not (' + t.n + ', ' + t.on + ') ' + t.m);
  await shot(page, tag + '-count-review.png');
  await press('#qsCount [data-a=add]');
  await msg(page, /Counted 5/);
  const est = await page.evaluate(async () => {
    const app = window.PDFViewerApplication;
    const b = window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
    const e = await window.QSPy.call('estimate', { path: '/job/check.pdf' }, { '/job/check.pdf': b });
    return e.items.concat(e.groups || []).filter((i) => /Duplex Outlet/.test(JSON.stringify(i))).map((i) => Number(i.qty != null ? i.qty : i.quantity));
  });
  say(est.length > 0 && est.every((q) => Math.round(q) === 5), tag + ': the job counts 5 Duplex Outlet ' + JSON.stringify(est));
}

(async () => {
  const browser = await chromium.launch();
  {
    // a wide screen has it on the top row; a 1440px one in the >> menu, so
    // the top row still fits
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1700, height: 900 } });
    await page.waitForSelector('#qsWebCount', { state: 'attached', timeout: 20000 });
    say(await page.evaluate(() => window.QSSpace.moreButtons().some((b) => b.id === 'qsWebCount')), 'desktop: Count Symbol under More on the top row');
    const fit = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    say(fit, 'desktop: the top row still fits with it');
    await page.$eval('#qsWebCount', (b) => b.click());   // under More on a mouse screen
    await page.waitForSelector('#qsCount');
    await shot(page, 'desktop-count-window.png');
    await count(page, 'desktop', false);
    await shot(page, 'desktop-counted.png');
    // the Estimate's More tools list opens it too
    await page.click('#qsCount .x');
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1440, height: 900 } });
    await page.waitForSelector('#qsWeb3D', { state: 'attached', timeout: 20000 });
    const w = await page.evaluate(() => document.getElementById('qsWebCount').getBoundingClientRect().width);
    say(w === 0, 'desktop 1440px: the top row is left as it was');
    await page.click('#qsWebEstimate');
    await page.waitForSelector('#qsEst [data-x=more]', { timeout: 60000 });
    await page.selectOption('#qsEst [data-x=more]', 'count');
    await page.waitForSelector('#qsCount');
    const est = await page.$('#qsEst');
    say(!est, 'desktop 1440px: Estimate > More tools > Count Symbol opens it, the Estimate steps aside');
    say(errs.length === 0, 'desktop 1440px: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPhone 13']);
    await page.tap('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebCount', { state: 'visible', timeout: 10000 });
    const tall = await page.evaluate(() => document.getElementById('qsWebCount').getBoundingClientRect().height);
    say(tall >= 40, 'iPhone: Count Symbol is in More tools, finger-sized (' + Math.round(tall) + 'px)');
    await shot(page, 'iphone-more-tools.png');
    await page.tap('#qsWebCount');
    await page.waitForSelector('#qsCount');
    await count(page, 'iPhone', true);
    const w = await page.evaluate(() => document.querySelector('#qsCount .box').getBoundingClientRect().width);
    say(w >= 380, 'iPhone: the window fills the screen (' + Math.round(w) + 'px)');
    say(errs.length === 0, 'iPhone: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPad (gen 7)']);
    const row = await page.evaluate(() => { const b = document.getElementById('qsWebCount'); return b ? b.getBoundingClientRect().width : 0; });
    say(row === 0, 'iPad: the top row is left as it was');
    await page.tap('#secondaryToolbarToggle');
    await page.waitForSelector('#qsCountMenuBtn', { state: 'visible', timeout: 10000 });
    await page.tap('#qsCountMenuBtn');
    await page.waitForSelector('#qsCount');
    await count(page, 'iPad', true);
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
