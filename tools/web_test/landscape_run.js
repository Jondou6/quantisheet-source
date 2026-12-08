// QuantiSheet on the web, Takeoff on an iPhone on its side (Dec 7: the
// simulator run on w6l found Length just under the bottom edge of an
// iPhone 16 Pro on its side, and before that Calibrate on an iPhone SE).
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/landscape_run.js DIR
//
// For each phone on its side: Takeoff opened with a finger (Edit off, as
// a person would), then every measuring tool (Length ... Clear), the scale
// list and By two points are wholly on screen and inside the takeoff
// column's visible part, with no scrolling; nothing runs off the side.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-landscape-test-'));
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm' };
// a made-up two-page form
function form() {
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R 5 0 R]/Count 2>>'];
  const s = Buffer.from('BT /F1 14 Tf 72 720 Td (MADE-UP SUBCONTRACT FORM) Tj ET\n' +
    'BT /F1 11 Tf 72 640 Td (Company:) Tj ET\n1 w 140 638 m 400 638 l S\n' +
    'BT /F1 11 Tf 72 600 Td (Insured:) Tj ET\n140 596 12 12 re S\n' +
    'BT /F1 11 Tf 72 520 Td (Signature:) Tj ET\n140 518 m 400 518 l S\n' +
    'BT /F1 11 Tf 72 480 Td (Date:) Tj ET\n140 478 m 300 478 l S\n');
  const page = '<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 6 0 R>>>>>>';
  objs.push(page, '<</Length ' + s.length + '>>stream\n' + s + '\nendstream', page,
            '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>');
  let out = '%PDF-1.4\n'; const offs = [];
  objs.forEach((o, i) => { offs.push(out.length); out += (i + 1) + ' 0 obj' + o + 'endobj\n'; });
  const x = out.length;
  out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' +
    offs.map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer<</Size ' + (objs.length + 1) + '/Root 1 0 R>>\nstartxref\n' + x + '\n%%EOF\n';
  return Buffer.from(out, 'latin1');
}
const FORM = WORK + '/Made-up Subcontract.pdf';
fs.writeFileSync(FORM, form());
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(0);
let bad = 0;
const say = (ok, what) => { if (!ok) bad++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };
const PHONES = [['iPhone SE on its side', 667, 375], ['iPhone 13 on its side', 844, 390],
                ['iPhone 16 Pro on its side', 874, 402], ['iPhone 16 Pro Max on its side', 956, 440]];

(async () => {
  const browser = await chromium.launch();
  for (const [name, w, h] of PHONES) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, isMobile: true, hasTouch: true,
                                           deviceScaleFactor: 1, userAgent: devices['iPhone 13'].userAgent });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.setInputFiles('#fileInput', FORM);
    await page.waitForFunction(() => window.PDFViewerApplication.pagesCount === 2 && document.querySelector('.page canvas'), null, { timeout: 20000 });
    await page.waitForTimeout(600);
    // Edit off, with the button a finger would use (the phone's Done, or Edit on an iPad's top row)
    if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
      await page.tap(await page.evaluate(() => (document.getElementById('qsEditDone') || {}).offsetParent ? '#qsEditDone' : '#qsWebEdit'));
    }
    await page.waitForTimeout(300);
    await page.tap('#qsTakeoffBtn');
    await page.waitForTimeout(700);
    const r = await page.evaluate(() => {
      const P = document.getElementById('qsTakeoffPanel');
      const pr = P.getBoundingClientRect();
      const want = [...document.querySelectorAll('#qsTools button'), document.getElementById('qsPreset'),
                    document.querySelector('#qsPreset + button')].filter((x) => x && x.offsetParent);
      const bad = want.filter((x) => { const q = x.getBoundingClientRect();
        return q.top < pr.top - 0.5 || q.bottom > Math.min(pr.bottom, innerHeight) + 0.5 || q.right > innerWidth + 0.5 || q.left < -0.5; })
        .map((x) => (x.textContent || x.id).trim().slice(0, 14) + '@' + Math.round(x.getBoundingClientRect().bottom));
      return { open: !P.hidden && pr.height > 0, n: want.length, bad, layout: document.body.classList.contains('qsPhone') ? 'phone' : 'iPad',
               over: document.documentElement.scrollWidth - innerWidth, scrolled: P.scrollTop };
    });
    say(r.open && r.n >= 10 && !r.bad.length && r.scrolled === 0,
        name + ' (' + w + ' x ' + h + ', ' + r.layout + ' layout): Length ... Clear, the scale list and By two points all on screen' +
        (r.bad.length ? ' - off: ' + r.bad.join(', ') : ''));
    say(r.over <= 0, name + ': nothing runs off the side');
    say(!errs.length, name + ': no page errors' + (errs.length ? ': ' + errs.join(' / ') : ''));
    await page.screenshot({ path: WORK + '/' + w + 'x' + h + '.png' });
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log('pictures in ' + WORK);
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL ' + (e && e.message)); srv.close(); process.exit(1); });
