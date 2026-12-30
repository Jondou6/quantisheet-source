// QuantiSheet on the web - PDF Tools (Dec 7): the desktop's own link,
// stamp, bookmark, page clean-up and accessibility tools (app/webapi_pdf.py
// through web-py.js), on this PDF, in this browser. Same code, same result
// as the desktop; nothing is uploaded.
//
//   Links          every link; link words; make web addresses clickable;
//                  QR codes to links; remove web links; save the list
//   Stamps         your stamps (kept in this browser) and the standard
//                  ones, placed in a corner of the page with one tap
//   Bookmarks      move, nest, rename, sort, every few pages, import text
//   Pages          blank pages, white margins, duplicates, reverse, words
//   Accessibility  title and language, tags in reading order, figure
//                  descriptions (alt text)
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  let box = null, queue = Promise.resolve(), waiting = 0, tab = "links";
  const st = { bm: null, tag: null, stamp: null, more: false };

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsPdf{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsPdf .box{background:#fff;border-radius:8px;width:min(980px,97vw);height:min(740px,94vh);display:flex;flex-direction:column;" +
      "font:14px system-ui,sans-serif;color:#1d2b29}" +
      "#qsPdf .tabs{display:flex;gap:4px;padding:10px 12px 0;flex-wrap:wrap;border-bottom:1px solid #d5dedc}" +
      "#qsPdf .tabs button{border:1px solid #c9d3d1;border-bottom:0;border-radius:6px 6px 0 0;background:#f6f8f7;padding:8px 12px;" +
      "font:600 14px system-ui,sans-serif;cursor:pointer;color:#1d2b29;min-height:40px}" +
      "#qsPdf .tabs button.on{background:#fff;color:#0e6a60;border-color:#0e6a60}" +
      "#qsPdf .tabs .x{margin-left:auto;border-radius:6px;border:1px solid #0e6a60;background:#0e6a60;color:#fff}" +
      "#qsPdf .top{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:10px 12px}" +
      "#qsPdf button.b,#qsPdf select,#qsPdf input[type=text],#qsPdf input[type=number]{min-height:40px;padding:0 12px;border:1px solid #0e6a60;" +
      "border-radius:5px;background:#fff;color:#0e6a60;font:600 14px system-ui,sans-serif;box-sizing:border-box}" +
      "#qsPdf input[type=text],#qsPdf input[type=number]{color:#1d2b29;font-weight:400;min-width:120px}" +
      "#qsPdf button.b{cursor:pointer}#qsPdf button.go{background:#0e6a60;color:#fff}" +
      "#qsPdf button.b:disabled{opacity:.45;cursor:default}" +
      "#qsPdf ul.hid{list-style:none;padding:0;margin:6px 0}#qsPdf ul.hid li{padding:3px 0}#qsPdf ul.hid li.ok{color:#1d6b35}#qsPdf ul.hid li.no{color:#b3261e;font-weight:600}#qsPdf ul.hid span{color:#4d5f5c}" +
      "#qsPdf .msg{padding:0 12px 6px;color:#4d5f5c;font-size:13px;min-height:18px}#qsPdf .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsPdf .note{margin:6px 0;padding:8px 10px;background:#f6f8f7;border-left:3px solid #0e6a60;font-size:13px;color:#33443f}" +
      "#qsPdf .foot{padding:6px 12px 10px;font-size:12px;color:#5d6d69;border-top:1px solid #e3e9e7}" +
      "#qsPdf.busy .box{cursor:progress}#qsPdf.busy .msg::after{content:' Working…';color:#0e6a60;font-weight:600}" +
      "#qsPdf .body{flex:1;overflow:auto;padding:0 12px 12px}" +
      "#qsPdf fieldset{border:1px solid #d5dedc;border-radius:6px;margin:10px 0;padding:8px 10px}#qsPdf legend{font-weight:600;padding:0 4px}" +
      "#qsPdf table{border-collapse:collapse;width:100%;font-size:14px}" +
      "#qsPdf th,#qsPdf td{border-bottom:1px solid #e1e8e6;padding:7px 6px;text-align:left;vertical-align:top}" +
      "#qsPdf tr.sel{background:#dff1ee}#qsPdf tr[data-i]{cursor:pointer}" +
      "#qsPdf .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:8px}" +
      "#qsPdf .stamp{border:2px solid #d5dedc;border-radius:6px;padding:6px;text-align:center;cursor:pointer;background:#fff}" +
      "#qsPdf .stamp.sel{border-color:#0e6a60;background:#eef8f6}#qsPdf .stamp img{max-width:100%;max-height:60px}" +
      "#qsPdf .stamp div{font-size:13px;margin-top:3px}" +
      "#qsPdf .row{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:8px 0}" +
      "#qsPdf textarea{width:100%;min-height:70px;font:14px system-ui,sans-serif;box-sizing:border-box}" +
      "#qsPdf .fig{max-width:100%;max-height:200px;border:1px solid #d5dedc;background:#f4f6f6}" +
      "#qsPdf .ct{margin:8px 0;font:13px ui-monospace,Menlo,Consolas,monospace}#qsPdf .ct>b{font-family:system-ui,sans-serif;cursor:pointer}" +
      "#qsPdf .ctm{color:#b3261e;white-space:pre-wrap}#qsPdf .ctp{color:#1b6e2a;white-space:pre-wrap}" +
      "#qsPdf .hfgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin:8px 0}#qsPdf .hfgrid input{width:100%;box-sizing:border-box}" +
      "#qsPdf .split{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:12px}" +
      "@media (max-width: 700px){#qsPdf .box{width:100vw;height:100vh;border-radius:0}#qsPdf .split{grid-template-columns:1fr}" +
      "#qsPdf .tabs button{flex:1 1 auto;padding:8px 6px}" +
      // Dec 23: a phone's Pages tab has more buttons than fit, so the whole
      // window scrolls (the answer below the buttons was squeezed to nothing)
      "#qsPdf .box{overflow:auto}#qsPdf .tabs,#qsPdf .top,#qsPdf .foot{flex:none}" +
      "#qsPdf .msg{position:sticky;top:0;background:#fff;z-index:2;padding-top:6px}#qsPdf .body{flex:none;overflow:visible;min-height:40vh}}" +
      // an iPad's top row is full: there PDF Tools is in the >> menu
      "html body.qsTablet #qsWebPdf{display:none!important}";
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
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    return window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
  }

  async function call(name, args, extra) {
    await window.QSPy.ready(say);
    const bytes = await jobBytes();
    return window.QSPy.call(name, Object.assign({ path: JOB }, args), Object.assign({ [JOB]: bytes }, extra || {}));
  }

  async function plain(name, args, extra) {     // no PDF needed
    await window.QSPy.ready(say);
    return window.QSPy.call(name, args || {}, extra || {});
  }

  // a call that changes the PDF: the page reloads with it, so Save keeps it
  async function write(name, args, extra) {
    const got = await call(name, Object.assign({ out: NEXT }, args), extra);
    const next = await window.QSPy.readFile(NEXT);
    if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
    return got;
  }

  // taps never get lost: each job waits for the one before it to finish
  function run(fn) {
    waiting++;
    if (box) box.classList.add("busy");
    const job = queue.then(async () => {
      try { return await fn(); } catch (e) {
        console.error("pdf tools:", e, e && e.trace);
        say("That didn't work: " + (e && e.message), true);
        return null;
      } finally {
        if (--waiting === 0 && box) box.classList.remove("busy");
      }
    });
    queue = job.catch(() => null);
    return job;
  }

  function page() {
    const app = window.PDFViewerApplication;
    return Math.max(0, (app.page || 1) - 1);
  }

  function download(text, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: type || "text/plain" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }

  function pickFile(accept) {
    return new Promise((res) => {
      const i = document.createElement("input");
      i.type = "file";
      i.accept = accept;
      i.style.display = "none";
      i.addEventListener("change", async () => {
        const f = (i.files || [])[0];
        i.remove();
        if (!f) return res(null);
        res({ name: f.name, bytes: new Uint8Array(await f.arrayBuffer()), text: f.type.startsWith("text") ? await f.text() : null });
      });
      document.body.appendChild(i);
      i.click();
    });
  }

  function btn(label, attrs) { return "<button class='b " + ((attrs && attrs.cls) || "") + "' data-a='" + attrs.a + "'" + (attrs.title ? " title='" + esc(attrs.title) + "'" : "") + ">" + esc(label) + "</button>"; }
  function on(root, a, fn) { const el = root.querySelector("[data-a=" + a + "]"); if (el) el.onclick = fn; }

  // ---- Links ---------------------------------------------------------------
  async function linksTab(body, top) {
    top.innerHTML = btn("Make Web Addresses Clickable", { a: "auto", cls: "go", title: "Every typed web address and email becomes a link" }) +
      btn("Draw a Link", { a: "draw", title: "Drag a box on the page; tapping it later opens a web address or a page" }) +
      btn("Link Words…", { a: "words", title: "Link every place some words appear" }) +
      btn("Add a QR Code…", { a: "qr", title: "Print a QR code on this page that phones can scan" }) +
      btn("From QR Codes", { a: "codes", title: "QR codes and barcodes with a web address become links" }) +
      btn("Remove All Web Links", { a: "rm" }) + btn("Save List (CSV)", { a: "csv" });
    let rows = [];
    let sel = -1;
    const draw = async () => {
      const r = await call("links_list", {});
      rows = r.links;
      let h = "<table><tr><th>Page</th><th>Kind</th><th>Goes to</th><th>Words on the link</th></tr>";
      rows.forEach((ln, i) => {
        h += "<tr data-i='" + i + "'><td>" + (ln.page + 1) + "</td><td>" + esc(ln.kind) + "</td><td>" + esc(ln.target) + "</td><td>" + esc(ln.words) + "</td></tr>";
      });
      h += "</table><div class='row'>" + btn("Go There", { a: "go" }) + btn("Change…", { a: "chg" }) + btn("Delete", { a: "del" }) + "</div>";
      body.innerHTML = h;
      for (const tr of body.querySelectorAll("tr[data-i]")) {
        tr.onclick = () => {
          sel = +tr.dataset.i;
          for (const t of body.querySelectorAll("tr.sel")) t.classList.remove("sel");
          tr.classList.add("sel");
        };
      }
      on(body, "go", () => { if (sel >= 0) { window.PDFViewerApplication.page = rows[sel].page + 1; close(); } });
      on(body, "del", () => run(async () => {
        if (sel < 0) return say("Tap a link in the list first.", true);
        await write("link_delete", { page: rows[sel].page, index: rows[sel].index });
        sel = -1; await draw(); say("Link deleted.");
      }));
      on(body, "chg", () => run(async () => {
        if (sel < 0) return say("Tap a link in the list first.", true);
        const to = prompt("Where should it go? Type a web address, or a page number of this PDF:", rows[sel].target);
        if (to == null || !to.trim()) return null;
        const args = /^\d+$/.test(to.trim()) ? { to_page: +to.trim() - 1 } : { url: to.trim() };
        await write("link_change", Object.assign({ page: rows[sel].page, index: rows[sel].index }, args));
        await draw(); say("Link changed.");
      }));
      const bad = (r.problems || []).length;
      say(rows.length ? rows.length + " link(s)." + (bad ? " " + bad + " go nowhere: " + r.problems.slice(0, 3).map((p) => "page " + (p.page + 1) + " - " + p.problem).join("; ") : "")
        : "No links yet. Make web addresses clickable, or link some words.");
    };
    on(top, "auto", () => run(async () => { const r = await write("links_auto", {}); await draw(); say("Made " + r.count + " web address(es) and email(s) clickable."); }));
    on(top, "rm", () => run(async () => {
      if (!confirm("Take out every web and email link? Links to pages stay.")) return;
      const r = await write("links_remove_web", {}); await draw(); say("Removed " + r.count + " web link(s).");
    }));
    on(top, "codes", () => run(async () => {
      say("Loading the QR code reader (first time only)…");
      await window.QSPy.ensure(["opencv-python", "numpy"], say);
      const r = await write("links_codes", {}); await draw();
      say("Linked " + r.linked + " QR code(s)." + (r.other && r.other.length ? " Other codes hold: " + r.other.join("; ") : ""));
    }));
    on(top, "csv", () => run(async () => { const r = await call("links_csv", {}); download(r.csv, "links.csv", "text/csv"); }));
    on(top, "draw", async () => {
      const got = await dragBox();
      if (!got) { open("links"); return; }
      const to = prompt("Where should the link go? Type a web address, or a page number of this PDF:", "");
      if (to == null || !to.trim()) { open("links"); return; }
      const args = /^\d+$/.test(to.trim()) ? { to_page: +to.trim() - 1 } : { url: to.trim() };
      open("links");
      run(async () => { await write("link_add", Object.assign({ page: got.page, pdf_rect: got.rect }, args)); say("Link added on page " + (got.page + 1) + "."); });
    });
    on(top, "qr", () => run(async () => {
      const url = prompt("Web address the QR code opens (e.g. a model, a submittal or a spec):", "https://");
      if (!url || url.trim().length < 4 || url.trim() === "https://") return;
      const caption = prompt("Small words under the code (optional):", "Scan for the latest version");
      if (caption == null) return;
      const where = prompt("Where on page " + (page() + 1) + "? Type: Top right, Top left, Bottom right, Bottom left or Center", "Bottom right") || "Bottom right";
      const pick = ["Top right", "Top left", "Bottom right", "Bottom left", "Center"].find((w) => w.toLowerCase() === where.trim().toLowerCase()) || "Bottom right";
      say("Loading the QR code maker (first time only)…");
      await window.QSPy.ensure(["segno"], say);
      await write("qr_add", { page: page(), url: url.trim(), caption: caption.trim(), where: pick });
      await draw(); say("QR code added to page " + (page() + 1) + ". It's part of the page, with a link over it.");
    }));
    // Export to Excel (Dec 11): the desktop's File > Export To > Excel
    // (pdfcore.export_excel), the workbook saved to this device.
    on(top, "excel", () => run(async () => {
      say("Reading the pages…");
      const r = await call("export_excel", { out: "/job/export.xlsx" });
      if (r.empty) return say(r.note, true);
      const name = ((W().name && W().name()) || "document.pdf").replace(/\.pdf$/i, "") + ".xlsx";
      download(await window.QSPy.readFile("/job/export.xlsx"), name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
      say("Saved " + name + (r.note ? ". " + r.note : "."), !!r.note);
    }));
    on(top, "words", () => run(async () => {
      const text = prompt("Link every place these words appear (e.g. SEE A-501):");
      if (!text || text.trim().length < 2) return;
      const to = prompt("…so clicking them goes to (a web address, or a page number):");
      if (!to || !to.trim()) return;
      const args = /^\d+$/.test(to.trim()) ? { page: +to.trim() - 1 } : { url: to.trim() };
      const r = await write("link_words", Object.assign({ text: text.trim() }, args));
      await draw(); say("Linked " + r.count + " place(s).");
    }));
    return run(draw);
  }

  // drag a box on the page showing (mouse or finger); resolves with
  // {page, rect, a, b} in the PDF's own units (a and b: where the drag
  // began and ended), or null if cancelled. mode "line" takes a drag in any
  // direction (a door across its opening), "tap" a single tap (Dec 29)
  function dragBox(ask, mode) {
    const app = window.PDFViewerApplication;
    const pno = page();
    const pv = app.pdfViewer.getPageView(pno);
    if (!pv || !pv.div) return Promise.resolve(null);
    close();
    return new Promise((res) => {
      const div = pv.div;
      const cover = document.createElement("div");
      cover.id = "qsPdfDrag";
      cover.style.cssText = "position:absolute;inset:0;z-index:50;cursor:crosshair;touch-action:none;background:rgba(14,106,96,.06)";
      const box = document.createElement("div");
      box.style.cssText = "position:absolute;border:2px dashed #0e6a60;background:rgba(14,106,96,.12);display:none";
      cover.appendChild(box);
      const bar = document.createElement("div");
      bar.style.cssText = "position:fixed;left:50%;top:12px;transform:translateX(-50%);z-index:100001;background:#0e6a60;color:#fff;" +
        "padding:10px 14px;border-radius:8px;font:15px system-ui,sans-serif;display:flex;gap:12px;align-items:center;box-shadow:0 4px 16px rgba(0,0,0,.25)";
      bar.innerHTML = "<span></span><button style='min-height:40px;padding:0 14px;border-radius:6px;border:0;font:inherit'>Cancel</button>";
      bar.querySelector("span").textContent = ask || "Drag a box over what should be clickable";
      div.appendChild(cover);
      document.body.appendChild(bar);
      let start = null;
      const done = (v) => { cover.remove(); bar.remove(); res(v); };
      bar.querySelector("button").onclick = () => done(null);
      const at = (e) => { const r = div.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top, w: r.width, h: r.height }; };
      if (mode === "line") Object.assign(box.style, { border: "0", borderTop: "3px solid #0e6a60", background: "none", height: "0", transformOrigin: "0 0" });
      cover.addEventListener("pointerdown", (e) => { e.preventDefault(); cover.setPointerCapture(e.pointerId); start = at(e); box.style.display = mode === "tap" ? "none" : "block"; });
      cover.addEventListener("pointermove", (e) => {
        if (!start || mode === "tap") return;
        const p = at(e);
        if (mode === "line") {
          const dx = p.x - start.x, dy = p.y - start.y;
          Object.assign(box.style, { left: start.x + "px", top: start.y + "px", width: Math.hypot(dx, dy) + "px",
            transform: "rotate(" + Math.atan2(dy, dx) + "rad)" });
          return;
        }
        Object.assign(box.style, { left: Math.min(start.x, p.x) + "px", top: Math.min(start.y, p.y) + "px",
          width: Math.abs(p.x - start.x) + "px", height: Math.abs(p.y - start.y) + "px" });
      });
      cover.addEventListener("pointerup", (e) => {
        if (!start) return;
        const p = at(e);
        const small = mode === "line" ? Math.hypot(p.x - start.x, p.y - start.y) < 8
          : mode === "tap" ? false : Math.abs(p.x - start.x) < 8 || Math.abs(p.y - start.y) < 8;
        if (small) { start = null; box.style.display = "none"; return; }
        const vp = pv.viewport;
        const k = vp.width / p.w;            // screen pixels -> viewport units
        const a = vp.convertToPdfPoint(start.x * k, start.y * k);
        const b = vp.convertToPdfPoint(p.x * k, p.y * k);
        done({ page: pno, a, b, rect: [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])] });
      });
    });
  }

  // ---- Stamps --------------------------------------------------------------
  async function stampsTab(body, top) {
    top.innerHTML = btn("New Word Stamp…", { a: "words" }) + btn("New Picture Stamp…", { a: "pic" }) + btn("Next Number…", { a: "next" }) + btn("Delete", { a: "del" });
    let stamps = [];
    const draw = async () => {
      const r = await plain("stamps_list");
      stamps = r.stamps;
      let h = "<div class='row'><b>Put it:</b><select class='where'>" +
        ["Top right", "Top left", "Bottom right", "Bottom left", "Center"].map((w) => "<option>" + w + "</option>").join("") +
        "</select><select class='size'><option value='0.75'>Small</option><option value='1' selected>Normal</option><option value='1.5'>Large</option></select>" +
        btn("Stamp This Page", { a: "place", cls: "go" }) + "</div><div class='grid'>";
      // the construction stamps and yours first; the standard PDF stamps
      // behind More
      const card = (s) => "<div class='stamp" + (s.id === st.stamp ? " sel" : "") + "' data-id='" + esc(s.id) + "' data-kind='" + esc(s.kind) + "'>" +
          (s.preview ? "<img alt='' src='data:image/png;base64," + s.preview + "'>" : "") + "<div>" + esc(s.name) + (s.next ? " <small>(next: " + s.next + ")</small>" : "") + "</div></div>";
      const std = r.stamps.filter((s) => s.kind === "standard");
      if (st.stamp && st.stamp.startsWith("std-")) st.more = true;
      for (const s of r.stamps) if (s.kind !== "standard") h += card(s);
      h += "</div><div class='row'>" + btn(st.more ? "Fewer Stamps" : "More Stamps (" + std.length + " standard)", { a: "more" }) + "</div>";
      if (st.more) h += "<div class='grid'>" + std.map(card).join("") + "</div>";
      body.innerHTML = h;
      on(body, "more", () => { st.more = !st.more; run(draw); });
      for (const c of body.querySelectorAll(".stamp")) {
        c.onclick = () => { st.stamp = c.dataset.id; for (const x of body.querySelectorAll(".stamp")) x.classList.toggle("sel", x === c); };
      }
      on(body, "place", () => run(async () => {
        if (!st.stamp) return say("Tap a stamp first.", true);
        await write("stamp_place", { id: st.stamp, page: page(), where: body.querySelector(".where").value, size: +body.querySelector(".size").value });
        const counted = (stamps.find((s) => s.id === st.stamp) || {}).next;
        if (counted) await draw();          // a counting stamp shows its next number
        say("Stamped page " + (page() + 1) + ". Undo with the editor's Undo, or delete it like any markup." +
          (counted ? " (A counting stamp keeps its count: set it back with Next Number.)" : ""));
      }));
      say("Tap a stamp, pick where it goes, then Stamp This Page. Word stamps fill in today's date and your name.");
    };
    on(top, "words", () => run(async () => {
      const text = prompt("Words on the stamp. Use {date}, {time} and {name} to fill those in when placed. " +
        "{number} counts up by itself (1, 2, 3) each time the stamp is placed, and {letter} goes A, B, C:", "RECEIVED {date} {name}");
      if (!text) return;
      const name = prompt("Name in the stamp list:", text.split(/\s|\{/)[0] || "My stamp");
      if (name == null) return;
      const color = prompt("Colour (Red, Blue, Green, Black, Orange, Purple):", "Red") || "Red";
      const r = await plain("stamp_add_text", { name: name, text: text.replace(/\s*\|\s*/g, "\n"), color: color.trim().replace(/^\w/, (c) => c.toUpperCase()) });
      st.stamp = r.id; await draw(); say("Stamp saved in this browser.");
    }));
    on(top, "pic", () => run(async () => {
      const f = await pickFile("image/png,image/jpeg");
      if (!f) return;
      const name = prompt("Name in the stamp list:", f.name.replace(/\.[^.]+$/, ""));
      if (name == null) return;
      const clear = confirm("Make white parts see-through? (Best for logos and signatures.)");
      const p = "/job/stamp-upload";
      const r = await plain("stamp_add_picture", { name: name, file: p, clear: clear }, { [p]: f.bytes });
      st.stamp = r.id; await draw(); say("Picture stamp saved in this browser.");
    }));
    // a stamp that counts up ({number} or {letter}): where it starts next
    on(top, "next", () => run(async () => {
      const s = stamps.find((x) => x.id === st.stamp);
      if (!s || !s.next) return say("Tap a stamp that counts up first: one with {number} or {letter} in its words.", true);
      const n = prompt("\"" + s.name + "\" counts up by one each time it is placed. The next one placed will show (a number, or a letter such as D):", String(s.next));
      if (n == null) return;
      await plain("stamp_set_next", { id: s.id, next: n.trim() });
      await draw(); say("The next \"" + s.name + "\" will show " + n.trim() + ".");
    }));
    on(top, "del", () => run(async () => {
      if (!st.stamp || st.stamp.startsWith("std-")) return say("Tap one of your own stamps first.", true);
      if (!confirm("Delete this stamp? Stamps already on pages stay.")) return;
      await plain("stamp_remove", { id: st.stamp }); st.stamp = null; await draw();
    }));
    return run(draw);
  }

  // ---- Bookmarks -----------------------------------------------------------
  async function bmTab(body, top) {
    top.innerHTML = btn("Add", { a: "add", cls: "go", title: "Bookmark the page showing" }) +
      btn("▲", { a: "move_up", title: "Move up" }) + btn("▼", { a: "move_down", title: "Move down" }) +
      btn("◀", { a: "outdent", title: "Bring out one level" }) + btn("▶", { a: "indent", title: "Nest under the one above" }) +
      btn("Rename", { a: "rename" }) + btn("Point Here", { a: "point", title: "Point the bookmark at the page showing" }) + btn("Remove", { a: "remove" }) +
      "<select class='more'><option value=''>More…</option><option value='sort'>Sort by page</option><option value='every_n'>Bookmark every few pages</option>" +
      "<option value='highlights'>Bookmarks from highlights</option><option value='find_replace'>Find and replace in titles</option>" +
      "<option value='upper'>UPPER CASE</option><option value='title'>Title Case</option><option value='merge'>Merge duplicates</option>" +
      "<option value='import'>Import a text file</option><option value='export'>Save as a text file</option><option value='remove_all'>Remove all</option></select>";
    let rows = [];
    const draw = async () => {
      const r = await call("bm_get", {});
      rows = r.bookmarks;
      let h = "<table>";
      rows.forEach((b, i) => {
        h += "<tr data-i='" + i + "'" + (i === st.bm ? " class='sel'" : "") + "><td style='padding-left:" + (6 + (b[0] - 1) * 22) + "px'>" + esc(b[1]) + "</td><td>page " + b[2] + "</td></tr>";
      });
      body.innerHTML = rows.length ? h + "</table>" : "<p>No bookmarks yet. Go to a page and tap Add.</p>";
      for (const tr of body.querySelectorAll("tr[data-i]")) {
        tr.onclick = () => { st.bm = +tr.dataset.i; for (const t of body.querySelectorAll("tr.sel")) t.classList.remove("sel"); tr.classList.add("sel"); };
        tr.ondblclick = () => { window.PDFViewerApplication.page = rows[+tr.dataset.i][2]; close(); };
      }
      say(rows.length ? rows.length + " bookmark(s). Tap one to pick it; double-tap to go there." : "");
    };
    const op = (o, extra) => run(async () => {
      const r = await write("bm_op", Object.assign({ op: o, index: st.bm }, extra || {}));
      if (r.selected !== undefined && r.selected !== null) st.bm = r.selected;
      await draw();
      if (r.count !== undefined) say("Done: " + r.count + (r.problems && r.problems.length ? ". " + r.problems.slice(0, 3).join(" ") : ""));
    });
    const need = (fn) => () => (st.bm == null ? say("Tap a bookmark first.", true) : fn());
    on(top, "add", () => { const t = prompt("Bookmark title:", "Page " + (page() + 1)); if (t) op("add", { title: t, page: page() + 1, index: null }); });
    for (const a of ["move_up", "move_down", "outdent", "indent", "remove"]) on(top, a, need(() => op(a)));
    on(top, "rename", need(() => { const t = prompt("New title:", rows[st.bm][1]); if (t) op("rename", { title: t }); }));
    on(top, "point", need(() => op("point", { page: page() + 1 })));
    top.querySelector(".more").onchange = async (e) => {
      const v = e.target.value; e.target.value = "";
      if (v === "sort" || v === "highlights" || v === "merge") return op(v);
      if (v === "upper" || v === "title") return op("case", { how: v });
      if (v === "every_n") { const n = prompt("A bookmark every how many pages?", "1"); if (n) return op("every_n", { n: +n || 1, title: "Page {n}" }); }
      if (v === "find_replace") { const f = prompt("Find in titles:"); if (!f) return; const rep = prompt("Replace with:", ""); if (rep != null) return op("find_replace", { find: f, replace: rep }); }
      if (v === "remove_all" && confirm("Remove every bookmark?")) return op("remove_all");
      if (v === "export") return run(async () => { const r = await call("bm_text", {}); download(r.text, "bookmarks.txt"); });
      if (v === "import") {
        const f = await pickFile(".txt,text/plain");
        if (f) return op("import", { text: f.text || new TextDecoder().decode(f.bytes), mode: confirm("Replace the bookmarks already there? (Cancel adds them.)") ? "replace" : "add" });
      }
      return null;
    };
    return run(draw);
  }

  // ---- Pages ---------------------------------------------------------------
  async function pagesTab(body, top) {
    top.innerHTML = btn("Delete Blank Pages", { a: "blank" }) + btn("Trim White Margins", { a: "trim" }) +
      btn("Find Duplicate Pages", { a: "dup" }) + btn("Reverse Page Order", { a: "rev" }) + btn("Straighten Scanned Pages", { a: "straight" }) +
      btn("Replace Pages…", { a: "repl", title: "Swap sheets for the revised ones from an addendum or another PDF; each keeps its scale" }) +
      btn("Import Markups…", { a: "mkin", title: "Every markup of another copy of this PDF, or of an XFDF file, put on the same pages here" }) +
      btn("Export Markups (XFDF)", { a: "mkout", title: "The markups as an XFDF file for other PDF programs" }) +
      btn("Booklet / N-up", { a: "bklt", title: "The pages laid out for printing: a fold-and-staple booklet, or 2 or 4 pages per sheet" }) +
      btn("Reduce File Size", { a: "small", title: "A smaller copy to email or upload: pictures brought down, everything compressed" }) +
      btn("Header & Footer", { a: "hf", title: "Text on every page: a project name, the date, the file name, Page 1 of 20" }) +
      btn("Page Numbers", { a: "pn" }) + btn("Bates Numbering", { a: "bates" }) +
      btn("Watermark", { a: "wm", title: "See-through words across every page: DRAFT, NOT FOR CONSTRUCTION, BID SET" }) +
      btn("Flatten Markups & Fields", { a: "flat", title: "Burn markups and form entries into the pages so they can't be changed" }) +
      btn("Stitch Sheets at Match Lines", { a: "stitch", title: "A road, pipeline or site plan cut across sheets: one long page joined at the match lines, to measure a run end to end" }) +
      btn("Compare Revisions…", { a: "compare", title: "This PDF against another issue of the same set: what was added, removed and changed" }) + btn("Compare Text With…", { a: "ctext", title: "The words that changed between this PDF and another issue, page by page: a spec section, a contract, a schedule" }) + btn("Check Pipe Crossings…", { a: "xings", title: "Plan-and-profile sheets: the level of each pipe crossing, the clearance to the main pipe, and both readings of a blurred digit" }) +
      btn("Copy Snippet", { a: "snipc", title: "Box part of a drawing to copy it as lines and text (not a picture), with its sheet's scale" }) +
      btn("Paste Snippet at True Scale", { a: "snipp", title: "Tap where the copied snippet goes: it is sized to this sheet's scale" }) +
      btn("Door Symbol…", { a: "door", title: "Drag across a door opening: the leaf and swing arc drawn to size, single or pair, either hand" }) +
      btn("Word Count", { a: "words" }) +
      btn("Export to Excel", { a: "excel", title: "A report or a table in this PDF as an Excel workbook, in its rows and columns" }) +
      btn("Read Aloud", { a: "read", title: "The page read out by this device's own voice" }) +
      btn("Save as Word", { a: "word" }) + btn("Print Check", { a: "print" }) +
      btn("Remove Hidden Information", { a: "hidden", title: "Before the file goes outside: metadata, attached files, scripts, hidden text, links and thumbnails taken out, then checked" }) +
      btn("External Issue (no prices)", { a: "ext", title: "A copy for subs, owners and other outsiders: markups kept; the estimate, prices, margins, audit trail and hidden information left out" }) +
      btn("Review Copy (no unit prices)", { a: "revcopy", title: "The takeoff and estimate for a GC or owner to check: the drawings with the takeoff, then every line's quantity. Unit prices are taken out of the file and the copy is checked for them" });
    body.innerHTML = "<p>Tidy a scanned or combined set: take out blank sheets and repeated pages, crop away empty white borders, put a set scanned backwards in order, or turn scanned pages that went through the scanner crooked level. Undo in the editing tools takes a change back.</p><p><b>Export to Excel</b> saves a report or a table in this PDF as a workbook, in its rows and columns.</p>";
    const list = (ps) => ps.map((p) => p + 1).join(", ");
    on(top, "blank", () => run(async () => {
      const r = await call("pages_blank", {});
      if (!r.pages.length) return say("No blank pages found.");
      if (!confirm("Blank page(s): " + list(r.pages) + ". Delete them?")) return;
      await write("pages_delete", { pages: r.pages }); say("Deleted " + r.pages.length + " blank page(s).");
    }));
    on(top, "trim", () => run(async () => {
      const all = confirm("Trim every page? (Cancel trims only the page showing.)");
      const r = await write("pages_trim", all ? {} : { pages: [page()] }); say("Trimmed " + r.count + " page(s).");
    }));
    on(top, "dup", () => run(async () => {
      const r = await call("pages_duplicates", {});
      if (!r.groups.length) return say("No page appears twice.");
      const drop = [].concat(...r.groups.map((g) => g.slice(1)));
      if (!confirm(r.groups.map((g) => "Pages " + list(g) + " are the same").join("\n") + "\n\nDelete the " + drop.length + " extra copies?")) return;
      await write("pages_delete", { pages: drop }); say("Deleted " + drop.length + " duplicate page(s).");
    }));
    on(top, "rev", () => run(async () => { await write("pages_reverse", {}); say("Page order reversed."); }));
    // Dec 22: File > Export > External Issue (strip pricing), as on the desktop
    on(top, "ext", () => run(async () => {
      say("Making the external copy…");
      const out = "/job/out-external.pdf";
      const r = await call("external_issue", { out });
      const line = (x) => "<li class='" + (x[0] === "PASS" ? "ok" : "no") + "'>" + (x[0] === "PASS" ? "✔ " : "✖ ") + esc(x[1]) +
        (x[2] ? " <span>(" + esc(x[2]) + ")</span>" : "") + "</li>";
      const base = ((W().name && W().name()) || "document.pdf").replace(/\.pdf$/i, "");
      const name = base + " - external.pdf";
      if (r.bad) {
        body.innerHTML = "<p class='hid-head'><b>The external copy didn't pass its check, so it wasn't saved.</b></p><ul class='hid'>" + r.rows.map(line).join("") + "</ul>";
        return say("The external copy didn't pass its check, so it wasn't saved.", true);
      }
      const bytes = await window.QSPy.readFile(out);
      download(bytes, name, "application/pdf");
      const what = r.left_out.length ? r.left_out.join(", ") : "none";
      body.innerHTML = "<p class='hid-head'><b>Saved " + esc(name) + " without job data (" + esc(what) + ") or hidden information.</b></p>" +
        "<p>Opened again and checked:</p><ul class='hid'>" + r.rows.map(line).join("") + "</ul>" +
        "<p>Markups and form entries are in it. The PDF open here wasn't changed, so keep working in it and send the external copy.</p>";
      say("Saved " + name + " without prices.");
    }));
    // Dec 29 (gap 32): File > Export > Review Copy (no unit prices), as on
    // the desktop (reviewcopy.py): quantities for a GC or owner, every unit
    // price taken out of the file, then the saved copy searched for them
    on(top, "revcopy", () => run(async () => {
      const drawings = confirm("Include the drawings with the takeoff markups?\n\nOK: the drawings, then the quantity list.\nCancel: the quantity list alone.\n\n" +
                               "Unit prices, line totals and every other cost are left out either way.");
      say("Making the review copy…");
      const out = "/job/out-review.pdf";
      const r = await call("review_copy", { out, drawings });
      const line = (x) => "<li class='" + (x[0] === "PASS" ? "ok" : "no") + "'>" + (x[0] === "PASS" ? "✔ " : "✖ ") + esc(x[1]) +
        (x[2] ? " <span>(" + esc(x[2]) + ")</span>" : "") + "</li>";
      const base = ((W().name && W().name()) || "document.pdf").replace(/\.pdf$/i, "");
      const name = base + " - review copy.pdf";
      if (r.bad) {
        body.innerHTML = "<p class='hid-head'><b>The review copy didn't pass its check, so it wasn't saved.</b></p><ul class='hid'>" + r.rows.map(line).join("") + "</ul>" +
          "<p>A unit price is still written somewhere in the file (on a drawing or in a markup). Remove it, then make the copy again.</p>";
        return say("The review copy didn't pass its check, so it wasn't saved.", true);
      }
      const bytes = await window.QSPy.readFile(out);
      download(bytes, name, "application/pdf");
      body.innerHTML = "<p class='hid-head'><b>Saved " + esc(name) + ": " + r.lines + " line(s) with quantities, no unit prices.</b></p>" +
        "<p>Opened again and checked:</p><ul class='hid'>" + r.rows.map(line).join("") + "</ul>" +
        (r.dropped.length ? "<p>Left out " + r.dropped.length + " markup(s) that showed a unit price:</p><ul>" +
          r.dropped.map((d) => "<li>Page " + d[0] + ": " + esc(d[1]) + "</li>").join("") + "</ul>" : "") +
        "<p>The PDF open here wasn't changed, so keep working in it and send the review copy.</p>";
      say("Saved " + name + " without unit prices.");
    }));
    // Dec 22: PDF Management > Remove Hidden Information, as on the desktop
    on(top, "hidden", () => run(async () => {
      if (!confirm("Remove metadata, attached files, scripts, hidden text, links and thumbnails? Markups and form entries are kept.\n\n" +
                   "QuantiSheet's job data (estimate, prices, margins) is also kept. To send the file outside without prices, use External Issue beside this button.")) return;
      const r = await write("sanitize", {});
      const line = (x) => "<li class='" + (x[0] === "PASS" ? "ok" : "no") + "'>" + (x[0] === "PASS" ? "✔ " : "✖ ") + esc(x[1]) +
        (x[2] ? " <span>(" + esc(x[2]) + ")</span>" : "") + "</li>";
      const proof = r.rows.filter((x) => x[1].indexOf("Redaction proof") === 0);
      const rest = r.rows.filter((x) => proof.indexOf(x) < 0);
      const head = r.proof_bad ? "Something is still left under a redaction box. Don't send this file outside: redact that area again and check it."
        : (r.bad || r.failed.length) ? "Not everything could be removed from this file (it looks damaged). Check before sending it outside."
        : "Hidden information removed. Checked after cleaning:";
      body.innerHTML = "<p class='hid-head'><b>" + esc(head) + "</b></p><ul class='hid'>" + rest.map(line).join("") + "</ul>" +
        (proof.length ? "<p><b>Redaction proof</b></p><ul class='hid'>" + proof.map(line).join("") + "</ul>" : "") +
        "<p>Markups, form entries and QuantiSheet's job data (scales, takeoff, prices) were kept. Save the PDF to keep the clean copy; Undo in the editing tools takes it back.</p>";
      say(r.proof_bad || r.bad || r.failed.length ? head : "Hidden information removed and checked.", !!(r.proof_bad || r.bad || r.failed.length));
    }));
    // Dec 11: preflight for print against a profile, and the PDF/X fixes
    on(top, "print", () => run(async () => {
      let profile = "PDF/X-4";
      const show = async () => {
        const r = await call("print_check", { profile });
        const word = { error: "Error", warning: "Warning", info: "Note" };
        const colour = { error: "#b3261e", warning: "#8a5a00", info: "#4a5a58" };
        body.innerHTML =
          "<p>Check the PDF before it goes to a printer or plan room: fonts embedded, pictures sharp enough, colour, page boxes, markups and scripts.</p>" +
          "<label>Profile <select data-k='prof'>" + r.profiles.map((x) => "<option" + (x === profile ? " selected" : "") + ">" + esc(x) + "</option>").join("") +
          "</select></label> " + btn("Fix and Make PDF/X", { a: "fix", cls: "go" }) +
          "<p><b>" + esc(r.summary) + "</b> against " + esc(r.profile) + ".</p>" +
          (r.issues.length ? "<table><tr><th>Severity</th><th>Found</th><th>Pages</th></tr>" + r.issues.map((i) =>
            "<tr><td style='color:" + colour[i.severity] + "'>" + word[i.severity] + "</td><td>" + esc(i.text) + "</td><td>" +
            esc((i.pages || []).join(", ")) + "</td></tr>").join("") + "</table>" : "");
        body.querySelector("[data-k=prof]").onchange = (e) => { profile = e.target.value; run(show); };
        on(body, "fix", () => run(async () => {
          const f = await write("print_fix", { profile });
          await show();
          say("Fixed: " + (f.done.length ? f.done.join("; ") : "nothing needed") +
              (f.remaining.length ? ". Still to fix: " + f.remaining.map((i) => i.text).join("; ") : ". It is now a " + profile + " file."));
        }));
      };
      await show();
    }));
    on(top, "word", () => run(async () => {
      say("Making the Word file…");
      const out = "/job/out-word.docx";
      const r = await call("word_export", { out });
      const bytes = await window.QSPy.readFile(out);
      // the cleaned file name the other tabs use, not the raw one (Dec 12 audit)
      const base = ((W().name && W().name()) || "document.pdf").replace(/\.pdf$/i, "");
      download(bytes, base + ".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
      say("Saved " + base + ".docx (" + r.pages + " page" + (r.pages === 1 ? "" : "s") + "). Columns, pictures, fonts and tables keep their places.");
    }));
    // Straighten Scanned Pages (Dec 10): the desktop's scan_straighten.py.
    // It measures the tilt with OpenCV, loaded the first time it is used.
    on(top, "straight", () => run(async () => {
      const all = confirm("Straighten every scanned page that is tilted? (Cancel straightens only the page showing.)\n\n" +
        "The scan is turned, not re-made, so it gets no blurrier. Pages with markups are left alone.");
      say("Getting the tilt measure ready…");
      await window.QSPy.ensure(["numpy", "opencv-python"], say);
      say("Measuring the scanned pages…");
      const r = await call("pages_straighten", Object.assign({ out: NEXT }, all ? {} : { pages: [page()] }));
      if (r.count) {
        const next = await window.QSPy.readFile(NEXT);
        if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next, "the straightened pages");
      }
      body.innerHTML = "<p>" + r.lines.map(esc).join("<br>") + "</p>" +
        (r.count ? "<p>Save PDF keeps the straightened pages. Undo in the editing tools puts them back.</p>" : "");
      say(r.count ? "Straightened " + r.count + " page(s)." : "No scanned page needed straightening.");
    }));
    const fileName = () => (W().name && W().name()) || "document.pdf";
    // Dec 23: Pages > Booklet / N-up, as on the desktop (booklet.write): a
    // new PDF to print; the open one isn't changed
    on(top, "bklt", () => {
      const opt = (pairs, sel) => pairs.map(([v, t]) => "<option value='" + v + "'" + (v === sel ? " selected" : "") + ">" + t + "</option>").join("");
      body.innerHTML = "<p>Lays the pages out for printing in a new PDF. This PDF isn't changed.</p>" +
        "<div class='row'><label>Layout <select data-k='bm'>" + opt([["booklet", "Booklet (fold and staple)"], ["2up", "2 pages per sheet"], ["4up", "4 pages per sheet"]], "booklet") + "</select></label> " +
        "<label>Sheet size <select data-k='bp'>" + opt([["auto", "Automatic (from the pages)"], ["letter", "Letter"], ["legal", "Legal"], ["tabloid", "Tabloid (11×17)"], ["a4", "A4"], ["a3", "A3"]], "auto") + "</select></label></div>" +
        "<div class='row'><label>Gutter <input type='number' data-k='bg' value='0' min='0' max='144' style='width:4.5em'> pt</label> " +
        "<label data-k='bcl'>Creep <input type='number' data-k='bc' value='0' min='0' max='10' step='0.25' style='width:4.5em'> pt per sheet</label></div>" +
        "<div class='row'><label><input type='checkbox' data-k='bf'> Turn the back of each sheet upside down (printer flips on the short edge)</label></div>" +
        "<div class='row'><label><input type='checkbox' data-k='bk' checked> Include markups</label></div>" +
        "<p class='note'>72 pt is an inch. Gutter is the space between the pages on a sheet; creep pulls the outer edge of a thick booklet's inner pages in so nothing is trimmed off (0 for most jobs).</p>" +
        "<div class='row'>" + btn("Make the Layout", { a: "bgo", cls: "go" }) + "</div>";
      const k = (n) => body.querySelector("[data-k=" + n + "]");
      const sync = () => { k("bcl").style.display = k("bm").value === "booklet" ? "" : "none"; };
      k("bm").onchange = sync; sync();
      on(body, "bgo", () => run(async () => {
        const mode = k("bm").value, out = "/job/out-booklet.pdf";
        const r = await call("booklet", { out, mode, paper: k("bp").value, gutter: +k("bg").value || 0, creep: +k("bc").value || 0,
                                          flip_back: k("bf").checked, markups: k("bk").checked });
        const name = fileName().replace(/\.pdf$/i, "") + "_" + mode + ".pdf";
        download(await window.QSPy.readFile(out), name, "application/pdf");
        const what = mode === "booklet" ? r.sheets + " sheet(s), both sides" : r.sheets + " sheet(s)";
        say("Saved " + name + ": " + what + ".");
      }));
    });
    // Dec 23: File > Compare > Compare Text With, as on the desktop
    // (versions.compare): removed and added lines page by page, and the
    // report PDF to save. Nothing in either PDF is changed.
    on(top, "ctext", async () => {
      const f = await pickFile(".pdf,application/pdf");
      if (!f) return null;
      return run(async () => {
        say("Comparing the words page by page…");
        const OTHER = "/tmp/qs-ctext-other.pdf", OUT = "/tmp/qs-ctext-report.pdf";
        const r = await call("compare_text", { other: OTHER, out: OUT }, { [OTHER]: f.bytes });
        const me = fileName();
        let h = "<p><b>" + (r.total ? r.changed + " page(s) with changes: " + r.removed + " line(s) only in " + esc(me) + " (red, -), " + r.added + " only in " + esc(f.name) + " (green, +)."
          : "No text changes between " + esc(me) + " and " + esc(f.name) + ".") + "</b>" +
          (r.shown < r.total ? " The first " + r.shown + " are shown here; the report has them all." : "") + "</p>";
        for (const pg of r.pages) {
          h += "<div class='ct' data-p='" + pg.page + "'><b>Page " + pg.page + "</b>" + pg.lines.map((x) => "<div class='" + (x[0] === "-" ? "ctm" : "ctp") + "'>" + x[0] + " " + esc(x[1]) + "</div>").join("") + "</div>";
        }
        h += "<div class='row'>" + btn("Save Report PDF", { a: "ctsave" }) + "</div><p class='note'>Scanned pages have no words to compare: Make Searchable (OCR) first. Tap a page's heading to go to it.</p>";
        body.innerHTML = h;
        for (const d of body.querySelectorAll(".ct[data-p] > b")) d.onclick = () => { window.PDFViewerApplication.page = +d.parentNode.dataset.p; };
        const bytes = await window.QSPy.readFile(OUT);
        on(body, "ctsave", () => {
          const name = me.replace(/\.pdf$/i, "") + " vs " + f.name.replace(/\.pdf$/i, "") + " - text changes.pdf";
          download(bytes, name, "application/pdf");
          say("Saved " + name + ".");
        });
        say(r.total ? r.total + " changed line(s) on " + r.changed + " page(s)." : "No text changes.");
      });
    });
    // Dec 23: Pages > Replace Pages, as on the desktop (pdfcore2.replace_pages)
    on(top, "repl", async () => {
      const f = await pickFile(".pdf,application/pdf");
      if (!f) return null;
      const n = window.PDFViewerApplication.pagesCount;
      body.innerHTML = "<p>Swap sheets of this PDF for pages of <b>" + esc(f.name) + "</b>, such as revised sheets from an addendum. " +
        "Each new sheet keeps the old one's scale. Markups from a computer on a replaced sheet go with the old page; " +
        "takeoff measured here stays and is flagged <i>Check - drawing revised</i> so you can re-measure it.</p>" +
        "<div class='row'><label>Replace starting at page <input type='number' data-k='rf' value='" + (page() + 1) + "' min='1' max='" + n + "' style='width:5em'></label> " +
        "<label>How many pages <input type='number' data-k='rc' value='1' min='1' max='" + n + "' style='width:5em'></label> " +
        "<label>From its page <input type='number' data-k='rs' value='1' min='1' style='width:5em'></label></div>" +
        "<div class='row'>" + btn("Replace", { a: "rgo", cls: "go" }) + "</div>";
      const v = (k) => +body.querySelector("[data-k=" + k + "]").value;
      on(body, "rgo", () => run(async () => {
        const OTHER = "/tmp/qs-replace-with.pdf";
        const r = await write("pages_replace", { other: OTHER, first: v("rf") - 1, count: v("rc"), src_first: v("rs") - 1 }, { [OTHER]: f.bytes });
        if (window.QSJobs && window.QSJobs.opened) await window.QSJobs.opened(window.PDFViewerApplication);
        const first = v("rf"), last = first + r.count - 1;
        body.innerHTML = "<p><b>Replaced page" + (r.count > 1 ? "s " + first + "-" + last : " " + first) + " with " + esc(f.name) + ".</b> " +
          (r.flagged ? r.flagged + " takeoff measurement(s) on " + (r.count > 1 ? "them" : "it") + " are flagged Check - drawing revised: re-measure them, then Mark All Checked in the takeoff panel. " : "") +
          "Save PDF or Save Job keeps it; Undo in the editing tools takes it back.</p>";
        say("Replaced " + r.count + " page(s).");
      }));
    });
    // Dec 23: File > Import Markups (PDF or XFDF) and Export Markups (XFDF),
    // as on the desktop (annotate.import_ops, xfdf.py)
    on(top, "mkin", async () => {
      const f = await pickFile(".pdf,.xfdf,.xml,application/pdf");
      if (!f) return null;
      return run(async () => {
        say("Reading the markups in " + f.name + "…");
        const OTHER = /\.(xfdf|xml)$/i.test(f.name) ? "/tmp/qs-markups-in.xfdf" : "/tmp/qs-markups-in.pdf";
        const r = await call("markups_import", { out: NEXT, other: OTHER, name: f.name }, { [OTHER]: f.bytes });
        if (!r.count) {
          body.innerHTML = "<p>" + esc(f.name) + " has no markups to bring in.</p>";
          return say("No markups to import.");
        }
        if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(await window.QSPy.readFile(NEXT), "the imported markups");
        body.innerHTML = "<p><b>Imported " + r.count + " markup(s) from " + esc(f.name) + "</b> onto the same pages. Save PDF keeps them; Undo in the editing tools takes them back.</p>";
        say("Imported " + r.count + " markup(s).");
      });
    });
    on(top, "mkout", () => run(async () => {
      const out = "/job/out-markups.xfdf";
      const r = await call("markups_export", { out });
      if (!r.count) return say("There are no markups in this PDF to export.");
      const name = fileName().replace(/\.pdf$/i, "") + ".xfdf";
      download(await window.QSPy.readFile(out), name, "application/xml");
      body.innerHTML = "<p><b>Saved " + esc(name) + " with " + r.count + " markup(s).</b> Other PDF programs import it onto the same PDF; Import Markups here brings it back.</p>";
      say("Exported " + r.count + " markup(s).");
    }));
    // Dec 23: File > Reduce File Size, as on the desktop (pdfcore.reduce_size):
    // a smaller copy saved to the device, kept only when it is smaller.
    on(top, "small", () => {
      body.innerHTML = "<p>Makes a smaller copy to email or upload: pictures and scans are brought down to the detail you pick and everything is compressed. " +
        "This PDF isn't changed. The copy is kept only when it comes out smaller.</p>" +
        "<div class='row'><b>Pictures:</b> <label><input type='radio' name='qsDpi' value='100'> Smallest (100 dpi)</label> " +
        "<label><input type='radio' name='qsDpi' value='150' checked> Normal (150 dpi)</label> " +
        "<label><input type='radio' name='qsDpi' value='200'> Sharper (200 dpi)</label></div>" +
        "<div class='row'>" + btn("Make a Smaller Copy", { a: "smgo", cls: "go" }) + "</div><div data-k='sm'></div>";
      on(body, "smgo", () => run(async () => {
        const dpi = +(body.querySelector("input[name=qsDpi]:checked") || { value: 150 }).value;
        say("Making the smaller copy…");
        const out = "/job/out-smaller.pdf";
        const r = await call("reduce_size", { out, dpi });
        const kb = (b) => Math.round(b / 1024).toLocaleString() + " KB";
        if (r.not_smaller) {
          body.querySelector("[data-k=sm]").innerHTML = "<p>" + esc(r.not_smaller) + "</p>";
          return say("Already as small as it gets.");
        }
        const bytes = await window.QSPy.readFile(out);
        const name = fileName().replace(/\.pdf$/i, "") + " - smaller.pdf";
        download(bytes, name, "application/pdf");
        body.querySelector("[data-k=sm]").innerHTML = "<p><b>Saved " + esc(name) + ": " + kb(r.before) + " → " + kb(r.after) + ".</b></p>" +
          "<div class='row'>" + btn("Open the Smaller Copy Here", { a: "smopen", title: "Keep working in the smaller copy" }) + "</div>";
        say("Saved " + name + ", " + kb(r.after) + ".");
        on(body, "smopen", () => run(async () => {
          if (!confirm("Open the smaller copy in place of this PDF? Save PDF or Save Job first if this PDF has changes you want to keep.")) return;
          close();
          if (W().setName) W().setName(name);
          await window.PDFViewerApplication.open({ data: bytes });
        }));
      }));
    });
    // Dec 23: Document > Header & Footer, Page Numbers, Bates Numbering and
    // Watermark, as on the desktop (pdfcore.header_footer, page_ops). Each
    // writes onto every page; Undo in the editing tools takes it back.
    const hfPanel = (numbersOnly) => {
      const cell = (pos) => "<input type='text' data-hf='" + pos + "' placeholder='" + (pos.startsWith("top") ? "Header " : "Footer ") + pos.split("_")[1] + "'>";
      body.innerHTML = "<p>" + (numbersOnly ? "Page numbers on every page. " : "Text on every page. ") +
        "Use {page}, {pages}, {date} and {file} in the text; leave a box empty to skip it.</p>" +
        "<div class='hfgrid'>" + ["top_left", "top_center", "top_right", "bottom_left", "bottom_center", "bottom_right"].map(cell).join("") + "</div>" +
        "<div class='row'><label>Font size <input type='number' data-k='size' value='9' min='5' max='48' style='width:4.5em'></label> " +
        "<label>First page number <input type='number' data-k='start' value='1' min='0' style='width:5em'></label> " +
        "<label>Margin (points) <input type='number' data-k='margin' value='24' min='4' max='144' style='width:4.5em'></label></div>" +
        "<div class='row'>" + btn(numbersOnly ? "Add Page Numbers" : "Add to Every Page", { a: "hfgo", cls: "go" }) + "</div>";
      if (numbersOnly) body.querySelector("[data-hf=bottom_center]").value = "Page {page} of {pages}";
      const k = (n) => body.querySelector("[data-k=" + n + "]").value;
      on(body, "hfgo", () => run(async () => {
        const texts = {};
        for (const e of body.querySelectorAll("[data-hf]")) if (e.value.trim()) texts[e.dataset.hf] = e.value;
        if (!Object.keys(texts).length) return say("Type the text for at least one place.", true);
        const r = await write("header_footer", { texts, size: +k("size") || 9, start: +k("start") || 0, margin: +k("margin") || 24, file: fileName() });
        say((numbersOnly ? "Numbered " : "Added to ") + r.count + " page(s). Save PDF keeps it; Undo in the editing tools takes it back.");
      }));
    };
    on(top, "hf", () => hfPanel(false));
    on(top, "pn", () => hfPanel(true));
    on(top, "bates", () => {
      body.innerHTML = "<p>Bates numbers stamp every page with a prefix and a running six-digit number at the bottom right (DOC000001, DOC000002…), " +
        "so each page of a submittal or claim can be named exactly.</p>" +
        "<div class='row'><label>Prefix <input type='text' data-k='bp' value='DOC' style='width:8em'></label> " +
        "<label>Start number <input type='number' data-k='bs' value='1' min='0' style='width:7em'></label></div>" +
        "<div class='row'>" + btn("Add Bates Numbers", { a: "bgo", cls: "go" }) + "</div>";
      on(body, "bgo", () => run(async () => {
        const r = await write("bates", { prefix: body.querySelector("[data-k=bp]").value, start: +body.querySelector("[data-k=bs]").value || 0 });
        say("Numbered " + r.count + " page(s), " + r.first + " to " + r.last + ". Save PDF keeps it; Undo in the editing tools takes it back.");
      }));
    });
    on(top, "wm", () => {
      body.innerHTML = "<p>See-through grey words across the middle of every page.</p>" +
        "<div class='row'><label>Text <input type='text' data-k='wt' value='DRAFT' list='qsWmList' style='width:14em'></label>" +
        "<datalist id='qsWmList'><option>DRAFT</option><option>NOT FOR CONSTRUCTION</option><option>BID SET</option><option>PRELIMINARY</option><option>VOID</option><option>COPY</option></datalist> " +
        "<label>Opacity <input type='number' data-k='wo' value='25' min='5' max='100' style='width:4.5em'> %</label></div>" +
        "<div class='row'>" + btn("Add Watermark", { a: "wgo", cls: "go" }) + "</div>";
      on(body, "wgo", () => run(async () => {
        const text = body.querySelector("[data-k=wt]").value.trim();
        if (!text) return say("Type the watermark's words.", true);
        const r = await write("watermark", { text, opacity: +body.querySelector("[data-k=wo]").value || 25 });
        say("Watermarked " + r.count + " page(s). Save PDF keeps it; Undo in the editing tools takes it back.");
      }));
    });
    // Dec 23: Document > Flatten Markups & Fields, as on the desktop
    // (pdfcore.flatten). Takeoff made here is kept apart and stays live.
    on(top, "flat", () => run(async () => {
      const n = await call("flatten_info", {});
      if (!n.markups && !n.fields) {
        body.innerHTML = "<p>There are no markups or form fields in this PDF to flatten.</p>";
        return say("Nothing to flatten.");
      }
      body.innerHTML = "<p>Flatten burns markups and form entries into the pages, so they print and send exactly as they look and can't be changed or taken off. " +
        "Undo in the editing tools takes it back until you save.</p>" +
        "<div class='row'><label><input type='checkbox' data-k='fm' checked" + (n.markups ? "" : " disabled") + "> Markups (" + n.markups + ")</label> " +
        "<label><input type='checkbox' data-k='ff' checked" + (n.fields ? "" : " disabled") + "> Form fields (" + n.fields + ")</label></div>" +
        (n.takeoff ? "<div class='note'>This includes " + n.takeoff + " takeoff measurement(s) made on a computer: they become plain drawing and drop out of the quantities and the estimate. " +
          "Save Job first to keep a working copy.</div>" : "") +
        "<p class='note'>Takeoff measured here is kept with the job and stays a takeoff.</p>" +
        "<div class='row'>" + btn("Flatten", { a: "flatgo", cls: "go" }) + "</div>";
      say(n.markups + " markup(s) and " + n.fields + " form field(s).");
      on(body, "flatgo", () => run(async () => {
        const fm = body.querySelector("[data-k=fm]").checked && n.markups > 0, ff = body.querySelector("[data-k=ff]").checked && n.fields > 0;
        if (!fm && !ff) return say("Tick markups, form fields or both.", true);
        const r = await call("flatten", { out: NEXT, markups: fm, fields: ff });
        if (r.unchanged) return say("Nothing to flatten.");
        if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(await window.QSPy.readFile(NEXT), "the flattened pages");
        const what = [fm ? r.markups + " markup(s)" : "", ff ? r.fields + " form field(s)" : ""].filter(Boolean).join(" and ");
        body.innerHTML = "<p><b>Flattened " + esc(what) + " into the pages.</b> Save PDF keeps it; Undo in the editing tools takes it back.</p>";
        say("Flattened " + what + ".");
      }));
    }));
    // Dec 23: Takeoff > Stitch Sheets at Match Lines, as on the desktop
    // (stitch.py). The strip is a new PDF: saved to the device, and opened
    // here if asked. The open set isn't changed.
    on(top, "stitch", () => run(async () => {
      say("Looking for match lines…");
      const f = await call("stitch_find", {});
      if (!f.runs.length) {
        body.innerHTML = "<p>No sheets that share a match line were found. This looks for the words MATCH LINE with a station (STA 15+00), a letter, " +
          "or a See Sheet note, as text on two sheets. Scanned sheets need Make Searchable (OCR) first.</p>";
        return say("No match lines found.");
      }
      body.innerHTML = "<p>Joins the sheets of a road, pipeline or site plan at their match lines into one long page, so a run can be measured end to end. " +
        "This set isn't changed: the strip is a new PDF. Takeoff already on the sheets isn't copied to it.</p>" +
        "<div class='st-runs'>" + f.runs.map((r, i) => "<label><input type='radio' name='qsStRun' value='" + i + "'" + (i ? "" : " checked") + "> " + esc(r.label) + "</label>").join("<br>") + "</div>" +
        "<div class='row'>" + btn("Stitch These Sheets", { a: "stgo", cls: "go" }) + "</div><div data-k='st'></div>";
      say("Pick a run, then Stitch These Sheets.");
      on(body, "stgo", () => run(async () => {
        const pick = body.querySelector("input[name=qsStRun]:checked");
        const runP = f.runs[pick ? +pick.value : 0].pages;
        say("Joining the sheets…");
        const out = "/job/out-strip.pdf";
        const r = await call("stitch_make", { out, pages: runP });
        const bytes = await window.QSPy.readFile(out);
        const base = ((W().name && W().name()) || "drawings.pdf").replace(/\.pdf$/i, "");
        const name = base + " - stitched pages " + (r.pages[0] + 1) + "-" + (r.pages[r.pages.length - 1] + 1) + ".pdf";
        download(bytes, name, "application/pdf");
        body.querySelector("[data-k=st]").innerHTML = "<p><b>Saved " + esc(name) + ".</b></p><p>" + r.lines.map(esc).join("<br>") + "</p>" +
          "<div class='row'>" + btn("Open the Strip Here", { a: "stopen", cls: "go", title: "Measure on the strip. Save this set first if it has changes" }) + "</div>";
        say("Saved " + name + ".");
        const res = body.querySelector("[data-k=st]");
        if (res.scrollIntoView) res.scrollIntoView({ block: "nearest" });
        on(body, "stopen", () => run(async () => {
          if (!confirm("Open the strip in place of this set? Save PDF or Save Job first if this set has changes you want to keep.")) return;
          close();
          if (W().setName) W().setName(name);
          await window.PDFViewerApplication.open({ data: bytes });
        }));
      }));
    }));
    // Read Aloud (web-read.js): its bar stays on the page, so this closes
    on(top, "read", () => { close(); if (window.QSRead) window.QSRead.open(); });
    // Compare Revisions (Dec 10): the desktop's overlay.py. The other
    // issue is picked from the device; the answer is a new PDF to save,
    // older drawing red, newer green, each change clouded. Nothing here
    // changes the open PDF.
    on(top, "compare", async () => {
      const f = await pickFile(".pdf,application/pdf");
      if (!f) return null;
      return run(async () => {
        const newer = confirm("Which is the newer issue?\n\nOK: the PDF that is open here is newer.\nCancel: \"" + f.name + "\" is newer.");
        say("Getting the comparison ready…");
        await window.QSPy.ensure(["numpy", "opencv-python"], say);
        say("Lining the sheets up and finding what changed… a large set takes a few minutes.");
        const OTHER = "/tmp/qs-compare-other.pdf", OUT = "/tmp/qs-compare-out.pdf";
        const r = await call("compare_overlay", { other: OTHER, out: OUT, open_is_newer: newer }, { [OTHER]: f.bytes });
        const bytes = await window.QSPy.readFile(OUT);
        const base = ((window.QSWeb && window.QSWeb.name && window.QSWeb.name()) || "drawings.pdf").replace(/\.pdf$/i, "");
        const name = base + " - revisions compared.pdf";
        const save = () => download(bytes, name, "application/pdf");
        body.innerHTML = "<p><b>" + r.changed + " of " + r.rows.length + " sheet(s) changed.</b> Red is the older drawing, green the newer; what did not change stays dark, and each change has a cloud.</p>" +
          "<p>" + btn("Save the Comparison PDF", { a: "cmpsave", cls: "go" }) + "</p>" +
          "<table><tr><th>Sheet</th><th>What changed</th><th>Page in the comparison</th></tr>" +
          r.rows.map((x) => "<tr><td>" + esc(x.sheet) + "</td><td>" + esc(x.what) + (x.changes ? " (" + x.pct + "% of the sheet)" : "") +
            (x.lined_up ? "<br><small" + (x.poor ? " style='color:#b00020'" : "") + ">" + esc(x.lined_up) + "</small>" : "") + "</td><td>" + x.page + "</td></tr>").join("") + "</table>" +
          (r.rows.some((x) => x.poor) ? "<p style='color:#b00020'>Some sheets line up poorly even after a second, finer try: check those pages in the comparison PDF before trusting their changes.</p>" : "") +
          // the takeoff a change runs through (Dec 16, a buyer's test)
          ((r.affected || []).length ? "<p><b>Takeoff on changed areas (" + r.affected.length + "):</b> a measurement whose note or spec beside it changed is listed too, even when its quantity is the same.</p><table class='qsAffected'><tr><th>Item</th><th>Kind</th><th>Quantity</th><th>Sheet</th><th>Note</th></tr>" +
            r.affected.map((a) => "<tr><td>" + esc(a.name) + "</td><td>" + esc(a.type) + "</td><td>" +
              (a.value === null ? "" : esc(Number(a.value).toFixed(2) + " " + a.unit)) + "</td><td>" + esc(a.sheet || "Page " + (a.page + 1)) + "</td><td>" + esc(a.why || "") + "</td></tr>").join("") + "</table>"
            : r.changed ? "<p>No takeoff quantity sits on a changed area.</p>" : "") +
          // Dec 29 (gap 18): each change named with its old and new value,
          // numbered as its cloud and the summary beside the sheet
          ((r.items || []).length ? "<p><b>Changes List (" + r.items.length + "):</b> each cloud in the comparison PDF has its number, and each sheet lists its changes beside the drawing." +
            (r.not_clouded ? " " + r.not_clouded + " change(s) sit under no revision cloud on the newer drawing." : "") + "</p>" +
            "<table class='qsRevItems'><tr><th>Sheet</th><th>#</th><th>Change</th><th>Page</th></tr>" +
            r.items.map((x) => "<tr><td>" + esc(x.sheet) + "</td><td>" + x.n + "</td><td>" + esc(x.name) + "</td><td>" + x.page + "</td></tr>").join("") + "</table>" +
            "<p>" + btn("Check Against Change List…", { a: "cmplist", title: "Pick the addendum narrative or revision list (PDF): the changed sheets it doesn't name are listed" }) + "</p><div class='qsRevMissing'></div>" : "") +
          (r.left_out ? "<p>The first " + r.rows.length + " sheets were compared; " + r.left_out + " more were left out. Compare a set that long on a computer.</p>" : "") +
          (newer ? "<p>The open PDF was only read. To carry your takeoff onto the new issue, open the older set (the one with your takeoff), compare it with this issue and choose <b>Slip Sheet</b>.</p>"
            : "<p>" + btn("Slip Sheet: Update This Set to the Newer Revision", { a: "slip", cls: "go", title: "The newer drawings go in under your takeoff and markups, sheet by sheet; the old drawing is kept as a hidden layer" }) + "</p>" +
              "<p>The open PDF was only read so far. <b>Slip Sheet</b> puts the newer drawings into this set under your takeoff and markups, lined up sheet by sheet, and keeps the old drawings as a hidden layer.</p>");
        on(body, "cmpsave", save);
        on(body, "cmplist", async () => {
          const g = await pickFile(".pdf,application/pdf");
          if (!g) return null;
          return run(async () => {
            const LIST = "/tmp/qs-change-list.pdf";
            const m = await call("compare_change_list", { change_list: LIST, other: OTHER }, { [LIST]: g.bytes, [OTHER]: f.bytes });
            const box = body.querySelector(".qsRevMissing");
            if (box) box.innerHTML = m.sheets.length
              ? "<p><b>Not on the change list (" + m.sheets.length + " sheet(s)): " + esc(m.sheets.join(", ")) + "</b></p><ul>" + m.items.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>"
              : "<p><b>The change list names every changed sheet.</b></p>";
            say(m.sheets.length ? m.sheets.length + " changed sheet(s) are not on the change list." : "The change list names every changed sheet.");
          });
        });
        // Dec 22: Slip Sheet (Takeoff > Carry Takeoff Forward on a computer)
        on(body, "slip", () => run(async () => {
          const label = ((window.QSWeb && window.QSWeb.name && window.QSWeb.name()) || "previous").replace(/\.pdf$/i, "");
          if (!confirm("Put the newer drawings into this document? Your markups and takeoffs stay; the old drawings are kept as the hidden layer \"Previous drawing (" + label + ")\". You can undo this.")) return;
          say("Putting the newer drawings in under your takeoff…");
          const s2 = await write("slip_sheet", { other: OTHER, label, other_label: f.name.replace(/\.pdf$/i, "") }, { [OTHER]: f.bytes });
          if (window.QSJobs && window.QSJobs.opened) await window.QSJobs.opened(window.PDFViewerApplication);
          const aff = s2.affected || [];
          body.innerHTML = "<p class='hid-head'><b>Updated " + s2.replaced + " sheet(s), added " + s2.added + " new sheet(s).</b> " +
            (aff.length ? aff.length + " takeoff(s) sit on changed areas: re-measure them." : "No takeoff sits on a changed area.") +
            (s2.at_risk ? " They carry $" + Math.round(s2.at_risk).toLocaleString() + " of the bid." : "") + "</p>" +
            "<table class='slip'><tr><th>Sheet</th><th>What happened</th></tr>" + s2.rows.map((x) => "<tr><td>" + esc(x.sheet) + "</td><td>" + esc(x.what) + "</td></tr>").join("") + "</table>" +
            (aff.length ? "<p><b>Re-measure these:</b></p><table class='aff'><tr><th>Item</th><th>Kind</th><th>Quantity</th><th>Sheet</th></tr>" +
              aff.map((a) => "<tr><td>" + esc(a.name) + "</td><td>" + esc(a.type) + "</td><td>" + (a.value === null ? "" : esc(Number(a.value).toFixed(2) + " " + a.unit)) +
                "</td><td>" + esc(a.sheet || "Page " + (a.page + 1)) + "</td></tr>").join("") + "</table>" : "") +
            "<p>Each change has a cloud (layer \"Revision changes\"). The old drawing is the hidden layer \"" + esc(s2.layer) + "\". " +
            (s2.flagged ? s2.flagged + " measurement(s) are marked \"Check - drawing revised\" (an orange dashed outline) until you re-measure them or choose Mark All Checked in the takeoff column. " : "") +
            "The revision is kept in the job's Revision Log, with the bid as it stood. Save the PDF to keep it; Undo in the editing tools takes it back.</p>" +
            "<p>" + btn("Revision Log", { a: "revlog", title: "What each drawing revision did to the bid" }) + "</p>";
          on(body, "revlog", () => window.QSCalc && window.QSCalc.openDialog("revlog"));
          say("Updated " + s2.replaced + " sheet(s) to the newer issue.");
        }));
        say(r.changed ? r.changed + " sheet(s) changed. Save the comparison PDF to see them." : "No changes found.");
      });
    });
    // Dec 29 (gap 16): Civil > Check Pipe Crossings, as on a computer
    // (crossings.py): each crossing's level off the profile, the clearance
    // to the main pipe, and both readings of a digit a scan blurred
    on(top, "xings", () => run(async () => {
      const need = prompt("Vertical separation needed between pipes, in feet (18 inches = 1.5 is the usual water / sewer rule):", "1.5");
      if (need === null) return null;
      say("Reading the profiles…");
      const r = await call("pipe_crossings", { min_clear_ft: parseFloat(need) || 1.5 });
      const cls = { clash: "background:#ffd9d9", "too close": "background:#fff1c2" };
      body.innerHTML = "<p><b>" + esc(r.summary) + "</b></p>" +
        (r.rows.length ? "<table class='qsXings'><tr><th>Sheet</th><th>Station</th><th>Crossing</th><th>Level</th><th>Clear (ft)</th><th>Status</th><th>Note</th></tr>" +
          r.rows.map((x) => "<tr><td>" + esc(x.sheet) + "</td><td>" + esc(x.station) + "</td><td>" + esc(x.utility) + "</td><td>" + esc(x.level) + "</td><td>" +
            (x.clearance === null ? "" : Number(x.clearance).toFixed(2)) + "</td><td style='" + (cls[x.status] || "") + "'>" + esc(x.status) + "</td><td>" + esc(x.note) + "</td></tr>").join("") + "</table>" +
          "<p>" + btn("Mark on Drawing", { a: "xmark", cls: "go", title: "A cloud on each clash, close call and blurred level, with its note" }) + "</p>"
          : "<p>No profile with a crossing was found: the check reads profile views with an elevation scale and a station row.</p>") +
        (r.notes.length ? "<p><b>Inverts:</b></p><ul>" + r.notes.map((n) => "<li>" + esc(n) + "</li>").join("") + "</ul>" : "") +
        "<p class='note'>Clearances use the pipes' nominal sizes; walls are not counted.</p>";
      on(body, "xmark", () => run(async () => {
        const m = await write("pipe_crossings_mark", { min_clear_ft: parseFloat(need) || 1.5 });
        say("Clouded " + m.marked + " crossing(s) to check. Save the PDF to keep them.");
      }));
      say(r.summary);
    }));
    // Dec 29 (gap 22): Edit > Copy Snippet / Paste Snippet at True Scale
    // and Markup > Door Symbol, as on a computer (snippet.py, doorsym.py)
    on(top, "snipc", async () => {
      const got = await dragBox("Drag a box around what to copy");
      open("pages");
      if (!got) return;
      run(async () => {
        const r = await call("snippet_copy", { page: got.page, pdf_rect: got.rect });
        say("Copied a " + r.w_in + " x " + r.h_in + " in snippet" + (r.scale ? " with its sheet's scale." : " (this sheet has no scale).") +
          " Go to the sheet it belongs on and tap Paste Snippet at True Scale.");
      });
    });
    on(top, "snipp", async () => {
      const got = await dragBox("Tap where the middle of the snippet goes", "tap");
      open("pages");
      if (!got) return;
      run(async () => { const r = await write("snippet_paste", { page: got.page, at: got.a }); say(r.note); });
    });
    on(top, "door", async () => {
      const width = prompt("Door width (3'-0\", 36\" or 900 mm). Leave blank to use the length you drag:", "3'-0\"");
      if (width === null) return;
      const kind = prompt("Single or Pair?", "Single");
      if (kind === null) return;
      const pair = /^p|^d/i.test(kind.trim());
      let hinge = "a";
      if (!pair) {
        const h = prompt("Hinge at the Start or the End of your drag?", "Start");
        if (h === null) return;
        hinge = /^e/i.test(h.trim()) ? "b" : "a";
      }
      const sd = prompt("Swing to the Left or Right of your drag?", "Left");
      if (sd === null) return;
      const got = await dragBox("Drag across the door opening, jamb to jamb", "line");
      open("pages");
      if (!got) return;
      run(async () => {
        const r = await write("door_place", { page: got.page, a: got.a, b: got.b, width: width.trim(), double: pair,
          hinge, side: /^r/i.test(sd.trim()) ? -1 : 1 });
        say(r.note);
      });
    });
    on(top, "words", () => run(async () => {
      const r = await call("word_count", {});
      body.innerHTML = "<table><tr><th>Words</th><td>" + r.words.toLocaleString() + "</td></tr><tr><th>Characters</th><td>" + r.characters.toLocaleString() +
        " (" + r.characters_no_spaces.toLocaleString() + " without spaces)</td></tr><tr><th>Pages with no words</th><td>" +
        (r.no_text.length ? list(r.no_text) + " (scans? OCR reads them)" : "none") + "</td></tr></table>";
    }));
  }

  // ---- Text & Scans (Dec 12) -------
  // Find and replace in the PDF's own text, enhance scanned pages
  // (findreplace.py, scanfix.py - the desktop's), and read a page aloud
  // with this device's own voice (the browser's speech; nothing is sent)
  function speechText(n) {
    const app = window.PDFViewerApplication;
    // top to bottom, left to right: a replaced line is written at the end
    // of the page's text, but it is read where it sits
    return app.pdfDocument.getPage(n + 1).then((p) => p.getTextContent()).then((tc) => {
      const at = (i) => [-Math.round((i.transform ? i.transform[5] : 0) / 4), i.transform ? i.transform[4] : 0];
      const items = tc.items.filter((i) => i.str != null).map((i, k) => ({ i, k, a: at(i) }));
      items.sort((x, y) => x.a[0] - y.a[0] || x.a[1] - y.a[1] || x.k - y.k);
      return items.map(({ i }) => i.str + (i.hasEOL ? "\n" : " ")).join("").replace(/\s+/g, " ").trim();
    });
  }
  const reader = { to_end: false, page: 0, on: false };
  async function readFrom(n, toEnd) {
    const sp = window.speechSynthesis;
    if (!sp || typeof SpeechSynthesisUtterance === "undefined") return say("This browser has no voice to read with.", true);
    sp.cancel();
    const total = window.PDFViewerApplication.pagesCount;
    let text = "";
    while (n < total) {
      text = await speechText(n);
      if (text || !toEnd) break;
      n++;
    }
    if (!text) { reader.on = false; return say(toEnd ? "No more words to read." : "This page has no words to read. A scanned page needs Make Searchable (OCR) first.", !toEnd); }
    Object.assign(reader, { to_end: toEnd, page: n, on: true });
    if (window.PDFViewerApplication.page !== n + 1) window.PDFViewerApplication.page = n + 1;
    // long pages in pieces: some phones stop a very long utterance
    const parts = text.match(/[^.!?]{1,220}[.!?]?|\S+/g) || [text];
    parts.forEach((t, i) => {
      const u = new SpeechSynthesisUtterance(t);
      if (i === parts.length - 1) u.onend = () => { if (reader.on && reader.to_end && !sp.speaking) readFrom(reader.page + 1, true); };
      sp.speak(u);
    });
    say("Reading page " + (n + 1) + " aloud…");
  }

  async function textTab(body, top) {
    top.innerHTML = btn("Find and Replace", { a: "fr", cls: "go" }) + btn("Enhance Scans", { a: "scan" }) +
      btn("Check Scan Quality", { a: "sq", title: "Which scanned pages will read badly (coarse, tilted, blank) before anyone trusts their text" }) + btn("Read Aloud", { a: "read" });
    // Dec 22: Document > Check Scan Quality, as on the desktop (scan_check.py)
    on(top, "sq", () => run(async () => {
      say("Getting the scan measure ready…");
      await window.QSPy.ensure(["numpy", "opencv-python"], say);
      say("Checking the scanned pages…");
      const r = await call("scan_quality", {});
      body.innerHTML = "<div class='sq-head'>" + r.summary.map((l) => "<p>" + esc(l) + "</p>").join("") + "</div>" +
        (r.rows.length ? "<table class='sq'><tr><th>Page</th><th>DPI</th><th>Tilt</th><th>What to fix</th></tr>" + r.rows.map((x) =>
          "<tr data-p='" + (x.page - 1) + "'><td>" + x.page + "</td><td>" + (x.dpi == null ? "" : esc(String(x.dpi))) + "</td><td>" +
          (x.skew == null ? "" : esc(Number(x.skew).toFixed(1)) + "°") + "</td><td>" + esc(x.reasons.join(" ") || "OK") + "</td></tr>").join("") + "</table>" : "") +
        (r.tilted.length ? "<p>" + btn("Straighten Tilted Pages", { a: "sqfix", cls: "go", title: "Turn the tilted scanned pages level; Undo puts them back" }) + "</p>" : "") +
        "<p>Nothing in the PDF was changed and no OCR was run. Tap a row to go to that page.</p>";
      for (const tr of body.querySelectorAll("table.sq tr[data-p]")) tr.onclick = () => { window.PDFViewerApplication.page = +tr.dataset.p + 1; };
      on(body, "sqfix", () => run(async () => {
        // as Pages > Straighten Scanned Pages: nothing is reloaded when no page changed
        const f = await call("pages_straighten", { out: NEXT, pages: r.tilted });
        if (f.count && window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(await window.QSPy.readFile(NEXT), "the straightened pages");
        say(f.count ? "Straightened " + f.count + " page(s). Undo in the editing tools puts them back; Save PDF keeps them." : (f.lines || []).join(" "));
      }));
      say(r.poor ? r.poor + " scanned page(s) may read badly." : r.scans ? "The scanned pages are good enough to read." : "No scanned pages here.");
    }));
    const fr = () => {
      body.innerHTML = "<p>Change words everywhere they are in the PDF's own text: a date, a project name, a misspelt company. Each line with a match is written again in its own font, size and colour.</p>" +
        "<div class='row'><input type='text' data-k='find' placeholder='Find (December 18, 2026)'>" +
        "<input type='text' data-k='rep' placeholder='Replace with'></div>" +
        "<div class='row'><label><input type='checkbox' data-k='case'> Match case</label> <label><input type='checkbox' data-k='whole'> Whole words</label></div>" +
        "<div class='row'>" + btn("Find", { a: "find" }) + btn("Replace Ticked", { a: "some" }) + btn("Replace All", { a: "all", cls: "go" }) + "</div>" +
        "<div data-k='hits'></div>";
      const k = (n) => body.querySelector("[data-k=" + n + "]");
      let hits = [];
      const opts = () => ({ text: k("find").value, case: k("case").checked, whole: k("whole").checked });
      const find = async () => {
        const r = await call("text_find", opts());
        hits = r.hits;
        k("hits").innerHTML = hits.length ? "<table><tr><th></th><th>Page</th><th>Where</th></tr>" + hits.map((h, i) =>
          "<tr data-i='" + i + "'><td><input type='checkbox' checked data-h='" + esc(h.id) + "'></td><td>" + (h.page + 1) + "</td><td>" +
          esc(h.before) + "<b>" + esc(h.match) + "</b>" + esc(h.after) + "</td></tr>").join("") + "</table>" : "";
        for (const tr of k("hits").querySelectorAll("tr[data-i]")) {
          tr.querySelector("td:nth-child(3)").onclick = () => { window.PDFViewerApplication.page = hits[+tr.dataset.i].page + 1; };
        }
        say(hits.length ? hits.length + " match(es). Untick any to leave alone." : "No matches in the PDF's text. A scanned page has no text: Make Searchable (OCR) first.");
      };
      on(body, "find", () => run(find));
      const replace = (only) => run(async () => {
        if (!hits.length) await find();
        if (!hits.length) return;
        const ids = only ? [...k("hits").querySelectorAll("[data-h]")].filter((c) => c.checked).map((c) => c.dataset.h) : null;
        if (only && !ids.length) return say("Nothing ticked.");
        const r = await write("text_replace", Object.assign(opts(), { new: k("rep").value, only: ids }));
        await find();
        say("Replaced " + r.count + " match(es). Save PDF keeps the change." + (hits.length ? " " + hits.length + " left." : ""));
      });
      on(body, "some", () => replace(true));
      on(body, "all", () => replace(false));
      k("find").addEventListener("keydown", (e) => { if (e.key === "Enter") run(find); });
    };
    on(top, "fr", fr);
    on(top, "scan", () => {
      body.innerHTML = "<p>Fix scanned pages here, on this device: straighten a crooked scan, take off specks and make a grey or yellowed background white. Pages that aren't scans are left alone; markups stay.</p>" +
        "<div class='row'><label><input type='checkbox' data-k='deskew' checked> Straighten</label> <label><input type='checkbox' data-k='despeckle' checked> Remove specks</label> " +
        "<label><input type='checkbox' data-k='whiten' checked> White background</label> <label><input type='checkbox' data-k='bw'> Black and white</label></div>" +
        "<div class='row'>" + btn("This Page", { a: "one", cls: "go" }) + btn("Every Page", { a: "every" }) + "</div>" +
        "<div class='note'>A straightened page loses its searchable text (it belonged to the old picture): run Make Searchable (OCR) again after.</div>";
      const c = (n) => body.querySelector("[data-k=" + n + "]").checked;
      const go = (pages) => run(async () => {
        await window.QSPy.ensure(["numpy", "opencv-python"], say);
        const r = await write("scans_enhance", { pages, deskew: c("deskew"), despeckle: c("despeckle"), whiten: c("whiten"), black_white: c("bw") });
        if (!r.count) return say("No scanned pages there: this works on pages that are a picture of paper.");
        const turned = (r.report || []).filter((x) => x.angle).length;
        say("Enhanced " + r.count + " page(s)" + (turned ? ", straightened " + turned : "") + ". Save PDF keeps the change.");
      });
      on(body, "one", () => go([page()]));
      on(body, "every", () => go(null));
    });
    on(top, "read", () => {
      body.innerHTML = "<p>Read the page aloud with this device's own voice. Nothing is sent anywhere.</p><div class='row'>" +
        btn("Read This Page", { a: "page", cls: "go" }) + btn("Read to the End", { a: "end" }) + btn("Pause / Resume", { a: "pause" }) + btn("Stop", { a: "stop" }) + "</div>";
      on(body, "page", () => readFrom(page(), false));
      on(body, "end", () => readFrom(page(), true));
      on(body, "pause", () => { const sp = window.speechSynthesis; if (!sp) return; if (sp.paused) sp.resume(); else sp.pause(); });
      on(body, "stop", () => { reader.on = false; if (window.speechSynthesis) window.speechSynthesis.cancel(); say("Stopped."); });
    });
    fr();
  }

  // ---- Accessibility -------------------------------------------------------
  async function tagsTab(body, top) {
    let rows = [];
    const want = { show: "all", page: null };      // null: decided on first look
    const draw = async () => {
      const r = await call("tags_get", { show: want.show, page: want.page == null ? -1 : want.page, start_page: want.page == null ? page() : null });
      want.page = r.page;
      rows = r.tags;
      const inf = r.info;
      top.innerHTML = "<input type='text' class='title' placeholder='Title shown instead of the file name' value='" + esc(inf.title) + "'>" +
        "<select class='lang'>" + r.languages.map((l) => "<option value='" + l[0] + "'" + (l[0] === inf.language ? " selected" : "") + ">" + esc(l[1]) + "</option>").join("") + "</select>" +
        btn("Save Title & Language", { a: "info" }) + (inf.tagged ? "" : btn("Tag This PDF", { a: "tag", cls: "go" }));
      on(top, "info", () => run(async () => { await write("tags_set", { title: top.querySelector(".title").value, language: top.querySelector(".lang").value }); say("Saved."); }));
      on(top, "tag", () => run(async () => { say("Tagging…"); await write("tags_set", { autotag: true }); await draw(); }));
      if (!inf.tagged) {
        body.innerHTML = "<p>This PDF has no tags yet, so screen readers can't tell headings from text or describe pictures. Tap Tag This PDF to build them.</p>";
        return say("");
      }
      let h = "<div class='row'><b>Show:</b><select class='kind'>" + r.show.map((x) => "<option value='" + x[0] + "'" + (x[0] === want.show ? " selected" : "") + ">" + esc(x[1]) + "</option>").join("") +
        "</select><b>Page:</b><select class='pg'><option value='-1'>All pages</option>";
      for (let p = 0; p < r.pages; p++) h += "<option value='" + p + "'" + (p === r.page ? " selected" : "") + ">" + (p + 1) + "</option>";
      h += "</select><span>" + rows.length + " shown</span></div>";
      if (!r.words) h += "<p class='note'>The words inside each tag show in the desktop app. The browser's PDF reader is an older version that can't read them yet; tagging, reading order and descriptions all work here.</p>";
      h += "<div class='split'><div><table><tr><th>Read in this order</th><th>Page</th><th>Words / description</th></tr>";
      rows.forEach((e, i) => {
        const d = e.role === "Figure" ? (e.alt && !/^(image|drawing|figure|picture)$/i.test(e.alt) ? e.alt : "(no description yet)") : e.text;
        h += "<tr data-i='" + i + "'" + (i === st.tag ? " class='sel'" : "") + "><td style='padding-left:" + (6 + e.depth * 16) + "px'>" + esc(e.name) + "</td><td>" +
          (e.page == null ? "" : e.page + 1) + "</td><td>" + esc(d) + "</td></tr>";
      });
      h += "</table></div><div class='side'></div></div>";
      body.innerHTML = h;
      body.querySelector(".kind").onchange = (ev) => { want.show = ev.target.value; st.tag = null; run(draw); };
      body.querySelector(".pg").onchange = (ev) => { want.page = +ev.target.value; st.tag = null; run(draw); };
      for (const tr of body.querySelectorAll("tr[data-i]")) tr.onclick = () => { st.tag = +tr.dataset.i; side(r); for (const t of body.querySelectorAll("tr.sel")) t.classList.remove("sel"); tr.classList.add("sel"); };
      side(r);
      say(r.summary + ". " + (inf.figures_without_text ? "" : "Every picture has a description."));
    };
    const side = async (r) => {
      const el = body.querySelector(".side");
      const e = rows[st.tag];
      if (!el) return;
      if (!e) { el.innerHTML = "<p>Tap a tag to describe or move it.</p>"; return; }
      el.innerHTML = "<div class='pic'></div><div class='row'>This is a: <select class='role'>" +
        r.roles.map((x) => "<option value='" + x[0] + "'" + (x[0] === e.role ? " selected" : "") + ">" + esc(x[1]) + "</option>").join("") + "</select></div>" +
        "<div>Description a screen reader says:</div><textarea class='alt' placeholder='Say what the picture shows'>" + esc(/^(image|drawing)$/i.test(e.alt) ? "" : e.alt) + "</textarea>" +
        "<div class='row'>" + btn("Save Description", { a: "alt", cls: "go" }) + btn("▲ Read Earlier", { a: "up" }) + btn("▼ Read Later", { a: "down" }) + "</div>";
      const x = e.xref;
      on(el, "alt", () => run(async () => { await write("tags_set", { xref: x, alt: el.querySelector(".alt").value }); await draw(); say("Description saved."); }));
      on(el, "up", () => run(async () => { await write("tags_set", { xref: x, move: -1 }); st.tag = Math.max(0, st.tag - 1); await draw(); }));
      on(el, "down", () => run(async () => { await write("tags_set", { xref: x, move: 1 }); st.tag = st.tag + 1; await draw(); }));
      el.querySelector(".role").onchange = (ev) => run(async () => { await write("tags_set", { xref: x, role: ev.target.value }); await draw(); });
      if (e.bbox || e.role === "Figure") {
        try {
          const p = await call("tag_picture", { xref: x });
          if (p.png) el.querySelector(".pic").innerHTML = "<img class='fig' alt='' src='data:image/png;base64," + p.png + "'>";
        } catch (err) { /* no picture */ }
      }
    };
    return run(draw);
  }

  // ---- Form calculations (Dec 11): the desktop's Field Calculations ---------
  async function formsTab(body, top) {
    top.innerHTML = "";
    body.innerHTML = "<p>Loading the form's fields…</p>";
    const r = await call("fields_calc_list", {});
    if (!r.fields.length) {
      body.innerHTML = "<p>This PDF has no text fields. Add one with Edit > Text Field, then come back to make it add up other fields.</p>";
      return;
    }
    let cur = r.fields[0].name;
    const draw = () => {
      const f = r.fields.find((x) => x.name === cur) || r.fields[0];
      const c = f.calc || null, fm = f.format || { kind: "none", decimals: 2, symbol: "$" };
      const mode = !c ? "none" : c.op === "SFN" ? "sfn" : c.op === "CUSTOM" ? "custom" : "simple";
      const opts = (o, sel) => Object.entries(o).map(([k, v]) => "<option value='" + esc(k) + "'" + (k === sel ? " selected" : "") + ">" + esc(v) + "</option>").join("");
      body.innerHTML =
        "<p>Make a field add up, multiply or average others, or work out a formula, and show amounts as $1,234.00. The form then works itself out as it is filled in, here and in other PDF readers.</p>" +
        "<label>Field <select data-k='field'>" + r.fields.map((x) => "<option" + (x.name === f.name ? " selected" : "") + ">" + esc(x.name) + "</option>").join("") + "</select></label>" +
        "<fieldset><legend>Shown as</legend><select data-k='kind'>" + opts(r.formats, fm.kind in r.formats ? fm.kind : "none") +
        "</select> <label>Decimals <input data-k='dec' type='number' min='0' max='6' value='" + (fm.decimals == null ? 2 : fm.decimals) + "' style='width:4em'></label>" +
        " <label>Sign <input type='text' data-k='sym' value='" + esc(fm.symbol || "$") + "' maxlength='4' style='width:3em'></label></fieldset>" +
        "<fieldset><legend>Calculate</legend>" +
        "<label><input type='radio' name='qsCm' value='none'" + (mode === "none" ? " checked" : "") + "> Not calculated (typed in)</label><br>" +
        "<label><input type='radio' name='qsCm' value='simple'" + (mode === "simple" ? " checked" : "") + "> Value is the <select data-k='op'>" +
        opts(Object.fromEntries(Object.entries(r.ops).map(([k, v]) => [k, v.split(" ")[0].toLowerCase()])), c && c.fields ? c.op : "SUM") + "</select> of:</label>" +
        "<div class='picks'>" + r.fields.filter((x) => x.name !== f.name).map((x) => "<label style='display:inline-block;margin-right:10px'><input type='checkbox' data-pick='" + esc(x.name) + "'" +
          (c && c.fields && c.fields.includes(x.name) ? " checked" : "") + "> " + esc(x.name) + "</label>").join("") + "</div>" +
        "<label><input type='radio' name='qsCm' value='sfn'" + (mode === "sfn" ? " checked" : "") + "> Formula (field names, numbers, + - * / and brackets):</label>" +
        "<input type='text' data-k='expr' style='width:100%' placeholder='Labor + Material * 1.1' value='" + esc(c && c.expr || "") + "'><div class='hint'></div>" +
        (mode === "custom" ? "<label><input type='radio' name='qsCm' value='custom' checked> Its own script (kept as it is)</label>" : "") +
        "</fieldset>" + btn("Apply", { a: "apply", cls: "go" });
      const q = (k) => body.querySelector("[data-k=" + k + "]");
      q("field").onchange = () => { cur = q("field").value; draw(); };
      const pickMode = (m) => { const x = body.querySelector("input[name=qsCm][value=" + m + "]"); if (x) x.checked = true; };
      for (const b of body.querySelectorAll("[data-pick]")) b.onchange = () => pickMode("simple");
      q("op").onchange = () => pickMode("simple");
      let t = 0;
      q("expr").oninput = () => {
        pickMode("sfn");
        clearTimeout(t);
        t = setTimeout(() => run(async () => {
          const v = q("expr").value.trim();
          const h = body.querySelector(".hint");
          if (!v) { h.textContent = ""; return; }
          const k = await call("field_calc_check", { expr: v, name: f.name });
          h.textContent = k.valid ? "Uses: " + k.uses.join(", ") : k.problem;
          h.style.color = k.valid ? "" : "#c0392b";
        }), 300);
      };
      on(body, "apply", () => run(async () => {
        const m = (body.querySelector("input[name=qsCm]:checked") || {}).value || "none";
        let calc = null;
        if (m === "none") calc = { op: "NONE" };
        else if (m === "simple") calc = { op: q("op").value, fields: [...body.querySelectorAll("[data-pick]:checked")].map((x) => x.dataset.pick) };
        else if (m === "sfn") calc = { op: "SFN", expr: q("expr").value.trim() };
        const fmt = { kind: q("kind").value, decimals: +q("dec").value || 0, symbol: q("sym").value || "$" };
        await write("field_calc_set", { name: f.name, calc, fmt });
        const again = await call("fields_calc_list", {});
        r.fields = again.fields;
        draw();
        say(f.name + ": saved. The form works it out as it is filled in.");
      }));
    };
    draw();
  }

  const TABS = [["links", "Links", linksTab], ["stamps", "Stamps", stampsTab], ["bm", "Bookmarks", bmTab],
                ["pages", "Pages", pagesTab], ["text", "Text & Scans", textTab], ["forms", "Form Math", formsTab],
                ["tags", "Accessibility", tagsTab]];

  let armed = false;            // a tool's button was tapped (phone scroll)
  function showTab(t) {
    tab = t;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.classList.toggle("on", b.dataset.t === t);
    // fresh boxes, so a list still loading for the last tab can't land here
    const body = box.querySelector(".body").cloneNode(false), top = box.querySelector(".top").cloneNode(false);
    box.querySelector(".body").replaceWith(body); box.querySelector(".top").replaceWith(top); say("");
    armed = false;
    new MutationObserver(() => {
      if (!armed || !window.matchMedia("(max-width: 700px)").matches) return;
      armed = false;
      if (body.scrollIntoView) body.scrollIntoView({ block: "start" });
    }).observe(body, { childList: true });
    return TABS.find((x) => x[0] === t)[2](body, top);
  }

  function close() { if (box) { box.remove(); box = null; } }

  function open(t) {
    if (!window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open a PDF first.");
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsPdf";
    box.innerHTML = "<div class='box'><div class='tabs'>" + TABS.map((x) => "<button data-t='" + x[0] + "'>" + x[1] + "</button>").join("") +
      "<button class='x'>Close</button></div><div class='top'></div><div class='msg'></div><div class='body'></div>" +
      "<div class='foot'>In the desktop app only: squiggly underline, list box, radio button and signature form fields, and making a stamp from a Snapshot.</div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = close;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.onclick = () => showTab(b.dataset.t);
    // on a phone the answer is below the buttons: bring it up when a tap on
    // a tool's button fills it (not when a tab opens with its introduction)
    box.addEventListener("click", (e) => {
      const b = e.target.closest && e.target.closest("button");
      if (b && !b.closest(".tabs")) armed = true;
    }, true);
    return showTab(t || tab);
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    // beside Bid Tools (web-bid.js), or Estimate when there is no Bid Tools
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebBid") || (i > 30 && document.getElementById("qsWebEstimate"));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebPdf"; b.textContent = "PDF Tools";
      b.title = "Links, stamps, bookmarks, page clean-up, find and replace, scans, read aloud, form math and accessibility for this PDF";
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // also first in the >> menu: the iPad's top row has no room for one
    // more button, and the menu is where an iPad keeps Print
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsPdfMenu")) {
      const m = document.createElement("button");
      m.id = "qsPdfMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = "Links, stamps, bookmarks, page clean-up and accessibility for this PDF";
      m.innerHTML = "<span>PDF Tools</span>";
      m.addEventListener("click", () => {
        const app = window.PDFViewerApplication;
        if (app.secondaryToolbar && app.secondaryToolbar.close) app.secondaryToolbar.close();
        open();
      });
      const print = document.getElementById("secondaryPrint");
      if (print && menu.contains(print)) print.after(m);         // Print stays first
      else menu.insertBefore(m, menu.firstChild);
    }
    const a2 = document.getElementById("qsWebBid2") || document.getElementById("qsWebEstimate2");
    if (a2) {
      const b2 = a2.cloneNode(false);
      b2.id = "qsWebPdf2"; b2.textContent = "PDF Tools";
      b2.addEventListener("click", () => open());
      a2.after(b2);
    }
  }

  window.QSPdfTools = { open, showTab, close, dragBox };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 80), 0)).catch((e) => console.error("pdf tools:", e));
  });
})();
