// The check before any web build goes live or the site's worker is
// deployed (chief, Dec 11: a worker deploy put the site's strict security
// policy on /app/ and PDFs, the Python engine and the viewer's styles
// stopped working; nothing caught it).
//
//     python3 tools/build_web_app.py DIR
//     node tools/web_test/deploy_check.js DIR [--worker path/to/_worker.js]
//
// (--csp FILE serves /app/ with another policy instead: the check's own
// test, e.g. the site's strict policy, which must fail it)
//
// Serves the built folder at /app/ with the security policy /app/ is
// served with on quantisheet.com (cloudflare/site/app-csp.txt), as a
// computer and as an iPhone, and checks:
//   * a plan PDF opens at /app/ with no security policy violation;
//   * the Python engine (Pyodide, with PyMuPDF) reaches ready;
//   * on a plan set of mixed page sizes (Letter, Arch D, Tabloid, each at
//     its own scale), a 30 ft reference line calibrates its page, and the
//     same line measures 30.00 ft and a 30 x 20 ft room 600.00 sq ft, at
//     page-fit, 75% and 200%;
//   * Try Sample Floor Plan opens the made-up practice drawing with its
//     scale set, and its top wall measures 36.00 ft and its living room
//     440.00 sq ft;
//   * nothing is asked of any other site.
// With --worker, the worker file must carry that same /app/ policy word
// for word (a worker deploy starts from the file that has it).
// Each line printed is one check; the exit code is 1 when any fails.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');

const args = process.argv.slice(2);
const flag = (name) => { const i = args.indexOf(name); if (i < 0) return null; const v = args[i + 1]; args.splice(i, 2); return v; };
const WORKER = flag('--worker');
const CSP_FILE = flag('--csp');
const NO_ENGINE = args.includes('--no-engine');   // a build made without it on purpose
if (NO_ENGINE) args.splice(args.indexOf('--no-engine'), 1);       // the check's own test: another policy
const DIR = path.resolve(args[0] || 'web_app/dist');
const ROOT = path.resolve(__dirname, '..', '..');
const APP_CSP = fs.readFileSync(path.join(ROOT, 'cloudflare', 'site', 'app-csp.txt'), 'utf8').trim();
const CSP = CSP_FILE ? fs.readFileSync(CSP_FILE, 'utf8').trim() : APP_CSP;
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-deploy-check-'));
let failed = 0;
const say = (ok, what) => { if (!ok) failed++; console.log((ok ? 'ok   ' : 'FAIL ') + what); };

// ---- a made-up plan set: three sheets of three sizes and three scales ----
// each sheet: a 30 ft reference line (the dimension to calibrate on) and a
// 30 x 20 ft room, in PDF points (72 to the inch)
const SHEETS = [
  { name: 'A-101 (Letter, 1/4" = 1\'-0")', w: 612, h: 792, ppf: 18,     // 30 ft = 540 pt
    line: [[36, 740], [576, 740]], room: [36, 80] },
  { name: 'A-201 (Arch D, 1/8" = 1\'-0")', w: 2592, h: 1728, ppf: 9,    // 30 ft = 270 pt
    line: [[200, 1500], [470, 1500]], room: [200, 300] },
  { name: 'C-101 (Tabloid, 1" = 10\')', w: 1224, h: 792, ppf: 7.2,      // 30 ft = 216 pt
    line: [[100, 700], [316, 700]], room: [100, 100] },
];
for (const s of SHEETS) {
  const [x, y] = s.room, w = 30 * s.ppf, h = 20 * s.ppf;
  s.corners = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
}
function planSet() {
  const objs = ['<</Type/Catalog/Pages 2 0 R>>', null,
                '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>'];
  const kids = [];
  for (const s of SHEETS) {
    const [a, b] = s.line, c = s.corners;
    const body = Buffer.from(
      'BT /F1 14 Tf 36 ' + (s.h - 30) + ' Td (MADE-UP ' + s.name.replace(/[()\\]/g, '') + ') Tj ET\n' +
      '2 w ' + a[0] + ' ' + a[1] + ' m ' + b[0] + ' ' + b[1] + ' l S\n' +
      '1 w ' + c.map((p, i) => p[0] + ' ' + p[1] + (i ? ' l' : ' m')).join(' ') + ' h S\n', 'latin1');
    objs.push('<</Length ' + body.length + '>>stream\n' + body.toString('latin1') + '\nendstream');
    const content = objs.length;
    objs.push('<</Type/Page/Parent 2 0 R/MediaBox[0 0 ' + s.w + ' ' + s.h + ']/Contents ' + content +
              ' 0 R/Resources<</Font<</F1 3 0 R>>>>>>');
    kids.push(objs.length + ' 0 R');
  }
  objs[1] = '<</Type/Pages/Kids[' + kids.join(' ') + ']/Count ' + kids.length + '>>';
  let out = '%PDF-1.4\n'; const offs = [];
  objs.forEach((o, i) => { offs.push(out.length); out += (i + 1) + ' 0 obj' + o + 'endobj\n'; });
  const x = out.length;
  out += 'xref\n0 ' + (objs.length + 1) + '\n0000000000 65535 f \n' +
    offs.map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer<</Size ' + (objs.length + 1) + '/Root 1 0 R>>\nstartxref\n' + x + '\n%%EOF\n';
  return Buffer.from(out, 'latin1');
}
const PLAN = path.join(WORK, 'Made-up Plan Set (mixed sizes).pdf');
fs.writeFileSync(PLAN, planSet());

// ---- /app/ served as quantisheet.com serves it ---------------------------
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.zip': 'application/zip', '.whl': 'application/zip',
  '.gz': 'application/gzip', '.tar': 'application/x-tar' };
const PORT = 8790;
const ORIGIN = 'http://127.0.0.1:' + PORT;
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u === '/app') { r.writeHead(301, { location: '/app/' }); r.end(); return; }
  if (!u.startsWith('/app/')) { r.writeHead(404); r.end(); return; }
  u = u.slice(4);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
    r.writeHead(404, { 'content-security-policy': CSP }); r.end(); return;
  }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream',
                     'content-security-policy': CSP });
  r.end(fs.readFileSync(f));
}).listen(PORT);

if (WORKER) {
  const w = fs.readFileSync(WORKER, 'utf8');
  say(w.includes(APP_CSP), 'the worker serves /app/ with the app\'s own policy (cloudflare/site/app-csp.txt)');
  say(/["'`]\/app\/["'`]/.test(w), 'the worker picks /app/ paths out by name');
}

const ZOOMS = [['page-fit', 'page-fit'], ['75%', 0.75], ['200%', 2]];

async function run(label, ctxOpts, touch) {
  const browser = await chromium.launch();
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, ctxOpts));
  // every security policy violation the page sees, from the first byte on
  await ctx.addInitScript(() => {
    window.__qsCsp = [];
    document.addEventListener('securitypolicyviolation', (e) => {
      window.__qsCsp.push(e.violatedDirective + ' ' + (e.blockedURI || '') + ' ' + (e.sourceFile || '') + ':' + (e.lineNumber || ''));
    });
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(10000);
  const csp = [], errs = [], asked = [];
  page.on('console', (m) => { const t = m.text(); if (/Content Security Policy|Refused to/i.test(t)) csp.push(t.slice(0, 200)); });
  page.on('pageerror', (e) => errs.push(String(e).slice(0, 200)));
  page.on('request', (q) => { const u = q.url();
    if (!u.startsWith(ORIGIN + '/') && !u.startsWith('blob:' + ORIGIN + '/') && !u.startsWith('data:')) asked.push(u); });
  const tap = async (sel) => (touch ? page.tap(sel) : page.click(sel));

  await page.goto(ORIGIN + '/app/');
  const started = await page.waitForSelector('#qsWelcome', { timeout: 30000 }).then(() => true, () => false);
  say(started, label + ': /app/ starts (the first screen shows)');
  if (!started) {
    const all = [...new Set((await page.evaluate(() => window.__qsCsp).catch(() => [])).concat(csp))];
    say(all.length === 0, label + ': no security policy violations' + (all.length ? ': ' + all.slice(0, 4).join(' | ') : ''));
    await browser.close();
    return;
  }
  const head = await page.evaluate(() => ({
    canon: (document.querySelector('link[rel=canonical]') || {}).href,
    robots: (document.querySelector('meta[name=robots]') || {}).content,
    base: document.baseURI }));
  say(head.canon === 'https://quantisheet.com/app/' && head.robots === 'noindex, nofollow' &&
      head.base === ORIGIN + '/app/pdfjs/web/', label + ': /app/ is the viewer itself ' + JSON.stringify(head));
  // the website's way to the downloads, tapped as a finger taps it (Dec 15:
  // on an iPhone the hidden top toolbar lay over the brand strip and Get
  // the app did nothing): the strip's Get the app and logo, and Get the
  // app in the phone's More tools sheet
  const goes = async (what, steps, want) => {
    let ok = false;
    try {
      for (const s of steps) await tap(s);
      await page.waitForURL(ORIGIN + want, { timeout: 5000 });
      ok = true;
    } catch (e) { /* not reached */ }
    say(ok, label + ': ' + what + ' goes to ' + want + (ok ? '' : ' (now at ' + page.url() + ')'));
    await page.goto(ORIGIN + '/app/');
    await page.waitForSelector('#qsBrandApps', { timeout: 30000 }).catch(() => null);
    await page.waitForTimeout(500);
  };
  await page.waitForSelector('#qsBrandApps', { timeout: 10000 }).catch(() => null);
  await goes('Get the app on the first screen', ['#qsBrandApps'], '/#platforms');
  await goes('the QuantiSheet logo on the first screen', ['#qsBrandHome'], '/');
  if (touch) await goes('More tools > Get the app', ['#qsMoreTools', '#qsToolsApps'], '/#platforms');
  await page.setInputFiles('#fileInput', PLAN);
  const opened = await page.waitForFunction((n) => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === n &&
    document.querySelector('.page canvas'), SHEETS.length, { timeout: 30000 })
    .then(() => true, () => false);
  say(opened, label + ': a ' + SHEETS.length + '-sheet plan set opened at /app/');
  await page.waitForTimeout(800);
  const report = async () => {
    const seen = await page.evaluate(() => window.__qsCsp).catch(() => []);
    const all = [...new Set((seen || []).concat(csp))];
    say(all.length === 0, label + ': no security policy violations' + (all.length ? ': ' + all.slice(0, 4).join(' | ') : ''));
    say(asked.length === 0, label + ': nothing asked of any other site' + (asked.length ? ': ' + asked.slice(0, 3).join(' ') : ''));
    say(errs.length === 0, label + ': no page errors' + (errs.length ? ': ' + errs.slice(0, 2).join(' | ') : ''));
    await browser.close();
  };
  if (!opened) return report();     // nothing more can be measured

  // the Python engine
  const hasPy = JSON.parse(fs.readFileSync(path.join(DIR, 'version.json'), 'utf8')).estimate;
  if (!hasPy && NO_ENGINE) {
    console.log('skip ' + label + ': this build has no Python engine (built with --no-estimate)');
  } else if (!hasPy) {
    say(false, label + ': the Python engine is in the build (Pyodide files missing: build with QS_PYODIDE set)');
  } else {
    const py = await page.evaluate(async () => {
      const t0 = Date.now();
      try {
        const p = await Promise.race([window.QSPy.ready(), new Promise((_, no) =>
          setTimeout(() => no(new Error('not ready after 180 s')), 180000))]);
        return { ok: true, fitz: String(p.runPython('import fitz; fitz.VersionBind')), s: (Date.now() - t0) / 1000 };
      } catch (e) { return { ok: false, err: String(e && e.message || e) }; }
    });
    say(py.ok && /^1\./.test(py.fitz), label + ': the Python engine reaches ready ' + JSON.stringify(py));
  }

  // calibrate and measure on every sheet, at every zoom
  if (await page.isVisible('#qsEditDone')) { await tap('#qsEditDone'); await page.waitForTimeout(300); }
  const app = (fn, a) => page.evaluate(fn, a);
  // a PDF point on the screen, scrolled into view first
  async function at(pi, pt) {
    const where = () => app(([pi, pt]) => {
      const pv = window.PDFViewerApplication.pdfViewer.getPageView(pi);
      const r = (pv.div.querySelector('svg.qsTakeoff') || pv.canvas || pv.div).getBoundingClientRect();
      const [a, b] = pv.viewport.convertToViewportPoint(pt[0], pt[1]);
      const c = document.getElementById('viewerContainer').getBoundingClientRect();
      const panel = document.getElementById('qsTakeoffPanel');
      const p = panel && panel.offsetParent ? panel.getBoundingClientRect() : null;
      return { x: r.left + a, y: r.top + b, c: { l: c.left, t: c.top, r: c.right, b: c.bottom }, p: p && { l: p.left, t: p.top, r: p.right, b: p.bottom } };
    }, [pi, pt]);
    let w = await where();
    // the clear part of the viewer: not under the takeoff column or strip
    const clear = (w) => {
      const c = Object.assign({}, w.c);
      if (w.p) {
        if (w.p.l > c.l + (c.r - c.l) / 2) c.r = Math.min(c.r, w.p.l);
        else if (w.p.t > c.t + (c.b - c.t) / 2) c.b = Math.min(c.b, w.p.t);
      }
      return c;
    };
    let c = clear(w);
    if (w.x < c.l + 20 || w.x > c.r - 20 || w.y < c.t + 20 || w.y > c.b - 20) {
      await app(([dx, dy]) => { const v = document.getElementById('viewerContainer'); v.scrollLeft += dx; v.scrollTop += dy; },
                [w.x - (c.l + c.r) / 2, w.y - (c.t + c.b) / 2]);
      await page.waitForTimeout(500);
      w = await where();
    }
    return [w.x, w.y];
  }
  async function press(pi, pt) {
    const [x, y] = await at(pi, pt);
    if (touch) await page.touchscreen.tap(x, y);
    else await page.mouse.click(x, y);
    await page.waitForTimeout(250);
  }
  async function tool(name) {
    await app(() => window.QSTakeoff.open());
    await page.waitForTimeout(200);
    await tap('button[data-tool=' + name + ']');
    await page.waitForTimeout(500);          // the sheet's line ends load (snapping)
  }
  for (const [zname, zoom] of ZOOMS) {
    for (let pi = 0; pi < SHEETS.length; pi++) {
      const s = SHEETS[pi];
      try {
      await app(() => window.QSTakeoff.load({ scales: [], marks: [] }));
      await app(([z, n]) => {
        const v = window.PDFViewerApplication.pdfViewer;
        v.scrollPageIntoView({ pageNumber: n });
        if (typeof z === 'number') v.currentScale = z; else v.currentScaleValue = z;
        v.scrollPageIntoView({ pageNumber: n });
      }, [zoom, pi + 1]);
      await page.waitForTimeout(900);
      await tool('calibrate');
      await press(pi, s.line[0]);
      await press(pi, s.line[1]);
      await page.waitForSelector('#qsCal:not([hidden])', { timeout: 5000 }).catch(() => {});
      await page.fill('#qsCalLen', "30'");
      await page.evaluate(() => { const e = document.getElementById('qsEvery'); if (e) e.checked = false; });
      await tap('#qsCalOk');
      await page.waitForTimeout(300);
      await page.fill('#qsGroup', 'Wall');
      await tool('length');
      await press(pi, s.line[0]);
      await press(pi, s.line[1]);
      await tap('#qsDone');
      await page.waitForTimeout(200);
      await page.fill('#qsGroup', 'Room');
      await tool('area');
      for (const c of s.corners) await press(pi, c);
      await tap('#qsDone');
      await page.waitForTimeout(300);
      const got = await app(() => window.QSTakeoff.totals().map((r) => [r.group, r.type, r.unit, r.value]));
      const len = got.find((r) => r[0] === 'Wall' && r[1] === 'length');
      const area = got.find((r) => r[0] === 'Room' && r[1] === 'area');
      const shown = (r) => r ? r[3].toFixed(2) + ' ' + r[2] : 'none';
      say(len && len[2] === 'ft' && len[3].toFixed(2) === '30.00' && area && area[2] === 'sq ft' && area[3].toFixed(2) === '600.00',
          label + ', ' + zname + ', ' + s.name + ': calibrated on 30 ft, measures ' + shown(len) + ' and ' + shown(area));
      if (zname === '200%' && pi === 1) await page.screenshot({ path: path.join(WORK, label.replace(/\W+/g, '-') + '-archD-200.png') });
      } catch (e) {
        say(false, label + ', ' + zname + ', ' + s.name + ': ' + String(e.message).split('\n')[0]);
        await app(() => { const t = window.QSTakeoff; if (t && t.stop) t.stop(); }).catch(() => {});
      }
    }
  }

  // the practice drawing (Try Sample Floor Plan): opens from the first
  // screen with its scale set; the top wall is 36 ft, the living room
  // 20 x 22 ft (build_web_app.py sample_plan_pdf: 18 pt to the foot,
  // the building's corner at 60,150)
  await page.goto(ORIGIN + '/app/');
  await page.waitForSelector('#qsWebSampleBig', { timeout: 30000 });
  say(await page.isVisible('#qsWebSampleNote') &&
      /practice drawing \(made up\)/.test(await page.textContent('#qsWebSampleNote')),
      label + ': Try Sample Floor Plan is on the first screen, marked a made-up practice drawing');
  await tap('#qsWebSampleBig');
  const sampled = await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
    window.QSTakeoff && window.QSTakeoff.data().scales.length === 1 && !document.getElementById('qsWelcome'), null, { timeout: 30000 })
    .then(() => true, () => false);
  const sc = await app(() => (window.QSTakeoff.data().scales[0] || {}));
  say(sampled && sc.ppu === 18 && sc.unit === 'ft' && sc.all === true,
      label + ': the practice drawing opened with its scale set ' + JSON.stringify(sc));
  if (sampled) {
    try {
      if (await page.isVisible('#qsEditDone')) { await tap('#qsEditDone'); await page.waitForTimeout(300); }
      await app(() => { const v = window.PDFViewerApplication.pdfViewer; v.currentScaleValue = 'page-fit'; });
      await page.waitForTimeout(800);
      await page.fill('#qsGroup', 'Wall');
      await tool('length');
      await press(0, [60, 546]);
      await press(0, [708, 546]);
      await tap('#qsDone');
      await page.waitForTimeout(200);
      await page.fill('#qsGroup', 'Living room');
      await tool('area');
      for (const c of [[60, 150], [420, 150], [420, 546], [60, 546]]) await press(0, c);
      await tap('#qsDone');
      await page.waitForTimeout(300);
      const got = await app(() => window.QSTakeoff.totals().map((r) => [r.group, r.type, r.unit, r.value]));
      const len = got.find((r) => r[0] === 'Wall' && r[1] === 'length');
      const area = got.find((r) => r[0] === 'Living room' && r[1] === 'area');
      say(len && len[3].toFixed(2) === '36.00' && len[2] === 'ft' && area && area[3].toFixed(2) === '440.00',
          label + ': on the practice drawing, the top wall measures ' + (len ? len[3].toFixed(2) + ' ' + len[2] : 'none') +
          ' (36 ft) and the living room ' + (area ? area[3].toFixed(2) + ' ' + area[2] : 'none') + ' (440 sq ft)');
    } catch (e) {
      say(false, label + ': measuring on the practice drawing: ' + String(e.message).split('\n')[0]);
    }
  }
  await report();
}

// never hangs: a stuck page fails the check
setTimeout(() => { console.log('FAIL the check took over 20 minutes'); process.exit(1); }, 20 * 60000).unref();
(async () => {
  await run('computer', { viewport: { width: 1440, height: 900 } }, false);
  await run('iPhone', devices['iPhone 13'], true);
  console.log('files in', WORK);
  srv.close();
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.message); srv.close(); process.exit(1); });
