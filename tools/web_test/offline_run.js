// Works offline (Dec 22): QuantiSheet on the web served at /app/ like the
// site, kept on the device by its service worker (sw.js), then opened with
// no network at a computer's size and an iPhone's: the first screen says
// it works with no signal, Get Ready for Offline keeps the engine, and
// with the network off the page opens again, a PDF opens, and the Python
// engine writes a daily log into it. Then a new build: with no PDF open it
// switches by itself; with one open the New version bar waits for Reload.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/offline_run.js DIR PLAN.pdf
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PLAN = path.resolve(process.argv[3] || 'plan.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip', '.pdf': 'application/pdf' };
let fails = 0, build = 'A';
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8791, URL = 'http://localhost:' + PORT + '/app/';

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (!u.startsWith('/app/')) { r.writeHead(404); r.end(); return; }
  u = u.slice(4);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  let body = fs.readFileSync(f);
  // "a new build": the same files with another version stamped in sw.js
  if (u === '/sw.js' && build === 'B') body = Buffer.from(body.toString('utf8').replace(/const VERSION = "([^"]+)"/, 'const VERSION = "$1-next"'));
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream', 'cache-control': 'no-cache' });
  r.end(body);
}).listen(PORT);

async function run(browser, label, opts) {
  build = 'A';
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 30000 });
  await page.waitForFunction(() => { const l = document.querySelector('#qsOfflineLine .t'); return l && /Opens with no signal|Works with no signal/.test(l.textContent); }, null, { timeout: 120000 });
  const line = await page.textContent('#qsOfflineLine');
  say(/Get Ready for Offline \(\d/.test(line), label + ': the first screen says it opens with no signal, and offers Get Ready (' + line.slice(0, 120) + ')');
  await page.click('#qsOfflineLine button');
  say(await page.$('#qsOfflineLine #qsWelcomeSource') !== null, label + ': the source code link is still on the first screen, in the same row');
  await page.waitForFunction(() => /Works with no signal|Ready:/.test(document.querySelector('#qsOfflineLine .t').textContent), null, { timeout: 300000 });
  say(true, label + ': Get Ready for Offline keeps the engine');
  const st = await page.evaluate(() => window.QSOffline.status());
  say(st && st.shell === st.shellAll && st.ready === st.readyAll, label + ': everything kept ' + JSON.stringify(st));

  // no network at all
  await ctx.setOffline(true);
  await page.reload();
  await page.waitForSelector('#qsWelcome', { timeout: 30000 });
  say(true, label + ': with no network the page opens again');
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'), null, { timeout: 60000 });
  say(true, label + ': with no network a PDF opens');
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  await page.evaluate(() => window.QSField.dayForm(null, {}));
  await page.waitForSelector('#qsDlNotes');
  await page.fill('#qsDlNotes', 'Acme Drywall 6 guys hanging L2\nRain stopped work 2 hrs');
  await page.click('#qsField [data-a=draft]');
  await page.waitForFunction(() => document.querySelectorAll("#qsField .ln[data-k='manpower'] .lnrow").length === 1, null, { timeout: 240000 });
  await page.click('#qsField [data-a=save]');
  await page.waitForFunction(() => document.querySelector('#qsField .items .row'), null, { timeout: 240000 });
  const row = await page.textContent('#qsField .items .row');
  say(/6 workers/.test(row), label + ': with no network the engine writes a daily log into the PDF (' + row.slice(0, 80) + ')');
  await page.click('#qsField [data-a=close]').catch(() => null);

  // a new build while a PDF is open: the bar, not a reload
  await ctx.setOffline(false);
  build = 'B';
  await page.evaluate(() => navigator.serviceWorker.getRegistration().then((r) => r.update()));
  await page.waitForSelector('#qsUpdateBar', { timeout: 60000 });
  say(true, label + ': a new version with a PDF open shows the bar (no reload)');
  const nav = page.waitForNavigation({ timeout: 60000 }).catch((e) => say(false, label + ': no reload: ' + e.message));
  await page.click('#qsUpdateBar [data-a=go]');
  await nav;
  await page.waitForSelector('#qsWelcome', { timeout: 30000 });
  await page.waitForFunction(() => window.QSOffline && navigator.serviceWorker.controller, null, { timeout: 30000 });
  const v2 = await page.evaluate(async () => { for (let i = 0; i < 50; i++) { const s = await window.QSOffline.status(); if (s) return s.version; await new Promise((r) => setTimeout(r, 200)); } return ''; });
  say(/-next$/.test(v2), label + ': Reload switches to the new version (' + v2 + ')');
  // another build with no PDF open: it switches by itself
  build = 'A';
  const nav2 = page.waitForNavigation({ timeout: 60000 }).then(() => true).catch(() => false);
  await page.evaluate(() => navigator.serviceWorker.getRegistration().then((r) => r.update()));
  say(await nav2, label + ': a new version with no PDF open switches by itself');
  await page.waitForSelector('#qsWelcome', { timeout: 30000 });
  say(!(await page.$('#qsUpdateBar')), label + ': no bar after it switched');
  say(!errs.length, label + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await run(browser, 'computer', { viewport: { width: 1400, height: 900 } });
    await run(browser, 'iPhone', devices['iPhone 13']);
  } catch (e) { say(false, 'crashed: ' + (e && e.stack)); }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
