// Compare Revisions on QuantiSheet on the web (Dec 10), tried in a real
// (headless) browser with the real Python engine:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/compare_made_up.py WORK
//     node tools/web_test/compare_run.js DIR WORK [desktop|phone]
//
// Issue 2 is opened; PDF Tools > Pages > Compare Revisions is given Issue
// 1; the answer lists A-101 changed, A-102 the same, A-103 added, and the
// comparison PDF saves. The open PDF is not changed. Each line is a check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = process.argv[3] || '';
const MODE = process.argv[4] || 'desktop';
const SHOTS = '';
const FILE = path.join(WORK, 'Made-up Set - Issue 2.pdf'), OLD = path.join(WORK, 'Made-up Set - Issue 1.pdf');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };
const PORT = 8796;
if (!FILE || !fs.existsSync(FILE)) { console.error('give the folder compare_made_up.py wrote'); process.exit(2); }

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(MODE === 'phone' ? Object.assign({}, devices['iPhone 13'], { acceptDownloads: true }) : { viewport: { width: 1280, height: 800 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:' + PORT + '/') && !u.startsWith('blob:') && !u.startsWith('data:')) asked.push(u); });
  const said = [];
  page.on('dialog', (d) => { said.push(d.message()); d.accept(); });
  const shot = async (name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'straighten-' + name + '.png') }); };
  await page.goto('http://127.0.0.1:' + PORT + '/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.setInputFiles('#fileInput', FILE);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 3 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(800);
  const bytesBefore = await page.evaluate(async () => (await window.PDFViewerApplication.pdfDocument.getData()).length);
  const tap = (sel) => MODE === 'phone' ? page.tap(sel) : page.click(sel);
  if (MODE === 'phone') { await page.tap('#qsMoreTools'); await page.waitForTimeout(300); }
  await tap('#qsWebPdf');
  await page.waitForSelector('#qsPdf .tabs', { timeout: 20000 });
  await tap('#qsPdf [data-t=pages]');
  await page.waitForSelector('#qsPdf [data-a=compare]', { timeout: 10000 });
  const size = await page.evaluate(() => { const r = document.querySelector('#qsPdf [data-a=compare]').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; });
  say(size[1] >= (MODE === 'phone' ? 36 : 20), 'Pages has a Compare Revisions button: ' + size.join(' x '));
  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), tap('#qsPdf [data-a=compare]')]);
  await chooser.setFiles(OLD);
  try {
    await page.waitForFunction(() => /sheet\(s\) changed|No changes found|didn't work/.test(
      ((document.querySelector('#qsPdf .msg') || {}).textContent || '')), null, { timeout: 300000 });
  } catch (e) {
    console.log('     still showing: ' + await page.evaluate(() => document.querySelector('#qsPdf .msg').textContent) + ' | ' + errs.join(' | '));
  }
  const msg = await page.evaluate(() => document.querySelector('#qsPdf .msg').textContent);
  say(/^2 sheet\(s\) changed/.test(msg), 'it says what it found: ' + msg);
  say(said.length === 1 && /Which is the newer issue/.test(said[0]), 'it asked which issue is newer');
  const rows = await page.evaluate(() => [...document.querySelector('#qsPdf .body table').querySelectorAll('tr')].slice(1).map((tr) => [...tr.children].map((c) => c.textContent).join(' / ')));
  say(rows.length === 3 && /^A-101 \/ \d+ change\(s\)/.test(rows[0]) && /^A-102 \/ no change found/.test(rows[1]) && /^A-103 \/ added sheet/.test(rows[2]),
      'the list: ' + rows.join(' | '));
  // Dec 29 (gap 18): the Changes List, each change named and numbered
  const named = await page.evaluate(() => [...document.querySelectorAll('#qsPdf .qsRevItems tr')].slice(1).map((tr) => [...tr.children].map((c) => c.textContent).join(' / ')));
  say(named.length >= 2 && named.every((x) => /^A-101 \/ \d \/ Linework (added|removed|changed) \/ 1$/.test(x)) && !!(await page.$('#qsPdf [data-a=cmplist]')),
      'the Changes List names each change, with Check Against Change List: ' + named.join(' | '));
  const [lc] = await Promise.all([page.waitForEvent('filechooser'), page.evaluate(() => document.querySelector('#qsPdf [data-a=cmplist]').click())]);
  await lc.setFiles(path.join(WORK, 'Addendum 2 - change list.pdf'));
  await page.waitForFunction(() => /change list/.test((document.querySelector('#qsPdf .qsRevMissing') || {}).textContent || ''), null, { timeout: 60000 });
  const miss = await page.evaluate(() => document.querySelector('#qsPdf .qsRevMissing').textContent);
  say(/Not on the change list \(1 sheet\(s\)\): A-103/.test(miss), 'Check Against Change List: ' + miss);
  const fits = await page.evaluate(() => { const b = document.querySelector('#qsPdf [data-a=cmpsave]'); const r = b.getBoundingClientRect();
    const bx = document.querySelector('#qsPdf .box').getBoundingClientRect();
    return r.width > 0 && r.right <= innerWidth + 1 && bx.right <= innerWidth + 1 && bx.left >= -1; });
  say(fits, 'Save the Comparison PDF is on screen and the window does not run off the side');
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 20000 }), page.evaluate(() => document.querySelector('#qsPdf [data-a=cmpsave]').click())]);
  const saved = path.join(WORK, 'saved-comparison.pdf');
  await dl.saveAs(saved);
  const head = fs.readFileSync(saved).subarray(0, 5).toString();
  say(head === '%PDF-' && /revisions compared\.pdf$/.test(dl.suggestedFilename()), 'the comparison saves as a PDF: ' + dl.suggestedFilename() + ', ' + fs.statSync(saved).size + ' bytes');
  const bytesAfter = await page.evaluate(async () => (await window.PDFViewerApplication.pdfDocument.getData()).length);
  say(bytesAfter === bytesBefore && await page.evaluate(() => window.PDFViewerApplication.pagesCount) === 3, 'the open PDF was only read');
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(bad ? bad + ' failed' : 'all ok');
  await browser.close(); srv.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
