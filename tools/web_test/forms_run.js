// Custom Forms on QuantiSheet on the web (the tools on the first screen,
// no PDF needed): the ready-made forms, filling one in with a calculation,
// submitting it and saving its PDF, on a computer and an iPhone.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/forms_run.js DIR
//
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-forms-test-'));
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
const PORT = 8787, URL = 'http://127.0.0.1:' + PORT + '/';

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
const field = (page, ph) => page.locator(W + ' .rows input[placeholder="' + ph + '"]').first();

async function run(page, tag, tap) {
  const press = (s) => (tap ? page.tap(s) : page.click(s));
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await press('#qsWebServiceBig');
  await page.waitForSelector(W + ' .rows.svc button[data-tool=fieldforms]', { timeout: 120000 });
  say(true, tag + ': Custom Forms is in the tools on the first screen (no PDF needed)');
  await press(W + ' .rows.svc button[data-tool=fieldforms]');
  await page.waitForFunction(() => /Fill In New/.test((document.querySelector('#qsCalc .rows') || {}).textContent || ''), null, { timeout: 60000 });
  const opts = await page.$$eval(W + ' .rows select option', (o) => o.map((x) => x.textContent));
  say(['Concrete Pour Log', 'Toolbox Talk', 'Equipment Inspection', 'Hot Work Permit'].every((n) => opts.includes(n)),
      tag + ': the ready-made forms are there');
  await press(W + ' .rows button:text-is("Fill In New")');
  await page.waitForFunction(() => /Pour location/.test((document.querySelector('#qsCalc .rows') || {}).textContent || ''), null, { timeout: 60000 });
  // a field by its label (the row starts with it)
  const box = (name) => page.locator('#qsCalc .rows').locator('xpath=.//*[starts-with(normalize-space(text()), "' + name + ':") or starts-with(normalize-space(text()), "' + name + ' *:")]/following::input[1]').first();
  const fill = async (name, v) => { const el = box(name); await el.fill(v); await el.dispatchEvent('change'); await page.waitForTimeout(300); };
  if (!(await box('Trucks').count())) { say(false, tag + ': no Trucks field: ' + (await page.textContent(W + ' .rows')).slice(0, 300)); return; }
  await fill('Pour location', 'Grid B-4 slab');
  await fill('Trucks', '9');
  await fill('Yards per truck', '10');
  const total = await box('Total yards').inputValue();
  say(total === '90', tag + ': Total yards works itself out (' + total + ')');
  await fill('Superintendent', 'Pat Lee');
  await press(W + ' .rows button:text-is("Submit")');
  await page.waitForFunction(() => /CF-0001/.test((document.querySelector('#qsCalc .rows') || {}).textContent || ''), null, { timeout: 60000 }).catch(() => {});
  const listed = await page.textContent(W + ' .rows').catch(() => '');
  say(/CF-0001/.test(listed) && /Submitted/.test(listed), tag + ': submitted, CF-0001 is in the list');
  const row = page.locator(W + ' .rows .tbl :text("CF-0001")').first();
  if (await row.count()) { await row.click(); await page.waitForTimeout(300); }
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }).catch(() => null),
    press(W + ' .rows button:text-is("Save PDF…")')]);
  say(dl && /CF-0001\.pdf$/.test(dl.suggestedFilename()) && fs.statSync(await dl.path()).size > 1500,
      tag + ': Save PDF downloads it (' + (dl ? dl.suggestedFilename() : 'none') + ')');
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
