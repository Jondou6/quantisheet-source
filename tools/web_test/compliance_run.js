// Batch Compliance & Redaction on QuantiSheet on the web (web-compliance.js),
// in a real (headless) browser: at desktop size with a mouse (from Find &
// Redact), as an iPhone by touch (More > Batch Redact) and as an iPad by
// touch (Find & Redact on the rail):
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/compliance_run.js DIR [SHOTS_DIR]
//
// Needs the PDF engine in the build (the Pyodide files) and Python with
// PyMuPDF to make the made-up PDFs and to read the downloaded zip (pypdf too,
// if present: it shares no code with PyMuPDF or PDF.js). Each line printed is
// one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { execFileSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-compliance-test-'));
const PY = process.env.QS_PYTHON || 'python3';
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const missing = [];
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

// made-up personnel files (nothing real): two text PDFs and one scan
const MAKE = String.raw`
import sys
import pymupdf as fitz
w = sys.argv[1]
for i, name in enumerate(["Made-up File 1.pdf", "Made-up File 2.pdf"]):
    d = fitz.open()
    for j in range(2):
        p = d.new_page(width=612, height=792)
        p.insert_text((72, 100), "Employee Jane Smithers SSN 123-45-678%d" % i, fontsize=12)
        p.insert_text((72, 130), "Card 4111 1111 1111 1111 on file", fontsize=12)
        p.insert_text((72, 160), "Riverbend Library page %d stays" % (j + 1), fontsize=12)
    d.set_metadata({"title": "Smithers personnel file"})
    d.save(w + "/" + name)
d = fitz.open()
p = d.new_page()
pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), False)
pix.clear_with(190)
p.insert_image(fitz.Rect(72, 72, 300, 300), pixmap=pix)
d.save(w + "/Made-up Scan.pdf")
`;
// what is in the downloaded zip, read with PyMuPDF and pypdf
const READ = String.raw`
import sys, json, zipfile, io
import pymupdf as fitz
z = zipfile.ZipFile(sys.argv[1])
out = {"names": sorted(z.namelist()), "files": {}}
for n in z.namelist():
    if not n.endswith(".pdf"):
        continue
    raw = z.read(n)
    d = fitz.open("pdf", raw)
    f = {"mupdf": "".join(pg.get_text() for pg in d), "title": (d.metadata or {}).get("title", ""),
         "raw": [w for w in ("Smithers", "123-45-678", "4111") if w.encode() in raw]}
    try:
        from pypdf import PdfReader
        f["pypdf"] = "".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(raw)).pages)
    except ImportError:
        pass
    out["files"][n] = f
m = json.loads(z.read("Redacted/manifest.json"))
out["summary"] = m["summary"]
out["manifest_text"] = json.dumps(m)
print(json.dumps(out))
`;
const read = (p) => JSON.parse(execFileSync(PY, ['-c', READ, p]).toString());

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { missing.push(u); r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
const URL0 = () => `http://127.0.0.1:${srv.address().port}/`;

async function open(ctx, file) {
  const page = await ctx.newPage();
  const errs = [], asked = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  // a missing file is checked by name below (the website's own /img/mark.png
  // isn't in the build)
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('request', (q) => { const u = q.url();
    if (!u.startsWith(URL0()) && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto(URL0());
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', file);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount > 0 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(600);
  return { page, errs, asked };
}
const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name) }); };

// pick the PDFs, set the options, run; the zip downloaded, or null
async function runBatch(page, files, touch, setup) {
  const [fc] = await Promise.all([page.waitForEvent('filechooser'),
    touch ? page.tap('#qsCompliance [data-a=pick]') : page.click('#qsCompliance [data-a=pick]')]);
  await fc.setFiles(files);
  await page.fill('#qsCbWords', 'Smithers');
  if (setup) await setup(page);
  const dl = page.waitForEvent('download', { timeout: 180000 }).catch(() => null);
  if (touch) await page.tap('#qsCompliance [data-a=run]'); else await page.click('#qsCompliance [data-a=run]');
  const got = await dl;
  await page.waitForFunction(() => !document.querySelector('#qsCompliance [data-a=run]').disabled, null, { timeout: 180000 });
  const msg = await page.textContent('#qsCompliance [data-a=msg]');
  if (!got) return { file: null, msg };
  const file = path.join(WORK, 'got-' + Date.now() + '.zip');
  fs.writeFileSync(file, fs.readFileSync(await got.path()));
  return { file, msg, name: got.suggestedFilename() };
}

function checkZip(file, label, expectProven) {
  const r = read(file);
  say(r.names.includes('Redacted/compliance_manifest.pdf') && r.names.includes('Redacted/manifest.json'),
      label + ': the zip has the report and the manifest: ' + r.names.join(', '));
  for (const [n, f] of Object.entries(r.files)) {
    if (/compliance_manifest/.test(n)) {
      say(!/Smithers/.test(f.mupdf), label + ': the report never names the redacted word');
      continue;
    }
    if (/NOT PROVEN/.test(n)) continue;
    for (const reader of ['mupdf', 'pypdf']) {
      if (!(reader in f)) continue;
      const t = f[reader].replace(/\s+/g, '');
      say(!/Smithers|123-45-678|4111/.test(t), label + ': ' + n + ': ' + reader + ' finds no redacted word');
    }
    say(!f.raw.length && !/Smithers/.test(f.title), label + ': ' + n + ': nothing left in the raw file or its title');
    say(/RiverbendLibrary/.test(f.mupdf.replace(/\s+/g, '')), label + ': ' + n + ': the rest of the page is still text');
  }
  say(!/Smithers/.test(r.manifest_text), label + ': manifest.json never names the redacted word');
  say(r.summary.proven === expectProven, label + ': ' + r.summary.proven + ' file(s) proven, as expected');
  return r;
}

(async () => {
  execFileSync(PY, ['-c', MAKE, WORK]);
  const F1 = path.join(WORK, 'Made-up File 1.pdf'), F2 = path.join(WORK, 'Made-up File 2.pdf'),
    SCAN = path.join(WORK, 'Made-up Scan.pdf');
  const browser = await chromium.launch();

  // ---- 1) desktop, from Find & Redact ------------------------------------
  {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
    const { page, errs, asked } = await open(ctx, F1);
    if (!(await page.isVisible('#qsEditBar'))) await page.click('#qsWebEdit');
    await page.click('#qsEditFindRedact');
    await page.waitForSelector('#qsRedact:not([hidden]) [data-a=batch]');
    await page.click('#qsRedact [data-a=batch]');
    await page.waitForSelector('#qsCompliance');
    say(await page.isHidden('#qsRedact'), 'desktop: Many PDFs at once closes Search & Redact and opens the batch window');
    await shot(page, 'desktop-1-window.png');
    const got = await runBatch(page, [F1, F2, SCAN], false, async (p) => {
      await p.check('#qsCompliance [data-k=bates]');
      await p.fill('#qsCompliance [data-v=prefix]', 'WEB');
      await p.check('#qsCompliance [data-k=retain]');
      await p.selectOption('#qsCompliance [data-v=pos]', 'top-right');
      await p.fill('#qsCbOperator', 'Made-up Operator');
    });
    say(!!got.file && got.name === 'Redacted PDFs.zip', 'desktop: Redacted PDFs.zip downloaded (' + got.msg + ')');
    say(/2 of 3 proven/.test(got.msg), 'desktop: the scan is named not proven, the others proven');
    await shot(page, 'desktop-2-done.png');
    if (got.file) {
      const r = checkZip(got.file, 'desktop', 2);
      const f1 = r.files['Redacted/Made-up File 1.pdf'] || {};
      say(/WEB000001/.test(f1.mupdf || '') && /Retain until \d{4}-\d{2}-\d{2}/.test(f1.mupdf || ''),
          'desktop: Bates numbers and the retention stamp are on the pages');
      say(/"operator": "Made-up Operator"/.test(r.manifest_text) && /"stamp_position": "top-right"/.test(r.manifest_text),
          'desktop: the operator and the stamp position are in the manifest');
      say(r.names.includes('NOT PROVEN (do not send)/Made-up Scan.pdf') &&
          !r.names.includes('Redacted/Made-up Scan.pdf'),
          'desktop: the scan is kept apart in its own folder, not in Redacted/');
    }
    const rows = await page.$$eval('#qsCompliance ul.res li', (l) => l.map((x) => x.textContent));
    say(rows.length === 3 && rows.some((t) => /NOT PROVEN Made-up Scan/.test(t) && /OCR/.test(t)),
        'desktop: each file is listed with its result and why');
    // nothing to redact: refused before anything runs
    await page.fill('#qsCbWords', '');
    for (const k of ['SSNs', 'Credit card numbers']) await page.uncheck(`#qsCompliance [data-k="p:${k}"]`);
    await page.click('#qsCompliance [data-a=run]');
    say(/Tick a pattern/.test(await page.textContent('#qsCompliance [data-a=msg]')), 'desktop: with nothing to redact it asks first');
    say(!asked.length, 'desktop: nothing was sent anywhere ' + asked.slice(0, 3).join(' '));
    say(!errs.length, 'desktop: no page errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  // ---- 2) iPhone, More > Batch Redact, by touch --------------------------
  {
    const ctx = await browser.newContext(Object.assign({}, devices['iPhone 13'], { acceptDownloads: true },
      SHOTS ? {} : { deviceScaleFactor: 1 }));
    const { page, errs } = await open(ctx, F1);
    await page.tap('#qsMoreBtn');
    await page.waitForSelector('#qsMore [data-qs-compliance]', { state: 'visible', timeout: 10000 });
    await shot(page, 'iphone-1-more.png');
    await page.tap('#qsMore [data-qs-compliance]');
    await page.waitForSelector('#qsCompliance');
    const sheet = await page.evaluate(() => {
      const r = document.querySelector('#qsCompliance .box').getBoundingClientRect();
      const small = [...document.querySelectorAll('#qsCompliance button:not([hidden]), #qsCompliance input:not([hidden]), #qsCompliance textarea')]
        .filter((x) => x.offsetParent && x.getBoundingClientRect().height < 22).map((x) => x.dataset.a || x.dataset.k || x.dataset.v || x.id);
      return { bottom: Math.round(innerHeight - r.bottom), full: r.width >= innerWidth - 1, small };
    });
    say(sheet.bottom === 0 && sheet.full && !sheet.small.length,
        'iPhone: the batch window is a full-width sheet, every control finger-sized: ' + JSON.stringify(sheet));
    await shot(page, 'iphone-2-window.png');
    const got = await runBatch(page, [F1, F2], true, async (p) => {
      await p.tap('#qsCompliance [data-k=bates]');
    });
    say(!!got.file && /Every file is proven \(2\)/.test(got.msg), 'iPhone: both files proven, zip downloaded (' + got.msg + ')');
    if (got.file) checkZip(got.file, 'iPhone', 2);
    await shot(page, 'iphone-3-done.png');
    say(!errs.length, 'iPhone: no page errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  // ---- 3) iPad, Find & Redact on the rail, by touch ----------------------
  {
    const ctx = await browser.newContext(Object.assign({}, devices['iPad Pro 11 landscape'], { acceptDownloads: true },
      SHOTS ? {} : { deviceScaleFactor: 1 }));
    const { page, errs } = await open(ctx, F1);
    if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await page.tap('#qsWebEdit');
    await page.waitForTimeout(300);
    await page.tap('#qsEditFindRedact');
    await page.waitForSelector('#qsRedact:not([hidden]) [data-a=batch]');
    const b = await (await page.$('#qsRedact [data-a=batch]')).boundingBox();
    say(b && b.height >= 44, 'iPad: Many PDFs at once is finger-sized');
    await page.tap('#qsRedact [data-a=batch]');
    await page.waitForSelector('#qsCompliance');
    const got = await runBatch(page, [F1, F2], true);
    say(!!got.file && /Every file is proven/.test(got.msg), 'iPad: proven and downloaded (' + got.msg + ')');
    if (got.file) checkZip(got.file, 'iPad', 2);
    await shot(page, 'ipad-1-done.png');
    say(!errs.length, 'iPad: no page errors ' + errs.slice(0, 3).join(' | '));
    await ctx.close();
  }

  await browser.close();
  srv.close();
  const lost = [...new Set(missing)].filter((u) => u !== '/img/mark.png');
  say(!lost.length, 'every file the page asked for is in the build ' + lost.join(' '));
  console.log(bad ? bad + ' check(s) failed' : 'all checks passed');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
