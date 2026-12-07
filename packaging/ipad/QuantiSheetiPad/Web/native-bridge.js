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
      "#qsEditBar button,#qsEditBar select{min-height:44px!important;min-width:44px}");
    parent.appendChild(style);
  }

  // One touch layout everywhere in the app. The web app switches to its
  // finger layout (44 px top bar, big labelled buttons along the bottom)
  // when the page is under 700 CSS px wide. A phone held upright already
  // is; an iPad, or a phone on its side, would get the desktop toolbar with
  // 28 px buttons. There the page is laid out 699 px wide and scaled up to
  // the screen, so every button gets bigger instead of smaller.
  const TOUCH_WIDTH = 699;
  function wideScreen() {
    const s = window.screen || {};
    const short = Math.min(s.width || 0, s.height || 0);
    const long = Math.max(s.width || 0, s.height || 0);
    const landscape = window.matchMedia &&
      window.matchMedia("(orientation: landscape)").matches;
    return short > TOUCH_WIDTH || (landscape && long > TOUCH_WIDTH);
  }
  function applyTouchViewport() {
    if (LEGACY) return;
    const meta = document.querySelector('meta[name="viewport"]');
    if (!meta) return;
    const want = wideScreen()
      ? "width=" + TOUCH_WIDTH + ", user-scalable=no, viewport-fit=cover"
      : "width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover";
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

  enableViewportFitCover();
  applyTouchViewport();
  installChromeCss();
  document.addEventListener("DOMContentLoaded", () => {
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
        if (window.QSWeb && window.QSWeb.setName) window.QSWeb.setName(name);
        await app.open({ data: bytes, originalUrl: name });
        post({ type: "opened", name: name, size: size });
        return true;
      } catch (e) {
        post({ type: "openError", name: name, message: String(e && e.message || e) });
        return false;
      }
    },

    // tell native about the page (used by the launch test)
    reportReady() {
      viewerReady().then(() => {
        // The touch layout starts with Edit off, the same on iPhone and
        // iPad (the wide desktop layout starts with it on). web-qs.js
        // decides one step after PDF.js is ready, so check a moment later.
        setTimeout(() => {
          const touch = window.matchMedia &&
            window.matchMedia("(max-width: 699px)").matches;
          const app = window.PDFViewerApplication;
          const edit = document.getElementById("qsWebEdit");
          if (!LEGACY && touch && document.body.classList.contains("qsEditing") &&
              !(app && app.pdfDocument)) {
            // what web-qs.js setEditing(app, false) does with no PDF open
            document.body.classList.remove("qsEditing");
            if (edit) edit.setAttribute("aria-pressed", "false");
          }
        }, 600);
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
      post({ type: "exportBegin", id: id, name: name, mime: blob.type || "", size: bytes.length });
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

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => bridge.reportReady(), { once: true });
  } else {
    bridge.reportReady();
  }
})();
