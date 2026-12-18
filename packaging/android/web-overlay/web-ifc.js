// QuantiSheet on the web - 3D Model (Dec 12): the
// desktop's 3D Model Quantities and Check Model Clashes (app/ifcmodel.py,
// app/ifcgeom.py, app/ifcclash.py through app/webapi_ifc.py and
// web-py.js) on a computer, an iPad, an iPhone or an Android phone. The IFC
// model is read on this device and never uploaded.
//
//   Quantities          the model's elements by kind, type and storey with
//                       their lengths, areas and volumes (from the model's
//                       quantity sets, or worked out from its shapes);
//                       ticked rows onto the open job's estimate; CSV
//   Model vs Drawings   the model beside the open job's 2D takeoff
//   Clashes             model A against model B (or itself): hard clashes
//                       and clearance; CSV and BCF (model coordination programs
//                       Build, BIM)
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf", MODEL = "/job/model.ifc";
  let box = null, busy = false, cur = null, ticks = new Set(), modelName = "";
  const clash = { a: null, b: null, cats_a: [], cats_b: [], rows: [] };

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function num(v) { const n = Number(v || 0); return n ? n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : ""; }
  function key(r) { return JSON.stringify(r.key); }

  function css() {
    if (document.getElementById("qsIfcCss")) return;
    const s = document.createElement("style");
    s.id = "qsIfcCss";
    s.textContent =
      "#qsIfc{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsIfc .box{background:#f6f7f8;border-radius:14px;width:min(1100px,97vw);height:min(820px,94vh);display:flex;flex-direction:column;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsIfc .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 8px;background:#fff}" +
      "#qsIfc .hd .ttl{margin-right:auto;min-width:0}#qsIfc .hd b{font-size:19px}" +
      "#qsIfc .hd .bk{color:#5f6470;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
      "#qsIfc .tabs{display:flex;gap:4px;padding:0 18px;background:#fff;border-bottom:1px solid #e5e7eb}" +
      "#qsIfc .tabs button{border:none;border-bottom:3px solid transparent;border-radius:0;background:none;height:38px}" +
      "#qsIfc .tabs button.on{border-bottom-color:#0e6a60;color:#0e6a60}" +
      "#qsIfc button{height:34px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;" +
      "font:600 13px system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer}" +
      "#qsIfc button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}#qsIfc button:disabled{opacity:.45;cursor:default}" +
      "#qsIfc .top{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:10px 18px}" +
      "#qsIfc select,#qsIfc input[type=number]{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 8px;font:14px system-ui,sans-serif;background:#fff}" +
      "#qsIfc input[type=number]{width:80px}" +
      "#qsIfc .msg{padding:0 18px 8px;color:#5f6470;font-size:13px;min-height:18px}#qsIfc .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsIfc .intro{padding:0 18px 8px;font-size:13px}#qsIfc .intro .red{color:#b3261e}" +
      "#qsIfc .body{flex:1;overflow:auto;padding:0 18px 18px;-webkit-overflow-scrolling:touch}" +
      "#qsIfc table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e5e7eb;border-radius:10px;font-size:13px}" +
      "#qsIfc th,#qsIfc td{padding:7px 8px;border-bottom:1px solid #eef0f2;text-align:left;vertical-align:top}" +
      "#qsIfc th{position:sticky;top:0;background:#fafbfc;font-weight:700;z-index:1}" +
      "#qsIfc td.n,#qsIfc th.n{text-align:right;white-space:nowrap}#qsIfc tr.chk td{color:#b3261e}" +
      "#qsIfc td.from{color:#5f6470;white-space:nowrap}" +
      "#qsIfc .cats{display:flex;gap:16px;flex-wrap:wrap;padding:0 18px 8px}#qsIfc .cats fieldset{flex:1;min-width:240px;border:1px solid #e5e7eb;border-radius:10px;background:#fff;max-height:150px;overflow:auto}" +
      "#qsIfc .cats legend{font-weight:700;padding:0 4px}#qsIfc .cats label{display:inline-block;margin:2px 12px 2px 0;white-space:nowrap}" +
      "#qsIfc .ld{font-size:13px;color:#5f6470}" +
      "@media (max-width: 700px){#qsIfc .box{width:100vw;height:100vh;border-radius:0}#qsIfc .hd,#qsIfc .top,#qsIfc .msg,#qsIfc .intro,#qsIfc .body,#qsIfc .cats{padding-left:12px;padding-right:12px}" +
      "#qsIfc .top{flex-wrap:nowrap;overflow-x:auto}#qsIfc .top>*{flex:none}#qsIfc .hide-phone{display:none}}" +
      "@media (pointer: coarse){#qsIfc button,#qsIfc select{min-height:44px;font-size:15px}#qsIfc input[type=checkbox]{width:22px;height:22px}}" +
      "html body.qsTablet #qsWeb3D{display:none!important}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWeb3D{display:none!important}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    const btns = box ? Array.from(box.querySelectorAll(".top button")) : [];
    btns.forEach((b) => { b.dataset.was = b.disabled ? "1" : ""; b.disabled = true; });
    try { return await fn(); } catch (e) {
      console.error("3d model:", e, e && e.trace);
      say("That didn't work: " + (e && e.message), true);
      return null;
    } finally {
      busy = false;
      btns.forEach((b) => { b.disabled = b.dataset.was === "1"; });
      enable();
    }
  }

  function pickFile() {
    return new Promise((res) => {
      const inp = document.createElement("input");
      inp.type = "file";
      // iPhones grey out an unknown extension: take any file there, the
      // engine says plainly when it isn't a model
      if (!/iPhone|iPad|iPod/.test(navigator.userAgent)) inp.accept = ".ifc,.ifczip,.zip";
      inp.style.display = "none";
      inp.addEventListener("change", () => { res(inp.files && inp.files[0]); inp.remove(); });
      document.body.appendChild(inp);
      inp.click();
    });
  }

  async function engine() {
    await window.QSPy.ready(say);
  }

  async function writeFile(path, file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    return { [path]: bytes };
  }

  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  function hasJob() { const a = window.PDFViewerApplication; return !!(a && a.pdfDocument); }

  async function jobBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open the drawing whose estimate these go in first.");
    return window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
  }

  function base() { return (modelName || "model").replace(/\.(ifc|ifczip|zip)$/i, ""); }

  // ---------------------------------------------------------- quantities
  function intro(info, n) {
    const shape = info.from_shape || 0, none = info.count_only || 0, approx = info.approx || 0;
    return "<b>" + esc(cur.name) + "</b> - " + esc(info.schema || "IFC") + ", lengths in " + esc(info.units) + ". " +
      info.elements + " elements in " + n + " groups; " + info.with_qty + " carry quantity sets" +
      (shape ? ", " + shape + " worked out from their shapes" : "") + "." +
      (approx ? " " + approx + " are cut solids taken whole (marked approx): check those." : "") +
      (none ? " <span class='red'>" + none + " have neither a quantity set nor a shape this can read (curved surfaces), so only their count is known.</span>" : "");
  }

  function shown() {
    const st = box.querySelector("[data-k=storey]").value;
    return cur ? cur.rows.filter((r) => !st || r.storey === st) : [];
  }

  function drawQty() {
    const body = box.querySelector(".body");
    if (!cur) {
      body.innerHTML = "<p class='ld'>Open an IFC model (.ifc or .ifczip): the open building-model format most design programs export. " +
        "BIM's own .rvt files can't be read by anything but the Model Cloud's software: export IFC from BIM (File > Export > IFC).</p>";
      return;
    }
    const rows = shown();
    let h = "<table><thead><tr><th><input type='checkbox' data-k='all' checked title='Tick all'></th><th>Category</th><th>Type</th>" +
      "<th class='hide-phone'>Storey</th><th class='n'>Count</th><th class='n'>Length (LF)</th><th class='n'>Area (SF)</th>" +
      "<th class='n'>Volume (CY)</th><th class='hide-phone'>From</th></tr></thead><tbody>";
    for (const r of rows) {
      h += "<tr title='" + esc((r.names || []).join(", ")) + "'><td><input type='checkbox' data-key='" + esc(key(r)) + "'" +
        (ticks.has(key(r)) ? " checked" : "") + "></td><td>" + esc(r.category) + "</td><td>" + esc(r.type) + "</td><td class='hide-phone'>" +
        esc(r.storey) + "</td><td class='n'>" + r.count + "</td><td class='n'>" + num(r.length) + "</td><td class='n'>" + num(r.area) +
        "</td><td class='n'>" + num(r.volume) + "</td><td class='from hide-phone'>" + esc(r.from) + "</td></tr>";
    }
    body.innerHTML = h + "</tbody></table>";
    body.querySelectorAll("input[data-key]").forEach((c) => {
      c.onchange = () => { if (c.checked) ticks.add(c.dataset.key); else ticks.delete(c.dataset.key); };
    });
    const all = body.querySelector("[data-k=all]");
    all.checked = rows.every((r) => ticks.has(key(r)));
    all.onchange = () => { for (const r of rows) { if (all.checked) ticks.add(key(r)); else ticks.delete(key(r)); } drawQty(); };
  }

  async function openModel() {
    const f = await pickFile();
    if (!f) return null;
    return run(async () => {
      say("Reading " + f.name + "… a big model can take a minute.");
      await engine();
      const files = await writeFile(MODEL, f);
      await new Promise((r) => setTimeout(r, 30));
      const got = await window.QSPy.call("ifc_read", { model: MODEL }, files);
      modelName = f.name;
      cur = got;
      ticks = new Set(got.rows.map(key));
      const sel = box.querySelector("[data-k=storey]");
      sel.innerHTML = "<option value=''>All storeys</option>" + got.storeys.map((s) => "<option>" + esc(s) + "</option>").join("");
      box.querySelector(".bk").textContent = f.name;
      box.querySelector(".intro").innerHTML = intro(got.info, got.rows.length);
      show("qty");
      say("Tick the rows and choose Add Ticked to Estimate. Hold a finger or the mouse on a row for its element names.");
      return got;
    });
  }

  function addTicked() {
    return run(async () => {
      if (!hasJob()) return say("Open the drawing whose estimate these go in first (the estimate is kept in its PDF).", true);
      const keys = cur.rows.filter((r) => ticks.has(key(r))).map((r) => r.key);
      if (!keys.length) return say("Tick a row first.", true);
      say("Adding to the estimate…");
      const bytes = await jobBytes();
      const got = await window.QSPy.call("ifc_add", { path: JOB, out: NEXT, model: MODEL, keys }, { [JOB]: bytes });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      say("Added " + got.added + " line(s) and updated " + got.updated + " on the estimate: price them in Estimate. Save Job keeps them.");
      return got;
    });
  }

  function exportCsv() {
    return run(async () => {
      const out = "/job/model-quantities.csv";
      await window.QSPy.call("ifc_csv", { model: MODEL, out, storey: box.querySelector("[data-k=storey]").value || null });
      download(await window.QSPy.readFile(out), base() + " - quantities.csv", "text/csv");
      say("Saved " + base() + " - quantities.csv.");
    });
  }

  // --------------------------------------------------- model vs drawings
  function compare() {
    return run(async () => {
      if (!hasJob()) return say("Open the drawing with the 2D takeoff first.", true);
      say("Comparing with the drawing's takeoff…");
      const bytes = await jobBytes();
      const got = await window.QSPy.call("ifc_compare", { path: JOB, model: MODEL }, { [JOB]: bytes });
      show("cmp");
      const body = box.querySelector(".body");
      const word = { match: "OK", check: "Check - over 10% apart", "model only": "Not taken off on the drawings", "drawings only": "Not in the model" };
      let h = "<table><thead><tr><th>Category</th><th>Unit</th><th class='n'>Model</th><th class='n'>Drawings</th><th class='n'>Diff.</th>" +
        "<th>Check</th><th class='hide-phone'>Takeoff groups</th></tr></thead><tbody>";
      for (const c of got.rows) {
        h += "<tr class='" + (c.status === "check" ? "chk" : "") + "'><td>" + esc(c.category) + "</td><td>" + esc(String(c.unit).toUpperCase()) +
          "</td><td class='n'>" + num(c.model) + "</td><td class='n'>" + num(c.drawings) + "</td><td class='n'>" +
          (c.diff_pct == null ? "" : (Number(c.diff_pct) > 0 ? "+" : "") + Math.round(Number(c.diff_pct)) + "%") + "</td><td>" + word[c.status] +
          "</td><td class='hide-phone'>" + esc((c.groups || []).join(", ")) + "</td></tr>";
      }
      body.innerHTML = got.rows.length ? h + "</tbody></table>" : "<p class='ld'>Nothing on the drawing's takeoff matches the model's kinds by name.</p>";
      const n = got.rows.filter((c) => c.status === "check").length;
      say(got.rows.length + " line(s) compared; " + n + " over 10% apart. Takeoff groups are matched by their names (walls, slab, doors…) and unit.");
      return got;
    });
  }

  // ---------------------------------------------------------- clashes
  function catBoxes(which, cats, pick) {
    return cats.map((c) => "<label><input type='checkbox' data-" + which + "='" + esc(c) + "'" + (pick(c) ? " checked" : "") + "> " + esc(c) + "</label>").join("");
  }

  const DEF_A = ["Beams", "Columns", "Framing members", "Walls", "Slabs and floors", "Footings", "Roofs", "Stairs"];
  const DEF_B = ["Duct", "Pipe", "Pipe and duct", "Light fixtures", "Fixtures and terminals", "Plumbing fixtures"];

  function drawClash() {
    const body = box.querySelector(".body");
    const d = (m) => m ? esc(m.name) + " - " + m.elements + " elements" + (m.skipped ? " (" + m.skipped + " with shapes not read)" : "") : "(none)";
    const same = !clash.b;
    const useA = clash.cats_a.some((c) => DEF_A.includes(c)) && same ? (c) => DEF_A.includes(c) : () => true;
    const useB = clash.cats_b.some((c) => DEF_B.includes(c)) && same ? (c) => DEF_B.includes(c) : () => true;
    let h = "<p class='ld'>Model A: <b>" + d(clash.a) + "</b><br>Model B: <b>" + (same ? "Same as A" : d(clash.b)) + "</b></p>";
    if (clash.a) {
      h += "<div class='cats' style='padding:0'><fieldset><legend>Check these in A</legend>" + catBoxes("a", clash.cats_a, useA) +
        "</fieldset><fieldset><legend>against these in B</legend>" + catBoxes("b", clash.cats_b, useB) + "</fieldset></div>";
    } else {
      h += "<p class='ld'>Open the structure or architecture model as A and a trade's model as B, or one model for both. " +
        "Elements that only touch, and doors in their walls, aren't clashes.</p>";
    }
    if (clash.rows.length) {
      h += "<table style='margin-top:10px'><thead><tr><th class='n'>#</th><th>Kind</th><th class='hide-phone'>Storey</th><th>Element A</th><th>Element B</th>" +
        "<th class='n'>Where (X, Y, Z ft)</th></tr></thead><tbody>";
      for (const r of clash.rows) {
        h += "<tr><td class='n'>" + r.n + "</td><td>" + esc(r.kind) + (r.kind === "hard" ? "" : " (" + r.gap_in + " in)") + "</td><td class='hide-phone'>" +
          esc(r.storey) + "</td><td>" + esc(r.a) + (r.a_name && r.a.indexOf(r.a_name) < 0 ? "<div class='ld'>" + esc(r.a_name) + "</div>" : "") + "</td><td>" + esc(r.b) +
          (r.b_name && r.b.indexOf(r.b_name) < 0 ? "<div class='ld'>" + esc(r.b_name) + "</div>" : "") + "</td><td class='n'>" + r.point.map((c) => c.toFixed(1)).join(", ") + "</td></tr>";
      }
      h += "</tbody></table>";
    }
    body.innerHTML = h;
  }

  function loadClash(which, same) {
    return (async () => {
      let files = {}, model = null;
      if (!same) {
        const f = await pickFile();
        if (!f) return null;
        model = "/job/clash-" + which + ".ifc";
        files = await writeFile(model, f);
        files.name = f.name;
      }
      return run(async () => {
        say(same ? "" : "Reading the model… a big model can take a minute.");
        await engine();
        const name = files.name || null;
        delete files.name;
        const got = await window.QSPy.call("clash_load", { which, model, name }, files);
        Object.assign(clash, { a: got.a, b: got.b, cats_a: got.cats_a, cats_b: got.cats_b, rows: [] });
        show("clash");
        say(clash.a ? "Tick what to check against what, then Find Clashes." : "Open model A.");
        return got;
      });
    })();
  }

  function findClashes() {
    return run(async () => {
      const cats = (w) => Array.from(box.querySelectorAll("input[data-" + w + "]")).filter((c) => c.checked).map((c) => c.getAttribute("data-" + w));
      say("Checking… a big model can take a few minutes.");
      await new Promise((r) => setTimeout(r, 30));
      const got = await window.QSPy.call("clash_run", {
        cats_a: cats("a"), cats_b: cats("b"),
        tolerance_in: Number(box.querySelector("[data-k=tol]").value || 0),
        clearance_in: Number(box.querySelector("[data-k=clear]").value || 0)
      });
      const keepA = cats("a"), keepB = cats("b");
      clash.rows = got.rows;
      drawClash();
      box.querySelectorAll("input[data-a]").forEach((c) => { c.checked = keepA.includes(c.getAttribute("data-a")); });
      box.querySelectorAll("input[data-b]").forEach((c) => { c.checked = keepB.includes(c.getAttribute("data-b")); });
      const more = got.rows.length - got.hard;
      say(got.hard + " hard clash(es)" + (more ? " and " + more + " within the clearance" : "") + "." +
        (got.summary.length ? "  " + got.summary.slice(0, 6).map((s) => s[0] + " / " + s[1] + ": " + (s[2] + s[3])).join("; ") : ""));
      return got;
    });
  }

  function exportClash(kind) {
    return run(async () => {
      const out = "/job/clashes." + (kind === "bcf" ? "bcfzip" : "csv");
      await window.QSPy.call(kind === "bcf" ? "clash_bcf" : "clash_csv", { out });
      const name = (clash.a ? clash.a.name.replace(/\.(ifc|ifczip|zip)$/i, "") : "model") + " - clashes." + (kind === "bcf" ? "bcfzip" : "csv");
      download(await window.QSPy.readFile(out), name, kind === "bcf" ? "application/zip" : "text/csv");
      say("Saved " + name + (kind === "bcf" ? ": open it in Model Cloud and other BCF-reading coordination programs." : "."));
    });
  }

  // ------------------------------------------------------------- window
  let tab = "qty";

  function enable() {
    if (!box) return;
    const q = (k) => box.querySelector("[data-a=" + k + "]");
    const has = !!cur;
    for (const k of ["add", "csv", "cmp"]) if (q(k)) q(k).disabled = !has;
    if (q("find")) q("find").disabled = !clash.a;
    for (const k of ["ccsv", "bcf"]) if (q(k)) q(k).disabled = !clash.rows.length;
  }

  function show(which) {
    tab = which;
    box.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === (which === "cmp" ? "qty" : which)));
    const top = box.querySelector(".top");
    if (which === "clash") {
      top.innerHTML = "<button class='main' data-a='find'>Find Clashes</button><button data-a='ma'>Open Model A…</button>" +
        "<button data-a='mb'>Open Model B…</button><button data-a='same'>B Same as A</button>" +
        "<label class='ld'>Tolerance <input type='number' data-k='tol' min='0' step='0.25' value='0.5'> in</label>" +
        "<label class='ld'>Clearance <input type='number' data-k='clear' min='0' step='1' value='0'> in</label>" +
        "<button data-a='ccsv'>Export CSV</button><button data-a='bcf'>Export BCF</button>";
      top.querySelector("[data-a=find]").onclick = findClashes;
      top.querySelector("[data-a=ma]").onclick = () => loadClash("a", false);
      top.querySelector("[data-a=mb]").onclick = () => loadClash("b", false);
      top.querySelector("[data-a=same]").onclick = () => clash.a && loadClash("b", true);
      top.querySelector("[data-a=ccsv]").onclick = () => exportClash("csv");
      top.querySelector("[data-a=bcf]").onclick = () => exportClash("bcf");
      box.querySelector(".intro").style.display = "none";
      drawClash();
    } else {
      const st = box.querySelector("[data-k=storey]");
      const keep = st ? st.value : "";
      top.innerHTML = "<button class='main' data-a='open'>Open Model…</button><select data-k='storey' title='Storey'><option value=''>All storeys</option></select>" +
        "<button data-a='add'>Add Ticked to Estimate</button><button data-a='cmp'>Compare with Drawings</button><button data-a='csv'>Export CSV</button>";
      if (cur) top.querySelector("[data-k=storey]").innerHTML += cur.storeys.map((s) => "<option" + (s === keep ? " selected" : "") + ">" + esc(s) + "</option>").join("");
      top.querySelector("[data-a=open]").onclick = openModel;
      top.querySelector("[data-a=add]").onclick = addTicked;
      top.querySelector("[data-a=cmp]").onclick = compare;
      top.querySelector("[data-a=csv]").onclick = exportCsv;
      top.querySelector("[data-k=storey]").onchange = () => drawQty();
      box.querySelector(".intro").style.display = "";
      if (which === "qty") drawQty();
    }
    enable();
  }

  function open(which) {
    css();
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsIfc";
    box.innerHTML = "<div class='box'><div class='hd'><div class='ttl'><b>3D Model</b><div class='bk'>" + esc(modelName || "IFC building model") +
      "</div></div><button class='x'>Close</button></div><div class='tabs'><button data-t='qty'>Quantities</button>" +
      "<button data-t='clash'>Clashes</button></div><div class='top'></div><div class='intro'></div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = close;
    box.querySelectorAll(".tabs button").forEach((b) => { b.onclick = () => show(b.dataset.t); });
    if (cur) box.querySelector(".intro").innerHTML = intro(cur.info, cur.rows.length);
    show(which === "clash" ? "clash" : "qty");
    return box;
  }

  function close() { if (box) { box.remove(); box = null; } }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    const tip = "3D Model: quantities from an IFC building model onto the estimate, the model beside the drawings, and clashes between models";
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebRfi") || (i > 30 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWeb3D")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWeb3D"; b.textContent = "3D Model"; b.title = tip;
      b.dataset.qsShort = "3D Model";
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu (the iPad; on a computer too)
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qs3DMenuBtn")) {
      const mk = (id, text, fn) => {
        const m = document.createElement("button");
        m.id = id; m.type = "button"; m.className = "toolbarButton labeled";
        m.innerHTML = "<span>" + text + "</span>";
        m.title = tip;
        m.addEventListener("click", () => {
          const a = window.PDFViewerApplication;
          if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
          fn();
        });
        return m;
      };
      const q = mk("qs3DMenuBtn", "3D Model Quantities (IFC)", () => open("qty"));
      const c = mk("qsClashMenuBtn", "Check Model Clashes (IFC)", () => open("clash"));
      const after = document.getElementById("qsRfiListBtn") || document.getElementById("qsBidPrepMenu") || document.getElementById("secondaryPrint");
      if (after && sec.contains(after)) { after.after(q); q.after(c); } else { sec.insertBefore(c, sec.firstChild); sec.insertBefore(q, c); }
    }
  }

  window.QSIfc = { open, close, openModel, addTicked, compare, findClashes, loadClash, exportClash, state: () => ({ cur, clash, tab }) };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 120), 0)).catch((e) => console.error("3d model:", e));
  });
})();
