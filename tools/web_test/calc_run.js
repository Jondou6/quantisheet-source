// Calculators in QuantiSheet on the web (stage W5): the desktop's own
// Calculators dialog run in the browser - from the estimate test's setup.
// Jobs in QuantiSheet on the web (stage W2), tried in a real (headless)
// browser:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/jobs_run.js DIR
//
// A made-up job PDF carrying the desktop's own takeoff (measurement
// annotations and its scale file) is opened: the takeoff shows. A count
// is added here, a desktop count erased; Save Job downloads the PDF and
// it's read back (desktop measurements kept or taken out, this browser's
// takeoff inside as quantisheet_webmarks.json). The job is in the recent
// list after a reload and opens again with the same takeoff.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-jobs-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };

// a job as the desktop writes it: 1/4" scale, a 10 ft wall, a 100 sf
// slab and two door counts
async function deskJob() {
  const d = await PDFLib.PDFDocument.create();
  const page = d.addPage([612, 792]);
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  page.drawText('MADE-UP JOB  SCALE: 1/4" = 1\'-0"', { x: 72, y: 740, size: 12, font: f });
  const ctx = d.context, N = PDFLib.PDFName, S = (t) => PDFLib.PDFString.of(t);
  const annot = (o) => ctx.register(ctx.obj(o));
  const a1 = annot({ Type: 'Annot', Subtype: 'PolyLine', Rect: [70, 698, 254, 702],
                     Vertices: [72, 700, 252, 700], Subj: S('Takeoff:length:10.0:ft:Walls'), C: [1, 0, 0] });
  const a2 = annot({ Type: 'Annot', Subtype: 'Polygon', Rect: [72, 400, 252, 580],
                     Vertices: [72, 400, 252, 400, 252, 580, 72, 580], Subj: S('Takeoff:area:100.0:sq ft:Slab'), C: [0, 0, 1] });
  const a3 = annot({ Type: 'Annot', Subtype: 'Circle', Rect: [294, 294, 306, 306], Subj: S('Takeoff:count:1:ea:Doors') });
  const a4 = annot({ Type: 'Annot', Subtype: 'Circle', Rect: [394, 294, 406, 306], Subj: S('Takeoff:count:1:ea:Doors') });
  const a5 = annot({ Type: 'Annot', Subtype: 'Text', Rect: [500, 700, 520, 720], Contents: S('a note, not takeoff') });
  page.node.set(N.of('Annots'), ctx.obj([a1, a2, a3, a4, a5]));
  // the scale under the name jobs had before the rename (Chief found a real one)
  await d.attach(new TextEncoder().encode(JSON.stringify({ 0: { ppu: 18, unit: 'ft' } })), 'pdfstudio_scale.json',
                 { mimeType: 'application/json' });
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
  const JOB = WORK + '/Made-up Job J-2.pdf';
  fs.writeFileSync(JOB, await deskJob());
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 300)); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:8771/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  await page.goto('http://127.0.0.1:8771/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', JOB);
  await page.waitForFunction(() => window.QSTakeoff && window.QSTakeoff.count() >= 4, null, { timeout: 20000 }).catch(() => {});
  await page.evaluate(() => window.QSTakeoff.load({
    scales: [{ page: 0, all: false, ppu: 18, unit: 'ft', name: '1/4" = 1\'-0"' }],
    marks: [{ page: 0, type: 'area', group: 'Slab', pts: [[72, 200], [252, 200], [252, 380], [72, 380]] }] }));
  await page.click('#qsWebEstimate');
  await page.waitForFunction(() => { const m = document.querySelector('#qsEst .msg'); return m && /Same code|Nothing to price|didn.t work/.test(m.textContent); },
    null, { timeout: 120000 }).catch(() => {});
  await page.click('#qsEst [data-x=calc]');
  // Dec 18: Calculators opens on the card home; the Concrete card opens it
  await page.waitForSelector('#qsCalc[data-page=home] .home .card', { timeout: 60000 }).catch(() => {});
  const cards = await page.$$eval('#qsCalc .home .card b', (o) => o.map((x) => x.textContent));
  // + Calculator (Dec 19), + 6 cards (Dec 23), + Spacing & Balusters, Lumber & Cut List,
  // Retaining Walls, Ramps (ADA), Egress (QuantiCalc 0.6, Dec 28)
  say(cards.length === 27 && cards[0] === 'Calculator' && cards.includes('Ramps (ADA)') && cards.includes('Egress') && cards.includes('Tiles & Flooring') && cards.includes('Unit Converter'),
      'the card home: ' + cards.join(', '));
  await page.fill('#qsCalc .home input.find', 'stucco');
  const found = await page.$$eval('#qsCalc .home .card b', (o) => o.map((x) => x.textContent));
  say(found.length === 1 && found[0] === 'Plaster & Stucco', 'search narrows the cards: ' + found.join(', '));
  await page.fill('#qsCalc .home input.find', '');
  await page.click('#qsCalc .home .card[data-key=concrete]');
  await page.waitForFunction(() => { const r = document.querySelector('#qsCalc .res'); return r && /cubic yards|didn.t work/.test(r.textContent + document.querySelector('#qsCalc .msg').textContent); },
    null, { timeout: 60000 }).catch(() => {});
  const tabs = await page.$$eval('#qsCalc .head select option', (o) => o.map((x) => x.textContent));
  // 36 calculators and the 3 More calculators (Dec 28)
  say(tabs.length === 39 && tabs.includes('Stairs') && tabs.includes('Retaining Wall') && tabs.includes('Tiles & Flooring') && tabs.includes('Unit Converter') && tabs.includes('Haul') && tabs.includes('Date and Time Calculators…') && tabs.includes('Electrical') && tabs.includes('Ductwork') && tabs[0] === 'Concrete' && tabs.includes('Brick & Block'), 'every calculator tab: ' + tabs.join(', '));
  const res0 = await page.textContent('#qsCalc .res');
  say(/^5\.19 cubic yards/.test(res0), 'the concrete slab, as on a PC: ' + res0.slice(0, 120));
  // Dec 28 (QuantiCalc 0.6): the numbered steps and the disclaimer under the answer
  const steps = await page.$$eval('#qsCalc .res ol li', (o) => o.map((x) => x.textContent));
  say(steps.length >= 4 && /133\.33 cu ft/.test(steps[0]), "How it's worked out, numbered: " + steps.length + ' steps');
  await page.waitForFunction(() => /Estimates only/.test((document.querySelector('#qsCalc .disc') || {}).textContent || ''), null, { timeout: 30000 }).catch(() => {});
  const disc = await page.textContent('#qsCalc .disc');
  say(/^Estimates only.*use at your own risk\. Disclaimer$/.test(disc.trim()), 'the disclaimer under the answer: ' + disc.slice(0, 60));
  await page.click('#qsCalc .disc button');
  const full = await page.$$eval('#qsCalc .ask .terms p', (o) => o.map((x) => x.textContent));
  say(full.length === 4 && /QUANTISHEET/.test(full[3]), 'its Disclaimer link shows the full wording: ' + full.length + ' paragraphs');
  await page.click('#qsCalc .ask button');
  // the Stairs drawing, drawn from the calculator's own SVG (kept to drawing
  // elements only), then back to Concrete for the checks below
  await page.selectOption('#qsCalc .head select', String(tabs.indexOf('Stairs')));
  await page.waitForSelector('#qsCalc .drawing svg', { timeout: 60000 }).catch(() => {});
  const drawing = await page.evaluate(() => { const d = document.querySelector('#qsCalc .drawing');
    return d ? [d.hidden, d.querySelectorAll('svg').length, d.querySelectorAll('svg *').length, d.querySelectorAll('script,foreignObject,image,a,use').length,
      (document.querySelector('#qsCalc .res ol') || {}).childElementCount || 0, Math.round(d.getBoundingClientRect().height)] : null; });
  say(drawing && !drawing[0] && drawing[1] >= 1 && drawing[2] > 5 && drawing[3] === 0 && drawing[4] > 0 && drawing[5] > 100, 'Stairs shows its drawing and its steps: ' + JSON.stringify(drawing));
  await page.locator('#qsCalc .drawing').screenshot({ path: WORK + '/calc-stairs-drawing.png' }).catch((e) => console.log('drawing screenshot: ' + String(e).slice(0, 300)));
  await page.locator('#qsCalc .res ol').screenshot({ path: WORK + '/calc-stairs-steps.png' }).catch(() => {});
  await page.locator('#qsCalc .disc').screenshot({ path: WORK + '/calc-disclaimer.png' }).catch(() => {});
  await page.selectOption('#qsCalc .head select', '0');
  await page.waitForFunction(() => /cubic yards/.test(document.querySelector('#qsCalc .res').textContent) && document.querySelector('#qsCalc .drawing').hidden, null, { timeout: 30000 }).catch(() => {});
  // From takeoff: the 100 sf slab fills the sizes
  const from = page.locator('#qsCalc .rows select').nth(1);
  const opts = await from.locator('option').allTextContents();
  await from.selectOption({ index: 1 });
  await page.click('#qsCalc .rows button:has-text("Use")');
  await page.waitForTimeout(300);
  const res1 = await page.textContent('#qsCalc .res');
  say(opts.some((o) => /Slab - 100\.0 sq ft/.test(o)) && /^1\.30 cubic yards/.test(res1), 'From takeoff fills the slab: ' + JSON.stringify(opts) + ' -> ' + res1);
  // a typed size changes the answer
  const thick = page.locator('#qsCalc .rows label:has-text("Thickness") + .num input');
  await thick.fill('6'); await thick.dispatchEvent('change');
  await page.waitForTimeout(300);
  const res2 = await page.textContent('#qsCalc .res');
  say(/^1\.94 cubic yards/.test(res2), 'a 6 in slab: ' + res2);
  // another tab: drywall
  await page.selectOption('#qsCalc .head select', { label: 'Drywall' });
  await page.waitForFunction(() => /boards/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  say(/boards/.test(await page.textContent('#qsCalc .res')), 'the drywall tab: ' + await page.textContent('#qsCalc .res'));
  // Dec 18: a new calculator, Imperial / Metric, Back to the cards
  await page.selectOption('#qsCalc .head select', { label: 'Tiles & Flooring' });
  await page.waitForFunction(() => /tiles - /.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  say(/216 tiles - 22 boxes/.test(await page.textContent('#qsCalc .res')), 'Tiles & Flooring: ' + (await page.textContent('#qsCalc .res')).slice(0, 80));
  await page.click('#qsCalc .head .units button[data-u=metric]');
  await page.waitForFunction(() => /m²/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  const lab = await page.$$eval('#qsCalc .rows label', (o) => o.map((x) => x.textContent));
  say(/m²/.test(await page.textContent('#qsCalc .res')) && lab.includes('Tile length (mm)') &&
      await page.evaluate(() => localStorage.getItem('qsCalcUnits')) === 'metric', 'Metric, remembered: ' + lab.slice(0, 4).join(', '));
  await page.click('#qsCalc .head .units button[data-u=imperial]');
  await page.waitForFunction(() => /SF/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  await page.click('#qsCalc .head .back');
  await page.waitForSelector('#qsCalc[data-page=home] .home .card', { timeout: 20000 }).catch(() => {});
  say(await page.isVisible('#qsCalc .home .card[data-key=tiles]') && !(await page.isVisible('#qsCalc .res')), 'All calculators goes back to the cards');
  await page.click('#qsCalc .home .card[data-key=drywall]');
  await page.waitForFunction(() => /boards/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  // Electrical and Ductwork (Dec 12): the desktop's own tabs
  await page.selectOption('#qsCalc .head select', { label: 'Electrical' });
  await page.waitForFunction(() => /V drop/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  say(/V drop/.test(await page.textContent('#qsCalc .res')), 'the electrical tab: ' + await page.textContent('#qsCalc .res'));
  await page.locator('#qsCalc .rows label:has-text("Work out") + select').selectOption({ label: 'Conduit fill' });
  await page.waitForFunction(() => /EMT/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  say(/EMT fits/.test(await page.textContent('#qsCalc .res')), 'conduit fill on the web: ' + await page.textContent('#qsCalc .res'));
  await page.selectOption('#qsCalc .head select', { label: 'Ductwork' });
  await page.waitForFunction(() => /ga galvanized/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 20000 }).catch(() => {});
  say(/24 ga galvanized/.test(await page.textContent('#qsCalc .res')), 'the ductwork tab: ' + await page.textContent('#qsCalc .res'));
  // the structural checks color OK / OVER (the desktop's own HTML, kept safe)
  await page.selectOption('#qsCalc .head select', { label: 'Beam / Header' });
  await page.waitForTimeout(300);
  const html = await page.innerHTML('#qsCalc .res');
  say(/<b>/.test(html) && !/<script|onerror/i.test(html), 'the beam check shows: ' + (await page.textContent('#qsCalc .res')).slice(0, 90));
  const evil = await page.evaluate(() => window.QSCalc.safeHtml("<b>ok</b><img src=x onerror=alert(1)><br><b style='color:#1b7f3b'>OK</b>"));
  say(!/<img|onerror/.test(evil) && /<b style="color: rgb\(27, 127, 59\);">OK<\/b>/.test(evil), 'scripts and images dropped, the OK color kept: ' + evil);
  const rich = await page.evaluate(() => window.QSCalc.safeHtml("<table><tr><td>Direct&nbsp;cost</td><td align='right'>$1</td></tr></table><small>Price database: x</small><a href='javascript:alert(1)' onclick='x()'>y</a>"));
  say(rich === '<table><tbody><tr><td>Direct&nbsp;cost</td><td style="text-align: right;">$1</td></tr></tbody></table><small>Price database: x</small>y',
      'Qt rich text (tables, &nbsp;, small) shows as it does on a PC, links dropped: ' + rich);
  // back to concrete, Add to Estimate
  await page.selectOption('#qsCalc .head select', { label: 'Concrete' });
  await page.waitForTimeout(300);
  await page.click('#qsCalc [data-x=add]');
  await page.waitForFunction(() => /Added|didn.t work/.test(document.querySelector('#qsCalc .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  say(/Added 1 line/.test(await page.textContent('#qsCalc .msg')), 'Add to Estimate: ' + await page.textContent('#qsCalc .msg'));
  await page.click('#qsCalc [data-x=close]');
  await page.waitForFunction(() => /Concrete - Slab/.test(document.querySelector('#qsEst tbody').textContent), null, { timeout: 60000 }).catch(() => {});
  say(/Concrete - Slab/.test(await page.textContent('#qsEst tbody')), 'the line is on the estimate');
  // the desktop's other dialogs: Wood Sheathing Helper adds a line, Bid
  // Build-up's OK writes the markups, the date calculators need no job
  await page.click('#qsEst [data-x=close]').catch(() => {});
  await page.click('#qsWebEstimate');
  await page.waitForFunction(() => { const m = document.querySelector('#qsEst .msg'); return m && /Same code|Nothing to price|didn.t work/.test(m.textContent); }, null, { timeout: 60000 }).catch(() => {});
  await page.selectOption('#qsEst [data-x=more]', 'sheathing');
  await page.waitForFunction(() => document.querySelector('#qsCalc[data-dialog=sheathing] .rows select'), null, { timeout: 30000 }).catch(() => {});
  const shOut = await page.textContent('#qsCalc .rows .out').catch(() => '');
  await page.click('#qsCalc .rows button:has-text("Add to Estimate")');
  await page.waitForFunction(() => /Saved into the job|didn.t work/.test((document.querySelector('#qsCalc .msg') || {}).textContent || ''), null, { timeout: 60000 }).catch(() => {});
  say(/Saved into the job/.test(await page.textContent('#qsCalc .msg')), 'Wood Sheathing Helper (' + shOut.slice(0, 60) + ') adds its line: ' + await page.textContent('#qsCalc .msg'));
  await page.click('#qsCalc [data-x=close]');
  say(!(await page.$('#qsCalc')), "the window's Close closes it (the dialog's own Close isn't shown twice)");
  await page.selectOption('#qsEst [data-x=more]', 'bidbuild');
  await page.waitForFunction(() => document.querySelector('#qsCalc[data-dialog=bidbuild] .rows input'), null, { timeout: 30000 }).catch(() => {});
  const oh = page.locator('#qsCalc .rows label:text-matches("^Overhead", "i") + .num input').first();
  await oh.fill('15'); await oh.dispatchEvent('change');
  await page.waitForTimeout(300);
  await page.click('#qsCalc .rows button:text-is("OK")');
  await page.waitForFunction(() => !document.querySelector('#qsCalc'), null, { timeout: 60000 }).catch(() => {});
  await page.waitForFunction(() => /15% overhead/.test(document.querySelector('#qsEst .bid').textContent), null, { timeout: 60000 }).catch(() => {});
  say(/15% overhead/.test(await page.textContent('#qsEst .bid')), 'Bid Build-up OK writes the markups: ' + await page.textContent('#qsEst .bid'));
  await page.selectOption('#qsEst [data-x=more]', 'datecalc');
  await page.waitForFunction(() => /calendar days/.test((document.querySelector('#qsCalc .rows') || {}).textContent || ''), null, { timeout: 30000 }).catch(() => {});
  const d0 = page.locator('#qsCalc .rows input[type=date]').first();
  await d0.fill('2026-12-24'); await d0.dispatchEvent('change');
  await page.waitForTimeout(300);
  say(/^[0-9]+ calendar days/.test(await page.textContent('#qsCalc .rows .out')), 'the date calculators: ' + await page.textContent('#qsCalc .rows .out'));
  await page.click('#qsCalc .tabs button:nth-child(2)');
  await page.waitForTimeout(300);
  say(await page.locator('#qsCalc .rows input[type=time]').count() === 2, 'tabs switch (date + time)');
  await page.click('#qsCalc [data-x=close]');
  await page.selectOption('#qsEst [data-x=more]', 'escalation');
  await page.waitForFunction(() => document.querySelector('#qsCalc[data-dialog=escalation] .tbl'), null, { timeout: 30000 }).catch(() => {});
  say(/Cost type/.test(await page.textContent('#qsCalc .tbl').catch(() => '')), 'Escalation shows its table: ' + (await page.textContent('#qsCalc .rows .out').catch(() => '')));
  await page.click('#qsCalc [data-x=close]');
  await page.selectOption('#qsEst [data-x=more]', 'placeholders');
  await page.waitForFunction(() => document.querySelector('#qsCalc[data-dialog=placeholders] .rows') && document.querySelector('#qsCalc .rows').children.length, null, { timeout: 30000 }).catch(() => {});
  say(!/didn.t work/.test(await page.textContent('#qsCalc .msg')), 'Placeholders opens: ' + (await page.textContent('#qsCalc .rows')).slice(0, 80));
  await page.click('#qsCalc [data-x=close]');
  // Export My Estimate with its layouts (Dec 22): a layout picked, Save to CSV downloads it
  await page.selectOption('#qsEst [data-x=more]', 'export');
  await page.waitForFunction(() => /Grand total/.test((document.querySelector('#qsCalc[data-dialog=export] .rows') || {}).textContent || ''), null, { timeout: 60000 }).catch(() => {});
  const exTxt = await page.textContent('#qsCalc .rows').catch(() => '');
  const exSel = page.locator('#qsCalc .rows select').first();
  const exOpts = await exSel.evaluate((s) => [...s.options].map((o) => o.textContent)).catch(() => []);
  await exSel.selectOption({ label: 'By cost type' }).catch(() => {});
  await page.waitForFunction(() => /Each line's money under/.test((document.querySelector('#qsCalc') || {}).textContent || ''), null, { timeout: 60000 }).catch(() => {});
  const exDl = page.waitForEvent('download', { timeout: 60000 }).catch(() => null);
  await page.click('#qsCalc .rows button:has-text("Save to CSV")').catch(() => {});
  const exGot = await exDl;
  say(/Grand total/.test(exTxt) && exOpts.includes('By cost type') && /Each line's money under/.test(await page.textContent('#qsCalc').catch(() => '')) &&
      !!exGot && /\.csv$/.test(exGot.suggestedFilename()) && !/QuantiLink/.test(exTxt),
      'Export My Estimate: layouts ' + exOpts.length + ', By cost type shows, Save to CSV downloads ' + (exGot ? exGot.suggestedFilename() : 'nothing'));
  await page.click('#qsCalc [data-x=close]');
  // Bid Build-up at iPhone size: the tables don't cover OK (Chief, Dec 2)
  await page.setViewportSize({ width: 390, height: 664 });
  await page.selectOption('#qsEst [data-x=more]', 'bidbuild');
  await page.waitForSelector('#qsCalc[data-dialog=bidbuild] .rows button', { timeout: 30000 });
  const bbText = await page.textContent('#qsCalc .rows');
  // no row sits on another (Chief, Dec 2: on a phone the form squeezed its
  // rows to the window, so the tables covered the text above and OK)
  const overlaps = await page.evaluate(() => {
    const els = Array.from(document.querySelectorAll('#qsCalc .rows > *')).filter((e) => e.getBoundingClientRect().height > 0);
    const bad = [];
    let lastBottom = -1e9;
    for (const e of els) {
      const r = e.getBoundingClientRect();
      if (e.classList.contains('full') || e.tagName === 'LABEL') {
        if (r.top < lastBottom - 1) bad.push(e.className + ' ' + Math.round(r.top) + '<' + Math.round(lastBottom));
      }
      if (e.classList.contains('full')) lastBottom = r.bottom;
      else lastBottom = Math.max(lastBottom, r.bottom);
    }
    return bad;
  });
  say(!overlaps.length, 'Bid Build-up rows on a phone don\'t overlap' + (overlaps.length ? ': ' + overlaps.join(', ') : ''));
  const okBtn = page.locator('#qsCalc .rows button:text-is("OK")');
  await okBtn.scrollIntoViewIfNeeded();
  const reach = await okBtn.evaluate((b) => { const r = b.getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return e === b; });
  say(!/&nbsp;|<\/?t[dr]/.test(bbText) && reach, 'Bid Build-up on a phone: no raw HTML, OK can be tapped (' + reach + ')');
  await page.click('#qsCalc [data-x=close]');
  await page.setViewportSize({ width: 1280, height: 860 });
  // Cost Books: its note shows as small print, and New From This Job asks
  // for a name or says why it can't (Chief, Dec 2)
  await page.selectOption('#qsEst [data-x=more]', 'costbooks');
  await page.waitForSelector('#qsCalc[data-dialog=costbooks] .rows button', { timeout: 30000 });
  say(!/<small>/.test(await page.textContent('#qsCalc .rows')), 'Cost Books shows no raw <small>');
  const nfj = page.locator('#qsCalc .rows button', { hasText: 'New From This Job' });
  if (await nfj.count()) {
    await nfj.first().click();
    await page.waitForFunction(() => document.querySelector('#qsCalc .ask') || /\S/.test(document.querySelector('#qsCalc .msg').textContent), null, { timeout: 30000 }).catch(() => {});
    const asked = await page.$('#qsCalc .ask');
    const told = await page.textContent('#qsCalc .msg');
    say(!!asked || /\S/.test(told), 'New From This Job ' + (asked ? 'asks: ' + await page.textContent('#qsCalc .ask') : 'says: ' + told));
    if (asked) {
      await page.fill('#qsCalc .ask input', 'Made-up Book');
      await page.click('#qsCalc .ask button.go');
      await page.waitForTimeout(800);
      const after = (await page.textContent('#qsCalc .rows')) + ' | ' + (await page.textContent('#qsCalc .msg'));
      say(!(await page.$('#qsCalc .ask')) && /Made-up Book|cost code/.test(after),
          'the answer goes back: the book is made, or it says why not: ' + after.slice(-140));
    }
  } else say(false, 'Cost Books has a New From This Job button');
  await page.click('#qsCalc [data-x=close]').catch(() => {});
  // Assemblies: the library and the editor open in the panel's place;
  // a new assembly made there is saved; Take Off starts measuring with it
  await page.selectOption('#qsEst [data-x=more]', 'assemblies');
  await page.waitForSelector('#qsCalc[data-dialog=assemblies] .rows button', { timeout: 60000 });
  say(/Assemblies/.test(await page.textContent('#qsCalc .head b')), 'the Assemblies panel opens');
  await page.click('#qsCalc .rows button:has-text("Assembly Library")');
  await page.waitForFunction(() => /Library/i.test(document.querySelector('#qsCalc .head b').textContent), null, { timeout: 30000 }).catch(() => {});
  const libTitle = await page.textContent('#qsCalc .head b');
  await page.click('#qsCalc .rows button:text-is("New…")');
  await page.waitForFunction(() => /New Assembly/.test(document.querySelector('#qsCalc .head b').textContent), null, { timeout: 30000 }).catch(() => {});
  const edTitle = await page.textContent('#qsCalc .head b');
  const nameBox = page.locator('#qsCalc .rows label:text-is("Name:") + input');
  await nameBox.fill('Made-up Wall Assembly'); await nameBox.dispatchEvent('change');
  await page.waitForTimeout(300);
  // library only, NOT in this job (Chief, Dec 2: the first Take Off of an
  // assembly not yet in the job added it but didn't start measuring)
  const useHere = page.locator('#qsCalc .rows label.chk:has-text("Use in this job") input');
  if (await useHere.isChecked()) { await useHere.uncheck(); await page.waitForTimeout(300); }
  await page.click('#qsCalc .rows button:text-is("OK")');
  await page.waitForFunction(() => /Library/i.test(document.querySelector('#qsCalc .head b').textContent), null, { timeout: 30000 }).catch(() => {});
  const libAfter = await page.textContent('#qsCalc .rows');
  say(/Library/i.test(libTitle) && /New Assembly/.test(edTitle) && /Made-up Wall Assembly/.test(libAfter),
      'Library > New opens the editor over the library, and OK saves it there (' + libTitle + ' > ' + edTitle + ')');
  // files in these windows: Export CSV downloads, Import CSV asks for a
  // file and reads it (the library's own round trip)
  const [csvDl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }).catch(() => null),
    page.click('#qsCalc .rows button:has-text("Export CSV")')]);
  const csvPath = csvDl ? WORK + '/' + csvDl.suggestedFilename() : null;
  if (csvDl) await csvDl.saveAs(csvPath);
  say(csvDl && /\.csv$/i.test(csvDl.suggestedFilename()) && fs.statSync(csvPath).size > 50,
      'Export CSV downloads the library: ' + (csvDl ? csvDl.suggestedFilename() : 'none'));
  await page.click('#qsCalc .rows button:has-text("Import CSV")');
  await page.waitForSelector('#qsCalc .ask input[type=file]', { timeout: 30000 }).catch(() => {});
  if (csvPath && await page.$('#qsCalc .ask input[type=file]')) {
    await page.setInputFiles('#qsCalc .ask input[type=file]', csvPath);
    await page.click('#qsCalc .ask button.go');
    await page.waitForFunction(() => /Added \d+ assembl/.test(document.querySelector('#qsCalc .msg').textContent), null, { timeout: 60000 }).catch(() => {});
  }
  say(/Added \d+ assembl/.test(await page.textContent('#qsCalc .msg')), 'Import CSV asks for the file and reads it: ' + (await page.textContent('#qsCalc .msg')).slice(0, 80));
  // pick it and Take Off: the page measures with its name
  const pick = page.locator('#qsCalc .rows .tbl :text("Made-up Wall Assembly")').first();
  if (await pick.count()) { await pick.click(); await page.waitForTimeout(300); }
  await page.click('#qsCalc .rows button:text-is("Take Off")');
  await page.waitForFunction(() => !document.querySelector('#qsCalc'), null, { timeout: 30000 }).catch(() => {});
  const grp = await page.evaluate(() => { const g = document.querySelector('#qsGroup'); return g ? g.value : null; });
  say(!(await page.$('#qsCalc')) && grp === 'Made-up Wall Assembly', 'Take Off measures on the page with the assembly\'s name: ' + grp);
  await page.evaluate(() => window.QSTakeoff.stop());
  await page.click('#qsWebEstimate');
  await page.waitForFunction(() => { const m = document.querySelector('#qsEst .msg'); return m && /Same code|Nothing to price|didn.t work/.test(m.textContent); }, null, { timeout: 60000 }).catch(() => {});
  // every other dialog in More tools opens and draws
  const names = await page.$$eval('#qsEst [data-x=more] option', (o) => o.map((x) => x.value).filter(Boolean))
    // Count Symbol and 3D Model are their own windows (and Count closes Estimate)
    .then((v) => v.filter((x) => !['count', 'ifc', 'clash'].includes(x)));
  const opened = [];
  for (const v of names) {
    await page.selectOption('#qsEst [data-x=more]', v);
    // Excel Live Sync (Dec 12) is the Sync window's own (web-sync.js, #qsSync),
    // not a #qsCalc dialog: it opens on its Excel tab and its Close puts it away
    if (v === 'xlsync') {
      await page.waitForSelector('#qsSync .body .card', { timeout: 30000 }).catch(() => {});
      const sy = await page.evaluate(() => { const q = document.getElementById('qsSync');
        return q ? [q.querySelector('.hd b').textContent, (q.querySelector('.tabs button.on') || {}).textContent || '',
                    q.querySelectorAll('.body .card button').length] : null; });
      await page.click('#qsSync .hd button:text-is("Close")').catch(() => {});
      const gone = await page.waitForFunction(() => !document.getElementById('qsSync'), null, { timeout: 10000 }).then(() => true).catch(() => false);
      opened.push([v, sy ? sy[0] : '', sy ? sy[2] + 1 : 0, sy && sy[1] === 'Excel Live Sync' && gone ? '' : 'Sync window: ' + JSON.stringify(sy) + (gone ? '' : ', still open')]);
      continue;
    }
    // (All Calculators opens on the cards, Dec 18)
    await page.waitForFunction(() => { const r = document.querySelector('#qsCalc .rows'); const m = document.querySelector('#qsCalc .msg');
      return (r && r.children.length) || document.querySelector('#qsCalc .home .card') || (m && /didn.t work/.test(m.textContent)); }, null, { timeout: 60000 }).catch(() => {});
    const msg = await page.textContent('#qsCalc .msg').catch(() => 'no window');
    const title = await page.textContent('#qsCalc .head b').catch(() => '');
    const n = await page.$$eval('#qsCalc .rows > *, #qsCalc[data-page=home] .home .card', (x) => x.length).catch(() => 0);
    opened.push([v, title, n, /didn.t work|no window/.test(msg) ? msg : '']);
    if (v === 'heavy:1') await page.screenshot({ path: WORK + '/dlg-crews.png' });
    await page.click('#qsCalc [data-x=close]').catch(() => {});
  }
  const badOnes = opened.filter((o) => o[2] < 2 || o[3]);
  say(names.length >= 20 && !badOnes.length, names.length + ' dialogs open: ' + JSON.stringify(badOnes.length ? badOnes : opened.map((o) => o[1])));
  // Haul Calculator (in the Calculators group, once since Dec 16): the Calculators
  // window's Haul tab - the answer above the inputs, no "bid $0.00" line
  for (const v of ['calc:15']) {
    await page.selectOption('#qsEst [data-x=more]', v);
    await page.waitForFunction(() => /per bank CY/.test((document.querySelector('#qsCalc .res') || {}).textContent || ''), null, { timeout: 60000 }).catch(() => {});
    const haul = await page.evaluate(() => {
      const q = document.querySelector('#qsCalc'); if (!q) return {};
      const res = q.querySelector('.res'), rows = q.querySelector('.rows');
      return { text: q.innerText, sel: q.querySelector('.head select').selectedOptions[0].textContent,
               first: !!(res.compareDocumentPosition(rows) & Node.DOCUMENT_POSITION_FOLLOWING),
               top: res.getBoundingClientRect().top };
    });
    say(/per bank CY/.test(haul.text) && /Bank cubic yards/.test(haul.text) && /truck/i.test(haul.text) &&
        !/bid \$0\.00/.test(haul.text) && haul.sel === 'Haul' && haul.first && haul.top < 664 && !/didn.t work/.test(haul.text),
        'Haul Calculator (' + v + ') answer first at y=' + Math.round(haul.top) + ': ' + (haul.text || '').replace(/\s+/g, ' ').slice(0, 160));
    // More calculators in the same window: Date and Time opens its own window
    if (v === 'calc:15') {
      await page.selectOption('#qsCalc .head select', 'd:datecalc');
      await page.waitForFunction(() => { const q = document.querySelector('#qsCalc[data-dialog=datecalc] .rows'); return q && q.children.length; }, null, { timeout: 60000 }).catch(() => {});
      const dt = await page.textContent('#qsCalc .head b').catch(() => '');
      say(/Date and Time/.test(dt), 'Calculators > More calculators > Date and Time opens: ' + dt);
    }
    await page.click('#qsCalc [data-x=close]').catch(() => {});
  }
  // Create Proposal: OK downloads the proposal PDF
  await page.selectOption('#qsEst [data-x=more]', 'proposal');
  await page.waitForSelector('#qsCalc[data-dialog=proposal] .rows button', { timeout: 30000 });
  const [pdl] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }).catch(() => null),
    page.click('#qsCalc .rows button:has-text("Create Proposal")')]);
  say(pdl && /\.pdf$/i.test(pdl.suggestedFilename()) && fs.statSync(await pdl.path()).size > 1000,
      'Create Proposal downloads the PDF: ' + (pdl ? pdl.suggestedFilename() : 'none'));
  // every module the build ships imports in the browser (the web version
  // carries only those, compiled - a missing one would show up here)
  const imp = await page.evaluate(async () => (await window.QSPy.ready()).runPython(
    "import importlib, os\nbad = []\nmods = []\nfor b, d, f in os.walk('/qs/app'):\n" +
    "    for n in f:\n        if n.endswith('.pyc'):\n" +
    "            p = os.path.join(b, n)[4:-4].replace('/', '.')\n" +
    "            mods.append(p[:-9] if p.endswith('.__init__') else p)\n" +
    "for m in sorted(mods):\n    try:\n        importlib.import_module(m)\n" +
    "    except Exception as e:\n        bad.append(m + ': ' + repr(e)[:80])\n" +
    "str(len(mods)) + ' | ' + '; '.join(bad)"));
  say(/^\d+ \| $/.test(imp) && Number(imp.split(' ')[0]) > 100, 'every shipped module imports: ' + imp.slice(0, 400));
  const src = await page.evaluate(async () => (await window.QSPy.ready()).runPython(
    "import os\nsum(1 for b, d, f in os.walk('/qs') for n in f if n.endswith('.py'))"));
  say(src === 0, 'no Python source in the web version: ' + src + ' .py files');
  // phone width: the calculators fit
  await page.click('#qsEst [data-x=close]');
  await page.setViewportSize({ width: 390, height: 800 });
  await page.evaluate(() => window.QSCalc.open(0));
  await page.waitForFunction(() => /cubic yards/.test(document.querySelector('#qsCalc .res').textContent), null, { timeout: 30000 }).catch(() => {});
  const w = await page.evaluate(() => { const b = document.querySelector('#qsCalc .box').getBoundingClientRect(); return [b.left, b.right, document.documentElement.scrollWidth]; });
  say(w[0] >= 0 && w[1] <= 390, 'fits a phone: ' + JSON.stringify(w));
  await page.screenshot({ path: WORK + '/calc-phone.png' });
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.slice(0, 3).join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log('files in', WORK);
  console.log(bad ? bad + ' failed' : 'all ok');
  if (process.env.QS_TRACE) {
    // the app modules the engine loaded (the web build ships only these)
    const mods = await page.evaluate(async () => (window.QSPy && window.QSPy.loaded())
      ? (await window.QSPy.ready()).runPython("import sys\n'\\n'.join(sorted(m for m in sys.modules if m == 'app' or m.startswith('app.')))") : '');
    fs.appendFileSync(process.env.QS_TRACE, mods + '\n');
  }
  await browser.close(); srv.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.stack); process.exit(1); });
