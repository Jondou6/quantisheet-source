// The screens in Spanish on QuantiSheet on the web (Dec 21, web-lang.js):
// a Spanish phone, iPad and computer get Spanish screens and PDF.js's own
// Spanish; the PDF's words are never changed; Language (Idioma) switches
// back to English on the spot; an English browser stays English. Dec 22:
// a French (Canada) phone and computer get French screens and PDF.js's
// French, and Spanish switches straight to French.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/lang_run.js DIR [SHOTS]
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.pdf': 'application/pdf' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8791, URL = 'http://127.0.0.1:' + PORT + '/';
const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);
async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); } }
const bodyText = (page) => page.evaluate(() => document.body.innerText);

(async () => {
  const browser = await chromium.launch();
  const sizes = [['computer', { viewport: { width: 1400, height: 900 } }], ['ipad', devices['iPad Pro 11']], ['iphone', devices['iPhone 13']]];
  for (const [name, opt] of sizes) {
    const ctx = await browser.newContext(Object.assign({}, opt, { locale: 'es-MX' }));
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto(URL);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.waitForFunction(() => /Abrir un PDF/.test(document.body.innerText), null, { timeout: 15000 }).catch(() => null);
    let t = await bodyText(page);
    say(/Abrir un PDF/.test(t) && /Probar el plano de ejemplo/.test(t), name + ': the first screen is in Spanish');
    say(await page.evaluate(() => document.documentElement.lang) === 'es', name + ': the page says it is Spanish');
    say(await page.$('#qsLangWelcome select') !== null, name + ': Language (Idioma) on the first screen');
    // PDF.js's own words: its Spanish file
    const sb = await page.evaluate(() => (document.getElementById('sidebarToggleButton') || {}).title || '');
    say(/barra lateral/i.test(sb), name + ': PDF.js in Spanish (' + sb + ')');
    await shot(page, name + '-1-start.png');
    await page.evaluate(() => { const b = [...document.querySelectorAll('#qsWelcome button, #qsWelcome a')].find((x) => /Probar el plano/.test(x.textContent)); b && b.click(); });
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount >= 1 &&
      document.querySelector('.textLayer span'), null, { timeout: 30000 });
    await page.waitForTimeout(1500);
    const pdfWords = await page.evaluate(() => [...document.querySelectorAll('.textLayer span')].map((s) => s.textContent).join(' '));
    say(/LIVING ROOM/.test(pdfWords) && !/SALA/.test(pdfWords), name + ': the PDF\'s own words are not changed');
    t = await bodyText(page);
    const es = /Medición|Presupuesto|Más herramientas|Guardar PDF/.test(t);
    say(es, name + ': the tools are in Spanish');
    await shot(page, name + '-2-plan.png');
    // back to English on the spot (the PDF stays open)
    await page.evaluate(() => window.QSLang.set('en'));
    await page.waitForTimeout(500);
    t = await bodyText(page);
    say(!/Presupuesto|Más herramientas|Guardar PDF/.test(t) && /Estimate|More tools|Save PDF/.test(t), name + ': English again without starting over');
    say(await page.evaluate(() => window.PDFViewerApplication.pagesCount) >= 1, name + ': the PDF is still open');
    await page.evaluate(() => window.QSLang.set('es'));
    await page.waitForTimeout(500);
    say(/Presupuesto|Más herramientas|Guardar PDF|Medición/.test(await bodyText(page)), name + ': and Spanish again');
    await page.evaluate(() => window.QSLang.set('auto'));
    say(errs.length === 0, name + ': no script errors' + (errs.length ? ' - ' + errs.slice(0, 2).join(' | ') : ''));
    await ctx.close();
  }
  // French (Dec 22): a computer and a phone set to French (Canada)
  for (const [name, opt] of [sizes[0], sizes[2]]) {
    const ctx = await browser.newContext(Object.assign({}, opt, { locale: 'fr-CA' }));
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
    await page.goto(URL);
    await page.waitForSelector('#qsWelcome', { timeout: 20000 });
    await page.waitForFunction(() => /Ouvrir un PDF/.test(document.body.innerText), null, { timeout: 15000 }).catch(() => null);
    let t = await bodyText(page);
    say(/Ouvrir un PDF/.test(t) && /Essayer le plan d'étage exemple/.test(t), name + ': the first screen is in French');
    say(await page.evaluate(() => document.documentElement.lang) === 'fr', name + ': the page says it is French');
    const sb = await page.evaluate(() => (document.getElementById('sidebarToggleButton') || {}).title || '');
    say(/panneau latéral/i.test(sb), name + ': PDF.js in French (' + sb + ')');
    await shot(page, name + '-fr-1-start.png');
    await page.evaluate(() => { const b = [...document.querySelectorAll('#qsWelcome button, #qsWelcome a')].find((x) => /Essayer le plan/.test(x.textContent)); b && b.click(); });
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount >= 1 &&
      document.querySelector('.textLayer span'), null, { timeout: 30000 });
    await page.waitForTimeout(1500);
    const pdfWords = await page.evaluate(() => [...document.querySelectorAll('.textLayer span')].map((s) => s.textContent).join(' '));
    say(/LIVING ROOM/.test(pdfWords), name + ': the PDF\'s own words are not changed');
    t = await bodyText(page);
    say(/Métré|Estimation|Plus d'outils|Enregistrer le PDF/.test(t), name + ': the tools are in French');
    await shot(page, name + '-fr-2-plan.png');
    // Spanish, then straight to French, without starting over
    await page.evaluate(() => window.QSLang.set('es'));
    await page.waitForTimeout(500);
    t = await bodyText(page);
    say(/Presupuesto|Más herramientas|Guardar PDF|Medición/.test(t) && !/Plus d'outils|Enregistrer le PDF|Métré/.test(t), name + ': Spanish on the spot');
    await page.evaluate(() => window.QSLang.set('fr'));
    await page.waitForTimeout(500);
    t = await bodyText(page);
    say(/Plus d'outils|Enregistrer le PDF|Estimation|Métré/.test(t) && !/Presupuesto|Más herramientas|Medición/.test(t), name + ': and French again');
    say(await page.evaluate(() => [...document.querySelectorAll('.qsLangSel option')].some((o) => o.value === 'fr' && o.textContent === 'Français')), name + ': Français in the picker');
    await page.evaluate(() => window.QSLang.set('auto'));
    say(errs.length === 0, name + ': no script errors' + (errs.length ? ' - ' + errs.slice(0, 2).join(' | ') : ''));
    await ctx.close();
  }
  // an English browser: English, and English is kept when picked
  const ctx = await browser.newContext({ locale: 'en-US', viewport: { width: 1200, height: 800 } });
  const page = await ctx.newPage();
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.waitForTimeout(1500);
  const t = await bodyText(page);
  say(/Open a PDF/.test(t) && !/Abrir un PDF/.test(t), 'an English browser stays English');
  await page.selectOption('#qsLangWelcome select', 'es');
  await page.waitForFunction(() => /Abrir un PDF/.test(document.body.innerText), null, { timeout: 10000 }).catch(() => null);
  say(/Abrir un PDF/.test(await bodyText(page)), 'Español picked: Spanish at once');
  await page.reload();
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.waitForFunction(() => /Abrir un PDF/.test(document.body.innerText), null, { timeout: 15000 }).catch(() => null);
  say(/Abrir un PDF/.test(await bodyText(page)), 'Español is remembered on this device');
  await ctx.close();
  await browser.close(); srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
