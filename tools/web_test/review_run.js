// Review with others on QuantiSheet on the web (web-review.js), tried in a
// real (headless) browser on a desktop, an iPad and an iPhone: the web
// version starts a review, a guest joins from the link in a second
// browser with the desktop's own guest page (app/collab/web/index.html),
// marks up, and the host adds the markups to the PDF.
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/review_run.js DIR [SHOTS_DIR]
//
// The review server is played by the hostable relay (server/
// relay_server.py) on this computer - it speaks the same messages as the
// Cloudflare one (cloudflare/review-relay-worker.js); set REVIEW_URL to
// try another (e.g. `wrangler dev`). Needs python3 with PyMuPDF and
// websockets. pdf.js for the guest page normally comes from a CDN; here a
// stand-in answers, so the test needs no internet.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { spawn, spawnSync } = require('child_process');
const ROOT = path.resolve(__dirname, '..', '..');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-review-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8783, URL0 = 'http://127.0.0.1:' + PORT + '/';
const RPORT = 8784;
const REVIEW = process.env.REVIEW_URL || 'http://127.0.0.1:' + RPORT;

function py(code, args) {
  const r = spawnSync('python3', ['-I', '-c', code, ...(args || [])], { encoding: 'utf8' });
  if (r.status) throw new Error(r.stderr);
  return r.stdout.trim();
}
const SET = WORK + '/Made-up Set.pdf';
py(`
import fitz, sys
d = fitz.open()
for k in range(2):
    d.new_page().insert_text((72, 72), f"MADE-UP SHEET A-{k + 1}", fontsize=20)
d.save(sys.argv[1])
`, [SET]);
function annots(file) {
  return JSON.parse(py(`
import fitz, json, sys
d = fitz.open(sys.argv[1])
out = []
for i, p in enumerate(d):
    for a in p.annots():
        typ, nm = d.xref_get_key(a.xref, "NM")
        out.append({"page": i, "type": a.type[1], "by": a.info.get("title", ""), "text": a.info.get("content", ""),
                    "rect": [round(v) for v in a.rect], "nm": nm, "has_ap": d.xref_get_key(a.xref, "AP")[0] != "null"})
print(json.dumps(out))
`, [file]));
}

// a stand-in for pdf.js in the guest page: one 612 x 792 page per PDF
const STUB = `window.pdfjsLib = { GlobalWorkerOptions: {}, getDocument(src) {
  window.__pdfBytes = src.data.length; window.__pdfCount = (window.__pdfCount || 0) + 1;
  const vp = (scale) => ({ width: 612 * scale, height: 792 * scale, scale,
    convertToViewportPoint: (x, y) => [x * scale, (792 - y) * scale],
    convertToPdfPoint: (x, y) => [x / scale, 792 - y / scale] });
  const page = { view: [0, 0, 612, 792], getViewport: ({ scale }) => vp(scale),
    render: () => ({ promise: Promise.resolve(), cancel() {} }) };
  return { promise: Promise.resolve({ numPages: 2, getPage: async () => page, destroy() {} }) }; } };`;

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

let relay = null;
async function startRelay() {
  if (process.env.REVIEW_URL) return;
  relay = spawn('python3', [path.join(ROOT, 'server', 'relay_server.py')], {
    env: Object.assign({}, process.env, { HOST: '127.0.0.1', PORT: String(RPORT), RELAY_TOKEN: '',
      WEB_DIR: path.join(ROOT, 'app', 'collab', 'web'), DATA_DIR: path.join(WORK, 'data') }),
    stdio: 'ignore' });
  for (let i = 0; i < 50; i++) {
    try { if ((await (await fetch(REVIEW + '/healthz')).text()).trim() === 'ok') return; } catch (e) { /* not up yet */ }
    await new Promise((res) => setTimeout(res, 200));
  }
  throw new Error('the relay did not start');
}

async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, name) });
}

async function host(browser, opts, phone) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  await ctx.addInitScript((u) => { try { localStorage.setItem('quantisheet.review', u); } catch (e) { /* none */ } }, REVIEW);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto(URL0);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', SET);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await page.click('#qsWebEdit');
  await page.waitForSelector('#qsEditReview', { state: 'attached', timeout: 10000 });
  return { ctx, page, errs, phone };
}

async function one(browser, label, opts, phone) {
  const h = await host(browser, opts, phone);
  const page = h.page;
  // where it is reached
  if (phone) {
    say(!(await page.isVisible('#qsEditReview')), label + ': the phone\'s bottom bar is left as it was');
    await page.click('#qsMoreBtn');
    await page.waitForSelector('#qsMore [data-qs-review]', { timeout: 5000 });
    await shot(page, label + '-0-more-tools.png');
    await page.click('#qsMore [data-qs-review]');
  } else {
    const b = await page.locator('#qsEditReview').boundingBox();
    const p = await page.locator('#qsEditProtect').boundingBox();
    say(!!b && !!p && (label === 'ipad' ? b.height >= 44 : Math.abs(b.height - p.height) <= 1),
      label + ': Review is on the edit bar, sized like the buttons beside it (' + (b && Math.round(b.height)) + ' px)');
    await page.click('#qsEditReview');
  }
  await page.waitForSelector('#qsReview [data-a=start]');
  const before = await page.textContent('#qsReview .body');
  say(/sends this PDF through QuantiSheet's review server/.test(before) && /Nothing is sent until/.test(before),
    label + ': says the PDF is sent, and only after Start');
  await shot(page, label + '-1-start.png');
  await page.fill('#qsReview [data-f=name]', 'Jon Made-Up');
  await page.fill('#qsReview [data-f=company]', 'Made-Up Builders');
  await page.click('#qsReview [data-a=start]');
  await page.waitForSelector('#qsReview [data-f=mylink]', { timeout: 15000 });
  const link = await page.inputValue('#qsReview [data-f=mylink]');
  say(/^https?:\/\/[^#]+\/#r=s-[0-9a-f]{16}&k=[\w-]{24}$/.test(link), label + ': a link with a new room and key (' + link.replace(/k=.*/, 'k=…') + ')');
  await page.waitForFunction(() => window.QSReview.state().connected, null, { timeout: 10000 });

  // a guest, in another browser, with only the link
  // (no service worker: its own requests would go past the pdf.js stand-in)
  const gctx = await browser.newContext({ viewport: { width: 900, height: 700 }, serviceWorkers: 'block' });
  const guest = await gctx.newPage();
  await guest.route(/cdnjs\.cloudflare\.com.*pdf\.min\.js/, (r) => r.fulfill({ contentType: 'text/javascript', body: STUB }));
  guest.on('dialog', (d) => d.accept('Move this drain 2 ft east'));
  const glink = process.env.REVIEW_URL && /^https:/.test(REVIEW) ? link : link + '&w=' + new URL(REVIEW).port;
  await guest.goto(glink);
  await guest.waitForSelector('#who', { state: 'visible' });
  await guest.fill('#myName', 'Dana Reyes');
  await guest.fill('#myCompany', 'Acme Plumbing');
  await guest.click('#whoGo');
  await guest.waitForFunction(() => window.__pdfBytes > 0, null, { timeout: 20000 });
  const sent = await page.evaluate(async () => (await window.QSEdit.bake()).bytes.length);
  say((await guest.evaluate(() => window.__pdfBytes)) === sent, label + ': the guest got the PDF, byte for byte in size (' + sent + ')');
  await guest.waitForFunction(() => /Jon Made-Up \(Made-Up Builders\)/.test(document.getElementById('statusText').textContent), null, { timeout: 10000 });
  say(true, label + ': the guest sees who is sharing');
  await page.waitForFunction(() => /Dana Reyes \(Acme Plumbing\)/.test(document.querySelector('#qsReview [data-l=people]').textContent), null, { timeout: 10000 });
  say(true, label + ': the host sees the guest by name and company');
  say(!/[#?].*k=/.test(guest.url()), label + ': the key is out of the guest\'s address bar');

  // the guest marks up: a box and a note
  const o = await guest.locator('#overlay').boundingBox();
  const scale = o.width / 612;
  await guest.click('[data-tool="add_rect"]');
  await guest.mouse.move(o.x + 100 * scale, o.y + 150 * scale); await guest.mouse.down();
  await guest.mouse.move(o.x + 300 * scale, o.y + 250 * scale); await guest.mouse.up();
  await guest.click('[data-tool="add_note"]');
  await guest.mouse.move(o.x + 400 * scale, o.y + 400 * scale); await guest.mouse.down(); await guest.mouse.up();
  await page.waitForFunction(() => window.QSReview.state().ops === 2, null, { timeout: 10000 });
  const list = await page.textContent('#qsReview [data-l=marks]');
  say(/2 markups so far, 2 not in your PDF yet/.test(list) && /Note on page 1 by Dana Reyes \(Acme Plumbing\): “Move this drain 2 ft east”/.test(list),
    label + ': the host\'s list names each markup, its page and who made it');
  await shot(page, label + '-2-sharing.png');

  // into the host's PDF
  await page.click('#qsReview [data-a=add]');
  await page.waitForFunction(() => /now in this PDF/.test(document.querySelector('#qsReview .msg').textContent), null, { timeout: 30000 });
  await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 2 && !window.QSEdit.reloading, null, { timeout: 30000 });
  await page.waitForTimeout(500);
  const out = path.join(WORK, label + '-out.pdf');
  fs.writeFileSync(out, Buffer.from(await page.evaluate(async () => Array.from(await window.PDFViewerApplication.pdfDocument.getData()))));
  const got = annots(out);
  const sq = got.find((a) => a.type === 'Square'), note = got.find((a) => a.type === 'Text');
  say(got.length === 2 && !!sq && !!note, label + ': the saved PDF has both as real annotations, read back by PyMuPDF');
  say(!!sq && sq.by === 'Dana Reyes (Acme Plumbing)' && sq.page === 0 && sq.has_ap &&
    Math.abs(sq.rect[0] - 98) <= 3 && Math.abs(sq.rect[1] - 148) <= 3 && Math.abs(sq.rect[2] - 302) <= 3 && Math.abs(sq.rect[3] - 252) <= 3,
    label + ': the box is where the guest drew it, with the guest\'s name (' + JSON.stringify(sq && sq.rect) + ')');
  say(!!note && note.text === 'Move this drain 2 ft east' && Math.abs(note.rect[0] - 400) <= 3 && Math.abs(note.rect[1] - 400) <= 3,
    label + ': the note has its words and its place');
  say(got.every((a) => /^quantisheet-op:[0-9a-f]{32}$/.test(String(a.nm).replace(/[()]/g, ''))), label + ': tagged as the desktop tags them');
  await shot(page, label + '-3-added.png');
  // adding again never doubles a markup
  await page.evaluate(() => { document.querySelector('#qsReview [data-a=add]').disabled = false; });
  await page.click('#qsReview [data-a=add]');
  await page.waitForFunction(() => /Nothing new to add/.test(document.querySelector('#qsReview .msg').textContent), null, { timeout: 30000 });
  fs.writeFileSync(out, Buffer.from(await page.evaluate(async () => Array.from(await window.PDFViewerApplication.pdfDocument.getData()))));
  say(annots(out).length === 2, label + ': adding again adds nothing twice');

  // "Send my latest copy" reaches the guest, who then doesn't draw the two twice
  const n0 = await guest.evaluate(() => window.__pdfCount);
  await page.click('#qsReview [data-a=resend]');
  await guest.waitForFunction((n) => window.__pdfCount > n, n0, { timeout: 15000 });
  say(true, label + ': Send my latest copy reaches the guest');

  // closing the window keeps the review running; the chip brings it back
  await page.click('#qsReview [data-a=close]');
  await page.waitForSelector('#qsReviewChip');
  say(/Review: 1 here/.test(await page.textContent('#qsReviewChip')), label + ': the review keeps running behind a small button');
  await shot(page, label + '-4-chip.png');
  await page.click('#qsReviewChip');
  await page.click('#qsReview [data-a=stop]');
  await guest.waitForFunction(() => /ended this review/.test(document.getElementById('joinErr').textContent), null, { timeout: 10000 });
  say(true, label + ': Stop sharing tells the guest the review has ended');
  // the old link is dead: nobody is left, so the room is gone, and a guest
  // can't open one (the stand-in relay lets anyone on this computer open
  // a room, so this is checked against the real one only)
  if (process.env.REVIEW_URL) {
    await guest.goto('about:blank');
    await guest.goto(glink);
    await guest.waitForFunction(() => /This review isn't running/.test(document.getElementById('joinErr').textContent), null, { timeout: 15000 });
    say(true, label + ': the old link no longer opens anything');
  }
  // joining someone else's: a link that isn't one is refused
  await page.fill('#qsReview [data-f=link]', 'https://example.com/not-an-invite');
  await page.click('#qsReview [data-a=join]');
  say(/isn't a QuantiSheet invite link/.test(await page.textContent('#qsReview .msg')), label + ': a link that isn\'t an invite is refused in plain words');
  say(h.errs.length === 0, label + ': no page errors' + (h.errs.length ? ' ' + JSON.stringify(h.errs.slice(0, 3)) : ''));
  await gctx.close();
  await h.ctx.close();
}

// the Android app has no internet permission: the window says so, and
// how to join from the phone's browser, instead of failing to connect
async function android(browser) {
  const ctx = await browser.newContext(Object.assign({}, devices['Pixel 7'], { defaultBrowserType: undefined }));
  await ctx.addInitScript(() => { window.QSAndroid = {}; });
  const page = await ctx.newPage();
  await page.goto(URL0);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', SET);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2, null, { timeout: 30000 });
  await page.waitForTimeout(800);
  await page.click('#qsMoreBtn');
  await page.click('#qsMore [data-qs-review]');
  const t = await page.textContent('#qsReview .body');
  say(/no internet permission/.test(t) && /opens in your phone's browser/.test(t) && !(await page.$('#qsReview [data-a=start]')),
    'android app: says it has no internet permission and how to join from the browser');
  await shot(page, 'android-app.png');
  await ctx.close();
}

(async () => {
  await startRelay();
  const browser = await chromium.launch();
  try {
    await android(browser);
    await one(browser, 'desktop', { viewport: { width: 1280, height: 800 } }, false);
    await one(browser, 'ipad', Object.assign({}, devices['iPad Pro 11'], { defaultBrowserType: undefined }), false);
    await one(browser, 'iphone', Object.assign({}, devices['iPhone 13'], { defaultBrowserType: undefined }), true);
  } finally {
    await browser.close();
    srv.close();
    if (relay) relay.kill();
  }
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); if (relay) relay.kill(); process.exit(1); });
