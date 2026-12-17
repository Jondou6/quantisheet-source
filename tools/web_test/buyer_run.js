// Chief's buyer test of the web app (1.1.62-w8b, Dec 16), played again
// on the practice drawing at desktop, iPad and iPhone size:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/buyer_run.js DIR
//
//   1. F1 opens the guide in a new tab; Ctrl+K opens Command Search, and a
//      few letters and Enter run the tool (desktop and iPad keyboards)
//   2. Erase takes a click on a measurement's label, and one just off
//      its line (a finger gets more reach)
//   3. a unit cost typed in the estimate stays when a labor line is added,
//      both when the box saw a change and when it didn't (Safari, iPad)
//   4. Esc finishes the area with the corners placed so far, Esc again
//      puts the tool down; one point and Esc leaves nothing
// Each line printed is one check. Everything is made up.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PORT = 8771;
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

async function one(browser, label, dev) {
  const touch = !!(dev && dev.hasTouch);
  const ctx = await browser.newContext(dev || { viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  const tap = (sel) => touch ? page.tap(sel) : page.click(sel);
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWebSampleBig', { timeout: 30000 });
  await tap('#qsWebSampleBig');
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
    window.QSTakeoff && window.QSTakeoff.data().scales.length === 1 && !document.getElementById('qsWelcome'), null, { timeout: 30000 });
  await page.waitForTimeout(600);
  if (await page.isVisible('#qsEditDone')) { await tap('#qsEditDone'); await page.waitForTimeout(300); }
  await page.evaluate(() => { window.PDFViewerApplication.pdfViewer.currentScaleValue = 'page-fit'; });
  await page.waitForTimeout(800);
  const at = (pt, dx, dy) => page.evaluate(([pt, dx, dy]) => {
    const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
    const r = (pv.div.querySelector('svg.qsTakeoff') || pv.canvas).getBoundingClientRect();
    const [a, b] = pv.viewport.convertToViewportPoint(pt[0], pt[1]);
    return [r.left + a + (dx || 0), r.top + b + (dy || 0)];
  }, [pt, dx, dy]);
  const press = async (pt, dx, dy) => {
    const [x, y] = await at(pt, dx, dy);
    if (touch) await page.touchscreen.tap(x, y); else await page.mouse.click(x, y);
    await page.waitForTimeout(250);
  };
  const tool = async (n) => {
    await page.evaluate(() => window.QSTakeoff.open());
    await page.waitForTimeout(200);
    await page.evaluate((n) => window.QSTakeoff.use(n), n);
    await page.waitForTimeout(400);
  };
  const marks = () => page.evaluate(() => window.QSTakeoff.data().marks.length);
  const reset = () => page.evaluate(() => { const d = window.QSTakeoff.data(); d.marks = []; window.QSTakeoff.load(d); });
  const keys = !touch || /iPad/.test(label);       // a keyboard (an iPad's, too)

  // ---- 4. Esc finishes, Esc again puts the tool down ----------------------
  await reset();
  await tool('area');
  for (const c of [[60, 150], [420, 150], [420, 546]]) await press(c);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);
  const got = await page.evaluate(() => { const m = window.QSTakeoff.data().marks; return { n: m.length, type: m[0] && m[0].type, pts: m[0] && m[0].pts.length, tool: window.QSTakeoff.tool() }; });
  say(got.n === 1 && got.type === 'area' && got.pts === 3 && got.tool === 'area',
      label + ': Esc finishes the area with its three corners, the tool still in hand ' + JSON.stringify(got));
  await page.keyboard.press('Escape');
  await page.waitForTimeout(200);
  say(await page.evaluate(() => window.QSTakeoff.tool()) === null && await marks() === 1,
      label + ': Esc again puts the tool down and keeps the area');
  await tool('length');
  await press([60, 546]);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(200);
  say(await marks() === 1, label + ': one point of a length and Esc leaves nothing behind');
  await page.keyboard.press('Escape');
  await tool('length');
  await press([60, 546]); await press([708, 546]);
  await page.keyboard.press('Enter');
  await page.waitForTimeout(200);
  say(await marks() === 2, label + ': Enter finishes a length too');
  await page.keyboard.press('Escape');

  // ---- 2. Erase: the label, and just off the line ---------------------------
  await reset();
  await page.fill('#qsGroup', 'Wall');
  await tool('length');
  await press([60, 546]); await press([708, 546]);
  await page.keyboard.press('Enter');
  await page.waitForTimeout(200);
  await tool('erase');
  const lab = await page.evaluate(() => {
    const t = document.querySelector('svg.qsTakeoff g[data-mark] text');
    if (!t) return null;
    const r = t.getBoundingClientRect();
    return [r.left + r.width / 2, r.top + r.height / 2, t.textContent];
  });
  if (lab) { if (touch) await page.touchscreen.tap(lab[0], lab[1]); else await page.mouse.click(lab[0], lab[1]); }
  await page.waitForTimeout(250);
  say(lab && await marks() === 0, label + ': Erase takes a click on the label ' + JSON.stringify(lab && lab[2]));
  await page.evaluate(() => window.QSTakeoff.stop());
  await tool('length');
  await press([60, 546]); await press([708, 546]);
  await page.keyboard.press('Enter');
  await page.waitForTimeout(200);
  await tool('erase');
  const off = touch ? 14 : 8;                       // CSS pixels off the line
  await press([384, 546], 0, off);
  say(await marks() === 0, label + ': Erase takes a click ' + off + ' px off the line');
  await page.evaluate(() => window.QSTakeoff.stop());

  // ---- 1. F1 and Ctrl+K -------------------------------------------------------
  if (keys) {
    // (headless Chromium hands a PDF tab over as a download: the address
    // the tab was opened with is what's checked)
    await page.evaluate(() => { const o = window.open; window.qsOpened = [];
      window.open = function (u, ...a) { window.qsOpened.push(String(u)); return o.call(this, u, ...a); }; });
    const tab = ctx.waitForEvent('page', { timeout: 5000 }).catch(() => null);
    await page.keyboard.press('F1');
    const guide = await tab;
    const opened = await page.evaluate(() => window.qsOpened);
    say(guide && opened.length === 1 && /help\/QuantiSheet-Features-and-How-To\.pdf$/.test(opened[0]) &&
        await page.evaluate(() => window.PDFViewerApplication.pagesCount === 1 && /practice/i.test(document.title)),
        label + ': F1 opens the guide in a new tab, the plan still open here (' + opened.map((u) => u.split('/').pop()) + ')');
    if (guide) await guide.close().catch(() => {});
    await page.keyboard.press(process.platform === 'darwin' ? 'Meta+k' : 'Control+k');
    await page.waitForTimeout(300);
    say(await page.isVisible('#qsCmd input') && await page.evaluate(() => document.activeElement && document.activeElement.closest('#qsCmd') !== null),
        label + ': Ctrl+K opens Command Search, ready to type');
    await page.keyboard.type('takeoff len');
    await page.waitForTimeout(150);
    const first = await page.textContent('#qsCmd li.on b');
    await page.keyboard.press('Enter');
    await page.waitForTimeout(400);
    say(first === 'Takeoff: Length' && !(await page.$('#qsCmd')) && await page.evaluate(() => window.QSTakeoff.tool()) === 'length',
        label + ': "takeoff len" and Enter picks up the Length tool (' + first + ')');
    await page.keyboard.press('Escape');
    await page.keyboard.press('Control+k');
    await page.keyboard.type('concrete');
    await page.waitForTimeout(150);
    const conc = await page.textContent('#qsCmd li.on b');
    await page.keyboard.press('Enter');
    const calc = await page.waitForSelector('#qsCalc', { timeout: 5000 }).then(() => true, () => false);
    say(conc === 'Concrete Calculator' && calc, label + ': "concrete" finds and opens the Concrete Calculator');
    await page.evaluate(() => { const c = document.getElementById('qsCalc'); if (c) c.remove(); });
    await page.keyboard.press('Control+k');
    await page.keyboard.press('Escape');
    await page.waitForTimeout(150);
    say(!(await page.$('#qsCmd')), label + ': Esc closes Command Search');
  }

  // ---- 3. the unit cost and a labor line -----------------------------------------
  if (ESTIMATE && !touch) {
    await reset();
    await page.evaluate(() => { const d = window.QSTakeoff.data();
      d.marks = [{ page: 0, type: 'length', group: 'Wall', pts: [[60, 546], [708, 546]] }]; window.QSTakeoff.load(d); });
    await page.evaluate(() => window.QSEstimate.open());
    await page.waitForSelector('#qsEst tbody input[data-f=unit_cost]', { timeout: 240000 });
    const rows = () => page.evaluate(() => [...document.querySelectorAll('#qsEst tbody tr')].map((tr) => tr.innerText.replace(/\s+/g, ' ').trim() +
      ' ' + [...tr.querySelectorAll('input')].map((i) => i.value).join(' ')));
    const idle = () => page.waitForFunction(() => !/Saving|Working/.test(document.querySelector('#qsEst .msg').textContent), null, { timeout: 90000 });
    // (a) Safari and the iPad: the price box keeps the focus; no change event
    await page.focus('#qsEst tbody input[data-f=unit_cost]');
    await page.keyboard.type('12.5');
    await page.evaluate(() => { const f = document.querySelector('#qsEst .add');
      f.querySelector('[name=desc]').value = 'Framing labor'; f.querySelector('[name=part]').value = 'lab';
      f.querySelector('[name=cost]').value = '500';
      document.querySelector('#qsEst [data-x=addline]').click(); });      // a click that moves no focus
    await page.waitForTimeout(500); await idle(); await page.waitForTimeout(800);
    let r = await rows();
    say(r.some((x) => /Framing labor/.test(x) && /\$500\.00/.test(x)) && r.some((x) => /Wall/.test(x) && /\$450\.00/.test(x) && /12\.5/.test(x)),
        label + ': a unit cost typed (no change seen), then a labor line added: both stay ' + JSON.stringify(r));
    // (b) Chrome: the price box's change starts a save as Add is pressed; the line waits for it
    await page.fill('#qsEst .add input[name=desc]', 'Cleanup labor');
    await page.selectOption('#qsEst .add select[name=part]', 'lab');
    await page.fill('#qsEst .add input[name=cost]', '100');
    await page.fill('#qsEst tbody input[data-f=unit_cost]', '20');
    await page.click('#qsEst [data-x=addline]');          // blur: change, then the click
    await page.waitForTimeout(500); await idle(); await page.waitForTimeout(1500); await idle();
    r = await rows();
    say(r.some((x) => /Cleanup labor/.test(x)) && r.some((x) => /Wall/.test(x) && /\$720\.00/.test(x)),
        label + ': Add pressed while the price was saving: the line is added, the price stays ' + JSON.stringify(r));
    await page.click('#qsEst [data-x=refresh]'); await page.waitForTimeout(500); await idle();
    r = await rows();
    say(r.some((x) => /Wall/.test(x) && /\$720\.00/.test(x)), label + ': still there after Refresh');
  }
  say(!errs.length, label + ': no page errors ' + JSON.stringify(errs.slice(0, 3)));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await one(browser, 'desktop', null);
    await one(browser, 'iPad', devices['iPad Pro 11']);
    await one(browser, 'iPhone', devices['iPhone 13']);
  } catch (e) {
    say(false, 'stopped: ' + String(e.message).split('\n')[0]);
  }
  await browser.close();
  srv.close();
  process.exit(bad ? 1 : 0);
})();
