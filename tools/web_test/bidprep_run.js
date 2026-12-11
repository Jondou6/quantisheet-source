// Bid Prep on QuantiSheet on the web (Dec 8, Roger), tried in a real
// (headless) browser with the real Python engine, at a computer's size, an
// iPhone's and an iPad's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/bidprep_run.js DIR BOOK.pdf [SHOTS]
//
// BOOK.pdf: the made-up spec book of tests/test_bidprep.py (python3 -c
// "import sys; sys.path[:0]=['tests','.']; import test_bidprep as t;
// t.spec_book().save('book.pdf')"). SHOTS: a folder for screenshots.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const BOOK = path.resolve(process.argv[3] || 'book.pdf');
const SHOTS = process.argv[4] ? path.resolve(process.argv[4]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8783, URL = 'http://127.0.0.1:' + PORT + '/';
const N = 20;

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
  page.on('dialog', (d) => d.accept());
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', BOOK);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), N, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  return { ctx, page, errs };
}

const read = (page) => page.waitForFunction(() => /Read \d+ page/.test((document.querySelector('#qsBidPrep .msg') || {}).textContent || ''),
  null, { timeout: 240000 });

(async () => {
  const browser = await chromium.launch();
  {
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1366, height: 860 } });
    await page.waitForSelector('#qsWebBidPrep', { state: 'visible', timeout: 20000 });
    say(true, 'desktop: a Bid Prep button beside Bid Tools');
    await page.click('#qsWebBidPrep');
    await read(page);
    // Dec 11: the twelve bid facts as cards, each with its badge, the
    // answer in a line and its page; what isn't in the book folded
    const cards = await page.$$eval('#qsBidPrep .card', (els) => els.map((e) => [e.dataset.k, e.querySelector('.badge').textContent,
      e.querySelector('.ans').textContent]));
    say(cards.length === 10 && cards[0][0] === 'contract_time' && cards.every((c) => c[1] && c[2]),
        'desktop: a card for each fact the book answers ' + JSON.stringify(cards.map((c) => c[0])));
    const ld = cards.find((c) => c[0] === 'ld') || [];
    const body = await page.textContent('#qsBidPrep .body');
    say(ld[1] === 'Answered' && ld[2] === '$2,000 per day.' && /Changed by Addendum 1/.test(body) && /\$1,500 per day/.test(body),
        'desktop: liquidated damages is Answered, $2,000 per day, changed by Addendum 1 (was $1,500) ' + JSON.stringify(ld));
    say(/no text QuantiSheet can read/.test(body), 'desktop: the scanned page is said once, in the note');
    say(/Bid Form/.test(body) && /Allowance 1: Include the sum of \$25,000/.test(body) && /Unit Price 1: Rock excavation/.test(body),
        'desktop: bid form, allowances, unit prices listed on their cards');
    const look = await page.evaluate(() => {
      const q = (s) => document.querySelector('#qsBidPrep ' + s);
      const cs = [...document.querySelectorAll('#qsBidPrep .card')];
      const xs = new Set(cs.map((c) => Math.round(c.getBoundingClientRect().left)));
      const gone = q('details.gone');
      return { ocr: !!q('.warnbox [data-a=ocr]'), main: [...document.querySelectorAll('#qsBidPrep button.main')].map((b) => b.dataset.a),
        stats: q('.stats').textContent, wide: q('.body').scrollWidth <= q('.body').clientWidth + 1, cols: xs.size,
        gone: gone ? gone.querySelector('summary').textContent : '', goneOpen: gone ? gone.open : null,
        sum: (q('.sum') || {}).textContent || '', also: [...document.querySelectorAll('#qsBidPrep .card details')].every((d) => !d.open),
        note: getComputedStyle(q('.warnbox b')).color, red: /NOT FOUND|Not found/.test(q('.body').textContent) };
    });
    say(look.cols === 2, 'desktop: the cards are in two columns (' + look.cols + ')');
    say(/Not in this book \(2\)/.test(look.gone) && /Bids due/.test(look.gone) && /Retainage/.test(look.gone) && look.goneOpen === false,
        'desktop: what is not in the book is folded into one line ' + JSON.stringify(look.gone));
    say(/^Contract time: 300 calendar days\./.test(look.sum), 'desktop: a summary in plain words leads ' + JSON.stringify(look.sum.slice(0, 80)));
    say(look.also && !look.red, 'desktop: "where else it is mentioned" is folded, and no red NOT FOUND');
    say(look.ocr, 'desktop: the scan note offers Read the Scanned Pages (OCR)');
    say(look.main.length === 1 && look.main[0] === 'pdf', 'desktop: one filled button, the packet PDF');
    say(/9 answered/.test(look.stats) && /2 not in this book/.test(look.stats) && /20 page\(s\) read/.test(look.stats) && look.wide,
        'desktop: the counts by badge are shown and nothing runs off the side ' + JSON.stringify(look.stats));
    await shot(page, 'web-desktop-1-bid-prep.png');
    // a page button goes to the page
    await page.click('#qsBidPrep .card[data-k=contract_time] button.pg');
    await page.waitForFunction(() => !document.getElementById('qsBidPrep'));
    await page.waitForTimeout(600);
    say(await page.evaluate(() => window.PDFViewerApplication.page) === 9, 'desktop: tapping p. 9 goes to page 9');
    // open again: the list is kept (no second read)
    await page.click('#qsWebBidPrep');
    await read(page);
    say(true, 'desktop: open again shows the list straight away');
    // 7: the contents made clickable
    await page.click('#qsBidPrep [data-a=toc]');
    await page.waitForFunction(() => /now open their section/.test((document.querySelector('#qsBidPrep .msg') || {}).textContent || ''), null, { timeout: 240000 });
    say(/14 contents line/.test(await page.textContent('#qsBidPrep .msg')), 'desktop: 14 contents lines made clickable');
    const links = await page.evaluate(async () => {
      const d = window.PDFViewerApplication.pdfDocument; const out = [];
      for (const n of [2, 3]) { const a = await (await d.getPage(n)).getAnnotations(); out.push(a.filter((x) => x.subtype === 'Link').length); }
      return out;
    });
    say(links[0] + links[1] === 14, 'desktop: the contents pages carry 14 real PDF links ' + JSON.stringify(links));
    await page.click('#qsBidPrep .x');
    await page.evaluate(() => { window.PDFViewerApplication.page = 3; });
    await page.waitForTimeout(900);
    await shot(page, 'web-desktop-2-clickable-contents.png');
    // click 03 30 00 in the contents: it goes to the section
    const box = await page.evaluate(() => {
      const els = [...document.querySelectorAll('.page[data-page-number="3"] .annotationLayer a')];
      const spans = [...document.querySelectorAll('.page[data-page-number="3"] .textLayer span')];
      const s = spans.find((x) => /03 30 00/.test(x.textContent));
      if (!s) return { miss: spans.slice(0, 12).map((x) => x.textContent) };
      const r = s.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, n: els.length };
    });
    if (box && !box.miss) {
      await page.mouse.click(box.x, box.y);
      await page.waitForTimeout(900);
      say(await page.evaluate(() => window.PDFViewerApplication.page) === 15, 'desktop: clicking 03 30 00 in the contents opens page 15 (the section)');
    } else say(false, 'desktop: 03 30 00 not found on the contents page ' + JSON.stringify(box));
    // the packet PDF downloads
    await page.click('#qsWebBidPrep');
    await read(page);
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.click('#qsBidPrep [data-a=pdf]')]);
    say(/Bid Prep\.pdf$/.test(dl.suggestedFilename()), 'desktop: the Bid Prep packet PDF downloads (' + dl.suggestedFilename() + ')');
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPhone 13']);
    // reachable from Edit too (Chief, Dec 8)
    await page.evaluate(() => { const e = document.getElementById('qsWebEdit'); if (e) e.click(); });
    await page.waitForFunction(() => document.body.classList.contains('qsEditing'), null, { timeout: 10000 });
    await page.waitForSelector('#qsEditMore', { state: 'visible', timeout: 10000 });
    await shot(page, 'iphone-0-edit-more-tools.png');
    await page.tap('#qsEditMore');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebBidPrep', { state: 'visible', timeout: 10000 });
    say(true, 'iPhone: in Edit, More tools opens the sheet with Bid Prep');
    await page.tap('#qsWebBidPrep');
    await read(page);
    say(true, 'iPhone: Bid Prep opens from Edit');
    await page.evaluate(() => window.QSBidPrep.close());
    await page.tap('#qsEditDone');
    await page.waitForTimeout(500);
    const inSheet = await page.evaluate(() => { const b = document.getElementById('qsWebBidPrep'); return !!b && !!b.closest('#qsToolSheet'); });
    say(inSheet, 'iPhone: Bid Prep is in the More tools sheet');
    await page.tap('#qsMoreTools');
    await page.waitForTimeout(400);
    await shot(page, 'iphone-1-more-tools.png');
    const tall = await page.evaluate(() => document.getElementById('qsWebBidPrep').getBoundingClientRect().height);
    say(tall >= 40, 'iPhone: its button is finger-sized (' + Math.round(tall) + 'px)');
    await page.tap('#qsWebBidPrep');
    await read(page);
    const w = await page.evaluate(() => document.querySelector('#qsBidPrep .box').getBoundingClientRect().width);
    say(w >= 380, 'iPhone: Bid Prep fills the screen (' + Math.round(w) + 'px)');
    const small = await page.$$eval('#qsBidPrep button', (bs) => bs.filter((b) => b.offsetParent && b.getBoundingClientRect().height < 40).length);
    say(small === 0, 'iPhone: every button is at least 40px tall');
    await shot(page, 'iphone-2-bid-prep.png');
    const phone = await page.evaluate(() => {
      const cs = [...document.querySelectorAll('#qsBidPrep .card')];
      const chips = [...document.querySelectorAll('#qsBidPrep button.pg')].filter((b) => b.offsetParent);
      return { cols: new Set(cs.map((c) => Math.round(c.getBoundingClientRect().left))).size,
        chip: Math.min(...chips.map((b) => b.getBoundingClientRect().height)),
        wide: document.querySelector('#qsBidPrep .body').scrollWidth <= document.querySelector('#qsBidPrep .body').clientWidth + 1 };
    });
    say(phone.cols === 1 && phone.wide, 'iPhone: the cards are in one column and nothing runs off the side');
    say(phone.chip >= 44, 'iPhone: every page chip is at least 44px tall (' + Math.round(phone.chip) + 'px)');
    await page.evaluate(() => document.querySelector('#qsBidPrep .card[data-k=ld]').scrollIntoView());
    await shot(page, 'iphone-3-bid-prep-ld.png');
    await page.tap('#qsBidPrep .card[data-k=contract_time] button.pg');
    await page.waitForTimeout(800);
    say(await page.evaluate(() => window.PDFViewerApplication.page) === 9, 'iPhone: tapping p. 9 goes to page 9');
    say(errs.length === 0, 'iPhone: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPad (gen 7)']);
    const row = await page.evaluate(() => { const b = document.getElementById('qsWebBidPrep'); return b ? b.getBoundingClientRect().width : 0; });
    say(row === 0, 'iPad: the top row is left as it was (no extra button)');
    await page.tap('#secondaryToolbarToggle');
    await page.waitForSelector('#qsBidPrepMenu', { state: 'visible', timeout: 10000 });
    await shot(page, 'ipad-1-menu.png');
    await page.tap('#qsBidPrepMenu');
    await read(page);
    say(true, 'iPad: Bid Prep from the >> menu reads the book');
    const pad = await page.evaluate(() => {
      const cs = [...document.querySelectorAll('#qsBidPrep .card')];
      const chips = [...document.querySelectorAll('#qsBidPrep button.pg')].filter((b) => b.offsetParent);
      return { cols: new Set(cs.map((c) => Math.round(c.getBoundingClientRect().left))).size,
        chip: Math.min(...chips.map((b) => b.getBoundingClientRect().height)) };
    });
    say(pad.cols === 2 && pad.chip >= 44, 'iPad: two columns of cards, chips at least 44px tall ' + JSON.stringify(pad));
    await shot(page, 'ipad-2-bid-prep.png');
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
