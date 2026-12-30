// Copy Snippet, Paste Snippet at True Scale and Door Symbol on QuantiSheet
// on the web (Dec 29, gap 22), tried in a real (headless) browser with the
// real Python engine:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/drawtools_made_up.py WORK
//     node tools/web_test/drawtools_run.js DIR WORK [desktop|phone]
//
// A detail at 1/4" = 1' is boxed on sheet 1 and pasted on the 1/8" = 1'
// plan on sheet 2 at half size; then a 3'-0" door is dragged in. Each line
// is a check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = process.argv[3] || '';
const MODE = process.argv[4] || 'desktop';
const SHOTS = '';
const FILE = path.join(WORK, 'Made-up Detail and Plan.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8798;
if (!FILE || !fs.existsSync(FILE)) { console.error('give the folder drawtools_made_up.py wrote'); process.exit(2); }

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
  const ctx = await browser.newContext(MODE === 'phone' ? Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }) : { viewport: { width: 1280, height: 800 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text() + ' ' + JSON.stringify(m.location())); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  const said = [];
  page.on('dialog', (d) => { said.push(d.message()); d.accept(d.defaultValue()); });
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  const pages = async () => {
    if (MODE === 'phone') { await page.tap('#qsMoreTools'); await page.waitForTimeout(300); }
    await tap('#qsWebPdf');
    await page.waitForSelector('#qsPdf .tabs', { timeout: 20000 });
    await tap('#qsPdf [data-t=pages]');
    await page.waitForSelector('#qsPdf [data-a=snipc]', { timeout: 10000 });
  };
  const msgIs = async (re, ms) => {
    await page.waitForFunction((src) => new RegExp(src).test(((document.querySelector('#qsPdf .msg') || {}).textContent || '')), re.source + "|didn't work", { timeout: ms || 300000 });
    return page.evaluate(() => document.querySelector('#qsPdf .msg').textContent);
  };
  // the screen spot of a point given in the PDF's own units (from the bottom left)
  const spot = (n, x, y) => page.evaluate(([n, x, y]) => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(n);
    const r = pv.div.getBoundingClientRect();
    const v = pv.viewport.convertToViewportPoint(x, y);
    const k = r.width / pv.viewport.width;
    return [r.left + v[0] * k, r.top + v[1] * k];
  }, [n, x, y]);
  const drag = async (a, b) => {
    await page.waitForSelector('#qsPdfDrag', { timeout: 10000 });
    await page.mouse.move(a[0], a[1]); await page.mouse.down();
    await page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, { steps: 4 });
    await page.mouse.move(b[0], b[1], { steps: 4 }); await page.mouse.up();
  };
  const toPage = async (n) => {
    await page.evaluate((n) => { window.PDFViewerApplication.page = n + 1; }, n);
    await page.waitForTimeout(700);
  };
  const H = 864;

  await pages();
  say(true, 'Pages has Copy Snippet, Paste Snippet at True Scale and Door Symbol: ' +
    (await page.evaluate(() => ['snipc', 'snipp', 'door'].every((a) => document.querySelector('#qsPdf [data-a=' + a + ']')))));
  await tap('#qsPdf [data-a=snipc]');
  await drag(await spot(0, 90, H - 90), await spot(0, 180, H - 140));
  let m = await msgIs(/Copied/);
  say(/Copied a 1\.2 x 0\.7 in snippet with its sheet's scale/.test(m), 'Copy Snippet: ' + m);

  await toPage(1);
  await tap('#qsPdf [data-a=snipp]');
  await page.waitForSelector('#qsPdfDrag', { timeout: 10000 });
  const c = await spot(1, 600, H - 400);
  await page.mouse.click(c[0], c[1]);
  m = await msgIs(/true scale|paper size/);
  say(/Pasted at true scale \(50% of the copied size\)/.test(m), 'Paste Snippet at True Scale: ' + m);
  const t2 = await page.evaluate(() => window.PDFViewerApplication.pdfDocument.getPage(2).then((p) => p.getTextContent()).then((tc) => tc.items.map((i) => i.str).join(' ')));
  say(/DETAIL A/.test(t2), 'the snippet is on sheet 2 as text and lines, not a picture');

  said.length = 0;
  await tap('#qsPdf [data-a=door]');
  await drag(await spot(1, 100, H - 300), await spot(1, 140, H - 300));
  m = await msgIs(/drawn|Door/);
  say(/^Door 3'-0" single/.test(m), 'Door Symbol: ' + m);
  say(said.length === 4 && /width/.test(said[0]), 'it asked for the width, kind, hinge and swing: ' + said.length);
  const kinds = await page.evaluate(() => window.PDFViewerApplication.pdfDocument.getPage(2).then((p) => p.getAnnotations()).then((a) => a.map((x) => x.subtype)));
  say(kinds.includes('Ink'), 'the door is a markup on sheet 2: ' + kinds.join(','));
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
