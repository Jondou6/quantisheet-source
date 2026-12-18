// QuantiSheet on the web - Count Symbol (Dec 12): the desktop's Count
// Symbol (app/autocount.py through app/webapi_count.py and web-py.js) on a
// computer, an iPad, an iPhone or an Android phone.
//
// Drag a box around one symbol on the page showing; every copy on this
// page (or every page), turned ones too, is found and shown for a check.
// The ticked ones go into the job as the desktop's own count marks, so the
// takeoff, the estimate and QuantiSheet on a computer count them the same
// way. The drawing is read on this device and never uploaded.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  let box = null, busy = false, hits = [], ticks = new Set(), last = { name: "", all: false };

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  function css() {
    if (document.getElementById("qsCountCss")) return;
    const s = document.createElement("style");
    s.id = "qsCountCss";
    s.textContent =
      "#qsCount{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsCount .box{background:#f6f7f8;border-radius:14px;width:min(820px,97vw);max-height:94vh;display:flex;flex-direction:column;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsCount .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 8px;background:#fff}#qsCount .hd b{font-size:19px;margin-right:auto}" +
      "#qsCount button{height:34px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;" +
      "font:600 13px system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer}" +
      "#qsCount button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}#qsCount button:disabled{opacity:.45;cursor:default}" +
      "#qsCount .top{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:10px 18px}" +
      "#qsCount input[type=text],#qsCount select{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 8px;font:14px system-ui,sans-serif;background:#fff}" +
      "#qsCount input[type=text]{width:200px}" +
      "#qsCount .msg{padding:0 18px 8px;color:#5f6470;font-size:13px;min-height:18px}#qsCount .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsCount .body{flex:1;overflow:auto;padding:0 18px 18px;-webkit-overflow-scrolling:touch;min-height:120px}" +
      "#qsCount .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:8px}" +
      "#qsCount .hit{background:#fff;border:2px solid #e5e7eb;border-radius:10px;padding:6px;text-align:center;font-size:12px;cursor:pointer}" +
      "#qsCount .hit.on{border-color:#0e6a60}#qsCount .hit.rv{background:#fff7e0}#qsCount .hit img{width:100%;height:72px;object-fit:contain;image-rendering:auto}" +
      "@media (max-width: 700px){#qsCount .box{width:100vw;height:100vh;max-height:none;border-radius:0}#qsCount .hd,#qsCount .top,#qsCount .msg,#qsCount .body{padding-left:12px;padding-right:12px}}" +
      "html body.qsTablet #qsWebCount{display:none!important}" +
      "@media (max-width: 1599px){html body:not(.qsPhone) #qsWebCount{display:none!important}}" +
      "@media (pointer: coarse){#qsCount button,#qsCount select,#qsCount input[type=text]{min-height:44px;font-size:15px}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (m) { m.textContent = t || ""; m.classList.toggle("warn", !!warn); } else if (W().tell) W().tell(t);
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    const btns = box ? Array.from(box.querySelectorAll("button")) : [];
    btns.forEach((b) => { b.dataset.was = b.disabled ? "1" : ""; b.disabled = true; });
    try { return await fn(); } catch (e) {
      console.error("count symbol:", e, e && e.trace);
      say("That didn't work: " + (e && e.message), true);
      return null;
    } finally {
      busy = false;
      btns.forEach((b) => { b.disabled = b.dataset.was === "1"; });
      enable();
    }
  }

  async function jobBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open a drawing first.");
    return window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
  }

  function enable() {
    if (!box) return;
    const add = box.querySelector("[data-a=add]");
    if (add) { add.disabled = !ticks.size; add.textContent = "Count " + ticks.size + " Ticked"; }
  }

  // ticked: the copies at or above the chosen certainty (90% at first,
  // the finder's own "sure" line); amber: below it
  function retick() {
    const at = (last.sure || 90) / 100;
    for (const h of hits) h.band = h.score >= at - 1e-9 ? "high" : "review";
    ticks = new Set(hits.filter((h) => h.band === "high").map((h) => h.i));
    draw();
    enable();
  }

  function draw() {
    const body = box.querySelector(".body");
    if (!hits.length) {
      body.innerHTML = "<p>Type a name for the symbol, then <b>Box a Symbol</b> and drag a box around one copy on the drawing " +
        "(a finger works on an iPad or phone). Every copy is found, turned ones too, and shown here to check before it is counted.</p>";
      return;
    }
    body.innerHTML = "<div class='grid'>" + hits.map((h) =>
      "<div class='hit" + (ticks.has(h.i) ? " on" : "") + (h.band === "high" ? "" : " rv") + "' data-i='" + h.i + "'>" +
      (h.thumb ? "<img alt='' src='data:image/png;base64," + h.thumb + "'>" : "") +
      "<div><input type='checkbox'" + (ticks.has(h.i) ? " checked" : "") + "> p" + (h.page + 1) + " · " + Math.round(h.score * 100) + "%</div></div>").join("") + "</div>";
    for (const c of body.querySelectorAll(".hit")) {
      c.onclick = (e) => {
        const i = +c.dataset.i;
        if (ticks.has(i)) ticks.delete(i); else ticks.add(i);
        c.classList.toggle("on", ticks.has(i));
        c.querySelector("input").checked = ticks.has(i);
        if (e.target.tagName === "INPUT") e.stopPropagation();
        enable();
      };
    }
  }

  async function boxIt() {
    const name = box.querySelector("[data-k=name]").value.trim();
    if (!name) return say("Type a name for the symbol first (for example Duplex Outlet).", true);
    const all = box.querySelector("[data-k=where]").value === "all";
    last = { name, all, sure: last.sure };
    const T = window.QSPdfTools;
    if (!T || !T.dragBox) return say("This build can't box a symbol.", true);
    box.style.display = "none";
    const got = await T.dragBox("Drag a box around one " + name);
    box.style.display = "";
    if (!got) return say("No symbol boxed.");
    return run(async () => {
      say("Loading the symbol finder (the first time takes a moment)…");
      await window.QSPy.ready(say);
      await window.QSPy.ensure(["numpy", "opencv-python"], say);
      say(all ? "Looking for copies on every page…" : "Looking for copies on this page…");
      const bytes = await jobBytes();
      const r = await window.QSPy.call("count_find", { path: JOB, page: got.page, rect: got.rect, all_pages: all }, { [JOB]: bytes });
      hits = r.hits;
      retick();
      const rv = hits.length - ticks.size;
      say(hits.length ? hits.length + " found" + (r.pages > 1 ? " on " + r.pages + " pages" : "") + ". " + ticks.size + " ticked" +
        (rv ? "; " + rv + " less certain ones (amber) are not ticked: tap to count them." : ".") + " Then Count Ticked." :
        "No copies found. Box the symbol a little tighter, or try another copy.", !hits.length);
      return r;
    });
  }

  function addTicked() {
    return run(async () => {
      const bytes = await jobBytes();
      const got = await window.QSPy.call("count_add", { path: JOB, out: NEXT, group: last.name || box.querySelector("[data-k=name]").value, keep: Array.from(ticks) }, { [JOB]: bytes });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      // the new counts are the desktop's own marks: show them in the
      // takeoff (as a job opened from a file), so Save Job keeps them
      if (window.QSJobs && window.QSJobs.opened) await window.QSJobs.opened(window.PDFViewerApplication);
      hits = []; ticks = new Set();
      draw();
      say("Counted " + got.added + " × " + got.group + ". They are in the takeoff and the estimate; Save Job keeps them.");
      return got;
    });
  }

  function open() {
    if (!window.PDFViewerApplication || !window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open a drawing first.");
    css();
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsCount";
    box.innerHTML = "<div class='box'><div class='hd'><b>Count Symbol</b><button class='x'>Close</button></div>" +
      "<div class='top'><input type='text' data-k='name' placeholder='Name, e.g. Duplex Outlet'>" +
      "<select data-k='where'><option value='page'>This page</option><option value='all'>Every page</option></select>" +
      "<button class='main' data-a='box'>Box a Symbol</button><button data-a='add' disabled>Count 0 Ticked</button>" +
      "<button data-a='all'>Tick All</button><button data-a='none'>Untick All</button>" +
      // how sure a copy must be to start ticked (chief's buyer test, Dec 16)
      "<label class='sure'>Tick at <select data-k='sure' title='Copies this sure or more are ticked; the rest are shown amber to check'>" +
      [95, 90, 85, 80].map((v) => "<option value='" + v + "'" + (v === 90 ? " selected" : "") + ">" + v + "% and up</option>").join("") +
      "</select></label></div>" +
      "<div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector("[data-k=name]").value = last.name;
    box.querySelector("[data-k=where]").value = last.all ? "all" : "page";
    box.querySelector(".x").onclick = close;
    box.querySelector("[data-a=box]").onclick = boxIt;
    box.querySelector("[data-a=add]").onclick = addTicked;
    box.querySelector("[data-a=all]").onclick = () => { ticks = new Set(hits.map((h) => h.i)); draw(); enable(); };
    box.querySelector("[data-a=none]").onclick = () => { ticks = new Set(); draw(); enable(); };
    const sure = box.querySelector("[data-k=sure]");
    sure.value = String(last.sure || 90);
    sure.onchange = () => { last.sure = +sure.value; retick(); };
    draw();
    enable();
    return box;
  }

  function close() { if (box) { box.remove(); box = null; } }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    // the top row on a wide computer screen; iPhones and Android phones
    // get it in More tools (web-phone.js)
    const tip = "Count Symbol: box one symbol and every copy is counted, turned ones too";
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebRfi") || (i > 30 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebCount")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebCount"; b.textContent = "Count Symbol"; b.title = tip;
      b.dataset.qsShort = "Count";
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu (the iPad; on a computer too)
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsCountMenuBtn")) {
      const m = document.createElement("button");
      m.id = "qsCountMenuBtn"; m.type = "button"; m.className = "toolbarButton labeled";
      m.innerHTML = "<span>Count Symbol</span>";
      m.title = tip;
      m.addEventListener("click", () => {
        const a = window.PDFViewerApplication;
        if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
        open();
      });
      const before = document.getElementById("qs3DMenuBtn") || document.getElementById("qsRfiListBtn");
      if (before && sec.contains(before)) before.before(m); else sec.insertBefore(m, sec.firstChild);
    }
  }

  window.QSCount = { open, close, boxIt, addTicked, state: () => ({ hits, ticks, last }) };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 160), 0)).catch((e) => console.error("count symbol:", e));
  });
})();
