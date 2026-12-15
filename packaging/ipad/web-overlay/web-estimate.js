// QuantiSheet on the web - Estimate (web stage W3). The desktop's own
// estimate (app/webapi.py through web-py.js), on this job, in this
// browser: every priced item with the same numbers the desktop shows,
// a unit cost and cost code per takeoff group (kept inside the job, as
// the desktop keeps them), and the desktop's exports - the estimate and
// assembly workbooks and the proposal PDF. (Civil Estimating export is desktop only:
// the browser's PDF library read some civil quantities differently.)
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  let box = null, busy = false, cur = JOB;  // cur: the engine's latest copy of the job

  function W() { return window.QSWeb || {}; }
  function money(v) {
    const n = Number(v || 0);
    return (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString(undefined,
      { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function qty(v) {
    const n = Number(v || 0);
    return n.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsEst{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsEst .box{background:#fff;border-radius:8px;width:min(1000px,96vw);max-height:92vh;display:flex;" +
      "flex-direction:column;font:14px system-ui,sans-serif;color:#1d2b29}" +
      "#qsEst .head{display:flex;align-items:baseline;gap:10px;padding:12px 14px 4px}" +
      "#qsEst .head b{font-size:17px}#qsEst .tot{margin-left:auto;font:700 17px system-ui,sans-serif;color:#0e6a60}" +
      "#qsEst .msg{padding:0 14px 6px;color:#4d5f5c;font-size:13px;min-height:18px}" +
      "#qsEst .wrap{overflow:auto;padding:0 14px}" +
      "#qsEst table{border-collapse:collapse;width:100%;font-size:13px}" +
      "#qsEst th,#qsEst td{border-bottom:1px solid #e1e8e6;padding:5px 6px;text-align:left;white-space:nowrap}" +
      "#qsEst td.n,#qsEst th.n{text-align:right}#qsEst td.d{white-space:normal;min-width:180px}" +
      "#qsEst input{width:86px;height:26px;font:13px system-ui,sans-serif;text-align:right}" +
      "#qsEst input.code{width:80px;text-align:left}" +
      "#qsEst .bar{display:flex;flex-wrap:wrap;gap:6px;padding:10px 14px;border-top:1px solid #d5dedc}" +
      "#qsEst .bar button{height:32px;padding:0 12px;border:1px solid #0e6a60;border-radius:4px;background:#fff;" +
      "color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsEst .bar button:disabled{opacity:.5;cursor:default}" +
      "#qsEst .bar select{height:32px;border:1px solid #0e6a60;border-radius:4px;color:#0e6a60;font:600 13px system-ui,sans-serif;background:#fff}" +
      "#qsEst .bar .go{background:#0e6a60;color:#fff}" +
      "#qsEst .prob{color:#b3261e;font-size:12px}" +
      "#qsEst .bid{font-size:13px;color:#4d5f5c;margin-left:6px}" +
      "#qsEst .add{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:8px 14px 0}" +
      "#qsEst .add input.desc{width:220px;text-align:left}#qsEst .add input.unit{width:54px;text-align:left}" +
      "#qsEst .add select{height:28px;font:13px system-ui,sans-serif}" +
      "#qsEst .sbar{display:flex;gap:6px;padding:0 0 10px}" +
      "#qsEst .add button,#qsEst .sbar button,#qsEst .x{height:28px;padding:0 10px;border:1px solid #0e6a60;border-radius:4px;" +
      "background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsEst .x{height:22px;padding:0 6px;margin-left:6px;border-color:#b3261e;color:#b3261e}" +
      "#qsEst .set{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px 14px;padding:6px 0 10px}" +
      "#qsEst .set label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#4d5f5c}" +
      "#qsEst .set input{width:auto;text-align:left}#qsEst .set textarea{min-height:60px;font:13px system-ui,sans-serif}" +
      "#qsEst .set .wide{grid-column:1/-1}";
    document.head.appendChild(s);
  }

  function say(t) {
    const m = box && box.querySelector(".msg");
    if (m) m.textContent = t || "";
  }

  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  function base() {
    return ((W().name && W().name()) || "job.pdf").replace(/\.pdf$/i, "");
  }

  // the job as it stands (edits written in, the takeoff inside), into
  // the engine's files
  async function putJob() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    const got = window.QSJobs ? await window.QSJobs.jobBytes(app)
      : { bytes: await app.pdfDocument.saveDocument() };
    return got.bytes;
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    for (const b of box.querySelectorAll(".bar button")) b.disabled = true;
    try {
      return await fn();
    } catch (e) {
      console.error("estimate:", e, e && e.trace);
      say("That didn't work: " + (e && e.message));
      return null;
    } finally {
      busy = false;
      for (const b of box.querySelectorAll(".bar button")) b.disabled = false;
    }
  }

  async function refresh() {
    return run(async () => {
      await window.QSPy.ready(say);
      say("Working the estimate out…");
      const bytes = await putJob();
      const est = await window.QSPy.call("estimate", { path: JOB }, { [JOB]: bytes });
      cur = JOB;
      fill(est);
      bidTotal();
      say(est.items.length || (est.groups || []).length ?
        "Same code and numbers as QuantiSheet on a PC. Type a unit cost to price a takeoff item."
        : "Nothing to price yet: take something off first.");
      return est;
    });
  }

  // the bid with overhead, profit and tax on (the desktop's proposal
  // pricing), next to the direct cost
  async function bidTotal() {
    try {
      const p = await window.QSPy.call("proposal", { path: cur });
      const el = box && box.querySelector(".bid");
      if (el) {
        const s = p.settings || {};
        el.textContent = "Bid with " + Number(s.overhead || 0) + "% overhead, " + Number(s.profit || 0) +
          "% profit: " + money(p.total);
      }
    } catch (e) { console.error("estimate:", e); }
  }

  function fill(est) {
    box.querySelector(".tot").textContent = money(est.total);
    const tb = box.querySelector("tbody");
    if (!tb) return;  // Markups & Proposal is showing
    tb.innerHTML = "";
    // takeoff groups with no price yet: a row to type the unit cost in
    const priced = new Set(est.items.filter((i) => Array.isArray(i.group)).map((i) => JSON.stringify(i.group)));
    const rows = est.items.slice();
    for (const g of est.groups || []) {
      const key = [g.name, g.type, g.unit];
      if (priced.has(JSON.stringify(key))) continue;
      rows.push({ kind: "takeoff", group: key, desc: g.name, qty: g.quantity, unit: g.unit,
                  unit_cost: g.unit_cost, total: 0, code: g.code, problem: "" });
    }
    for (const it of rows) {
      const tr = document.createElement("tr");
      const td = (t, cls) => { const c = document.createElement("td"); c.textContent = t; if (cls) c.className = cls; return c; };
      const desc = td(it.desc, "d");
      if (it.problem) {
        const p = document.createElement("div");
        p.className = "prob";
        p.textContent = it.problem;
        desc.appendChild(p);
      }
      const ucCell = document.createElement("td");
      ucCell.className = "n";
      const codeCell = document.createElement("td");
      if (it.kind === "takeoff" && Array.isArray(it.group)) {
        const inp = document.createElement("input");
        inp.type = "number"; inp.step = "0.01"; inp.min = "0";
        inp.value = Number(it.unit_cost || 0) ? String(Number(it.unit_cost)) : "";
        inp.placeholder = "0.00";
        inp.title = "Unit cost of " + it.desc + " per " + it.unit;
        inp.dataset.k = JSON.stringify(it.group);
        inp.addEventListener("change", () => setPrice(it.group, { unit_cost: inp.value || "0" }));
        ucCell.appendChild(inp);
        const code = document.createElement("input");
        code.className = "code"; code.value = it.code || ""; code.placeholder = "CSI code";
        code.addEventListener("change", () => setPrice(it.group, { code: code.value }));
        codeCell.appendChild(code);
      } else {
        ucCell.textContent = money(it.unit_cost);
        codeCell.textContent = it.code || "";
      }
      if (it.kind === "line" && it.id) {
        const x = document.createElement("button");
        x.className = "x"; x.type = "button"; x.textContent = "✕";
        x.title = "Delete this added line";
        x.addEventListener("click", () => change("line_delete", { ids: [it.id] }, "Line deleted."));
        desc.appendChild(x);
      }
      tr.append(codeCell, desc, td(it.kind), td(qty(it.qty), "n"), td(it.unit || ""), ucCell,
                td(money(it.total), "n"));
      tb.appendChild(tr);
    }
  }

  // a takeoff group's price into the job (the desktop's own set_price),
  // the page reloaded with it so Save Job keeps it
  async function setPrice(group, values) {
    return run(async () => {
      say("Saving the price into the job…");
      const bytes = await putJob();
      const [name, mtype, unit] = group;
      await window.QSPy.call("set_price", Object.assign({ path: JOB, out: NEXT, name, mtype, unit }, values),
                             { [JOB]: bytes });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      const est = await window.QSPy.call("estimate", { path: NEXT });
      cur = NEXT;
      fill(est);
      bidTotal();
      say("Price saved in the job. Save Job keeps it.");
      return est;
    });
  }

  // a change the engine writes into the job (an added line, a deleted
  // one, the markups), the page reloaded with it so Save Job keeps it
  async function change(call, args, done) {
    return run(async () => {
      say("Saving into the job…");
      const bytes = await putJob();
      await window.QSPy.call(call, Object.assign({ path: JOB, out: NEXT }, args), { [JOB]: bytes });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      const est = await window.QSPy.call("estimate", { path: NEXT });
      cur = NEXT;
      fill(est);
      say(done + " Save Job keeps it.");
      return est;
    }).then((r) => { if (r) bidTotal(); return r; });
  }

  function addLine() {
    const f = box.querySelector(".add");
    const v = (n) => f.querySelector("[name=" + n + "]").value.trim();
    const desc = v("desc");
    if (!desc) return say("Type what the line is for first.");
    const args = { desc, qty: v("qty") || "1", unit: v("unit") || "ls", code: v("code") };
    args[v("part")] = v("cost") || "0";
    return change("line_add", args, "Line added.").then((r) => {
      if (r) for (const n of ["desc", "cost", "code"]) f.querySelector("[name=" + n + "]").value = "";
      return r;
    });
  }

  // Markups & Proposal: the desktop's Create Proposal fields
  const SETTINGS = [["overhead", "Overhead %", "n"], ["profit", "Profit %", "n"], ["tax", "Sales tax %", "n"],
    ["valid_days", "Valid for (days)", "n"], ["number", "Proposal number"], ["date", "Date"],
    ["client", "Client"], ["attention", "Attention"], ["client_address", "Client address"],
    ["project", "Project"], ["project_address", "Project address"],
    ["scope", "Scope of work", "t"], ["inclusions", "Inclusions", "t"], ["exclusions", "Exclusions", "t"],
    ["qualifications", "Qualifications", "t"], ["terms", "Terms", "t"]];

  async function settings() {
    const got = await run(async () => {
      await window.QSPy.ready(say);
      const bytes = await putJob();
      return window.QSPy.call("proposal_get", { path: JOB }, { [JOB]: bytes });
    });
    if (!got) return;
    const wrap = box.querySelector(".wrap");
    wrap.dataset.view = "settings";
    const form = document.createElement("div");
    form.className = "set";
    for (const [k, label, kind] of SETTINGS) {
      const l = document.createElement("label");
      if (kind === "t") l.className = "wide";
      l.textContent = label;
      const inp = document.createElement(kind === "t" ? "textarea" : "input");
      if (kind === "n") { inp.type = "number"; inp.step = "0.1"; inp.min = "0"; }
      inp.name = k;
      const val = got.fields[k];
      inp.value = val === null || val === undefined ? "" : String(val);
      l.appendChild(inp);
      form.appendChild(l);
    }
    const bar = document.createElement("div");
    bar.className = "sbar";
    const save = document.createElement("button"); save.type = "button"; save.textContent = "Save";
    const back = document.createElement("button"); back.type = "button"; back.textContent = "Back to the estimate";
    bar.append(save, back);
    wrap.innerHTML = "";
    wrap.append(form, bar);
    box.querySelector(".add").hidden = true;
    say("Overhead, profit and tax go on the bid and the proposal, as on a PC.");
    back.addEventListener("click", showTable);
    save.addEventListener("click", async () => {
      const fields = {};
      for (const el of form.querySelectorAll("[name]")) fields[el.name] = el.value;
      const r = await change("proposal_set", { fields }, "Markups and proposal details saved.");
      if (r) showTable(true);
    });
  }

  // Estimating Link link (Dec 12): each takeoff item's Job Cost
  // phase and item, kept in the job; the rows for Job Cost as Excel, CSV or
  // copied; and Find Estimate Line - a QS ref back to the sheet
  async function jobcost(keepMsg) {
    const got = await run(async () => {
      await window.QSPy.ready(say);
      const bytes = await putJob();
      return window.QSPy.call("estlink", { path: JOB, by_sheet: true }, { [JOB]: bytes });
    });
    if (!got) return null;
    const wrap = box.querySelector(".wrap");
    wrap.dataset.view = "settings";
    box.querySelector(".add").hidden = true;
    const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
    let html = "<table><thead><tr><th>Takeoff item</th><th class='n'>Qty</th><th>Unit</th><th>Job Cost phase</th>" +
      "<th>Job Cost item</th><th>Description in Job Cost</th></tr></thead><tbody>";
    got.items.forEach((it, i) => {
      html += "<tr data-i='" + i + "'><td class='d'>" + esc(it.group) + "</td><td class='n'>" + qty(it.quantity) +
        "</td><td>" + esc(it.unit) + "</td><td><input class='code' name='phase' value='" + esc(it.phase) +
        "'></td><td><input class='code' name='item' value='" + esc(it.item) + "'></td><td><input name='desc' " +
        "style='width:180px;text-align:left' value='" + esc(it.desc) + "'></td></tr>";
    });
    html += "</tbody></table>";
    wrap.innerHTML = html;
    const bar = document.createElement("div");
    bar.className = "sbar";
    bar.style.flexWrap = "wrap";
    bar.style.paddingTop = "10px";
    const mk = (t) => { const b = document.createElement("button"); b.type = "button"; b.textContent = t; return b; };
    const save = mk("Save mapping in the job"), xl = mk("Download for Job Cost (Excel)"), csvb = mk("CSV"),
      copy = mk("Copy rows"), back = mk("Back to the estimate");
    const ref = document.createElement("input");
    ref.placeholder = "QS-xxxxxx from a Job Cost line"; ref.className = "code"; ref.style.width = "170px";
    const find = mk("Find estimate line");
    bar.append(save, xl, csvb, copy, ref, find, back);
    wrap.append(bar);
    if (!got.items.length) say("There's no takeoff in this job yet.");
    else if (keepMsg !== true) say(got.rows.length + " row(s) ready for Estimating Link" +
      (got.missing.length ? "; give " + got.missing.length + " item(s) a phase and item to include them." : "."));
    back.addEventListener("click", showTable);
    save.addEventListener("click", async () => {
      const maps = [...wrap.querySelectorAll("tr[data-i]")].map((tr) => ({
        group: got.items[Number(tr.dataset.i)].group,
        phase: tr.querySelector("[name=phase]").value, item: tr.querySelector("[name=item]").value,
        desc: tr.querySelector("[name=desc]").value }));
      const r = await change("estlink_map", { maps }, "Job Cost phases and items saved in the job.");
      if (r) jobcost(true);
    });
    const file = (ext) => run(async () => {
      const bytes = await putJob();
      const out = "/job/out-jobcost." + ext;
      const r = await window.QSPy.call("estlink_file", { path: JOB, out, by_sheet: true }, { [JOB]: bytes });
      download(await window.QSPy.readFile(out), base() + " - Estimating Link." + ext,
               ext === "csv" ? "text/csv" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
      say("Saved " + r.rows + " row(s)" + (r.missing.length ? "; not mapped yet: " + r.missing.slice(0, 5).join(", ") : "") + ".");
      return r;
    });
    xl.addEventListener("click", () => file("xlsx"));
    csvb.addEventListener("click", () => file("csv"));
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(got.paste);
        say("Copied " + got.rows.length + " row(s). Paste them into the estimating program's Item Takeoff or Excel.");
      } catch (e) { say("This browser wouldn't copy. Use Download for Job Cost instead."); }
    });
    find.addEventListener("click", () => findLine(ref.value));
    return got;
  }

  async function findLine(text) {
    const r = await run(async () => {
      await window.QSPy.ready(say);
      const bytes = await putJob();
      return window.QSPy.call("estlink_find", { path: JOB, ref: String(text || "") }, { [JOB]: bytes });
    });
    if (!r) return null;
    if (!r.found) {
      say(r.ref ? r.ref + " isn't in this job (measured on another set, or deleted?)." : "No QS ref found in that.");
      return r;
    }
    box.remove(); box = null;
    const app = window.PDFViewerApplication;
    app.page = r.page + 1;
    if (W().tell) W().tell(r.group + ": " + r.rects.length + " markup(s) on " + r.label +
      (r.pages.length > 1 ? " (also on pages " + r.pages.filter((p) => p !== r.page).map((p) => p + 1).join(", ") + ")" : ""));
    setTimeout(() => flashRects(r.page, r.rects), 300);
    return r;
  }

  // outline the line's markups on the page for a few seconds
  function flashRects(page, rects) {
    const app = window.PDFViewerApplication;
    const pv = app.pdfViewer && app.pdfViewer.getPageView(page);
    if (!pv || !pv.div || !pv.viewport || !pv.pdfPage) return;
    const v = pv.pdfPage.view;
    for (const [x0, y0, x1, y1] of rects) {
      // the job's page coordinates are top-left; pdf.js wants PDF space
      const q = pv.viewport.convertToViewportRectangle([v[0] + x0, v[3] - y1, v[0] + x1, v[3] - y0]);
      const d = document.createElement("div");
      d.className = "qsJobCostFlash";
      d.style.cssText = "position:absolute;z-index:30;pointer-events:none;border:3px solid #e67800;" +
        "background:rgba(230,120,0,.15);border-radius:3px;left:" + (Math.min(q[0], q[2]) - 4) + "px;top:" +
        (Math.min(q[1], q[3]) - 4) + "px;width:" + (Math.abs(q[2] - q[0]) + 8) + "px;height:" + (Math.abs(q[3] - q[1]) + 8) + "px";
      pv.div.appendChild(d);
      setTimeout(() => d.remove(), 8000);
    }
    const first = pv.div.querySelector(".qsJobCostFlash");
    if (first && first.scrollIntoView) first.scrollIntoView({ block: "center", inline: "center" });
  }

  function showTable(keepMsg) {
    const wrap = box.querySelector(".wrap");
    wrap.dataset.view = "";
    wrap.innerHTML = "<table><thead><tr><th>Code</th><th>Item</th><th>Kind</th>" +
      "<th class='n'>Qty</th><th>Unit</th><th class='n'>Unit cost</th><th class='n'>Total</th></tr></thead>" +
      "<tbody></tbody></table>";
    box.querySelector(".add").hidden = false;
    if (keepMsg !== true) say("");
    return refresh();
  }

  async function exportFile(kind) {
    return run(async () => {
      await window.QSPy.ready(say);
      const bytes = await putJob();
      const b = base();
      const map = { estimate: ["estimate_xlsx", " - Estimate.xlsx"], assemblies: ["assemblies_xlsx", " - Assemblies.xlsx"],
                    proposal: ["proposal_pdf", " - Proposal.pdf"] };
      const [call, suffix] = map[kind];
      const out = "/job/out-" + kind + (kind === "proposal" ? ".pdf" : ".xlsx");
      say("Writing " + b + suffix + "…");
      await window.QSPy.call(call, { path: JOB, out }, { [JOB]: bytes });
      download(await window.QSPy.readFile(out), b + suffix,
               kind === "proposal" ? "application/pdf" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
      say("Saved " + b + suffix + ".");
      return out;
    });
  }

  function open() {
    if (!window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open a PDF first.");
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsEst";
    box.innerHTML = "<div class='box'><div class='head'><b>Estimate</b><span class='bid'></span><span class='tot'></span></div>" +
      "<div class='msg'></div><div class='wrap'><table><thead><tr><th>Code</th><th>Item</th><th>Kind</th>" +
      "<th class='n'>Qty</th><th>Unit</th><th class='n'>Unit cost</th><th class='n'>Total</th></tr></thead>" +
      "<tbody></tbody></table></div>" +
      "<div class='add'><b style='font-size:13px'>Add a line:</b>" +
      "<input name='desc' class='desc' placeholder='What it is (dumpster, permit, mobilization…)'>" +
      "<input name='qty' type='number' step='any' min='0' value='1' title='Quantity'>" +
      "<input name='unit' class='unit' value='ls' title='Unit'>" +
      "<select name='part' title='Cost type'><option value='sub'>Subcontract</option><option value='mat'>Material</option>" +
      "<option value='lab'>Labor</option><option value='eqp'>Equipment</option></select>" +
      "<input name='cost' type='number' step='0.01' min='0' placeholder='Unit cost' title='Unit cost'>" +
      "<input name='code' class='code' placeholder='CSI code'><button type='button' data-x='addline'>Add</button></div>" +
      "<div class='bar'>" +
      "<button data-x='estimate'>Estimate (Excel)</button><button data-x='assemblies'>Assemblies (Excel)</button>" +
      "<button data-x='proposal'>Proposal (PDF)</button>" +
      "<button data-x='settings'>Markups &amp; Proposal…</button>" +
      "<button data-x='calc'>Calculators…</button>" +
      "<button data-x='jobcost'>Estimating Link…</button>" +
      "<select data-x='more' title='More of the desktop&#39;s estimating tools'><option value=''>More tools…</option>" +
      // every calculator the Windows app has (Estimate > Calculators and
      // Civil > Haul), one tap each, on the iPhone and iPad too (chief, Dec 12)
      "<optgroup label='Calculators'><option value='calc:0'>Concrete Calculator…</option><option value='calc:1'>Brick and Block Calculator…</option><option value='calc:2'>Roofing Calculator…</option><option value='calc:3'>Rebar Calculator…</option><option value='calc:4'>Beam and Header Calculator…</option><option value='calc:5'>Column and Post Calculator…</option><option value='calc:6'>Footing Size Calculator…</option><option value='calc:7'>Metal Stud Framing Calculator…</option><option value='calc:8'>Structural Steel Calculator…</option><option value='calc:9'>Earthwork Calculator…</option><option value='calc:10'>Aggregate and Asphalt Calculator…</option><option value='calc:11'>Drywall Calculator…</option><option value='calc:12'>Paint Calculator…</option><option value='calc:13'>Electrical (Voltage Drop, Wire, Conduit Fill) Calculator…</option><option value='calc:14'>Ductwork Calculator…</option><option value='c:calc:15'>Haul Calculator…</option><option value='c:grades'>Earthwork From Traced Grades (Cut/Fill)…</option><option value='c:datecalc'>Date and Time Calculators…</option><option value='c:sheathing'>Wood Sheathing Helper…</option></optgroup>" +
      "<optgroup label='Estimate'><option value='assemblies'>Assemblies…</option><option value='model'>Model Estimate…</option><option value='quicksf'>Quick $/SF Estimate…</option>" +
      "<option value='labor'>Labor Rates &amp; Crews…</option><option value='costbooks'>Cost Books…</option>" +
      "<option value='location'>Location Factors…</option><option value='bidtabs'>Bid Tabs…</option>" +
      "<option value='sheathing'>Wood Sheathing Helper…</option></optgroup>" +
      "<optgroup label='Takeoff'><option value='count'>Count Symbol…</option></optgroup><optgroup label='3D Model'><option value='ifc'>3D Model Quantities (IFC)…</option><option value='clash'>Check Model Clashes (IFC)…</option></optgroup>" +
      "<optgroup label='Bid'><option value='bidbuild'>Bid Build-up…</option><option value='proposal'>Create Proposal…</option>" +
      "<option value='placeholders'>Placeholders &amp; Allowances…</option><option value='escalation'>Escalation to Buy Date…</option>" +
      "<option value='submittal'>Bid Submittal Checklist…</option></optgroup>" +
      "<optgroup label='Civil'><option value='grades'>Earthwork From Traced Grades (Cut/Fill)…</option><option value='heavy:0'>Crew Estimate (Activities)…</option><option value='heavy:1'>Crews…</option>" +
      "<option value='heavy:2'>Equipment Rates…</option><option value='heavy:3'>Labor Burden &amp; Wages…</option>" +
      "<option value='heavy:5'>Indirects…</option><option value='calc:15'>Haul Calculator…</option><option value='heavy:4'>Owner Bid Schedule…</option>" +
      "<option value='heavy:9'>Material &amp; Sub Quotes…</option><option value='heavy:14'>Quote Compare (by Vendor)…</option>" +
      "<option value='heavy:13'>Bid Day (Unbalancing &amp; What-If)…</option></optgroup>" +
      "<optgroup label='Billing'><option value='billing:1'>Schedule of Values…</option><option value='billing:2'>Change Orders…</option>" +
      "<option value='billing:3'>Pay Applications…</option><option value='billing:4'>Lien Waivers…</option></optgroup>" +
      "<optgroup label='Review'><option value='audit'>Measurement Audit…</option><option value='bidterms'>Find Bid Terms…</option>" +
      "<option value='specmfrs'>Manufacturers in Specs…</option></optgroup>" +
      "<optgroup label='Field'><option value='fieldforms'>Custom Forms (Make, Fill In, PDF)…</option><option value='selections'>Client Selections (Allowances, Approvals)…</option></optgroup><optgroup label='Other'><option value='datecalc'>Date and Time Calculators…</option></optgroup></select>" +
      "<span style='flex:1'></span><button data-x='refresh'>Refresh</button>" +
      "<button data-x='close' class='go'>Close</button></div></div>";
    document.body.appendChild(box);
    box.querySelector("[data-x=close]").addEventListener("click", () => { box.remove(); box = null; });
    box.querySelector("[data-x=refresh]").addEventListener("click", () =>
      (box.querySelector(".wrap").dataset.view === "settings" ? showTable() : refresh()));
    box.querySelector("[data-x=addline]").addEventListener("click", addLine);
    box.querySelector("[data-x=settings]").addEventListener("click", settings);
    box.querySelector("[data-x=calc]").addEventListener("click", () => window.QSCalc && window.QSCalc.open(0));
    box.querySelector("[data-x=jobcost]").addEventListener("click", () => jobcost());
    const more = box.querySelector("[data-x=more]");
    // the service tools at the bottom of the list too
    if (window.QSCalc && window.QSCalc.serviceTools) {
      window.QSCalc.serviceTools().then((tools) => {
        if (!tools.length || more.querySelector("optgroup[label=Service]")) return;
        const g = document.createElement("optgroup");
        g.label = "Service";
        for (const t of tools) g.appendChild(new Option(t.label + "…", t.name));
        more.appendChild(g);
      });
    }
    more.addEventListener("change", () => {
      // the Calculators group's own copies of tools listed elsewhere too
      const v = more.value.replace(/^c:/, "");
      more.value = "";
      if (v === "count" && window.QSCount) { box.remove(); box = null; return window.QSCount.open(); }
      if ((v === "ifc" || v === "clash") && window.QSIfc) return window.QSIfc.open(v === "ifc" ? "qty" : "clash");
      if (v === "grades" && window.QSPy && window.QSCalc) {
        // the surfaces need numpy (loaded the first time)
        return window.QSPy.ensure(["numpy"]).then(() => window.QSCalc.openDialog("grades"))
          .catch((e) => console.error("grades:", e));
      }
      const [name, tab] = v.split(":");
      if (name === "calc" && window.QSCalc) return window.QSCalc.open(Number(tab));
      if (name && window.QSCalc) window.QSCalc.openDialog(name, tab === undefined ? undefined : Number(tab));
    });
    for (const k of ["estimate", "assemblies", "proposal"]) {
      box.querySelector("[data-x=" + k + "]").addEventListener("click", () => exportFile(k));
    }
    return refresh();
  }

  async function start() {
    // a build without the estimating engine shows no Estimate button
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    const right = document.getElementById("toolbarViewerRight");
    const take = document.getElementById("qsTakeoffBtn");
    if (!right) return;
    const b = document.createElement("button");
    b.id = "qsWebEstimate";
    b.type = "button";
    b.textContent = "Estimate";
    b.title = "The estimate for this job: prices, totals, Excel and proposal";
    b.style.cssText = (take && take.style.cssText) || "margin:0 2px;padding:0 10px;height:28px;border:1px " +
      "solid #0e6a60;border-radius:4px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer";
    b.addEventListener("click", open);
    if (take && take.parentNode === right) take.after(b); else right.appendChild(b);
    // a narrow screen has no room in the toolbar: Estimate sits with Save
    // Job at the top of the takeoff column instead
    const st = document.createElement("style");
    // (under 1100: at an iPad's 1024 the toolbar was full to the pixel,
    // and Safari's wider letters pushed the page 9 px past the screen)
    st.textContent = "@media (max-width: 1099px){#qsWebEstimate{display:none!important}}";
    document.head.appendChild(st);
    const job = document.getElementById("qsWebJob");
    if (job) {
      const b2 = job.cloneNode(false);
      b2.id = "qsWebEstimate2";
      b2.textContent = "Estimate";
      b2.title = b.title;
      b2.addEventListener("click", open);
      job.after(b2);
    }
  }

  window.QSEstimate = { open, refresh, setPrice, exportFile, change, settings, addLine, jobcost, findLine };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(start, 0)).catch((e) => console.error("estimate:", e));
  });
})();
