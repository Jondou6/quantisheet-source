// Error reports (Sentry) and anonymous usage statistics (PostHog) on the
// web (Dec 17, web-telemetry.js): nothing leaves before a choice, OK sends
// "app opened" and the buttons pressed, an error's report has no file
// name in it, Choices can turn both off, Privacy Choices is in the >> menu
// and the phone's More sheet, and the Android app never offers it. Served
// with quantisheet.com's /app/ policy (cloudflare/site/app-csp.txt), so a
// host missing from it fails here. Sentry and PostHog are never reached:
// the requests are caught and answered here.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/telemetry_run.js DIR
//
// Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PORT = 8781;
const CSP = fs.readFileSync(path.join(__dirname, '..', '..', 'cloudflare', 'site', 'app-csp.txt'), 'utf8').trim();
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.pdf': 'application/pdf' };
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream',
                     'content-security-policy': CSP });
  r.end(fs.readFileSync(f));
}).listen(PORT);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
const URL0 = 'http://127.0.0.1:' + PORT + '/';

async function context(browser, opts, init) {
  const ctx = await browser.newContext(opts);
  const sent = { sentry: [], posthog: [], csp: [] };
  await ctx.route(/ingest\.us\.sentry\.io/, (r) => { sent.sentry.push(r.request().postData() || ''); r.fulfill({ status: 200, body: '{}', headers: { 'access-control-allow-origin': '*' } }); });
  await ctx.route(/us\.i\.posthog\.com/, (r) => { sent.posthog.push(r.request().postData() || ''); r.fulfill({ status: 200, body: '{}', headers: { 'access-control-allow-origin': '*' } }); });
  if (init) await ctx.addInitScript(init);
  const page = await ctx.newPage();
  page.on('console', (m) => { if (/Content Security Policy/i.test(m.text())) sent.csp.push(m.text()); });
  return { ctx, page, sent };
}
const flush = (page) => page.evaluate(() => window.QSTelemetry.flush());

(async () => {
  const browser = await chromium.launch();
  try {
    // ---- a computer: the bar, OK, a report, Choices off ----------------
    let { ctx, page, sent } = await context(browser, { viewport: { width: 1400, height: 900 } });
    await page.goto(URL0);
    await page.waitForSelector('#qsTelemetryBar', { timeout: 15000 });
    say(true, 'computer: the first-time bar shows');
    await page.click('#qsWebSampleBig').catch(() => null);
    await page.waitForTimeout(800);
    await page.evaluate(() => { setTimeout(() => { throw new Error("can't read C:\\Jobs\\Made-up Clinic\\A-101.pdf"); }); });
    await page.waitForTimeout(400);
    say(!sent.sentry.length && !sent.posthog.length, 'computer: nothing is sent before a choice');
    // the bar covers nothing (chief's retest, Dec 17): the Takeoff column
    // scrolls its last control above it
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.evaluate(() => window.QSTakeoff && window.QSTakeoff.open());
    await page.waitForTimeout(500);
    const clear = await page.evaluate(() => {
      const bar = document.getElementById('qsTelemetryBar'), pn = document.getElementById('qsTakeoffPanel');
      if (!bar || !pn) return 'missing';
      pn.scrollTop = 1e6;
      const last = [...pn.querySelectorAll('button,select,input')].filter((x) => x.offsetParent).pop();
      return Math.round(last.getBoundingClientRect().bottom) <= Math.round(bar.getBoundingClientRect().top) ? 'ok'
        : 'covered: ' + (last.id || last.textContent);
    });
    say(clear === 'ok', 'computer: the bar leaves room under the Takeoff column: ' + clear);
    await page.setViewportSize({ width: 1400, height: 900 });
    await page.click('#qsTelemetryOk');
    await page.waitForTimeout(300);
    say(!(await page.$('#qsTelemetryBar')), 'computer: OK closes the bar');
    // a button of the page's own, then an error naming a file
    await page.evaluate(() => { const b = document.createElement('button'); b.id = 'qsMadeUpTool'; document.body.appendChild(b); b.click(); });
    await page.evaluate(() => { setTimeout(() => { throw new TypeError("can't read C:\\Jobs\\Made-up Clinic\\A-101.pdf for someone@example.com"); }); });
    await page.waitForTimeout(600);
    await flush(page);
    await page.waitForTimeout(600);
    const batch = sent.posthog.map((b) => JSON.parse(b)).flatMap((b) => b.batch);
    const events = batch.map((e) => e.event + (e.properties.feature ? ':' + e.properties.feature : ''));
    say(events.includes('app opened') && events.includes('feature used:qsMadeUpTool'),
        'computer: OK sends "app opened" and the button used ' + JSON.stringify(events));
    const p = batch[0] ? batch[0].properties : {};
    say(p.$geoip_disable === true && p.$process_person_profile === false && p.platform === 'web' && p.device === 'computer',
        'computer: no place, no person profile; platform web, device computer');
    say(batch.length && batch.every((e) => /^[0-9a-f]{32}$/.test(e.distinct_id)), 'computer: a random id for this browser');
    say(sent.sentry.length === 1, 'computer: one error report sent (' + sent.sentry.length + ')');
    const rep = sent.sentry.join('\n');
    say(/"type":"TypeError"/.test(rep) && /message removed: it named a file/.test(rep),
        'computer: the report has the error type and no message naming a file');
    say(!/Made-up|A-101|someone@|Jobs/.test(rep), 'computer: no file name, folder or email in the report');
    say(!sent.csp.length, 'computer: the /app/ policy lets both through ' + JSON.stringify(sent.csp.slice(0, 2)));
    // Privacy Choices in the >> menu: untick both
    const row = await page.$('#qsPrivacyMenu');
    say(!!row, 'computer: Privacy Choices is in the >> menu');
    await page.evaluate(() => window.QSTelemetry.dialog());
    await page.waitForSelector('#qsTelemetryDialog');
    say(await page.isChecked('#qsTelemetryCrashTick') && await page.isChecked('#qsTelemetryUsageTick'),
        'computer: Privacy Choices shows both on');
    await page.uncheck('#qsTelemetryCrashTick');
    await page.uncheck('#qsTelemetryUsageTick');
    await page.click('#qsTelemetrySave');
    const before = sent.sentry.length + sent.posthog.length;
    await page.evaluate(() => { const b = document.createElement('button'); b.id = 'qsOtherTool'; document.body.appendChild(b); b.click(); });
    await page.evaluate(() => { setTimeout(() => { throw new RangeError('another'); }); });
    await page.waitForTimeout(500);
    await flush(page);
    await page.waitForTimeout(300);
    say(sent.sentry.length + sent.posthog.length === before, 'computer: both off, nothing more is sent');
    await page.reload();
    await page.waitForTimeout(3500);
    say(!(await page.$('#qsTelemetryBar')), 'computer: the choice is remembered (no bar after a reload)');
    await ctx.close();

    // ---- an iPhone: the bar, and Privacy Choices in More ----------------
    ({ ctx, page, sent } = await context(browser, { ...devices['iPhone 13'] }));
    await page.goto(URL0);
    await page.waitForSelector('#qsTelemetryBar', { timeout: 15000 });
    say(true, 'iPhone: the first-time bar shows');
    await page.click('#qsWebSampleBig').catch(() => null);
    await page.waitForSelector('#qsBottomBar', { state: 'visible', timeout: 30000 }).catch(() => null);
    await page.waitForTimeout(600);
    const above = await page.evaluate(() => {
      const bar = document.getElementById('qsTelemetryBar'), bb = document.getElementById('qsBottomBar');
      if (!bar || !bb) return 'missing';
      return bar.getBoundingClientRect().bottom <= bb.getBoundingClientRect().top + 0.5 ? 'ok' : 'over the tool row';
    });
    say(above === 'ok', 'iPhone: the bar sits above the tool row, so every tool can be tapped: ' + above);
    await page.click('#qsTelemetryChoices');
    await page.waitForSelector('#qsTelemetryDialog');
    await page.uncheck('#qsTelemetryUsageTick');
    await page.click('#qsTelemetrySave');
    const st = await page.evaluate(() => window.QSTelemetry.state());
    say(st.crash === true && st.usage === false, 'iPhone: Choices keeps error reports and turns usage off');
    await page.waitForTimeout(400);
    say(!sent.posthog.length, 'iPhone: usage off, no statistics sent');
    if (await page.$('#qsWebSampleBig')) await page.click('#qsWebSampleBig');
    await page.waitForSelector('#qsMoreBtn', { state: 'visible', timeout: 30000 });
    await page.click('#qsMoreBtn');
    await page.waitForSelector('#qsMorePrivacy', { state: 'visible', timeout: 5000 }).catch(() => null);
    say(!!(await page.$('#qsMorePrivacy')), 'iPhone: Privacy Choices is in More');
    if (await page.$('#qsMorePrivacy')) {
      await page.click('#qsMorePrivacy');
      say(!!(await page.waitForSelector('#qsTelemetryDialog', { timeout: 3000 }).catch(() => null)),
          'iPhone: tapping it opens Privacy Choices');
    }
    await ctx.close();

    // ---- the Android app: no network permission, never offered ---------
    ({ ctx, page, sent } = await context(browser, { ...devices['Pixel 7'] },
      () => { window.QSAndroid = { postMessage() {} }; }));
    await page.goto(URL0);
    await page.waitForTimeout(3500);
    say(!(await page.$('#qsTelemetryBar')) && !(await page.$('#qsPrivacyMenu')),
        'Android app: no bar and no Privacy Choices');
    await page.evaluate(() => { setTimeout(() => { throw new Error('x'); }); });
    await page.waitForTimeout(400);
    say(!sent.sentry.length && !sent.posthog.length, 'Android app: nothing is sent');
    await ctx.close();
  } finally {
    await browser.close();
    srv.close();
  }
  console.log(bad ? bad + ' check(s) failed' : 'all checks passed');
  process.exit(bad ? 1 : 0);
})();
