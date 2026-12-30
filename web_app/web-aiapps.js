// QuantiSheet on the web - Use With an AI App (Dec 29, 2026: the AI
// takeoff videos' gap 7). On a computer, Review > Connect AI Apps lets a
// desktop AI app read and mark the open PDF itself. A phone, a tablet or a
// web page can't start a program for an AI app, so here the person carries
// the job across by hand, as they already do with a chat app:
//
//   1. type what the AI should do and tap Copy for My AI App (or Share):
//      the request, the sheet list, this page's words with their positions
//      and its markups, as one message (app/ai_package.py, the prompt
//      Ask AI to Make Changes uses on a computer);
//   2. paste it into any AI chat app and copy its whole answer;
//   3. Paste the Answer, then Check the Changes: each change in words with
//      a tick box, and what can't be done with the reason;
//   4. Make These Changes: the ticked ones, with the AI as the markups'
//      author. AI Changes below lists them, each with Undo, while the page
//      is open.
//
// QuantiSheet sends nothing anywhere: the person copies and pastes.
// Measuring and counting are left out (an AI's measurement waits in Check
// Takeoff, which is on the computer versions); they are listed with that
// reason.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  let box = null, busy = false, steps = [], checked = null;

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsAiApp{position:fixed;inset:0;z-index:200002;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsAiApp .box{background:#fff;border-radius:12px;width:min(760px,97vw);max-height:min(820px,94vh);display:flex;flex-direction:column;" +
      "font:15px/1.45 system-ui,-apple-system,sans-serif;color:#1d2b29;box-shadow:0 18px 50px rgba(0,0,0,.3);overflow:hidden}" +
      "#qsAiApp .hd{display:flex;align-items:center;gap:8px;padding:12px 16px;border-bottom:1px solid #e3eae8}" +
      "#qsAiApp .hd b{font-size:17px;margin-right:auto}" +
      "#qsAiApp .body{overflow:auto;padding:10px 16px 16px;-webkit-overflow-scrolling:touch}" +
      "#qsAiApp .step{font-size:11px;font-weight:700;letter-spacing:.06em;color:#5d6d69;text-transform:uppercase;margin:12px 0 4px}" +
      "#qsAiApp textarea{width:100%;box-sizing:border-box;min-height:64px;padding:8px 10px;border:1px solid #9fb8b3;border-radius:8px;font:16px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "#qsAiApp textarea.ans{min-height:110px;font:13px ui-monospace,Menlo,Consolas,monospace}" +
      "#qsAiApp .row{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}" +
      "#qsAiApp button{font:600 14px system-ui,-apple-system,sans-serif;cursor:pointer;min-height:38px;padding:0 14px;border-radius:8px;border:1px solid #0e6a60;background:#fff;color:#0e6a60}" +
      "#qsAiApp button.go{background:#0e6a60;color:#fff;border-color:#0e6a60}" +
      "#qsAiApp button:disabled{opacity:.5;cursor:default}" +
      "#qsAiApp .x{border-color:#c5d8d4;color:#1d2b29}" +
      "#qsAiApp .note{font-size:13px;color:#4a5a57}" +
      "#qsAiApp .msg{margin:6px 0;color:#0b5a51;font-weight:600}#qsAiApp .msg.warn{color:#b3261e}" +
      "#qsAiApp .say{background:#f1f7f6;border-left:4px solid #0e6a60;padding:8px 10px;border-radius:6px;margin:6px 0}" +
      "#qsAiApp label.ch{display:flex;gap:8px;align-items:flex-start;padding:6px 0;border-top:1px solid #e3eae8}" +
      "#qsAiApp label.ch input{margin-top:4px;width:20px;height:20px;flex:none}" +
      "#qsAiApp .no{color:#8a3508;font-size:13px}" +
      "#qsAiApp .done{display:flex;gap:8px;align-items:center;padding:6px 0;border-top:1px solid #e3eae8}" +
      "#qsAiApp .done span{flex:1}" +
      "@media (max-width: 700px){#qsAiApp .box{width:100vw;max-height:100vh;max-height:100dvh;height:100dvh;border-radius:0}}" +
      "@media (pointer: coarse){#qsAiApp button{min-height:44px}}" +
      // the top row is full on an iPad and a narrow screen: there it is in the >> menu
      "html body.qsTablet #qsWebAiApp{display:none!important}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebAiApp{display:none!important}}" +
      "#qsAiAppMenu span{padding-inline-start:4px}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  async function jobBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    return window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
  }

  async function call(name, args) {
    await window.QSPy.ready(say);
    const bytes = await jobBytes();
    await new Promise((r) => setTimeout(r, 30));
    return window.QSPy.call(name, Object.assign({ path: JOB }, args), { [JOB]: bytes });
  }

  async function write(name, args) {
    const got = await call(name, Object.assign({ out: NEXT }, args));
    const next = await window.QSPy.readFile(NEXT);
    if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
    return got;
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    const btns = box ? Array.from(box.querySelectorAll("button:not(.x)")) : [];
    btns.forEach((b) => { b.dataset.was = b.disabled ? "1" : ""; b.disabled = true; });
    try { return await fn(); } catch (e) {
      console.error("ai app:", e, e && e.trace);
      say("That didn't work: " + ((e && e.message) || e), true);
      return null;
    } finally {
      busy = false;
      btns.forEach((b) => { b.disabled = b.dataset.was === "1"; });
      // Make These Changes follows the list just checked
      const mk = box && box.querySelector(".make");
      if (mk) mk.disabled = !(checked && checked.items.some((it) => it.ok));
    }
  }

  function page() {
    const app = window.PDFViewerApplication;
    return Math.max(0, (app && app.pdfViewer ? app.pdfViewer.currentPageNumber : 1) - 1);
  }

  function request() { return box ? box.querySelector(".req").value.trim() : ""; }
  function answer() { return box ? box.querySelector(".ans").value : ""; }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (e) {
      // an older browser: select it in a box the person can copy from
      const t = document.createElement("textarea");
      t.value = text; t.setAttribute("readonly", "");
      t.style.position = "fixed"; t.style.opacity = "0";
      document.body.appendChild(t); t.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (e2) { ok = false; }
      t.remove();
      return ok;
    }
  }

  async function packageText() {
    if (!request()) throw new Error("Type what the AI should do first.");
    const r = await call("aiapp_package", { request: request(), page: page() });
    return r.text;
  }

  function copyForApp() {
    return run(async () => {
      say("Getting the page ready…");
      const text = await packageText();
      if (await copyText(text)) say("Copied. Paste it into your AI app, then copy its whole answer and paste it below.");
      else say("This browser wouldn't copy it. Use Share instead.", true);
      return text;
    });
  }

  function share() {
    return run(async () => {
      const text = await packageText();
      if (navigator.share) {
        try { await navigator.share({ title: "QuantiSheet", text }); say("Sent. Copy the AI app's whole answer and paste it below."); }
        catch (e) { if (!e || e.name !== "AbortError") throw e; }
      } else if (await copyText(text)) say("This browser can't share, so it was copied instead.");
      return text;
    });
  }

  function drawChecked(r) {
    const out = box.querySelector(".list");
    let h = r.say ? "<div class='say'>" + esc(r.say) + "</div>" : "";
    const ok = r.items.filter((it) => it.ok), no = r.items.filter((it) => !it.ok);
    if (!r.items.length) h += "<div class='note'>The AI didn't ask for any change.</div>";
    for (const it of ok) h += "<label class='ch'><input type='checkbox' checked data-n='" + Number(it.n) + "'><span>" + esc(it.text) + "</span></label>";
    for (const it of no) h += "<label class='ch'><input type='checkbox' disabled><span>" + esc(it.text) + "<br><span class='no'>" + esc(it.error) + "</span></span></label>";
    out.innerHTML = h;
  }

  function check() {
    return run(async () => {
      if (!answer().trim()) throw new Error("Paste the AI app's answer first.");
      const r = await call("aiapp_check", { text: answer() });
      checked = r;
      drawChecked(r);
      const n = r.items.filter((it) => it.ok).length;
      say(n ? n + " change" + (n === 1 ? "" : "s") + " can be made. Untick any you don't want. Nothing is changed yet." :
        "None of these changes can be made here.", !n);
      return r;
    });
  }

  function picks() {
    return Array.from(box.querySelectorAll(".list input[data-n]")).filter((c) => c.checked).map((c) => Number(c.dataset.n));
  }

  function make() {
    return run(async () => {
      const r = await write("aiapp_apply", { text: answer(), picks: picks(), request: request() });
      steps.unshift({ step: r.step, file: (W().name && W().name()) || "" });
      checked = null;
      box.querySelector(".list").innerHTML = "";
      drawDone();
      say("Made " + r.did.length + " change" + (r.did.length === 1 ? "" : "s") + (r.failed && r.failed.length ? "; " + r.failed.length + " couldn't be made" : "") +
        ". Save the PDF to keep them.");
      return r;
    });
  }

  function undo(i) {
    return run(async () => {
      const rec = steps[i];
      if (!rec || rec.step.undone) return null;
      const r = await write("aiapp_undo", { step: rec.step });
      rec.step.undone = true;
      drawDone();
      say(r.undone || r.partly ? "Undone." + (r.notes && r.notes.length ? " " + r.notes.join(" ") : "") :
        "Nothing of that change is left in the PDF.");
      return r;
    });
  }

  function drawDone() {
    const d = box && box.querySelector(".donelist");
    if (!d) return;
    const name = (W().name && W().name()) || "";
    const mine = steps.map((s, i) => [s, i]).filter(([s]) => s.file === name);
    box.querySelector(".donehd").style.display = mine.length ? "" : "none";
    d.innerHTML = mine.map(([s, i]) => "<div class='done'><span>" + esc((s.step.request || "AI changes") + ": " + s.step.changes.join("; ")) +
      (s.step.undone ? " <i>(undone)</i>" : "") + "</span>" +
      (s.step.undone ? "" : "<button type='button' data-u='" + i + "'>Undo</button>") + "</div>").join("");
    d.querySelectorAll("button[data-u]").forEach((b) => b.addEventListener("click", () => undo(Number(b.dataset.u))));
  }

  function open() {
    if (!window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open a PDF first.");
    close();
    if (!document.getElementById("qsAiAppStyle")) { css(); document.head.lastChild.id = "qsAiAppStyle"; }
    box = document.createElement("div");
    box.id = "qsAiApp";
    box.innerHTML =
      "<div class='box' role='dialog' aria-label='Use With an AI App'>" +
      "<div class='hd'><b>Use With an AI App</b><button type='button' class='x'>Close</button></div>" +
      "<div class='body'>" +
      "<div class='note'>Let the AI chat app you already use mark up this PDF. QuantiSheet sends nothing: you copy the page to your AI app " +
      "and paste its answer back. What you paste there (your request, the sheet list, this page's words and markups) goes to that app's service, under its terms.</div>" +
      "<div class='step'>1. What should the AI do?</div>" +
      "<textarea class='req' placeholder='For example: put a cloud around every VERIFY IN FIELD on this page with the comment RFI needed'></textarea>" +
      "<div class='row'><button type='button' class='go copy'>Copy for My AI App</button><button type='button' class='share'>Share…</button></div>" +
      "<div class='step'>2. Paste the AI app's whole answer</div>" +
      "<textarea class='ans' placeholder='{\"say\": …, \"actions\": […]}'></textarea>" +
      "<div class='row'><button type='button' class='chk'>Check the Changes</button><button type='button' class='go make' disabled>Make These Changes</button></div>" +
      "<div class='msg' aria-live='polite'></div>" +
      "<div class='list'></div>" +
      "<div class='step donehd' style='display:none'>AI changes to this PDF</div><div class='donelist'></div>" +
      "<div class='note'>On this version the AI can add notes, text, clouds, rectangles, ellipses and highlights, edit or delete markups, name sheets " +
      "and set scales. Measuring and counting are on the computer versions, where an AI app can also work on the open PDF directly (Review &gt; Connect AI Apps).</div>" +
      "</div></div>";
    document.body.appendChild(box);
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    box.querySelector(".x").addEventListener("click", close);
    box.querySelector(".copy").addEventListener("click", copyForApp);
    box.querySelector(".share").addEventListener("click", share);
    box.querySelector(".chk").addEventListener("click", check);
    box.querySelector(".make").addEventListener("click", make);
    if (!navigator.share) box.querySelector(".share").style.display = "none";
    drawDone();
    box.querySelector(".req").focus();
  }

  function close() { if (box) { box.remove(); box = null; } }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    document.head.lastChild.id = "qsAiAppStyle";
    const tip = "Let the AI chat app you already use mark up this PDF: copy the page to it, paste its answer back, and pick the changes to make";
    // beside Ask the Project (web-ask.js)
    let anchor = null;
    for (let i = 0; i < 80 && !anchor; i++) {
      anchor = document.getElementById("qsWebAsk") || (i > 50 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebAiApp")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebAiApp"; b.textContent = "AI App"; b.title = tip;
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu (an iPad's and a narrow screen's top row has no room)
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsAiAppMenu")) {
      const m = document.createElement("button");
      m.id = "qsAiAppMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = tip;
      m.innerHTML = "<span>Use With an AI App</span>";
      m.addEventListener("click", () => {
        const app = window.PDFViewerApplication;
        if (app.secondaryToolbar && app.secondaryToolbar.close) app.secondaryToolbar.close();
        open();
      });
      const after = document.getElementById("qsAskMenu") || document.getElementById("qsBidPrepMenu") || document.getElementById("secondaryPrint");
      if (after && menu.contains(after)) after.after(m);
      else menu.insertBefore(m, menu.firstChild);
    }
    // the list of changes belongs to the PDF it was made in
    const app = window.PDFViewerApplication;
    if (app.eventBus) app.eventBus._on("documentloaded", () => { if (box && !busy) drawDone(); });
  }

  window.QSAiApp = { open, close, check, make, undo, steps: () => steps, last: () => checked };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 100), 0)).catch((e) => console.error("ai app:", e));
  });
})();
