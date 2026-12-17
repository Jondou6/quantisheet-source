// Bid Board on QuantiSheet on the web (Dec 11, the bid-hit ratio work),
// tried in a real (headless) browser with the real Python engine, at a
// computer's size, an iPhone's and an iPad's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/bidboard_run.js DIR PLAN.pdf PHOTO.png [SHOTS]
//
// PLAN.pdf: any one-page PDF; PHOTO.png: any picture. The proposal made
// at the end is written to SHOTS/proposal.pdf (or beside PLAN.pdf) for
// the caller to read. SHOTS: a folder for screenshots.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PLAN = path.resolve(process.argv[3] || 'plan.pdf');
const PHOTO = path.resolve(process.argv[4] || 'photo.png');
const SHOTS = process.argv[5] ? path.resolve(process.argv[5]) : null;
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

async function shot(page, name) {
  if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); }
}

async function start(browser, opts) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  return { ctx, page, errs };
}

const idle = (page) => page.waitForFunction(() => {
  const m = document.querySelector('#qsBidBoard .msg');
  return m && !/Loading|Keeping/.test(m.textContent);
}, null, { timeout: 240000 });

async function addBid(page, f, meeting) {
  await page.click('#qsBidBoard [data-x=add]');
  for (const [k, v] of Object.entries(f)) {
    const sel = '#qsBidBoard form [name=' + k + ']';
    if ((await page.$eval(sel, (e) => e.tagName)) === 'SELECT') await page.selectOption(sel, v);
    else await page.fill(sel, v);
  }
  for (const [k, v] of Object.entries(meeting || {})) await page.fill('#qsBidBoard form [name=m_' + k + ']', v);
  await page.click('#qsBidBoard [data-x=save]');
  await page.waitForFunction(() => /Saved/.test(document.querySelector('#qsBidBoard .msg').textContent), null, { timeout: 60000 });
}

(async () => {
  const browser = await chromium.launch();
  // ---- a computer: from the first screen, no PDF open -------------------
  {
    const { ctx, page, errs } = await start(browser, { viewport: { width: 1366, height: 860 } });
    await page.waitForSelector('#qsWebBidBoardBig', { timeout: 20000 });
    say(await page.$eval('#qsWebBidBoardBig', (b) => b.parentNode.id === 'qsWelcomeTools'), 'first screen has Bid Board beside Calculators');
    await page.click('#qsWebBidBoardBig');
    await idle(page);
    say(/Nothing on the board yet/.test(await page.textContent('#qsBidBoard .body')), 'an empty board says what to do');
    await addBid(page, { project: 'Test School A', gc: 'Test GC One', trade: 'Drywall', sector: 'Public', location: 'Aiken, SC',
      due: '12/4/2026', amount: '$100,000', status: 'Won' });
    await addBid(page, { project: 'Test School B', gc: 'Test GC One', trade: 'Drywall', sector: 'Public', location: 'Columbia, SC',
      due: '2026-11-20', amount: '200000', status: 'Lost', lost_reason: 'Price', lost_note: '4% over the low bid' });
    await addBid(page, { project: 'Test Clinic', gc: 'Test GC Two', trade: 'Paint', sector: 'Private', location: 'Augusta, GA',
      due: '2026-11-03', amount: '50000', status: 'Lost', lost_reason: 'Schedule' });
    await addBid(page, { project: 'Test Office', gc: 'Test GC Two', trade: 'Paint', sector: 'Private', location: 'Augusta, GA',
      due: '2026-12-20', amount: '75000', status: 'Submitted' },
    { with: 'Test Person, owner\'s rep', important: 'Open before the school year', criteria: 'Price, then schedule',
      bid_list: 'Three others', stand_out: 'A named superintendent' });
    await page.selectOption('#qsBidBoard [data-x=show]', 'all');
    await idle(page);
    const cards = await page.$$eval('#qsBidBoard .card', (cs) => cs.map((c) => c.textContent));
    say(cards.length === 4, '4 bids on the board (' + cards.length + ')');
    say(cards.some((t) => /Lost \(price\)/.test(t)), 'a lost bid shows why');
    say(cards.some((t) => /Test Office.*Met client/.test(t)), 'the bid with meeting notes says Met client');
    await shot(page, 'desktop-1-bids.png');
    // the meeting notes come back when the bid is opened
    await page.click('#qsBidBoard .card:has-text("Test Office")');
    say(await page.inputValue('#qsBidBoard form [name=m_important]') === 'Open before the school year', 'meeting notes kept with the bid');
    say(await page.$eval('#qsBidBoard form [name=lost_reason]', (e) => e.disabled), 'why-lost is off until the bid is Lost');
    await shot(page, 'desktop-2-bid-and-meeting.png');
    await page.click('#qsBidBoard [data-x=back]');
    await idle(page);
    // hit rate
    await page.click('#qsBidBoard [data-t=hit]');
    await idle(page);
    await page.selectOption('#qsBidBoard [data-x=by]', 'sector');
    await idle(page);
    await page.waitForTimeout(300);
    const rows = await page.$$eval('#qsBidBoard table:first-of-type tbody tr', (rs) => rs.map((r) => [...r.cells].map((c) => c.textContent)));
    const pub = rows.find((r) => r[0] === 'Public') || [];
    const all = rows.find((r) => r[0] === 'All bids') || [];
    say(pub[1] === '1' && pub[2] === '1' && pub[3] === '50%', 'public: 1 won, 1 lost, 50% (' + pub.join('|') + ')');
    say(all[3] === '33.3%' && all[4] === '1', 'all bids: 33.3%, 1 waiting (' + all.join('|') + ')');
    const body = await page.textContent('#qsBidBoard .body');
    say(/Why we lost/.test(body) && /Price/.test(body) && /Schedule/.test(body), 'why we lost totals the reasons');
    await shot(page, 'desktop-3-hit-rate.png');
    // why us, with a photo
    await page.click('#qsBidBoard [data-t=why]');
    await idle(page);
    await page.fill('#qsBidBoard [data-k=intro]', 'Test Builders has built schools since 1998.');
    await page.fill('#qsBidBoard [data-k=certifications]', 'Test license CG-000\nTest safety program');
    await page.fill('#qsBidBoard [data-k=awards]', 'Test award 2025');
    await page.fill('#qsBidBoard [data-k=quotes]', 'They finished two weeks early. | Test Person, Test Owner');
    await page.click('#qsBidBoard [data-x=addp]');
    await page.fill('#qsBidBoard .proj [data-p=name]', 'Test Elementary addition');
    await page.fill('#qsBidBoard .proj [data-p=description]', 'A 12-classroom wing, on time.');
    const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsBidBoard .proj [data-x=photo]')]);
    await chooser.setFiles(PHOTO);
    await page.waitForFunction(() => /Photo kept/.test(document.querySelector('#qsBidBoard .msg').textContent), null, { timeout: 60000 });
    say(await page.inputValue('#qsBidBoard .proj [data-p=name]') === 'Test Elementary addition', 'typing kept when the photo came in');
    await page.click('#qsBidBoard [data-x=save]');
    await page.waitForFunction(() => /Saved/.test(document.querySelector('#qsBidBoard .msg').textContent), null, { timeout: 60000 });
    say(/photo kept/.test(await page.textContent('#qsBidBoard .proj')), 'the project keeps its photo');
    await shot(page, 'desktop-4-why-us.png');
    // the board is still there after a reload (kept in this browser)
    await page.waitForTimeout(1500);
    await page.reload();
    await page.waitForSelector('#qsWebBidBoardBig', { timeout: 20000 });
    await page.click('#qsWebBidBoardBig');
    await idle(page);
    await page.selectOption('#qsBidBoard [data-x=show]', 'all');
    await idle(page);
    say((await page.$$('#qsBidBoard .card')).length === 4, 'the board is kept in this browser after a reload');
    // the proposal carries Why Us (the desktop's own code)
    await page.click('#qsBidBoard [data-x=close]');
    const plan = [...fs.readFileSync(PLAN)];
    const out = await page.evaluate(async (bytes) => {
      await window.QSPy.call('proposal_set', { path: '/job/p.pdf', out: '/job/p2.pdf', fields: { why_us: 'You asked for a named superintendent.' } },
        { '/job/p.pdf': new Uint8Array(bytes) });
      await window.QSPy.call('proposal_pdf', { path: '/job/p2.pdf', out: '/job/prop.pdf' });
      return Array.from(await window.QSPy.readFile('/job/prop.pdf'));
    }, plan);
    const dest = SHOTS ? path.join(SHOTS, 'proposal.pdf') : PLAN.replace(/\.pdf$/i, '') + '-proposal.pdf';
    fs.writeFileSync(dest, Buffer.from(out));
    say(out.length > 1000, 'a proposal was made on the web (' + dest + ')');
    say(!errs.length, 'no page errors on a computer' + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  // ---- an iPhone: More tools > Bid Board, with a plan open -----------------
  for (const [name, dev] of [['iphone', devices['iPhone 13']], ['ipad', devices['iPad Pro 11']]]) {
    const { ctx, page, errs } = await start(browser, dev);
    await page.setInputFiles('#fileInput', PLAN);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount >= 1 &&
      document.querySelector('.page canvas'), null, { timeout: 30000 });
    await page.waitForTimeout(2500);
    if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
      const done = await page.$('#qsEditDone'); if (done && await done.isVisible()) { await done.click(); await page.waitForTimeout(400); }
    }
    if (name === 'iphone') {
      await page.waitForSelector('#qsToolSheet #qsWebBidBoard', { state: 'attached', timeout: 20000 });
      say(true, 'iPhone: Bid Board is in More tools');
      await page.click('#qsMoreTools');
      await page.waitForTimeout(400);
      await shot(page, 'iphone-1-more-tools.png');
      await page.click('#qsToolSheet #qsWebBidBoard');
    } else {
      await page.waitForSelector('#qsBidBoardMenu', { state: 'attached', timeout: 20000 });
      say(true, 'iPad: Bid Board is in the >> menu');
      await page.click('#secondaryToolbarToggle');
      await page.waitForTimeout(400);
      await shot(page, 'ipad-1-menu.png');
      await page.click('#qsBidBoardMenu');
    }
    await idle(page);
    await addBid(page, { project: 'Test Field Bid', gc: 'Test GC Three', sector: 'Private', status: 'Lost', lost_reason: 'Relationship' });
    const fits = await page.$eval('#qsBidBoard .box', (b) => b.getBoundingClientRect().width <= window.innerWidth + 1);
    say(fits, name + ': the window fits the screen');
    const tall = await page.$$eval('#qsBidBoard button', (bs) => bs.filter((b) => b.offsetParent).every((b) => b.getBoundingClientRect().height >= 43.5));
    say(tall, name + ': every button is finger-sized');
    await page.selectOption('#qsBidBoard [data-x=show]', 'all');
    await idle(page);
    await shot(page, name + '-2-bids.png');
    await page.click('#qsBidBoard [data-t=hit]');
    await idle(page);
    say(/Relationship/.test(await page.textContent('#qsBidBoard .body')), name + ': why we lost on the hit rate');
    await shot(page, name + '-3-hit-rate.png');
    await page.click('#qsBidBoard [data-t=why]');
    await idle(page);
    await shot(page, name + '-4-why-us.png');
    say(!errs.length, 'no page errors on ' + name + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
