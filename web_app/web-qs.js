// QuantiSheet on the web (Jon, Dec 1: "a web version for phones and
// tablets", to live on quantisheet.com). Mozilla's PDF.js viewer with the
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
//   * Save PDF (Dec 1, Jon: "we need to be able to edit the pdf") - Edit
//     shows PDF.js's own tools (text, drawing, highlight, picture) on any
//     screen, and Save PDF downloads the PDF with those edits in it.
(function () {
  let fileName = "drawing.pdf";
  if (typeof window !== "undefined") window.QS_WEB = true;   // takeoff.js

  function setUp() {
    const o = window.PDFViewerApplicationOptions;
    o.set("defaultUrl", "");            // no sample document
    o.set("enableScripting", false);    // scripts inside a PDF never run
    o.set("isEvalSupported", false);
    o.set("externalLinkTarget", 2);     // links in a PDF open a new tab
    o.set("disableHistory", true);
    o.set("annotationEditorMode", 0);   // the editing tools are on
    // a phone's toolbar: page number, zoom, Open and Takeoff - the PDF
    // editing buttons and the presentation/print/save buttons move out
    // of the way (they are still in the menu at the right)
    const css = document.createElement("style");
    css.textContent = "@media (max-width: 699px){#editorModeButtons," +
      "#editorModeSeparator,#printButton,#downloadButton,#print," +
      "#download,#presentationMode,#viewBookmark,#openFile" +
      "{display:none!important}" +
      "#qsWebOpen,#qsTakeoffBtn,#qsWebEdit,#qsWebSavePdf" +
      "{padding:0 7px!important}" +
      // Edit pressed: the editing tools come back, on a row of their own
      "body.qsEditing #editorModeButtons{display:flex!important}" +
      "body.qsEditing #toolbarViewer{flex-wrap:wrap;height:auto}" +
      "#qsWebSavePdf{display:none}body.qsEditing #qsWebSavePdf" +
      "{display:inline-block}}" +
      "#qsWebEdit[aria-pressed=true]{background:#0e6a60!important;" +
      "color:#fff!important}";
    document.head.appendChild(css);
    const app = window.PDFViewerApplication;
    // (one step later than takeoff.js's own start, so its column exists)
    app.initializedPromise.then(() => null).then(() => {
      addButtons(app);
      welcome(app, true);
      app.eventBus.on("documentloaded", () => opened(app));
    }).catch((e) => console.error("web:", e));
  }

  // the file's own name, and a key for its kept takeoff: name + pages +
  // the PDF's own fingerprint, so two different files of one name differ
  function opened(app) {
    welcome(app, false);
    const doc = app.pdfDocument;
    fileName = cleanName(app._docFilename || app._title || "drawing.pdf");
    const fp = (doc && doc.fingerprints && doc.fingerprints[0]) || "";
    if (window.QSTakeoff) {
      window.QSTakeoff.useKey("file:" + fileName + ":" +
                              (doc ? doc.numPages : 0) + ":" + fp);
    }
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
      const edit = button("qsWebEdit", "Edit", "Add text, drawing, " +
                          "highlights or a picture to the PDF",
                          () => setEditing(app));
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
      if (e && e.mode > 0 && window.QSTakeoff) window.QSTakeoff.stop();
    });
    const panel = document.getElementById("qsTakeoffPanel");
    if (!panel) return;
    const row = document.createElement("div");
    row.style.cssText = "margin:0 0 6px 0;display:flex;flex-wrap:wrap;gap:4px";
    row.append(
      button("qsWebCsv", "Quantities (CSV)",
             "Download the totals as a spreadsheet file", () => saveCsv()),
      button("qsWebSave", "Save for QuantiSheet",
             "Download a small file to put beside the PDF; QuantiSheet on " +
             "a PC takes the measurements in", () => saveMarks()));
    panel.insertBefore(row, panel.firstChild.nextSibling);
  }

  // Edit: on a phone the editing tools are hidden until asked for; on a
  // wider screen they are always there and Edit also shows Save PDF
  function setEditing(app, on) {
    const b = document.getElementById("qsWebEdit");
    on = on === undefined ? !document.body.classList.contains("qsEditing")
      : on;
    document.body.classList.toggle("qsEditing", on);
    if (b) b.setAttribute("aria-pressed", on ? "true" : "false");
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
      "justify-content:center;gap:14px;padding:24px;text-align:center;" +
      "background:#f6f8f7;color:#1d2b29;font:15px system-ui,sans-serif";
    const h = document.createElement("div");
    h.textContent = "QuantiSheet";
    h.style.cssText = "font:700 26px system-ui,sans-serif;color:#0e6a60";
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
    const note = document.createElement("div");
    note.textContent = "Your PDF stays on this device. Nothing is uploaded.";
    note.style.cssText = "color:#4d5f5c;font-size:13px;max-width:30em";
    box.append(h, p, b, note);
    document.body.appendChild(box);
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

  function csvText(rows) {
    const lines = [["Item", "Type", "Quantity", "Unit", "Measurements"]];
    for (const r of rows) {
      const qty = r.type === "count" ? r.n
        : r.unit.startsWith("?") || r.type === "cutout" ? ""
          : r.value.toFixed(2);
      lines.push([r.group || "(no name)", r.type, qty,
                  r.type === "count" ? "ea" : r.unit, r.n]);
    }
    return lines.map((l) => l.map(csvCell).join(",")).join("\r\n") + "\r\n";
  }

  function saveCsv() {
    const rows = window.QSTakeoff ? window.QSTakeoff.totals() : [];
    if (!rows.length) {
      tell("Nothing measured yet.");
      return;
    }
    download(fileName.replace(/\.pdf$/i, "") + " - quantities.csv",
             csvText(rows), "text/csv");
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
    t.hidden = false;
    clearTimeout(tell.timer);
    tell.timer = setTimeout(() => { t.hidden = true; }, 6000);
  }

  if (typeof module !== "undefined") {          // the tests
    module.exports = { csvText, csvCell, cleanName };
    return;
  }
  document.addEventListener("webviewerloaded", setUp);
})();
