// QuantiSheet on the web - Leads & Homeowners (Dec 12): the desktop's
// Leads list and Homeowner Packets (app/leads.py and app/homeowner.py
// through app/webapi_homeowner.py and web-py.js) on a computer, an iPad,
// an iPhone or an Android phone. Everything is kept in this browser's own
// storage with the rest of the per-user settings; nothing is uploaded.
//
//   Leads       the people who might hire you: stage (New, Contacted,
//               Site visit, Estimate sent, Won, Lost), the next follow-up
//               and a ready-written email for it, notes and activity
//   Pipeline    open leads and their value, win rate by source, why lost
//   Packets     one file per job for the homeowner: selections with
//               options and allowances, change orders to sign, schedule,
//               photo updates and payments due. Make Packet saves the
//               file to send; Read a Reply brings their answers back.
// No PDF is needed: the first screen has a Leads & Homeowners button too.
(function () {
  "use strict";
  let box = null, busy = false, tab = "leads", show = "open";
  let L = null, pk = null, thumbs = {}, lists = null, dirty = false;
  const NAME = "Leads & Homeowners";

  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function money(v) {
    if (v === null || v === undefined || v === "") return "";
    const n = Number(v);
    if (!isFinite(n)) return "";
    const t = "$" + Math.abs(n).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 });
    return n < 0 ? "-" + t : t;
  }
  function pct(v) { return v === null || v === undefined ? "not enough yet" : (Math.round(Number(v) * 10) / 10) + "%"; }
  const BADGE = { Won: "won", Lost: "lost", "Estimate sent": "sub", "Site visit": "acc", Approved: "won", Declined: "lost", Sent: "sub", Void: "dec" };

  function css() {
    if (document.getElementById("qsHomeCss")) return;
    const s = document.createElement("style");
    s.id = "qsHomeCss";
    s.textContent =
      "#qsHome{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsHome .box{background:#f6f7f8;border-radius:14px;width:min(1000px,97vw);height:min(820px,94vh);display:flex;flex-direction:column;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsHome .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 8px;background:#fff}" +
      "#qsHome .hd b{font-size:19px;margin-right:auto}" +
      "#qsHome .tabs{display:flex;gap:6px;padding:0 18px 10px;background:#fff;border-bottom:1px solid #e5e7eb;overflow-x:auto}" +
      "#qsHome button,#qsHome select,#qsHome input,#qsHome textarea{font:14px system-ui,-apple-system,'Segoe UI',sans-serif}" +
      "#qsHome button{height:34px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;font-weight:600;cursor:pointer;flex:none}" +
      "#qsHome button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}" +
      "#qsHome button.on{background:#e3f0ed;border-color:#0e6a60;color:#0e6a60}" +
      "#qsHome button.del{color:#b3261e}#qsHome button.sm{height:28px;padding:0 9px;font-size:13px}" +
      "#qsHome button:disabled{opacity:.45;cursor:default}" +
      "#qsHome .msg{padding:8px 18px 4px;color:#5f6470;font-size:13px;min-height:18px;white-space:pre-wrap}#qsHome .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsHome .body{flex:1;overflow:auto;padding:4px 18px 18px;-webkit-overflow-scrolling:touch}" +
      "#qsHome .bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 10px}" +
      "#qsHome .card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:10px 12px;margin:0 0 8px}" +
      "#qsHome .card.click{cursor:pointer}" +
      "#qsHome .card .t{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}#qsHome .card .t b{font-size:15px;margin-right:auto}" +
      "#qsHome .s{color:#5f6470;font-size:13px}#qsHome .late{color:#b3261e;font-weight:600}" +
      "#qsHome .tag{display:inline-block;border-radius:999px;padding:1px 9px;font-size:12px;font-weight:600;background:#eef0f2;color:#3a3f47}" +
      "#qsHome .tag.won{background:#d7f2dd;color:#14532d}#qsHome .tag.lost{background:#fde2e0;color:#8a1c14}" +
      "#qsHome .tag.dec{background:#e6e6e6;color:#3a3f47}#qsHome .tag.sub{background:#d8ebfb;color:#0b4a7a}#qsHome .tag.acc{background:#fff1bd;color:#5c4400}" +
      "#qsHome .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:8px 12px}" +
      "#qsHome .grid label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#5f6470}" +
      "#qsHome .grid label.wide{grid-column:1/-1}" +
      "#qsHome .grid input,#qsHome .grid select,#qsHome .grid textarea{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 8px;background:#fff;color:#16181d;box-sizing:border-box;width:100%}" +
      "#qsHome .grid textarea{height:64px;padding:6px 8px}#qsHome .grid input:disabled{background:#f1f2f4;color:#5f6470}" +
      "#qsHome h4{margin:16px 0 6px;font-size:15px;color:#0e6a60}" +
      "#qsHome .opt{border-left:3px solid #d1d5db;padding-left:10px;margin:8px 0}" +
      "#qsHome .thumb{width:64px;height:48px;object-fit:cover;border-radius:6px;vertical-align:middle}" +
      "#qsHome table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e5e7eb;border-radius:10px;overflow:hidden;margin:0 0 14px}" +
      "#qsHome th,#qsHome td{padding:7px 10px;border-bottom:1px solid #eef0f2;text-align:left;white-space:nowrap}" +
      "#qsHome td.n,#qsHome th.n{text-align:right}#qsHome .tbl{overflow-x:auto}" +
      "#qsHome .act{max-height:160px;overflow:auto;font-size:13px;color:#3a3f47;background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:6px 10px}" +
      "@media (max-width: 700px){#qsHome .box{width:100vw;height:100vh;border-radius:0}#qsHome .hd{padding:12px 12px 6px}" +
      "#qsHome .tabs{padding:0 12px 8px}#qsHome .msg{padding:8px 12px 4px}#qsHome .body{padding:4px 12px 14px}}" +
      "@media (pointer: coarse){#qsHome button,#qsHome select,#qsHome .grid input{min-height:44px;font-size:16px}#qsHome .grid textarea{font-size:16px}}" +
      // an iPad's top row is full: there it is in the >> menu; a phone
      // has it in More tools
      "html body.qsTablet #qsWebHome{display:none!important}" +
      "html body.qsPhone #qsWebHome2{display:none!important}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebHome{display:none!important}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (m) { m.textContent = t || ""; m.classList.toggle("warn", !!warn); }
  }
  async function call(name, args, files) {
    await window.QSPy.ready(say);
    return window.QSPy.call(name, args || {}, files);
  }
  async function run(fn) {
    if (busy) return null;
    busy = true;
    try { return await fn(); } catch (e) { say(e.message || String(e), true); return null; } finally { busy = false; }
  }
  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }
  // a phone or tablet: offer the share sheet (Mail, Messages...) first
  async function share(bytes, name, type) {
    try {
      const f = new File([bytes], name, { type });
      if (navigator.canShare && navigator.canShare({ files: [f] }) && window.matchMedia("(pointer: coarse)").matches) {
        await navigator.share({ files: [f], title: name });
        return true;
      }
    } catch (e) { if (e && e.name === "AbortError") return true; }
    download(bytes, name, type);
    return false;
  }
  function pick(accept) {
    return new Promise((res) => {
      const inp = document.createElement("input");
      inp.type = "file"; inp.accept = accept;
      inp.addEventListener("change", () => res(inp.files && inp.files[0]));
      inp.click();
    });
  }

  // ---- the window ------------------------------------------------------
  function open(which) {
    css();
    close();
    if (which) tab = which;
    box = document.createElement("div");
    box.id = "qsHome";
    box.innerHTML = "<div class='box' role='dialog' aria-label='" + NAME + "'><div class='hd'><b>" + NAME + "</b>" +
      "<button type='button' data-x='close'>Close</button></div>" +
      "<div class='tabs'><button type='button' data-t='leads'>Leads</button><button type='button' data-t='pipe'>Pipeline</button>" +
      "<button type='button' data-t='packets'>Homeowner Packets</button></div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    box.querySelector("[data-x=close]").addEventListener("click", close);
    for (const b of box.querySelectorAll("[data-t]")) b.addEventListener("click", () => go(b.dataset.t));
    return go(tab);
  }
  function close() {
    if (box && dirty && pk && !confirmLeave()) return;
    if (box) { box.remove(); box = null; }
    dirty = false;
  }
  let leaveWarned = false;
  function confirmLeave() {
    if (leaveWarned) { leaveWarned = false; return true; }
    leaveWarned = true;
    say("The packet has changes that aren't saved. Save it, or press that again to leave without saving.", true);
    return false;
  }
  function go(t) {
    if (dirty && pk && !confirmLeave()) return null;
    dirty = false; pk = null;
    tab = t;
    for (const b of box.querySelectorAll("[data-t]")) b.classList.toggle("on", b.dataset.t === t);
    say("");
    return t === "pipe" ? pipeTab() : t === "packets" ? packetsTab() : leadsTab();
  }
  function body() { return box.querySelector(".body"); }

  // ---- leads --------------------------------------------------------------
  async function leadsTab() {
    say("Loading…");
    const got = await run(() => call("leads_list"));
    if (!got || !box) return null;
    L = got;
    say("");
    const late = {};
    for (const d of got.due) late[d.id] = d.late;
    const shown = show === "due" ? got.items.filter((o) => o.id in late) :
      show === "open" ? got.items.filter((o) => got.open.includes(o.stage)) : got.items;
    const b = body();
    b.innerHTML = "<div class='bar'><button type='button' class='main' data-x='add'>Add a Lead</button>" +
      "<select data-x='show' aria-label='Show'><option value='open'>Open leads</option><option value='due'>Follow-ups due (" + got.due.length + ")</option>" +
      "<option value='all'>Everything</option></select><span class='s'>" + shown.length + " shown of " + got.items.length + "</span>" +
      "<button type='button' data-x='csvin'>Import CSV</button><button type='button' data-x='csvout'>Export CSV</button></div><div class='list'></div>";
    const sel = b.querySelector("[data-x=show]");
    sel.value = show;
    sel.addEventListener("change", () => { show = sel.value; leadsTab(); });
    b.querySelector("[data-x=add]").addEventListener("click", () => editLead(null));
    b.querySelector("[data-x=csvout]").addEventListener("click", () => run(async () => {
      const r = await call("leads_csv");
      await share(new TextEncoder().encode(r.text), "Leads.csv", "text/csv");
      say("Saved Leads.csv.");
    }));
    b.querySelector("[data-x=csvin]").addEventListener("click", async () => {
      const f = await pick(".csv,text/csv");
      if (!f) return;
      const r = await run(async () => call("leads_import", { text: await f.text() }));
      if (!r) return;
      await leadsTab();
      say("Added " + r.added + " lead" + (r.added === 1 ? "" : "s") + (r.skipped ? ", " + r.skipped + " already on the list" : "") +
          "." + (r.problems.length ? "\n" + r.problems.slice(0, 8).join("\n") : ""), r.problems.length > 0);
    });
    const list = b.querySelector(".list");
    if (!shown.length) {
      list.innerHTML = "<div class='card'>" + (got.items.length ? (show === "due" ? "No follow-ups due today. Nice." :
        "No open leads. Show Everything to see the won and lost ones.") :
        "No leads yet. Add a Lead for each person who calls, emails or fills in your website form. Each stage sets the next follow-up, " +
        "and Follow-up Email writes the email for you to send.") + "</div>";
    }
    for (const o of shown) {
      const c = document.createElement("div");
      c.className = "card click";
      const lt = o.id in late ? (late[o.id] > 0 ? "<span class='late'>" + late[o.id] + " day" + (late[o.id] === 1 ? "" : "s") + " late</span>" :
        "<span class='late'>today</span>") : "";
      c.innerHTML = "<div class='t'><b>" + esc(o.name) + "</b>" + (o.packet ? "<span class='tag'>Packet</span>" : "") +
        "<span class='tag " + (BADGE[o.stage] || "") + "'>" + esc(o.stage) + (o.stage === "Lost" && o.lost_reason ? " (" + esc(o.lost_reason.toLowerCase()) + ")" : "") + "</span></div>" +
        "<div class='s'>" + [o.project_type, money(o.value), o.source, o.phone].filter(Boolean).map(esc).join(" · ") + "</div>" +
        (o.next_date ? "<div class='s'>Next: " + esc(o.next_what || "follow up") + ", " + esc(o.next_date) + " " + lt + "</div>" : "");
      c.addEventListener("click", () => editLead(o));
      list.appendChild(c);
    }
    return shown;
  }

  const LF = [["name", "Name *"], ["phone", "Phone"], ["email", "Email"], ["address", "Address"],
    ["project_type", "Project (kitchen, addition, new home…)"], ["value", "Value $ (what it might be worth)"],
    ["source", "Source", "sel"], ["stage", "Stage", "sel"], ["lost_reason", "If lost: why", "sel"],
    ["next_date", "Next follow-up (date)"], ["next_what", "Next step"], ["notes", "Notes", "wide"]];

  function editLead(o) {
    const cur = Object.assign({ stage: "New" }, o || {});
    const opts = { source: [""].concat(L.sources), stage: L.stages, lost_reason: [""].concat(L.lost_reasons) };
    let h = "<div class='grid'>";
    for (const [k, label, kind] of LF) {
      const v = cur[k] == null ? "" : String(cur[k]);
      if (kind === "sel") {
        const vals = opts[k].includes(v) ? opts[k] : opts[k].concat([v]);
        h += "<label>" + esc(label) + "<select name='" + k + "'>" + vals.map((x) => "<option" + (x === v ? " selected" : "") + ">" + esc(x) + "</option>").join("") + "</select></label>";
      } else if (kind === "wide") {
        h += "<label class='wide'>" + esc(label) + "<textarea name='" + k + "'>" + esc(v) + "</textarea></label>";
      } else {
        h += "<label>" + esc(label) + "<input name='" + k + "' value='" + esc(v) + "'" + (k === "value" ? " inputmode='decimal'" : "") +
          (k === "email" ? " type='email'" : "") + (k === "phone" ? " type='tel'" : "") + (k === "next_date" ? " placeholder='2026-12-14 or 12/14/2026'" : "") + "></label>";
      }
    }
    h += "</div><div class='bar' style='margin-top:12px'><button type='button' class='main' data-x='save'>Save</button>" +
      "<button type='button' data-x='back'>Back</button>" +
      (cur.id ? "<button type='button' data-x='done'>Follow-up Done</button><button type='button' data-x='mail'>Follow-up Email</button>" +
        "<button type='button' data-x='packet'>" + (cur.packet ? "Open Homeowner Packet" : "Start Homeowner Packet") + "</button>" +
        "<button type='button' class='del' data-x='del'>Remove</button>" : "") + "</div>";
    if (cur.id) {
      h += "<h4>Activity</h4><div class='bar'><input data-x='notetxt' style='flex:1;min-width:180px;height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 8px' " +
        "placeholder='A call, a visit, an email sent…'><button type='button' data-x='note'>Add</button></div><div class='act'>" +
        (cur.activity || []).slice().reverse().map((a) => "<div>" + esc(a.at) + " · " + esc(a.what) + "</div>").join("") + "</div>";
    }
    const b = body();
    b.innerHTML = h;
    b.scrollTop = 0;
    const g = b.querySelector(".grid");
    const lostOn = () => { g.querySelector("[name=lost_reason]").disabled = g.querySelector("[name=stage]").value !== "Lost"; };
    g.querySelector("[name=stage]").addEventListener("change", lostOn);
    lostOn();
    const values = () => {
      const item = Object.assign({}, cur);
      for (const el of g.querySelectorAll("[name]")) item[el.name] = el.disabled ? "" : el.value;
      return item;
    };
    b.querySelector("[data-x=back]").addEventListener("click", () => leadsTab());
    b.querySelector("[data-x=save]").addEventListener("click", async () => {
      const got = await run(() => call("lead_save", { item: values() }));
      if (!got) return;
      await leadsTab();
      say("Saved " + got.item.name + "." + (got.item.next_date ? " Next follow-up " + got.item.next_date + ": " + (got.item.next_what || "follow up") + "." : ""));
    });
    if (!cur.id) return;
    b.querySelector("[data-x=done]").addEventListener("click", async () => {
      const got = await run(() => call("lead_done", { id: cur.id }));
      if (got) { editLead(got.item); say("Logged. Next follow-up " + (got.item.next_date || "none") + "."); }
    });
    b.querySelector("[data-x=note]").addEventListener("click", async () => {
      const t = b.querySelector("[data-x=notetxt]").value;
      const got = await run(() => call("lead_note", { id: cur.id, what: t }));
      if (got) editLead(Object.assign(values(), { activity: got.item.activity }));
    });
    b.querySelector("[data-x=mail]").addEventListener("click", async () => {
      const got = await run(() => call("lead_email", { id: cur.id }));
      if (!got) return;
      if (!got.to) say("This lead has no email address; the email opens with no one in To.", true);
      window.location.href = got.link;
      await run(() => call("lead_note", { id: cur.id, what: "Email opened: " + got.subject }));
    });
    b.querySelector("[data-x=packet]").addEventListener("click", async () => {
      if (cur.packet) { tab = "packets"; for (const x of box.querySelectorAll("[data-t]")) x.classList.toggle("on", x.dataset.t === "packets"); return openPacket(cur.packet); }
      const got = await run(() => call("packet_new", { lead: cur.id }));
      if (!got) return;
      tab = "packets";
      for (const x of box.querySelectorAll("[data-t]")) x.classList.toggle("on", x.dataset.t === "packets");
      editPacket(got);
    });
    const del = b.querySelector("[data-x=del]");
    let sure = false;
    del.addEventListener("click", async () => {
      if (!sure) { sure = true; del.textContent = "Remove - sure?"; say("Press Remove again to take " + cur.name + " off the list. This can't be undone.", true); return; }
      if (await run(() => call("lead_remove", { id: cur.id }))) { await leadsTab(); say("Removed."); }
    });
  }

  // ---- pipeline -------------------------------------------------------------
  async function pipeTab() {
    say("Loading…");
    const got = await run(() => call("leads_list"));
    if (!got || !box) return null;
    say("");
    const s = got.summary;
    let h = "<div class='bar'><b>" + s.open + " open lead" + (s.open === 1 ? "" : "s") + ", " + (money(s.open_value) || "$0") + "</b>" +
      "<span class='s'>Win rate " + pct(s.rate) + " (won ÷ (won + lost))" + (s.days_to_win !== null ? " · " + s.days_to_win + " days from first contact to won, on average" : "") +
      (s.due ? " · <span class='late'>" + s.due + " follow-up" + (s.due === 1 ? "" : "s") + " due</span>" : "") + "</span></div>";
    h += "<div class='tbl'><table><thead><tr><th>Stage</th><th class='n'>Leads</th><th class='n'>Value</th></tr></thead><tbody>" +
      s.stages.map((r) => "<tr><td>" + esc(r.stage) + "</td><td class='n'>" + r.n + "</td><td class='n'>" + money(r.value) + "</td></tr>").join("") + "</tbody></table></div>";
    h += "<div class='bar'><b>Where your work comes from</b></div>";
    h += s.sources.length ? "<div class='tbl'><table><thead><tr><th>Source</th><th class='n'>Leads</th><th class='n'>Open</th><th class='n'>Won</th>" +
      "<th class='n'>Lost</th><th class='n'>Win rate</th><th class='n'>Won $</th></tr></thead><tbody>" +
      s.sources.map((r) => "<tr><td>" + esc(r.source) + "</td><td class='n'>" + r.leads + "</td><td class='n'>" + r.open + "</td><td class='n'>" + r.won +
        "</td><td class='n'>" + r.lost + "</td><td class='n'>" + pct(r.rate) + "</td><td class='n'>" + money(r.won_value) + "</td></tr>").join("") +
      "</tbody></table></div>" : "<div class='card'>Add leads with their source to see which brings the work you win.</div>";
    if (s.lost_reasons.length) {
      h += "<div class='bar'><b>Why leads were lost</b></div><div class='tbl'><table><tbody>" +
        s.lost_reasons.map(([k, n]) => "<tr><td>" + esc(k) + "</td><td class='n'>" + n + "</td></tr>").join("") + "</tbody></table></div>";
    }
    body().innerHTML = h;
    return s;
  }

  // ---- packets -------------------------------------------------------------
  async function packetsTab() {
    say("Loading…");
    const got = await run(() => call("packets_list"));
    if (!got || !box) return null;
    say("");
    const b = body();
    b.innerHTML = "<div class='bar'><button type='button' class='main' data-x='new'>New Packet</button>" +
      "<button type='button' data-x='reply'>Read a Reply</button><button type='button' data-x='co'>Your Company</button></div>" +
      "<div class='s' style='margin:0 0 10px'>A homeowner packet is one file you send by email or text. The homeowner opens it in any browser, " +
      "with no account: they pick selections, sign change orders, see the schedule and photos, and send their answers back as a small file. " +
      "There is no online portal and no payments are taken.</div><div class='list'></div>";
    b.querySelector("[data-x=new]").addEventListener("click", async () => {
      const g = await run(() => call("packet_new"));
      if (g) editPacket(g);
    });
    b.querySelector("[data-x=reply]").addEventListener("click", readReply);
    b.querySelector("[data-x=co]").addEventListener("click", companyForm);
    const list = b.querySelector(".list");
    if (!got.items.length) list.innerHTML = "<div class='card'>No packets yet. New Packet, or Start Homeowner Packet on a lead.</div>";
    for (const p of got.items) {
      const c = document.createElement("div");
      c.className = "card click";
      const w = p.waiting.selections + p.waiting.change_orders;
      c.innerHTML = "<div class='t'><b>" + esc(p.project) + "</b>" + (w ? "<span class='tag acc'>" + w + " waiting on the homeowner</span>" :
        (p.replies ? "<span class='tag won'>Answered</span>" : "")) + "</div><div class='s'>" +
        [p.client, p.made ? "sent " + p.made : "not sent yet", p.totals.picked ? p.totals.picked + " of " + p.totals.selections + " selections chosen" : "",
          p.totals.approved ? "change orders " + money(p.totals.approved) : ""].filter(Boolean).map(esc).join(" · ") + "</div>";
      c.addEventListener("click", () => openPacket(p.id));
      list.appendChild(c);
    }
    return got.items;
  }

  async function companyForm() {
    const got = await run(() => call("company_get"));
    if (!got) return;
    const c = got.company;
    const b = body();
    b.innerHTML = "<div class='s'>Shown at the top and bottom of every packet. Replies are emailed to this address.</div><div class='grid' style='margin-top:8px'>" +
      [["name", "Company name"], ["email", "Email for replies"], ["phone", "Phone"], ["address", "Address"], ["license", "License number"]].map(([k, l]) =>
        "<label>" + l + "<input name='" + k + "' value='" + esc(c[k]) + "'></label>").join("") + "</div>" +
      "<div class='bar' style='margin-top:12px'><button type='button' class='main' data-x='save'>Save</button><button type='button' data-x='back'>Back</button></div>";
    b.querySelector("[data-x=back]").addEventListener("click", packetsTab);
    b.querySelector("[data-x=save]").addEventListener("click", async () => {
      const v = {};
      for (const el of b.querySelectorAll("[name]")) v[el.name] = el.value;
      if (await run(() => call("company_set", { company: v }))) { await packetsTab(); say("Saved."); }
    });
  }

  async function readReply() {
    const f = await pick(".json,application/json");
    if (!f) return;
    const path = "/tmp/qs-reply.json";
    const bytes = new Uint8Array(await f.arrayBuffer());
    const r = await run(() => call("packet_reply", { path }, { [path]: bytes }));
    if (!r) return;
    await openPacket(r.id);
    const lines = ["Reply from " + r.from + " for " + r.project + ":"];
    if (r.applied.length) lines.push("Brought in: " + r.applied.join("; ") + ".");
    else lines.push("Nothing new to bring in.");
    if (r.skipped.length) lines.push("Not brought in: " + r.skipped.join("; ") + ".");
    if (r.questions) lines.push("They wrote: " + r.questions);
    if (r.seal_ok === false) lines.push("The reply file was changed after it was saved; check it with the homeowner.");
    say(lines.join("\n"), r.skipped.length > 0 || r.seal_ok === false);
  }

  async function openPacket(id) {
    const g = await run(() => call("packet_get", { id }));
    if (g) editPacket(g);
  }

  // the packet being edited: pk; an input's data-p is its path in pk
  function setPath(path, v) {
    const parts = path.split(".");
    let o = pk;
    for (let i = 0; i < parts.length - 1; i++) o = o[parts[i]];
    o[parts[parts.length - 1]] = v;
    dirty = true;
  }
  function inp(path, label, v, extra) {
    return "<label" + (extra && extra.wide ? " class='wide'" : "") + ">" + esc(label) +
      (extra && extra.area ? "<textarea data-p='" + path + "'" + (extra.off ? " disabled" : "") + ">" + esc(v) + "</textarea>" :
        extra && extra.opts ? "<select data-p='" + path + "'" + (extra.off ? " disabled" : "") + ">" + extra.opts.map((x) => "<option" + (x === v ? " selected" : "") + ">" + esc(x) + "</option>").join("") + "</select>" :
          "<input data-p='" + path + "' value='" + esc(v == null ? "" : v) + "'" + (extra && extra.num ? " inputmode='decimal'" : "") +
          (extra && extra.date ? " placeholder='2026-12-14'" : "") + (extra && extra.off ? " disabled" : "") + ">") + "</label>";
  }

  function editPacket(g) {
    pk = g.packet; thumbs = g.thumbs || {}; lists = g;
    drawPacket();
    const t = g.totals, w = g.waiting;
    say(pk.made ? "Last made " + pk.made + "." + (w.selections + w.change_orders ? " Waiting on the homeowner: " + (w.selections + w.change_orders) + "." : "") +
      (t.picked ? " Selections " + (t.difference > 0 ? money(t.difference) + " over" : t.difference < 0 ? money(-t.difference) + " under" : "on") + " the allowances." : "") :
      "Fill in what the homeowner should see, then Make Packet.");
  }

  function drawPacket() {
    const p = pk;
    const S = lists;
    let h = "<div class='bar'><button type='button' class='main' data-x='save'>Save</button><button type='button' class='main' data-x='make'>Make Packet</button>" +
      "<button type='button' data-x='reply'>Read a Reply</button><button type='button' data-x='pdf'>Decisions PDF</button><button type='button' data-x='back'>Back</button>" +
      (p.id && p.created ? "<button type='button' class='del' data-x='del'>Remove</button>" : "") + "</div>";
    h += "<div class='grid'>" + inp("project", "Project *", p.project) + inp("client", "Homeowner", p.client) + inp("client_email", "Homeowner's email", p.client_email) +
      inp("address", "Job address", p.address) + inp("contract", "Contract amount $", p.contract, { num: 1 }) +
      "<label>Colour<input type='color' data-p='color' value='" + esc(p.color) + "'></label>" +
      inp("welcome", "A note at the top", p.welcome, { wide: 1, area: 1 }) +
      inp("pay_how", "How to pay you (check, bank transfer… no payments are taken in the packet)", p.pay_how, { wide: 1, area: 1 }) + "</div>";
    // selections
    h += "<h4>Selections</h4><div class='s'>Each selection lists the options the homeowner picks from. The packet shows each price against the allowance.</div>";
    p.selections.forEach((s, i) => {
      h += "<div class='card'><div class='grid'>" + inp("selections." + i + ".category", "What (flooring, tile…)", s.category) +
        inp("selections." + i + ".location", "Where", s.location) + inp("selections." + i + ".allowance", "Allowance $", s.allowance, { num: 1 }) +
        inp("selections." + i + ".due", "Choose by", s.due, { date: 1 }) + inp("selections." + i + ".note", "Note", s.note, { wide: 1 }) + "</div>";
      if (s.choice) h += "<div class='s' style='margin-top:6px'><b>Chosen: " + esc(s.choice.name) + "</b> " + money(s.choice.price) + (s.choice.by ? " by " + esc(s.choice.by) : "") + (s.choice.note ? " · " + esc(s.choice.note) : "") + "</div>";
      s.options.forEach((o, j) => {
        const q = "selections." + i + ".options." + j;
        h += "<div class='opt'><div class='grid'>" + inp(q + ".name", "Option", o.name) + inp(q + ".price", "Price $", o.price, { num: 1 }) +
          inp(q + ".description", "Details (brand, colour, size)", o.description, { wide: 1 }) + "</div><div class='bar'>" +
          (o.photo && thumbs[o.photo] ? "<img class='thumb' alt='' src='" + thumbs[o.photo] + "'>" : "") +
          "<button type='button' class='sm' data-ph='" + q + "'>" + (o.photo ? "Change Photo" : "Add a Photo") + "</button>" +
          (o.photo ? "<button type='button' class='sm' data-unph='" + q + "'>No Photo</button>" : "") +
          "<button type='button' class='sm del' data-rm='selections." + i + ".options." + j + "'>Remove Option</button></div></div>";
      });
      h += "<div class='bar'><button type='button' class='sm' data-add='selections." + i + ".options'>Add an Option</button>" +
        "<button type='button' class='sm del' data-rm='selections." + i + "'>Remove Selection</button></div></div>";
    });
    h += "<div class='bar'><button type='button' data-add='selections'>Add a Selection</button></div>";
    // change orders
    h += "<h4>Change orders</h4><div class='s'>Only change orders set to Sent are asked in the packet; Draft ones stay out. A signed change order can't be reworded: add a new one, or set it to Void.</div>";
    p.change_orders.forEach((c, i) => {
      const off = !!(c.signed && c.status === "Approved");
      const q = "change_orders." + i;
      h += "<div class='card'><div class='grid'>" + inp(q + ".number", "Number", c.number, { off }) + inp(q + ".title", "Title", c.title, { off }) +
        inp(q + ".amount", "Amount $ (a credit is negative)", c.amount, { num: 1, off }) + inp(q + ".days", "Days added", c.days, { num: 1, off }) +
        inp(q + ".status", "Status", c.status, { opts: off ? ["Approved", "Void"] : S.co_status }) +
        inp(q + ".description", "What changes and why", c.description, { wide: 1, area: 1, off }) + "</div>" +
        (c.signed ? "<div class='s' style='margin-top:6px'><b>" + esc(c.signed.decision) + " by " + esc(c.signed.name) + "</b> " + esc(c.signed.at) +
          (c.signed.image ? " <img alt='signature' style='height:34px;vertical-align:middle;background:#fff' src='" + c.signed.image + "'>" : "") + "</div>" : "") +
        (off ? "" : "<div class='bar'><button type='button' class='sm del' data-rm='" + q + "'>Remove</button></div>") + "</div>";
    });
    h += "<div class='bar'><button type='button' data-add='change_orders'>Add a Change Order</button></div>";
    // schedule
    h += "<h4>Schedule</h4>";
    p.schedule.forEach((x, i) => {
      const q = "schedule." + i;
      h += "<div class='card'><div class='grid'>" + inp(q + ".what", "What", x.what) + inp(q + ".start", "Start", x.start, { date: 1 }) +
        inp(q + ".finish", "Finish", x.finish, { date: 1 }) + inp(q + ".status", "Status", x.status, { opts: S.schedule_status }) +
        inp(q + ".note", "Note", x.note) + "</div><div class='bar'><button type='button' class='sm del' data-rm='" + q + "'>Remove</button></div></div>";
    });
    h += "<div class='bar'><button type='button' data-add='schedule'>Add a Step</button></div>";
    // updates
    h += "<h4>Updates and photos</h4>";
    p.updates.forEach((u, i) => {
      const q = "updates." + i;
      h += "<div class='card'><div class='grid'>" + inp(q + ".date", "Date", u.date, { date: 1 }) + inp(q + ".text", "What happened", u.text, { wide: 1, area: 1 }) +
        "</div><div class='bar'>" + u.photos.map((n, k) => (thumbs[n] ? "<img class='thumb' alt='' src='" + thumbs[n] + "'>" : "") +
          "<button type='button' class='sm' data-rm='" + q + ".photos." + k + "'>×</button>").join("") +
        (u.photos.length < 8 ? "<button type='button' class='sm' data-upph='" + i + "'>Add Photos</button>" : "") +
        "<button type='button' class='sm del' data-rm='" + q + "'>Remove Update</button></div></div>";
    });
    h += "<div class='bar'><button type='button' data-add='updates'>Add an Update</button></div>";
    // payments
    h += "<h4>Payments</h4><div class='s'>What is due and when, for the homeowner to see. QuantiSheet doesn't take payments.</div>";
    p.payments.forEach((x, i) => {
      const q = "payments." + i;
      h += "<div class='card'><div class='grid'>" + inp(q + ".what", "For", x.what) + inp(q + ".amount", "Amount $", x.amount, { num: 1 }) +
        inp(q + ".due", "Due", x.due, { date: 1 }) + inp(q + ".status", "Status", x.status, { opts: S.pay_status }) +
        "</div><div class='bar'><button type='button' class='sm del' data-rm='" + q + "'>Remove</button></div></div>";
    });
    h += "<div class='bar'><button type='button' data-add='payments'>Add a Payment</button></div>";
    if (p.replies && p.replies.length) {
      h += "<h4>Replies</h4><div class='act'>" + p.replies.slice().reverse().map((r) => "<div>" + esc(r.at) + " · " + esc(r.from) + ": " +
        esc((r.applied || []).join("; ") || "nothing new") + (r.questions ? " · “" + esc(r.questions) + "”" : "") + "</div>").join("") + "</div>";
    }
    const b = body();
    const top = b.scrollTop;
    b.innerHTML = h;
    b.scrollTop = top;
    for (const el of b.querySelectorAll("[data-p]")) {
      el.addEventListener(el.tagName === "SELECT" || el.type === "color" ? "change" : "input", () => setPath(el.dataset.p, el.value));
    }
    const NEW = {
      selections: () => ({ category: "", location: "", allowance: null, due: "", note: "", options: [], choice: null }),
      options: () => ({ id: "", name: "", price: null, description: "", photo: "" }),
      change_orders: () => ({ number: String(p.change_orders.length + 1), title: "", description: "", amount: null, days: 0, status: "Draft", signed: null }),
      schedule: () => ({ what: "", start: "", finish: "", status: "Planned", note: "" }),
      updates: () => ({ date: new Date().toISOString().slice(0, 10), text: "", photos: [] }),
      payments: () => ({ what: "", amount: null, due: "", status: "Upcoming" }),
    };
    for (const el of b.querySelectorAll("[data-add]")) {
      el.addEventListener("click", () => {
        const parts = el.dataset.add.split(".");
        let o = pk;
        for (const k of parts) o = o[k];
        o.push(NEW[parts[parts.length - 1]]());
        dirty = true;
        drawPacket();
      });
    }
    for (const el of b.querySelectorAll("[data-rm]")) {
      el.addEventListener("click", () => {
        const parts = el.dataset.rm.split(".");
        let o = pk;
        for (let i = 0; i < parts.length - 1; i++) o = o[parts[i]];
        o.splice(Number(parts[parts.length - 1]), 1);
        dirty = true;
        drawPacket();
      });
    }
    const getAt = (path) => path.split(".").reduce((o, k) => o[k], pk);
    for (const el of b.querySelectorAll("[data-ph]")) el.addEventListener("click", () => addPhoto((n) => { getAt(el.dataset.ph).photo = n; }));
    for (const el of b.querySelectorAll("[data-unph]")) el.addEventListener("click", () => { getAt(el.dataset.unph).photo = ""; dirty = true; drawPacket(); });
    for (const el of b.querySelectorAll("[data-upph]")) el.addEventListener("click", () => addPhoto((n) => { const u = pk.updates[Number(el.dataset.upph)]; if (u.photos.length < 8) u.photos.push(n); }, true));
    b.querySelector("[data-x=back]").addEventListener("click", () => { if (dirty && !confirmLeave()) return; dirty = false; pk = null; packetsTab(); });
    b.querySelector("[data-x=save]").addEventListener("click", () => savePacket());
    b.querySelector("[data-x=make]").addEventListener("click", makePacket);
    b.querySelector("[data-x=reply]").addEventListener("click", async () => { if (dirty && !(await savePacket())) return; readReply(); });
    b.querySelector("[data-x=pdf]").addEventListener("click", async () => {
      if (!(await savePacket(true))) return;
      const out = "/tmp/qs-decisions.pdf";
      const r = await run(() => call("packet_pdf", { id: pk.id, out }));
      if (r) { await share(await window.QSPy.readFile(out), r.file, "application/pdf"); say("Saved " + r.file + "."); }
    });
    const del = b.querySelector("[data-x=del]");
    if (del) {
      let sure = false;
      del.addEventListener("click", async () => {
        if (!sure) { sure = true; del.textContent = "Remove - sure?"; say("Press Remove again to delete this packet and its replies from this device.", true); return; }
        if (await run(() => call("packet_remove", { id: pk.id }))) { dirty = false; pk = null; await packetsTab(); say("Removed."); }
      });
    }
  }

  async function addPhoto(put, many) {
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = "image/png,image/jpeg"; inp.multiple = !!many;
    inp.addEventListener("change", async () => {
      const files = Array.from(inp.files || []).slice(0, 8);
      if (!files.length) return;
      say("Keeping the photo" + (files.length > 1 ? "s" : "") + "…");
      for (const f of files) {
        const path = "/tmp/hw-pick" + (/\.png$/i.test(f.name) ? ".png" : ".jpg");
        const bytes = new Uint8Array(await f.arrayBuffer());
        const got = await run(() => call("packet_photo", { path }, { [path]: bytes }));
        if (!got) return;
        thumbs[got.photo] = got.thumb;
        put(got.photo);
      }
      dirty = true;
      drawPacket();
      say("Photo kept. Save to keep it with the packet.");
    });
    inp.click();
  }

  async function savePacket(quiet) {
    const g = await run(() => call("packet_save", { packet: pk }));
    if (!g) return null;
    dirty = false;
    pk = g.packet; thumbs = Object.assign(thumbs, g.thumbs); lists = g;
    drawPacket();
    if (!quiet) say("Saved.");
    return g;
  }

  async function makePacket() {
    const g = await savePacket(true);
    if (!g) return;
    const out = "/tmp/qs-packet.html";
    const r = await run(() => call("packet_make", { id: pk.id, out }));
    if (!r) return;
    const shared = await share(await window.QSPy.readFile(out), r.file, "text/html");
    pk.made = new Date().toISOString().slice(0, 10);
    say((shared ? "Shared " : "Saved ") + r.file + " (" + Math.max(1, Math.round(r.bytes / 1024)) + " KB). Send it to the homeowner by email or text; it opens in any browser. " +
      (r.asks ? r.asks + " thing" + (r.asks === 1 ? "" : "s") + " for them to answer." : "Nothing for them to answer: it's an update.") +
      (r.drafts ? " " + r.drafts + " change order" + (r.drafts === 1 ? " is" : "s are") + " still Draft and left out." : ""));
  }

  // ---- the buttons ----------------------------------------------------------
  const TIP = "Leads from first call to signed job, with follow-ups due and ready-written emails; homeowner packets with selections, " +
    "change orders to sign, the schedule and photo updates, answered in any browser with no account";

  function startScreen() {
    const tools = document.getElementById("qsWelcomeTools");
    if (!tools || document.getElementById("qsWebHomeBig")) return;
    const near = document.getElementById("qsWebBidBoardBig") || document.getElementById("qsWebCalcBig");
    const b = (near || document.createElement("button")).cloneNode(false);
    b.id = "qsWebHomeBig"; b.type = "button"; b.textContent = NAME; b.title = TIP;
    b.addEventListener("click", () => open("leads"));
    if (near) near.after(b); else tools.appendChild(b);
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    startScreen();
    new MutationObserver(startScreen).observe(document.body, { childList: true });
    // beside the Bid Board (web-bidboard.js)
    let anchor = null;
    for (let i = 0; i < 70 && !anchor; i++) {
      anchor = document.getElementById("qsWebBidBoard") || (i > 50 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebHome")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebHome"; b.textContent = NAME; b.title = TIP;
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsHomeMenu")) {
      const m = document.createElement("button");
      m.id = "qsHomeMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = TIP;
      m.innerHTML = "<span>" + NAME + "</span>";
      m.addEventListener("click", () => {
        const app = window.PDFViewerApplication;
        if (app.secondaryToolbar && app.secondaryToolbar.close) app.secondaryToolbar.close();
        open();
      });
      const after = document.getElementById("qsBidBoardMenu") || document.getElementById("qsBidPrepMenu") || document.getElementById("secondaryPrint");
      if (after && menu.contains(after)) after.after(m);
      else menu.insertBefore(m, menu.firstChild);
    }
    const a2 = document.getElementById("qsWebBidBoard2") || document.getElementById("qsWebBidPrep2");
    if (a2 && !document.getElementById("qsWebHome2")) {
      const b2 = a2.cloneNode(false);
      b2.id = "qsWebHome2"; b2.textContent = NAME; b2.title = TIP;
      b2.addEventListener("click", () => open());
      a2.after(b2);
    }
  }

  window.QSHome = { open, close, tab: () => tab };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 120), 0)).catch((e) => console.error("leads & homeowners:", e));
  });
})();
