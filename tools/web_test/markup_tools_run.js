// Tool Chest markup tools on QuantiSheet on the web (Dec 22), tried in a
// real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/markup_tools_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// The Tool Chest's Review set: Revision Cloud opens the editing tools
// with the cloud picked in its red; a box dragged on the page is a cloud
// 2 pt wide; Save PDF writes it as a PDF markup with the subject
// "Revision" (the desktop's Markups List groups by it). Approved
// Highlight picks PDF.js's Highlight in its green, and a pen tool picks
// Draw in its colour and thickness; a stroke drawn with it is saved as a
// pen markup in that colour. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = process.argv[3];
const MODE = process.argv[4] || 'desktop';
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8797;
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

(async () => {
  const browser = await chromium.launch();
  const opts = MODE === 'ipad' ? devices['iPad Pro 11'] : MODE === 'phone' ? devices['iPhone 13'] : { viewport: { width: 1400, height: 900 } };
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  // the first-run error reports bar sits over the bottom of a phone: out of the way here
  await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount > 0 &&
    document.querySelector('.page canvas') && window.QSEdit && window.QSEdit.useTool, null, { timeout: 30000 });
  await page.waitForTimeout(1200);
  await page.evaluate(() => window.QSTools.open());
  await page.waitForSelector('#qsTools2 button.t');
  const chips = await page.$$eval('#qsTools2 button.t', (b) => b.map((x) => [x.textContent, x.disabled]));
  const cloud = chips.find((c) => /^Revision Cloud/.test(c[0])), hl = chips.find((c) => /^Approved Highlight/.test(c[0]));
  say(cloud && !cloud[1] && /cloud/.test(cloud[0]) && hl && !hl[1] && /highlight/.test(hl[0]),
      MODE + ': the Review set is there; Revision Cloud is a cloud tool, Approved Highlight a highlight tool: ' + JSON.stringify([cloud, hl]));
  await page.evaluate(() => document.addEventListener('qsedittool', (e) => { window.__qsTool = e.detail && e.detail.tool; }));
  await page.click('#qsTools2 button.t:has-text("Revision Cloud")');
  await page.waitForTimeout(400);
  const st = await page.evaluate(() => ({ editing: document.body.classList.contains('qsEditing'),
    on: window.__qsTool, color: document.getElementById('qsEditColor').value,
    chest: window.QSEdit.chestTool() }));
  say(st.editing && st.on === 'cloud' && st.color === '#e60000' && st.chest && st.chest.width === 2 && st.chest.subject === 'Revision',
      MODE + ': the editing tools open with the cloud picked in its red: ' + JSON.stringify(st));
  // drag a box on the page
  const box = await page.evaluate(() => { const v = window.PDFViewerApplication.pdfViewer.getPageView(0);
    v.div.scrollIntoView(); const r = v.div.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; });
  const x0 = box[0] + box[2] * 0.3, y0 = box[1] + Math.min(box[3], 700) * 0.3;
  await page.mouse.move(x0, y0); await page.mouse.down();
  await page.mouse.move(x0 + 80, y0 + 40, { steps: 6 }); await page.mouse.move(x0 + 160, y0 + 90, { steps: 6 });
  await page.mouse.up();
  await page.waitForTimeout(500);
  // Approved Highlight: PDF.js's Highlight, in the tool's green
  await page.evaluate(() => window.QSTools.open());
  await page.waitForSelector('#qsTools2 button.t');
  await page.click('#qsTools2 button.t:has-text("Approved Highlight")');
  await page.waitForTimeout(500);
  const hs = await page.evaluate(() => ({ mode: window.PDFViewerApplication.pdfViewer.annotationEditorMode,
    chest: window.QSEdit.chestTool(), tool: window.__qsTool }));
  say(hs.mode === 9 && hs.chest && hs.chest.kind === 'highlight' && hs.chest.subject === 'Approved' && !hs.tool,
      MODE + ': Approved Highlight picks the Highlight tool: ' + JSON.stringify(hs));
  // a pen tool (as a set file from the desktop would have it): Draw, blue, 3 pt
  await page.evaluate(() => window.QSEdit.useTool('pen', { name: 'Field Sketch', tool: 'add_ink', color: [0, 0, 0.8], width: 3, subject: 'Sketch' }));
  await page.waitForTimeout(500);
  const ps = await page.evaluate(() => ({ mode: window.PDFViewerApplication.pdfViewer.annotationEditorMode,
    color: (document.getElementById('editorInkColor') || {}).value, thick: (document.getElementById('editorInkThickness') || {}).value }));
  say(ps.mode === 15 && ps.color === '#0000cc' && ps.thick === '3', MODE + ': a pen tool picks Draw in its blue, 3 thick: ' + JSON.stringify(ps));
  const y2 = y0 + 160;
  await page.mouse.move(x0, y2); await page.mouse.down();
  await page.mouse.move(x0 + 60, y2 + 30, { steps: 8 }); await page.mouse.move(x0 + 140, y2 - 10, { steps: 8 });
  await page.mouse.up();
  await page.waitForTimeout(900);
  // Draw keeps one drawing open for more strokes; picking Draw again
  // leaves it, and the drawing must be kept (it was lost, with an error,
  // before Dec 22)
  await page.evaluate(() => { const b = document.getElementById('editorInkButton'); b && b.click(); });
  await page.waitForTimeout(700);
  const left = await page.evaluate(() => ({ kept: window.PDFViewerApplication.pdfDocument.annotationStorage.size,
    mode: window.PDFViewerApplication.pdfViewer.annotationEditorMode }));
  say(left.kept === 1 && left.mode === 0, MODE + ': leaving Draw keeps the drawing: ' + JSON.stringify(left));
  // and a drawing still open when Save PDF is pressed goes in too
  await page.evaluate(() => window.QSEdit.useTool('pen', { tool: 'add_ink', color: [0, 0, 0.8], width: 3 }));
  await page.waitForTimeout(400);
  await page.mouse.move(x0 + 170, y2 - 40); await page.mouse.down();
  await page.mouse.move(x0 + 230, y2 - 20, { steps: 8 });
  await page.mouse.up();
  await page.waitForTimeout(700);
  // a polygon tool: a tap at each corner, then the first corner closes it
  await page.evaluate(() => window.QSEdit.useTool('polygon', { tool: 'add_polygon', color: [0.4, 0.4, 0.4], width: 2, subject: 'Slab' }));
  await page.waitForTimeout(400);
  // (places on the page as fractions of it: a phone's page is short)
  const at = (fx, fy) => [box[0] + box[2] * fx, box[1] + Math.min(box[3], 700) * fy];
  const pg = [at(0.04, 0.06), at(0.24, 0.06), at(0.24, 0.24), at(0.04, 0.24), at(0.042, 0.061)];
  for (const [x, y] of pg) { await page.mouse.click(x, y); await page.waitForTimeout(450); }
  // a polyline from the edit bar's own button: three points, a double tap ends it
  await page.evaluate(() => { const b = document.querySelector('[data-edit=polyline]'); b && b.click(); });
  await page.waitForTimeout(300);
  for (const [x, y] of [at(0.75, 0.08), at(0.85, 0.22)]) { await page.mouse.click(x, y); await page.waitForTimeout(450); }
  const end = at(0.95, 0.1);
  await page.mouse.click(end[0], end[1]); await page.waitForTimeout(120); await page.mouse.click(end[0], end[1]);
  const pon = await page.evaluate(() => [...document.querySelectorAll('[data-edit].on')].map((b) => b.dataset.edit));
  say(pon.join() === 'polyline', MODE + ': the Polyline button shows as the tool in use: ' + JSON.stringify(pon));
  await page.waitForTimeout(400);
  const dl = page.waitForEvent('download', { timeout: 60000 }).catch(() => null);
  await page.evaluate(() => window.QSEdit.save('marked.pdf'));
  const got = await dl;
  let ok = false, info = 'no download';
  if (got) {
    const out = path.join(os.tmpdir(), 'qs-markup-tools-' + MODE + '.pdf');
    await got.saveAs(out);
    info = require('child_process').execFileSync('python3', ['-c',
      'import pymupdf as fitz,sys,json; d=fitz.open(sys.argv[1]); print(json.dumps([[a.type[1], a.info.get("subject"), a.border.get("width"), [round(c,2) for c in (a.colors.get("stroke") or [])], len(a.vertices or []) if a.type[1] in ("Polygon","PolyLine") else 0] for a in d[0].annots()]))', out]).toString().trim();
    const a = JSON.parse(info);
    ok = a.some((x) => x[0] === 'Square' && x[1] === 'Revision' && Math.abs(x[2] - 2) < 0.01 && x[3][0] === 0.9);
    var pen = a.filter((x) => x[0] === 'Ink' && x[3][0] === 0 && x[3][1] === 0 && x[3][2] === 0.8).length === 2;
  }
  say(ok, MODE + ': Save PDF writes a cloud markup with the subject "Revision", 2 pt, in its red: ' + info);
  say(info.includes('"Polygon", "Slab", 2.0, [0.4, 0.4, 0.4], 4]'), MODE + ': a polygon tool draws a 4-corner polygon markup, subject "Slab", 2 pt, grey: ' + info);
  say(info.includes('"PolyLine"') && /"PolyLine", [^\]]*\], 3\]/.test(info), MODE + ': the Polyline button draws a 3-point polyline markup: ' + info);
  say(pen, MODE + ': Save PDF writes both pen drawings (one still open) as pen markups in their blue: ' + info);
  say(errs.length === 0, MODE + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
