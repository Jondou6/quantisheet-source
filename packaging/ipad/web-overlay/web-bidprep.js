// QuantiSheet on the web - Bid Prep (Dec 8, Roger): the desktop's Bid
// Prep (app/bidprep.py through app/webapi.py and web-py.js) on the open
// spec book, on a computer, an iPad or an iPhone. The PDF is read on this
// device and never uploaded.
//
//   1 bid forms  2 insurance  3 liquidated damages  4 builder's risk
//   5 allowances  6 alternates  8 unit prices: what was found, on which
//   page - tap a page to go there; not found is said in red; each
//   item's answer in a line, and the next step when there is none
//   7 Make Contents Clickable: the contents rows become real PDF links to
//   their sections (Save PDF keeps them)
//
// Dec 15 (cited source links): every line is cited -
// its spec section, the article above it, the page and the sentence - and
// tapping its page opens the page with the sentence highlighted (a strip
// at the bottom: Back to Bid Prep, Mark It in the Book). Watch List says
// once what else to look for (door hardware, warranty terms, bid bond %,
// ...): every page is read for it. The list is kept in this browser (the
// company's, and each book's own), like the desktop's ~/.quantisheet one.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf", PACK = "/job/bidprep.pdf";
  const STORE = "qs.bidprep.watch";
  let box = null, busy = false, last = null, lastKey = "", recs = [], hl = null, strip = null;

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function base() { return ((W().name && W().name()) || "spec book.pdf").replace(/\.pdf$/i, ""); }

  // Dec 11 ("more modern ... more professional"): the same look as
  // the desktop window - each item a card with its name, a Found / Only
  // mentioned / Not found tag and its answer in a line; a calm banner
  // for the scanned pages with the button that reads them; one filled
  // button (the packet), the rest outlined.
  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsBidPrep{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsBidPrep .box{background:#f6f7f8;border-radius:14px;width:min(1000px,97vw);height:min(800px,94vh);display:flex;flex-direction:column;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsBidPrep .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 10px;background:#fff}" +
      "#qsBidPrep .hd .ttl{margin-right:auto;min-width:0}" +
      "#qsBidPrep .hd b{font-size:19px;letter-spacing:-.01em}" +
      "#qsBidPrep .hd .bk{color:#5f6470;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
      "#qsBidPrep button{height:34px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;" +
      "font:600 13px system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer}" +
      "#qsBidPrep button:hover{background:#f1f3f5}" +
      "#qsBidPrep button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}#qsBidPrep button.main:hover{background:#0b5a51}" +
      "#qsBidPrep button:disabled{opacity:.45;cursor:default}" +
      "#qsBidPrep .top{display:flex;flex-wrap:wrap;gap:8px;padding:0 18px 12px;background:#fff;border-bottom:1px solid #e5e7eb}" +
      "#qsBidPrep .stats{display:flex;flex-wrap:wrap;gap:6px 16px;padding:10px 18px 0;font-size:13px;color:#16181d}" +
      "#qsBidPrep .stats i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}" +
      "#qsBidPrep .stats .pp{color:#5f6470}" +
      "#qsBidPrep .msg{padding:8px 18px 6px;color:#5f6470;font-size:13px;min-height:18px}" +
      "#qsBidPrep .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsBidPrep .body{flex:1;overflow:auto;padding:0 18px 18px;-webkit-overflow-scrolling:touch}" +
      "#qsBidPrep .warnbox{background:#fdf3e1;border:1px solid #f0d9a8;border-left:4px solid #b54708;color:#16181d;border-radius:10px;" +
      "padding:10px 12px;margin:6px 0 10px;font-size:13px}" +
      "#qsBidPrep .warnbox b{color:#b54708;display:block;font-size:14px}" +
      "#qsBidPrep .warnbox.err{background:#fdecea;border-color:#f3c4bf;border-left-color:#d92d20}#qsBidPrep .warnbox.err b{color:#b3261e}" +
      "#qsBidPrep .warnbox button{margin-top:8px}" +
      "#qsBidPrep .addbox{background:#fdf3e1;border:1px solid #f0d9a8;border-radius:10px;padding:8px 12px;margin:6px 0 10px;font-size:13px}" +
      "#qsBidPrep .item{background:#fff;border:1px solid #e5e7eb;border-radius:12px;margin:10px 0;overflow:hidden;border-left:4px solid #9aa0ab}" +
      "#qsBidPrep .item.found{border-left-color:#12865a}#qsBidPrep .item.mentioned{border-left-color:#b54708}#qsBidPrep .item.notfound{border-left-color:#d92d20}" +
      "#qsBidPrep .item>.t{padding:11px 14px 10px;font-weight:700;font-size:15.5px}" +
      "#qsBidPrep .item>.t .tag{display:inline-block;vertical-align:2px;margin-left:10px;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700;" +
      "background:#e7eaee;color:#5f6470}" +
      "#qsBidPrep .found>.t .tag{background:#dff3ea;color:#0d6b47}#qsBidPrep .mentioned>.t .tag{background:#fbead2;color:#93390a}" +
      "#qsBidPrep .notfound>.t .tag{background:#fde0dc;color:#b3261e}" +
      "#qsBidPrep .item>.t .ans{display:block;font-size:14px;color:#0e6a60;margin-top:3px}" +
      "#qsBidPrep .item>.t span.sm{font-weight:400;display:block;font-size:12.5px;color:#5f6470;margin-top:2px}" +
      "#qsBidPrep .row{display:flex;gap:10px;align-items:flex-start;padding:8px 14px;border-top:1px solid #eef0f2}" +
      "#qsBidPrep .row .w{flex:1;min-width:0}#qsBidPrep .row .q{color:#5f6470;font-size:12.5px;margin-top:2px;overflow-wrap:anywhere}" +
      "#qsBidPrep .row button.pg{flex:none;min-width:62px;height:28px;border:none;border-radius:999px;background:#e2f1ee;color:#0e6a60}" +
      "#qsBidPrep .row button.pg:hover{background:#cfe8e3}" +
      "#qsBidPrep .row.next .w{font-style:italic;color:#5f6470;font-size:13px}" +
      "#qsBidPrep .row .cite{color:#0e6a60;font-size:12px;font-weight:600;margin-top:2px}" +
      "#qsBidPrep .grp{margin:18px 0 4px;font-weight:700;font-size:13px;color:#5f6470;text-transform:uppercase;letter-spacing:.04em}" +
      "#qsBidPrep .wl{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:12px 14px;margin:10px 0;display:grid;" +
      "grid-template-columns:1fr 1fr;gap:8px 12px}" +
      "#qsBidPrep .wl label{display:flex;flex-direction:column;font-size:12px;color:#5f6470;font-weight:600;gap:3px}" +
      "#qsBidPrep .wl input,#qsBidPrep .wl select{font:14px system-ui,-apple-system,'Segoe UI',sans-serif;padding:7px 9px;border:1px solid #d1d5db;" +
      "border-radius:8px;background:#fff;color:#16181d;min-height:36px}" +
      "#qsBidPrep .wl .rm{grid-column:2;justify-self:end}" +
      "#qsBidPrep .wlbar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}" +
      "@media (max-width: 700px){#qsBidPrep .wl{grid-template-columns:1fr}#qsBidPrep .wl .rm{grid-column:1}}" +
      ".qsCiteHl{position:absolute;background:rgba(255,205,40,.42);outline:2px solid rgba(214,150,0,.9);border-radius:2px;pointer-events:none;" +
      "mix-blend-mode:multiply;z-index:5}" +
      "#qsCiteStrip{position:fixed;left:50%;transform:translateX(-50%);bottom:max(14px,env(safe-area-inset-bottom));z-index:199000;display:flex;" +
      "gap:8px;align-items:center;flex-wrap:wrap;justify-content:center;background:#16181d;color:#fff;border-radius:14px;padding:8px 10px;" +
      "box-shadow:0 10px 30px rgba(0,0,0,.3);font:13px/1.3 system-ui,-apple-system,'Segoe UI',sans-serif;max-width:94vw}" +
      "#qsCiteStrip .c{max-width:46ch;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:0 4px}" +
      "#qsCiteStrip button{height:34px;padding:0 12px;border-radius:8px;border:1px solid #3a3f48;background:#262a31;color:#fff;" +
      "font:600 13px system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer}" +
      "#qsCiteStrip button.main{background:#0e6a60;border-color:#0e6a60}" +
      "@media (pointer: coarse){#qsCiteStrip button{min-height:44px;font-size:15px}}" +
      "@media (max-width: 700px){#qsCiteStrip .c{max-width:90vw;flex-basis:100%;text-align:center}}" +
      // a phone: above its bottom tool bar
      "html body.qsPhone #qsCiteStrip{bottom:calc(var(--qsBotH, 64px) + 10px);padding:6px 8px}" +
      "html body.qsPhone .qsCiteHl{outline-width:1.5px}" +
      "#qsBidPrep details{border-top:1px solid #eef0f2}#qsBidPrep summary{padding:8px 14px;cursor:pointer;color:#0e6a60;font-weight:600;font-size:13px}" +
      "@media (max-width: 700px){#qsBidPrep .box{width:100vw;height:100vh;border-radius:0}" +
      "#qsBidPrep .hd{padding:12px 12px 8px}#qsBidPrep .stats{padding:8px 12px 0}#qsBidPrep .msg{padding:8px 12px 6px}#qsBidPrep .body{padding:0 12px 14px}" +
      // a phone: the buttons in one row that scrolls sideways, so the list has the screen
      "#qsBidPrep .top{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;padding:0 12px 10px}#qsBidPrep .top button{flex:none}}" +
      "@media (pointer: coarse){#qsBidPrep button{min-height:44px;min-width:44px;font-size:15px}#qsBidPrep .row button.pg{min-height:44px}" +
      "#qsBidPrep summary{min-height:44px;line-height:28px}}" +
      // an iPad's top row is full: there Bid Prep is in the >> menu
      "html body.qsTablet #qsWebBidPrep{display:none!important}" +
      "html body.qsPhone #qsWebBidPrep2{display:none!important}" +
      "#qsBidPrepMenu span{padding-inline-start:4px}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebBidPrep{display:none!important}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  async function jobBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open the spec book first.");
    return window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
  }

  // the book as it was opened, for reading it: the job's bytes go
  // through pdf-lib, which garbles an encrypted PDF (Word's "restrict
  // editing" - an owner-password manual read 0 pages, Dec 8)
  async function bookBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open the spec book first.");
    return await app.pdfDocument.getData();
  }

  async function encrypted() {
    try {
      const m = await window.PDFViewerApplication.pdfDocument.getMetadata();
      return !!(m && m.info && m.info.EncryptFilterName);
    } catch (e) { return false; }
  }

  async function call(name, args, reading) {
    await window.QSPy.ready(say);
    const bytes = reading || (await encrypted()) ? await bookBytes() : await jobBytes();
    // let the message paint before Python takes the page for a while
    await new Promise((r) => setTimeout(r, 30));
    return window.QSPy.call(name, Object.assign({ path: JOB }, args), { [JOB]: bytes });
  }

  async function write(name, args) {
    const got = await call(name, Object.assign({ out: NEXT }, args));
    const next = await window.QSPy.readFile(NEXT);
    if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
    return got;
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    if (box) box.querySelectorAll(".top button").forEach((b) => { b.dataset.was = b.disabled ? "1" : ""; b.disabled = true; });
    try { return await fn(); } catch (e) {
      console.error("bid prep:", e, e && e.trace);
      say("That didn't work: " + (e && e.message), true);
      return null;
    } finally {
      busy = false;
      if (box) box.querySelectorAll(".top button").forEach((b) => { b.disabled = b.dataset.was === "1"; });
    }
  }

  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  // ---- a cited line's page, its sentence highlighted (Dec 15) -------------
  function pageView(p) {
    const v = window.PDFViewerApplication && window.PDFViewerApplication.pdfViewer;
    if (!v) return null;
    return v.getPageView ? v.getPageView(p) : (v._pages || [])[p];
  }

  // the boxes are PDF points from the page's top left (MuPDF, unrotated);
  // PDF.js's viewport turns them into the page's own pixels, rotated
  function drawHl() {
    document.querySelectorAll(".qsCiteHl").forEach((e) => e.remove());
    if (!hl) return 0;
    const pv = pageView(hl.page);
    if (!pv || !pv.div || !pv.viewport) return 0;
    const vp = pv.viewport, vb = vp.viewBox;
    let n = 0;
    for (const r of hl.rects) {
      const q = vp.convertToViewportRectangle([vb[0] + r[0], vb[3] - r[3], vb[0] + r[2], vb[3] - r[1]]);
      const x = Math.min(q[0], q[2]), y = Math.min(q[1], q[3]);
      const d = document.createElement("div");
      d.className = "qsCiteHl";
      d.style.left = (x - 2) + "px"; d.style.top = (y - 1) + "px";
      d.style.width = (Math.abs(q[2] - q[0]) + 4) + "px"; d.style.height = (Math.abs(q[3] - q[1]) + 2) + "px";
      pv.div.appendChild(d);
      n++;
    }
    return n;
  }

  function clearHl() {
    hl = null;
    drawHl();
    if (strip) { strip.remove(); strip = null; }
  }

  function showStrip(rec, note) {
    if (strip) strip.remove();
    strip = document.createElement("div");
    strip.id = "qsCiteStrip";
    const where = [citeLabel(rec), "page " + (Number(rec.page) + 1)].filter(Boolean).join(", ");
    strip.innerHTML = "<span class='c'>" + esc(note || where) + "</span><button class='main' data-a='back'>Back to Bid Prep</button>" +
      (rec.rects && rec.rects.length ? "<button data-a='mark'>Mark It in the Book</button>" : "") +
      "<button data-a='x' title='Take the highlight off'>&#x2715;</button>";
    document.body.appendChild(strip);
    strip.querySelector("[data-a=back]").onclick = () => { clearHl(); open(); };
    strip.querySelector("[data-a=x]").onclick = () => clearHl();
    const m = strip.querySelector("[data-a=mark]");
    if (m) m.onclick = () => markIt(rec);
  }

  function goPage(p, rec) {
    const app = window.PDFViewerApplication;
    close();
    p = Number(p);
    clearHl();
    if (rec && rec.rects && rec.rects.length && app && app.pdfViewer) {
      hl = { page: p, rects: rec.rects, rec };
      const pv = pageView(p);
      const vb = pv && pv.viewport ? pv.viewport.viewBox : [0, 0, 612, 792];
      const r0 = rec.rects[0];
      try {
        app.pdfViewer.scrollPageIntoView({ pageNumber: p + 1,
          destArray: [null, { name: "XYZ" }, Math.max(vb[0], vb[0] + r0[0] - 40), vb[3] - r0[1] + 90, null] });
      } catch (e) { app.page = p + 1; }
      drawHl();
      showStrip(rec);
      return true;
    }
    if (app && app.pdfViewer) app.page = p + 1;
    showStrip(Object.assign({ page: p }, rec || {}));
    return false;
  }

  // Mark It in the Book: the highlight kept in the PDF (Save PDF keeps it)
  async function markIt(rec) {
    if (busy) return null;
    busy = true;
    try {
      const note = "Bid Prep: " + (rec.text || "") + " (" + [citeLabel(rec), "page " + (rec.page + 1)].filter(Boolean).join(", ") + ")";
      await write("bidprep_mark", { page: rec.page, rects: rec.rects, note });
      lastKey = key();                     // the same book: its list stands
      setTimeout(() => { hl = { page: rec.page, rects: rec.rects, rec }; drawHl(); }, 400);
      showStrip(rec, "Marked in the book. Save PDF keeps it.");
      return true;
    } catch (e) {
      console.error("bid prep:", e);
      showStrip(rec, "That didn't work: " + (e && e.message));
      return false;
    } finally { busy = false; }
  }

  // ---- the watch list (kept in this browser) ---------------------------------
  function store() {
    try {
      const st = JSON.parse(localStorage.getItem(STORE) || "null");
      return st && Array.isArray(st.company) ? st : null;
    } catch (e) { return null; }
  }

  function bare(e) { return { name: e.name, words: e.words, needs: e.needs || "", also: e.also || [] }; }

  // watchlist.set_book: company entries to the company list, the rest to
  // this book's own
  function saveWatch(entries, fp) {
    const st = store() || { version: 1, company: [], jobs: {} };
    st.version = 1;
    st.company = entries.filter((e) => e.scope !== "job").map(bare);
    st.jobs = st.jobs || {};
    const job = entries.filter((e) => e.scope === "job").map(bare);
    if (fp) { if (job.length) st.jobs[fp] = job; else delete st.jobs[fp]; }
    localStorage.setItem(STORE, JSON.stringify(st));
    return st;
  }

  function words(v) { return (Array.isArray(v) ? v : String(v || "").split(/[,;\n]/)).map((w) => w.trim().replace(/\s+/g, " ")).filter(Boolean); }

  function card(e, needs, fp) {
    const opts = Object.keys(needs).map((k) => "<option value='" + esc(k) + "'" + ((e.needs || "") === k ? " selected" : "") + ">" + esc(needs[k]) + "</option>").join("");
    return "<div class='wl'><label>What to look for<input data-f='name' value='" + esc(e.name || "") + "' placeholder='Door hardware'></label>" +
      "<label>The words (commas between)<input data-f='words' value='" + esc((e.words || []).join(", ")) + "' placeholder='door hardware, finish hardware'></label>" +
      "<label>Must state<select data-f='needs'>" + opts + "</select></label>" +
      "<label>And one of these words<input data-f='also' value='" + esc((e.also || []).join(", ")) + "' placeholder='(optional)'></label>" +
      "<label>For<select data-f='scope'" + (fp ? "" : " disabled") + "><option value='company'>Every job</option><option value='job'" +
      (e.scope === "job" ? " selected" : "") + ">This book only</option></select></label>" +
      "<button class='rm' data-a='rm'>Remove</button></div>";
  }

  function collect(body) {
    const out = [], bad = [];
    body.querySelectorAll(".wl").forEach((c) => {
      const f = (k) => c.querySelector("[data-f=" + k + "]");
      const e = { name: f("name").value.trim(), words: words(f("words").value), needs: f("needs").value,
                  also: words(f("also").value), scope: f("scope").value };
      if (!e.words.length) { if (e.name) bad.push(e.name); return; }
      if (!e.name) e.name = e.words[0];
      out.push(e);
    });
    return { entries: out, bad };
  }

  function editWatch() {
    if (!box) { open(); }
    if (!last) return read(false).then(() => last && editWatch());
    const body = box.querySelector(".body"), needs = last.watch_needs || { "": "Any mention" }, fp = last.book || "";
    const entries = (last.watch_list || []).slice();
    say("Say once what to look for. Every page of the book is read for it, and each sentence that states it is listed with its section and page. Plain word matching: nothing leaves this device.");
    body.innerHTML = "<div class='grp'>Watch list</div><div class='cards'>" + entries.map((e) => card(e, needs, fp)).join("") + "</div>" +
      "<div class='wlbar'><button data-a='add'>Add</button><button data-a='starter'>Starter List</button><button data-a='imp'>Import</button>" +
      "<button data-a='exp'>Export</button><span style='flex:1'></span><button data-a='cancel'>Cancel</button>" +
      "<button class='main' data-a='save'>Save and Read the Book</button></div><input type='file' accept='.json,application/json' hidden>";
    const cards = body.querySelector(".cards");
    const wire = () => cards.querySelectorAll("[data-a=rm]").forEach((b) => { b.onclick = () => b.closest(".wl").remove(); });
    const add = (e) => { cards.insertAdjacentHTML("beforeend", card(e, needs, fp)); wire(); };
    const names = () => collect(body).entries.map((e) => e.name.toLowerCase());
    wire();
    body.querySelector("[data-a=add]").onclick = () => { add({ scope: "company" }); const n = cards.lastElementChild.querySelector("input"); if (n) n.focus(); };
    body.querySelector("[data-a=starter]").onclick = () => {
      const have = names();
      for (const e of last.watch_starter || []) if (have.indexOf(e.name.toLowerCase()) < 0) add(Object.assign({ scope: "company" }, e));
    };
    const file = body.querySelector("input[type=file]");
    body.querySelector("[data-a=imp]").onclick = () => file.click();
    file.onchange = async () => {
      try {
        const d = JSON.parse(await file.files[0].text());
        const got = Array.isArray(d) ? d : (d.entries || d.company || []);
        const have = names();
        let n = 0;
        for (const e of got) {
          const w = words(e.words);
          if (!w.length) continue;
          const nm = String(e.name || w[0]);
          if (have.indexOf(nm.toLowerCase()) < 0) { add({ name: nm, words: w, needs: e.needs || "", also: words(e.also), scope: "company" }); n++; }
        }
        say(n + " added from " + file.files[0].name + ". Save keeps them.");
      } catch (e) { say("That file couldn't be read: " + (e && e.message), true); }
      file.value = "";
    };
    body.querySelector("[data-a=exp]").onclick = () => {
      const t = JSON.stringify({ quantisheet_watch_list: 1, entries: collect(body).entries.map(bare) }, null, 1);
      download(new TextEncoder().encode(t), "Bid Prep watch list.json", "application/json");
    };
    body.querySelector("[data-a=cancel]").onclick = () => draw(last);
    body.querySelector("[data-a=save]").onclick = () => {
      const got = collect(body);
      if (got.bad.length) return say("Give the words to look for on: " + got.bad.join(", ") + ".", true);
      saveWatch(got.entries, fp);
      lastKey = "";
      return read(true);
    };
    return true;
  }

  function pg(p, rec) {
    let i = "";
    if (rec) { recs.push(rec); i = " data-i='" + (recs.length - 1) + "'"; }
    return "<button class='pg' data-p='" + Number(p) + "'" + i + ">p. " + (Number(p) + 1) + "</button>";
  }

  // "Section 00 52 13 Agreement Form, 4.05 LIQUIDATED DAMAGES" (cite.label)
  function citeLabel(v) {
    const bits = [];
    if (v.section) bits.push("Section " + v.section);
    else if (v.where) bits.push(v.where);
    if (v.article && (v.section || "").indexOf(v.article) < 0) bits.push(v.article);
    return bits.join(", ");
  }
  function citedRow(v, title) {
    const where = citeLabel(v), words = v.sentence || v.quote || "";
    return "<div class='row'>" + pg(v.page, v) + "<div class='w'>" + esc(title) +
      (where ? "<div class='cite'>" + esc(where) + "</div>" : "") +
      "<div class='q'>\u201c" + esc(words) + "\u201d</div></div></div>";
  }
  function range(a, b) { return a === b ? "page " + (a + 1) : "pages " + (a + 1) + "-" + (b + 1); }

  const TAG = { found: "Found", mentioned: "Only mentioned", "not found": "Not found", "not read": "Not read" };

  // "38 of 511 pages have no text... (scanned: pages 128-165). Anything on..."
  // -> the first sentence in bold, the rest under it
  function banner(text, cls, ocr) {
    // the desktop's menu path means nothing here: the button below is it
    text = String(text).replace(" (OCR, Document > Make Searchable on Windows)", " (OCR)");
    const at = text.indexOf(". ");
    const head = at > 0 ? text.slice(0, at + 1) : text, rest = at > 0 ? text.slice(at + 2) : "";
    return "<div class='warnbox" + (cls ? " " + cls : "") + "'><b>" + esc(head) + "</b>" + esc(rest) +
      (ocr ? "<div><button data-a='ocr'>Read the Scanned Pages (OCR)</button></div>" : "") + "</div>";
  }

  function itemHtml(it) {
    let h = "";
    const cls = it.status === "found" ? "found" : it.status === "mentioned" ? "mentioned" : "notfound";
    let note = it.summary || "";
    if (it.status === "found" && note.indexOf("Found: ") === 0) note = note.charAt(7).toUpperCase() + note.slice(8);
    h += "<div class='item " + cls + "'><div class='t'>" + esc(it.label) + "<span class='tag'>" + TAG[it.status] + "</span>" +
      (it.headline ? "<span class='ans'>" + esc(it.headline) + "</span>" : "") + "<span class='sm'>" + esc(note) + "</span></div>";
    for (const s of it.sections) {
      const name = [s.number, s.title].filter(Boolean).join(" ");
      h += "<div class='row'>" + pg(s.start) + "<div class='w'>" + esc(name) + "<div class='q'>" + range(s.start, s.end) +
        (s.where ? " - " + esc(s.where) : "") + "</div></div></div>";
    }
    for (const v of it.values) h += citedRow(v, v.text);
    if (it.mentions.length) {
      // all there is for the item: its mentions shown, not folded away
      const lone = !it.sections.length && !it.values.length;
      h += "<details" + (lone && it.mentions.length <= 8 ? " open" : "") + "><summary>" + (lone ? "Mentioned on " : "Also mentioned on ") +
        it.mentions_total + " page(s)</summary>";
      for (const m of it.mentions) h += citedRow(m, m.section || m.where || "Mentioned");
      if (it.mentions_total > it.mentions.length) h += "<div class='row'><div class='w q'>Showing the first " + it.mentions.length + ".</div></div>";
      h += "</details>";
    }
    for (const a of it.advice || []) {
      h += "<div class='row next'>" + (a.page == null ? "" : pg(a.page)) + "<div class='w'>Next step: " + esc(a.text) + "</div></div>";
    }
    return h + "</div>";
  }

  function draw(r) {
    const body = box.querySelector(".body");
    let h = "";
    recs = [];
    const canOcr = !!(r.no_text && r.no_text.length && window.QSOcr && window.QSOcr.open);
    if (r.error) h += banner(r.error, "err", false);
    if (r.warning) h += banner(r.warning, "", canOcr);
    for (const a of r.addenda || []) {
      h += "<div class='addbox'><b>" + esc(a.label) + "</b> is in this file (" + range(a.start, a.end) +
        "): it can change anything below; lines read inside it say so.</div>";
    }
    for (const it of r.items) if (!it.watch) h += itemHtml(it);
    const t = r.toc || { pages: [], entries: [], unlinked: [] };
    if (t.pages.length) {
      const ok = t.entries.length - t.unlinked.length;
      h += "<div class='item'><div class='t'>Table of contents<span class='ans'>" + t.entries.length + " section(s) listed on " +
        range(t.pages[0], t.pages[t.pages.length - 1]) + "</span><span class='sm'>" + ok + " found in this file can be made clickable " +
        "(Make Contents Clickable above).</span></div>";
      if (t.unlinked.length) {
        h += "<details><summary>" + t.unlinked.length + " listed but not found in this file (no link)</summary>";
        for (const e of t.unlinked) {
          h += "<div class='row'>" + pg(e.page) + "<div class='w'>" + esc(e.number + " " + e.title) +
            "<div class='q'>No section page found: another volume, or a scanned heading.</div></div></div>";
        }
        h += "</details>";
      }
      h += "</div>";
    } else {
      h += "<div class='item'><div class='t'>Table of contents<span class='sm'>No contents page listing section numbers was found.</span></div></div>";
    }
    const watched = r.items.filter((it) => it.watch);
    h += "<div class='grp'>Your watch list</div>";
    if (!watched.length) h += "<div class='item'><div class='t'>Nothing on it<span class='sm'>Watch List above: say once what to look for, and every page is read for it.</span></div></div>";
    for (const it of watched) h += itemHtml(it);
    body.innerHTML = h;
    body.querySelectorAll("button.pg").forEach((b) => { b.onclick = () => goPage(b.dataset.p, b.dataset.i == null ? null : recs[Number(b.dataset.i)]); });
    const ocr = body.querySelector("[data-a=ocr]");
    if (ocr) ocr.onclick = () => { lastKey = ""; close(); window.QSOcr.open(); if (W().tell) W().tell("When the pages are searchable, open Bid Prep again: it reads the book again."); };
    const top = box.querySelector(".top");
    top.querySelector("[data-a=toc]").disabled = !(t.entries.length > t.unlinked.length);
    top.querySelector("[data-a=untoc]").disabled = !t.entries.length;
    const n = { found: 0, mentioned: 0, "not found": 0, "not read": 0 };
    for (const it of r.items) if (!it.watch) n[it.status]++;
    const dot = (c, k, w) => "<span><i style='background:" + c + "'></i><b>" + k + "</b> " + w + "</span>";
    box.querySelector(".stats").innerHTML = dot("#12865a", n.found, "found") + dot("#b54708", n.mentioned, "only mentioned") +
      dot("#d92d20", n["not found"], "not found") + (n["not read"] ? dot("#d92d20", n["not read"], "not read") : "") +
      "<span class='pp'>" + r.pages + " page(s) read</span>";
    if (r.error) say(r.error, true);
    else say("Read " + r.pages + " page(s). Tap a page to open it with the sentence highlighted. Every line is words found on a page, with its section: check it in the book.", false);
  }

  function key() {
    const app = window.PDFViewerApplication;
    return ((W().name && W().name()) || "") + "|" + (app.pagesCount || 0) + "|" + ((app.pdfDocument && app.pdfDocument.fingerprints) || []).join(",") +
      "|" + (localStorage.getItem(STORE) || "");
  }

  function read(force) {
    return run(async () => {
      if (!force && last && lastKey === key()) { draw(last); return last; }
      say("Reading the spec book… a long book can take a minute.");
      box.querySelector(".body").innerHTML = "";
      const r = await call("bidprep_read", { watch_store: store() }, true);
      last = r; lastKey = key();
      draw(r);
      return r;
    });
  }

  function open() {
    if (!window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open the spec book first.");
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsBidPrep";
    box.innerHTML = "<div class='box'><div class='hd'><div class='ttl'><b>Bid Prep</b><div class='bk'>" + esc(base()) + "</div></div>" +
      "<button class='x'>Close</button></div>" +
      "<div class='top'><button class='main' data-a='pdf'>Bid Prep Packet PDF</button><button data-a='toc'>Make Contents Clickable</button>" +
      "<button data-a='untoc'>Remove Contents Links</button><button data-a='copy'>Copy as Text</button>" +
      "<button data-a='watch'>Watch List</button><button data-a='again'>Read Again</button></div><div class='stats'></div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = close;
    const top = box.querySelector(".top");
    top.querySelector("[data-a=again]").onclick = () => read(true);
    top.querySelector("[data-a=watch]").onclick = () => editWatch();
    top.querySelector("[data-a=toc]").onclick = () => run(async () => {
      say("Making the contents clickable…");
      const got = await write("bidprep_toc", {});
      say("Reading the contents again…");
      last = await call("bidprep_read", { watch_store: store() }, true); lastKey = key();
      draw(last);
      say(got.added + " contents line(s) now open their section. Save PDF keeps the links." +
        (got.unlinked.length ? " " + got.unlinked.length + " listed section(s) aren't in this file and have no link." : ""));
    });
    top.querySelector("[data-a=untoc]").onclick = () => run(async () => {
      const got = await write("bidprep_untoc", {});
      lastKey = "";
      say(got.removed + " contents link(s) removed.");
    });
    top.querySelector("[data-a=pdf]").onclick = () => run(async () => {
      say("Making the packet…");
      await call("bidprep_packet", { out: PACK, project: base(), watch_store: store() }, true);
      download(await window.QSPy.readFile(PACK), base() + " - Bid Prep.pdf", "application/pdf");
      say("Saved " + base() + " - Bid Prep.pdf: the summary, then the pages found with the cited sentences highlighted, bookmarked.");
    });
    top.querySelector("[data-a=copy]").onclick = async () => {
      if (!last) return;
      const t = ["BID PREP - " + base()].concat((last.rows || []).map((x) => (x[0] === 2 ? "    - " : x[0] === 3 ? "        " : "") + x[1])).join("\n");
      try { await navigator.clipboard.writeText(t); say("Copied."); } catch (e) { say("Copy didn't work here; use the packet PDF instead."); }
    };
    return read(false);
  }

  function close() { if (box) { box.remove(); box = null; } }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    follow();
    const tip = "Bid forms, insurance, liquidated damages, builder's risk, allowances, alternates and unit prices in the spec book, " +
      "with their pages; the table of contents made clickable";
    // beside Bid Tools (web-bid.js)
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebBid") || (i > 30 && document.getElementById("qsWebEstimate"));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebBidPrep")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebBidPrep"; b.textContent = "Bid Prep"; b.title = tip;
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu, for the iPad (its top row has no room)
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsBidPrepMenu")) {
      const m = document.createElement("button");
      m.id = "qsBidPrepMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = tip;
      m.innerHTML = "<span>Bid Prep</span>";
      m.addEventListener("click", () => {
        const app = window.PDFViewerApplication;
        if (app.secondaryToolbar && app.secondaryToolbar.close) app.secondaryToolbar.close();
        open();
      });
      const after = document.getElementById("qsPdfMenu") || document.getElementById("secondaryPrint");
      if (after && menu.contains(after)) after.after(m);
      else menu.insertBefore(m, menu.firstChild);
    }
    // the takeoff strip's copy (beside Bid Tools' own)
    const a2 = document.getElementById("qsWebBid2") || document.getElementById("qsWebEstimate2");
    if (a2 && !document.getElementById("qsWebBidPrep2")) {
      const b2 = a2.cloneNode(false);
      b2.id = "qsWebBidPrep2"; b2.textContent = "Bid Prep"; b2.title = tip;
      b2.addEventListener("click", () => open());
      a2.after(b2);
    }
  }

  // the highlight drawn again when its page is drawn again (zoom, scroll)
  function follow() {
    const app = window.PDFViewerApplication;
    if (!app || !app.eventBus) return;
    const again = (e) => { if (hl && e && e.pageNumber === hl.page + 1) drawHl(); };
    app.eventBus.on("pagerendered", again);
    app.eventBus.on("textlayerrendered", again);
    app.eventBus.on("documentloaded", () => { if (hl) setTimeout(drawHl, 300); });
  }

  window.QSBidPrep = { open, close, read: () => read(true), last: () => last, goPage, editWatch, store, saveWatch, highlight: () => hl };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 60), 0)).catch((e) => console.error("bid prep:", e));
  });
})();
