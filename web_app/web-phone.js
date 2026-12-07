// QuantiSheet on the web - the phone layout (a screen under 700 px wide).
//
// The same tools as the website, with the same names and in the same
// order, laid out for fingers:
//   * a 44 px bar on top: thumbnails, find, previous, page, next, Fit, More
//   * a bar along the bottom: Open, Edit, Save PDF, Fill & Sign, Takeoff,
//     Estimate, Service, Bid Tools, Calculators, four to a row (three to a
//     row when all nine are there, so no row holds one button), all in view
//   * zoom out / in buttons on the page's lower right (and pinch, and a
//     double tap)
//   * Edit on: the edit bar takes the bottom bar's place (Done, Select,
//     Text, White-out, Redact, the shapes, Draw, Highlight, Image, Delete,
//     Save Job, Save PDF, Pages), and the picked tool's options (font,
//     size, colour; or PDF.js's colour and thickness) sit in one strip
//     just above it, never over the tools
//   * More: the rest (zoom, print, pages, rotate...) in a sheet from the
//     bottom, in place of PDF.js's own >> menu
//   * thumbnails fill the screen and close when a page is picked
//   * the page opens at the zoom it was left at on this phone (else the
//     page's width); a double tap zooms in and back
//
// Nothing here runs on a wider screen: the buttons are moved into the
// phone's bars, and put back where they were when the screen is wider
// again (a phone turned on its side).
(function () {
  "use strict";
  const PHONE = "(max-width: 699px)";
  // the bottom bar, in the website's toolbar order
  const VIEW = ["qsWebOpen", "qsWebEdit", "qsWebSavePdf", "qsWebSign", "qsTakeoffBtn",
                "qsWebEstimate", "qsWebService", "qsWebBid", "qsWebCalc"];
  // PDF.js's own tools that the edit bar carries (its Text is QuantiSheet's)
  const PDFJS = [["editorInkButton", "Draw", 15, "editorInkParamsToolbar",
                  "Draw with a finger"],
                 ["editorHighlightButton", "Highlight", 9,
                  "editorHighlightParamsToolbar", "Highlight words or draw a highlight"],
                 ["editorStampButton", "Image", 13, "editorStampParamsToolbar",
                  "Add a picture"]];
  let app = null, on = false, moved = [], bottom = null, strip = null,
    more = null, sheet = null, fitBtn = null, mode = 0;

  // ---- looks -----------------------------------------------------------
  function css() {
    const s = document.createElement("style");
    s.id = "qsPhoneCss";
    const B = "html body.qsPhone ";
    s.textContent =
      // the top bar: 44 px, every button 44 x 44
      B + "{--toolbar-height:44px;--toolbar-vertical-padding:0px;--qsTopH:calc(44px + env(safe-area-inset-top))}" +
      // under an iPhone's status bar or notch the bar pads itself
      B + "#toolbarContainer{height:var(--qsTopH)!important;padding-top:env(safe-area-inset-top)!important;" +
      "box-sizing:border-box}" +
      B + "#toolbarViewerMiddle," + B + "#toolbarViewerRight," +
      B + "#editorModeButtons," + B + "#editorModeSeparator{display:none!important}" +
      B + "#toolbarViewer{flex-wrap:nowrap!important;height:100%!important}" +
      B + "#toolbarViewerLeft{flex:1 1 auto!important;min-width:0;gap:0}" +
      B + "#toolbarViewerLeft .hiddenSmallView{display:flex!important}" +
      B + "#previous," + B + "#next{display:flex!important}" +
      B + "#toolbarContainer .toolbarButton{height:44px;min-width:44px}" +
      B + "#pageNumber{height:34px;width:46px;font-size:16px;text-align:center}" +
      B + "#numPages{font-size:14px;white-space:nowrap}" +
      B + "#qsFitBtn," + B + "#qsMoreBtn{height:44px;min-width:44px;padding:0 8px;" +
      "border:0;background:none;color:#0e6a60;font:600 15px system-ui,sans-serif;cursor:pointer}" +
      B + "#qsFitBtn{margin-left:auto}" +
      B + "#qsMoreBtn{font-size:22px;line-height:1;letter-spacing:1px}" +
      // the page between the bars (and above the takeoff strip, when open)
      B + "#viewerContainer{top:var(--qsTopH)!important;bottom:var(--qsViewB,56px)!important}" +
      B + "#sidebarContainer{top:var(--qsTopH)!important;bottom:var(--qsBotH,56px)!important;" +
      "--sidebar-width:100vw;z-index:100002}" +
      B + "#sidebarContent{inset-block:44px 0}" +
      B + "#thumbnailView{display:flex;flex-wrap:wrap;justify-content:center;gap:4px}" +
      B + "#toolbarSidebar{height:44px}" +
      B + "#toolbarSidebar .toolbarButton{height:44px;min-width:44px}" +
      // the bottom bar (and the edit bar in its place while editing)
      "#qsBottomBar{display:none}" +
      B + "#qsBottomBar{display:flex}" +
      B + "#qsBottomBar," + B + "#qsEditBar{position:fixed!important;left:0;right:0;" +
      "top:auto!important;bottom:0;z-index:100003;box-sizing:border-box;" +
      "flex-wrap:nowrap!important;align-items:center;gap:6px!important;" +
      "min-height:56px;padding:6px 8px calc(6px + env(safe-area-inset-bottom))!important;" +
      "overflow-x:auto;overflow-y:hidden;-webkit-overflow-scrolling:touch;" +
      "background:#f6f8f7;border-top:1px solid #c9d3d1;border-bottom:0!important;" +
      "-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 18px),transparent);" +
      "mask-image:linear-gradient(90deg,#000 calc(100% - 18px),transparent)}" +
      B + "#qsBottomBar.end," + B + "#qsEditBar.end{-webkit-mask-image:none;mask-image:none}" +
      B + "#qsBottomBar>*{flex:none}" +
      B + "#qsBottomBar>button," + B + "#qsEditBar button{height:44px!important;min-width:44px;" +
      "margin:0!important;padding:0 12px!important;font:600 15px system-ui,sans-serif!important;" +
      "border-radius:8px!important;white-space:nowrap;flex:none}" +
      B + "#qsEditBar button[data-edit=rect]," + B + "#qsEditBar button[data-edit=ellipse]," +
      B + "#qsEditBar button[data-edit=line]," + B + "#qsEditBar button[data-edit=arrow]" +
      "{padding:0!important;width:44px;font-size:20px!important}" +
      B + "#qsEditBar .qsSep{flex:none;height:28px}" +
      // the edit bar: all its tools on screen at once, no sideways scroll
      "html body.qsPhone.qsEditing #qsEditBar{display:grid!important;" +
      "grid-template-columns:repeat(auto-fill,minmax(56px,1fr));gap:4px!important;overflow:visible;" +
      "-webkit-mask-image:none;mask-image:none}" +
      B + "#qsEditBar .qsSep{display:none}" +
      "html body.qsPhone #qsEditBar button{width:100%;padding:0 1px!important;font-size:12px!important;" +
      "white-space:normal!important;line-height:1.1;word-break:normal;" +
      "overflow:hidden;text-overflow:ellipsis}" +
      "html body.qsPhone #qsEditBar button[data-edit]:is([data-edit=rect],[data-edit=ellipse],[data-edit=line],[data-edit=arrow])" +
      "{width:100%;font-size:20px!important}" +
      B + "#qsEditBar button.qsPj.on{background:#0e6a60;color:#fff;border-color:#0e6a60}" +
      "#qsEditBar .qsPhoneOnly{display:none}" +
      B + "#qsEditBar .qsPhoneOnly{display:inline-block}" +
      B + "#qsEditBar #qsEditDone{background:#0e6a60!important;color:#fff!important;border-color:#0e6a60!important}" +
      // the buttons the website hides on a narrow screen are all here
      B + "#qsBottomBar #qsWebSavePdf," + B + "#qsBottomBar #qsWebEstimate," +
      B + "#qsBottomBar #qsWebService," + B + "#qsBottomBar #qsWebBid," +
      B + "#qsBottomBar #qsWebCalc{display:inline-block!important}" +
      "#qsWebCalc{display:none}" +
      "html body.qsPhone.qsEditing #qsBottomBar,html body.qsPhone.qsSigning #qsBottomBar{display:none}" +
      // every tool in view at once: four to a row (two rows when Estimate,
      // Service, Bid Tools and Calculators are in the build), no scrolling
      "html body.qsPhone:not(.qsEditing):not(.qsSigning) #qsBottomBar{display:grid!important;" +
      "grid-template-columns:repeat(4,minmax(0,1fr));gap:6px!important;overflow:visible;" +
      "-webkit-mask-image:none;mask-image:none}" +
      // nine tools (Fill & Sign with the estimating build): two rows, five
      // and four, in smaller type, so takeoff's strip still leaves room
      // for the page
      "html body.qsPhone:not(.qsEditing):not(.qsSigning) #qsBottomBar:has(>button:nth-of-type(9))" +
      "{grid-template-columns:repeat(5,minmax(0,1fr));gap:4px!important}" +
      "html body.qsPhone #qsBottomBar:has(>button:nth-of-type(9))>button{font-size:12px!important;" +
      "letter-spacing:-.2px;padding:0 1px!important}" +
      B + "#qsBottomBar>button{width:100%;padding:0 2px!important;font-size:14px!important;" +
      "overflow:hidden;text-overflow:ellipsis}" +
      "@media (max-width: 374px){" + B + "#qsBottomBar>button{font-size:13px!important}}" +
      // the takeoff strip's own buttons, boxes and lists: finger-sized
      B + "#qsTakeoffPanel button{min-height:44px!important;min-width:44px;font-size:15px!important;" +
      "padding:0 12px!important;margin:3px 4px 3px 0!important;box-sizing:border-box}" +
      B + "#qsTakeoffPanel select," + B + "#qsTakeoffPanel input:not([type=checkbox]):not([type=radio])" +
      "{min-height:44px!important;font-size:16px!important;box-sizing:border-box}" +
      B + "#qsTakeoffPanel input[type=checkbox]," + B + "#qsTakeoffPanel input[type=radio]" +
      "{width:24px;height:24px}" +
      // Estimate, Service and Bid Tools are on the bottom bar: not again
      // in the takeoff strip
      B + "#qsWebEstimate2," + B + "#qsWebService2," + B + "#qsWebBid2{display:none!important}" +
      // zoom out / in on the page's lower right, always in reach
      "#qsZoom{display:none}" +
      B + "#qsZoom{display:flex;flex-direction:column;gap:8px;position:fixed;right:10px;" +
      "bottom:calc(var(--qsViewB,56px) + 12px);z-index:99999}" +
      "html body.qsPhone.qsNoDoc #qsZoom{display:none}" +
      B + "#qsZoom button{width:44px;height:44px;border-radius:22px;border:1px solid #9fb3b0;" +
      "background:rgba(255,255,255,.92);color:#0e6a60;font:600 24px/1 system-ui,sans-serif;" +
      "box-shadow:0 1px 4px rgba(0,0,0,.25);padding:0;cursor:pointer}" +
      // the picked tool's options: one strip right above the bottom bar
      "#qsOptStrip{display:none}" +
      B + "#qsOptStrip.show{display:flex}" +
      B + "#qsOptStrip{position:fixed;left:0;right:0;bottom:var(--qsBotH,56px);z-index:100001;" +
      "box-sizing:border-box;min-height:48px;padding:4px 8px;gap:8px;align-items:center;" +
      "flex-wrap:wrap;background:#fff;border-top:1px solid #c9d3d1;" +
      "font:14px system-ui,sans-serif;color:#1d2b29}" +
      B + "#qsOptStrip select," + B + "#qsOptStrip input{height:44px!important;font-size:16px!important;" +
      "box-sizing:border-box}" +
      B + "#qsOptStrip input[type=number]{width:64px!important}" +
      B + "#qsOptStrip input[type=color]{width:52px;padding:2px}" +
      B + "#qsOptStrip #qsEditNote{flex-basis:100%;margin:0!important;font-size:13px!important}" +
      B + "#qsOptStrip #qsEditNote:empty{display:none}" +
      B + "#qsOptStrip .qsQsOpts{display:contents}" +
      B + "#qsOptStrip.pj .qsQsOpts{display:none}" +
      // PDF.js's own options (colour, thickness...), laid flat in the strip
      B + "#qsOptStrip .editorParamsToolbar{position:static!important;inset:auto!important;" +
      "transform:none!important;margin:0!important;box-shadow:none!important;border:0!important;" +
      "background:none!important;padding:0!important;width:auto!important;min-width:0!important}" +
      B + "#qsOptStrip .editorParamsToolbar.hidden{display:none!important}" +
      B + "#qsOptStrip .editorParamsToolbar::before," + B + "#qsOptStrip .editorParamsToolbar::after" +
      "{display:none!important}" +
      B + "#qsOptStrip .editorParamsToolbarContainer{display:flex;flex-wrap:wrap;gap:6px 14px;" +
      "align-items:center;padding:0!important;width:auto!important}" +
      B + "#qsOptStrip .editorParamsSetter{display:flex;align-items:center;gap:6px;margin:0!important;height:auto!important}" +
      B + "#qsOptStrip .editorParamsColor{width:44px;height:36px}" +
      B + "#qsOptStrip .editorParamsSlider{width:110px;height:36px}" +
      B + "#qsOptStrip .colorPicker .swatch{width:30px;height:30px}" +
      B + "#qsOptStrip .colorPicker button{min-width:44px;min-height:44px}" +
      B + "#qsOptStrip button{min-height:44px}" +
      // the takeoff strip sits on the bottom bar, not under it
      B + "#qsTakeoffPanel.qsLow{top:auto!important;bottom:calc(var(--qsBotH,56px) + var(--qsStripH,0px))!important;" +
      "height:38vh!important;z-index:100000}" +
      "#qsScaleRow{display:none}" +
      B + "#qsTakeoffPanel.qsLow #qsScaleRow{display:flex;order:-4;gap:6px;align-items:center;flex-wrap:wrap;" +
      "margin:0 0 4px}" +
      B + "#qsTakeoffPanel.qsLow #qsScaleRow select{flex:1 1 140px;max-width:none!important;min-height:44px;font-size:16px}" +
      B + "#qsTakeoffPanel.qsLow :is(#qsScaleNow,#qsSaid){order:-5;margin:0 0 2px!important}" +
      B + "#qsTakeoffPanel.qsLow #qsCal{order:-3}" +
      // the first screen: calm, no empty \"0 of 0\" bar over it
      "html body.qsPhone.qsNoDoc #toolbarContainer{visibility:hidden}" +
      B + "#qsWelcome{inset:0 0 var(--qsBotH,56px) 0!important}" +
      // messages sit above the bottom bar
      B + "#qsWebTell{bottom:calc(var(--qsBotH,56px) + var(--qsStripH,0px) + 10px)!important;" +
      "font-size:14px!important}" +
      // More: a sheet from the bottom
      "#qsMore{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.45);" +
      "display:flex;align-items:flex-end}" +
      "#qsMore[hidden]{display:none}" +
      "#qsMore .sheet{width:100%;max-height:80vh;overflow:auto;background:#fff;" +
      "border-radius:14px 14px 0 0;padding:8px 0 calc(8px + env(safe-area-inset-bottom));" +
      "font:16px system-ui,sans-serif;color:#1d2b29}" +
      "#qsMore .row{display:flex;gap:8px;padding:4px 12px 8px}" +
      "#qsMore .row button{flex:1;height:44px;border:1px solid #9fb3b0;border-radius:8px;" +
      "background:#fff;color:#0e6a60;font:600 16px system-ui,sans-serif}" +
      "#qsMore .item{display:block;width:100%;min-height:48px;padding:0 18px;text-align:left;" +
      "border:0;border-top:1px solid #eef2f1;background:none;color:#1d2b29;font:16px system-ui,sans-serif}" +
      "#qsMore .item:disabled{color:#a4b0ae}" +
      "#qsMore .head{padding:6px 18px 10px;font:600 13px system-ui,sans-serif;color:#4d5f5c}";
    document.head.appendChild(s);
  }

  function el(tag, id, text, title, click) {
    const b = document.createElement(tag);
    if (id) b.id = id;
    if (tag === "button") b.type = "button";
    if (text) b.textContent = text;
    if (title) b.title = title;
    if (click) b.addEventListener("click", click);
    return b;
  }

  // ---- moving the website's own buttons into the phone's bars -----------
  // (moved, not copied: each keeps its one click handler; put back on leave)
  function move(node, parent, before) {
    if (!node || node.parentNode === parent && (!before || node.nextSibling === before)) return;
    if (!moved.some((m) => m.node === node)) {
      moved.push({ node, parent: node.parentNode, next: node.nextSibling });
    }
    parent.insertBefore(node, before || null);
  }

  function putBack() {
    for (let i = moved.length - 1; i >= 0; i--) {
      const m = moved[i];
      if (!m.parent) continue;
      const next = m.next && m.next.parentNode === m.parent ? m.next : null;
      m.parent.insertBefore(m.node, next);
    }
    moved = [];
    // a button born in the phone's bar (Bid Tools goes beside Estimate,
    // wherever Estimate is) goes to the website's toolbar, in its order
    const right = document.getElementById("toolbarViewerRight");
    let prev = null;
    for (const id of VIEW) {
      const b = document.getElementById(id);
      if (!b) continue;
      if (right && b.parentNode === bottom && id !== "qsWebCalc") {
        if (prev && prev.parentNode === right) prev.after(b);
        else right.insertBefore(b, right.firstChild);
      }
      prev = b;
    }
  }

  // each of the bottom bar's buttons in its place, as each appears (the
  // Estimate, Service and Bid Tools buttons are added a moment later)
  function fillBottom() {
    if (!on) return;
    calcButton();
    let at = null;
    for (let i = VIEW.length - 1; i >= 0; i--) {
      const b = document.getElementById(VIEW[i]);
      if (!b) continue;
      if (b.parentNode !== bottom || b.nextSibling !== at) move(b, bottom, at);
      at = b;
    }
    edge(bottom);
  }

  // Calculators on the phone's bar (on a wider screen they are in
  // Estimate's window, as on the website); only in a build with the engine
  function calcButton() {
    if (document.getElementById("qsWebCalc") || !document.getElementById("qsWebEstimate") ||
        !window.QSCalc || !window.QSCalc.open) return;
    const b = el("button", "qsWebCalc", "Calculators", "Concrete, block, roofing, " +
                 "rebar, steel, earthwork, drywall, paint and the other calculators",
                 () => window.QSCalc.open(0));
    b.style.cssText = "border:1px solid #0e6a60;background:#fff;color:#0e6a60;cursor:pointer";
    bottom.appendChild(b);
  }

  // the fade at the right edge says "more this way"; gone at the end
  function edge(bar) {
    if (!bar) return;
    bar.classList.toggle("end", bar.scrollLeft + bar.clientWidth >= bar.scrollWidth - 2);
  }

  // ---- the edit bar -----------------------------------------------------
  function fillEdit() {
    const bar = document.getElementById("qsEditBar");
    if (!bar || bar.dataset.phone) return;
    bar.dataset.phone = "1";
    const done = el("button", "qsEditDone", "Done", "Stop editing",
                    () => {
                      // Edit starts on: Done always brings the main tools
                      // back, a PDF open or not
                      if (window.QSWeb && window.QSWeb.stopEditing) window.QSWeb.stopEditing();
                      else { const e = document.getElementById("qsWebEdit"); if (e) e.click(); }
                    });
    done.className = "qsPhoneOnly";
    bar.insertBefore(done, bar.firstChild);
    // Draw, Highlight, Image after the shapes (PDF.js's own tools)
    const arrow = bar.querySelector("[data-edit=arrow]");
    let at = arrow ? arrow.nextSibling : null;
    for (const [id, label, m, , tip] of PDFJS) {
      const b = el("button", "qsPj" + m, label, tip, () => pdfjsTool(id, m));
      b.className = "qsPhoneOnly qsPj";
      b.dataset.mode = String(m);
      bar.insertBefore(b, at);
    }
    // Save PDF beside Save Job (on the website it is always on the toolbar)
    const job = document.getElementById("qsEditJob");
    const save = el("button", "qsEditSavePdf", "Save PDF", "Download the PDF with your edits in it",
                    () => { const s = document.getElementById("qsWebSavePdf"); if (s) s.click(); });
    save.className = "qsPhoneOnly";
    if (job) job.after(save);
    bar.addEventListener("scroll", () => edge(bar), { passive: true });
  }

  function pdfjsTool(id, m) {
    if (!app.pdfDocument) {
      if (window.QSWeb) window.QSWeb.tell("Open a PDF first.");
      return;
    }
    const b = document.getElementById(id);
    if (mode === m) {
      app.eventBus.dispatch("switchannotationeditormode", { source: window, mode: 0 });
    } else if (b) {
      b.click();
    }
  }

  // the options strip: QuantiSheet's font/size/colour (and the tool's hint),
  // or the PDF.js tool's own options
  function fillStrip() {
    const qs = strip.querySelector(".qsQsOpts");
    for (const id of ["qsEditFont", "qsEditSize", "qsEditColor", "qsEditNote"]) {
      const n = document.getElementById(id);
      if (n && n.parentNode !== qs) move(n, qs);
    }
    for (const p of PDFJS) {
      const t = document.getElementById(p[3]);
      if (t && t.parentNode !== strip) move(t, strip);
    }
  }

  function updateStrip() {
    if (!strip) return;
    const editing = document.body.classList.contains("qsEditing");
    const qsTool = document.querySelector("#qsEditBar [data-edit].on");
    const note = document.getElementById("qsEditNote");
    const pj = mode === 9 || mode === 13 || mode === 15;
    const show = on && editing && (pj || !!qsTool || !!(note && note.textContent));
    strip.classList.toggle("show", show);
    strip.classList.toggle("pj", pj);
    for (const b of document.querySelectorAll("#qsEditBar .qsPj")) {
      b.classList.toggle("on", Number(b.dataset.mode) === mode);
    }
    layout();
  }

  // ---- the takeoff strip: the scale first ------------------------------
  // (chief, Dec 6: on a phone the scale picker and "By two points" sat
  // below the strip's fold, under the tools and the name; the scale comes
  // first in the workflow, so it comes first in the strip, on one row)
  function scaleRow() {
    const panel = document.getElementById("qsTakeoffPanel");
    if (!panel) return;
    let row = document.getElementById("qsScaleRow");
    if (!row) {
      row = el("div", "qsScaleRow");
      panel.appendChild(row);
    }
    const preset = document.getElementById("qsPreset");
    const cal = panel.querySelector("button[data-tool=calibrate]");
    if (preset && preset.parentNode !== row) move(preset, row);
    if (cal && cal.parentNode !== row) move(cal, row);
  }

  // ---- the page between the bars ----------------------------------------
  function layout() {
    if (!on) return;
    const root = document.documentElement.style;
    const editing = document.body.classList.contains("qsEditing");
    // Fill & Sign's sheet (web-sign.js) takes the bottom bar's place too
    const signing = document.body.classList.contains("qsSigning");
    const bar = signing ? document.getElementById("qsSignBar") : editing ? document.getElementById("qsEditBar") : bottom;
    const botH = bar ? Math.round(bar.getBoundingClientRect().height) : 56;
    const stripH = strip && strip.classList.contains("show")
      ? Math.round(strip.getBoundingClientRect().height) : 0;
    const panel = document.getElementById("qsTakeoffPanel");
    const panelH = panel && !panel.hidden && panel.classList.contains("qsLow")
      ? Math.round(panel.getBoundingClientRect().height) : 0;
    root.setProperty("--qsBotH", botH + "px");
    root.setProperty("--qsStripH", stripH + "px");
    root.setProperty("--qsViewB", (botH + stripH + panelH) + "px");
    edge(bar);
  }

  // ---- More -------------------------------------------------------------
  function buildMore() {
    sheet = el("div", "qsMore");
    sheet.hidden = true;
    sheet.addEventListener("click", (e) => { if (e.target === sheet) closeMore(); });
    const box = el("div");
    box.className = "sheet";
    const zoom = el("div");
    zoom.className = "row";
    const z = (t, title, f) => el("button", null, t, title, () => { closeMore(); if (app.pdfDocument) f(); });
    zoom.append(z("−", "Zoom out", () => app.zoomOut()),
                z("Page width", "Fit the page's width", () => setScale("page-width")),
                z("Whole page", "Show the whole page", () => setScale("page-fit")),
                z("+", "Zoom in", () => app.zoomIn()));
    const head = el("div", null, "More");
    head.className = "head";
    box.append(head, zoom);
    const items = [
      ["Pages", "Delete, rotate, reorder or insert pages", true, () => click("qsEditPages")],
      ["Save Job", "The PDF with your edits and takeoff inside", true,
       () => window.QSJobs && window.QSJobs.saveJob()],
      ["Print", "Print the PDF", true, () => app.triggerPrinting()],
      ["First page", "", true, () => { app.page = 1; }],
      ["Last page", "", true, () => { app.page = app.pagesCount; }],
      ["Rotate clockwise", "Turn the view (Pages turns the PDF itself)", true,
       () => app.eventBus.dispatch("rotatecw", { source: window })],
      ["Service tools", "Work orders, agreements, refrigerant log", false,
       () => window.QSCalc && window.QSCalc.openService()],
      ["Document properties", "", true, () => click("documentProperties")]];
    for (const [t, title, needPdf, f] of items) {
      if (t === "Service tools" && !(window.QSCalc && window.QSCalc.openService)) continue;
      const b = el("button", null, t, title, () => { closeMore(); f(); });
      b.className = "item";
      if (needPdf) b.dataset.pdf = "1";
      box.appendChild(b);
    }
    sheet.appendChild(box);
    document.body.appendChild(sheet);
  }

  function click(id) {
    const b = document.getElementById(id);
    if (b) b.click();
  }

  function openMore() {
    if (!sheet) buildMore();
    for (const b of sheet.querySelectorAll("[data-pdf]")) b.disabled = !app.pdfDocument;
    for (const b of sheet.querySelectorAll(".row button")) b.disabled = !app.pdfDocument;
    sheet.hidden = false;
  }

  function closeMore() {
    if (sheet) sheet.hidden = true;
  }

  function setScale(v) {
    app.pdfViewer.currentScaleValue = v;
  }

  // ---- the page: the zoom it was left at, and a double tap -------------
  function zoomKey() {
    const d = app.pdfDocument;
    const fp = d && d.fingerprints && d.fingerprints[0];
    return fp ? "qsPhoneZoom:" + fp : null;
  }

  function keepZoom(e) {
    if (!on || !app.pdfDocument || !e) return;
    const k = zoomKey();
    if (!k) return;
    try { localStorage.setItem(k, String(e.presetValue || e.scale)); } catch (x) { /* private mode */ }
  }

  function firstZoom() {
    if (!on || !app.pdfViewer) return;
    if (window.QSEdit && window.QSEdit.reloading) return;
    let v = null;
    try { v = localStorage.getItem(zoomKey()); } catch (x) { /* private mode */ }
    if (v && !/^(page-width|page-fit|auto|page-actual)$/.test(v)) {
      const n = Number(v);
      v = n >= 0.1 && n <= 10 ? n : null;
    }
    app.pdfViewer.currentScaleValue = v || "page-width";
  }

  let lastTap = null;
  function doubleTap(e) {
    if (!on || !app.pdfDocument || e.touches.length || e.changedTouches.length !== 1) return;
    // not while a tool is taking taps (editing, or a takeoff tool)
    const panel = document.getElementById("qsTakeoffPanel");
    if (document.body.classList.contains("qsEditing") || document.body.classList.contains("qsSigning") ||
        (panel && !panel.hidden)) return;
    if (!e.target.closest || !e.target.closest(".page")) return;
    const t = e.changedTouches[0], now = Date.now();
    if (lastTap && now - lastTap.t < 320 && Math.hypot(t.clientX - lastTap.x, t.clientY - lastTap.y) < 30) {
      lastTap = null;
      e.preventDefault();
      zoomAt(t.clientX, t.clientY);
      return;
    }
    lastTap = { t: now, x: t.clientX, y: t.clientY };
  }

  // in to twice the page's width at the tapped point; tapped again, back out
  function zoomAt(x, y) {
    const v = app.pdfViewer, box = document.getElementById("viewerContainer");
    const before = v.currentScale;
    v.currentScaleValue = "page-width";
    const width = v.currentScale;
    if (before > width * 1.4) return;              // was zoomed in: back to the width
    const r = box.getBoundingClientRect();
    const px = box.scrollLeft + x - r.left, py = box.scrollTop + y - r.top;
    v.currentScale = width * 2;
    box.scrollLeft = px * 2 - (x - r.left);
    box.scrollTop = py * 2 - (y - r.top);
  }

  // ---- in and out of the phone layout -----------------------------------
  function enter() {
    if (on) return;
    on = true;
    document.body.classList.add("qsPhone");
    const left = document.getElementById("toolbarViewerLeft");
    if (left && !fitBtn) {
      fitBtn = el("button", "qsFitBtn", "Fit", "Fit the page's width",
                  () => app.pdfDocument && setScale("page-width"));
      more = el("button", "qsMoreBtn", "⋯", "More: zoom, print, pages, rotate", openMore);
      more.setAttribute("aria-label", "More");
    }
    if (left) left.append(fitBtn, more);
    fillBottom();
    fillEdit();
    fillStrip();
    scaleRow();
    updateStrip();
    layout();
    // the takeoff strip moves to the bottom on a phone (takeoff.js)
    window.dispatchEvent(new Event("resize"));
  }

  function leave() {
    if (!on) return;
    on = false;
    closeMore();
    putBack();
    const row = document.getElementById("qsScaleRow");
    if (row) row.remove();
    if (fitBtn) fitBtn.remove();
    if (more) more.remove();
    document.body.classList.remove("qsPhone");
    strip.classList.remove("show");
  }

  function start() {
    app = window.PDFViewerApplication;
    css();
    bottom = el("div", "qsBottomBar");
    bottom.setAttribute("role", "toolbar");
    bottom.addEventListener("scroll", () => edge(bottom), { passive: true });
    const zoom = el("div", "qsZoom");
    zoom.append(el("button", "qsZoomIn", "+", "Zoom in", () => app.pdfDocument && app.zoomIn()),
                el("button", "qsZoomOut", "−", "Zoom out", () => app.pdfDocument && app.zoomOut()));
    document.body.appendChild(zoom);
    strip = el("div", "qsOptStrip");
    const qs = el("div");
    qs.className = "qsQsOpts";
    strip.appendChild(qs);
    document.body.append(strip, bottom);
    const mq = window.matchMedia(PHONE);
    // the iPad layout lets go of the buttons first (a window narrowed)
    const check = () => {
      if (!mq.matches) return leave();
      if (window.QSTablet) window.QSTablet.leave();
      enter();
    };
    mq.addEventListener("change", check);
    // buttons that arrive later (Estimate, Service, Bid Tools, the edit bar)
    const watch = new MutationObserver(() => {
      if (!on) return;
      fillBottom();
      if (!document.getElementById("qsEditDone")) fillEdit();
      fillStrip();
      scaleRow();
    });
    const right = document.getElementById("toolbarViewerRight");
    if (right) watch.observe(right, { childList: true });
    watch.observe(document.body, { childList: true });
    // what the strip and the page's room depend on
    new MutationObserver(updateStrip).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    const bar = () => document.getElementById("qsEditBar");
    const seeBar = () => {
      const b = bar();
      if (!b || b.dataset.watched) return;
      b.dataset.watched = "1";
      new MutationObserver(updateStrip).observe(b, { subtree: true, attributes: true,
                                                     attributeFilter: ["class"] });
      const n = document.getElementById("qsEditNote");
      if (n) new MutationObserver(updateStrip).observe(n, { childList: true, characterData: true, subtree: true });
      ro.observe(b);
    };
    const ro = new ResizeObserver(layout);
    ro.observe(bottom);
    ro.observe(strip);
    const seePanel = () => {
      const p = document.getElementById("qsTakeoffPanel");
      if (!p || p.dataset.watched) return;
      p.dataset.watched = "1";
      ro.observe(p);
      new MutationObserver(layout).observe(p, { attributes: true, attributeFilter: ["hidden", "class"] });
    };
    const seeSign = () => {
      const b = document.getElementById("qsSignBar");
      if (!b || b.dataset.watched) return;
      b.dataset.watched = "1";
      ro.observe(b);
    };
    new MutationObserver(() => { seeBar(); seePanel(); seeSign(); }).observe(document.body, { childList: true });
    seeSign();
    seeBar();
    seePanel();
    app.eventBus.on("annotationeditormodechanged", (e) => {
      mode = (e && e.mode) || 0;
      if (mode > 0) closeMore();
      updateStrip();
    });
    app.eventBus.on("scalechanging", keepZoom);
    app.eventBus.on("pagesinit", firstZoom);
    // the first screen: no empty toolbar over it
    const welcome = () => document.body.classList.toggle("qsNoDoc", !!document.getElementById("qsWelcome"));
    new MutationObserver(welcome).observe(document.body, { childList: true });
    welcome();
    // thumbnails: a page picked closes them (the page then fills the screen)
    const thumbs = document.getElementById("thumbnailView");
    if (thumbs) {
      thumbs.addEventListener("click", (e) => {
        if (on && e.target.closest("a, .thumbnail") && app.pdfSidebar) {
          setTimeout(() => app.pdfSidebar.close(), 0);
        }
      });
    }
    const vc = document.getElementById("viewerContainer");
    if (vc) vc.addEventListener("touchend", doubleTap, { passive: false });
    window.addEventListener("resize", layout);
    check();
  }

  if (typeof module !== "undefined") {          // the tests, outside a page
    module.exports = { VIEW, PDFJS };
    return;
  }
  document.addEventListener("webviewerloaded", () => {
    // after the other scripts have put their buttons on the toolbar
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(start, 0)).catch((e) => console.error("phone:", e));
  });
})();
