// Full PDF editing in QuantiSheet on the web, tried in a real (headless)
// browser at desktop size and as a phone:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/edit_run.js DIR [phone]
//
// A made-up two-page PDF is opened from "this device"; a line of its own
// text is changed, one deleted, one moved; white-out, a redaction, a
// rectangle and an arrow go on; Save PDF is checked by reading the saved
// file back (its text, its pages). Then the page tools: a page rotated,
// pages reordered, a blank page inserted, a page deleted, and a takeoff
// measurement follows its page. Each line printed is one check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PHONE = process.argv[3] === 'phone';
// The phone has had its own layout since w6j (Text, Shapes and Image one tap
// away, a tap rather than a click); its editing is tried by phone_words_run.js
// and phone_run.js. This file's old phone mode drove the phone like a desktop.
if (PHONE) {
  console.log('the phone mode here is retired: run phone_words_run.js and phone_run.js for the phone');
  process.exit(0);
}
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-edit-test-'));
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
  const p1 = d.addPage([612, 792]);
  p1.drawText('MADE-UP PLAN  SCALE: 1/4" = 1\'-0"', { x: 72, y: 740, size: 12, font: f });
  p1.drawText('WALL TYPE A 16 FT', { x: 72, y: 700, size: 14, font: f });
  p1.drawText('DELETE THIS NOTE', { x: 72, y: 650, size: 14, font: f });
  p1.drawText('MOVE THIS NOTE', { x: 72, y: 600, size: 14, font: f });
  p1.drawLine({ start: { x: 100, y: 400 }, end: { x: 388, y: 400 }, thickness: 2 });
  const p2 = d.addPage([612, 792]);
  p2.drawText('SECRET CODE 12345', { x: 72, y: 700, size: 14, font: f });
  p2.drawText('PUBLIC TEXT', { x: 72, y: 600, size: 14, font: f });
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(8767);

(async () => {
  const PLAN = WORK + '/Made-up Notes M-1.pdf';
  fs.writeFileSync(PLAN, await made());
  const browser = await chromium.launch();
  const ctx = await browser.newContext(PHONE ? Object.assign({}, devices['iPhone 13'], { acceptDownloads: true })
    : { viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:8767/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto('http://127.0.0.1:8767/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);
  // Edit on (a phone starts with it off)
  if (!(await page.isVisible('#qsEditBar'))) await page.click('#qsWebEdit');
  say(await page.isVisible('#qsEditBar') && await page.isVisible('#qsEditBar [data-edit=text]'),
      'Edit shows the edit bar (Text, White-out, Redact, shapes, Pages)');

  // PDF.js's own tool pop-ups open above the edit bar (Chief, Dec 1)
  await page.click('#editorStamp');
  await page.waitForTimeout(300);
  const onTop = await page.evaluate(() => {
    const b = document.getElementById('editorStampAddImage');
    if (!b || !b.offsetParent) return 'not shown';
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return hit === b || b.contains(hit) ? 'ok' : 'covered by ' + (hit && (hit.id || hit.className));
  });
  say(onTop === 'ok', "the picture tool's Add image button can be clicked: " + onTop);
  await page.click('#editorStamp');
  await page.waitForTimeout(200);
  // where a PDF point of a page is on the screen
  const at = (pg, x, y) => page.evaluate(([pg, x, y]) => {
    const app = window.PDFViewerApplication;
    const pv = app.pdfViewer.getPageView(pg);
    pv.div.scrollIntoView({ block: 'nearest' });
    const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
    const [a, b] = pv.viewport.convertToViewportPoint(x, y);
    return [r.left + a, r.top + b];
  }, [pg, x, y]);
  const showPage = async (pg, y) => {
    await page.evaluate(([pg, y]) => {
      const app = window.PDFViewerApplication;
      const pv = app.pdfViewer.getPageView(pg);
      const [, top] = pv.viewport.convertToViewportPoint(0, y);
      document.getElementById('viewerContainer').scrollTop = pv.div.offsetTop + top - 120;
    }, [pg, y]);
    await page.waitForTimeout(500);
  };
  const tapAt = async (pg, x, y) => { const p = await at(pg, x, y); await page.mouse.click(p[0], p[1]); };

  // 1) change a line of the PDF's own text
  await showPage(0, 700);
  await page.click('#qsEditBar [data-edit=text]');
  await tapAt(0, 100, 704);
  await page.waitForSelector('#qsTextBox', { timeout: 5000 });
  say(await page.inputValue('#qsTextBox') === 'WALL TYPE A 16 FT', 'tapping words of the PDF opens them for changing');
  await page.fill('#qsTextBox', 'WALL TYPE B 18 FT');
  await page.press('#qsTextBox', 'Enter');
  // 2) delete a line: open it, clear it
  await tapAt(0, 100, 654);
  await page.waitForSelector('#qsTextBox', { timeout: 5000 });
  await page.fill('#qsTextBox', '');
  await page.press('#qsTextBox', 'Enter');
  if (process.env.DBG) console.log('DBG after delete', JSON.stringify(await page.evaluate(() => window.QSEdit.edits.texts.map((t) => [t.orig && t.orig.str, t.str]))), JSON.stringify(await at(0, 100, 654)), await page.evaluate(() => { const r = document.getElementById('viewerContainer').getBoundingClientRect(); return r.top; }));
  // 3) move a line: drag it 200 pt right, 100 pt down
  const a = await at(0, 100, 604), b = await at(0, 300, 504);
  await page.mouse.move(a[0], a[1]); await page.mouse.down();
  await page.waitForTimeout(150);
  for (let k = 1; k <= 8; k++) await page.mouse.move(a[0] + (b[0] - a[0]) * k / 8, a[1] + (b[1] - a[1]) * k / 8);
  await page.mouse.up();
  await page.waitForTimeout(200);
  const moved = await page.evaluate(() => window.QSEdit.edits.texts.find((t) => t.orig && t.orig.str === 'MOVE THIS NOTE'));
  say(moved && Math.abs(moved.x - 272) < 12 && Math.abs(moved.y - 500) < 12, 'dragging words moves them: ' + (moved ? moved.x.toFixed(0) + ',' + moved.y.toFixed(0) : 'none'));
  if (process.env.DBG) console.log('DBG 4) font, size and', JSON.stringify(await page.evaluate(() => window.QSEdit.edits.texts.map((t) => [t.orig && t.orig.str, t.str, Math.round(t.x), Math.round(t.y)]))));
  // 4) font, size and colour of a changed text
  await tapAt(0, 100, 704);
  await page.waitForSelector('#qsTextBox');
  await page.selectOption('#qsEditFont', 'Times Bold');
  await page.fill('#qsEditSize', '16'); await page.dispatchEvent('#qsEditSize', 'change');
  await page.evaluate(() => { const c = document.getElementById('qsEditColor'); c.value = '#1565c0'; c.dispatchEvent(new Event('change')); });
  await page.focus('#qsTextBox'); await page.press('#qsTextBox', 'Enter');
  const styled = await page.evaluate(() => window.QSEdit.edits.texts.find((t) => t.orig && t.orig.str === 'WALL TYPE A 16 FT'));
  say(styled && styled.font === 'Times Bold' && styled.size === 16 && styled.color === '#1565c0', 'font, size and colour of changed words: ' + JSON.stringify(styled && [styled.font, styled.size, styled.color]));
  if (process.env.DBG) console.log('DBG 5) white-out and ', JSON.stringify(await page.evaluate(() => window.QSEdit.edits.texts.map((t) => [t.orig && t.orig.str, t.str, Math.round(t.x), Math.round(t.y)]))));
  // 5) white-out and shapes (drag), a redaction on page 2
  const drag = async (tool, pg, x1, y1, x2, y2) => {
    await page.click('#qsEditBar [data-edit=' + tool + ']');
    const p = await at(pg, x1, y1), q = await at(pg, x2, y2);
    await page.mouse.move(p[0], p[1]); await page.mouse.down();
    for (let k = 1; k <= 6; k++) await page.mouse.move(p[0] + (q[0] - p[0]) * k / 6, p[1] + (q[1] - p[1]) * k / 6);
    await page.mouse.up();
  };
  await showPage(0, 400);
  await drag('whiteout', 0, 300, 420, 420, 380);
  const seam = await page.evaluate(() => {
    const r = [...document.querySelectorAll('svg.qsEditLayer rect')].find((x) => x.getAttribute('fill') === '#fff' &&
      x.getAttribute('stroke') !== null && +x.getAttribute('width') > 50);
    return r ? r.getAttribute('stroke') : 'no box';
  });
  say(seam === 'none', 'white-out shows no outline on the page (seamless): ' + seam);
  await drag('rect', 0, 80, 360, 200, 300);
  await drag('arrow', 0, 250, 300, 350, 350);
  await drag('ellipse', 0, 400, 300, 500, 250);
  await drag('line', 0, 80, 250, 200, 250);
  await showPage(1, 700);
  await drag('redact', 1, 66, 718, 260, 694);
  const kinds = await page.evaluate(() => window.QSEdit.edits.shapes.map((s) => s.kind).join(','));
  say(kinds === 'whiteout,rect,arrow,ellipse,line,redact', 'white-out, shapes and a redaction drawn: ' + kinds);
  // Dec 2: the redaction takes the edit bar colour (blue since step 4), not only black
  const red = await page.evaluate(() => {
    const s = window.QSEdit.edits.shapes.find((x) => x.kind === 'redact');
    const box = [...document.querySelectorAll('svg.qsEditLayer rect')].find((x) => x.getAttribute('fill') === '#1565c0');
    return [s && s.color, !!box];
  });
  say(red[0] === '#1565c0' && red[1], 'a redaction is drawn in the picked colour: ' + JSON.stringify(red));
  // select and delete a shape
  await page.click('#qsEditBar [data-edit=select]');
  await showPage(0, 250);
  await tapAt(0, 140, 250);
  await page.click('#qsEditDelete');
  const left = await page.evaluate(() => window.QSEdit.edits.shapes.map((s) => s.kind).join(','));
  say(left === 'whiteout,rect,arrow,ellipse,redact', 'a picked shape is deleted: ' + left);
  await page.screenshot({ path: WORK + '/1-edits.png' });

  if (process.env.DBG) console.log('DBG 6) Save PDF, read', JSON.stringify(await page.evaluate(() => window.QSEdit.edits.texts.map((t) => [t.orig && t.orig.str, t.str, Math.round(t.x), Math.round(t.y)]))));
  if (process.env.DBG) console.log('DBG bake', JSON.stringify(await page.evaluate(async () => { const r = await window.QSEdit.bake(); return [r.report, window.QSEdit.edits.texts.map((t) => [t.str, t.orig && t.orig.rect.map(Math.round), t.base && t.base.str])]; })));
  // 6) Save PDF, read the saved file back
  // (the first redaction loads the PDF engine: up to a minute)
  let [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }), page.click('#qsWebSavePdf')]);
  const saved = fs.readFileSync(await dl.path());
  fs.writeFileSync(WORK + '/saved.pdf', saved);
  const read = await page.evaluate(async (b64) => {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const pdf = await window.pdfjsLib.getDocument({ data: bytes }).promise;
    const pages = [];
    for (let i = 1; i <= pdf.numPages; i++) {
      const p = await pdf.getPage(i);
      const tc = await p.getTextContent();
      const ops = await p.getOperatorList();
      const an = await p.getAnnotations();
      pages.push({ text: tc.items.map((t) => t.str).join(' | '), images: ops.fnArray.filter((f) => f === window.pdfjsLib.OPS.paintImageXObject).length,
                   marks: an.map((a) => a.subtype + (a.lineEndings ? ':' + a.lineEndings.join('/') : '')) });
    }
    return { n: pdf.numPages, pages };
  }, saved.toString('base64'));
  const t1 = read.pages[0].text, t2 = (read.pages[1] || {}).text || '';
  say(dl.suggestedFilename() === 'Made-up Notes M-1.pdf', 'Save PDF keeps the file name: ' + dl.suggestedFilename());
  say(t1.includes('WALL TYPE B 18 FT') && !t1.includes('WALL TYPE A 16 FT'), 'saved: the changed words replace the old ones (old words gone from the text)');
  say(!t1.includes('DELETE THIS NOTE'), 'saved: the deleted words are gone' + (t1.includes('DELETE') ? ' - ' + t1 : ''));
  say(t1.includes('MOVE THIS NOTE') && t1.includes('SCALE'), 'saved: the moved words and the rest are there: ' + t1);
  // Dec 8: only what is under the box goes; the rest of the page stays text
  say(!t2.includes('SECRET') && !t2.includes('12345') && t2.includes('PUBLIC TEXT') && read.pages[1].images === 0,
      'saved: the redacted words are gone for good, the rest of page 2 is still text: ' + t2);
  // Dec 16 (chief's buyer test): the box, arrow and oval are markups a
  // reader can pick and delete, not drawn into the page
  const mk = read.pages[0].marks.slice().sort().join(',');
  say(/Circle/.test(mk) && /Line:None\/OpenArrow/.test(mk) && /Square/.test(mk), 'saved: the shapes are markups (' + mk + ')');
  const st = saved.toString('latin1');
  say(st.startsWith('%PDF') && read.n === 2, 'saved PDF opens, 2 pages');

  // 7) the page tools, with a takeoff count on page 2
  await page.evaluate(() => window.QSEdit.setTool(null));
  await page.evaluate(() => window.QSTakeoff.open());
  await page.waitForTimeout(300);
  await page.click('button[data-tool=count]');
  await showPage(1, 300);
  await tapAt(1, 300, 300);
  await page.waitForTimeout(300);
  await page.click('button[data-tool=count]');          // tool off
  const marksBefore = await page.evaluate(() => (window.QSTakeoff.data().marks || []).map((m) => m.page));
  say(JSON.stringify(marksBefore) === '[1]', 'a takeoff count on page 2: ' + JSON.stringify(marksBefore));
  const before = await page.evaluate(() => window.QSTakeoff.count());
  await page.click('#qsEditPages');
  await page.waitForSelector('#qsPages .pg', { timeout: 10000 });
  // (the pages come up one after another as their pictures are drawn)
  await page.waitForFunction(() => document.querySelectorAll('#qsPages .pg').length === 2, null, { timeout: 10000 }).catch(() => {});
  say(await page.locator('#qsPages .pg').count() === 2, 'Pages shows each page');
  // rotate page 1 right, insert a blank after it, move page 2 first, delete the blank
  await page.locator('#qsPages .pg').nth(0).locator('button[data-op="Rotate right"]').click();
  await page.locator('#qsPages .pg').nth(0).click();
  await page.click('#qsPages [data-a=blank]');
  await page.waitForTimeout(300);
  say(await page.locator('#qsPages .pg').count() === 3, 'a blank page inserted');
  await page.locator('#qsPages .pg').nth(2).locator('button[data-op="Move left"]').click();
  await page.waitForTimeout(200);
  await page.locator('#qsPages .pg').nth(1).locator('button[data-op="Move left"]').click();
  await page.waitForTimeout(200);
  const plan = await page.evaluate(() => JSON.stringify(window.QSEdit.pagesPlan()));
  say(plan.startsWith('[{"from":1'), 'page 2 moved first: ' + plan);
  await page.click('#qsPages [data-a=apply]');
  await page.waitForFunction(() => !document.getElementById('qsPages') && window.PDFViewerApplication.pagesCount === 3,
    null, { timeout: 20000 }).catch(() => {});
  const after = await page.evaluate(async () => {
    const app = window.PDFViewerApplication;
    const out = [];
    for (let i = 1; i <= app.pdfDocument.numPages; i++) {
      const p = await app.pdfDocument.getPage(i);
      const tc = await p.getTextContent();
      out.push({ rot: p.rotate, text: tc.items.map((t) => t.str).join(' ').slice(0, 200) });
    }
    return out;
  });
  say(after.length === 3 && after[0].text.includes('PUBLIC TEXT') && !after[0].text.includes('SECRET') && after[1].rot === 90 && /WALL TYPE B/.test(after[1].text) &&
      after[2].text === '', 'pages applied (redacted page first, page 1 rotated, blank inserted), edits kept: ' +
      JSON.stringify(after.map((x) => [x.rot, x.text.slice(0, 30)])));
  const marksAfter = await page.evaluate(() => (window.QSTakeoff.data().marks || []).map((m) => m.page));
  say(JSON.stringify(marksAfter) === '[0]', 'the takeoff count followed its page to the front: ' + JSON.stringify(marksAfter));
  say(await page.evaluate(() => document.title) && await page.evaluate(() => window.QSTakeoff.count()) === before,
      'the takeoff stays with the file after a page change');
  // delete the blank page, then Save PDF
  await page.click('#qsEditPages');
  await page.waitForSelector('#qsPages .pg');
  await page.locator('#qsPages .pg').nth(2).locator('button[data-op="Delete page"]').click();
  await page.click('#qsPages [data-a=apply]');
  await page.waitForFunction(() => !document.getElementById('qsPages') && window.PDFViewerApplication.pagesCount === 2,
    null, { timeout: 20000 }).catch(() => {});
  [dl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }), page.click('#qsWebSavePdf')]);
  const s2 = fs.readFileSync(await dl.path());
  const d2 = await PDFLib.PDFDocument.load(s2);
  say(d2.getPageCount() === 2 && d2.getPage(1).getRotation().angle === 90 && dl.suggestedFilename() === 'Made-up Notes M-1.pdf',
      'Save PDF after page changes: ' + d2.getPageCount() + ' pages, rotation kept, same name');
  await page.screenshot({ path: WORK + '/2-pages.png' });
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.slice(0, 3).join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log('files in', WORK);
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.stack); process.exit(1); });
