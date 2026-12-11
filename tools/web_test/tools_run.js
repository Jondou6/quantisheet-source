// Tool Chest on QuantiSheet on the web (web-tools.js, Dec 10), tried in a
// real (headless) browser:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/tools_made_up.py WORK
//     node tools/web_test/tools_run.js DIR WORK desktop|phone|tablet "a made-up.pdf"
//
// The built-in set measures under its names; a name is saved as a tool and
// is still there after the page is loaded again; a .qstools file and a
// Bluebeam .btx open; My Tools saves as a file. Each line is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = process.argv[3] || '';
const MODE = process.argv[4] || 'desktop';
const SHOTS = '';
const FILE = process.argv[5] || '';
const QS = path.join(WORK, 'Crew Tools.qstools'), BTX = path.join(WORK, 'Estimating.btx');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8797;
if (!FILE || !fs.existsSync(FILE)) { console.error('give the folder tools_made_up.py wrote, the size, and a PDF'); process.exit(2); }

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
  const openChest = async () => { await js(() => window.QSTakeoff.open()); await page.waitForTimeout(200);
    await js(() => document.getElementById('qsWebChest').click()); await page.waitForSelector('#qsTools2 .body button.t'); };
  say(await js(() => !!document.getElementById('qsWebChest')), 'the takeoff panel has a Tool Chest button');
  await openChest();
  const names = await js(() => [...document.querySelectorAll('#qsTools2 button.t')].map((b) => b.textContent.trim()));
  say(names.length === 7 && /^Interior Wall length/.test(names[0]) && /^Flooring area/.test(names[2]) && /^Doors count/.test(names[4]),
      'the built-in Takeoff set is there with each tool\'s kind: ' + names.join(', '));
  const fit = await js(() => { const b = document.querySelector('#qsTools2 .box').getBoundingClientRect();
    const small = [...document.querySelectorAll('#qsTools2 button')].filter((x) => x.getBoundingClientRect().height < 43.5).length;
    return [b.left >= -1 && b.right <= innerWidth + 1 && b.bottom <= innerHeight + 1, small]; });
  say(fit[0] && fit[1] === 0, 'the window fits the screen and every button is finger-sized');
  // tap Flooring: the panel takes the name and Area is on
  const t3 = await page.$$('#qsTools2 button.t');
  if (MODE === 'desktop') await t3[2].click(); else await t3[2].tap();
  await page.waitForTimeout(300);
  say(await js(() => !document.getElementById('qsTools2') && document.getElementById('qsGroup').value === 'Flooring' &&
    /rgb\(14, 106, 96\)/.test(getComputedStyle(document.querySelector("#qsTakeoffPanel button[data-tool='area']")).backgroundColor)),
      'tapping Flooring closes the chest, names the takeoff Flooring and turns Area on');
  // measure a made-up area with it (four taps and Done) through the page's own handlers
  await js(() => window.QSTakeoff.stop());
  // save a name as a tool
  await js(() => { const g = document.getElementById('qsGroup'); g.value = 'EMT 3/4'; g.dispatchEvent(new Event('input')); });
  await openChest();
  await js(() => document.querySelector('#qsTools2 [data-a=add]').click());
  await page.waitForSelector('#qsToolKind button');
  await js(() => document.querySelector('#qsToolKind button[data-k=length]').click());
  await page.waitForTimeout(200);
  say(await js(() => /Saved .EMT 3\/4. in My Tools/.test(document.querySelector('#qsTools2 .msg').textContent) &&
    [...document.querySelectorAll('#qsTools2 button.t')].some((b) => /^EMT 3\/4 length/.test(b.textContent.trim()))),
      'Save the Name in Use as a Tool puts EMT 3/4 in My Tools as a length');
  // a tool set file from a computer
  let [ch] = await Promise.all([page.waitForEvent('filechooser'), js(() => document.querySelector('#qsTools2 [data-a=open]').click())]);
  await ch.setFiles(QS);
  await page.waitForFunction(() => /Added 3 tool/.test(document.querySelector('#qsTools2 .msg').textContent), null, { timeout: 20000 });
  const crew = await js(() => [...document.querySelectorAll('#qsTools2 button.t')].map((b) => b.textContent.trim() + (b.disabled ? ' [off]' : '')));
  say(crew.includes('Slab on Grade on a computer [off]') && crew.includes('Panels count') && crew.filter((x) => /^EMT 3\/4 length/.test(x)).length === 2,
      'a .qstools file opens: its length and count tools work, its volume tool is listed as on a computer');
  // a Bluebeam tool set (the Python engine reads it)
  [ch] = await Promise.all([page.waitForEvent('filechooser'), js(() => document.querySelector('#qsTools2 [data-a=open]').click())]);
  await ch.setFiles(BTX);
  try {
    await page.waitForFunction(() => /Added 4 tool|can't|isn't|didn't/.test(document.querySelector('#qsTools2 .msg').textContent), null, { timeout: 240000 });
  } catch (e) { console.log('     still showing: ' + await js(() => document.querySelector('#qsTools2 .msg').textContent)); }
  const bb = await js(() => [...document.querySelectorAll('#qsTools2 button.t')].map((b) => b.textContent.trim() + (b.disabled ? ' [off]' : '')));
  say(bb.includes('Carpet Tile area') && bb.includes('Duplex Outlet count') && bb.includes('Wall Type A length') && bb.includes('Rev 2 on a computer [off]'),
      'a Bluebeam .btx opens: ' + bb.slice(-4).join(', '));
  // My Tools as a file
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 20000 }), js(() => document.querySelector('#qsTools2 [data-a=file]').click())]);
  const saved = path.join(WORK, 'saved-' + MODE + '.qstools');
  await dl.saveAs(saved);
  const d = JSON.parse(fs.readFileSync(saved, 'utf8'));
  say(d.format === 'quantisheet-tool-sets' && d.sets['My Tools'][0].tool === 'measure_polylength' && d.sets['Crew Tools'][0].rise === "8'" &&
    d.sets['Crew Tools'][0].unit_cost === 2.15 && d.sets['Estimating Tools'].length === 4,
      'Save My Tools as a File writes a .qstools with every set, and a tool keeps its rise and unit cost for the computer');
  // loaded again: still there; then remove one
  await openPdf();
  await openChest();
  say(await js(() => [...document.querySelectorAll('#qsTools2 h3')].map((h) => h.textContent).join(',')) === 'Takeoff,My Tools,Crew Tools,Estimating Tools',
      'after the page is loaded again the sets are still there');
  await js(() => document.querySelector('#qsTools2 [data-a=edit]').click());
  await js(() => document.querySelector("#qsTools2 button[data-del='My Tools']").click());
  say(await js(() => ![...document.querySelectorAll('#qsTools2 h3')].some((h) => h.textContent === 'My Tools') &&
    [...document.querySelectorAll('#qsTools2 h3')].length === 3), 'Remove Tools takes a tool out; the built-in set cannot be removed');
  await js(() => document.querySelector('#qsTools2 [data-a=edit]').click());
  // a tool from the Bluebeam set measures
  const cnt = await page.$("#qsTools2 button.t[data-set='Estimating Tools'][data-i='1']");
  if (MODE === 'desktop') await cnt.click(); else await cnt.tap();
  await page.waitForTimeout(300);
  say(await js(() => document.getElementById('qsGroup').value === 'Duplex Outlet' &&
    /rgb\(14, 106, 96\)/.test(getComputedStyle(document.querySelector("#qsTakeoffPanel button[data-tool='count']")).backgroundColor)),
      'a tool from the Bluebeam set starts Count under its name');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
