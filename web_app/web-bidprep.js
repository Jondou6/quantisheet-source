// QuantiSheet on the web - Bid Prep (Dec 8, Roger): the desktop's Bid
// Prep (app/bidprep.py through app/webapi.py and web-py.js) on the open
// spec book, on a computer, an iPad or an iPhone. The PDF is read on this
// device and never uploaded.
//
//   1 bid forms  2 insurance  3 liquidated damages  4 builder's risk
//   5 allowances  6 alternates  8 unit prices: what was found, on which
//   page - tap a page to go there; not found is said in red
//   7 Make Contents Clickable: the contents rows become real PDF links to
//   their sections (Save PDF keeps them)
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf", PACK = "/job/bidprep.pdf";
  let box = null, busy = false, last = null, lastKey = "";

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function base() { return ((W().name && W().name()) || "spec book.pdf").replace(/\.pdf$/i, ""); }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsBidPrep{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsBidPrep .box{background:#fff;border-radius:8px;width:min(980px,97vw);height:min(780px,94vh);display:flex;flex-direction:column;" +
      "font:14px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "#qsBidPrep .hd{display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid #d5dedc}" +
      "#qsBidPrep .hd b{font-size:16px;margin-right:auto}" +
      "#qsBidPrep button{height:32px;padding:0 10px;border:1px solid #0e6a60;border-radius:4px;background:#fff;color:#0e6a60;" +
      "font:600 13px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsBidPrep button.x{background:#0e6a60;color:#fff}" +
      "#qsBidPrep button:disabled{opacity:.45;cursor:default}" +
      "#qsBidPrep .top{display:flex;flex-wrap:wrap;gap:6px;padding:8px 12px}" +
      "#qsBidPrep .msg{padding:0 12px 6px;color:#4d5f5c;font-size:13px;min-height:18px}" +
      "#qsBidPrep .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsBidPrep .body{flex:1;overflow:auto;padding:0 12px 12px;-webkit-overflow-scrolling:touch}" +
      "#qsBidPrep .warnbox{background:#fad6d2;color:#7a1a14;border-radius:6px;padding:8px 10px;margin:6px 0;font-weight:600}" +
      "#qsBidPrep .addbox{background:#fff1bd;border-radius:6px;padding:8px 10px;margin:6px 0}" +
      "#qsBidPrep .item{border:1px solid #d5dedc;border-radius:6px;margin:8px 0;overflow:hidden}" +
      "#qsBidPrep .item>.t{padding:8px 10px;font-weight:600}" +
      "#qsBidPrep .item>.t span{font-weight:400;display:block;font-size:13px;margin-top:2px}" +
      "#qsBidPrep .found>.t{background:#d6f1de}#qsBidPrep .mentioned>.t{background:#fff1bd}#qsBidPrep .notfound>.t{background:#fad6d2;color:#7a1a14}" +
      "#qsBidPrep .row{display:flex;gap:10px;align-items:flex-start;padding:6px 10px;border-top:1px solid #eef2f1}" +
      "#qsBidPrep .row .w{flex:1;min-width:0}#qsBidPrep .row .q{color:#5d6d69;font-size:12px;margin-top:2px;overflow-wrap:anywhere}" +
      "#qsBidPrep .row button.pg{flex:none;min-width:64px}" +
      "#qsBidPrep details{border-top:1px solid #eef2f1}#qsBidPrep summary{padding:6px 10px;cursor:pointer;color:#0e6a60;font-weight:600}" +
      "@media (max-width: 700px){#qsBidPrep .box{width:100vw;height:100vh;border-radius:0}" +
      // a phone: the buttons in one row that scrolls sideways, so the list has the screen
      "#qsBidPrep .top{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch}#qsBidPrep .top button{flex:none}}" +
      "@media (pointer: coarse){#qsBidPrep button{min-height:44px;min-width:44px;font-size:15px}#qsBidPrep summary{min-height:44px;line-height:32px}}" +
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

  function goPage(p) {
    const app = window.PDFViewerApplication;
    close();
    if (app && app.pdfViewer) app.page = Number(p) + 1;
    if (W().tell) W().tell("Page " + (Number(p) + 1) + ". Bid Prep keeps its list: open it again to go back.");
  }

  function pg(p) { return "<button class='pg' data-p='" + Number(p) + "'>p. " + (Number(p) + 1) + "</button>"; }
  function range(a, b) { return a === b ? "page " + (a + 1) : "pages " + (a + 1) + "-" + (b + 1); }

  function draw(r) {
    const body = box.querySelector(".body");
    let h = "";
    if (r.error) h += "<div class='warnbox' style='font-size:16px'>" + esc(r.error) + "</div>";
    if (r.warning) h += "<div class='warnbox'>" + esc(r.warning) + "</div>";
    for (const a of r.addenda || []) {
      h += "<div class='addbox'><b>" + esc(a.label) + "</b> is in this file (" + range(a.start, a.end) +
        "): it can change anything below; its hits say so.</div>";
    }
    for (const it of r.items) {
      const cls = it.status === "found" ? "found" : it.status === "mentioned" ? "mentioned" : "notfound";
      h += "<div class='item " + cls + "'><div class='t'>" + esc(it.label) + "<span>" + esc(it.summary) + "</span></div>";
      for (const s of it.sections) {
        const name = [s.number, s.title].filter(Boolean).join(" ");
        h += "<div class='row'>" + pg(s.start) + "<div class='w'>" + esc(name) + "<div class='q'>" + range(s.start, s.end) +
          (s.where ? " - " + esc(s.where) : "") + "</div></div></div>";
      }
      for (const v of it.values) {
        h += "<div class='row'>" + pg(v.page) + "<div class='w'>" + esc(v.text) + "<div class='q'>" +
          (v.where ? esc(v.where) + ": " : "") + esc(v.quote) + "</div></div></div>";
      }
      if (it.mentions.length) {
        h += "<details><summary>Also mentioned on " + it.mentions_total + " page(s)</summary>";
        for (const m of it.mentions) {
          h += "<div class='row'>" + pg(m.page) + "<div class='w'>" + esc(m.where || "Mentioned") + "<div class='q'>" +
            esc(m.quote) + "</div></div></div>";
        }
        if (it.mentions_total > it.mentions.length) h += "<div class='row'><div class='w q'>Showing the first " + it.mentions.length + ".</div></div>";
        h += "</details>";
      }
      h += "</div>";
    }
    const t = r.toc || { pages: [], entries: [], unlinked: [] };
    if (t.pages.length) {
      const ok = t.entries.length - t.unlinked.length;
      h += "<div class='item found'><div class='t'>Table of contents<span>" + t.entries.length + " section(s) listed on " +
        range(t.pages[0], t.pages[t.pages.length - 1]) + "; " + ok + " found in this file can be made clickable " +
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
      h += "<div class='item mentioned'><div class='t'>Table of contents<span>No contents page listing section numbers was found.</span></div></div>";
    }
    body.innerHTML = h;
    body.querySelectorAll("button.pg").forEach((b) => { b.onclick = () => goPage(b.dataset.p); });
    const top = box.querySelector(".top");
    top.querySelector("[data-a=toc]").disabled = !(t.entries.length > t.unlinked.length);
    top.querySelector("[data-a=untoc]").disabled = !t.entries.length;
    const n = { found: 0, mentioned: 0, "not found": 0, "not read": 0 };
    for (const it of r.items) n[it.status]++;
    if (r.error) say(r.error, true);
    else say("Read " + r.pages + " page(s): " + n.found + " found, " + n.mentioned + " only mentioned, " + n["not found"] +
      " not found. Every line is words found on a page: check it in the book.", n["not found"] > 0 || !!r.warning);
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
    box.innerHTML = "<div class='box'><div class='hd'><b>Bid Prep</b><button class='x'>Close</button></div>" +
      "<div class='top'><button data-a='toc'>Make Contents Clickable</button><button data-a='untoc'>Remove Contents Links</button>" +
      "<button data-a='pdf'>Bid Prep Packet PDF</button><button data-a='copy'>Copy as Text</button>" +
      "<button data-a='again'>Read Again</button></div><div class='msg'></div><div class='body'></div></div>";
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

  window.QSBidPrep = { open, close, read: () => read(true), last: () => last };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 60), 0)).catch((e) => console.error("bid prep:", e));
  });
})();
