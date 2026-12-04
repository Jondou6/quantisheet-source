// node cloudflare/test_team_updates.mjs - the team-updates Worker with a
// made-up key pair and an in-memory bucket. Prints "all ok" or exits 1.
import { webcrypto } from "node:crypto";
if (!globalThis.crypto) globalThis.crypto = webcrypto;
const worker = (await import("./team-updates-worker.js")).default;
const { stampOk } = await import("./team-updates-worker.js");

const b64e = (u8) => Buffer.from(u8).toString("base64url");
const kp = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
const pub = b64e(new Uint8Array(await crypto.subtle.exportKey("raw", kp.publicKey)));
const other = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
async function stamp(version, key = kp.privateKey) {
  const sig = new Uint8Array(await crypto.subtle.sign({ name: "Ed25519" }, key,
    new TextEncoder().encode("quantisheet-tester-build|" + version)));
  return b64e(new TextEncoder().encode(JSON.stringify({ version, sig: b64e(sig) })));
}
const files = { "team/version.json": '{"version":"9.9.9"}', "team/QuantiSheet-Beta-Setup-9.9.9.exe": "MZ made-up" };
const TEAM = {
  async get(k) { return k in files ? { size: files[k].length, httpEtag: '"e"', body: files[k] } : null; },
  async head(k) { return k in files ? { size: files[k].length, httpEtag: '"e"' } : null; },
};
const env = { TEAM, BETA_PUBKEY: pub };
let bad = 0;
const say = (ok, what) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) bad++; };
const ask = (path, h, method = "GET") => worker.fetch(new Request("https://updates.quantisheet.com/" + path,
  { method, headers: h ? { "X-QuantiSheet-Build": h } : {} }), env);

const good = await stamp("1.1.58");
let r = await ask("team/version.json", good);
say(r.status === 200 && (await r.text()) === files["team/version.json"], "a team build gets the manifest");
r = await ask("team/QuantiSheet-Beta-Setup-9.9.9.exe", good);
say(r.status === 200 && r.headers.get("Cache-Control").includes("no-store"), "and the installer, not cached");
r = await ask("team/version.json", good, "HEAD");
say(r.status === 200 && r.headers.get("Content-Length") === String(files["team/version.json"].length), "HEAD works");
r = await ask("team/version.json", null);
say(r.status === 404, "no stamp: 404");
r = await ask("team/version.json", await stamp("1.1.58", other.privateKey));
say(r.status === 404, "a stamp signed by another key: 404");
const forged = JSON.parse(Buffer.from(good, "base64url").toString());
forged.version = "1.1.59";
r = await ask("team/version.json", b64e(new TextEncoder().encode(JSON.stringify(forged))));
say(r.status === 404, "a stamp moved to another version: 404");
r = await ask("team/version.json", "garbage!!");
say(r.status === 404, "garbage stamp: 404");
for (const p of ["", "team/", "team/../secret", "secret.txt", "team/version.json?x=1", "TEAM/version.json", "team/QuantiSheet-Beta-Setup-1.exe"]) {
  r = await ask(p, good);
  say(r.status === 404, "not an update file (" + JSON.stringify(p) + "): 404");
}
r = await ask("team/QuantiSheet-Beta-Setup-1.2.3.exe", good);
say(r.status === 404, "a file that isn't there: the same 404");
r = await worker.fetch(new Request("https://updates.quantisheet.com/team/version.json", { method: "PUT", body: "x" }), env);
say(r.status === 405, "nothing can be written: 405");
say(!(await stampOk(good, "")), "no key configured: refused");
console.log(bad ? bad + " failed" : "all ok");
process.exit(bad ? 1 : 0);
