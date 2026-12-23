// The Dec 22-23 web tools in Spanish or French (Dec 23): opens PDF Tools' tabs, the new
// Pages panels (and runs a few), Compare Text, Replace Pages, Import Markups, Check Scan
// Quality and Batch Compliance & Redaction with the screens in that language, and prints
// every phrase still shown in English (none of today's should be).
//
//     python3 tools/build_web_app.py DIR
//     SIZE=desktop|ipad|phone node tools/web_test/lang_new_run.js DIR six-pages.pdf es|fr "" other.pdf
//
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const FILE = process.argv[3];
const MODE = process.argv[4] || 'desktop';
const SHOTS = process.argv[5] || null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8819;
if (!FILE || !fs.existsSync(FILE)) { console.error('give a PDF to open'); process.exit(2); }

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

(async () => {
  const OTHER = process.argv[6];
  const browser = await chromium.launch();
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, process.env.SIZE === 'phone' ? devices['iPhone 13'] : process.env.SIZE === 'ipad' ? devices['iPad Pro 11'] : { viewport: { width: 1280, height: 900 } }));
  await ctx.addInitScript((l) => { try { localStorage.setItem('qsLang', l); } catch (e) {} }, MODE);
  const page = await ctx.newPage();
  page.on('dialog', (dl) => dl.accept());
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount > 0 && document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (process.env.SIZE === 'phone') await page.addStyleTag({ content: '#qsTelemetryBar{display:none!important}' });
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  const found = new Set();
  const grab = async (label) => {
    const got = await page.evaluate(() => {
      const out = [];
      const roots = [...document.querySelectorAll('#qsPdf,[id^=qsComp],.qsComp,#qsCompliance')];
      for (const r of roots) {
        const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT);
        let n; while ((n = w.nextNode())) {
          const s = n.data.trim(); if (!/[A-Za-z]{3}/.test(s)) continue;
          if (n.parentElement.closest('textarea,script,style,.qsNoTr')) continue;
          if (n.parentElement.tagName === 'OPTION' && !n.parentElement.hasAttribute('value')) continue;
          if (window.QSLang.t(s) === s) out.push(s);
        }
        for (const el of r.querySelectorAll('[title],[placeholder],[aria-label]')) for (const a of ['title', 'placeholder', 'aria-label']) {
          const s = (el.getAttribute(a) || '').trim(); if (/[A-Za-z]{3}/.test(s) && window.QSLang.t(s) === s) out.push(s);
        }
      }
      return out;
    });
    for (const g of got) found.add(g);
  };
  const click = async (a) => { try { await page.click('#qsPdf [data-a=' + a + ']', { timeout: 8000 }); await page.waitForTimeout(1500); } catch (e) { console.error('no ' + a); } };
  const pick = async (a) => {
    const fc = page.waitForEvent('filechooser', { timeout: 8000 }).catch(() => null);
    await click(a); const c = await fc; if (c) { await c.setFiles(OTHER); await page.waitForTimeout(6000); }
  };
  for (const t of ['links', 'stamps', 'bm', 'pages', 'text', 'forms', 'tags']) {
    try { await page.evaluate((t) => window.QSPdfTools.open(t), t); await page.waitForTimeout(1500); await grab(t); } catch (e) {}
  }
  await page.evaluate(() => window.QSPdfTools.open('pages')); await page.waitForTimeout(1000);
  for (const a of ['bklt', 'small', 'hf', 'pn', 'bates', 'wm', 'flat']) { await page.evaluate(() => window.QSPdfTools.open('pages')); await page.waitForTimeout(500); await click(a); await grab(a); }
  for (const [a, go] of [['bklt', 'bgo'], ['small', 'smgo'], ['wm', 'wgo'], ['flat', 'flatgo']]) {
    await page.evaluate(() => window.QSPdfTools.open('pages')); await page.waitForTimeout(500); await click(a); await click(go); await page.waitForTimeout(8000); await grab(a + go);
  }
  await page.evaluate(() => window.QSPdfTools.open('pages')); await page.waitForTimeout(500); await click('stitch'); await page.waitForTimeout(8000); await grab('stitch');
  for (const a of ['repl', 'mkin', 'ctext']) { await page.evaluate(() => window.QSPdfTools.open('pages')); await page.waitForTimeout(500); await pick(a); await grab(a); }
  await page.evaluate(() => window.QSPdfTools.open('pages')); await page.waitForTimeout(500); await click('repl'); await page.waitForTimeout(500);
  for (const tb of ['text']) { try { await page.evaluate((t) => window.QSPdfTools.open(t), tb); await page.waitForTimeout(800); await click('sq'); await page.waitForTimeout(15000); await grab('sq'); } catch (e) {} }
  await page.evaluate(() => window.QSPdfTools.close && window.QSPdfTools.close());
  await page.evaluate(() => window.QSCompliance.open()); await page.waitForTimeout(2000); await grab('compliance');
  for (const s of found) console.log(s);
  if (errs.length) console.error('PAGE ERRORS ' + errs.join(' | '));
  await browser.close(); srv.close(); process.exit(0);
})();
