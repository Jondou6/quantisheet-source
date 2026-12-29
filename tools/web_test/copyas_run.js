// Copy As in the takeoff panel on QuantiSheet on the web (Dec 10), tried
// in a real (headless) browser:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/copyas_run.js DIR "a made-up.pdf" [desktop|phone]
//
// A made-up 20 x 20 ft area: Copy As gives its outline as an 80 ft length,
// an offset copy 2 ft outside is 24 x 24 ft, 15 ft inside is refused; a
// run gets a copy beside it. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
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
const PORT = 8795;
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
  const ctx = await browser.newContext(MODE === 'phone' ? devices['iPhone 13']
    : { viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount > 0 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  await page.evaluate(() => window.QSTakeoff.load({
    scales: [{ page: 0, all: false, ppu: 10, unit: 'ft', name: 'made up' }],
    marks: [
      { page: 0, type: 'area', group: 'Slab', pts: [[100, 500], [300, 500], [300, 700], [100, 700]] },
      { page: 0, type: 'length', group: 'Conduit', pts: [[350, 500], [450, 500], [450, 600]] }] }));
  await page.evaluate(() => window.QSTakeoff.open());
  const btn = (sel) => page.evaluate((sel) => document.querySelector(sel).click(), sel);
  say(await page.evaluate(() => !!document.querySelector("#qsTakeoffPanel button[data-tool='copy']")), 'the takeoff panel has Copy As');
  await btn("#qsTakeoffPanel button[data-tool='copy']");
  await page.waitForTimeout(300);
  // where a PDF point is on the screen
  const at = (x, y) => page.evaluate(([x, y]) => { const v = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const [sx, sy] = v.viewport.convertToViewportPoint(x, y); const r = v.div.querySelector('canvas').getBoundingClientRect();
    return [r.left + sx, r.top + sy]; }, [x, y]);
  const click = async (x, y) => { await page.evaluate(([x, y]) => { const v = window.PDFViewerApplication.pdfViewer.getPageView(0);
      const [sx, sy] = v.viewport.convertToViewportPoint(x, y); v.div.scrollIntoView(); const r = v.div.querySelector('canvas').getBoundingClientRect();
      window.scrollBy(0, 0); const c = document.getElementById('viewerContainer'); c.scrollTop += r.top + sy - c.clientHeight / 2 - c.getBoundingClientRect().top; }, [x, y]);
    await page.waitForTimeout(200); const p = await at(x, y);
    if (MODE === 'phone') await page.touchscreen.tap(p[0], p[1]); else await page.mouse.click(p[0], p[1]); await page.waitForTimeout(250); };
  await click(200, 600);
  say(await page.evaluate(() => !document.getElementById('qsCopy').hidden &&
    document.getElementById('qsCopyAs').textContent === 'Outline as a Length' &&
    document.getElementById('qsCopySide').options[0].value === 'Outside'), 'clicking the area offers its outline as a length, and Outside or Inside');
  const rows = () => page.evaluate(() => window.QSTakeoff.totals().map((r) => r.type + ' ' + r.group + ' ' + r.value.toFixed(1)).sort());
  await btn('#qsCopyAs');
  let r = await rows();
  say(r.includes('length Slab 80.0') && r.includes('area Slab 400.0'), 'the outline is an 80 ft length and the area is still there: ' + r.join(' | '));
  await page.evaluate(() => { const g = document.getElementById('qsGroup'); g.value = 'Footing'; g.dispatchEvent(new Event('input')); });
  await page.evaluate(() => { document.getElementById('qsCopyDist').value = "2'"; });
  await btn('#qsCopyOff');
  r = await rows();
  say(r.includes('area Footing 576.0'), 'an offset copy 2 ft outside is 24 x 24 ft, under the name typed: ' + r.join(' | '));
  await page.evaluate(() => { document.getElementById('qsCopyDist').value = '15'; document.getElementById('qsCopySide').value = 'Inside'; });
  const n0 = await page.evaluate(() => window.QSTakeoff.count());
  await btn('#qsCopyOff');
  say(await page.evaluate((n0) => window.QSTakeoff.count() === n0 && /no room/.test(document.getElementById('qsHint').textContent), n0),
      '15 ft inside a 20 ft square is refused, with the reason');
  await page.evaluate(() => { document.getElementById('qsCopyDist').value = '6"'; });
  await btn('#qsCopyOff');
  r = await rows();
  say(r.includes('area Footing 937.0') || r.some((x) => /^area Footing 9\d\d/.test(x)), '6 inches inside is added (19 x 19 = 361 more): ' + r.join(' | '));
  await btn('#qsUndo');
  r = await rows();
  say(r.includes('area Footing 576.0'), 'Undo takes the last copy off');
  // a room's outline as its walls: with a Wall height typed, Copy As gives wall area (Dec 22)
  await page.evaluate(() => { const g = document.getElementById('qsGroup'); g.value = 'Walls'; g.dispatchEvent(new Event('input'));
    document.getElementById('qsHeight').value = "9'"; });
  await click(200, 600);
  await btn('#qsCopyAs');
  r = await rows();
  say(r.includes('wall area Walls 720.0') || r.includes('wall area Walls 864.0'),
      'with a 9 ft Wall height the outline is wall area (80 ft x 9 = 720, or the 24 ft footing: 864): ' + r.join(' | '));
  await page.evaluate(() => { document.getElementById('qsHeight').value = ''; });
  await btn('#qsUndo');
  // the run
  await page.evaluate(() => { const g = document.getElementById('qsGroup'); g.value = ''; g.dispatchEvent(new Event('input')); });
  await click(400, 500);
  say(await page.evaluate(() => document.getElementById('qsCopyAs').textContent === 'As an Area' &&
    document.getElementById('qsCopySide').options[0].value === 'Left'), 'clicking the run offers Left or Right');
  await page.evaluate(() => { document.getElementById('qsCopyDist').value = '1'; document.getElementById('qsCopySide').value = 'Left'; });
  await btn('#qsCopyOff');
  r = await rows();
  say(r.includes('length Conduit 38.0'), 'a copy 1 ft to the left of a 20 ft run turning left is 18 ft (38 in all): ' + r.join(' | '));
  // Convert (Dec 23, as the desktop's Convert Selected To): in place of the first
  await btn('#qsUndo');
  await page.evaluate(() => window.QSTakeoff.load({
    scales: [{ page: 0, all: false, ppu: 10, unit: 'ft', name: 'made up' }],
    marks: [{ page: 0, type: 'area', group: 'Slab', pts: [[100, 500], [300, 500], [300, 700], [100, 700]] }] }));
  await click(200, 600);
  say(await page.evaluate(() => document.getElementById('qsConvert').textContent === 'Convert to a Length'), 'the area offers Convert to a Length');
  await btn('#qsConvert');
  r = await rows();
  say(r.join('|') === 'length Slab 80.0', 'converted: the area is now its 80 ft outline, and only that: ' + r.join(' | '));
  await btn('#qsUndo');
  r = await rows();
  say(r.join('|') === 'area Slab 400.0', 'Undo turns it back: ' + r.join(' | '));
  await page.evaluate(() => window.QSTakeoff.load({
    scales: [{ page: 0, all: false, ppu: 10, unit: 'ft', name: 'made up' }],
    marks: [{ page: 0, type: 'area', group: 'Slab', pts: [[100, 500], [300, 500], [300, 700], [100, 700]] },
            { page: 0, type: 'cutout', group: '', pts: [[150, 550], [200, 550], [200, 600]] }] }));
  await page.waitForTimeout(600);
  await click(280, 680);
  await btn('#qsConvert');
  r = await rows();
  say(r.some((x) => /^area Slab/.test(x)) && /cut-outs/.test(await page.textContent('#qsHint')), 'an area with cut-outs stays an area, with the reason: ' + r.join(' | '));
  await click(520, 300);
  say(await page.evaluate(() => document.getElementById('qsCopy').hidden), 'clicking empty paper puts the choices away');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
