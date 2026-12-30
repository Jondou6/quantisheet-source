// QuantiSheet on the web - Print Preview (Dec 29: "program needs to
// support print preview"), as the desktop's File > Print Preview: each page
// as it will sit on the paper, with your edits, markups and takeoff, one
// page at a time, before anything goes to the printer. On a computer, an
// iPad, an iPhone and Android.
//
//   Print (the toolbar's printer, the >> menu, the phone's More sheet and
//   Ctrl+P / Command+P) opens the preview first. Untick "Show this preview
//   every time I print" to print straight away (kept on this device,
//   localStorage qsPrintPreview); Print Preview in the >> menu and in More
//   always shows it.
//
//   In the preview: Previous / Next (or the arrow keys, or a swipe), the
//   paper (Letter, Legal, Tabloid, ARCH C-E, A4-A1) and the way round
//   (Auto, Portrait, Landscape), and which pages: all, this page, or a list
//   such as 1-4, 7. Print hands exactly those pages, fitted to that paper,
//   to the browser's own print window (the printer is chosen there). The
//   Android app can't print (its web view has no printing): the preview
//   shows, and Print says to save the PDF and print it from another app.
//
// The pages are drawn from the job as Save Job writes it (QSJobs.jobBytes:
// edits written in, this browser's takeoff inside), so what prints is what
// the preview shows, and both match the desktop's print. If the job can't
// be made, the open PDF with its form entries and markups is used. The
// takeoff measured in this browser travels beside the pages (the job's
// attachment), so it is laid over each page as the screen draws it.
(function () {
  "use strict";
  const KEY = "qsPrintPreview";      // "off": Print prints straight away
  const PAPER_KEY = "qsPrintPaper";
  const MARGIN_IN = 0.25;            // kept clear for the printer's edge
  const PRINT_DPI = 150;             // as PDF.js prints
  const MAX_PX = 16e6;               // an iPhone's largest canvas is 16.7M px
  // [key, name, short side, long side] in inches
  const PAPERS = [
    ["letter", "Letter (8.5 x 11 in)", 8.5, 11], ["legal", "Legal (8.5 x 14 in)", 8.5, 14],
    ["tabloid", "Tabloid (11 x 17 in)", 11, 17], ["archc", "ARCH C (18 x 24 in)", 18, 24],
    ["archd", "ARCH D (24 x 36 in)", 24, 36], ["arche", "ARCH E (36 x 48 in)", 36, 48],
    ["a4", "A4 (210 x 297 mm)", 8.27, 11.69], ["a3", "A3 (297 x 420 mm)", 11.69, 16.54],
    ["a2", "A2 (420 x 594 mm)", 16.54, 23.39], ["a1", "A1 (594 x 841 mm)", 23.39, 33.11]];
  const WAYS = [["auto", "Auto (as the pages are)"], ["portrait", "Portrait"], ["landscape", "Landscape"]];

  // the browser's own print, kept before PDF.js puts its own in its place
  // (this file loads before PDF.js's viewer runs)
  const nativePrint = window.print;
  let box = null, st = null;

  function app() { return window.PDFViewerApplication; }
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function wanted() { try { return localStorage.getItem(KEY) !== "off"; } catch (e) { return true; } }
  function setWanted(on) { try { localStorage.setItem(KEY, on ? "on" : "off"); } catch (e) { /* private mode */ } }
  function savedPaper() {
    try { const p = JSON.parse(localStorage.getItem(PAPER_KEY) || "{}"); return p && typeof p === "object" ? p : {}; } catch (e) { return {}; }
  }
  function keepPaper(paper, way) { try { localStorage.setItem(PAPER_KEY, JSON.stringify({ paper, way })); } catch (e) {} }

  // ---- pages and paper (no screen: tested on their own) --------------------
  // "1-4, 7" -> [0,1,2,3,6] (0-based, in order, no repeats); null if it
  // can't be read or names a page the PDF hasn't got
  function parsePages(text, n) {
    const out = [], seen = new Set();
    const parts = String(text || "").split(/[,;\s]+/).filter(Boolean);
    if (!parts.length) return null;
    for (const p of parts) {
      const m = /^(\d+)(?:\s*[-–]\s*(\d+))?$/.exec(p);
      if (!m) return null;
      let a = +m[1], b = m[2] ? +m[2] : a;
      if (a > b) [a, b] = [b, a];
      if (a < 1 || b > n) return null;
      for (let i = a; i <= b; i++) if (!seen.has(i)) { seen.add(i); out.push(i - 1); }
    }
    return out;
  }
  // the paper in inches [w, h], turned the way asked; Auto follows the
  // pages: landscape when most of the chosen pages are wider than tall
  function paperSize(key, way, sizes) {
    const p = PAPERS.find((x) => x[0] === key) || PAPERS[0];
    let land = way === "landscape";
    if (way === "auto") {
      const wide = sizes.filter((s) => s.width > s.height).length;
      land = wide * 2 > sizes.length;
    }
    return land ? [p[3], p[2]] : [p[2], p[3]];
  }
  // a w x h sheet fitted into the box (x, y, bw, bh), keeping its shape and
  // centred, as the desktop's print_preview.fit (and the print) does
  function fit(w, h, x, y, bw, bh) {
    if (w <= 0 || h <= 0) return [x, y, 0, 0];
    const s = Math.min(bw / w, bh / h);
    return [x + (bw - w * s) / 2, y + (bh - h * s) / 2, w * s, h * s];
  }

  // ---- the document the pages come from ------------------------------------
  async function source() {
    const a = app();
    try {
      if (window.QSJobs && window.QSJobs.jobBytes) {
        const got = await window.QSJobs.jobBytes(a);
        const bytes = got && got.bytes ? got.bytes : got;
        if (bytes && bytes.length) {
          const doc = await window.pdfjsLib.getDocument({ data: bytes, isEvalSupported: false }).promise;
          if (doc.numPages === a.pagesCount) return { doc, own: true, storage: null };
          doc.destroy();
        }
      }
    } catch (e) { console.warn("print preview: the job couldn't be made, the open PDF is used", e); }
    // the open PDF, its form entries and PDF.js markups printed in
    const storage = a.pdfDocument.annotationStorage ? a.pdfDocument.annotationStorage.print : null;
    return { doc: a.pdfDocument, own: false, storage };
  }

  // one page drawn on its paper into `canvas`, `pxPerIn` pixels an inch
  async function takeoffOver(ctx, index, vp1, x, y, w, h) {
    const T = window.QSTakeoff;
    if (!T || !T.pageLayer) return false;
    let L = null;
    try { L = T.pageLayer(index); } catch (e) { return false; }
    if (!L || !L.svg.childNodes.length || !L.width || !L.height) return false;
    // drawn for the page turned as it is on paper
    if ((((L.rotation - (vp1.rotation || 0)) % 360) + 360) % 360) return false;
    const svg = L.svg.cloneNode(true);
    svg.removeAttribute("style");
    svg.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    svg.setAttribute("width", String(L.width));
    svg.setAttribute("height", String(L.height));
    svg.setAttribute("viewBox", "0 0 " + L.width + " " + L.height);
    const img = new Image();
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(new XMLSerializer().serializeToString(svg));
    try { await img.decode(); } catch (e) { return false; }
    ctx.drawImage(img, x, y, w, h);
    return true;
  }

  async function drawOnPaper(src, index, paperIn, pxPerIn, canvas, frame, takeoff) {
    const page = await src.doc.getPage(index + 1);
    const vp1 = page.getViewport({ scale: 1 });
    const W = Math.round(paperIn[0] * pxPerIn), H = Math.round(paperIn[1] * pxPerIn);
    canvas.width = W; canvas.height = H;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, W, H);
    const m = MARGIN_IN * pxPerIn;
    const [x, y, w, h] = fit(vp1.width, vp1.height, m, m, W - 2 * m, H - 2 * m);
    const vp = page.getViewport({ scale: w / vp1.width, offsetX: x, offsetY: y });
    const opts = { canvasContext: ctx, viewport: vp, intent: "print" };
    if (window.pdfjsLib.AnnotationMode) opts.annotationMode = window.pdfjsLib.AnnotationMode.ENABLE_STORAGE;
    if (src.storage) opts.printAnnotationStorage = src.storage;
    await page.render(opts).promise;
    // the takeoff measured in this browser is kept beside the pages (the
    // job's attachment), not drawn on them: lay it over the page as the
    // screen shows it (Dec 29)
    if (takeoff !== false && await takeoffOver(ctx, index, vp1, x, y, w, h)) {
      try { ctx.getImageData(0, 0, 1, 1); } catch (e) {
        // a browser that won't let a page print over a drawing: the page
        // without it, rather than nothing
        return drawOnPaper(src, index, paperIn, pxPerIn, canvas, frame, false);
      }
    }
    if (frame) {     // the edge the printer keeps clear, as on the desktop
      ctx.strokeStyle = "#c8c8c8";
      ctx.lineWidth = Math.max(1, pxPerIn / 96);
      ctx.strokeRect(m, m, W - 2 * m, H - 2 * m);
    }
    return { page: [vp1.width, vp1.height] };
  }

  // ---- the window -----------------------------------------------------------
  function css() {
    if (document.getElementById("qsPrintCss")) return;
    const s = document.createElement("style");
    s.id = "qsPrintCss";
    const F = "font:14px system-ui,-apple-system,'Segoe UI',sans-serif;";
    s.textContent =
      "#qsPrint{position:fixed;inset:0;z-index:100050;background:rgba(10,14,20,.55);display:flex;align-items:center;justify-content:center;" + F + "}" +
      "#qsPrint[hidden]{display:none}" +
      "#qsPrint .box{background:#fff;color:#16181d;border-radius:14px;width:min(980px,96vw);height:min(820px,94vh);display:flex;flex-direction:column;overflow:hidden;box-shadow:0 12px 40px rgba(0,0,0,.35)}" +
      "#qsPrint .top,#qsPrint .bottom{display:flex;flex-wrap:wrap;align-items:center;gap:8px 10px;padding:10px 14px}" +
      "#qsPrint .top{border-bottom:1px solid #e3e5ea}#qsPrint .bottom{border-top:1px solid #e3e5ea}" +
      "#qsPrint h2{font:600 17px system-ui,-apple-system,sans-serif;margin:0 8px 0 0}" +
      "#qsPrint button{" + F + "min-height:36px;padding:0 14px;border:1px solid #c9ccd3;border-radius:8px;background:#fff;color:#16181d;cursor:pointer}" +
      "#qsPrint button:disabled{opacity:.45;cursor:default}" +
      "#qsPrint button.go{background:#0b6e4f;border-color:#0b6e4f;color:#fff;font-weight:600}" +
      "#qsPrint select,#qsPrint input[type=text]{font:16px system-ui,sans-serif;border:1px solid #c9ccd3;border-radius:8px;padding:5px 8px;background:#fff;color:#16181d}" +
      "#qsPrint input[type=text]{width:120px}" +
      "#qsPrint label{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}" +
      "#qsPrint .where{min-width:96px;text-align:center}" +
      "#qsPrint .view{flex:1;min-height:0;background:#6b6b6b;display:flex;align-items:center;justify-content:center;padding:12px;touch-action:pan-y}" +
      "#qsPrint .view canvas{max-width:100%;max-height:100%;box-shadow:0 2px 10px rgba(0,0,0,.45);background:#fff}" +
      "#qsPrint .note{color:#555;font-size:13px}#qsPrint .note.bad{color:#b3261e}" +
      "#qsPrint .grow{flex:1}" +
      "@media (max-width:700px){#qsPrint .box{width:100vw;height:100%;border-radius:0}" +
      "#qsPrint .top,#qsPrint .bottom{padding:8px 10px}#qsPrint button{min-height:44px}" +
      "#qsPrint h2{width:100%}#qsPrint .top .grow{display:none}#qsPrint .where{flex:1}" +
      "#qsPrint .top label{width:100%}#qsPrint .top select{flex:1;min-width:0}" +
      "#qsPrint .bottom .grow{display:none}#qsPrint .note{width:100%}" +
      "#qsPrint .acts{display:flex;gap:10px;width:100%}#qsPrint .acts button{flex:1}}" +
      "#qsPrint .acts{display:inline-flex;gap:8px}" +
      // printing: only the pages, nothing of the app or this window
      "@media print{body[data-qsprinting]>*:not(#printContainer){display:none!important}" +
      "body[data-qsprinting] #printContainer{display:block!important}" +
      "body[data-qsprinting] #printContainer>.printedPage img{width:100%;height:100%;max-width:none;max-height:none;object-fit:contain}}";
    document.head.appendChild(s);
  }

  function build() {
    css();
    box = el("div"); box.id = "qsPrint"; box.hidden = true;
    box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Print Preview");
    box.innerHTML =
      "<div class='box'>" +
      "<div class='top'><h2>Print Preview</h2>" +
      "<button type='button' data-a='prev' title='Previous page'>◀ Previous</button>" +
      "<span class='where'></span>" +
      "<button type='button' data-a='next' title='Next page'>Next ▶</button>" +
      "<span class='grow'></span>" +
      "<label>Paper <select data-k='paper'></select></label>" +
      "<label>Turn <select data-k='way'></select></label></div>" +
      "<div class='view'><canvas></canvas></div>" +
      "<div class='bottom'><span>Print:</span>" +
      "<label><input type='radio' name='qsPrPages' value='all' checked> <span data-k='alln'>All pages</span></label>" +
      "<label><input type='radio' name='qsPrPages' value='this'> This page</label>" +
      "<label><input type='radio' name='qsPrPages' value='some'> Pages:</label>" +
      "<input type='text' data-k='range' placeholder='e.g. 1-4, 7' inputmode='numeric' aria-label='Pages to print'>" +
      "<span class='note'></span><span class='grow'></span>" +
      "<label title='Untick to print straight away; Print Preview in the menu still shows it'>" +
      "<input type='checkbox' data-k='always'> Show this preview every time I print</label>" +
      "<span class='acts'><button type='button' data-a='close'>Close</button>" +
      "<button type='button' class='go' data-a='print'>Print…</button></span></div></div>";
    const q = (s) => box.querySelector(s);
    const paper = q("[data-k=paper]"), way = q("[data-k=way]");
    for (const [k, n] of PAPERS) paper.add(new Option(n, k));
    for (const [k, n] of WAYS) way.add(new Option(n, k));
    q("[data-a=prev]").addEventListener("click", () => step(-1));
    q("[data-a=next]").addEventListener("click", () => step(1));
    q("[data-a=close]").addEventListener("click", () => close());
    q("[data-a=print]").addEventListener("click", () => printChosen());
    paper.addEventListener("change", () => { keepPaper(paper.value, way.value); show(); });
    way.addEventListener("change", () => { keepPaper(paper.value, way.value); show(); });
    q("[data-k=range]").addEventListener("input", () => { box.querySelector("input[value=some]").checked = true; note(); });
    box.querySelectorAll("input[name=qsPrPages]").forEach((r) => r.addEventListener("change", () => { note(); show(); }));
    q("[data-k=always]").addEventListener("change", (e) => setWanted(e.target.checked));
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    box.addEventListener("keydown", (e) => {
      if (e.target && e.target.tagName === "INPUT" && e.target.type === "text") return;
      if (e.key === "ArrowRight" || e.key === "PageDown") { step(1); e.preventDefault(); }
      else if (e.key === "ArrowLeft" || e.key === "PageUp") { step(-1); e.preventDefault(); }
      else if (e.key === "Escape") { close(); e.preventDefault(); }
      e.stopPropagation();
    });
    // a swipe on a phone or iPad turns the page
    let x0 = null;
    const view = q(".view");
    view.addEventListener("touchstart", (e) => { x0 = e.touches.length === 1 ? e.touches[0].clientX : null; }, { passive: true });
    view.addEventListener("touchend", (e) => {
      if (x0 == null) return;
      const dx = e.changedTouches[0].clientX - x0; x0 = null;
      if (Math.abs(dx) > 50) step(dx < 0 ? 1 : -1);
    }, { passive: true });
    document.body.appendChild(box);
  }

  function chosen() {
    const n = st.count;
    const v = (box.querySelector("input[name=qsPrPages]:checked") || {}).value;
    if (v === "this") return [st.page];
    if (v === "some") return parsePages(box.querySelector("[data-k=range]").value, n);
    return Array.from({ length: n }, (_, i) => i);
  }
  function sizesOf(list) { return list.map((i) => st.sizes[i]).filter(Boolean); }
  function currentPaper() {
    const list = chosen() || [st.page];
    return paperSize(box.querySelector("[data-k=paper]").value, box.querySelector("[data-k=way]").value, sizesOf(list));
  }
  function note(text, bad) {
    const n = box.querySelector(".note");
    if (text == null) {
      const list = chosen();
      if (!list) { n.textContent = "Type pages like 1-4, 7"; n.classList.add("bad"); return; }
      const p = PAPERS.find((x) => x[0] === box.querySelector("[data-k=paper]").value) || PAPERS[0];
      const [w, h] = currentPaper();
      text = list.length + " page" + (list.length === 1 ? "" : "s") + " on " + p[1].split(" (")[0] + ", " +
        (w > h ? "landscape" : "portrait") + ", fitted to the paper";
      bad = false;
    }
    n.textContent = text;
    n.classList.toggle("bad", !!bad);
  }
  function step(d) {
    if (!st) return;
    st.page = Math.max(0, Math.min(st.count - 1, st.page + d));
    show();
  }
  async function show() {
    if (!st || !st.src) return;
    const q = (s) => box.querySelector(s);
    q(".where").textContent = "Page " + (st.page + 1) + " of " + st.count;
    q("[data-a=prev]").disabled = st.page <= 0;
    q("[data-a=next]").disabled = st.page >= st.count - 1;
    note();
    const ticket = ++st.ticket;
    delete box.dataset.shown;
    const paperIn = currentPaper();
    const view = q(".view");
    // drawn sharp for the room it has (the screen's own pixels)
    const room = Math.max(200, Math.min(view.clientWidth || 600, 1600) - 24);
    const roomH = Math.max(200, Math.min(view.clientHeight || 600, 1600) - 24);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const pxPerIn = Math.min(room / paperIn[0], roomH / paperIn[1]) * dpr;
    const c = document.createElement("canvas");
    try {
      await drawOnPaper(st.src, st.page, paperIn, pxPerIn, c, true);
    } catch (e) { console.error("print preview:", e); return; }
    if (!st || ticket !== st.ticket) return;          // a newer page asked for
    c.style.width = (c.width / dpr) + "px";
    c.style.height = (c.height / dpr) + "px";
    q(".view canvas").replaceWith(c);
    st.shown = st.page;
    box.dataset.shown = String(st.page + 1);      // drawn (the tests wait for it)
  }

  async function open() {
    const a = app();
    if (!a || !a.pdfDocument) return;
    if (!box) build();
    if (st && st.busy) return;
    const old = st;
    st = { page: Math.max(0, (a.page || 1) - 1), count: a.pagesCount, sizes: [], ticket: 0, src: null };
    if (old && old.src && old.src.own) old.src.doc.destroy();
    const saved = savedPaper();
    box.querySelector("[data-k=paper]").value = PAPERS.some((p) => p[0] === saved.paper) ? saved.paper : "letter";
    box.querySelector("[data-k=way]").value = WAYS.some((w) => w[0] === saved.way) ? saved.way : "auto";
    box.querySelector("input[value=all]").checked = true;
    box.querySelector("[data-k=range]").value = "";
    box.querySelector("[data-k=alln]").textContent = "All " + st.count + " page" + (st.count === 1 ? "" : "s");
    box.querySelector("[data-k=always]").checked = wanted();
    box.querySelector("[data-a=print]").disabled = true;
    delete box.dataset.shown;
    box.hidden = false;
    box.querySelector(".where").textContent = "Page " + (st.page + 1) + " of " + st.count;
    note("Getting the pages ready…");
    const me = st;
    try {
      me.src = await source();
      // every page's size, for Auto (portrait or landscape)
      for (let i = 0; i < me.count; i++) {
        const p = await me.src.doc.getPage(i + 1);
        const v = p.getViewport({ scale: 1 });
        me.sizes.push({ width: v.width, height: v.height });
      }
    } catch (e) {
      console.error("print preview:", e);
      if (st === me) note("The pages couldn't be drawn: " + (e && e.message || e), true);
      return;
    }
    if (st !== me || box.hidden) return;
    box.querySelector("[data-a=print]").disabled = false;
    box.querySelector("[data-a=next]").focus();
    show();
  }

  function close() {
    if (!box) return;
    box.hidden = true;
    if (st && !st.busy) {
      if (st.src && st.src.own) st.src.doc.destroy();
      st = null;
    }
  }

  // ---- printing ------------------------------------------------------------
  async function printChosen() {
    if (!st || !st.src || st.busy) return;
    if (window.QSAndroid) {
      // the Android app can't reach a printer (no printing in its web view;
      // the guide says so): the preview still shows what would print
      note("The Android app can't print. Save the PDF and print it from another app, " +
        "or open QuantiSheet in your phone's browser to print from there.", true);
      return;
    }
    const list = chosen();
    if (!list || !list.length) { note("Type pages like 1-4, 7", true); return; }
    const paperIn = currentPaper();
    st.busy = true;
    const btn = box.querySelector("[data-a=print]");
    btn.disabled = true;
    const holder = document.getElementById("printContainer");
    const sheet = document.createElement("style");
    sheet.id = "qsPrintPage";
    sheet.textContent = "@page{size:" + paperIn[0] + "in " + paperIn[1] + "in;margin:0}";
    let ok = false;
    try {
      holder.textContent = "";
      // the paper's whole sheet at 150 dpi, less on very big paper so a
      // phone can hold it
      const dpi = Math.min(PRINT_DPI, Math.sqrt(MAX_PX / (paperIn[0] * paperIn[1])));
      const c = document.createElement("canvas");
      for (let k = 0; k < list.length; k++) {
        note("Getting page " + (k + 1) + " of " + list.length + " ready to print…");
        await drawOnPaper(st.src, list[k], paperIn, dpi, c, false);
        const blob = await new Promise((r) => c.toBlob(r, "image/png"));
        const img = new Image();
        const loaded = new Promise((res, rej) => { img.onload = res; img.onerror = rej; });
        img.src = URL.createObjectURL(blob);
        const wrap = el("div", "printedPage");
        wrap.appendChild(img);
        holder.appendChild(wrap);
        await loaded;
      }
      c.width = c.height = 0;
      ok = true;
    } catch (e) {
      console.error("print preview:", e);
      note("Printing couldn't start: " + (e && e.message || e), true);
    }
    if (ok) {
      document.head.appendChild(sheet);
      document.body.setAttribute("data-qsprinting", "1");
      document.body.setAttribute("data-pdfjsprinting", "true");
      box.hidden = true;
      window.QSPrint.lastJob = { pages: list.map((i) => i + 1), paper: paperIn };
      try { nativePrint.call(window); } catch (e) { console.error(e); }
      await new Promise((r) => setTimeout(r, 20));
      holder.querySelectorAll("img").forEach((i) => URL.revokeObjectURL(i.src));
      holder.textContent = "";
      sheet.remove();
      document.body.removeAttribute("data-qsprinting");
      document.body.removeAttribute("data-pdfjsprinting");
    } else holder.textContent = "";
    st.busy = false;
    btn.disabled = false;
    if (ok) close(); else box.hidden = false;
  }

  // ---- Print opens the preview ----------------------------------------------
  // PDF.js's Print button, the >> menu's Print, the phone's More > Print and
  // Ctrl+P all end in window.print (PDF.js's own, which renders every page
  // and opens the browser's print window). With the preview wanted, it opens
  // the preview instead; untick it to print as before.
  function hook() {
    if (window.print && window.print.__qsPreview) return;
    const pdfjsPrint = window.print;
    const ours = function () {
      const a = app();
      if (wanted() && a && a.pdfDocument) { open(); return; }
      return pdfjsPrint.apply(window, arguments);
    };
    ours.__qsPreview = true;
    window.print = ours;
  }

  function menuButton(id, tip) {
    const m = document.createElement("button");
    m.id = id; m.type = "button"; m.className = "toolbarButton labeled";
    m.title = tip;
    m.innerHTML = "<span>Print Preview</span>";
    m.addEventListener("click", () => {
      const a = app();
      if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
      open();
    });
    return m;
  }
  function place() {
    const TIP = "Print Preview: see each page on its paper, choose the pages and the paper, then print";
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    const print = document.getElementById("secondaryPrint");
    if (sec && print && sec.contains(print) && !document.getElementById("qsPrintPreviewMenu")) {
      print.after(menuButton("qsPrintPreviewMenu", TIP));
    }
    // the phone's More sheet: under Print
    const more = document.querySelector("#qsMore .sheet");
    if (more && !document.getElementById("qsPrintPreviewMore")) {
      const pr = Array.from(more.querySelectorAll("button.item")).find((b) => b.textContent === "Print");
      if (pr) {
        const b = document.createElement("button");
        b.id = "qsPrintPreviewMore"; b.className = "item"; b.dataset.pdf = "1";
        b.textContent = "Print Preview"; b.title = TIP;
        b.addEventListener("click", () => { const s = document.getElementById("qsMore"); if (s) s.hidden = true; open(); });
        pr.after(b);
      }
    }
    for (const id of ["printButton", "secondaryPrint"]) {
      const b = document.getElementById(id);
      if (b && !b.dataset.qsPrintTip) { b.dataset.qsPrintTip = "1"; b.title = "Print (shows a preview first)"; }
    }
  }

  window.QSPrint = { open, close, fromJob: () => !!(st && st.src && st.src.own), parsePages, paperSize, fit, wanted, setWanted, PAPERS, lastJob: null };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => {
      hook();
      place();
      let n = 0;
      const tick = setInterval(() => { hook(); place(); if (++n > 40) clearInterval(tick); }, 250);
      new MutationObserver(place).observe(document.body, { childList: true });
    }).catch((e) => console.error("print preview:", e));
  });
})();
