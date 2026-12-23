// QuantiSheet on the web - the iPad layout (700 to 1199 px wide, or up
// to 1366 px on a touch screen: an iPad upright or on its side).
//
// Laid out for an iPad, with QuantiSheet's own
// tools, names and takeoff workflow:
//   * one row along the top: the thumbnails button on the left,
//     then the website's tools as plain words, in the
//     website's order (Open, Edit, Save PDF, Fill & Sign, Takeoff,
//     Estimate, Service, Bid Tools); search, save and the >> menu small
//     at the right
//   * Edit on: a slim rail of large tool icons down the left side
//     (Select, Text, White-out, Redact, Shapes, Draw, Highlight, Image,
//     Delete, Save Job, Pages), and the picked tool's options (shapes,
//     font, size, colour; or PDF.js's colour and thickness) in one strip
//     under the top row, only while a tool is picked
//   * the page fills the rest of the screen
//   * zoom, page up / down and the page number at the lower right
//   * the takeoff column on the right, as on the website
// Every button and box is at least 44 px and nothing runs off the side.
// Phones (under 700 px) keep the phone layout (web-phone.js); the
// desktop is unchanged. The website's buttons are moved or restyled, not
// copied (each keeps its one click handler), and put back on leaving.
//
// Also here, for phones and iPads alike: the Estimate, Bid Tools,
// Calculators and Service windows' buttons and boxes at 44 px.
(function () {
  "use strict";
  const TABLET = "(min-width: 700px) and (max-width: 1199px), " +
    "(min-width: 700px) and (max-width: 1366px) and (pointer: coarse)";
  // the top row's words, in the website's toolbar order
  const MENUS = ["qsWebOpen", "qsWebEdit", "qsWebSavePdf", "qsWebSign", "qsTakeoffBtn",
                 "qsWebEstimate", "qsWebService", "qsWebBid"];
  const SHAPES = ["rect", "ellipse", "line", "arrow", "polygon", "polyline", "cloud", "callout", "note"];
  // PDF.js's own tools that the rail carries (its Text is QuantiSheet's)
  const PDFJS = [["editorInkButton", "Draw", 15, "editorInkParamsToolbar", "Draw with a finger"],
                 ["editorHighlightButton", "Highlight", 9, "editorHighlightParamsToolbar",
                  "Highlight words or draw a highlight"],
                 ["editorStampButton", "Image", 13, "editorStampParamsToolbar", "Add a picture"]];
  // the icons are the phone layout's (web-phone.js), so both match
  let ICON = {};
  let app = null, on = false, moved = [], made = [], rail = null, strip = null, ctl = null,
    tool = null, lastShape = "rect", mode = 0;

  // ---- looks -----------------------------------------------------------
  function css() {
    const s = document.createElement("style");
    s.id = "qsTabletCss";
    const T = "html body.qsTablet ";
    const E = "html body.qsTablet.qsEditing:not(.qsSigning) ";
    const TOUCH = ":is(html body.qsTablet, html body.qsPhone) ";
    s.textContent =
      T + "{--qsRailW:0px}" + E + "{--qsRailW:76px}" +
      // ---- the top row: home, the words, and small icons at the right
      T + "#toolbarContainer{height:calc(52px + env(safe-area-inset-top))!important;" +
      "padding:env(safe-area-inset-top) env(safe-area-inset-right) 0 env(safe-area-inset-left)!important;" +
      "box-sizing:border-box;background:#fff;border-bottom:1px solid #dfe5e4}" +
      T + "#toolbarViewer{display:flex!important;flex-wrap:nowrap!important;align-items:center;" +
      "justify-content:flex-start!important;height:52px!important;padding:0 6px!important;gap:2px;box-sizing:border-box}" +
      T + "#toolbarViewerLeft," + T + "#toolbarViewerRight," +
      T + "#toolbarViewerRight .hiddenMediumView{display:contents!important}" +
      T + "#toolbarViewerMiddle," + T + "#editorModeButtons," + T + "#editorModeSeparator," +
      T + "#toolbarViewer .verticalToolbarSeparator," + T + "#toolbarViewer .toolbarButtonSpacer," +
      T + "#toolbarViewerLeft>.toolbarHorizontalGroup," + T + "#printButton{display:none!important}" +
      T + "#sidebarToggleButton{order:0;margin-right:6px!important}" +
      MENUS.map((id, i) => T + "#" + id + "{order:" + (i + 1) + "}").join("") +
      T + "#toolbarViewer #toolbarViewerLeft>.toolbarButtonWithContainer{order:20;margin-left:auto!important}" +
      T + "#downloadButton{order:21;display:flex!important}" +
      T + "#secondaryToolbarToggle{order:22}" +
      // (not the >> menu's rows: at 44 px wide their names were cut to
      // "Pri", "Pre Mo"... on Roger's iPad, Dec 7)
      T + "#toolbarContainer .toolbarButton:not(.labeled){height:44px!important;width:44px;min-width:44px}" +
      // the words: plain text, no boxes (Edit, Export, Fill & Sign)
      T + "#toolbarViewerRight>button{height:44px!important;padding:0 10px!important;margin:0!important;" +
      "border:0!important;border-radius:8px!important;background:transparent!important;" +
      "color:#1d2b29!important;font:500 16px system-ui,-apple-system,sans-serif!important;" +
      "white-space:nowrap;flex:none;min-width:44px!important}" +
      T + "#toolbarViewerRight>button:is([aria-pressed=true],.qsOn)" +
      "{background:#e2f0ee!important;color:#0e6a60!important;font-weight:600!important}" +
      T + "#qsWebSign::after{content:none!important}" +
      T + "#toolbarViewer .toolbarButtonWithContainer{margin:0!important;height:44px!important;flex:none}" +
      // on its side there is room: the words a little bigger (Roger: small on his iPad)
      "@media (min-width:1000px){" + T + "#toolbarViewerRight>button{font-size:17px!important;padding:0 12px!important}}" +
      // an iPad upright: a little closer together, so all of it fits
      "@media (max-width:900px){" + T + "#toolbarViewerRight>button{padding:0 7px!important;" +
      "font-size:15px!important}" + T + "#sidebarToggleButton{margin-right:0!important}}" +
      // an iPad mini upright (768)
      "@media (max-width:800px){" + T + "#toolbarViewerRight>button{padding:0 5px!important;" +
      "font-size:14px!important}}" +
      // a narrow iPad window, down to the 700 px switch (chief, w6f: >>
      // ran 4 px past the right edge at 700): closer still
      "@media (max-width:760px){" + T + "#toolbarViewerRight>button{padding:0 3px!important}" +
      T + "#toolbarViewer{gap:0!important;padding:0 4px!important}}" +
      // a phone on its side (390 high): the rail's names step aside
      "@media (max-height:600px){" + T + "#qsEditBar>button{min-height:44px}" +
      T + "#qsEditBar>button span{display:none}}" +
      T + "#qsWebEstimate," + T + "#qsWebService," + T + "#qsWebBid{display:inline-block!important}" +
      T + "#qsWebEstimate2," + T + "#qsWebService2," + T + "#qsWebBid2{display:none!important}" +
      // print in the >> menu (save stays on the row: on an iPad it shares)
      T + "#secondaryToolbar .visibleMediumView{display:block!important}" + T + "#secondaryToolbar #secondaryPrint{display:flex!important}" +
      T + "#secondaryToolbar #secondaryDownload," + T + "#secondaryToolbar #secondaryOpenFile{display:none!important}" +
      // >>: a short menu in plain words at finger size, Print first (the
      // viewer's presentation, cursor, scroll and spread modes left out)
      T + "#secondaryToolbar{width:300px!important;max-width:calc(100vw - 16px);padding:6px 0!important;" +
      "border-radius:12px!important;overflow:hidden}" +
      T + "#secondaryToolbar .menuContainer{max-height:none!important}" +
      T + "#secondaryToolbar .toolbarButton.labeled{width:100%!important;min-height:50px;height:auto!important;" +
      "padding:0 18px!important;gap:14px!important;box-sizing:border-box;white-space:nowrap!important;" +
      "font:16px system-ui,-apple-system,sans-serif!important;color:#1d2b29}" +
      T + "#secondaryToolbar .toolbarButton.labeled>span{white-space:nowrap}" +
      T + "#secondaryToolbar .toolbarButton.labeled::before{flex:none}" +
      T + "#secondaryToolbar .toolbarButton.labeled:disabled{color:#9aa7a5}" +
      T + ":is(#presentationMode,#viewBookmark,#cursorToolButtons,#scrollModeButtons,#spreadModeButtons," +
      "#imageAltTextSettings,#secondaryToolbar .horizontalToolbarSeparator){display:none!important}" +
      T + "#secondaryToolbar :is(#firstPage,#pageRotateCw,#documentProperties){border-top:1px solid #e3e9e8!important}" +
      T + "#findbar input{min-height:44px;font-size:16px}" +
      T + "#findbar .toolbarButton{height:44px!important;width:44px}" +
      // ---- the rail down the left (the edit bar, standing up)
      T + "#qsEditBar{position:fixed!important;top:var(--qsTabTop,52px)!important;left:0!important;" +
      "right:auto!important;bottom:0!important;width:var(--qsRailW)!important;box-sizing:border-box;" +
      "flex-direction:column!important;flex-wrap:nowrap!important;align-items:stretch!important;" +
      "gap:2px!important;padding:6px 4px calc(6px + env(safe-area-inset-bottom)) 4px!important;" +
      "overflow-x:hidden;overflow-y:auto;background:#f6f8f7!important;border-bottom:0!important;" +
      "border-right:1px solid #dfe5e4;z-index:100002!important}" +
      "html body.qsTablet:not(.qsEditing) #qsEditBar," +
      "html body.qsTablet.qsSigning #qsEditBar{display:none!important}" +
      T + "#qsEditBar>button{display:flex!important;flex-direction:column;align-items:center;" +
      "justify-content:center;gap:3px;flex:none;width:100%;min-height:54px;height:auto!important;" +
      "padding:5px 2px!important;margin:0!important;border:0!important;border-radius:10px!important;" +
      "background:transparent!important;color:#1d2b29!important;" +
      "font:500 11px/1.15 system-ui,-apple-system,sans-serif!important;text-align:center;white-space:normal}" +
      T + "#qsEditBar>button.qsPhoneOnly{display:none!important}" +
      T + "#qsEditBar>button.on{background:#0e6a60!important;color:#fff!important}" +
      T + "#qsEditBar>button svg{display:block;flex:none}" +
      T + "#qsEditBar>.qsSep{display:block!important;width:auto!important;height:1px!important;" +
      "margin:4px 8px!important;background:#d5dedc;flex:none}" +
      // an iPad on its side (820 high): the rail's fifteen tools, Undo and
      // Redo among them (Dec 10), sit closer so all are in view
      "@media (max-height:900px){" + T + "#qsEditBar>button{min-height:44px;padding:2px 2px!important;gap:1px}" +
      T + "#qsEditBar{gap:1px!important;padding-top:3px!important}" +
      T + "#qsEditBar>.qsSep{margin:2px 8px!important}}" +
      // ---- the picked tool's options, under the top row
      "#qsTabOpts{display:none}" +
      T + "#qsTabOpts.show{display:flex}" +
      T + "#qsTabOpts{position:fixed;top:var(--qsTabTop,52px);left:var(--qsRailW);" +
      "right:var(--qsPanelW,0px);z-index:100002;flex-wrap:wrap;align-items:center;gap:6px 12px;" +
      "min-height:52px;padding:4px 12px;box-sizing:border-box;background:#fff;" +
      "border-bottom:1px solid #dfe5e4;font:15px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      T + "#qsTabOpts .qsGroup{display:none;align-items:center;gap:8px}" +
      T + "#qsTabOpts.shapes .qsShapes," + T + "#qsTabOpts.qs .qsQsOpts{display:flex}" +
      T + "#qsTabOpts button{min-height:44px;min-width:44px;box-sizing:border-box}" +
      T + "#qsTabOpts .qsShapes button{height:44px!important;width:52px;padding:0!important;" +
      "border:1px solid #9fb3b0!important;border-radius:8px!important;background:#fff!important;" +
      "color:#1d2b29!important;font:20px system-ui,sans-serif!important}" +
      T + "#qsTabOpts .qsShapes button[data-edit=cloud]," + T + "#qsTabOpts .qsShapes button[data-edit=callout]," + T + "#qsTabOpts .qsShapes button[data-edit=note]{width:auto;min-width:52px;padding:0 9px!important;font-size:15px!important}" +
      T + "#qsTabOpts .qsShapes button.on{background:#0e6a60!important;color:#fff!important;border-color:#0e6a60!important}" +
      T + "#qsTabOpts select," + T + "#qsTabOpts input{height:44px!important;font-size:16px!important;box-sizing:border-box}" +
      T + "#qsTabOpts input[type=number]{width:72px!important}" +
      T + "#qsTabOpts input[type=color]{width:56px;padding:2px}" +
      T + "#qsTabOpts #qsEditNote{flex:1 1 220px;margin:0!important;font-size:14px!important}" +
      T + "#qsTabOpts #qsEditNote:empty{display:none}" +
      T + "#qsTabOpts .editorParamsToolbar{position:static!important;inset:auto!important;" +
      "transform:none!important;margin:0!important;padding:0!important;border:0!important;" +
      "box-shadow:none!important;background:none!important;min-width:0!important}" +
      T + "#qsTabOpts .editorParamsToolbar.hidden{display:none!important}" +
      T + "#qsTabOpts .editorParamsToolbar::before," + T + "#qsTabOpts .editorParamsToolbar::after{display:none!important}" +
      T + "#qsTabOpts .editorParamsToolbarContainer{display:flex;flex-wrap:wrap;gap:6px 16px;" +
      "align-items:center;padding:0!important;width:auto!important}" +
      T + "#qsTabOpts .editorParamsSetter{display:flex;align-items:center;gap:6px;margin:0!important;height:auto!important}" +
      T + "#qsTabOpts .editorParamsColor{width:44px;height:44px}" +
      T + "#qsTabOpts .editorParamsSlider{width:130px;height:44px}" +
      T + "#qsTabOpts .colorPicker .swatch{width:30px;height:30px}" +
      // ---- the page fills the rest
      "html body.qsTablet:not(.qsSigning) #viewerContainer," +
      "html body.qsTablet:not(.qsSigning) #sidebarContainer" +
      "{top:calc(var(--qsTabTop,52px) + var(--qsOptH,0px))!important}" +
      T + "#viewerContainer{left:var(--qsRailW)!important}" +
      T + "#outerContainer.sidebarOpen #sidebarContainer{left:var(--qsRailW)!important}" +
      "@media (min-width:841px){" + T + "#outerContainer.sidebarOpen #viewerContainer" +
      "{left:calc(var(--qsRailW) + var(--sidebar-width))!important}}" +
      T + "#toolbarSidebar{height:48px}" +
      T + "#toolbarSidebar .toolbarButton{height:44px;min-width:44px}" +
      T + "#sidebarContent{inset-block:48px 0}" +
      T + "#qsWelcome{top:var(--qsTabTop,52px)!important;left:var(--qsRailW)!important}" +
      T + "#toolbarContainer #loadingBar{top:auto!important;bottom:-1px}" +
      "html body.qsTablet.qsNoDoc #toolbarContainer #loadingBar{display:none!important}" +
      // ---- zoom, page up / down and the page number, lower right
      "#qsPageCtl{display:none}" +
      T + "#qsPageCtl{display:flex;position:fixed;z-index:100001;align-items:center;gap:2px;" +
      "right:calc(var(--qsPanelW,0px) + 12px + env(safe-area-inset-right));" +
      "bottom:calc(12px + env(safe-area-inset-bottom));padding:4px;border:1px solid #d5dedc;" +
      "border-radius:12px;background:rgba(255,255,255,.96);box-shadow:0 2px 10px rgba(0,0,0,.12);" +
      "font:15px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "html body.qsTablet.qsNoDoc #qsPageCtl{display:none}" +
      T + "#qsPageCtl .qsSep{width:1px;height:28px;background:#d5dedc;margin:0 4px}" +
      T + "#qsPageCtl>button{height:44px;min-width:44px;padding:0 8px;border:0;border-radius:8px;" +
      "background:none;color:#0e6a60;font:600 20px system-ui,sans-serif;cursor:pointer}" +
      T + "#qsPageCtl>#qsTabFit{font-size:15px}" +
      T + "#qsPageCtl .toolbarButton{display:flex!important;height:44px!important;width:44px;min-width:44px}" +
      T + "#qsPageCtl .loadingInput{display:inline-flex}" +
      T + "#qsPageCtl #pageNumber{height:44px;width:56px;font-size:16px;text-align:center;box-sizing:border-box}" +
      T + "#qsPageCtl #numPages{font-size:15px;padding:0 6px 0 4px;white-space:nowrap}" +
      // PDF.js's tool options (on a phone, in its strip)
      TOUCH + ".editorParamsToolbar input," + TOUCH + ".editorParamsToolbar select{min-height:44px;font-size:16px}" +
      TOUCH + ".editorParamsColor{min-width:44px;min-height:44px}" +
      TOUCH + ".editorParamsSlider{min-height:44px}" +
      TOUCH + ".colorPicker button{min-width:44px;min-height:44px;display:inline-flex;" +
      "align-items:center;justify-content:center}" +
      TOUCH + ".colorPicker .swatch{width:32px!important;height:32px!important}" +
      TOUCH + "#editorHighlightShowAll{--size-item-large:44px;min-width:72px;min-height:44px}" +
      TOUCH + "#editorStampAddImage{min-height:44px}" +
      // ---- the takeoff column, on the right as on the website
      "html body.qsTablet #qsTakeoffPanel:not(.qsLow){top:var(--qsTabTop,52px)!important}" +
      // Fill & Sign's bar sits under the top row: the column starts below
      // it, not under it (chief's buyer test, Dec 16)
      "html body.qsTablet.qsSigning #qsTakeoffPanel:not(.qsLow){top:var(--qsSignB,104px)!important}" +
      T + "#qsTakeoffPanel button{min-height:44px!important;min-width:44px;font-size:15px!important;" +
      "padding:0 12px!important;margin:3px 4px 3px 0!important;box-sizing:border-box}" +
      T + "#qsTakeoffPanel select," + T + "#qsTakeoffPanel input:not([type=checkbox]):not([type=radio])" +
      "{min-height:44px!important;font-size:16px!important;box-sizing:border-box;max-width:100%}" +
      T + "#qsTakeoffPanel input[type=checkbox]," + T + "#qsTakeoffPanel input[type=radio]{width:24px;height:24px;flex:none;margin:0}" +
      T + "#qsTakeoffPanel label:has(>input[type=checkbox])," + T + "#qsTakeoffPanel label:has(>input[type=radio])" +
      "{display:flex!important;align-items:center;gap:8px;min-height:44px;margin:0!important;cursor:pointer}" +
      T + "#qsTakeoffPanel{padding-bottom:calc(84px + env(safe-area-inset-bottom))!important}" +
      // a short screen (a phone on its side gets this layout from 700 px):
      // the measuring tools come right under the column's title, then the
      // name and the scale; the downloads and the notes go last. Before,
      // Length sat under the bottom edge of an iPhone 16 Pro on its side
      "@media (max-height:520px){" +
      T + "#qsTakeoffPanel:not(.qsLow){display:flex!important;flex-wrap:wrap;align-content:flex-start;gap:0 6px}" +
      T + "#qsTakeoffPanel:not(.qsLow)>*{flex:1 1 100%;order:5;min-width:0}" +
      // (the word Takeoff gives its line to the tools: Copy As made ten)
      T + "#qsTakeoffPanel:not(.qsLow)>:first-child{order:0;display:none!important}" +
      T + "#qsTakeoffPanel:not(.qsLow)>#qsTools{order:1}" +
      T + "#qsTakeoffPanel:not(.qsLow)>#qsNameRow{order:2}" +
      T + "#qsTakeoffPanel:not(.qsLow)>#qsScaleNow{order:3}" +
      T + "#qsTakeoffPanel:not(.qsLow)>#qsPreset," + T + "#qsTakeoffPanel:not(.qsLow)>#qsPreset+button" +
      "{order:4;flex:0 1 auto}" +
      T + "#qsTakeoffPanel:not(.qsLow)>#qsCal{order:4}" +
      T + "#qsTakeoffPanel:not(.qsLow)>#qsTotals{order:6}" +
      T + "#qsTakeoffPanel:not(.qsLow)>:nth-child(2){order:8}" +
      T + "#qsTakeoffPanel:not(.qsLow)>#qsHint{order:9}" +
      T + "#qsTakeoffPanel:not(.qsLow)>[style*='display: none']," + T + "#qsTakeoffPanel:not(.qsLow)>[hidden]{display:none!important}}" +
      // Fill & Sign's bar under the top row (web-sign.js places it)
      T + "#qsSignBar{padding:4px 10px!important}" +
      // the Estimate, Bid Tools, Calculators and Service windows and the
      // Pages window, on phones and iPads
      TOUCH + ":is(#qsEst,#qsBid,#qsCalc,#qsPages) button{min-height:44px!important;min-width:44px;" +
      "font-size:16px!important;box-sizing:border-box}" +
      TOUCH + ":is(#qsEst,#qsBid,#qsCalc,#qsPages) select," +
      TOUCH + ":is(#qsEst,#qsBid,#qsCalc,#qsPages) input:not([type=checkbox]):not([type=radio])," +
      TOUCH + ":is(#qsEst,#qsBid,#qsCalc,#qsPages) textarea{min-height:44px!important;font-size:16px!important;" +
      "box-sizing:border-box}" +
      TOUCH + ":is(#qsEst,#qsBid,#qsCalc) input[type=checkbox]," +
      TOUCH + ":is(#qsEst,#qsBid,#qsCalc) input[type=radio]{width:24px;height:24px}" +
      TOUCH + ":is(#qsEst,#qsBid) [role=tab]{min-height:44px}" +
      // messages above the page controls
      T + "#qsWebTell{bottom:calc(76px + env(safe-area-inset-bottom))!important}";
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

  // ---- moving the website's own controls (put back on leave) ----------
  function move(node, parent, before) {
    if (!node || node.parentNode === parent && (!before || node.nextSibling === before)) return;
    if (!moved.some((m) => m.node === node)) moved.push({ node, parent: node.parentNode, next: node.nextSibling });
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
  }

  // an icon over the button's own name (the name is put back on leave)
  function label(b, icon) {
    if (!b || b.dataset.qsLabel !== undefined) return;
    b.dataset.qsLabel = b.textContent;
    b.innerHTML = icon + "<span>" + (b.dataset.qsShort || b.dataset.qsLabel).replace(/[&<>]/g, "") + "</span>";
  }

  // ---- the rail ---------------------------------------------------------
  function fillRail() {
    rail = document.getElementById("qsEditBar");
    if (!rail) return;
    for (const id of ["select", "text", "whiteout", "redact"]) label(rail.querySelector("[data-edit=" + id + "]"), ICON[id]);
    for (const id of ["qsEditDelete", "qsEditUndo", "qsEditRedo", "qsEditJob", "qsEditPages", "qsEditFindRedact"]) label(document.getElementById(id), ICON[id]);
    if (!document.getElementById("qsTabShapes")) {
      const at = rail.querySelector(".qsSep");
      const sh = el("button", "qsTabShapes", "Shapes", "Rectangle, ellipse, line, arrow, cloud, callout, note", shapes);
      label(sh, ICON.shapes);
      rail.insertBefore(sh, at);
      made.push(sh);
      for (const [id, name, m, , tip] of PDFJS) {
        const b = el("button", "qsTabPj" + m, name, tip, () => pdfjsTool(id, m));
        b.dataset.mode = String(m);
        label(b, ICON[m]);
        rail.insertBefore(b, at);
        made.push(b);
      }
    }
  }

  function shapes() {
    const now = SHAPES.includes(tool) ? tool : lastShape;
    const b = document.querySelector("[data-edit=" + now + "]");
    if (b) b.click();
  }

  function pdfjsTool(id, m) {
    if (!app.pdfDocument) {
      if (window.QSWeb) window.QSWeb.tell("Open a PDF first.");
      return;
    }
    const b = document.getElementById(id);
    if (mode === m) app.eventBus.dispatch("switchannotationeditormode", { source: window, mode: 0 });
    else if (b) b.click();
  }

  // ---- the options strip ------------------------------------------------
  function fillStrip() {
    const sh = strip.querySelector(".qsShapes");
    for (const id of SHAPES) {
      const b = document.querySelector("#qsEditBar [data-edit=" + id + "]");
      if (b) move(b, sh);
    }
    const qs = strip.querySelector(".qsQsOpts");
    for (const id of ["qsEditFont", "qsEditSize", "qsEditColor"]) {
      const n = document.getElementById(id);
      if (n && n.parentNode !== qs) move(n, qs);
    }
    const note = document.getElementById("qsEditNote");
    if (note && note.parentNode !== strip) move(note, strip);
    for (const p of PDFJS) {
      const t = document.getElementById(p[3]);
      if (t && t.parentNode !== strip) move(t, strip);
    }
  }

  function update() {
    if (!on) return;
    const body = document.body.classList;
    const editing = body.contains("qsEditing") && !body.contains("qsSigning");
    const note = document.getElementById("qsEditNote");
    const pj = mode === 9 || mode === 13 || mode === 15;
    strip.classList.toggle("show", editing && (pj || !!tool || !!(note && note.textContent)));
    strip.classList.toggle("shapes", !pj && SHAPES.includes(tool));
    strip.classList.toggle("qs", !pj && !!tool);
    for (const b of strip.querySelectorAll("[data-edit]")) b.classList.toggle("on", b.dataset.edit === tool);
    const sh = document.getElementById("qsTabShapes");
    if (sh) sh.classList.toggle("on", SHAPES.includes(tool));
    for (const m of [15, 9, 13]) {
      const b = document.getElementById("qsTabPj" + m);
      if (b) b.classList.toggle("on", mode === m);
    }
    const panel = document.getElementById("qsTakeoffPanel");
    const take = document.getElementById("qsTakeoffBtn");
    if (take) take.classList.toggle("qsOn", !!panel && !panel.hidden);
    fit();
  }

  // the room the top row, the strip and the takeoff column take
  function fit() {
    if (!on) return;
    const tb = document.getElementById("toolbarContainer");
    const panel = document.getElementById("qsTakeoffPanel");
    const want = {
      "--qsTabTop": (tb ? Math.round(tb.getBoundingClientRect().bottom) : 52) + "px",
      "--qsOptH": (strip.classList.contains("show") ? Math.round(strip.getBoundingClientRect().height) : 0) + "px",
      "--qsPanelW": (panel && !panel.hidden && !panel.classList.contains("qsLow")
        ? Math.round(panel.getBoundingClientRect().width) : 0) + "px"
    };
    const root = document.documentElement.style;
    let changed = false;
    for (const k of Object.keys(want)) {
      if (root.getPropertyValue(k) !== want[k]) { root.setProperty(k, want[k]); changed = true; }
    }
    if (changed) window.dispatchEvent(new Event("resize"));
  }

  // ---- in and out -------------------------------------------------------
  function enter() {
    if (on || !window.matchMedia(TABLET).matches || document.body.classList.contains("qsPhone")) return;
    on = true;
    document.body.classList.add("qsTablet");
    const nav = ctl.querySelector(".qsNav");
    const pn = document.getElementById("pageNumber");
    move(document.getElementById("previous"), nav);
    move(document.getElementById("next"), nav);
    if (pn && pn.parentNode) move(pn.parentNode.classList.contains("loadingInput") ? pn.parentNode : pn, nav);
    move(document.getElementById("numPages"), nav);
    fillRail();
    fillStrip();
    update();
    window.dispatchEvent(new Event("resize"));
  }

  function leave() {
    if (!on) return;
    on = false;
    putBack();
    for (const b of made) b.remove();
    made = [];
    for (const b of document.querySelectorAll("[data-qs-label]")) {
      b.textContent = b.dataset.qsLabel;
      delete b.dataset.qsLabel;
    }
    const take = document.getElementById("qsTakeoffBtn");
    if (take) take.classList.remove("qsOn");
    strip.classList.remove("show");
    document.body.classList.remove("qsTablet");
    window.dispatchEvent(new Event("resize"));
  }

  // no PDF open yet: the thumbnails button and the rail's tools say so
  // and offer the file picker (on Roger's iPad the thumbnails opened
  // unseen under the first screen, so the button seemed to do nothing)
  function needDoc(e) {
    if (!on || app.pdfDocument) return;
    const t = e.target && e.target.closest &&
      e.target.closest("#sidebarToggleButton, #qsEditBar>button, #qsTabOpts button");
    if (!t) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (window.QSWeb) {
      window.QSWeb.tell(t.id === "sidebarToggleButton" ? "Open a PDF first - its pages show here."
        : "Open a PDF first, then pick a tool.");
    }
    const f = document.getElementById("fileInput");
    if (f) f.click();
  }

  function start() {
    app = window.PDFViewerApplication;
    ICON = window.QSIcons || {};
    css();
    document.addEventListener("click", needDoc, true);
    strip = el("div", "qsTabOpts");
    const sh = el("div");
    sh.className = "qsGroup qsShapes";
    const qs = el("div");
    qs.className = "qsGroup qsQsOpts";
    strip.append(sh, qs);
    ctl = el("div", "qsPageCtl");
    ctl.setAttribute("role", "toolbar");
    ctl.setAttribute("aria-label", "Zoom and pages");
    const sep = el("span");
    sep.className = "qsSep";
    const nav = el("div");
    nav.className = "qsNav";
    nav.style.cssText = "display:flex;align-items:center;gap:2px";
    ctl.append(el("button", "qsTabZoomOut", "−", "Zoom out", () => app.pdfDocument && app.zoomOut()),
               el("button", "qsTabZoomIn", "+", "Zoom in", () => app.pdfDocument && app.zoomIn()),
               el("button", "qsTabFit", "Fit", "Fit the page's width",
                  () => { if (app.pdfDocument) app.pdfViewer.currentScaleValue = "page-width"; }),
               sep, nav);
    document.body.append(strip, ctl);
    const mq = window.matchMedia(TABLET);
    // leaving runs at once (before the phone layout takes the buttons);
    // entering a moment later (after the phone layout has put them back)
    const check = () => (mq.matches ? setTimeout(enter, 0) : leave());
    mq.addEventListener("change", check);
    // controls that arrive later (the edit bar, the takeoff column, PDF.js's options)
    new MutationObserver(() => {
      if (!on) return;
      fillRail();
      fillStrip();
      seePanel();
      update();
    }).observe(document.body, { childList: true });
    new MutationObserver(update).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    const ro = new ResizeObserver(fit);
    ro.observe(strip);
    const tb = document.getElementById("toolbarContainer");
    if (tb) ro.observe(tb);
    const seePanel = () => {
      const p = document.getElementById("qsTakeoffPanel");
      if (!p || p.dataset.tabWatched) return;
      p.dataset.tabWatched = "1";
      ro.observe(p);
      new MutationObserver(update).observe(p, { attributes: true, attributeFilter: ["hidden", "class"] });
    };
    seePanel();
    const note = document.getElementById("qsEditNote");
    if (note) new MutationObserver(update).observe(note, { childList: true, characterData: true, subtree: true });
    document.addEventListener("qsedittool", (e) => {
      tool = (e.detail && e.detail.tool) || null;
      if (SHAPES.includes(tool)) lastShape = tool;
      update();
    });
    app.eventBus.on("annotationeditormodechanged", (e) => {
      mode = (e && e.mode) || 0;
      update();
    });
    window.addEventListener("resize", fit);
    check();
  }

  if (typeof module !== "undefined") {          // the tests, outside a page
    module.exports = { TABLET, MENUS };
    return;
  }
  window.QSTablet = { leave: () => leave() };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(start, 0)).catch((e) => console.error("tablet:", e));
  });
})();
