// Leads & Homeowners on QuantiSheet on the web (Dec 12), tried in a real
// (headless) browser with the real Python engine, at a computer's size,
// an iPhone's and an iPad's:
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/homeowner_run.js DIR PLAN.pdf PHOTO.png [SHOTS]
//
// A lead is added and moved along, a packet is started from it with a
// selection (two options, one with a photo), a change order and a
// schedule step, the packet file is made, opened as the homeowner would
// (a separate page, no QuantiSheet), answered and signed, and the reply
// is read back. PLAN.pdf: any one-page PDF; PHOTO.png: any picture.
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const PLAN = path.resolve(process.argv[3] || 'plan.pdf');
const PHOTO = path.resolve(process.argv[4] || 'photo.png');
const SHOTS = process.argv[5] ? path.resolve(process.argv[5]) : null;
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

async function shot(page, name, full) {
  if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name), fullPage: !!full }); }
}
async function start(browser, opts) {
  const ctx = await browser.newContext(Object.assign({ acceptDownloads: true }, opts));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errs.push('console: ' + m.text()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  return { ctx, page, errs };
}
const idle = (page) => page.waitForFunction(() => {
  const m = document.querySelector('#qsHome .msg');
  return m && !/Loading|Keeping/.test(m.textContent);
}, null, { timeout: 240000 });
const msg = (page) => page.textContent('#qsHome .msg');

async function addLead(page, f) {
  await page.click('#qsHome [data-x=add]');
  for (const [k, v] of Object.entries(f)) {
    const sel = '#qsHome .grid [name=' + k + ']';
    if ((await page.$eval(sel, (e) => e.tagName)) === 'SELECT') await page.selectOption(sel, v);
    else await page.fill(sel, v);
  }
  await page.click('#qsHome [data-x=save]');
  await idle(page);
}

(async () => {
  const browser = await chromium.launch();
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'qs-home-'));
  // ---- a computer: the first screen, leads, a packet, the reply ----------
  {
    const { ctx, page, errs } = await start(browser, { viewport: { width: 1280, height: 860 } });
    await page.waitForSelector('#qsWebHomeBig', { timeout: 20000 });
    say(await page.$eval('#qsWebHomeBig', (b) => b.parentNode.id === 'qsWelcomeTools'), 'first screen has Leads & Homeowners');
    await page.click('#qsWebHomeBig');
    await idle(page);
    await addLead(page, { name: 'Pat Lee', email: 'pat@example.com', phone: '555-0101', project_type: 'Kitchen remodel', value: '45k', source: 'Referral' });
    say(/Next follow-up/.test(await msg(page)), 'a new lead gets its first follow-up');
    await addLead(page, { name: 'Sam Ortiz', project_type: 'Deck', value: '12000', source: 'Website', stage: 'Lost', lost_reason: 'Price' });
    await page.selectOption('#qsHome [data-x=show]', 'all');
    await idle(page);
    say((await page.$$('#qsHome .card.click')).length === 2, 'both leads are listed');
    await shot(page, 'desktop-1-leads.png');
    await page.click('#qsHome [data-t=pipe]');
    await idle(page);
    const pipe = await page.textContent('#qsHome .body');
    say(/Referral/.test(pipe) && /Price/.test(pipe) && /\$45,000/.test(pipe), 'the pipeline shows sources, why lost and the open value');
    await shot(page, 'desktop-2-pipeline.png');
    // the lead -> a packet
    await page.click('#qsHome [data-t=leads]');
    await idle(page);
    await page.click('#qsHome .card.click >> text=Pat Lee');
    await page.click('#qsHome [data-x=packet]');
    await idle(page);
    say((await page.inputValue('#qsHome [data-p=client]')) === 'Pat Lee', 'the packet starts from the lead');
    await page.fill('#qsHome [data-p="selections.0.location"]', 'Kitchen and hall');
    await page.fill('#qsHome [data-p="selections.0.allowance"]', '4000');
    await page.click('#qsHome [data-add="selections.0.options"]');
    await page.click('#qsHome [data-add="selections.0.options"]');
    await page.fill('#qsHome [data-p="selections.0.options.0.name"]', 'White oak');
    await page.fill('#qsHome [data-p="selections.0.options.0.price"]', '4500');
    await page.fill('#qsHome [data-p="selections.0.options.1.name"]', 'Luxury vinyl plank');
    await page.fill('#qsHome [data-p="selections.0.options.1.price"]', '3200');
    const [fc] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsHome [data-ph="selections.0.options.0"]')]);
    await fc.setFiles(PHOTO);
    await idle(page);
    say(await page.$('#qsHome .opt img.thumb') !== null, 'an option photo is kept and shown');
    await page.click('#qsHome [data-add=change_orders]');
    await page.fill('#qsHome [data-p="change_orders.0.title"]', 'Add a pantry outlet');
    await page.fill('#qsHome [data-p="change_orders.0.amount"]', '350');
    await page.fill('#qsHome [data-p="change_orders.0.days"]', '1');
    await page.selectOption('#qsHome [data-p="change_orders.0.status"]', 'Sent');
    await page.click('#qsHome [data-add=schedule]');
    await page.fill('#qsHome [data-p="schedule.0.what"]', 'Demolition');
    await page.fill('#qsHome [data-p="schedule.0.start"]', '2026-12-15');
    await page.click('#qsHome [data-x=save]');
    await idle(page);
    say(/Saved/.test(await msg(page)), 'the packet is saved');
    await shot(page, 'desktop-3-packet.png');
    const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#qsHome [data-x=make]')]);
    const pfile = path.join(tmp, 'packet.html');
    await dl.saveAs(pfile);
    say(/Homeowner Packet\.html$/.test(dl.suggestedFilename()) && /2 things for them to answer/.test(await msg(page)), 'Make Packet saves the file: ' + dl.suggestedFilename());
    // the homeowner, on a phone, with no QuantiSheet
    const hctx = await browser.newContext(Object.assign({ acceptDownloads: true }, devices['iPhone 13']));
    const hp = await hctx.newPage();
    const herr = []; hp.on('pageerror', (e) => herr.push(String(e)));
    await hp.goto('file://' + pfile);
    await hp.click('.opt >> nth=1');
    await hp.click('[data-dec=Approved]');
    await hp.fill('[data-name]', 'Pat Lee');
    const bb = await (await hp.$('canvas')).boundingBox();
    await hp.mouse.move(bb.x + 20, bb.y + 40); await hp.mouse.down();
    await hp.mouse.move(bb.x + 110, bb.y + 90, { steps: 6 }); await hp.mouse.move(bb.x + 200, bb.y + 30, { steps: 6 }); await hp.mouse.up();
    await hp.fill('#questions', 'When does demolition start?');
    say(/2 of 2 answered/.test(await hp.textContent('#sumtxt')) && /\$800\.00 under/.test(await hp.textContent('#sumtxt')), 'the homeowner sees what is answered and the allowance difference');
    await shot(hp, 'homeowner-phone.png', true);
    const [rdl] = await Promise.all([hp.waitForEvent('download'), hp.click('#send')]);
    const rfile = path.join(tmp, 'reply.qsreply.json');
    await rdl.saveAs(rfile);
    say(/qsreply\.json$/.test(rdl.suggestedFilename()), 'Send My Answers saves the reply file');
    say(!herr.length, 'no errors on the homeowner page' + (herr.length ? ': ' + herr.join(' / ') : ''));
    await hctx.close();
    // the reply comes back
    const [rc] = await Promise.all([page.waitForEvent('filechooser'), page.click('#qsHome [data-x=reply]')]);
    await rc.setFiles(rfile);
    await idle(page);
    const back = await msg(page);
    say(/Luxury vinyl plank/.test(back) && /approved by Pat Lee/.test(back) && /demolition/.test(back), 'the reply is read back: ' + back.replace(/\n/g, ' | '));
    say(await page.$('#qsHome img[alt=signature]') !== null, 'the signed change order shows the signature');
    await shot(page, 'desktop-4-reply.png');
    const [pdf] = await Promise.all([page.waitForEvent('download'), page.click('#qsHome [data-x=pdf]')]);
    await pdf.saveAs(path.join(SHOTS || tmp, 'decisions.pdf'));
    say(/Decisions\.pdf$/.test(pdf.suggestedFilename()), 'the decisions PDF is made');
    // a signed change order can't be reworded
    await page.waitForSelector('#qsHome [data-p="change_orders.0.title"][disabled]');
    say(true, 'a signed change order is locked in the editor');
    say(!errs.length, 'no page errors on a computer' + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  // ---- an iPhone and an iPad: where the button is, and it fits -----------
  for (const [name, dev] of [['iphone', devices['iPhone 13']], ['ipad', devices['iPad Pro 11']]]) {
    const { ctx, page, errs } = await start(browser, dev);
    await page.setInputFiles('#fileInput', PLAN);
    await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount >= 1 &&
      document.querySelector('.page canvas'), null, { timeout: 30000 });
    await page.waitForTimeout(2500);
    if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
      const done = await page.$('#qsEditDone'); if (done && await done.isVisible()) { await done.click(); await page.waitForTimeout(400); }
    }
    if (name === 'iphone') {
      await page.waitForSelector('#qsToolSheet #qsWebHome', { state: 'attached', timeout: 20000 });
      say(true, 'iPhone: Leads & Homeowners is in More tools');
      await page.click('#qsMoreTools');
      await page.waitForTimeout(400);
      await shot(page, 'iphone-1-more-tools.png');
      await page.click('#qsToolSheet #qsWebHome');
    } else {
      await page.waitForSelector('#qsHomeMenu', { state: 'attached', timeout: 20000 });
      say(true, 'iPad: Leads & Homeowners is in the >> menu');
      await page.click('#secondaryToolbarToggle');
      await page.waitForTimeout(400);
      await page.click('#qsHomeMenu');
    }
    await idle(page);
    await addLead(page, { name: 'Field Lead', project_type: 'Bath', source: 'Yard sign' });
    const fits = await page.$eval('#qsHome .box', (b) => b.getBoundingClientRect().width <= window.innerWidth + 1);
    say(fits, name + ': the window fits the screen');
    const tall = await page.$$eval('#qsHome button', (bs) => bs.filter((b) => b.offsetParent).every((b) => b.getBoundingClientRect().height >= 43.5));
    say(tall, name + ': every button is finger-sized');
    await shot(page, name + '-2-leads.png');
    await page.click('#qsHome [data-t=packets]');
    await idle(page);
    await page.click('#qsHome [data-x=new]');
    await idle(page);
    await shot(page, name + '-3-packet.png');
    say(!errs.length, 'no page errors on ' + name + (errs.length ? ': ' + errs.join(' / ') : ''));
    await ctx.close();
  }
  await browser.close();
  srv.close();
  console.log(fails ? fails + ' FAILED' : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); srv.close(); process.exit(1); });
