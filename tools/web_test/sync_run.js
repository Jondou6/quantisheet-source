// Sync and Excel on QuantiSheet on the web (Dec 12, the Dec 12 comparison gaps work),
// tried in a real (headless) browser with the real Python engine:
//
//     python3 tools/build_web_app.py DIR
//     python3 tools/web_test/sync_made_up.py make WORK
//     node tools/web_test/sync_run.js DIR WORK [SHOTS]
//
// A computer (Chrome/Edge: a folder it keeps syncing, a workbook it keeps
// in step) and an iPhone (the sync file, a picked workbook). The folder
// picker can't be driven headless, so it is answered with the browser's
// own private folder holding WORK/OneDrive's files; what the page wrote
// is copied back and the PC's side is checked by sync_made_up.py check.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const { execFileSync } = require('child_process');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const WORK = path.resolve(process.argv[3] || 'sync-work');
const SHOTS = process.argv[4] ? path.resolve(process.argv[4]) : null;
const SYNC = path.join(WORK, 'OneDrive', 'QuantiSheet Sync');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8786, URL = 'http://127.0.0.1:' + PORT + '/';

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  r.end(fs.readFileSync(f));
}).listen(PORT);

async function shot(page, name) {
  if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); }
}

async function start(browser, opts, phone) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  if (phone) {
    // a phone's browser: no folder or file handles
    await ctx.addInitScript(() => { window.showDirectoryPicker = undefined; window.showOpenFilePicker = undefined; });
  } else {
    // the pickers answered with the browser's private folder
    await ctx.addInitScript(() => {
      window.showDirectoryPicker = async () => (await navigator.storage.getDirectory()).getDirectoryHandle('OneDrive', { create: true });
      window.showOpenFilePicker = async () => [await (await navigator.storage.getDirectory()).getFileHandle('bid.xlsx', { create: true })];
    });
  }
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  return { ctx, page, errs };
}

const msg = (page, re, ms) => page.waitForFunction((src) => {
  const m = document.querySelector('#qsSync .msg');
  return m && new RegExp(src).test(m.textContent);
}, re.source, { timeout: ms || 60000 }).catch(async (e) => {
  console.log('waiting for ' + re + ', the window says: ' + await page.evaluate(() => {
    const b = document.querySelector('#qsSync');
    return b ? b.querySelector('.msg').textContent + ' | ' + b.querySelector('.body').textContent.slice(0, 300) : 'no window';
  }));
  throw e;
});

async function openJob(page) {
  await page.setInputFiles('#fileInput', path.join(WORK, 'job.pdf'));
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount >= 1 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(2500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done && await done.isVisible()) { await done.click(); await page.waitForTimeout(400); }
  }
}

const board = (page) => page.evaluate(async () => (await window.QSPy.call('board_list', {})).items.map((o) => o.project).sort());

function readSync() {
  const files = {};
  for (const n of fs.readdirSync(path.join(SYNC, 'devices'))) files['devices/' + n] = [...fs.readFileSync(path.join(SYNC, 'devices', n))];
  files['QuantiSheet Sync.qssync'] = [...fs.readFileSync(path.join(SYNC, 'QuantiSheet Sync.qssync'))];
  return files;
}

(async () => {
  const browser = await chromium.launch();
  // ---- a computer: the folder and the workbook --------------------------------
  {
    const { ctx, page, errs } = await start(browser, { viewport: { width: 1366, height: 860 }, deviceScaleFactor: SHOTS ? 2 : 1 });
    await page.evaluate(async ({ files, book }) => {
      const root = await navigator.storage.getDirectory();
      const qs = await (await root.getDirectoryHandle('OneDrive', { create: true })).getDirectoryHandle('QuantiSheet Sync', { create: true });
      for (const [name, bytes] of Object.entries(files)) {
        const parts = name.split('/');
        const dir = parts.length > 1 ? await qs.getDirectoryHandle(parts[0], { create: true }) : qs;
        const w = await (await dir.getFileHandle(parts[parts.length - 1], { create: true })).createWritable();
        await w.write(new Uint8Array(bytes)); await w.close();
      }
      const w = await (await root.getFileHandle('bid.xlsx', { create: true })).createWritable();
      await w.write(new Uint8Array(book)); await w.close();
    }, { files: readSync(), book: [...fs.readFileSync(path.join(WORK, 'bid.xlsx'))] });
    await page.waitForSelector('#qsWebSyncBig', { timeout: 20000 });
    say(await page.$eval('#qsWebSyncBig', (b) => b.parentNode.id === 'qsWelcomeTools'), 'first screen has Sync');
    await page.click('#qsWebSyncBig');
    await page.waitForSelector('#qsSync [data-x=pick]', { timeout: 240000 });
    await page.fill('#qsSync [data-x=name]', 'Test Laptop');
    await page.dispatchEvent('#qsSync [data-x=name]', 'change');
    await shot(page, 'web-desktop-1-sync-folder.png');
    await page.click('#qsSync [data-x=pick]');
    await msg(page, /Synced/);
    const m1 = await page.textContent('#qsSync .msg');
    say(/1 bid\(s\) updated/.test(m1), 'the PC\'s bid came in (' + m1 + ')');
    say(JSON.stringify(await board(page)) === '["Test Pier"]', 'the Bid Board has the PC\'s bid');
    say(/Syncing with the folder OneDrive/.test(await page.textContent('#qsSync .body')), 'the folder is kept for next time');
    await page.evaluate(() => window.QSPy.call('board_save', { item: { project: 'Test Gym', gc: 'Test GC' } }));
    await page.click('#qsSync [data-x=now]');
    await msg(page, /Synced .*at/);
    await shot(page, 'web-desktop-2-synced.png');
    // what the page wrote, back to the folder the PC reads
    const wrote = await page.evaluate(async () => {
      const qs = await (await (await navigator.storage.getDirectory()).getDirectoryHandle('OneDrive')).getDirectoryHandle('QuantiSheet Sync');
      const out = {};
      for await (const [n, h] of (await qs.getDirectoryHandle('devices')).entries()) out['devices/' + n] = Array.from(new Uint8Array(await (await h.getFile()).arrayBuffer()));
      out['QuantiSheet Sync.qssync'] = Array.from(new Uint8Array(await (await (await qs.getFileHandle('QuantiSheet Sync.qssync')).getFile()).arrayBuffer()));
      return out;
    });
    say(Object.keys(wrote).filter((n) => n.startsWith('devices/')).length === 2, 'the page wrote its own device file beside the PC\'s');
    for (const [n, b] of Object.entries(wrote)) fs.writeFileSync(path.join(SYNC, n), Buffer.from(b));
    // Excel Live Sync with the job open
    await page.click('#qsSync [data-x=close]');
    await openJob(page);
    await page.waitForSelector('#qsWebSync', { state: 'attached', timeout: 20000 });
    await page.$eval('#qsWebSync', (b) => b.click());   // under More on a mouse screen
    await page.click('#qsSync [data-t=excel]');
    await page.waitForSelector('#qsSync [data-x=link]', { timeout: 240000 });
    await shot(page, 'web-desktop-3-excel.png');
    await page.click('#qsSync [data-x=link]');
    await msg(page, /Estimate total/);
    const m2 = await page.textContent('#qsSync .msg');
    say(/written to Excel/.test(m2) && /\$1,300\.00/.test(m2), 'the estimate went into the workbook (' + m2 + ')');
    // Excel changes the carpet price; the 4 s watch takes it in
    const book = await page.evaluate(async () => Array.from(new Uint8Array(await (await (await (await navigator.storage.getDirectory()).getFileHandle('bid.xlsx')).getFile()).arrayBuffer())));
    fs.writeFileSync(path.join(WORK, 'bid-after.xlsx'), Buffer.from(book));
    fs.copyFileSync(path.join(WORK, 'bid-after.xlsx'), path.join(WORK, 'bid-edited.xlsx'));
    execFileSync('python3', ['-c', "import openpyxl,sys;p=sys.argv[1];wb=openpyxl.load_workbook(p);wb['QuantiSheet']['H4']=4.25;wb.save(p)",
      path.join(WORK, 'bid-edited.xlsx')]);
    await page.evaluate(async (b) => {
      const w = await (await (await navigator.storage.getDirectory()).getFileHandle('bid.xlsx')).createWritable();
      await w.write(new Uint8Array(b)); await w.close();
    }, [...fs.readFileSync(path.join(WORK, 'bid-edited.xlsx'))]);
    await page.waitForFunction(() => /1 change\(s\) from Excel/.test((document.querySelector('#qsSync .msg') || {}).textContent || '') ||
      /from Excel taken in/.test(document.body.textContent), null, { timeout: 60000 }).catch(() => null);
    await page.waitForTimeout(1500);
    const price = await page.evaluate(async () => {
      const b = await window.PDFViewerApplication.pdfDocument.saveDocument();
      const r = await window.QSPy.call('estimate', { path: '/job/check.pdf' }, { '/job/check.pdf': b });
      const c = r.groups.find((g) => g.name === 'Carpet');
      return c ? String(c.unit_cost) : 'none';
    });
    say(/4\.25/.test(price), 'Excel\'s new carpet price came into the job on its own (' + price + ')');
    await shot(page, 'web-desktop-4-excel-synced.png');
    say(!errs.length, 'no page errors on a computer' + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  // ---- an iPhone: the sync file ---------------------------------------------------
  {
    const { ctx, page, errs } = await start(browser, devices['iPhone 13'], true);
    await page.waitForSelector('#qsWebSyncBig', { timeout: 20000 });
    await page.click('#qsWebSyncBig');
    await page.waitForSelector('#qsSync [data-x=open]', { timeout: 240000 });
    await page.fill('#qsSync [data-x=name]', 'Test iPhone');
    await page.dispatchEvent('#qsSync [data-x=name]', 'change');
    await shot(page, 'web-iphone-1-sync-file.png');
    const [ch] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsSync [data-x=open]')]);
    await ch.setFiles(path.join(SYNC, 'QuantiSheet Sync.qssync'));
    await msg(page, /Save Sync File puts/);
    say(JSON.stringify(await board(page)) === '["Test Gym","Test Pier"]', 'the phone has both bids (' + (await board(page)).join(', ') + ')');
    await page.evaluate(() => window.QSPy.call('board_save', { item: { project: 'Test Field', gc: 'Test GC' } }));
    const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#qsSync [data-x=save]')]);
    await dl.saveAs(path.join(SYNC, 'QuantiSheet Sync.qssync'));
    say(dl.suggestedFilename() === 'QuantiSheet Sync.qssync', 'Save Sync File saves the sync file');
    const fits = await page.$eval('#qsSync .box', (b) => b.getBoundingClientRect().width <= window.innerWidth + 1);
    say(fits, 'iPhone: the window fits the screen');
    const tall = await page.$$eval('#qsSync button', (bs) => bs.filter((b) => b.offsetParent).every((b) => b.getBoundingClientRect().height >= 43.5));
    say(tall, 'iPhone: every button is finger-sized');
    await shot(page, 'web-iphone-2-saved.png');
    // Excel on a phone: pick the workbook, save it back
    await page.click('#qsSync [data-x=close]');
    await openJob(page);
    await page.waitForSelector('#qsToolSheet #qsWebSync', { state: 'attached', timeout: 20000 });
    say(true, 'iPhone: Sync is in More tools');
    await page.evaluate(() => window.QSSync.open('excel'));
    await page.waitForSelector('#qsSync [data-x=link]', { timeout: 240000 });
    const [ch2] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsSync [data-x=link]')]);
    await ch2.setFiles(path.join(WORK, 'bid.xlsx'));
    await msg(page, /Estimate total/);
    say(!!(await page.$('#qsSync button:has-text("Save Workbook")')), 'iPhone: Save Workbook offered after the sync');
    await shot(page, 'web-iphone-3-excel.png');
    say(!errs.length, 'no page errors on the iPhone' + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  // ---- the PC's side ------------------------------------------------------------
  const got = JSON.parse(execFileSync('python3', [path.join(__dirname, 'sync_made_up.py'), 'check', WORK]).toString().trim().split('\n').pop());
  say(JSON.stringify(got.bids) === '["Test Field","Test Gym","Test Pier"]', 'the PC has all three bids (' + got.bids.join(', ') + ')');
  say(['PC', 'Test Laptop', 'Test iPhone'].every((n) => got.devices.includes(n)), 'the PC sees three devices (' + got.devices.join(', ') + ')');
  say(got.sheets && got.sheets.includes('QuantiSheet') && got.kept === 'keep me', 'the workbook kept its own sheets (' + (got.sheets || []).join(', ') + ')');
  console.log(fails ? fails + ' FAILED' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
