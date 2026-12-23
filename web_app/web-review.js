// QuantiSheet on the web - Review with others (Dec 10). Start a live
// review of the PDF open here and invite anyone - another company, the
// job site - with a link they open in a browser: nothing to install, no
// account. Or join a review someone else started, from the link they sent.
//
// A phone, tablet or web page can't be reached from outside the way a
// program on a PC can, so a review started here always goes through
// QuantiSheet's review server (cloudflare/review-relay-worker.js): the PDF
// and the markups pass through it, encrypted (wss://), to the people who
// have the link, and it keeps no copy. This is the one tool in the web
// version that sends the PDF off this device, and only after "Start the
// review" is pressed; the window says so before.
//
// The Android app can't do this: it has no internet permission. There the
// window says so, and how to join from the phone's browser instead.
//
// It speaks the desktop's Live Collaboration messages (app/collab/
// session.py): the guests' page is the desktop's own (app/collab/web/
// index.html), and someone with QuantiSheet on a PC can paste the link
// into Live Collaboration > Join. The guests' markups show in a list here
// and "Add the markups to my PDF" writes them in as real PDF annotations
// (pdf-lib), tagged the way the desktop tags them, so adding twice never
// doubles one.
(function () {
  "use strict";
  const SERVER = "https://review.quantisheet.com";
  const PART = 1024 * 1024;             // base64 characters per message (relaycore.SMALL_PART)
  const MAX_PDF = 96 * 1024 * 1024;     // a bigger PDF isn't sent from a browser
  const TAG = "quantisheet-op:";        // annotate.TAG: marks an added markup
  const WORDS = { add_highlight: "Highlight", add_rect: "Box", add_note: "Note", add_ellipse: "Ellipse",
    add_cloud: "Cloud", add_underline: "Underline", add_strike: "Strikeout", add_text: "Text",
    add_count: "Count", add_stamp: "Stamp", add_squiggly: "Squiggly underline" };
  // what "Add the markups to my PDF" can write here; the rest stay on the
  // guests' screens and in the list, and the window says how many
  const CAN_ADD = new Set(["add_highlight", "add_rect", "add_note", "add_ellipse", "add_cloud",
    "add_underline", "add_strike"]);

  // ---- writing markups into the PDF (also run by node in the tests) ----
  function orderKey(a, b) {
    return ((a.lamport | 0) - (b.lamport | 0)) ||
      (String(a.client_id) < String(b.client_id) ? -1 : String(a.client_id) > String(b.client_id) ? 1 : 0) ||
      ((a.seq | 0) - (b.seq | 0));
  }
  function validOp(o) {
    return !!o && typeof o.id === "string" && typeof o.kind === "string" && Number.isInteger(o.page) && o.page >= 0;
  }
  function liveOps(ops) {
    const dead = new Set(ops.filter((o) => o.kind === "delete_annot" && o.payload && typeof o.payload.target === "string")
      .map((o) => o.payload.target));
    return ops.filter((o) => !dead.has(o.id) && o.kind !== "delete_annot").sort(orderKey);
  }
  const num = (v) => (Math.round(v * 100) / 100).toString();
  function rgbOf(c, d) {
    return Array.isArray(c) && c.length === 3 && c.every((x) => typeof x === "number" && x >= 0 && x <= 1) ? c : d;
  }

  // bytes + ops -> { bytes, added: [ids], skipped: [ids], already: [ids] }
  async function addMarkups(L, bytes, ops) {
    let doc = await L.PDFDocument.load(bytes, { ignoreEncryption: true, updateMetadata: false });
    if (doc.isEncrypted) {
      // locked by its owner: the markups go into an unlocked copy, once
      // the user says yes (web-edit.js asks); else as before
      if (!(window.QSEdit && window.QSEdit.unlocked)) {
        throw new Error("This PDF is protected, so markups can't be written into it. Remove Security first (Password & Split).");
      }
      doc = await L.PDFDocument.load(await window.QSEdit.unlocked(bytes, "markups"), { updateMetadata: false });
    }
    const ctx = doc.context, N = L.PDFName.of.bind(L.PDFName);
    const text = (t) => L.PDFHexString.fromText(String(t == null ? "" : t));
    const pages = doc.getPages();
    const added = [], skipped = [], already = [];
    const have = new Set();               // tags already in the PDF
    for (const p of pages) {
      const arr = p.node.Annots && p.node.Annots();
      for (let i = 0; arr && i < arr.size(); i++) {
        const a = arr.lookup(i);
        const nm = a && a.get && a.get(N("NM"));
        const v = nm && (nm.decodeText ? nm.decodeText() : nm.asString ? nm.asString() : "");
        if (v && String(v).startsWith(TAG)) have.add(String(v).slice(TAG.length));
      }
    }
    const d = new Date(), z = (n) => String(n).padStart(2, "0");
    const now = L.PDFString.of("D:" + d.getUTCFullYear() + z(d.getUTCMonth() + 1) + z(d.getUTCDate()) +
      z(d.getUTCHours()) + z(d.getUTCMinutes()) + z(d.getUTCSeconds()) + "Z");
    const form = (bbox, body, res) => ctx.register(ctx.stream(body, Object.assign(
      { Type: "XObject", Subtype: "Form", FormType: 1, BBox: bbox }, res ? { Resources: res } : {})));
    for (const op of liveOps(ops.filter(validOp))) {
      if (have.has(op.id)) { already.push(op.id); continue; }
      const page = pages[op.page], p = op.payload || {};
      if (!page || !CAN_ADD.has(op.kind)) { skipped.push(op.id); continue; }
      const crop = page.getCropBox();
      const X = (x) => crop.x + x, Y = (y) => crop.y + crop.height - y;
      const dict = { Type: "Annot", F: 4, NM: L.PDFString.of(TAG + op.id), M: now, CreationDate: now };
      if (typeof p.author === "string" && p.author) dict.T = text(p.author.slice(0, 100));
      if (op.kind === "add_note") {
        if (!Array.isArray(p.pt) || p.pt.length !== 2 || !p.pt.every(Number.isFinite)) { skipped.push(op.id); continue; }
        const x = X(p.pt[0]), y = Y(p.pt[1]);
        Object.assign(dict, { Subtype: "Text", Rect: [x, y - 20, x + 20, y], Name: "Note", C: rgbOf(p.color, [1, 0.8, 0]),
          Contents: text(String(p.text || "").slice(0, 5000)), Subj: text("Note") });
      } else {
        const r = p.rect;
        if (!Array.isArray(r) || r.length !== 4 || !r.every(Number.isFinite)) { skipped.push(op.id); continue; }
        const x0 = X(Math.min(r[0], r[2])), x1 = X(Math.max(r[0], r[2]));
        const y0 = Y(Math.max(r[1], r[3])), y1 = Y(Math.min(r[1], r[3]));     // y0 bottom, y1 top
        const w = x1 - x0, h = y1 - y0;
        if (!(w > 0 && h > 0)) { skipped.push(op.id); continue; }
        const box = [x0 - 2, y0 - 2, x1 + 2, y1 + 2];
        const re = num(x0) + " " + num(y0) + " " + num(w) + " " + num(h) + " re";
        if (op.kind === "add_highlight") {
          const c = rgbOf(p.color, [1, 1, 0]);
          const gs = ctx.obj({ Type: "ExtGState", BM: "Multiply" });
          Object.assign(dict, { Subtype: "Highlight", Rect: [x0, y0, x1, y1], C: c,
            QuadPoints: [x0, y1, x1, y1, x0, y0, x1, y0], Subj: text("Highlight"),
            AP: { N: form([x0, y0, x1, y1], "/GS gs " + c.map(num).join(" ") + " rg " + re + " f", { ExtGState: { GS: gs } }) } });
        } else if (op.kind === "add_underline" || op.kind === "add_strike") {
          const c = rgbOf(p.color, [1, 0, 0]);
          const yy = op.kind === "add_underline" ? y0 : y0 + h / 2;
          Object.assign(dict, { Subtype: op.kind === "add_underline" ? "Underline" : "StrikeOut", Rect: box, C: c,
            QuadPoints: [x0, y1, x1, y1, x0, y0, x1, y0], Subj: text(op.kind === "add_underline" ? "Underline" : "Strikeout"),
            AP: { N: form(box, "1.5 w " + c.map(num).join(" ") + " RG " + num(x0) + " " + num(yy) + " m " +
              num(x1) + " " + num(yy) + " l S") } });
        } else if (op.kind === "add_ellipse") {
          const c = rgbOf(p.color, [0, 0, 1]);
          const k = 0.5523, cx = x0 + w / 2, cy = y0 + h / 2, a = w / 2, b = h / 2;
          const P = (...v) => v.map(num).join(" ");
          const body = "1.5 w " + c.map(num).join(" ") + " RG " + P(cx + a, cy) + " m " +
            P(cx + a, cy + k * b, cx + k * a, cy + b, cx, cy + b) + " c " +
            P(cx - k * a, cy + b, cx - a, cy + k * b, cx - a, cy) + " c " +
            P(cx - a, cy - k * b, cx - k * a, cy - b, cx, cy - b) + " c " +
            P(cx + k * a, cy - b, cx + a, cy - k * b, cx + a, cy) + " c S";
          Object.assign(dict, { Subtype: "Circle", Rect: box, C: c, BS: { W: 1.5 }, Subj: text("Ellipse"), AP: { N: form(box, body) } });
        } else {                          // a box, or a cloud drawn as a dashed box
          const cloud = op.kind === "add_cloud";
          const c = rgbOf(p.color, cloud ? [1, 0, 0] : [0, 0, 1]);
          Object.assign(dict, { Subtype: "Square", Rect: box, C: c, Subj: text(cloud ? "Cloud" : "Rectangle"),
            BS: cloud ? { W: 1.5, S: "D", D: [6, 3] } : { W: 1.5 },
            AP: { N: form(box, "1.5 w " + (cloud ? "[6 3] 0 d " : "") + c.map(num).join(" ") + " RG " + re + " S") } });
        }
      }
      page.node.addAnnot(ctx.register(ctx.obj(dict)));
      have.add(op.id);
      added.push(op.id);
    }
    // no object streams: as Save PDF writes (web-edit.js bake)
    const out = added.length ? await doc.save({ useObjectStreams: false }) : bytes;
    return { bytes: out, added, skipped, already };
  }

  // base64 of bytes -> the messages that carry it (relaycore.split_snapshot)
  function splitSnapshot(b64, sid) {
    if (b64.length <= PART) return [{ type: "snapshot", data: b64 }];
    const n = Math.ceil(b64.length / PART), out = [];
    for (let i = 0; i < n; i++) out.push({ type: "snapshot_part", sid, i, n, data: b64.slice(i * PART, (i + 1) * PART) });
    return out;
  }
  function toBase64(bytes) {
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }
  // a pasted invite link -> the address to open, or "" (collab/invite.parse)
  function inviteUrl(textIn) {
    const t = String(textIn || "").replace(/\s+/g, "");
    let u;
    try { u = new URL(t); } catch (e) { return ""; }
    if (!/^https?:$/.test(u.protocol) || !u.hostname) return "";
    const q = new URLSearchParams(u.hash.slice(1));
    return q.get("r") && q.get("k") ? u.href : "";
  }
  function makeLink(server, room, key) {
    return server.replace(/\/+$/, "") + "/#r=" + encodeURIComponent(room) + "&k=" + encodeURIComponent(key);
  }
  function randomHex(n) {
    return Array.from(crypto.getRandomValues(new Uint8Array(n)), (b) => b.toString(16).padStart(2, "0")).join("");
  }
  function randomKey() {                // 24 URL-safe characters
    return btoa(String.fromCharCode.apply(null, crypto.getRandomValues(new Uint8Array(18))))
      .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  function peopleText(count, names) {
    const others = Math.max(0, (count | 0) - 1);
    if (!others) return "Waiting for people to join…";
    let t = others === 1 ? "1 other person is here" : others + " other people are here";
    const n = names.filter(Boolean).slice(0, others);
    if (n.length) {
      t += ": " + n.slice(0, 8).join(", ");
      if (others > Math.min(n.length, 8)) t += " and " + (others - Math.min(n.length, 8)) + " more";
    }
    return t + ".";
  }
  function displayName(w) {
    const c = (t) => String(t || "").replace(/\s+/g, " ").trim().slice(0, 60);
    const name = c(w && w.name), company = c(w && w.company);
    return name && company ? name + " (" + company + ")" : (name || company);
  }

  if (typeof module !== "undefined" && module.exports && typeof window === "undefined") {
    module.exports = { addMarkups, splitSnapshot, inviteUrl, makeLink, peopleText, displayName, liveOps, CAN_ADD, TAG };
    return;
  }

  // ======================================================================
  // the page side
  // ======================================================================
  let app = null, box = null, busy = false, chip = null;
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : v; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } },
  };
  const server = () => (store.get("quantisheet.review", "") || SERVER).replace(/\/+$/, "");
  // one review at a time
  const R = { on: false, ws: null, room: "", key: "", link: "", url: "", retry: 1000, stopped: true,
    clientId: "", peers: 0, names: new Map(), ops: new Map(), inPdf: new Set(), error: "",
    bytes: null, name: "", sending: false };

  const SVG = (d) => "<svg viewBox='0 0 24 24' width='24' height='24' aria-hidden='true' fill='none' " +
    "stroke='currentColor' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>" + d + "</svg>";
  const ICON = SVG("<circle cx='9' cy='8' r='3'/><path d='M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6'/>" +
    "<circle cx='17' cy='9' r='2.3'/><path d='M16 14.2c2.8.3 5 2.7 5 5.8'/>");
  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function W() { return window.QSWeb || {}; }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsReview{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsReview .box{background:#fff;border-radius:8px;width:min(620px,96vw);max-height:94vh;display:flex;" +
      "flex-direction:column;font:15px system-ui,sans-serif;color:#1d2b29}" +
      "#qsReview .head{display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid #d5dedc}" +
      "#qsReview .head b{flex:1;font-size:16px}" +
      "#qsReview .body{overflow:auto;padding:10px 14px;-webkit-overflow-scrolling:touch}" +
      "#qsReview p{margin:0 0 10px;line-height:1.4}" +
      "#qsReview .note{padding:8px 10px;border-left:3px solid #b26a00;background:#fff7e6;font-size:14px;margin:0 0 10px}" +
      "#qsReview .state{padding:8px 10px;border-left:3px solid #0e6a60;background:#f6f8f7;font-size:14px;margin:0 0 10px}" +
      "#qsReview .f{display:flex;flex-direction:column;gap:2px;margin:4px 0 8px}" +
      "#qsReview .f span{font-size:13px;color:#4d5f5c}" +
      "#qsReview input[type=text],#qsReview input[type=url]{min-height:44px;border:1px solid #9fb0ad;border-radius:5px;" +
      "padding:0 10px;font:16px system-ui,sans-serif;color:#1d2b29;background:#fff;width:100%;box-sizing:border-box}" +
      "#qsReview .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}" +
      "#qsReview .row input{flex:1;min-width:180px;width:auto}" +
      "#qsReview button.b{min-height:44px;padding:0 16px;border:1px solid #0e6a60;border-radius:5px;background:#fff;" +
      "color:#0e6a60;font:600 15px system-ui,sans-serif;cursor:pointer}" +
      "#qsReview button.go{background:#0e6a60;color:#fff}#qsReview button.b:disabled{opacity:.45;cursor:default}" +
      "#qsReview button.stop{border-color:#a3261d;color:#a3261d}" +
      "#qsReview hr{border:0;border-top:1px solid #d5dedc;margin:12px 0}" +
      "#qsReview ul{margin:0 0 10px;padding:0;list-style:none;max-height:180px;overflow:auto;border:1px solid #d5dedc;border-radius:6px}" +
      "#qsReview li{padding:6px 10px;border-bottom:1px solid #eef2f1;font-size:14px}#qsReview li:last-child{border-bottom:0}" +
      "#qsReview li.in{color:#4d5f5c}" +
      "#qsReview .msg{min-height:20px;padding:0 14px 10px;font-size:14px;color:#1d2b29}" +
      "#qsReview .msg.warn{color:#a3261d}#qsReview .msg.good{color:#0e6a60}" +
      "#qsReviewChip{position:fixed;left:10px;bottom:calc(10px + env(safe-area-inset-bottom));z-index:150000;min-height:44px;" +
      "padding:0 14px;border:0;border-radius:22px;background:#0e6a60;color:#fff;font:600 14px system-ui,sans-serif;" +
      "box-shadow:0 2px 8px rgba(0,0,0,.3);cursor:pointer}" +
      "html body.qsPhone #qsReviewChip{bottom:calc(132px + env(safe-area-inset-bottom))}" +
      // words only on a desktop, the icon over the word on an iPad (as Password & Split)
      "#qsEditReview svg{display:none}html body.qsTablet #qsEditReview svg{display:block}" +
      // the phone's bottom bar is full: there it is in More tools
      "html body.qsPhone #qsEditBar>#qsEditReview{display:none!important}";
    document.head.appendChild(s);
  }

  function say(t, kind) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", kind === "warn");
    m.classList.toggle("good", kind === "good");
  }
  function setBusy(on) {
    busy = on;
    if (box) for (const b of box.querySelectorAll("button.b")) b.disabled = on;
  }

  // ---- the connection ---------------------------------------------------
  function send(msg) {
    if (R.ws && R.ws.readyState === 1) { R.ws.send(JSON.stringify(msg)); return true; }
    return false;
  }
  function sendEvent(name, payload) {
    return send({ type: "event", name, client_id: R.clientId, payload: payload || {} });
  }
  function me() {
    return { name: store.get("quantisheet.name", ""), company: store.get("quantisheet.company", ""),
             role: "host", app: "web" };
  }
  function connect() {
    if (R.stopped) return;
    let ws;
    try {
      const u = new URL(R.url);
      u.searchParams.set("r", R.room);
      ws = new WebSocket(u.href);
    } catch (e) { return fail("The review server's address isn't valid."); }
    R.ws = ws;
    ws.onopen = () => {
      R.retry = 1000; R.error = "";
      ws.send(JSON.stringify({ type: "hello", room: R.room, password: R.key, token: null, client_id: R.clientId, host: true }));
      sendEvent("who", me());
      if (R.ops.size) sendEvent("ops", { ops: [...R.ops.values()] });
    };
    ws.onmessage = (ev) => {
      let m;
      try { m = JSON.parse(ev.data); } catch (e) { return; }
      if (!m || typeof m !== "object") return;
      try { onMessage(m); } catch (e) { console.error("review:", e); }
    };
    ws.onclose = () => {
      if (R.ws === ws) R.ws = null;
      if (R.stopped) return;
      R.on = false;
      paint();
      setTimeout(connect, R.retry);
      R.retry = Math.min(R.retry * 2, 15000);
    };
  }
  function fail(msg) {
    R.error = msg || "The review server refused the connection.";
    stop(true);
  }
  function stop(keepError) {
    if (!R.stopped) sendEvent("ended");   // the guests' pages close the review
    R.stopped = true; R.on = false;
    if (R.ws) { try { R.ws.close(); } catch (e) { /* closed */ } }
    R.ws = null; R.peers = 0; R.names.clear();
    if (!keepError) { R.error = ""; R.link = ""; R.bytes = null; R.ops.clear(); R.inPdf.clear(); }
    paint();
  }
  function onMessage(m) {
    switch (m.type) {
      case "error": return fail(/too many|full/i.test(m.msg || "") ? m.msg
        : "The review server didn't accept this review (" + (m.msg || "no reason given") + "). Start the review again.");
      case "peer_join": case "peer_leave": case "peer_list": {
        const prev = R.peers;
        R.peers = m.count | 0;
        R.on = true;                    // the server let this page into the room
        if (R.peers !== prev) { R.names.clear(); sendEvent("who", me()); }
        if (R.peers > prev && prev && R.ops.size) sendEvent("ops", { ops: [...R.ops.values()] });
        return paint();
      }
      case "event": return onEvent(m.name, m.payload || {}, typeof m.client_id === "string" ? m.client_id : "");
    }
  }
  function onEvent(name, p, from) {
    if (name === "who") {
      if (from && from !== R.clientId && R.names.size < 200) R.names.set(from, displayName(p) || "Guest");
    } else if (name === "request_snapshot") pushDocument(false);
    else if (name === "op" && p.op) merge([p.op]);
    else if (name === "ops" && Array.isArray(p.ops)) merge(p.ops);
    else return;
    paint();
  }
  function merge(list) {
    for (const o of list) {
      if (!validOp(o) || R.ops.has(o.id) || R.ops.size >= 20000) continue;
      R.ops.set(o.id, o);
    }
  }
  // the PDF goes to everyone in the room (a newcomer asked, or "Send my
  // latest copy"): then which markups are already written into it
  function pushDocument(force) {
    if (!R.bytes || R.sending) return;
    R.sending = true;
    try {
      sendEvent("snapshot_incoming", { force: !!force });
      for (const part of splitSnapshot(toBase64(R.bytes), randomHex(8))) send(part);
      sendEvent("snapshot_ops", { ids: [...R.inPdf].sort(), ops: [...R.ops.values()] });
    } finally { R.sending = false; }
  }

  // ---- the PDF as it stands (Save PDF's bytes: edits written in) -------
  async function source() {
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    if (window.QSEdit && window.QSEdit.bake) return (await window.QSEdit.bake()).bytes;
    return app.pdfDocument.saveDocument();
  }

  async function startReview() {
    if (busy) return;
    const name = box.querySelector("[data-f=name]").value.replace(/\s+/g, " ").trim().slice(0, 60);
    const company = box.querySelector("[data-f=company]").value.replace(/\s+/g, " ").trim().slice(0, 60);
    store.set("quantisheet.name", name); store.set("quantisheet.company", company);
    setBusy(true);
    try {
      say("Getting the PDF ready…");
      const bytes = new Uint8Array(await source());
      if (bytes.length > MAX_PDF) {
        return say("This PDF is " + Math.round(bytes.length / 1048576) + " MB. A review started from the web version " +
          "takes up to " + Math.round(MAX_PDF / 1048576) + " MB; split it first (Password & Split), or start the review " +
          "from QuantiSheet on a computer.", "warn");
      }
      say("Reaching the review server…");
      const base = server();
      Object.assign(R, { room: "s-" + randomHex(8), key: randomKey(), clientId: randomHex(16), bytes,
        name: (W().name && W().name()) || "document.pdf", url: base.replace(/^http/, "ws"),
        stopped: false, error: "", retry: 1000, peers: 0 });
      R.ops.clear(); R.inPdf.clear(); R.names.clear();
      R.link = makeLink(base, R.room, R.key);
      connect();
      // the room is open once the server lets this page in
      const t0 = Date.now();
      while (!R.on && !R.stopped && Date.now() - t0 < 10000) await new Promise((res) => setTimeout(res, 100));
      if (!R.on) {
        const why = R.error;
        stop();
        return say(why || "QuantiSheet's review server can't be reached right now. Check this device's internet " +
          "connection and try again. Nothing was sent.", "warn");
      }
      say("");
      render();
    } catch (e) {
      console.error("review:", e);
      say((e && e.message) || "That didn't work. Nothing was sent.", "warn");
    } finally { setBusy(false); }
  }

  function pending() {
    return liveOps([...R.ops.values()]).filter((o) => !R.inPdf.has(o.id));
  }

  async function addToPdf() {
    if (busy) return;
    setBusy(true);
    try {
      say("Adding the markups…");
      // onto the PDF as it is now here (with anything edited since)
      const now = new Uint8Array(await source());
      const got = await addMarkups(window.PDFLib, now, [...R.ops.values()]);
      for (const id of got.added.concat(got.already)) R.inPdf.add(id);
      if (got.added.length) {
        R.bytes = got.bytes;
        if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(got.bytes.slice());
        else await app.open({ data: got.bytes.slice() });
      }
      const n = got.added.length, k = got.skipped.length;
      render();
      say((n ? n + " markup" + (n > 1 ? "s are" : " is") + " now in this PDF, with who made " + (n > 1 ? "them" : "it") +
        ". Save PDF keeps " + (n > 1 ? "them" : "it") + "." : "Nothing new to add.") +
        (k ? " " + k + " markup" + (k > 1 ? "s" : "") + " of a kind made in QuantiSheet on a computer can't be written " +
          "in from the web version; " + (k > 1 ? "they stay" : "it stays") + " on everyone's screens during the review." : ""),
        k && !n ? "warn" : "good");
    } catch (e) {
      console.error("review:", e);
      say((e && e.message) || "The markups couldn't be added. This PDF is unchanged.", "warn");
    } finally { setBusy(false); }
  }

  async function resend() {
    if (busy) return;
    setBusy(true);
    try {
      say("Sending your latest copy…");
      R.bytes = new Uint8Array(await source());
      if (R.bytes.length > MAX_PDF) return say("This PDF is now too big to send from the web version.", "warn");
      pushDocument(true);
      say("Everyone in the review now has this PDF as it is here.", "good");
    } catch (e) {
      say((e && e.message) || "That didn't work.", "warn");
    } finally { setBusy(false); }
  }

  // ---- the window ---------------------------------------------------------
  function close() {
    if (box) { box.remove(); box = null; }
    paint();
  }
  function paint() {                     // the chip, and the window if open
    const live = !R.stopped;
    if (live && !box) {
      if (!chip) {
        chip = document.createElement("button");
        chip.id = "qsReviewChip"; chip.type = "button";
        chip.title = "The review you are sharing";
        chip.addEventListener("click", () => open());
        document.body.appendChild(chip);
      }
      const others = Math.max(0, R.peers - 1), todo = pending().length;
      chip.textContent = "Review: " + (R.on ? others + " here" : "reconnecting…") + (todo ? " · " + todo + " new" : "");
    } else if (chip) { chip.remove(); chip = null; }
    if (box) render(true);
  }
  function render(keepMsg) {
    if (!box) return;
    const body = box.querySelector(".body");
    const old = keepMsg ? box.querySelector(".msg").textContent : "";
    // typing isn't lost when someone joins: only the live parts are redrawn
    if (!R.stopped && body.dataset.mode === "live" && keepMsg) return live(body);
    if (window.QSAndroid) {
      // the Android app has no internet permission (by design: nothing
      // leaves the phone), so it can't reach the review server
      body.dataset.mode = "android";
      body.innerHTML =
        "<p><b>Reviews need the internet, and this app has no internet permission.</b> It was built that way so " +
        "nothing leaves your phone.</p>" +
        "<p><b>To join a review:</b> tap the invite link in the email or text you were sent. It opens in your " +
        "phone's browser, with nothing to install, and you can mark up there.</p>" +
        "<p><b>To start a review:</b> use QuantiSheet on a computer (Tools &gt; Live Collaboration &gt; Share with " +
        "people outside the office).</p>";
      return;
    }
    if (R.stopped) {
      body.dataset.mode = "start";
      const m = me();
      body.innerHTML =
        (R.error ? "<div class='note'>" + esc(R.error) + "</div>" : "") +
        "<p><b>Review this PDF with others, live.</b> The people you invite open a link in their browser, on any " +
        "computer, tablet or phone. Nothing to install, no account. They see this PDF and mark it up with you.</p>" +
        "<div class='note'>Starting a review sends this PDF through QuantiSheet's review server, encrypted, to the " +
        "people who have the link. The server keeps no copy. Nothing is sent until you press Start the review.</div>" +
        "<label class='f'><span>Your name (the guests see it)</span><input type='text' data-f='name' maxlength='60' " +
        "autocomplete='name' value='" + esc(m.name) + "'></label>" +
        "<label class='f'><span>Company (optional)</span><input type='text' data-f='company' maxlength='60' " +
        "autocomplete='organization' value='" + esc(m.company) + "'></label>" +
        "<div class='row'><button class='b go' data-a='start'>Start the review</button></div>" +
        "<hr><p>Joining someone else's review? Paste the link they sent you:</p>" +
        "<div class='row'><input type='url' data-f='link' placeholder='https://… invite link' autocapitalize='off' " +
        "spellcheck='false'><button class='b' data-a='join'>Join</button></div>";
      body.querySelector("[data-a=start]").onclick = startReview;
      body.querySelector("[data-a=join]").onclick = join;
      R.error = "";
      return;
    }
    body.dataset.mode = "live";
    body.innerHTML =
      "<p><b>You are sharing " + esc(R.name) + ".</b> Send this link to your guests by email or text. They open it " +
      "in any browser. Someone with QuantiSheet on a computer can paste it into Live Collaboration &gt; Join.</p>" +
      "<div class='row'><input type='text' data-f='mylink' readonly value='" + esc(R.link) + "'>" +
      "<button class='b go' data-a='copy'>Copy link</button>" +
      (navigator.share ? "<button class='b' data-a='share'>Share…</button>" : "") + "</div>" +
      "<div class='state' data-l='people'></div>" +
      "<div data-l='marks'></div>" +
      "<div class='row'><button class='b go' data-a='add'>Add the markups to my PDF</button>" +
      "<button class='b' data-a='resend'>Send my latest copy to everyone</button>" +
      "<button class='b stop' data-a='stop'>Stop sharing</button></div>" +
      "<p style='font-size:13px;color:#4d5f5c'>Anyone with the link can see and mark up this PDF until you stop " +
      "sharing. Keep this page open: the review runs from it. Changes you make to the PDF here reach the guests " +
      "when you press Send my latest copy.</p>";
    const link = body.querySelector("[data-f=mylink]");
    body.querySelector("[data-a=copy]").onclick = async () => {
      try { await navigator.clipboard.writeText(R.link); say("Link copied.", "good"); }
      catch (e) { link.focus(); link.select(); say("Select the link and copy it.", ""); }
    };
    const sh = body.querySelector("[data-a=share]");
    if (sh) sh.onclick = () => navigator.share({ title: "Review " + R.name,
      text: "Review this PDF with me in QuantiSheet. Open the link in your browser:", url: R.link }).catch(() => {});
    body.querySelector("[data-a=add]").onclick = addToPdf;
    body.querySelector("[data-a=resend]").onclick = resend;
    body.querySelector("[data-a=stop]").onclick = () => { stop(); render(); say("Sharing stopped. The link no longer works.", "good"); };
    live(body);
    if (old) say(old);
  }
  function live(body) {
    const ppl = body.querySelector("[data-l=people]");
    if (ppl) ppl.textContent = R.on ? peopleText(R.peers, [...R.names.values()].sort())
      : "Reconnecting to the review server…";
    const marks = body.querySelector("[data-l=marks]");
    if (!marks) return;
    const all = liveOps([...R.ops.values()]), todo = all.filter((o) => !R.inPdf.has(o.id));
    const add = body.querySelector("[data-a=add]");
    if (add && !busy) add.disabled = !todo.some((o) => CAN_ADD.has(o.kind));
    if (!all.length) { marks.innerHTML = "<p style='color:#4d5f5c'>No markups from the guests yet.</p>"; return; }
    marks.innerHTML = "<p>" + all.length + " markup" + (all.length > 1 ? "s" : "") + " so far" +
      (todo.length ? ", " + todo.length + " not in your PDF yet" : ", all in your PDF") + ":</p><ul>" +
      all.slice(-200).reverse().map((o) => {
        const p = o.payload || {};
        const t = o.kind === "add_note" && p.text ? ": “" + String(p.text).slice(0, 140) + "”" : "";
        return "<li class='" + (R.inPdf.has(o.id) ? "in" : "") + "'>" + esc(WORDS[o.kind] || "Markup") + " on page " +
          (o.page + 1) + (p.author ? " by " + esc(String(p.author).slice(0, 100)) : "") + esc(t) +
          (R.inPdf.has(o.id) ? " (in your PDF)" : "") + "</li>";
      }).join("") + "</ul>";
  }

  function join() {
    const url = inviteUrl(box.querySelector("[data-f=link]").value);
    if (!url) {
      return say("That isn't a QuantiSheet invite link. Copy the whole link the person sharing sent you and paste it here.", "warn");
    }
    // the review opens in its own tab, so the PDF open here stays as it is
    const w = window.open(url, "_blank", "noopener");
    if (!w) location.href = url;
    else say("The review opened in a new tab.", "good");
  }

  function open() {
    if (!app || (!app.pdfDocument && R.stopped && !window.QSAndroid)) {
      if (W().tell) W().tell("Open a PDF first.");
      return;
    }
    if (window.QSEdit && window.QSEdit.setTool && window.QSEdit.tool && window.QSEdit.tool()) window.QSEdit.setTool(null);
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsReview";
    box.innerHTML = "<div class='box' role='dialog' aria-label='Review with others'><div class='head'>" +
      "<b>Review with others</b><button class='b' data-a='close'>Close</button></div>" +
      "<div class='body'></div><div class='msg' role='status'></div></div>";
    box.addEventListener("click", (e) => { if (e.target === box && !busy) close(); });
    document.body.appendChild(box);
    box.querySelector("[data-a=close]").onclick = () => { if (!busy) close(); };
    paint();
    render();
  }

  // ---- where it is reached: after Password & Split (or Pages) on the edit
  // bar, and in the phone's More tools sheet --------------------------------
  function addButton() {
    const after = document.getElementById("qsEditProtect") || document.getElementById("qsEditPages");
    if (!after || document.getElementById("qsEditReview")) return !!after;
    const b = document.createElement("button");
    b.type = "button";
    b.id = "qsEditReview";
    b.title = "Review this PDF live with people outside the office: they join from a link in their browser";
    b.innerHTML = ICON + "<span>Review</span>";
    b.addEventListener("click", () => open());
    after.after(b);
    return true;
  }
  function addToMore(sheet) {
    const box0 = sheet.querySelector(".sheet");
    if (!box0 || box0.querySelector("[data-qs-review]")) return;
    const items = [...box0.querySelectorAll("button.item")];
    const after = items.find((x) => x.dataset.qsProtect) || items.find((x) => (window.QSLang ? window.QSLang.english(x) : x.textContent) === "Pages");
    const b = document.createElement("button");
    b.type = "button"; b.className = "item"; b.textContent = "Review with others";
    b.title = "Invite people to mark up this PDF from a link in their browser";
    b.dataset.pdf = "1"; b.dataset.qsReview = "1";
    b.addEventListener("click", () => { sheet.hidden = true; open(); });
    if (after) after.after(b); else box0.appendChild(b);
  }

  function start() {
    app = window.PDFViewerApplication;
    css();
    // after Password & Split's button when it is there (it loads first)
    const t0 = Date.now();
    const t = setInterval(() => {
      const ready = document.getElementById("qsEditProtect") || Date.now() - t0 > 3000;
      if ((ready && addButton()) || Date.now() - t0 > 20000) clearInterval(t);
    }, 300);
    const more = document.getElementById("qsMore");
    if (more) addToMore(more);
    new MutationObserver((list) => {
      for (const m of list) for (const n of m.addedNodes) {
        if (n.nodeType === 1 && n.id === "qsMore") setTimeout(() => addToMore(n), 0);
      }
    }).observe(document.body, { childList: true });
    // closing the page ends the review: the browser asks first
    window.addEventListener("beforeunload", (e) => { if (!R.stopped) { e.preventDefault(); e.returnValue = ""; } });
  }

  window.QSReview = { open, close, state: () => ({ sharing: !R.stopped, connected: R.on, link: R.link, peers: R.peers,
    names: [...R.names.values()], ops: R.ops.size, inPdf: R.inPdf.size }) };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(start)
      .catch((e) => console.error("review:", e));
  });
})();
