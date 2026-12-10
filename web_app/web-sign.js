// QuantiSheet on the web - Fill & Sign: sign and fill in a PDF with a
// finger (or a mouse or pen), as the desktop's Fill & Sign does.
//
// Fill & Sign on the toolbar (on a phone: on the bottom bar, after Save
// PDF, in the desktop's order Edit ... Fill & Sign ... Takeoff) opens its
// bar, with the desktop's tools in the desktop's order:
//   Signature, Initials  drawn once on a pad and kept in this browser on
//                        this device; a tap on the page puts it there
//   Fill Text            a tap where the text goes, then type
//   Check Mark           a tap on each box
//   Date                 today's date (as the desktop writes it, 05/31/2026)
//   Delete, Save PDF, Change Signature, Change Initials
// What was placed can be dragged; its round corner resizes it and its
// red x deletes it. The page still scrolls and zooms under a finger:
// only a tap places, and only what was placed takes a drag.
//
// These are drawn (handwritten-style) signatures, not certificate-based
// digital signatures. The page side (placing, dragging, saving into the
// PDF) is in web-edit.js; this file has the bar and the pad.
(function () {
  "use strict";
  const TOOLS = [["fs_signature", "Signature", "Put your signature on the page (draw it the first time)"],
                 ["fs_initials", "Initials", "Put your initials on the page (draw them the first time)"],
                 ["fs_text", "Fill Text", "Tap where the text goes, then type"],
                 ["fs_check", "Check Mark", "Tap each box to check it"],
                 ["fs_date", "Date", "Tap where today's date goes"]];
  const HINT = {
    fs: "Pick Signature, Initials, Fill Text, Check Mark or Date, then tap the page where it goes. " +
        "Drag it to move it; the round corner resizes it. Tap a text twice to change it.",
    fs_signature: "Tap where your signature goes.",
    fs_initials: "Tap where your initials go.",
    fs_text: "Tap where the text goes, then type. Tap the next box to fill it too.",
    fs_check: "Tap each box to check it.",
    fs_date: "Tap where today's date goes."
  };
  const KEY = { signature: "qsSign:signature", initials: "qsSign:initials" };
  const memory = {};                    // when this browser keeps nothing (private mode)
  let app = null, bar = null, btn = null, signing = false, wasEditing = false;

  // ---- the signature, kept in this browser on this device --------------
  // {w, h, strokes: [[[x, y], ...], ...]}: the longer side is 1, y down
  // (the desktop's own form, so one could be carried across)
  function saved(kind) {
    try {
      const v = localStorage.getItem(KEY[kind]);
      if (v) return JSON.parse(v);
    } catch (e) { /* private mode, or not JSON */ }
    return memory[kind] || null;
  }

  function keep(kind, data) {
    memory[kind] = data;
    try { localStorage.setItem(KEY[kind], JSON.stringify(data)); } catch (e) { /* private mode */ }
  }

  function normalised(strokes) {
    const pts = strokes.flat();
    if (pts.length < 2) return null;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const x0 = Math.min(...xs), y0 = Math.min(...ys);
    const w = Math.max(1, Math.max(...xs) - x0), h = Math.max(1, Math.max(...ys) - y0);
    const s = Math.max(w, h);
    const r = (n) => Math.round(n * 10000) / 10000;
    return { w: r(w / s), h: r(h / s),
             strokes: strokes.filter((st) => st.length)
               .map((st) => st.map((p) => [r((p[0] - x0) / s), r((p[1] - y0) / s)])) };
  }

  // ---- the pad: draw it with a finger -----------------------------------
  function pad(kind) {
    return new Promise((resolve) => {
      const wrap = document.createElement("div");
      wrap.id = "qsSignPad";
      wrap.innerHTML =
        "<div class='box' role='dialog' aria-label='Draw your " + kind + "'>" +
        "<div class='title'>Draw your " + kind + "</div>" +
        "<div class='tip'>Draw with your finger (or a mouse or pen). It's kept in this browser " +
        "on this device, so you can use it again.</div>" +
        "<canvas></canvas>" +
        "<div class='row'><button type='button' data-a='clear'>Clear</button>" +
        "<button type='button' data-a='cancel'>Cancel</button>" +
        "<button type='button' data-a='save' class='go'>Save</button></div></div>";
      document.body.appendChild(wrap);
      const canvas = wrap.querySelector("canvas");
      const ctx = canvas.getContext("2d");
      const strokes = [];
      let cur = null;
      const size = () => {
        const r = canvas.getBoundingClientRect(), d = window.devicePixelRatio || 1;
        canvas.width = Math.round(r.width * d);
        canvas.height = Math.round(r.height * d);
        ctx.setTransform(d, 0, 0, d, 0, 0);
        paint();
      };
      function paint() {
        const r = canvas.getBoundingClientRect();
        ctx.clearRect(0, 0, r.width, r.height);
        ctx.strokeStyle = "#c8c8c8"; ctx.lineWidth = 1; ctx.setLineDash([5, 4]);
        ctx.beginPath(); ctx.moveTo(20, r.height * 0.75); ctx.lineTo(r.width - 20, r.height * 0.75); ctx.stroke();
        ctx.setLineDash([]);
        ctx.strokeStyle = "#0d1f78"; ctx.lineWidth = 2.5; ctx.lineCap = "round"; ctx.lineJoin = "round";
        for (const st of strokes) {
          ctx.beginPath();
          st.forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])));
          if (st.length === 1) ctx.lineTo(st[0][0] + 0.1, st[0][1]);
          ctx.stroke();
        }
      }
      const at = (e) => {
        const r = canvas.getBoundingClientRect();
        return [Math.round((e.clientX - r.left) * 10) / 10, Math.round((e.clientY - r.top) * 10) / 10];
      };
      canvas.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        canvas.setPointerCapture && canvas.setPointerCapture(e.pointerId);
        cur = [at(e)];
        strokes.push(cur);
        paint();
      });
      canvas.addEventListener("pointermove", (e) => {
        if (!cur) return;
        const list = e.getCoalescedEvents ? e.getCoalescedEvents() : [];
        for (const c of list.length ? list : [e]) cur.push(at(c));
        paint();
      });
      const end = () => { cur = null; };
      canvas.addEventListener("pointerup", end);
      canvas.addEventListener("pointercancel", end);
      const close = (v) => {
        window.removeEventListener("resize", size);
        wrap.remove();
        resolve(v);
      };
      wrap.addEventListener("click", (e) => {
        const a = e.target.getAttribute && e.target.getAttribute("data-a");
        if (e.target === wrap || a === "cancel") return close(null);
        if (a === "clear") { strokes.length = 0; paint(); }
        if (a === "save") {
          const data = normalised(strokes);
          if (!data) { wrap.querySelector(".tip").textContent = "Draw your " + kind + " first."; return; }
          keep(kind, data);
          close(data);
        }
      });
      wrap.addEventListener("keydown", (e) => { if (e.key === "Escape") close(null); });
      window.addEventListener("resize", size);
      requestAnimationFrame(size);
    });
  }

  // ---- the bar ------------------------------------------------------------
  function css() {
    const s = document.createElement("style");
    s.id = "qsSignCss";
    s.textContent =
      "#qsSignBar{display:none;position:fixed;left:0;right:0;top:var(--qsSignTop,32px);z-index:100002;" +
      "flex-direction:column;gap:2px;padding:4px 6px;background:#f6f8f7;border-bottom:1px solid #c9d3d1;" +
      "font:13px system-ui,sans-serif;color:#1d2b29;box-sizing:border-box}" +
      "body.qsSigning #qsSignBar{display:flex}" +
      "#qsSignBar .tools{display:flex;flex-wrap:wrap;gap:4px;align-items:center}" +
      "#qsSignBar button{height:28px;padding:0 9px;border:1px solid #9fb3b0;border-radius:4px;background:#fff;" +
      "color:#1d2b29;font:600 13px system-ui,sans-serif;cursor:pointer;white-space:nowrap;flex:none}" +
      "#qsSignBar button.on,#qsSignBar #qsSignDone{background:#0e6a60;color:#fff;border-color:#0e6a60}" +
      "#qsSignBar .qsSep{width:1px;height:22px;background:#c9d3d1;margin:0 2px;flex:none}" +
      "#qsSignNote{color:#4d5f5c;font-size:12px;padding:0 2px}#qsSignNote:empty{display:none}" +
      "#qsWebSign[aria-pressed=true]{background:#0e6a60!important;color:#fff!important}" +
      "@media (min-width:700px){body.qsSigning #viewerContainer,body.qsSigning #sidebarContainer" +
      "{top:var(--qsSignB,72px)!important}body.qsSigning #qsTakeoffPanel{top:var(--qsSignB,72px)!important}}" +
      // a mid-size window: the toolbar has no room to spare (the PDF.js
      // tools would be pushed off the right edge), so the button says
      // "Sign", and up to 1099 px the download button steps aside too (Save
      // PDF downloads; it is still in the >> menu), as web-qs.js does under 960
      "@media (min-width:700px) and (max-width:1099px){#qsWebSign{font-size:0!important}" +
      "#qsWebSign::after{content:'Sign';font-size:13px}" +
      "#qsWebSign{padding:0 6px!important;margin:0 1px!important}#downloadButton{display:none!important}}" +
      "@media (min-width:700px) and (max-width:959px){#qsWebOpen,#qsWebEdit,#qsWebSavePdf,#qsTakeoffBtn" +
      "{padding:0 5px!important}}" +
      "@media (min-width:700px) and (max-width:759px){#qsWebOpen,#qsWebEdit,#qsWebSavePdf,#qsWebSign,#qsTakeoffBtn" +
      "{padding:0 3px!important;margin:0!important}}" +
      "@media (pointer:coarse){#qsSignBar button{height:44px;padding:0 12px;font-size:15px;border-radius:8px}}" +
      // a phone: a sheet along the bottom in the bottom bar's place, the
      // hint on top and the tools in one row that scrolls sideways
      "@media (max-width:699px){#qsSignBar{top:auto;bottom:0;z-index:100003;border-top:1px solid #c9d3d1;" +
      "border-bottom:0;padding:6px 0 calc(6px + env(safe-area-inset-bottom));gap:6px;" +
      "box-shadow:0 -2px 10px rgba(0,0,0,.08)}" +
      "#qsSignBar .tools{flex-wrap:nowrap;overflow-x:auto;overflow-y:hidden;-webkit-overflow-scrolling:touch;" +
      "gap:6px;padding:0 8px}" +
      "#qsSignBar button{height:44px;min-width:44px;padding:0 12px;font-size:15px;border-radius:8px}" +
      "#qsSignBar .qsSep{height:28px}#qsSignNote{padding:0 12px;font-size:13px}}" +
      // the pad
      "#qsSignPad{position:fixed;inset:0;z-index:200001;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsSignPad .box{background:#fff;border-radius:10px;width:min(640px,96vw);padding:14px;box-sizing:border-box;" +
      "font:14px system-ui,sans-serif;color:#1d2b29;display:flex;flex-direction:column;gap:10px}" +
      "#qsSignPad .title{font:700 17px system-ui,sans-serif;color:#0e6a60}" +
      "#qsSignPad .tip{color:#4d5f5c;font-size:13px}" +
      "#qsSignPad canvas{width:100%;height:min(220px,34vh);border:1px solid #c9d3d1;border-radius:6px;" +
      "background:#fff;touch-action:none;cursor:crosshair;-webkit-user-select:none;user-select:none}" +
      "#qsSignPad .row{display:flex;gap:8px}" +
      "#qsSignPad .row button{flex:1;height:44px;border:1px solid #0e6a60;border-radius:8px;background:#fff;" +
      "color:#0e6a60;font:600 16px system-ui,sans-serif;cursor:pointer}" +
      "#qsSignPad .row button.go{background:#0e6a60;color:#fff}" +
      "@media (max-width:699px){#qsSignPad{align-items:flex-end}#qsSignPad .box{width:100vw;border-radius:14px 14px 0 0;" +
      "padding-bottom:calc(14px + env(safe-area-inset-bottom))}}";
    document.head.appendChild(s);
  }

  function button(id, text, title, click) {
    const b = document.createElement("button");
    b.type = "button";
    if (id) b.id = id;
    b.textContent = text;
    b.title = title;
    b.addEventListener("click", click);
    return b;
  }

  function sep() {
    const s = document.createElement("span");
    s.className = "qsSep";
    return s;
  }

  function makeBar() {
    bar = document.createElement("div");
    bar.id = "qsSignBar";
    bar.setAttribute("role", "toolbar");
    bar.setAttribute("aria-label", "Fill & Sign");
    const note = document.createElement("div");
    note.id = "qsSignNote";
    const row = document.createElement("div");
    row.className = "tools";
    row.append(button("qsSignDone", "Done", "Stop Fill & Sign", () => leave(true)), sep());
    for (const [id, label, tip] of TOOLS) {
      const b = button(null, label, tip, () => pick(id));
      b.dataset.fs = id;
      row.appendChild(b);
    }
    row.append(sep(),
               button("qsSignDelete", "Delete", "Delete what is picked", del),
               button("qsSignUndo", "Undo", "Undo the last thing placed, moved or deleted",
                      () => window.QSEdit && window.QSEdit.undo()),
               button("qsSignRedo", "Redo", "Redo what was undone",
                      () => window.QSEdit && window.QSEdit.redo()),
               button("qsSignSave", "Save PDF", "Download the PDF signed and filled in",
                      () => { const s = document.getElementById("qsWebSavePdf"); if (s) s.click(); }),
               sep(),
               button("qsSignChange", "Change Signature", "Draw your signature again",
                      () => change("signature")),
               button("qsSignChangeInitials", "Change Initials", "Draw your initials again",
                      () => change("initials")));
    bar.append(note, row);
    document.body.appendChild(bar);
    // the bar sits under the toolbar on a wider screen; the page under it
    const fit = () => {
      const tb = document.getElementById("toolbarContainer");
      const top = tb ? Math.round(tb.getBoundingClientRect().bottom) || 32 : 32;
      const root = document.documentElement.style;
      root.setProperty("--qsSignTop", top + "px");
      root.setProperty("--qsSignB", (top + bar.offsetHeight) + "px");
    };
    new ResizeObserver(fit).observe(bar);
    window.addEventListener("resize", fit);
  }

  function say(t) {
    const n = document.getElementById("qsSignNote");
    if (n) n.textContent = t || "";
  }

  // a tool picked (picked again: put down); a signature not drawn yet
  // is drawn first
  async function pick(t) {
    const E = window.QSEdit;
    if (!E) return;
    if (E.tool() === t) return E.setTool("fs", true);
    if (t === "fs_signature" || t === "fs_initials") {
      const kind = t === "fs_signature" ? "signature" : "initials";
      if (!saved(kind) && !(await pad(kind))) return;
    }
    if (signing) E.setTool(t, true);
  }

  async function change(kind) {
    const d = await pad(kind);
    if (d) say("Saved. New " + (kind === "signature" ? "signatures" : "initials") +
               " use it; what is already on the page stays as it is.");
  }

  function del() {
    const E = window.QSEdit;
    if (!E || !E.picked()) return say("Tap what you placed first, then Delete.");
    E.deleteSel();
  }

  function shown(tool) {
    for (const b of bar.querySelectorAll("[data-fs]")) b.classList.toggle("on", b.dataset.fs === tool);
    say(HINT[tool] || "");
  }

  // ---- on and off ---------------------------------------------------------
  function enter() {
    if (signing) return;
    if (!app.pdfDocument) {
      if (window.QSWeb) window.QSWeb.tell("Open a PDF first to fill and sign it.");
      const o = document.getElementById("fileInput");
      if (o) o.click();
      return;
    }
    // Edit's bar steps aside (and comes back on Done if it was on)
    wasEditing = document.body.classList.contains("qsEditing");
    if (wasEditing) clickEdit();
    signing = true;
    document.body.classList.add("qsSigning");
    btn.setAttribute("aria-pressed", "true");
    const t = window.QSTakeoff;
    if (t && typeof t.stop === "function") t.stop();
    window.QSEdit.setTool("fs");
    window.dispatchEvent(new Event("resize"));
  }

  function leave(restore) {
    if (!signing) return;
    signing = false;
    document.body.classList.remove("qsSigning");
    btn.setAttribute("aria-pressed", "false");
    const E = window.QSEdit;
    if (E && /^fs/.test(E.tool() || "")) E.setTool(null);
    if (restore && wasEditing && !document.body.classList.contains("qsEditing")) clickEdit();
    wasEditing = false;
    window.dispatchEvent(new Event("resize"));
  }

  function clickEdit() {
    const e = document.getElementById("qsWebEdit");
    if (e) e.click();
  }

  function start() {
    app = window.PDFViewerApplication;
    if (!window.QSEdit) return;
    css();
    makeBar();
    btn = button("qsWebSign", "Fill & Sign", "Sign and fill in the PDF: signature, initials, " +
                 "text, check marks and the date", () => (signing ? leave(true) : enter()));
    btn.setAttribute("aria-pressed", "false");
    btn.style.cssText = "margin:0 2px;padding:0 10px;height:28px;border:1px solid #0e6a60;" +
      "border-radius:4px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif;" +
      "cursor:pointer;white-space:nowrap";
    // after Save PDF (the desktop's order: Edit ... Fill & Sign ... Takeoff)
    const save = document.getElementById("qsWebSavePdf");
    const right = document.getElementById("toolbarViewerRight");
    if (save) save.after(btn);
    else if (right) right.insertBefore(btn, right.firstChild);
    document.addEventListener("qsedittool", (e) => {
      const tool = e.detail && e.detail.tool;
      // another tool took over (Edit's, PDF.js's): Fill & Sign is done
      if (signing && !/^fs/.test(tool || "")) return leave(false);
      if (signing) shown(tool);
    });
    // Edit or Takeoff pressed while signing: theirs now
    new MutationObserver(() => {
      if (signing && document.body.classList.contains("qsEditing")) leave(false);
    }).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    document.addEventListener("click", (e) => {
      if (signing && e.target.closest && e.target.closest("#qsTakeoffBtn")) leave(false);
    }, true);
    app.eventBus.on("documentloaded", () => {
      if (!(window.QSEdit && window.QSEdit.reloading)) leave(false);
    });
  }

  if (typeof module !== "undefined" && typeof window === "undefined") {     // the tests
    module.exports = { normalised };
    return;
  }
  window.QSSign = { get: (kind) => Promise.resolve(saved(kind) || pad(kind)), saved, normalised };
  document.addEventListener("webviewerloaded", () => {
    // after web-qs.js has put Save PDF on the toolbar
    window.PDFViewerApplication.initializedPromise.then(() => null).then(start)
      .catch((e) => console.error("sign:", e));
  });
})();
