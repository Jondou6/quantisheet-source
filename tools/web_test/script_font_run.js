// The script font and text colour in QuantiSheet on the web (Dec 22), in
// a real (headless) browser at desktop size, as an iPhone and as an iPad:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/script_font_run.js DIR [SHOTS_DIR]
//
// A made-up PDF is opened; Edit > Text adds new words on empty paper and
// changes a line of the PDF's own words; both are set to the script font
// (Script Bold, Script) in a colour; the screen shows them in the script
// font; Save PDF is read back: the words are there as text and the font
// is embedded. Each line printed is one check. With SHOTS_DIR, screenshots
// of each size are written there.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-script-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.txt': 'text/plain' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };

async function made() {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  const p = d.addPage([612, 792]);
  p.drawText('PROPOSAL - RIVERBEND BRANCH LIBRARY', { x: 72, y: 720, size: 14, font: f });
  p.drawText('Prepared by the estimating team', { x: 72, y: 690, size: 12, font: f });
  p.drawText('Scope: interior finishes, doors and hardware.', { x: 72, y: 640, size: 11, font: f });
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);

async function run(browser, name, opts) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  const PLAN = WORK + '/Proposal.pdf';
  fs.writeFileSync(PLAN, await made());
  await page.goto(`http://127.0.0.1:${srv.address().port}/`);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', PLAN);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
    document.querySelector('.page canvas'), null, { timeout: 20000 });
  await page.waitForTimeout(800);
  // the first-run notice about error reports: answered, so it covers nothing
  const okBtn = page.locator('button', { hasText: /^OK$/ });
  if (await okBtn.count() && await okBtn.first().isVisible()) await okBtn.first().click();
  const touch = !!opts.hasTouch;
  const tap = (sel) => (touch ? page.tap(sel) : page.click(sel));
  if (!(await page.evaluate(() => document.body.classList.contains('qsEditing')))) await tap('#qsWebEdit');
  await page.waitForTimeout(400);
  await tap('#qsEditBar [data-edit=text]');
  await page.waitForTimeout(400);
  const at = (x, y) => page.evaluate(([x, y]) => {
    const v = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const [a, b] = v.viewport.convertToViewportPoint(x, y);
    const r = v.div.querySelector('canvas').getBoundingClientRect();
    return [r.left + a, r.top + b];
  }, [x, y]);
  const press = async (x, y) => {
    const p = await at(x, y);
    if (touch) await page.touchscreen.tap(p[0], p[1]); else await page.mouse.click(p[0], p[1]);
    await page.waitForTimeout(500);
  };
  const fontList = await page.evaluate(() => [...document.querySelectorAll('#qsEditFont option')].map((o) => o.value));
  say(fontList.includes('Script') && fontList.includes('Script Bold'), name + ': the font list has Script and Script Bold: ' + fontList.join(', '));

  // the font, size and colour boxes style the words picked (the box being
  // typed in closes when one of them is used; the words stay picked)
  const style = async (font, color, size) => {
    await page.selectOption('#qsEditFont', font);
    await page.evaluate((c) => { const n = document.getElementById('qsEditColor'); n.value = c; n.dispatchEvent(new Event('change')); }, color);
    await page.fill('#qsEditSize', String(size)); await page.dispatchEvent('#qsEditSize', 'change');
    await page.waitForTimeout(500);
  };
  // 1) new words on empty paper, in Script Bold and a colour
  await press(72, 560);
  await page.waitForSelector('#qsTextBox', { timeout: 5000 });
  await page.fill('#qsTextBox', 'Thank you for the opportunity');
  await style('Script Bold', '#8e1b3a', 22);
  if (await page.$('#qsTextBox')) { await page.focus('#qsTextBox'); await page.press('#qsTextBox', 'Enter'); }
  await page.waitForTimeout(300);
  // open words for typing: a phone lets go of the words picked, picks,
  // then types (up to three taps); a computer opens them at once
  const open = async (x, y, words) => {
    for (let k = 0; k < 3; k++) {
      if (await page.evaluate((w) => { const b = document.getElementById('qsTextBox'); return !!b && b.value === w; }, words)) return true;
      await press(x, y);
    }
    return page.evaluate((w) => { const b = document.getElementById('qsTextBox'); return !!b && b.value === w; }, words);
  };
  // the typing box shows the words' font: open them again
  await open(90, 566, 'Thank you for the opportunity');
  const box = await page.evaluate(() => { const b = document.getElementById('qsTextBox');
    return b ? { value: b.value, fam: b.style.fontFamily, w: b.style.fontWeight } : null; });
  say(box && /QS Script/.test(box.fam) && box.w === '700', name + ': the typing box shows the script font: ' + JSON.stringify(box));
  if (await page.$('#qsTextBox')) { await page.focus('#qsTextBox'); await page.press('#qsTextBox', 'Enter'); }
  await page.waitForTimeout(300);
  // 2) a line of the PDF's own words, in Script and blue
  say(await open(80, 694, 'Prepared by the estimating team'), name + ': the PDF\'s own words open for changing');
  await style('Script', '#1030a0', 16);
  if (await page.$('#qsTextBox')) { await page.focus('#qsTextBox'); await page.press('#qsTextBox', 'Enter'); }
  await page.waitForTimeout(800);
  const texts = await page.evaluate(() => window.QSEdit.edits.texts.map((t) => [t.str, t.font, t.color]));
  const fresh = texts.find((t) => t[0] === 'Thank you for the opportunity');
  const own = texts.find((t) => t[0] === 'Prepared by the estimating team');
  say(fresh && fresh[1] === 'Script Bold' && fresh[2] === '#8e1b3a', name + ': new words in Script Bold, in their colour: ' + JSON.stringify(fresh));
  say(own && own[1] === 'Script' && own[2] === '#1030a0', name + ': the PDF\'s own words changed to Script, in blue: ' + JSON.stringify(own));
  const loaded = await page.evaluate(() => document.fonts.check('700 20px "QS Script"') && document.fonts.check('400 20px "QS Script"'));
  say(loaded, name + ': the screen has the script font (both weights)');
  const drawn = await page.evaluate(() => [...document.querySelectorAll('svg.qsEditLayer text')].map((n) => n.getAttribute('font-family')));
  say(drawn.filter((f) => /QS Script/.test(f)).length >= 2, name + ': the page shows the words in the script font: ' + JSON.stringify(drawn));
  await page.evaluate(() => { document.getElementById('viewerContainer').scrollTop = 0; });
  await page.waitForTimeout(400);
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '-1-editing.png') });

  // 3) Save PDF: the words are text, the font is in the file
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }),
    // on a phone Save PDF sits in a menu: its own button, pressed for the test
    page.evaluate(() => document.getElementById('qsWebSavePdf').click())]);
  const saved = fs.readFileSync(await dl.path());
  fs.writeFileSync(path.join(WORK, name + '-saved.pdf'), saved);
  const read = await page.evaluate(async (b64) => {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const pdf = await window.pdfjsLib.getDocument({ data: bytes }).promise;
    const p = await pdf.getPage(1);
    const tc = await p.getTextContent();
    await p.getOperatorList();
    const fonts = Object.values(tc.styles).map((s) => s.fontFamily);
    const names = [];
    for (const it of tc.items) { if (it.fontName && p.commonObjs.has(it.fontName)) names.push(p.commonObjs.get(it.fontName).name); }
    return { text: tc.items.map((t) => t.str).join(' | '), names: [...new Set(names)], fonts };
  }, saved.toString('base64'));
  say(read.text.includes('Thank you for the opportunity') && read.text.includes('Prepared by the estimating team'),
      name + ': saved: the script words are text (search, copy): ' + read.text);
  say(read.names.some((n) => /DancingScript-Bold/.test(n)) && read.names.some((n) => /DancingScript-Regular/.test(n)),
      name + ': saved: Dancing Script (both weights) is embedded: ' + read.names.join(', '));
  say(!errs.length, name + ': no page errors' + (errs.length ? ': ' + errs.join(' / ') : ''));
  if (SHOTS) {
    // the saved file, as any reader shows it
    const url = await page.evaluate(async (b64) => {
      const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      const pdf = await window.pdfjsLib.getDocument({ data: bytes }).promise;
      const p = await pdf.getPage(1);
      const vp = p.getViewport({ scale: 1.5 });
      const c = document.createElement('canvas'); c.width = vp.width; c.height = 360;
      const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
      await p.render({ canvasContext: g, viewport: vp }).promise;
      return c.toDataURL('image/png');
    }, saved.toString('base64'));
    const sp = await ctx.newPage();
    await sp.setViewportSize({ width: 918, height: 360 });
    await sp.setContent('<body style="margin:0"><img id=i src="' + url + '"></body>');
    await (await sp.$('#i')).screenshot({ path: path.join(SHOTS, name + '-2-saved.png') });
    await sp.close();
  }
  await ctx.close();
}

(async () => {
  if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });
  const browser = await chromium.launch();
  try {
    await run(browser, 'desktop', { viewport: { width: 1280, height: 860 } });
    await run(browser, 'iphone', Object.assign({}, devices['iPhone 13']));
    await run(browser, 'ipad', Object.assign({}, devices['iPad Pro 11']));
  } finally {
    await browser.close();
    srv.close();
  }
  console.log(bad ? bad + ' FAILED' : 'all ok');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
