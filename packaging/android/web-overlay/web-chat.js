// QuantiSheet on the web - Team Chat (Dec 12): job updates to the user's
// own team chat channel, on a computer, an
// iPad, an iPhone or an Android phone. The cards are the desktop's own
// (app/chatpost.py through app/webapi.py and web-py.js).
//
//   Team Chat (computer: the top row; iPhone and Android: More tools;
//   iPad: the >> menu) > Add Channel: paste the channel's incoming
//   webhook. Channels are kept in this browser only (never uploaded).
//   - A New RFI Here pin posts "New RFI" to the channels that take it,
//     with Open on Drawing (the sheet and page).
//   - Post an Update: an update, a field report, a question or a problem
//     on site, with a link to the sheet on screen.
//   The post goes from this browser straight to the channel's webhook;
//   nothing else is sent anywhere.
(function () {
  "use strict";
  const KEY = "qsTeamChat";
  const KINDS = { chat_a: "Chat A", chat_b: "Chat B", chat_c: "Chat C" };
  const UPDATE_KINDS = [["note", "Update"], ["daily", "Field report"], ["question", "Question"], ["issue", "Problem on site"]];
  const TIP = "Team Chat: post job updates and new RFIs to your team chat channel";
  let box = null, busy = false;

  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function app() { return window.PDFViewerApplication; }

  // ---- what this browser keeps ----------------------------------------------
  function load() {
    try {
      const c = JSON.parse(localStorage.getItem(KEY) || "{}");
      c.channels = Array.isArray(c.channels) ? c.channels : [];
      return c;
    } catch (e) { return { channels: [] }; }
  }
  function store(c) { try { localStorage.setItem(KEY, JSON.stringify(c)); } catch (e) { /* private mode */ } }
  function wants(ev) { return load().channels.some((ch) => (ch.events || []).indexOf(ev) >= 0); }

  // the same check as the desktop's (chatpost.kind_of), here so adding a
  // channel needs no engine
  function kindOf(url) {
    let u;
    try { u = new URL(String(url || "").trim()); } catch (e) { return ""; }
    if (u.protocol !== "https:" || u.username || u.password) return "";
    const h = u.hostname.toLowerCase(), p = u.pathname;
    const X = window.QSExt || {};
    if (h === X.CHAT_A_HOST && p.indexOf(X.CHAT_A_PATH) === 0) return "chat_a";
    if (h === X.CHAT_C_HOST && p.indexOf(X.CHAT_C_PATH) === 0 && /\/messages$/.test(p)) return "chat_c";
    if ((X.CHAT_B_HOST_ENDS || []).some((e) => h.endsWith(e)) &&
        /\/(workflows|webhookb2|automations)\//.test(p)) return "chat_b";
    return "";
  }

  // ---- the sheet on screen --------------------------------------------------
  function here() {
    const a = app();
    const file = (window.QSWeb && window.QSWeb.name && window.QSWeb.name()) || (a && a._title) || "";
    const page = a && a.pdfDocument ? a.page : null;
    let sheet = "";
    try {
      const lab = a && a.pdfViewer && a.pdfViewer.currentPageLabel;
      if (lab && String(lab) !== String(page)) sheet = String(lab);
    } catch (e) { /* no labels */ }
    return { file: /\.pdf$/i.test(file) ? file : (file ? file + ".pdf" : ""), page, sheet,
             job: (file || "").replace(/\.pdf$/i, "") };
  }

  // ---- sending --------------------------------------------------------------
  async function card(kind, c, ch) {
    await window.QSPy.ready();
    return (await window.QSPy.call("chat_card", { kind, card: c, people: load().people || {}, mention: (ch && ch.mention) || "" })).body;
  }

  // Chat A's webhooks don't answer a browser's CORS check, so a JSON post
  // from a page fails there; sent as plain text with no-cors it arrives
  // (Chat A reads the JSON) but the page can't see the answer.
  async function send(ch, body) {
    try {
      const r = await fetch(ch.url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!r.ok) {
        const t = (await r.text().catch(() => "")).slice(0, 160);
        throw new Error((r.status === 404 || r.status === 403 || r.status === 410)
          ? "the channel refused it (" + r.status + "): the webhook was removed or its address is wrong"
          : "the chat answered " + r.status + (t ? ": " + t : ""));
      }
      return { ok: true };
    } catch (e) {
      if (e && e.message && /answered|refused/.test(e.message)) throw e;
      if (ch.kind === "chat_a" || ch.kind === "chat_b") {
        await fetch(ch.url, { method: "POST", mode: "no-cors", body: JSON.stringify(body) });
        return { ok: true, unconfirmed: true };
      }
      throw new Error(navigator.onLine === false ? "no connection" : "the browser couldn't reach the chat (" + (e && e.message) + ")");
    }
  }

  async function postTo(ch, c) {
    const body = await card(ch.kind, c, ch);
    return send(ch, body);
  }

  // a New RFI Here pin (web-rfipin.js fires qsrfipinned)
  async function onPinned(ev) {
    const d = ev.detail || {};
    const chans = load().channels.filter((ch) => (ch.events || []).indexOf("rfi_new") >= 0);
    if (!chans.length) return;
    const h = here();
    const c = { type: "rfi_new", job: h.job, number: d.number, id: d.id, title: d.title || "", question: d.question || "",
                assigned: d.assigned || "", due: d.due || "", sheet: d.sheet || "", page: d.page, file: h.file };
    const sent = [], bad = [];
    for (const ch of chans) {
      try { await postTo(ch, c); sent.push(ch.name); } catch (e) { bad.push(ch.name + ": " + e.message); }
    }
    toast(sent.length ? d.number + " posted to " + sent.join(", ") + "." + (bad.length ? " Not to " + bad.join("; ") : "")
      : "Team Chat: not posted - " + bad.join("; "));
  }

  // ---- the window -----------------------------------------------------------
  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsChat{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsChat .box{background:#f6f7f8;border-radius:14px;width:min(640px,97vw);max-height:94vh;display:flex;flex-direction:column;overflow:hidden;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsChat .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 10px;background:#fff;border-bottom:1px solid #e5e7eb}" +
      "#qsChat .hd .ttl{margin-right:auto}#qsChat .hd b{font-size:19px}#qsChat .hd .sub{color:#5f6470;font-size:13px}" +
      "#qsChat .bd{padding:6px 18px 14px;overflow:auto;-webkit-overflow-scrolling:touch}" +
      "#qsChat h3{font-size:14px;margin:14px 0 6px;color:#0e6a60}" +
      "#qsChat .sec{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:10px 14px;margin:6px 0}" +
      "#qsChat .ch{display:flex;gap:10px;align-items:center;padding:8px 0;border-top:1px solid #eef0f2}#qsChat .ch:first-child{border-top:none}" +
      "#qsChat .ch .w{flex:1;min-width:0}#qsChat .ch .q{color:#5f6470;font-size:12.5px;overflow-wrap:anywhere}" +
      "#qsChat label{display:block;font-weight:600;font-size:13px;margin:10px 0 4px}" +
      "#qsChat label.cb{font-weight:400;display:flex;gap:8px;align-items:center}" +
      "#qsChat input[type=text],#qsChat input[type=url],#qsChat textarea,#qsChat select{width:100%;box-sizing:border-box;border:1px solid #d1d5db;" +
      "border-radius:8px;padding:8px 10px;font:15px system-ui,sans-serif;background:#fff}" +
      "#qsChat textarea{min-height:96px;resize:vertical}#qsChat .two{display:flex;gap:10px}#qsChat .two>div{flex:1;min-width:0}" +
      "#qsChat button{height:34px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;" +
      "font:600 13px system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer}" +
      "#qsChat button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}#qsChat button:disabled{opacity:.45;cursor:default}" +
      "#qsChat .row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;align-items:center}" +
      "#qsChat .msg{padding:8px 18px;color:#5f6470;font-size:13px;min-height:18px;background:#fff;border-top:1px solid #e5e7eb}" +
      "#qsChat .msg.warn{color:#b3261e;font-weight:600}#qsChat .how{color:#5f6470;font-size:12.5px;margin-top:8px}" +
      "#qsChatToast{position:fixed;left:50%;bottom:110px;transform:translateX(-50%);z-index:199000;background:#0e6a60;color:#fff;border-radius:999px;" +
      "padding:9px 16px;font:600 14px system-ui,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.25);max-width:92vw}" +
      "@media (max-width:700px){#qsChat .box{width:100vw;max-height:100vh;height:100vh;border-radius:0}}" +
      "@media (pointer:coarse){#qsChat button{min-height:44px;min-width:44px;font-size:15px}}" +
      // the iPad's and narrow screens' top row is full: Team Chat is in the >> menu
      "html body.qsTablet #qsWebChat{display:none!important}" +
      "#qsChatMenu span{padding-inline-start:4px}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebChat{display:none!important}}";
    document.head.appendChild(s);
  }

  function toast(t) {
    const old = document.getElementById("qsChatToast");
    if (old) old.remove();
    const n = document.createElement("div");
    n.id = "qsChatToast"; n.textContent = t;
    document.body.appendChild(n);
    setTimeout(() => n.remove(), 4200);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  function close() { if (box) { box.remove(); box = null; } }

  function draw() {
    const c = load();
    const h = here();
    const chans = c.channels.map((ch, i) =>
      "<div class='ch'><div class='w'><b>" + esc(ch.name) + "</b><div class='q'>" + esc(KINDS[ch.kind] || "") +
      ((ch.events || []).indexOf("rfi_new") >= 0 ? " · new RFI pins" : "") + "</div></div>" +
      "<button type='button' data-test='" + i + "'>Test</button><button type='button' data-del='" + i + "'>Remove</button></div>").join("");
    const opts = c.channels.map((ch, i) => "<option value='" + i + "'>" + esc(ch.name) + " (" + esc(KINDS[ch.kind]) + ")</option>").join("");
    box.querySelector(".bd").innerHTML =
      "<h3>Post an Update</h3><div class='sec'>" +
      (c.channels.length ? "" : "<div class='q'>Add a channel below first.</div>") +
      "<div class='two'><div><label for='qsChatTo'>Channel</label><select id='qsChatTo'>" + opts + "</select></div>" +
      "<div><label for='qsChatKind'>Kind</label><select id='qsChatKind'>" +
      UPDATE_KINDS.map((k) => "<option value='" + k[0] + "'>" + k[1] + "</option>").join("") + "</select></div></div>" +
      "<label for='qsChatJob'>Job</label><input type='text' id='qsChatJob' value='" + esc(h.job) + "'>" +
      "<label for='qsChatText'>What's happening?</label><textarea id='qsChatText' placeholder='Crew on site, work done, a question for the office…'></textarea>" +
      (h.page ? "<label class='cb'><input type='checkbox' id='qsChatLink' checked> Link to " +
        esc(h.sheet ? "sheet " + h.sheet : "page " + h.page) + (h.file ? " of " + esc(h.file) : "") + "</label>" : "") +
      "<div class='row'><button type='button' class='main' data-a='post'" + (c.channels.length ? "" : " disabled") + ">Post</button></div></div>" +
      "<h3>Channels</h3><div class='sec'>" + (chans || "<div class='q'>No channel yet: nothing is sent anywhere.</div>") + "</div>" +
      "<h3>Add a Channel</h3><div class='sec'>" +
      "<label for='qsChatName'>Name</label><input type='text' id='qsChatName' placeholder='e.g. #job-104-riverbend'>" +
      "<label for='qsChatUrl'>Incoming webhook address</label><input type='url' id='qsChatUrl' placeholder='https://…'>" +
      "<label class='cb'><input type='checkbox' id='qsChatRfi' checked> Post each new RFI pin here</label>" +
      "<div class='row'><button type='button' data-a='add'>Add Channel</button></div>" +
      "<div class='how'><b>Chat A:</b> the Incoming WebHooks app, pick the channel, copy the Webhook URL. " +
      "<b>Chat B:</b> the channel's … > Workflows > Post to a channel when a webhook request is received. " +
      "<b>Chat C:</b> the space's Apps &amp; integrations > Webhooks. " +
      "The address is kept in this browser only. The desktop's Project > Team Chat adds Project Center updates, " +
      "mentions and the morning summary.</div></div>";
    const bd = box.querySelector(".bd");
    bd.querySelector("[data-a=add]").onclick = () => {
      const url = bd.querySelector("#qsChatUrl").value.trim();
      const kind = kindOf(url);
      if (!kind) {
        say(((window.QSExt || {}).CHAT_A_WORKFLOW || /^$/).test(url) ? "That is a Chat A workflow link: use an incoming webhook." :
          "That isn't a team chat incoming webhook address.", true);
        return;
      }
      const cc = load();
      cc.channels.push({ id: Math.random().toString(36).slice(2, 12), kind, url,
                         name: bd.querySelector("#qsChatName").value.trim() || KINDS[kind],
                         events: bd.querySelector("#qsChatRfi").checked ? ["rfi_new", "update"] : ["update"] });
      store(cc);
      draw();
      say("Added. Test sends a card to it.");
    };
    bd.querySelectorAll("[data-del]").forEach((b) => {
      b.onclick = () => { const cc = load(); cc.channels.splice(+b.dataset.del, 1); store(cc); draw(); say("Removed."); };
    });
    bd.querySelectorAll("[data-test]").forEach((b) => {
      b.onclick = () => run(async () => {
        const ch = load().channels[+b.dataset.test];
        say("Sending a test to " + ch.name + "…");
        const got = await postTo(ch, { type: "test", events: ch.events.indexOf("rfi_new") >= 0 ? ["rfi_new"] : [] });
        say(got.unconfirmed ? "Sent to " + ch.name + " (the browser can't confirm it arrived): look in the channel." :
          "Test sent to " + ch.name + ": look in the channel.");
      });
    });
    bd.querySelector("[data-a=post]").onclick = () => run(async () => {
      const cc = load();
      const ch = cc.channels[+bd.querySelector("#qsChatTo").value];
      const text = bd.querySelector("#qsChatText").value.trim();
      if (!ch) return say("Add a channel first.", true);
      if (!text) return say("Type the update first.", true);
      const link = bd.querySelector("#qsChatLink");
      const hh = here();
      const c2 = { type: "update", kind: bd.querySelector("#qsChatKind").value, job: bd.querySelector("#qsChatJob").value.trim(), text };
      if (link && link.checked) Object.assign(c2, { file: hh.file, page: hh.page, sheet: hh.sheet });
      say("Posting…");
      const got = await postTo(ch, c2);
      bd.querySelector("#qsChatText").value = "";
      say("Posted to " + ch.name + (got.unconfirmed ? " (the browser can't confirm it arrived)." : "."));
    });
  }

  async function run(fn) {
    if (busy) return;
    busy = true;
    box.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    try { await fn(); } catch (e) { console.error("team chat:", e); say("Not sent: " + (e && e.message), true); }
    busy = false;
    if (box) box.querySelectorAll("button").forEach((b) => { b.disabled = false; });
  }

  function open() {
    close();
    box = document.createElement("div");
    box.id = "qsChat";
    box.innerHTML = "<div class='box' role='dialog' aria-modal='true' aria-label='Team Chat'><div class='hd'><div class='ttl'><b>Team Chat</b>" +
      "<div class='sub'>Job updates to your team chat channel</div></div>" +
      "<button type='button' data-a='close'>Close</button></div><div class='bd'></div><div class='msg'></div></div>";
    box.addEventListener("click", (e) => { if (e.target === box && !busy) close(); });
    box.querySelector("[data-a=close]").onclick = close;
    document.body.appendChild(box);
    draw();
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;      // no engine in this build
    } catch (e) { return; }
    css();
    document.addEventListener("qsrfipinned", (e) => { onPinned(e).catch((x) => console.error("team chat:", x)); });
    // beside RFI Pin (web-rfipin.js) on a computer's wide top row
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebRfi") || (i > 30 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebChat")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebChat"; b.textContent = "Team Chat"; b.title = TIP;
      b.dataset.qsShort = "Team Chat";
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu (the iPad; on a computer too)
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsChatMenu")) {
      const m = document.createElement("button");
      m.id = "qsChatMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = TIP;
      m.innerHTML = "<span>Team Chat</span>";
      m.addEventListener("click", () => {
        const a = app();
        if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
        open();
      });
      // last of the job tools, just above the page commands (Field and 3D Model add theirs later)
      const first = document.getElementById("firstPage");
      const after = document.getElementById("qsRfiListBtn") || document.getElementById("qsBidPrepMenu") || document.getElementById("secondaryPrint");
      if (first && sec.contains(first)) first.before(m); else if (after && sec.contains(after)) after.after(m); else sec.insertBefore(m, sec.firstChild);
    }
  }

  window.QSTeamChat = { open, close, wants, kindOf, send, channels: () => load().channels };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 120), 0)).catch((e) => console.error("team chat:", e));
  });
})();
