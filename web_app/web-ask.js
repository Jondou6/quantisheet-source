// QuantiSheet on the web - Ask the Project (Dec 11): the desktop's Ask the
// Project (app/askproject.py through app/webapi.py and web-py.js) on the
// open PDF, on a computer, an iPad or an iPhone. Type a question in plain
// words - "contract time", "days to completion", "how long do we have to
// build it" - and the answer is read out of the pages:
//
//   - the figure, the sentence it comes from with the words marked, and
//     its page (tap the page to go there)
//   - "left blank for the bidder to fill in" when the form has a blank
//   - "not stated in what was searched" when no sentence gives it
//   - then the few other places that match
//
// It says which file and how many pages were searched. No AI is used and
// nothing is uploaded: the PDF is read on this device.
//
// Not here (they are on a computer): the job folder and Project Center
// records, the AI-written summary, Question Sets and the spoken answer.
(function () {
  "use strict";
  const JOB = "/job/job.pdf";
  const TRY = ["contract time", "liquidated damages", "bid bond", "retainage", "when are bids due", "pre-bid meeting", "roofing warranty"];
  let box = null, busy = false, last = null, lastQ = "", turns = [], questions = [], aiOut = [];

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function name() { return (W().name && W().name()) || "this PDF"; }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsAsk{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsAsk .box{background:#fff;border-radius:12px;width:min(860px,97vw);height:min(760px,94vh);display:flex;flex-direction:column;" +
      "font:15px/1.45 system-ui,-apple-system,sans-serif;color:#1d2b29;box-shadow:0 18px 50px rgba(0,0,0,.3);overflow:hidden}" +
      "#qsAsk .hd{display:flex;align-items:center;gap:8px;padding:12px 16px;border-bottom:1px solid #e3eae8}" +
      "#qsAsk .hd b{font-size:17px;margin-right:auto}" +
      "#qsAsk button{font:600 14px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsAsk .x{height:34px;padding:0 12px;border:1px solid #c5d8d4;border-radius:8px;background:#fff;color:#1d2b29}" +
      "#qsAsk form{display:flex;gap:8px;padding:12px 16px 6px}" +
      "#qsAsk input{flex:1;min-width:0;height:44px;padding:0 12px;border:1px solid #9fb8b3;border-radius:8px;font:16px system-ui,-apple-system,sans-serif;color:#1d2b29;background:#fff}" +
      "#qsAsk input:focus{outline:2px solid #0e6a60;outline-offset:1px;border-color:#0e6a60}" +
      "#qsAsk .aiw{margin:8px 0 2px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}" +
      "#qsAsk .aibtn{min-height:38px;padding:0 12px;border:1px solid #0e6a60;border-radius:8px;background:#fff;color:#0e6a60}" +
      "#qsAsk .aimsg{font-size:13px;color:#4a5a57}#qsAsk .aimsg.warn{color:#a3271c}" +
      "#qsAsk .aiw .aisum{flex:1;margin:0;border-color:#9fc9c2;background:#f4faf9}" +
      "#qsAsk .go{height:44px;min-width:76px;padding:0 16px;border:0;border-radius:8px;background:#0e6a60;color:#fff}" +
      "#qsAsk .go:disabled{opacity:.5;cursor:default}" +
      "#qsAsk .try{display:flex;gap:6px;padding:2px 16px 8px;overflow-x:auto;-webkit-overflow-scrolling:touch}" +
      "#qsAsk .try button{flex:none;height:30px;padding:0 10px;border:1px solid #c5d8d4;border-radius:15px;background:#f1f7f6;color:#0e6a60;font-weight:500;font-size:13px}" +
      "#qsAsk .body{flex:1;overflow:auto;padding:4px 16px 16px;-webkit-overflow-scrolling:touch}" +
      "#qsAsk .msg{color:#5d6d69;padding:10px 0}" +
      "#qsAsk .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsAsk .card{background:#f1f7f6;border:1px solid #c5d8d4;border-left:5px solid #0e6a60;border-radius:8px;padding:12px 14px;margin:6px 0 10px}" +
      "#qsAsk .card.blank,#qsAsk .card.check{border-left-color:#c98a00}#qsAsk .card.missing{border-left-color:#b3261e}" +
      "#qsAsk .card.fact.missing{border-left-color:#9aa0ab}#qsAsk .card.fact.missing .head{color:#4b505a}#qsAsk .check .head{color:#8a5a00}" +
      // a conversation: the question in a bubble, then its answer card
      "#qsAsk .ask{display:flex;justify-content:flex-end;margin:14px 0 6px}" +
      "#qsAsk .ask span{max-width:80%;background:#0e6a60;color:#fff;font-weight:600;padding:8px 14px;border-radius:16px 16px 4px 16px;overflow-wrap:anywhere}" +
      "#qsAsk .badge{display:inline-block;margin-left:8px;padding:1px 9px;border-radius:999px;font-size:11px;font-weight:700;letter-spacing:0;text-transform:none;" +
      "background:#e7eaee;color:#4b505a}" +
      "#qsAsk .badge.answered{background:#dff3ea;color:#0b5c3d}#qsAsk .badge.blank_for_bidder{background:#e2f1ee;color:#0b5a51}" +
      "#qsAsk .badge.needs_check{background:#fbead2;color:#8a3508}" +
      "#qsAsk details.src{margin:0 0 6px}#qsAsk details.src summary{cursor:pointer;color:#0b5a51;font-weight:600;font-size:14px;padding:4px 0}" +
      "#qsAsk .lab{font-size:11px;font-weight:700;letter-spacing:.06em;color:#5d6d69;text-transform:uppercase}" +
      "#qsAsk .head{font-size:21px;font-weight:650;line-height:1.25;color:#0e6a60;margin:2px 0 4px}" +
      "#qsAsk .blank .head{color:#8a5a00}#qsAsk .missing .head{color:#b3261e}" +
      "#qsAsk .q{margin-top:8px;color:#2c3b39}" +
      "#qsAsk .q mark{background:none;color:#0e6a60;font-weight:650}" +
      "#qsAsk .q mark.v{background:#ffe066;color:#1d2b29;padding:1px 4px;border-radius:3px}" +
      "#qsAsk .pg{display:inline-block;height:30px;padding:0 10px;margin-left:6px;border:1px solid #0e6a60;border-radius:15px;background:#fff;color:#0e6a60;white-space:nowrap;vertical-align:middle}" +
      "#qsAsk .also{margin-top:12px;font-weight:650}" +
      "#qsAsk .scope{color:#5d6d69;font-size:13px;margin:8px 0}" +
      "#qsAsk .scope b{display:block;color:#8a5a00;margin-top:2px}" +
      "#qsAsk .sec{font-size:11px;font-weight:700;letter-spacing:.06em;color:#5d6d69;text-transform:uppercase;margin:14px 0 4px}" +
      "#qsAsk .hit{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-top:1px solid #e3eae8}" +
      "#qsAsk .hit .pg{flex:none;margin:0}#qsAsk .hit .q{margin:0;flex:1;min-width:0;overflow-wrap:anywhere}" +
      "@media (max-width: 700px){#qsAsk .box{width:100vw;height:100vh;height:100dvh;border-radius:0}#qsAsk .head{font-size:19px}}" +
      "@media (pointer: coarse){#qsAsk .x,#qsAsk .pg{min-height:44px;min-width:44px}#qsAsk .try button{height:44px;border-radius:22px;padding:0 14px;font-size:14px}" +
      "#qsAsk details.src summary{min-height:44px;line-height:36px}}" +
      // as Bid Prep: an iPad's top row is full (there it is in the >> menu)
      "html body.qsTablet #qsWebAsk{display:none!important}" +
      "html body.qsPhone #qsWebAsk2{display:none!important}" +
      "#qsAskMenu span{padding-inline-start:4px}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebAsk{display:none!important}}";
    document.head.appendChild(s);
  }

  // the book as it was opened (an owner-locked PDF reads this way too)
  async function bookBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    return await app.pdfDocument.getData();
  }

  // text with [start, end) spans marked; `v` is the figure that answers
  function marked(text, marks, v) {
    const spans = (marks || []).filter((m) => !v || m[1] <= v[0] || m[0] >= v[1]).map((m) => [m[0], m[1], ""]);
    if (v) spans.push([v[0], v[1], "v"]);
    spans.sort((a, b) => a[0] - b[0]);
    let out = "", at = 0;
    for (const [s, e, k] of spans) {
      if (s < at) continue;
      out += esc(text.slice(at, s)) + "<mark" + (k ? " class='v'" : "") + ">" + esc(text.slice(s, e)) + "</mark>";
      at = e;
    }
    return out + esc(text.slice(at));
  }

  function pg(x) {
    if (x.page == null) return x.where ? " <span class='lab'>" + esc(x.where) + "</span>" : "";
    return "<button type='button' class='pg' data-p='" + Number(x.page) + "'>Page " + (Number(x.page) + 1) + " ›</button>";
  }

  function quote(x) {
    return x.quote ? "<div class='q'>“" + marked(x.quote, x.marks, x.value_mark) + "”" + pg(x) + "</div>" : "";
  }

  // one turn of the conversation: the question in a bubble, the answer
  // on a card (the badge Bid Prep gives it, the answer in a sentence,
  // the words it was read from, the page as a chip), the other passages
  // behind "Show sources"
  function turn(q, r) {
    const d = r.direct;
    let h = "<div class='ask'><span>" + esc(q) + "</span></div>";
    if (!d) {
      h += "<div class='card missing'><div class='head'>Not found in this PDF.</div>" +
        "<div>Try other words for it. If the pages are scans, use Make Searchable first.</div></div>";
    } else if (d.kind === "closest") {
      h += "<div class='card'><div class='lab'>Closest match</div>" + quote(d) +
        "<div class='scope'>This is the sentence that matches your words best. Read it to check it answers the question.</div></div>";
    } else {
      let head = d.headline.charAt(0).toUpperCase() + d.headline.slice(1);
      // "Page 3 has a blank for it": the long file name is said once, below
      let detail = d.detail || "";
      if (d.page != null && d.where) detail = detail.split(d.where).join("Page " + (d.page + 1));
      // "Not in this book" is on the badge: lead with where to look
      if (d.badge && detail && head.toLowerCase() === d.badge.toLowerCase()) { head = detail; detail = ""; }
      h += "<div class='card " + esc(d.kind) + (d.fact ? " fact" : "") + "'><div class='lab'>" + esc(d.label) +
        (d.badge ? "<span class='badge " + esc(d.status) + "'>" + esc(d.badge) + "</span>" : "") + "</div><div class='head'>" + esc(head) + "</div>" +
        (detail ? "<div>" + esc(detail) + "</div>" : "") + quote(d);
      for (const m of d.more || []) {
        if (m.fact && m.kind !== "also") {
          h += "<div class='also'>" + esc(m.value) + (m.badge ? "<span class='badge " + esc(m.status) + "'>" + esc(m.badge) + "</span>" : "") + "</div>" + quote(m);
        } else {
          h += "<div class='also'>Also: " + esc(m.kind === "blank" ? "a blank to fill in" : m.value + (m.what ? " (" + m.what + ")" : "")) + "</div>" + quote(m);
        }
      }
      h += "</div>";
    }
    const shown = d ? [d].concat(d.more || []) : [];
    const rest = (r.hits || []).filter((x) => !shown.some((y) => y.page === x.page && y.quote && (y.quote === x.quote || x.text.includes(y.quote.replace(/^… | …$/g, "")))));
    if (rest.length) {
      h += "<details class='src'><summary>Show sources (" + rest.length + ")</summary>";
      for (const x of rest) h += "<div class='hit'>" + pg(x) + "<div class='q'>" + marked(x.quote, x.marks, null) + "</div></div>";
      h += "</details>";
    }
    // Sum Up with AI (Dec 22, web-ai.js): the passages above, summed up by
    // the person's own Cloud AI, checked before it is shown
    if ((r.hits || []).length && window.QSAI) h += "<div class='aiw' data-i='" + turns.length + "'></div>";
    const s = r.searched || {};
    h += "<div class='scope'>" + esc(s.text || "") + " Read on this device; nothing was uploaded." + (s.warn ? "<b>" + esc(s.warn) + "</b>" : "") + "</div>";
    return "<div class='turn'>" + h + "</div>";
  }

  function paint(status, warn) {
    const body = box && box.querySelector(".body");
    if (!body) return;
    body.innerHTML = turns.join("") + (status ? "<div class='msg" + (warn ? " warn" : "") + "'>" + esc(status) + "</div>" : "");
    body.querySelectorAll("button.pg").forEach((b) => { b.onclick = () => goPage(b.dataset.p); });
    body.querySelectorAll(".aiw").forEach((w) => aiBox(w, Number(w.dataset.i)));
    const all = body.querySelectorAll(".turn");
    if (status) body.scrollTop = body.scrollHeight;
    else if (all.length > 1) body.scrollTop = all[all.length - 1].offsetTop - 8;
    else body.scrollTop = 0;
  }

  // ---- Sum Up with AI -------------------------------------------------------------
  function aiBox(w, i) {
    const got = aiOut[i];
    if (got && got.answer) {
      w.innerHTML = "<div class='card aisum'><div class='lab'>AI summary<span class='badge'>Check it against the sources</span></div><div>" +
        esc(got.answer).replace(/\[(\d+)\]/g, "<sup>$1</sup>") + "</div></div>";
      return;
    }
    w.innerHTML = "<button type='button' class='aibtn'>Sum Up with AI</button><span class='aimsg" + (got && got.error ? " warn" : "") + "'>" +
      esc(got && got.error || "") + "</span>";
    const b = w.querySelector("button"), m = w.querySelector(".aimsg");
    b.onclick = async () => {
      if (busy) return;
      busy = true; b.disabled = true;
      const say = (t, warn) => { m.textContent = t; m.className = "aimsg" + (warn ? " warn" : ""); };
      try {
        const bytes = await bookBytes();
        const py = (n, a) => window.QSPy.call(n, Object.assign({ path: JOB, name: name() }, a), { [JOB]: bytes });
        const r = await window.QSAI.run(py, "ask_ai_prompt", "ask_ai_finish", { question: questions[i] }, say);
        if (r) aiOut[i] = r.answer ? r : { error: r.error || "The AI's summary couldn't be used." };
        else aiOut[i] = null;
      } catch (e) {
        aiOut[i] = { error: (e && e.message) || "That didn't work." };
      } finally {
        busy = false;
      }
      if (box) { const all = box.querySelector(".body").scrollTop; paint(""); box.querySelector(".body").scrollTop = all; }
    };
  }

  function draw(r, q) {
    questions[turns.length] = q == null ? lastQ : q;
    turns.push(turn(q == null ? lastQ : q, r));
    paint("");
  }

  function idle() {
    if (turns.length) return paint("");
    box.querySelector(".body").innerHTML = "<div class='msg'>Ask about the open PDF in your own words. You get the answer with the " +
      "sentence it comes from and its page. If the form leaves a blank for the bidder, or the document doesn't say, " +
      "it tells you that instead of guessing.<br><br>Searching: " + esc(name()) + ". It is read on this device; nothing is uploaded.</div>";
  }

  function say(t, warn) { paint(t, warn); }

  async function ask(q) {
    q = String(q == null ? box.querySelector("input").value : q).trim();
    if (!q || busy) return null;
    box.querySelector("input").value = q;
    busy = true;
    const go = box.querySelector(".go");
    go.disabled = true;
    try {
      say("Reading the PDF…");
      await window.QSPy.ready((t) => say(t));
      say("Reading the PDF… a long book can take a minute the first time.");
      const bytes = await bookBytes();
      // let the message paint before Python takes the page for a while
      await new Promise((r) => setTimeout(r, 30));
      const r = await window.QSPy.call("ask_project", { path: JOB, question: q, name: name() }, { [JOB]: bytes });
      last = r; lastQ = q;
      if (box) draw(r, q);
      return r;
    } catch (e) {
      console.error("ask the project:", e, e && e.trace);
      say("That didn't work: " + (e && e.message), true);
      return null;
    } finally {
      busy = false;
      if (box) go.disabled = false;
    }
  }

  function goPage(p) {
    const app = window.PDFViewerApplication;
    close();
    if (app && app.pdfViewer) app.page = Number(p) + 1;
    if (W().tell) W().tell("Page " + (Number(p) + 1) + ". Ask the Project keeps your answer: open it again to go back.");
  }

  function open() {
    if (!window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open a PDF first.");
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsAsk";
    box.innerHTML = "<div class='box' role='dialog' aria-label='Ask the Project'><div class='hd'><b>Ask the Project</b><button type='button' class='x'>Close</button></div>" +
      "<form><input type='search' enterkeyhint='search' autocomplete='off' aria-label='Your question' placeholder='e.g. contract time, liquidated damages, roofing warranty'>" +
      "<button type='submit' class='go'>Ask</button></form><div class='try'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = close;
    box.querySelector("form").onsubmit = (e) => { e.preventDefault(); ask(); };
    const t = box.querySelector(".try");
    for (const q of TRY) {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = q;
      b.onclick = () => ask(q);
      t.appendChild(b);
    }
    const input = box.querySelector("input");
    if (last && lastQ) { input.value = lastQ; paint(""); } else { idle(); }
    // a phone's keyboard would cover an answer that is already there
    if (!(last && lastQ) || !window.matchMedia("(pointer: coarse)").matches) input.focus();
    return box;
  }

  function close() { if (box) { box.remove(); box = null; } }

  // a different PDF: yesterday's answer is not about it
  function forget() { last = null; lastQ = ""; turns = []; questions = []; aiOut = []; }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      // the engine (web-py.js) is what it needs, as Bid Prep
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    const tip = "Ask a question about the open PDF in plain words: the answer with its sentence and its page (read on this device)";
    // beside Bid Prep (web-bidprep.js)
    let anchor = null;
    for (let i = 0; i < 70 && !anchor; i++) {
      anchor = document.getElementById("qsWebBidPrep") || (i > 40 && (document.getElementById("qsWebBid") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebAsk")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebAsk"; b.textContent = "Ask the Project"; b.title = tip;
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu, for the iPad (its top row has no room)
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsAskMenu")) {
      const m = document.createElement("button");
      m.id = "qsAskMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = tip;
      m.innerHTML = "<span>Ask the Project</span>";
      m.addEventListener("click", () => {
        const app = window.PDFViewerApplication;
        if (app.secondaryToolbar && app.secondaryToolbar.close) app.secondaryToolbar.close();
        open();
      });
      const after = document.getElementById("qsBidPrepMenu") || document.getElementById("qsPdfMenu") || document.getElementById("secondaryPrint");
      if (after && menu.contains(after)) after.after(m);
      else menu.insertBefore(m, menu.firstChild);
    }
    // the takeoff strip's copy (beside Bid Prep's own)
    const a2 = document.getElementById("qsWebBidPrep2") || document.getElementById("qsWebBid2") || document.getElementById("qsWebEstimate2");
    if (a2 && !document.getElementById("qsWebAsk2")) {
      const b2 = a2.cloneNode(false);
      b2.id = "qsWebAsk2"; b2.textContent = "Ask the Project"; b2.title = tip;
      b2.addEventListener("click", () => open());
      a2.after(b2);
    }
    const app = window.PDFViewerApplication;
    if (app.eventBus) app.eventBus._on("documentloaded", forget);
  }

  window.QSAsk = { open, close, ask, last: () => last };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 80), 0)).catch((e) => console.error("ask the project:", e));
  });
})();
