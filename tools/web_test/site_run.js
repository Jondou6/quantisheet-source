// Aerial Site Takeoff on QuantiSheet on the web (Dec 12), tried in a real
// (headless) browser with the real Python engine, at a computer's size,
// an iPad's and an iPhone's. The USGS photo, its infrared and the address
// lookup are answered here with a made-up site (no network needed):
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/site_run.js DIR [SHOTS]
//
// The made-up site at 1 ft a pixel: a lawn down the left, an asphalt lot
// (220 x 230 ft) with a lawn island and parked cars, a concrete pad.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { execFileSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8786, URL = 'http://127.0.0.1:' + PORT + '/';

// the made-up photo and its false colour (near-infrared, red, green)
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-site-'));
execFileSync('python3', ['-I', '-c', `
import sys, numpy as np, cv2
w, h = 1000, 750
rgb = np.full((h, w, 3), (120, 100, 80), np.uint8); fc = np.full((h, w, 3), (90, 120, 100), np.uint8)
rgb[:, :300] = (70, 130, 60); fc[:, :300] = (200, 70, 130)
rgb[200:420, 450:680] = (85, 85, 88); fc[200:420, 450:680] = (80, 85, 85)
rgb[280:320, 540:590] = (70, 130, 60); fc[280:320, 540:590] = (200, 70, 130)
for x in range(460, 660, 30): rgb[220:230, x:x+8] = (200, 30, 30)
rgb[440:465, 450:500] = (205, 205, 200); fc[440:465, 450:500] = (190, 205, 205)
cv2.imwrite(sys.argv[1], rgb[:, :, ::-1]); cv2.imwrite(sys.argv[2], fc[:, :, ::-1])
`, path.join(TMP, 'rgb.png'), path.join(TMP, 'fc.png')]);
const RGB = fs.readFileSync(path.join(TMP, 'rgb.png')), FC = fs.readFileSync(path.join(TMP, 'fc.png'));

// served with the policy quantisheet.com/app/ has, so a host it doesn't
// allow fails here as it would there
const CSP = fs.readFileSync(path.join(__dirname, '..', '..', 'cloudflare', 'site', 'app-csp.txt'), 'utf8').trim();
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  // the website's own logo (web-brand.js), not part of the build
  if (u === '/img/mark.png') { r.writeHead(200, { 'content-type': 'image/png' }); r.end(RGB); return; }
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream', 'content-security-policy': CSP });
  r.end(fs.readFileSync(f));
}).listen(PORT);

async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); } }

async function open(browser, opts) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = [], asked = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  page.on('response', (r) => { if (r.status() === 404) console.log('404:', r.url()); });
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  await ctx.route(/imagery\.nationalmap\.gov|nominatim\.openstreetmap\.org/, (route) => {
    const u = route.request().url();
    asked.push(u);
    if (/nominatim/.test(u)) {
      return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' },
        body: JSON.stringify([{ lat: '33.6891', lon: '-78.8867', display_name: '100 Made Up Plaza, Myrtle Beach, SC' }]) });
    }
    return route.fulfill({ status: 200, contentType: 'image/png', headers: { 'access-control-allow-origin': '*' },
      body: /bandIds=3/.test(u) ? FC : RGB });
  });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  return { ctx, page, errs, asked };
}

const tap = async (page, sel, touch) => { if (touch) await page.tap(sel); else await page.click(sel); };

async function flow(browser, name, opts, touch) {
  const { ctx, page, errs, asked } = await open(browser, opts);
  await page.waitForSelector('#qsWebSiteBig', { state: 'visible', timeout: 20000 });
  say(true, name + ': Aerial Site Takeoff on the first screen');
  await shot(page, 'web-' + name + '-0-first-screen.png');
  await tap(page, '#qsWebSiteBig', touch);
  await page.waitForSelector('#qsSite .addr', { state: 'visible' });
  await page.fill('#qsSite .addr', '100 Made Up Plaza, Myrtle Beach SC');
  await tap(page, '#qsSite [data-a=get]', touch);
  await page.waitForSelector('#qsSite .pic:not([hidden]) img', { timeout: 60000 });
  await page.waitForTimeout(500);
  const got = asked.filter((u) => /exportImage/.test(u));
  say(asked.some((u) => /nominatim.*q=100\+Made\+Up\+Plaza/.test(u)) && got.length === 1 && /size=1000%2C750/.test(got[0]),
      name + ': the address found, then a 1,000 x 750 ft photo at 1 ft a pixel ' + got[0]);
  await shot(page, 'web-' + name + '-1-photo.png');
  await tap(page, '#qsSite [data-a=add]', touch);
  try {
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 1 && document.querySelector('#qsSite .grid button'),
      null, { timeout: 240000 });
  } catch (e) {
    console.log('msg:', await page.evaluate(() => (document.querySelector('#qsSite .msg') || {}).textContent),
      'pages:', await page.evaluate(() => window.PDFViewerApplication.pagesCount), errs);
    throw e;
  }
  const sc = await page.evaluate(() => window.QSTakeoff.scaleOf(0));
  say(sc && Math.abs(sc.ppu - 0.75) < 1e-6 && sc.unit === 'ft', name + ': a new PDF of the photo, its scale set ' + JSON.stringify(sc));
  await shot(page, 'web-' + name + '-2-measure.png');
  // Measure: Parking stall starts Count on that item
  await page.evaluate(() => { const b = [...document.querySelectorAll('#qsSite .grid button')].find((x) => /Parking stall/.test(x.textContent)); b.click(); });
  await page.waitForFunction(() => !document.getElementById('qsSite'));
  const g = await page.evaluate(() => (document.querySelector('#qsGroup') || {}).value);
  say(g === 'Parking stall', name + ': Parking stall starts the count on that item (' + g + ')');
  await page.evaluate(() => window.QSTakeoff.addMarks([{ page: 0, type: 'count', group: 'Parking stall', pts: [[400, 300]] },
    { page: 0, type: 'count', group: 'Parking stall', pts: [[420, 300]] },
    { page: 0, type: 'length', group: 'Parking stripe', pts: [[400, 300], [400, 330], [500, 330]] }]));
  // Find
  await page.evaluate(() => window.QSSite.open('find'));
  await tap(page, '#qsSite [data-a=find]', touch);
  await page.waitForSelector('#qsSite .found label', { timeout: 300000 });
  await page.waitForTimeout(800);
  const list = await page.$$eval('#qsSite .found label', (els) => els.map((e) => e.textContent));
  const msg = await page.$eval('#qsSite .msg', (e) => e.textContent);
  say(list.some((t) => /Asphalt paving/.test(t)) && list.some((t) => /Turf/.test(t)) && /infrared/.test(msg),
      name + ': Find Turf & Pavement lists lawn and asphalt, with the infrared ' + JSON.stringify(list.slice(0, 4)) + ' ' + msg);
  const lot = list.map((t) => /Asphaltpaving([\d,]+)sqft/.exec(t.replace(/\s/g, ''))).filter(Boolean).map((m) => Number(m[1].replace(/,/g, '')));
  say(lot.length && Math.abs(Math.max(...lot) - (220 * 230 - 2000)) / 48600 < 0.06, name + ': the lot less its island ' + Math.max(...lot) + ' sq ft');
  await shot(page, 'web-' + name + '-3-find.png');
  const before = await page.evaluate(() => window.QSTakeoff.count());
  await tap(page, '#qsSite [data-a=add]', touch);
  const after = await page.evaluate(() => window.QSTakeoff.count());
  say(after > before, name + ': the ticked outlines are measurements now (' + before + ' -> ' + after + ')');
  // Quantities
  await page.evaluate(() => window.QSSite.tab('quantities'));
  await page.waitForFunction(() => /Pavement sealer/.test((document.querySelector('#qsSite .tbl') || {}).textContent || ''), null, { timeout: 240000 });
  const t = await page.$eval('#qsSite .tbl', (e) => e.textContent);
  say(/Parkingstalllayout2\.00EA/.test(t.replace(/\s/g, '')) && /Traffic paint/.test(t) && /Mowing, per visit/.test(t),
      name + ': quantities for sealcoat, striping and mowing');
  await shot(page, 'web-' + name + '-4-quantities.png');
  await tap(page, '#qsSite [data-a=add]', touch);
  await page.waitForFunction(() => /Added \d+ line/.test((document.querySelector('#qsSite .msg') || {}).textContent || ''), null, { timeout: 240000 });
  say(true, name + ': ' + (await page.$eval('#qsSite .msg', (e) => e.textContent)));
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), tap(page, '#qsSite [data-a=xl]', touch)]);
  say(/Site Takeoff\.xlsx$/.test(dl.suggestedFilename()), name + ': Excel ' + dl.suggestedFilename());
  say(!errs.length, name + ': no page errors ' + errs.join(' | '));
  return { ctx, page };
}

(async () => {
  const browser = await chromium.launch();
  {
    const { ctx, page } = await flow(browser, 'desktop', { viewport: { width: 1440, height: 900 } }, false);
    await page.evaluate(() => window.QSSite.close());
    say(await page.evaluate(() => window.QSSpace.moreButtons().some((b) => b.id === 'qsWebSite')), 'desktop: Site Takeoff under More on the top row');
    await ctx.close();
  }
  {
    const { ctx, page } = await flow(browser, 'iphone', devices['iPhone 13'], true);
    await page.evaluate(() => window.QSSite.close());
    await page.tap('#qsMoreTools');
    await page.waitForSelector('#qsToolSheet:not([hidden]) #qsWebSite', { state: 'visible', timeout: 10000 });
    say(true, 'iphone: Site Takeoff in More tools');
    await shot(page, 'web-iphone-5-more-tools.png');
    await ctx.close();
  }
  {
    const { ctx, page } = await flow(browser, 'ipad', devices['iPad Pro 11'], true);
    await page.evaluate(() => window.QSSite.close());
    await page.tap('#secondaryToolbarToggle');
    await page.waitForSelector('#qsSiteMenu', { state: 'visible', timeout: 10000 });
    say(true, 'ipad: Aerial Site Takeoff in the >> menu');
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
