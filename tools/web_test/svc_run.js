// The service desk on QuantiSheet on the web: the desktop's 24 service
// windows, opened with no PDF; records kept in this browser.
// Jobs in QuantiSheet on the web (stage W2), tried in a real (headless)
// browser:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/jobs_run.js DIR
//
// A made-up job PDF carrying the desktop's own takeoff (measurement
// annotations and its scale file) is opened: the takeoff shows. A count
// is added here, a desktop count erased; Save Job downloads the PDF and
// it's read back (desktop measurements kept or taken out, this browser's
// takeoff inside as quantisheet_webmarks.json). The job is in the recent
// list after a reload and opens again with the same takeoff.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-jobs-test-'));
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const PDFLib = E.PDFLib;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };

// a job as the desktop writes it: 1/4" scale, a 10 ft wall, a 100 sf
// slab and two door counts
async function deskJob() {
  const d = await PDFLib.PDFDocument.create();
  const page = d.addPage([612, 792]);
  const f = await d.embedFont(PDFLib.StandardFonts.Helvetica);
  page.drawText('MADE-UP JOB  SCALE: 1/4" = 1\'-0"', { x: 72, y: 740, size: 12, font: f });
  const ctx = d.context, N = PDFLib.PDFName, S = (t) => PDFLib.PDFString.of(t);
  const annot = (o) => ctx.register(ctx.obj(o));
  const a1 = annot({ Type: 'Annot', Subtype: 'PolyLine', Rect: [70, 698, 254, 702],
                     Vertices: [72, 700, 252, 700], Subj: S('Takeoff:length:10.0:ft:Walls'), C: [1, 0, 0] });
  const a2 = annot({ Type: 'Annot', Subtype: 'Polygon', Rect: [72, 400, 252, 580],
                     Vertices: [72, 400, 252, 400, 252, 580, 72, 580], Subj: S('Takeoff:area:100.0:sq ft:Slab'), C: [0, 0, 1] });
  const a3 = annot({ Type: 'Annot', Subtype: 'Circle', Rect: [294, 294, 306, 306], Subj: S('Takeoff:count:1:ea:Doors') });
  const a4 = annot({ Type: 'Annot', Subtype: 'Circle', Rect: [394, 294, 406, 306], Subj: S('Takeoff:count:1:ea:Doors') });
  const a5 = annot({ Type: 'Annot', Subtype: 'Text', Rect: [500, 700, 520, 720], Contents: S('a note, not takeoff') });
  page.node.set(N.of('Annots'), ctx.obj([a1, a2, a3, a4, a5]));
  // the scale under the name jobs had before the rename (Chief found a real one)
  await d.attach(new TextEncoder().encode(JSON.stringify({ 0: { ppu: 18, unit: 'ft' } })), 'pdfstudio_scale.json',
                 { mimeType: 'application/json' });
  return Buffer.from(await d.save());
}

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(8773);



(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') { errs.push('console: ' + m.text().slice(0, 300)); if (/Traceback/.test(m.text())) console.log('TRACE', m.text().slice(-1500)); } });
  const asked = []; page.on('request', (q) => { const u = q.url();
    if (!u.startsWith('http://127.0.0.1:8773/') && !u.startsWith('blob:') && !u.startsWith('data:') && !u.startsWith('mailto:')) asked.push(u); });
  fs.writeFileSync(WORK + '/Made-up Job J-3.pdf', await deskJob());
  await page.goto('http://127.0.0.1:8773/');
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  // no PDF open: the welcome screen's Service tools
  await page.click('#qsWebServiceBig');
  await page.waitForFunction(() => document.querySelectorAll('#qsCalc .rows.svc button').length > 0 || /didn.t work/.test((document.querySelector('#qsCalc .msg') || {}).textContent || ''),
    null, { timeout: 120000 }).catch(() => {});
  const tools = await page.$$eval('#qsCalc .rows.svc button[data-tool^=svc_]', (b) => b.map((x) => [x.dataset.tool, x.textContent]));
  say(tools.length === 24, tools.length + ' service tools, with no PDF open: ' + tools.map((t) => t[1]).join(', '));
  // every one opens
  const bad = [];
  for (const [name, label] of tools) {
    await page.evaluate((n) => window.QSCalc.openDialog(n), name);
    await page.waitForFunction(() => { const r = document.querySelector('#qsCalc .rows'); const m = document.querySelector('#qsCalc .msg');
      return (r && r.children.length) || (m && /didn.t work/.test(m.textContent)); }, null, { timeout: 60000 }).catch(() => {});
    const msg = await page.textContent('#qsCalc .msg').catch(() => 'no window');
    const n = await page.$$eval('#qsCalc .rows > *', (x) => x.length).catch(() => 0);
    if (n < 2 || /didn.t work|no window/.test(msg)) bad.push(label + ': ' + n + ' ' + msg);
    await page.click('#qsCalc [data-x=close]').catch(() => {});
  }
  say(!bad.length, 'all ' + tools.length + ' open' + (bad.length ? ': ' + bad.join(' | ') : ''));
  // a work order: a made-up customer, Add ticket; it is still there after a reload
  await page.evaluate(() => window.QSCalc.openDialog('svc_workorder'));
  await page.waitForSelector('#qsCalc[data-dialog=svc_workorder] .rows input', { timeout: 60000 });
  const fill = async (ph, v) => { const el = page.locator('#qsCalc .rows input[placeholder="' + ph + '"]').first();
    await el.fill(v); await el.dispatchEvent('change'); await page.waitForTimeout(250); };
  await fill('Customer', 'Made-up Customer LLC');
  await fill('Site', '1 Made-up St');
  await fill('Complaint', 'No cooling (made-up)');
  await page.click('#qsCalc .rows button:text-is("Add ticket")');
  await page.waitForTimeout(800);
  const t1 = await page.textContent('#qsCalc .rows .tbl').catch(() => '');
  say(/Made-up Customer LLC/.test(t1), 'Add ticket puts it on the work order list: ' + (await page.textContent('#qsCalc .msg')));
  // Phone ticket (PDF): a "Save as" becomes a download
  const tick = page.locator('#qsCalc .rows .tbl :text("Made-up Customer LLC")').first();
  if (await tick.count()) { await tick.click(); await page.waitForTimeout(400); }
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }).catch(() => null),
    page.click('#qsCalc .rows button:has-text("Phone ticket")')]);
  say(dl && /\.pdf$/i.test(dl.suggestedFilename()) && fs.statSync(await dl.path()).size > 500,
      'Phone ticket (PDF) downloads: ' + (dl ? dl.suggestedFilename() : 'none: ' + await page.textContent('#qsCalc .msg')));
  // Close and invoice, then Email invoice to office (no share menu in
  // this browser: the PDF downloads and an email to the office opens)
  await fill('Technician', 'Made-up Tech');
  await fill('Hours', '1');
  await page.click('#qsCalc .rows button:text-is("Add time")');
  await page.waitForTimeout(600);
  await page.click('#qsCalc .rows button:text-is("No parts used")');
  await page.waitForTimeout(500);
  const notes = page.locator('#qsCalc .rows textarea').first();
  await notes.fill('Replaced capacitor (made-up).'); await notes.dispatchEvent('change');
  await page.waitForTimeout(300);
  await page.click('#qsCalc .rows button:text-is("Close and invoice")');
  await page.waitForTimeout(800);
  if (await page.$('#qsCalc .ask button.go')) { await page.click('#qsCalc .ask button.go'); await page.waitForTimeout(800); }
  const invMsg = await page.textContent('#qsCalc .rows').catch(() => '');
  const lines = await page.$$eval('#qsCalc .rows > div:not(.btns):not(.tbl)', (d) => d.map((x) => x.textContent).filter((t) => t && t.length < 160));
  say(/Invoice \S+/.test(invMsg), 'Close and invoice makes the invoice' + (/Invoice \S+/.test(invMsg) ? '' : ': ' + JSON.stringify(lines)));
  await page.click('#qsCalc [data-x=mail]');
  await page.waitForSelector('#qsCalc .ask.mail .inv', { timeout: 30000 }).catch(() => {});
  await page.fill('#qsCalc .ask [data-x=office]', 'office@example.com');
  await page.dispatchEvent('#qsCalc .ask [data-x=office]', 'change');
  await page.waitForTimeout(500);
  await page.click('#qsCalc .ask [data-x=send]');            // get it ready
  await page.waitForFunction(() => /Open email|Send/.test(document.querySelector('#qsCalc .ask [data-x=send]').textContent), null, { timeout: 30000 }).catch(() => {});
  const mailto = [];
  page.on('framenavigated', (f) => { if (/^mailto:/.test(f.url())) mailto.push(f.url()); });
  page.on('request', (q) => { if (/^mailto:/.test(q.url())) mailto.push(q.url()); });
  const [idl] = await Promise.all([page.waitForEvent('download', { timeout: 30000 }).catch(() => null),
    page.click('#qsCalc .ask [data-x=send]')]);
  await page.waitForTimeout(800);
  say(idl && /^Invoice .+\.pdf$/.test(idl.suggestedFilename()) && fs.statSync(await idl.path()).size > 500,
      'Email invoice: the invoice PDF downloads (' + (idl ? idl.suggestedFilename() : 'none') + ')');
  say(mailto.some((u) => u.startsWith('mailto:office%40example.com?subject=Invoice%20') && /Total%3A/.test(u)),
      'and an email to the office opens with the subject and details filled in');
  say(/Marked as emailed/.test(await page.textContent('#qsCalc .ask [data-x=note]').catch(() => '')), 'and the invoice is marked as emailed to the office');
  await page.click('#qsCalc .ask [data-x=cancel]');
  await page.click('#qsCalc [data-x=mail]');
  await page.waitForSelector('#qsCalc .ask.mail .inv', { timeout: 30000 }).catch(() => {});
  say(/emailed \d{4}-/.test(await page.textContent('#qsCalc .ask .list').catch(() => '')) &&
      (await page.inputValue('#qsCalc .ask [data-x=office]')) === 'office@example.com', 'the list shows it emailed, and the office address is remembered');
  // a phone with a share menu: the PDF goes to it, attached (stand-in share)
  await page.evaluate(() => { window.__shared = null; navigator.canShare = () => true;
    navigator.share = (d) => { window.__shared = { files: d.files.map((f) => [f.name, f.type, f.size]), title: d.title, text: d.text }; return Promise.resolve(); }; });
  await page.click('#qsCalc .ask [data-x=send]');
  await page.waitForFunction(() => /Send/.test(document.querySelector('#qsCalc .ask [data-x=send]').textContent), null, { timeout: 30000 }).catch(() => {});
  await page.click('#qsCalc .ask [data-x=send]');
  await page.waitForTimeout(600);
  const shared = await page.evaluate(() => window.__shared);
  say(shared && shared.files.length === 1 && shared.files[0][1] === 'application/pdf' && /^Invoice /.test(shared.title) && /Total:/.test(shared.text),
      'with a share menu the invoice PDF is shared, attached, with its subject and details: ' + JSON.stringify(shared).slice(0, 160));
  await page.click('#qsCalc .ask [data-x=cancel]');
  await page.click('#qsCalc [data-x=close]');
  await page.waitForTimeout(1500);           // the browser's storage is written
  await page.reload();
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  await page.click('#qsWebServiceBig');
  await page.waitForFunction(() => document.querySelectorAll('#qsCalc .rows.svc button').length > 0, null, { timeout: 120000 }).catch(() => {});
  await page.click('#qsCalc .rows.svc button[data-tool=svc_workorder]');
  await page.waitForSelector('#qsCalc[data-dialog=svc_workorder] .rows .tbl', { timeout: 60000 }).catch(() => {});
  say(/Made-up Customer LLC/.test(await page.textContent('#qsCalc .rows .tbl').catch(() => '')), 'the work order is still there after a reload (kept in this browser)');
  await page.click('#qsCalc [data-x=close]');
  // Customer Campaigns (Dec 12): the customer from the work order, an
  // email address set here, a ready-made campaign, and Email Next opens
  // the email in this device's own mail app (a mailto: link)
  await page.evaluate(() => window.QSCalc.openDialog('svc_campaigns'));
  await page.waitForSelector('#qsCalc[data-dialog=svc_campaigns] .rows .tbl', { timeout: 60000 }).catch(() => {});
  say(/Made-up Customer LLC/.test(await page.textContent('#qsCalc .rows .tbl').catch(() => '')),
      'Customer Campaigns lists the customer from the work order: ' + (await page.textContent('#qsCalc .msg').catch(() => '')));
  const crow = page.locator('#qsCalc .rows .tbl :text("Made-up Customer LLC")').first();
  if (await crow.count()) { await crow.click(); await page.waitForTimeout(400); }
  await page.click('#qsCalc .rows button:text-is("Set Email…")');
  await page.waitForSelector('#qsCalc .ask input', { timeout: 30000 }).catch(() => {});
  await page.fill('#qsCalc .ask input', 'customer@example.com');
  await page.click('#qsCalc .ask button.go');
  await page.waitForTimeout(800);
  say(/customer@example\.com/.test(await page.textContent('#qsCalc .rows .tbl').catch(() => '')), 'Set Email puts the address on the customer');
  await page.click('#qsCalc .rows button:text-is("New Campaign")');
  await page.waitForTimeout(800);
  const subj = await page.$$eval('#qsCalc .rows input', (i) => i.map((x) => x.value).join(' | '));
  say(/tune-up/i.test(subj), 'New Campaign fills in the ready-made tune-up message');
  await page.click('#qsCalc .rows button:text-is("Email Next (mail app)")');
  await page.waitForTimeout(1000);
  const opened = mailto.concat(await page.$$eval('#qsCalc .msg a', (a) => a.map((x) => x.href)));
  const camp = opened.find((u) => u.startsWith('mailto:customer@example.com?subject='));
  say(!!camp && /Hi%20Made-up%20Customer%20LLC/.test(camp), 'Email Next opens the email in the mail app, filled in: ' + (camp || JSON.stringify(opened)).slice(0, 120));
  say(/is open in your mail app/.test(await page.textContent('#qsCalc').catch(() => '')), 'and says it is open and how many are left');
  await page.click('#qsCalc [data-x=close]');
  // with a PDF open: the Service button, and the Service group in More tools
  await page.setInputFiles('#fileInput', WORK + '/Made-up Job J-3.pdf');
  await page.waitForSelector('#qsWebService', { state: 'attached', timeout: 30000 }).catch(() => {});
  say(!!(await page.$('#qsWebService')), 'a Service button in the toolbar');
  await page.waitForFunction(() => window.PDFViewerApplication.pdfDocument && window.QSTakeoff && window.QSTakeoff.count() >= 1, null, { timeout: 30000 }).catch(() => {});
  await page.click('#qsWebEstimate');
  await page.waitForFunction(() => document.querySelector('#qsEst [data-x=more] optgroup[label=Service]'), null, { timeout: 60000 }).catch(() => {});
  const nsvc = await page.$$eval('#qsEst [data-x=more] optgroup[label=Service] option', (o) => o.length).catch(() => 0);
  say(nsvc === 24, 'Estimate > More tools has a Service group: ' + nsvc);
  // phone: the service list fits
  await page.click('#qsEst [data-x=close]').catch(() => {});
  await page.setViewportSize({ width: 390, height: 800 });
  await page.evaluate(() => window.QSCalc.openService());
  await page.waitForFunction(() => document.querySelectorAll('#qsCalc .rows.svc button').length > 0, null, { timeout: 60000 }).catch(() => {});
  const w = await page.evaluate(() => { const b = document.querySelector('#qsCalc .box').getBoundingClientRect(); return [b.left, b.right]; });
  say(w[0] >= 0 && w[1] <= 390, 'the service list fits a phone: ' + JSON.stringify(w));
  const s2 = await page.$('#qsWebService2');
  say(!!s2, 'on a narrow screen Service sits in the takeoff column');
  // every service tool on a phone (iPhone 13, Pixel 7): the window is the
  // screen, nothing runs off the side, buttons and fields are finger-sized,
  // Close stays on screen
  for (const dev of ['iPhone 13', 'Pixel 7', 'iPhone SE']) {
    const pc = await browser.newContext(Object.assign({}, devices[dev], { acceptDownloads: true }));
    const pp = await pc.newPage();
    pp.on('pageerror', (e) => errs.push(dev + ': ' + String(e)));
    await pp.goto('http://127.0.0.1:8773/');
    await pp.waitForSelector('#qsWelcome', { timeout: 20000 });
    await pp.waitForTimeout(800);
    const pw = await pp.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
    say(pw[0] <= pw[1], dev + ': the page is no wider than the screen (' + pw.join(' / ') + ')');
    await pp.tap('#qsWebServiceBig');
    await pp.waitForFunction(() => document.querySelectorAll('#qsCalc .rows.svc button').length > 0, null, { timeout: 120000 }).catch(() => {});
    const problems = [];
    for (const [name, label] of tools) {
      await pp.evaluate((n) => window.QSCalc.openDialog(n), name);
      await pp.waitForFunction(() => { const r = document.querySelector('#qsCalc .rows'); return r && r.children.length; }, null, { timeout: 60000 }).catch(() => {});
      const m = await pp.evaluate(() => {
        const vw = window.innerWidth, vh = window.innerHeight;
        const box = document.querySelector('#qsCalc .box').getBoundingClientRect();
        const rows = document.querySelector('#qsCalc .rows');
        const close = document.querySelector('#qsCalc [data-x=close]').getBoundingClientRect();
        const small = Array.from(document.querySelectorAll('#qsCalc .rows button, #qsCalc .rows input:not([type=checkbox]):not([type=file]), #qsCalc .rows select'))
          .filter((e) => e.offsetParent && e.getBoundingClientRect().height < 43.5).length;
        const wide = Array.from(document.querySelectorAll('#qsCalc .rows *')).filter((e) => e.getBoundingClientRect().right > vw + 1 && e.offsetParent).length;
        return { full: box.left <= 0.5 && box.right >= vw - 0.5, side: rows.scrollWidth - rows.clientWidth, small, wide,
                 close: close.bottom <= vh + 0.5 && close.top >= 0 };
      });
      if (!m.full || m.side > 2 || m.small || m.wide || !m.close) problems.push(label + ' ' + JSON.stringify(m));
      if (name === 'svc_workorder') {
        // the email panel is finger-sized too, with 16 px text
        await pp.click('#qsCalc [data-x=mail]');
        await pp.waitForSelector('#qsCalc .ask.mail [data-x=office]', { timeout: 30000 }).catch(() => {});
        const em = await pp.evaluate(() => Array.from(document.querySelectorAll('#qsCalc .ask input, #qsCalc .ask button'))
          .filter((e) => e.offsetParent).map((e) => [Math.round(e.getBoundingClientRect().height), parseFloat(getComputedStyle(e).fontSize)]));
        if (!em.length || em.some(([h, f]) => h < 43.5 || f < 16)) problems.push('email panel ' + JSON.stringify(em));
        await pp.click('#qsCalc .ask [data-x=cancel]').catch(() => {});
      }
      if (name === 'svc_workorder' || name === 'svc_dispatch' || name === 'svc_refrigerant') await pp.screenshot({ path: WORK + '/phone-' + dev.replace(' ', '') + '-' + name + '.png' });
      await pp.click('#qsCalc [data-x=close]').catch(() => {});
    }
    say(!problems.length, dev + ': all ' + tools.length + ' service tools fit the phone' + (problems.length ? ': ' + problems.slice(0, 4).join(' | ') : ''));
    await pc.close();
  }
  // Back Office steps say "use the desktop app" (it's a desktop program)
  await page.setViewportSize({ width: 1280, height: 860 });
  await page.evaluate(() => window.QSCalc.openDialog('svc_dispatch'));
  await page.waitForSelector('#qsCalc[data-dialog=svc_dispatch] .rows button', { timeout: 60000 });
  await page.click('#qsCalc .rows button:has-text("Send week")');
  await page.waitForTimeout(800);
  if (await page.$('#qsCalc .ask button.go')) { await page.click('#qsCalc .ask button.go'); await page.waitForTimeout(800); }
  const bo = (await page.textContent('#qsCalc .msg')) + ' ' + (await page.textContent('#qsCalc .rows'));
  say(/desktop app/.test(bo) || /No hours logged/.test(bo), "Dispatch's Send week's hours says to use the desktop app (or that there are no hours): " + ((bo.match(/(Back Office[^.]*\.|No hours[^.]*\.)/) || [''])[0]));
  await page.click('#qsCalc [data-x=close]');
  await page.evaluate(() => window.QSCalc.openDialog('svc_workorder'));
  await page.waitForSelector('#qsCalc[data-dialog=svc_workorder] .rows .tbl', { timeout: 60000 });
  const row1 = page.locator('#qsCalc .rows .tbl tr[data-i]').first();
  if (await row1.count()) { await row1.click(); await page.waitForTimeout(400); }
  for (const label of ['Send invoices', 'Reverse selected invoice']) {
    const b = page.locator('#qsCalc .rows button', { hasText: label }).first();
    if (!(await b.count())) { say(false, label + ' button is there'); continue; }
    await b.click();
    await page.waitForTimeout(800);
    for (let k = 0; k < 3 && await page.$('#qsCalc .ask'); k++) {
      const inp = await page.$('#qsCalc .ask input:not([type=file])');
      if (inp) await inp.fill('Made-up reason');
      await page.click('#qsCalc .ask button.go'); await page.waitForTimeout(800);
    }
    const t = (await page.textContent('#qsCalc .msg')) + ' ' + (await page.textContent('#qsCalc .rows'));
    const okMsg = /desktop app/.test(t) || (/Reverse/.test(label) && /was never sent to Back Office/.test(t));
    say(okMsg && !/cannot import|Traceback/.test(t), label + ' answers plainly (use the desktop app, or why not)')
  }
  await page.click('#qsCalc [data-x=close]');
  // iPad Mini: a job opens with Edit on; the edit bar doesn't cover
  // Estimate and Service, which are on the toolbar as on the desktop
  // (web-tablet.js, 1.1.60-w6d)
  const ic = await browser.newContext(Object.assign({}, devices['iPad Mini']));
  const ip = await ic.newPage();
  await ip.goto('http://127.0.0.1:8773/');
  await ip.waitForSelector('#qsWelcome', { timeout: 20000 });
  await ip.setInputFiles('#fileInput', WORK + '/Made-up Job J-3.pdf');
  await ip.waitForSelector('#qsWebService', { state: 'attached', timeout: 30000 }).catch(() => {});
  await ip.waitForTimeout(1500);
  const reach = await ip.evaluate(() => ['qsWebEstimate', 'qsWebService'].map((id) => { const b = document.getElementById(id);
    if (!b || !b.offsetParent) return id + ':hidden'; const r = b.getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return id + ':' + (e === b || b.contains(e)); }));
  say(reach.every((x) => /:true$/.test(x)), 'iPad Mini with Edit on: Estimate and Service can be tapped (' + reach.join(', ') + ')');
  // iPad: service-window fields have 16 px text (a touch screen of any width)
  await ip.click('#qsWebService');
  await ip.waitForFunction(() => document.querySelectorAll('#qsCalc .rows.svc button').length > 0, null, { timeout: 120000 });
  await ip.click('#qsCalc .rows.svc button');
  await ip.waitForFunction(() => document.querySelector('#qsCalc[data-dialog]') && document.querySelectorAll('#qsCalc .rows input, #qsCalc .rows select').length > 0, null, { timeout: 60000 }).catch(() => {});
  const small = await ip.evaluate(() => { const f = [...document.querySelectorAll('#qsCalc .rows input:not([type=checkbox]), #qsCalc .rows select, #qsCalc .rows textarea')].filter((e) => e.offsetParent);
    return [f.length, f.filter((e) => parseFloat(getComputedStyle(e).fontSize) < 16).length]; });
  say(small[0] > 0 && small[1] === 0, 'iPad: service-window fields have 16 px text (' + small[1] + ' of ' + small[0] + ' smaller)');
  await ic.close();
  // iPad landscape (1024): Estimate is on the toolbar (as on the desktop),
  // not again in the takeoff column, and the page is no wider than the screen
  const lc = await browser.newContext(Object.assign({}, devices['iPad Mini landscape']));
  const lp = await lc.newPage();
  await lp.goto('http://127.0.0.1:8773/');
  await lp.waitForSelector('#qsWelcome', { timeout: 20000 });
  await lp.setInputFiles('#fileInput', WORK + '/Made-up Job J-3.pdf');
  await lp.waitForSelector('#qsWebEstimate', { state: 'attached', timeout: 30000 }).catch(() => {});
  await lp.waitForTimeout(1500);
  const land = await lp.evaluate(() => { const tr = document.getElementById('toolbarViewerRight'), mid = document.getElementById('toolbarViewerMiddle');
    const e = document.getElementById('qsWebEstimate'), e2 = document.getElementById('qsWebEstimate2');
    const left = document.getElementById('toolbarViewerLeft'); const R = (x) => x.getBoundingClientRect();
    return { spare: Math.round((R(mid).left - R(left).right) + (R(tr).left - R(mid).right)), page: document.documentElement.scrollWidth, w: innerWidth,
             top: !!(e && e.offsetParent), col: !!(e2 && e2.offsetParent) }; });
  say(land.page <= land.w && land.top && !land.col, 'iPad landscape: Estimate on the toolbar, not again in the takeoff column, nothing wider than the screen: ' + JSON.stringify(land));
  await lc.close();
  say(asked.length === 0, 'nothing was asked of any other site: ' + (asked.slice(0, 3).join(' ') || 'none'));
  say(errs.length === 0, 'no page errors' + (errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''));
  console.log(fails ? fails + ' failed' : 'all ok');
  await browser.close(); srv.close();
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.stack); process.exit(1); });
