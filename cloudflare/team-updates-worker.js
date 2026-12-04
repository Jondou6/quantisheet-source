// QuantiSheet team (tester) updates, kept private.
//
// The update files live in a private R2 bucket (no public access, no
// r2.dev address). This Worker hands one out only to a request carrying a
// team build's stamp: the build PC's Ed25519 signature on
// "quantisheet-tester-build|<version>", the same signature the installed
// team copy checks for itself (app/betalicense.py tester_stamp_ok). The key
// it checks with is the public half, which ships in every copy anyway.
//
// Anything else - no stamp, a bad stamp, a path that isn't an update file -
// is answered 404, the same as a file that isn't there, so the answer says
// nothing about what the bucket holds. Nothing is listed, nothing is
// logged, nothing is written.
//
// Bindings (wrangler-team-updates.toml): TEAM (the private bucket),
// BETA_PUBKEY (the public key, base64url, as in app/data/beta_pubkey.txt).

const FILES = /^team\/(version\.json|QuantiSheet-Beta-Setup-\d{1,3}\.\d{1,3}\.\d{1,4}\.exe)$/;
const VERSION = /^\d{1,3}\.\d{1,3}\.\d{1,4}$/;
const TYPES = { json: "application/json", exe: "application/vnd.microsoft.portable-executable" };

function b64d(s) {
  s = String(s).replace(/-/g, "+").replace(/_/g, "/");
  s += "=".repeat((4 - (s.length % 4)) % 4);
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function importKey(raw) {
  try {
    return await crypto.subtle.importKey("raw", raw, { name: "Ed25519" }, false, ["verify"]);
  } catch (e) {
    // older Workers runtimes spell it this way
    return await crypto.subtle.importKey("raw", raw, { name: "NODE-ED25519", namedCurve: "NODE-ED25519" },
                                         false, ["verify"]);
  }
}

// header: base64url of {"version": "1.1.58", "sig": "<base64url signature>"}
export async function stampOk(header, pubkey) {
  try {
    if (!header || header.length > 600 || !pubkey) return false;
    const stamp = JSON.parse(new TextDecoder().decode(b64d(header)));
    if (!stamp || !VERSION.test(String(stamp.version || "")) || typeof stamp.sig !== "string") return false;
    const key = await importKey(b64d(pubkey));
    const body = new TextEncoder().encode("quantisheet-tester-build|" + stamp.version);
    const alg = key.algorithm && key.algorithm.name === "NODE-ED25519" ? { name: "NODE-ED25519" } : { name: "Ed25519" };
    return await crypto.subtle.verify(alg, key, b64d(stamp.sig), body);
  } catch (e) {
    return false;
  }
}

function notFound() {
  return new Response("Not found", { status: 404, headers: { "Cache-Control": "no-store" } });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    const key = decodeURIComponent(url.pathname.replace(/^\/+/, ""));
    if (url.search || !FILES.test(key)) return notFound();
    if (!(await stampOk(request.headers.get("X-QuantiSheet-Build"), env.BETA_PUBKEY))) return notFound();
    const obj = request.method === "HEAD" ? await env.TEAM.head(key) : await env.TEAM.get(key);
    if (!obj) return notFound();
    const headers = new Headers({
      "Content-Type": TYPES[key.split(".").pop()] || "application/octet-stream",
      "Cache-Control": "private, no-store",
      "Content-Length": String(obj.size),
      "X-Content-Type-Options": "nosniff",
    });
    if (obj.httpEtag) headers.set("ETag", obj.httpEtag);
    return new Response(request.method === "HEAD" ? null : obj.body, { status: 200, headers });
  },
};
