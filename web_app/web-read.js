// QuantiSheet on the web - Read Aloud (Dec 10). The open PDF read out by
// the device's own voice (the browser's speechSynthesis), as View > Read
// Aloud does on a computer (app/readaloud.py; the tests compare how the
// two cut the words into pieces). Nothing is uploaded: the words go from
// the page to the voice built into the phone, tablet or computer.
//
// Dec 11: the voice is British unless another is picked. The computer
// program carries its own British voice (Lily, app/readaloud_lily.py);
// in a browser she made speech at half the speed it is spoken, so here
// the device's best British English voice is used (british(), below),
// and only one that speaks on the device itself.
//
// PDF Tools > Pages > Read Aloud opens a small bar at the bottom of the
// screen: This Page, To the End, Pause, Stop, a voice and a speed. The
// page being read is shown. A scanned page has no words until Make
// Searchable has run.
(function () {
  "use strict";
  const MAX_PIECE = 280;
  const KEY = "qs-read-aloud";
  let bar = null, queue = [], total = 0, paused = false, run = 0, doc = null;
  let askedGb = false, noGb = false;

  // The text as pieces short enough to say in one go (readaloud.pieces).
  function pieces(text) {
    const out = [];
    for (let para of String(text || "").split(/\n\s*\n/)) {
      para = para.split(/\s+/).filter(Boolean).join(" ");
      if (!para) continue;
      for (let s of para.split(/(?<=[.!?:;])\s+/)) {
        s = s.trim();
        while (s.length > MAX_PIECE) {
          let cut = s.lastIndexOf(", ", MAX_PIECE - 1);
          if (cut < Math.floor(MAX_PIECE / 3)) cut = s.lastIndexOf(" ", MAX_PIECE - 1);
          if (cut <= 0) cut = MAX_PIECE - 1;
          out.push(s.slice(0, cut + 1).trim());
          s = s.slice(cut + 1).trim();
        }
        if (s && /[\p{L}\p{N}_]/u.test(s)) out.push(s);
      }
    }
    return out;
  }

  function synth() { return window.speechSynthesis || null; }
  function prefs() { try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { return {}; } }
  function keep(p) { try { localStorage.setItem(KEY, JSON.stringify(Object.assign(prefs(), p))); } catch (e) { /* private mode */ } }

  async function pageText(n) {
    const app = window.PDFViewerApplication;
    const pg = await app.pdfDocument.getPage(n);
    const tc = await pg.getTextContent();
    let t = "";
    for (const it of tc.items) {
      if (typeof it.str !== "string") continue;
      t += it.str + (it.hasEOL ? "\n" : " ");
    }
    return t;
  }

  function say(text) {
    const m = bar && bar.querySelector(".msg");
    if (m) m.textContent = text || "";
  }

  function voices() {
    const s = synth();
    return s ? (s.getVoices() || []) : [];
  }

  // The device's best British English voice, or null (readaloud_ui.british
  // on the computer). A voice the device calls premium, enhanced or
  // natural wins; one that sends the words to a server to be spoken
  // (localService false) is never picked: nothing read is sent anywhere.
  function british(list) {
    let best = null, score = -1;
    for (const v of list || []) {
      if (!v || !/^en[-_]GB/i.test(String(v.lang || "")) || v.localService === false) continue;
      const sc = /premium|enhanced|natural|neural|siri/i.test(String(v.name || "")) ? 1 : 0;
      if (sc > score) { best = v; score = sc; }
    }
    return best;
  }

  function fillVoices() {
    if (!bar) return;
    const sel = bar.querySelector("select");
    const vs = voices();
    const want = prefs().voice || "";
    const gb = british(vs);
    sel.innerHTML = "<option value=''></option>";
    sel.firstChild.textContent = gb ? "British voice (" + gb.name + ")" : "The device's voice";
    for (const v of vs) {
      const o = document.createElement("option");
      o.value = v.name;
      o.textContent = v.name + (v.lang ? " (" + v.lang + ")" : "");
      if (v.name === want) o.selected = true;
      sel.appendChild(o);
    }
  }

  function next(mine) {
    const s = synth();
    if (!s || mine !== run || paused) return;
    if (!queue.length) {
      if (total) say("Finished reading.");
      total = 0;
      buttons();
      return;
    }
    const app = window.PDFViewerApplication;
    // another PDF was opened: what was being read is gone
    if (app.pdfDocument !== doc) { stop(false); return; }
    const [page, piece] = queue.shift();
    if (page && app.page !== page) app.page = page;
    say("Reading page " + (page || app.page) + " · " + (total - queue.length) + " of " + total);
    const u = new window.SpeechSynthesisUtterance(piece);
    const p = prefs();
    u.rate = Math.max(0.5, Math.min(2, Number(p.rate) || 1));
    const all = voices();
    const v = (p.voice && all.find((x) => x.name === p.voice)) || (p.voice ? null : british(all));
    if (v) { u.voice = v; u.lang = v.lang; }
    // no British voice is listed (some phones list none at all): ask for
    // British English anyway, once; a device that can't is not asked again
    else if (!p.voice && !noGb) { u.lang = "en-GB"; askedGb = true; }
    u.onend = () => next(mine);
    u.onerror = (e) => {
      if (mine !== run) return;
      if (e && (e.error === "interrupted" || e.error === "canceled")) return;
      if (askedGb && !noGb && e && (e.error === "language-unavailable" || e.error === "voice-unavailable")) {
        noGb = true;
        queue.unshift([page, piece]);
        next(mine);
        return;
      }
      queue = []; total = 0; buttons();
      say("The voice stopped with an error. Try another voice.");
    };
    s.speak(u);
  }

  function buttons() {
    if (!bar) return;
    const on = total > 0;
    bar.querySelector("[data-a=pause]").disabled = !on;
    bar.querySelector("[data-a=stop]").disabled = !on;
    bar.querySelector("[data-a=pause]").textContent = paused ? "Resume" : "Pause";
  }

  async function start(toEnd) {
    const s = synth();
    const app = window.PDFViewerApplication;
    if (!s || !window.SpeechSynthesisUtterance) { say("This browser has no voice for reading aloud."); return 0; }
    if (!app.pdfDocument) { say("Open a PDF first."); return 0; }
    stop(true);
    const mine = ++run;
    // a phone only lets a page speak from inside a tap: say nothing, now,
    // so the words that come after the page's text is read may be said
    try { s.speak(new window.SpeechSynthesisUtterance("")); } catch (e) { /* no voice yet */ }
    const first = app.page, last = toEnd ? app.pagesCount : first;
    say("Getting the words…");
    const items = [];
    for (let n = first; n <= last; n++) {
      if (mine !== run) return 0;
      for (const p of pieces(await pageText(n))) items.push([n, p]);
    }
    if (mine !== run) return 0;
    if (!items.length) {
      say("There are no words to read " + (toEnd ? "from page " + first + " to the end" : "on page " + first) +
        ". A scanned page has to be made searchable first (Make Searchable).");
      return 0;
    }
    queue = items;
    doc = app.pdfDocument;
    total = items.length;
    paused = false;
    buttons();
    next(mine);
    return total;
  }

  function pause() {
    const s = synth();
    if (!s || !total) return;
    paused = !paused;
    if (paused) {
      s.pause();
      say("Paused.");
    } else {
      s.resume();
      // some phones drop what was being said when paused: carry on with
      // the next piece if nothing is speaking
      const mine = run;
      setTimeout(() => { if (mine === run && !paused && !s.speaking) next(mine); }, 400);
    }
    buttons();
  }

  function stop(quiet) {
    const s = synth();
    run++;
    queue = [];
    const had = total > 0;
    total = 0;
    paused = false;
    if (s) { try { s.cancel(); } catch (e) { /* nothing speaking */ } }
    buttons();
    if (had && !quiet) say("Stopped.");
  }

  function close() {
    stop(true);
    if (bar) { bar.remove(); bar = null; }
  }

  function css() {
    if (document.getElementById("qsReadCss")) return;
    const s = document.createElement("style");
    s.id = "qsReadCss";
    s.textContent =
      "#qsRead{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(var(--qsBotH,0px) + var(--qsStripH,0px) + 10px + env(safe-area-inset-bottom));" +
      "z-index:199990;width:min(560px,96vw);box-sizing:border-box;background:#fff;color:#1d2b29;border:1px solid #9fb3af;border-radius:8px;" +
      "box-shadow:0 6px 24px rgba(0,0,0,.3);padding:8px 10px;font:15px system-ui,-apple-system,sans-serif}" +
      "#qsRead .row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}" +
      "#qsRead b{margin-right:auto}" +
      "#qsRead button{min-height:44px;padding:0 12px;border:1px solid #0e6a60;border-radius:5px;background:#fff;color:#0e6a60;" +
      "font:600 15px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsRead button[disabled]{opacity:.5;cursor:default}" +
      "#qsRead select{min-height:44px;flex:1 1 150px;min-width:0;font:16px system-ui,-apple-system,sans-serif;border:1px solid #9fb3af;border-radius:5px;background:#fff;color:#1d2b29}" +
      "#qsRead .msg{margin:6px 0 0;min-height:20px;color:#0e6a60}";
    document.head.appendChild(s);
  }

  function open() {
    css();
    if (bar) return;
    bar = document.createElement("div");
    bar.id = "qsRead";
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "Read Aloud");
    bar.innerHTML =
      "<div class='row'><b>Read Aloud</b><button data-a='page'>This Page</button><button data-a='end'>To the End</button>" +
      "<button data-a='pause' disabled>Pause</button><button data-a='stop' disabled>Stop</button><button data-a='close' aria-label='Close Read Aloud'>Close</button></div>" +
      "<div class='row' style='margin-top:6px'><select aria-label='Voice'></select>" +
      "<select data-a='rate' aria-label='Speed' style='flex:0 1 120px'><option value='0.75'>Slower</option><option value='1'>Normal speed</option>" +
      "<option value='1.25'>Faster</option><option value='1.5'>Fastest</option></select></div>" +
      "<p class='msg' role='status'></p>";
    document.body.appendChild(bar);
    const on = (a, fn) => { bar.querySelector("[data-a=" + a + "]").onclick = fn; };
    on("page", () => start(false));
    on("end", () => start(true));
    on("pause", pause);
    on("stop", () => stop(false));
    on("close", close);
    const rate = bar.querySelector("[data-a=rate]");
    rate.value = String(prefs().rate || 1);
    if (!rate.value) rate.value = "1";
    rate.onchange = () => keep({ rate: Number(rate.value) });
    const voice = bar.querySelector("select");
    voice.onchange = () => keep({ voice: voice.value });
    fillVoices();
    const s = synth();
    if (s && "onvoiceschanged" in s) s.onvoiceschanged = fillVoices;   // the list often arrives late
    say(s && window.SpeechSynthesisUtterance
      ? "The voice is this device's own, British when it has one. Nothing you read is sent anywhere."
      : "This browser has no voice for reading aloud.");
  }

  window.QSRead = { open, close, start, pause, stop, pieces, british, reading: () => total > 0 };
})();
