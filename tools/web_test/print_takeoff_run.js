// Print Preview on the web (Dec 29): what goes on the paper. An unsaved
// Edit shape and a takeoff line measured in this browser are on the
// preview and on the printed page, at a computer's, an iPad's and an
// iPhone's size. The takeoff measured here is kept beside the pages (the
// job's attachment), so web-print.js lays it over each page as the screen
// draws it (QSTakeoff.pageLayer).
//
//     python3 tools/build_web_app.py DIR
//     ALL=1 node tools/web_test/print_takeoff_run.js DIR plan.pdf
//
// (any one-page-or-more plan; without ALL only the computer's size runs)
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2]), PDF = process.argv[3];
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.zip': 'application/zip', '.whl': 'application/zip' };
const srv = http.createServer((q, r) => { let u = decodeURIComponent(q.url.split('?')[0]); if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u); if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' }); r.end(fs.readFileSync(f)); }).listen(0);
let bad = 0; const say = (ok, w) => { console.log((ok ? 'ok   ' : 'FAIL ') + w); if (!ok) bad++; };
(async () => {
  const b = await chromium.launch();
  for (const [name, dev] of [['computer', { viewport: { width: 1280, height: 800 } }], ].concat(process.env.ALL ? [['iPad', devices['iPad Pro 11']], ['iPhone', devices['iPhone 13']]] : [])) {
    const ctx = await b.newContext(dev);
    await ctx.addInitScript(() => { try { localStorage.setItem('qsTelemetry', JSON.stringify({ crash: false, usage: false })); } catch (e) {}
      window.__printed = []; window.print = function () { const c = document.getElementById('printContainer');
        window.__printed.push(c ? Array.from(c.querySelectorAll('.printedPage img')).map((i) => i.src) : []); }; });
    const page = await ctx.newPage(); const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    page.on('dialog', (d) => d.accept());
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.waitForSelector('#qsWelcome', { timeout: 30000 });
    await page.setInputFiles('#fileInput', PDF);
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount >= 1 && document.querySelector('.page canvas'), null, { timeout: 30000 });
    await page.waitForTimeout(800);
    const touch = !!dev.hasTouch;
    const press = async (sel) => { await page.locator(sel).scrollIntoViewIfNeeded(); return touch ? page.tap(sel) : page.click(sel); };
    // the preview's ink (non-white pixels) of page 1, opened through QSPrint
    const preview = async () => {
      await page.evaluate(() => window.QSPrint.open ? window.QSPrint.open() : window.print());
      await page.waitForFunction(() => { const x = document.querySelector('#qsPrint'); return x && !x.hidden && x.dataset.shown; }, null, { timeout: 60000 });
      await page.waitForTimeout(800);
      const r = await page.evaluate(() => { const c = document.querySelector('#qsPrint .view canvas'), x = c.getContext('2d');
        const d = x.getImageData(0, 0, c.width, c.height).data; let ink = 0, col = 0;
        for (let i = 0; i < d.length; i += 4) { if (d[i] + d[i + 1] + d[i + 2] < 700) ink++; if (Math.max(d[i], d[i + 1], d[i + 2]) - Math.min(d[i], d[i + 1], d[i + 2]) > 60) col++; }
        return { ink, col, fromJob: window.QSPrint.fromJob() }; });
      return r;
    };
    const close = async () => { await page.evaluate(() => { const x = document.querySelector('#qsPrint [data-a=close]') || document.querySelector('#qsPrint [data-a=cancel]'); if (x) x.click(); else document.querySelector('#qsPrint').hidden = true; }); await page.waitForTimeout(400); };
    const before = await preview(); await close();
    if (name === 'computer') {
      // an unsaved edit: a box drawn with Edit's rectangle, not saved
      await page.evaluate(() => { window.QSEdit.edits.shapes.push({ id: 9999, page: 0, kind: 'rect', x1: 120, y1: 150, x2: 400, y2: 300, color: '#d32f2f', width: 3 }); });
      const ed = await preview();
      say(ed.col > before.col + 100, name + ': the unsaved box is on the preview (red px ' + before.col + ' -> ' + ed.col + ')');
      await close();
    }
    // takeoff: one length line
    await press('#qsTakeoffBtn'); await page.waitForTimeout(600);
    await page.selectOption('#qsPreset', { label: '1/4" = 1\'-0"' });
    const box = await page.evaluate(() => { const c = document.querySelector('.page canvas').getBoundingClientRect(); return { x: c.left, y: c.top, w: c.width, h: c.height }; });
    const at = async (px, py) => { const x = box.x + px, y = box.y + py; if (touch) await page.touchscreen.tap(x, y); else await page.mouse.click(x, y); await page.waitForTimeout(300); };
    await page.fill('#qsGroup', 'Wall A');
    await press('#qsTools button[data-tool=length]');
    await at(box.w * 0.15, box.h * 0.4); await at(box.w * 0.35, box.h * 0.4);
    await press('#qsDone');
    const marks = await page.evaluate(() => window.QSTakeoff.data().marks.length);
    const after = await preview();
    say(marks === 1, name + ': one takeoff line drawn');
    say(after.fromJob && after.col > before.col + 50, name + ': the takeoff line is on the preview (coloured px ' + before.col + ' -> ' + after.col + ')');
    // print it, and see the printed page carries it
    await page.evaluate(() => document.querySelector('#qsPrint [data-a=print]').click());
    await page.waitForFunction(() => window.__printed.length > 0, null, { timeout: 60000 });
    const pcol = await page.evaluate(async () => { const src = window.__printed[0][0]; if (!src) return -1;
      const im = new Image(); im.src = src; await im.decode(); const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight;
      const x = c.getContext('2d'); x.drawImage(im, 0, 0); const d = x.getImageData(0, 0, c.width, c.height).data; let col = 0;
      for (let i = 0; i < d.length; i += 4) if (Math.max(d[i], d[i + 1], d[i + 2]) - Math.min(d[i], d[i + 1], d[i + 2]) > 60) col++; return col; });
    say(pcol > 50, name + ': the printed page has the takeoff in colour (' + pcol + ' px)');
    say(errs.length === 0, name + ': no page errors ' + errs.join(' | '));
    await ctx.close();
  }
  await b.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
