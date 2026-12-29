// Print Preview on QuantiSheet on the web (Dec 29): Print (the toolbar,
// the >> menu, the phone's More sheet, Ctrl+P) shows each page on its
// paper first; Print there hands only the chosen pages, on the chosen
// paper, to the browser's print window. In a real (headless) browser at a
// computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/print_run.js DIR "a made-up.pdf" [desktop|ipad|phone] [SHOTS_DIR]
//
// on the made-up three sheets tests/test_print_preview_dec29.py writes
// (two 36x24 sheets with a markup on the first, one letter page).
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
const PORT = 8821;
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
  const ctx = await browser.newContext(Object.assign({}, MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } }));
  const page = await ctx.newPage();
  // the browser's print window can't open here: count the calls, and what
  // was on the paper at that moment
  await page.addInitScript(() => {
    window.__printed = [];
    window.print = function () {
      const c = document.getElementById('printContainer');
      const imgs = c ? Array.from(c.querySelectorAll('.printedPage img')) : [];
      const pg = Array.from(document.querySelectorAll('style')).map((s) => s.textContent).filter((t) => /@page\s*\{\s*size/.test(t)).pop() || '';
      window.__printed.push({ pages: imgs.length, sizes: imgs.map((i) => [i.naturalWidth, i.naturalHeight]),
        page: pg, flag: document.body.hasAttribute('data-qsprinting') });
    };
  });
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (dl) => dl.accept());
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  const shot = async (n) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, MODE + '-' + n + '.png') }); } };
  const ready = () => page.waitForFunction(() => {
    const b = document.querySelector('#qsPrint');
    return b && !b.hidden && !b.querySelector('[data-a=print]').disabled && b.dataset.shown;
  }, null, { timeout: 60000 });

  // the pure parts
  const pure = await page.evaluate(() => {
    const P = window.QSPrint;
    return { r1: P.parsePages('1-2, 3', 3), r2: P.parsePages('3-1', 3), r3: P.parsePages('4', 3), r4: P.parsePages('x', 3),
      land: P.paperSize('tabloid', 'auto', [{ width: 2592, height: 1728 }]), port: P.paperSize('letter', 'portrait', []),
      fit: P.fit(3600, 2400, 0, 0, 500, 700) };
  });
  say(JSON.stringify(pure.r1) === '[0,1,2]' && JSON.stringify(pure.r2) === '[0,1,2]' && pure.r3 === null && pure.r4 === null, MODE + ': page lists read (1-2, 3; 3-1; out of range refused)');
  say(JSON.stringify(pure.land) === '[17,11]' && JSON.stringify(pure.port) === '[8.5,11]', MODE + ': Auto turns the paper to the sheets');
  say(Math.abs(pure.fit[2] - 500) < 1e-6 && Math.abs(pure.fit[3] - 500 * 2 / 3) < 1e-6, MODE + ': a 36x24 sheet keeps its shape on the paper');

  // 1. Print (as the person presses it) opens the preview, not the printer
  if (MODE === 'desktop') {
    await page.click('#printButton');
  } else if (MODE === 'phone') {
    await tap('#qsMoreBtn');
    await page.waitForSelector('#qsMore:not([hidden])');
    await page.waitForTimeout(400);
    say(await page.isVisible('#qsPrintPreviewMore'), MODE + ': More has Print Preview under Print');
    await shot('0-more');
    const pr = page.locator('#qsMore .sheet button.item', { hasText: /^Print$/ });
    await pr.tap();
  } else {
    await tap('#secondaryToolbarToggle');
    await page.waitForTimeout(400);
    say(await page.isVisible('#qsPrintPreviewMenu'), MODE + ': the >> menu has Print Preview');
    await tap('#secondaryPrint');
  }
  await ready();
  say(true, MODE + ': Print opened the preview');
  say(await page.evaluate(() => window.QSPrint.fromJob()), MODE + ': the pages come from the job (edits and takeoff inside)');
  say((await page.evaluate(() => window.__printed.length)) === 0, MODE + ': nothing went to the printer yet');
  const first = await page.evaluate(() => ({ where: document.querySelector('#qsPrint .where').textContent,
    note: document.querySelector('#qsPrint .note').textContent, w: document.querySelector('#qsPrint .view canvas').width,
    h: document.querySelector('#qsPrint .view canvas').height }));
  say(first.where === 'Page 1 of 3', MODE + ': shows page 1 of 3 (' + first.where + ')');
  say(first.w > first.h && /landscape/.test(first.note), MODE + ': the 36x24 sheets go landscape on Auto (' + first.note + ')');
  await shot('1-preview');

  // 2. the markup is on the preview (the red-ish rectangle markup's ink)
  const ink = await page.evaluate(() => {
    const c = document.querySelector('#qsPrint .view canvas'), x = c.getContext('2d');
    const d = x.getImageData(0, 0, c.width, c.height).data;
    let red = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i] > 200 && d[i] - d[i + 1] > 50 && d[i] - d[i + 2] > 50) red++;
    return red;
  });
  say(ink > 10, MODE + ': the markup shows on the preview (' + ink + ' red px)');

  // 3. next page; the letter page alone goes portrait
  await tap('#qsPrint [data-a=next]');
  await tap('#qsPrint [data-a=next]');
  await page.waitForFunction(() => document.querySelector('#qsPrint .where').textContent === 'Page 3 of 3');
  await tap('#qsPrint input[value=this]');
  await page.waitForFunction(() => document.getElementById('qsPrint').dataset.shown === '3');
  const third = await page.evaluate(() => ({ w: document.querySelector('#qsPrint .view canvas').width, h: document.querySelector('#qsPrint .view canvas').height,
    next: document.querySelector('#qsPrint [data-a=next]').disabled, note: document.querySelector('#qsPrint .note').textContent }));
  say(third.h > third.w && third.next && /1 page on Letter, portrait/.test(third.note), MODE + ': This page (the letter page) goes portrait; Next stops at the end (' + third.note + ')');
  await shot('2-letter-page');

  // 4. a bad list is refused, a good one is printed on the chosen paper
  await tap('#qsPrint input[value=some]');
  await page.fill('#qsPrint [data-k=range]', '9');
  await page.waitForTimeout(200);
  say(/Type pages like/.test(await page.textContent('#qsPrint .note')), MODE + ': a page the PDF hasn\'t got is refused');
  await page.fill('#qsPrint [data-k=range]', '1-2');
  await page.selectOption('#qsPrint [data-k=paper]', 'tabloid');
  await page.waitForFunction(() => document.getElementById('qsPrint').dataset.shown === '3');
  await shot('3-tabloid');
  await tap('#qsPrint [data-a=print]');
  await page.waitForFunction(() => window.__printed.length === 1, null, { timeout: 60000 });
  await page.waitForTimeout(300);
  const job = await page.evaluate(() => Object.assign({ last: window.QSPrint.lastJob, hidden: document.getElementById('qsPrint').hidden,
    left: document.getElementById('printContainer').children.length }, window.__printed[0]));
  say(job.pages === 2 && JSON.stringify(job.last.pages) === '[1,2]', MODE + ': Print sent pages 1-2 only (' + job.pages + ' pages)');
  say(/size:\s*17in 11in/.test(job.page), MODE + ': on tabloid, landscape (' + job.page + ')');
  say(job.sizes.every((s) => s[0] === 2550 && s[1] === 1650), MODE + ': each printed page is the whole sheet of paper at 150 dpi (' + JSON.stringify(job.sizes[0]) + ')');
  say(job.flag && job.hidden, MODE + ': only the pages print (the app and the preview are hidden from the printer)');
  say(job.left === 0 && !(await page.evaluate(() => document.body.hasAttribute('data-qsprinting'))), MODE + ': tidied up after printing');

  // 5. the choice of paper is kept; untick the preview and Print prints at once (PDF.js's own print)
  await page.evaluate(() => window.QSPrint.open());
  await ready();
  say((await page.inputValue('#qsPrint [data-k=paper]')) === 'tabloid', MODE + ': the paper chosen last time is kept');
  await tap('#qsPrint [data-k=always]');
  await tap('#qsPrint [data-a=close]');
  say(await page.evaluate(() => !window.QSPrint.wanted()), MODE + ': unticked, kept on this device');
  await page.evaluate(() => window.PDFViewerApplication.triggerPrinting());
  await page.waitForFunction(() => window.__printed.length === 2, null, { timeout: 60000 });
  say(await page.evaluate(() => document.getElementById('qsPrint').hidden), MODE + ': with it unticked, Print goes straight to the printer');
  await page.evaluate(() => window.QSPrint.setWanted(true));

  say(errs.length === 0, MODE + ': no errors on the page' + (errs.length ? ': ' + errs.join(' | ') : ''));
  await browser.close();
  srv.close();
  console.log(bad ? bad + ' FAILED' : 'all ok');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
