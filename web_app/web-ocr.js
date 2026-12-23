// QuantiSheet on the web - Make Searchable (OCR) (Dec 8). Scanned pages get
// an invisible text layer, so Find, Count by Label, Bid Prep and copying
// work on them. The words are read here, on this device, by Tesseract
// (tesseract.js 7, Apache-2.0, in ocr/ beside this file, with its English
// data); the PDF side is the desktop's own OCR code (app/webapi_ocr.py
// through web-py.js). Nothing is uploaded and nothing is fetched from
// anywhere but this build's own files.
//
// Honest by design: a page that has its own text is never read or
// changed; the page looks exactly the same afterwards (checked); every
// page read by OCR is marked, and the viewer shows "Text read by OCR" on
// it; a page where nothing readable was found is reported as not read.
// Before the result replaces the open PDF it is opened again by PDF.js,
// a second reader, and each OCR page must have its marked words.
(function () {
  "use strict";
  const IN = "/job/ocr-in.pdf", OUT = "/job/ocr-out.pdf";
  const BASE = new URL("../../", document.baseURI || location.href);
  const OCR = new URL("ocr/", BASE).href;
  // wasm-feature-detect 1.8.0's SIMD test (Apache-2.0): the faster core
  const SIMD = [0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 123, 3, 2, 1, 0, 10, 10, 1, 8, 0, 65, 0,
    253, 15, 253, 98, 11];
  const LOW_CONF = 75;                 // an average below this: "check this page"
  let app = null, box = null, busy = false, stopAsked = false, scan = null;
  let readers = null, readersLoading = null, result = null;
  const chips = new Map();             // "fingerprint/page" -> true / false

  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function W() { return window.QSWeb || {}; }
  function baseName() { return ((W().name && W().name()) || "document.pdf").replace(/\.pdf$/i, ""); }
  function phone() { return window.matchMedia && window.matchMedia("(max-width: 699px)").matches; }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : (many || one + "s")); }

  // "2, 176-207" from [1, 175, 176, ..., 206] (0-based)
  function ranges(list) {
    const out = [];
    let a = null, b = null;
    for (const p of [...list].sort((x, y) => x - y)) {
      if (a === null) { a = b = p; continue; }
      if (p === b + 1) { b = p; continue; }
      out.push(a === b ? String(a + 1) : (a + 1) + "-" + (b + 1));
      a = b = p;
    }
    if (a !== null) out.push(a === b ? String(a + 1) : (a + 1) + "-" + (b + 1));
    return out.join(", ");
  }
  // the pages typed ("2, 176-207"), 0-based; throws on a bad entry
  function parsePages(text, count) {
    const got = new Set();
    for (const part of String(text || "").split(/[,;\s]+/).filter(Boolean)) {
      const m = /^(\d+)(?:-(\d+))?$/.exec(part);
      if (!m) throw new Error("\"" + part + "\" isn't a page or a range like 3-7.");
      const a = +m[1], b = m[2] ? +m[2] : a;
      if (a < 1 || b < a || b > count) throw new Error("\"" + part + "\" isn't in pages 1-" + count + ".");
      for (let p = a; p <= b; p++) got.add(p - 1);
    }
    if (!got.size) throw new Error("Type the pages to read, like 2, 176-207.");
    return [...got].sort((x, y) => x - y);
  }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsOcr{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsOcr .box{background:#fff;border-radius:8px;width:min(620px,96vw);max-height:94vh;display:flex;" +
      "flex-direction:column;font:15px system-ui,sans-serif;color:#1d2b29}" +
      "#qsOcr .top{display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid #d5dedc}" +
      "#qsOcr .top h2{font:700 17px system-ui,sans-serif;margin:0;flex:1}" +
      "#qsOcr .body{overflow:auto;padding:10px 14px;-webkit-overflow-scrolling:touch}" +
      "#qsOcr .state{padding:8px 10px;border-left:3px solid #0e6a60;background:#f6f8f7;font-size:14px;margin:0 0 10px}" +
      "#qsOcr .state.warn{border-color:#b26a00;background:#fff7e6}" +
      "#qsOcr .state.bad{border-color:#b3261e;background:#fdecea}" +
      "#qsOcr ul{margin:4px 0 8px;padding-left:20px}#qsOcr li{margin:2px 0}" +
      "#qsOcr label.ck{display:flex;align-items:center;gap:10px;min-height:44px;cursor:pointer}" +
      "#qsOcr label.ck input{width:22px;height:22px;margin:0;flex:none}" +
      "#qsOcr input[type=text]{min-height:44px;box-sizing:border-box;border:1px solid #9fb3af;border-radius:5px;" +
      "padding:0 10px;font:16px system-ui,sans-serif;width:100%}" +
      "#qsOcr .sub{margin:0 0 0 32px}" +
      "#qsOcr .hint{font-size:13px;color:#4d5f5c;margin:4px 0}" +
      "#qsOcr .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}" +
      "#qsOcr button.b{min-height:44px;padding:0 16px;border:1px solid #0e6a60;border-radius:5px;background:#fff;" +
      "color:#0e6a60;font:600 15px system-ui,sans-serif;cursor:pointer}" +
      "#qsOcr button.go{background:#0e6a60;color:#fff}#qsOcr button.b:disabled{opacity:.45;cursor:default}" +
      "#qsOcr .bar{height:10px;border-radius:5px;background:#e3e9e7;overflow:hidden;margin:6px 0}" +
      "#qsOcr .bar i{display:block;height:100%;background:#0e6a60;width:0}" +
      "#qsOcr .msg{padding:8px 14px;min-height:20px;font-size:14px;color:#33443f;border-top:1px solid #e3e9e7}" +
      "#qsOcr .msg.warn{color:#b3261e;font-weight:600}#qsOcr .msg.good{color:#0e6a60;font-weight:600}" +
      "#qsOcr .foot{padding:4px 14px 10px;font-size:12px;color:#5d6d69}" +
      "@media (max-width:699px){#qsOcr .box{width:100vw;height:100%;max-height:none;border-radius:0;" +
      "padding-bottom:env(safe-area-inset-bottom)}#qsOcr .top{padding-top:calc(10px + env(safe-area-inset-top))}}" +
      // the mark on a page whose words were read by OCR (not printed)
      ".qsOcrChip{position:absolute;left:6px;top:6px;z-index:5;background:rgba(255,247,230,.95);color:#7a4a00;" +
      "border:1px solid #d9a441;border-radius:12px;padding:2px 10px;font:600 12px system-ui,sans-serif;" +
      "cursor:help;pointer-events:auto;white-space:nowrap}" +
      "@media print{.qsOcrChip{display:none!important}}" +
      "#qsOcrFind{margin-left:6px;min-height:28px;border:1px solid #0e6a60;border-radius:4px;background:#fff;" +
      "color:#0e6a60;font:600 12px system-ui,sans-serif;padding:0 8px;cursor:pointer}" +
      "html body.qsPhone #qsOcrFind,html body.qsTablet #qsOcrFind{min-height:44px;font-size:14px}";
    document.head.appendChild(s);
  }

  function say(t, kind) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", kind === "warn");
    m.classList.toggle("good", kind === "good");
  }
  function setBusy(on) {
    busy = on;
    if (!box) return;
    for (const b of box.querySelectorAll("button.b:not([data-a=stop])")) b.disabled = on;
    const stop = box.querySelector("[data-a=stop]");
    if (stop) stop.disabled = !on;
  }
  function download(bytes, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  // ---- the engines -------------------------------------------------------
  async function features() {
    try {
      return await (await fetch(new URL("version.json", BASE).href, { cache: "no-store" })).json();
    } catch (e) { return {}; }
  }
  async function pdfEngine() {
    try {
      return await window.QSPy.ready((t) => say(t));
    } catch (e) {
      throw new Error("Make Searchable needs the PDF engine, and it couldn't load: " + (e && e.message));
    }
  }
  function addScript(src) {
    return new Promise((res, rej) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = res;
      s.onerror = () => rej(new Error("couldn't load " + src));
      document.head.appendChild(s);
    });
  }
  function simd() {
    try { return WebAssembly.validate(new Uint8Array(SIMD)); } catch (e) { return false; }
  }
  // how many readers at once: one on a phone (memory), two or three on
  // an iPad or a computer - each takes a tile of the page
  function readerCount() {
    if (phone()) return 1;
    const cores = navigator.hardwareConcurrency || 2;
    return Math.max(1, Math.min(3, cores - 1));
  }
  // Every path is given (the worker, the core, the language data): left
  // out, tesseract.js would fetch them from a public CDN - never here.
  async function loadReaders() {
    if (readers) return readers;
    if (readersLoading) return readersLoading;
    readersLoading = (async () => {
      const feats = await features();
      if (!feats.ocr) throw new Error("Make Searchable isn't in this build of the web version yet.");
      say("Loading the text reader (first time only, about 11 MB)…");
      if (!window.Tesseract) await addScript(OCR + "tesseract.min.js");
      const opts = {
        workerPath: OCR + "worker.min.js",
        corePath: OCR + "core/" + (simd() ? "tesseract-core-simd-lstm.wasm.js" : "tesseract-core-lstm.wasm.js"),
        langPath: OCR + "lang",
        workerBlobURL: false,
        cacheMethod: "none",              // the data is in the build already
        gzip: true,
      };
      const list = [];
      try {
        for (let k = readerCount(); k > 0; k--) {
          const w = await window.Tesseract.createWorker("eng", 1 /* LSTM only */, opts);
          // psm 11: scattered text, as the desktop reads drawings and pages
          await w.setParameters({ tessedit_pageseg_mode: "11" });
          list.push(w);
        }
      } catch (e) {
        for (const w of list) { try { await w.terminate(); } catch (x) { /* gone */ } }
        throw new Error("The text reader couldn't start: " + ((e && e.message) || e));
      }
      readers = list;
      return list;
    })();
    try { return await readersLoading; } finally { readersLoading = null; }
  }
  async function dropReaders() {
    const list = readers || [];
    readers = null;
    for (const w of list) { try { await w.terminate(); } catch (e) { /* gone */ } }
  }

  async function call(name, args, files) {
    await pdfEngine();
    return window.QSPy.call(name, args, files);
  }

  // the bytes to read: the PDF as it stands, with the edits written in
  async function source() {
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    if (window.QSEdit && window.QSEdit.bake) return (await window.QSEdit.bake()).bytes;
    return app.pdfDocument.saveDocument();
  }

  // ---- the window ----------------------------------------------------------
  function close() {
    if (busy) return;
    if (box) { box.remove(); box = null; }
    scan = null;
    result = null;
    try { if (window.QSPy && window.QSPy.loaded()) window.QSPy.call("ocr_cancel", {}); } catch (e) { /* none */ }
    dropReaders();
  }

  async function open() {
    if (!app || !app.pdfDocument) {
      if (W().tell) W().tell("Open a PDF first.");
      return;
    }
    if (window.QSEdit && window.QSEdit.setTool && window.QSEdit.tool && window.QSEdit.tool()) window.QSEdit.setTool(null);
    if (box) { box.remove(); box = null; }
    box = document.createElement("div");
    box.id = "qsOcr";
    box.innerHTML = "<div class='box' role='dialog' aria-label='Make Searchable (OCR)'><div class='top'>" +
      "<h2>Make Searchable (OCR)</h2><button class='b' data-a='close'>Close</button></div>" +
      "<div class='body'><div class='state'>Reading the PDF…</div></div><div class='msg'></div>" +
      "<div class='foot'>Done on this device: the PDF isn't sent anywhere.</div></div>";
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    document.body.appendChild(box);
    box.querySelector("[data-a=close]").onclick = close;
    setBusy(true);
    try {
      const feats = await features();
      if (!feats.ocr) throw new Error("Make Searchable isn't in this build of the web version yet.");
      const bytes = await source();
      scan = await call("ocr_begin", { path: IN }, { [IN]: bytes });
      scan.bytes = bytes;
      say("");
      setBusy(false);
      showPlan();
    } catch (e) {
      console.error("ocr:", e);
      setBusy(false);
      const body = box && box.querySelector(".body");
      if (body) body.innerHTML = "<div class='state bad'>" + esc((e && e.message) || "The PDF couldn't be read.") + "</div>";
      say("");
    }
  }

  function showPlan() {
    const body = box.querySelector(".body");
    const k = scan.kinds;
    const of = (kind) => k.map((x, i) => (x === kind ? i : -1)).filter((i) => i >= 0);
    const scans = of("scan"), mixed = of("mixed"), photos = of("photo"), blank = of("blank");
    const done = of("ocr"), text = of("text");
    const lines = [];
    if (text.length) lines.push(text.length === 1 ? "1 page has its own text: left exactly as it is."
                                                  : text.length + " pages have their own text: left exactly as they are.");
    if (done.length) lines.push(plural(done.length, "page was", "pages were") + " read by OCR before (" + esc(ranges(done)) +
                                "): left as " + (done.length === 1 ? "it is" : "they are") + ".");
    if (scans.length) lines.push("<b>" + plural(scans.length, "scanned page") + "</b> with no text: " + esc(ranges(scans)) + ".");
    if (mixed.length) lines.push(plural(mixed.length, "scanned page has", "scanned pages have") + " only a few typed words (a stamp, say): " +
                                 esc(ranges(mixed)) + ".");
    if (photos.length) lines.push(plural(photos.length, "page looks", "pages look") + " like a photo, not a document or drawing: " +
                                  esc(ranges(photos)) + ". Skipped unless typed below (OCR would mostly add junk).");
    if (blank.length) lines.push(plural(blank.length, "page is", "pages are") + " blank: " + esc(ranges(blank)) + ".");
    const want = scans.concat(mixed).sort((a, b) => a - b);
    let html = "<div class='state'>This PDF has " + plural(scan.pages, "page") + ".<ul><li>" + lines.join("</li><li>") + "</li></ul></div>";
    if (!want.length && !photos.length) {
      html += "<p>There's nothing to read: every page already has searchable text" +
        (blank.length ? " or is blank" : "") + ".</p>";
      body.innerHTML = html;
      return;
    }
    html +=
      "<label class='ck'><input type='radio' name='qsOcrWhich' value='all'" + (want.length ? " checked" : " disabled") + ">" +
      "<span>The scanned pages (" + want.length + ")</span></label>" +
      (mixed.length ? "<label class='ck sub'><input type='checkbox' id='qsOcrMixed' checked><span>Include the " +
        plural(mixed.length, "page") + " with a few typed words. Only words that aren't there already are added.</span></label>" : "") +
      "<label class='ck'><input type='radio' name='qsOcrWhich' value='typed'" + (want.length ? "" : " checked") + ">" +
      "<span>These pages:</span></label>" +
      "<div class='sub'><input type='text' id='qsOcrPages' inputmode='numeric' autocomplete='off' " +
      "placeholder='like 2, 176-207' value='" + esc(ranges(want)) + "' aria-label='Pages to read'></div>" +
      "<p class='hint'>OCR text is a best guess. Check numbers, sizes and names against the page before you rely on " +
      "them. Pages read by OCR are marked, and show <b>Text read by OCR</b> at the top.</p>" +
      "<div class='row'><button class='b go' data-a='go'>Read the pages</button>" +
      "<button class='b' data-a='stop' disabled>Stop</button></div>" +
      "<div class='prog' hidden><div class='bar'><i></i></div><div class='hint' id='qsOcrStep'></div></div>";
    body.innerHTML = html;
    const typed = body.querySelector("#qsOcrPages");
    const pick = (v) => { const r = body.querySelector("input[name=qsOcrWhich][value=" + v + "]"); if (r) r.checked = true; };
    typed.addEventListener("input", () => pick("typed"));
    typed.addEventListener("focus", () => pick("typed"));
    body.querySelector("[data-a=go]").onclick = () => {
      let pages;
      try {
        const which = (body.querySelector("input[name=qsOcrWhich]:checked") || {}).value;
        if (which === "typed") {
          pages = parsePages(typed.value, scan.pages);
        } else {
          const mx = body.querySelector("#qsOcrMixed");
          pages = scans.concat(mx && !mx.checked ? [] : mixed).sort((a, b) => a - b);
        }
      } catch (e) { say(e.message, "warn"); return; }
      run(pages);
    };
    body.querySelector("[data-a=stop]").onclick = () => {
      stopAsked = true;
      say("Stopping after this page…");
    };
  }

  // ---- reading ---------------------------------------------------------------
  async function readTiles(list) {
    // tiles shared out to the readers; the TSV comes back in tile order
    const out = new Array(list.length);
    let next = 0;
    const one = async (w) => {
      while (next < list.length) {
        const k = next++;
        const png = await window.QSPy.readFile(list[k].file);
        const got = await w.recognize(png, {}, { text: false, tsv: true });
        out[k] = (got && got.data && got.data.tsv) || "";
      }
    };
    await Promise.all(readers.map(one));
    return out;
  }

  async function run(pages) {
    const body = box.querySelector(".body");
    const kinds = scan.kinds;
    const skip = pages.filter((p) => !["scan", "mixed", "photo"].includes(kinds[p]));
    const todo = pages.filter((p) => ["scan", "mixed", "photo"].includes(kinds[p]));
    if (!todo.length) {
      say("None of those pages needs reading: they have their own text, were read before, or are blank.", "warn");
      return;
    }
    stopAsked = false;
    setBusy(true);
    const prog = body.querySelector(".prog");
    const bar = body.querySelector(".bar i");
    const step = body.querySelector("#qsOcrStep");
    prog.hidden = false;
    for (const el of body.querySelectorAll("input")) el.disabled = true;
    const report = { read: [], empty: [], unsure: [], skipped: skip, notRead: [], low: [] };
    try {
      await loadReaders();
      let n = 0;
      for (const p of todo) {
        if (stopAsked || !box) break;
        n++;
        bar.style.width = Math.round(((n - 1) / todo.length) * 100) + "%";
        step.textContent = "Page " + (p + 1) + " (" + n + " of " + todo.length + "): drawing it…";
        const t = await call("ocr_tiles", { page: p });
        step.textContent = "Page " + (p + 1) + " (" + n + " of " + todo.length + "): reading " +
          plural(t.tiles.length, "part") + "…";
        const tsv = await readTiles(t.tiles);
        const got = await call("ocr_add", { page: p, tsv });
        if (got.words) {
          report.read.push({ page: p, words: got.words, conf: got.conf });
          if (got.conf < LOW_CONF) report.low.push(p);
        } else if (got.unsure) {
          report.unsure.push(p);
        } else {
          report.empty.push(p);
        }
      }
      report.notRead = todo.filter((p) => !report.read.some((r) => r.page === p) && !report.empty.includes(p) &&
                                   !report.unsure.includes(p));
      bar.style.width = "100%";
      if (!report.read.length) {
        await call("ocr_cancel", {});
        result = { report, bytes: null };
        showResult();
        return;
      }
      step.textContent = "Saving and checking…";
      const fin = await call("ocr_finish", { out: OUT });
      const bytes = await window.QSPy.readFile(OUT);
      const bad = await secondCheck(bytes, report.read.map((r) => r.page), scan.pages);
      if (bad.length) {
        throw new Error("The searchable copy didn't pass the second check, so it wasn't used: " + bad.slice(0, 4).join("; "));
      }
      result = { report, bytes, fin };
      // the open PDF becomes the searchable one (Save PDF keeps it)
      const keep = app.page;
      if (window.QSEdit && window.QSEdit.reloadBytes) {
        // (a copy: PDF.js takes the bytes it's given for its worker)
        await window.QSEdit.reloadBytes(bytes.slice());
        try { app.page = Math.min(keep, app.pagesCount); } catch (e) { /* first page */ }
      }
      showResult();
    } catch (e) {
      console.error("ocr:", e);
      say((e && e.message) || "That didn't work.", "warn");
      try { await call("ocr_cancel", {}); } catch (x) { /* none */ }
      prog.hidden = true;
    } finally {
      setBusy(false);
      dropReaders();                  // the memory back (a phone needs it)
    }
  }

  // PDF.js, a second reader: same pages, and each OCR page has its marked
  // words (the viewer's mark comes from the same place)
  async function secondCheck(bytes, read, count) {
    const bad = [];
    const task = window.pdfjsLib.getDocument({ data: bytes.slice(0), isEvalSupported: false, stopAtErrors: true });
    let pdf;
    try { pdf = await task.promise; } catch (e) { return ["it doesn't open (" + (e && e.message) + ")"]; }
    try {
      if (pdf.numPages !== count) bad.push("it has " + pdf.numPages + " pages, not " + count);
      for (const p of read) {
        const words = await ocrWords(await pdf.getPage(p + 1));
        if (!words) bad.push("page " + (p + 1) + " has no OCR words");
      }
    } finally { await pdf.destroy(); }
    return bad;
  }
  // how many words a page has inside its /QSOCR block (0: none)
  async function ocrWords(page) {
    const tc = await page.getTextContent({ includeMarkedContent: true });
    let depth = 0, inside = 0, n = 0;
    for (const it of tc.items) {
      if (it.type === "beginMarkedContent" || it.type === "beginMarkedContentProps") {
        depth++;
        if (it.tag === "QSOCR" && !inside) inside = depth;
      } else if (it.type === "endMarkedContent") {
        if (inside === depth) inside = 0;
        depth--;
      } else if (inside && it.str && it.str.trim()) {
        n += it.str.trim().split(/\s+/).length;
      }
    }
    return n;
  }

  function showResult() {
    const body = box && box.querySelector(".body");
    if (!body) return;
    const r = result.report;
    const words = r.read.reduce((a, x) => a + x.words, 0);
    let html = "";
    if (r.read.length) {
      const avg = Math.round(r.read.reduce((a, x) => a + x.conf * x.words, 0) / Math.max(1, words));
      html += "<div class='state'><b>" + plural(r.read.length, "page") + " made searchable</b>: " +
        esc(ranges(r.read.map((x) => x.page))) + " (" + words.toLocaleString() + " words, average confidence " + avg + "%). " +
        "The open PDF has the text now: Find works on these pages. <b>Save PDF</b> to keep it, or save a copy below.</div>";
    }
    if (r.low.length) {
      html += "<div class='state warn'>Read with low confidence, check the text: " + esc(ranges(r.low)) +
        ". A faint or skewed scan reads badly; a cleaner scan reads better.</div>";
    }
    if (r.empty.length) {
      html += "<div class='state bad'><b>Nothing readable found</b> on " + esc(ranges(r.empty)) +
        ". " + (r.empty.length === 1 ? "That page was left as it was and still can't" : "Those pages were left as they were and still can't") +
        " be searched.</div>";
    }
    if (r.unsure.length) {
      html += "<div class='state bad'><b>Only a few unsure fragments found</b> on " + esc(ranges(r.unsure)) +
        " (what OCR makes of scribbles, a photo or a poor scan), so nothing was added: " +
        (r.unsure.length === 1 ? "that page" : "those pages") + " still can't be searched.</div>";
    }
    if (r.notRead.length) {
      html += "<div class='state warn'>Stopped before " + esc(ranges(r.notRead)) + ": not read, still not searchable.</div>";
    }
    if (r.skipped.length) {
      html += "<p class='hint'>Not read, because they have their own text, were read before, or are blank: " +
        esc(ranges(r.skipped)) + ".</p>";
    }
    if (!r.read.length && !r.empty.length && !r.unsure.length && !r.notRead.length) html += "<p>Nothing was read.</p>";
    html += "<div class='row'>" + (result.bytes ? "<button class='b go' data-a='save'>Save searchable copy</button>" : "") +
      "<button class='b' data-a='done'>Done</button></div>";
    body.innerHTML = html;
    const save = body.querySelector("[data-a=save]");
    if (save) save.onclick = () => download(result.bytes, baseName() + " - searchable.pdf");
    body.querySelector("[data-a=done]").onclick = close;
    say(r.read.length ? "Checked: the pages look the same, and only the pages listed changed." : "", r.read.length ? "good" : "");
    chips.clear();
    if (W().tell && r.read.length) W().tell(plural(r.read.length, "page") + " made searchable.");
  }

  // ---- the mark on each OCR page ------------------------------------------
  async function markPage(e) {
    const view = e && e.source;
    if (!view || !view.div || !app.pdfDocument) return;
    const n = e.pageNumber;
    const key = (app.pdfDocument.fingerprints || []).join("/") + "/" + n;
    let has = chips.get(key);
    if (has === undefined) {
      try {
        has = (await ocrWords(view.pdfPage || await app.pdfDocument.getPage(n))) > 0;
      } catch (x) { has = false; }
      chips.set(key, has);
    }
    const old = view.div.querySelector(".qsOcrChip");
    if (!has) { if (old) old.remove(); return; }
    if (old) return;
    const c = document.createElement("div");
    c.className = "qsOcrChip";
    c.textContent = "Text read by OCR";
    c.title = "This page is a scan. Its searchable text was read by OCR and may have mistakes: check numbers and names against the page.";
    c.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (W().tell) W().tell(c.title);
    });
    view.div.appendChild(c);
  }

  // ---- where it is reached ---------------------------------------------------
  // The >> menu (a computer, an iPad), the phone's More sheet after
  // Pages, and the Find bar, where a scan shows it can't be searched.
  function addToMenu() {
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (!menu || document.getElementById("qsOcrMenu")) return !!menu;
    const b = document.createElement("button");
    b.type = "button";
    b.id = "qsOcrMenu";
    b.className = "toolbarButton labeled";
    b.title = "Read scanned pages so they can be searched and copied (OCR, on this device)";
    const t = document.createElement("span");
    t.textContent = "Make Searchable (OCR)";
    b.appendChild(t);
    b.addEventListener("click", () => {
      const sec = document.getElementById("secondaryToolbar");
      if (sec && !sec.classList.contains("hidden")) {
        const tog = document.getElementById("secondaryToolbarToggle");
        if (tog) tog.click();
      }
      open();
    });
    const props = document.getElementById("documentProperties");
    if (props) props.before(b); else menu.appendChild(b);
    return true;
  }
  function addToMore(sheet) {
    const box0 = sheet.querySelector(".sheet");
    if (!box0 || box0.querySelector("[data-qs-ocr]")) return;
    const b = document.createElement("button");
    b.type = "button"; b.className = "item"; b.textContent = "Make Searchable (OCR)";
    b.title = "Read scanned pages so they can be searched";
    b.dataset.pdf = "1"; b.dataset.qsOcr = "1";
    b.addEventListener("click", () => { sheet.hidden = true; open(); });
    const items = [...box0.querySelectorAll("button.item")];
    const after = items.find((x) => x.dataset.qsProtect) || items.find((x) => (window.QSLang ? window.QSLang.english(x) : x.textContent) === "Pages");
    if (after) after.after(b); else box0.appendChild(b);
  }
  function addToFind() {
    const bar = document.getElementById("findbar");
    if (!bar || document.getElementById("qsOcrFind")) return;
    const b = document.createElement("button");
    b.type = "button";
    b.id = "qsOcrFind";
    b.textContent = "Scans? Make Searchable";
    b.title = "Scanned pages can't be searched until their words are read (OCR, on this device)";
    b.addEventListener("click", () => open());
    const where = bar.querySelector("#findbarMessageContainer") || bar.lastElementChild;
    if (where) where.after(b); else bar.appendChild(b);
  }

  function start() {
    app = window.PDFViewerApplication;
    css();
    if (!addToMenu()) {
      const t = setInterval(() => { if (addToMenu()) clearInterval(t); }, 300);
      setTimeout(() => clearInterval(t), 20000);
    }
    addToFind();
    const more = document.getElementById("qsMore");
    if (more) addToMore(more);
    new MutationObserver((list) => {
      for (const m of list) for (const n of m.addedNodes) if (n.nodeType === 1 && n.id === "qsMore") addToMore(n);
    }).observe(document.body, { childList: true });
    app.eventBus.on("pagerendered", (e) => { markPage(e); });
    app.eventBus.on("documentloaded", () => { chips.clear(); });
  }

  window.QSOcr = { open, close, ranges, parsePages, ocrWords };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(start)
      .catch((e) => console.error("ocr:", e));
  });
})();
