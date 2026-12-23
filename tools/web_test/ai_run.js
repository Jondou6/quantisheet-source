// AI on phones with the person's own Cloud AI key (Dec 22), in a real
// (headless) browser with the real Python engine and a stand-in AI, served
// with the site's own policy (cloudflare/site/app-csp.txt), at a
// computer's size, an iPad's and an iPhone's: AI Connection keeps the key
// encrypted on the device, Test, Clean Up with AI in the Daily Log, Word It
// with AI on a punch item, Sum Up with AI in Ask the Project, a reply with a
// new number refused, a refused key, and Forget Key.
//
//     python3 tools/build_web_app.py DIR && node tools/web_test/ai_run.js DIR [SHOTS]
const { chromium, devices } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os');
const DIR = path.resolve(process.argv[2] || 'web_app/dist');
const SHOTS = process.argv[3] ? path.resolve(process.argv[3]) : null;
const ROOT = path.resolve(__dirname, '..', '..');
const CSP = fs.readFileSync(path.join(ROOT, 'cloudflare', 'site', 'app-csp.txt'), 'utf8').trim();
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ftl': 'text/plain', '.bcmap': 'application/octet-stream', '.pfb': 'application/octet-stream',
  '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.md': 'text/plain', '.zip': 'application/zip',
  '.whl': 'application/zip' };
let fails = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) fails++; };
const PORT = 8791, URL = 'http://127.0.0.1:' + PORT + '/';
let KEY = '', START = '';   // the key's start is the AI's own (web-extnames.js)

const srv = http.createServer((q, r) => {
  let u = decodeURIComponent(q.url.split('?')[0]);
  if (u.endsWith('/')) u += 'index.html';
  const f = path.join(DIR, u);
  if (!f.startsWith(DIR) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream', 'content-security-policy': CSP });
  r.end(fs.readFileSync(f));
}).listen(PORT);

// a made-up two-page spec section
const SPEC = path.join(os.tmpdir(), 'qs-ai-spec.pdf');
require('child_process').execFileSync('python3', ['-c', [
  'import fitz, sys',
  'd = fitz.open()',
  'p = d.new_page(width=612, height=792)',
  'p.insert_text((72, 100), "SECTION 00 52 00 - AGREEMENT (MADE UP)", fontsize=12)',
  'p.insert_text((72, 140), "Liquidated damages shall be 500 dollars per calendar day of delay.", fontsize=10)',
  'p.insert_text((72, 170), "Contract time is 180 calendar days from notice to proceed.", fontsize=10)',
  'q = d.new_page(width=612, height=792)',
  'q.insert_text((72, 100), "Retainage shall be 5 percent of each progress payment.", fontsize=10)',
  'd.save(sys.argv[1])'].join('\n'), SPEC]);

async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, name) }); } }

async function run(browser, label, opts, phone) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = [], csp = [], seen = [];
  page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => {
    if (/Content Security Policy|Refused to connect/.test(m.text())) csp.push(m.text());
    else if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) errs.push('console: ' + m.text());
  });
  page.on('response', (r) => { if (r.status() === 404 && !/\/img\/mark\.png$/.test(r.url())) errs.push('404: ' + r.url()); });
  await page.goto(URL);
  await page.waitForSelector('#qsWelcome', { timeout: 20000 });
  // the stand-in AI, at the address the page itself uses (web-extnames.js)
  const aiUrl = await page.evaluate(() => window.QSExt.CLOUD_AI_URL);
  START = await page.evaluate(() => window.QSExt.CLOUD_AI_KEY_START);
  KEY = START + 'made-up-test-key-0000000000000000';
  let mode = 'good';
  await ctx.route(aiUrl, async (route) => {
    const q = route.request(), h = q.headers();
    const body = JSON.parse(q.postData() || '{}');
    const prompt = ((body.messages || [])[0] || {}).content || '';
    seen.push({ key: h['x-api-key'], model: body.model, direct: Object.keys(h).some((k) => /direct-browser-access$/.test(k) && h[k] === 'true'), prompt: prompt.slice(0, 80) });
    if (h['x-api-key'] !== KEY) return route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ type: 'error', error: { type: 'authentication_error', message: 'invalid x-api-key' } }) });
    let text = 'OK';
    if (/daily log/.test(prompt)) {
      text = mode === 'number' ? '{"work": "Acme Drywall (9 workers) hung board on Level 2.", "safety": "", "inspections_note": ""}'
        : '```json\n{"work": "Acme Drywall (6 workers) hung board on Level 2.", "safety": "", "inspections_note": "The city inspector passed the footing."}\n```';
    } else if (/punch list item/.test(prompt)) {
      text = /door sticks/.test(prompt) ? '{"description": "Fix the sticking door.", "trade": "Carpentry"}'
        : '{"description": "Replace the cracked tile at the shower curb in Unit 204.", "trade": "Tile"}';
    } else if (/scope of work in 3 to 5 sentences/.test(prompt)) {
      text = 'A made-up agreement for construction work with liquidated damages for delay.';
    } else if (/SOURCES|\[1\]/.test(prompt)) {
      text = 'Liquidated damages are 500 dollars per calendar day of delay [1].';
    }
    return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' },
      body: JSON.stringify({ id: 'msg_made_up', type: 'message', role: 'assistant', model: body.model, stop_reason: 'end_turn',
        content: [{ type: 'thinking', thinking: '' }, { type: 'text', text }] }) });
  });
  await page.setInputFiles('#fileInput', SPEC);
  await page.waitForFunction(() => window.PDFViewerApplication && window.PDFViewerApplication.pagesCount === 2 &&
    document.querySelector('.page canvas'), null, { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('qsEditing'))) {
    const done = await page.$('#qsEditDone'); if (done) { await done.click(); await page.waitForTimeout(400); }
  }
  const tap = (sel) => phone ? page.tap(sel) : page.click(sel);

  // ---- AI Connection
  say(await page.$('#qsAIMenuBtn') !== null, label + ': AI Connection in the >> menu');
  await page.evaluate(() => window.QSAI.panel());
  await page.waitForSelector('#qsAIKey');
  say(/No key saved/.test(await page.textContent('#qsAI .st')), label + ': no key at first');
  await page.fill('#qsAIKey', 'not a key');
  await tap('#qsAI [data-a=save]');
  say(/doesn't look like an API key/.test(await page.textContent('#qsAI .st')), label + ': a wrong key is caught');
  await page.fill('#qsAIKey', KEY);
  await page.selectOption('#qsAIModel', { index: 1 });
  await tap('#qsAI [data-a=test]');
  await page.waitForFunction(() => /answered/.test(document.querySelector('#qsAI .st').textContent), null, { timeout: 30000 });
  say(true, label + ': Test: the AI answered (' + (await page.textContent('#qsAI .st')) + ')');
  const models = await page.evaluate(() => window.QSExt.CLOUD_AI_MODELS.map((m) => m[0]));
  say(seen.length === 1 && seen[0].model === models[1] && seen[0].direct === true, label + ': sent from the device with the picked model ' + JSON.stringify(seen[0] || {}));
  await shot(page, label + '-ai-connection.png');
  // the key on the device: encrypted, never the key itself
  const kept = await page.evaluate((start) => new Promise((ok) => {
    const r = indexedDB.open('qs-ai'); r.onsuccess = () => {
      const g = r.result.transaction('kv').objectStore('kv').get('key');
      g.onsuccess = () => { const v = g.result; ok({ has: !!v, plain: v ? new TextDecoder().decode(v.data).includes(start) : null, iv: v ? v.iv.length : 0 }); };
    };
  }), START);
  say(kept.has && kept.plain === false && kept.iv === 12, label + ': the key is kept encrypted on the device ' + JSON.stringify(kept));
  await page.click('#qsAI [data-a=close]');

  // ---- Daily Log: Clean Up with AI
  await page.evaluate(() => window.QSField.dayForm(null, {}));
  await page.waitForSelector('#qsDlNotes', { state: 'visible' });
  await page.fill('#qsDlNotes', 'acme 6 guys hung board L2\ncity guy passed footing');
  await page.fill('#qsDlWork', 'acme hung board L2');
  await tap('#qsField [data-a=ai]');
  await page.waitForSelector('#qsField .aiofr', { timeout: 240000 });
  say(/Acme Drywall \(6 workers\)/.test(await page.textContent('#qsField .aiofr')) && (await page.inputValue('#qsDlWork')) === 'acme hung board L2',
      label + ': Clean Up with AI shows the wording first, nothing changed yet');
  await shot(page, label + '-ai-daily.png');
  await tap('#qsField .aiofr [data-o=use]');
  say((await page.inputValue('#qsDlWork')) === 'Acme Drywall (6 workers) hung board on Level 2.' && /city inspector/.test(await page.inputValue('#qsDlInsp')), label + ': Use This puts it in');
  mode = 'number';
  await tap('#qsField [data-a=ai]');
  await page.waitForFunction(() => /added a number/.test(document.querySelector('#qsField .ft .msg').textContent), null, { timeout: 120000 });
  say(!(await page.$('#qsField .aiofr')), label + ': wording with a new number (9) is not used');
  mode = 'good';
  await page.evaluate(() => window.QSField.close());

  // ---- punch item: Word It with AI
  await page.evaluate(() => window.QSField.punchForm(0, [100, 100]));
  await page.waitForSelector('#qsFdD', { state: 'visible' });
  await page.fill('#qsFdD', 'tile crackd at shower curb unit 204');
  await tap('#qsField [data-a=ai]');
  await page.waitForSelector('#qsField .aiofr', { timeout: 240000 });
  await tap('#qsField .aiofr [data-o=use]');
  say((await page.inputValue('#qsFdD')) === 'Replace the cracked tile at the shower curb in Unit 204.' && (await page.inputValue('#qsFdT')) === 'Tile', label + ': Word It with AI: one clear line and the trade');
  await page.fill('#qsFdD', 'door sticks');
  await tap('#qsField [data-a=ai]');
  await page.waitForSelector('#qsField .aiofr', { timeout: 240000 });
  await tap('#qsField .aiofr [data-o=keep]');
  say((await page.inputValue('#qsFdD')) === 'door sticks', label + ': Keep Mine leaves what was typed');
  await page.evaluate(() => window.QSField.close());

  // ---- Ask the Project: Sum Up with AI
  await page.evaluate(() => window.QSAsk.open());
  await page.evaluate(() => window.QSAsk.ask('liquidated damages'));
  await page.waitForSelector('#qsAsk .aibtn', { timeout: 240000 });
  await tap('#qsAsk .aibtn');
  await page.waitForSelector('#qsAsk .aisum', { timeout: 240000 });
  const sum = await page.textContent('#qsAsk .aisum');
  say(/500 dollars per calendar day/.test(sum) && /Check it against the sources/.test(sum), label + ': Sum Up with AI: ' + sum.slice(0, 90));
  await shot(page, label + '-ai-ask.png');
  await page.evaluate(() => window.QSAsk.close());

  // ---- Project Analysis: Summarize with AI and Send to Bid Board (Dec 22)
  await page.evaluate(() => window.QSCalc.openDialog('projanalysis'));
  await page.waitForSelector('#qsCalc[data-dialog=projanalysis] [data-x=paai]', { timeout: 240000 });
  await tap('#qsCalc [data-x=paai]');
  await page.waitForFunction(() => /Summary \(Cloud AI\)/.test((document.querySelector('#qsCalc .rows') || {}).textContent || ''), null, { timeout: 240000 }).catch(() => {});
  const paTxt = await page.textContent('#qsCalc .rows').catch(() => '');
  say(/Summary \(Cloud AI\)/.test(paTxt) && /made-up agreement for construction work/.test(paTxt), label + ': Project Analysis: Summarize with AI adds the summary row');
  await shot(page, label + '-ai-projanalysis.png');
  await tap('#qsCalc [data-x=paboard]');
  await page.waitForSelector('#qsBidBoard form', { timeout: 60000 }).catch(() => {});
  const bb = await page.evaluate(() => { const f = document.querySelector('#qsBidBoard form'); return f ? { status: f.status.value, notes: f.notes.value, msg: document.querySelector('#qsBidBoard .msg').textContent } : null; });
  say(bb && bb.status === 'Undecided' && /Check it, then Save|Type them, then Save/.test(bb.msg), label + ': Send to Bid Board opens a new entry to check and Save: ' + JSON.stringify(bb));
  await page.evaluate(() => window.QSBidBoard.close());

  // ---- a refused key, then Forget Key
  await page.evaluate(() => window.QSAI.panel());
  await page.waitForSelector('#qsAIKey');
  await page.fill('#qsAIKey', START + 'made-up-wrong-key-111111111111');
  await tap('#qsAI [data-a=test]');
  await page.waitForFunction(() => /didn't accept the key/.test(document.querySelector('#qsAI .st').textContent), null, { timeout: 30000 });
  say(true, label + ': a refused key says so');
  await tap('#qsAI [data-a=forget]');
  await page.waitForFunction(() => /gone from this device/.test(document.querySelector('#qsAI .st').textContent), null, { timeout: 10000 });
  say(!(await page.evaluate(() => window.QSAI.ready())), label + ': Forget Key');
  await page.click('#qsAI [data-a=close]');
  await page.evaluate(() => window.QSField.punchForm(0, [100, 100]));
  await page.waitForSelector('#qsFdD', { state: 'visible' });
  await page.fill('#qsFdD', 'door sticks');
  await tap('#qsField [data-a=ai]');
  await page.waitForSelector('#qsAI', { timeout: 10000 });
  say(/Add your Cloud AI key first/.test(await page.textContent('#qsField .ft .msg')), label + ': with no key, the button opens AI Connection');
  if (phone) {
    const wide = await page.evaluate(() => { const d = document.querySelector('#qsAI [role=dialog]'); return d.scrollWidth - d.clientWidth; });
    say(wide <= 2, label + ': AI Connection fits the phone (' + wide + ')');
  }
  say(!csp.length, label + ': the site\'s policy lets the page reach the AI ' + csp.slice(0, 2).join(' | '));
  say(!errs.length, label + ': no page errors ' + errs.slice(0, 3).join(' | '));
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await run(browser, 'desktop', { viewport: { width: 1400, height: 900 } }, false);
    await run(browser, 'iPad', devices['iPad Pro 11'], false);
    await run(browser, 'iPhone', devices['iPhone 13'], true);
  } catch (e) { say(false, 'crashed: ' + (e && e.stack)); }
  await browser.close(); srv.close();
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
