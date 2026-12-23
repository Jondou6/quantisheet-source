// Slip Sheet (Carry Takeoff Forward) on QuantiSheet on the web (Dec 22): PDF Tools > Pages >
// Compare Revisions with the newer issue, then Slip Sheet puts the newer drawings in under the takeoff,
// in a real (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/slip_run.js DIR "older set.pdf" "newer issue.pdf" [desktop|ipad|phone]
//
// Made-up sets (tests/test_web_slip_sheet_dec22.py makes them): A1.1 and A2.1 with a slab and a room slab taken off;
// the newer issue adds a room on A1.1 and a sheet A3.1. The room slab is listed to re-measure.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = process.argv[3];
const MODE = process.argv[5] || "desktop";
const SHOTS = process.argv[6] || null;
const NEWER = process.argv[4];
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8805;
if (!FILE || !fs.existsSync(FILE)) { console.error('give a PDF to open'); process.exit(2); }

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
  const ctx = await browser.newContext(MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = [];
  page.on('dialog', (dl) => { asked.push(dl.message()); if (/Which is the newer issue/.test(dl.message())) dl.dismiss(); else dl.accept(); });
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  if (MODE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForFunction(() => window.QSTakeoff && window.QSTakeoff.data().marks.length === 2, null, { timeout: 30000 });
  say(true, MODE + ': the older set opens with its two takeoff marks');
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  await page.evaluate(() => window.QSPdfTools.open('pages'));
  await page.waitForSelector('#qsPdf [data-a=compare]', { timeout: 30000 });
  const fc = page.waitForEvent('filechooser', { timeout: 30000 });
  await tap('#qsPdf [data-a=compare]');
  await (await fc).setFiles(NEWER);
  await page.waitForSelector('#qsPdf [data-a=slip]', { timeout: 400000 });
  say(true, MODE + ': with the open PDF the older one, Compare offers Slip Sheet');
  await tap('#qsPdf [data-a=slip]');
  await page.waitForSelector('#qsPdf table.slip', { timeout: 400000 });
  const head = await page.textContent('#qsPdf .hid-head');
  say(/Updated 2 sheet\(s\), added 1 new sheet/.test(head) && /1 takeoff\(s\) sit on changed areas/.test(head), MODE + ': ' + head.trim().slice(0, 110));
  say(asked.some((a) => /Put the newer drawings into this document/.test(a)), MODE + ': it asks first, as the desktop does');
  const aff = await page.$$eval('#qsPdf table.aff tr', (r) => r.map((x) => x.textContent));
  say(aff.length === 2 && /Room slab/.test(aff[1]) && /600\.00 sq ft/.test(aff[1]) && /A1\.1/.test(aff[1]), MODE + ': re-measure list: ' + (aff[1] || ''));
  await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 3, null, { timeout: 60000 });
  const st = await page.evaluate(async () => {
    const pd = window.PDFViewerApplication.pdfDocument;
    const t1 = (await (await pd.getPage(1)).getTextContent()).items.map((i) => i.str).join(' ');
    const t3 = (await (await pd.getPage(3)).getTextContent()).items.map((i) => i.str).join(' ');
    const oc = await pd.getOptionalContentConfig();
    const groups = Object.entries(oc.getGroups() || {}).map(([id, g]) => g.name + ':' + (g.visible ? 'on' : 'off'));
    const a = await (await pd.getPage(1)).getAnnotations();
    return { t1, t3, groups, clouds: a.filter((x) => /Changed in/.test((x.contentsObj && x.contentsObj.str) || '')).length,
             marks: window.QSTakeoff.data().marks.length };
  });
  say(/NEW ROOM/.test(st.t1) && /A3\.1/.test(st.t3), MODE + ': sheet 1 shows the newer drawing and A3.1 is added at the end');
  say(st.groups.some((g) => /^Previous drawing \(.*\):off$/.test(g)), MODE + ': the old drawing is a hidden layer (' + st.groups.join(', ') + ')');
  say(st.clouds >= 1, MODE + ': the changes are clouded (' + st.clouds + ')');
  say(st.marks === 2, MODE + ': the takeoff is still there (' + st.marks + ' marks)');
  // the room slab is marked "Check - drawing revised" in the takeoff (Dec 22)
  await page.waitForFunction(() => window.QSTakeoff.revised() === 1, null, { timeout: 30000 });
  const rv = await page.evaluate(() => ({ n: window.QSTakeoff.revised(), which: window.QSTakeoff.data().marks.filter((m) => m.revised).map((m) => m.group),
    halo: document.querySelectorAll('svg.qsTakeoff .qsRevised').length, line: (document.querySelector('#qsRevised') || {}).textContent || '' }));
  say(rv.n === 1 && rv.which[0] === 'Room slab' && /Check - drawing revised: 1 measurement/.test(rv.line), MODE + ': the room slab is marked to check (' + rv.line.slice(0, 70) + ', ' + rv.halo + ' outline)');
  // the Revision Log (the desktop's window): the slip sheet is revision 1
  await tap('#qsPdf [data-a=revlog]');
  await page.waitForSelector('#qsCalc[data-dialog=revlog] .rows table tr td', { timeout: 240000 });
  const log = await page.$$eval('#qsCalc[data-dialog=revlog] .rows table', (ts) => [...ts[0].querySelectorAll('tr')].map((t) => t.textContent));
  say(log.some((r) => /^1Made-up set rev 1/.test(r.replace(/\s+/g, ''))) || log.some((r) => /Made-up set rev 1/.test(r)),
      MODE + ': the Revision Log shows the slip sheet as a revision (' + (log[1] || '').replace(/\s+/g, ' ').slice(0, 60) + ')');
  const btns = await page.$$eval('#qsCalc[data-dialog=revlog] .rows button', (b) => b.map((x) => x.textContent));
  const row1 = (log[1] || '').replace(/\s+/g, ' ');
  say(/2026-\d\d-\d\d ?2 ?1 ?1 ?\$/.test(row1) || /2\s*1\s*1\s*\$/.test(row1), MODE + ': sheets changed 2, flagged 1, still to check 1 (' + row1.slice(0, 60) + ')');
  say(btns.some((b) => /Record a Revision/.test(b)) && !btns.some((b) => /Show Takeoffs to Check/.test(b)), MODE + ': with Record a Revision, and no button that needs the computer');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  await page.evaluate(() => { const c = document.querySelector('#qsCalc [data-x=close]'); if (c) c.click(); });
  const cleared = await page.evaluate(() => { window.QSTakeoff.clearRevised(); return window.QSTakeoff.revised(); });
  say(cleared === 0, MODE + ': Mark All Checked clears it');
  say(!errs.length, MODE + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await browser.close(); srv.close();
  console.log(bad ? bad + ' failed' : 'all passed');
  process.exit(bad ? 1 : 0);
})();
