// QuantiSheet on the web - Drawing Color (Dec 23), as the desktop's View >
// Drawing Color: the drawing shown in Full Color, Grey or Faded Grey, so
// takeoff and markup colours stand out on a colourful set (colour-coded MEP
// sheets, renderings, aerial photos). On a computer, an iPad, an iPhone and
// Android.
//
//   Where: the >> menu (computer and iPad) and the phone's More tools
//   sheet. Kept on this device (localStorage qsTone).
//
// Only the screen changes: a CSS filter on PDF.js's page canvas. The
// takeoff (its own layer over the page) and the markups being drawn keep
// their colours; Save PDF, Save Job, printing and every tool see the
// drawing as it is. Markups already in the PDF are part of PDF.js's page
// picture, so they go grey with it (on the desktop they keep their colours).
(function () {
  "use strict";
  const KEY = "qsTone";
  const TONES = [["color", "Full Color"], ["grey", "Grey"], ["faded", "Faded Grey"]];
  const LABEL = "Drawing Color";
  const TIP = "Show the drawing in grey or faded grey so takeoff and markup colors stand out";

  function tone() {
    try { const v = localStorage.getItem(KEY); return TONES.some((t) => t[0] === v) ? v : "color"; } catch (e) { return "color"; }
  }
  function apply(t) {
    const r = document.documentElement;
    r.classList.toggle("qsToneGrey", t === "grey");
    r.classList.toggle("qsToneFaded", t === "faded");
    document.querySelectorAll(".qsToneSel").forEach((s) => { s.value = t; });
  }
  function set(t) {
    if (!TONES.some((x) => x[0] === t)) t = "color";
    try { localStorage.setItem(KEY, t); } catch (e) {}
    apply(t);
    document.dispatchEvent(new CustomEvent("qstone", { detail: { tone: t } }));
  }
  function css() {
    if (document.getElementById("qsToneCss")) return;
    const s = document.createElement("style");
    s.id = "qsToneCss";
    // faded: grey, then see-through over the white sheet (black lines
    // show about #8c8c8c, as on the desktop)
    s.textContent =
      ".qsToneGrey .page .canvasWrapper canvas{filter:grayscale(1)}" +
      ".qsToneFaded .page .canvasWrapper canvas{filter:grayscale(1) opacity(.45)}" +
      ".qsToneFaded .page .canvasWrapper{background:#fff}" +
      ".qsTonePick{display:flex;align-items:center;gap:8px;font:13px system-ui,-apple-system,'Segoe UI',sans-serif;padding:6px 10px;color:inherit}" +
      ".qsTonePick select{font:14px system-ui,sans-serif;border:1px solid #c9ccd3;border-radius:8px;padding:4px 6px;background:#fff;color:#16181d}" +
      "#qsToolSheet .qsTonePick{padding:12px 14px;border-top:1px solid rgba(0,0,0,.08)}";
    document.head.appendChild(s);
  }
  function picker(id) {
    const wrap = document.createElement("label");
    wrap.id = id; wrap.className = "qsTonePick"; wrap.title = TIP;
    const sp = document.createElement("span");
    sp.textContent = LABEL;
    const sel = document.createElement("select");
    sel.className = "qsToneSel";
    sel.setAttribute("aria-label", LABEL);
    for (const [v, n] of TONES) { const o = document.createElement("option"); o.value = v; o.textContent = n; sel.appendChild(o); }
    sel.value = tone();
    sel.addEventListener("change", () => set(sel.value));
    sel.addEventListener("click", (e) => e.stopPropagation());
    wrap.addEventListener("click", (e) => e.stopPropagation());
    wrap.append(sp, sel);
    return wrap;
  }
  function place() {
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsToneMenu")) sec.appendChild(picker("qsToneMenu"));
    const sheet = document.querySelector("#qsToolSheet .sheet");
    if (sheet && !document.getElementById("qsTonePhone")) sheet.appendChild(picker("qsTonePhone"));
  }

  window.QSTone = { tone, set };
  css();
  apply(tone());
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => {
      place();
      let n = 0;
      const tick = setInterval(() => { place(); if (++n > 40) clearInterval(tick); }, 250);
      new MutationObserver(place).observe(document.body, { childList: true });
    }).catch((e) => console.error("tone:", e));
  });
})();
