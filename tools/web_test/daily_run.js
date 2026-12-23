// Daily Log on QuantiSheet on the web (Dec 22): a day's crews, weather,
// delays and a photo written on a phone and kept inside the PDF, Draft
// from Notes, Same crew as last time, Submit / Reopen and the PDF and
// Excel reports, in a real (headless) browser with the real Python engine,
// at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/daily_run.js DIR PLAN.pdf [SHOTS]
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
const PORT = 8789, URL = 'http://127.0.0.1:' + PORT + '/';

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

// a spot on page 1, 30% across and 40% down its drawing
async function spot(page) {
  return page.evaluate(() => {
    const d = document.querySelector('.page[data-page-number="1"] .canvasWrapper') || document.querySelector('.page[data-page-number="1"]');
    const r = d.getBoundingClientRect();
    return { x: r.left + r.width * 0.3, y: r.top + Math.min(r.height * 0.4, (innerHeight - r.top) * 0.5) };
  });
}

async function fill(page, title, tap) {
  await page.waitForSelector('#qsRfi #qsRfiT', { state: 'visible', timeout: 10000 });
  await page.fill('#qsRfiT', title);
  await page.fill('#qsRfiQ', 'Which depth governs at grid C-4?');
  await page.fill('#qsRfiA', 'Architect');
  await page.fill('#qsRfiD', '2026-12-20');
  if (tap) await page.tap('#qsRfi [data-a=add]'); else await page.click('#qsRfi [data-a=add]');
  await page.waitForFunction(() => !document.getElementById('qsRfi'), null, { timeout: 240000 });
  await page.waitForTimeout(800);
}

// a spot on page 1, 30% across and 40% down its drawing
async function spot(page) {
  return page.evaluate(() => {
    const d = document.querySelector('.page[data-page-number="1"] .canvasWrapper') || document.querySelector('.page[data-page-number="1"]');
    const r = d.getBoundingClientRect();
    return { x: r.left + r.width * 0.3, y: r.top + Math.min(r.height * 0.4, (innerHeight - r.top) * 0.5) };
  });
}

// the pins on page 1 (PDF.js reads the PDF's own note annotations)
async function pins(page) {
  return page.evaluate(async () => {
    const d = window.PDFViewerApplication.pdfDocument;
    const a = await (await d.getPage(1)).getAnnotations();
    return a.filter((x) => x.subtype === 'Text').map((x) => ({ text: (x.contentsObj || {}).str || x.contents || '', rect: x.rect }));
  });
}

// a phone photo (made up) and a made-up 360 photo, 2:1
async function pictures(page) {
  return page.evaluate(async () => {
    const mk = async (w, h, c) => {
      const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
      const g = cv.getContext('2d');
      for (let i = 0; i < 8; i++) { g.fillStyle = 'hsl(' + (i * 45 + c) + ',70%,55%)'; g.fillRect(i * w / 8, 0, w / 8, h); }
      g.fillStyle = '#fff'; g.fillRect(0, h * 0.7, w, h * 0.3);
      const b = await new Promise((r) => cv.toBlob(r, 'image/jpeg', 0.8));
      return Array.from(new Uint8Array(await b.arrayBuffer()));
    };
    return { photo: await mk(800, 600, 0), pano: await mk(4096, 2048, 20) };
  });
}


async function run(browser, label, opts, phone) {
  const { ctx, page, errs } = await open(browser, opts);
  const pics = await pictures(page);
  const photo = { name: 'deck.jpg', mimeType: 'image/jpeg', buffer: Buffer.from(pics.photo) };
  const tap = (sel) => phone ? page.tap(sel) : page.click(sel);
  const idle = () => page.waitForFunction(() => { const b = document.querySelector('#qsField .ft button.main, #qsField .ft button.blue'); return !b || !b.disabled; }, null, { timeout: 240000 });
  // where it is: the Field chooser everywhere, the >> menu on an iPad
  if (label === 'iPad') say(await page.$('#qsDailyMenuBtn') !== null, label + ': Daily Log in the >> menu');
  await page.evaluate(() => window.QSField.chooser(document.body));
  say(await page.evaluate(() => [...document.querySelectorAll('#qsFieldPick button')].some((b) => b.textContent === 'Daily Log')), label + ': Daily Log in the Field chooser');
  await page.evaluate(() => { const b = [...document.querySelectorAll('#qsFieldPick button')].find((x) => x.textContent === 'Daily Log'); b.click(); });
  await page.waitForFunction(() => document.querySelector('#qsField .items') && /No daily logs/.test(document.querySelector('#qsField .items').textContent), null, { timeout: 240000 });
  say(true, label + ': Daily Log opens, empty');
  await tap('#qsField [data-a=new]');
  await page.waitForSelector('#qsDlNotes', { state: 'visible' });
  // an earlier day first? no: today's, from typed notes
  await page.fill('#qsDlW_sky', 'Cloudy'); await page.fill('#qsDlW_high', '44'); await page.fill('#qsDlW_low', '31');
  await page.fill('#qsDlNotes', 'Acme Drywall 6 guys hanging L2\nRain stopped work 2 hrs\nDelivered rebar from Nucor 9am\nCity inspector passed footing');
  await tap('#qsField [data-a=draft]');
  await page.waitForFunction(() => document.querySelectorAll("#qsField .ln[data-k='manpower'] .lnrow").length === 1 &&
    document.querySelectorAll("#qsField .ln[data-k='delays'] .lnrow").length === 1, null, { timeout: 120000 });
  const drafted = await page.evaluate(() => ({
    company: document.querySelector("#qsField .ln[data-k='manpower'] [data-c=company]").value,
    workers: document.querySelector("#qsField .ln[data-k='manpower'] [data-c=workers]").value,
    cause: document.querySelector("#qsField .ln[data-k='delays'] [data-c=cause]").value,
    supplier: document.querySelector("#qsField .ln[data-k='deliveries'] [data-c=supplier]").value,
    insp: document.querySelector('#qsDlInsp').value }));
  say(drafted.company === 'Acme Drywall' && drafted.workers === '6' && drafted.cause === 'Weather' && drafted.supplier === 'Nucor' && /inspector/.test(drafted.insp),
      label + ': Draft from Notes sorts crews, delays, deliveries and inspections ' + JSON.stringify(drafted));
  // drafting again doesn't count the crew twice
  await tap('#qsField [data-a=draft]');
  await page.waitForTimeout(1500);
  say(await page.evaluate(() => document.querySelectorAll("#qsField .ln[data-k='manpower'] .lnrow").length) === 1, label + ': drafting again keeps one Acme crew');
  // a crew typed by hand, and a photo
  await tap("#qsField [data-add='manpower']");
  await page.fill("#qsField .ln[data-k='manpower'] .lnrow:last-child [data-c=company]", 'Bolt Electric');
  await page.fill("#qsField .ln[data-k='manpower'] .lnrow:last-child [data-c=workers]", '2');
  await page.setInputFiles('#qsField .pickph', photo);
  await page.waitForFunction(() => document.querySelectorAll('#qsField .media .ph').length === 1, null, { timeout: 20000 });
  await shot(page, label + '-daily-form.png');
  await tap('#qsField [data-a=save]');
  await page.waitForFunction(() => document.querySelector('#qsField .items .row'), null, { timeout: 240000 });
  const row = await page.evaluate(() => document.querySelector('#qsField .items .row').textContent);
  say(/8 workers, 64 man-hours/.test(row) && /2 hours lost/.test(row) && /1 photo/.test(row) && /Cloudy/.test(row) && /Draft/.test(row), label + ': the day saved in the PDF: ' + row.slice(0, 160));
  await shot(page, label + '-daily-list.png');
  // the PDF really holds it
  const inPdf = await page.evaluate(async () => {
    const d = window.PDFViewerApplication.pdfDocument;
    const a = await d.getAttachments();
    return Object.keys(a || {}).filter((k) => /quantisheet_daily|qs_media_/.test(k)).length;
  });
  say(inPdf >= 2, label + ': the daily log and its photo are inside the PDF (' + inPdf + ' embedded files)');
  // open it, its photo shows, submit
  await tap('#qsField [data-o="0"]');
  await page.waitForFunction(() => document.querySelectorAll('#qsField .thumbs.have img').length === 1, null, { timeout: 120000 });
  say(true, label + ': the day opens with its photo');
  await tap('#qsField [data-a=submit]');
  await page.waitForFunction(() => document.querySelector('#qsField .items .row') && /Submitted/.test(document.querySelector('#qsField .items .row').textContent), null, { timeout: 240000 });
  say(true, label + ': Save and Submit');
  await tap('#qsField [data-o="0"]');
  await page.waitForSelector('#qsField [data-a=reopen]');
  say(await page.evaluate(() => document.querySelector('#qsDlWork').disabled), label + ': a submitted day is locked');
  await tap('#qsField [data-a=reopen]');
  await page.waitForSelector('#qsField [data-a=save]', { timeout: 120000 });
  say(true, label + ': Reopen');
  // tomorrow: Same crew as last time
  await page.fill('#qsDlDate', '2099-01-05');
  await page.click('#qsField [data-a=back]');
  await page.waitForSelector('#qsField [data-a=new]');
  await page.evaluate(() => window.QSField.dayForm(null, {}));
  await page.waitForSelector('#qsDlDate');
  await page.fill('#qsDlDate', '2099-01-05');
  await tap('#qsField [data-a=crew]');
  await page.waitForFunction(() => document.querySelectorAll("#qsField .ln[data-k='manpower'] .lnrow").length === 2, null, { timeout: 120000 });
  say(true, label + ': Same crew as last time brings both crews');
  await tap('#qsField [data-a=save]');
  await page.waitForFunction(() => document.querySelectorAll('#qsField .items .row').length === 2, null, { timeout: 240000 });
  say(true, label + ': a second day');
  // reports
  for (const kind of ['pdf', 'xlsx']) {
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 240000 }), page.click('#qsField [data-x=' + kind + ']')]);
    const p = await dl.path();
    const head = fs.readFileSync(p).slice(0, 4).toString('latin1');
    say(dl.suggestedFilename() === 'Daily Log.' + kind && (kind === 'pdf' ? head === '%PDF' : head.startsWith('PK')), label + ': ' + dl.suggestedFilename() + ' downloads');
    await idle();
  }
  // Merge Another Copy: the office's copy (merge_made_up.py) joined in
  const other = path.join(require('os').tmpdir(), 'qs-merge-other.pdf');
  require('child_process').execFileSync('python3', [path.join(__dirname, 'merge_made_up.py'), PLAN, other]);
  await page.evaluate(() => window.QSField.daily());
  await page.waitForSelector('#qsField [data-a=merge]');
  await tap('#qsField [data-a=merge]');
  await page.waitForSelector('#qsField .oth', { state: 'attached' });
  await page.setInputFiles('#qsField .oth', other);
  await page.waitForFunction(() => /punch item\(s\) added/.test((document.querySelector('#qsField .res') || {}).textContent || ''), null, { timeout: 240000 });
  const merged = await page.textContent('#qsField .res');
  say(/1 punch item\(s\) added/.test(merged) && /1 daily log\(s\) added/.test(merged), label + ': Merge Another Copy brings in the other copy\'s punch item and day (' + merged.slice(0, 90) + ')');
  const after = await page.evaluate(async () => {
    const d = window.PDFViewerApplication.pdfDocument;
    const a = await (await d.getPage(1)).getAnnotations();
    return a.filter((x) => x.subtype === 'Text').map((x) => (x.contentsObj || {}).str || x.contents || '').join(' | ');
  });
  say(/Office copy: patch drywall/.test(after), label + ': its pin is on the drawing (' + after.slice(0, 80) + ')');
  await page.click('#qsField [data-a=close]');
  // a phone fits: no sideways scroll in the form
  if (phone) {
    await page.evaluate(() => window.QSField.dayForm(null, {}));
    await page.waitForSelector('#qsDlDate');
    const wide = await page.evaluate(() => { const b = document.querySelector('#qsField .bd'); return b.scrollWidth - b.clientWidth; });
    say(wide <= 2, label + ': the form fits the phone (no sideways scroll, ' + wide + ')');
    await shot(page, label + '-daily-phone.png');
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
