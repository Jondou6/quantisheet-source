// Calculators and Estimate were slow the first time (chief's buyer test,
// Dec 16, item 20): the estimating engine now loads on its own once a PDF
// is open on a computer or an iPad, so the first click finds it ready. A
// phone waits for a tap (memory and mobile data), and the engine starts
// as soon as a finger comes to Estimate or Calculators.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/warm_run.js DIR
//
// Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PORT = 8773;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.pdf': 'application/pdf' };
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
const ESTIMATE = JSON.parse(fs.readFileSync(path.join(DIR, 'version.json'), 'utf8')).estimate;

async function openSample(page) {
  await page.waitForSelector('#qsWebSampleBig', { timeout: 30000 });
  await page.click('#qsWebSampleBig');
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
    window.QSTakeoff && !document.getElementById('qsWelcome'), null, { timeout: 30000 });
}
const state = (page) => page.evaluate(() => window.QSPy.state());

(async () => {
  if (!ESTIMATE) { console.log('this build has no estimating engine: nothing to warm'); process.exit(0); }
  const browser = await chromium.launch();
  try {
    // a computer: ready without a click
    let ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
    let page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto('http://127.0.0.1:' + PORT + '/');
    say(await state(page) === 'idle', 'computer: nothing loads before a PDF is open');
    await openSample(page);
    const t0 = Date.now();
    await page.waitForFunction(() => window.QSPy.state() === 'ready', null, { timeout: 180000 }).catch(() => null);
    say(await state(page) === 'ready', 'computer: the engine is ready with no click (' + Math.round((Date.now() - t0) / 1000) + ' s after the PDF opened)');
    const t1 = Date.now();
    await page.evaluate(() => window.QSCalc.openDialog('proposal'));
    await page.waitForSelector('#qsCalc', { timeout: 30000 });
    const took = Date.now() - t1;
    say(took < 5000, 'computer: the first calculator opens at once: ' + took + ' ms');
    say(!errs.length, 'computer: no page errors ' + JSON.stringify(errs.slice(0, 3)));
    await ctx.close();

    // a phone: nothing until a finger comes to Estimate
    ctx = await browser.newContext(devices['iPhone 13']);
    page = await ctx.newPage();
    await page.goto('http://127.0.0.1:' + PORT + '/');
    await openSample(page);
    await page.waitForTimeout(15000);
    say(await state(page) === 'idle', 'phone: the engine waits for a tap (no 25 MB on its own)');
    await page.evaluate(() => {
      const b = document.getElementById('qsWebEstimate');
      b.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    });
    say(await state(page) !== 'idle', 'phone: touching Estimate starts it: ' + await state(page));
    await ctx.close();
  } catch (e) {
    console.log('FAIL ' + (e.stack || e));
    bad++;
  }
  await browser.close();
  srv.close();
  console.log(bad ? bad + ' check(s) failed' : 'all checks passed');
  process.exit(bad ? 1 : 0);
})();
