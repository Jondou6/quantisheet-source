// QuantiSheet on the web - New RFI Here (Dec 12): the desktop's pin
// (app/rfilog.py through app/webapi.py and
// web-py.js) on a computer, an iPad, an iPhone or an Android phone.
//
//   RFI Pin (or right-click the drawing with a mouse, or hold a finger
//   on it for a moment) > tap the spot > title, question, assigned to,
//   due > Add RFI: a red RFI note pin goes on that spot and the RFI goes
//   in the job's RFI log (inside the PDF, the same log the desktop's
//   Project Center shows), linked to the pin. RFIs lists the job's RFIs;
//   tap one to go to its sheet. Save PDF keeps both. Nothing is uploaded.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  let placing = false, banner = null, box = null, busy = false, menu = null, editTool = null;
  const TIP = "New RFI Here: tap the drawing where the question is - a pin goes there and " +
    "the RFI goes in the job's RFI log, linked to it";

  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function app() { return window.PDFViewerApplication; }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsRfiBanner{position:fixed;left:50%;top:76px;transform:translateX(-50%);z-index:199000;background:#b3261e;color:#fff;" +
      "border-radius:999px;padding:8px 8px 8px 16px;display:flex;gap:10px;align-items:center;box-shadow:0 6px 20px rgba(0,0,0,.25);" +
      "font:600 14px system-ui,-apple-system,'Segoe UI',sans-serif;max-width:94vw}" +
      "#qsRfiBanner button{border:none;border-radius:999px;background:#fff;color:#b3261e;font:600 13px system-ui,sans-serif;height:30px;padding:0 12px;cursor:pointer}" +
      "body.qsRfiPlacing #viewerContainer .page{cursor:crosshair}" +
      "#qsRfiMenu{position:fixed;z-index:199500;background:#fff;border:1px solid #d1d5db;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.2);padding:4px}" +
      "#qsRfiMenu button{display:block;width:100%;text-align:left;border:none;background:none;padding:8px 14px;font:14px system-ui,sans-serif;cursor:pointer;border-radius:6px}" +
      "#qsRfiMenu button:hover{background:#f1f3f5}" +
      "#qsRfiMenu{min-width:220px;max-height:calc(100vh - 8px);overflow:auto}" +
      "#qsRfiMenu .sep{height:1px;background:#e5e7eb;margin:4px 6px}" +
      "#qsRfiMenu .hd{padding:6px 14px 2px;font:600 12px system-ui,sans-serif;color:#4d5f5c}" +
      "#qsRfi{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsRfi .box{background:#fff;border-radius:14px;width:min(560px,96vw);max-height:94vh;display:flex;flex-direction:column;overflow:hidden;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsRfi .hd{padding:14px 18px 6px}#qsRfi .hd b{font-size:18px}#qsRfi .hd .sub{color:#5f6470;font-size:13px}" +
      "#qsRfi .bd{padding:6px 18px;overflow:auto;-webkit-overflow-scrolling:touch}" +
      "#qsRfi label{display:block;font-weight:600;font-size:13px;margin:10px 0 4px}" +
      "#qsRfi input,#qsRfi textarea{width:100%;box-sizing:border-box;border:1px solid #d1d5db;border-radius:8px;padding:8px 10px;font:15px system-ui,sans-serif}" +
      "#qsRfi textarea{min-height:90px;resize:vertical}" +
      "#qsRfi .two{display:flex;gap:10px}#qsRfi .two>div{flex:1;min-width:0}" +
      "#qsRfi .ft{display:flex;gap:8px;justify-content:flex-end;padding:12px 18px 16px;border-top:1px solid #eef0f2;align-items:center}" +
      "#qsRfi .ft .msg{margin-right:auto;color:#5f6470;font-size:13px}#qsRfi .ft .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsRfi button{height:36px;padding:0 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;font:600 14px system-ui,sans-serif;cursor:pointer}" +
      "#qsRfi button.main{background:#b3261e;border-color:#b3261e;color:#fff}#qsRfi button:disabled{opacity:.45}" +
      "#qsRfi .row{display:flex;gap:10px;align-items:center;padding:9px 0;border-top:1px solid #eef0f2}" +
      "#qsRfi .row .w{flex:1;min-width:0}#qsRfi .row .q{color:#5f6470;font-size:12.5px}" +
      "#qsRfi .row .late{color:#b3261e;font-weight:600}" +
      "#qsRfi .row button{flex:none;height:30px;border:none;border-radius:999px;background:#fde0dc;color:#b3261e}" +
      "@media (max-width:700px){#qsRfi .box{width:100vw;max-height:100vh;height:100vh;border-radius:0}#qsRfiBanner{top:auto;bottom:96px}}" +
      "@media (pointer:coarse){#qsRfi button{min-height:44px;min-width:44px;font-size:15px}#qsRfiBanner button{min-height:40px}" +
      "#qsRfiMenu button{min-height:44px}}" +
      // the iPad's top row is full: there RFI Pin is in the >> menu
      "html body.qsTablet #qsWebRfi{display:none!important}" +
      "#qsRfiMenuBtn span{padding-inline-start:4px}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebRfi{display:none!important}}";
    document.head.appendChild(s);
  }

  // ---- placing --------------------------------------------------------------
  function pageAt(target) {
    const div = target && target.closest && target.closest("#viewerContainer .page");
    if (!div) return null;
    const n = parseInt(div.dataset.pageNumber, 10);
    return Number.isFinite(n) ? { div, n } : null;
  }

  // PDF space (origin bottom left), as the desktop's code takes it
  function pdfPoint(hit, x, y) {
    const pv = app().pdfViewer.getPageView(hit.n - 1);
    const area = hit.div.querySelector(".canvasWrapper") || hit.div;
    const r = area.getBoundingClientRect();
    return pv.viewport.convertToPdfPoint(x - r.left, y - r.top);
  }

  function startPlacing() {
    if (!app() || !app().pdfDocument) return note("Open a drawing first.");
    closeMenu();
    if (window.QSEdit && window.QSEdit.tool && window.QSEdit.tool() && window.QSEdit.setTool) window.QSEdit.setTool(null);
    placing = true;
    document.body.classList.add("qsRfiPlacing");
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "qsRfiBanner";
      banner.setAttribute("role", "status");
      banner.innerHTML = "<span>Tap the drawing where the question is</span><button type='button'>Cancel</button>";
      banner.querySelector("button").onclick = stopPlacing;
      document.body.appendChild(banner);
    }
  }

  function stopPlacing() {
    placing = false;
    document.body.classList.remove("qsRfiPlacing");
    if (banner) { banner.remove(); banner = null; }
  }

  // a brief note where the banner goes (no PDF open...)
  function note(t) {
    const n = document.createElement("div");
    n.id = "qsRfiBanner";
    n.textContent = t;
    n.style.padding = "8px 16px";
    document.body.appendChild(n);
    setTimeout(() => n.remove(), 2600);
  }

  function closeMenu() { if (menu) { menu.remove(); menu = null; } }

  function showMenu(x, y, hit, pt) {
    closeMenu();
    menu = document.createElement("div");
    menu.id = "qsRfiMenu";
    menu.style.left = Math.min(x, innerWidth - 240) + "px";
    const row = (label, fn, id) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = label;
      if (id) b.dataset.m = id;
      b.onclick = () => { closeMenu(); fn(); };
      menu.appendChild(b);
      return b;
    };
    const sep = () => { const d = document.createElement("div"); d.className = "sep"; menu.appendChild(d); };
    // the right-click menu was only the field's "Here" rows (chief's buyer
    // test, Dec 16): now the measurement under the mouse, the takeoff
    // tools and the view come first, as on a computer's QuantiSheet
    const T = window.QSTakeoff;
    const near = T && T.markNear ? T.markNear(hit.n - 1, pt) : null;
    if (near) {
      const what = { length: "length", area: "area", count: "count" }[near.type] || near.type;
      const h = document.createElement("div"); h.className = "hd";
      h.textContent = (near.group || "Measurement") + " (" + what + ")";
      menu.appendChild(h);
      row("Delete This Measurement", () => T.removeMark(near.i), "del");
      if (near.type === "area" && T.cutout) row("Cut-out (deduct from this area)", () => T.cutout(), "cutout").id = "qsAreaCutout";
      sep();
    }
    if (T && T.use) {
      const measure = (t) => () => { if (T.open) T.open(); T.use(t); };
      row("Measure Length", measure("length"), "length");
      row("Measure Area", measure("area"), "area");
      row("Count", measure("count"), "count");
      sep();
    }
    const a = app();
    row("Zoom In", () => a.zoomIn(), "zin");
    row("Zoom Out", () => a.zoomOut(), "zout");
    row("Fit Width", () => { a.pdfViewer.currentScaleValue = "page-width"; }, "fit");
    if (window.QSMarkups) row("Markups List", () => window.QSMarkups.open(), "markups");
    sep();
    row("New RFI Here…", () => form(hit.n - 1, pt), "rfi");
    // more "Here" rows from other screens (punch item, 360 photo)
    (window.QSPinMenuItems || []).forEach((it) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = it.label;
      b.onclick = () => { closeMenu(); it.fn(hit.n - 1, pt); };
      menu.appendChild(b);
    });
    document.body.appendChild(menu);
    menu.style.top = Math.max(4, Math.min(y, innerHeight - 8 - menu.offsetHeight)) + "px";
  }

  function hook() {
    const vc = document.getElementById("viewerContainer");
    if (!vc || vc.dataset.qsRfi) return;
    vc.dataset.qsRfi = "1";
    // placing: the next tap on a page is the spot (taken before any tool)
    vc.addEventListener("click", (e) => {
      if (!placing) return;
      const hit = pageAt(e.target);
      if (!hit) return;
      e.preventDefault(); e.stopPropagation();
      const pt = pdfPoint(hit, e.clientX, e.clientY);
      stopPlacing();
      form(hit.n - 1, pt);
    }, true);
    // a mouse's right-click on the drawing (no edit tool picked):
    // New RFI Here at that spot; the browser's own menu otherwise
    vc.addEventListener("contextmenu", (e) => {
      if (editTool || e.shiftKey || !app().pdfDocument) return;
      const hit = pageAt(e.target);
      if (!hit || (window.getSelection && String(window.getSelection()).trim())) return;
      if (e.pointerType === "touch") return;     // a finger's hold: below
      e.preventDefault();
      showMenu(e.clientX, e.clientY, hit, pdfPoint(hit, e.clientX, e.clientY));
    });
    // a finger held still on the drawing for 0.6 s (no edit tool picked)
    let hold = null;
    const cancel = () => { if (hold) { clearTimeout(hold.t); hold = null; } };
    vc.addEventListener("pointerdown", (e) => {
      cancel();
      if (e.pointerType !== "touch" || editTool || placing || !e.isPrimary) return;
      const hit = pageAt(e.target);
      if (!hit) return;
      const x = e.clientX, y = e.clientY;
      hold = { x, y, t: setTimeout(() => {
        hold = null;
        if (navigator.vibrate) { try { navigator.vibrate(15); } catch (er) { /* none */ } }
        showMenu(x, y, hit, pdfPoint(hit, x, y));
      }, 600) };
    }, { passive: true });
    vc.addEventListener("pointermove", (e) => {
      if (hold && Math.hypot(e.clientX - hold.x, e.clientY - hold.y) > 10) cancel();
    }, { passive: true });
    for (const ev of ["pointerup", "pointercancel", "scroll"]) vc.addEventListener(ev, cancel, { passive: true });
    document.addEventListener("pointerdown", (e) => { if (menu && !menu.contains(e.target)) closeMenu(); }, true);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { closeMenu(); if (placing) stopPlacing(); }
    });
    document.addEventListener("qsedittool", (e) => { editTool = (e.detail && e.detail.tool) || null; });
  }

  // ---- the engine -----------------------------------------------------------
  async function jobBytes() {
    const a = app();
    return window.QSJobs ? (await window.QSJobs.jobBytes(a)).bytes : await a.pdfDocument.saveDocument();
  }

  async function call(name, args, say) {
    await window.QSPy.ready(say);
    const bytes = await jobBytes();
    await new Promise((r) => setTimeout(r, 30));
    return window.QSPy.call(name, Object.assign({ path: JOB }, args), { [JOB]: bytes });
  }

  function dialog(html) {
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsRfi";
    box.innerHTML = "<div class='box' role='dialog' aria-modal='true'>" + html + "</div>";
    box.addEventListener("click", (e) => { if (e.target === box && !busy) close(); });
    document.body.appendChild(box);
    return box;
  }

  function close() { if (box) { box.remove(); box = null; } }

  function form(pno, pt) {
    const d = dialog(
      "<div class='hd'><b>New RFI Here</b><div class='sub'>Page " + (pno + 1) +
      " - a pin goes on the spot you picked, linked to this RFI</div></div>" +
      "<div class='bd'><label for='qsRfiT'>Title</label><input id='qsRfiT' placeholder='e.g. Footing depth at grid C-4'>" +
      "<label for='qsRfiQ'>Question</label><textarea id='qsRfiQ' placeholder='What do you need answered?'></textarea>" +
      "<div class='two'><div><label for='qsRfiA'>Assigned to</label><input id='qsRfiA' placeholder='Architect, engineer…'></div>" +
      "<div><label for='qsRfiD'>Due</label><input id='qsRfiD' type='date'></div></div></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='cancel'>Cancel</button>" +
      "<button type='button' class='main' data-a='add'>Add RFI</button></div>");
    const msg = (t, warn) => { const m = d.querySelector(".msg"); m.textContent = t || ""; m.classList.toggle("warn", !!warn); };
    d.querySelector("[data-a=cancel]").onclick = () => { if (!busy) close(); };
    setTimeout(() => d.querySelector("#qsRfiT").focus(), 30);
    d.querySelector("[data-a=add]").onclick = async () => {
      if (busy) return;
      const fields = { title: d.querySelector("#qsRfiT").value.trim(), question: d.querySelector("#qsRfiQ").value.trim(),
                       assigned: d.querySelector("#qsRfiA").value.trim(), due: d.querySelector("#qsRfiD").value };
      // Team Chat (web-chat.js) posts it now: Project Center won't again
      if (window.QSTeamChat && window.QSTeamChat.wants("rfi_new")) fields.chat = "web";
      if (!fields.title && !fields.question) { msg("Give it a title or a question.", true); return; }
      busy = true;
      d.querySelectorAll("button").forEach((b) => { b.disabled = true; });
      try {
        const got = await call("rfi_pin", { out: NEXT, page: pno, x: pt[0], y: pt[1], fields }, msg);
        msg("Adding the pin…");
        const next = await window.QSPy.readFile(NEXT);
        if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
        try { app().page = pno + 1; } catch (e) { /* stays */ }
        busy = false;
        close();
        note(got.number + " pinned on " + (got.sheet || "page " + (pno + 1)) + ". Save PDF keeps it.");
        document.dispatchEvent(new CustomEvent("qsrfipinned", { detail: Object.assign({}, fields, got) }));
      } catch (e) {
        console.error("rfi pin:", e, e && e.trace);
        busy = false;
        d.querySelectorAll("button").forEach((b) => { b.disabled = false; });
        msg("That didn't work: " + (e && e.message), true);
      }
    };
  }

  async function list() {
    if (!app() || !app().pdfDocument) return note("Open a drawing first.");
    const d = dialog("<div class='hd'><b>RFIs in this job</b><div class='sub'>The job's RFI log (the desktop's Project Center " +
      "shows the same one). Tap Go to for its sheet.</div></div><div class='bd'><div class='msg'>Reading…</div></div>" +
      "<div class='ft'><button type='button' data-a='new'>New RFI Here</button><button type='button' data-a='close'>Close</button></div>");
    d.querySelector("[data-a=close]").onclick = close;
    d.querySelector("[data-a=new]").onclick = () => { close(); startPlacing(); };
    const body = d.querySelector(".bd");
    try {
      const got = await call("rfi_list", {}, (t) => { body.firstChild.textContent = t || "Reading…"; });
      if (!box || box !== d) return;
      const rows = got.items || [];
      body.innerHTML = rows.length ? rows.map((it, i) =>
        "<div class='row'><div class='w'><b>" + esc(it.number) + "</b> " + esc(it.title) +
        "<div class='q'>" + esc([it.sheet, it.status, it.due ? "due " + it.due : "", it.assigned].filter(Boolean).join(" · ")) +
        (it.overdue ? " <span class='late'>Overdue</span>" : "") + "</div></div>" +
        (Number.isInteger(it.page) ? "<button type='button' data-i='" + i + "'>Go to</button>" : "") + "</div>").join("")
        : "<p>No RFIs yet. New RFI Here puts one on the drawing.</p>";
      body.querySelectorAll("button[data-i]").forEach((b) => {
        b.onclick = () => { const it = rows[+b.dataset.i]; close(); app().page = it.page + 1; };
      });
    } catch (e) {
      console.error("rfi list:", e, e && e.trace);
      body.innerHTML = "<p class='late' style='color:#b3261e'>That didn't work: " + esc(e && e.message) + "</p>";
    }
  }

  // ---- buttons ----------------------------------------------------------------
  function open() {
    // with RFIs in the job, the list (New RFI Here is on it); else place
    startPlacing();
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;      // no engine in this build
    } catch (e) { return; }
    css();
    hook();
    // beside Bid Prep (web-bidprep.js) on a computer's wide top row
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebBidPrep") || (i > 30 && (document.getElementById("qsWebBid") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebRfi")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebRfi"; b.textContent = "RFI Pin"; b.title = TIP;
      b.dataset.qsShort = "RFI Pin";
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu (the iPad; on a computer too): RFI Pin and RFIs
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsRfiMenuBtn")) {
      const mk = (id, text, fn) => {
        const m = document.createElement("button");
        m.id = id; m.type = "button"; m.className = "toolbarButton labeled";
        m.innerHTML = "<span>" + text + "</span>";
        m.addEventListener("click", () => {
          const a = app();
          if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
          fn();
        });
        return m;
      };
      const pin = mk("qsRfiMenuBtn", "RFI Pin (New RFI Here)", open);
      pin.title = TIP;
      const all = mk("qsRfiListBtn", "RFIs", list);
      all.title = "The job's RFIs; go to each one's sheet";
      const after = document.getElementById("qsBidPrepMenu") || document.getElementById("qsPdfMenu") || document.getElementById("secondaryPrint");
      if (after && sec.contains(after)) { after.after(pin); pin.after(all); } else { sec.insertBefore(all, sec.firstChild); sec.insertBefore(pin, all); }
    }
  }

  window.QSRfiPin = { place: startPlacing, form, list, close, stop: stopPlacing, placing: () => placing };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 80), 0)).catch((e) => console.error("rfi pin:", e));
  });
})();
