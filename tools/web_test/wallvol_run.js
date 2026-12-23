// Wall area and volume on QuantiSheet on the web (Dec 22), tried in a real
// (headless) browser at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/wallvol_run.js DIR "a made-up.pdf" [desktop|ipad|phone]
//
// A made-up 20 ft run at a 9'-6" wall height is 190 sq ft of wall; a
// 20 x 20 ft area 4" deep is 4.94 cu yd; the Tool Chest's Volume tool fills
// in Depth. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = process.argv[3];
const MODE = process.argv[4] || 'desktop';
const SHOTS = process.argv[5] || null;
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
  const ctx = await browser.newContext(MODE === 'phone' ? devices['iPhone 13'] : MODE === 'ipad' ? devices['iPad Pro 11']
    : { viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount > 0 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  await page.evaluate(() => window.QSTakeoff.load({ scales: [{ page: 0, all: false, ppu: 10, unit: 'ft', name: 'made up' }], marks: [] }));
  await page.evaluate(() => window.QSTakeoff.open());
  await page.waitForTimeout(300);
  const btn = (sel) => page.evaluate((sel) => document.querySelector(sel).click(), sel);
  const seen = (sel) => page.evaluate((sel) => { const e = document.querySelector(sel); if (!e) return false; const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; }, sel);
  say(await seen('#qsHeight') && await seen('#qsDepth'), MODE + ': Wall height and Depth show in the takeoff panel');
  const at = (x, y) => page.evaluate(([x, y]) => { const v = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const [sx, sy] = v.viewport.convertToViewportPoint(x, y); const r = v.div.querySelector('canvas').getBoundingClientRect();
    return [r.left + sx, r.top + sy]; }, [x, y]);
  const click = async (x, y) => { await page.evaluate(([x, y]) => { const v = window.PDFViewerApplication.pdfViewer.getPageView(0);
      const [sx, sy] = v.viewport.convertToViewportPoint(x, y); v.div.scrollIntoView(); const r = v.div.querySelector('canvas').getBoundingClientRect();
      const c = document.getElementById('viewerContainer'); c.scrollTop += r.top + sy - c.clientHeight / 2 - c.getBoundingClientRect().top; }, [x, y]);
    await page.waitForTimeout(200); const p = await at(x, y);
    if (MODE === 'phone') await page.touchscreen.tap(p[0], p[1]); else await page.mouse.click(p[0], p[1]); await page.waitForTimeout(300); };
  const name = (v) => page.evaluate((v) => { const g = document.getElementById('qsGroup'); g.value = v; g.dispatchEvent(new Event('input')); }, v);
  const rows = () => page.evaluate(() => window.QSTakeoff.totals().map((r) => r.type + ' ' + r.group + ' ' + r.value.toFixed(2) + ' ' + r.unit).sort());
  // taps land within a fraction of a point (a finger: a bit more): within 2%
  const near = (r, type, group, want, unit) => r.some((x) => { const m = x.match(/^(.+) (\S+) ([\d.]+) (.+)$/);
    return m && m[1] === type && m[2] === group && m[4] === unit && Math.abs(Number(m[3]) - want) <= want * 0.02; });
  // a drywall run at 9'-6"
  await name('Drywall');
  await page.fill('#qsHeight', "9'-6\"");
  await btn("#qsTakeoffPanel button[data-tool='length']");
  await click(100, 300); await click(300, 300);
  await btn('#qsDone');
  let r = await rows();
  say(near(r, 'wall area', 'Drywall', 190, 'sq ft'), MODE + ': a 20 ft run at 9\'-6" is 190 sq ft of wall: ' + r.join(' | '));
  const panelText = await page.textContent('#qsTotals');
  say(/Drywall - wall area: 1(89|90)\.\d\d sq ft/.test(panelText), MODE + ': the totals list says so: ' + panelText.slice(0, 80));
  const lab = await page.evaluate(() => [...document.querySelectorAll('svg text')].map((t) => t.textContent).join(' | '));
  say(/ft x 9'-6" = 1(89|90)\.\d\d sq ft wall/.test(lab), MODE + ': the label on the drawing shows the working: ' + lab.slice(0, 90));
  // a slab 4" deep
  await name('Slab');
  await page.fill('#qsHeight', '');
  await page.fill('#qsDepth', '4"');
  await btn("#qsTakeoffPanel button[data-tool='area']");
  await click(100, 400); await click(300, 400); await click(300, 600); await click(100, 600);
  await btn('#qsDone');
  r = await rows();
  say(near(r, 'volume', 'Slab', 4.94, 'cu yd'), MODE + ': a 20 x 20 ft area 4" deep is 4.94 cu yd: ' + r.join(' | '));
  // a roof facet at 6/12: 400 sq ft plan is 447.21 sq ft on the slope
  await name('Roof');
  await page.fill('#qsDepth', '');
  await page.fill('#qsPitch', '6/12');
  // Area is still picked after Done (a second tap would put it down)
  if (!(await page.evaluate(() => document.querySelector("#qsTakeoffPanel button[data-tool='area']").style.color === 'rgb(255, 255, 255)')))
    await btn("#qsTakeoffPanel button[data-tool='area']");
  await click(400, 400); await click(600, 400); await click(600, 600); await click(400, 600);
  await btn('#qsDone');
  r = await rows();
  say(near(r, 'roof area', 'Roof', 447.21, 'sq ft'), MODE + ': a 20 x 20 ft roof at 6/12 is 447 sq ft on the slope: ' + r.join(' | '));
  await page.fill('#qsPitch', '');
  // conduit: a 20 ft run with a 10' drop is 30 ft
  await name('Conduit');
  await page.fill('#qsRise', "10'");
  await btn("#qsTakeoffPanel button[data-tool='length']");
  await click(100, 700); await click(300, 700);
  await btn('#qsDone');
  r = await rows();
  say(near(r, 'length', 'Conduit', 30, 'ft'), MODE + ': a 20 ft run with a 10\' drop is 30 ft: ' + r.join(' | '));
  await page.fill('#qsRise', '');
  // a 20 ft wall 10' high less a 3x7 door: 200 - 21 = 179 sq ft
  await name('Partition');
  await page.fill('#qsHeight', "10'");
  await page.fill('#qsOpen', '3x7');
  // Length is still picked after the conduit's Done
  if (!(await page.evaluate(() => document.querySelector("#qsTakeoffPanel button[data-tool='length']").style.color === 'rgb(255, 255, 255)')))
    await btn("#qsTakeoffPanel button[data-tool='length']");
  await click(400, 700); await click(600, 700);
  await btn('#qsDone');
  r = await rows();
  say(near(r, 'wall area', 'Partition', 179, 'sq ft'), MODE + ': a 20 x 10 ft wall less a 3x7 door is 179 sq ft: ' + r.join(' | '));
  const dd = await page.evaluate(() => window.QSTakeoff.data().marks);
  say(dd.some((m) => m.openings === 21 && m.openings_unit === 'ft'), MODE + ': the job carries the openings for the computer');
  await page.fill('#qsOpen', ''); await page.fill('#qsHeight', '');
  await page.evaluate(() => window.QSTakeoff.takeWith('Wall', 'length', { tool: 'measure_wall', height: "9'", openings: '3x7 x2' }));
  say((await page.inputValue('#qsOpen')) === '3x7 x2', MODE + ': a wall tool with openings fills them in');
  await page.evaluate(() => window.QSTakeoff.takeWith('Base', 'length', { tool: 'measure_polylength' }));
  say((await page.inputValue('#qsOpen')) === '', MODE + ': a plain tool clears them');
  // a vertical scale: 10 points to the foot across, 100 up (Vertical by two points: 20 ft up is 200 points)
  await page.click('#qsCalY');
  await click(800, 100); await click(805, 300);
  await page.fill('#qsCalLen', "2'");
  await page.click('#qsCalOk');
  // the runs already taken keep their own scale (it asks, as for any new scale)
  say(await seen('#qsRescale'), MODE + ': it asks about the runs already taken');
  await page.click('#qsRescaleKeep');
  const vs = await page.evaluate(() => window.QSTakeoff.data().scales[0]);
  say(vs && Math.abs(vs.ppu_y - 100) <= 2 && vs.ppu === 10 && vs.y_axis === 'y', MODE + ': Vertical by two points sets 100 points to the foot up the page: ' + JSON.stringify(vs));
  say(/vertical (9\.9\d*|10(\.0\d*)?)x/.test(await page.textContent('#qsScaleNow')), MODE + ': the scale line says vertical about 10x');
  await page.selectOption('#qsPresetY', 'same');
  if (await seen('#qsRescale')) await page.click('#qsRescaleKeep');
  const vs2 = await page.evaluate(() => window.QSTakeoff.data().scales[0]);
  say(vs2 && !vs2.ppu_y && vs2.ppu === 10, MODE + ': Same as across puts it back to one scale');
  // what goes to QuantiSheet on a computer: the clicks and the depth, no quantity
  const d = await page.evaluate(() => window.QSTakeoff.data().marks);
  say(d.some((m) => m.type === 'length' && m.height === 9.5 && m.height_unit === 'ft') &&
      d.some((m) => m.type === 'area' && m.depth === 4 && m.depth_unit === 'in') && d.some((m) => m.pitch === 6), MODE + ': the job carries the height and depth for the computer');
  // the Tool Chest's Volume tool fills in Depth
  await page.evaluate(() => window.QSTakeoff.takeWith('Footing', 'area', { tool: 'measure_volume', depth: '1\'-6"' }));
  say((await page.inputValue('#qsDepth')) === '1\'-6"' && (await page.inputValue('#qsHeight')) === '', MODE + ': a Volume tool fills in Depth');
  await page.evaluate(() => window.QSTakeoff.takeWith('Base', 'length', { tool: 'measure_polylength' }));
  say((await page.inputValue('#qsDepth')) === '', MODE + ': a plain tool clears it');
  if (SHOTS) await page.screenshot({ path: SHOTS });
  say(errs.length === 0, MODE + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
