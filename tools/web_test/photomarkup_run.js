// Mark Up Photo on QuantiSheet on the web (Dec 23): a photo picked for a
// daily log (the same picker as punch items) marked up with a box, an arrow
// (undone) and words, burned into the photo and saved in the PDF; Cancel
// keeps it as it was. Computer, iPad, iPhone and Android sizes:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/photomarkup_run.js DIR PLAN.pdf [SHOTS]
//
// PLAN.pdf: any made-up two-page drawing (see rfipin_run.js). SHOTS: a folder for screenshots.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PLAN = path.resolve(process.argv[3] || 'plan.pdf');
const SHOTS = process.argv[4] ? path.resolve(process.argv[4]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8789, URL = 'http://127.0.0.1:' + PORT + '/';

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); } }

async function open(browser, opts) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  // the site's own logo (/img/mark.png) is beside /app/ on the real site, not in DIR
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text()); });
  page.on('response', (r) => { if (r.status() === 404 && !/\/img\/mark\.png$/.test(r.url())) errs.push('404: ' + r.url()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  return { ctx, page, errs };
}

// a spot on page 1, 30% across and 40% down its drawing
async function spot(page) {
  return page.evaluate(() => {
    const d = document.querySelector('.page[data-page-number="1"] .canvasWrapper') || document.querySelector('.page[data-page-number="1"]');
    const r = d.getBoundingClientRect();
    return { x: r.left + r.width * 0.3, y: r.top + Math.min(r.height * 0.4, (innerHeight - r.top) * 0.5) };
  });
}

async function fill(page, title, tap) {
  await page.waitForSelector('#qsRfi #qsRfiT', { state: 'visible', timeout: 10000 });
  await page.fill('#qsRfiT', title);
  await page.fill('#qsRfiQ', 'Which depth governs at grid C-4?');
  await page.fill('#qsRfiA', 'Architect');
  await page.fill('#qsRfiD', '2026-12-20');
  if (tap) await page.tap('#qsRfi [data-a=add]'); else await page.click('#qsRfi [data-a=add]');
  await page.waitForFunction(() => !document.getElementById('qsRfi'), null, { timeout: 240000 });
  await page.waitForTimeout(800);
}

// a spot on page 1, 30% across and 40% down its drawing
async function spot(page) {
  return page.evaluate(() => {
    const d = document.querySelector('.page[data-page-number="1"] .canvasWrapper') || document.querySelector('.page[data-page-number="1"]');
    const r = d.getBoundingClientRect();
    return { x: r.left + r.width * 0.3, y: r.top + Math.min(r.height * 0.4, (innerHeight - r.top) * 0.5) };
  });
}

// the pins on page 1 (PDF.js reads the PDF's own note annotations)
async function pins(page) {
  return page.evaluate(async () => {
    const d = window.PDFViewerApplication.pdfDocument;
    const a = await (await d.getPage(1)).getAnnotations();
    return a.filter((x) => x.subtype === 'Text').map((x) => ({ text: (x.contentsObj || {}).str || x.contents || '', rect: x.rect }));
  });
}

// a phone photo (made up) and a made-up 360 photo, 2:1
async function pictures(page) {
  return page.evaluate(async () => {
    const mk = async (w, h, c) => {
      const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
      const g = cv.getContext('2d');
      for (let i = 0; i < 8; i++) { g.fillStyle = 'hsl(' + (i * 45 + c) + ',70%,55%)'; g.fillRect(i * w / 8, 0, w / 8, h); }
      g.fillStyle = '#fff'; g.fillRect(0, h * 0.7, w, h * 0.3);
      const b = await new Promise((r) => cv.toBlob(r, 'image/jpeg', 0.8));
      return Array.from(new Uint8Array(await b.arrayBuffer()));
    };
    return { photo: await mk(800, 600, 0), pano: await mk(4096, 2048, 20) };
  });
}



// the photo picked for the item, read back: the pixel at (x, y) of photo i
async function pixel(page, i, x, y) {
  return page.evaluate(async ([i, x, y]) => {
    const im = document.querySelectorAll('#qsField .media .ph img')[i];
    const b = await (await fetch(im.src)).blob();
    const bm = await createImageBitmap(b);
    const c = document.createElement('canvas'); c.width = bm.width; c.height = bm.height;
    const g = c.getContext('2d'); g.drawImage(bm, 0, 0);
    return { size: [bm.width, bm.height], rgb: Array.from(g.getImageData(x, y, 1, 1).data.slice(0, 3)) };
  }, [i, x, y]);
}

// drag on the markup canvas from (ax, ay) to (bx, by), in photo fractions
async function drag(page, ax, ay, bx, by) {
  const r = await page.evaluate(() => { const b = document.querySelector('#qsMarkup canvas').getBoundingClientRect(); return { x: b.left, y: b.top, w: b.width, h: b.height }; });
  await page.mouse.move(r.x + r.w * ax, r.y + r.h * ay);
  await page.mouse.down();
  for (let s = 1; s <= 6; s++) await page.mouse.move(r.x + r.w * (ax + (bx - ax) * s / 6), r.y + r.h * (ay + (by - ay) * s / 6));
  await page.mouse.up();
}

async function run(browser, label, opts, phone) {
  const { ctx, page, errs } = await open(browser, opts);
  const pics = await pictures(page);
  const photo = { name: 'deck.jpg', mimeType: 'image/jpeg', buffer: Buffer.from(pics.photo) };
  const tap = (sel) => phone ? page.tap(sel) : page.click(sel);
  await page.evaluate(() => window.QSField.dayForm(null, {}));
  await page.waitForSelector('#qsDlDate');
  await page.fill('#qsDlWork', 'Tile at the shower curb');
  await page.setInputFiles('#qsField .pickph', photo);
  await page.waitForFunction(() => document.querySelectorAll('#qsField .media .ph').length === 1, null, { timeout: 20000 });
  say(await page.$('#qsField .media .ph button[data-m="0"]') !== null, label + ': each picked photo has a Mark Up button');
  const before = await pixel(page, 0, 400, 150);
  await tap('#qsField .media .ph button[data-m="0"]');
  await page.waitForSelector('#qsMarkup canvas', { state: 'visible' });
  await page.waitForTimeout(300);
  const tools = await page.evaluate(() => [...document.querySelectorAll('#qsMarkup [data-t]')].map((b) => b.textContent));
  say(tools.join(',') === 'Pen,Arrow,Circle,Box,Text', label + ': the tools ' + tools.join(', '));
  const fits = await page.evaluate(() => { const r = document.querySelector('#qsMarkup canvas').getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1 && r.width > 100; });
  say(fits, label + ': the photo fits the screen');
  // a red box around the middle, then a black arrow, then Undo the arrow
  await tap('#qsMarkup [data-t=box]');
  await drag(page, 0.3, 0.1, 0.7, 0.5);
  await tap('#qsMarkup [data-c="#111111"]');
  await tap('#qsMarkup [data-t=arrow]');
  await drag(page, 0.1, 0.9, 0.4, 0.6);
  say(await page.evaluate(() => window.QSMarkup.marks()) === 2, label + ': two marks drawn');
  await tap('#qsMarkup [data-a=undo]');
  // words in yellow
  await tap('#qsMarkup [data-c="#ffd60a"]');
  await tap('#qsMarkup [data-t=text]');
  await page.fill('#qsMarkup .words', 'Cracked');
  const r = await page.evaluate(() => { const b = document.querySelector('#qsMarkup canvas').getBoundingClientRect(); return { x: b.left + b.width * 0.1, y: b.top + b.height * 0.85 }; });
  if (phone) await page.touchscreen.tap(r.x, r.y); else await page.mouse.click(r.x, r.y);
  say(await page.evaluate(() => window.QSMarkup.marks()) === 2, label + ': Undo took the arrow off, the words went on');
  await shot(page, label + '-markup.png');
  await tap('#qsMarkup [data-a=done]');
  await page.waitForFunction(() => !document.getElementById('qsMarkup'), null, { timeout: 20000 });
  await page.waitForTimeout(300);
  const edge = await pixel(page, 0, 240, 150);     // left side of the box (30% of 800 = 240)
  const inside = await pixel(page, 0, 400, 150);
  say(edge.rgb[0] > 170 && edge.rgb[1] < 90 && edge.rgb[2] < 90, label + ': the red box is burned into the photo ' + JSON.stringify(edge.rgb));
  say(Math.abs(inside.rgb[0] - before.rgb[0]) < 30 && edge.size.join('x') === '800x600', label + ': the rest of the photo is unchanged, same size ' + edge.size.join('x'));
  // Cancel leaves the photo as it is
  await tap('#qsField .media .ph button[data-m="0"]');
  await page.waitForSelector('#qsMarkup canvas', { state: 'visible' });
  await drag(page, 0.8, 0.8, 0.95, 0.95);
  await tap('#qsMarkup [data-a=cancel]');
  await page.waitForFunction(() => !document.getElementById('qsMarkup'));
  const still = await pixel(page, 0, 700, 525);
  say(still.rgb[0] > 200 && still.rgb[1] > 200, label + ': Cancel keeps the photo as it was');
  // saved into the PDF with the day
  await tap('#qsField [data-a=save]');
  await page.waitForFunction(() => document.querySelector('#qsField .items .row'), null, { timeout: 240000 });
  const row = await page.evaluate(() => document.querySelector('#qsField .items .row').textContent);
  say(/1 photo/.test(row), label + ': the marked-up photo is saved with the day: ' + row.slice(0, 100));
  say(!errs.length, label + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  const only = process.env.SIZE;
  try {
    if (!only || only === 'desktop') await run(browser, 'desktop', { viewport: { width: 1400, height: 900 } }, false);
    if (!only || only === 'ipad') await run(browser, 'iPad', devices['iPad Pro 11'], false);
    if (!only || only === 'phone') await run(browser, 'iPhone', devices['iPhone 13'], true);
    if (!only || only === 'android') await run(browser, 'Android', devices['Pixel 7'], true);
  } catch (e) { say(false, 'crashed: ' + (e && e.stack)); }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
