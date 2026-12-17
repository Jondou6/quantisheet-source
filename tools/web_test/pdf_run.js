// PDF Tools (links, stamps, bookmarks, page clean-up, accessibility) on
// QuantiSheet on the web, tried in a real (headless) browser with the real
// Python engine:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/pdf_run.js DIR
//
// A made-up 3-page PDF with a typed web address and a blank page. Desktop
// size, then a phone size.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-pdf-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
let nextPrompt = null, promptAnswers = [];
const PORT = 8781, URL = 'http://127.0.0.1:' + PORT + '/';

async function made() {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  d.addPage([612, 792]).drawText('SHEET A-101  see www.acme-made-up.com', { x: 72, y: 700, size: 18, font: f });
  d.addPage([612, 792]);
  d.addPage([612, 792]).drawText('SHEET A-102', { x: 72, y: 700, size: 18, font: f });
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

const pages = (page) => page.evaluate(() => window.PDFViewerApplication.pagesCount);
const msg = (page) => page.evaluate(() => (document.querySelector('#qsPdf .msg') || {}).textContent || '');
async function shows(page, re, ms) {
  await page.waitForFunction((src) => {
    const m = document.querySelector('#qsPdf .msg'), b = document.querySelector('#qsPdf .body');
    return new RegExp(src).test(((m && m.textContent) || '') + ' ' + ((b && b.textContent) || ''));
  }, re.source, { timeout: ms || 180000 });
}

async function open(browser, opts, file, n) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (d) => {
    if (d.type() !== 'prompt') return d.accept();
    const a = promptAnswers.length ? promptAnswers.shift() : nextPrompt;
    nextPrompt = null;
    return d.accept(a != null ? a : (d.defaultValue() || 'Made-up'));
  });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), n, { timeout: 30000 });
  await page.waitForTimeout(800);
  return { ctx, page, errs };
}

(async () => {
  const FILE = WORK + '/Made-up Set.pdf';
  fs.writeFileSync(FILE, await made());
  const browser = await chromium.launch();

  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1366, height: 768 } }, FILE, 3);
    await page.waitForSelector('#qsWebPdf', { state: 'attached', timeout: 20000 });
    say(true, 'desktop: a PDF Tools button beside the other tools');
    await page.$eval('#qsWebPdf', (b) => b.click());   // under More on a mouse screen
    await page.waitForSelector('#qsPdf .tabs');
    say((await page.$$('#qsPdf .tabs [data-t]')).length === 7, 'seven tabs (Text & Scans since w7h)');
    // Links
    await shows(page, /No links|Page/);
    await page.click('#qsPdf [data-a=auto]');
    await shows(page, /acme-made-up\.com/);
    say(/https:\/\/www\.acme-made-up\.com/.test(await page.textContent('#qsPdf .body')), 'links: a typed web address becomes a clickable link');
    // Draw a Link: drag a box on the page, then say where it goes (page 3)
    nextPrompt = '3';
    await page.click('#qsPdf [data-a=draw]');
    await page.waitForSelector('#qsPdfDrag', { timeout: 10000 });
    const pr = await page.evaluate(() => { const r = document.querySelector('#qsPdfDrag').getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; });
    await page.mouse.move(pr.x + pr.w * 0.2, pr.y + pr.h * 0.5);
    await page.mouse.down();
    await page.mouse.move(pr.x + pr.w * 0.4, pr.y + pr.h * 0.6, { steps: 5 });
    await page.mouse.up();
    await shows(page, /Link added on page 1/);
    const got = await page.evaluate(() => window.PDFViewerApplication.pdfDocument.getPage(1).then((p) => p.getAnnotations())
      .then((a) => a.filter((x) => x.subtype === 'Link' && !x.url).map((x) => x.rect)));
    say(got.length === 1 && got[0][0] > 100 && got[0][0] < 140 && got[0][1] > 300 && got[0][1] < 340,
        'links: Draw a Link puts a page link where the box was dragged ' + JSON.stringify(got));
    // Add a QR Code
    promptAnswers = ['https://acme-made-up.com/model', 'Scan me', 'Top left'];
    await page.click('#qsPdf [data-a=qr]');
    await shows(page, /QR code added to page 1/, 240000);
    say(/acme-made-up\.com\/model/.test(await page.textContent('#qsPdf .body')), 'links: Add a QR Code prints a code with a link over it');
    promptAnswers = [];
    // Pages: blank page and word count
    await page.click('#qsPdf [data-t=pages]');
    await page.click('#qsPdf [data-a=blank]');
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 2, null, { timeout: 120000 });
    say(await pages(page) === 2, 'pages: the blank page is found and deleted');
    await page.click('#qsPdf [data-a=words]');
    await shows(page, /Characters/);
    say(true, 'pages: word count shows');
    // Bookmarks: add one
    await page.click('#qsPdf [data-t=bm]');
    await page.waitForSelector('#qsPdf [data-a=add]');
    await page.click('#qsPdf [data-a=add]');
    await shows(page, /page 1/);
    say(/Page 1/.test(await page.textContent('#qsPdf .body')), 'bookmarks: Add puts a bookmark on the page showing');
    // Stamps: place a construction stamp
    await page.click('#qsPdf [data-t=stamps]');
    await page.waitForSelector('#qsPdf .stamp', { timeout: 60000 });
    say((await page.$$('#qsPdf .stamp')).length === 8, 'stamps: the 8 construction stamps come first, the standard ones are put away');
    await page.click('#qsPdf [data-a=more]');
    await page.waitForFunction(() => document.querySelectorAll('#qsPdf .stamp').length === 22, null, { timeout: 60000 });
    say(true, 'stamps: More shows the 14 standard stamps too');
    await page.click('#qsPdf [data-a=more]');
    await page.waitForFunction(() => document.querySelectorAll('#qsPdf .stamp').length === 8, null, { timeout: 60000 });
    await page.click('#qsPdf .stamp');
    await page.click('#qsPdf [data-a=place]');
    await page.waitForFunction(() => /Stamped page|didn't work/.test((document.querySelector('#qsPdf .msg') || {}).textContent || ''), null, { timeout: 60000 });
    say(/Stamped page 1/.test(await msg(page)), 'stamps: a stamp goes on the page');
    say(await page.evaluate(() => window.PDFViewerApplication.pdfDocument.getPage(1).then((p) => p.getAnnotations())
      .then((a) => a.some((x) => x.subtype === 'Stamp'))), 'stamps: the stamp is a real stamp in the PDF');
    // Accessibility
    await page.click('#qsPdf [data-t=tags]').catch(() => page.click('#qsPdf .tabs [data-t]:nth-child(5)'));
    await page.waitForSelector('#qsPdf [data-a=tag]', { timeout: 60000 });
    say(true, 'accessibility: an untagged PDF offers Tag This PDF');
    await page.click('#qsPdf [data-a=tag]');
    await shows(page, /Read in this order/);
    const tg = await page.textContent('#qsPdf .body');
    // the web's PDF engine is older: it lists the tags but can't show their words
    say(/Paragraph/.test(tg), 'accessibility: tagging builds the reading order ' + (/Paragraph/.test(tg) ? '' : tg.slice(0, 300)));
    say(/older version/.test(tg), 'accessibility: says why tag words show only in the desktop app');
    say(/\d+ tags: /.test(await msg(page)), 'accessibility: a summary of what the tags are (' + (await msg(page)) + ')');
    await page.selectOption('#qsPdf .kind', 'links');
    await page.waitForFunction(() => { const k = document.querySelector('#qsPdf .kind'); const rs = [...document.querySelectorAll('#qsPdf tr[data-i]')];
      return k && k.value === 'links' && rs.length > 0 && rs.every((t) => /Link/.test(t.children[0].textContent)); }, null, { timeout: 60000 });
    say(true, 'accessibility: Show narrows the list (links only)');
    await page.selectOption('#qsPdf .kind', 'all');
    await page.waitForFunction(() => (document.querySelector('#qsPdf .kind') || {}).value === 'all', null, { timeout: 60000 });
    await page.fill('#qsPdf .title', 'Made-up Set');
    await page.click('#qsPdf [data-a=info]');
    await shows(page, /Saved\./);
    say(true, 'accessibility: title and language saved');
    await page.click('#qsPdf .x');
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  {
    const { ctx, page, errs } = await open(browser, devices['iPhone 13'], FILE, 3);
    await page.waitForTimeout(1500);
    if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) { await page.tap('#qsEditDone'); await page.waitForTimeout(500); }
    // on a phone PDF Tools is in More tools, beside Estimate and Bid Tools
    const inSheet = await page.evaluate(() => { const b = document.getElementById('qsWebPdf');
      return !!b && !!b.closest('#qsToolSheet'); });
    say(inSheet, 'phone: PDF Tools is in the More tools sheet');
    await page.tap('#qsMoreTools');
    await page.waitForTimeout(400);
    const tall = await page.evaluate(() => document.getElementById('qsWebPdf').getBoundingClientRect().height);
    say(tall >= 40, 'phone: its button is finger-sized (' + Math.round(tall) + 'px)');
    await page.tap('#qsWebPdf');
    await page.waitForSelector('#qsPdf .tabs', { timeout: 10000 });
    say(true, 'phone: tapping it opens PDF Tools');
    await page.evaluate(() => window.QSPdfTools.close());
    await page.evaluate(() => window.QSPdfTools.open('pages'));
    const w = await page.evaluate(() => document.querySelector('#qsPdf .box').getBoundingClientRect().width);
    say(w >= 380, 'phone: PDF Tools fills the screen (' + Math.round(w) + 'px)');
    const small = await page.$$eval('#qsPdf .top button', (bs) => bs.filter((b) => b.getBoundingClientRect().height < 40).length);
    say(small === 0, 'phone: every button is at least 40px tall');
    say(errs.length === 0, 'phone: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  {
    const { ctx, page, errs } = await open(browser, devices['iPad (gen 7)'], FILE, 3);
    await page.waitForTimeout(1500);
    if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
      const done = await page.$('#qsEditDone'); if (done) { await done.tap(); await page.waitForTimeout(500); }
    }
    // the iPad's top row is full: PDF Tools is first in the >> menu
    const row = await page.evaluate(() => { const b = document.getElementById('qsWebPdf'); return b ? b.getBoundingClientRect().width : 0; });
    say(row === 0, 'iPad: the top row is left as it was (no extra button)');
    await page.tap('#secondaryToolbarToggle');
    await page.waitForSelector('#qsPdfMenu', { state: 'visible', timeout: 10000 });
    const m = await page.evaluate(() => { const r = document.getElementById('qsPdfMenu').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; });
    say(m[1] >= 32, 'iPad: PDF Tools is in the >> menu ' + JSON.stringify(m));
    await page.tap('#qsPdfMenu');
    await page.waitForSelector('#qsPdf .tabs', { timeout: 10000 });
    say(true, 'iPad: tapping it opens PDF Tools');
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
