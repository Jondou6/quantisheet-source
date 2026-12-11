// 3D Check View on QuantiSheet on the web (web-3d.js, Dec 10), tried in a
// real (headless) browser:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/view3d_made_up.py WORK
//     node tools/web_test/view3d_run.js DIR WORK desktop|phone|tablet
//
// A made-up takeoff (a slab measured twice, a wall run, a pipe run and
// two drains) is loaded on a made-up sheet. What is checked: the button
// is there, the shapes come back from the desktop's own code and are
// drawn, the double measurement is listed and lights up, the model turns,
// and the window fits the screen.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = process.argv[3] || '';
const MODE = process.argv[4] || 'desktop';
const SHOTS = '';
const FILE = path.join(WORK, 'Made-up Plan.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8799;
if (!FILE || !fs.existsSync(FILE)) { console.error('give the folder view3d_made_up.py wrote'); process.exit(2); }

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
  const ctx = await browser.newContext(MODE === 'phone' ? Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }) : MODE === 'tablet' ? Object.assign({}, devices['iPad (gen 7)'], { acceptDownloads: true }) : { viewport: { width: 1280, height: 800 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  const said = [];
  page.on('dialog', (d) => { said.push(d.message()); d.accept(); });
  const shot = async (name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'straighten-' + name + '.png') }); };
  const openPdf = async () => {
    await page.goto('http://127.0.0.1:' + PORT + '/');
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.setInputFiles('#fileInput', FILE);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount > 0 &&
      document.querySelector('.page canvas'), null, { timeout: 30000 });
    await page.waitForTimeout(800);
  };
  await openPdf();
  const js = (fn, a) => page.evaluate(fn, a);
  const SQ = [[100, 100], [300, 100], [300, 300], [100, 300]];
  await js((SQ) => window.QSTakeoff.load({ scales: [{ page: 0, all: false, ppu: 10, unit: 'ft', name: 'made up' }], marks: [
    { page: 0, type: 'area', group: 'Slab', pts: SQ }, { page: 0, type: 'area', group: 'Slab', pts: SQ },
    { page: 0, type: 'length', group: 'Wall', pts: [[100, 100], [300, 100], [300, 300]] },
    { page: 0, type: 'length', group: 'Pipe', pts: [[100, 300], [300, 300]] },
    { page: 0, type: 'count', group: 'Drain', pts: [[150, 150]] }, { page: 0, type: 'count', group: 'Drain', pts: [[250, 250]] }] }), SQ);
  await js(() => window.QSTakeoff.open && window.QSTakeoff.open());
  await page.waitForTimeout(300);
  say(await js(() => !!document.getElementById('qsWeb3d')), 'the takeoff panel has a 3D Check button');
  await js(() => document.getElementById('qsWeb3d').click());
  await page.waitForSelector('#qs3d canvas');
  try {
    await page.waitForFunction(() => { const s = window.QS3D.state().scene; return s && (s.count > 0 || /could not|isn't/.test(document.querySelector('#qs3d .side').textContent)); },
      null, { timeout: 240000 });
  } catch (e) { console.log('     still showing: ' + await js(() => document.querySelector('#qs3d .side').textContent)); }
  const sc = await js(() => { const s = window.QS3D.state().scene; return { count: s.count, faces: s.faces.length, size: s.size, unit: s.unit,
    checks: s.checks.map((c) => c.text), legend: s.legend.map((r) => r.group + ':' + r.n) }; });
  // 2 slabs (top + 4 sides each), 2 + 1 wall faces, 2 posts (top + 4 sides each)
  say(sc.count === 6 && sc.faces === 10 + 3 + 10 && sc.size === 20 && sc.unit === 'ft',
      'the shapes come back from the desktop code: ' + sc.count + ' measurements, ' + sc.faces + ' faces, ' + sc.size + ' ' + sc.unit + ' across');
  say(sc.checks.length === 1 && /"Slab" looks measured twice/.test(sc.checks[0]), 'the slab measured twice is listed: ' + sc.checks.join(' | '));
  say(sc.legend.join(',') === 'Drain:2,Pipe:1,Slab:2,Wall:1', 'the items are listed: ' + sc.legend.join(', '));
  const drawn = await js(() => Number(document.querySelector('#qs3d canvas').dataset.drawn));
  const ink = await js(() => { const c = document.querySelector('#qs3d canvas'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let n = 0; for (let i = 0; i < d.length; i += 4 * 97) if (!(d[i] > 240 && d[i + 1] > 240 && d[i + 2] > 240)) n++; return n; });
  say(drawn === sc.faces && ink > 50, 'every face is drawn on the canvas (' + drawn + ' faces, ink in ' + ink + ' sampled places)');
  const fit = await js(() => { const b = document.querySelector('#qs3d .box').getBoundingClientRect();
    const small = [...document.querySelectorAll('#qs3d button')].filter((x) => x.getBoundingClientRect().height < 35.5).length;
    const c = document.querySelector('#qs3d canvas').getBoundingClientRect();
    return [b.left >= -1 && b.right <= innerWidth + 1 && b.top >= -1 && b.bottom <= innerHeight + 1, small, Math.round(c.width), Math.round(c.height)]; });
  say(fit[0] && fit[1] === 0 && fit[2] > 150 && fit[3] > 120, 'the window fits the screen, buttons are finger-sized, the picture is ' + fit[2] + ' x ' + fit[3]);
  // tap the check: its two slabs light up red
  const chk = await page.$('#qs3d .chk');
  if (MODE === 'desktop') await chk.click(); else await chk.tap();
  say(await js(() => window.QS3D.state().mark.join(',') === '0,1' && document.querySelector('#qs3d .chk').classList.contains('on')),
      'tapping the note lights up the two slabs it is about');
  const red = await js(() => { const c = document.querySelector('#qs3d canvas'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let n = 0; for (let i = 0; i < d.length; i += 4 * 53) if (d[i] > 180 && d[i + 1] < 90 && d[i + 2] < 90) n++; return n; });
  say(red > 10, 'they are drawn in red (' + red + ' sampled places)');
  // views and turning
  await js(() => document.querySelector('#qs3d [data-a=plan]').click());
  say(await js(() => { const s = window.QS3D.state(); return s.yaw === 0 && s.pitch === 90; }), 'Plan looks straight down');
  await js(() => document.querySelector('#qs3d [data-a=corner]').click());
  const c = await page.$('#qs3d canvas');
  const bb = await c.boundingBox();
  if (MODE === 'desktop') {
    await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2); await page.mouse.down();
    await page.mouse.move(bb.x + bb.width / 2 + 60, bb.y + bb.height / 2 + 20, { steps: 4 }); await page.mouse.up();
  } else {
    await js(([x, y]) => { const c = document.querySelector('#qs3d canvas'); const ev = (t, dx, dy) => c.dispatchEvent(new PointerEvent(t,
      { clientX: x + dx, clientY: y + dy, pointerId: 7, pointerType: 'touch', bubbles: true }));
      c.setPointerCapture = () => {}; ev('pointerdown', 0, 0); ev('pointermove', 30, 10); ev('pointermove', 60, 20); ev('pointerup', 60, 20); },
      [bb.x + bb.width / 2, bb.y + bb.height / 2]);
  }
  const turned = await js(() => window.QS3D.state());
  say(Math.abs(turned.yaw - 65) < 1 && Math.abs(turned.pitch - 43) < 1, 'dragging turns the model (now ' + Math.round(turned.yaw) + ', ' + Math.round(turned.pitch) + ')');
  await js(() => document.querySelector('#qs3d [data-a=in]').click());
  say(await js(() => window.QS3D.state().zoom === 1.25), 'the + button zooms in');
  // lengths as ribbons
  await js(() => { const w = document.querySelector('#qs3d [data-a=walls]'); w.checked = false; w.dispatchEvent(new Event('change')); });
  await page.waitForFunction(() => { const s = window.QS3D.state().scene; return s && s.faces && s.faces.some((f) => f.kind === 'wall' && f.pts[2][2] < 1); }, null, { timeout: 60000 });
  say(true, 'unticking Lengths as walls lays the runs down as low ribbons');
  await js(() => document.querySelector('#qs3d [data-a=close]').click());
  say(await js(() => !document.getElementById('qs3d')), 'Close closes it');
  // a page with nothing on it says so
  await js(() => window.QSTakeoff.load({ scales: [], marks: [] }));
  await js(() => window.QS3D.open());
  await page.waitForFunction(() => { const s = window.QS3D.state().scene; return s && s.count === 0; }, null, { timeout: 60000 });
  say(await js(() => Number(document.querySelector('#qs3d canvas').dataset.drawn) === 0 && /Nothing stands out/.test(document.querySelector('#qs3d .side').textContent)),
      'a page with no takeoff says there is nothing yet');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
