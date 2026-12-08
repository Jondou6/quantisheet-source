// Moving pages in Pages (Edit > Pages) on QuantiSheet on the web, tried in
// a real (headless) browser:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/pages_run.js DIR
//
// A made-up 6-page PDF. With a mouse: drag a page to a new place; a click
// still only picks. On an iPad-size touch screen (real touch events): hold
// a page, drag it, let go - it moves; a quick tap only picks; a swipe
// scrolls and moves nothing. "Move picked page to [n]" works on both, and
// Apply writes the new order into the PDF.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-pages-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8779, URL = 'http://127.0.0.1:' + PORT + '/';

async function made() {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  for (let i = 1; i <= 6; i++) d.addPage([612, 792]).drawText('MADE-UP SHEET ' + i, { x: 72, y: 700, size: 24, font: f });
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

const order = (page) => page.evaluate(() => window.QSEdit.pagesPlan().map((p) => p.from + 1).join(''));
const mid = (page, k, fx) => page.evaluate(([k, fx]) => { const r = document.querySelectorAll('#qsPages .pg')[k].getBoundingClientRect();
  return { x: r.left + r.width * fx, y: r.top + 60 }; }, [k, fx === undefined ? 0.5 : fx]);

async function open(browser, opts, file) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 6 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await page.click('#qsWebEdit');
  await page.waitForSelector('#qsEditPages', { timeout: 10000 });
  await page.click('#qsEditPages');
  await page.waitForFunction(() => document.querySelectorAll('#qsPages .pg').length === 6, null, { timeout: 15000 });
  return { ctx, page, errs };
}

(async () => {
  const FILE = WORK + '/Made-up Set S-6.pdf';
  fs.writeFileSync(FILE, await made());
  const browser = await chromium.launch();

  // ---- desktop, mouse -------------------------------------------------
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1280, height: 860 } }, FILE);
    say(await page.evaluate(() => ![...document.querySelectorAll('#qsPages .pg')].some((b) => b.draggable)),
        'no browser drag-and-drop on the pages (it never starts from a touch)');
    // a click picks, moves nothing
    let a = await mid(page, 2);
    await page.mouse.click(a.x, a.y);
    say(await order(page) === '123456' && await page.evaluate(() => document.querySelectorAll('#qsPages .pg')[2].classList.contains('sel')),
        'mouse: a click only picks the page');
    // drag page 5 onto the left half of page 2 -> lands before it
    a = await mid(page, 4); let b = await mid(page, 1, 0.2);
    await page.mouse.move(a.x, a.y); await page.mouse.down();
    await page.mouse.move(a.x - 20, a.y, { steps: 3 });
    await page.mouse.move(b.x, b.y, { steps: 8 });
    const during = await page.evaluate(() => ({ ghost: !!document.getElementById('qsPagesGhost'),
      bar: [...document.querySelectorAll('#qsPages .pg')].map((x) => (x.classList.contains('dropL') ? 'L' : x.classList.contains('dropR') ? 'R' : '-')).join('') }));
    say(during.ghost && during.bar === '-L----', 'mouse: while dragging, the page follows the pointer and a bar shows where it lands: ' + JSON.stringify(during));
    await page.mouse.up();
    await page.waitForTimeout(300);
    say(await order(page) === '152346', 'mouse: page 5 dragged before page 2: ' + await order(page));
    say(await page.evaluate(() => !document.getElementById('qsPagesGhost') && !document.querySelector('#qsPages .dropL, #qsPages .dropR')),
        'mouse: nothing left behind after the drop');
    // drag the first page onto the right half of the last -> to the end
    a = await mid(page, 0); b = await mid(page, 5, 0.8);
    await page.mouse.move(a.x, a.y); await page.mouse.down();
    await page.mouse.move(b.x, b.y, { steps: 10 }); await page.mouse.up();
    await page.waitForTimeout(300);
    say(await order(page) === '523461', 'mouse: first page dragged to the end: ' + await order(page));
    // Move picked page to [n]
    a = await mid(page, 5);
    await page.mouse.click(a.x, a.y);
    await page.fill('#qsPagesTo', '1');
    await page.click('#qsPages [data-a=moveto]');
    await page.waitForTimeout(300);
    say(await order(page) === '152346', 'Move picked page to 1: ' + await order(page));
    await page.fill('#qsPagesTo', '99');
    await page.click('#qsPages [data-a=moveto]');
    await page.waitForTimeout(200);
    say(await order(page) === '152346', 'a place that isn\'t there moves nothing');
    // Apply writes the order
    await page.click('#qsPages [data-a=apply]');
    await page.waitForFunction(() => !document.getElementById('qsPages'), null, { timeout: 30000 });
    await page.waitForTimeout(800);
    const texts = await page.evaluate(async () => { const app = window.PDFViewerApplication; const out = [];
      for (let i = 1; i <= app.pdfDocument.numPages; i++) { const tc = await (await app.pdfDocument.getPage(i)).getTextContent();
        out.push(tc.items.map((t) => t.str).join('').replace(/\D/g, '')); } return out.join(''); });
    say(texts === '152346', 'Apply: the PDF\'s pages are in the new order: ' + texts);
    say(errs.length === 0, 'desktop: no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }

  // ---- iPad-size touch screens, real touch events ------------------------
  for (const dev of ['iPad Mini', 'iPad Pro 11 landscape', 'iPhone 13']) {
    const { ctx, page, errs } = await open(browser, Object.assign({}, devices[dev]), FILE);
    const cdp = await ctx.newCDPSession(page);
    const T = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map((p) => ({ x: Math.round(p.x), y: Math.round(p.y), id: 1 })) });
    const vis = async (k) => { await page.evaluate((k) => document.querySelectorAll('#qsPages .pg')[k].scrollIntoView({ block: 'center' }), k); await page.waitForTimeout(150); };
    // a quick tap picks, moves nothing
    await vis(1);
    let a = await mid(page, 1);
    await T('touchStart', [a]); await page.waitForTimeout(60); await T('touchEnd', []);
    await page.waitForTimeout(300);
    say(await order(page) === '123456' && await page.evaluate(() => document.querySelectorAll('#qsPages .pg')[1].classList.contains('sel')),
        dev + ': a tap only picks the page');
    // a swipe (no hold) scrolls or does nothing - it never moves a page
    a = await mid(page, 1);
    await T('touchStart', [a]);
    for (let i = 1; i <= 6; i++) { await T('touchMove', [{ x: a.x, y: a.y - i * 12 }]); await page.waitForTimeout(16); }
    await T('touchEnd', []);
    await page.waitForTimeout(300);
    say(await order(page) === '123456' && !(await page.evaluate(() => !!document.getElementById('qsPagesGhost'))),
        dev + ': a swipe moves no page');
    // hold, then drag page 1 onto the right half of page 2
    await page.evaluate(() => { document.querySelector('#qsPages .grid').scrollTop = 0; });
    await page.waitForTimeout(150);
    a = await mid(page, 0); let b = await mid(page, 1, 0.8);
    await T('touchStart', [a]);
    await page.waitForTimeout(450);                    // the hold
    const lifted = await page.evaluate(() => !!document.getElementById('qsPagesGhost'));
    for (let i = 1; i <= 8; i++) { await T('touchMove', [{ x: a.x + (b.x - a.x) * i / 8, y: a.y + (b.y - a.y) * i / 8 }]); await page.waitForTimeout(20); }
    const bar = await page.evaluate(() => [...document.querySelectorAll('#qsPages .pg')].map((x) => (x.classList.contains('dropL') ? 'L' : x.classList.contains('dropR') ? 'R' : '-')).join(''));
    await page.screenshot({ path: WORK + '/drag ' + dev + '.png' });
    await T('touchEnd', []);
    await page.waitForTimeout(350);
    say(lifted && bar === '-R----' && await order(page) === '213456',
        dev + ': hold a page, drag, let go - it moves (lifted ' + lifted + ', bar ' + bar + ', order ' + await order(page) + ')');
    say(await page.evaluate(() => !document.getElementById('qsPagesGhost') && !document.querySelector('#qsPages .lift')),
        dev + ': nothing left behind after the drop');
    // the arrows and Move to [n] are finger-sized
    const small = await page.evaluate(() => [...document.querySelectorAll('#qsPages .pg button, #qsPages .bar button, #qsPages .bar input')]
      .filter((x) => x.offsetParent).map((x) => x.getBoundingClientRect()).filter((r) => r.height < 39.5 || r.width < 39.5).length);
    say(small === 0, dev + ': page buttons and Move to are finger-sized (' + small + ' too small)');
    await page.waitForTimeout(500);                    // (a click right after a drop isn't a pick)
    await page.tap('#qsPages .pg >> nth=0', { position: { x: 60, y: 60 } });
    await page.waitForTimeout(300);
    await page.fill('#qsPagesTo', '6');
    await page.tap('#qsPages [data-a=moveto]');
    await page.waitForTimeout(300);
    say(await order(page) === '134562', dev + ': Move picked page to 6: ' + await order(page));
    const wide = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    say(wide, dev + ': the Pages window fits the screen');
    say(errs.length === 0, dev + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
    await ctx.close();
  }
  console.log('files in', WORK);
  console.log(fails ? fails + ' failed' : 'all ok');
  await browser.close(); srv.close();
  process.exit(fails ? 1 : 0);
})();
