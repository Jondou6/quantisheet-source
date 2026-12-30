// Open in QuantiSheet: the store listing's pictures, made in a real browser.
//
//     node tools/addon_test/store_shots.js OUTDIR
//     QS_BROWSER=/usr/bin/microsoft-edge-stable node tools/addon_test/store_shots.js OUTDIR
//
// Makes, from the add-on as it is in browser_extension/ and a made-up plan
// (make_store_plan.py):
//   screenshot-1-takeoff.png   1280x800  takeoff in the add-on's viewer
//   screenshot-2-markup.png    1280x800  a note and a highlight in the viewer
//   screenshot-3-popup.png     1280x800  the toolbar window over a web page
//   logo-300.png               300x300   the store logo (the add-on's icon)
//   promo-small-440x280.png, promo-large-1400x560.png   the promo tiles
// In QuantiSheet red (the logo's), no teal or blue (Jon's branding rule, Dec 29).
// Item names are picked so their takeoff colours are red, orange and brown.
// Everything shown is invented. Nothing is uploaded.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const { execFileSync } = require('child_process');
const ROOT = path.resolve(__dirname, '..', '..');
const OUT = path.resolve(process.argv[2] || 'store-shots');
fs.mkdirSync(OUT, { recursive: true });
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-shots-'));
execFileSync('python3', [path.join(__dirname, 'make_store_plan.py'), WORK + '/plan.pdf']);
const EXT = WORK + '/ext';
fs.cpSync(path.join(ROOT, 'browser_extension'), EXT, { recursive: true });
{ const mp = EXT + '/manifest.json'; const m = JSON.parse(fs.readFileSync(mp, 'utf8'));
  m.permissions = m.permissions.concat(m.optional_permissions || []); delete m.optional_permissions;
  m.host_permissions = m.optional_host_permissions || []; delete m.optional_host_permissions;
  fs.writeFileSync(mp, JSON.stringify(m)); }
const ICON = 'data:image/png;base64,' + fs.readFileSync(path.join(ROOT, 'icon.png')).toString('base64');
const PAGE = `<!doctype html><meta charset=utf-8><title>Made-up Clinic, Phase 2: bid documents</title>
<style>body{font:15px/1.5 "Segoe UI",Arial,sans-serif;margin:0;color:#222;background:#f4f5f6}
header{background:#3a3a3a;color:#fff;padding:18px 40px;font-size:20px;font-weight:600}
main{max-width:760px;margin:30px 40px;background:#fff;padding:24px 30px;border-radius:8px;box-shadow:0 1px 3px #0002}
h1{font-size:22px;margin:0 0 6px}.muted{color:#667}
li{margin:10px 0}a{color:#222}</style>
<header>Made-up County Public Works &middot; Bids</header>
<main><h1>Made-up Clinic, Phase 2</h1><p class=muted>Bids due Friday, 2:00 PM. Plans and specifications:</p>
<ul><li><a href="/A-101.pdf">A-101 First Floor Plan.pdf</a></li><li><a href="/A-101.pdf">A-201 Elevations.pdf</a></li>
<li><a href="/A-101.pdf">E-101 Lighting Plan.pdf</a></li><li><a href="/A-101.pdf">Project Manual.pdf</a></li></ul>
<p class=muted>Questions to the project manager by Tuesday.</p></main>`;
const srv = http.createServer((q, r) => {
  if (q.url.startsWith('/A-101.pdf')) { r.writeHead(200, { 'content-type': 'application/pdf' }); r.end(fs.readFileSync(WORK + '/plan.pdf')); }
  else { r.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); r.end(PAGE); }
}).listen(8766);
const B = 'http://127.0.0.1:8766';
const wait = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'qss-'));
  const browser = process.env.QS_BROWSER ? { executablePath: process.env.QS_BROWSER } : { channel: 'chromium' };
  const ctx = await chromium.launchPersistentContext(dir, { ...browser, headless: true, viewport: { width: 1280, height: 800 },
    args: [`--disable-extensions-except=${EXT}`, `--load-extension=${EXT}`] });
  let [sw] = ctx.serviceWorkers(); if (!sw) sw = await ctx.waitForEvent('serviceworker', { timeout: 15000 });
  const id = sw.url().split('/')[2];
  await sw.evaluate(() => chrome.storage.local.set({ options: { always: false, button: false, viewer: false } }));
  const view = async () => {
    const v = await ctx.newPage();
    await v.goto(`chrome-extension://${id}/pdfjs/web/viewer.html?src=` + encodeURIComponent(B + '/A-101.pdf'));
    await v.waitForFunction(() => window.PDFViewerApplication && PDFViewerApplication.pdfDocument, null, { timeout: 20000 });
    await wait(1500);
    return v;
  };
  // 1. takeoff
  {
    const v = await view();
    await v.click('#qsTakeoffBtn'); await wait(500);
    await v.evaluate(() => { PDFViewerApplication.pdfViewer.currentScaleValue = 'page-fit'; }); await wait(1200);
    const idx = await v.evaluate(() => [...document.querySelectorAll('#qsPreset option')].findIndex(o => o.textContent.startsWith('1/4')));
    await v.selectOption('#qsPreset', { index: idx }); await wait(300);
    const pg = await v.evaluate(() => { const d = document.querySelector('.page'); const r = d.getBoundingClientRect(); return [r.left + d.clientLeft, r.top + d.clientTop, PDFViewerApplication.pdfViewer.getPageView(0).viewport.scale]; });
    const at = (x, y) => [pg[0] + x * pg[2], pg[1] + y * pg[2]];   // PDF points from the top left -> screen
    const clicks = async (pts) => { for (const q of pts) { const p = at(q[0], q[1]); await v.mouse.click(p[0], p[1]); await wait(80); } };
    const FT = 18, x0 = 90, y0 = 90;
    await v.fill('#qsGroup', 'Outside Walls'); await v.click('button[data-tool=length]');
    await clicks([[x0, y0], [x0 + 52 * FT, y0], [x0 + 52 * FT, y0 + 32 * FT], [x0, y0 + 32 * FT], [x0, y0 + 2]]);
    await v.keyboard.press('Enter'); await wait(300);
    await v.fill('#qsGroup', 'Exam Flooring'); await v.click('button[data-tool=area]');
    await clicks([[x0 + 20 * FT, y0 + 8], [x0 + 52 * FT - 8, y0 + 8], [x0 + 52 * FT - 8, y0 + 14 * FT], [x0 + 20 * FT, y0 + 14 * FT]]);
    await v.keyboard.press('Enter'); await wait(300);
    await v.fill('#qsGroup', 'Doors'); await v.click('button[data-tool=count]');
    await clicks([[x0 + 21.5 * FT, y0 + 24 * FT], [x0 + 29.5 * FT, y0 + 14 * FT], [x0 + 45.5 * FT, y0 + 14 * FT], [x0 + 11.5 * FT, y0 + 18 * FT]]);
    await v.click('button[data-tool=count]'); await wait(400);
    await v.mouse.move(5, 400);
    await v.screenshot({ path: OUT + '/screenshot-1-takeoff.png' });
    console.log('takeoff:', JSON.stringify(await v.evaluate(() => document.getElementById('qsTotals').innerText.split('\n'))));
    await v.close();
  }
  // 2. mark up with the viewer's own tools: a text note and a drawing
  {
    const v = await view();
    await v.evaluate(() => { PDFViewerApplication.pdfViewer.currentScaleValue = 'page-fit'; }); await wait(1200);
    const pg = await v.evaluate(() => { const d = document.querySelector('.page'); const r = d.getBoundingClientRect(); return [r.left + d.clientLeft, r.top + d.clientTop, PDFViewerApplication.pdfViewer.getPageView(0).viewport.scale]; });
    const at = (x, y) => [pg[0] + x * pg[2], pg[1] + y * pg[2]];
    // a takeoff kept from picture 1: start this one clean
    const fresh = await v.$('text=Start fresh'); if (fresh) { await fresh.click(); await wait(300); }
    await v.click('#editorFreeText'); await wait(300);
    await v.fill('#editorFreeTextFontSize', '22').catch(() => {}); await v.dispatchEvent('#editorFreeTextFontSize', 'input').catch(() => {}); await wait(200);
    let p = at(540, 440); await v.mouse.click(p[0], p[1]); await wait(300);
    await v.keyboard.type('Verify door swing with owner'); await wait(200);
    await v.keyboard.press('Escape'); await wait(300);
    await v.click('#editorInk'); await wait(300);
    // a cloud-ish loop round the staff room door
    const c = at(486, 342), rr = 30 * pg[2];
    await v.mouse.move(c[0] + rr, c[1]); await v.mouse.down();
    for (let a = 0; a <= 360; a += 12) { await v.mouse.move(c[0] + rr * Math.cos(a * Math.PI / 180), c[1] + rr * Math.sin(a * Math.PI / 180)); }
    await v.mouse.up(); await wait(300);
    await v.click('#editorInk'); await wait(300);
    await v.mouse.move(5, 400);
    await v.screenshot({ path: OUT + '/screenshot-2-markup.png' });
    await v.close();
  }
  // 3. the toolbar window over a bid page. A browser can't photograph its
  // own toolbar popup headless, so the popup page is drawn on its own (with
  // the PDF tab as its tab) and set where the toolbar would show it.
  {
    const bg = await ctx.newPage(); await bg.goto(B + '/'); await wait(500);
    const pdfTab = await ctx.newPage(); await pdfTab.goto(B + '/A-101.pdf').catch(() => {}); await wait(800);
    const tab = await sw.evaluate((u) => chrome.tabs.query({}).then(a => a.find(x => x.url === u)), B + '/A-101.pdf');
    const pop = await ctx.newPage(); await pop.setViewportSize({ width: 300, height: 600 });
    await pop.addInitScript((t) => { const q = chrome.tabs.query.bind(chrome.tabs); chrome.tabs.query = (o, cb) => { const r = [Object.assign({}, t, { title: 'A-101 First Floor Plan.pdf' })]; if (cb) { cb(r); return; } return Promise.resolve(r); }; }, tab);
    await pop.goto(`chrome-extension://${id}/popup.html`); await wait(800);
    const h = await pop.evaluate(() => document.body.scrollHeight);
    await pop.setViewportSize({ width: 300, height: h }); await wait(200);
    const popPng = await pop.screenshot();
    const bgPng = await bg.screenshot();
    const comp = await ctx.newPage(); await comp.setViewportSize({ width: 1280, height: 800 });
    await comp.setContent(`<body style="margin:0;width:1280px;height:800px;overflow:hidden;font:13px Segoe UI,Arial">
      <div style="height:44px;background:#eef1f3;border-bottom:1px solid #cfd5d9;display:flex;align-items:center;gap:10px;padding:0 12px">
        <div style="flex:1;background:#fff;border-radius:16px;height:28px;line-height:28px;padding:0 14px;color:#445">bids.example.gov/made-up-clinic</div>
        <img src="data:image/png;base64,${fs.readFileSync(EXT + '/icons/icon32.png').toString('base64')}" style="width:22px;height:22px;padding:4px;border-radius:6px;background:#dfe4e7"></div>
      <img src="data:image/png;base64,${bgPng.toString('base64')}" style="display:block;width:1280px;height:756px;object-fit:cover;object-position:top">
      <img src="data:image/png;base64,${popPng.toString('base64')}" style="position:absolute;right:14px;top:48px;width:300px;border-radius:8px;box-shadow:0 6px 24px #0005"></body>`);
    await wait(300);
    await comp.screenshot({ path: OUT + '/screenshot-3-popup.png' });
    for (const p of [bg, pdfTab, pop, comp]) await p.close();
  }
  // logo and promo tiles
  {
    const p = await ctx.newPage();
    await p.setViewportSize({ width: 300, height: 300 });
    await p.setContent(`<body style="margin:0;background:transparent"><img src="${ICON}" style="width:300px;height:300px;display:block">`);
    await p.screenshot({ path: OUT + '/logo-300.png', omitBackground: true });
    const tile = (w, h, big) => `<body style="margin:0;width:${w}px;height:${h}px;overflow:hidden;background:linear-gradient(135deg,#e34139,#bd2322 55%,#9e1b1a);font-family:'Segoe UI',Arial,sans-serif;color:#fff;display:flex;align-items:center;gap:${big ? 48 : 22}px;padding:0 ${big ? 90 : 30}px;box-sizing:border-box">
      <img src="${ICON}" style="width:${big ? 240 : 112}px;height:${big ? 240 : 112}px;border-radius:22%;box-shadow:0 0 0 ${big ? 8 : 4}px #fff,0 8px 24px #0005">
      <div><div style="font-size:${big ? 64 : 30}px;font-weight:700;line-height:1.1">Open in QuantiSheet</div>
      <div style="font-size:${big ? 30 : 16}px;opacity:.92;margin-top:${big ? 18 : 10}px;line-height:1.3">Plan PDFs from the browser to your takeoff${big ? '.<br>View, mark up and measure on the way.' : ''}</div></div></body>`;
    await p.setViewportSize({ width: 440, height: 280 }); await p.setContent(tile(440, 280, false)); await wait(200);
    await p.screenshot({ path: OUT + '/promo-small-440x280.png' });
    await p.setViewportSize({ width: 1400, height: 560 }); await p.setContent(tile(1400, 560, true)); await wait(200);
    await p.screenshot({ path: OUT + '/promo-large-1400x560.png' });
    await p.close();
  }
  await ctx.close(); srv.close();
  console.log('saved in', OUT, fs.readdirSync(OUT).join(' '));
})().catch(e => { console.error(e); process.exit(1); });
