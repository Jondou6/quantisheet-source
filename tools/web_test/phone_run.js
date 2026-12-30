// QuantiSheet on the web, the phone layout (web-phone.js), tried in a real
// (headless) browser as an iPhone, then as a phone turned on its side.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/phone_run.js DIR
//
// Checks: every tool of the website's toolbar is on the phone's bars, in
// the website's order; every button on the bars is at least 44 x 44; the
// page never runs off the side; one Text tool; the picked tool's options
// sit in one strip that covers no tool; More, thumbnails, takeoff and
// the zoom kept for the file; and the website's layout comes back when
// the screen is wider. Estimate, Service and Bid Tools only place their
// buttons here (the estimating engine is not loaded: version.json is
// answered with estimate: true). Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-phone-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
// a made-up three-page plan
function plan() {
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R 5 0 R 6 0 R]/Count 3>>'];
  const s = Buffer.from('BT /F1 12 Tf 72 700 Td (MADE-UP PLAN A-101) Tj ET\n2 w 100 400 m 388 400 l S\n');
  const page = '<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 7 0 R>>>>>>';
  objs.push(page, '<</Length ' + s.length + '>>stream\n' + s + '\nendstream', page, page,
            '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>');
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
  if (u.endsWith('/version.json')) {
    r.writeHead(200, { 'content-type': 'application/json' });
    r.end('{"version":"test","estimate":true,"later":["opencv-python"]}');
    return;
  }
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
// the iPad's layout brought down to a phone (1.1.60-w6j): the website's
// first five tools and More tools along the bottom, the rest in its sheet
const WEBSITE = ['Open', 'Edit', 'Save PDF', 'Fill & Sign', 'Takeoff', 'More tools'];
const MORE_TOOLS = ['Estimate', 'Service', 'Bid Tools', 'Bid Prep', 'RFI Pin', 'Field', 'Count', '3D Model',
  'Site Takeoff', 'Team Chat', 'Bid Board', 'Leads & Homeowners', 'Sync', 'Ask the Project', 'PDF Tools', 'Markups List', 'Calculators'];
const EDIT = ['Done', 'Select', 'Text', 'White-out', 'Redact', 'Find', 'Shapes', 'Draw', 'Highlight',
  'Image', 'Delete', 'Undo', 'Redo', 'Save Job', 'Save PDF', 'Pages', 'Password', 'More'];

// the bar's buttons that show, in order, with their size
function bar(page, id) {
  return page.evaluate((id) => {
    const b = document.getElementById(id);
    if (!b || getComputedStyle(b).display === 'none') return null;
    const r = b.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, h: r.height, btns: [...b.querySelectorAll('button')]
      .filter((x) => getComputedStyle(x).display !== 'none')
      .map((x) => { const q = x.getBoundingClientRect(); return { t: x.textContent.trim(), w: q.width, h: q.height }; }) };
  }, id);
}
const big = (btns) => btns.every((b) => b.w >= 44 && b.h >= 44);
const overflow = (page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(Object.assign({}, devices['iPhone 13'], { deviceScaleFactor: 1 }));
  // the first-time error reports and statistics bar is answered (no):
  // telemetry_run.js tries the bar itself and that it covers no tool
  await ctx.addInitScript(() => { try { localStorage.setItem('qsTelemetry', JSON.stringify({ crash: false, usage: false })); } catch (e) { /* none */ } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto(`http://127.0.0.1:${srv.address().port}/`);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.waitForTimeout(1500);           // Estimate, Service, Bid Tools arrive
  // (Dec 9: the App Store's w6p started in Edit with no PDF open, its
  // tools in the bottom bar's place, so Estimate couldn't be reached)
  say(!(await page.evaluate(() => document.body.classList.contains('qsEditing'))) &&
      !(await page.isVisible('#qsEditBar')) && await page.isVisible('#qsMoreTools'),
      'first screen, no PDF: the main tools along the bottom, not the editing tools');
  // Calculators and Service tools on the first screen (chief, Dec 9; with
  // the Bid Board, Leads and Sync buttons they may wrap to two rows)
  const firstBtns = await page.evaluate(() => ['qsWebCalcBig', 'qsWebServiceBig'].map((id) => {
    const r = document.getElementById(id).getBoundingClientRect();
    return { t: document.getElementById(id).textContent, top: Math.round(r.top), h: r.height, left: r.left, right: r.right }; }));
  say(firstBtns[0].t === 'Calculators' && firstBtns[1].t === 'Service tools' &&
      firstBtns.every((x) => x.h >= 44 && x.left >= 0 && x.right <= 390),
      'first screen: Calculators and Service tools, each 44 px tall, on screen ' + JSON.stringify(firstBtns));
  await page.tap('#qsWebCalcBig');
  await page.waitForTimeout(600);
  say(await page.evaluate(() => !!document.querySelector('#qsCalc')), 'first screen: Calculators opens the calculators with no PDF');
  await page.evaluate(() => { const x = document.querySelector('#qsCalc [data-x=close]'); if (x) x.click(); });
  await page.waitForTimeout(300);
  await page.tap('#qsWebEdit');
  await page.waitForTimeout(300);
  say(!(await page.evaluate(() => document.body.classList.contains('qsEditing'))) &&
      !(await page.isVisible('#qsEditBar')) && await page.isVisible('#qsMoreTools'),
      'Edit tapped with no PDF: asks for one, the main tools stay');
  say(await page.evaluate(() => getComputedStyle(document.getElementById('toolbarContainer')).visibility === 'hidden'),
      'first screen: no empty "0 of 0" toolbar over it');
  let b = await bar(page, 'qsBottomBar');
  say(b && JSON.stringify(b.btns.map((x) => x.t)) === JSON.stringify(WEBSITE),
      'bottom bar has the website\'s tools in its order: ' + (b && b.btns.map((x) => x.t).join(', ')));
  say(b && big(b.btns), 'every bottom bar button at least 44 x 44');
  const inView = await page.evaluate(() => [...document.querySelectorAll('#qsBottomBar button')].every((x) => {
    const r = x.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }));
  say(inView, 'every bottom bar tool in view at once, no scrolling sideways');
  const rowsWhole = await page.evaluate(() => { const bs = [...document.querySelectorAll('#qsBottomBar button')].filter((x) => x.offsetParent);
    return { rows: new Set(bs.map((x) => Math.round(x.getBoundingClientRect().top))).size,
      cut: bs.filter((x) => x.scrollWidth > x.clientWidth).map((x) => x.textContent) }; });
  say(rowsWhole.rows === 1 && !rowsWhole.cut.length, 'bottom bar: one slim row, every label whole ' + JSON.stringify(rowsWhole));
  const icons = await page.evaluate(() => [...document.querySelectorAll('#qsBottomBar>button')].filter((x) => x.offsetParent)
    .map((x) => !!x.querySelector('svg') && getComputedStyle(x).borderTopWidth === '0px'));
  say(icons.length === 6 && icons.every(Boolean), 'bottom bar: each an icon over its name, no boxes (as on the iPad)');
  // More tools: Estimate, Service, Bid Tools, Calculators in a sheet
  await page.tap('#qsMoreTools');
  await page.waitForTimeout(300);
  const mt = await page.evaluate(() => [...document.querySelectorAll('#qsToolSheet .list>button')].filter((x) => x.offsetParent)
    .map((x) => { const r = x.getBoundingClientRect(); return { t: x.textContent.trim(), w: r.width, h: r.height, icon: !!x.querySelector('svg') }; }));
  say(JSON.stringify(mt.map((x) => x.t)) === JSON.stringify(MORE_TOOLS) && mt.every((x) => x.h >= 44 && x.w >= 300 && x.icon),
      'More tools: ' + mt.map((x) => x.t).join(', ') + ', full-width rows');
  await page.screenshot({ path: WORK + '/1b-more-tools.png' });
  await page.tap('#qsWebCalc');
  await page.waitForTimeout(600);
  say(await page.evaluate(() => document.getElementById('qsToolSheet').hidden && !!document.querySelector('#qsCalc')),
      'a tool picked in More tools opens, and the sheet closes');
  await page.evaluate(() => { const x = document.querySelector('#qsCalc [data-x=close]'); if (x) x.click(); });
  await page.waitForTimeout(300);
  await page.screenshot({ path: WORK + '/1-welcome.png' });

  // a PDF opened from the main tools stays on the main tools
  await page.tap('#qsMoreTools');
  await page.waitForTimeout(200);
  await page.evaluate(() => { document.getElementById('qsToolSheet').hidden = true; });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);
  say(!(await page.evaluate(() => document.body.classList.contains('qsEditing'))) && await page.isVisible('#qsMoreTools') &&
      !(await page.isVisible('#qsEditBar')),
      'a PDF opened without asking for Edit: the main tools stay along the bottom');
  await page.reload();
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.waitForTimeout(1500);
  await page.tap('#qsWebEdit');
  await page.waitForTimeout(300);
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);
  say(await page.evaluate(() => document.body.classList.contains('qsEditing')) && await page.isVisible('#qsEditDone') &&
      await page.isVisible('#qsEditMore'),
      'Edit was tapped with no PDF: it comes on when the PDF opens, with Done and More tools on its bar');
  await page.tap('#qsEditMore');
  await page.waitForTimeout(300);
  say(await page.isVisible('#qsToolSheet #qsWebEstimate') && await page.isVisible('#qsToolSheet #qsWebCalc'),
      'while editing, More tools has Estimate and Calculators');
  await page.evaluate(() => { document.getElementById('qsToolSheet').hidden = true; });
  await page.tap('#qsEditDone');
  await page.waitForTimeout(300);
  say(!(await page.evaluate(() => document.body.classList.contains('qsEditing'))) && await page.isVisible('#qsMoreTools'),
      'Done shows the main tools');
  const top = await page.evaluate(() => [...document.querySelectorAll('#toolbarContainer button, #toolbarContainer input')]
    .filter((x) => x.offsetParent && getComputedStyle(x).visibility !== 'hidden' && x.getBoundingClientRect().width)
    .map((x) => { const r = x.getBoundingClientRect(); return { id: x.id, w: r.width, h: r.height, r: r.right }; }));
  say(['sidebarToggleButton', 'viewFindButton', 'previous', 'pageNumber', 'next', 'qsFitBtn', 'qsMoreBtn']
    .every((id) => top.some((x) => x.id === id)), 'top bar: thumbnails, find, previous, page, next, Fit, More');
  say(top.filter((x) => x.id !== 'pageNumber').every((x) => x.w >= 44 && x.h >= 44) &&
      top.every((x) => x.r <= 390), 'top bar buttons 44 x 44, all on screen');
  say(await overflow(page) <= 0, 'nothing runs off the side (viewing)');
  const vc = await page.evaluate(() => { const r = document.getElementById('viewerContainer').getBoundingClientRect();
    const bb = document.getElementById('qsBottomBar').getBoundingClientRect(); return { top: r.top, bottom: r.bottom, bar: bb.top }; });
  say(vc.top === 44 && Math.abs(vc.bottom - vc.bar) < 1, 'the page sits between the bars ' + JSON.stringify(vc));
  const zb = await page.evaluate(() => ['qsZoomOut', 'qsZoomIn'].map((id) => {
    const x = document.getElementById(id);
    const r = x.getBoundingClientRect(); const v = document.getElementById('viewerContainer').getBoundingClientRect();
    return { id, in: !!x.closest('#qsZoom'), w: r.width, h: r.height, onPage: r.bottom <= v.bottom && r.right <= innerWidth && r.left >= 0 }; }));
  say(zb.every((x) => x.in && x.onPage && x.h >= 44 && x.w >= 44), 'zoom out and in, in a pill on the page, 44 x 44 ' + JSON.stringify(zb));
  const scale = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScaleValue);
  say(scale === 'page-width', 'a new file opens at the page\'s width (' + scale + ')');
  await page.screenshot({ path: WORK + '/2-open.png' });

  // Edit: the edit bar takes the bottom bar's place
  await page.tap('#qsWebEdit');
  await page.waitForTimeout(500);
  b = await bar(page, 'qsEditBar');
  say(b && JSON.stringify(b.btns.map((x) => x.t)) === JSON.stringify(EDIT),
      'edit bar: ' + (b && b.btns.map((x) => x.t).join(', ')));
  say(b && big(b.btns), 'every edit bar button at least 44 x 44');
  say(await page.evaluate(() => [...document.querySelectorAll('#qsEditBar>button')].filter((x) => x.offsetParent).every((x) => !!x.querySelector('svg'))),
      'edit bar: each tool an icon over its name, as on the iPad\'s rail');
  const eb = await page.evaluate(() => [...document.querySelectorAll('#qsEditBar button')].filter((x) => x.offsetParent)
    .map((x) => { const r = x.getBoundingClientRect(); return { t: x.textContent.trim(), in: r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight,
      whole: x.scrollWidth <= x.clientWidth }; }));
  say(eb.every((x) => x.in), 'every edit bar tool on screen at once, no sideways scroll');
  say(eb.every((x) => x.whole), 'every edit bar label shown whole' + (eb.some((x) => !x.whole) ? ': ' + eb.filter((x) => !x.whole).map((x) => x.t).join(', ') : ''));
  say(!(await bar(page, 'qsBottomBar')), 'one bar at the bottom while editing');
  say(await page.evaluate(() => [...document.querySelectorAll('button')].filter((x) => x.offsetParent &&
      /^(Text|T)$/.test(x.textContent.trim() || x.title)).length) === 1, 'one Text tool');
  say(!(await page.isVisible('#editorModeButtons')), 'PDF.js\'s own tool row is not shown');
  say(await overflow(page) <= 0, 'nothing runs off the side (editing)');
  // Text picked: its options in the strip above the bar, over no tool
  await page.tap('#qsEditBar [data-edit=text]');
  await page.waitForTimeout(300);
  const st = await page.evaluate(() => { const s = document.getElementById('qsOptStrip').getBoundingClientRect();
    const e = document.getElementById('qsEditBar').getBoundingClientRect();
    const v = document.getElementById('viewerContainer').getBoundingClientRect();
    const ids = ['qsEditFont', 'qsEditSize', 'qsEditColor'].map((i) => document.getElementById(i));
    return { shown: s.height > 0, sb: s.bottom, et: e.top, vb: v.bottom, st: s.top,
      inStrip: ids.every((n) => n && n.closest('#qsOptStrip') && n.getBoundingClientRect().height >= 40) }; });
  say(st.shown && st.inStrip && Math.abs(st.sb - st.et) < 1 && Math.abs(st.vb - st.st) < 1,
      'Text: font, size and colour in a strip right above the edit bar; the page ends above it ' + JSON.stringify(st));
  say(await page.evaluate(() => ['qsEditFont', 'qsEditSize', 'qsEditColor'].every((i) => document.getElementById(i).getBoundingClientRect().height >= 44)),
      'the strip\'s font, size and colour are 44 px tall');
  // Draw: PDF.js's colour and thickness in the same strip
  await page.tap('#qsPj15');
  await page.waitForTimeout(400);
  const dr = await page.evaluate(() => { const t = document.getElementById('editorInkParamsToolbar');
    const r = t.getBoundingClientRect(); const s = document.getElementById('qsOptStrip').getBoundingClientRect();
    return { mode: window.PDFViewerApplication.pdfViewer.annotationEditorMode, inStrip: !!t.closest('#qsOptStrip'),
      vis: r.height > 0, within: r.top >= s.top - 1 && r.bottom <= s.bottom + 1,
      qsHidden: getComputedStyle(document.querySelector('#qsOptStrip .qsQsOpts')).display === 'none',
      on: document.getElementById('qsPj15').classList.contains('on') }; });
  say(dr.mode === 15 && dr.inStrip && dr.vis && dr.within && dr.qsHidden && dr.on,
      'Draw: PDF.js drawing on, its options in the strip, not a pop-up ' + JSON.stringify(dr));
  await page.screenshot({ path: WORK + '/3-draw.png' });
  // Shapes: the shapes (box, oval, line, arrow, cloud, callout, note) in the strip, as on the iPad
  await page.tap('#qsPj15');
  await page.waitForTimeout(300);
  await page.tap('#qsPhShapes');
  await page.waitForTimeout(300);
  let sh = await page.evaluate(() => ({ tool: window.QSEdit.tool(), on: document.getElementById('qsPhShapes').classList.contains('on'),
    shapes: [...document.querySelectorAll('#qsOptStrip [data-edit]')].filter((x) => x.offsetParent).map((x) => { const r = x.getBoundingClientRect();
      return { e: x.dataset.edit, on: x.classList.contains('on'), w: r.width, h: r.height }; }) }));
  say(sh.tool === 'rect' && sh.on && sh.shapes.map((x) => x.e).join(',') === 'rect,ellipse,line,arrow,polygon,polyline,cloud,callout,note' && sh.shapes[0].on &&
      sh.shapes.every((x) => x.w >= 44 && x.h >= 44), 'Shapes: rectangle picked, the shapes (box, oval, line, arrow, polygon, polyline, cloud, callout, note; PR 230) in the strip ' + JSON.stringify(sh));
  await page.tap('#qsOptStrip [data-edit=arrow]');
  await page.waitForTimeout(300);
  say(await page.evaluate(() => window.QSEdit.tool() === 'arrow' && document.querySelector('#qsOptStrip [data-edit=arrow]').classList.contains('on')),
      'a shape tapped in the strip is picked');
  await page.tap('#qsPhShapes');
  await page.waitForTimeout(300);
  say(await page.evaluate(() => !window.QSEdit.tool()), 'Shapes tapped again puts the shape down');
  await page.tap('#qsPj9');                     // Highlight: its colours and Show all
  await page.waitForTimeout(400);
  const hl = await page.evaluate(() => [...document.querySelectorAll('#editorHighlightParamsToolbar button')].filter((x) => x.offsetParent)
    .map((x) => { const r = x.getBoundingClientRect(); return { id: x.id || x.title || x.className, w: Math.round(r.width), h: Math.round(r.height) }; }));
  say(hl.length > 0 && hl.every((x) => x.w >= 44 && x.h >= 44), 'Highlight: colour swatches and Show all at least 44 x 44 ' + JSON.stringify(hl));
  await page.tap('#qsPj9');
  await page.waitForTimeout(300);
  await page.tap('#qsEditBar [data-edit=select]');
  await page.waitForTimeout(300);
  say(await page.evaluate(() => window.PDFViewerApplication.pdfViewer.annotationEditorMode === 0 &&
      document.getElementById('editorInkParamsToolbar').getBoundingClientRect().height === 0),
      'another tool picked: Draw and its options go');
  await page.tap('#qsEditDone');
  await page.waitForTimeout(400);
  say(!(await page.evaluate(() => document.body.classList.contains('qsEditing'))) &&
      !!(await bar(page, 'qsBottomBar')) && !(await page.isVisible('#qsOptStrip')),
      'Done: back to the bottom bar, no options left showing');

  // More
  await page.tap('#qsMoreBtn');
  await page.waitForTimeout(300);
  const more = await page.evaluate(() => [...document.querySelectorAll('#qsMore button')].map((x) => x.textContent));
  say(['Pages', 'Save Job', 'Print', 'Page width'].every((t) => more.includes(t)) &&
      !more.some((t) => /Spread|Wrapped|Horizontal/.test(t)), 'More: QuantiSheet\'s tools, no PDF.js spreads: ' + more.join(', '));
  await page.screenshot({ path: WORK + '/4-more.png' });
  const ms = await page.evaluate(() => { const a = document.getElementById('qsMoreSource'); const q = a && a.getBoundingClientRect();
    return a && { shown: !!a.offsetParent, h: Math.round(q.height), text: a.textContent, tag: /quantisheet-source\/tree\/v\d/.test(a.href), t: a.target }; });
  say(ms && ms.shown && ms.h >= 44 && ms.text === 'Source code (AGPL-3.0)' && ms.tag && ms.t === '_blank', 'More ends with Source code (AGPL-3.0), linking to this build\'s tag ' + JSON.stringify(ms));
  // the Terms of Use (Dec 28): the website's page, the same for every version
  const mterms = await page.evaluate(() => { const a = document.getElementById('qsMoreTerms'); const q = a && a.getBoundingClientRect();
    return a && { shown: !!a.offsetParent, h: Math.round(q.height), text: a.textContent, href: a.href, t: a.target }; });
  say(mterms && mterms.shown && mterms.h >= 44 && mterms.text === 'Terms of Use' && mterms.href === 'https://quantisheet.com/terms.html' && mterms.t === '_blank',
      'More has Terms of Use, linking to quantisheet.com/terms.html ' + JSON.stringify(mterms));
  await page.tap('#qsMore button[title="Zoom in"]');
  await page.waitForTimeout(500);
  const kept = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
  say(await page.isHidden('#qsMore'), 'More closes once a choice is made');

  // thumbnails: the whole screen, closed by picking a page
  await page.tap('#sidebarToggleButton');
  await page.waitForTimeout(800);
  const sb = await page.evaluate(() => document.getElementById('sidebarContainer').getBoundingClientRect().width);
  say(sb >= 389, 'thumbnails fill the screen\'s width (' + sb + ' px)');
  await page.waitForSelector('#thumbnailView a:nth-child(3)', { timeout: 5000 }).catch(() => {});
  await page.tap('#thumbnailView a:nth-child(3)');
  await page.waitForTimeout(800);
  say(await page.evaluate(() => !document.getElementById('outerContainer').classList.contains('sidebarOpen') &&
      window.PDFViewerApplication.page === 3), 'a page picked: thumbnails close, on that page');

  // takeoff: its strip sits on the bottom bar, the page above it
  await page.tap('#qsTakeoffBtn');
  await page.waitForTimeout(500);
  const to = await page.evaluate(() => { const p = document.getElementById('qsTakeoffPanel').getBoundingClientRect();
    const bb = document.getElementById('qsBottomBar').getBoundingClientRect();
    const v = document.getElementById('viewerContainer').getBoundingClientRect();
    return { pb: p.bottom, bt: bb.top, vb: v.bottom, pt: p.top }; });
  say(Math.abs(to.pb - to.bt) < 1 && Math.abs(to.vb - to.pt) < 1, 'takeoff strip sits on the bottom bar ' + JSON.stringify(to));
  const small = await page.evaluate(() => [...document.querySelectorAll('#qsTakeoffPanel button, #qsTakeoffPanel select')]
    .filter((x) => x.offsetParent).map((x) => { const r = x.getBoundingClientRect();
      return { t: (x.textContent || '').trim().slice(0, 14), w: Math.round(r.width), h: Math.round(r.height) }; })
    .filter((x) => x.w < 44 || x.h < 44));
  say(small.length === 0, 'takeoff strip buttons at least 44 x 44' + (small.length ? ': ' + JSON.stringify(small.slice(0, 5)) : ''));
  const boxes = await page.evaluate((() => { const pn = document.getElementById('qsTakeoffPanel'); const top0 = pn.scrollTop; const out = ['qsEvery', 'qsSnap'].map((id) => { const b = document.getElementById(id); const l = b.closest('label'); l.scrollIntoView({ block: 'nearest' });
      const r = l.getBoundingClientRect(); const br = b.getBoundingClientRect();
      const hit = document.elementFromPoint(br.left + br.width / 2, Math.min(r.bottom - 2, br.top + br.height / 2 + 18));
      return { id, h: Math.round(r.height), w: Math.round(r.width), box: Math.round(br.height), hits: !!hit && l.contains(hit) }; }); pn.scrollTop = top0; return out; }));
  say(boxes.every((x) => x.h >= 44 && x.w >= 44 && x.hits), 'takeoff checkboxes: 44 pt tap area round each small box ' + JSON.stringify(boxes));
  // the scale comes first: the scale picker and By two points in view
  // without scrolling the strip (chief, Dec 6)
  const sc = await page.evaluate(() => { const p = document.getElementById('qsTakeoffPanel'); const pr = p.getBoundingClientRect();
    return [document.getElementById('qsPreset'), p.querySelector('button[data-tool=calibrate]')].map((x) => { const r = x.getBoundingClientRect();
      return { t: x.tagName, top: Math.round(r.top), bottom: Math.round(r.bottom), inRow: !!x.closest('#qsScaleRow') }; })
      .concat([{ panel: [Math.round(pr.top), Math.round(pr.bottom)], scrolled: p.scrollTop,
                 firstTool: Math.round(p.querySelector('#qsTools').getBoundingClientRect().top) }]); });
  say(sc[0].inRow && sc[1].inRow && sc[0].top >= sc[2].panel[0] && sc[1].bottom <= sc[2].panel[1] && sc[2].scrolled === 0 &&
      sc[0].top < sc[2].firstTool, 'takeoff strip: the scale picker and By two points first, in view without scrolling ' + JSON.stringify(sc));
  const zoomIn = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
  await page.tap('#qsZoomIn');
  await page.waitForTimeout(400);
  say(await page.evaluate((z) => window.PDFViewerApplication.pdfViewer.currentScale > z, zoomIn), 'the on-page + zooms in');
  await page.tap('#qsZoomOut');
  await page.waitForTimeout(400);
  await page.screenshot({ path: WORK + '/5-takeoff.png' });
  await page.tap('#qsTakeoffBtn');
  await page.waitForTimeout(300);

  // a double tap on the page zooms in, a second one back to the page's width
  await page.evaluate(() => { window.PDFViewerApplication.pdfViewer.currentScaleValue = 'page-width'; });
  await page.waitForTimeout(400);
  const w0 = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
  const pt = await page.evaluate(() => { const r = document.querySelector('.page[data-page-number="3"]').getBoundingClientRect();
    const v = document.getElementById('viewerContainer').getBoundingClientRect();
    return [r.left + r.width / 2, Math.max(r.top, v.top) + 60]; });
  await page.touchscreen.tap(pt[0], pt[1]); await page.waitForTimeout(80); await page.touchscreen.tap(pt[0], pt[1]);
  await page.waitForTimeout(500);
  const w1 = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
  await page.touchscreen.tap(pt[0], pt[1]); await page.waitForTimeout(80); await page.touchscreen.tap(pt[0], pt[1]);
  await page.waitForTimeout(500);
  const w2 = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
  say(Math.abs(w1 - 2 * w0) < 0.01 && Math.abs(w2 - w0) < 0.01, 'double tap zooms in to twice the width and back (' +
      [w0, w1, w2].map((x) => x.toFixed(3)).join(' > ') + ')');
  // the zoom is kept for this file
  await page.tap('#qsZoomIn');
  await page.waitForTimeout(500);
  const kept2 = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForTimeout(1500);
  const again = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
  say(Math.abs(again - kept2) < 0.01, 'the same file opens again at the zoom it was left at (' + kept2.toFixed(3) + ')');

  // turned on its side (844 wide): the iPad layout, buttons back on the
  // top row, the options in the iPad's strip (web-tablet.js)
  await page.setViewportSize({ width: 844, height: 390 });
  await page.waitForTimeout(600);
  const side = await page.evaluate(() => ({ phone: document.body.classList.contains('qsPhone'),
    inToolbar: ['qsWebOpen', 'qsWebEdit', 'qsTakeoffBtn', 'qsWebEstimate', 'qsWebService', 'qsWebBid']
      .every((i) => document.getElementById(i).closest('#toolbarViewerRight')),
    bottom: getComputedStyle(document.getElementById('qsBottomBar')).display,
    tablet: document.body.classList.contains('qsTablet'),
    font: !!document.getElementById('qsEditFont').closest('#qsTabOpts'),
    ink: !!document.getElementById('editorInkParamsToolbar').closest('#qsTabOpts'),
    row: !document.getElementById('qsScaleRow') && !!document.getElementById('qsPreset').closest('#qsTakeoffPanel') }));
  say(!side.phone && side.tablet && side.inToolbar && side.bottom === 'none' && side.font && side.ink && side.row,
      'on its side: the iPad layout, the phone\'s bars and scale row put back ' + JSON.stringify(side));
  await page.setViewportSize({ width: 390, height: 664 });
  await page.waitForTimeout(600);
  b = await bar(page, 'qsBottomBar');
  say(b && JSON.stringify(b.btns.map((x) => x.t)) === JSON.stringify(WEBSITE) &&
      await page.evaluate(() => [...document.querySelectorAll('#qsToolSheet .list>button')].length >= 3), 'upright again: the phone bars again');
  say(!errs.length, 'no page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));
  console.log('pictures in', WORK);
  await browser.close();
  srv.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.message); process.exit(1); });
