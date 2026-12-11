"""TestFlight state of the Mac builds (Dec 8): which tester groups have
them, internal/external state, encryption answer. With ADD=1, adds the
newest valid Mac build to every internal group that doesn't have it
(that never submits anything for review). With EXTERNAL_BUILD=<number>
(Jon's yes, Dec 10, for Mac 1.1.63) that Mac build is also added to the
external groups and sent to Apple's TestFlight beta review; this is not
an App Store submission. Never prints keys, emails, names."""
import base64, os, time
import jwt, requests

key = base64.b64decode(os.environ["ASC_KEY_P8_BASE64"]).decode()
tok = jwt.encode({"iss": os.environ["ASC_ISSUER_ID"], "iat": int(time.time()),
                  "exp": int(time.time()) + 900, "aud": "appstoreconnect-v1"},
                 key, algorithm="ES256",
                 headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})
H = {"Authorization": "Bearer " + tok, "Content-Type": "application/json"}
B = "https://api.appstoreconnect.apple.com"


def call(m, path, body=None, **p):
    r = requests.request(m, B + path, headers=H, params=p or None,
                         json=body, timeout=60)
    j = r.json() if r.content else {}
    if r.status_code not in (200, 201, 204):
        print(f"  !! {m} {path} -> {r.status_code}",
              [(e.get("code"), (e.get("detail") or "")[:200]) for e in j.get("errors", [])])
        return None
    return j


aid = call("GET", "/v1/apps", **{"filter[bundleId]": "com.quantisheet.app"})["data"][0]["id"]
bs = call("GET", "/v1/builds", **{"filter[app]": aid,
          "filter[preReleaseVersion.platform]": "MAC_OS", "sort": "-uploadedDate",
          "limit": 5, "include": "buildBetaDetail"})
inc = {(i["type"], i["id"]): i for i in bs.get("included", [])}
mac = []
for b in bs["data"]:
    a = b["attributes"]
    d = inc.get(("buildBetaDetails", (b["relationships"]["buildBetaDetail"]["data"] or {}).get("id")), {})
    da = d.get("attributes", {})
    print(f"Mac build {a['version']}: {a['processingState']}, encryption answer={a.get('usesNonExemptEncryption')}, "
          f"internal={da.get('internalBuildState')}, external={da.get('externalBuildState')}, expired={a.get('expired')}")
    mac.append(b)
groups = call("GET", "/v1/betaGroups", **{"filter[app]": aid, "limit": 50}) or {"data": []}
target = next((b for b in mac if b["attributes"]["processingState"] == "VALID"), None)
for g in groups["data"]:
    ga = g["attributes"]
    gb = call("GET", f"/v1/betaGroups/{g['id']}/builds", limit=50) or {"data": []}
    ids = {x["id"] for x in gb["data"]}
    vers = sorted(x["attributes"]["version"] for x in gb["data"] if x["id"] in {m["id"] for m in mac})
    testers = call("GET", f"/v1/betaGroups/{g['id']}/betaTesters", limit=200) or {"data": []}
    print(f"group {g['id'][:8]}: internal={ga.get('isInternalGroup')} allBuilds={ga.get('hasAccessToAllBuilds')} "
          f"testers={len(testers['data'])} macBuilds={vers}")
    if os.environ.get("ADD") == "1" and target and ga.get("isInternalGroup") and target["id"] not in ids:
        r = call("POST", f"/v1/betaGroups/{g['id']}/relationships/builds",
                 {"data": [{"type": "builds", "id": target["id"]}]})
        print("  added Mac build", target["attributes"]["version"], "->", "ok" if r is not None else "FAILED")


ext = (os.environ.get("EXTERNAL_BUILD") or "").strip()
if ext:
    b = next((m for m in mac if m["attributes"]["version"] == ext
              and m["attributes"]["processingState"] == "VALID"), None)
    if b is None:
        print(f"EXTERNAL: Mac build {ext} isn't VALID yet; nothing done")
    else:
        rd = call("GET", f"/v1/apps/{aid}/betaAppReviewDetail") or {}
        ra = (rd.get("data") or {}).get("attributes") or {}
        print("beta review detail filled:",
              {k: bool(v) for k, v in ra.items()})
        locs = call("GET", f"/v1/builds/{b['id']}/betaBuildLocalizations") \
            or {"data": []}
        note = os.environ.get("WHATS_NEW") or ""
        if note:
            if locs["data"]:
                r = call("PATCH",
                         f"/v1/betaBuildLocalizations/{locs['data'][0]['id']}",
                         {"data": {"type": "betaBuildLocalizations",
                                   "id": locs["data"][0]["id"],
                                   "attributes": {"whatsNew": note}}})
            else:
                r = call("POST", "/v1/betaBuildLocalizations", {"data": {
                    "type": "betaBuildLocalizations",
                    "attributes": {"locale": "en-US", "whatsNew": note},
                    "relationships": {"build": {"data": {
                        "type": "builds", "id": b["id"]}}}}})
            print("what to test ->", "ok" if r is not None else "FAILED")
        for g in groups["data"]:
            if g["attributes"].get("isInternalGroup"):
                continue
            r = call("POST", f"/v1/betaGroups/{g['id']}/relationships/builds",
                     {"data": [{"type": "builds", "id": b["id"]}]})
            print(f"  external group {g['id'][:8]}: Mac build {ext} ->",
                  "added" if r is not None else "FAILED")
        r = call("POST", "/v1/betaAppReviewSubmissions", {"data": {
            "type": "betaAppReviewSubmissions",
            "relationships": {"build": {"data": {
                "type": "builds", "id": b["id"]}}}}})
        print("beta review submission ->",
              (r["data"]["attributes"].get("betaReviewState")
               if r else "FAILED or already submitted"))
        d = call("GET", f"/v1/builds/{b['id']}/buildBetaDetail") or {}
        print("now:", ((d.get("data") or {}).get("attributes") or {}))
