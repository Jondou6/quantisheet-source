// Bid Tools in QuantiSheet on the web (stage W4) - from the jobs test's setup.
// Jobs in QuantiSheet on the web (stage W2), tried in a real (headless)
// browser:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/jobs_run.js DIR
//
// A made-up job PDF carrying the desktop's own takeoff (measurement
// annotations and its scale file) is opened: the takeoff shows. A count
// is added here, a desktop count erased; Save Job downloads the PDF and
// it's read back (desktop measurements kept or taken out, this browser's
// takeoff inside as quantisheet_webmarks.json). The job is in the recent
// list after a reload and opens again with the same takeoff.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-jobs-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };

// a job as the desktop writes it: 1/4" scale, a 10 ft wall, a 100 sf
// slab and two door counts
async function deskJob() {
  const d = await PDFLib.PDFDocument.create();
  const page = d.addPage([612, 792]);
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  page.drawText('MADE-UP JOB  SCALE: 1/4" = 1\'-0"', { x: 72, y: 740, size: 12, font: f });
  const ctx = d.context, N = PDFLib.PDFName, S = (t) => PDFLib.PDFString.of(t);
  const annot = (o) => ctx.register(ctx.obj(o));
  const a1 = annot({ Type: 'Annot', Subtype: 'PolyLine', Rect: [70, 698, 254, 702],
                     Vertices: [72, 700, 252, 700], Subj: S('Takeoff:length:10.0:ft:Walls'), C: [1, 0, 0] });
  const a2 = annot({ Type: 'Annot', Subtype: 'Polygon', Rect: [72, 400, 252, 580],
                     Vertices: [72, 400, 252, 400, 252, 580, 72, 580], Subj: S('Takeoff:area:100.0:sq ft:Slab'), C: [0, 0, 1] });
  const a3 = annot({ Type: 'Annot', Subtype: 'Circle', Rect: [294, 294, 306, 306], Subj: S('Takeoff:count:1:ea:Doors') });
  const a4 = annot({ Type: 'Annot', Subtype: 'Circle', Rect: [394, 294, 406, 306], Subj: S('Takeoff:count:1:ea:Doors') });
  const a5 = annot({ Type: 'Annot', Subtype: 'Text', Rect: [500, 700, 520, 720], Contents: S('a note, not takeoff') });
  page.node.set(N.of('Annots'), ctx.obj([a1, a2, a3, a4, a5]));
  // the scale under the name jobs had before the rename (Chief found a real one)
  await d.attach(new TextEncoder().encode(JSON.stringify({ 0: { ppu: 18, unit: 'ft' } })), 'pdfstudio_scale.json',
                 { mimeType: 'application/json' });
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(8770);

(async () => {
  const JOB = WORK + '/Made-up Job J-1.pdf';
  fs.writeFileSync(JOB, await deskJob());
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 300)); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:8770/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto('http://127.0.0.1:8770/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', JOB);
  await page.waitForFunction(() => window.QSTakeoff && window.QSTakeoff.count() >= 4, null, { timeout: 20000 }).catch(() => {});
  // the takeoff as if measured here (the made-up desktop marks above are
  // not the desktop's full format, so they're replaced): a 10 ft wall and
  // a 100 sf slab at 1/4" = 1'-0"
  await page.evaluate(() => window.QSTakeoff.load({
    scales: [{ page: 0, all: false, ppu: 18, unit: 'ft', name: '1/4" = 1\'-0"' }],
    marks: [{ page: 0, type: 'length', group: 'Walls', pts: [[72, 650], [252, 650]] },
            { page: 0, type: 'area', group: 'Slab', pts: [[72, 200], [252, 200], [252, 380], [72, 380]] }] }));
  const mk = async (name, lines) => {
    const d = await PDFLib.PDFDocument.create(); const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
    const pg = d.addPage([612, 792]); let y = 740;
    for (const l of lines) { pg.drawText(l, { x: 50, y, size: 10, font: f }); y -= 14; }
    const p = WORK + '/' + name; fs.writeFileSync(p, Buffer.from(await d.save())); return p;
  };
  const SPEC = await mk('Made-up spec.pdf', ['SECTION 09 21 16 - GYPSUM BOARD ASSEMBLIES', 'PART 1 - GENERAL', '1.2 SUMMARY',
    'A. Section Includes:', '1. Interior gypsum board walls.', '2. Sound attenuation blankets.', 'PART 2 - PRODUCTS',
    '2.1 GYPSUM BOARD, GENERAL', 'END OF SECTION 09 21 16']);
  const QUOTE = await mk('Made-up quote.pdf', ['MADE-UP BUILDERS LLC', 'PROPOSAL', 'Walls   1 LS   $2,000.00', 'Total: $2,000.00',
    'Exclusions:', '- Permits and fees']);
  await page.waitForSelector('#qsWebBid', { timeout: 15000 }).catch(() => {});
  say(await page.isVisible('#qsWebBid'), 'the toolbar has Bid Tools');
  await page.click('#qsWebBid');
  await page.waitForSelector('#qsBid', { timeout: 5000 });
  // Spec checklist
  const [fc] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsBid [data-a=pick]')]);
  await fc.setFiles(SPEC);
  await page.waitForTimeout(300);
  await page.click('#qsBid [data-a=go]');
  await page.waitForFunction(() => /required items|didn.t work/.test(document.querySelector('#qsBid .msg').textContent), null, { timeout: 120000 }).catch(() => {});
  let msg = await page.textContent('#qsBid .msg');
  const items = await page.$$eval('#qsBid .body tr td:nth-child(2)', (t) => t.map((x) => x.textContent));
  say(/required items read from the spec book/.test(msg) && items.includes('Sound attenuation blankets'),
      'spec checklist: ' + msg);
  const sel = page.locator('#qsBid tr', { hasText: 'Sound attenuation blankets' }).locator('select.dec');
  await sel.selectOption('by a sub');
  await page.waitForFunction(() => /Kept in the job|didn.t work/.test(document.querySelector('#qsBid .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  say(/Kept in the job/.test(await page.textContent('#qsBid .msg')), 'a decision is kept in the job');
  // Leveling board
  await page.click('#qsBid .tabs [data-t=level]');
  await page.waitForTimeout(1500);
  await page.click('#qsBid [data-a=new]');
  await page.waitForSelector('#qsBid button.tr', { timeout: 30000 }).catch(() => {});
  const trades = await page.$$eval('#qsBid button.tr', (b) => b.map((x) => x.textContent));
  say(trades.length >= 1, 'trades offered from the takeoff: ' + JSON.stringify(trades));
  if (trades.length) {
    await page.click('#qsBid button.tr');
    await page.waitForFunction(() => document.querySelector('#qsBid table') || /didn.t work/.test(document.querySelector('#qsBid .msg').textContent), null, { timeout: 60000 }).catch(() => {});
    const [fq] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsBid [data-a=quote]')]);
    await fq.setFiles(QUOTE);
    await page.waitForFunction(() => /MADE-UP BUILDERS/.test(document.querySelector('#qsBid .body').textContent) || /didn.t work/.test(document.querySelector('#qsBid .msg').textContent), null, { timeout: 90000 }).catch(() => {});
    const bodyText = await page.textContent('#qsBid .body');
    say(/MADE-UP BUILDERS/.test(bodyText) && /permits/i.test(bodyText), 'a quote on the board, its exclusion in Gaps vs my takeoff: ' + await page.textContent('#qsBid .msg'));
  }
  // Pre-bid
  await page.click('#qsBid .tabs [data-t=prebid]');
  await page.waitForFunction(() => /Ready to lock|not reviewed|didn.t work/.test(document.querySelector('#qsBid .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  say(/Ready to lock|not reviewed/.test(await page.textContent('#qsBid .msg')), 'pre-bid check: ' + await page.textContent('#qsBid .msg'));
  // Revisions: a newer set with the wall drawn longer
  const NEWER = WORK + '/newer.pdf';
  { const d = await PDFLib.PDFDocument.load(fs.readFileSync(JOB)); const pg = d.getPage(0);
    pg.drawLine({ start: { x: 72, y: 600 }, end: { x: 400, y: 600 }, thickness: 3 });
    fs.writeFileSync(NEWER, Buffer.from(await d.save())); }
  await page.click('#qsBid .tabs [data-t=rev]');
  const [fr] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsBid [data-a=pick]')]);
  await fr.setFiles(NEWER);
  await page.waitForTimeout(300);
  await page.click('#qsBid [data-a=go]');
  await page.waitForFunction(() => /changed|didn.t work/.test(document.querySelector('#qsBid .msg').textContent), null, { timeout: 180000 }).catch(() => {});
  msg = await page.textContent('#qsBid .msg');
  say(/sheet.? changed/.test(msg), 'revision tracker runs in the browser: ' + msg);
  await page.click('#qsBid .tabs .x');
  // Save Job keeps the decision and the board
  const [dj] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }), page.click('#qsWebJob')]);
  const saved = fs.readFileSync(await dj.path());
  const sd = await PDFLib.PDFDocument.load(saved);
  const ef = sd.catalog.lookup(PDFLib.PDFName.of('Names')).lookup(PDFLib.PDFName.of('EmbeddedFiles')).lookup(PDFLib.PDFName.of('Names'));
  const names = []; for (let i = 0; i + 1 < ef.size(); i += 2) names.push(ef.lookup(i).decodeText());
  say(names.includes('quantisheet_specgap.json') && names.some((n) => /bidday|bid/i.test(n)), 'Save Job keeps the decision and the board: ' + JSON.stringify(names));
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.slice(0, 3).join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log('files in', WORK);
  console.log(bad ? bad + ' failed' : 'all ok');
  if (process.env.QS_TRACE) {
    // the app modules the engine loaded (the web build ships only these)
    const mods = await page.evaluate(async () => (window.QSPy && window.QSPy.loaded())
      ? (await window.QSPy.ready()).runPython("import sys\n'\\n'.join(sorted(m for m in sys.modules if m == 'app' or m.startswith('app.')))") : '');
    fs.appendFileSync(process.env.QS_TRACE, mods + '\n');
  }
  await browser.close(); srv.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.stack); process.exit(1); });
