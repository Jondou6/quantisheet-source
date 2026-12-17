// Field pins on QuantiSheet on the web (Dec 12): a punch item with a
// photo pinned on the drawing, the punch list, a packet for the sub, and a
// 360 photo with Site Walk, in a real (headless) browser with the real
// Python engine, at a computer's size, an iPad's and an iPhone's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/field_run.js DIR PLAN.pdf [SHOTS]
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
const PORT = 8786, URL = 'http://127.0.0.1:' + PORT + '/';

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
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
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

async function run(browser, label, opts, phone) {
  const { ctx, page, errs } = await open(browser, opts);
  const pics = await pictures(page);
  const photo = { name: 'crack.jpg', mimeType: 'image/jpeg', buffer: Buffer.from(pics.photo) };
  const pano = { name: 'walk1.jpg', mimeType: 'image/jpeg', buffer: Buffer.from(pics.pano) };
  // where Field is: a top-row button on a computer, More tools on a phone,
  // the >> menu on an iPad
  if (label === 'desktop') say(await page.evaluate(() => window.QSSpace.moreButtons().some((b) => b.id === 'qsWebField')), label + ': Field under More, beside RFI Pin');
  if (label === 'iPad') say(await page.$('#qsPunchMenuBtn') !== null && await page.$('#qsWalkMenuBtn') !== null, label + ': Punch Pin and Site Walk in the >> menu');
  // a punch item with a photo
  await page.evaluate(() => window.QSField.place('punch'));
  await page.waitForSelector('#qsFieldBanner', { timeout: 5000 });
  const at = await spot(page);
  if (phone) await page.tap('#viewerContainer', { position: await page.evaluate((p) => { const r = document.getElementById('viewerContainer').getBoundingClientRect(); return { x: p.x - r.left, y: p.y - r.top }; }, at) });
  else await page.mouse.click(at.x, at.y);
  await page.waitForSelector('#qsField #qsFdD', { state: 'visible', timeout: 10000 });
  await shot(page, label + '-punch-form.png');
  if (phone) {
    const fits = await page.evaluate(() => { const r = document.querySelector('#qsField').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1; });
    say(fits, label + ': the punch form fits the screen');
  }
  await page.fill('#qsFdD', 'Cracked tile at shower curb');
  await page.fill('#qsFdL', 'Room 204');
  await page.fill('#qsFdT', 'Tile');
  await page.fill('#qsFdA', 'ABC Tile');
  await page.setInputFiles('#qsField .pickph', photo);
  await page.waitForSelector('#qsField .media img', { timeout: 10000 });
  say(true, label + ': the photo shows on the form');
  await page.click('#qsField [data-a=add]');
  await page.waitForFunction(() => !document.getElementById('qsField'), null, { timeout: 240000 });
  await page.waitForTimeout(800);
  const p = await pins(page);
  const pp = p.find((x) => /P-001/.test(x.text));
  say(pp && /1 photo/.test(pp.text), label + ': a pin with P-001 and its photo ' + JSON.stringify(p.map((x) => x.text)));
  // the right-click / held-finger menu has New Punch Item Here and Add 360 Photo Here
  if (!phone) {
    await page.mouse.click(at.x + 80, at.y + 40, { button: 'right' });
    const rows = await page.$$eval('#qsRfiMenu button', (b) => b.map((x) => x.textContent));
    say(rows.includes('New Punch Item Here…') && rows.includes('Add 360 Photo Here…'), label + ': right-click offers ' + rows.join(' / '));
    await page.keyboard.press('Escape'); await page.mouse.click(5, 5).catch(() => null);
    await page.evaluate(() => { const m = document.getElementById('qsRfiMenu'); if (m) m.remove(); });
  }
  // the punch list: the photo read back out of the PDF, status buttons
  await page.evaluate(() => window.QSField.list());
  await page.waitForSelector('#qsField .row', { timeout: 60000 });
  await page.waitForSelector('#qsField .thumbs img', { timeout: 30000 });
  say(true, label + ': Punch List shows P-001 with its photo');
  await shot(page, label + '-punch-list.png');
  await page.click('#qsField [data-st=ready]');
  await page.waitForFunction(() => /Ready for review/.test((document.querySelector('#qsField .row') || {}).textContent || '') && !document.querySelector('#qsField [data-st=ready]'), null, { timeout: 120000 });
  say(true, label + ': Ready for review sticks');
  // the punch list as a PDF report and an Excel workbook (Dec 16)
  if (!phone) {
    for (const kind of ['pdf', 'xlsx']) {
      const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.click('#qsField [data-x=' + kind + ']')]);
      const b = fs.readFileSync(await dl.path());
      say(dl.suggestedFilename() === 'Punch List.' + kind && b.length > 500 && b.slice(0, 2).toString() === (kind === 'pdf' ? '%P' : 'PK'),
          label + ': Punch List downloads ' + dl.suggestedFilename() + ' (' + b.length + ' bytes)');
    }
  }
  // a packet for the sub
  if (!phone) {
    await page.click('#qsField [data-a=packet]');
    await page.waitForSelector('#qsField #qsFdSub option', { state: 'attached', timeout: 60000 });
    await page.fill('#qsFdEm', 'pm@example.com');
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 240000 }), page.click('#qsField [data-a=make]')]);
    const f = await dl.path(); const html = fs.readFileSync(f, 'utf8');
    say(/Cracked tile at shower curb/.test(html) && /<img/.test(html) && /quantisheet-punch-reply/.test(html), label + ': Sub Packet makes a page with the item and its photo (' + dl.suggestedFilename() + ')');
    await page.evaluate(() => window.QSField.close());
  } else await page.evaluate(() => window.QSField.close());
  // a 360 photo at a spot, then Site Walk
  const [fc] = await Promise.all([page.waitForEvent('filechooser', { timeout: 10000 }), page.evaluate(() => window.QSField.pano(0, [300, 500]))]);
  await fc.setFiles(pano);
  await page.waitForSelector('#qsField #qsFdCap', { timeout: 10000 });
  await page.fill('#qsFdCap', 'Level 2 corridor');
  await page.click('#qsField [data-a=add]');
  await page.waitForFunction(() => !document.getElementById('qsField'), null, { timeout: 240000 });
  await page.waitForTimeout(800);
  const p2 = await pins(page);
  say(p2.some((x) => /360 V-001/.test(x.text)), label + ': a blue 360 pin V-001 ' + JSON.stringify(p2.map((x) => x.text.split('\n')[0])));
  await page.evaluate(() => window.QSField.walk());
  await page.waitForSelector('#qsField .sp', { timeout: 60000 });
  await page.click('#qsField .sp');
  await page.waitForFunction(() => { const i = document.querySelector('#qsField .info'); return i && /V-001/.test(i.textContent); }, null, { timeout: 60000 });
  await page.waitForTimeout(800);
  const drawn = await page.evaluate(() => { const c = document.getElementById('qsPanoA'); return c && c.width > 50 && c.height > 50; });
  say(drawn, label + ': Site Walk shows the 360 photo');
  await shot(page, label + '-site-walk.png');
  // drag to look around
  const box = await page.$eval('#qsPanoA', (c) => { const r = c.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; });
  if (!phone) { await page.mouse.move(box.x, box.y); await page.mouse.down(); await page.mouse.move(box.x - 120, box.y, { steps: 5 }); await page.mouse.up(); }
  await page.evaluate(() => window.QSField.close());
  say(errs.length === 0, label + ': no errors ' + errs.join(' | '));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await run(browser, 'desktop', { viewport: { width: 1400, height: 900 } }, false);
    await run(browser, 'iPad', devices['iPad Pro 11'], false);
    await run(browser, 'iPhone', devices['iPhone 13'], true);
  } catch (e) { say(false, 'crashed: ' + (e && e.stack)); }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
