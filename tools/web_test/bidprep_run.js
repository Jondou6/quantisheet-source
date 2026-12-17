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
    await page.waitForSelector('#qsWebBidPrep', { state: 'attached', timeout: 20000 });
    say(true, 'desktop: a Bid Prep button beside Bid Tools');
    await page.$eval('#qsWebBidPrep', (b) => b.click());   // under More on a mouse screen
    await read(page);
    const items = await page.$$eval('#qsBidPrep .item', (els) => els.map((e) => [e.className, e.querySelector('.t').firstChild.textContent]));
    say(items.length >= 8 && items.slice(0, 7).every((x) => /found/.test(x[0]) && !/notfound/.test(x[0])) && /Table of contents/.test(items[7][1]),
        'desktop: the 7 items are found, then the contents ' + JSON.stringify(items.slice(0, 8)));
    // Dec 15: then the watch list (the starter list the first time)
    const watch = await page.evaluate(() => [...document.querySelectorAll('#qsBidPrep .grp ~ .item .t')].map((t) => t.firstChild.textContent));
    say(/Your watch list/.test(await page.textContent('#qsBidPrep .body')) && watch.indexOf('Bid bond %') >= 0 && watch.indexOf('Door hardware') >= 0,
        'desktop: the watch list follows, starter entries read on every page ' + JSON.stringify(watch));
    const cited = await page.evaluate(() => { const r = document.querySelectorAll('#qsBidPrep .item')[2].querySelector('.row');
      return { cite: (r.querySelector('.cite') || {}).textContent || '', q: r.querySelector('.q').textContent }; });
    say(/^Section 00 52 13 Agreement Form/.test(cited.cite) && /liquidated damages shall be assessed/.test(cited.q),
        'desktop: each line is cited - its section and its sentence ' + JSON.stringify(cited));
    const body = await page.textContent('#qsBidPrep .body');
    say(/\$1,500\.00 per calendar day/.test(body) && /Addendum 1/.test(body) && /\$2,000\.00 per calendar day/.test(body), 'desktop: the LD amounts, the addendum named');
    say(/no text QuantiSheet can read/.test(body), 'desktop: the scanned page is said in red');
    say(/00 41 13 Bid Form/.test(body) && /01 21 00 Allowances/.test(body) && /Unit Price 1: Rock excavation/.test(body), 'desktop: bid form, allowances, unit prices with sections');
    // Dec 11, the new look: a tag and the answer in a line on each item,
    // the scanned pages' banner with its button, one filled button
    const look = await page.evaluate(() => {
      const q = (s) => document.querySelector('#qsBidPrep ' + s);
      const ld = document.querySelectorAll('#qsBidPrep .item')[2];
      return { tag: ld.querySelector('.tag').textContent, ans: (ld.querySelector('.ans') || {}).textContent || '',
        ocr: !!q('.warnbox [data-a=ocr]'), main: [...document.querySelectorAll('#qsBidPrep button.main')].map((b) => b.dataset.a),
        stats: q('.stats').textContent, wide: q('.body').scrollWidth <= q('.body').clientWidth + 1 };
    });
    say(look.tag === 'Found' && /^\$1,500\.00 per calendar day; \$2,000\.00 per calendar day \(Addendum 1\)$/.test(look.ans),
        'desktop: liquidated damages is tagged Found with its answer in a line ' + JSON.stringify(look));
    say(look.ocr, 'desktop: the scanned pages banner offers Read the Scanned Pages (OCR)');
    say(look.main.length === 1 && look.main[0] === 'pdf', 'desktop: one filled button, the packet PDF');
    say(/7 found/.test(look.stats) && /20 page\(s\) read/.test(look.stats) && look.wide, 'desktop: the counts are shown and nothing runs off the side');
    await shot(page, 'web-desktop-1-bid-prep.png');
    // a page button goes to the page, the sentence highlighted (Dec 15)
    await page.click('#qsBidPrep .item:nth-child(5) button.pg');
    await page.waitForFunction(() => !document.getElementById('qsBidPrep'));
    await page.waitForTimeout(900);
    say(await page.evaluate(() => window.PDFViewerApplication.page) === 9, 'desktop: tapping p. 9 goes to page 9');
    const hl = await page.evaluate(() => {
      const boxes = [...document.querySelectorAll('.page[data-page-number="9"] .qsCiteHl')];
      const spans = [...document.querySelectorAll('.page[data-page-number="9"] .textLayer span')].filter((x) => /liquidated damages shall be/.test(x.textContent));
      const over = spans.length && boxes.length ? (() => { const a = spans[0].getBoundingClientRect(), b = boxes[0].getBoundingClientRect();
        return a.left >= b.left - 4 && a.top >= b.top - 6 && a.bottom <= b.bottom + 6; })() : false;
      return { n: boxes.length, over, strip: !!document.getElementById('qsCiteStrip'), text: (document.querySelector('#qsCiteStrip .c') || {}).textContent };
    });
    say(hl.n === 3 && hl.over && hl.strip, 'desktop: the sentence is highlighted (its 3 lines) over its words, with Back / Mark It ' + JSON.stringify(hl));
    await shot(page, 'web-desktop-3-highlight.png');
    // zoom in: the highlight follows the page
    await page.evaluate(() => { window.PDFViewerApplication.pdfViewer.currentScaleValue = '1.6'; });
    await page.waitForTimeout(1500);
    say(await page.evaluate(() => document.querySelectorAll('.page[data-page-number="9"] .qsCiteHl').length) === 3, 'desktop: zoomed in, the highlight is still on the sentence');
    // Mark It in the Book: a real highlight in the PDF
    await page.click('#qsCiteStrip [data-a=mark]');
    await page.waitForFunction(() => /Marked in the book/.test((document.querySelector('#qsCiteStrip .c') || {}).textContent || ''), null, { timeout: 120000 });
    const marks = await page.evaluate(async () => (await (await window.PDFViewerApplication.pdfDocument.getPage(9)).getAnnotations())
      .filter((a) => a.subtype === 'Highlight').map((a) => (a.titleObj || {}).str || a.title || ''));
    say(marks.length === 1 && /Bid Prep/.test(marks[0]), 'desktop: Mark It in the Book puts a Bid Prep highlight in the PDF ' + JSON.stringify(marks));
    await page.evaluate(() => { window.PDFViewerApplication.pdfViewer.currentScaleValue = 'auto'; });
    await page.click('#qsCiteStrip [data-a=back]');
    await read(page);
    say(true, 'desktop: Back to Bid Prep shows the list again');
    // the watch list: add one, save, it's read on every page
    await page.click('#qsBidPrep [data-a=watch]');
    await page.waitForSelector('#qsBidPrep .wl');
    const cards = await page.$$eval('#qsBidPrep .wl', (c) => c.length);
    say(cards === 6, 'desktop: Watch List shows the starter entries to edit (' + cards + ')');
    await shot(page, 'web-desktop-4-watch-list.png');
    await page.click('#qsBidPrep [data-a=add]');
    await page.fill('#qsBidPrep .wl:last-of-type [data-f=name]', 'Concrete');
    await page.fill('#qsBidPrep .wl:last-of-type [data-f=words]', 'concrete');
    await page.click('#qsBidPrep [data-a=save]');
    await read(page);
    const conc = await page.evaluate(() => { const it = [...document.querySelectorAll('#qsBidPrep .grp ~ .item')].find((e) => e.querySelector('.t').firstChild.textContent === 'Concrete');
      return it ? { cls: it.className, rows: it.querySelectorAll('.row').length, cite: (it.querySelector('.cite') || {}).textContent } : null; });
    const kept = await page.evaluate(() => JSON.parse(localStorage.getItem('qs.bidprep.watch') || '{}'));
    say(conc && /found/.test(conc.cls) && !/notfound/.test(conc.cls) && conc.rows >= 1 && (kept.company || []).some((e) => e.name === 'Concrete'),
        'desktop: an added entry is kept in this browser and read on every page, cited ' + JSON.stringify(conc));
    await page.evaluate(() => [...document.querySelectorAll('#qsBidPrep .grp')].pop().scrollIntoView());
    await shot(page, 'web-desktop-5-watch-results.png');
    await page.click('#qsBidPrep .x');
    // open again: the list is kept (no second read)
    if (await page.$('#qsCiteStrip')) await page.click('#qsCiteStrip [data-a=x]');
    await page.$eval('#qsWebBidPrep', (b) => b.click());   // under More on a mouse screen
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
    await page.$eval('#qsWebBidPrep', (b) => b.click());   // under More on a mouse screen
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
    await page.evaluate(() => document.querySelector('#qsBidPrep .item:nth-child(5)').scrollIntoView());
    await shot(page, 'iphone-3-bid-prep-ld.png');
    await page.tap('#qsBidPrep .item:nth-child(5) button.pg');
    await page.waitForTimeout(1200);
    say(await page.evaluate(() => window.PDFViewerApplication.page) === 9, 'iPhone: tapping p. 9 goes to page 9');
    const ph = await page.evaluate(() => ({ n: document.querySelectorAll('.page[data-page-number="9"] .qsCiteHl').length,
      small: [...document.querySelectorAll('#qsCiteStrip button')].filter((b) => b.getBoundingClientRect().height < 40).length,
      fits: (() => { const r = document.getElementById('qsCiteStrip').getBoundingClientRect();
        const bars = [...document.querySelectorAll('body > *')].filter((e) => e.id !== 'qsCiteStrip' && getComputedStyle(e).position === 'fixed' &&
          e.offsetHeight > 30 && e.offsetHeight < 140 && e.getBoundingClientRect().bottom >= window.innerHeight - 2);
        return r.left >= 0 && r.right <= window.innerWidth && bars.every((b) => r.bottom <= b.getBoundingClientRect().top + 1); })() }));
    say(ph.n === 3 && ph.small === 0 && ph.fits, 'iPhone: the sentence is highlighted; Back / Mark It are finger-sized and on screen ' + JSON.stringify(ph));
    await shot(page, 'iphone-4-highlight.png');
    await page.tap('#qsCiteStrip [data-a=back]');
    await read(page);
    await page.tap('#qsBidPrep [data-a=watch]');
    await page.waitForSelector('#qsBidPrep .wl');
    const pw = await page.evaluate(() => { const c = document.querySelector('#qsBidPrep .wl'); return c.getBoundingClientRect().width <= window.innerWidth; });
    say(pw, 'iPhone: the watch list fits the screen');
    await shot(page, 'iphone-5-watch-list.png');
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
    await shot(page, 'ipad-2-bid-prep.png');
    await page.tap('#qsBidPrep .item:nth-child(5) button.pg');
    await page.waitForTimeout(1200);
    say(await page.evaluate(() => document.querySelectorAll('.page[data-page-number="9"] .qsCiteHl').length) === 3, 'iPad: tapping p. 9 opens it with the sentence highlighted');
    await shot(page, 'ipad-3-highlight.png');
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
