// Earthwork From Traced Grades on QuantiSheet on the web (Estimate > More
// tools > Civil), in a real (headless) browser with the real Python engine:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/grades_run.js DIR
//
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-grades-test-'));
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
const PORT = 8786, URL = 'http://127.0.0.1:' + PORT + '/';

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



// a site sheet as the desktop saves it: EG contours 800-804, FG 802,
// a Site Boundary (made by the desktop's own takeoff code)
function sitePdf() {
  const out = WORK + '/Made-up Site.pdf';
  require('child_process').execFileSync('python3', ['-c', [
    'import sys, fitz',
    'sys.path.insert(0, sys.argv[2])',
    'from app import annotate, webmarks',
    'P = 1.8',
    'f = lambda x, y: [x * P + 50, y * P + 50]',
    'm = [{"page": 0, "type": "length", "pts": [f(x, 0), f(x, 200)], "group": "EG %g" % (800 + x / 50)} for x in range(0, 201, 50)]',
    'm += [{"page": 0, "type": "length", "pts": [f(0, y), f(200, y)], "group": "FG 802"} for y in (0, 200)]',
    'm.append({"page": 0, "type": "area", "pts": [f(0, 0), f(200, 0), f(200, 200), f(0, 200)], "group": "Site Boundary"})',
    'd = fitz.open(); d.new_page(width=1224, height=792)',
    'b, s = webmarks.build(d, {"v": 1, "scales": [{"page": 0, "ppu": P, "unit": "ft"}], "marks": m})',
    '[annotate.apply_op(d, annotate.new_op(k, p, **q), fresh=True) for p, k, q in b]',
    'd.save(sys.argv[1])'].join('\n'), out, path.join(__dirname, '..', '..')]);
  return out;
}

const dlgText = (page) => page.evaluate(() => { const b = document.querySelector('#qsCalc');
  return b ? b.textContent + ' ' + Array.from(b.querySelectorAll('textarea')).map((t) => t.value).join(' ') : ''; });

(async () => {
  const FILE = sitePdf();
  const browser = await chromium.launch();
  for (const [name, opts] of [['desktop', { viewport: { width: 1366, height: 860 }, acceptDownloads: true }],
    ['phone', Object.assign({}, devices['iPhone 13'], { acceptDownloads: true })]]) {
    const full = name === 'desktop';
    const { ctx, page, errs } = await open(browser, opts, FILE, 1);
    if (full) {
      await page.click('#qsWebEstimate');
      await page.waitForSelector('#qsEst [data-x=more]', { timeout: 120000 });
      const has = await page.$$eval('#qsEst [data-x=more] option[value=grades]', (o) => o.length);
      say(has === 1, name + ': Estimate > More tools > Civil has Earthwork From Traced Grades');
      await page.selectOption('#qsEst [data-x=more]', 'grades');
    } else {
      await page.evaluate(() => window.QSPy.ensure(['numpy']).then(() => window.QSCalc.openDialog('grades')));
    }
    await page.waitForFunction(() => Array.from(document.querySelectorAll('#qsCalc textarea')).some((t) => /Cut:|Trace/.test(t.value)), null, { timeout: 300000 });
    const t = await dlgText(page);
    const cut = (t.match(/Cut: ([\d,.]+) cy/) || [])[1], fill = (t.match(/Fill: ([\d,.]+) cy/) || [])[1];
    say(Math.abs(parseFloat(cut) - 740.7) < 30 && Math.abs(parseFloat(fill) - 740.7) < 30,
        name + ': cut and fill worked out from the traced grades (' + cut + ' / ' + fill + ' cy)');
    if (!full) {
      const m = await page.evaluate(() => { const b = document.querySelector('#qsCalc .box').getBoundingClientRect();
        return { full: b.left <= 0.5 && b.right >= innerWidth - 0.5, side: document.documentElement.scrollWidth - innerWidth }; });
      say(m.full && m.side <= 1, name + ': the window fills the phone ' + JSON.stringify(m));
    }
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }).catch(() => null),
      page.click('#qsCalc .rows button:has-text("Save Cut/Fill Map")')]);
    say(dl && /\.pdf$/i.test(dl.suggestedFilename()) && fs.statSync(await dl.path()).size > 2000,
        name + ': Save Cut/Fill Map downloads the sheet with the map (' + (dl ? dl.suggestedFilename() : 'none') + ')');
    if (full) {
      await page.click('#qsCalc .rows button:text-is("Add to Estimate")');
      await page.waitForFunction(() => Array.from(document.querySelectorAll('#qsCalc textarea')).some((t) => /Added \d+ lines/.test(t.value)), null, { timeout: 60000 }).catch(() => {});
      say(/Added \d+ lines/.test(await dlgText(page)), name + ': Add to Estimate adds the cut and fill lines');
    }
    say(errs.filter((e) => !/404/.test(e)).length === 0, name + ': no errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
