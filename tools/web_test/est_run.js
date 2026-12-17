// Estimate in QuantiSheet on the web (stage W3) - from the jobs test's setup.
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
}).listen(8769);

(async () => {
  const JOB = WORK + '/Made-up Job J-1.pdf';
  fs.writeFileSync(JOB, await deskJob());
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 300)); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:8769/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto('http://127.0.0.1:8769/');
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
  say(await page.isVisible('#qsWebEstimate'), 'the toolbar has Estimate');
  const t0 = Date.now();
  await page.click('#qsWebEstimate');
  await page.waitForFunction(() => { const m = document.querySelector('#qsEst .msg'); return m && /Same code|Nothing to price|didn.t work/.test(m.textContent); },
    null, { timeout: 120000 }).catch(() => {});
  const msg = await page.textContent('#qsEst .msg');
  const rows = await page.$$eval('#qsEst tbody tr', (trs) => trs.map((t) => [...t.children].map((c) => c.textContent.trim())));
  say(/Same code/.test(msg), 'the estimate is worked out in the browser (' + ((Date.now() - t0) / 1000).toFixed(1) + ' s): ' + msg);
  say(rows.some((r) => r[1].startsWith('Walls') && r[3] === '10') && rows.some((r) => r[1].startsWith('Slab') && r[3] === '100'),
      'its items are the takeoff: ' + JSON.stringify(rows.map((r) => r.slice(1, 5))));
  // price the walls: $12.50 / ft
  const inp = page.locator('#qsEst tbody tr', { hasText: 'Walls' }).locator('input[type=number]');
  await inp.fill('12.50'); await inp.dispatchEvent('change');
  await page.waitForFunction(() => /Price saved|didn.t work/.test(document.querySelector('#qsEst .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  const tot = await page.textContent('#qsEst .tot');
  const msg2 = await page.textContent('#qsEst .msg');
  say(/Price saved/.test(msg2) && tot.replace(/[^0-9.]/g, '') === '125.00', 'a unit cost prices the walls: total ' + tot + ' (' + msg2 + ')');
  // exports. With no company saved, Proposal opens Create Proposal at Your
  // Company instead of downloading (buyer test, Dec 16); then it downloads
  await page.click('#qsEst [data-x=proposal]');
  const askedCo = await page.waitForSelector('#qsCalc[data-dialog=proposal]', { timeout: 60000 }).then(() => true, () => false);
  say(askedCo, 'Proposal with no company saved opens Create Proposal first');
  await page.evaluate(() => { const c = document.getElementById('qsCalc'); if (c) c.remove(); });
  await page.evaluate(() => window.QSPy.call('company_set', { company: { name: 'Made-up Builders' } }));
  for (const [k, suffix] of [['estimate', ' - Estimate.xlsx'], ['assemblies', ' - Assemblies.xlsx'], ['proposal', ' - Proposal.pdf']]) {
    const dl = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), page.click('#qsEst [data-x=' + k + ']')])
      .then((x) => x[0]).catch(() => null);
    const ok = dl && dl.suggestedFilename() === 'Made-up Job J-1' + suffix && fs.statSync(await dl.path()).size > 1000;
    say(ok, k + ' file: ' + (dl ? dl.suggestedFilename() : 'none') + ' - ' + await page.textContent('#qsEst .msg'));
  }
  // an added line: 2 dumpsters at $450 (subcontract)
  await page.fill('#qsEst .add [name=desc]', 'Dumpster');
  await page.fill('#qsEst .add [name=qty]', '2');
  await page.fill('#qsEst .add [name=unit]', 'ea');
  await page.fill('#qsEst .add [name=cost]', '450');
  say(!(await page.$('#qsEst [data-x=civilest]')), 'no Civil Estimating export on the web (desktop only, Jon Dec 2)');
  await page.click('#qsEst [data-x=addline]');
  await page.waitForFunction(() => /Line added|didn.t work/.test(document.querySelector('#qsEst .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  const tot3 = await page.textContent('#qsEst .tot');
  say(tot3.replace(/[^0-9.]/g, '') === '1025.00', 'an added line goes on the estimate: total ' + tot3 + ' (' + await page.textContent('#qsEst .msg') + ')');
  // overhead and profit: 10% + 10% by default; set 20% overhead, 0 profit
  await page.waitForFunction(() => /1,240\.25/.test(document.querySelector('#qsEst .bid').textContent), null, { timeout: 30000 }).catch(() => {});
  const bid0 = await page.textContent('#qsEst .bid');
  await page.click('#qsEst [data-x=settings]');
  await page.waitForSelector('#qsEst .set [name=overhead]', { timeout: 30000 });
  await page.fill('#qsEst .set [name=overhead]', '20');
  await page.fill('#qsEst .set [name=profit]', '0');
  await page.fill('#qsEst .set [name=client]', 'Made-up Owner LLC');
  await page.click('#qsEst .sbar button:first-child');
  await page.waitForFunction(() => /Markups and proposal details saved|didn.t work/.test(document.querySelector('#qsEst .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  await page.waitForFunction(() => /20% overhead, 0% profit/.test(document.querySelector('#qsEst .bid').textContent), null, { timeout: 30000 }).catch(() => {});
  const bid1 = await page.textContent('#qsEst .bid') + ' [' + await page.textContent('#qsEst .msg') + ']';
  say(/20% overhead, 0% profit: \$1,230\.00/.test(bid1) && bid1 !== bid0, 'overhead and profit set on the web price the bid: ' + bid0 + ' -> ' + bid1);
  // delete the added line again
  await page.click('#qsEst tbody tr:has-text("Dumpster") .x');
  await page.waitForFunction(() => /Line deleted|didn.t work/.test(document.querySelector('#qsEst .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  say((await page.textContent('#qsEst .tot')).replace(/[^0-9.]/g, '') === '125.00', 'an added line can be deleted');
  await page.click('#qsEst [data-x=close]');
  // the price is inside the job: Save Job, read the estimate file back
  const [dj] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }), page.click('#qsWebJob')]);
  const saved = fs.readFileSync(await dj.path());
  fs.writeFileSync(WORK + '/saved.pdf', saved);
  const d = await PDFLib.PDFDocument.load(saved);
  const ef = d.catalog.lookup(PDFLib.PDFName.of('Names')).lookup(PDFLib.PDFName.of('EmbeddedFiles')).lookup(PDFLib.PDFName.of('Names'));
  const names = []; for (let i = 0; i + 1 < ef.size(); i += 2) names.push(ef.lookup(i).decodeText());
  say(names.some((n) => /estimate|price/i.test(n)), 'Save Job keeps the price inside the job: ' + JSON.stringify(names));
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
