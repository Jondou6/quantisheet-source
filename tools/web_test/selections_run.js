// Client Selections on QuantiSheet on the web (the tools on the first
// screen, no PDF needed): a job, the kitchen starter list, an allowance, an
// option with a picture, picking it, the client's approval, the over/under,
// and the client sheet PDF, on a computer and an iPhone.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/selections_run.js DIR
//
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-sel-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
let nextPrompt = null, promptAnswers = [];
const PORT = 8791, URL = 'http://127.0.0.1:' + PORT + '/';

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

const pages = (page) => page.evaluate(() => window.PDFViewerApplication.pagesCount);
const msg = (page) => page.evaluate(() => (document.querySelector('#qsPdf .msg') || {}).textContent || '');
async function shows(page, re, ms) {
  await page.waitForFunction((src) => {
    const m = document.querySelector('#qsPdf .msg'), b = document.querySelector('#qsPdf .body');
    return new RegExp(src).test(((m && m.textContent) || '') + ' ' + ((b && b.textContent) || ''));
  }, re.source, { timeout: ms || 180000 });
}

async function open(browser, opts, file, n) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('dialog', (d) => {
    if (d.type() !== 'prompt') return d.accept();
    const a = promptAnswers.length ? promptAnswers.shift() : nextPrompt;
    nextPrompt = null;
    return d.accept(a != null ? a : (d.defaultValue() || 'Made-up'));
  });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), n, { timeout: 30000 });
  await page.waitForTimeout(800);
  return { ctx, page, errs };
}




const W = '#qsCalc';
const rowsText = (page) => page.textContent(W + ' .rows').catch(() => '');
const waitRows = (page, src) => page.waitForFunction((s) => new RegExp(s).test((document.querySelector('#qsCalc .rows') || {}).textContent || ''), src, { timeout: 60000 });

// a small red picture (64 x 48 PNG)
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAEAAAAAwCAIAAAAuKetIAAAACXBIWXMAAA7EAAAOxAGVKw4bAAAAY0lEQVR4nO3PQQkAMAzAwMqpfxWTNRF7HINABFzm7H7dcEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAUNaEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAWPXY+gIMS2lVboAAAAAElFTkSuQmCC', 'base64');

async function answer(page, press, value, select) {
  await page.waitForSelector(W + ' .ask', { timeout: 60000 });
  if (select != null) await page.selectOption(W + ' .ask select', String(select));
  else if (value != null) await page.fill(W + ' .ask input', value);
  await press(W + ' .ask button.go');
  await page.waitForSelector(W + ' .ask', { state: 'detached', timeout: 60000 }).catch(() => {});
}

async function run(page, tag, tap) {
  const press = (s) => (tap ? page.tap(s) : page.click(s));
  const btn = (t) => W + ' .rows button:text-is("' + t + '")';
  const box = (name) => page.locator('#qsCalc .rows').locator('xpath=.//*[starts-with(normalize-space(text()), "' + name + ':")]/following::input[1]').first();
  const fill = async (name, v) => { const el = box(name); await el.fill(v); await el.dispatchEvent('change'); await page.waitForTimeout(200); };
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await press('#qsWebServiceBig');
  await page.waitForSelector(W + ' .rows.svc button[data-tool=selections]', { timeout: 120000 });
  say(true, tag + ': Client Selections is in the tools on the first screen (no PDF needed)');
  await press(W + ' .rows.svc button[data-tool=selections]');
  await waitRows(page, 'New Job');
  await press(btn('New Job…'));
  await answer(page, press, 'Smith Kitchen');
  await waitRows(page, 'Made Smith Kitchen');
  await press(btn('Starter List…'));
  await answer(page, press, null, 0);
  await answer(page, press, 'Kitchen');
  await waitRows(page, 'Added 9 items');
  let t = await rowsText(page);
  say(/SEL-009/.test(t) && /Faucet/.test(t), tag + ': the kitchen starter list is in (9 items)');
  const pick = async (name) => { const r = page.locator(W + ' .rows .tbl :text-is("' + name + '")').first(); await r.click(); await page.waitForTimeout(300); };
  await pick('Faucet');
  await press(btn('Change…'));
  await waitRows(page, 'Allowance \\(\\$\\)');
  await fill('Allowance ($)', '350');
  await press(btn('Save'));
  await waitRows(page, '\\$350\\.00');
  await pick('Faucet');
  await press(btn('Options…'));
  await waitRows(page, 'Add Option');
  await press(btn('Add Option…'));
  await waitRows(page, 'Price each');
  await fill('Option', 'Delta Trinsic');
  await fill('Price each ($)', '489');
  await press(btn('Add Picture…'));
  await page.waitForSelector(W + ' .ask input[type=file]', { timeout: 60000 });
  await page.setInputFiles(W + ' .ask input[type=file]', { name: 'faucet.png', mimeType: 'image/png', buffer: PNG });
  await press(W + ' .ask button.go');
  await waitRows(page, 'Picture: added');
  say(true, tag + ': a picture was added to the option');
  await press(btn('Save'));
  await waitRows(page, 'Added Delta Trinsic');
  await pick('Delta Trinsic');
  await press(btn('Pick This One'));
  await waitRows(page, 'Picked Delta Trinsic');
  await press(btn('Close'));
  await waitRows(page, '\\+\\$139\\.00');
  say(true, tag + ': picked, $139.00 over the allowance');
  await pick('Faucet');
  await press(btn('Client Approved…'));
  await answer(page, press, 'Pat Smith');
  await waitRows(page, 'approved by Pat Smith');
  t = await rowsText(page);
  say(/Approved/.test(t) && /net \+\$139\.00/.test(t), tag + ': the client approved it; the job is $139.00 over');
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }).catch(() => null),
    press(btn('Save Client Sheet PDF…'))]);
  say(dl && /selections\.pdf$/.test(dl.suggestedFilename()) && fs.statSync(await dl.path()).size > 2500,
      tag + ': the client sheet downloads (' + (dl ? dl.suggestedFilename() : 'none') + ')');
}

(async () => {
  const browser = await chromium.launch();
  for (const [tag, opts, tap] of [['desktop', { viewport: { width: 1366, height: 860 }, acceptDownloads: true }, false],
    ['iPhone', Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }), true]]) {
    const ctx = await browser.newContext(opts);
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    page.on('console', (m) => { if (m.type() === 'error' && !/404|favicon/.test(m.text())) errs.push(m.text().slice(0, 300)); });
    await page.goto(URL);
    await run(page, tag, tap);
    if (tap) {
      const m = await page.evaluate(() => { const b = document.querySelector('#qsCalc .box').getBoundingClientRect();
        return { full: b.left <= 0.5 && b.right >= innerWidth - 0.5, side: document.documentElement.scrollWidth - innerWidth }; });
      say(m.full && m.side <= 1, tag + ': the window fills the phone ' + JSON.stringify(m));
    }
    say(errs.length === 0, tag + ': no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
