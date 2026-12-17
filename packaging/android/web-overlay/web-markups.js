// QuantiSheet on the web - Markups List (chief's buyer test, Dec 16).
//
// Every markup in the PDF - boxes, ovals, lines, arrows, clouds, text
// boxes, notes, highlights, pen, stamps, whoever made them and in whatever
// program - in one list: page, kind, author, date and its words. A row
// goes to the markup on the page; Delete takes it out of the PDF (Undo is
// the job's own: open the PDF again before Save PDF); Download CSV gives
// the list to a spreadsheet. The desktop has its own Markups List
// (View > Markups List); this one reads the same PDF annotations.
//
// The boxes, ovals, lines and arrows drawn with Edit are markups too since
// Dec 16 (web-edit.js), so they are listed here after Save PDF.
(function () {
  "use strict";
  const SKIP = new Set(["Link", "Widget", "Popup"]);
  const KIND = { Square: "Box", Circle: "Oval", Line: "Line", Polygon: "Polygon", PolyLine: "Polyline",
                 FreeText: "Text box", Text: "Note", Highlight: "Highlight", Underline: "Underline",
                 StrikeOut: "Strikeout", Squiggly: "Squiggly", Ink: "Pen", Stamp: "Stamp",
                 FileAttachment: "Attachment", Caret: "Caret", Sound: "Sound", Redact: "Redaction" };
  const MOST_PAGES = 500;
  let box = null, rows = [];

  function app() { return window.PDFViewerApplication; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  function kindOf(a) {
    if (a.subtype === "Line" && a.lineEndings && a.lineEndings.some((e) => e && e !== "None")) return "Arrow";
    if ((a.subtype === "Square" || a.subtype === "Polygon") && a.borderStyle && a.borderStyle.style === 6) return "Cloud";
    if (a.subtype === "FreeText" && a.intent === "FreeTextCallout") return "Callout";
    if (a.subtype === "Polygon" && /cloud/i.test(a.it || "")) return "Cloud";
    return KIND[a.subtype] || a.subtype;
  }

  // a cloud is a box (or polygon) with a cloudy border (BE /S /C) and a
  // callout a text box with IT /FreeTextCallout, which PDF.js doesn't
  // pass on: pdf-lib reads those few markups' own entries
  async function clouds(doc, out) {
    const maybe = out.filter((r) => /^(Square|Circle|Polygon|FreeText)$/.test(r.subtype) && /^\d+R$/.test(r.id || ""));
    if (!maybe.length || !window.PDFLib) return;
    try {
      const raw = await PDFLib.PDFDocument.load(await doc.getData(), { ignoreEncryption: true, updateMetadata: false });
      const N = PDFLib.PDFName;
      for (const r of maybe) {
        const d = raw.context.lookup(PDFLib.PDFRef.of(parseInt(r.id, 10), 0));
        const be = d && d.lookup && d.lookup(N.of("BE"));
        const st = be && be.get && be.get(N.of("S"));
        if (st && String(st) === "/C") r.kind = "Cloud";
        const it = d && d.get && d.get(N.of("IT"));
        if (r.subtype === "FreeText" && it && String(it) === "/FreeTextCallout") r.kind = "Callout";
      }
    } catch (e) { /* listed as boxes */ }
  }

  function when(a) {
    const m = /^D:(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?/.exec(a.modificationDate || a.creationDate || "");
    return m ? m[1] + "-" + m[2] + "-" + m[3] + (m[4] ? " " + m[4] + ":" + (m[5] || "00") : "") : "";
  }

  function words(a) {
    const c = a.contentsObj && a.contentsObj.str ? a.contentsObj.str : (a.contents || "");
    if (c) return c;
    if (a.textContent && a.textContent.length) return a.textContent.join(" ");
    return "";
  }

  async function read() {
    const doc = app().pdfDocument;
    const out = [];
    const n = Math.min(doc.numPages, MOST_PAGES);
    for (let i = 1; i <= n; i++) {
      const page = await doc.getPage(i);
      for (const a of await page.getAnnotations({ intent: "display" })) {
        if (SKIP.has(a.subtype) || !a.rect) continue;
        out.push({ page: i, id: a.id, kind: kindOf(a), subtype: a.subtype, rect: a.rect,
                   author: (a.titleObj && a.titleObj.str) || a.title || "", date: when(a), text: words(a) });
      }
    }
    await clouds(doc, out);
    return { rows: out, cut: doc.numPages > MOST_PAGES };
  }

  function say(t) { const m = box && box.querySelector(".msg"); if (m) m.textContent = t || ""; }

  function draw(cut) {
    const tb = box.querySelector("tbody");
    const by = {};
    for (const r of rows) by[r.kind] = (by[r.kind] || 0) + 1;
    box.querySelector(".sum").textContent = rows.length
      ? rows.length + " markup" + (rows.length === 1 ? "" : "s") + ": " +
        Object.keys(by).sort().map((k) => by[k] + " " + k.toLowerCase()).join(", ") +
        (cut ? " (first " + MOST_PAGES + " pages)" : "")
      : "No markups in this PDF yet. Boxes, ovals, lines and arrows drawn with Edit are listed after Save PDF.";
    tb.innerHTML = rows.map((r, i) => "<tr data-i='" + i + "'><td>" + r.page + "</td><td>" + esc(r.kind) +
      "</td><td>" + esc(r.author) + "</td><td>" + esc(r.date) + "</td><td class='w'>" + esc(r.text) +
      "</td><td class='a'><button type='button' data-go='" + i + "'>Go to</button>" +
      "<button type='button' data-del='" + i + "'>Delete</button></td></tr>").join("");
    tb.querySelectorAll("[data-go]").forEach((b) => { b.onclick = () => goTo(rows[+b.dataset.go]); });
    tb.querySelectorAll("[data-del]").forEach((b) => { b.onclick = () => remove(rows[+b.dataset.del]); });
  }

  function goTo(r) {
    const v = app().pdfViewer;
    try {
      v.scrollPageIntoView({ pageNumber: r.page, destArray: [null, { name: "XYZ" }, r.rect[0] - 36, r.rect[3] + 36, null] });
    } catch (e) { app().page = r.page; }
  }

  // the markup out of the PDF: pdf-lib on the job's bytes, then the
  // viewer opens them again where it was
  async function remove(r) {
    const m = /^(\d+)R$/.exec(r.id || "");
    if (!m) return say("This markup can't be deleted here.");
    say("Deleting…");
    try {
      const a = app();
      const bytes = window.QSJobs ? (await window.QSJobs.jobBytes(a)).bytes : await a.pdfDocument.saveDocument();
      const doc = await PDFLib.PDFDocument.load(bytes, { ignoreEncryption: true, updateMetadata: false });
      const page = doc.getPages()[r.page - 1];
      const N = PDFLib.PDFName, list = page.node.lookup(N.of("Annots"));
      let gone = false;
      if (list instanceof PDFLib.PDFArray) {
        for (let k = list.size() - 1; k >= 0; k--) {
          const ref = list.get(k);
          if (ref instanceof PDFLib.PDFRef && ref.objectNumber === +m[1]) {
            // its pop-up note goes with it
            const d = doc.context.lookup(ref);
            const pop = d && d.get && d.get(N.of("Popup"));
            list.remove(k);
            if (pop instanceof PDFLib.PDFRef) {
              for (let j = list.size() - 1; j >= 0; j--) {
                const q = list.get(j);
                if (q instanceof PDFLib.PDFRef && q.objectNumber === pop.objectNumber) list.remove(j);
              }
            }
            gone = true;
            break;
          }
        }
      }
      if (!gone) return say("That markup wasn't found in the PDF; Refresh the list.");
      const out = await doc.save();
      const where = a.page;
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(out);
      else await a.open({ data: out });
      try { a.page = where; } catch (e) { /* stays */ }
      await refresh();
      say(r.kind + " on page " + r.page + " deleted. Save PDF keeps the change.");
    } catch (e) {
      console.error("markups:", e);
      say("That didn't work: " + (e && e.message));
    }
  }

  function csv() {
    const q = (v) => '"' + String(v == null ? "" : v).replace(/"/g, '""') + '"';
    const lines = [["Page", "Kind", "Author", "Date", "Text"].map(q).join(",")]
      .concat(rows.map((r) => [r.page, r.kind, r.author, r.date, r.text].map(q).join(",")));
    const blob = new Blob(["﻿" + lines.join("\r\n") + "\r\n"], { type: "text/csv" });
    const name = ((app().documentInfo && app()._title) || document.title || "Markups").replace(/\.pdf$/i, "")
      .replace(/[^A-Za-z0-9 ._-]+/g, "_").slice(0, 80) + " - Markups.csv";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    say("Saved " + name + ".");
  }

  async function refresh() {
    if (!box) return;
    say("Reading the markups…");
    try {
      const got = await read();
      rows = got.rows;
      draw(got.cut);
      say("");
    } catch (e) {
      console.error("markups:", e);
      say("That didn't work: " + (e && e.message));
    }
  }

  function css() {
    if (document.getElementById("qsMarkupsCss")) return;
    const s = document.createElement("style");
    s.id = "qsMarkupsCss";
    s.textContent =
      "#qsMarkups{position:fixed;inset:0;z-index:100020;background:rgba(20,30,28,.35);display:flex;align-items:center;justify-content:center}" +
      "#qsMarkups .box{background:#fff;border-radius:10px;width:min(920px,96vw);max-height:88vh;display:flex;flex-direction:column;" +
      "box-shadow:0 12px 40px rgba(0,0,0,.25);font:14px system-ui,-apple-system,'Segoe UI',sans-serif;color:#1d2b29}" +
      "#qsMarkups .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 6px}#qsMarkups .hd b{font-size:17px;flex:1}" +
      "#qsMarkups .sum{padding:0 18px 6px;color:#4d5f5c;font-size:13px}#qsMarkups .msg{padding:0 18px 6px;color:#0e6a60;font-size:13px;min-height:16px}" +
      "#qsMarkups .wrap{overflow:auto;padding:0 18px}#qsMarkups table{border-collapse:collapse;width:100%}" +
      "#qsMarkups th,#qsMarkups td{text-align:left;padding:6px 8px;border-bottom:1px solid #e3e9e8;vertical-align:top;font-size:13px}" +
      "#qsMarkups th{position:sticky;top:0;background:#fff;color:#4d5f5c;font-weight:600}" +
      "#qsMarkups td.w{max-width:320px;white-space:pre-wrap;word-break:break-word}#qsMarkups td.a{white-space:nowrap}" +
      "#qsMarkups button{height:30px;padding:0 10px;margin:0 2px;border:1px solid #9fb3b0;border-radius:6px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsMarkups .ft{display:flex;gap:6px;justify-content:flex-end;padding:10px 18px 14px}#qsMarkups .ft .go{background:#0e6a60;color:#fff;border-color:#0e6a60}" +
      "@media (pointer:coarse){#qsMarkups button{height:44px;min-width:44px;font-size:15px}}" +
      "@media (max-width:699px){#qsMarkups .box{width:100vw;max-height:100vh;height:100%;border-radius:0}" +
      "#qsMarkups th:nth-child(3),#qsMarkups td:nth-child(3),#qsMarkups th:nth-child(4),#qsMarkups td:nth-child(4){display:none}}";
    document.head.appendChild(s);
  }

  function close() { if (box) { box.remove(); box = null; } }

  function open() {
    const a = app();
    if (!a || !a.pdfDocument) {
      if (window.QSWeb && window.QSWeb.tell) window.QSWeb.tell("Open a PDF first to see its markups.");
      return null;
    }
    css();
    close();
    box = document.createElement("div");
    box.id = "qsMarkups";
    box.innerHTML = "<div class='box' role='dialog' aria-label='Markups List'><div class='hd'><b>Markups List</b></div>" +
      "<div class='sum'></div><div class='msg'></div><div class='wrap'><table><thead><tr><th>Page</th><th>Kind</th>" +
      "<th>Author</th><th>Date</th><th>Text</th><th></th></tr></thead><tbody></tbody></table></div>" +
      "<div class='ft'><button type='button' data-x='refresh'>Refresh</button><button type='button' data-x='csv'>Download CSV</button>" +
      "<button type='button' class='go' data-x='close'>Close</button></div></div>";
    document.body.appendChild(box);
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    box.querySelector("[data-x=close]").onclick = close;
    box.querySelector("[data-x=refresh]").onclick = refresh;
    box.querySelector("[data-x=csv]").onclick = csv;
    return refresh();
  }

  // a button on the top row (under More on a computer, More tools on a
  // phone) and in the >> menu (an iPad's top row has no room)
  function start() {
    const right = document.getElementById("toolbarViewerRight");
    const anchor = document.getElementById("qsWebPdf") || document.getElementById("qsWebBid") ||
      document.getElementById("qsWebEstimate");
    if (right && !document.getElementById("qsWebMarkups")) {
      const b = anchor ? anchor.cloneNode(false) : document.createElement("button");
      b.id = "qsWebMarkups"; b.type = "button"; b.textContent = "Markups List";
      b.title = "Every markup in this PDF: page, kind, author and words; go to one, delete it, or download the list";
      b.addEventListener("click", () => open());
      if (anchor && anchor.parentNode === right) anchor.after(b); else right.appendChild(b);
      const st = document.createElement("style");
      st.textContent = "html body.qsTablet #qsWebMarkups{display:none!important}";
      document.head.appendChild(st);
    }
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsMarkupsMenu")) {
      const m = document.createElement("button");
      m.id = "qsMarkupsMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = "Every markup in this PDF";
      m.innerHTML = "<span>Markups List</span>";
      m.addEventListener("click", () => {
        const a = app();
        if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
        open();
      });
      const pdf = document.getElementById("qsPdfMenu");
      if (pdf && menu.contains(pdf)) pdf.after(m); else menu.appendChild(m);
    }
  }

  window.QSMarkups = { open, close, refresh, rows: () => rows.slice() };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 400), 0)).catch((e) => console.error("markups:", e));
  });
})();
