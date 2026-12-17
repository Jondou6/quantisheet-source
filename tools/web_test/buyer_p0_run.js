// Chief's blind buyer test of the web app (Dec 16), the P0 items, played
// again on the practice drawing at desktop and iPhone size:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/buyer_p0_run.js DIR
//
//   1. a scale change asks Rescale or Keep; Keep leaves the wall as it
//      was measured, Rescale changes it, Undo takes either back
//   6. Undo steps back through each action (a wall, a wall, an erase),
//      not only the last one
//   7. the PDF opened again asks before bringing the kept takeoff back
//  19. the change orders' totals line keeps its gaps; one Close
//  18. a computer's top row fits (the rest under More); at 800 px the
//      Fill & Sign bar sits above the takeoff column
//   5. a change order: a figure typed and OK pressed while the window is
//      redrawn with that figure still makes the change (desktop size)
// Each line printed is one check. Everything is made up.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PORT = 8772;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.pdf': 'application/pdf' };
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
const ESTIMATE = JSON.parse(fs.readFileSync(path.join(DIR, 'version.json'), 'utf8')).estimate;

async function openSample(page) {
  await page.waitForSelector('#qsWebSampleBig', { timeout: 30000 });
  await page.click('#qsWebSampleBig');
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
    window.QSTakeoff && !document.getElementById('qsWelcome'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  if (await page.isVisible('#qsEditDone')) { await page.click('#qsEditDone'); await page.waitForTimeout(300); }
}

async function one(browser, label, dev) {
  const touch = !!(dev && dev.hasTouch);
  const ctx = await browser.newContext(dev || { viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await openSample(page);
  const wall = (y, name) => page.evaluate(([y, name]) => {
    const T = window.QSTakeoff;
    const d = T.data();
    T.addMarks([{ page: 0, type: 'length', group: name || 'Wall', pts: [[60, y], [708, y]] }]);
    return d.marks.length;
  }, [y, name]);
  const feet = () => page.evaluate(() => window.QSTakeoff.totals().filter((r) => r.type === 'length')
    .map((r) => +r.value.toFixed(2)));
  const marks = () => page.evaluate(() => window.QSTakeoff.data().marks.length);
  await page.evaluate(() => window.QSTakeoff.open());
  await page.waitForTimeout(300);

  // ---- 1. a scale change asks; Keep, Rescale, Undo ---------------------------
  await wall(546);
  const was = (await feet())[0];
  const ask = () => page.evaluate(() => window.QSTakeoff.setScaleAsk(0,
    { ppu: 9, unit: 'ft', name: '1/8" = 1\'-0"' }, true));
  say(await ask() === 'asked' && await page.isVisible('#qsRescale'), label + ': a new scale with a wall measured asks first');
  say((await feet())[0] === was, label + ': nothing changes until the answer (' + was + ' ft)');
  await page.click('#qsRescaleKeep');
  await page.waitForTimeout(200);
  say((await feet())[0] === was && !(await page.isVisible('#qsRescale')), label + ': Keep their scale: the wall stays ' + was + ' ft');
  await page.click('#qsUndo');
  await page.waitForTimeout(200);
  await ask();
  await page.click('#qsRescaleYes');
  await page.waitForTimeout(200);
  const big = (await feet())[0];
  say(Math.abs(big - was * 2) < 0.02, label + ': Rescale: the wall is measured again at 1/8" (' + was + ' -> ' + big + ' ft)');
  await page.click('#qsUndo');
  await page.waitForTimeout(200);
  say((await feet())[0] === was, label + ': Undo puts the wall and the scale back (' + (await feet())[0] + ' ft)');

  // ---- 6. Undo steps back through each action ------------------------------
  await wall(300, 'Wall');
  say(await marks() === 2, label + ': a second wall of the same name is kept');
  const line = await page.textContent('#qsTotals');
  say(/\(2 runs\)/.test(line), label + ': the totals say the name has 2 runs: ' + line.trim());
  await page.evaluate(() => window.QSTakeoff.use('erase'));
  const lab = await page.evaluate(() => {
    const t = document.querySelector('svg.qsTakeoff g[data-mark] text');
    if (!t) return null;
    const r = t.getBoundingClientRect();
    return [r.left + r.width / 2, r.top + r.height / 2];
  });
  if (lab && !touch) {
    await page.mouse.move(lab[0], lab[1]);
    await page.waitForTimeout(150);
    say(await page.evaluate(() => document.querySelectorAll('svg.qsTakeoff g.qsEraseHit').length) === 1,
        label + ': Erase lights up the wall under the pointer before the click');
  }
  if (lab) { if (touch) await page.touchscreen.tap(lab[0], lab[1]); else await page.mouse.click(lab[0], lab[1]); }
  await page.waitForTimeout(250);
  say(await marks() === 1, label + ': Erase takes one wall');
  await page.evaluate(() => window.QSTakeoff.stop());
  const steps = [];
  for (let i = 0; i < 3; i++) { await page.click('#qsUndo'); await page.waitForTimeout(150); steps.push(await marks()); }
  say(JSON.stringify(steps) === '[2,1,0]', label + ': Undo, Undo, Undo: the erase, then each wall ' + JSON.stringify(steps));
  await page.click('#qsUndo');
  say(/Nothing to undo/.test(await page.textContent('#qsHint')), label + ': and then "Nothing to undo."');

  // ---- 7. the PDF opened again asks first -------------------------------------
  await wall(546, 'Kept wall');
  await page.waitForTimeout(300);
  await page.reload();
  await openSample(page);
  const asked = await page.waitForSelector('#qsKeptYes', { timeout: 10000 }).then(() => true, () => false);
  say(asked && await marks() === 0, label + ': reopened: asks before bringing the kept wall back, nothing back yet');
  if (asked) {
    say(/1 measurement/.test(await page.textContent('#qsKeptWhat')), label + ': the question says what was kept');
    await page.click('#qsKeptYes');
    await page.waitForTimeout(300);
    say(await marks() === 1 && !(await page.$('#qsKept')), label + ': Bring back: the wall is back');
    await page.reload();
    await openSample(page);
    await page.waitForSelector('#qsKeptNo', { timeout: 10000 });
    await page.click('#qsKeptNo');
    await page.waitForTimeout(300);
    await page.reload();
    await openSample(page);
    await page.waitForTimeout(1200);
    say(!(await page.$('#qsKept')) && await marks() === 0, label + ': Start fresh: the next time, nothing is offered');
  }

  // ---- 11. the mouse: middle-drag pans, the wheel zooms when asked -------------
  if (!touch) {
    await page.evaluate(() => { window.PDFViewerApplication.pdfViewer.currentScaleValue = '2'; });
    await page.waitForTimeout(500);
    const box = await page.evaluate(() => { const b = document.getElementById('viewerContainer').getBoundingClientRect();
      return [b.left + b.width / 2, b.top + b.height / 2]; });
    const pos = () => page.evaluate(() => { const b = document.getElementById('viewerContainer'); return [b.scrollLeft, b.scrollTop]; });
    const p0 = await pos();
    await page.mouse.move(box[0], box[1]);
    await page.mouse.down({ button: 'middle' });
    await page.mouse.move(box[0] - 80, box[1] - 60, { steps: 5 });
    await page.mouse.up({ button: 'middle' });
    const p1 = await pos();
    say(p1[0] - p0[0] > 40 && p1[1] - p0[1] > 30, label + ': the middle button drags the drawing ' + JSON.stringify([p0, p1]));
    const scale = () => page.evaluate(() => window.PDFViewerApplication.pdfViewer.currentScale);
    const s0 = await scale();
    await page.mouse.wheel(0, -200);
    await page.waitForTimeout(400);
    say(Math.abs((await scale()) - s0) < 1e-6, label + ': the wheel scrolls, as before, until it is asked to zoom');
    await page.keyboard.press('Control+k');
    await page.keyboard.type('wheel zooms');
    await page.waitForTimeout(150);
    await page.keyboard.press('Enter');
    await page.mouse.move(box[0], box[1]);
    await page.mouse.wheel(0, -200);
    await page.waitForTimeout(600);
    say((await scale()) > s0 + 0.05, label + ': "Mouse wheel zooms" in Command Search: the wheel zooms at the pointer (' + s0 + ' -> ' + (await scale()) + ')');
    await page.evaluate(() => window.QSSpace.setWheelZooms(false));
    // 20. the page thumbnails carry the sheet number
    await page.evaluate(() => window.PDFViewerApplication.pdfSidebar.open());
    const named = await page.waitForFunction(() => { const l = document.querySelector('#thumbnailView .qsThumbName');
      return l && l.textContent; }, null, { timeout: 15000 }).then((h) => h.jsonValue(), () => '');
    say(named === 'A-101', label + ': the page thumbnail says its sheet number (' + named + ')');
    await page.evaluate(() => window.PDFViewerApplication.pdfSidebar.close());
    // 19. a tab title said over and over is said once
    say(await page.evaluate(() => window.QSWeb.tidyTitle('Smith Clinic Smith Clinic Smith Clinic - Smith Clinic')) === 'Smith Clinic',
        label + ': a repeated tab title is said once');
  }

  // ---- 5. a change order's OK while the window redraws --------------------------
  if (ESTIMATE && !touch) {
    await page.evaluate(() => window.QSCalc.openDialog('billing', 2));
    const btn = (t) => page.evaluate((t) => { const b = [...document.querySelectorAll('#qsCalc .rows button')]
      .find((x) => x.textContent.trim() === t); return b ? b.dataset.id : null; }, t);
    await page.waitForFunction(() => [...document.querySelectorAll('#qsCalc .rows button')]
      .some((b) => /New Change/.test(b.textContent)), null, { timeout: 240000 });
    await page.click('#qsCalc .rows button[data-id="' + await btn('New Change…') + '"]');
    await page.waitForFunction(() => [...document.querySelectorAll('#qsCalc .rows button')]
      .some((b) => b.textContent.trim() === 'OK'), null, { timeout: 60000 });
    const field = (t) => page.evaluate((t) => {
      const labs = [...document.querySelectorAll('#qsCalc .rows > *')];
      const i = labs.findIndex((l) => l.textContent.trim() === t);
      const el = i >= 0 && labs[i + 1] && (labs[i + 1].matches('input,textarea') ? labs[i + 1] : labs[i + 1].querySelector('input,textarea'));
      return el ? el.dataset.id : null;
    }, t);
    await page.fill('#qsCalc [data-id="' + await field('Title:') + '"]', 'Added door D-14');
    await page.waitForTimeout(600);                         // the title saves on its own
    const amt = await field('Amount (change in contract sum):');
    await page.fill('#qsCalc [data-id="' + amt + '"]', '2500');
    // press OK while the amount box still has the focus: the box's change
    // redraws the window between the press and the release
    const ok = await page.$('#qsCalc .rows button[data-id="' + await btn('OK') + '"]');
    const r = await ok.boundingBox();
    await page.mouse.move(r.x + r.width / 2, r.y + r.height / 2);
    await page.mouse.down();
    await page.waitForFunction((el) => !el.isConnected, ok, { timeout: 15000 }).catch(() => {});
    await page.waitForTimeout(150);
    await page.mouse.up();
    const made = await page.waitForFunction(() => /Added door D-14/.test(document.querySelector('#qsCalc .rows').textContent) &&
      ![...document.querySelectorAll('#qsCalc .rows button')].some((b) => b.textContent.trim() === 'OK'), null, { timeout: 30000 })
      .then(() => true, () => false);
    const text = await page.evaluate(() => document.querySelector('#qsCalc .rows').textContent.replace(/\s+/g, ' ').slice(0, 300));
    say(made && /2,500\.00/.test(text), label + ': a change order: amount typed, OK pressed as the window redrew: the change is made at $2,500.00');
    // 19: the totals line keeps its gaps, one Close
    const look = await page.evaluate(() => ({
      gap: /Executed \$[\d,.]+ {2,}Pending/.test(document.querySelector('#qsCalc').innerText),
      closes: [...document.querySelectorAll('#qsCalc button')].filter((b) => b.textContent.trim() === 'Close' && b.offsetParent).length }));
    say(look.gap && look.closes === 1, label + ': change orders: "Executed ...   Pending ..." keeps its gap, and one Close ' + JSON.stringify(look));
  }
  if (!dev) {
    // 11: right-click the drawing: the measurement under the mouse
    // (Delete), the takeoff tools and the view, then the field's rows
    for (const x of await page.$$('#qsCalc .x, #qsCalc [data-close]')) await x.click().catch(() => {});
    await page.evaluate(() => { const c = document.getElementById('qsCalc'); if (c) c.remove(); window.QSTakeoff.stop(); });
    await wall(300, 'Right-click wall');
    const n0 = await marks();
    const spot = await page.evaluate(() => {
      const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
      pv.div.scrollIntoView({ block: 'center' });
      const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
      const [x, y] = pv.viewport.convertToViewportPoint(300, 300);
      return [r.left + x, r.top + y];
    });
    await page.waitForTimeout(300);
    await page.mouse.click(spot[0], spot[1], { button: 'right' });
    const rows = await page.$$eval('#qsRfiMenu button', (b) => b.map((x) => x.textContent)).catch(() => []);
    const head = await page.$eval('#qsRfiMenu .hd', (h) => h.textContent).catch(() => '');
    say(/Right-click wall \(length\)/.test(head) && rows[0] === 'Delete This Measurement' &&
        ['Measure Length', 'Measure Area', 'Count', 'Zoom In', 'Zoom Out', 'Fit Width', 'New RFI Here…'].every((t) => rows.includes(t)),
        label + ': right-click on a measurement: ' + head + ' / ' + rows.join(' / '));
    await page.click('#qsRfiMenu [data-m=del]');
    say(await marks() === n0 - 1, label + ': Delete This Measurement takes it out (' + n0 + ' -> ' + await marks() + ')');
    await page.mouse.click(spot[0], spot[1] - 120, { button: 'right' });
    const rows2 = await page.$$eval('#qsRfiMenu button', (b) => b.map((x) => x.textContent)).catch(() => []);
    say(rows2[0] === 'Measure Length' && !rows2.includes('Delete This Measurement'),
        label + ': right-click on empty paper starts with the takeoff tools: ' + rows2.slice(0, 4).join(' / '));
    await page.click('#qsRfiMenu [data-m=area]');
    say(await page.evaluate(() => window.QSTakeoff.tool()) === 'area', label + ': Measure Area from the menu picks the area tool');
    await page.evaluate(() => window.QSTakeoff.stop());

    // 18: the top row fits a computer's window (the rest under More), and
    // at 800 px the takeoff column starts below the Fill & Sign bar
    for (const x of await page.$$('#qsCalc .x, #qsCalc [data-close]')) await x.click().catch(() => {});
    await page.evaluate(() => { const c = document.getElementById('qsCalc'); if (c) c.remove(); });
    const fits = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    await page.click('#qsWebMore');
    const listed = await page.$$eval('#qsMoreMenu button', (bs) => bs.map((b) => b.textContent));
    await page.click('#qsMoreMenu button:text-is("PDF Tools")');
    const pdfOpen = await page.waitForSelector('#qsPdf', { timeout: 15000 }).then(() => true, () => false);
    say(fits && listed.includes('PDF Tools') && listed.includes('Bid Board') && pdfOpen,
        label + ': the top row fits, More lists the other tools and opens them ' + JSON.stringify(listed));
    await page.keyboard.press('Escape');
    const close = await page.$('#qsPdf .x');
    if (close) await close.click().catch(() => {});
    await page.setViewportSize({ width: 800, height: 800 });
    await page.waitForTimeout(600);
    if (!(await page.evaluate(() => document.body.classList.contains('qsSigning')))) await page.click('#qsWebSign');
    await page.evaluate(() => window.QSTakeoff.open());
    await page.waitForTimeout(500);
    const gap = await page.evaluate(() => document.getElementById('qsTakeoffPanel').getBoundingClientRect().top -
      document.getElementById('qsSignBar').getBoundingClientRect().bottom);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    say(gap >= -1 && wide, label + ' at 800 px: Fill & Sign\'s bar is above the takeoff column, not over it (' + gap + ' px)');
  }
  say(!errs.length, label + ': no page errors ' + JSON.stringify(errs.slice(0, 3)));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await one(browser, 'desktop');
    await one(browser, 'iPhone', devices['iPhone 13']);
  } catch (e) {
    console.log('FAIL ' + (e.stack || e));
    bad++;
  }
  await browser.close();
  srv.close();
  console.log(bad ? bad + ' check(s) failed' : 'all checks passed');
  process.exit(bad ? 1 : 0);
})();
