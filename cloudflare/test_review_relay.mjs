// node cloudflare/test_review_relay.mjs - the review relay's room rules
// with made-up sockets and an in-memory Durable Object. Prints "all ok" or
// exits 1. (tools/web_test/review_run.js with REVIEW_URL set tries the
// same Worker in Cloudflare's own local runtime, with real browsers.)
import { webcrypto } from "node:crypto";
if (!globalThis.crypto) globalThis.crypto = webcrypto;

// what the Workers runtime provides and Node doesn't
class FakeSocket {
  constructor() { this.sent = []; this.closed = null; this.att = null; }
  send(t) { if (this.closed) throw new Error("closed"); this.sent.push(JSON.parse(t)); }
  close(code, why) { if (!this.closed) this.closed = { code, why }; }
  serializeAttachment(a) { this.att = JSON.parse(JSON.stringify(a)); }
  deserializeAttachment() { return this.att; }
  last() { return this.sent[this.sent.length - 1]; }
  types() { return this.sent.map((m) => m.type + (m.name ? ":" + m.name : "")); }
}
globalThis.WebSocketPair = class { constructor() { this[0] = { client: true }; this[1] = new FakeSocket(); } };
globalThis.WebSocketRequestResponsePair = class { constructor(a, b) { this.request = a; this.response = b; } };
const RealResponse = globalThis.Response;
globalThis.Response = class {             // Node's refuses status 101
  constructor(body, init = {}) {
    if (init.status === 101) { this.status = 101; this.webSocket = init.webSocket; return; }
    return new RealResponse(body, init);
  }
};

const { ReviewRoom, roomOk, default: worker } = await import("./review-relay-worker.js");

function makeCtx() {
  const sockets = [], store = new Map();
  return {
    sockets, store, auto: null,
    setWebSocketAutoResponse(p) { this.auto = p; },
    acceptWebSocket(ws) { sockets.push(ws); },
    getWebSockets() { return sockets.filter((w) => !w.closed); },
    storage: {
      async get(k) { return store.get(k); },
      async put(o) { for (const [k, v] of Object.entries(o)) store.set(k, v); },
      async deleteAll() { store.clear(); },
    },
  };
}
let bad = 0;
const say = (ok, what) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) bad++; };

const ROOM = "s-0123456789abcdef", KEY = "k".repeat(24);
async function knock(room, ctx, ip = "203.0.113.5", name = ROOM, headers = {}) {
  const before = ctx.sockets.length;
  const r = await room.fetch(new Request("https://review.example/?r=" + name,
    { headers: Object.assign({ Upgrade: "websocket", "CF-Connecting-IP": ip }, headers) }));
  return r.status === 101 ? ctx.sockets[before] : r;
}
async function join(room, ctx, cid, opts = {}) {
  const ws = await knock(room, ctx, opts.ip, opts.room || ROOM, opts.headers);
  const hello = Object.assign({ type: "hello", room: opts.room || ROOM, password: KEY, client_id: cid }, opts.hello || {});
  await room.webSocketMessage(ws, JSON.stringify(hello));
  return ws;
}

// ---- who may open a room --------------------------------------------------
say(roomOk(ROOM, KEY) && !roomOk("default", KEY) && !roomOk(ROOM, "short") && !roomOk("s-XYZ", KEY),
  "only QuantiSheet's own room names and keys");
{
  const ctx = makeCtx(), room = new ReviewRoom(ctx, {});
  say(ctx.auto && ctx.auto.request === '{"type":"ping"}', "keep-alives are answered without waking the room");
  const guestFirst = await join(room, ctx, "G");
  say(guestFirst.last().type === "error" && /no session called/.test(guestFirst.last().msg) && guestFirst.closed,
    "a guest can't open a room: told the host has to start it");
  const weak = await join(room, ctx, "H", { hello: { host: true, password: "short" } });
  say(weak.last().type === "error" && ctx.store.size === 0, "a host with a short key can't open one either");
  const other = await join(room, ctx, "H", { hello: { host: true, room: "s-ffffffffffffffff" } });
  say(other.last().type === "error", "the room in the hello must be the room in the address");

  const host = await join(room, ctx, "H", { hello: { host: true } });
  say(host.last().type === "peer_join" && host.last().count === 1 && ctx.store.has("pw"), "the host opens it with the link's key");
  say(!JSON.stringify([...ctx.store.values()]).includes(KEY), "the key itself is never stored, only a salted hash");
  const guest = await join(room, ctx, "G");
  say(guest.last().count === 2 && host.last().count === 2, "a guest with the key joins; both are told there are 2");

  // ---- forwarding ---------------------------------------------------------
  await room.webSocketMessage(guest, JSON.stringify({ type: "event", name: "op", client_id: "H", payload: { op: { id: "x" } } }));
  say(host.last().type === "event" && host.last().client_id === "G" && guest.types().every((t) => t !== "event:op"),
    "an edit goes to the others, stamped with the sender's own id");
  await room.webSocketMessage(guest, JSON.stringify({ type: "admin", do: "anything" }));
  await room.webSocketMessage(guest, "not json");
  await room.webSocketMessage(guest, new Uint8Array([1, 2, 3]).buffer);
  say(host.sent.length === 3, "anything that isn't a review message is dropped");
  const big = JSON.stringify({ type: "snapshot_part", sid: "s", i: 0, n: 2, data: "A".repeat(200000) });
  await room.webSocketMessage(host, big);
  say(guest.last().type === "snapshot_part" && guest.last().data.length === 200000, "a PDF part is passed on whole");
  const pyStyle = '{"type": "snapshot", "data": "' + "B".repeat(9000) + '"}';      // Python's spacing
  await room.webSocketMessage(host, pyStyle);
  say(guest.last().type === "snapshot" && guest.last().data.length === 9000, "and so is one written by the desktop program");
  const tooBig = await join(room, ctx, "B");
  await room.webSocketMessage(tooBig, "x".repeat(16 * 1024 * 1024 + 1));
  say(tooBig.last().type === "error" && tooBig.closed, "a message over 16 MB is refused");
  await room.left(tooBig);

  // ---- wrong keys ---------------------------------------------------------
  const wrong = await join(room, ctx, "W", { ip: "198.51.100.9", hello: { password: "w".repeat(24) } });
  say(wrong.last().msg === "Wrong room password." && wrong.closed, "a wrong key is refused");
  for (let i = 0; i < 4; i++) await join(room, ctx, "W", { ip: "198.51.100.9", hello: { password: "w".repeat(24) } });
  const locked = await join(room, ctx, "W", { ip: "198.51.100.9" });
  say(/Too many wrong passwords/.test(locked.last().msg), "5 wrong keys from one address lock it out, even with the right key");
  const fine = await join(room, ctx, "G2", { ip: "203.0.113.77" });
  say(fine.last().type === "peer_join", "another address is not locked out");
  await room.webSocketClose(fine);

  // ---- leaving --------------------------------------------------------------
  await room.webSocketClose(guest);
  say(host.last().type === "peer_leave" && host.last().count === 1, "the others are told when someone leaves");
  await room.webSocketClose(host);
  say(ctx.store.size === 0, "when the last person leaves nothing is kept");
  const late = await join(room, ctx, "G");
  say(late.last().type === "error" && /no session called/.test(late.last().msg), "the old link then opens nothing");
  const again = await join(room, ctx, "H", { hello: { host: true, password: "n".repeat(24) } });
  say(again.last().type === "peer_join", "the emptied room can be opened again, with a new key");
}
{ // a token for opening rooms, when one is set
  const ctx = makeCtx(), room = new ReviewRoom(ctx, { OPEN_TOKEN: "tok-123" });
  const no = await join(room, ctx, "H", { hello: { host: true } });
  say(no.last().msg === "Bad relay token.", "with OPEN_TOKEN set, opening a room needs it");
  const yes = await join(room, ctx, "H", { hello: { host: true }, headers: { Authorization: "Bearer tok-123" } });
  say(yes.last().type === "peer_join", "the desktop's Authorization header carries it");
  const g = await join(room, ctx, "G");
  say(g.last().type === "peer_join", "joining never needs it");
}
{ // full rooms, and sockets that never say hello
  const ctx = makeCtx(), room = new ReviewRoom(ctx, {});
  await join(room, ctx, "H", { hello: { host: true } });
  for (let i = 0; i < 49; i++) await join(room, ctx, "G" + i, { ip: "203.0.113." + i });
  const over = await join(room, ctx, "X");
  say(over.last().msg === "This review is full.", "a room takes 50 people");
  const silent = [];
  for (let i = 0; i < 14; i++) silent.push(await knock(room, ctx));
  const r = await knock(room, ctx);
  say(r.status === 503, "connections that never say hello can't crowd a room out");
  for (const s of silent) s.att.t -= 60000;
  const ok = await knock(room, ctx);
  say(ok instanceof FakeSocket && silent.every((s) => s.closed), "and are dropped after 15 seconds");
}

// ---- the front door ---------------------------------------------------------
{
  const calls = [];
  const env = { ROOMS: { idFromName: (n) => "id:" + n, get: (id) => ({ fetch: async () => { calls.push(id); return new RealResponse("room"); } }) },
                ASSETS: { fetch: async () => new RealResponse("<html>page</html>") } };
  let r = await worker.fetch(new Request("https://review.example/healthz"), env);
  say(r.status === 200 && (await r.text()) === "ok" && r.headers.get("Access-Control-Allow-Origin") === "*", "/healthz says ok");
  r = await worker.fetch(new Request("https://review.example/?r=" + ROOM, { headers: { Upgrade: "websocket" } }), env);
  say(calls[0] === "id:" + ROOM, "a WebSocket goes to its room's own object");
  r = await worker.fetch(new Request("https://review.example/?r=default", { headers: { Upgrade: "websocket" } }), env);
  say(r.status === 404 && calls.length === 1, "a room name that isn't QuantiSheet's gets no object at all");
  r = await worker.fetch(new Request("https://review.example/"), env);
  say((await r.text()).includes("page"), "anything else is the guest's page");
}

console.log(bad ? bad + " FAILED" : "all ok");
process.exit(bad ? 1 : 0);
