// QuantiSheet on the web - Bid Board (Dec 11): the desktop's Bid Board
// (app/bidboard.py and app/whyus.py through app/webapi_bidboard.py and
// web-py.js) on a computer, an iPad, an iPhone or an Android phone. The
// board and the Why Us profile are kept in this browser's own storage
// with the rest of the per-user settings; nothing is uploaded.
//
//   Bids        every invitation and bid: who, when, public or private,
//               our number, its status - and, for a lost bid, why. Each
//               bid keeps the notes of the meeting with the decision
//               maker (what matters most, how bids are judged, who else
//               is bidding, what would make a bidder stand out).
//   Hit Rate    won / (won + lost), by GC, public / private, trade,
//               state, estimator, month or job size, and why we lost
//   Why Us      the proposal's Why Us section: about us, certifications,
//               awards, customer quotes, past projects with a photo -
//               written once, on every proposal (Estimate > Proposal)
// No PDF is needed: the first screen has a Bid Board button too.
(function () {
  "use strict";
  let box = null, busy = false, tab = "bids", show = "open";
  let lists = null, items = [], hitBy = "gc", prof = null;

  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function money(v) {
    if (v === null || v === undefined || v === "") return "";
    const n = Number(v);
    return isFinite(n) ? "$" + n.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 }) : "";
  }
  function pct(v) { return v === null || v === undefined ? "not enough yet" : (Math.round(Number(v) * 10) / 10) + "%"; }
  const OPEN = ["Undecided", "Accepted", "Submitted"];
  const BADGE = { Won: "won", Lost: "lost", Declined: "dec", Submitted: "sub", Accepted: "acc" };

  function css() {
    if (document.getElementById("qsBidBoardCss")) return;
    const s = document.createElement("style");
    s.id = "qsBidBoardCss";
    s.textContent =
      "#qsBidBoard{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsBidBoard .box{background:#f6f7f8;border-radius:14px;width:min(1000px,97vw);height:min(800px,94vh);display:flex;flex-direction:column;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsBidBoard .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 8px;background:#fff}" +
      "#qsBidBoard .hd b{font-size:19px;margin-right:auto}" +
      "#qsBidBoard .tabs{display:flex;gap:6px;padding:0 18px 10px;background:#fff;border-bottom:1px solid #e5e7eb;overflow-x:auto}" +
      "#qsBidBoard button,#qsBidBoard select,#qsBidBoard input,#qsBidBoard textarea{font:14px system-ui,-apple-system,'Segoe UI',sans-serif}" +
      "#qsBidBoard button{height:34px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;font-weight:600;cursor:pointer;flex:none}" +
      "#qsBidBoard button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}" +
      "#qsBidBoard button.on{background:#e3f0ed;border-color:#0e6a60;color:#0e6a60}" +
      "#qsBidBoard button.del{color:#b3261e}" +
      "#qsBidBoard button:disabled{opacity:.45;cursor:default}" +
      "#qsBidBoard .msg{padding:8px 18px 4px;color:#5f6470;font-size:13px;min-height:18px}#qsBidBoard .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsBidBoard .body{flex:1;overflow:auto;padding:4px 18px 18px;-webkit-overflow-scrolling:touch}" +
      "#qsBidBoard .bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 10px}" +
      "#qsBidBoard .card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:10px 12px;margin:0 0 8px;cursor:pointer}" +
      "#qsBidBoard .card .t{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}#qsBidBoard .card .t b{font-size:15px;margin-right:auto}" +
      "#qsBidBoard .card .s{color:#5f6470;font-size:13px}" +
      "#qsBidBoard .tag{display:inline-block;border-radius:999px;padding:1px 9px;font-size:12px;font-weight:600;background:#eef0f2;color:#3a3f47}" +
      "#qsBidBoard .tag.won{background:#d7f2dd;color:#14532d}#qsBidBoard .tag.lost{background:#fde2e0;color:#8a1c14}" +
      "#qsBidBoard .tag.dec{background:#e6e6e6;color:#3a3f47}#qsBidBoard .tag.sub{background:#d8ebfb;color:#0b4a7a}#qsBidBoard .tag.acc{background:#fff1bd;color:#5c4400}" +
      "#qsBidBoard .tag.same{background:#ffe1aa;color:#5c3a00}" +
      "#qsBidBoard form{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px 12px}" +
      "#qsBidBoard form label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:#5f6470}" +
      "#qsBidBoard form label.wide{grid-column:1/-1}" +
      "#qsBidBoard form input,#qsBidBoard form select,#qsBidBoard form textarea{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 8px;background:#fff;color:#16181d;box-sizing:border-box;width:100%}" +
      "#qsBidBoard form textarea{height:64px;padding:6px 8px}" +
      "#qsBidBoard form h4{grid-column:1/-1;margin:10px 0 0;font-size:14px;color:#0e6a60}" +
      "#qsBidBoard form .hint{grid-column:1/-1;font-size:12px;color:#5f6470;margin-top:-4px}" +
      "#qsBidBoard table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e5e7eb;border-radius:10px;overflow:hidden;margin:0 0 14px}" +
      "#qsBidBoard th,#qsBidBoard td{padding:7px 10px;border-bottom:1px solid #eef0f2;text-align:left;white-space:nowrap}" +
      "#qsBidBoard td.n,#qsBidBoard th.n{text-align:right}#qsBidBoard tr.all td{font-weight:700;background:#f6f7f8}" +
      "#qsBidBoard .tbl{overflow-x:auto}" +
      "#qsBidBoard .proj{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:10px;margin:0 0 8px;display:grid;grid-template-columns:1fr;gap:6px}" +
      "#qsBidBoard .proj .r{display:flex;gap:8px;flex-wrap:wrap;align-items:center}" +
      "#qsBidBoard .proj input,#qsBidBoard .proj textarea,#qsBidBoard .why textarea{width:100%;box-sizing:border-box;border:1px solid #d1d5db;border-radius:8px;padding:6px 8px}" +
      "#qsBidBoard .why label{display:block;font-size:12px;color:#5f6470;margin:8px 0 3px}#qsBidBoard .why textarea{min-height:64px}" +
      "@media (max-width: 700px){#qsBidBoard .box{width:100vw;height:100vh;border-radius:0}#qsBidBoard .hd{padding:12px 12px 6px}" +
      "#qsBidBoard .tabs{padding:0 12px 8px}#qsBidBoard .msg{padding:8px 12px 4px}#qsBidBoard .body{padding:4px 12px 14px}}" +
      "@media (pointer: coarse){#qsBidBoard button,#qsBidBoard select,#qsBidBoard form input{min-height:44px;font-size:16px}" +
      "#qsBidBoard form textarea,#qsBidBoard .why textarea,#qsBidBoard .proj input{font-size:16px}}" +
      // an iPad's top row is full: there Bid Board is in the >> menu; a
      // phone has it in More tools
      "html body.qsTablet #qsWebBidBoard{display:none!important}" +
      "html body.qsPhone #qsWebBidBoard2{display:none!important}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebBidBoard{display:none!important}}";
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

  // ---- the window ------------------------------------------------------
  function open(which) {
    css();
    close();
    if (which) tab = which;
    box = document.createElement("div");
    box.id = "qsBidBoard";
    box.innerHTML = "<div class='box' role='dialog' aria-label='Bid Board'><div class='hd'><b>Bid Board</b>" +
      "<button type='button' data-x='close'>Close</button></div>" +
      "<div class='tabs'><button type='button' data-t='bids'>Bids</button><button type='button' data-t='hit'>Hit Rate</button>" +
      "<button type='button' data-t='why'>Why Us</button></div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    box.querySelector("[data-x=close]").addEventListener("click", close);
    for (const b of box.querySelectorAll("[data-t]")) b.addEventListener("click", () => go(b.dataset.t));
    return go(tab);
  }

  function close() { if (box) { box.remove(); box = null; } }

  function go(t) {
    tab = t;
    for (const b of box.querySelectorAll("[data-t]")) b.classList.toggle("on", b.dataset.t === t);
    say("");
    return t === "hit" ? hitTab() : t === "why" ? whyTab() : bidsTab();
  }

  function body() { return box.querySelector(".body"); }

  // ---- bids --------------------------------------------------------------
  async function bidsTab() {
    say("Loading…");
    const got = await run(() => call("board_list"));
    if (!got || !box) return null;
    lists = got; items = got.items;
    say("");
    const shown = show === "open" ? items.filter((o) => OPEN.includes(o.status)) : items;
    const b = body();
    b.innerHTML = "<div class='bar'><button type='button' class='main' data-x='add'>Add a Bid</button>" +
      "<select data-x='show' aria-label='Show'><option value='open'>Open bids</option><option value='all'>Everything</option></select>" +
      "<span class='s'>" + shown.length + " shown of " + items.length + "</span></div><div class='list'></div>";
    b.querySelector("[data-x=show]").value = show;
    b.querySelector("[data-x=show]").addEventListener("change", (e) => { show = e.target.value; bidsTab(); });
    b.querySelector("[data-x=add]").addEventListener("click", () => edit(null));
    const list = b.querySelector(".list");
    if (!shown.length) {
      list.innerHTML = "<div class='card' style='cursor:default'>" + (items.length ?
        "No open bids. Show Everything to see the decided ones." :
        "Nothing on the board yet. Add a Bid for each invitation you get, mark it Won or Lost when you hear, and the Hit Rate tab shows where you win.") + "</div>";
    }
    for (const o of shown) {
      const c = document.createElement("div");
      c.className = "card";
      const met = o.meeting ? "<span class='tag'>Met client</span>" : "";
      const why = o.status === "Lost" && o.lost_reason ? " (" + esc(o.lost_reason.toLowerCase()) + ")" : "";
      c.innerHTML = "<div class='t'><b>" + esc(o.project) + "</b>" + met +
        (o.same ? "<span class='tag same' title='The same project from more than one GC'>" + esc(o.same) + "</span>" : "") +
        "<span class='tag " + (BADGE[o.status] || "") + "'>" + esc(o.status) + why + "</span></div>" +
        "<div class='s'>" + [o.gc, o.trade, o.sector, o.location, o.due ? "due " + o.due + (o.due_time ? " " + o.due_time : "") : "",
          money(o.amount), o.estimator].filter(Boolean).map(esc).join(" · ") + "</div>";
      c.addEventListener("click", () => edit(o));
      list.appendChild(c);
    }
    return shown;
  }

  const FORM = [["project", "Project *"], ["gc", "GC (who invited us)"], ["trade", "Trade / scope"],
    ["sector", "Public or private", "sel"], ["location", "City, state"], ["address", "Address"],
    ["due", "Bid due (date)", "date"], ["due_time", "Bid due (time)"], ["job_walk", "Job walk (date and time)"],
    ["rfi_due", "Questions due (date)", "date"], ["estimator", "Estimator"], ["amount", "Our bid $"],
    ["status", "Status", "sel"], ["lost_reason", "If lost: why", "sel"], ["lost_note", "If lost: note"],
    ["notes", "Notes (ours)", "wide"]];

  function edit(o) {
    const cur = Object.assign({ status: "Undecided" }, o || {});
    const m = cur.meeting || {};
    const opts = { sector: [""].concat(lists.sectors), status: lists.statuses, lost_reason: [""].concat(lists.lost_reasons) };
    let h = "<form>";
    for (const [k, label, kind] of FORM) {
      const v = cur[k] == null ? "" : String(cur[k]);
      if (kind === "sel") {
        h += "<label>" + esc(label) + "<select name='" + k + "'>" + opts[k].map((x) =>
          "<option" + (x === v ? " selected" : "") + ">" + esc(x) + "</option>").join("") + "</select></label>";
      } else if (kind === "wide") {
        h += "<label class='wide'>" + esc(label) + "<textarea name='" + k + "'>" + esc(v) + "</textarea></label>";
      } else {
        h += "<label>" + esc(label) + "<input name='" + k + "'" + (kind === "date" ? " placeholder='2026-12-04 or 12/4/2026'" : "") +
          (k === "amount" ? " inputmode='decimal'" : "") + " value='" + esc(v) + "'></label>";
      }
    }
    h += "<h4>Client meeting</h4><div class='hint'>Meet the person who decides, face to face if you can, and ask what the " +
      "invitation doesn't say. The notes stay with this bid; they are never printed on a proposal.</div>";
    for (const [k, q] of lists.meeting) {
      const v = m[k] || "";
      h += (k === "with" || k === "date") ?
        "<label>" + esc(q) + "<input name='m_" + k + "' value='" + esc(v) + "'></label>" :
        "<label class='wide'>" + esc(q) + "<textarea name='m_" + k + "'>" + esc(v) + "</textarea></label>";
    }
    h += "</form><div class='bar' style='margin-top:12px'><button type='button' class='main' data-x='save'>Save</button>" +
      "<button type='button' data-x='back'>Back</button>" + (cur.id ? "<button type='button' class='del' data-x='del'>Remove</button>" : "") + "</div>";
    const b = body();
    b.innerHTML = h;
    b.scrollTop = 0;
    const form = b.querySelector("form");
    const lostOn = () => {
      const on = form.status.value === "Lost";
      form.lost_reason.disabled = !on; form.lost_note.disabled = !on;
    };
    form.status.addEventListener("change", lostOn);
    lostOn();
    let warned = "";
    b.querySelector("[data-x=back]").addEventListener("click", () => bidsTab());
    b.querySelector("[data-x=save]").addEventListener("click", async () => {
      const item = Object.assign({}, cur);
      const meeting = {};
      for (const el of form.querySelectorAll("[name]")) {
        if (el.name.startsWith("m_")) meeting[el.name.slice(2)] = el.value;
        else item[el.name] = el.disabled ? "" : el.value;
      }
      item.meeting = meeting;
      // one warning when it looks like a project already on the board
      if (!item.id) {
        const name = (item.project || "").trim().toLowerCase();
        const same = items.filter((x) => x.project.trim().toLowerCase() === name && name);
        const sig = same.map((x) => x.id).join(",");
        if (same.length && warned !== sig) {
          warned = sig;
          say("\"" + item.project + "\" is already on the board (" + same.map((x) => (x.gc || "no GC") + ", " + x.status).join("; ") +
              "). Save again to keep both - price it once and send every GC the same number.", true);
          return;
        }
      }
      const got = await run(() => call("board_save", { item }));
      if (!got) return;
      await bidsTab();
      say("Saved \"" + got.item.project + "\".");
    });
    const del = b.querySelector("[data-x=del]");
    if (del) {
      let sure = false;
      del.addEventListener("click", async () => {
        if (!sure) { sure = true; del.textContent = "Remove - sure?"; say("Tap Remove again to take it off the board. This can't be undone.", true); return; }
        const got = await run(() => call("board_remove", { id: cur.id }));
        if (got) { await bidsTab(); say("Removed."); }
      });
    }
  }

  // ---- hit rate ----------------------------------------------------------
  async function hitTab() {
    say("Loading…");
    const got = await run(() => call("board_hit", { by: hitBy }));
    if (!got || !box) return null;
    say("");
    const b = body();
    let h = "<div class='bar'><b>Hit rate by</b><select data-x='by' aria-label='Group by'>" +
      got.by.map(([k, l]) => "<option value='" + esc(k) + "'>" + esc(l) + "</option>").join("") +
      "</select><span class='s'>Hit rate = won ÷ (won + lost). Waiting and declined bids are shown, not counted.</span></div>";
    if (!got.rows.length) {
      h += "<div class='card' style='cursor:default'>Mark bids Won or Lost on the Bids tab to see your hit rate.</div>";
    } else {
      h += "<div class='tbl'><table><thead><tr><th>Group</th><th class='n'>Won</th><th class='n'>Lost</th><th class='n'>Hit rate</th>" +
        "<th class='n'>Waiting</th><th class='n'>Declined</th><th class='n'>Won $</th></tr></thead><tbody>" +
        got.rows.map((r) => "<tr" + (r.label === "All bids" ? " class='all'" : "") + "><td>" + esc(r.label) + "</td><td class='n'>" + r.won +
          "</td><td class='n'>" + r.lost + "</td><td class='n'>" + pct(r.rate) + "</td><td class='n'>" + r.pending +
          "</td><td class='n'>" + r.declined + "</td><td class='n'>" + money(r.won_amount) + "</td></tr>").join("") + "</tbody></table></div>";
    }
    h += "<div class='bar'><b>Why we lost</b></div>";
    h += got.lost.length ? "<div class='tbl'><table><thead><tr><th>Reason</th><th class='n'>Lost</th><th class='n'>Share</th><th class='n'>Our bids $</th></tr></thead><tbody>" +
      got.lost.map((r) => "<tr><td>" + esc(r.reason) + "</td><td class='n'>" + r.n + "</td><td class='n'>" + pct(r.pct) + "</td><td class='n'>" +
        money(r.amount) + "</td></tr>").join("") + "</tbody></table></div>" :
      "<div class='card' style='cursor:default'>Nothing yet. When you mark a bid Lost, pick why.</div>";
    if (got.months.length) {
      h += "<div class='bar'><b>Bids per month</b></div><div class='tbl'><table><thead><tr><th>Month</th><th class='n'>Bids sent</th>" +
        "<th class='n'>Won</th><th class='n'>Lost</th></tr></thead><tbody>" + got.months.map((r) => "<tr><td>" + esc(r.month) +
        "</td><td class='n'>" + r.submitted + "</td><td class='n'>" + r.won + "</td><td class='n'>" + r.lost + "</td></tr>").join("") + "</tbody></table></div>";
    }
    b.innerHTML = h;
    const sel = b.querySelector("[data-x=by]");
    sel.value = hitBy;
    sel.addEventListener("change", () => { hitBy = sel.value; hitTab(); });
    return got;
  }

  // ---- why us -------------------------------------------------------------
  async function whyTab() {
    say("Loading…");
    const got = await run(() => call("whyus_get"));
    if (!got || !box) return null;
    prof = got.profile;
    say("");
    drawWhy();
    return prof;
  }

  function drawWhy() {
    const b = body();
    const quotes = prof.quotes.map((q) => q.text + (q.who ? " | " + q.who : "")).join("\n");
    b.innerHTML = "<div class='why'><div class='s'>What isn't the price: written once, it goes on every proposal you make " +
      "(Estimate > Proposal), before the signatures. Each job can add its own lines or leave it off in Markups &amp; Proposal.</div>" +
      "<label>About us</label><textarea data-k='intro' placeholder='Who you are and what you do best, in a few lines'>" + esc(prof.intro) + "</textarea>" +
      "<label>Certifications and licenses (one per line)</label><textarea data-k='certifications'>" + esc(prof.certifications) + "</textarea>" +
      "<label>Awards (one per line)</label><textarea data-k='awards'>" + esc(prof.awards) + "</textarea>" +
      "<label>Customer quotes (one per line: the words | who said it)</label><textarea data-k='quotes' " +
      "placeholder='They finished two weeks early. | Pat Lee, Owner, Lee Dental'>" + esc(quotes) + "</textarea>" +
      "<label>Past projects like this</label><div class='projs'></div>" +
      "<div class='bar'><button type='button' data-x='addp'>Add a Project</button></div>" +
      "<div class='bar'><button type='button' class='main' data-x='save'>Save Why Us</button></div></div>";
    const wrap = b.querySelector(".projs");
    prof.projects.forEach((x, i) => {
      const d = document.createElement("div");
      d.className = "proj";
      d.innerHTML = "<input data-p='name' placeholder='Project name' value='" + esc(x.name) + "'>" +
        "<textarea data-p='description' placeholder='What you did, how it went'>" + esc(x.description) + "</textarea>" +
        "<div class='r'><button type='button' data-x='photo'>" + (x.photo ? "Change Photo" : "Add a Photo") + "</button>" +
        "<span class='s'>" + (x.photo ? (x.has_photo === false ? "photo missing" : "photo kept") : "no photo") + "</span>" +
        "<button type='button' class='del' data-x='rm'>Remove</button></div>";
      d.querySelector("[data-x=rm]").addEventListener("click", () => { keepTyping(); prof.projects.splice(i, 1); drawWhy(); });
      d.querySelector("[data-x=photo]").addEventListener("click", () => pickPhoto(i));
      d.dataset.i = i;
      wrap.appendChild(d);
    });
    b.querySelector("[data-x=addp]").addEventListener("click", () => {
      keepTyping();
      prof.projects.push({ id: "", name: "", description: "", photo: "" });
      drawWhy();
    });
    b.querySelector("[data-x=save]").addEventListener("click", saveWhy);
  }

  // what's typed, back into prof (before the list is drawn again)
  function keepTyping() {
    if (!box) return prof;
    for (const t of box.querySelectorAll(".why [data-k]")) {
      if (t.dataset.k === "quotes") {
        prof.quotes = t.value.split("\n").map((ln) => {
          const at = ln.indexOf("|");
          return at < 0 ? { text: ln.trim(), who: "" } : { text: ln.slice(0, at).trim(), who: ln.slice(at + 1).trim() };
        }).filter((q) => q.text);
      } else prof[t.dataset.k] = t.value;
    }
    for (const d of box.querySelectorAll(".why .proj")) {
      const x = prof.projects[Number(d.dataset.i)];
      if (!x) continue;
      for (const el of d.querySelectorAll("[data-p]")) x[el.dataset.p] = el.value;
    }
    return prof;
  }

  function pickPhoto(i) {
    const inp = document.createElement("input");
    inp.type = "file";
    inp.accept = "image/png,image/jpeg";
    inp.addEventListener("change", async () => {
      const f = inp.files && inp.files[0];
      if (!f) return;
      keepTyping();
      say("Keeping the photo…");
      const ext = /\.png$/i.test(f.name) ? ".png" : ".jpg";
      const path = "/tmp/whyus-pick" + ext;
      const bytes = new Uint8Array(await f.arrayBuffer());
      const got = await run(() => call("whyus_photo", { path }, { [path]: bytes }));
      if (!got) return;
      prof.projects[i].photo = got.photo;
      prof.projects[i].has_photo = true;
      drawWhy();
      say("Photo kept - Save Why Us to keep it with the project.");
    });
    inp.click();
  }

  async function saveWhy() {
    keepTyping();
    const got = await run(() => call("whyus_set", { profile: prof }));
    if (!got) return null;
    prof = got.profile;
    for (const x of prof.projects) x.has_photo = !!x.photo;
    drawWhy();
    say("Saved. It goes on every proposal you make from now on.");
    return prof;
  }

  // ---- the buttons ----------------------------------------------------------
  const TIP = "Every bid you send, won or lost and why; your hit rate by GC, public or private, trade and state; " +
    "client meeting notes; the proposal's Why Us section";

  function startScreen() {
    // the first screen: beside Calculators and Service tools (no PDF needed)
    const tools = document.getElementById("qsWelcomeTools");
    if (!tools || document.getElementById("qsWebBidBoardBig")) return;
    const calc = document.getElementById("qsWebCalcBig");
    const b = (calc || document.createElement("button")).cloneNode(false);
    b.id = "qsWebBidBoardBig"; b.type = "button"; b.textContent = "Bid Board"; b.title = TIP;
    b.addEventListener("click", () => open("bids"));
    if (calc) calc.after(b); else tools.appendChild(b);
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    startScreen();
    new MutationObserver(startScreen).observe(document.body, { childList: true });
    // beside Bid Prep (web-bidprep.js)
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebBidPrep") || (i > 40 && (document.getElementById("qsWebBid") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebBidBoard")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebBidBoard"; b.textContent = "Bid Board"; b.title = TIP;
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu, for the iPad (its top row has no room)
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsBidBoardMenu")) {
      const m = document.createElement("button");
      m.id = "qsBidBoardMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = TIP;
      m.innerHTML = "<span>Bid Board</span>";
      m.addEventListener("click", () => {
        const app = window.PDFViewerApplication;
        if (app.secondaryToolbar && app.secondaryToolbar.close) app.secondaryToolbar.close();
        open();
      });
      const after = document.getElementById("qsBidPrepMenu") || document.getElementById("qsPdfMenu") || document.getElementById("secondaryPrint");
      if (after && menu.contains(after)) after.after(m);
      else menu.insertBefore(m, menu.firstChild);
    }
    // the takeoff strip's copy (beside Bid Prep's own)
    const a2 = document.getElementById("qsWebBidPrep2") || document.getElementById("qsWebBid2") || document.getElementById("qsWebEstimate2");
    if (a2 && !document.getElementById("qsWebBidBoard2")) {
      const b2 = a2.cloneNode(false);
      b2.id = "qsWebBidBoard2"; b2.textContent = "Bid Board"; b2.title = TIP;
      b2.addEventListener("click", () => open());
      a2.after(b2);
    }
  }

  // a new entry filled in elsewhere (Project Analysis' Send to Bid Board,
  // Dec 22): shown in the form for the person to check and Save
  async function addFrom(o, note) {
    await open("bids");
    if (!box || !lists) return null;
    edit(Object.assign({ status: "Undecided" }, o || {}));
    if (note) say(note);
    return true;
  }

  window.QSBidBoard = { open, close, addFrom, tab: () => tab };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 80), 0)).catch((e) => console.error("bid board:", e));
  });
})();
