// Read Aloud on the web picks the device's British voice (web-read.js,
// Dec 11), tried in a real (headless) browser with nothing but the
// script itself: a stand-in PDF viewer with one page of words and a
// stand-in voice that writes down what it was asked to say.
//
//     node tools/web_test/read_voice_run.js
//
// Checked: with nothing chosen the best British voice that speaks on the
// device is used and named in the list; a chosen voice is kept; a device
// that lists no British voice is asked for British English once, and
// when it can't, the piece is said again in its own voice. No sound.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const SRC = fs.readFileSync(path.join(__dirname, '..', '..', 'web_app', 'web-read.js'), 'utf8');
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };

async function run(browser, voices, opts) {
  const page = await browser.newPage();
  // a page with an address, so the choice can be kept (localStorage)
  await page.route('http://qs.test/', (r) => r.fulfill({ contentType: 'text/html', body: '<!doctype html><body></body>' }));
  await page.goto('http://qs.test/');
  await page.evaluate(({ voices, refuseGb }) => {
    const said = []; window.__said = said;
    class U { constructor(t) { this.text = t; this.rate = 1; this.lang = ''; } }
    window.SpeechSynthesisUtterance = U;
    Object.defineProperty(window, 'speechSynthesis', { configurable: true, value: {
      speaking: false, getVoices: () => voices,
      speak(u) { if (!u.text) return;
        said.push({ text: u.text, voice: u.voice ? u.voice.name : '', lang: u.lang });
        setTimeout(() => { if (refuseGb && !u.voice && u.lang === 'en-GB') { if (u.onerror) u.onerror({ error: 'language-unavailable' }); }
          else if (u.onend) u.onend({}); }, 20); },
      pause() {}, resume() {}, cancel() {} } });
    const doc = { getPage: async () => ({ getTextContent: async () => ({ items: [
      { str: 'First sentence.', hasEOL: false }, { str: 'Second one.', hasEOL: true }] }) }) };
    window.PDFViewerApplication = { pdfDocument: doc, page: 1, pagesCount: 1 };
    try { localStorage.clear(); } catch (e) { /* none */ }
  }, { voices, refuseGb: !!opts.refuseGb });
  await page.addScriptTag({ content: SRC });
  if (opts.chosen) await page.evaluate((v) => localStorage.setItem('qs-read-aloud', JSON.stringify({ voice: v })), opts.chosen);
  await page.evaluate(() => window.QSRead.open());
  const first = await page.evaluate(() => document.querySelector('#qsRead select').options[0].textContent);
  await page.evaluate(() => window.QSRead.start(false));
  await page.waitForFunction(() => !window.QSRead.reading(), null, { timeout: 10000 });
  const said = await page.evaluate(() => window.__said);
  await page.close();
  return { first, said };
}

(async () => {
  const browser = await chromium.launch();
  let r = await run(browser, [{ name: 'Samantha', lang: 'en-US', localService: true },
    { name: 'Daniel', lang: 'en-GB', localService: true },
    { name: 'Online UK', lang: 'en-GB', localService: false }], {});
  say(r.first === 'British voice (Daniel)', 'the list names the British voice: ' + r.first);
  say(r.said.length === 2 && r.said.every((s) => s.voice === 'Daniel' && s.lang === 'en-GB'),
    'both pieces are said by Daniel, not the US voice or the online one');
  r = await run(browser, [{ name: 'Samantha', lang: 'en-US' }, { name: 'Daniel', lang: 'en-GB' }], { chosen: 'Samantha' });
  say(r.said.length === 2 && r.said.every((s) => s.voice === 'Samantha'), 'a voice the person chose is kept');
  r = await run(browser, [], {});
  say(r.first === "The device's voice" && r.said.length === 2 && r.said.every((s) => s.lang === 'en-GB'),
    'no voices listed: British English is asked for');
  r = await run(browser, [{ name: 'Samantha', lang: 'en-US' }], { refuseGb: true });
  say(r.said.length === 3 && r.said[0].lang === 'en-GB' && r.said[1].text === r.said[0].text &&
    r.said[1].lang === '' && r.said[2].lang === '',
    'a device that refuses British English says the piece again in its own voice, and is not asked twice');
  await browser.close();
  console.log(bad ? bad + ' FAILED' : 'all ok');
  process.exit(bad ? 1 : 0);
})();
