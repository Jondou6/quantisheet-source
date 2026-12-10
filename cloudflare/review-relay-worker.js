// QuantiSheet review relay (Dec 10): live reviews with people outside the
// office - another company, a job site, a phone on mobile data - on
// Cloudflare's Workers FREE plan. It speaks the same messages as the relay
// built into QuantiSheet (app/collab/relaycore.py), so the desktop program
// and the browser page (app/collab/web/index.html, served from here as
// static assets) join it unchanged.
//
// One Durable Object per room. Nothing is stored about a review: the PDF
// and the markups are only passed from one person in the room to the
// others, over wss://. The room's password check (a salted hash of the
// room key from the invite link) is kept only while someone is in the room.
//
//   wss://<host>/?r=<room>     the first message is the same "hello" as on
//                              the built-in relay: {type:"hello", room,
//                              password, client_id}
//   https://<host>/            the page a guest's browser opens
//   https://<host>/healthz     "ok"
//
// Who may open a room: whoever says they are sharing (hello.host), and
// only a room named and keyed the way QuantiSheet's Share button makes
// them (a random "s-…" name of 16 hex digits, a key of 20 or more
// characters) - so a room can't be guessed or taken before its host, and a
// guest never opens one. Set the OPEN_TOKEN variable to also require a
// token from whoever opens a room (joining never needs it).
//
// Free plan limits this is written for (developers.cloudflare.com, Durable
// Objects pricing, read Dec 10 2026): 100,000 requests a day (20 received
// WebSocket messages count as one) and 13,000 GB-seconds a day, about 28
// hours of rooms with people active in them. Past a limit Cloudflare
// refuses new work until midnight UTC; it never bills on the Free plan.
// The Free plan also gives 10 ms of processor time per message, so
// QuantiSheet sends a PDF through here in 1 MB parts and a part is passed
// on without being parsed. A message is at most 16 MB.

const MAX_MESSAGE = 16 * 1024 * 1024;
const FORWARDED = new Set(["snapshot", "snapshot_part", "cursor", "event"]);
const MAX_PEOPLE = 50;            // in one room
const MAX_SOCKETS = 64;           // joined or still saying hello
const HELLO_SECONDS = 15;
const MAX_TRIES = 5, WINDOW_MS = 60000, LOCKOUT_MS = 60000;
const ROOM_RE = /^s-[0-9a-f]{16}$/;
const MIN_KEY = 20;
// a PDF travels as {"type": "snapshot"...} or "snapshot_part": told from
// its first bytes, so megabytes of it are never parsed here
const SNAPSHOT_RE = /^\s*\{\s*"type"\s*:\s*"snapshot(_part)?"\s*,/;
const PING = '{"type":"ping"}', PONG = '{"type":"pong"}';

const enc = new TextEncoder();
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

async function pwHash(saltHex, password) {
  return hex(await crypto.subtle.digest("SHA-256", enc.encode(saltHex + "|" + (password || ""))));
}

// same length, compared in full (no early exit)
function same(a, b) {
  a = String(a); b = String(b);
  let diff = a.length ^ b.length;
  for (let i = 0; i < a.length && i < b.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

export function roomOk(name, key) {
  return ROOM_RE.test(String(name || "")) && String(key || "").length >= MIN_KEY;
}

export class ReviewRoom {
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
    this.fails = new Map();           // address -> [times]; lockouts
    this.locked = new Map();
    try {
      // keep-alives from browsers are answered without waking the room
      ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair(PING, PONG));
    } catch (e) { /* not on this runtime */ }
  }

  // ---- connecting -------------------------------------------------------
  async fetch(request) {
    if ((request.headers.get("Upgrade") || "").toLowerCase() !== "websocket")
      return new Response("not found", { status: 404 });
    const now = Date.now();
    const all = this.ctx.getWebSockets();
    for (const ws of all) {           // never said hello: make room
      const a = ws.deserializeAttachment() || {};
      if (!a.joined && now - (a.t || 0) > HELLO_SECONDS * 1000) this.drop(ws, 1008, "no hello");
    }
    if (this.ctx.getWebSockets().length >= MAX_SOCKETS)
      return new Response("This review is full.", { status: 503 });
    const pair = new WebSocketPair();
    const [client, server] = [pair[0], pair[1]];
    this.ctx.acceptWebSocket(server);
    server.serializeAttachment({
      joined: false, t: now,
      ip: request.headers.get("CF-Connecting-IP") || "",
      room: new URL(request.url).searchParams.get("r") || "",
      auth: (request.headers.get("Authorization") || "").replace(/^bearer\s+/i, ""),
    });
    return new Response(null, { status: 101, webSocket: client });
  }

  drop(ws, code, why) {
    try { ws.close(code, why); } catch (e) { /* already closed */ }
  }

  error(ws, msg) {
    try { ws.send(JSON.stringify({ type: "error", msg })); } catch (e) { /* gone */ }
    this.drop(ws, 1008, "refused");
  }

  joined(skip) {
    return this.ctx.getWebSockets().filter((w) => w !== skip && (w.deserializeAttachment() || {}).joined);
  }

  broadcast(text, skip) {
    for (const w of this.joined(skip)) {
      try { w.send(text); } catch (e) { /* closing */ }
    }
  }

  // ---- wrong-password lockout (as relaycore.Guard) --------------------
  blocked(ip) {
    const until = this.locked.get(ip);
    if (until === undefined) return false;
    if (Date.now() >= until) { this.locked.delete(ip); this.fails.delete(ip); return false; }
    return true;
  }

  fail(ip) {
    const now = Date.now();
    const q = (this.fails.get(ip) || []).filter((t) => now - t <= WINDOW_MS);
    q.push(now);
    this.fails.set(ip, q);
    if (q.length >= MAX_TRIES) this.locked.set(ip, now + LOCKOUT_MS);
    if (this.fails.size > 10000) this.fails.clear();
  }

  // ---- messages -----------------------------------------------------------
  async webSocketMessage(ws, message) {
    if (typeof message !== "string") return;          // text only
    if (message.length > MAX_MESSAGE) return this.error(ws, "That message is too big.");
    const a = ws.deserializeAttachment() || {};
    if (!a.joined) return this.hello(ws, a, message);
    if (message.length > 4096 && SNAPSHOT_RE.test(message.slice(0, 64)))
      return this.broadcast(message, ws);             // a PDF, passed on as it is
    let msg;
    try { msg = JSON.parse(message); } catch (e) { return; }
    if (!msg || typeof msg !== "object" || !FORWARDED.has(msg.type)) return;
    msg.client_id = a.cid;                            // senders can't impersonate
    this.broadcast(JSON.stringify(msg), ws);
  }

  async hello(ws, a, message) {
    let h;
    try { h = JSON.parse(message); } catch (e) { return this.drop(ws, 1008, "no hello"); }
    if (!h || typeof h !== "object" || h.type !== "hello") return this.drop(ws, 1008, "no hello");
    const ip = a.ip || "";
    if (this.blocked(ip))
      return this.error(ws, "Too many wrong passwords. Wait a minute and try again.");
    const name = String(h.room || "").slice(0, 100);
    const password = String(h.password || "");
    if (name !== a.room)                  // the address names the room
      return this.error(ws, `There's no session called '${name}' yet. The host has to start it first.`);
    const others = this.joined(ws);
    let salt = await this.ctx.storage.get("salt");
    let pw = await this.ctx.storage.get("pw");
    if (!others.length) { salt = pw = undefined; }    // empty room: password resets
    if (!pw) {
      // opening a room: QuantiSheet's own room names and keys only
      const want = this.env.OPEN_TOKEN || "";
      const given = a.auth || String(h.token || "");
      if (want && !same(given, want)) { this.fail(ip); return this.error(ws, "Bad relay token."); }
      // only the person sharing opens a room: a guest with a link to a
      // review that has ended is told so instead of waiting in an empty room
      if (h.host !== true || !roomOk(name, password))
        return this.error(ws, `There's no session called '${name}' yet. The host has to start it first.`);
      salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      pw = await pwHash(salt, password);
      await this.ctx.storage.put({ salt, pw });
    } else if (!same(await pwHash(salt, password), pw)) {
      this.fail(ip);
      return this.error(ws, "Wrong room password.");
    }
    if (others.length >= MAX_PEOPLE) return this.error(ws, "This review is full.");
    ws.serializeAttachment({ joined: true, cid: String(h.client_id || "?").slice(0, 64), ip });
    this.broadcast(JSON.stringify({ type: "peer_join", count: others.length + 1 }));
  }

  async webSocketClose(ws) { await this.left(ws); }
  async webSocketError(ws) { await this.left(ws); }

  async left(ws) {
    const was = (ws.deserializeAttachment() || {}).joined;
    this.drop(ws, 1000, "bye");
    const rest = this.joined(ws);
    if (!was) return;
    if (rest.length) this.broadcast(JSON.stringify({ type: "peer_leave", count: rest.length }), ws);
    else await this.ctx.storage.deleteAll();          // nothing kept about an ended review
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/healthz")
      return new Response("ok", { headers: { "Content-Type": "text/plain", "Cache-Control": "no-store",
                                             "Access-Control-Allow-Origin": "*" } });
    if ((request.headers.get("Upgrade") || "").toLowerCase() === "websocket") {
      const room = url.searchParams.get("r") || "";
      if (!ROOM_RE.test(room)) return new Response("not found", { status: 404 });
      return env.ROOMS.get(env.ROOMS.idFromName(room)).fetch(request);
    }
    if (env.ASSETS) return env.ASSETS.fetch(request);   // the guest's page
    return new Response("not found", { status: 404 });
  },
};
