// QuantiSheet on the web: the first screen's guide button opens the
// Features and How-To Guide that ships beside the page (help/), on a
// computer, an iPad and a phone; nothing is asked of any other address.
// In the Android app it opens the Android guide.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/guide_run.js DIR
//
// Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.pdf': 'application/pdf', '.ftl': 'text/plain', '.wasm': 'application/wasm' };
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };

(async () => {
  const server = http.createServer((req, res) => {
    const p = path.join(DIR, decodeURIComponent(req.url.split('?')[0]).replace(/\/$/, '/index.html'));
    if (!p.startsWith(DIR) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'Content-Type': TYPES[path.extname(p)] || 'application/octet-stream' });
    fs.createReadStream(p).pipe(res);
  }).listen(0);
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch();
  // 'Android app': the page as the Android app shows it (the app gives
  // the page a QSAndroid object); it opens the Android guide. The last
  // one is a copy whose Android guide is missing: it opens the shared one.
  const kinds = [['computer', { viewport: { width: 1440, height: 900 } }],
    ['iPad', { ...devices['iPad (gen 7)'] }], ['phone', { ...devices['iPhone 13'] }],
    ['Android app', { ...devices['Pixel 7'] }], ['Android app, no Android guide', { ...devices['Pixel 7'] }]];
  for (const [kind, opts] of kinds) {
    const ctx = await browser.newContext(opts);
    const page = await ctx.newPage();
    const android = kind.startsWith('Android');
    if (android) await page.addInitScript(() => { window.QSAndroid = { postMessage() {} }; });
    if (kind.endsWith('no Android guide')) await page.route('**/help/*-Android.pdf', (r) => r.fulfill({ status: 404, body: '' }));
    const outside = [];
    page.on('request', (r) => { if (!r.url().startsWith(base) && !/^(data|blob|about):/.test(r.url())) outside.push(r.url()); });
    await page.goto(base + '/pdfjs/web/viewer.html');
    await page.waitForSelector('#qsWebGuideBig');
    const b = await page.$eval('#qsWebGuideBig', (e) => { const r = e.getBoundingClientRect();
      return { t: e.textContent, h: r.height, l: r.left, r: r.right, w: innerWidth }; });
    say(b.t === 'Features & How-To Guide' && b.h >= 44 && b.l >= 0 && b.r <= b.w,
        kind + ': the guide button is on the first screen, 44 px tall, on screen ' + JSON.stringify(b));
    if (opts.hasTouch) await page.tap('#qsWebGuideBig'); else await page.click('#qsWebGuideBig');
    await page.waitForFunction(() => window.PDFViewerApplication.pdfDocument &&
      window.PDFViewerApplication.pagesCount > 10, null, { timeout: 30000 });
    const got = await page.evaluate(async () => {
      const app = window.PDFViewerApplication;
      const t = await (await app.pdfDocument.getPage(1)).getTextContent();
      return { pages: app.pagesCount, first: t.items.map((i) => i.str).join(' '),
               name: window.QSWeb.name(), welcome: !!document.getElementById('qsWelcome') };
    });
    say(got.pages > 10 && /How-To Guide/.test(got.first) && !got.welcome,
        kind + ': the guide opens here (' + got.pages + ' pages)');
    const wants = android && !kind.endsWith('no Android guide') ? /Android phones and tablets/ : /iPad and iPhone/;
    say(wants.test(got.first), kind + ': it is the guide for ' + wants.source);
    say(got.name === 'QuantiSheet Features and How-To Guide.pdf', kind + ': it has its own name: ' + got.name);
    say(outside.length === 0, kind + ': nothing asked of another address ' + JSON.stringify(outside.slice(0, 3)));
    if (kind === 'phone') {
      const inMore = await page.evaluate(() => {
        const m = document.getElementById('qsMoreBtn');
        if (m) m.click();
        return [...document.querySelectorAll('button.item')].some((x) => x.textContent === 'Features & How-To Guide');
      });
      say(inMore, 'phone: More lists the guide too');
    }
    await ctx.close();
  }
  await browser.close();
  server.close();
  console.log(bad ? bad + ' FAILED' : 'all ok');
  process.exit(bad ? 1 : 0);
})();
