// QuantiSheet on the web - redaction that keeps the page as text, and
// Search & Redact (web, iPad and iPhone).
//
// Save PDF with Redact boxes used to save each redacted page as a picture.
// Now the desktop's own redaction runs here, in the browser (web-py.js:
// Pyodide with PyMuPDF, app/webredact.py): only what is under a box is
// taken out of the file - its text, the line art touching it, the image
// pixels under it, and any form field or markup over it - and the rest of
// the page stays real text you can search and copy.
//
// Nothing is called done unless it is proven:
//   1. the desktop's proof reads the written file back, box by box (no
//      text, line art, image pixels or form field left in it), and
//      searches every object in the file for the words that were under the
//      boxes (app/redaction.py);
//   2. then this page reads the result again with a different reader
//      (PDF.js, which shows the PDF) and checks that no text is drawn
//      inside a box any more, and that none of the words that were under
//      a box can still be found on those pages.
// Either check failing stops the save: nothing is downloaded and the
// screen says why. A locked (encrypted) PDF is refused the same way as
// the editor's other edits.
//
// Search & Redact finds words, a phrase, phone numbers, email addresses,
// SSNs, card numbers (check digit too), dates or a regular expression - the
// desktop's patterns - and marks every match with a Redact box. The boxes
// show on the pages and can be moved or deleted (Select) before Save PDF.
//
// Nothing leaves the device.
(function () {
  "use strict";
  const IN = "/job/redact-in.pdf", OUT = "/job/redact-out.pdf";
  const MIN_WORD = 3;
  const KINDS = ["Words or phrases", "Phone numbers", "Email addresses", "SSNs",
                 "Credit card numbers", "Dates", "Regular expression"];

  function tell(t) { if (window.QSWeb && window.QSWeb.tell) window.QSWeb.tell(t); }

  // the build carries the PDF engine (Pyodide) - false in a build made
  // without it, where a redacted page is still saved as a picture
  let feats = null;
  async function hasEngine() {
    if (!window.QSPy) return false;
    if (!feats) {
      try {
        const base = new URL("../../", document.baseURI || location.href);
        feats = await (await fetch(new URL("version.json", base).href, { cache: "no-store" })).json();
      } catch (e) { feats = {}; }
    }
    return !!feats.estimate;
  }

  function rgb01(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
    if (!m) return [0, 0, 0];
    const n = parseInt(m[1], 16);
    return [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }

  function boxesOf(shapes) {
    return shapes.filter((s) => s.kind === "redact").map((s) => ({
      page: s.page,
      rect: [Math.min(s.x1, s.x2), Math.min(s.y1, s.y2), Math.max(s.x1, s.x2), Math.max(s.y1, s.y2)],
      fill: rgb01(s.color || "#000000"),
    }));
  }

  // ---- the second reader (PDF.js) ---------------------------------------
  const clean = (w) => w.replace(/^[.,;:()[\]{}"']+|[.,;:()[\]{}"']+$/g, "");

  // the words on one page with where they are (PDF space); text that
  // isn't level (turned) has no place worked out, only its words
  async function pageWords(pdf, pno) {
    const page = await pdf.getPage(pno + 1);
    const tc = await page.getTextContent();
    const out = [];
    for (const it of tc.items) {
      const s = it.str || "";
      if (!s.trim()) continue;
      const [a, b, c, d, e, f] = it.transform;
      const level = Math.abs(b) < 1e-3 && Math.abs(c) < 1e-3 && a > 0 && d > 0;
      const h = Math.abs(d) || Math.hypot(c, d) || 10;
      const cw = (it.width || 0) / Math.max(1, s.length);
      const re = /\S+/g;
      let m;
      while ((m = re.exec(s))) {
        const w = clean(m[0]);
        if (w.length < MIN_WORD) continue;
        out.push({ w, box: level && cw > 0 ? [e + m.index * cw, f - 0.2 * h,
                                              e + (m.index + m[0].length) * cw, f + 0.8 * h] : null });
      }
    }
    page.cleanup();
    return out;
  }

  const inside = (wb, r) => wb[0] >= r[0] + 1 && wb[2] <= r[2] - 1 && wb[1] >= r[1] - 1 && wb[3] <= r[3] + 1 &&
    (wb[1] + wb[3]) / 2 > r[1] && (wb[1] + wb[3]) / 2 < r[3];

  const apart = (wb, r) => wb[2] <= r[0] || wb[0] >= r[2] || wb[3] <= r[1] || wb[1] >= r[3];

  // on the redacted pages, before: the words wholly inside a box, and the
  // words clearly outside every box (PDF.js's own reading; a word's place
  // is worked out from its line, so a word near an edge is in neither)
  async function wordsUnder(bytes, boxes) {
    const lib = window.pdfjsLib;
    const pdf = await lib.getDocument({ data: bytes.slice(0), isEvalSupported: false }).promise;
    const under = new Set(), outside = new Set();
    try {
      for (const pno of [...new Set(boxes.map((b) => b.page))]) {
        const mine = boxes.filter((b) => b.page === pno).map((b) => b.rect);
        for (const { w, box } of await pageWords(pdf, pno)) {
          if (!box) continue;
          if (mine.some((r) => inside(box, r))) under.add(w);
          else if (mine.every((r) => apart(box, r))) outside.add(w);
        }
      }
    } finally { await pdf.destroy(); }
    return { under, outside };
  }

  // after: on the redacted pages, PDF.js's own reading of the saved file -
  // any text still drawn inside a box (its line, turned or not, sampled
  // every half point; spaces at its ends left out), and any of `words`
  // still there. Returns {inside: [page numbers], words: [...]}.
  async function stillThere(bytes, boxes, words) {
    const lib = window.pdfjsLib;
    const pdf = await lib.getDocument({ data: bytes.slice(0), isEvalSupported: false }).promise;
    const want = new Set(words.map((w) => w.toLowerCase()));
    const found = new Set(), inside = new Set();
    const pages = [...new Set(boxes.map((b) => b.page))];
    try {
      if (pdf.numPages < Math.max(...pages) + 1) throw new Error("the saved PDF lost pages");
      for (const pno of pages) {
        const mine = boxes.filter((b) => b.page === pno).map((b) => b.rect)
          .map((r) => [r[0] + 1, r[1] + 1, r[2] - 1, r[3] - 1]).filter((r) => r[2] > r[0] && r[3] > r[1]);
        const page = await pdf.getPage(pno + 1);
        const tc = await page.getTextContent();
        const seen = new Set();
        for (const it of tc.items) {
          const str = String(it.str || "");
          for (const t of str.split(/\s+/)) seen.add(clean(t).toLowerCase());
          if (!str.trim() || !(it.width > 0)) continue;
          const [a, b, c, d, e, f] = it.transform;
          const along = Math.hypot(a, b), up = Math.hypot(c, d);
          if (!(along > 0) || !(up > 0)) continue;
          const cw = it.width / str.length;
          const lead = str.length - str.trimStart().length, tail = str.length - str.trimEnd().length;
          const s0 = lead * cw, s1 = it.width - tail * cw;
          const ux = a / along, uy = b / along;                    // along the line
          const vx = c / up * up * 0.3, vy = d / up * up * 0.3;      // to the middle of the letters
          let hits = 0;
          for (let x = s0; x <= s1; x += 0.5) {
            const px = e + ux * x + vx, py = f + uy * x + vy;
            if (mine.some((r) => px > r[0] && px < r[2] && py > r[1] && py < r[3])) hits++;
          }
          if (hits * 0.5 > Math.max(2, cw * 0.6)) inside.add(pno + 1);
        }
        for (const w of want) if (seen.has(w)) found.add(w);
        page.cleanup();
      }
    } finally { await pdf.destroy(); }
    return { inside: [...inside], words: [...found] };
  }

  // ---- applying ---------------------------------------------------------
  // bytes: the PDF with every other edit written in (pdf-lib, no object
  // streams); shapes: the editor's shapes. Returns {bytes, report} or
  // throws - nothing is saved then.
  async function apply(bytes, shapes, opts) {
    const o = opts || {};
    const boxes = boxesOf(shapes);
    if (!boxes.length) return { bytes, report: null };
    if (!(await hasEngine())) {
      if (o.fallback) return { bytes: await o.fallback(bytes, [...new Set(boxes.map((b) => b.page))]),
                               report: { boxes: boxes.length, picture: true } };
      throw new Error("redaction needs the PDF engine, which isn't in this build. Nothing was saved.");
    }
    const say = o.say || tell;
    const before = await wordsUnder(bytes, boxes);
    say("Loading the redaction engine (first time only, about 25 MB)…");
    let got;
    try {
      await window.QSPy.ready((t) => { if (t) say(t); });
    } catch (e) {
      throw new Error("the redaction engine couldn't load (" + (e && e.message) +
                      "). Nothing was saved - try Save PDF again.");
    }
    say("Removing what's under the redaction boxes…");
    try {
      got = await window.QSPy.call("redact_apply", { path: IN, out: OUT, boxes }, { [IN]: bytes });
    } catch (e) {
      const m = (e && e.message) || "failed";
      throw new Error(/nothing was saved/i.test(m) ? m : m + ". Nothing was saved.");
    }
    const out = await window.QSPy.readFile(OUT);
    say("Checking the redaction with a second reader…");
    // the words under the boxes - by this page's reading and the engine's -
    // except words that also show outside the boxes on those pages
    const suspects = [...new Set([...before.under, ...(got.words || [])])]
      .filter((w) => !before.outside.has(w));
    let left;
    try {
      left = await stillThere(out, boxes, suspects);
    } catch (e) {
      throw new Error("the redacted PDF couldn't be read back to check it (" + (e && e.message) +
                      "). Nothing was saved.");
    }
    if (left.inside.length) {
      throw new Error("the check after redacting (a second PDF reader) still found text under a box on page " +
                      left.inside.join(", ") + ". Nothing was saved.");
    }
    if (left.words.length) {
      throw new Error("the check after redacting (a second PDF reader) still found " + left.words.length +
                      " word" + (left.words.length > 1 ? "s" : "") + " that " +
                      (left.words.length > 1 ? "were" : "was") + " under a box. Nothing was saved.");
    }
    say("");
    return { bytes: new Uint8Array(out), report: {
      boxes: got.boxes, pages: got.pages, proof: got.proof, checked: suspects.length,
      markups: got.markups_removed || 0, elsewhere: got.elsewhere || [],
      elsewhereCount: got.elsewhere_count || 0, pictures: !!got.pictures } };
  }

  // the line Save PDF shows after a redaction
  function savedText(r) {
    if (!r) return "";
    if (r.picture) return "Saved. The redacted page" + (r.boxes > 1 ? "s were" : " was") +
      " saved as a picture (this build has no PDF engine), so what was under the boxes is gone for good.";
    let t = "Saved. " + r.boxes + " redaction" + (r.boxes > 1 ? "s" : "") + " removed for good and checked " +
      "twice; the rest of " + (r.pages > 1 ? "those pages is" : "the page is") + " still text.";
    if (r.markups) t += " " + r.markups + " markup" + (r.markups > 1 ? "s" : "") + " over a box went with it.";
    if (r.elsewhereCount) t += " Note: " + r.elsewhereCount + " of the redacted word" +
      (r.elsewhereCount > 1 ? "s still show" : " still shows") + " elsewhere, outside the boxes (" +
      r.elsewhere.slice(0, 5).join(", ") + (r.elsewhereCount > 5 ? "…" : "") + ").";
    if (r.pictures) t += " Words inside pictures or scans aren't read, so check those by eye.";
    return t;
  }

  // ---- Search & Redact --------------------------------------------------
  let dlg = null;

  function css() {
    if (document.getElementById("qsRedactCss")) return;
    const s = document.createElement("style");
    s.id = "qsRedactCss";
    s.textContent =
      "#qsRedact{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsRedact[hidden]{display:none}" +
      "#qsRedact .box{background:#fff;border-radius:10px;width:min(460px,96vw);max-height:92vh;overflow:auto;" +
      "box-sizing:border-box;padding:14px 16px calc(14px + env(safe-area-inset-bottom));" +
      "font:15px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "#qsRedact h2{margin:0 0 8px;font:700 17px system-ui,-apple-system,sans-serif}" +
      "#qsRedact label.row{display:block;margin:10px 0 4px;font-weight:600;font-size:13px;color:#4d5f5c}" +
      "#qsRedact select,#qsRedact input[type=text]{width:100%;box-sizing:border-box;height:40px;padding:0 8px;" +
      "border:1px solid #9fb3af;border-radius:6px;font:16px system-ui,-apple-system,sans-serif;background:#fff}" +
      "#qsRedact .ck{display:flex;align-items:center;gap:8px;min-height:40px;font-size:15px;cursor:pointer}" +
      "#qsRedact .ck input{width:22px;height:22px;margin:0}" +
      "#qsRedact .res{min-height:22px;margin:8px 0;font-size:15px}" +
      "#qsRedact .res.bad{color:#b3261e}" +
      "#qsRedact .note{font-size:13px;color:#4d5f5c;margin:6px 0 10px}" +
      "#qsRedact .bar{display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-end;margin-top:6px}" +
      "#qsRedact .bar button{min-height:44px;padding:0 16px;border:1px solid #0e6a60;border-radius:6px;" +
      "background:#fff;color:#0e6a60;font:600 15px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsRedact .bar button.go{background:#0e6a60;color:#fff}" +
      "#qsRedact .bar button:disabled{opacity:.45;cursor:default}" +
      "@media (max-width:699px){#qsRedact{align-items:flex-end}#qsRedact .box{width:100%;" +
      "border-radius:14px 14px 0 0}}";
    document.head.appendChild(s);
  }

  function el(tag, attrs, text) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (text) e.textContent = text;
    return e;
  }

  function build() {
    css();
    dlg = el("div", { id: "qsRedact", role: "dialog", "aria-modal": "true", "aria-labelledby": "qsRedactTitle" });
    const box = el("div", { class: "box" });
    box.appendChild(el("h2", { id: "qsRedactTitle" }, "Search & Redact"));
    box.appendChild(el("label", { class: "row", for: "qsRedactKind" }, "Find"));
    const kind = el("select", { id: "qsRedactKind" });
    for (const k of KINDS) kind.add(new Option(k, k));
    box.appendChild(kind);
    const tl = el("label", { class: "row", for: "qsRedactText" }, "Text");
    box.appendChild(tl);
    const text = el("input", { id: "qsRedactText", type: "text", autocomplete: "off", autocapitalize: "off",
                               spellcheck: "false", enterkeyhint: "search", placeholder: "Text to find" });
    box.appendChild(text);
    const whole = el("input", { type: "checkbox", id: "qsRedactWhole" });
    const wl = el("label", { class: "ck" }); wl.append(whole, document.createTextNode("Whole words only"));
    const cased = el("input", { type: "checkbox", id: "qsRedactCase" });
    const cl = el("label", { class: "ck" }); cl.append(cased, document.createTextNode("Match case"));
    box.append(wl, cl);
    const res = el("div", { class: "res", id: "qsRedactResult", "aria-live": "polite" });
    box.appendChild(res);
    box.appendChild(el("div", { class: "note" }, "Each match gets a Redact box you can see, move or delete " +
      "(Select) first. On Save PDF what's under the boxes is removed for good, then checked; the rest " +
      "of the page stays text."));
    const bar = el("div", { class: "bar" });
    const cancel = el("button", { type: "button", "data-a": "cancel" }, "Close");
    const find = el("button", { type: "button", "data-a": "find" }, "Find");
    const mark = el("button", { type: "button", "data-a": "mark", class: "go" }, "Mark for redaction");
    mark.disabled = true;
    // Dec 22: several PDFs at once, proven, with Bates numbers and a
    // report (web-compliance.js)
    const batch = el("button", { type: "button", "data-a": "batch",
                                 title: "Redact several PDFs at once and prove it, with Bates numbers and a report" },
                     "Many PDFs at once…");
    batch.addEventListener("click", () => { if (window.QSCompliance) window.QSCompliance.open(); });
    bar.append(batch, cancel, find, mark);
    box.appendChild(bar);
    dlg.appendChild(box);
    dlg.addEventListener("click", (e) => { if (e.target === dlg) close(); });
    document.body.appendChild(dlg);

    let hits = [], seq = 0;
    const preset = () => kind.selectedIndex > 0 && kind.selectedIndex < KINDS.length - 1;
    function kindChanged() {
      text.disabled = preset();
      tl.style.opacity = text.disabled ? ".45" : "";
      whole.disabled = kind.selectedIndex !== 0;
      text.placeholder = kind.selectedIndex === KINDS.length - 1 ? "A regular expression" : "Text to find";
      reset();
    }
    function reset() { hits = []; mark.disabled = true; res.textContent = ""; res.classList.remove("bad"); }
    async function run() {
      const app = window.PDFViewerApplication;
      if (!app || !app.pdfDocument) { res.textContent = "Open a PDF first."; return; }
      if (!preset() && !text.value.trim()) { res.textContent = "Type what to find."; return; }
      const my = ++seq;
      reset();
      find.disabled = true;
      res.textContent = "Searching…";
      try {
        if (!(await hasEngine())) throw new Error("Search & Redact needs the PDF engine, which isn't in this build.");
        await window.QSPy.ready((t) => { if (t && my === seq) res.textContent = t; });
        const bytes = await app.pdfDocument.getData();
        const got = await window.QSPy.call("redact_find", { path: IN, kind: kind.value, text: text.value,
                                                             whole_word: whole.checked, case: cased.checked },
                                           { [IN]: bytes });
        if (my !== seq) return;
        hits = got.hits || [];
        res.textContent = hits.length ? hits.length + " match" + (hits.length > 1 ? "es" : "") + " on " +
          got.pages + " page" + (got.pages > 1 ? "s" : "") + (got.more ? " (the first " + hits.length + ")" : "")
          : "No matches.";
        mark.disabled = !hits.length;
      } catch (e) {
        if (my !== seq) return;
        res.textContent = (e && e.message) || "The search failed.";
        res.classList.add("bad");
      } finally {
        if (my === seq) find.disabled = false;
      }
    }
    kind.addEventListener("change", kindChanged);
    text.addEventListener("input", reset);
    whole.addEventListener("change", reset);
    cased.addEventListener("change", reset);
    text.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); run(); } });
    find.addEventListener("click", run);
    cancel.addEventListener("click", close);
    mark.addEventListener("click", () => {
      const n = window.QSEdit && window.QSEdit.addRedactions ? window.QSEdit.addRedactions(hits) : 0;
      close();
      tell(n ? n + " match" + (n > 1 ? "es" : "") + " marked with a Redact box. Check them, then Save PDF " +
               "to remove them for good." : "Nothing was marked.");
      const app = window.PDFViewerApplication;
      if (n && app && hits[0]) app.page = hits[0].page + 1;
    });
    kindChanged();
  }

  function open() {
    const app = window.PDFViewerApplication;
    if (!app || !app.pdfDocument) { tell("Open a PDF first."); return; }
    if (!dlg) build();
    dlg.hidden = false;
    const t = document.getElementById("qsRedactText");
    if (t && !t.disabled && !window.matchMedia("(pointer: coarse)").matches) t.focus();
  }

  function close() { if (dlg) dlg.hidden = true; }

  window.QSRedact = { apply, open, close, savedText, boxesOf, hasEngine, KINDS };
})();
