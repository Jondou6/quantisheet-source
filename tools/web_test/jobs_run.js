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
  // a typical count set on a computer (Set Typical Count: this door stands for 3)
  const a3 = annot({ Type: 'Annot', Subtype: 'Circle', Rect: [294, 294, 306, 306], Subj: S('Takeoff:count:1:ea:Doors'), PSMult: 3 });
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
}).listen(8768);

(async () => {
  const JOB = WORK + '/Made-up Job J-1.pdf';
  fs.writeFileSync(JOB, await deskJob());
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:8768/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto('http://127.0.0.1:8768/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', JOB);
  await page.waitForFunction(() => window.QSTakeoff && window.QSTakeoff.count() >= 4, null, { timeout: 20000 })
    .catch(() => {});
  const got = await page.evaluate(() => ({ n: window.QSTakeoff.count(), totals: window.QSTakeoff.totals(),
                                           open: window.QSJobs.lastOpen }));
  const tot = JSON.stringify(got.totals);
  say(got.n === 4 && got.open && got.open.desk === 4 && got.open.other === 0,
      "the desktop's takeoff shows when the job opens: " + JSON.stringify(got.open));
  say(/Walls/.test(tot) && /10(\.0+)?\b/.test(tot) && /Slab/.test(tot) && /100/.test(tot) && /Doors/.test(tot),
      'with its scale: ' + tot.slice(0, 300));
  { const doors = got.totals.find((t) => t.group === 'Doors');
    say(doors && doors.n === 4, "a desktop typical count (x 3) counts here too: " + (doors ? doors.n : 0) + ' doors'); }
  // right-click inside the desktop's slab: Cut-out is offered and turns on
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop = 250; });
  await page.waitForTimeout(400);
  { const q = await page.evaluate(() => {
      const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
      const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
      const [a, b] = pv.viewport.convertToViewportPoint(160, 490);
      return [r.left + a, r.top + b];
    });
    await page.mouse.click(q[0], q[1], { button: 'right' });
    await page.waitForSelector('#qsAreaCutout', { timeout: 3000 }).catch(() => {});
    const offered = await page.isVisible('#qsAreaCutout');
    if (offered) await page.click('#qsAreaCutout');
    const on = await page.evaluate(() => { const b = document.querySelector('button[data-tool=cutout]');
      return !!b && /14, 106, 96|0e6a60/i.test(b.style.background); });
    say(offered && on, 'right-click on an area offers Cut-out, and picking it turns the cut-out tool on');
    await page.click('button[data-tool=cutout]').catch(() => {});
  }
  // add a count here, erase one desktop count
  await page.evaluate(() => window.QSTakeoff.open());
  const at = (x, y) => page.evaluate(([x, y]) => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
    const [a, b] = pv.viewport.convertToViewportPoint(x, y);
    return [r.left + a, r.top + b];
  }, [x, y]);
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop = 250; });
  await page.waitForTimeout(400);
  await page.fill('#qsGroup', 'Windows');
  await page.click('button[data-tool=count]');
  let p = await at(200, 300); await page.mouse.click(p[0], p[1]);
  await page.click('button[data-tool=count]');
  await page.click('button[data-tool=erase]');
  p = await at(400, 300); await page.mouse.click(p[0], p[1]);
  await page.click('button[data-tool=erase]');
  const after = await page.evaluate(() => window.QSTakeoff.marksFull().map((m) => [m.type, m.group, !!m.desk]));
  say(after.length === 4 && after.filter((m) => m[2]).length === 3 && after.some((m) => m[1] === 'Windows' && !m[2]),
      'a count added here and a desktop count erased: ' + JSON.stringify(after));
  // Save Job
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }), page.click('#qsWebJob')]);
  const saved = fs.readFileSync(await dl.path());
  fs.writeFileSync(WORK + '/saved job.pdf', saved);
  say(dl.suggestedFilename() === 'Made-up Job J-1.pdf', 'Save Job keeps the name: ' + dl.suggestedFilename());
  const d = await PDFLib.PDFDocument.load(saved);
  const annots = d.getPage(0).node.lookup(PDFLib.PDFName.of('Annots'));
  const subjects = [];
  for (let i = 0; i < annots.size(); i++) {
    const a = annots.lookup(i); const s = a.lookup(PDFLib.PDFName.of('Subj'));
    subjects.push(s ? s.decodeText() : '(' + a.lookup(PDFLib.PDFName.of('Subtype')).toString() + ')');
  }
  say(subjects.filter((s) => s.startsWith('Takeoff:')).length === 3 && subjects.includes('(/Text)'),
      'saved: the erased desktop count is out, the other desktop takeoff and the note stay: ' + JSON.stringify(subjects));
  const names = [];
  let webInside = null;
  const ef = d.catalog.lookup(PDFLib.PDFName.of('Names')).lookup(PDFLib.PDFName.of('EmbeddedFiles'))
    .lookup(PDFLib.PDFName.of('Names'));
  for (let i = 0; i + 1 < ef.size(); i += 2) {
    const n = ef.lookup(i).decodeText(); names.push(n);
    if (n === 'quantisheet_webmarks.json') {
      const spec = ef.lookup(i + 1);
      const st = spec.lookup(PDFLib.PDFName.of('EF')).lookup(PDFLib.PDFName.of('F'));
      webInside = JSON.parse(Buffer.from(PDFLib.decodePDFRawStream(st).decode()).toString('utf8'));
    }
  }
  say(names.includes('quantisheet_webmarks.json') && names.includes('pdfstudio_scale.json') &&
      webInside && webInside.marks.length === 1 && webInside.marks[0].group === 'Windows' &&
      webInside.scales.some((s) => s.ppu === 18),
      "saved: this browser's takeoff is inside the PDF (1 web count + the scale), the desktop's scale file kept: " +
      JSON.stringify(names));
  if (process.env.DBG) console.log('DBG list', JSON.stringify(await page.evaluate(async () => { try { const ok = await window.QSJobs.remember('x.pdf', new Uint8Array([1,2,3])); return [ok, await window.QSJobs.list()]; } catch (e) { return String(e); } })));
  // the recent list, after a reload, opens the job again
  await page.reload();
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.waitForSelector('.qsRecentOpen', { timeout: 10000 }).catch(() => {});
  const recent = await page.$$eval('.qsRecentOpen', (bs) => bs.map((b) => b.textContent));
  say(recent.includes('Made-up Job J-1.pdf'), 'the job is in recent jobs after a reload: ' + JSON.stringify(recent));
  await page.evaluate(() => localStorage.clear());       // only the file counts now
  await page.click('.qsRecentOpen');
  await page.waitForFunction(() => window.QSTakeoff && window.QSTakeoff.count() >= 4, null, { timeout: 20000 })
    .catch(() => {});
  const again = await page.evaluate(() => ({ marks: window.QSTakeoff.marksFull().map((m) => [m.type, m.group, !!m.desk]),
                                             open: window.QSJobs.lastOpen, name: window.QSWeb.name() }));
  say(again.marks.length === 4 && again.open.desk === 3 && again.open.web === 1 && again.name === 'Made-up Job J-1.pdf',
      'opened again from recent jobs: same takeoff (3 desktop + 1 web), same name: ' + JSON.stringify(again));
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
