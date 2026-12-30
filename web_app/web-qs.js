// QuantiSheet on the web: a web version for phones and tablets, on
// quantisheet.com. Mozilla's PDF.js viewer with the
// browser add-on's takeoff column (../takeoff.js, shared with the add-on).
//
// The PDF is opened from this device and stays on it: nothing is
// uploaded, there is no account and no server behind this page. Takeoff
// is kept in this browser (per file) until it is cleared.
//
// Two ways out:
//   * Quantities (CSV) - the totals, quantities only;
//   * Save for QuantiSheet - a small file (<name>.pdf.qsweb.json) to put
//     beside the PDF; QuantiSheet on a PC takes the measurements in when
//     it opens that PDF and works the quantities out itself;
//   * Save PDF - Edit
//     shows PDF.js's own tools (text, drawing, highlight, picture) on any
//     screen, and Save PDF downloads the PDF with those edits in it.
(function () {
  let fileName = "drawing.pdf";
  let nextName = null;                 // a recent job opened from this browser
  if (typeof window !== "undefined") window.QS_WEB = true;   // takeoff.js

  function setUp() {
    const o = window.PDFViewerApplicationOptions;
    o.set("defaultUrl", "");            // no sample document
    o.set("enableScripting", false);    // scripts inside a PDF never run
    o.set("isEvalSupported", false);
    o.set("externalLinkTarget", 2);     // links in a PDF open a new tab
    o.set("disableHistory", true);
    o.set("annotationEditorMode", 0);   // the editing tools are on
    // a phone: a PDF with bookmarks doesn't open with the outline over the
    // page; the sidebar button still opens it
    if (window.matchMedia && matchMedia("(max-width: 699px)").matches) {
      o.set("sidebarViewOnLoad", 0);
    }
    // a phone's toolbar: page number, zoom, Open and Takeoff - the PDF
    // editing buttons and the presentation/print/save buttons move out
    // of the way (they are still in the menu at the right)
    const css = document.createElement("style");
    css.textContent = "@media (max-width: 699px){#editorModeButtons," +
      "#editorModeSeparator,#printButton,#downloadButton,#print," +
      "#download,#presentationMode,#viewBookmark,#openFile" +
      "{display:none!important}" +
      "#qsWebOpen,#qsTakeoffBtn,#qsWebEdit,#qsWebSavePdf,#qsWebEstimate" +
      "{padding:0 7px!important}" +
      // Edit pressed: the editing tools come back, on a row of their own
      "body.qsEditing #editorModeButtons{display:flex!important}" +
      "body.qsEditing #toolbarViewer{flex-wrap:wrap;height:auto}" +
      "#qsWebSavePdf{display:none}body.qsEditing #qsWebSavePdf" +
      "{display:inline-block}}" +
      "#qsWebEdit[aria-pressed=true]{background:#0e6a60!important;" +
      "color:#fff!important}" +
      // the toolbar (and the tool option pop-ups under it) sit above the
      // takeoff column (z-index 100000), which otherwise covered them
      ".toolbar{z-index:100003!important}" +
      // Edit shows/hides the editing tools on every screen width
      "body:not(.qsEditing) #editorModeButtons," +
      "body:not(.qsEditing) #editorModeSeparator{display:none!important}" +
      // before a PDF is open PDF.js keeps the tools disabled; a click on
      // one then reaches the row, which asks for a PDF (see addButtons)
      "#editorModeButtons button:disabled{pointer-events:none}" +
      // one Text tool: QuantiSheet's own (Edit's Text) changes the PDF's
      // words or adds new ones; PDF.js's second "Text" stays hidden
      // (chief's buyer test, Dec 16). Callout and Note add worded markups.
      "#editorFreeTextButton{display:none!important}" +
      // a mid-size window (a laptop at 150%, a half-screen window): our
      // four buttons pushed the editing tools off the right edge, where
      // they can't be clicked. Zoom, print and download step aside (zoom
      // with Ctrl +/-, print and download stay in the >> menu, and Save
      // PDF downloads) so the tools stay on screen.
      "@media (min-width: 700px) and (max-width: 959px){" +
      "#scaleSelectContainer,#printButton,#downloadButton" +
      "{display:none!important}" +
      "#qsWebOpen,#qsTakeoffBtn,#qsWebEdit,#qsWebSavePdf,#qsWebEstimate" +
      "{padding:0 6px!important;margin:0 1px!important}}";
    // the toolbar always fits the phone's width: under 430 px the zoom box
    // goes (pinch to zoom); under 360 px (iPhone SE) the search and page
    // arrows too (they're in the menu)
    css.textContent += "@media (max-width: 429px){#toolbarViewerMiddle{display:none!important}}" +
      "@media (max-width: 359px){#mainContainer{min-width:0!important}" +
      "#previous,#next,#numPages,#toolbarViewerLeft .toolbarButtonWithContainer{display:none!important}" +
      "#qsWebOpen,#qsTakeoffBtn,#qsWebEdit{padding:0 5px!important}}";
    document.head.appendChild(css);
    const app = window.PDFViewerApplication;
    // (one step later than takeoff.js's own start, so its column exists)
    app.initializedPromise.then(() => null).then(() => {
      addButtons(app);
      sourceMenu();
      // one rule on every screen (Dec 7, 1.1.60-w6c): Edit starts on, the
      // editing tools showing; Edit (Done on a phone) hides them.
      // Not on a phone (Dec 9, the App Store's w6p): there the editing
      // tools take the bottom bar's place, so they hid Open, Fill & Sign,
      // Takeoff and More tools (Estimate, Calculators) from the first
      // screen on. A phone starts on its main tools; Edit is one tap
      setEditing(app, !phone());
      document.addEventListener("click", (e) => {
        // (Edit asked for with no PDF open, then something else tapped)
        const b = e.target && e.target.closest && e.target.closest("button");
        if (b && b.id !== "qsWebEdit") wantEdit = false;
      }, true);
      welcome(app, true);
      app.eventBus.on("documentloaded", () => opened(app));
    }).catch((e) => console.error("web:", e));
  }

  // the file's own name, and a key for its kept takeoff: name + pages +
  // the PDF's own fingerprint, so two different files of one name differ
  // Dec 16 (a buyer's test: the tab's title repeated the project name
  // about 15 times): the same words said again are said once; long
  // titles are cut
  function tidyTitle(t) {
    let s = String(t || "").replace(/\s+/g, " ").trim();
    for (let n = 1; n < 6; n++) {                     // "A A A" -> "A"
      const again = s.replace(/(\b.{3,80}?)(?:[\s\-|:,;]+\1\b)+/g, "$1");
      if (again === s) break;
      s = again;
    }
    const parts = [];
    for (const p of s.split(/\s+[-|]\s+/)) if (!parts.some((q) => q.toLowerCase() === p.toLowerCase())) parts.push(p);
    s = parts.join(" - ");
    return s.length > 90 ? s.slice(0, 87).trimEnd() + "…" : s;
  }
  let titleWatch = null;
  function watchTitle() {
    if (titleWatch || typeof MutationObserver === "undefined") return;
    const fix = () => { const t = tidyTitle(document.title); if (t && t !== document.title) document.title = t; };
    const el = document.querySelector("title");
    if (!el) return;
    titleWatch = new MutationObserver(fix);
    titleWatch.observe(el, { childList: true, characterData: true, subtree: true });
    fix();
  }

  function opened(app) {
    watchTitle();
    welcome(app, false);
    // the editor reloading the same PDF after a page change: same file,
    // same name, same takeoff
    if (window.QSEdit && window.QSEdit.reloading) return;
    // a phone: Edit was tapped with no PDF open, and here is the PDF
    if (wantEdit) setEditing(app, true);
    wantEdit = false;
    const doc = app.pdfDocument;
    fileName = cleanName(nextName || app._docFilename || app._title || "drawing.pdf");
    nextName = null;
    const fp = (doc && doc.fingerprints && doc.fingerprints[0]) || "";
    if (window.QSTakeoff) {
      window.QSTakeoff.useKey("file:" + fileName + ":" +
                              (doc ? doc.numPages : 0) + ":" + fp);
    }
    if (sampleWanted) sampleReady();
  }

  // ---- the practice drawing (Dec 11: a visitor with no PDF can measure
  // a room or a wall in two clicks). A made-up floor plan in the build
  // (sample/practice-floor-plan.pdf, made by build_web_app.py), opened
  // with its scale already set. Nothing is fetched from anywhere else.
  const SAMPLE_NAME = "Practice floor plan (made up).pdf";
  const SAMPLE_SCALE = { page: 0, all: true, ppu: 18, unit: "ft",
                         name: "1/4\" = 1'-0\" (practice drawing)" };
  let sampleWanted = false;
  function openSample(app) {
    sampleWanted = true;
    nextName = SAMPLE_NAME;
    const url = new URL("../../sample/practice-floor-plan.pdf", document.baseURI).href;
    Promise.resolve(app.open({ url })).catch((e) => {
      sampleWanted = false;
      nextName = null;
      console.error("sample:", e);
      tell("The practice drawing couldn't be opened.");
    });
  }
  function sampleReady() {
    sampleWanted = false;
    const t = window.QSTakeoff;
    if (!t) return;
    // the scale is set unless this browser already has one for it (the
    // visitor's own measurements on it are kept)
    const d = t.data();
    if (!d.scales.length) t.load({ scales: [SAMPLE_SCALE], marks: d.marks }, { keepOffer: true });
    if (t.open) t.open();
    tell("A made-up practice drawing, scale 1/4\" = 1'-0\" already set. " +
         "Pick Length or Area in the takeoff panel and click on the plan.");
  }

  function cleanName(name) {
    let n = String(name).split(/[\\/]/).pop().replace(/[<>:"|?*]/g, "_");
    if (!/\.pdf$/i.test(n)) n += ".pdf";
    return n.slice(-150);
  }

  function button(id, text, title, onClick) {
    const b = document.createElement("button");
    b.id = id;
    b.type = "button";
    b.textContent = text;
    b.title = title;
    b.style.cssText = "margin:0 2px;padding:0 10px;height:28px;border:1px " +
      "solid #0e6a60;border-radius:4px;background:#fff;color:#0e6a60;" +
      "font:600 13px system-ui,sans-serif;cursor:pointer;white-space:nowrap";
    b.addEventListener("click", onClick);
    return b;
  }

  // the toolbar keeps one short button (a phone's toolbar has little
  // room); the two downloads sit at the top of the takeoff column
  function addButtons(app) {
    const right = document.getElementById("toolbarViewerRight");
    if (right) {
      const open = button("qsWebOpen", "Open", "Open a PDF on this device",
                          () => pick(app));
      const edit = button("qsWebEdit", "Edit", "Edit the PDF: change its " +
                          "words, white-out, redact, shapes, pages, notes, " +
                          "drawing and pictures",
                          () => editClicked(app));
      edit.setAttribute("aria-pressed", "false");
      const save = button("qsWebSavePdf", "Save PDF", "Download the PDF " +
                          "with your edits in it", () => savePdf(app));
      right.insertBefore(save, right.firstChild);
      right.insertBefore(edit, right.firstChild);
      right.insertBefore(open, right.firstChild);
    }
    // an editing tool picked: the takeoff tool steps aside (and takeoff.js
    // turns editing off when a takeoff tool is picked)
    app.eventBus.on("annotationeditormodechanged", (e) => {
      if (e && e.mode > 0) stopTakeoff();
    });
    // an editing tool clicked with no PDF open (the tools are greyed out
    // until one is): say so and open the file picker, never a dead click
    const tools = document.getElementById("editorModeButtons");
    if (tools) {
      tools.addEventListener("click", () => {
        if (!app.pdfDocument) needPdf(app);
      });
    }
    const panel = document.getElementById("qsTakeoffPanel");
    if (!panel) return;
    const row = document.createElement("div");
    row.style.cssText = "margin:0 0 6px 0;display:flex;flex-wrap:wrap;gap:4px";
    row.append(
      button("qsWebJob", "Save Job", "Download the job: the PDF with your " +
             "edits and takeoff inside. It opens here again or in QuantiSheet " +
             "on a PC", () => window.QSJobs && window.QSJobs.saveJob()),
      button("qsWebCsv", "Quantities (CSV)",
             "Download the totals as a spreadsheet file", () => saveCsv()),
      button("qsWebChest", "Tool Chest",
             "Saved tools: tap one to measure under its name",
             () => window.QSTools && window.QSTools.open()),
      button("qsWeb3d", "3D Check",
             "The page's takeoff stood up in 3D, to spot what was measured " +
             "twice or missed", () => window.QS3D && window.QS3D.open()),
      button("qsWebSave", "Save for QuantiSheet",
             "Download a small file to put beside the PDF; QuantiSheet on " +
             "a PC takes the measurements in", () => saveMarks()));
    panel.insertBefore(row, panel.firstChild.nextSibling);
  }

  // a takeoff tool's layer lies over the page and takes the clicks: an
  // editing tool needs it put away (guarded: an older cached takeoff.js
  // has no stop())
  function stopTakeoff() {
    const t = window.QSTakeoff;
    if (t && typeof t.stop === "function") t.stop();
  }

  // Edit with no PDF open: the tools can't work yet, so Edit stays on
  // and the file picker opens; the tools come on when the PDF loads
  function editClicked(app) {
    if (!app.pdfDocument) {
      // (a phone keeps its main tools until the PDF is open)
      wantEdit = phone();
      setEditing(app, !wantEdit);
      needPdf(app);
      return;
    }
    setEditing(app);
  }

  // the phone layout's screen (web-phone.js: under 700 px wide)
  let wantEdit = false;
  function phone() {
    return !!window.matchMedia && window.matchMedia("(max-width: 699px)").matches;
  }

  function needPdf(app) {
    tell("Open a PDF first to add text, drawing or pictures.");
    pick(app);
  }

  // Edit: on a phone the editing tools are hidden until asked for; on a
  // wider screen they are always there and Edit also shows Save PDF
  function setEditing(app, on) {
    const b = document.getElementById("qsWebEdit");
    on = on === undefined ? !document.body.classList.contains("qsEditing")
      : on;
    document.body.classList.toggle("qsEditing", on);
    if (b) b.setAttribute("aria-pressed", on ? "true" : "false");
    if (on) stopTakeoff();
    if (!on && app.pdfViewer && app.pdfViewer.annotationEditorMode > 0) {
      app.eventBus.dispatch("switchannotationeditormode",
                            { source: window, mode: 0 });
    }
    return on;
  }

  // the PDF with its edits, as a download (PDF.js writes the edits in)
  function savePdf(app) {
    if (!app.pdfDocument) return tell("Open a PDF first.");
    const edits = app.pdfDocument.annotationStorage.size;
    if (window.QSEdit && window.QSEdit.save) {
      // the full editor: the PDF's own text and pages changed too
      tell("Saving the PDF with your edits…");
      return window.QSEdit.save(fileName).then((r) => {
        if (r && r.redact && window.QSRedact) tell(window.QSRedact.savedText(r.redact));
        if (r && r.unlocked) {
          tell("Saved your edits as an unlocked copy, " + r.savedAs + ". The locked PDF you opened wasn't changed.");
        }
        if (r && r.covered) {
          tell("Saved. " + r.covered + " changed text" + (r.covered > 1 ? "s were" : " was") +
               " covered with white (the old words are still in the file there).");
        }
        return r;
      }).catch((e) => {
        console.error("save:", e);
        tell("The PDF couldn't be saved: " + (e && e.message));
      });
    }
    app.downloadOrSave();
    tell(edits ? "Saving the PDF with your edits…"
      : "Saving the PDF (no edits yet).");
    return edits;
  }

  function pick(app) {
    const input = document.getElementById("fileInput");
    if (input) input.click();
    else app.eventBus.dispatch("openfile", { source: window });
  }

  // ---- Christmas (Dec 12) --------------------------------------------------
  // "Merry Christmas" in green with a Santa hat on that line, and "Jesus is
  // the Reason For The Season" under it, on the first screen from Dec 1 to
  // Jan 6 on the device's own calendar, as on quantisheet.com (chief, Dec 12:
  // the hat on the Merry Christmas line only, never on the QuantiSheet name
  // or icon). It goes away by itself on Jan 7 and comes back on Dec 1.
  // To take it out for good: set XMAS_ON to false (one line).
  const XMAS_ON = true;
  const XMAS_GREEN = "#1f6b3a";               // quantisheet.com's .xmas-greet
  function christmas(d) {
    if (!XMAS_ON) return false;
    d = d || new Date();
    return d.getMonth() === 11 || (d.getMonth() === 0 && d.getDate() <= 6);
  }
  // the hat itself: red, with a white brim and bobble, drawn (no picture
  // file, so it is the same in the website and inside the apps)
  function santaHat(width) {
    // a canvas: nothing is loaded, and it is sharp on any screen
    const height = Math.round(width * 40 / 48), dpr = window.devicePixelRatio || 1;
    const c = document.createElement("canvas");
    c.width = Math.round(width * dpr);
    c.height = Math.round(height * dpr);
    c.style.width = width + "px";
    c.style.height = height + "px";
    c.setAttribute("aria-hidden", "true");
    c.className = "qsSantaHat";
    const g = c.getContext("2d");
    if (!g) return c;
    g.scale(width * dpr / 48, width * dpr / 48);   // drawn on a 48 x 40 grid
    g.lineWidth = 1;
    // the red cone, its tip flopping over to the right
    const cone = new Path2D("M5 31 C7 18 15 6 28 5 C36 4.5 42 9 42 17 C42 21 40 24 39 25 " +
                            "C38 19 35 15 31 15 C33 21 36 26 39 31 Z");
    g.fillStyle = "#c8102e"; g.strokeStyle = "#8f0b20";
    g.fill(cone); g.stroke(cone);
    g.strokeStyle = "#e2405a"; g.lineWidth = 2; g.lineCap = "round";
    g.stroke(new Path2D("M14 13 C18 9 23 7 28 7"));
    // the white fur brim and the bobble
    g.lineWidth = 1; g.fillStyle = "#ffffff"; g.strokeStyle = "#c9d3d1";
    const brim = new Path2D("M6.5 28 H37.5 A4.5 4.5 0 0 1 37.5 37 H6.5 A4.5 4.5 0 0 1 6.5 28 Z");
    g.fill(brim); g.stroke(brim);
    g.beginPath(); g.arc(40, 27, 5, 0, Math.PI * 2); g.fill(); g.stroke();
    return c;
  }
  // where the top of a capital sits, in px below the top of a line box of
  // this font and line height (measured, so the hat's brim lands on the
  // letter on every system font; an estimate if the browser can't say)
  // (and the middle of the "M", from the line's left edge)
  function capTop(font, px, lineHeight) {
    const g = document.createElement("canvas").getContext("2d");
    let asc = 0.92 * px, desc = 0.24 * px, cap = 0.71 * px, mid = 0.42 * px;
    if (g) {
      g.font = font;
      const m = g.measureText("M");
      if (m.fontBoundingBoxAscent) { asc = m.fontBoundingBoxAscent; desc = m.fontBoundingBoxDescent; }
      if (m.actualBoundingBoxAscent) cap = m.actualBoundingBoxAscent;
      if (m.width) mid = m.width / 2;
    }
    return { top: (lineHeight - (asc + desc)) / 2 + asc - cap, mid: mid };
  }
  // the two lines under the title; the Santa hat is worn by the "M" of
  // "Merry": its brim sits on top of the letter, tilted a little, touching
  // the top of the M with no gap (chief, Dec 15). Only on this line, never
  // on the QuantiSheet name or icon; nothing outside the season.
  function christmasLines() {
    if (!christmas()) return null;
    const phone = window.innerWidth < 700;      // a phone: a little smaller
    const px = phone ? 19 : 23, lh = Math.round(px * 1.2);
    const size = phone ? 23 : 28;               // the hat's width
    const font = "600 " + px + "px system-ui,-apple-system,sans-serif";
    // the hat drawing is 48 x 40; mirrored, the brim's middle is at x 22
    // and its bottom edge at y 37 (flipped about that middle, so it stays put)
    const hatH = Math.round(size * 40 / 48);
    const brimX = size * 22 / 48, brimY = hatH * 37 / 40;
    const at = capTop(font, px, lh), top = at.top;
    const sink = Math.max(1, Math.round(px * 0.06));   // fur over the letter's top
    const lift = Math.max(0, Math.ceil(brimY - sink - top) + 2);  // room above the line
    const box = document.createElement("div");
    box.id = "qsXmas";
    box.style.cssText = "display:flex;flex-direction:column;align-items:center;gap:2px;" +
      "margin-top:" + (phone ? 2 : 4) + "px;max-width:100%";
    const merry = document.createElement("div");
    merry.id = "qsXmasMerry";
    merry.style.cssText = "position:relative;display:inline-block;white-space:nowrap;font:" + font +
      ";letter-spacing:-0.015em;line-height:" + lh + "px;color:" + XMAS_GREEN +
      ";padding-top:" + lift + "px";
    // the words stay one piece of text (VoiceOver reads "Merry Christmas");
    // the hat is placed over the M by measuring it
    merry.appendChild(document.createTextNode("Merry Christmas"));
    const hat = santaHat(size);
    hat.id = "qsXmasHat";
    hat.style.cssText += ";position:absolute;left:" + (at.mid - brimX).toFixed(1) +
      "px;top:" + (lift + top + sink - brimY).toFixed(1) + "px;transform-origin:" + brimX.toFixed(1) +
      "px " + brimY.toFixed(1) + "px;transform:rotate(-8deg) scaleX(-1);pointer-events:none";
    merry.appendChild(hat);
    const reason = document.createElement("div");
    reason.id = "qsXmasReason";
    reason.textContent = "Jesus is the Reason For The Season";
    reason.style.cssText = "font:600 " + (phone ? 15 : 18) + "px system-ui,-apple-system,sans-serif;" +
      "letter-spacing:-0.01em;line-height:1.25;color:" + XMAS_GREEN + ";text-align:center";
    box.append(merry, reason);
    return box;
  }
  window.QSXmas = { on: christmas, hat: santaHat };
  // Help: the guide for this version (iPad, iPhone, Android and the
  // website share it), a PDF beside the page
  const GUIDE = "../../help/QuantiSheet-Features-and-How-To.pdf";
  // the Android app has a guide of its own (its Open, Save and install
  // are Android's); the app is known by the object it gives the page
  const GUIDE_ANDROID = "../../help/QuantiSheet-Features-and-How-To-Android.pdf";
  function openGuide(app) {
    const show = (file) => {
      nextName = "QuantiSheet Features and How-To Guide.pdf";
      return Promise.resolve(app.open({ url: new URL(file, document.baseURI).href }));
    };
    const none = () => { nextName = null; tell("This copy doesn't have the guide."); };
    // a copy without the Android guide still has the shared one
    if (window.QSAndroid) show(GUIDE_ANDROID).catch(() => show(GUIDE).catch(none));
    else show(GUIDE).catch(none);
  }

  // the first screen: one big button, and what happens to the file
  function welcome(app, show) {
    let box = document.getElementById("qsWelcome");
    if (!show) {
      if (box) box.remove();
      return;
    }
    if (box) return;
    box = document.createElement("div");
    box.id = "qsWelcome";
    box.style.cssText = "position:fixed;inset:32px 0 0 0;z-index:90000;" +
      "display:flex;flex-direction:column;align-items:center;" +
      // "safe": when a short phone can't fit it all, it starts at the top
      // and scrolls, never cut off above the screen
      "justify-content:safe center;overflow-y:auto;gap:14px;padding:24px;text-align:center;" +
      "background:#f6f8f7;color:#1d2b29;font:15px system-ui,sans-serif";
    const h = document.createElement("div");
    // "QuantiSheet Web" and the build's version (Roger, Dec 7: so the
    // build that is live can be told at a glance). The build stamps the
    // version on each script's address (?v=...), so it is right on every
    // build and nothing is fetched for it
    h.id = "qsWelcomeTitle";
    h.textContent = "QuantiSheet Web";
    h.style.cssText = "font:700 26px system-ui,sans-serif;color:#0e6a60";
    const ver = document.createElement("span");
    ver.id = "qsWebVersion";
    ver.style.cssText = "display:block;margin-top:4px;font:500 15px system-ui,sans-serif;color:#4d5f5c";
    h.appendChild(ver);
    const v = buildVersion();
    if (v) ver.textContent = "Version " + v;
    // QuantiSheet is one of the QuantiSuite apps: one quiet line under
    // the version
    const suite = document.createElement("span");
    suite.id = "qsWelcomeSuite";
    suite.textContent = "Part of QuantiSuite";
    suite.style.cssText = "display:block;margin-top:2px;font:500 13px system-ui,sans-serif;color:#4d5f5c";
    h.appendChild(suite);
    const xmas = christmasLines();
    const p = document.createElement("div");
    p.textContent = "Open a plan, set its scale and measure lengths, " +
      "areas and counts - or add text, drawing and pictures and save " +
      "the PDF.";
    const b = button("qsWebOpenBig", "Open a PDF", "Open a PDF on this device",
                     () => pick(app));
    b.style.height = "44px";
    b.style.fontSize = "16px";
    b.style.padding = "0 22px";
    b.style.background = "#0e6a60";
    b.style.color = "#fff";
    // no PDF to hand: a made-up practice drawing, its scale set
    const sample = button("qsWebSampleBig", "Try Sample Floor Plan",
                          "Open a made-up practice drawing with its scale " +
                          "already set, to try measuring", () => openSample(app));
    sample.style.height = "40px";
    sample.style.padding = "0 18px";
    sample.style.margin = "0";
    const sampleNote = document.createElement("div");
    sampleNote.id = "qsWebSampleNote";
    sampleNote.textContent = "A practice drawing (made up): measure a room or a wall in two clicks.";
    sampleNote.style.cssText = "color:#4d5f5c;font-size:12px;margin-top:-8px";
    const note = document.createElement("div");
    note.textContent = "Your PDF stays on this device. Nothing is uploaded.";
    note.style.cssText = "color:#4d5f5c;font-size:13px;max-width:30em";
    // the service desk's tools need no PDF (web-calc.js)
    const svc = button("qsWebServiceBig", "Service tools", "Work orders, agreements, refrigerant log and the other service tools",
                       () => window.QSCalc && window.QSCalc.openService());
    // the construction calculators need no PDF either (chief, Dec 9: a
    // user looked for them on the first screen); beside Service tools
    const calc = button("qsWebCalcBig", "Calculators", "Concrete, block, roofing, rebar, steel, " +
                        "earthwork, drywall, paint and the other calculators - no PDF needed",
                        () => window.QSCalc && window.QSCalc.open && window.QSCalc.open());
    // a site from an address, no PDF needed (web-site.js, Dec 12)
    const site = button("qsWebSiteBig", "Aerial Site Takeoff", "A free aerial photo of a site by address, " +
                        "measured for paving, striping, lawn care and snow - no PDF needed",
                        () => window.QSSite && window.QSSite.open && window.QSSite.open("photo"));
    const tools = document.createElement("div");
    tools.id = "qsWelcomeTools";
    tools.style.cssText = "display:flex;flex-wrap:wrap;justify-content:center;gap:10px";
    for (const t of [calc, svc, site]) {
      t.style.height = "44px";            // a finger's size
      t.style.padding = "0 16px";
      t.style.margin = "0";
      tools.appendChild(t);
    }
    // the Features and How-To Guide ships with the build (help/, put there
    // by tools/build_web_app.py) and opens here like any other PDF: it is
    // read from beside this page, nothing is sent
    const guide = button("qsWebGuideBig", "Features & How-To Guide",
                         "Every tool and how to use it, as a PDF that opens here",
                         () => openGuide(app));
    guide.style.height = "44px";
    guide.style.padding = "0 16px";
    guide.style.margin = "0";
    const src = sourceLink("qsWelcomeSource");
    src.style.cssText = "display:inline-flex;align-items:center;min-height:44px;padding:0 10px;" +
      "color:#0e6a60;font-size:13px";
    // who makes QuantiSheet (the desktop's Help > About says the same)
    const dev = document.createElement("div");
    dev.id = "qsWelcomeDeveloper";
    dev.textContent = "\u00a9 2026 " + DEVELOPER;
    dev.style.cssText = "color:#4d5f5c;font-size:12px";
    // and at the foot, beside it, a quiet link to QuantiSuite and its
    // other apps (in the same row, so the first screen is no taller)
    const foot = document.createElement("div");
    foot.id = "qsWelcomeFoot";
    foot.style.cssText = "display:flex;flex-wrap:wrap;justify-content:center;align-items:center;" +
      "column-gap:4px;color:#4d5f5c;font-size:12px";
    // the two links stay together on one line; on a phone they go
    // under the copyright line instead of wrapping apart
    const lead = document.createElement("span");
    lead.className = "qsFootDot";
    lead.textContent = "\u00b7";
    lead.setAttribute("aria-hidden", "true");
    const links = document.createElement("span");
    links.id = "qsWelcomeSuiteLinks";
    links.style.cssText = "display:inline-flex;align-items:center;white-space:nowrap";
    [["qsWelcomeSuiteLink", "QuantiSuite", SUITE_URL, "QuantiSuite, the family of apps QuantiSheet belongs to"],
     ["qsWelcomeSuiteApps", "QuantiSuite apps", SUITE_URL + "#apps", "The other QuantiSuite apps: QuantiCalc, QuantiOps, Morpheus, QuantiLink and more"]]
      .forEach(([id, text, href, title], i) => {
        if (i) {
          const dot = document.createElement("span");
          dot.textContent = "\u00b7";
          dot.setAttribute("aria-hidden", "true");
          links.appendChild(dot);
        }
        const a = document.createElement("a");
        a.id = id;
        a.href = href;
        a.target = "_blank";
        a.rel = "noopener";
        a.title = title;
        a.textContent = text;
        a.style.cssText = "display:inline-flex;align-items:center;padding:4px 6px;" +
          "color:#0e6a60;text-decoration:none";
        links.appendChild(a);
      });
    foot.append(dev, lead, links);
    box.append(h);
    if (xmas) box.append(xmas);
    box.append(p, b, sample, sampleNote, tools, guide, note, src, foot);
    // nothing on it is squeezed when it has to scroll: it scrolls instead
    if (!document.getElementById("qsWelcomeNoShrink")) {
      const st = document.createElement("style");
      st.id = "qsWelcomeNoShrink";
      // a finger's size for the QuantiSuite links on a touch screen only,
      // so the first screen is no taller on a computer
      st.textContent = "#qsWelcome>*{flex-shrink:0}" +
        "@media (pointer:coarse){#qsWelcomeFoot a{min-height:44px;padding:0 8px}}" +
        "@media (max-width:699px){#qsWelcomeFoot{flex-direction:column}#qsWelcomeFoot .qsFootDot{display:none}}";
      document.head.appendChild(st);
    }
    document.body.appendChild(box);
    // the first screen starts under the edit tools when they show (a
    // computer starts with Edit on), so its top - the brand strip on the
    // website - is never hidden behind them
    const fitTop = () => {
      if (!box.isConnected) { window.removeEventListener("resize", fitTop); return; }
      const bar = document.getElementById("qsEditBar");
      const cs = bar && getComputedStyle(bar);
      const r = cs && cs.display !== "none" && cs.position === "fixed" ? bar.getBoundingClientRect() : null;
      box.style.top = Math.max(32, r && r.height ? Math.round(r.bottom) : 32) + "px";
    };
    fitTop();
    window.addEventListener("resize", fitTop);
    if (typeof MutationObserver !== "undefined") {
      const mo = new MutationObserver(() => box.isConnected ? fitTop() : mo.disconnect());
      mo.observe(document.body, { attributes: true, attributeFilter: ["class"], childList: true });
    }
    // this browser's recent jobs (web-jobs.js), when there are any
    if (window.QSJobs && window.QSJobs.fillRecent) window.QSJobs.fillRecent();
  }

  // ---- the source code (AGPL-3.0) -----------------------------------------
  // The web app runs PyMuPDF (GNU AGPL) in the browser, so each build points
  // at its own source: the public repository's tag v<version>, as the
  // desktop's Help > About does (app/legal.py). The build stamps its version
  // on each script's address (?v=...); without one (a copy not made by the
  // build) the link goes to the repository itself.
  const SOURCE_URL = "https://github.com/Jondou6/quantisheet-source";
  // The developer and publisher, the same name as the desktop's Help > About
  // (app/legal.py PUBLISHER legal_name; tests/test_legal_nov25.py keeps the
  // two the same).
  const DEVELOPER = "Allstate Services LLC";
  // the family of apps QuantiSheet is part of (the start screen's links)
  const SUITE_URL = "https://quantisuite.com/";
  // The Terms of Use (Dec 28): one text for the website and every version
  // (app/legal_terms.py is the desktop's copy, from this same page)
  const TERMS_URL = "https://quantisheet.com/terms.html";
  function termsLink(id, cls) {
    const a = document.createElement("a");
    a.id = id;
    if (cls) a.className = cls;
    a.href = TERMS_URL;
    a.target = "_blank";
    a.rel = "noopener";
    a.title = "QuantiSheet's Terms of Use, the same for the website and every version";
    const t = document.createElement("span");
    t.textContent = "Terms of Use";
    a.appendChild(t);
    return a;
  }
  function buildVersion() {
    const me = document.querySelector("script[src*='web-qs.js']");
    return me ? new URL(me.src, document.baseURI).searchParams.get("v") || "" : "";
  }
  function sourceUrl() {
    const v = buildVersion();
    return v ? SOURCE_URL + "/tree/v" + v : SOURCE_URL;
  }
  function sourceLink(id, cls) {
    const a = document.createElement("a");
    a.id = id;
    if (cls) a.className = cls;
    a.href = sourceUrl();
    a.target = "_blank";
    a.rel = "noopener";
    a.title = "QuantiSheet is free software under the GNU AGPL-3.0: the source code of this version";
    const t = document.createElement("span");
    t.textContent = "Source code (AGPL-3.0)";
    a.appendChild(t);
    return a;
  }
  // the last row of the menu at the right (>> on a computer and an iPad)
  function sourceMenu() {
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (!menu || document.getElementById("qsSourceMenu")) return;
    const a = sourceLink("qsSourceMenu", "toolbarButton labeled");
    a.style.textDecoration = "none";
    menu.appendChild(a);
    const tm = termsLink("qsTermsMenu", "toolbarButton labeled");
    tm.style.textDecoration = "none";
    menu.appendChild(tm);
    menuIcons();
    new MutationObserver(menuIcons).observe(menu, { childList: true, subtree: true });
  }
  // PDF.js draws a menu row's icon as a square filled with the text
  // colour and cut to the icon's shape; a row of ours has no shape, so it
  // showed the whole square, solid black (Dec 10). Each of ours gets its
  // own small drawing instead (rows other files add later too).
  const MENU_ICONS = {
    // a page with a folded corner
    qsPdfMenu: "<path d='M4 1.7h5l3.3 3.3v9.3H4z'/><path d='M9 1.7V5h3.3'/><path d='M6.2 8h4M6.2 10.2h4M6.2 12.4h2.4'/>",
    // a ruler with a spark
    qsAutoMenu: "<path d='M1.9 10.9l6.9-6.9 3.2 3.2-6.9 6.9z'/><path d='M4.6 8.6l1.2 1.2M6.5 6.7l1.2 1.2'/><path d='M12.4 1.6l.6 1.4 1.4.6-1.4.6-.6 1.4-.6-1.4-1.4-.6 1.4-.6z'/>",
    // a clipboard with a check
    qsBidPrepMenu: "<path d='M5.6 2.7H3.7v11.6h8.6V2.7h-1.9'/><path d='M5.6 1.7h4.8v2.2H5.6z'/><path d='M5.9 9.1l1.6 1.6 2.8-3.2'/>",
    // a speech bubble with a question mark
    qsAskMenu: "<path d='M2.2 2.7h11.6v8.2H7.4l-3 2.6v-2.6H2.2z'/><path d='M6.7 5.9a1.4 1.4 0 1 1 2.1 1.2c-.5.3-.7.6-.7 1M8.1 9.3h0'/>",
    // a small robot face (Use With an AI App, web-aiapps.js)
    qsAiAppMenu: "<rect x='2.5' y='4.2' width='11' height='8.6' rx='2'/><path d='M6 7.8h0M10 7.8h0M6.4 10.4h3.2M8 1.8v2.4'/>",
    // a scan frame round lines of words
    qsOcrMenu: "<path d='M1.7 4.6V1.7h2.9M11.4 1.7h2.9v2.9M14.3 11.4v2.9h-2.9M4.6 14.3H1.7v-2.9'/><path d='M4.6 5.8h6.8M4.6 8h6.8M4.6 10.2h4.2'/>",
    // a letter A and an arrow
    qsTranslateMenu: "<path d='M1.8 12.6L4.9 4l3.1 8.6M2.9 9.9h4'/><path d='M9.6 8h4.6M12.4 6.2L14.2 8l-1.8 1.8'/>",
    // a shield (Privacy Choices, web-telemetry.js)
    qsPrivacyMenu: "<path d='M8 1.7l5.3 2v4.1c0 3.2-2.2 5.6-5.3 6.5-3.1-.9-5.3-3.3-5.3-6.5V3.7z'/><path d='M5.8 8.1l1.6 1.6 2.9-3.1'/>",
    // </>
    qsSourceMenu: "<path d='M5 4.6L1.7 8 5 11.4M11 4.6L14.3 8 11 11.4M9.2 3L6.8 13'/>",
    // a page with lines and a seal
    qsTermsMenu: "<path d='M3.5 1.7h9v12.6h-9z'/><path d='M5.6 4.6h4.8M5.6 6.8h4.8M5.6 9h2.4'/><circle cx='10' cy='11.4' r='1.4'/>",
  };
  function menuIcons() {
    if (!document.getElementById("qsMenuIcons")) {
      const css = document.createElement("style");
      css.id = "qsMenuIcons";
      css.textContent = Object.keys(MENU_ICONS).map((id) => "#secondaryToolbar #" + id + "::before").join(",") +
        "{display:none!important}" +
        "#secondaryToolbar .qsMenuIcon{width:16px;height:16px;flex:none;pointer-events:none;" +
        "opacity:var(--doorhanger-icon-opacity)}";
      document.head.appendChild(css);
    }
    for (const id of Object.keys(MENU_ICONS)) {
      const row = document.getElementById(id);
      if (!row || row.querySelector(".qsMenuIcon")) continue;
      const box = document.createElement("span");
      box.innerHTML = "<svg class='qsMenuIcon' viewBox='0 0 16 16' fill='none' stroke='currentColor' " +
        "stroke-width='1.3' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>" + MENU_ICONS[id] + "</svg>";
      row.insertBefore(box.firstChild, row.firstChild);
    }
  }

  function download(name, text, type) {
    const blob = new Blob([text], { type });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
  }

  // totals as CSV: quantities only (no prices anywhere in QuantiSheet's
  // web page). Each cell is quoted; a cell starting with = + - @ is kept
  // as text so a spreadsheet never runs it.
  function csvCell(v) {
    let s = String(v === null || v === undefined ? "" : v);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  }

  // one row per sheet and item (Dec 16, a buyer's test: no sheet column);
  // `sheets`: page index -> its sheet number, or "Page N"
  function csvText(rows, sheets) {
    const lines = [["Sheet", "Item", "Type", "Quantity", "Unit", "Measurements"]];
    for (const r of rows) {
      const qty = r.type === "count" ? r.n
        : r.unit.startsWith("?") || r.type === "cutout" ? ""
          : r.value.toFixed(2);
      const sheet = r.page === undefined ? "" : (sheets && sheets[r.page]) || "Page " + (r.page + 1);
      lines.push([sheet, r.group || "(no name)", r.type, qty,
                  r.type === "count" ? "ea" : r.unit, r.n]);
    }
    return lines.map((l) => l.map(csvCell).join(",")).join("\r\n") + "\r\n";
  }

  async function saveCsv() {
    const rows = window.QSTakeoff ? window.QSTakeoff.totals(true) : [];
    if (!rows.length) {
      tell("Nothing measured yet.");
      return;
    }
    rows.sort((a, b) => a.page - b.page);
    const sheets = {};
    const app = window.PDFViewerApplication;
    for (const pi of new Set(rows.map((r) => r.page))) {
      try {
        const page = await app.pdfDocument.getPage(pi + 1);
        const tc = await page.getTextContent();
        const name = window.QSSpace && window.QSSpace.sheetName ? window.QSSpace.sheetName(tc.items, page.view) : "";
        sheets[pi] = name ? name + " (page " + (pi + 1) + ")" : "Page " + (pi + 1);
      } catch (e) { /* the page number is enough */ }
    }
    download(fileName.replace(/\.pdf$/i, "") + " - quantities.csv",
             csvText(rows, sheets), "text/csv");
  }

  function saveMarks() {
    const data = window.QSTakeoff ? window.QSTakeoff.data() : null;
    if (!data || !data.marks.length) {
      tell("Nothing measured yet.");
      return;
    }
    download(fileName + ".qsweb.json", JSON.stringify(data),
             "application/json");
    tell("Saved. Put it in the same folder as " + fileName + "; QuantiSheet " +
         "takes the measurements in when it opens the PDF.");
  }

  // for web-edit.js and web-jobs.js
  // (web-phone.js: Done stops editing even before a PDF is open)
  window.QSWeb = { tidyTitle, tell: (t) => tell(t), name: () => fileName,
                   openGuide: () => openGuide(window.PDFViewerApplication),
                   stopEditing: () => setEditing(window.PDFViewerApplication, false),
                   setName: (n) => { nextName = n; },
                   sourceUrl: () => sourceUrl(), termsUrl: TERMS_URL,
                   openSample: () => openSample(window.PDFViewerApplication),
                   developer: DEVELOPER };

  function tell(text) {
    let t = document.getElementById("qsWebTell");
    if (!t) {
      t = document.createElement("div");
      t.id = "qsWebTell";
      t.style.cssText = "position:fixed;left:50%;bottom:16px;z-index:200000;" +
        "transform:translateX(-50%);max-width:90vw;padding:8px 14px;" +
        "border-radius:6px;background:#1d2b29;color:#fff;" +
        "font:13px system-ui,sans-serif";
      document.body.appendChild(t);
    }
    t.textContent = text;
    // an empty message clears the last one (never an empty dark blob)
    t.hidden = !text;
    clearTimeout(tell.timer);
    tell.timer = setTimeout(() => { t.hidden = true; }, 6000);
  }

  if (typeof module !== "undefined") {          // the tests
    module.exports = { csvText, csvCell, cleanName };
    return;
  }
  document.addEventListener("webviewerloaded", setUp);
})();
