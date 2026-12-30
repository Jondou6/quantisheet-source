// QuantiSheet on the web, the iPad layout (web-tablet.js), tried in a real
// (headless) browser as an iPad upright (820 x 1180) and on its side
// (1180 x 820), with touch.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/tablet_run.js DIR
//
// (and an iPad mini upright, 768 x 1024), with touch.
//
// Checks the tablet arrangement (1.1.60-w6e): one top row - the
// thumbnails button on the left, then the website's tools as plain words
// in its order, then search, save and >> small at the right; Edit on: a
// rail of tool icons down the left, the picked tool's options in one
// strip under the top row; the page filling the rest; zoom, page up /
// down and the page number at the lower right; the takeoff column on the
// right. Everything at least 44 x 44, nothing off the side, no phone
// bars; the desktop and phone layouts come back when the window changes.
// Estimate, Service and Bid Tools only place their buttons (version.json
// is answered with estimate: true).
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-tablet-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
function plan() {
  const s = Buffer.from('BT /F1 12 Tf 72 700 Td (MADE-UP PLAN A-101) Tj ET\n2 w 100 400 m 388 400 l S\n');
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>',
    '<</Type/Page/Parent 2 0 R/MediaBox[0 0 792 612]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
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
  if (u.endsWith('/version.json')) { r.writeHead(200, { 'content-type': 'application/json' }); r.end('{"version":"test","estimate":true,"later":["opencv-python"]}'); return; }
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
const MENUS = ['qsWebOpen', 'qsWebEdit', 'qsWebSavePdf', 'qsWebSign', 'qsTakeoffBtn', 'qsWebEstimate', 'qsWebService', 'qsWebBid'];
const NAMES = 'Open,Edit,Save PDF,Fill & Sign,Takeoff,Estimate,Service,Bid Tools';
const RIGHT = ['viewFindButton', 'downloadButton', 'secondaryToolbarToggleButton'];
const RAIL = 'Select,Text,White-out,Redact,Find,Shapes,Draw,Highlight,Image,Delete,Undo,Redo,Save Job,Pages,Password & Split,Review';
const box = (id) => `(() => { const x = document.getElementById(${JSON.stringify(id)}); if (!x) return null; const s = getComputedStyle(x);
  const r = x.getBoundingClientRect(); return { id: x.id, vis: s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0,
  l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; })()`;
const near = (a, b, d = 2) => Math.abs(a - b) <= d;

(async () => {
  const browser = await chromium.launch();
  for (const [name, w, h] of [['upright', 820, 1180], ['on its side', 1180, 820], ['iPad mini upright', 768, 1024]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: true, isMobile: true });
    // the first-time error reports and statistics bar is answered (no):
    // telemetry_run.js tries the bar itself and that it covers no tool
    await ctx.addInitScript(() => { try { localStorage.setItem('qsTelemetry', JSON.stringify({ crash: false, usage: false })); } catch (e) { /* none */ } });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    const B = (id) => page.evaluate(box(id));
    const room = () => page.evaluate(() => { const R = (id) => document.getElementById(id).getBoundingClientRect();
      const v = R('viewerContainer'), tb = R('toolbarContainer'), rail = R('qsEditBar'), o = R('qsTabOpts');
      return { v: [v.left, v.top, v.right, v.bottom].map(Math.round), tb: Math.round(tb.bottom), rail: [rail.left, rail.top, rail.right, rail.bottom].map(Math.round),
        opts: [o.left, o.top, o.right, o.bottom].map(Math.round), optsOn: getComputedStyle(document.getElementById('qsTabOpts')).display !== 'none',
        railOn: getComputedStyle(document.getElementById('qsEditBar')).display !== 'none' }; });
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.waitForTimeout(800);
    // the first screen (Roger's iPad, Dec 7): the rail is there; with no
    // PDF the thumbnails button and the tools say so instead of opening
    // something unseen under the first screen
    const first = await page.evaluate(() => { const r = document.getElementById('qsEditBar').getBoundingClientRect();
      const w = document.getElementById('qsWelcome').getBoundingClientRect();
      return { rail: getComputedStyle(document.getElementById('qsEditBar')).display !== 'none' && r.width > 40, welcomeLeft: Math.round(w.left), railRight: Math.round(r.right) }; });
    say(first.rail && first.welcomeLeft === first.railRight, name + ': the first screen has the rail, the welcome beside it ' + JSON.stringify(first));
    await page.tap('#sidebarToggleButton');
    await page.waitForTimeout(400);
    let told = await page.evaluate(() => ({ open: document.getElementById('outerContainer').classList.contains('sidebarOpen'),
      tell: (document.getElementById('qsWebTell') || {}).textContent || '' }));
    say(!told.open && /Open a PDF first/.test(told.tell), name + ': no PDF yet: the thumbnails button says to open one ' + JSON.stringify(told));
    await page.tap('#qsEditBar [data-edit=text]');
    await page.waitForTimeout(300);
    told = await page.evaluate(() => ({ tool: window.QSEdit && window.QSEdit.tool(), tell: (document.getElementById('qsWebTell') || {}).textContent || '' }));
    say(!told.tool && /Open a PDF first/.test(told.tell), name + ': no PDF yet: a rail tool says to open one ' + JSON.stringify(told));
    await page.setInputFiles('#fileInput', PLAN);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
      document.querySelector('.page canvas'), null, { timeout: 20000 });
    await page.waitForSelector('#qsWebBid', { state: 'attached', timeout: 20000 }).catch(() => {});
    await page.waitForTimeout(1500);
    say(await page.evaluate(() => document.body.classList.contains('qsTablet') && !document.body.classList.contains('qsPhone')),
        name + ': the iPad layout, not the phone\'s');

    // ---- the top row
    const tb = await B('toolbarContainer');
    const home = await B('sidebarToggleButton');
    const menus = [];
    for (const id of MENUS) menus.push(await B(id));
    const right = [];
    for (const id of RIGHT) right.push(await B(id));
    const row = [home].concat(menus, right);
    const off = row.filter((x) => !x || !x.vis).map((x, i) => (x && x.id) || i);
    say(!off.length, name + ': home, every tool and the icons on the top row' + (off.length ? ' (missing: ' + off.join(', ') + ')' : ''));
    say(tb.h <= 60 && row.every((x) => x && x.vis && x.t >= tb.t - 1 && x.b <= tb.b + 1),
        name + ': one row, ' + Math.round(tb.h) + ' px high');
    const names = await page.evaluate((ids) => ids.map((id) => document.getElementById(id).textContent.trim()).join(','), MENUS);
    say(names === NAMES, name + ': the website\'s names: ' + names);
    say(row.every((x, i) => !i || x.l >= row[i - 1].r - 1), name + ': home, then the tools in the website\'s order, then search, save, >>');
    const small = row.filter((x) => x && x.vis && (x.w < 44 || x.h < 44)).map((x) => x.id + ' ' + Math.round(x.w) + 'x' + Math.round(x.h));
    say(!small.length, name + ': every top-row control at least 44 x 44' + (small.length ? ': ' + small.join(', ') : ''));
    const plain = await page.evaluate(() => ['qsWebOpen', 'qsWebSavePdf', 'qsWebEstimate'].map((id) => {
      const s = getComputedStyle(document.getElementById(id)); return s.borderTopWidth + ' ' + s.backgroundColor; }));
    say(plain.every((x) => /^0px rgba\(0, 0, 0, 0\)$/.test(x)), name + ': the tools are plain words, no boxes ' + JSON.stringify(plain));
    say(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth) && row.every((x) => !x || x.r <= w),
        name + ': nothing runs off the side');
    say(!(await page.isVisible('#qsBottomBar')) && !(await page.isVisible('#qsZoom')), name + ': no phone bars');
    say(await page.evaluate(() => getComputedStyle(document.getElementById('editorModeButtons')).display === 'none' &&
      getComputedStyle(document.getElementById('toolbarViewerMiddle')).display === 'none'), name + ': PDF.js\'s own tool row and zoom box out of the top row');

    // ---- Edit on at start: the rail down the left, the page beside it
    let r = await room();
    const pressed = await page.evaluate(() => document.getElementById('qsWebEdit').getAttribute('aria-pressed'));
    say(pressed === 'true' && r.railOn && r.rail[0] === 0 && near(r.rail[1], r.tb) && r.rail[2] <= 90 && near(r.rail[3], h),
        name + ': Edit on at start: a slim rail down the left, under the top row ' + JSON.stringify(r.rail));
    say(!r.optsOn && near(r.v[0], r.rail[2]) && near(r.v[1], r.tb) && near(r.v[2], w) && near(r.v[3], h),
        name + ': the page fills the rest ' + JSON.stringify({ page: r.v, tb: r.tb }));
    const rail = await page.evaluate(() => [...document.querySelectorAll('#qsEditBar>button')].filter((x) => x.offsetParent)
      .map((x) => { const q = x.getBoundingClientRect(); return { t: x.textContent.trim(), svg: !!x.querySelector('svg'), w: q.width, h: q.height, b: q.bottom }; }));
    say(rail.map((x) => x.t).join(',') === RAIL, name + ': the rail\'s tools, in order: ' + rail.map((x) => x.t).join(', '));
    say(rail.every((x) => x.svg && x.w >= 44 && x.h >= 44 && x.b <= h), name + ': each a large icon with its name, at least 44 x 44, all in view');

    // ---- the page controls, lower right
    const ctl = await B('qsPageCtl');
    const inCtl = await page.evaluate(() => ['previous', 'next', 'pageNumber', 'numPages', 'qsTabZoomOut', 'qsTabZoomIn', 'qsTabFit']
      .map((id) => { const x = document.getElementById(id); const q = x.getBoundingClientRect();
        return { id, in: !!x.closest('#qsPageCtl'), w: q.width, h: q.height }; }));
    say(ctl.vis && near(ctl.r, w - 12, 3) && near(ctl.b, h - 12, 3) && inCtl.every((x) => x.in),
        name + ': zoom, page up / down and the page number at the lower right ' + JSON.stringify({ r: ctl.r, b: ctl.b }));
    const csmall = inCtl.filter((x) => x.id !== 'numPages' && (x.w < 44 || x.h < 44));
    say(!csmall.length, name + ': page controls at least 44 x 44' + (csmall.length ? ': ' + JSON.stringify(csmall) : ''));
    const z0 = await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
    await page.tap('#qsTabZoomIn');
    await page.waitForTimeout(400);
    say(await page.evaluate((z) => window.PDFViewerApplication.pdfViewer.currentScale > z, z0), name + ': + zooms in');
    await page.tap('#qsTabFit');
    await page.waitForTimeout(400);
    say(await page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScaleValue === 'page-width'), name + ': Fit fits the page\'s width');
    await page.screenshot({ path: WORK + '/' + w + '-1edit.png' });

    // ---- a tool picked: its options in one strip under the top row
    await page.tap('#qsEditBar [data-edit=text]');
    await page.waitForTimeout(400);
    r = await room();
    const opts = await page.evaluate(() => ['qsEditFont', 'qsEditSize', 'qsEditColor'].map((id) => { const x = document.getElementById(id);
      const q = x.getBoundingClientRect(); return { id, in: !!x.closest('#qsTabOpts'), w: q.width, h: q.height, r: q.right }; }));
    say(r.optsOn && near(r.opts[0], r.rail[2]) && near(r.opts[1], r.tb) && near(r.v[1], r.opts[3]) && near(r.v[0], r.rail[2]),
        name + ': Text: its options in a strip under the top row, the page under it ' + JSON.stringify({ opts: r.opts, page: r.v }));
    say(opts.every((x) => x.in && x.h >= 44 && x.w >= 44 && x.r <= w), name + ': font, size and colour at least 44 px, on screen');
    await page.tap('#qsEditBar [data-edit=text]');
    await page.waitForTimeout(400);
    r = await room();
    say(!r.optsOn && near(r.v[1], r.tb), name + ': Text put down: the strip goes, the page back under the top row');
    // Shapes: the shapes (box, oval, line, arrow, polygon, polyline, cloud, callout, note; PR 230) in the strip
    await page.tap('#qsTabShapes');
    await page.waitForTimeout(300);
    let sh = await page.evaluate(() => ({ tool: window.QSEdit && window.QSEdit.tool(), on: document.getElementById('qsTabShapes').classList.contains('on'),
      shapes: [...document.querySelectorAll('#qsTabOpts [data-edit]')].filter((x) => x.offsetParent).map((x) => { const q = x.getBoundingClientRect();
        return { e: x.dataset.edit, on: x.classList.contains('on'), w: q.width, h: q.height }; }) }));
    say(sh.tool === 'rect' && sh.on && sh.shapes.map((x) => x.e).join(',') === 'rect,ellipse,line,arrow,polygon,polyline,cloud,callout,note' && sh.shapes[0].on &&
        sh.shapes.every((x) => x.w >= 44 && x.h >= 44), name + ': Shapes: rectangle picked, the shapes (box, oval, line, arrow, polygon, polyline, cloud, callout, note; PR 230) in the strip ' + JSON.stringify(sh));
    await page.tap('#qsTabOpts [data-edit=ellipse]');
    await page.waitForTimeout(300);
    sh = await page.evaluate(() => ({ tool: window.QSEdit.tool(), on: document.querySelector('#qsTabOpts [data-edit=ellipse]').classList.contains('on'),
      rect: document.querySelector('#qsTabOpts [data-edit=rect]').classList.contains('on') }));
    say(sh.tool === 'ellipse' && sh.on && !sh.rect, name + ': a shape tapped in the strip is picked ' + JSON.stringify(sh));
    await page.tap('#qsTabShapes');
    await page.waitForTimeout(300);
    say(await page.evaluate(() => !window.QSEdit.tool() && !document.getElementById('qsTabShapes').classList.contains('on')),
        name + ': Shapes tapped again puts the shape down');
    // Draw: PDF.js's ink, its colour and thickness in the strip
    await page.tap('#qsTabPj15');
    await page.waitForTimeout(500);
    const ink = await page.evaluate(() => ({ mode: window.PDFViewerApplication.pdfViewer.annotationEditorMode,
      on: document.getElementById('qsTabPj15').classList.contains('on'),
      params: (() => { const t = document.getElementById('editorInkParamsToolbar'); return !!t.closest('#qsTabOpts') && !!t.offsetParent; })() }));
    say(ink.mode === 15 && ink.on && ink.params, name + ': Draw: PDF.js\'s pen, its options in the strip ' + JSON.stringify(ink));
    await page.screenshot({ path: WORK + '/' + w + '-2draw.png' });
    await page.tap('#qsTabPj15');
    await page.waitForTimeout(400);
    say(await page.evaluate(() => window.PDFViewerApplication.pdfViewer.annotationEditorMode === 0), name + ': Draw tapped again puts the pen down');

    // ---- Edit off: no rail, the page fills the screen under the top row
    await page.tap('#qsWebEdit');
    await page.waitForTimeout(500);
    r = await room();
    say(!r.railOn && !r.optsOn && near(r.v[0], 0) && near(r.v[1], r.tb) && near(r.v[2], w),
        name + ': Edit off: no rail, the page fills the screen ' + JSON.stringify(r.v));

    // ---- the takeoff column, on the right as on the website
    await page.tap('#qsTakeoffBtn');
    await page.waitForTimeout(600);
    const to = await page.evaluate(() => { const p = document.getElementById('qsTakeoffPanel').getBoundingClientRect();
      const tbb = document.getElementById('toolbarContainer').getBoundingClientRect();
      const v = document.getElementById('viewerContainer').getBoundingClientRect();
      const c = document.getElementById('qsPageCtl').getBoundingClientRect();
      const small = [...document.querySelectorAll('#qsTakeoffPanel button, #qsTakeoffPanel select, #qsTakeoffPanel input:not([type=checkbox]):not([type=radio])')]
        .filter((x) => x.offsetParent).map((x) => { const r = x.getBoundingClientRect(); return { t: (x.textContent || x.id).trim().slice(0, 14), w: Math.round(r.width), h: Math.round(r.height) }; })
        .filter((x) => x.w < 44 || x.h < 44);
      return { right: p.right, left: p.left, top: p.top, w: p.width, tb: tbb.bottom, vRight: v.right, ctlRight: c.right, small,
        pressed: document.getElementById('qsTakeoffBtn').classList.contains('qsOn') }; });
    say(near(to.right, w) && near(to.top, to.tb) && near(to.vRight, w - to.w), name + ': takeoff column on the right, under the top row, the page beside it ' +
        JSON.stringify({ top: to.top, tb: to.tb, w: to.w }));
    say(to.pressed && to.ctlRight <= to.left - 8, name + ': Takeoff shows as picked; the page controls stay beside the column');
    const boxes = await page.evaluate((() => { const pn = document.getElementById('qsTakeoffPanel'); const top0 = pn.scrollTop; const out = ['qsEvery', 'qsSnap'].map((id) => { const b = document.getElementById(id); const l = b.closest('label'); l.scrollIntoView({ block: 'nearest' });
      const r = l.getBoundingClientRect(); const br = b.getBoundingClientRect();
      const hit = document.elementFromPoint(br.left + br.width / 2, Math.min(r.bottom - 2, br.top + br.height / 2 + 18));
      return { id, h: Math.round(r.height), w: Math.round(r.width), box: Math.round(br.height), hits: !!hit && l.contains(hit) }; }); pn.scrollTop = top0; return out; }));
    say(boxes.every((x) => x.h >= 44 && x.w >= 44 && x.hits), name + ': takeoff checkboxes: 44 pt tap area round each small box ' + JSON.stringify(boxes));
    say(!to.small.length, name + ': takeoff column controls at least 44 px' + (to.small.length ? ': ' + JSON.stringify(to.small.slice(0, 5)) : ''));
    say(await page.evaluate(() => !document.getElementById('qsWebEstimate2') || getComputedStyle(document.getElementById('qsWebEstimate2')).display === 'none'),
        name + ': no second Estimate / Service / Bid Tools in the takeoff column');
    await page.screenshot({ path: WORK + '/' + w + '-3takeoff.png' });
    await page.tap('#qsTakeoffBtn');
    await page.waitForTimeout(300);

    // ---- >>: print is there (save is on the row)
    await page.tap('#secondaryToolbarToggleButton');
    await page.waitForTimeout(300);
    const menu = await page.evaluate(() => [...document.querySelectorAll('#secondaryToolbar button')].filter((x) => x.offsetParent).map((x) => {
      const q = x.getBoundingClientRect(); const sp = x.querySelector('span'); const t = sp ? sp.getBoundingClientRect() : q;
      return { id: x.id, w: Math.round(q.width), h: Math.round(q.height), cut: t.right > q.right + 0.5 || t.height > 30, r: Math.round(q.right) }; }));
    // the job tools' order among themselves follows which script loads first; check the set, Print and PDF Tools first, Team Chat last
    const MENU_IDS = 'secondaryPrint,qsPdfMenu,qsMarkupsMenu,qsBidPrepMenu,qsAskMenu,qsBidBoardMenu,qsSyncMenu,qsHomeMenu,qsRfiMenuBtn,qsRfiListBtn,qsPunchMenuBtn,qsPunchListBtn,qsDailyMenuBtn,qsInspMenuBtn,qsWalkMenuBtn,qsCountMenuBtn,qs3DMenuBtn,qsClashMenuBtn,qsPrintPreviewMenu,qsSiteMenu,qsChatMenu,firstPage,lastPage,pageRotateCw,pageRotateCcw,qsOcrMenu,documentProperties,qsOfflineMenuBtn,qsAIMenuBtn,qsPrivacyMenu'.split(',');
    const got = menu.map((x) => x.id);
    say(got.slice(0, 2).join(',') === 'secondaryPrint,qsPdfMenu' && got.slice(-7).join(',') === MENU_IDS.slice(-7).join(',') && got.slice().sort().join(',') === MENU_IDS.slice().sort().join(','),
        name + ': >> is a short menu, Print first, then PDF Tools: ' + menu.map((x) => x.id).join(', '));
    say(menu.every((x) => x.w >= 240 && x.h >= 44 && !x.cut && x.r <= w), name + ': >> rows full width, finger-sized, names on one line, on screen' +
        (menu.some((x) => x.w < 240 || x.h < 44 || x.cut) ? ': ' + JSON.stringify(menu) : ''));
    await page.screenshot({ path: WORK + '/' + w + '-4more.png' });
    const sm = await page.evaluate(() => { const a = document.getElementById('qsSourceMenu'); const q = a.getBoundingClientRect();
      return { shown: !!a.offsetParent, h: Math.round(q.height), w: Math.round(q.width), r: Math.round(q.right), cut: a.querySelector('span').getBoundingClientRect().right > q.right + 0.5,
               tag: /quantisheet-source\/tree\/v\d/.test(a.href) }; });
    say(sm.shown && sm.h >= 44 && sm.w >= 240 && !sm.cut && sm.r <= w && sm.tag, name + ': >> ends with Source code (AGPL-3.0), finger-sized, linking to this build\'s tag ' + JSON.stringify(sm));
    await page.tap('#secondaryToolbarToggleButton');

    // ---- Fill & Sign: its bar under the top row, the page under it
    await page.tap('#qsWebSign');
    await page.waitForTimeout(600);
    const sg = await page.evaluate(() => { const R = (id) => document.getElementById(id).getBoundingClientRect();
      const btns = [...document.querySelectorAll('#qsSignBar button')].filter((x) => x.offsetParent).map((x) => x.getBoundingClientRect());
      return { on: document.body.classList.contains('qsSigning'), bar: [R('qsSignBar').top, R('qsSignBar').bottom].map(Math.round), tb: Math.round(R('toolbarContainer').bottom),
        v: Math.round(R('viewerContainer').top), vl: Math.round(R('viewerContainer').left), rail: getComputedStyle(document.getElementById('qsEditBar')).display,
        small: btns.filter((q) => q.height < 44 || q.right > innerWidth).length }; });
    say(sg.on && near(sg.bar[0], sg.tb) && near(sg.v, sg.bar[1]) && sg.vl === 0 && sg.rail === 'none' && sg.small === 0,
        name + ': Fill & Sign: its bar under the top row, the page under it, no rail ' + JSON.stringify(sg));
    await page.tap('#qsSignDone');
    await page.waitForTimeout(500);
    say(!errs.length, name + ': no page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));

    // ---- wider (a desktop window) and back, then a phone and back
    if (w === 820) {
      await page.setViewportSize({ width: 1400, height: 900 });
      await page.waitForTimeout(700);
      const desk = await page.evaluate(() => ({ tablet: document.body.classList.contains('qsTablet'),
        prev: !!document.getElementById('previous').closest('#toolbarViewerLeft'),
        font: !!document.getElementById('qsEditFont').closest('#qsEditBar'),
        rect: !!document.querySelector('[data-edit=rect]').closest('#qsEditBar'),
        label: document.querySelector('#qsEditBar [data-edit=select]').innerHTML,
        made: !!document.getElementById('qsTabShapes') }));
    say(!desk.tablet && desk.prev && desk.font && desk.rect && desk.label === 'Select' && !desk.made,
        'a desktop-wide window: the website\'s own layout, everything put back ' + JSON.stringify(desk));
      await page.setViewportSize({ width: 390, height: 800 });
      await page.waitForTimeout(700);
      const ph = await page.evaluate(() => ({ phone: document.body.classList.contains('qsPhone'), tablet: document.body.classList.contains('qsTablet'),
        font: !!document.getElementById('qsEditFont').closest('#qsOptStrip') }));
      say(ph.phone && !ph.tablet && ph.font, 'a phone width: the phone layout ' + JSON.stringify(ph));
      await page.setViewportSize({ width: 820, height: 1180 });
      await page.waitForTimeout(700);
      const back = await page.evaluate(() => ({ phone: document.body.classList.contains('qsPhone'), tablet: document.body.classList.contains('qsTablet'),
        font: !!document.getElementById('qsEditFont').closest('#qsTabOpts'), prev: !!document.getElementById('previous').closest('#qsPageCtl'),
        shapes: document.querySelectorAll('#qsTabShapes').length, scroll: document.documentElement.scrollWidth <= innerWidth }));
      say(!back.phone && back.tablet && back.font && back.prev && back.shapes === 1 && back.scroll, 'and back to an iPad: the iPad layout again ' + JSON.stringify(back));
      say(!errs.length, 'no page errors after the changes' + (errs.length ? ': ' + errs.join(' | ') : ''));
    }
    await ctx.close();
  }
  // every width from the 700 px switch up to 800, and either side of the
  // desktop switch: the whole top row on screen (chief, w6f: >> ran 4 px
  // past the right edge at 700)
  {
    const ctx = await browser.newContext({ viewport: { width: 800, height: 1000 }, hasTouch: true, isMobile: true });
    // the first-time error reports and statistics bar is answered (no):
    // telemetry_run.js tries the bar itself and that it covers no tool
    await ctx.addInitScript(() => { try { localStorage.setItem('qsTelemetry', JSON.stringify({ crash: false, usage: false })); } catch (e) { /* none */ } });
    const page = await ctx.newPage();
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.setInputFiles('#fileInput', PLAN);
    await page.waitForFunction(() => document.querySelector('.page canvas'), null, { timeout: 20000 });
    await page.waitForSelector('#qsWebBid', { state: 'attached', timeout: 20000 }).catch(() => {});
    await page.waitForTimeout(1000);
    const over = [];
    const widths = [];
    for (let x = 700; x <= 800; x += 2) widths.push(x);
    widths.push(699, 1024, 1100, 1180, 1199, 1366);
    for (const x of widths) {
      await page.setViewportSize({ width: x, height: 1000 });
      await page.waitForTimeout(150);
      const m = await page.evaluate((ids) => { const vis = ids.map((i) => document.getElementById(i)).filter((e) => e && e.offsetParent)
        .map((e) => e.getBoundingClientRect());
        return { tab: document.body.classList.contains('qsTablet'), phone: document.body.classList.contains('qsPhone'),
          right: Math.max(...vis.map((r) => r.right)), small: vis.filter((r) => r.width < 44 || r.height < 44).length,
          tops: new Set(vis.map((r) => Math.round(r.top))).size, sw: document.documentElement.scrollWidth }; },
        ['sidebarToggleButton'].concat(MENUS, RIGHT));
      const ok = x === 699 ? m.phone && !m.tab : m.tab && m.right <= x && m.sw <= x && m.small === 0 && m.tops === 1;
      if (!ok) over.push(x + ' ' + JSON.stringify(m));
    }
    say(!over.length, 'every width from 700 to 800 px (and 1024 to 1366): one top row, all of it on screen, 44 px' +
        (over.length ? ': ' + over.slice(0, 4).join(' | ') : ''));
    await ctx.close();
  }
  console.log('pictures in', WORK);
  await browser.close();
  srv.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.message); process.exit(1); });
