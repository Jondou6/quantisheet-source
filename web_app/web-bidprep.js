// QuantiSheet on the web - Bid Prep (Dec 8, Roger): the desktop's Bid
// Prep (app/bidprep.py through app/webapi.py and web-py.js) on the open
// spec book, on a computer, an iPad or an iPhone. The PDF is read on this
// device and never uploaded.
//
//   The twelve bid facts (app/bidfacts.py: contract time, liquidated
//   damages, bids due, pre-bid, bid security, retainage, insurance,
//   builder's risk, allowances, alternates, unit prices, bid forms), each
//   a card with its badge (Answered / You fill in / Needs your check /
//   Not in this book), the answer in a line, the words it was read from
//   and its page - tap a page to go there. What isn't in the book folds
//   into one line with where to look.
//   Make Contents Clickable: the contents rows become real PDF links to
//   their sections (Save PDF keeps them)
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf", PACK = "/job/bidprep.pdf";
  let box = null, busy = false, last = null, lastKey = "";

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
      "#qsBidPrep .sum{padding:4px 0 8px;font-size:14px;color:#16181d}#qsBidPrep .who{padding:2px 0 4px;font-size:13px;color:#5f6470}" +
      // the scan note: calm, said once
      "#qsBidPrep .warnbox{background:#eeebfb;border:1px solid #cdc5f3;color:#16181d;border-radius:10px;padding:10px 12px;margin:6px 0 10px;font-size:13px}" +
      "#qsBidPrep .warnbox b{color:#4a36b5;display:block;font-size:14px}" +
      "#qsBidPrep .warnbox.err{background:#fdecea;border-color:#f3c4bf}#qsBidPrep .warnbox.err b{color:#b3261e}" +
      "#qsBidPrep .warnbox button{margin-top:8px}" +
      "#qsBidPrep .addbox{background:#fdf3e1;border:1px solid #f0d9a8;border-radius:10px;padding:8px 12px;margin:6px 0 10px;font-size:13px}" +
      // the cards: one column on a phone, two from an iPad up
      "#qsBidPrep .cards{margin-top:10px}" +
      "@media (min-width: 760px){#qsBidPrep .cards{column-count:2;column-gap:12px}}" +
      "#qsBidPrep .card{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:13px 15px;margin:0 0 12px;break-inside:avoid;overflow:hidden}" +
      "#qsBidPrep .card .top1{display:flex;align-items:center;gap:8px}" +
      "#qsBidPrep .card .lab{font-size:11px;font-weight:700;letter-spacing:.08em;color:#5f6470;text-transform:uppercase;margin-right:auto}" +
      "#qsBidPrep .badge{padding:2px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap;background:#e7eaee;color:#4b505a}" +
      "#qsBidPrep .badge.answered{background:#dff3ea;color:#0b5c3d}#qsBidPrep .badge.blank_for_bidder{background:#e2f1ee;color:#0b5a51}" +
      "#qsBidPrep .badge.needs_check{background:#fbead2;color:#8a3508}" +
      "#qsBidPrep .card .ans{font-size:17px;font-weight:600;line-height:1.3;margin-top:7px;overflow-wrap:anywhere}" +
      "#qsBidPrep .card.not_in_book .ans{color:#5f6470}" +
      "#qsBidPrep .card .chg{margin-top:5px;font-size:13px;color:#8a3508}#qsBidPrep .card .chg s{color:#5f6470}" +
      "#qsBidPrep .card .where{margin-top:5px;font-size:13px;color:#5f6470}" +
      "#qsBidPrep .card .q{margin-top:8px;padding-left:10px;border-left:3px solid #d1d5db;color:#5f6470;font-size:13px;overflow-wrap:anywhere}" +
      "#qsBidPrep .card .r{display:flex;gap:10px;align-items:flex-start;margin-top:7px;font-size:13.5px}#qsBidPrep .card .r .w{flex:1;min-width:0;overflow-wrap:anywhere}" +
      "#qsBidPrep .chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:9px}" +
      "#qsBidPrep button.pg{flex:none;min-width:58px;height:30px;padding:0 11px;border:1px solid #b9dcd6;border-radius:999px;background:#e2f1ee;color:#0b5a51}" +
      "#qsBidPrep button.pg:hover{background:#0e6a60;color:#fff}" +
      "#qsBidPrep details{margin-top:8px}#qsBidPrep summary{cursor:pointer;color:#0b5a51;font-weight:600;font-size:13px}" +
      "#qsBidPrep details .r .w{color:#5f6470}" +
      "#qsBidPrep .fold{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:11px 15px;margin:0 0 12px}" +
      "#qsBidPrep .fold>summary{list-style:none;display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline}#qsBidPrep .fold>summary::-webkit-details-marker{display:none}" +
      "#qsBidPrep .fold .lab{font-size:11px;font-weight:700;letter-spacing:.08em;color:#5f6470;text-transform:uppercase}" +
      "#qsBidPrep .fold .names{color:#5f6470;font-weight:400;flex:1;min-width:140px}#qsBidPrep .fold .lk{color:#0b5a51}" +
      "#qsBidPrep .fold .r{display:flex;gap:10px;align-items:flex-start;margin-top:8px;font-size:13px;color:#5f6470}#qsBidPrep .fold .r .w{flex:1;min-width:0}" +
      "#qsBidPrep .fold .r b{color:#16181d}" +
      "@media (max-width: 700px){#qsBidPrep .box{width:100vw;height:100vh;border-radius:0}" +
      "#qsBidPrep .hd{padding:12px 12px 8px}#qsBidPrep .stats{padding:8px 12px 0}#qsBidPrep .msg{padding:8px 12px 6px}#qsBidPrep .body{padding:0 12px 14px}" +
      // a phone: the buttons in one row that scrolls sideways, so the list has the screen
      "#qsBidPrep .top{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;padding:0 12px 10px}#qsBidPrep .top button{flex:none}}" +
      // fingers: every chip and button at least 44 px tall
      "@media (pointer: coarse){#qsBidPrep button{min-height:44px;min-width:44px;font-size:15px}#qsBidPrep button.pg{min-height:44px;height:44px}" +
      "#qsBidPrep summary{min-height:44px;line-height:44px}#qsBidPrep .fold>summary{line-height:1.4;align-items:center}}" +
      // an iPad's top row is full: there Bid Prep is in the >> menu
      "html body.qsTablet #qsWebBidPrep{display:none!important}" +
      "html body.qsPhone #qsWebBidPrep2{display:none!important}" +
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

  function goPage(p) {
    const app = window.PDFViewerApplication;
    close();
    if (app && app.pdfViewer) app.page = Number(p) + 1;
    if (W().tell) W().tell("Page " + (Number(p) + 1) + ". Bid Prep keeps its list: open it again to go back.");
  }

  function pg(p) { return "<button class='pg' data-p='" + Number(p) + "'>p. " + (Number(p) + 1) + "</button>"; }
  function range(a, b) { return a === b ? "page " + (a + 1) : "pages " + (a + 1) + "-" + (b + 1); }

  const STAT = [["answered", "#12865a", "answered"], ["blank_for_bidder", "#0e6a60", "you fill in"],
    ["needs_check", "#b54708", "need your check"], ["not_in_book", "#9aa0ab", "not in this book"]];

  // "38 of 511 pages have no text... (scanned: pages 128-165: 02 10 00
  // Geotechnical Report). Anything on..." -> the first sentence in bold,
  // the rest under it; said once, here, not on every card
  function banner(text, cls, ocr) {
    // the desktop's menu path means nothing here: the button below is it
    text = String(text).replace(" (OCR, Document > Make Searchable on Windows)", " (OCR)");
    const at = text.indexOf("). ") > 0 ? text.indexOf("). ") + 1 : text.indexOf(". ");
    const head = at > 0 ? text.slice(0, at + 1) : text, rest = at > 0 ? text.slice(at + 2) : "";
    return "<div class='warnbox" + (cls ? " " + cls : "") + "'><b>" + esc(head) + "</b>" + esc(rest) +
      (ocr ? "<div><button data-a='ocr'>Read the Scanned Pages (OCR)</button></div>" : "") + "</div>";
  }

  function clip(t, n) { t = String(t || "").replace(/\s+/g, " ").trim(); return t.length <= n ? t : t.slice(0, n - 1).trimEnd() + "…"; }

  function card(c) {
    let h = "<div class='card " + esc(c.status) + "' data-k='" + esc(c.key) + "'><div class='top1'><span class='lab'>" + esc(c.label) +
      "</span><span class='badge " + esc(c.status) + "'>" + esc(c.badge) + "</span></div><div class='ans'>" + esc(c.answer) + "</div>";
    if (c.changed) h += "<div class='chg'><b>Changed by " + esc(c.changed.by) + "</b> &nbsp;was <s>" + esc(c.changed.was) + "</s></div>";
    if (c.where) h += "<div class='where'>" + esc(c.where) + "</div>";
    for (const r of c.rows || []) h += "<div class='r'><div class='w'>" + esc(clip(r.text, 150)) + "</div>" + pg(r.page) + "</div>";
    if (c.quote && !(c.rows || []).length) h += "<div class='q'>“" + esc(clip(c.quote, 300)) + "”</div>";
    if ((c.pages || []).length) h += "<div class='chips'>" + c.pages.map(pg).join("") + "</div>";
    if ((c.also || []).length) {
      h += "<details><summary>Show where else it's mentioned (" + c.also.length + ")</summary>";
      for (const a of c.also) h += "<div class='r'>" + pg(a.page) + "<div class='w'>" + esc(clip(a.text, 170) || "Mentioned") + "</div></div>";
      h += "</details>";
    }
    return h + "</div>";
  }

  function draw(r) {
    const body = box.querySelector(".body");
    const fx = r.facts || { cards: [], counts: {}, summary: "", people: {} };
    const who = fx.people || {};
    const said = ["project", "owner", "architect", "engineer"].filter((k) => who[k]).map((k) => k.charAt(0).toUpperCase() + k.slice(1) + ": " + who[k]);
    let h = (said.length ? "<div class='who'>" + esc(said.join("   ·   ")) + "</div>" : "") +
      (fx.summary ? "<div class='sum'>" + esc(fx.summary) + "</div>" : "");
    const canOcr = !!(r.no_text && r.no_text.length && window.QSOcr && window.QSOcr.open);
    if (r.error) h += banner(r.error, "err", false);
    if (r.warning) h += banner(r.warning, "", canOcr);
    for (const a of r.addenda || []) {
      h += "<div class='addbox'><b>" + esc(a.label) + "</b> is in this file (" + range(a.start, a.end) +
        "): an answer it changes says so on its card.</div>";
    }
    const shown = fx.cards.filter((c) => c.status !== "not_in_book"), gone = fx.cards.filter((c) => c.status === "not_in_book");
    h += "<div class='cards'>" + shown.map(card).join("") + "</div>";
    if (gone.length) {
      h += "<details class='fold gone'><summary><span class='lab'>Not in this book (" + gone.length + ")</span><span class='names'>" +
        gone.map((c) => esc(c.label)).join("  ·  ") + "</span><span class='lk'>Show where to look</span></summary>";
      for (const c of gone) h += "<div class='r'><div class='w'><b>" + esc(c.label) + "</b>: " + esc(c.where) + "</div></div>";
      h += "</details>";
    }
    const t = r.toc || { pages: [], entries: [], unlinked: [] };
    if (t.pages.length) {
      const ok = t.entries.length - t.unlinked.length;
      const scanned = t.entries.filter((e) => e.how === "scanned").length;
      h += "<details class='fold toc'><summary><span class='lab'>Table of contents</span><span class='names'>" + t.entries.length +
        " section(s) listed on " + range(t.pages[0], t.pages[t.pages.length - 1]) + ". " + ok + " can be made clickable" +
        (scanned ? " (" + scanned + " of them in the scanned pages)" : "") + "." +
        (t.unlinked.length ? " " + t.unlinked.length + " listed are not in this file." : "") + "</span>" +
        (t.unlinked.length ? "<span class='lk'>Show them</span>" : "") + "</summary>";
      for (const e of t.unlinked) {
        h += "<div class='r'>" + pg(e.page) + "<div class='w'><b>" + esc(e.number + " " + e.title) + "</b>: " +
          (e.scan ? "in the scanned pages " + (e.scan[0] + 1) + "-" + (e.scan[1] + 1) : "listed in the contents, but not in this file (another volume)") +
          "</div></div>";
      }
      h += "</details>";
    }
    body.innerHTML = h;
    body.querySelectorAll("button.pg").forEach((b) => { b.onclick = () => goPage(b.dataset.p); });
    const ocr = body.querySelector("[data-a=ocr]");
    if (ocr) ocr.onclick = () => { lastKey = ""; close(); window.QSOcr.open(); if (W().tell) W().tell("When the pages are searchable, open Bid Prep again: it reads the book again."); };
    const top = box.querySelector(".top");
    top.querySelector("[data-a=toc]").disabled = !(t.entries.length > t.unlinked.length);
    top.querySelector("[data-a=untoc]").disabled = !t.entries.length;
    const dot = (c, k, w) => "<span><i style='background:" + c + "'></i><b>" + k + "</b> " + w + "</span>";
    box.querySelector(".stats").innerHTML = STAT.filter((x) => (fx.counts[x[0]] || 0) || x[0] === "answered")
      .map((x) => dot(x[1], fx.counts[x[0]] || 0, x[2])).join("") + "<span class='pp'>" + r.pages + " page(s) read</span>";
    if (r.error) say(r.error, true);
    else say("Read " + r.pages + " page(s). Tap a page number to open that page. Every answer is words found on a page: check it in the book.", false);
  }

  function key() {
    const app = window.PDFViewerApplication;
    return ((W().name && W().name()) || "") + "|" + (app.pagesCount || 0) + "|" + ((app.pdfDocument && app.pdfDocument.fingerprints) || []).join(",");
  }

  function read(force) {
    return run(async () => {
      if (!force && last && lastKey === key()) { draw(last); return last; }
      say("Reading the spec book… a long book can take a minute.");
      box.querySelector(".body").innerHTML = "";
      const r = await call("bidprep_read", {}, true);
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
      "<button data-a='again'>Read Again</button></div><div class='stats'></div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = close;
    const top = box.querySelector(".top");
    top.querySelector("[data-a=again]").onclick = () => read(true);
    top.querySelector("[data-a=toc]").onclick = () => run(async () => {
      say("Making the contents clickable…");
      const got = await write("bidprep_toc", {});
      say("Reading the contents again…");
      last = await call("bidprep_read", {}, true); lastKey = key();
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
      await call("bidprep_packet", { out: PACK, project: base() }, true);
      download(await window.QSPy.readFile(PACK), base() + " - Bid Prep.pdf", "application/pdf");
      say("Saved " + base() + " - Bid Prep.pdf: the summary, then the pages found, bookmarked.");
    });
    top.querySelector("[data-a=copy]").onclick = async () => {
      if (!last) return;
      const t = ["BID PREP - " + base()].concat((last.rows || []).map((x) => (x[0] === 2 ? "    - " : "") + x[1])).join("\n");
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
    const tip = "The bid-day answers in the spec book (contract time, liquidated damages, when bids are due, bid security, retainage, " +
      "insurance, allowances, alternates and more), each with its page; the table of contents made clickable";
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

  window.QSBidPrep = { open, close, read: () => read(true), last: () => last };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 60), 0)).catch((e) => console.error("bid prep:", e));
  });
})();
