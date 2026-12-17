// New RFI Here on QuantiSheet on the web (Dec 12), tried in a real
// (headless) browser with the real Python engine, at a computer's size,
// an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/rfipin_run.js DIR PLAN.pdf [SHOTS]
//
// PLAN.pdf: any made-up two-page drawing (python3 -c "import fitz; d=fitz.open();
// [d.new_page(width=1728,height=1152).insert_text((1300,1100),f'A{i}.1',fontsize=20) for i in (1,2)];
// d.save('plan.pdf')"). SHOTS: a folder for screenshots.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PLAN = path.resolve(process.argv[3] || 'plan.pdf');
const SHOTS = process.argv[4] ? path.resolve(process.argv[4]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8784, URL = 'http://127.0.0.1:' + PORT + '/';

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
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
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  return { ctx, page, errs };
}

// a spot on page 1, 30% across and 40% down its drawing
async function spot(page) {
  return page.evaluate(() => {
    const d = document.querySelector('.page[data-page-number="1"] .canvasWrapper') || document.querySelector('.page[data-page-number="1"]');
    const r = d.getBoundingClientRect();
    return { x: r.left + r.width * 0.3, y: r.top + Math.min(r.height * 0.4, (innerHeight - r.top) * 0.5) };
  });
}

async function fill(page, title, tap) {
  await page.waitForSelector('#qsRfi #qsRfiT', { state: 'visible', timeout: 10000 });
  await page.fill('#qsRfiT', title);
  await page.fill('#qsRfiQ', 'Which depth governs at grid C-4?');
  await page.fill('#qsRfiA', 'Architect');
  await page.fill('#qsRfiD', '2026-12-20');
  if (tap) await page.tap('#qsRfi [data-a=add]'); else await page.click('#qsRfi [data-a=add]');
  await page.waitForFunction(() => !document.getElementById('qsRfi'), null, { timeout: 240000 });
  await page.waitForTimeout(800);
}

// the pins on page 1 (PDF.js reads the PDF's own note annotations)
async function pins(page) {
  return page.evaluate(async () => {
    const d = window.PDFViewerApplication.pdfDocument;
    const a = await (await d.getPage(1)).getAnnotations();
    return a.filter((x) => x.subtype === 'Text').map((x) => ({ text: (x.contentsObj || {}).str || x.contents || '', rect: x.rect }));
  });
}

(async () => {
  const browser = await chromium.launch();
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1366, height: 860 } });
    await page.waitForSelector('#qsWebRfi', { state: 'attached', timeout: 20000 });
    say(true, 'desktop: an RFI Pin button beside Bid Prep');
    await page.$eval('#qsWebRfi', (b) => b.click());   // under More on a mouse screen
    await page.waitForSelector('#qsRfiBanner', { state: 'visible' });
    await shot(page, 'web-desktop-1-tap-the-spot.png');
    const s = await spot(page);
    await page.mouse.click(s.x, s.y);
    await page.waitForSelector('#qsRfi', { state: 'visible' });
    await shot(page, 'web-desktop-2-form.png');
    await fill(page, 'Footing depth at C-4');
    const p = await pins(page);
    say(p.length === 1 && /^\[RFI-001 · Open\]\nFooting depth at C-4\nWhich depth governs/.test(p[0].text),
        'desktop: a pin with [RFI-001 · Open] and the question ' + JSON.stringify(p));
    // the pin is where the click was
    const where = await page.evaluate((r) => {
      const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
      const v = pv.viewport.convertToViewportPoint(r[0], r[3]);
      const b = (document.querySelector('.page[data-page-number="1"] .canvasWrapper')).getBoundingClientRect();
      return { x: b.left + v[0], y: b.top + v[1] };
    }, p[0].rect);
    say(Math.abs(where.x - s.x) < 4 && Math.abs(where.y - s.y) < 4, 'desktop: the pin is on the spot clicked ' + JSON.stringify([where, s]));
    await shot(page, 'web-desktop-3-pinned.png');
    // right-click: New RFI Here
    const s2 = { x: s.x + 120, y: s.y + 40 };
    await page.mouse.click(s2.x, s2.y, { button: 'right' });
    await page.waitForSelector('#qsRfiMenu', { state: 'visible', timeout: 5000 });
    await shot(page, 'web-desktop-4-right-click.png');
    await page.click('#qsRfiMenu button[data-m=rfi]');
    await fill(page, 'Second question');
    const p2 = await pins(page);
    say(p2.length === 2 && p2.some((x) => /^\[RFI-002 · Open\]/.test(x.text)), 'desktop: right-click > New RFI Here makes RFI-002');
    // RFIs lists both, Go to goes to the page
    await page.evaluate(() => window.QSRfiPin.list());
    await page.waitForSelector('#qsRfi .row', { timeout: 120000 });
    const rows = await page.$$eval('#qsRfi .row', (els) => els.map((e) => e.textContent));
    say(rows.length === 2 && /RFI-001/.test(rows[0]) && /due 2026-12-20/.test(rows[0]) && /Architect/.test(rows[0]),
        'desktop: RFIs lists both with due date and who ' + JSON.stringify(rows));
    await shot(page, 'web-desktop-5-rfis.png');
    await page.click('#qsRfi .row button');
    say(await page.evaluate(() => !document.getElementById('qsRfi') && window.PDFViewerApplication.page === 1), 'desktop: Go to goes to its page');
    // Cancel leaves the drawing alone
    await page.$eval('#qsWebRfi', (b) => b.click());   // under More on a mouse screen
    await page.mouse.click(s.x + 60, s.y + 90);
    await page.click('#qsRfi [data-a=cancel]');
    say((await pins(page)).length === 2, 'desktop: Cancel adds nothing');
    // Save PDF keeps the pins and the log
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), page.click('#qsWebSavePdf')]);
    const saved = await dl.path();
    const kept = fs.readFileSync(saved);
    say(kept.includes(Buffer.from('quantisheet_log.json')), 'desktop: the saved PDF carries the RFI log');
    fs.copyFileSync(saved, path.join(require('os').tmpdir(), 'rfipin-saved.pdf'));
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPad Pro 11']);
    await page.evaluate(() => document.getElementById('secondaryToolbarToggleButton') && document.getElementById('secondaryToolbarToggleButton').click());
    await page.waitForSelector('#qsRfiMenuBtn', { state: 'visible', timeout: 10000 });
    await shot(page, 'web-ipad-1-menu.png');
    await page.tap('#qsRfiMenuBtn');
    await page.waitForSelector('#qsRfiBanner', { state: 'visible' });
    const s = await spot(page);
    await page.touchscreen.tap(s.x, s.y);
    await page.waitForSelector('#qsRfi', { state: 'visible' });
    await shot(page, 'web-ipad-2-form.png');
    await fill(page, 'iPad question', true);
    const p = await pins(page);
    say(p.length === 1 && /^\[RFI-001 · Open\]\niPad question/.test(p[0].text), 'iPad: >> menu > RFI Pin, tap the spot: RFI-001 pinned');
    await shot(page, 'web-ipad-3-pinned.png');
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPhone 13']);
    await page.tap('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebRfi', { state: 'visible', timeout: 10000 });
    await shot(page, 'web-iphone-1-more-tools.png');
    await page.tap('#qsWebRfi');
    await page.waitForSelector('#qsRfiBanner', { state: 'visible' });
    const s = await spot(page);
    await page.touchscreen.tap(s.x, s.y);
    await page.waitForSelector('#qsRfi', { state: 'visible' });
    const fits = await page.evaluate(() => { const b = document.querySelector('#qsRfi .box').getBoundingClientRect(); return b.width <= innerWidth + 1; });
    say(fits, 'iPhone: the form fits the screen');
    await shot(page, 'web-iphone-2-form.png');
    await fill(page, 'Phone question', true);
    const p = await pins(page);
    say(p.length === 1 && /^\[RFI-001 · Open\]\nPhone question/.test(p[0].text), 'iPhone: More tools > RFI Pin, tap: RFI-001 pinned');
    await shot(page, 'web-iphone-3-pinned.png');
    say(errs.length === 0, 'iPhone: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['Pixel 7']);
    // Android: hold a finger on the drawing
    const s = await spot(page);
    const c = await ctx.newCDPSession(page);
    await c.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: s.x, y: s.y }] });
    await page.waitForTimeout(900);
    await c.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    const menu = await page.waitForSelector('#qsRfiMenu', { state: 'visible', timeout: 5000 }).then(() => true, () => false);
    say(menu, 'Android: holding a finger on the drawing offers New RFI Here');
    if (menu) {
      await shot(page, 'web-android-1-hold.png');
      await page.tap('#qsRfiMenu button[data-m=rfi]');
      await fill(page, 'Android question', true);
      const p = await pins(page);
      say(p.length === 1 && /^\[RFI-001 · Open\]/.test(p[0].text), 'Android: RFI-001 pinned');
    }
    say(errs.length === 0, 'Android: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
