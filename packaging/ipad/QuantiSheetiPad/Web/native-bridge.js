// QuantiSheet iPad shell <-> web app bridge (injected by the native app
// into the PDF.js viewer page at document start, main frame only).
//
// Native -> web:  window.QSNativeBridge.openBegin(name)
//                 window.QSNativeBridge.openChunk(base64)
//                 window.QSNativeBridge.openEnd()   -> opens the PDF with
//                   PDFViewerApplication.open({ data }) (the same entry
//                   web-jobs.js uses for "Recent jobs").
// Web -> native:  window.webkit.messageHandlers.qs.postMessage({...})
//                 ready | opened | openError | export | log
// Exports: every QuantiSheet web download is an <a download> pointing at a
// blob: URL that is clicked programmatically. Those clicks are caught here
// and the bytes are sent to the native share sheet instead.
(function () {
  "use strict";
  if (window.QSNativeBridge) return;
  // Debug builds only: -QSLegacyLayout shows build 6's page for
  // before/after test screenshots (none of the touch changes below).
  const LEGACY = !!window.__qsLegacyLayout;

  // The native shell is edge-to-edge. viewport-fit=cover makes
  // env(safe-area-inset-*) non-zero so the web UI can clear the notch
  // and the home indicator. Claude's web phone fixes can rely on this.
  function enableViewportFitCover() {
    const head = document.head || document.documentElement;
    if (!head) return;
    let meta = document.querySelector('meta[name="viewport"]');
    if (!meta) {
      meta = document.createElement("meta");
      meta.setAttribute("name", "viewport");
      meta.setAttribute("content",
        "width=device-width, initial-scale=1, viewport-fit=cover");
      head.appendChild(meta);
      return;
    }
    const c = meta.getAttribute("content") || "";
    if (!/viewport-fit\s*=/.test(c)) {
      meta.setAttribute("content",
        (c.replace(/\s*$/, "") + (c ? ", " : "") + "viewport-fit=cover"));
    }
  }

  // The finger layout (body.qsPhone, a page under 700 CSS px; on an iPad
  // the native view zooms the page so it is one too). Run B (Dec 7) found
  // Calibrate below the bottom of the screen on iPhone, half the bottom
  // bar and most of the edit bar scrolled out of sight, and a 36 px
  // "Service tools". Here:
  //   * the takeoff strip starts like the Windows Takeoff tab: Set Scale
  //     and Calibrate first, then Length, Area, Count..., then the name
  //   * the bottom bar shows every tool, four to a row (as web 1.1.60-w6b)
  //   * the edit bar wraps onto rows instead of scrolling sideways
  //   * zoom out / in buttons on the page (added below if the web build
  //     has none)
  // (html:root outranks web-phone.js's own "html body.qsPhone" rules)
  // Web 1.1.60-w6j and later bring their own phone layout (one slim
  // bottom row with "More tools", the iPad's Adobe-style layout), marked by
  // #qsMoreTools. These rules stand aside for it, as the iPad rules stand
  // aside for body.qsTablet; a local check (Dec 7) showed them cramping
  // w6j's bottom row and pushing Set Scale / Calibrate off an iPhone SE.
  const P = "html:root body.qsPhone:not(:has(#qsMoreTools)) ";
  const TOUCH_CSS =
    "#qsWebOpenBig,#qsWebServiceBig,#qsWebCalcBig,#qsWebSampleBig,#qsWebSiteBig{min-height:44px!important}" +
    // w7t's newer toolbar buttons copy Bid Tools' look but not its height:
    // 29 pt on a 13-inch iPad on its side (run 49045173213, Dec 13)
    "#qsWebRfi,#qsWebChat,#qsWeb3D,#qsWebField,#qsWebSite,#qsWebCount{min-height:44px!important;box-sizing:border-box}" +
    // w6p's PDF Tools copies Bid Tools' look but not its height: 29 pt on
    // a 13-inch iPad on its side (run 47972411340, Dec 8)
    "#qsWebPdf,#qsWebPdf2,#qsWebBidPrep,#qsWebBidPrep2{min-height:44px!important;box-sizing:border-box}" +
    // web w8g (Dec 17): the error reports / usage statistics bar and its
    // Privacy Choices window (web-telemetry.js) - finger-sized buttons
    "#qsTelemetryBar button,#qsTelemetryOk,#qsTelemetryChoices,#qsTelemetrySave,[aria-label='Privacy Choices'] button" +
    "{min-height:44px!important;box-sizing:border-box}" +
    // bottom bar: all in view
    "html:root body.qsPhone:not(:has(#qsMoreTools)):not(.qsEditing) #qsBottomBar{display:grid!important;" +
    "grid-template-columns:repeat(4,minmax(0,1fr));gap:6px!important;overflow:visible!important;" +
    "-webkit-mask-image:none!important;mask-image:none!important}" +
    P + "#qsBottomBar>button{width:100%;padding:0 2px!important;font-size:14px!important;" +
    "overflow:hidden;text-overflow:ellipsis}" +
    // edit bar: rows, nothing out of sight
    P + "#qsEditBar{flex-wrap:wrap!important;overflow:visible!important;row-gap:6px!important;" +
    "-webkit-mask-image:none!important;mask-image:none!important}" +
    P + "#qsEditBar>*{flex:1 0 auto!important}" +
    P + "#qsEditBar .qsSep{display:none!important}" +
    // takeoff strip: scale first, the Windows order
    P + "#qsTakeoffPanel.qsLow{flex-direction:row!important;flex-wrap:wrap!important;" +
    "align-content:flex-start;align-items:center;padding-top:6px!important}" +
    P + "#qsTakeoffPanel.qsLow>*{flex:0 0 100%;box-sizing:border-box}" +
    // a short screen (iPhone SE: 647 pt under the status bar): a taller
    // strip so Length, Area and Count show under the scale row
    "@media (max-height: 700px){" + P + "#qsTakeoffPanel.qsLow{height:46vh!important}}" +
    P + "#qsTakeoffPanel.qsLow>div:first-child{display:none}" +
    P + "#qsTakeoffPanel.qsLow>#qsScaleNow{order:-9;margin:0 0 2px!important}" +
    P + "#qsTakeoffPanel.qsLow>#qsSaid{order:-8}" +
    P + "#qsTakeoffPanel.qsLow>#qsPreset{order:-7;flex:0 0 auto;max-width:none!important}" +
    P + "#qsTakeoffPanel.qsLow>button[data-tool=calibrate]{order:-7;flex:0 0 auto}" +
    P + "#qsTakeoffPanel.qsLow>label:has(#qsEvery){order:-7;flex:0 0 auto}" +
    P + "#qsTakeoffPanel.qsLow>#qsCal{order:-6}" +
    P + "#qsTakeoffPanel.qsLow>#qsTools{order:-5;margin-top:2px!important}" +
    P + "#qsTakeoffPanel.qsLow>#qsNameRow{order:-4}" +
    P + "#qsTakeoffPanel input:not([type=checkbox]):not([type=radio])," + P + "#qsTakeoffPanel select" +
    "{min-height:44px!important;font-size:16px!important;box-sizing:border-box}" +
    // Estimate, Service and Bid Tools are on the bottom bar: not twice
    P + "#qsWebEstimate2," + P + "#qsWebService2," + P + "#qsWebBid2{display:none!important}" +
    P + "#qsTakeoffPanel label{display:inline-flex!important;align-items:center;gap:6px;" +
    "min-height:44px;margin:0 8px 0 0!important}" +
    // zoom out / in on the page's lower right (as web 1.1.60-w6b)
    "html:root body:not(:has(#qsMoreTools)) #qsZoom{display:none}" +
    P + "#qsZoom{display:flex;flex-direction:column;gap:8px;position:fixed;right:10px;" +
    "bottom:calc(var(--qsViewB,56px) + 12px);z-index:99999}" +
    "html:root body.qsPhone:not(:has(#qsMoreTools)).qsNoDoc #qsZoom{display:none}" +
    P + "#qsZoom button{width:44px;height:44px;border-radius:22px;border:1px solid #9fb3b0;" +
    "background:rgba(255,255,255,.92);color:#0e6a60;font:600 24px/1 system-ui,sans-serif;" +
    "box-shadow:0 1px 4px rgba(0,0,0,.25);padding:0;cursor:pointer}";

  // The iPad (a page 700 CSS px or wider): a Windows-style toolbar on top
  // (Roger, Dec 7: "Windows-style top toolbar" for iPad). Two 48 px rows,
  // every button at least 44 x 44:
  //   row 1, the Windows Home tab's order: Open, Edit, Save PDF, Takeoff,
  //          Estimate, Service, Bid Tools (+ PDF.js's tools while
  //          editing, and the >> menu)
  //   row 2: thumbnails, find, previous / next, page, zoom
  // The edit bar sits under it (web-edit.js measures the toolbar), and
  // the takeoff column down the right starts with Set Scale / Calibrate.
  // Web 1.1.60-w6d brings its own iPad layout (body.qsTablet, Dec 7); then
  // these rules stand aside and the web build's toolbar is used.
  const W = "html.qsApp body:not(.qsPhone):not(.qsTablet) ";
  const WIDE_CSS =
    "@media (min-width: 700px){" +
    W + "{--toolbar-height:96px}" +
    W + "#toolbarContainer{height:96px!important}" +
    W + "#toolbarContainer #toolbarViewer{flex-wrap:wrap!important;height:96px!important;" +
    "align-content:flex-start;justify-content:flex-start!important}" +
    W + "#toolbarViewerRight{order:-1;flex:0 0 100%!important;height:48px;box-sizing:border-box;" +
    "justify-content:flex-start!important;align-items:center;gap:4px;padding:0 6px!important;" +
    "overflow-x:auto;overflow-y:hidden;border-bottom:1px solid #d5dedc}" +
    W + "#toolbarViewerLeft," + W + "#toolbarViewerMiddle{height:48px;align-items:center;" +
    "position:static!important;transform:none!important;inset:auto!important}" +
    W + "#toolbarViewerMiddle{margin-left:auto}" +
    W + "#toolbarContainer .toolbarButton{height:44px!important;min-width:44px!important;" +
    "width:auto!important}" +
    W + "#toolbarContainer .toolbarButton::before{inset-inline-start:50%!important;" +
    "top:50%!important;transform:translate(-50%,-50%)}" +
    W + "#pageNumber{height:40px;width:56px;font-size:16px;text-align:center}" +
    W + "#numPages{font-size:14px;white-space:nowrap}" +
    W + "#scaleSelectContainer{display:flex!important}" +
    W + "#scaleSelect{height:44px;font-size:15px}" +
    // one Text tool: the edit bar's (it changes the PDF's own words);
    // PDF.js's add-a-text-box "T" was a second, different Text
    W + "#editorFreeText," + W + "#editorModeSeparator{display:none!important}" +
    W + "#qsWebOpen," + W + "#qsWebEdit," + W + "#qsWebSavePdf," + W + "#qsTakeoffBtn," +
    W + "#qsWebEstimate," + W + "#qsWebService," + W + "#qsWebBid{display:inline-block!important;" +
    "height:44px!important;min-width:44px;padding:0 12px!important;margin:0!important;" +
    "font:600 15px system-ui,sans-serif!important;border-radius:8px!important;flex:none}" +
    W + "#qsWebSavePdf{display:inline-block!important}" +
    W + "#editorModeButtons{gap:2px}" +
    W + "#qsEditBar{gap:6px!important;padding:6px!important}" +
    W + "#qsEditBar select," + W + "#qsEditBar input{height:44px!important;font-size:16px!important}" +
    W + "#qsEditBar input[type=color]{width:52px}" +
    // takeoff column: below the toolbar, scale first
    W + "#qsTakeoffPanel:not(.qsLow){width:340px!important;display:flex;flex-wrap:wrap;" +
    "align-content:flex-start;align-items:center}" +
    W + "#qsTakeoffPanel:not(.qsLow)[hidden]{display:none!important}" +
    "html.qsApp body:not(.qsPhone):not(.qsTablet):not(.qsEditing) #qsTakeoffPanel:not(.qsLow){top:96px!important}" +
    W + "#qsTakeoffPanel:not(.qsLow)>*{flex:0 0 100%;box-sizing:border-box}" +
    W + "#qsTakeoffPanel:not(.qsLow)>div:first-child{order:-10;font-size:15px}" +
    W + "#qsTakeoffPanel:not(.qsLow)>#qsScaleNow{order:-9}" +
    W + "#qsTakeoffPanel:not(.qsLow)>#qsSaid{order:-8}" +
    W + "#qsTakeoffPanel:not(.qsLow)>#qsPreset{order:-7;flex:0 0 auto;max-width:none!important}" +
    W + "#qsTakeoffPanel:not(.qsLow)>button[data-tool=calibrate]{order:-7;flex:0 0 auto}" +
    W + "#qsTakeoffPanel:not(.qsLow)>label:has(#qsEvery){order:-7}" +
    W + "#qsTakeoffPanel:not(.qsLow)>#qsCal{order:-6}" +
    W + "#qsTakeoffPanel:not(.qsLow)>#qsTools{order:-5}" +
    W + "#qsTakeoffPanel:not(.qsLow)>#qsNameRow{order:-4}" +
    W + "#qsTakeoffPanel label{display:inline-flex!important;align-items:center;gap:8px;min-height:44px}" +
    W + "#qsTakeoffPanel input[type=checkbox]{width:24px;height:24px}" +
    W + "#qsTakeoffPanel input:not([type=checkbox]):not([type=radio])," + W + "#qsTakeoffPanel select" +
    "{min-height:44px!important;font-size:16px!important;box-sizing:border-box}" +
    // Estimate, Service and Bid Tools are on the toolbar: not twice
    W + "#qsWebEstimate2," + W + "#qsWebService2," + W + "#qsWebBid2{display:none!important}" +
    "}";

  function addZoomButtons() {
    if (LEGACY || document.getElementById("qsZoom") || !document.body) return;
    const app = window.PDFViewerApplication;
    const box = document.createElement("div");
    box.id = "qsZoom";
    for (const [id, text, title, fn] of [["qsZoomIn", "+", "Zoom in", "zoomIn"],
                                         ["qsZoomOut", "\u2212", "Zoom out", "zoomOut"]]) {
      const b = document.createElement("button");
      b.type = "button"; b.id = id; b.textContent = text; b.title = title;
      b.setAttribute("aria-label", title);
      b.addEventListener("click", () => { if (app && app.pdfDocument) app[fn](); });
      box.appendChild(b);
    }
    document.body.appendChild(box);
  }

  // No iOS text-selection / callout menu on chrome. Inputs, the PDF text
  // layer and annotation editors still allow the usual callout.
  function installChromeCss() {
    if (document.getElementById("qsNativeChromeCss")) return;
    const parent = document.head || document.documentElement;
    if (!parent) return;
    const style = document.createElement("style");
    style.id = "qsNativeChromeCss";
    style.textContent =
      "html,body{overscroll-behavior:none;-webkit-touch-callout:none}" +
      "input,textarea,[contenteditable],.textLayer,.annotationLayer," +
      ".annotationEditorLayer,.canvasWrapper{-webkit-touch-callout:default}" +
      (LEGACY ? "" :
      // fingers, not a mouse: the takeoff tools (Set Scale, Calibrate,
      // Length, Area, Count...) and the edit bar get 44 px buttons
      "#qsTakeoffPanel button,#qsTakeoffPanel select{min-height:44px!important;" +
      "min-width:44px;font-size:15px!important;padding:0 14px!important;" +
      "margin:3px 4px 3px 0!important;border-radius:8px!important}" +
      "#qsTakeoffPanel input{min-height:36px;font-size:16px}" +
      "#qsTakeoffPanel input[type=checkbox]{width:22px;height:22px;min-height:0;vertical-align:middle}" +
      "#qsTakeoffPanel label{padding:4px 0}" +
      "#qsEditBar button,#qsEditBar select{min-height:44px!important;min-width:44px}" +
      TOUCH_CSS + WIDE_CSS);
    parent.appendChild(style);
  }

  // One touch layout everywhere in the app. The web app switches to its
  // finger layout when the page is under 700 CSS px wide. On a screen
  // wider than that (an iPad, a phone on its side) the native web view
  // zooms the page (WKWebView.pageZoom, TouchWebView in
  // WebViewController.swift) so it is 699 CSS px wide and every button
  // gets bigger. Build 1.1.60 (6)'s way, a width=699 viewport, was
  // ignored on iPad (run B: Takeoff stayed 62x28 pt in the desktop bar).
  function applyTouchViewport() {
    if (LEGACY) return;
    const meta = document.querySelector('meta[name="viewport"]');
    if (!meta) return;
    const want = "width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover";
    if (meta.getAttribute("content") !== want) meta.setAttribute("content", want);
  }

  // The Windows app's names for the scale tools: "Set Scale" and
  // "Calibrate" (the web panel says "Set scale..." and "By two points").
  function windowsNames() {
    const panel = document.getElementById("qsTakeoffPanel");
    if (LEGACY || !panel || panel.dataset.qsNames) return;
    panel.dataset.qsNames = "1";
    const cal = panel.querySelector("button[data-tool=calibrate]");
    if (cal) cal.textContent = "Calibrate";
    const first = panel.querySelector("#qsPreset option[value='']");
    if (first) first.textContent = "Set Scale\u2026";
  }
  document.addEventListener("DOMContentLoaded", () => {
    if (!document.body || !window.MutationObserver) return;
    new MutationObserver(windowsNames).observe(document.body, { childList: true });
    windowsNames();
  }, { once: true });

  // html.qsApp: rules that apply only inside the app (WIDE_CSS)
  function markApp() {
    if (!LEGACY && document.documentElement) document.documentElement.classList.add("qsApp");
  }
  markApp();
  enableViewportFitCover();
  applyTouchViewport();
  installChromeCss();
  document.addEventListener("DOMContentLoaded", () => {
    markApp();
    enableViewportFitCover();
    applyTouchViewport();
    installChromeCss();
  }, { once: true });
  if (window.matchMedia) {
    const mq = window.matchMedia("(orientation: landscape)");
    const on = () => setTimeout(applyTouchViewport, 0);
    if (mq.addEventListener) mq.addEventListener("change", on);
    else if (mq.addListener) mq.addListener(on);
  }

  function post(msg) {
    try {
      window.webkit.messageHandlers.qs.postMessage(msg);
    } catch (e) { /* not in the native shell */ }
  }

  function toBase64(bytes) {
    let s = "";
    const step = 0x8000;
    for (let i = 0; i < bytes.length; i += step) {
      s += String.fromCharCode.apply(null, bytes.subarray(i, i + step));
    }
    return btoa(s);
  }

  function fromBase64(b64) {
    const s = atob(b64);
    const out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
    return out;
  }

  function viewerReady() {
    const app = window.PDFViewerApplication;
    if (app && app.initializedPromise) return app.initializedPromise.then(() => app);
    return new Promise((resolve) => {
      const onLoaded = () => {
        const a = window.PDFViewerApplication;
        if (a && a.initializedPromise) {
          document.removeEventListener("webviewerloaded", onLoaded);
          a.initializedPromise.then(() => resolve(a));
        }
      };
      document.addEventListener("webviewerloaded", onLoaded);
      // the event may already have fired before this script ran
      onLoaded();
    });
  }

  let chunks = [];
  let pendingName = "";
  // A PDF the web app opened by itself (Recent jobs, its own file input) is
  // not the file iOS handed over, so Save PDF must not write over that file.
  let nativeOpening = false;
  let watchingDocs = false;
  function watchDocs(app) {
    if (watchingDocs || !app || !app.eventBus) return;
    watchingDocs = true;
    app.eventBus.on("documentloaded", () => {
      if (!nativeOpening) post({ type: "foreignDoc" });
    });
  }

  const bridge = {
    version: 1,

    openBegin(name) {
      chunks = [];
      pendingName = name || "document.pdf";
    },

    openChunk(b64) {
      chunks.push(fromBase64(b64));
    },

    async openEnd() {
      const parts = chunks;
      chunks = [];
      let size = 0;
      for (const p of parts) size += p.length;
      const bytes = new Uint8Array(size);
      let off = 0;
      for (const p of parts) { bytes.set(p, off); off += p.length; }
      const name = pendingName;
      try {
        const app = await viewerReady();
        watchDocs(app);
        if (window.QSWeb && window.QSWeb.setName) window.QSWeb.setName(name);
        nativeOpening = true;
        await app.open({ data: bytes, originalUrl: name });
        await new Promise((r) => setTimeout(r, 1500));
        nativeOpening = false;
        post({ type: "opened", name: name, size: size });
        return true;
      } catch (e) {
        nativeOpening = false;
        post({ type: "openError", name: name, message: String(e && e.message || e) });
        return false;
      }
    },

    // tell native about the page (used by the launch test)
    reportReady() {
      viewerReady().then((readyApp) => {
        watchDocs(readyApp);
        // Whether Edit starts on or off is the web build's rule, the
        // same in the app as on the website (Dec 7: on everywhere).
        addZoomButtons();
        post({
          type: "ready",
          href: location.href,
          qsWeb: !!window.QS_WEB,
          hasOpen: !!(window.PDFViewerApplication && window.PDFViewerApplication.open)
        });
      });
    }
  };
  window.QSNativeBridge = bridge;

  // ---- Open a PDF --------------------------------------------------------
  // The web app's Open buttons click PDF.js's hidden <input id="fileInput">.
  // In the app that goes to the native Files picker (PDFs only) instead of
  // WebKit's upload menu; the PDF comes back through openBegin/openEnd.
  function inNativeShell() {
    return !!(window.webkit && window.webkit.messageHandlers &&
              window.webkit.messageHandlers.qs);
  }
  const origInputClick = HTMLInputElement.prototype.click;
  HTMLInputElement.prototype.click = function () {
    if (!LEGACY && this.type === "file" && this.id === "fileInput" && inNativeShell()) {
      post({ type: "pickPDF" });
      return undefined;
    }
    return origInputClick.apply(this, arguments);
  };

  // ---- exports -----------------------------------------------------------
  function blobBytes(blob) {
    if (blob.arrayBuffer) return blob.arrayBuffer();
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(r.result);
      r.onerror = () => reject(r.error);
      r.readAsArrayBuffer(blob);
    });
  }

  async function sendExport(anchor) {
    const href = anchor.href;
    let name = anchor.getAttribute("download") || "QuantiSheet.pdf";
    try {
      const blob = await (await fetch(href)).blob();
      const bytes = new Uint8Array(await blobBytes(blob));
      const id = "x" + Date.now() + Math.random().toString(16).slice(2);
      // data-qs-print: Print Preview's print-ready PDF, for the app's own
      // print screen (AirPrint / Android's print service) instead of Save
      post({ type: "exportBegin", id: id, name: name, mime: blob.type || "", size: bytes.length,
             print: anchor.hasAttribute("data-qs-print") });
      const step = 3 * 1024 * 1024;          // 3 MB raw -> 4 MB base64
      for (let i = 0; i < bytes.length; i += step) {
        post({ type: "exportChunk", id: id, data: toBase64(bytes.subarray(i, i + step)) });
      }
      post({ type: "exportEnd", id: id });
    } catch (e) {
      post({ type: "log", message: "export failed: " + (e && e.message || e) });
    }
  }

  function isBlobDownload(a) {
    return a && a.tagName === "A" && a.hasAttribute("download") &&
      typeof a.href === "string" && a.href.indexOf("blob:") === 0;
  }

  // Programmatic a.click() also fires a click event, so the same anchor can
  // reach both hooks; handle each anchor element once.
  const handled = new WeakSet();
  function takeExport(a) {
    if (handled.has(a)) return;
    handled.add(a);
    sendExport(a);
  }

  const origClick = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (isBlobDownload(this)) {
      takeExport(this);
      return undefined;
    }
    return origClick.apply(this, arguments);
  };

  document.addEventListener("click", (evt) => {
    const a = evt.target && evt.target.closest ? evt.target.closest("a[download]") : null;
    if (isBlobDownload(a)) {
      evt.preventDefault();
      evt.stopPropagation();
      takeExport(a);
    }
  }, true);

  // ---- source code (AGPL-3.0) -------------------------------------------
  // PyMuPDF is AGPL-3.0, so the app offers its source. The native About
  // sheet has the links to this build's public tags (app and web build).
  // A link to the public source repo inside the page (web w6l and later)
  // opens that sheet too; until then the bridge adds one to the welcome
  // screen and to the >> / More menu.
  document.addEventListener("click", (evt) => {
    const t = evt.target && evt.target.closest ?
      evt.target.closest("#qsAppSource, #qsAppSourceBtn, a[href*='github.com/Jondou6/quantisheet-source' i]") : null;
    if (!t) return;
    evt.preventDefault();
    evt.stopPropagation();
    post({ type: "about" });
  }, true);

  // In the app the start screen says "QuantiSheet", not "QuantiSheet Web"
  // (Roger, Dec 8). Only the title's own text changes; the version line
  // (a child span) stays.
  function appTitle() {
    const t = document.getElementById("qsWelcomeTitle");
    const n = t && t.firstChild;
    if (n && n.nodeType === 3 && n.nodeValue.trim() === "QuantiSheet Web") {
      n.nodeValue = "QuantiSheet";
    }
  }
  function addSourceLinks() {
    appTitle();
    if (LEGACY || !document.body) return;
    const hasOwn = document.querySelector("a[href*='github.com/Jondou6/quantisheet-source' i]");
    const title = document.getElementById("qsWelcomeTitle");
    if (title && title.parentElement && !hasOwn && !document.getElementById("qsAppSource")) {
      const a = document.createElement("a");
      a.id = "qsAppSource";
      a.href = "#";
      a.textContent = "Source code (AGPL-3.0) and licences";
      a.style.cssText = "display:inline-flex;align-items:center;min-height:44px;padding:0 12px;" +
        "color:#0e6a60;font:500 14px system-ui,sans-serif;text-decoration:underline";
      title.parentElement.appendChild(a);
    }
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsAppSourceBtn")) {
      const b = document.createElement("button");
      b.id = "qsAppSourceBtn";
      b.type = "button";
      b.className = "toolbarButton labeled";
      b.title = "Source code (AGPL-3.0) and licences";
      const span = document.createElement("span");
      span.textContent = "Source code (AGPL-3.0)";
      b.appendChild(span);
      menu.appendChild(b);
    }
  }
  let sourceTimer = 0;
  function watchForSourceLinks() {
    addSourceLinks();
    if (!document.body || window.__qsSourceObserver) return;
    window.__qsSourceObserver = new MutationObserver(() => {
      appTitle();
      if (sourceTimer) return;
      sourceTimer = setTimeout(() => { sourceTimer = 0; addSourceLinks(); }, 300);
    });
    window.__qsSourceObserver.observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", watchForSourceLinks, { once: true });
  } else {
    watchForSourceLinks();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => bridge.reportReady(), { once: true });
  } else {
    bridge.reportReady();
  }
})();
