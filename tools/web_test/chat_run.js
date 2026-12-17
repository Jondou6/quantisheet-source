// Team Chat on QuantiSheet on the web (Dec 12), tried in a real (headless)
// browser with the real Python engine, as a computer, an iPad, an iPhone
// and an Android phone. The chats are faked by the browser itself
// (page.route): nothing leaves the machine. Chat A is faked as it really
// is - no CORS answer - so the page's no-cors path is the one tried.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/chat_run.js DIR PLAN.pdf [SHOTS]
//
// PLAN.pdf: any made-up two-page drawing (see rfipin_run.js).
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
const PORT = 8786, URL = 'http://127.0.0.1:' + PORT + '/';
// the chat hosts come from web-extnames.js, the one file that names them
const X = (() => { const w = {}; require('vm').runInNewContext(
  fs.readFileSync(path.join(__dirname, '..', '..', 'web_app', 'web-extnames.js'), 'utf8'),
  { window: w }); return w.QSExt; })();
const CHAT_A = 'https://' + X.CHAT_A_HOST + X.CHAT_A_PATH + 'T000/B000/madeupmadeup';
const CHAT_C = 'https://' + X.CHAT_C_HOST + X.CHAT_C_PATH + 'AAAAmadeup/messages?key=k&token=t';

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
  const got = [];
  // the chats: Chat C answers a browser's CORS check; Chat A doesn't
  await ctx.route('https://' + X.CHAT_C_HOST + '/**', async (route) => {
    const q = route.request();
    const h = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'content-type', 'content-type': 'application/json' };
    if (q.method() === 'OPTIONS') return route.fulfill({ status: 200, headers: h, body: '' });
    got.push({ to: 'chat_c', body: JSON.parse(q.postData() || '{}') });
    return route.fulfill({ status: 200, headers: h, body: '{}' });
  });
  // Chat A sends no CORS headers, so a browser refuses the page a JSON
  // post's answer (fetch fails). Playwright answers CORS checks for routed
  // requests itself, so that refusal is played here: the JSON post fails,
  // the plain-text (no-cors) one arrives.
  await ctx.route('https://' + X.CHAT_A_HOST + '/**', async (route) => {
    const q = route.request();
    const ct = (q.headers()['content-type'] || '');
    if (q.method() !== 'POST') return route.fulfill({ status: 200, body: '' });
    if (/application\/json/.test(ct)) return route.abort('failed');
    got.push({ to: 'chat_a', ct, body: JSON.parse(q.postData() || '{}') });
    return route.fulfill({ status: 200, headers: { 'content-type': 'text/html' }, body: 'ok' });
  });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  // the brand strip's logo is the website's own (/img/mark.png), not in
  // the build this test serves
  const brand = []; page.on('requestfailed', () => null);
  page.on('response', (r) => { if (r.status() === 404 && /\/img\/mark\.png$/.test(r.url())) brand.push(r.url()); });
  page.on('console', (m) => {
    if (m.type() !== 'error' || /favicon|CORS|Failed to fetch|net::ERR/.test(m.text())) return;
    if (/status of 404/.test(m.text()) && brand.length) { brand.pop(); return; }
    errs.push('console: ' + m.text());
  });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  return { ctx, page, errs, got };
}

async function addChannel(page, name, url, tap) {
  await page.fill('#qsChatName', name);
  await page.fill('#qsChatUrl', url);
  if (tap) await page.tap('#qsChat [data-a=add]'); else await page.click('#qsChat [data-a=add]');
  await page.waitForFunction((n) => [...document.querySelectorAll('#qsChat .ch b')].some((b) => b.textContent === n), name);
}

async function waitFor(got, n, what) {
  for (let i = 0; i < 600 && got.length < n; i++) await new Promise((r) => setTimeout(r, 200));
  say(got.length >= n, what + ' (' + got.length + ' posts)');
}

const text = (b) => JSON.stringify(b);

(async () => {
  const browser = await chromium.launch();
  {
    const { ctx, page, errs, got } = await open(browser, { viewport: { width: 1366, height: 860 } });
    await page.waitForSelector('#qsWebChat', { state: 'attached', timeout: 20000 });
    say(true, 'desktop: a Team Chat button beside RFI Pin');
    await page.$eval('#qsWebChat', (b) => b.click());   // under More on a mouse screen
    await page.waitForSelector('#qsChat', { state: 'visible' });
    say(await page.isDisabled('#qsChat [data-a=post]'), 'desktop: no channel yet: Post is off, nothing is sent');
    await page.fill('#qsChatUrl', 'https://example.com/hook');
    await page.click('#qsChat [data-a=add]');
    say(/isn't a Chat A/.test(await page.textContent('#qsChat .msg')), 'desktop: an address that is not a chat webhook is refused');
    await addChannel(page, '#job-104-riverbend', CHAT_A);
    await addChannel(page, 'Riverbend (Chat C)', CHAT_C);
    say(await page.evaluate(() => !JSON.stringify(localStorage).includes('quantisheet.com')) &&
        await page.evaluate(() => window.QSTeamChat.channels().length === 2), 'desktop: two channels kept in this browser');
    await page.click('#qsChat [data-test="0"]');
    await waitFor(got, 1, 'desktop: Test reaches Chat A');
    await page.waitForFunction(() => /Sent to|Test sent/.test(document.querySelector('#qsChat .msg').textContent), null, { timeout: 120000 });
    say(/can't confirm/.test(await page.textContent('#qsChat .msg')), 'desktop: Chat A (no CORS) is sent and says the browser can\'t confirm it');
    say(got[0].to === 'chat_a' && /connected to this channel/.test(text(got[0].body)) && /text\/plain/.test(got[0].ct),
        'desktop: the Chat A test card went as plain text (no-cors), JSON inside');
    await page.click('#qsChat [data-test="1"]');
    await waitFor(got, 2, 'desktop: Test reaches Chat C');
    await page.waitForFunction(() => /Test sent/.test(document.querySelector('#qsChat .msg').textContent), null, { timeout: 60000 });
    say(got[1].to === 'chat_c' && got[1].body.cardsV2 && !('ok' in got[1].body), 'desktop: Chat C got a card, nothing else in it');
    // Post an Update about the sheet on screen
    await page.selectOption('#qsChatTo', '1');
    await page.selectOption('#qsChatKind', 'daily');
    await page.fill('#qsChatText', 'Footings on grid C poured. 6 on site. Inspector signed off at 2 PM.');
    await shot(page, 'web-desktop-1-team-chat.png');
    await page.click('#qsChat [data-a=post]');
    await waitFor(got, 3, 'desktop: Post an Update');
    const up = got[2];
    say(up.to === 'chat_c' && /Field report/.test(text(up.body)) && /Footings on grid C poured/.test(text(up.body)) &&
        /Open on Drawing/.test(text(up.body)) && /open\.html#/.test(text(up.body)) && /page=1/.test(text(up.body)),
        'desktop: the field report has the text and Open on Drawing (page 1)');
    await page.click('#qsChat [data-a=close]');
    // a new RFI pin is posted to the channels that take it
    await page.$eval('#qsWebRfi', (b) => b.click());   // under More on a mouse screen
    await page.waitForSelector('#qsRfiBanner', { state: 'visible' });
    const s = await page.evaluate(() => { const r = document.querySelector('.page[data-page-number="1"]').getBoundingClientRect(); return { x: r.left + r.width * 0.3, y: r.top + 200 }; });
    await page.mouse.click(s.x, s.y);
    await page.waitForSelector('#qsRfi #qsRfiT', { state: 'visible', timeout: 10000 });
    await page.fill('#qsRfiT', 'Footing depth at C-4');
    await page.fill('#qsRfiQ', 'Which depth governs at grid C-4?');
    await page.fill('#qsRfiA', 'Architect');
    await page.click('#qsRfi [data-a=add]');
    await waitFor(got, 5, 'desktop: a new RFI pin goes to both channels');
    const rfi = got.slice(3).map((g) => text(g.body));
    say(rfi.every((t) => /New RFI: RFI-001 Footing depth at C-4/.test(t) && /Which depth governs/.test(t) && /Open on Drawing/.test(t)) &&
        !rfi.some((t) => /Answer RFI/.test(t)), 'desktop: the RFI card has its number, question and Open on Drawing ' + rfi[0].slice(0, 160));
    await page.waitForSelector('#qsChatToast', { timeout: 10000 });
    say(/RFI-001 posted to/.test(await page.textContent('#qsChatToast')), 'desktop: it says where it was posted');
    await shot(page, 'web-desktop-2-rfi-posted.png');
    // the saved PDF remembers it was posted (Project Center won't post it again)
    const flag = await page.evaluate(async () => {
      const r = await window.QSPy.call('rfi_list', { path: '/job/job.pdf' }, { '/job/job.pdf': await window.QSJobs.jobBytes(window.PDFViewerApplication).then((x) => x.bytes) });
      return r.items.length;
    });
    say(flag === 1, 'desktop: the RFI is in the job\'s log');
    say(errs.length === 0, 'desktop: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    const { ctx, page, errs, got } = await open(browser, devices['iPad Pro 11']);
    await page.evaluate(() => document.getElementById('secondaryToolbarToggleButton') && document.getElementById('secondaryToolbarToggleButton').click());
    await page.waitForSelector('#qsChatMenu', { state: 'visible', timeout: 10000 });
    await shot(page, 'web-ipad-1-menu.png');
    await page.tap('#qsChatMenu');
    await page.waitForSelector('#qsChat', { state: 'visible' });
    await addChannel(page, 'Riverbend (Chat C)', CHAT_C, true);
    await page.fill('#qsChatText', 'Question for the office: owner wants the lobby tile changed. Hold the order?');
    await page.selectOption('#qsChatKind', 'question');
    await page.tap('#qsChat [data-a=post]');
    await waitFor(got, 1, 'iPad: >> menu > Team Chat > Post');
    say(/Question/.test(text(got[0].body)) && /lobby tile/.test(text(got[0].body)), 'iPad: the question is posted');
    await shot(page, 'web-ipad-2-team-chat.png');
    say(errs.length === 0, 'iPad: no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  for (const [name, dev] of [['iPhone', 'iPhone 13'], ['Android', 'Pixel 7']]) {
    const { ctx, page, errs, got } = await open(browser, devices[dev]);
    await page.tap('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebChat', { state: 'visible', timeout: 10000 });
    if (name === 'iPhone') await shot(page, 'web-iphone-1-more-tools.png');
    await page.tap('#qsToolSheet #qsWebChat');
    await page.waitForSelector('#qsChat', { state: 'visible' });
    const fits = await page.evaluate(() => { const b = document.querySelector('#qsChat .box').getBoundingClientRect(); return b.width <= innerWidth + 1; });
    say(fits, name + ': the window fits the screen');
    await addChannel(page, '#job-104-riverbend', CHAT_A, true);
    await page.selectOption('#qsChatKind', 'issue');
    await page.fill('#qsChatText', 'Water in the elevator pit after last night\'s rain.');
    if (name === 'iPhone') await shot(page, 'web-iphone-2-team-chat.png');
    await page.tap('#qsChat [data-a=post]');
    await waitFor(got, 1, name + ': More tools > Team Chat > Post');
    say(/Problem on site/.test(text(got[0].body)) && /elevator pit/.test(text(got[0].body)), name + ': the problem is posted to Chat A');
    await page.waitForFunction(() => /Posted to/.test(document.querySelector('#qsChat .msg').textContent), null, { timeout: 60000 });
    if (name === 'iPhone') await shot(page, 'web-iphone-3-posted.png');
    say(errs.length === 0, name + ': no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  {
    // the page the chat buttons open
    const ctx = await browser.newContext({ viewport: { width: 900, height: 700 } });
    const page = await ctx.newPage();
    const asked = [];
    page.on('request', (q) => { if (!q.url().startsWith(URL)) asked.push(q.url()); });
    await page.goto(URL + 'open.html#job=Riverbend%20Library&tool=rfi&id=ab12&no=RFI-004&do=answer');
    await page.waitForTimeout(600);
    const href = await page.getAttribute('#qsApp', 'href');
    say(href === 'quantisheet://item?job=Riverbend+Library&tool=rfi&id=ab12&no=RFI-004&do=answer' ||
        href === 'quantisheet://item?job=Riverbend%20Library&tool=rfi&id=ab12&no=RFI-004&do=answer', 'open.html: Open in QuantiSheet ' + href);
    say(/Answer RFI RFI-004/.test(await page.textContent('#qsTitle')), 'open.html: says what it opens');
    say(asked.filter((u) => !u.startsWith('quantisheet:')).length === 0, 'open.html: asks nothing of any server ' + asked.join(','));
    await shot(page, 'web-open-page.png');
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
