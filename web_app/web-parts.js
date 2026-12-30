// QuantiSheet on the web - three more tabs of Auto Takeoff (Dec 29, gaps
// 28 to 30), inside the iPhone, iPad and Android apps only (never on
// quantisheet.com, like the rest of Auto Takeoff):
//
//   Alternates      the base bid and each alternate on the bid form: read
//                   the alternates, find the notes on the plans that mark
//                   alternate work, tag sheets and items, the quantities
//                   and price of each, and send them to the proposal
//   Symbol Letters  counts split by the letters at each symbol: WP, GFCI
//                   as their own items; J and S counted as junction boxes
//                   and switches, not receptacles
//   Bar Bending     bar marks with shapes and cut lengths, the lap
//                   schedule, links counted zone by zone, weight by size
//
// The desktop's own code runs on the device (app/webapi_parts.py through
// Pyodide): bidparts.py, symbol_mods.py and barbending.py.
(function () {
  "use strict";
  function A() { return window.QSAuto; }
  function K() { return A().kit; }
  function esc(t) { return K().esc(t); }
  function W() { return window.QSWeb || {}; }

  function download(text, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }
  function csv(rows) {
    return rows.map((r) => (r || []).map((v) => {
      let s = v == null ? "" : String(v);
      if (/^[=+\-@]/.test(s) && isNaN(Number(s))) s = "'" + s;      // no formulas
      return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    }).join(",")).join("\r\n");
  }
  function base() { return ((W().name && W().name()) || "job.pdf").replace(/\.pdf$/i, ""); }
  async function read(name, args) { await K().send(); return K().step(name, args || {}); }
  function q(v, kind) { return v == null ? "" : kind === "count" ? K().num(v, 0) : K().num(v, 2); }
  function money(v) { return (v < 0 ? "-$" : "$") + K().num(Math.abs(v || 0), 2); }

  // ---- gap 28: Alternates -------------------------------------------------------
  function altTab(body, top, hint) {
    const k = K(), st = k.state.parts || (k.state.parts = { data: null, hits: [] });
    hint.textContent = "The takeoff split into the base bid and each alternate on the bid form. A measurement is in an alternate when it sits in a " +
      "Takeoff Area named for it (\u201cAlternate 1\u201d), or its item or sheet is tagged; the rest is the base bid.";
    top.innerHTML = "<button class='go' data-a='load'>Read the alternates from this PDF</button><button data-a='find'>Find alternates on the drawings</button>" +
      "<button data-a='send'>Send prices to proposal</button><button data-a='csv'>Export</button>";
    const on = (root, a, fn) => { const b = root.querySelector("[data-a=" + a + "]"); if (b) b.onclick = fn; };
    const opts = (cur, blank) => "<option value='base'" + (cur ? "" : " selected") + ">" + (blank || "Base bid") + "</option>" +
      (st.data ? st.data.alternates : []).map((a) => "<option value='" + esc(a.no) + "'" + (cur === a.no ? " selected" : "") + ">" +
        esc((a.kind === "add" ? "Add " : a.kind === "deduct" ? "Deduct " : "") + "Alternate " + a.no) + "</option>").join("");
    const draw = () => {
      const d = st.data;
      if (!d) { body.innerHTML = "<p class='note'>Loading…</p>"; return; }
      let h = "<h4 style='margin:8px 0 4px'>Alternates</h4><table><tr><th>No.</th><th>Add / Deduct</th><th>Description</th><th></th></tr>" +
        d.alternates.map((a, i) => "<tr><td><input type='text' data-no='" + i + "' value='" + esc(a.no) + "' style='width:48px'></td><td><select data-kind='" + i + "'>" +
          [["", "Alternate"], ["add", "Add"], ["deduct", "Deduct"]].map((o) => "<option value='" + o[0] + "'" + (a.kind === o[0] ? " selected" : "") + ">" + o[1] + "</option>").join("") +
          "</select></td><td><input type='text' data-desc='" + i + "' value='" + esc(a.desc) + "'></td><td><button data-del='" + i + "'>Remove</button></td></tr>").join("") +
        "</table><p><button data-a='addalt'>Add an alternate</button> <label><input type='checkbox' data-x='keep'" + (d.keep_out ? " checked" : "") +
        "> Leave add-alternate work out of the base bid</label> <button class='go' data-a='save'>Save</button></p>";
      if (st.hits.length) {
        h += "<h4 style='margin:8px 0 4px'>Found on the drawings</h4><table><tr><th></th><th>Sheet</th><th>Alternate</th><th>Note</th><th>What happens</th></tr>" +
          st.hits.map((x, i) => "<tr><td><input type='checkbox' data-hit='" + i + "'" + (x.kind !== "note" ? " checked" : " disabled") + "></td><td>" + esc(x.sheet) +
            "</td><td>" + esc(x.no) + "</td><td>" + esc(x.text) + "</td><td>" + ({ area: "a Takeoff Area round its box", sheet: "the whole sheet", note: "draw an area yourself" }[x.kind]) +
            " <button data-show='" + i + "'>Show</button></td></tr>").join("") + "</table><p><button class='go' data-a='apply'>Apply ticked</button></p>";
      }
      if (d.alternates.length) {
        h += "<h4 style='margin:8px 0 4px'>Quantities and prices</h4><table><tr><th>Item</th><th>Unit</th>" + d.parts.map((p) => "<th class='n'>" + esc(p.name) + "</th>").join("") + "</tr>" +
          d.lines.map((ln) => "<tr><td>" + esc(ln.item) + "</td><td>" + esc(ln.unit) + "</td>" + d.parts.map((p) => "<td class='n'>" + q(ln.by[p.no], ln.type) + "</td>").join("") + "</tr>").join("") +
          "<tr><td><b>Cost at the estimate's prices</b></td><td></td><td></td>" + d.parts.slice(1).map((p) => "<td class='n'><b>" + money((d.costs[p.no] || {}).cost) + "</b></td>").join("") + "</tr></table>";
        h += "<h4 style='margin:8px 0 4px'>Tag a whole sheet or item</h4><table><tr><th>Sheet</th><th>In</th></tr>" +
          d.sheet_names.map((n, i) => "<tr><td>" + esc(n) + "</td><td><select data-sheet='" + i + "'>" + opts(d.sheets[String(i)], "(as drawn)") + "</select></td></tr>").join("") +
          "</table><table style='margin-top:6px'><tr><th>Item</th><th>In</th></tr>" +
          d.item_names.map((n, i) => "<tr><td>" + esc(n) + "</td><td><select data-item='" + i + "'>" + opts(d.items[n], "(as drawn)") + "</select></td></tr>").join("") +
          "</table><p><button class='go' data-a='tags'>Save tags</button></p>";
      }
      body.innerHTML = h;
      on(body, "addalt", () => { gather(); d.alternates.push({ no: String(d.alternates.length + 1), kind: "add", desc: "" }); draw(); });
      for (const b of body.querySelectorAll("[data-del]")) b.onclick = () => { gather(); d.alternates.splice(Number(b.dataset.del), 1); draw(); };
      for (const b of body.querySelectorAll("[data-show]")) b.onclick = () => { const x = st.hits[Number(b.dataset.show)]; k.show(x.page, x.rect); };
      on(body, "save", () => k.run(async () => { gather(); await save({ alternates: d.alternates, keep_out: d.keep_out }); k.say("Saved. The base bid's totals follow."); }));
      on(body, "tags", () => k.run(async () => {
        const sheets = {}, items = {};
        for (const s of body.querySelectorAll("[data-sheet]")) sheets[s.dataset.sheet] = s.value;
        for (const s of body.querySelectorAll("[data-item]")) items[d.item_names[Number(s.dataset.item)]] = s.value;
        await save({ sheets, items });
        k.say("Tags saved.");
      }));
      on(body, "apply", () => k.run(async () => {
        const hits = st.hits.filter((x, i) => { const c = body.querySelector("[data-hit='" + i + "']"); return c && c.checked; });
        const got = await k.write("parts_apply", { hits });
        st.hits = [];
        st.data = await read("parts_read");
        draw();
        k.say("Drew " + got.areas + " Takeoff Area(s) and tagged " + got.sheets + " sheet(s).");
      }));
    };
    function gather() {
      const d = st.data;
      if (!d) return;
      d.alternates = d.alternates.map((a, i) => ({
        no: ((body.querySelector("[data-no='" + i + "']") || {}).value || a.no).trim().toUpperCase(),
        kind: (body.querySelector("[data-kind='" + i + "']") || {}).value || "",
        desc: (body.querySelector("[data-desc='" + i + "']") || {}).value || "" })).filter((a) => a.no);
      const kp = body.querySelector("[data-x=keep]");
      if (kp) d.keep_out = kp.checked;
    }
    async function save(args) {
      const got = await k.write("parts_save", args);
      st.data = got;
      draw();
      return got;
    }
    on(top, "load", () => k.run(async () => {
      if (!st.data) st.data = await read("parts_read");
      gather();
      const f = (await read("parts_read_alternates")).found;
      const have = new Set(st.data.alternates.map((a) => a.no));
      const add = f.filter((a) => !have.has(a.no));
      if (!f.length) return k.say("No numbered alternate was found (Alternate No. 1 - …, Add Alternate 2: …).", true);
      await save({ alternates: st.data.alternates.concat(add), keep_out: st.data.keep_out });
      k.say("Read " + f.length + " alternate(s); added " + add.length + ".");
    }));
    on(top, "find", () => k.run(async () => {
      if (!st.data || !st.data.alternates.length) return k.say("Read or type the alternates first.", true);
      k.say("Reading the drawings…"); await k.paint();
      st.hits = (await read("parts_find")).hits;
      draw();
      k.say(st.hits.length ? st.hits.length + " note(s) found." : "No note marking alternate work was found on the drawings.");
    }));
    on(top, "send", () => k.run(async () => {
      const got = await k.write("parts_send", {});
      k.say("Put " + got.sent + " alternate(s) on the proposal" + (Object.keys(got.amounts).length ? ": " +
        Object.entries(got.amounts).map((e) => "Alternate " + e[0] + " " + money(e[1])).join(", ") : "") + ".");
    }));
    on(top, "csv", () => k.run(async () => download(csv((await read("parts_export")).rows), base() + " - Base bid and alternates.csv")));
    if (!st.data) k.run(async () => { st.data = await read("parts_read"); draw(); });
    draw();
  }

  // ---- gap 29: Symbol Letters ------------------------------------------------------
  function lettersTab(body, top, hint) {
    const k = K(), st = k.state.letters || (k.state.letters = { moves: null });
    hint.textContent = "The letters in or beside each counted symbol: WP, GFCI, TR, IG, USB or a mounting height make it its own item; J, S, S3, $, T or OS mean " +
      "it is a junction box, switch, thermostat or sensor, not what it was counted as. The legends' own letters are read too.";
    top.innerHTML = "<button class='go' data-a='look'>Look at the counts</button>";
    const draw = () => {
      if (!st.moves) { body.innerHTML = ""; return; }
      body.innerHTML = st.moves.length ? "<table><tr><th></th><th>Counted as</th><th>Becomes</th><th class='n'>How many</th><th>Why</th></tr>" +
        st.moves.map((m, i) => "<tr><td><input type='checkbox' data-m='" + i + "' checked></td><td>" + esc(m.old) + "</td><td>" + esc(m.new) +
          "</td><td class='n'>" + m.n + "</td><td class='note'>" + esc(m.why) + "</td></tr>").join("") +
        "</table><p><button class='go' data-a='move'>Move ticked</button></p>" : "<p>No count carries a modifier or device letter in or beside its symbol.</p>";
      const b = body.querySelector("[data-a=move]");
      if (b) b.onclick = () => k.run(async () => {
        const pairs = st.moves.filter((m, i) => body.querySelector("[data-m='" + i + "']").checked).map((m) => [m.old, m.new]);
        if (!pairs.length) return k.say("Tick at least one.", true);
        const got = await k.write("letters_apply", { pairs });
        st.moves = null; draw();
        k.say("Moved " + got.moved + " count(s) to their own items.");
      });
    };
    top.querySelector("[data-a=look]").onclick = () => k.run(async () => {
      k.say("Reading the letters at each symbol…"); await k.paint();
      st.moves = (await read("letters_plan")).moves;
      draw();
      k.say(st.moves.length ? "" : "Nothing to split.");
    });
    draw();
  }

  // ---- gap 30: Bar Bending ------------------------------------------------------------
  const FIELDS = [["mark", "Mark", 56], ["kind", "Kind", 0], ["count", "Count", 48], ["length", "Length", 70], ["width", "Width", 56],
                  ["depth", "Depth", 56], ["bars_text", "Main bars (as written)", 150], ["links_text", "Links / mesh (as written)", 220], ["ends", "Bar ends", 0]];
  const KINDS = ["beam", "column", "slab", "footing", "wall"], ENDS = ["straight", "hook", "hook180", "bent", "crank", "lap"];

  function bbsTab(body, top, hint) {
    const k = K(), st = k.state.bbs || (k.state.bbs = { members: null, rules: {}, sched: null, sheets: [] });
    hint.textContent = "Bar marks with their shape and cut length, the laps, and links counted zone by zone. Type the reinforcement as the drawing writes it " +
      "(2-16 TOP, 3 #5 BOT, 8\u03a6 @ 100 C/C UPTO 1000 FROM FACE, REST @ 150 C/C; #4 @ 12\" E.W. on a slab). Lengths: 16'-6\", 5.2 m or 4500 (mm); L/4 and 2d work for a zone.";
    top.innerHTML = "<button data-a='read'>Read from drawings</button><button data-a='takeoff'>Lengths from takeoff</button><button data-a='add'>Add member</button>" +
      "<label>Lap <input type='number' data-x='lap' style='width:64px' placeholder='40'> bar dia.</label>" +
      "<button class='go' data-a='run'>Work out</button><button data-a='est'>Add to estimate</button><button data-a='csv'>Export</button>";
    const lap = top.querySelector("[data-x=lap]");
    const cell = (m, i, f) => {
      if (f[0] === "kind" || f[0] === "ends") {
        const list = f[0] === "kind" ? KINDS : ENDS;
        return "<select data-f='" + f[0] + "' data-i='" + i + "'>" + list.map((v) => "<option" + ((m[f[0]] || list[0]) === v ? " selected" : "") + ">" + v + "</option>").join("") + "</select>";
      }
      return "<input type='text' data-f='" + f[0] + "' data-i='" + i + "' value='" + esc(m[f[0]] == null ? "" : m[f[0]]) + "' style='min-width:" + f[2] + "px'>";
    };
    function gather() {
      for (const el of body.querySelectorAll("[data-f]")) { const m = st.members[Number(el.dataset.i)]; if (m) m[el.dataset.f] = el.value; }
      if (lap.value) st.rules.lap_db = Number(lap.value);
    }
    const draw = () => {
      if (!st.members) { body.innerHTML = "<p class='note'>Loading…</p>"; return; }
      const s = st.sched;
      let h = "<table><tr>" + FIELDS.map((f) => "<th>" + f[1] + "</th>").join("") + "<th></th></tr>" +
        st.members.map((m, i) => "<tr>" + FIELDS.map((f) => "<td>" + cell(m, i, f) + "</td>").join("") + "<td><button data-del='" + i + "'>Remove</button></td></tr>").join("") + "</table>";
      if (s) {
        const u = s.units;
        h += "<h4 style='margin:10px 0 4px'>Bar bending schedule</h4><table><tr><th>Bar mark</th><th>Description</th><th>Shape</th><th>Size</th><th class='n'>Total no.</th><th class='n'>Cut (" + u[0] +
          ")</th><th class='n'>Length (" + u[1] + ")</th><th class='n'>Weight (" + u[2] + ")</th><th class='n'>Laps</th><th>How</th></tr>" +
          s.bars.map((b) => "<tr><td>" + esc(b.mark) + "</td><td>" + esc(b.desc) + "</td><td>" + esc(b.shape + " " + b.shape_name) + "</td><td>" + esc(b.size_name) + "</td><td class='n'>" + b.number +
            "</td><td class='n'>" + k.num(b.cut, 1) + "</td><td class='n'>" + k.num(b.total_len, 2) + "</td><td class='n'>" + k.num(b.weight, 1) + "</td><td class='n'>" + b.laps + "</td><td class='note'>" + esc(b.basis) + "</td></tr>").join("") + "</table>" +
          "<h4 style='margin:10px 0 4px'>Lap schedule</h4><table><tr><th>Size</th><th class='n'>Lap (" + u[0] + ")</th><th class='n'>Laps</th><th class='n'>Extra (" + u[1] + ")</th></tr>" +
          s.laps.map((l) => "<tr><td>" + esc(l.size_name) + "</td><td class='n'>" + k.num(l.lap_len, 0) + "</td><td class='n'>" + l.laps + "</td><td class='n'>" + k.num(l.extra, 2) + "</td></tr>").join("") + "</table>" +
          "<h4 style='margin:10px 0 4px'>Links by zone</h4><table><tr><th>Member</th><th>Zone</th><th class='n'>From</th><th class='n'>To</th><th class='n'>Spacing</th><th class='n'>Per member</th><th class='n'>Total</th></tr>" +
          s.zones.map((z) => "<tr><td>" + esc(z.member) + "</td><td>" + esc(z.zone) + "</td><td class='n'>" + k.num(z.from, 0) + "</td><td class='n'>" + k.num(z.to, 0) + "</td><td class='n'>" +
            k.num(z.spacing, 0) + "</td><td class='n'>" + z.links + "</td><td class='n'>" + z.total + "</td></tr>").join("") + "</table>" +
          "<h4 style='margin:10px 0 4px'>Totals by size</h4><table><tr><th>Size</th><th class='n'>Bars</th><th class='n'>Length (" + u[1] + ")</th><th class='n'>Weight (" + u[2] + ")</th><th class='n'>Stock lengths</th></tr>" +
          s.sizes.map((x) => "<tr><td>" + esc(x.size_name) + "</td><td class='n'>" + x.number + "</td><td class='n'>" + k.num(x.total_len, 2) + "</td><td class='n'>" + k.num(x.weight, 1) +
            "</td><td class='n'>" + x.stock_pieces + "</td></tr>").join("") + "<tr><td><b>Total</b></td><td></td><td></td><td class='n'><b>" + k.num(s.total_weight, 1) + "</b></td><td></td></tr></table>" +
          (s.problems.length ? "<div class='warnbox'>To check: " + s.problems.map(esc).join("; ") + "</div>" : "");
      }
      body.innerHTML = h;
      for (const b of body.querySelectorAll("[data-del]")) b.onclick = () => { gather(); st.members.splice(Number(b.dataset.del), 1); draw(); };
    };
    const on = (a, fn) => { top.querySelector("[data-a=" + a + "]").onclick = fn; };
    on("add", () => { gather(); st.members.push({ mark: "B" + (st.members.length + 1), kind: "beam", count: 1, ends: "straight" }); draw(); });
    on("read", () => k.run(async () => {
      gather();
      k.say("Reading the schedules on the sheets…"); await k.paint();
      const got = (await read("bbs_from_drawings")).members;
      const have = new Set(st.members.map((m) => String(m.mark).toUpperCase()));
      const add = got.filter((m) => !have.has(String(m.mark).toUpperCase()));
      st.members = st.members.concat(add); draw();
      k.say(got.length ? "Read " + got.length + " member(s); added " + add.length + ". Each needs its length." : "No reinforcement written beside a mark (B1, C1, F1) was found.", !got.length);
    }));
    on("takeoff", () => k.run(async () => {
      gather();
      st.members = (await read("bbs_from_takeoff", { members: st.members })).members; draw();
      const n = st.members.filter((m) => m.from_takeoff).length;
      k.say(n ? n + " member(s) took their length or count from the takeoff." : "No takeoff item is named by a member's mark (B1, Beam B1).", !n);
    }));
    const work = (est) => k.run(async () => {
      gather();
      const got = await k.write("bbs_run", { members: st.members, rules: st.rules, add_estimate: !!est });
      st.sched = got.schedule; st.sheets = got.sheets; draw();
      const s = st.sched;
      k.say(s.bars.length + " bar mark(s), " + k.num(s.total_weight, 1) + " " + s.units[2] + (est ? ". Added " + got.added + " estimate line(s), one per bar size." : "."));
    });
    on("run", () => work(false));
    on("est", () => work(true));
    on("csv", () => {
      if (!st.sheets.length) return k.say("Work out the schedule first.", true);
      const rows = [];
      for (const [name, rs] of st.sheets) { rows.push([name]); rows.push(...rs); rows.push([]); }
      download(csv(rows), base() + " - Bar bending schedule.csv");
    });
    if (!st.members) k.run(async () => {
      const got = await read("bbs_read");
      st.members = got.members || []; st.rules = got.rules || {};
      if (st.rules.lap_db) lap.value = st.rules.lap_db;
      draw();
    });
    else if (st.rules.lap_db) lap.value = st.rules.lap_db;
    draw();
  }

  // ---- gap 37: Bid Lines (where each bid form line comes from) ---------------------------
  function linesTab(body, top, hint) {
    const k = K(), st = k.state.lines || (k.state.lines = { data: null });
    hint.textContent = "Say where each line of the owner's bid form gets its number: from the drawings (a takeoff item), from the spec, from a sub, " +
      "or not ours (an allowance, owner-furnished, NIC). Suggestions are in italics until you confirm them; lines still to do are red.";
    top.innerHTML = "<button data-a='fresh'>Read the bid form again</button> <button data-a='confirm'>Confirm all suggestions</button> <button data-a='csv'>Download CSV</button>";
    const draw = () => {
      const d = st.data;
      if (!d) { body.innerHTML = ""; return; }
      if (!d.rows.length) { body.innerHTML = "<p>No bid form price table was found in this PDF. Open the bid form (or the set it is bound into).</p>"; return; }
      const opts = (cur) => d.sources.map((s) => "<option value='" + esc(s[0]) + "'" + (s[0] === cur ? " selected" : "") + ">" + esc(s[1]) + "</option>").join("");
      body.innerHTML = "<p class='note'>" + esc(d.summary) + "</p><datalist id='qs-line-items'>" + d.item_names.map((n) => "<option value='" + esc(n) + "'>").join("") +
        "</datalist><table><tr><th>Item</th><th>Description</th><th>Unit</th><th class='n'>Qty</th><th>Comes from</th><th>Takeoff item</th><th>Sub</th><th>Note</th><th>To do</th></tr>" +
        d.rows.map((r, i) => "<tr><td>" + esc(r.no || "") + "</td><td>" + esc(r.desc) + "</td><td>" + esc(r.unit || "") + "</td><td class='n'>" + q(r.qty) +
          "</td><td><select data-r='" + i + "' data-f='source'" + (r.suggested ? " style='font-style:italic' title='Suggested: " + esc(r.why) + "'" : "") + ">" + opts(r.source) +
          "</select></td><td><input data-r='" + i + "' data-f='item' list='qs-line-items' size='14' value='" + esc(r.item || "") + "'></td><td><input data-r='" + i +
          "' data-f='sub' size='10' value='" + esc(r.sub || "") + "'></td><td><input data-r='" + i + "' data-f='note' size='12' value='" + esc(r.note || "") +
          "'></td><td class='note'" + (r.problem ? " style='color:#b3261e'" : "") + ">" + esc(r.problem) + "</td></tr>").join("") +
        "</table><p><button class='go' data-a='save'>Save tags</button></p>";
      body.querySelector("[data-a=save]").onclick = () => save(false);
    };
    const save = (all) => k.run(async () => {
      const d = st.data, tags = {};
      d.rows.forEach((r, i) => {
        const v = (f) => body.querySelector("[data-r='" + i + "'][data-f='" + f + "']").value;
        const t = { source: v("source"), item: v("item"), sub: v("sub"), note: v("note") };
        const changed = t.source !== r.source || t.item !== (r.item || "") || t.sub !== (r.sub || "") || t.note !== (r.note || "");
        if (r.suggested && !changed && !all) return;
        tags[r.key] = t;
      });
      st.data = await k.write("lines_save", { lines: d.lines, tags });
      draw();
      k.say("Saved. " + st.data.summary);
    });
    const load = (fresh) => k.run(async () => { k.say("Reading the bid form…"); await k.paint(); st.data = await read("lines_read", { fresh: !!fresh }); draw(); k.say(""); });
    top.querySelector("[data-a=fresh]").onclick = () => load(true);
    top.querySelector("[data-a=confirm]").onclick = () => st.data && save(true);
    top.querySelector("[data-a=csv]").onclick = () => {
      if (!st.data) return;
      download(csv([["Item", "Description", "Unit", "Quantity", "Comes from", "Takeoff item", "Sub", "Note", "To do"]].concat(st.data.rows.map((r) =>
        [r.no, r.desc, r.unit, r.qty, (st.data.sources.find((s) => s[0] === r.source) || ["", ""])[1] + (r.suggested ? " (suggested)" : ""), r.item, r.sub, r.note, r.problem]))),
        base() + " - bid form lines.csv");
    };
    if (!st.data) load(false);
    draw();
  }

  function start() {
    if (!window.QSAuto || !window.QSAuto.addTab) return;
    window.QSAuto.addTab("parts", "Alternates", altTab);
    window.QSAuto.addTab("letters", "Symbol Letters", lettersTab);
    window.QSAuto.addTab("bbs", "Bar Bending", bbsTab);
    window.QSAuto.addTab("lines", "Bid Lines", linesTab);
  }
  start();
  window.QSParts = { altTab, lettersTab, bbsTab, linesTab };
})();
