// Three-phase inspections on QuantiSheet on the web (Dec 22): an inspection
// started from the phase checklist, checks passed and failed, closed (the
// failed check goes on the punch list), the next phase and the PDF form, in a
// real (headless) browser with the real Python engine,
// at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/insp_run.js DIR PLAN.pdf [SHOTS]
//
// PLAN.pdf: any made-up two-page drawing (see rfipin_run.js). SHOTS: a folder for screenshots.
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
const PORT = 8793, URL = 'http://127.0.0.1:' + PORT + '/';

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
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  // the site's own logo (/img/mark.png) is beside /app/ on the real site, not in DIR
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('response', (r) => { if (r.status() === 404 && !/\/img\/mark\.png$/.test(r.url())) errs.push('404: ' + r.url()); });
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

async function run(browser, label, opts, phone) {
  const { ctx, page, errs } = await open(browser, opts);
  if (phone) await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  const tap = (sel) => phone ? page.tap(sel) : page.click(sel);
  const busyDone = () => page.waitForFunction(() => { const b = document.querySelector('#qsField .ft button.main') || document.querySelector('#qsField [data-a=pdf]'); return b && !b.disabled; }, null, { timeout: 240000 });
  if (label === 'iPad') say(await page.$('#qsInspMenuBtn') !== null, label + ': Three-Phase Inspections in the >> menu');
  await page.evaluate(() => window.QSField.chooser(document.body));
  say(await page.evaluate(() => [...document.querySelectorAll('#qsFieldPick button')].some((b) => b.textContent === 'Inspections')), label + ': Inspections in the Field chooser');
  await page.evaluate(() => { [...document.querySelectorAll('#qsFieldPick button')].find((x) => x.textContent === 'Inspections').click(); });
  await page.waitForFunction(() => document.querySelector('#qsField .items') && /No inspections/.test(document.querySelector('#qsField .items').textContent), null, { timeout: 240000 });
  say(true, label + ': Inspections opens, empty');
  await tap('#qsField [data-a=new]');
  await page.waitForSelector('#qsQiFeat', { state: 'visible' });
  const prep = await page.inputValue('#qsQiChecks');
  await page.selectOption('#qsQiPhase', 'initial');
  const init = await page.inputValue('#qsQiChecks');
  say(prep.split('\n').length >= 3 && init !== prep, label + ': the checklist comes from the phase (' + prep.split('\n').length + ' preparatory, ' + init.split('\n').length + ' initial checks)');
  await page.selectOption('#qsQiPhase', 'preparatory');
  await page.fill('#qsQiFeat', 'Metal stud framing, Level 2');
  await page.fill('#qsQiArea', 'Level 2'); await page.fill('#qsQiTrade', 'Drywall'); await page.fill('#qsQiSpec', '09 22 16');
  await page.fill('#qsQiChecks', 'Submittals approved\nLayout checked against plans\nMockup accepted');
  await shot(page, label + '-insp-new.png');
  await tap('#qsField [data-a=go]');
  await page.waitForSelector('#qsField .ck', { timeout: 240000 });
  say(await page.evaluate(() => document.querySelectorAll('#qsField .ck').length) === 3, label + ': the inspection opens with its 3 checks');
  // closing too early is caught
  await tap('#qsField .ck[data-n="0"] [data-r=pass]');
  await tap('#qsField [data-a=done]');
  say(/still open: 2, 3/.test(await page.textContent('#qsField .ft .msg')), label + ': Close Inspection asks for every check first');
  await tap('#qsField .ck[data-n="1"] [data-r=fail]');
  await page.fill('#qsField .ck[data-n="1"] [data-note]', 'Track off 1/2 in at grid C');
  await tap('#qsField [data-a=save]');
  await page.waitForFunction(() => document.querySelector('#qsField .ck[data-n="1"] [data-r=fail].on') && !document.querySelector('#qsField [data-a=save]').disabled, null, { timeout: 240000 });
  say(await page.inputValue('#qsField .ck[data-n="1"] [data-note]') === 'Track off 1/2 in at grid C', label + ': Save keeps the results and notes');
  await tap('#qsField .ck[data-n="2"] [data-r="n/a"]');
  await page.fill('#qsQiNotes', 'Recheck track Friday');
  await shot(page, label + '-insp-form.png');
  await tap('#qsField [data-a=done]');
  await page.waitForSelector('#qsField [data-a=next]', { timeout: 240000 });
  const sub = await page.textContent('#qsField .hd .sub');
  const body = await page.textContent('#qsField .bd');
  say(/Failed/.test(sub) && /Added to the punch list: P/.test(body), label + ': closed as Failed, the failed check on the punch list (' + sub.slice(-20) + ')');
  // it is on the job's punch list, high priority, for the trade
  await page.evaluate(() => window.QSField.list());
  await page.waitForFunction(() => /Layout checked against plans/.test((document.querySelector('#qsField .bd') || {}).textContent || ''), null, { timeout: 240000 });
  const pl = (await page.textContent('#qsField .bd')).replace(/\s+/g, ' ');
  const at = pl.indexOf('Metal stud framing');
  say(/Track off 1\/2 in/.test(pl), label + ': the Punch List has it (' + pl.slice(at, at + 110) + ')');
  await page.evaluate(() => window.QSField.inspections());
  await page.waitForSelector('#qsField [data-o="0"]', { timeout: 240000 });
  await tap('#qsField [data-o="0"]');
  await page.waitForSelector('#qsField [data-a=next]', { timeout: 240000 });
  // the form as a PDF
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 240000 }), page.click('#qsField [data-a=pdf]')]);
  const head = fs.readFileSync(await dl.path()).slice(0, 4).toString('latin1');
  say(/^Inspection QI-\d+\.pdf$/.test(dl.suggestedFilename()) && head === '%PDF', label + ': ' + dl.suggestedFilename() + ' downloads');
  await busyDone();
  // the next phase
  await tap('#qsField [data-a=next]');
  await page.waitForFunction(() => /Initial inspection: Metal stud framing/.test((document.querySelector('#qsField .hd b') || {}).textContent || ''), null, { timeout: 240000 });
  say(true, label + ': Start Next Phase opens the initial inspection');
  await tap('#qsField [data-a=back]');
  await page.waitForFunction(() => document.querySelectorAll('#qsField .items .row').length === 2, null, { timeout: 240000 });
  const rows = await page.evaluate(() => [...document.querySelectorAll('#qsField .items .row')].map((r) => r.textContent.replace(/\s+/g, ' ')));
  say(/Initial/.test(rows[0]) && /Open/.test(rows[0]) && /Preparatory/.test(rows[1]) && /1 failed/.test(rows[1]), label + ': both listed, newest first (' + rows.map((r) => r.slice(0, 60)).join(' / ') + ')');
  await shot(page, label + '-insp-list.png');
  if (phone) {
    await tap('#qsField [data-o="0"]');
    await page.waitForSelector('#qsField .ck');
    const wide = await page.evaluate(() => { const b = document.querySelector('#qsField .bd'); return b.scrollWidth - b.clientWidth; });
    say(wide <= 2, label + ': the form fits the phone (no sideways scroll, ' + wide + ')');
  }
  say(!errs.length, label + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await run(browser, 'desktop', { viewport: { width: 1400, height: 900 } }, false);
    await run(browser, 'iPad', devices['iPad Pro 11'], false);
    await run(browser, 'iPhone', devices['iPhone 13'], true);
  } catch (e) { say(false, 'crashed: ' + (e && e.stack)); }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
