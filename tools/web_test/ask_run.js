// Ask the Project on QuantiSheet on the web (web-ask.js, Dec 11), tried in
// a real (headless) browser with the real Python engine, at a computer's
// size, an iPhone's and an iPad's:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/ask_made_up.py BOOKS
//     node tools/web_test/ask_run.js DIR BOOKS [SHOTS]
//
// BOOKS holds the two made-up books of tests/test_ask_direct.py: a Bid
// Prep packet whose bid form leaves the contract time blank, and the
// fuller book that states it. SHOTS: a folder for screenshots.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const BOOKS = path.resolve(process.argv[3] || 'books');
const SHOTS = process.argv[4] ? path.resolve(process.argv[4]) : null;
const PACKET = path.join(BOOKS, 'Made-Up Library Specifications VOLUME 1 - Bid Prep.pdf');
const FULL = path.join(BOOKS, 'Made-Up Library Specifications VOLUME 1.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8791, URL = 'http://127.0.0.1:' + PORT + '/';

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); } }

async function open(browser, opts, book, n) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (d) => d.accept());
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', book);
  await page.waitForFunction((k) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === k &&
    document.querySelector('.page canvas'), n, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  return { ctx, page, errs };
}

// ask, and wait for the new turn of the conversation: its answer card
// (or the not-found card), its sources and what it says was searched
async function ask(page, q, tap) {
  const n = await page.evaluate(() => document.querySelectorAll('#qsAsk .turn').length);
  await page.fill('#qsAsk input', q);
  if (tap) await page.tap('#qsAsk .go'); else await page.click('#qsAsk .go');
  await page.waitForFunction((k) => document.querySelectorAll('#qsAsk .turn').length > k, n, { timeout: 240000 });
  return last(page);
}
function last(page) {
  return page.evaluate(() => {
    const all = document.querySelectorAll('#qsAsk .turn'), t = all[all.length - 1], c = t.querySelector('.card');
    return { turns: all.length, asked: (t.querySelector('.ask') || {}).textContent || '', cls: c.className,
      lab: c.querySelector('.lab') ? c.querySelector('.lab').childNodes[0].textContent : '', badge: (c.querySelector('.lab .badge') || {}).textContent || '',
      head: (c.querySelector('.head') || {}).textContent || '',
      text: c.innerText, v: [...c.querySelectorAll('mark.v')].map((m) => m.textContent), pages: [...c.querySelectorAll('button.pg')].map((b) => b.textContent),
      scope: [...t.querySelectorAll(':scope > .scope')].map((s) => s.textContent).join(' '),
      src: (t.querySelector('details.src summary') || {}).textContent || '', open: !!(t.querySelector('details.src') || {}).open,
      hits: [...t.querySelectorAll('.hit')].map((h) => h.textContent) };
  });
}

(async () => {
  const browser = await chromium.launch();
  {
    // the packet: the bid form leaves the days for the bidder
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1366, height: 860 } }, PACKET, 6);
    await page.waitForSelector('#qsWebAsk', { state: 'attached', timeout: 20000 });
    const bar = await page.evaluate(() => { const a = document.getElementById('qsWebAsk').getBoundingClientRect(), p = document.getElementById('qsWebBidPrep').getBoundingClientRect();
      return { after: a.left >= p.right - 1, sameRow: Math.abs(a.top - p.top) < 2, inView: a.right <= innerWidth }; });
    say(bar.after && bar.sameRow && bar.inView, 'desktop: Ask the Project sits beside Bid Prep in the top row ' + JSON.stringify(bar));
    await page.$eval('#qsWebAsk', (b) => b.click());   // under More on a mouse screen
    await page.waitForSelector('#qsAsk input', { timeout: 10000 });
    say(await page.evaluate(() => document.activeElement === document.querySelector('#qsAsk input')), 'desktop: the question box is ready to type in');
    await shot(page, 'web-desktop-0-start.png');
    for (const q of ['days to completion', 'contract duration', 'how long do we have to build it', 'substantial completion']) {
      const a = await ask(page, q);
      say(/blank/.test(a.cls) && a.lab === 'Contract time' && a.badge === 'You fill in' && /^You fill in the calendar days on the bid form/.test(a.head) &&
        /Bidder to insert/.test(a.v.join('|')) && a.pages[0] === 'Page 3 ›' && a.asked === q,
        'desktop: "' + q + '" -> ' + a.lab + ' [' + a.badge + ']: ' + a.head + ' (' + a.pages.join(',') + ')');
      if (q === 'days to completion') {
        say(/Searched Made-Up Library Specifications VOLUME 1 - Bid Prep\.pdf \(6 pages\)/.test(a.scope) && /Bid Prep packet/.test(a.scope) && /nothing was uploaded/.test(a.scope),
          'desktop: it says which file and how many pages, and that a packet is not the whole book');
        say(!a.open && (a.hits.length === 0 || /^Show sources \(\d+\)$/.test(a.src)), 'desktop: the passages stay behind "Show sources" (' + a.hits.length + ')');
        await shot(page, 'web-desktop-1-blank.png');
      }
    }
    const ld = await ask(page, 'liquidated damages');
    say(/check/.test(ld.cls) && ld.badge === 'Needs your check' && /no amount per day is stated/.test(ld.head) && ld.v.length === 0, 'desktop: no amount in the packet is said, not guessed: ' + ld.head);
    const rt = await ask(page, 'retainage');
    say(/missing/.test(rt.cls) && rt.badge === 'Not in this book' && /Usually in the Agreement/.test(rt.head) && !/Not in this book[\s\S]*Not in this book/.test(rt.text), 'desktop: not in the packet says so, and where to look: ' + rt.text.replace(/\s+/g, ' ').slice(0, 120));
    const none = await ask(page, 'zzzz qqqq');
    say(/Not found in this PDF\./.test(none.text) && none.hits.length === 0, 'desktop: nothing found is said plainly, with no weak passages');
    say(none.turns === 7, 'desktop: the questions stay above as a conversation (' + none.turns + ' turns)');
    await shot(page, 'web-desktop-1b-conversation.png');
    await ask(page, 'days to completion');
    await page.click('#qsAsk .card button.pg');
    await page.waitForTimeout(800);
    say(await page.evaluate(() => window.PDFViewerApplication.page) === 3 && !(await page.$('#qsAsk')), 'desktop: the page button goes to page 3');
    await page.$eval('#qsWebAsk', (b) => b.click());   // under More on a mouse screen
    say(await page.evaluate(() => document.querySelectorAll('#qsAsk .turn').length === 8 && !!document.querySelector('#qsAsk .turn:last-child .card.blank')),
      'desktop: opened again, the conversation is still there');
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    // the fuller book states it
    const { ctx, page, errs } = await open(browser, { viewport: { width: 1366, height: 860 } }, FULL, 7);
    await page.waitForSelector('#qsWebAsk', { state: 'attached', timeout: 20000 });
    await page.$eval('#qsWebAsk', (b) => b.click());   // under More on a mouse screen
    const a = await ask(page, 'contract duration');
    say(/value/.test(a.cls) && a.badge === 'Answered' && /^365 consecutive calendar days to Substantial Completion, final completion 30 calendar days after that/.test(a.head) &&
      a.pages[0] === 'Page 6 ›' && /365/.test(a.v.join('|')),
      'desktop: the stated time wins over the blank: ' + a.head);
    say(!/Bid Prep packet/.test(a.scope) && /\(7 pages\)/.test(a.scope), 'desktop: no packet warning on the full book');
    await shot(page, 'web-desktop-2-value.png');
    const want = { 'liquidated damages': '$500 per day', 'how much is the bid bond': '5% of the base bid amount', 'retainage': '10%',
      'when are bids due': '2:00 PM, January 14, 2027', 'roofing warranty': '20 years' };
    for (const q of Object.keys(want)) {
      const r = await ask(page, q);
      say(r.head.indexOf(want[q]) === 0, 'desktop: "' + q + '" -> ' + r.lab + ': ' + r.head);
    }
    // a question to try, one tap
    await page.click('#qsAsk .try button:nth-child(2)');
    await page.waitForFunction(() => /Liquidated damages/i.test((document.querySelector('#qsAsk .turn:last-child .card .lab') || {}).textContent || '') &&
      document.querySelectorAll('#qsAsk .turn').length === 7, null, { timeout: 60000 });
    say(true, 'desktop: a suggested question is asked when clicked');
    const c = await ask(page, 'who does the electrical work');
    say(c.lab === 'Closest match' && /Electrical Work/.test(c.text), 'desktop: an unknown question gets the closest sentence, called that');
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPhone 13'], PACKET, 6);
    await page.tap('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebAsk', { state: 'visible', timeout: 10000 });
    const row = await page.evaluate(() => { const b = document.getElementById('qsWebAsk'), r = b.getBoundingClientRect(); return { t: b.textContent.trim(), h: r.height, icon: !!b.querySelector('svg') }; });
    say(row.t === 'Ask the Project' && row.h >= 44 && row.icon, 'iPhone: More tools has Ask the Project, finger-sized, with its icon');
    await shot(page, 'web-iphone-1-more-tools.png');
    await page.tap('#qsWebAsk');
    await page.waitForSelector('#qsAsk input', { timeout: 10000 });
    const a = await ask(page, 'days to completion', true);
    say(/blank/.test(a.cls) && a.badge === 'You fill in' && /^You fill in the calendar days/.test(a.head), 'iPhone: "days to completion" -> ' + a.head);
    const fit = await page.evaluate(() => { const b = document.querySelector('#qsAsk .box').getBoundingClientRect(), c = document.querySelector('#qsAsk .card').getBoundingClientRect();
      return { w: b.width, wide: document.querySelector('#qsAsk .body').scrollWidth <= document.querySelector('#qsAsk .body').clientWidth + 1, card: c.right <= innerWidth,
        small: [...document.querySelectorAll('#qsAsk .x, #qsAsk .go, #qsAsk button.pg, #qsAsk .try button')].filter((x) => x.getBoundingClientRect().height < 44).length,
        font: parseFloat(getComputedStyle(document.querySelector('#qsAsk input')).fontSize) }; });
    say(fit.w >= 380 && fit.wide && fit.card, 'iPhone: it fills the screen and nothing runs off the side ' + JSON.stringify(fit));
    say(fit.small === 0 && fit.font >= 16, 'iPhone: buttons are finger-sized and the question box does not zoom the page');
    await shot(page, 'web-iphone-2-blank.png');
    await page.tap('#qsAsk .card button.pg');
    await page.waitForTimeout(800);
    say(await page.evaluate(() => window.PDFViewerApplication.page) === 3, 'iPhone: tapping Page 3 goes there');
    say(errs.length === 0, 'iPhone: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs } = await open(browser, devices['iPad (gen 7)'], FULL, 7);
    const w = await page.evaluate(() => { const b = document.getElementById('qsWebAsk'); return b ? b.getBoundingClientRect().width : 0; });
    say(w === 0, 'iPad: the top row is left as it was (no extra button)');
    await page.tap('#secondaryToolbarToggle');
    await page.waitForSelector('#qsAskMenu', { state: 'visible', timeout: 10000 });
    say(await page.evaluate(() => !!document.querySelector('#qsAskMenu svg.qsMenuIcon')), 'iPad: its row in the >> menu has an icon');
    await shot(page, 'web-ipad-1-menu.png');
    await page.tap('#qsAskMenu');
    await page.waitForSelector('#qsAsk input', { timeout: 10000 });
    const a = await ask(page, 'how long do we have to build it', true);
    say(/^365 consecutive calendar days to Substantial Completion/.test(a.head) && a.badge === 'Answered', 'iPad: "how long do we have to build it" -> ' + a.head);
    await shot(page, 'web-ipad-2-value.png');
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
