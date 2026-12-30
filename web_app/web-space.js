// More room for the drawing, and scrolling like a PDF reader (Dec 16)
// - the web version's share of the desktop's View > Screen
// Space. PDF.js already scrolls every page continuously, zooms at the
// cursor with Ctrl+wheel, scrolls sideways with Shift+wheel and takes
// PgUp/PgDn/Home/End; this file adds the rest:
//
//   * PDFs open at Fit Width with a mouse (phones already do);
//   * the side panel (pages / outline) starts closed on every screen;
//   * a thin scrollbar over the drawing (7 px, wider under the mouse),
//     the same in the side panel and the takeoff column; phones and
//     tablets keep their own overlay bars;
//   * "Page 4 / 72" floats over the drawing while it scrolls;
//   * hold Space and drag to pan (a mouse; fingers already pan);
//   * the toolbar's look: softer dividers and corners, one type scale;
//   * a mouse screen keeps eight words on the top row (Open, Edit, Save
//     PDF, Fill & Sign, Takeoff, Estimate, Service, Bid Tools) and puts
//     the rest under More (chief's buyer test, Dec 16: 20 buttons ran
//     the page sideways). iPads and phones have their own rows.
(function () {
  "use strict";
  // the top row's tools that go under More on a mouse screen
  const MORE = ["qsWebPdf", "qsWebMarkups", "qsWebBidPrep", "qsWebAsk", "qsWebAiApp", "qsWebBidBoard", "qsWebSync", "qsWebHome",
                "qsWebRfi", "qsWebCount", "qsWebChat", "qsWeb3D", "qsWebField", "qsWebSite",
                "qsWebTranslate", "qsWebCalc"];
  const DESK = "html body:not(.qsTablet):not(.qsPhone) #toolbarViewerRight ";
  function setUp() {
    const o = window.PDFViewerApplicationOptions;
    if (o) {
      // a mouse: Fit Width. Phones already open at the page's width (or
      // the zoom last used, web-phone.js) and a second default zoom
      // there lands late and changes the zoom under a finger
      if (window.matchMedia &&
          window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
        o.set("defaultZoomValue", "page-width");
      }
      o.set("sidebarViewOnLoad", 0);       // panels start closed
    }
    addStyle();
    const app = window.PDFViewerApplication;
    if (!app || !app.initializedPromise) return;
    app.initializedPromise.then(() => {
      pageTip(app);
      spacePan(app);
      mouseMore(app);
      thumbNames(app);
      moreMenu();
    }).catch((e) => console.error("web-space:", e));
  }

  // ---- the look ------------------------------------------------------------------
  function addStyle() {
    const css = document.createElement("style");
    css.id = "qsSpaceStyle";
    css.textContent =
      // thin bars over the drawing and in the panels (a mouse; phones and
      // tablets draw their own overlay bars)
      "@media (hover: hover) and (pointer: fine){" +
      "#viewerContainer,#sidebarContent,#qsTakeoffPanel,.qsPanel{" +
      "scrollbar-width:thin;scrollbar-color:rgba(100,116,139,.55) transparent}" +
      "#viewerContainer::-webkit-scrollbar,#sidebarContent::-webkit-scrollbar," +
      "#qsTakeoffPanel::-webkit-scrollbar{width:7px;height:7px}" +
      "#viewerContainer:hover::-webkit-scrollbar{width:12px;height:12px}" +
      "#viewerContainer::-webkit-scrollbar-track,#sidebarContent::-webkit-scrollbar-track," +
      "#qsTakeoffPanel::-webkit-scrollbar-track{background:transparent}" +
      "#viewerContainer::-webkit-scrollbar-thumb,#sidebarContent::-webkit-scrollbar-thumb," +
      "#qsTakeoffPanel::-webkit-scrollbar-thumb{background:rgba(100,116,139,.55);" +
      "border-radius:6px;border:2px solid transparent;background-clip:padding-box}" +
      "#viewerContainer::-webkit-scrollbar-thumb:hover{background-color:rgba(71,85,105,.8)}" +
      "#viewerContainer::-webkit-scrollbar-corner{background:transparent}}" +
      // calmer chrome: soft dividers, small rounded corners
      ".toolbar #toolbarContainer{box-shadow:0 1px 0 rgba(15,23,42,.08)!important}" +
      ".toolbarButton,.dropdownToolbarButton{border-radius:6px!important}" +
      ".verticalToolbarSeparator{opacity:.45}" +
      // the side panel's view buttons as rounded tab buttons in a soft
      // track, as on the desktop's left-edge panel tabs; the open one is filled green
      // with a white icon and a soft shadow, like a macOS segmented control
      "#sidebarViewButtons{gap:4px;padding:3px;border-radius:10px;" +
      "background:rgba(120,128,140,.14);box-shadow:inset 0 0 0 1px rgba(120,128,140,.22)}" +
      "#sidebarViewButtons .toolbarButton{border-radius:7px!important;margin:0!important}" +
      "#sidebarViewButtons .toolbarButton:not(.toggled):hover{background:rgba(120,128,140,.22)!important}" +
      "#sidebarViewButtons .toolbarButton.toggled{background:#0e6a60!important;" +
      "box-shadow:0 1px 2px rgba(0,0,0,.25),0 1px 1px rgba(0,0,0,.12)}" +
      "#sidebarViewButtons .toolbarButton.toggled::before{background-color:#fff!important;opacity:1!important}" +
      "#qsPageTip{position:fixed;right:18px;bottom:64px;z-index:100004;" +
      "padding:5px 11px;border-radius:999px;font:500 12px/1.3 system-ui," +
      "-apple-system,'Segoe UI',sans-serif;color:#fff;" +
      "background:rgba(15,23,42,.72);pointer-events:none;opacity:0;" +
      "transition:opacity .18s ease}" +
      "#qsPageTip.on{opacity:1}" +
      "body.qsSpacePan #viewerContainer{cursor:grab}" +
      MORE.map((id) => DESK + "#" + id).join(",") + "{display:none!important}" +
      "#qsWebMore{display:none}" + DESK + "#qsWebMore{display:block}" +
      "#qsMoreMenu{position:fixed;z-index:100010;min-width:210px;padding:5px 0;background:#fff;" +
      "border:1px solid #d5dedc;border-radius:8px;box-shadow:0 8px 24px rgba(15,23,42,.16)}" +
      "#qsMoreMenu[hidden]{display:none}" +
      "#qsMoreMenu button{display:block;width:100%;text-align:left;padding:8px 16px;border:0;" +
      "background:none;font:14px system-ui,-apple-system,'Segoe UI',sans-serif;color:#1d2b29;cursor:pointer}" +
      "#qsMoreMenu button:hover,#qsMoreMenu button:focus{background:#e2f0ee;outline:none}" +
      "body.qsSpacePan.qsPanning #viewerContainer{cursor:grabbing}";
    document.head.appendChild(css);
  }

  // ---- "Page 4 / 72" while scrolling ----------------------------------------------
  function pageTip(app) {
    const box = document.getElementById("viewerContainer");
    if (!box) return;
    const tip = document.createElement("div");
    tip.id = "qsPageTip";
    tip.setAttribute("aria-hidden", "true");
    document.body.appendChild(tip);
    let timer = null;
    const show = () => {
      const n = app.pagesCount || 0;
      if (n < 2) return;
      tip.textContent = "Page " + app.page + " / " + n;
      tip.classList.add("on");
      clearTimeout(timer);
      timer = setTimeout(() => tip.classList.remove("on"), 900);
    };
    // the viewer works out the page on its own scroll handler: read it
    // a frame later
    box.addEventListener("scroll", () => requestAnimationFrame(show),
                         { passive: true });
    app.eventBus.on("pagechanging", show);
  }

  // ---- hold Space and drag to pan -------------------------------------------------------
  function typing(el) {
    if (!el) return false;
    const t = (el.tagName || "").toLowerCase();
    return t === "input" || t === "textarea" || t === "select" ||
      el.isContentEditable;
  }

  function spacePan(app) {
    const box = document.getElementById("viewerContainer");
    if (!box) return;
    let held = false, drag = null, used = false;
    document.addEventListener("keydown", (e) => {
      if (e.code !== "Space" || e.ctrlKey || e.metaKey || e.altKey ||
          e.shiftKey ||
          typing(document.activeElement) || !app.pdfDocument) return;
      e.preventDefault();                  // not a page-down jump
      if (e.repeat) return;
      held = true;
      used = false;
      document.body.classList.add("qsSpacePan");
    }, true);
    document.addEventListener("keyup", (e) => {
      if (e.code !== "Space" || !held) return;
      held = false;
      drag = null;
      document.body.classList.remove("qsSpacePan", "qsPanning");
      if (!used) {                         // a tap: one screen down, as before
        box.scrollBy({ top: box.clientHeight * 0.9, behavior: "smooth" });
      }
    }, true);
    box.addEventListener("pointerdown", (e) => {
      if (!held || e.button !== 0) return;
      drag = { x: e.clientX, y: e.clientY, l: box.scrollLeft, t: box.scrollTop };
      used = true;
      document.body.classList.add("qsPanning");
      e.preventDefault();
      e.stopPropagation();                 // no markup drawn under it
    }, true);
    window.addEventListener("pointermove", (e) => {
      if (!drag) return;
      box.scrollLeft = drag.l - (e.clientX - drag.x);
      box.scrollTop = drag.t - (e.clientY - drag.y);
    }, true);
    window.addEventListener("pointerup", () => {
      if (!drag) return;
      drag = null;
      document.body.classList.remove("qsPanning");
    }, true);
  }

  // ---- the mouse as in takeoff programs (Dec 16, a buyer's test) -------------------
  // the middle button drags the drawing; "Mouse wheel zooms" (Command
  // Search, kept in this browser) zooms at the pointer without Ctrl -
  // Shift+wheel still scrolls sideways, Ctrl+wheel still zooms
  const WHEEL_KEY = "qs-wheel-zooms";
  function wheelZooms() {
    try { return localStorage.getItem(WHEEL_KEY) === "1"; } catch (e) { return false; }
  }
  function setWheelZooms(on) {
    try { localStorage.setItem(WHEEL_KEY, on ? "1" : "0"); } catch (e) { /* private mode */ }
    return on;
  }

  function mouseMore(app) {
    const box = document.getElementById("viewerContainer");
    if (!box) return;
    let drag = null;
    box.addEventListener("pointerdown", (e) => {
      if (e.button !== 1 || e.pointerType !== "mouse") return;
      drag = { x: e.clientX, y: e.clientY, l: box.scrollLeft, t: box.scrollTop };
      document.body.classList.add("qsSpacePan", "qsPanning");
      e.preventDefault();                  // no autoscroll arrows
      e.stopPropagation();
    }, true);
    box.addEventListener("mousedown", (e) => { if (e.button === 1) e.preventDefault(); }, true);
    window.addEventListener("pointermove", (e) => {
      if (!drag) return;
      box.scrollLeft = drag.l - (e.clientX - drag.x);
      box.scrollTop = drag.t - (e.clientY - drag.y);
    }, true);
    window.addEventListener("pointerup", (e) => {
      if (!drag || e.button !== 1) return;
      drag = null;
      document.body.classList.remove("qsSpacePan", "qsPanning");
    }, true);
    box.addEventListener("wheel", (e) => {
      if (!wheelZooms() || e.ctrlKey || e.metaKey || e.shiftKey || !app.pdfDocument ||
          !app.updateZoom || Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;
      e.preventDefault();
      e.stopPropagation();
      app.updateZoom(e.deltaY < 0 ? 1 : -1, null, [e.clientX, e.clientY]);
    }, { capture: true, passive: false });
  }

  // ---- sheet names under the page thumbnails (Dec 16, a buyer's test) -----------
  // the sheet number from the title block: a word such as A-101, E2.1 or
  // M-201A in the page's lower right corner, the biggest one there
  const SHEET = /^[A-Z]{1,3}[-.]?\d{1,3}(?:\.\d{1,2})?[A-Z]?$/;
  function sheetOf(items, view) {
    const [x0, y0, x1, y1] = view;
    const w = x1 - x0, h = y1 - y0;
    let best = null;
    for (const it of items) {
      // the number alone, or the first word of its line ("A-101 FLOOR PLAN")
      const t = (String(it.str || "").trim().split(/\s+/).find((w) => SHEET.test(w) && /\d/.test(w))) || "";
      if (!t) continue;
      const x = it.transform[4], y = it.transform[5];
      const size = Math.hypot(it.transform[2], it.transform[3]);
      const right = (x - x0) / w, low = (y - y0) / h;        // PDF y is up
      if (right < 0.55 || low > 0.4) continue;
      const score = size * 4 + right * 10 - low * 10;
      if (!best || score > best.score) best = { t, score };
    }
    return best ? best.t : "";
  }
  function sheetName(items, view) { return sheetOf(items, view); }

  function thumbNames(app) {
    const names = new Map();
    const css = document.createElement("style");
    css.textContent = ".qsThumbName{font:600 11px/1.3 system-ui,-apple-system,'Segoe UI',sans-serif;" +
      "color:#334155;text-align:center;margin:2px 0 6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}";
    document.head.appendChild(css);
    const put = (n) => {
      const name = names.get(n);
      const th = document.querySelector("#thumbnailView .thumbnail[data-page-number='" + n + "']");
      if (!th || !name) return;
      const a = th.parentElement;
      let lab = a.querySelector(".qsThumbName");
      if (!lab) { lab = document.createElement("div"); lab.className = "qsThumbName"; a.appendChild(lab); }
      lab.textContent = name;
    };
    app.eventBus.on("documentloaded", () => names.clear());
    // a thumbnail copied from a page already drawn fires no event of its
    // own: every thumbnail the panel shows is named as it appears
    const want = async (n) => {
      if (!names.has(n)) {
        names.set(n, "");
        try {
          const page = await app.pdfDocument.getPage(n);
          const tc = await page.getTextContent();
          names.set(n, sheetOf(tc.items, page.view));
        } catch (x) { /* no text: no name */ }
      }
      put(n);
    };
    const scan = () => {
      if (!app.pdfDocument) return;
      for (const th of document.querySelectorAll("#thumbnailView .thumbnail[data-page-number]")) {
        const a = th.parentElement;
        if (a && !a.querySelector(".qsThumbName")) want(Number(th.getAttribute("data-page-number")));
      }
    };
    let queued = false;
    const later = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; scan(); }); } };
    const view = document.getElementById("thumbnailView");
    if (view && typeof MutationObserver !== "undefined") {
      new MutationObserver(later).observe(view, { childList: true, subtree: true });
    }
    app.eventBus.on("thumbnailrendered", later);
  }

  // ---- More: the top row's other tools, on a mouse screen ----------------------------
  function moreMenu(tries) {
    if (document.getElementById("qsWebMore")) return;
    const bid = document.getElementById("qsWebBid");
    // Bid Tools comes onto the row a moment after the viewer starts
    if (!bid) { if ((tries || 0) < 50) setTimeout(() => moreMenu((tries || 0) + 1), 200); return; }
    const btn = document.createElement("button");
    btn.id = "qsWebMore";
    btn.type = "button";
    btn.textContent = "More \u25BE";
    btn.title = "More tools: PDF Tools, Bid Prep, Ask the Project, Bid Board, Sync and the rest";
    btn.setAttribute("aria-haspopup", "menu");
    btn.setAttribute("aria-expanded", "false");
    btn.className = bid.className;
    btn.style.cssText = bid.style.cssText;
    const right = document.getElementById("toolbarViewerRight");
    // beside Bid Tools on the website's row (a phone keeps Bid Tools in
    // its own tool sheet and More stays out of it); put back there each
    // time the iPad or phone layout hands the row back
    const place = () => {
      const b = document.getElementById("qsWebBid");
      if (b && right && b.parentNode === right) { if (b.nextSibling !== btn) b.after(btn); }
      else if (right && btn.parentNode !== right) right.appendChild(btn);
    };
    place();
    if (right && typeof MutationObserver !== "undefined") {
      new MutationObserver(place).observe(right, { childList: true });
    }
    const menu = document.createElement("div");
    menu.id = "qsMoreMenu";
    menu.setAttribute("role", "menu");
    menu.hidden = true;
    document.body.appendChild(menu);
    const close = () => { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); };
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (!menu.hidden) return close();
      menu.textContent = "";
      for (const b of moreButtons()) {
        const item = document.createElement("button");
        item.type = "button";
        item.setAttribute("role", "menuitem");
        item.textContent = b.textContent.trim();
        item.title = b.title || "";
        item.addEventListener("click", () => { close(); b.click(); });
        menu.appendChild(item);
      }
      const r = btn.getBoundingClientRect();
      menu.style.top = Math.round(r.bottom + 4) + "px";
      menu.style.left = Math.round(Math.min(r.left, window.innerWidth - 230)) + "px";
      menu.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      const first = menu.querySelector("button");
      if (first) first.focus();
    });
    document.addEventListener("click", (e) => {
      if (!menu.hidden && !menu.contains(e.target)) close();
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) close(); });
    window.addEventListener("resize", close);
  }

  // the tools under More, in the order they sit on the row; one turned
  // off (Count Symbol until a drawing has symbols) stays off here too
  function moreButtons() {
    const out = [];
    for (const id of MORE) {
      const b = document.getElementById(id);
      if (b && !b.hidden && b.style.display !== "none" && b.textContent.trim()) out.push(b);
    }
    return out;
  }

  window.QSSpace = { ready: true, moreButtons, wheelZooms, setWheelZooms, sheetName };
  // with the viewer's own start (as web-qs.js), so the options count
  document.addEventListener("webviewerloaded", setUp);
})();
