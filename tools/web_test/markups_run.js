// Markups on the web (chief's buyer test, Dec 16), in a real (headless)
// browser:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/markups_run.js DIR
//
// A made-up PDF is opened; Edit's Cloud, Callout and Note go on with a box;
// Save PDF is read back for real markups (annotations, not drawn into the
// page); the saved file is opened again and the Markups List shows them,
// goes to one, deletes one and downloads its CSV. There is one Text tool.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-markups-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };

async function made() {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  for (let i = 0; i < 2; i++) {
    const p = d.addPage([612, 792]);
    p.drawText('MADE-UP PLAN SHEET A-10' + (i + 1), { x: 72, y: 740, size: 12, font: f });
    p.drawLine({ start: { x: 100, y: 400 }, end: { x: 388, y: 400 }, thickness: 2 });
  }
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(8771);

(async () => {
  const PLAN = WORK + '/Made-up Markups A-101.pdf';
  fs.writeFileSync(PLAN, await made());
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const words = ['CHECK THIS DUCT', 'Field verify'];
  page.on('dialog', (d) => d.accept(words.shift() || 'x'));
  await page.goto('http://127.0.0.1:8771/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  const open = async (file) => {
    await page.setInputFiles('#fileInput', file);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
      document.querySelector('.page canvas'), null, { timeout: 20000 });
    await page.waitForTimeout(800);
  };
  await open(PLAN);
  if (!(await page.isVisible('#qsEditBar'))) await page.click('#qsWebEdit');
  const texts = await page.evaluate(() => [...document.querySelectorAll('button')]
    .filter((b) => b.offsetParent && /^\s*Text\s*$/.test(b.textContent)).length);
  say(texts === 1, 'one Text tool shows while editing: ' + texts);
  for (const k of ['cloud', 'callout', 'note']) {
    say(await page.isVisible('#qsEditBar [data-edit=' + k + ']'), 'the edit bar has ' + k);
  }
  const at = (pg, x, y) => page.evaluate(([pg, x, y]) => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(pg);
    const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
    const [a, b] = pv.viewport.convertToViewportPoint(x, y);
    return [r.left + a, r.top + b];
  }, [pg, x, y]);
  await page.evaluate(() => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const [, top] = pv.viewport.convertToViewportPoint(0, 600);
    document.getElementById('viewerContainer').scrollTop = pv.div.offsetTop + top - 120;
  });
  await page.waitForTimeout(400);
  const dragPdf = async (x0, y0, x1, y1) => {
    const a = await at(0, x0, y0), b = await at(0, x1, y1);
    await page.mouse.move(a[0], a[1]); await page.mouse.down();
    for (let k = 1; k <= 6; k++) await page.mouse.move(a[0] + (b[0] - a[0]) * k / 6, a[1] + (b[1] - a[1]) * k / 6);
    await page.mouse.up();
    await page.waitForTimeout(250);
  };
  await page.click('#qsEditBar [data-edit=cloud]');
  await dragPdf(100, 560, 260, 480);
  await page.click('#qsEditBar [data-edit=callout]');
  await dragPdf(300, 500, 380, 560);
  await page.click('#qsEditBar [data-edit=note]');
  await dragPdf(450, 520, 450, 520);
  const shapes = await page.evaluate(() => window.QSEdit.edits.shapes.map((s) => s.kind + (s.note ? ':' + s.note : '')));
  say(JSON.stringify(shapes) === '["cloud","callout:CHECK THIS DUCT","note:Field verify"]',
      'a cloud, a callout and a note are drawn: ' + JSON.stringify(shapes));
  const drawn = await page.evaluate(() => document.querySelectorAll('.qsEditSvg path, svg path').length);
  say(drawn > 0, 'the cloud shows on the page');
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT + '-drawn.png' });
  await page.click('#qsEditBar [data-edit=cloud]');      // tool off

  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.click('#qsWebSavePdf')]);
  const SAVED = WORK + '/saved.pdf';
  await dl.saveAs(SAVED);
  const read = await page.evaluate(async (b64) => {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const d = await window.pdfjsLib.getDocument({ data: bytes }).promise;
    const an = await (await d.getPage(1)).getAnnotations();
    return an.map((a) => [a.subtype, a.contentsObj ? a.contentsObj.str : '', a.titleObj ? a.titleObj.str : '',
                          a.hasAppearance]);
  }, fs.readFileSync(SAVED).toString('base64'));
  const kinds = read.map((a) => a[0]).sort().join(',');
  say(kinds === 'FreeText,Square,Text', 'saved as markups (cloud = Square, callout = FreeText, note = Text): ' + kinds);
  say(read.every((a) => a[2] === 'QuantiSheet' && a[3]), 'each has an author and its own look');
  say(read.some((a) => a[0] === 'FreeText' && a[1] === 'CHECK THIS DUCT') &&
      read.some((a) => a[0] === 'Text' && a[1] === 'Field verify'), 'their words are kept');
  const raw = fs.readFileSync(SAVED).toString('latin1');
  say(/\/BE\s*<<\s*\/S\s*\/C/.test(raw) || /\/S\s*\/C/.test(raw), 'the cloud says it is a cloud (BE /C)');
  say(/\/IT\s*\/FreeTextCallout/.test(raw), 'the callout says it is a callout');

  // the Markups List on the saved file
  await page.evaluate(() => window.QSEdit && window.QSEdit.discard && window.QSEdit.discard());
  await open(SAVED);
  const inMore = await page.evaluate(() => window.QSSpace && window.QSSpace.moreButtons ?
    window.QSSpace.moreButtons().some((b) => b.id === 'qsWebMarkups') : 'no QSSpace');
  say(inMore === true, 'Markups List is under More: ' + inMore);
  await page.$eval('#qsWebMarkups', (b) => b.click());
  await page.waitForSelector('#qsMarkups tbody tr', { timeout: 10000 });
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT + '-list.png' });
  const rows = await page.$$eval('#qsMarkups tbody tr', (t) => t.map((r) => [...r.cells].slice(0, 5).map((c) => c.textContent)));
  say(rows.length === 3, 'the list shows the 3 markups: ' + JSON.stringify(rows));
  say(rows.some((r) => r[1] === 'Cloud') && rows.some((r) => r[1] === 'Callout') && rows.some((r) => r[1] === 'Note'),
      'their kinds read Cloud, Callout and Note');
  say(rows.every((r) => r[2] === 'QuantiSheet' && r[0] === '1'), 'page and author shown');
  const [csv] = await Promise.all([page.waitForEvent('download', { timeout: 10000 }),
    page.click('#qsMarkups [data-x=csv]')]);
  const csvText = fs.readFileSync(await csv.path(), 'utf8');
  say(/"?Page"?,"?Kind"?,"?Author"?/.test(csvText) && /CHECK THIS DUCT/.test(csvText), 'Download CSV: ' + csv.suggestedFilename());
  // delete the note
  const noteRow = rows.findIndex((r) => r[1] === 'Note');
  await page.click('#qsMarkups tbody tr:nth-child(' + (noteRow + 1) + ') [data-del]');
  await page.waitForFunction(() => document.querySelectorAll('#qsMarkups tbody tr').length === 2, null, { timeout: 15000 })
    .catch(() => null);
  const left = await page.$$eval('#qsMarkups tbody tr', (t) => t.map((r) => r.cells[1].textContent));
  say(left.length === 2 && !left.includes('Note'), 'Delete takes the note out: ' + JSON.stringify(left));
  await page.click('#qsMarkups [data-x=close]');
  say(!(await page.isVisible('#qsMarkups')), 'Close closes the list');
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  await browser.close();
  srv.close();
  console.log(bad ? bad + ' failed' : 'all ok');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
