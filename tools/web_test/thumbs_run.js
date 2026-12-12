// Dragging a page thumbnail in the side panel to move the page (Roger,
// Dec 7, on his iPad: "drag a thumbnail to reorder, like Adobe"), tried in
// a real (headless) browser:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/thumbs_run.js DIR
//
// A made-up 5-page PDF. With a mouse (desktop): drag a thumbnail - the
// page moves, the PDF's own pages are in the new order, and Save PDF
// writes that order. On an iPad (real touch events): hold a thumbnail,
// drag, let go - it moves; a quick tap only goes to the page; a swipe
// scrolls and moves nothing.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-thumbs-test-'));
const PDFLib = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js')).PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
const URL = () => 'http://127.0.0.1:' + srv.address().port + '/';

async function made(n = 5) {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  for (let i = 1; i <= n; i++) d.addPage([612, 792]).drawText('MADE-UP SHEET ' + i, { x: 72, y: 700, size: 24, font: f });
  return Buffer.from(await d.save());
}
// the sheet numbers in the open PDF, in page order
const order = (page) => page.evaluate(async () => { const app = window.PDFViewerApplication; let s = '';
  for (let i = 1; i <= app.pdfDocument.numPages; i++) {
    const t = await (await app.pdfDocument.getPage(i)).getTextContent();
    s += (t.items.map((x) => x.str).join(' ').match(/SHEET (\d)/) || [, '?'])[1]; }
  return s; });
// the same, as a list of numbers, for the long set
const orderList = (page) => page.evaluate(async () => { const app = window.PDFViewerApplication; const s = [];
  for (let i = 1; i <= app.pdfDocument.numPages; i++) {
    const t = await (await app.pdfDocument.getPage(i)).getTextContent();
    s.push(+(t.items.map((x) => x.str).join(' ').match(/SHEET (\d+)/) || [, 0])[1]); }
  return s; });
const thumb = (page, k, fy) => page.evaluate(([k, fy]) => { const t = document.querySelectorAll('#thumbnailView .thumbnail')[k];
  t.scrollIntoView({ block: 'nearest' }); const r = t.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height * fy }; }, [k, fy]);

async function open(browser, opts, file, n = 5) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto(URL());
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), n, { timeout: 30000 });
  await page.waitForTimeout(800);
  await page.evaluate(() => window.PDFViewerApplication.pdfSidebar.open());
  await page.waitForFunction((n) => document.querySelectorAll('#thumbnailView .thumbnail').length === n, n, { timeout: 10000 });
  await page.waitForTimeout(800);
  return { ctx, page, errs };
}
const settle = (page, n = 5) => page.waitForFunction((n) => !window.QSEdit.reloading && window.PDFViewerApplication.pdfDocument &&
  document.querySelectorAll('#thumbnailView .thumbnail').length === n, n, { timeout: 20000 }).then(() => page.waitForTimeout(800));

(async () => {
  const file = path.join(WORK, 'Made-up Sheets.pdf');
  fs.writeFileSync(file, await made());
  const browser = await chromium.launch();

  // ---- desktop, a mouse ---------------------------------------------------
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1400, height: 900 } }, file);
    say(await order(page) === '12345', 'desktop: five sheets in order');
    // the menu at the right ends with the source code of this build (AGPL-3.0)
    await page.click('#secondaryToolbarToggleButton');
    await page.waitForTimeout(300);
    const sm = await page.evaluate(() => { const a = document.getElementById('qsSourceMenu');
      return a && { shown: !!a.offsetParent, href: a.href, t: a.target, last: a === a.parentNode.lastElementChild }; });
    const ver = JSON.parse(fs.readFileSync(path.join(DIR, 'version.json'), 'utf8')).version;
    say(sm && sm.shown && sm.last && sm.t === '_blank' && sm.href === 'https://github.com/Jondou6/quantisheet-source/tree/v' + ver,
        'desktop: >> ends with Source code (AGPL-3.0), linking to this build\'s tag ' + JSON.stringify(sm));
    await page.click('#secondaryToolbarToggleButton');
    await page.waitForTimeout(200);
    let a = await thumb(page, 0, 0.5), b = await thumb(page, 2, 0.8);
    await page.mouse.move(a.x, a.y); await page.mouse.down();
    for (let i = 1; i <= 10; i++) { await page.mouse.move(a.x + (b.x - a.x) * i / 10, a.y + (b.y - a.y) * i / 10); await page.waitForTimeout(20); }
    const marked = await page.evaluate(() => [...document.querySelectorAll('#thumbnailView .thumbnail')].map((t) =>
      t.classList.contains('qsDropA') ? 'A' : t.classList.contains('qsDropB') ? 'B' : '-').join(''));
    await page.mouse.up();
    await settle(page);
    say(marked === '--A--' && await order(page) === '23145', 'desktop: drag thumbnail 1 below 3 - the page moves (mark ' + marked + ', order ' + await order(page) + ')');
    say(await page.evaluate(() => window.PDFViewerApplication.page) === 3, 'desktop: the moved page is shown');
    say(await page.evaluate(() => document.getElementById('outerContainer').classList.contains('sidebarOpen')), 'desktop: the thumbnails stay open');
    // a click still only goes to the page
    a = await thumb(page, 4, 0.5);
    await page.mouse.click(a.x, a.y);
    await page.waitForTimeout(500);
    say(await order(page) === '23145' && await page.evaluate(() => window.PDFViewerApplication.page) === 5, 'desktop: a click goes to the page, moves nothing');
    // Save PDF writes the new order
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }), page.click('#qsWebSavePdf')]);
    const saved = await dl.path();
    const d = await PDFLib.PDFDocument.load(fs.readFileSync(saved));
    const b64 = fs.readFileSync(saved).toString('base64');
    const savedOrder = await page.evaluate(async (b64) => { const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      const doc = await globalThis.pdfjsLib.getDocument({ data: bytes }).promise; let s = '';
      for (let i = 1; i <= doc.numPages; i++) { const t = await (await doc.getPage(i)).getTextContent();
        s += (t.items.map((x) => x.str).join(' ').match(/SHEET (\d)/) || [, '?'])[1]; } return s; }, b64);
    say(d.getPageCount() === 5 && savedOrder === '23145', 'desktop: Save PDF writes the new order: ' + savedOrder);
    say(!errs.length, 'desktop: no page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));
    await ctx.close();
  }

  // ---- iPad, real touch events ------------------------------------------
  for (const dev of ['iPad Pro 11 landscape', 'iPad Mini']) {
    const { ctx, page, errs } = await open(browser, Object.assign({}, devices[dev]), file);
    const cdp = await ctx.newCDPSession(page);
    const T = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map((p) => ({ x: Math.round(p.x), y: Math.round(p.y), id: 1 })) });
    // a quick tap goes to the page
    let a = await thumb(page, 3, 0.5);
    await T('touchStart', [a]); await page.waitForTimeout(60); await T('touchEnd', []);
    await page.waitForTimeout(600);
    say(await order(page) === '12345' && await page.evaluate(() => window.PDFViewerApplication.page) === 4, dev + ': a tap goes to the page, moves nothing');
    // a swipe (no hold) scrolls, moves nothing
    a = await thumb(page, 1, 0.5);
    await T('touchStart', [a]);
    for (let i = 1; i <= 6; i++) { await T('touchMove', [{ x: a.x, y: a.y - i * 12 }]); await page.waitForTimeout(16); }
    await T('touchEnd', []);
    await page.waitForTimeout(500);
    say(await order(page) === '12345' && !(await page.evaluate(() => !!document.getElementById('qsThumbGhost'))), dev + ': a swipe moves no page');
    // hold, drag thumbnail 4 above thumbnail 2, let go
    a = await thumb(page, 3, 0.5); const b = await thumb(page, 1, 0.2);
    await T('touchStart', [a]);
    await page.waitForTimeout(450);
    const lifted = await page.evaluate(() => !!document.getElementById('qsThumbGhost'));
    for (let i = 1; i <= 10; i++) { await T('touchMove', [{ x: a.x + (b.x - a.x) * i / 10, y: a.y + (b.y - a.y) * i / 10 }]); await page.waitForTimeout(20); }
    const marked = await page.evaluate(() => [...document.querySelectorAll('#thumbnailView .thumbnail')].map((t) =>
      t.classList.contains('qsDropA') ? 'A' : t.classList.contains('qsDropB') ? 'B' : '-').join(''));
    await page.screenshot({ path: WORK + '/drag ' + dev + '.png' });
    await T('touchEnd', []);
    await settle(page);
    say(lifted && marked === '-B---' && await order(page) === '14235',
        dev + ': hold a thumbnail, drag, let go - the page moves (lifted ' + lifted + ', mark ' + marked + ', order ' + await order(page) + ')');
    say(await page.evaluate(() => !document.getElementById('qsThumbGhost') && !document.querySelector('#thumbnailView .qsLift')), dev + ': nothing left behind');
    const css = await page.evaluate(() => { const s = getComputedStyle(document.querySelector('#thumbnailView a'));
      return [s.webkitTouchCallout || s.getPropertyValue('-webkit-touch-callout'), s.userSelect || s.webkitUserSelect]; });
    say(css[1] === 'none', dev + ': no text selection or link preview on a long press ' + JSON.stringify(css));
    await page.screenshot({ path: WORK + '/after ' + dev + '.png' });
    say(!errs.length, dev + ': no page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));
    await ctx.close();
  }
  // ---- a long plan set: hold a page at the list's edge and the list scrolls
  // (chief, w6k: on long sets a page could only be dropped on the pages
  // already in view). Page 1 is held at the bottom edge until the list has
  // gone to the end, dropped last; then held at the top edge and taken back.
  {
    const N = 32;
    const longFile = path.join(WORK, 'Long Set.pdf');
    fs.writeFileSync(longFile, await made(N));
    const want = (a) => JSON.stringify(a);
    const box = (page) => page.evaluate(() => { const v = document.getElementById('thumbnailView');
      let el = v; for (; el && el !== document.body; el = el.parentElement)
        if (el.scrollHeight > el.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(el).overflowY)) break;
      if (!el || el === document.body) el = v;
      const r = el.getBoundingClientRect(), t = v.querySelector('.thumbnail').getBoundingClientRect();
      return { id: el.id, top: r.top, bottom: r.bottom, st: el.scrollTop, max: el.scrollHeight - el.clientHeight, x: t.left + t.width / 2 }; });
    for (const dev of ['iPhone SE', 'iPad Mini', 'desktop 1280x600']) {
      const mouse = dev.startsWith('desktop');
      const { ctx, page, errs } = await open(browser, mouse ? { viewport: { width: 1280, height: 600 } } : Object.assign({}, devices[dev]), longFile, N);
      const cdp = mouse ? null : await ctx.newCDPSession(page);
      const T = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map((p) => ({ x: Math.round(p.x), y: Math.round(p.y), id: 1 })) });
      const press = async (p) => { if (mouse) { await page.mouse.move(p.x, p.y); await page.mouse.down(); } else { await T('touchStart', [p]); await page.waitForTimeout(450); } };
      const to = async (p) => { if (mouse) await page.mouse.move(p.x, p.y); else await T('touchMove', [p]); };
      const lift = async () => { if (mouse) await page.mouse.up(); else await T('touchEnd', []); };
      const glide = async (a, b) => { for (let i = 1; i <= 10; i++) { await to({ x: a.x + (b.x - a.x) * i / 10, y: a.y + (b.y - a.y) * i / 10 }); await page.waitForTimeout(20); } };
      // held still near an edge: wait (no moves) until the list stops
      const hold = async (dir) => { const t0 = Date.now(); let b = await box(page);
        while (Date.now() - t0 < 12000 && (dir > 0 ? b.st < b.max - 1 : b.st > 0)) { await page.waitForTimeout(150); b = await box(page); }
        return { b, ms: Date.now() - t0 }; };
      let b0 = await box(page);
      say(b0.max > 200 && b0.st === 0, dev + ': ' + N + ' pages, the list (#' + b0.id + ') is longer than the screen');
      // page 1 down to the end
      let a = await thumb(page, 0, 0.5);
      await press(a);
      const down = { x: b0.x, y: b0.bottom - 10 };
      await glide(a, down);
      const h1 = await hold(1);
      // a nudge past the last page, so it is dropped after it
      const last = await thumb(page, N - 1, 0.9);
      await glide(down, last);
      await lift();
      await settle(page, N);
      const o1 = await orderList(page);
      const exp1 = [...Array(N - 1)].map((_, i) => i + 2).concat([1]);
      say(h1.b.st >= h1.b.max - 1 && want(o1) === want(exp1),
          dev + ': page 1 held at the bottom edge - the list scrolls to the end (' + h1.ms + ' ms), page 1 dropped last: ' + o1.slice(-4).join(','));
      // and back up to the top
      b0 = await box(page);
      a = await thumb(page, N - 1, 0.5);
      await press(a);
      const up = { x: b0.x, y: b0.top + 10 };
      await glide(a, up);
      const h2 = await hold(-1);
      const first = await thumb(page, 0, 0.1);
      await glide(up, first);
      await lift();
      await settle(page, N);
      const o2 = await orderList(page);
      say(h2.b.st <= 0 && want(o2) === want([...Array(N)].map((_, i) => i + 1)),
          dev + ': held at the top edge - the list scrolls back up (' + h2.ms + ' ms), the page goes back first: ' + o2.slice(0, 4).join(','));
      say(await page.evaluate(() => !document.getElementById('qsThumbGhost') && !document.querySelector('#thumbnailView .qsLift')), dev + ': nothing left behind');
      say(!errs.length, dev + ': no page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));
      await page.screenshot({ path: WORK + '/long ' + dev + '.png' });
      await ctx.close();
    }
  }
  console.log('pictures in', WORK);
  await browser.close();
  srv.close();
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.message); process.exit(1); });
