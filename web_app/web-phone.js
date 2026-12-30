// QuantiSheet on the web - the phone layout (a screen under 700 px wide).
//
// The iPad's layout (web-tablet.js) brought
// down to a phone, with the same tools, names, order and icons (Roger,
// Dec 7: "Do the phone that way. We need consistency"):
//   * a 44 px bar on top: thumbnails, find, page up / page / page down,
//     Fit and More
//   * one slim row of icon tabs along the bottom: Open, Edit, Save PDF,
//     Fill & Sign, Takeoff and More tools (Estimate, Service, Bid Tools
//     and Calculators, in a sheet)
//   * zoom out / in in a small pill on the page's lower right, styled as
//     the iPad's (and pinch, and a double tap)
//   * Edit on: the iPad's tool rail, laid along the bottom in the tabs'
//     place (Done, Select, Text, White-out, Redact, Shapes, Draw,
//     Highlight, Image, Delete, Save Job, Save PDF, Pages), each an icon
//     over its name; the picked tool's options (the four shapes, font,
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
  // the website's toolbar order: the first five on the bottom row, the
  // rest in More tools
  const VIEW = ["qsWebOpen", "qsWebEdit", "qsWebSavePdf", "qsWebSign", "qsTakeoffBtn",
                "qsWebAuto", "qsWebEstimate", "qsWebService", "qsWebBid", "qsWebBidPrep", "qsWebRfi", "qsWebField", "qsWebCount", "qsWeb3D", "qsWebSite", "qsWebChat", "qsWebBidBoard", "qsWebHome", "qsWebSync", "qsWebAsk", "qsWebAiApp", "qsWebPdf", "qsWebMarkups", "qsWebTranslate", "qsWebCalc"];
  const MAIN = 5;
  const SHAPES = ["rect", "ellipse", "line", "arrow", "polygon", "polyline", "cloud", "callout", "note"];
  // the icons, shared with the iPad's layout (web-tablet.js)
  const SVG = (d) => "<svg viewBox='0 0 24 24' width='24' height='24' aria-hidden='true' fill='none' " +
    "stroke='currentColor' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>" + d + "</svg>";
  const ICON = {
    select: SVG("<path d='M6 3l12 9-5.5 1L10 19z'/>"),
    text: SVG("<path d='M5 5h14M12 5v14M9 19h6'/>"),
    whiteout: SVG("<path d='M4 18l6-6 5 5-2 2H5zM10 12l5-5 5 5-5 5'/><path d='M13 21h8'/>"),
    redact: SVG("<rect x='3' y='8' width='18' height='8' rx='1' fill='currentColor'/>"),
    shapes: SVG("<rect x='3' y='12' width='9' height='9' rx='1'/><circle cx='16' cy='8' r='5'/>"),
    15: SVG("<path d='M4 20l4-1 11-11-3-3L5 16zM14 7l3 3'/>"),
    9: SVG("<path d='M14 4l6 6-8 8H8v-4zM8 14l-4 4v2h4'/><path d='M3 22h18'/>"),
    13: SVG("<rect x='3' y='4' width='18' height='16' rx='2'/><circle cx='9' cy='9' r='1.8'/>" +
            "<path d='M3 17l5-5 4 4 3-3 6 6'/>"),
    qsEditDelete: SVG("<path d='M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6'/>"),
    qsEditUndo: SVG("<path d='M9 14L4 9l5-5'/><path d='M4 9h10a6 6 0 0 1 0 12h-3'/>"),
    qsEditRedo: SVG("<path d='M15 14l5-5-5-5'/><path d='M20 9H10a6 6 0 0 0 0 12h3'/>"),
    qsEditJob: SVG("<path d='M12 3v11M7 9l5 5 5-5M4 19h16'/>"),
    qsEditPages: SVG("<path d='M8 3h11v14H8zM5 7v14h11'/>"),
    qsEditFindRedact: SVG("<circle cx='10' cy='10' r='6'/><path d='M14.5 14.5L20 20'/><rect x='7' y='8.5' width='6' height='3' fill='currentColor' stroke='none'/>"),
    qsEditDone: SVG("<path d='M5 12l5 5 9-10'/>"),
    qsEditSavePdf: SVG("<path d='M6 3h9l4 4v14H6z'/><path d='M12 10v7M9 14l3 3 3-3'/>"),
    qsWebOpen: SVG("<path d='M3 7V5h7l2 2h9v12H3z'/><path d='M3 10h18'/>"),
    qsWebEdit: SVG("<path d='M4 20l4-1 11-11-3-3L5 16z'/><path d='M14 7l3 3'/>"),
    qsWebSavePdf: SVG("<path d='M6 3h9l4 4v14H6z'/><path d='M12 10v7M9 14l3 3 3-3'/>"),
    qsWebSign: SVG("<path d='M3 18c3-6 5-9 6-9 2 0-2 8 0 8s3-4 5-4 1 3 3 3 2-1 4-1'/><path d='M3 21h18'/>"),
    qsTakeoffBtn: SVG("<path d='M3 16L16 3l5 5L8 21z'/><path d='M7 12l2 2M10 9l2 2M13 6l2 2'/>"),
    qsWebAuto: SVG("<path d='M3 16L14 5l5 5L8 21z'/><path d='M7 12l2 2M10 9l2 2'/><path d='M18 2l.9 2.1L21 5l-2.1.9L18 8l-.9-2.1L15 5l2.1-.9z'/>"),
    qsMoreTools: SVG("<circle cx='6' cy='12' r='1.6' fill='currentColor'/><circle cx='12' cy='12' r='1.6' fill='currentColor'/>" +
                     "<circle cx='18' cy='12' r='1.6' fill='currentColor'/>"),
    qsWebEstimate: SVG("<rect x='5' y='3' width='14' height='18' rx='2'/><path d='M8 7h8M8 11h2M12 11h2M8 15h2M12 15h2M16 11v4'/>"),
    qsWebService: SVG("<path d='M14 6a4 4 0 0 0 5 5l-9 9a2 2 0 0 1-3-3l9-9a4 4 0 0 0-2-2z'/>"),
    qsWebBid: SVG("<rect x='5' y='4' width='14' height='17' rx='2'/><path d='M9 4V3h6v1M8 10h8M8 14h8M8 18h5'/>"),
    qsWebBidPrep: SVG("<path d='M6 3h9l3 3v15H6z'/><path d='M9 9l1.5 1.5L13 8M9 14l1.5 1.5L13 13M15 9h0M15 14h0'/>"),
    qsWebField: SVG("<path d='M4 7h3l2-3h6l2 3h3v12H4z'/><circle cx='12' cy='13' r='4'/>"),
    qsWebRfi: SVG("<path d='M12 21s-6-5.6-6-11a6 6 0 0 1 12 0c0 5.4-6 11-6 11z'/><path d='M12 7v4M12 13.5h0'/>"),
    qsWebCount: SVG("<circle cx='12' cy='12' r='7'/><path d='M12 5v14M5 12h14'/>"),
    qsWeb3D: SVG("<path d='M12 3l8 4.5v9L12 21l-8-4.5v-9z'/><path d='M4 7.5l8 4.5 8-4.5M12 12v9'/>"),
    qsWebChat: SVG("<path d='M4 5h16v11h-9l-5 4v-4H4z'/><path d='M8 9h8M8 12.5h5'/>"),
    qsWebSite: SVG("<path d='M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z'/><path d='M9 3v15M15 6v15'/>"),
    // a bar chart rising: the bids we win
    qsWebBidBoard: SVG("<path d='M4 20h16'/><rect x='6' y='12' width='3' height='6'/><rect x='11' y='8' width='3' height='10'/>" +
                       "<rect x='16' y='4' width='3' height='14'/>"),
    // a house with a person: leads and homeowners
    qsWebHome: SVG("<path d='M3 11l9-7 9 7'/><path d='M5 10v10h14V10'/><circle cx='12' cy='13' r='2'/><path d='M8.5 20c.5-2 2-3 3.5-3s3 1 3.5 3'/>"),
    // two arrows chasing each other: the same job on every device
    qsWebSync: SVG("<path d='M4 11a8 8 0 0 1 14-4l2 2M20 4v5h-5'/><path d='M20 13a8 8 0 0 1-14 4l-2-2M4 20v-5h5'/>"),
    qsWebMarkups: SVG("<path d='M5 4h14v16H5z'/><path d='M8 8h2M12 8h4M8 12h2M12 12h4M8 16h2M12 16h4'/>"),
    qsWebPdf: SVG("<path d='M7 3h7l4 4v14H7z'/><path d='M14 3v4h4M10 12h5M10 16h5'/>"),
    // a speech bubble with a question mark
    qsWebAiApp: SVG("<rect x='4' y='6' width='16' height='12' rx='3'/><path d='M9 11h0M15 11h0M9.5 14.5h5M12 3v3'/>"),
    qsWebAsk: SVG("<path d='M4 5h16v11H10l-4 3.5V16H4z'/><path d='M10 9.2a2 2 0 1 1 3 1.7c-.7.4-1 .8-1 1.4M12 14.2h0'/>"),
    qsWebTranslate: SVG("<path d='M3 18l4-11 4 11M4.5 14h5'/><path d='M13 12h5m-2-2l2 2-2 2'/><path d='M15 5h6M18 5c0 3-1.5 5-3 6M16.5 8c.8 1.5 2 2.5 4 3'/>"),
    qsWebCalc: SVG("<rect x='5' y='3' width='14' height='18' rx='2'/><path d='M8 6h8v4H8zM8 14h1M12 14h1M16 14h0M8 18h1M12 18h1'/>")
  };
  if (typeof window !== "undefined") window.QSIcons = ICON;
  // PDF.js's own tools that the edit bar carries (its Text is QuantiSheet's)
  const PDFJS = [["editorInkButton", "Draw", 15, "editorInkParamsToolbar",
                  "Draw with a finger"],
                 ["editorHighlightButton", "Highlight", 9,
                  "editorHighlightParamsToolbar", "Highlight words or draw a highlight"],
                 ["editorStampButton", "Image", 13, "editorStampParamsToolbar",
                  "Add a picture"]];
  let app = null, on = false, moved = [], bottom = null, strip = null,
    more = null, sheet = null, fitBtn = null, mode = 0, tools = null, toolsBtn = null,
    tool = null, lastShape = "rect";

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
      B + "#toolbarViewerLeft>.toolbarHorizontalGroup:has(#previous){margin-left:auto}" +
      B + "#toolbarContainer .toolbarButton{height:44px;min-width:44px}" +
      B + "#pageNumber{height:34px;width:46px;font-size:16px;text-align:center}" +
      B + "#numPages{font-size:14px;white-space:nowrap}" +
      B + "#qsFitBtn{margin-left:auto}" +
      B + "#qsFitBtn," + B + "#qsMoreBtn{height:44px;min-width:44px;padding:0 8px;" +
      "border:0;background:none;color:#0e6a60;font:600 15px system-ui,sans-serif;cursor:pointer}" +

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
      // the tabs and the tools: an icon over its name, plain (no boxes),
      // the picked one in QuantiSheet's green, as on the iPad
      B + "#qsBottomBar>button," + B + "#qsEditBar>button{display:flex!important;flex-direction:column;" +
      "align-items:center;justify-content:center;gap:2px;width:100%;min-width:44px;min-height:50px;" +
      "height:auto!important;margin:0!important;padding:3px 1px!important;border:0!important;" +
      "border-radius:10px!important;background:transparent!important;color:#1d2b29!important;" +
      "font:500 11px/1.1 system-ui,-apple-system,sans-serif!important;white-space:nowrap;letter-spacing:-.1px;" +
      "text-align:center;overflow:hidden}" +
      B + "#qsBottomBar>button svg," + B + "#qsEditBar>button svg{display:block;flex:none}" +
      // a narrow phone (an iPhone SE): a long name takes two lines
      "@media (max-width: 374px){" + B + "#qsBottomBar>button," + B + "#qsEditBar>button" +
      "{white-space:normal!important;font-size:10px!important;line-height:1.05!important;letter-spacing:-.2px}}" +
      B + "#qsBottomBar>button:is([aria-pressed=true],.qsOn)," + B + "#qsEditBar>button.on" +
      "{background:#e2f0ee!important;color:#0e6a60!important;font-weight:600!important}" +
      B + "#qsEditBar>button.on{background:#0e6a60!important;color:#fff!important}" +
      B + "#qsEditBar #qsEditDone{color:#0e6a60!important;font-weight:700!important}" +
      B + "#qsEditBar .qsSep{display:none!important}" +
      "#qsEditBar .qsPhoneOnly{display:none}" +
      B + "#qsEditBar .qsPhoneOnly{display:flex}" +
      // the tabs: one row, the website's first five and More tools
      "html body.qsPhone.qsEditing #qsBottomBar,html body.qsPhone.qsSigning #qsBottomBar{display:none}" +
      "html body.qsPhone:not(.qsEditing):not(.qsSigning) #qsBottomBar{display:grid!important;" +
      "grid-template-columns:repeat(auto-fit,minmax(44px,1fr));gap:2px!important;overflow:visible;" +
      "-webkit-mask-image:none;mask-image:none;padding:3px 4px calc(3px + env(safe-area-inset-bottom))!important}" +
      B + "#qsBottomBar #qsWebSavePdf{display:flex!important}" +
      "#qsWebCalc{display:none}" +
      // the tools while editing: seven to a row, all in view, no scrolling
      "html body.qsPhone.qsEditing #qsEditBar{display:grid!important;" +
      "grid-template-columns:repeat(7,minmax(0,1fr));gap:2px!important;overflow:visible;" +
      "-webkit-mask-image:none;mask-image:none;padding:3px 4px calc(3px + env(safe-area-inset-bottom))!important}" +
      // More tools: Estimate, Service, Bid Tools, Calculators in a sheet
      "#qsToolSheet{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.45);" +
      "display:flex;align-items:flex-end}" +
      "#qsToolSheet[hidden]{display:none}" +
      "#qsToolSheet .sheet{width:100%;max-height:80vh;overflow:auto;background:#fff;" +
      "border-radius:14px 14px 0 0;padding:8px 0 calc(8px + env(safe-area-inset-bottom));" +
      "font:16px system-ui,sans-serif;color:#1d2b29}" +
      "#qsToolSheet .head{padding:6px 18px 10px;font:600 13px system-ui,sans-serif;color:#4d5f5c}" +
      "#qsToolSheet .list>button{display:flex!important;align-items:center;gap:14px;width:100%;min-height:52px;" +
      "height:auto!important;margin:0!important;padding:0 18px!important;border:0!important;" +
      "border-top:1px solid #eef2f1!important;border-radius:0!important;background:none!important;" +
      "color:#1d2b29!important;font:16px system-ui,-apple-system,sans-serif!important;text-align:left}" +
      "#qsToolSheet .list>button svg{color:#0e6a60;flex:none}" +
      // the takeoff strip's own buttons, boxes and lists: finger-sized
      B + "#qsTakeoffPanel button{min-height:44px!important;min-width:44px;font-size:15px!important;" +
      "padding:0 12px!important;margin:3px 4px 3px 0!important;box-sizing:border-box}" +
      B + "#qsTakeoffPanel select," + B + "#qsTakeoffPanel input:not([type=checkbox]):not([type=radio])" +
      "{min-height:44px!important;font-size:16px!important;box-sizing:border-box}" +
      B + "#qsTakeoffPanel input[type=checkbox]," + B + "#qsTakeoffPanel input[type=radio]" +
      "{width:24px;height:24px;flex:none;margin:0}" + B + "#qsTakeoffPanel label:has(>input[type=checkbox])," + B + "#qsTakeoffPanel label:has(>input[type=radio])" +
      "{display:flex!important;align-items:center;gap:8px;min-height:44px;margin:0!important;cursor:pointer}" +
      // Estimate, Service and Bid Tools are in More tools: not again
      // in the takeoff strip
      B + "#qsWebEstimate2," + B + "#qsWebService2," + B + "#qsWebBid2{display:none!important}" +
      // zoom out / in on the page's lower right, always in reach
      "#qsZoom{display:none}" +
      B + "#qsZoom{display:flex;align-items:center;gap:0;position:fixed;right:10px;" +
      "bottom:calc(var(--qsViewB,56px) + 10px);z-index:99999;padding:2px 4px;border:1px solid #d5dedc;" +
      "border-radius:12px;background:rgba(255,255,255,.96);box-shadow:0 2px 10px rgba(0,0,0,.12);" +
      "font:15px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "html body.qsPhone.qsNoDoc #qsZoom{display:none}" +
      B + "#qsZoom>button{width:44px;height:44px;border:0;background:none;color:#0e6a60;" +
      "font:600 22px/1 system-ui,sans-serif;padding:0;cursor:pointer}" +
      B + "#qsZoom .qsSep{width:1px;height:26px;background:#d5dedc;margin:0 2px}" +
      B + "#qsZoom .qsNav{display:flex;align-items:center}" +
      B + "#qsZoom .toolbarButton{display:flex!important;height:44px!important;width:44px;min-width:44px}" +
      B + "#qsZoom .loadingInput{display:inline-flex}" +
      B + "#qsZoom #pageNumber{height:40px;width:46px;font-size:16px;text-align:center;box-sizing:border-box}" +
      B + "#qsZoom #numPages{font-size:14px;padding:0 4px;white-space:nowrap}" +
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
      B + "#qsOptStrip .qsShapes{display:none;gap:6px;flex-wrap:wrap}" +
      B + "#qsOptStrip.shapes .qsShapes{display:flex}" +
      B + "#qsOptStrip .qsShapes button{width:52px;height:44px!important;padding:0!important;" +
      "border:1px solid #9fb3b0!important;border-radius:8px!important;background:#fff!important;" +
      "color:#1d2b29!important;font:20px system-ui,sans-serif!important}" +
      B + "#qsOptStrip .qsShapes button[data-edit=cloud]," + B + "#qsOptStrip .qsShapes button[data-edit=callout]," + B + "#qsOptStrip .qsShapes button[data-edit=note]{width:auto;min-width:52px;padding:0 9px!important;font-size:15px!important}" +
      B + "#qsOptStrip .qsShapes button.on{background:#0e6a60!important;color:#fff!important;border-color:#0e6a60!important}" +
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
      // a phone on its side (a short screen): the strip a little taller, so
      // the scale and both rows of measuring tools show without scrolling
      // it (Clear sat under its edge on an iPhone SE on its side)
      "@media (max-height:500px){" + B + "#qsTakeoffPanel.qsLow{height:max(38vh,192px)!important}}" +
      "#qsScaleRow{display:none}" +
      B + "#qsTakeoffPanel.qsLow #qsScaleRow{display:flex;order:-4;gap:6px;align-items:center;flex-wrap:wrap;" +
      "margin:0 0 4px}" +
      B + "#qsTakeoffPanel.qsLow #qsScaleRow select{flex:1 1 140px;max-width:none!important;min-height:44px;font-size:16px}" +
      B + "#qsTakeoffPanel.qsLow :is(#qsScaleNow,#qsSaid){order:-5;margin:0 0 2px!important}" +
      B + "#qsTakeoffPanel.qsLow #qsCal{order:-3}" +
      // the first screen: calm, no empty \"0 of 0\" bar over it
      "html body.qsPhone.qsNoDoc #toolbarContainer{visibility:hidden}" +
      B + "#qsWelcome{inset:0 0 var(--qsBotH,56px) 0!important;" +
      "padding-bottom:calc(32px + env(safe-area-inset-bottom))!important}" +
      // the website's top toolbar is hidden on the first screen, but it
      // still lay over it (z-index 100003) and took the taps meant for the
      // brand strip's logo and Get the app (Dec 15: Get the app did
      // nothing on an iPhone): it lets taps through while hidden
      "html body.qsPhone.qsNoDoc .toolbar{pointer-events:none}" +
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
      "#qsMore a.item{display:flex;align-items:center;box-sizing:border-box;color:#0e6a60;text-decoration:none}" +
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
      if (right && (b.parentNode === bottom || (tools && b.parentNode === tools)) && id !== "qsWebCalc") {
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
    // the first five on the row, then More tools; the rest in its sheet
    let at = toolsBtn;
    if (toolsBtn.parentNode !== bottom) bottom.appendChild(toolsBtn);
    for (let i = MAIN - 1; i >= 0; i--) {
      const b = document.getElementById(VIEW[i]);
      if (!b) continue;
      if (b.parentNode !== bottom || b.nextSibling !== at) move(b, bottom, at);
      label(b, ICON[VIEW[i]]);
      at = b;
    }
    at = null;
    for (let i = VIEW.length - 1; i >= MAIN; i--) {
      const b = document.getElementById(VIEW[i]);
      if (!b) continue;
      if (b.parentNode !== tools || b.nextSibling !== at) move(b, tools, at);
      label(b, ICON[VIEW[i]]);
      at = b;
    }
    toolsBtn.hidden = !tools.children.length;
    edge(bottom);
  }

  // an icon over the button's own name (the name is put back on leave)
  function label(b, icon) {
    // (a button copied from a labelled one - Bid Tools is made from
    // Estimate - carries its marks but not its name)
    if (!b || !icon || (b.dataset.qsLabel !== undefined && b.dataset.qsLabelId === b.id)) return;
    b.dataset.qsLabel = b.textContent;
    b.dataset.qsLabelId = b.id;
    // (a long name can carry a short one for under its icon: data-qs-short)
    b.innerHTML = icon + "<span>" + (b.dataset.qsShort || b.dataset.qsLabel).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])) + "</span>";
  }

  function openTools() {
    const s = document.getElementById("qsToolSheet");
    if (s) s.hidden = false;
  }

  function closeTools() {
    const s = document.getElementById("qsToolSheet");
    if (s) s.hidden = true;
  }

  // Calculators on the phone's bar (on a wider screen they are in
  // Estimate's window, as on the website); only in a build with the engine
  function calcButton() {
    if (document.getElementById("qsWebCalc") || !document.getElementById("qsWebEstimate") ||
        !window.QSCalc || !window.QSCalc.open) return;
    const b = el("button", "qsWebCalc", "Calculators", "Concrete, block, roofing, " +
                 "rebar, steel, earthwork, drywall, paint and the other calculators",
                 () => window.QSCalc.open());
    b.style.cssText = "border:1px solid #0e6a60;background:#fff;color:#0e6a60;cursor:pointer";
    tools.appendChild(b);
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
    // Shapes (its four shapes in the options strip), as on the iPad
    const shapes = el("button", "qsPhShapes", "Shapes", "Rectangle, ellipse, line, arrow, cloud, callout, note", () => {
      const now = SHAPES.includes(tool) ? tool : lastShape;
      const s = document.querySelector("[data-edit=" + now + "]");
      if (s) s.click();
    });
    shapes.className = "qsPhoneOnly";
    bar.insertBefore(shapes, bar.querySelector(".qsPj"));
    // Save PDF beside Save Job (on the website it is always on the toolbar)
    const job = document.getElementById("qsEditJob");
    const save = el("button", "qsEditSavePdf", "Save PDF", "Download the PDF with your edits in it",
                    () => { const s = document.getElementById("qsWebSavePdf"); if (s) s.click(); });
    save.className = "qsPhoneOnly";
    if (job) job.after(save);
    // More tools while editing too: Bid Prep, Bid Tools, PDF Tools and
    // the rest were out of reach in Edit (Dec 8 testing)
    const more = el("button", "qsEditMore", "More tools", "Bid Prep, RFI Pin, Bid Board, Leads & Homeowners, Ask the Project, Estimate, Service, Bid Tools, PDF Tools, Calculators", openTools);
    more.className = "qsPhoneOnly";
    more.dataset.qsShort = "More";      // seven to a row: "More tools" was cut
    bar.appendChild(more);
    bar.addEventListener("scroll", () => edge(bar), { passive: true });
  }

  // the icons on the edit bar's tools (names put back on leave)
  function labelEdit() {
    const bar = document.getElementById("qsEditBar");
    if (!bar) return;
    for (const id of ["select", "text", "whiteout", "redact"]) label(bar.querySelector("[data-edit=" + id + "]"), ICON[id]);
    for (const id of ["qsEditDone", "qsEditDelete", "qsEditUndo", "qsEditRedo", "qsEditJob", "qsEditSavePdf", "qsEditPages", "qsEditFindRedact"]) label(document.getElementById(id), ICON[id]);
    label(document.getElementById("qsEditMore"), ICON.qsMoreTools);
    // Password & Split (web-protect.js) under its icon: "ssword & S" showed
    const ps = document.querySelector("#qsEditProtect>span");
    if (ps && on && ps.dataset.qsFull === undefined) {
      ps.dataset.qsFull = ps.textContent;
      ps.textContent = "Password";
    }
    label(document.getElementById("qsPhShapes"), ICON.shapes);
    for (const m of [15, 9, 13]) label(document.getElementById("qsPj" + m), ICON[m]);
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
    const sh = strip.querySelector(".qsShapes");
    for (const id of SHAPES) {
      const b = document.querySelector("#qsEditBar [data-edit=" + id + "]");
      if (b) move(b, sh);
    }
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
    const note = document.getElementById("qsEditNote");
    const pj = mode === 9 || mode === 13 || mode === 15;
    const show = on && editing && (pj || !!tool || !!(note && note.textContent));
    strip.classList.toggle("show", show);
    strip.classList.toggle("pj", pj);
    strip.classList.toggle("shapes", !pj && SHAPES.includes(tool));
    for (const b of strip.querySelectorAll("[data-edit]")) b.classList.toggle("on", b.dataset.edit === tool);
    const shb = document.getElementById("qsPhShapes");
    if (shb) shb.classList.toggle("on", SHAPES.includes(tool));
    const panel = document.getElementById("qsTakeoffPanel");
    const take = document.getElementById("qsTakeoffBtn");
    if (take) take.classList.toggle("qsOn", on && !!panel && !panel.hidden);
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
      ["Features & How-To Guide", "Every tool and how to use it", false,
       () => window.QSWeb && window.QSWeb.openGuide && window.QSWeb.openGuide()],
      ["Document properties", "", true, () => click("documentProperties")]];
    for (const [t, title, needPdf, f] of items) {
      if (t === "Service tools" && !(window.QSCalc && window.QSCalc.openService)) continue;
      const b = el("button", null, t, title, () => { closeMore(); f(); });
      b.className = "item";
      if (needPdf) b.dataset.pdf = "1";
      box.appendChild(b);
    }
    // the source code of this build (AGPL-3.0; web-qs.js has the address)
    if (window.QSWeb && window.QSWeb.sourceUrl) {
      const src = el("a", "qsMoreSource", "Source code (AGPL-3.0)", "The source code of this version (GNU AGPL-3.0)");
      src.className = "item";
      src.href = window.QSWeb.sourceUrl();
      src.target = "_blank";
      src.rel = "noopener";
      src.addEventListener("click", () => closeMore());
      box.appendChild(src);
    }
    // the Terms of Use, the same page as the website's (Dec 28)
    if (window.QSWeb && window.QSWeb.termsUrl) {
      const tm = el("a", "qsMoreTerms", "Terms of Use", "QuantiSheet's Terms of Use");
      tm.className = "item";
      tm.href = window.QSWeb.termsUrl;
      tm.target = "_blank";
      tm.rel = "noopener";
      tm.addEventListener("click", () => closeMore());
      box.appendChild(tm);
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
    labelEdit();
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
    closeTools();
    putBack();
    for (const b of document.querySelectorAll("[data-qs-label]")) {
      b.textContent = b.dataset.qsLabel;
      delete b.dataset.qsLabel;
      delete b.dataset.qsLabelId;
    }
    for (const sp of document.querySelectorAll("[data-qs-full]")) {
      sp.textContent = sp.dataset.qsFull;
      delete sp.dataset.qsFull;
    }
    const take = document.getElementById("qsTakeoffBtn");
    if (take) take.classList.remove("qsOn");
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
    zoom.setAttribute("role", "toolbar");
    zoom.setAttribute("aria-label", "Zoom and pages");
    // (on a phone the page's place stays on the top bar: a wider pill
    // covered too much of the drawing and took its taps)
    zoom.append(el("button", "qsZoomOut", "−", "Zoom out", () => app.pdfDocument && app.zoomOut()),
                el("button", "qsZoomIn", "+", "Zoom in", () => app.pdfDocument && app.zoomIn()));
    document.body.appendChild(zoom);
    // More tools: the website's tools after the first five, in a sheet
    toolsBtn = el("button", "qsMoreTools", "More tools", "Estimate, Service, Bid Tools, Bid Prep, Bid Board, Leads & Homeowners, Ask the Project, PDF Tools, Translate, Calculators", openTools);
    label(toolsBtn, ICON.qsMoreTools);
    const ts = el("div", "qsToolSheet");
    ts.hidden = true;
    const tbox = el("div");
    tbox.className = "sheet";
    const thead = el("div", null, "More tools");
    thead.className = "head";
    tools = el("div");
    tools.className = "list";
    tbox.append(thead, tools);
    ts.appendChild(tbox);
    // a tool picked (its own click runs) or a tap outside: the sheet closes
    ts.addEventListener("click", (e) => {
      if (e.target === ts || (e.target.closest && e.target.closest(".list>button"))) setTimeout(closeTools, 0);
    });
    document.body.appendChild(ts);
    strip = el("div", "qsOptStrip");
    const shg = el("div");
    shg.className = "qsShapes";
    const qs = el("div");
    qs.className = "qsQsOpts";
    strip.append(shg, qs);
    document.addEventListener("qsedittool", (e) => {
      tool = (e.detail && e.detail.tool) || null;
      if (SHAPES.includes(tool)) lastShape = tool;
      updateStrip();
    });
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
      labelEdit();
      fillStrip();
      scaleRow();
    });
    const right = document.getElementById("toolbarViewerRight");
    if (right) watch.observe(right, { childList: true });
    watch.observe(bottom, { childList: true });
    watch.observe(tools, { childList: true });     // Bid Tools is born beside Estimate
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
      new MutationObserver(updateStrip).observe(p, { attributes: true, attributeFilter: ["hidden", "class"] });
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
