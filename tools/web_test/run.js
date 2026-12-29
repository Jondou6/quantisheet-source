// QuantiSheet on the web tried in a real (headless) browser, as a phone.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/run.js DIR
//
// Serves the built folder from 127.0.0.1, opens it as an iPhone (touch,
// small screen), opens a made-up plan from "this device", taps out a
// scale and a length, and checks the totals, the CSV and the file for
// QuantiSheet. Each line printed is one check. Everything is made up.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-web-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
// a made-up 612 x 792 plan: a 72 pt line and the words "SCALE: 1/4" = 1'-0""
function plan() {
  const s = Buffer.from('BT /F1 12 Tf 72 700 Td (MADE-UP PLAN  SCALE: 1/4" = 1\'-0") Tj ET\n' +
                        '2 w 100 400 m 388 400 l S\n');
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>',
    '<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
    '<</Length ' + s.length + '>>stream\n' + s + '\nendstream', '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>'];
  let out = '%PDF-1.4\n'; const offs = [];
  objs.forEach((o, i) => { offs.push(out.length); out += (i + 1) + ' 0 obj' + o + 'endobj\n'; });
  const x = out.length;
  out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' +
    offs.map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer<</Size ' + (objs.length + 1) + '/Root 1 0 R>>\nstartxref\n' + x + '\n%%EOF\n';
  return Buffer.from(out, 'latin1');
}
const PLAN = WORK + '/Made-up Clinic A-101.pdf';
fs.writeFileSync(PLAN, plan());
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(8766);
const say = (ok, what) => console.log((ok ? 'ok   ' : 'FAIL ') + what);
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:8766/') && !u.startsWith('blob:http://127.0.0.1:8766/') && !u.startsWith('data:')) asked.push(u); });
  await page.goto('http://127.0.0.1:8766/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  say(await page.isVisible('#qsWelcomeOpen, #qsWebOpenBig'), 'first screen offers Open a PDF');
  await page.waitForFunction(() => /Version \d/.test((document.getElementById('qsWebVersion') || {}).textContent || ''), null, { timeout: 5000 }).catch(() => {});
  const title = await page.evaluate(() => document.getElementById('qsWelcomeTitle').innerText.replace(/\s+/g, ' ').trim());
  const want = JSON.parse(fs.readFileSync(path.join(DIR, 'version.json'), 'utf8')).version;
  say(title === 'QuantiSheet Web Version ' + want, 'first screen says QuantiSheet Web and this build\'s version: ' + title);
  await page.screenshot({ path: WORK + '/1-welcome.png' });
  // the source code of this build (AGPL-3.0) on the first screen (the menus: phone_run, tablet_run, thumbs_run)
  const srcWant = 'https://github.com/Jondou6/quantisheet-source/tree/v' + want;
  const src = await page.evaluate(() => { const a = document.getElementById('qsWelcomeSource'); const m = document.getElementById('qsSourceMenu');
    return { a: a && a.href, shown: !!a && !!a.offsetParent, h: a ? Math.round(a.getBoundingClientRect().height) : 0, text: a && a.textContent,
             m: m && m.href, mt: m && m.target }; });
  say(src.a === srcWant && src.shown && src.h >= 44 && src.text === 'Source code (AGPL-3.0)',
      'first screen: Source code (AGPL-3.0) links to this build\'s tag ' + JSON.stringify(src));
  // the Terms of Use in the >> menu (Dec 28), after Source code
  const tm = await page.evaluate(() => { const a = document.getElementById('qsTermsMenu'); const s = document.getElementById('qsSourceMenu');
    return a && { href: a.href, t: a.target, text: a.textContent.trim(), after: !!s && s.compareDocumentPosition(a) === Node.DOCUMENT_POSITION_FOLLOWING,
                  icon: !!a.querySelector('.qsMenuIcon') }; });
  say(tm && tm.href === 'https://quantisheet.com/terms.html' && tm.t === '_blank' && tm.text === 'Terms of Use' && tm.after && tm.icon,
      '>> menu: Terms of Use links to quantisheet.com/terms.html ' + JSON.stringify(tm));
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);
  say(!(await page.$('#qsWelcome')), 'the plan opened and the first screen went');
  // Edit starts on (every screen): Done brings the phone's main tools back
  if (await page.isVisible('#qsEditDone')) { await page.tap('#qsEditDone'); await page.waitForTimeout(300); }
  // the takeoff strip: along the bottom on a phone, sitting on the phone's
  // bottom tool bar (web-phone.js)
  await page.tap('#qsTakeoffBtn');
  await page.waitForTimeout(400);
  const box = await page.evaluate(() => { const r = document.getElementById('qsTakeoffPanel').getBoundingClientRect();
    const bar = document.getElementById('qsBottomBar').getBoundingClientRect();
    return { w: r.width, b: r.bottom, h: r.height, vw: innerWidth, vh: innerHeight, bar: bar.top }; });
  say(Math.abs(box.w - box.vw) < 2 && Math.abs(box.b - box.bar) < 2 && box.h < box.vh * 0.5,
      'takeoff opens as a strip along the bottom (' + JSON.stringify(box) + ')');
  // the page says its scale: "Use it"
  await page.waitForSelector('#qsSaid:not([hidden]) button', { timeout: 8000 }).catch(() => {});
  const offered = await page.isVisible('#qsSaid:not([hidden]) button');
  say(offered, 'the page\'s own scale is offered');
  if (offered) await page.tap('#qsSaid button');
  await page.fill('#qsGroup', 'Wall');
  await page.tap('button[data-tool=length]');
  await page.waitForTimeout(800);            // the drawing's line ends load (snapping)
  // tap the two ends of the drawn line (PDF 100,400 and 388,400 = 288 pt = 16 ft at 1/4")
  const ends = await page.evaluate(() => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const r = (pv.div.querySelector('svg.qsTakeoff') || pv.canvas || pv.div).getBoundingClientRect();
    return [[100, 400], [388, 400]].map(([x, y]) => { const [a, b] = pv.viewport.convertToViewportPoint(x, y);
      return [r.left + a, r.top + b]; });
  });
  for (const [x, y] of ends) { await page.touchscreen.tap(x, y); await page.waitForTimeout(250); }
  await page.tap('#qsDone');
  await page.waitForTimeout(300);
  const totals = await page.textContent('#qsTotals');
  const ft = parseFloat((totals.match(/Wall - length: ([\d.]+) ft/) || [])[1]);
  say(Math.abs(ft - 16) < 0.01, 'a tapped length snaps to the line\'s ends: 16.00 ft (' + totals.trim() + ')');
  await page.screenshot({ path: WORK + '/2-takeoff.png' });
  // CSV
  let [dl] = await Promise.all([page.waitForEvent('download'), page.tap('#qsWebCsv')]);
  let text = fs.readFileSync(await dl.path(), 'utf8');
  say(dl.suggestedFilename() === 'Made-up Clinic A-101 - quantities.csv' && /^"Sheet","Item"/.test(text) && /"[^"]*","Wall","length","1[56]\.\d\d","ft","1"/.test(text),
      'Quantities (CSV): ' + dl.suggestedFilename() + ' ' + JSON.stringify(text.split('\r\n')[1]));
  say(!/\$|price|cost/i.test(text), 'the CSV holds quantities only');
  // the file for QuantiSheet
  [dl] = await Promise.all([page.waitForEvent('download'), page.tap('#qsWebSave')]);
  const marks = JSON.parse(fs.readFileSync(await dl.path(), 'utf8'));
  say(dl.suggestedFilename() === 'Made-up Clinic A-101.pdf.qsweb.json' && marks.v === 1 && marks.marks.length === 1 &&
      marks.marks[0].type === 'length' && marks.scales.length === 1, 'Save for QuantiSheet: ' + dl.suggestedFilename());
  fs.writeFileSync(WORK + '/marks.json', JSON.stringify(marks));
  // kept per file: open it again after a reload, the browser asks
  // first (Dec 16), and Bring back puts the length back
  await page.reload();
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForSelector('#qsKeptYes', { timeout: 15000 })
    .then(() => say(true, 'reopened: asks before bringing the kept takeoff back'),
          () => say(false, 'reopened: asks before bringing the kept takeoff back'));
  say(await page.evaluate(() => window.QSTakeoff.count()) === 0, 'nothing comes back before the answer');
  await page.tap('#qsKeptYes');
  await page.waitForFunction(() => window.QSTakeoff && window.QSTakeoff.count() === 1, null, { timeout: 15000 })
    .then(() => say(true, 'the takeoff is kept for that file after a reload'),
          () => say(false, 'the takeoff is kept for that file after a reload'));
  // edit the PDF (Dec 1, Jon): Edit shows the tools, a drawing goes on,
  // Save PDF downloads the PDF with it written in. On a phone the edit
  // bar is along the bottom, with PDF.js's Draw on it (web-phone.js)
  if (!(await page.isVisible('#qsPj15'))) await page.tap('#qsWebEdit');
  say(await page.isVisible('#qsPj15') && await page.isVisible('#qsEditSavePdf'),
      'Edit shows the PDF editing tools and Save PDF on a phone');
  await page.tap('#qsPj15');
  await page.waitForTimeout(300);
  const at = await page.evaluate(() => {
    const r = document.querySelector('.page[data-page-number="1"] .canvasWrapper').getBoundingClientRect();
    return [r.left + r.width * 0.3, r.top + r.height * 0.15];
  });
  await page.mouse.move(at[0], at[1]);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(at[0] + i * 12, at[1] + i * 6);
  await page.mouse.up();
  await page.waitForTimeout(400);
  await page.tap('#qsPj15');                    // Draw off: the line is kept
  await page.waitForTimeout(400);
  const edits = await page.evaluate(() => window.PDFViewerApplication.pdfDocument.annotationStorage.size);
  say(edits >= 1, 'a drawing was added (' + edits + ' edit)');
  [dl] = await Promise.all([page.waitForEvent('download', { timeout: 20000 }), page.tap('#qsEditSavePdf')]);
  const saved = fs.readFileSync(await dl.path());
  const st = saved.toString('latin1');
  say(/\.pdf$/i.test(dl.suggestedFilename()) && st.startsWith('%PDF') && /\/Ink/.test(st) && saved.length > fs.statSync(PLAN).size,
      'Save PDF: ' + dl.suggestedFilename() + ' has the drawing in it (' + saved.length + ' bytes)');
  fs.writeFileSync(WORK + '/edited.pdf', saved);
  // a takeoff tool turns the editing tool off
  const modeBefore = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.annotationEditorMode);
  await page.evaluate(() => window.QSTakeoff.open());
  await page.waitForTimeout(300);
  await page.tap('button[data-tool=length]');
  await page.waitForTimeout(300);
  say(await page.evaluate(() => window.PDFViewerApplication.pdfViewer.annotationEditorMode) === 0,
      'picking a takeoff tool turns the editing tool off (was mode ' + modeBefore + ')');
  await page.screenshot({ path: WORK + '/3-edit.png' });
  // a cut-out's corners don't snap to the drawing's line ends (Chief, Dec 2:
  // a phone cut-out took 118 sq ft for 97.5); corner 1 is tapped 4 pt from
  // the drawn line's end at 100,400
  await page.evaluate(() => window.QSTakeoff.load({
    scales: [{ page: 0, all: false, ppu: 18, unit: 'ft', name: '1/4" = 1\'-0"' }],
    marks: [{ page: 0, type: 'area', group: 'Floor', pts: [[60, 300], [420, 300], [420, 560], [60, 560]] },
            // another measurement with a corner 15 pt from cut-out corner 2
            // (Chief, Dec 2: zoomed out on a Pixel a corner jumped ~80 pt)
            { page: 0, type: 'area', group: 'Pad', pts: [[191, 404], [230, 404], [230, 440], [191, 440]] }] }));
  await page.waitForTimeout(300);
  await page.evaluate(() => window.QSTakeoff.open());
  await page.waitForTimeout(300);
  await page.tap('button[data-tool=cutout]');
  await page.waitForTimeout(200);
  // the drawn line sits under the takeoff column on a phone: scroll it up
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop += 120; });
  await page.waitForTimeout(400);
  const corners = await page.evaluate(() => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const r = (pv.div.querySelector('svg.qsTakeoff') || pv.canvas || pv.div).getBoundingClientRect();
    return [[104, 404], [176, 404], [176, 476], [104, 476]].map(([x, y]) => { const [a, b] = pv.viewport.convertToViewportPoint(x, y);
      return [r.left + a, r.top + b]; });
  });
  for (const [x, y] of corners) { await page.touchscreen.tap(x, y); await page.waitForTimeout(700); }
  await page.screenshot({ path: WORK + '/4-cutout.png' });
  await page.tap('#qsDone');
  await page.waitForTimeout(300);
  const reachPt = await page.evaluate(() => 12 / window.PDFViewerApplication.pdfViewer.getPageView(0).viewport.scale);
  const cut = await page.evaluate(() => window.QSTakeoff.marksFull().filter((m) => m.type === 'cutout').map((m) => m.pts));
  const cpts = cut[0] || [];
  let a2 = 0; for (let i = 0; i < cpts.length; i++) { const [x1, y1] = cpts[i], [x2, y2] = cpts[(i + 1) % cpts.length]; a2 += x1 * y2 - x2 * y1; }
  const sf = Math.abs(a2) / 2 / (18 * 18);
  say(cut.length === 1 && Math.abs(sf - 16) < 0.3, 'a phone cut-out keeps the corners tapped: ' + sf.toFixed(2) + ' sq ft (72 x 72 pt = 16 sq ft; a finger reaches ' + reachPt.toFixed(0) + ' pt here)');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.slice(0, 3).join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 2).join(' | ') : ''));
  console.log('files in', WORK);
  await browser.close(); srv.close();
})().catch((e) => { console.log('FAIL', e.message); process.exit(1); });
