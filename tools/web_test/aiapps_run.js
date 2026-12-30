// Use With an AI App on QuantiSheet on the web (web-aiapps.js, Dec 29),
// tried in a real (headless) browser with the real Python engine, at a
// computer's size, an iPhone's and an iPad's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/aiapps_run.js DIR PLAN.pdf [SHOTS]
//
// PLAN: a made-up two-page plan with "VERIFY IN FIELD" twice on page 1.
// No AI app is used: the "answer" pasted back is a fixed one.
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
const PORT = 8797, URL = 'http://127.0.0.1:' + PORT + '/';
const ANSWER = JSON.stringify({ say: 'I will cloud both notes and add a reminder.', actions: [
  { do: 'add_shape', page: 1, shape: 'cloud', around_text: 'VERIFY IN FIELD', all: true, comment: 'RFI needed' },
  { do: 'add_note', page: 1, text: 'Ask the architect', at_text: 'ROOM 100' },
  { do: 'add_measurement', page: 1, type: 'count', points: [[100, 100]], subject: 'Door' }] }, null, 1);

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
  const ctx = await browser.newContext(Object.assign({ permissions: ['clipboard-read', 'clipboard-write'] }, opts));
  await ctx.addInitScript(() => { try { localStorage.setItem("qsTelemetry", JSON.stringify({ crash: false, usage: false })); } catch (e) { /* none */ } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (d) => d.accept());
  // the brand mark is the website's own (/img/mark.png), not in this folder
  page.on('response', (r) => { if (r.status() === 404 && !/\/img\/mark\.png$/.test(r.url())) errs.push('404 ' + r.url()); });
  if (process.env.QS_DEBUG) page.on('console', (m) => console.log('  console:', m.text().slice(0, 300)));
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  return { ctx, page, errs };
}

async function flow(browser, label, opts, how) {
  const { ctx, page, errs } = await open(browser, opts);
  await page.waitForFunction(() => window.QSAiApp && document.getElementById('qsAiAppMenu'), null, { timeout: 20000 });
  say(true, label + ': Use With an AI App is in the >> menu');
  if (how === 'phone') {
    const inMore = await page.evaluate(() => !!document.getElementById('qsWebAiApp'));
    say(inMore, label + ': and among the phone\'s tools');
  }
  await page.evaluate(() => window.QSAiApp.open());
  await page.fill('#qsAiApp .req', 'cloud the verify notes and remind me to ask the architect');
  await page.click('#qsAiApp .copy');
  await page.waitForFunction(() => /Copied|wouldn't|didn't/.test(document.querySelector('#qsAiApp .msg').textContent), null, { timeout: 240000 });
  if (process.env.QS_DEBUG) console.log('  msg:', await page.evaluate(() => document.querySelector('#qsAiApp .msg').textContent));
  const clip = await page.evaluate(() => navigator.clipboard.readText().catch(() => ''));
  say(clip.startsWith('[From QuantiSheet.') && clip.includes('VERIFY IN FIELD') && clip.includes('cloud the verify notes'),
    label + ': the request and the page are copied for the AI app (' + clip.length + ' characters)');
  await page.fill('#qsAiApp .ans', ANSWER);
  await page.click('#qsAiApp .chk');
  await page.waitForFunction(() => document.querySelectorAll('#qsAiApp .list label.ch').length === 3, null, { timeout: 60000 });
  const listed = await page.evaluate(() => [...document.querySelectorAll('#qsAiApp .list label.ch')].map((l) => [l.querySelector('input').disabled, l.innerText]));
  say(listed.filter((x) => !x[0]).length === 2 && /Check Takeoff/.test(listed[2][1]),
    label + ': two changes to tick; the count is held back with the reason');
  await shot(page, how + '-1-checked.png');
  await page.click('#qsAiApp .make');
  await page.waitForFunction(() => /Made/.test(document.querySelector('#qsAiApp .msg').textContent), null, { timeout: 60000 });
  await page.waitForTimeout(1500);
  const made = await page.evaluate(() => ({ msg: document.querySelector('#qsAiApp .msg').textContent,
    done: document.querySelectorAll('#qsAiApp .donelist .done').length, steps: window.QSAiApp.steps().length }));
  say(/Made 2 changes/.test(made.msg) && made.done === 1, label + ': ' + made.msg);
  await shot(page, how + '-2-made.png');
  await page.evaluate(() => window.QSAiApp.close());
  await page.waitForTimeout(1200);
  const annots = await page.evaluate(async () => {
    const p = await window.PDFViewerApplication.pdfDocument.getPage(1);
    return (await p.getAnnotations()).map((a) => a.titleObj ? a.titleObj.str : (a.title || ''));
  });
  say(annots.filter((t) => /^AI/.test(t)).length >= 2, label + ': the AI\'s markups are in the PDF, by "' + annots.join('", "') + '"');
  await shot(page, how + '-3-page.png');
  await page.evaluate(() => window.QSAiApp.open());
  await page.click('#qsAiApp .donelist button');
  await page.waitForFunction(() => /Undone|Nothing/.test(document.querySelector('#qsAiApp .msg').textContent), null, { timeout: 60000 });
  await page.waitForTimeout(1200);
  const after = await page.evaluate(async () => {
    const p = await window.PDFViewerApplication.pdfDocument.getPage(1);
    return (await p.getAnnotations()).filter((a) => /^AI/.test(a.titleObj ? a.titleObj.str : (a.title || ''))).length;
  });
  say(after === 0, label + ': Undo takes them back out');
  say(!errs.length, label + ': no page errors' + (errs.length ? ' ' + errs.join(' | ') : ''));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await flow(browser, 'Computer', { viewport: { width: 1400, height: 900 } }, 'desktop');
    await flow(browser, 'iPhone', devices['iPhone 13'], 'phone');
    await flow(browser, 'iPad', devices['iPad Pro 11'], 'ipad');
  } catch (e) { say(false, 'stopped: ' + (e && e.stack || e)); }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
