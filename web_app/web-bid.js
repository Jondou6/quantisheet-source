// QuantiSheet on the web - Bid Tools (web stage W4): the desktop's own
// bid tools on this job, in this browser (app/webapi.py through
// web-py.js). Files picked here (the spec book, the other set, sub quotes)
// are read on this device and never uploaded.
//
//   Spec Checklist   what the spec book requires that the takeoff never
//                    counted; a decision and note per item, kept in the job
//   Leveling Board   a trade's scope from the takeoff, sub quotes dropped
//                    or picked onto it, colours, plugs, the leveled low,
//                    and Gaps vs my takeoff; Client Proposal from Award
//                    (Dec 23) carries the award into Create Proposal
//   Revisions        a newer set or addendum against this one: each
//                    changed sheet's quantity and bid price change
//   Pre-bid          sheets reviewed, markups and clouds accounted for
//   Bid Form from Excel  the estimator's completed spreadsheet put on the
//                    owner's bid form in this PDF (typed or scanned), the
//                    PDF's own math, a line-by-line check; the bid form
//                    pages saved as a file of their own
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  let box = null, busy = false, tab = "spec";
  const files = {};                    // kind -> {name, path}
  const st = { pkg: "" };

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
  function money(v, most) {
    // most: up to this many decimals (a unit price such as $10.0575)
    if (v === null || v === undefined || v === "") return "";
    const n = Number(v);
    return (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: most || 2 });
  }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsBid{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsBid .box{background:#fff;border-radius:8px;width:min(1080px,97vw);height:min(760px,94vh);display:flex;flex-direction:column;" +
      "font:14px system-ui,sans-serif;color:#1d2b29}" +
      "#qsBid .tabs{display:flex;gap:4px;padding:10px 12px 0;flex-wrap:wrap;border-bottom:1px solid #d5dedc}" +
      "#qsBid .tabs button{border:1px solid #c9d3d1;border-bottom:0;border-radius:6px 6px 0 0;background:#f6f8f7;padding:7px 12px;" +
      "font:600 13px system-ui,sans-serif;cursor:pointer;color:#1d2b29}" +
      "#qsBid .tabs button.on{background:#fff;color:#0e6a60;border-color:#0e6a60}" +
      "#qsBid .tabs .x{margin-left:auto;border-radius:6px;border:1px solid #0e6a60;background:#0e6a60;color:#fff}" +
      "#qsBid .top{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:10px 12px}" +
      "#qsBid .top button,#qsBid .top select{height:30px;padding:0 10px;border:1px solid #0e6a60;border-radius:4px;background:#fff;" +
      "color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsBid .msg{padding:0 12px 6px;color:#4d5f5c;font-size:13px;min-height:18px;white-space:pre-line}" +
      "#qsBid .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsBid .body{flex:1;overflow:auto;padding:0 12px 12px}" +
      "#qsBid table{border-collapse:collapse;width:100%;font-size:13px}" +
      "#qsBid th,#qsBid td{border-bottom:1px solid #e1e8e6;padding:5px 6px;text-align:left;vertical-align:top}" +
      "#qsBid td.n{text-align:right;white-space:nowrap}" +
      "#qsBid .red{background:#fad6d2}#qsBid .yel{background:#fff1bd}#qsBid .grn{background:#d6f1de}#qsBid .gry{background:#ebebeb}" +
      "#qsBid select.dec{height:26px}#qsBid input.note{width:100%;min-width:120px;height:26px}" +
      "#qsBid .gap{padding:6px 8px;margin:3px 0;border-radius:4px}" +
      "#qsBid .scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%}" +
      "#qsBid .ph{display:none;font-size:11px;color:#b3261e}" +
      "#qsBid .ask{position:sticky;top:0;z-index:2;background:#fff1bd;border:1px solid #c9a227;border-radius:6px;padding:10px;margin:6px 0}" +
      "#qsBid .ask button{height:30px;margin:6px 6px 0 0;padding:0 10px;border:1px solid #0e6a60;border-radius:4px;background:#fff;" +
      "color:#0e6a60;font:600 13px system-ui,sans-serif}" +
      "@media (max-width:700px){#qsBid .w{display:none}#qsBid .ph{display:block}#qsBid table{font-size:11px}#qsBid .body{padding:0 6px 8px}" +
      "#qsBid td,#qsBid th{padding:4px 2px}}" +
      "#qsBid .cov{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}" +
      "#qsBid .cov .sh{border:3px solid #ccc;border-radius:6px;padding:4px;cursor:pointer;background:#fff;position:relative}" +
      "#qsBid .cov .sh.green{border-color:#2ea043}#qsBid .cov .sh.amber{border-color:#e6a014}#qsBid .cov .sh.red{border-color:#d23232}" +
      "#qsBid .cov .sh.sel{box-shadow:0 0 0 3px #0e6a60}#qsBid .cov .pic{position:relative;line-height:0}" +
      "#qsBid .cov canvas{width:100%;height:auto;display:block;background:#f3f3f3}" +
      "#qsBid .cov .bx{position:absolute;background:rgba(14,106,96,.28);outline:1px solid rgba(14,106,96,.7)}" +
      "#qsBid .cov .tb{position:absolute;top:0;bottom:0;right:0;background:repeating-linear-gradient(45deg,rgba(0,0,0,.05) 0 4px,transparent 4px 8px)}" +
      "#qsBid .cov .cap{font-size:12px;line-height:1.35;padding-top:4px}#qsBid .cov .cap b{font-size:13px}" +
      "#qsBid .cov input[type=checkbox]{position:absolute;top:8px;left:8px;width:20px;height:20px;z-index:2}" +
      "#qsBid .top input.who{height:28px;width:130px}" +
      "#qsBid .drop{border:2px dashed #9fb3b0;border-radius:6px;padding:10px;text-align:center;color:#4d5f5c;margin:6px 0}";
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

  // a call that writes into the job: the page reloads with the result,
  // so Save Job keeps it
  async function write(name, args, extra) {
    const got = await call(name, Object.assign({ out: NEXT }, args), extra);
    const next = await window.QSPy.readFile(NEXT);
    if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
    return got;
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    try { return await fn(); } catch (e) {
      console.error("bid tools:", e, e && e.trace);
      say("That didn't work: " + (e && e.message), true);
      return null;
    } finally { busy = false; }
  }

  function pickFile(kind, multiple, accept) {
    return new Promise((res) => {
      const i = document.createElement("input");
      i.type = "file";
      i.accept = accept || "application/pdf,.pdf";
      i.multiple = !!multiple;
      i.style.display = "none";
      i.addEventListener("change", async () => {
        const out = [];
        for (const f of i.files || []) {
          const path = "/job/" + kind + "-" + out.length + "-" + f.name.replace(/[^\w.\- ]/g, "_");
          out.push({ name: f.name, path, bytes: new Uint8Array(await f.arrayBuffer()) });
        }
        i.remove();
        res(out);
      });
      document.body.appendChild(i);
      i.click();
    });
  }

  // a folder with its subfolders where the browser can pick one
  // (webkitdirectory); otherwise several files. Each: {name, rel, bytes}
  function pickFolder() {
    return new Promise((res) => {
      const i = document.createElement("input");
      i.type = "file";
      i.multiple = true;
      i.setAttribute("webkitdirectory", "");
      if (!("webkitdirectory" in i) || /iPhone|iPad|iPod/.test(navigator.userAgent)) {
        i.removeAttribute("webkitdirectory");
        i.accept = "application/pdf,.pdf,image/*";
      }
      i.style.display = "none";
      i.addEventListener("change", async () => {
        const out = [];
        for (const f of i.files || []) {
          if (!/\.(pdf|png|jpe?g|tiff?|bmp|gif|xlsx?|csv)$/i.test(f.name)) continue;
          out.push({ name: f.name, rel: f.webkitRelativePath || "", bytes: new Uint8Array(await f.arrayBuffer()) });
        }
        i.remove();
        res(out);
      });
      document.body.appendChild(i);
      i.click();
    });
  }

  async function putFile(f) {
    const py = await window.QSPy.ready(say);
    py.FS.writeFile(f.path, f.bytes);
    return f.path;
  }

  // ---- Spec Checklist ------------------------------------------------------
  async function specTab(body, top) {
    top.innerHTML = "<button data-a='pick'>Spec book…</button><span class='fn'></span>" +
      "<label style='font-size:13px'><input type='checkbox' class='fe'> Include Divisions 00-01</label>" +
      "<button data-a='go'>Read Spec Book</button>";
    top.querySelector(".fn").textContent = files.spec ? files.spec.name : "No spec book picked";
    top.querySelector("[data-a=pick]").onclick = async () => {
      const [f] = await pickFile("spec");
      if (f) { files.spec = f; top.querySelector(".fn").textContent = f.name; }
    };
    const go = async () => run(async () => {
      if (!files.spec) return say("Pick the spec book (project manual) PDF first.", true);
      say("Reading the spec book…");
      await putFile(files.spec);
      const r = await call("spec_checklist", { spec: files.spec.path, front_end: top.querySelector(".fe").checked });
      say(r.summary);
      let h = "<table><tr><th>Section</th><th>Required item</th><th>From</th><th>Page</th><th>In the takeoff</th><th>Decision</th><th>Note</th></tr>";
      for (const s of r.empty) {
        h += "<tr class='red'><td>" + esc(s.number) + "</td><td>" + esc(s.title) + " - nothing of division " + esc(s.division) +
          " in the takeoff</td><td>whole section</td><td class='n'>" + (s.start + 1) + "</td><td>no</td><td></td><td></td></tr>";
      }
      r.rows.forEach((x, i) => {
        if (x.counted && !box.querySelector(".showc:checked")) return;
        const cls = x.counted ? "grn" : x.decision ? "gry" : x.maybe ? "yel" : "red";
        const inTo = x.counted ? "yes - " + esc(x.by) : x.maybe ? "CHECK - only " + esc(x.by) + " (same kind)" : "NOT COUNTED";
        const dec = x.counted ? "" : "<select class='dec' data-i='" + i + "'><option value=''>(decide)</option>" +
          ["in another item", "by a sub", "not needed", "RFI sent"].map((d) => "<option" + (d === x.decision ? " selected" : "") + ">" + d + "</option>").join("") + "</select>";
        const note = x.counted ? "" : "<input class='note' data-i='" + i + "' value='" + esc(x.note) + "'>";
        h += "<tr class='" + cls + "'><td>" + esc(x.section) + "</td><td>" + esc(x.text) + "</td><td>" +
          (x.kind === "includes" ? "Section Includes" : "Part 2 product") + "</td><td class='n'>" + (x.page + 1) +
          "</td><td>" + inTo + "</td><td>" + dec + "</td><td>" + note + "</td></tr>";
      });
      body.innerHTML = "<label style='font-size:13px'><input type='checkbox' class='showc'" +
        (box.querySelector(".showc:checked") ? " checked" : "") + "> Show items the takeoff counted too</label>" + h + "</table>";
      body.querySelector(".showc").onchange = go;
      const decide = (i) => run(async () => {
        const x = r.rows[i];
        const d = body.querySelector("select.dec[data-i='" + i + "']");
        const n = body.querySelector("input.note[data-i='" + i + "']");
        await write("spec_decide", { section: x.section, text: x.text, decision: d ? d.value : "", note: n ? n.value : "" });
        x.decision = d ? d.value : ""; x.note = n ? n.value : "";
        say("Kept in the job. Save Job keeps it.");
      });
      body.querySelectorAll("select.dec").forEach((s) => { s.onchange = () => decide(+s.dataset.i); });
      body.querySelectorAll("input.note").forEach((s) => { s.onchange = () => decide(+s.dataset.i); });
      return r;
    });
    top.querySelector("[data-a=go]").onclick = go;
    body.innerHTML = "<p>Pick the spec book, then Read Spec Book. QuantiSheet reads what each section requires and looks for it " +
      "in this job's takeoff and estimate. The spec book stays on this device.</p>";
    return { go };
  }

  // ---- Leveling Board ------------------------------------------------------
  async function levelTab(body, top) {
    top.innerHTML = "<select class='pkg'></select><button data-a='new'>New From Trade…</button>" +
      "<button data-a='quote'>Add Sub Quote PDF…</button><button data-a='show'>Refresh</button>" +
      "<button data-a='folder' title='A folder with a subfolder per trade: every trade&#39;s quotes leveled, one Excel file per trade'>" +
      "Whole Bid Folder…</button>" +
      "<button data-a='award' title='The awarded sub&#39;s prices into the estimate, then Create Proposal with the gaps as exclusions, " +
      "the quote&#39;s alternates to tick and the terms found in this PDF'>Client Proposal from Award…</button>";
    const sel = top.querySelector(".pkg");
    const fillPkgs = async () => {
      const r = await call("level_packages", {});
      sel.innerHTML = r.packages.length ? r.packages.map((p) => "<option>" + esc(p) + "</option>").join("")
        : "<option value=''>(no package yet)</option>";
      if (st.pkg && r.packages.includes(st.pkg)) sel.value = st.pkg;
      st.pkg = sel.value;
      return r;
    };
    const show = async () => run(async () => {
      say("Reading the board…");
      await fillPkgs();
      if (!st.pkg) { body.innerHTML = "<p>No package yet: New From Trade builds one from the takeoff (and the spec book, if picked " +
        "on the Spec Checklist tab).</p><div class='drop'>Drop sub quote PDFs here once a package is made</div>"; say(""); return null; }
      const r = await call("level_board", { package: st.pkg });
      drawBoard(body, r);
      say(r.gap_summary + (r.board.low ? " Leveled low: " + r.board.low + "." : ""));
      return r;
    });
    const quotes = async (list) => run(async () => {
      if (!st.pkg) return say("Make a package first (New From Trade).", true);
      for (const f of list) {
        say("Reading " + f.name + "…");
        await putFile(f);
        const got = await write("level_quote", { package: st.pkg, quote: f.path });
        say("Added " + ((got.imported && got.imported.bidder) || f.name) + ".");
      }
      busy = false;
      return show();
    });
    // Dec 21: a whole bid folder (a subfolder per trade), one Excel file per
    // trade. Where a browser can't pick a folder (iPhone, iPad) the picked
    // files are one trade.
    top.querySelector("[data-a=folder]").onclick = async () => {
      const picked = await pickFolder();
      if (!picked.length) return;
      run(async () => {
        const py = await window.QSPy.ready(say);
        const root = "/bidfolder-" + Date.now();
        for (const f of picked) {
          const rel = (f.rel || f.name).split("/").map((x) => x.replace(/[^\w.\- &()]/g, "_")).join("/");
          // "Job/03 Concrete/a.pdf" -> "03 Concrete/a.pdf"; a picked folder
          // with no subfolders is the trade; loose files are "Quotes"
          const parts = rel.split("/");
          const dest = root + "/" + (parts.length >= 3 ? parts.slice(1).join("/") : parts.length === 2 ? rel : "Quotes/" + rel);
          py.FS.mkdirTree(dest.slice(0, dest.lastIndexOf("/")));
          py.FS.writeFile(dest, f.bytes);
        }
        say("Leveling " + picked.length + " file(s)…");
        const r = await window.QSPy.call("level_folder", { root });
        let h = "<p>One Excel file per trade (downloaded):</p><table><tr><th>Trade</th><th>Leveled</th><th>Low leveled</th>" +
          "<th>Left out</th></tr>";
        for (const t of r.trades) {
          const out = t.files.filter((x) => !x.used);
          h += "<tr class='" + (t.leveled ? "grn" : "yel") + "'><td>" + esc(t.trade) + "</td><td>" +
            (t.leveled ? t.quotes + " quotes" : "no - " + t.quotes + " readable") + "</td><td>" + esc(t.low) + "</td><td>" +
            out.map((x) => esc(x.file) + ": " + esc(x.why)).join("<br>") + "</td></tr>";
          download(await window.QSPy.readFile(t.xlsx), t.xlsx.split("/").pop(), XLSX);
        }
        body.innerHTML = h + "</table>";
        say("");
        return r;
      });
    };
    // Dec 23: Generate Client Proposal from Leveled Award (the desktop's
    // levelboard.award_to_proposal): pick the sub, then Create Proposal
    // opens with the details filled in (its Create Signature Packet
    // downloads the proposal with the Sign Here boxes placed)
    top.querySelector("[data-a=award]").onclick = () => run(async () => {
      if (!st.pkg) return say("Make a package first (New From Trade).", true);
      const r = await call("level_award_info", { package: st.pkg });
      if (!r.bidders.length) return say("Add a sub's quote to the board first.", true);
      const btn = "height:32px;padding:0 12px;border:1px solid #0e6a60;border-radius:4px;font:600 13px system-ui,sans-serif;";
      body.innerHTML = "<p><b>Award " + esc(st.pkg) + " to:</b></p>" + r.bidders.map((b) => "<label style='display:block;margin:6px 0'>" +
        "<input type='radio' name='aw' value='" + esc(b.name) + "'" + (b.name === (r.awarded || r.low) ? " checked" : "") + "> " +
        esc(b.name) + " " + money(b.total) + (b.name === r.low ? " (leveled low)" : "") +
        (b.gaps ? " - " + b.gaps + " gap(s)" : "") + "</label>").join("") +
        "<label style='display:block;margin:10px 0'><input type='checkbox' class='pg'> Price the gaps at my plugs instead of " +
        "excluding them</label><p>Gaps are left out of the price and listed as exclusions unless you tick this.</p>" +
        "<p><button data-a='go' style='" + btn + "background:#0e6a60;color:#fff'>Create the Proposal Details</button></p>";
      body.querySelector("[data-a=go]").onclick = () => run(async () => {
        const who = (body.querySelector("input[name=aw]:checked") || {}).value || null;
        say("Carrying the award into the estimate and the proposal…");
        const got = await write("level_award", { package: st.pkg, bidder: who, price_gaps: body.querySelector(".pg").checked });
        say(got.bidder + ": " + money(got.total) + " before your markups." + (got.notes.length ? "\n" + got.notes.join("\n") : ""));
        if (window.QSCalc) window.QSCalc.openDialog("proposal");
        return got;
      });
      say("");
      return r;
    });
    sel.onchange = () => { st.pkg = sel.value; show(); };
    top.querySelector("[data-a=show]").onclick = show;
    top.querySelector("[data-a=quote]").onclick = async () => quotes(await pickFile("quote", true));
    top.querySelector("[data-a=new]").onclick = () => run(async () => {
      const r = await call("level_packages", {});
      if (!r.trades.length) return say("There's no takeoff to build a scope from yet.", true);
      // a small chooser in the page (prompt() doesn't work everywhere)
      body.innerHTML = "<p>Which trade?</p>" + r.trades.map((t, i) => "<button class='tr' data-i='" + i + "' style='margin:3px;" +
        "height:30px;border:1px solid #0e6a60;border-radius:4px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif'>" +
        esc((t.division ? t.division + " " : "") + t.title) + " (" + t.groups + ")</button>").join("");
      body.querySelectorAll("button.tr").forEach((b) => {
        b.onclick = () => run(async () => {
          const t = r.trades[+b.dataset.i];
          say("Building the scope for " + t.title + "…");
          if (files.spec) await putFile(files.spec);
          const got = await write("level_new", { division: t.division, spec: files.spec ? files.spec.path : null });
          st.pkg = got.package;
          busy = false;
          return show();
        });
      });
      say("");
    });
    // drop quotes on the board
    body.addEventListener("dragover", (e) => e.preventDefault());
    body.addEventListener("drop", async (e) => {
      e.preventDefault();
      const out = [];
      for (const f of e.dataTransfer.files || []) {
        if (!/\.pdf$/i.test(f.name)) continue;
        out.push({ name: f.name, path: "/job/quote-d" + out.length + "-" + f.name.replace(/[^\w.\- ]/g, "_"),
                   bytes: new Uint8Array(await f.arrayBuffer()) });
      }
      if (out.length) quotes(out);
    });
    await show();
    return { show, quotes };
  }

  function drawBoard(body, r) {
    const b = r.board;
    const names = b.bidders.map((x) => x.name);
    let h = "<table><tr><th>Item</th><th>Qty</th><th>Unit</th><th>Our plug</th>" + names.map((n) => "<th>" + esc(n) + "</th>").join("") + "</tr>";
    for (const row of b.rows) {
      h += "<tr><td>" + esc(row.desc) + "</td><td class='n'>" + esc(row.qty) + "</td><td>" + esc(row.unit) + "</td><td class='n'>" +
        money(row.plug) + "</td>";
      for (const n of names) {
        const c = row.cells[n] || {};
        const cls = c.none ? "" : c.status === "confirmed" ? "grn" : c.status === "unclear" ? "yel" : "red";
        h += "<td class='n " + cls + "'>" + (c.none ? "" : c.lump ? "in lump sum" : c.amount === null || c.amount === undefined ? (c.plugged ? "NO PLUG" : "") :
          money(c.amount) + (c.plugged ? " (plug)" : "")) + "</td>";
      }
      h += "</tr>";
    }
    h += "<tr><td><b>Total</b></td><td></td><td></td><td></td>" + b.bidders.map((x) => "<td class='n'><b>" + money(x.total) + "</b><br><span style='font-size:11px'>" +
      x.gaps + " gap(s), " + x.unclear + " unclear</span></td>").join("") + "</tr></table>";
    h += "<h4 style='margin:12px 0 4px'>Gaps vs my takeoff</h4>";
    for (const g of r.gaps) {
      h += "<div class='gap " + (g.kind === "excluded" ? "red" : g.kind === "not quoted" ? "yel" : "gry") + "'>" + esc(g.text) + "</div>";
    }
    if (!r.gaps.length) h += "<div class='gap gry'>" + esc(r.gap_summary) + "</div>";
    h += "<div class='drop'>Drop sub quote PDFs here</div>";
    body.innerHTML = h;
  }

  // ---- Revisions -------------------------------------------------------------
  async function revTab(body, top) {
    top.innerHTML = "<button data-a='pick'>Newer set or addendum…</button><span class='fn'></span>" +
      "<label style='font-size:13px'><input type='checkbox' class='sw'> This job is the newer set</label>" +
      "<button data-a='go'>Compare</button><button data-a='copy'>Copy as Text</button>" +
      "<button data-a='log' title='What each drawing revision did to the bid: Slip Sheet records them, or record one yourself'>Revision Log</button>";
    // Dec 22: Review > Revision Log (the desktop's window through webqt)
    top.querySelector("[data-a=log]").onclick = () => window.QSCalc && window.QSCalc.openDialog("revlog");
    top.querySelector(".fn").textContent = files.other ? files.other.name : "No set picked";
    top.querySelector("[data-a=pick]").onclick = async () => {
      const [f] = await pickFile("other");
      if (f) { files.other = f; top.querySelector(".fn").textContent = f.name; }
    };
    let last = null;
    top.querySelector("[data-a=copy]").onclick = async () => {
      if (!last) return;
      const t = [last.summary].concat(last.sheets.filter((s) => s.status !== "same").map((s) => s.line)).join("\n");
      try { await navigator.clipboard.writeText(t); say("Copied."); } catch (e) { say("Copy didn't work here; select the text instead."); }
    };
    top.querySelector("[data-a=go]").onclick = () => run(async () => {
      if (!files.other) return say("Pick the newer set or addendum first.", true);
      await window.QSPy.ensure(["numpy", "opencv-python"], say);
      say("Lining the sheets up and measuring what changed…");
      await putFile(files.other);
      const r = await call("revisions", { other: files.other.path, newer_is_open: top.querySelector(".sw").checked });
      last = r;
      say(r.summary, r.unmeasured > 0);
      let h = "<table><tr><th>Sheet</th><th>What changed</th><th>Measured by</th><th>Quantity change</th><th class='n'>Bid price change</th></tr>";
      for (const s of r.sheets) {
        if (s.status === "same") continue;
        const q = s.rows.map((x) => (x.change > 0 ? "+" : "") + Number(x.change).toLocaleString(undefined, { maximumFractionDigits: 1 }) +
          " " + x.unit + " " + x.name).join(", ") || s.why || "-";
        h += "<tr><td>" + esc(s.sheet) + "</td><td>" + esc(s.status) + "</td><td>" + esc(s.source) + "</td><td>" + esc(q) +
          "</td><td class='n'>" + (s.dollars === null ? (s.rows.length ? "not priced" : "") : money(s.dollars)) + "</td></tr>";
      }
      body.innerHTML = (r.unreviewed.length ? "<p>Mark sheets reviewed on the <a href='#' data-cov>Coverage</a> tab.</p>" : "") + h + "</table>";
      const lk = body.querySelector("[data-cov]");
      if (lk) lk.onclick = (e) => { e.preventDefault(); showTab("cov"); };
      return r;
    });
    body.innerHTML = "<p>Pick the newer plan set or addendum. Each sheet is lined up with this job's; for each changed sheet the " +
      "takeoff is measured on both and the difference priced at this job's own rates. The file stays on this device.</p>";
    return {};
  }

  // ---- Pre-bid -----------------------------------------------------------------
  async function prebidTab(body, top) {
    top.innerHTML = "<button data-a='go'>Check</button>";
    const go = () => run(async () => {
      say("Checking…");
      const r = await call("prebid_check", {});
      const c = r.counts;
      say(r.ok_to_lock ? "Ready to lock: every sheet reviewed, every markup and cloud accounted for." :
        c.unreviewed_sheets + " sheet(s) not reviewed, " + c.open_markups + " markup(s) not accounted for, " +
        c.unaccounted_clouds + " revision cloud(s) not accounted for.", !r.ok_to_lock);
      let h = "<table><tr><th>Page</th><th>What</th></tr>";
      for (const s of r.unreviewed) h += "<tr class='red'><td class='n'>" + (s.page + 1) + "</td><td>" + esc(s.sheet) + " not reviewed</td></tr>";
      for (const m of r.open_markups) h += "<tr class='yel'><td class='n'>" + (m.page + 1) + "</td><td>" + esc(m.label) + "</td></tr>";
      for (const m of r.clouds) h += "<tr class='yel'><td class='n'>" + (m.page + 1) + "</td><td>" + esc(m.label) + "</td></tr>";
      body.innerHTML = h + "</table>";
      return r;
    });
    top.querySelector("[data-a=go]").onclick = go;
    return go();
  }

  // ---- Coverage Map and Second Check (Dec 22) ---------------------------------
  // the desktop's Takeoff > Coverage Map and Second Check: every sheet as a
  // thumbnail, its border green (reviewed, and checked when a second check
  // is required), amber (taken off or reviewed, not done) or red (nothing
  // taken off), the taken-off boxes shaded, its coverage %; pick sheets
  // and mark them reviewed or give them their second check (someone other
  // than the reviewer), kept in the job (app/coverage.py, app/prebid.py)
  const WHO = "qs-cov-who";
  async function thumb(canvas, pno) {
    const pdf = window.PDFViewerApplication.pdfDocument;
    const page = await pdf.getPage(pno + 1);
    const vp1 = page.getViewport({ scale: 1 });
    const k = 340 / Math.max(vp1.width, vp1.height);
    const vp = page.getViewport({ scale: k });
    canvas.width = Math.round(vp.width); canvas.height = Math.round(vp.height);
    await page.render({ canvasContext: canvas.getContext("2d"), viewport: vp, annotationMode: 0 }).promise;
  }

  async function coverageTab(body, top) {
    let who = "";
    try { who = localStorage.getItem(WHO) || ""; } catch (e) { /* none */ }
    top.innerHTML = "<label style='font-size:13px'>Your name <input class='who' placeholder='who is marking'></label>" +
      "<button data-a='all'>Select All</button><button data-a='rev'>Mark Reviewed</button>" +
      "<button data-a='chk'>Second Check</button><button data-a='clear'>Clear Marks</button>" +
      "<label style='font-size:13px'><input type='checkbox' class='need'> Second check required</label>" +
      "<label style='font-size:13px'>for bids over $<input class='over' type='number' min='0' step='1000' style='width:90px;height:26px'></label>";
    const whoBox = top.querySelector(".who"), need = top.querySelector(".need"), over = top.querySelector(".over");
    whoBox.value = who;
    whoBox.onchange = () => { try { localStorage.setItem(WHO, whoBox.value.trim()); } catch (e) { /* none */ } };
    let rows = [], picked = new Set();
    const draw = (r) => {
      rows = r.rows;
      need.checked = !!r.second_on; over.value = r.over ? String(r.over) : "";
      const n = { green: 0, amber: 0, red: 0 };
      rows.forEach((x) => { n[x.color]++; });
      const left = rows.filter((x) => x.reviewed && !x.checked).length;
      say(rows.length + " sheets: " + n.green + " done, " + n.amber + " in progress, " + n.red + " with nothing taken off." +
        (r.second ? " Second check is required: " + left + " reviewed sheet(s) still need it." : ""), n.red > 0);
      body.innerHTML = "<div class='cov'>" + rows.map((x) => "<div class='sh " + x.color + (picked.has(x.page) ? " sel" : "") + "' data-p='" + x.page + "'>" +
        "<input type='checkbox' aria-label='Pick " + esc(x.sheet) + "'" + (picked.has(x.page) ? " checked" : "") + ">" +
        "<div class='pic'><canvas></canvas><div class='tb' style='width:" + (r.title_block * 100) + "%'></div>" +
        x.boxes.map((b) => "<div class='bx' style='left:" + b[0] * 100 + "%;top:" + b[1] * 100 + "%;width:" + Math.max(b[2] * 100, 0.6) +
          "%;height:" + Math.max(b[3] * 100, 0.6) + "%'></div>").join("") + "</div>" +
        "<div class='cap'><b>" + esc(x.sheet) + "</b> · " + Math.round(x.coverage * 100) + "% covered" + (x.checked ? " · ✓✓" : x.reviewed ? " · ✓" : "") +
        "<br>" + esc(x.takeoff + " takeoff mark(s)" + (x.reviewed ? " · reviewed by " + (x.by || "?") : " · not reviewed") +
          (x.checked ? " · checked by " + (x.checked_by || "?") : "")) + "</div></div>").join("") + "</div>";
      body.querySelectorAll(".sh").forEach((el) => {
        const p = +el.dataset.p, cb = el.querySelector("input");
        const flip = (on) => { if (on) picked.add(p); else picked.delete(p); el.classList.toggle("sel", on); cb.checked = on; };
        cb.onchange = () => flip(cb.checked);
        el.onclick = (e) => { if (e.target !== cb) flip(!picked.has(p)); };
        el.ondblclick = () => { box.remove(); box = null; window.PDFViewerApplication.page = p + 1; };
      });
      // the pictures, a few at a time
      (async () => {
        for (const el of body.querySelectorAll(".sh")) {
          if (!box || !el.isConnected) return;
          try { await thumb(el.querySelector("canvas"), +el.dataset.p); } catch (e) { /* stays blank */ }
        }
      })();
    };
    const load = (extra) => run(async () => { say("Reading the sheets…"); const r = await call("coverage_status", extra || {}); draw(r); return r; });
    const mark = (action) => run(async () => {
      const pages = [...picked].sort((a, b) => a - b);
      if (!pages.length) { say("Pick one or more sheets first (tap them).", true); return null; }
      const by = whoBox.value.trim();
      if ((action === "reviewed" || action === "checked") && !by) { say("Type your name first: the second check has to be someone other than the reviewer.", true); whoBox.focus(); return null; }
      say("Saving…");
      const got = await write("coverage_mark", { pages, action, by });
      const r = await call("coverage_status", {});
      draw(r);
      if (got.refused && got.refused.length) say(got.refused.slice(0, 4).join("\n"), true);
      else if (W().tell) W().tell(got.done + " sheet(s) " + (action === "reviewed" ? "marked reviewed" : action === "checked" ? "second-checked" : "cleared") + ". Save PDF keeps it.");
      return got;
    });
    top.querySelector("[data-a=all]").onclick = () => {
      const all = picked.size < rows.length;
      picked = new Set(all ? rows.map((x) => x.page) : []);
      body.querySelectorAll(".sh").forEach((el) => { el.classList.toggle("sel", all); el.querySelector("input").checked = all; });
    };
    top.querySelector("[data-a=rev]").onclick = () => mark("reviewed");
    top.querySelector("[data-a=chk]").onclick = () => mark("checked");
    top.querySelector("[data-a=clear]").onclick = async () => { await mark("unchecked"); picked = new Set(picked); await mark("unreviewed"); };
    need.onchange = () => load({ second: need.checked, over: Number(over.value || 0) });
    over.onchange = () => load({ second: need.checked, over: Number(over.value || 0) });
    return load();
  }

  // ---- Bid Form from Excel ----------------------------------------------------
  const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type: type || "application/pdf" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  function jobName() {
    return ((W().name && W().name()) || "bid form.pdf").replace(/\.pdf$/i, "");
  }

  async function formTab(body, top) {
    top.innerHTML = "<button data-a='pick'>Spreadsheet…</button><span class='fn'></span>" +
      "<label style='font-size:13px'>Form pages <input class='pg' style='width:90px;height:26px' placeholder='found'></label>" +
      "<button data-a='find'>Find Bid Form</button><button data-a='go'>Fill &amp; Check</button>" +
      "<button data-a='own'>Bid Form Pages as Own File</button>" +
      "<button data-a='linked' style='display:none'>Fill from Linked Excel</button>";
    const fn = top.querySelector(".fn"), pg = top.querySelector(".pg");
    const linkedBtn = top.querySelector("[data-a=linked]");
    let linked = null;
    fn.textContent = files.sheet ? files.sheet.name : "No spreadsheet picked";
    if (st.formPages) pg.value = st.formPages;
    pg.onchange = () => { st.formPages = pg.value.trim(); };
    const sheetPath = async () => (files.sheet ? putFile(files.sheet) : null);
    const find = () => run(async () => {
      await window.QSPy.ensure(["numpy"], say);
      say("Looking for the bid form…");
      const r = await call("bidform_pages", { sheet: await sheetPath() });
      if (!r.pages.length) return say("No bid form found. Type its pages (like 13-14).", true);
      pg.value = st.formPages = ranges(r.pages);
      say("Bid form on page(s) " + pg.value + " (found by " + r.how + ").");
      return r;
    });
    const SHEETS = ".xlsx,.xlsm,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv";
    top.querySelector("[data-a=pick]").onclick = async () => {
      const f = await pickSheet();
      if (f) { files.sheet = f; fn.textContent = f.name; }
    };
    top.querySelector("[data-a=find]").onclick = find;
    const fill = (note) => run(async () => {
      if (!files.sheet) return say("Pick the completed spreadsheet first.", true);
      await window.QSPy.ensure(["numpy"], say);
      say(note || "Putting the prices on the bid form and checking the math…");
      const r = await call("bidform_fill", { out: NEXT, sheet: await sheetPath(), pages: pg.value.trim(),
                                             remember: true, sheet_name: files.sheet.name });
      // as the desktop asks before saving: a failed check puts nothing in
      // the job (what Save Job / Save PDF would save) unless confirmed
      if (!r.math_ok) {
        drawCheck(r);
        say(r.problems.length + " thing(s) don't add up - see the red lines.", true);
        if (!(await confirmIn(body, "The math check found " + r.problems.length + " problem(s). Put these prices on the bid form anyway?",
                              "Put on the Form Anyway", "Don't"))) {
          say("Nothing was put on the bid form. Fix the spreadsheet and Fill & Check again.", true);
          r.kept = false;
          return r;
        }
      }
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      showLinked({ sheet: files.sheet.name, pages: r.pages });
      pg.value = st.formPages = ranges(r.pages);
      say(r.math_ok ? "Filled and checked: every line and the total add up." +
        (r.notes && r.notes.length ? " See \"Good to know\" below." : "") +
        " Save Job keeps it." :
        "Put on the form with " + r.problems.length + " thing(s) to check - see the red lines.", !r.math_ok);
      drawCheck(r);
      return r;
    });
    // a yes/no in the page (confirm() doesn't work in every app's web view)
    function confirmIn(where, text, yes, no) {
      return new Promise((res) => {
        const d = document.createElement("div");
        d.className = "ask";
        d.innerHTML = "<div>" + esc(text) + "</div><button data-y>" + esc(yes) + "</button><button data-n>" + esc(no) + "</button>";
        d.querySelector("[data-y]").onclick = () => { d.remove(); res(true); };
        d.querySelector("[data-n]").onclick = () => { d.remove(); res(false); };
        where.prepend(d);
        where.scrollTop = 0;
      });
    }
    function drawCheck(r) {
      // on a phone the extra columns go (.w): item, description and the two
      // amounts stay; a line that doesn't add up is red with its reason
      // under the description (.ph)
      let h = "<p style='white-space:pre-wrap'>" + esc(r.summary) + "</p><table><tr><th class='w'>Page</th><th>Item</th>" +
        "<th>Description</th><th class='n w'>Qty</th><th class='w'>Unit</th><th class='n'>Unit price</th><th class='n'>Extended</th>" +
        "<th class='n w'>Qty x price</th><th class='n w'>Spreadsheet</th><th class='w'>Check</th></tr>";
      for (const x of r.lines) {
        h += "<tr class='" + (x.ok ? (x.printed ? "gry" : "grn") : "red") + "'><td class='n w'>" + x.page +
          "</td><td style='white-space:nowrap'>" + esc(x.no) + "</td><td>" + esc(x.desc) +
          (x.note && !x.ok ? "<div class='ph'>" + esc(x.note) + "</div>" : "") + "</td><td class='n w'>" +
          esc(Number(x.qty).toLocaleString()) + "</td><td class='w'>" + esc(x.unit) + "</td><td class='n'>" + money(x.price, 6) +
          "</td><td class='n'>" + money(x.ext_pdf) + "</td><td class='n w'>" + money(x.ext_calc) + "</td><td class='n w'>" +
          money(x.ext_sheet) + "</td><td class='w'>" + (x.ok ? "OK" : "<b>Check</b>") +
          (x.note ? "<span class='w'>" + esc(" - " + x.note) + "</span>" : "") + "</td></tr>";
      }
      h += "<tr><td class='w'></td><td></td><td><b>Total</b></td><td class='w'></td><td class='w'></td><td></td><td class='n'><b>" +
        money(r.total_pdf) + "</b></td><td class='n w'><b>" + money(r.total_sum) + "</b></td><td class='n w'><b>" +
        money(r.total_sheet) + "</b></td><td class='w'>" + (r.math_ok ? "OK" : "") + "</td></tr>";
      // the rows under the total: subtotal, markups, alternates, grand total
      for (const x of r.after || []) {
        h += "<tr class='" + (x.ok ? "grn" : "red") + "'><td class='n w'>" + x.page + "</td><td>" + esc(x.no) + "</td><td>" +
          esc(x.label) + (x.note && !x.ok ? "<div class='ph'>" + esc(x.note) + "</div>" : "") +
          "</td><td class='w'></td><td class='w'></td><td></td><td class='n'>" + money(x.amount_pdf) + "</td><td class='n w'>" +
          money(x.amount_calc) + "</td><td class='n w'>" + money(x.amount_sheet) + "</td><td class='w'>" +
          (x.ok ? "OK" : "<b>Check</b>") + "</td></tr>";
      }
      h += "</table>";
      body.innerHTML = "<div class='scroll'>" + h + "</div>";
    }
    top.querySelector("[data-a=go]").onclick = () => fill();
    // Linked Excel: the filled bid form remembers its spreadsheet and pages.
    // Where the browser can keep a file (desktop Chrome, Edge) one tap
    // reads it again; on iPhone and iPad the Files picker opens (a page
    // can't watch or re-read a file there) and the rest is automatic.
    function showLinked(l) {
      linked = l;
      linkedBtn.style.display = l && l.sheet ? "" : "none";
      if (l && l.sheet) {
        linkedBtn.title = "Linked to " + l.sheet;
        if (!files.sheet) fn.textContent = "Linked to " + l.sheet;
        if (!pg.value.trim() && l.pages && l.pages.length) pg.value = st.formPages = ranges(l.pages);
      }
    }
    linkedBtn.onclick = async () => {
      if (!linked) return;
      if (linked.pages && linked.pages.length) pg.value = st.formPages = ranges(linked.pages);
      const f = (await kept(linked.sheet)) || (await pickSheet());
      if (!f) return;
      if (f.name !== linked.sheet) say("Note: this bid form was linked to " + linked.sheet + "; filling from " + f.name + ".");
      files.sheet = f; fn.textContent = f.name;
      const r = await fill("Filling from the linked spreadsheet " + f.name + "…");
      if (r && r.kept !== false) say((r.math_ok ? "Updated from " + f.name + ": " + (r.final_words || "total") + " " + money(r.final_total != null ? r.final_total : r.total_pdf) + ", math checked." :
        "Updated from " + f.name + " - " + r.problems.length + " thing(s) to check (red lines).") + " Save Job keeps it.", !r.math_ok);
    };
    async function pickSheet() {
      if (window.showOpenFilePicker) {
        try {
          const [h] = await window.showOpenFilePicker({ types: [{ description: "Spreadsheet",
            accept: { "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx", ".xlsm"], "text/csv": [".csv"] } }] });
          await keep(h);
          return fromFile(await h.getFile());
        } catch (e) { if (e && e.name === "AbortError") return null; }
      }
      const [f] = await pickFile("sheet", false, SHEETS);
      return f || null;
    }
    async function fromFile(file) {
      return { name: file.name, path: "/job/sheet-0-" + file.name.replace(/[^\w.\- ]/g, "_"),
               bytes: new Uint8Array(await file.arrayBuffer()) };
    }
    function db() {
      return new Promise((res, rej) => {
        const q = indexedDB.open("qs-linked-sheets", 1);
        q.onupgradeneeded = () => q.result.createObjectStore("h");
        q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error);
      });
    }
    async function keep(h) {
      try { const d = await db(); d.transaction("h", "readwrite").objectStore("h").put(h, h.name); } catch (e) { /* not kept */ }
    }
    async function kept(name) {
      try {
        const d = await db();
        const h = await new Promise((res) => { const q = d.transaction("h").objectStore("h").get(name);
          q.onsuccess = () => res(q.result); q.onerror = () => res(null); });
        if (!h || !h.getFile) return null;
        if ((await h.queryPermission({ mode: "read" })) !== "granted" &&
            (await h.requestPermission({ mode: "read" })) !== "granted") return null;
        return fromFile(await h.getFile());
      } catch (e) { return null; }
    }
    call("bidform_link_get", {}).then((r) => showLinked(r.link)).catch(() => null);
    top.querySelector("[data-a=own]").onclick = () => run(async () => {
      if (!pg.value.trim()) { busy = false; await find(); busy = true; }
      if (!pg.value.trim()) return null;
      const out = "/job/bid-form-pages.pdf";
      const r = await call("bidform_extract", { out, pages: pg.value.trim() });
      download(await window.QSPy.readFile(out), jobName() + " - Bid Form.pdf");
      say("Saved page(s) " + ranges(r.pages) + " as their own file.");
      return r;
    });
    body.innerHTML = "<p>Open the bid form PDF (or the whole spec book) in QuantiSheet, pick the completed spreadsheet, then " +
      "Fill &amp; Check. The unit prices and extended amounts go on the form - into its own boxes, or new ones in the blank " +
      "cells of a scanned form - and the form does its own math: each extended amount is quantity x unit price and the total " +
      "adds them up. Then every line is checked against the spreadsheet. Both files stay on this device.</p>";
    return { find };
  }

  function ranges(pages) {
    const out = [];
    for (const p of pages) {
      const last = out[out.length - 1];
      if (last && p === last[1] + 1) last[1] = p; else out.push([p, p]);
    }
    return out.map(([a, b]) => (a === b ? "" + a : a + "-" + b)).join(", ");
  }

  const TABS = [["spec", "Spec Checklist", specTab], ["level", "Leveling Board", levelTab],
                ["rev", "Revisions", revTab], ["prebid", "Pre-bid", prebidTab], ["cov", "Coverage", coverageTab],
                ["form", "Bid Form from Excel", formTab]];

  function showTab(t) {
    tab = t;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.classList.toggle("on", b.dataset.t === t);
    const body = box.querySelector(".body"), top = box.querySelector(".top");
    body.innerHTML = ""; top.innerHTML = ""; say("");
    const fn = TABS.find((x) => x[0] === t)[2];
    return fn(body, top);
  }

  function open(t) {
    if (!window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open a PDF first.");
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsBid";
    box.innerHTML = "<div class='box'><div class='tabs'>" + TABS.map((x) => "<button data-t='" + x[0] + "'>" + x[1] + "</button>").join("") +
      "<button class='x'>Close</button></div><div class='top'></div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = () => { box.remove(); box = null; };
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.onclick = () => showTab(b.dataset.t);
    return showTab(t || tab);
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    // after Estimate's own button (web-estimate.js) is in place
    for (let i = 0; i < 50 && !document.getElementById("qsWebEstimate"); i++) {
      await new Promise((r) => setTimeout(r, 100));
    }
    const est = document.getElementById("qsWebEstimate");
    if (est) {
      const b = est.cloneNode(false);
      b.id = "qsWebBid"; b.textContent = "Bid Tools";
      b.title = "Spec checklist, leveling board, revisions, pre-bid check and bid form from Excel for this job";
      b.addEventListener("click", () => open());
      est.after(b);
    }
    const est2 = document.getElementById("qsWebEstimate2");
    if (est2) {
      const b2 = est2.cloneNode(false);
      b2.id = "qsWebBid2"; b2.textContent = "Bid Tools";
      b2.addEventListener("click", () => open());
      est2.after(b2);
    }
    const s = document.createElement("style");
    s.textContent = "@media (max-width: 1199px){#qsWebBid{display:none!important}}";
    document.head.appendChild(s);
  }

  window.QSBid = { open, showTab };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 50), 0)).catch((e) => console.error("bid tools:", e));
  });
})();
