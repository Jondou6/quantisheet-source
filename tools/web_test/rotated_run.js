// Changing a PDF's own words on a turned page (a plan sheet stored on its
// side and shown turned 90, 180 or 270 degrees), in a real (headless)
// browser:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/rotated_run.js DIR
//
// Chief's find on w6o (a real plan, pages turned 270 degrees): Edit > Text
// on a word opened an empty new text box instead of the word. Each made-up
// sheet below reads the right way up on screen; a word is tapped, changed,
// another deleted, the PDF saved and read back: the new words are there,
// read the same way as the rest of the sheet and sit where the old ones did.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-rotated-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8783, URL = 'http://127.0.0.1:' + PORT + '/';

// a 1224 x 792 sheet stored landscape, shown turned `rot`; each line is
// written so it reads left to right on screen at (100, y) as seen
const LINES = [['REPLACEMENT WINDOW TYPE A', 200], ['DELETE THIS NOTE', 300], ['KEEP THIS ONE', 400]];
const W = 1224, H = 792;
function seenToPdf(rot, x, y) {        // a point as seen -> PDF user space
  // the page as seen is W x H (0, 180) or H x W (90, 270), top left origin
  if (rot === 0) return [x, H - y];
  if (rot === 90) return [y, x];
  if (rot === 180) return [W - x, y];
  return [W - y, H - x];               // 270
}
// two ways a drawing program writes turned words: a turned page space
// (cm, as pdf-lib does) or a turned text matrix (Tm, as CAD exports do)
async function made(rot, how) {
  const d = await PDFLib.PDFDocument.create();
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  const p = d.addPage([W, H]);
  p.setRotation(PDFLib.degrees(rot));
  for (const [t, y] of LINES) {
    const [px, py] = seenToPdf(rot, 100, y);
    if (how === 'cm') {
      p.drawText(t, { x: px, y: py, size: 14, font: f, rotate: PDFLib.degrees(rot) });
      continue;
    }
    const r = rot * Math.PI / 180, c = Math.round(Math.cos(r)), s = Math.round(Math.sin(r));
    const name = p.node.newFontDictionary('F1', f.ref);
    p.pushOperators(PDFLib.beginText(), PDFLib.setFontAndSize(name, 14),
                    PDFLib.setTextMatrix(c, s, -s, c, px, py), PDFLib.showText(f.encodeText(t)), PDFLib.endText());
  }
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

// the words of a PDF as seen: text, where it starts and which way it reads
async function seen(page, bytes) {
  return page.evaluate(async (b64) => {
    const data = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const pdf = await window.pdfjsLib.getDocument({ data }).promise;
    const p = await pdf.getPage(1);
    const vp = p.getViewport({ scale: 1 });
    const tc = await p.getTextContent();
    return tc.items.filter((t) => t.str.trim()).map((t) => {
      const m = window.pdfjsLib.Util.transform(vp.transform, t.transform);
      return { str: t.str, x: Math.round(m[4]), y: Math.round(m[5]), dx: Math.sign(Math.round(m[0])), dy: Math.sign(Math.round(m[1])) };
    });
  }, bytes.toString('base64'));
}

(async () => {
  const browser = await chromium.launch();
  for (const [rot0, how] of [[0, 'cm'], [90, 'cm'], [180, 'cm'], [270, 'cm'], [90, 'Tm'], [270, 'Tm']]) {
    const rot = rot0;
    const FILE = WORK + '/Made-up Sheet R' + rot + how + '.pdf';
    fs.writeFileSync(FILE, await made(rot, how));
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto(URL);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.setInputFiles('#fileInput', FILE);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 1 &&
      document.querySelector('.page canvas'), null, { timeout: 20000 });
    await page.waitForTimeout(800);
    if (!(await page.isVisible('#qsEditBar'))) await page.click('#qsWebEdit');
    await page.click('#qsEditBar [data-edit=text]');
    const tap = async (x, y) => {
      const [px, py] = seenToPdf(rot, x, y);
      const s = await page.evaluate(([px, py]) => {
        const pv = window.PDFViewerApplication.pdfViewer.getPageView(0);
        pv.div.scrollIntoView({ block: 'start' });
        const r = pv.div.querySelector('.canvasWrapper').getBoundingClientRect();
        const [a, b] = pv.viewport.convertToViewportPoint(px, py);
        return [r.left + a, r.top + b];
      }, [px, py]);
      await page.mouse.click(s[0], s[1]);
    };
    // 1) a word on the turned sheet opens for changing
    await tap(150, 195);
    await page.waitForSelector('#qsTextBox', { timeout: 5000 });
    const got = await page.inputValue('#qsTextBox');
    say(got === 'REPLACEMENT WINDOW TYPE A', rot + '° ' + how + ': tapping words opens them for changing (' + JSON.stringify(got) + ')');
    await page.fill('#qsTextBox', 'REPLACEMENT DOOR TYPE B');
    await page.press('#qsTextBox', 'Enter');
    // 2) a line deleted
    await tap(130, 295);
    await page.waitForSelector('#qsTextBox', { timeout: 5000 });
    const got2 = await page.inputValue('#qsTextBox');
    say(got2 === 'DELETE THIS NOTE', rot + '° ' + how + ': a second line opens too (' + JSON.stringify(got2) + ')');
    await page.fill('#qsTextBox', '');
    await page.press('#qsTextBox', 'Enter');
    // 3) Save PDF and read it back
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }), page.click('#qsWebSavePdf')]);
    const saved = fs.readFileSync(await dl.path());
    const words = await seen(page, saved);
    const all = words.map((w) => w.str).join(' | ');
    const neu = words.find((w) => w.str.includes('REPLACEMENT DOOR TYPE B'));
    const keep = words.find((w) => w.str.includes('KEEP THIS ONE'));
    say(!!neu && !all.includes('WINDOW TYPE A'), rot + '° ' + how + ': saved: the changed words replace the old ones (' + all + ')');
    say(!all.includes('DELETE THIS NOTE'), rot + '° ' + how + ': saved: the deleted line is gone');
    say(!!keep, rot + '° ' + how + ': saved: the rest of the sheet is there');
    say(!!neu && !!keep && neu.dx === keep.dx && neu.dy === keep.dy && neu.dx === 1 && neu.dy === 0,
        rot + '° ' + how + ': saved: the new words read left to right like the rest ' + JSON.stringify([neu, keep]));
    say(!!neu && Math.abs(neu.x - 100) < 8 && Math.abs(neu.y - 200) < 10, rot + '° ' + how + ': saved: the new words sit where the old ones were ' + JSON.stringify(neu));
    say(errs.length === 0, rot + '° ' + how + ': no page errors ' + errs.slice(0, 2).join(' | '));
    await ctx.close();
  }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' FAILED' : 'all ok');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
