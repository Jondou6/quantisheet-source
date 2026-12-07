import base64, json, os, sys, time
import jwt, requests

BUNDLE = "com.quantisheet.app"
COMMON = {"gmail.com","hotmail.com","outlook.com","icloud.com","me.com","proton.me","protonmail.com","live.com","yahoo.com"}

key = base64.b64decode(os.environ["NOTARY_KEY_P8_BASE64"]).decode()
tok = jwt.encode({"iss": os.environ["NOTARY_ISSUER_ID"], "iat": int(time.time()),
                  "exp": int(time.time()) + 900, "aud": "appstoreconnect-v1"},
                 key, algorithm="ES256", headers={"kid": os.environ["NOTARY_KEY_ID"], "typ": "JWT"})
H = {"Authorization": "Bearer " + tok}
B = "https://api.appstoreconnect.apple.com"

def get(path, **params):
    r = requests.get(B + path, headers=H, params=params, timeout=60)
    try:
        j = r.json()
    except Exception:
        j = {}
    if r.status_code != 200:
        errs = [(e.get("code"), e.get("title"), (e.get("detail") or "")[:200]) for e in j.get("errors", [])]
        print(f"  !! GET {path} -> HTTP {r.status_code} {errs}")
        return None
    return j

def mask(email):
    if not email or "@" not in email:
        return "?"
    l, d = email.split("@", 1)
    return f"{l[:1]}***@{d if d.lower() in COMMON else '***'}"

def sect(t):
    print(f"\n=== {t} ===")

sect("Apps visible to this key")
apps = get("/v1/apps", limit=200)
app_id = None
for a in (apps or {}).get("data", []):
    at = a["attributes"]
    print(f"  {a['id']}  name={at.get('name')!r}  bundleId={at.get('bundleId')}  sku={at.get('sku')}")
    if at.get("bundleId") == BUNDLE:
        app_id = a["id"]
print("  target app id:", app_id)

sect("Any build with CFBundleVersion 6, any app")
j = get("/v1/builds", **{"filter[version]": "6", "limit": 20, "sort": "-uploadedDate"})
for b in (j or {}).get("data", []):
    at = b["attributes"]
    print(f"  build id={b['id']} version={at.get('version')} state={at.get('processingState')} uploaded={at.get('uploadedDate')}")

if not app_id:
    sys.exit(0)

sect("Builds of the app (newest first)")
j = get("/v1/builds", **{"filter[app]": app_id, "limit": 15, "sort": "-uploadedDate",
        "include": "preReleaseVersion,buildBetaDetail"})
inc = {(i["type"], i["id"]): i for i in (j or {}).get("included", [])}
build_ids = []
for b in (j or {}).get("data", []):
    at = b["attributes"]
    rel = b.get("relationships", {})
    pre = (rel.get("preReleaseVersion", {}).get("data") or {})
    pv = inc.get((pre.get("type"), pre.get("id")), {}).get("attributes", {})
    bd = (rel.get("buildBetaDetail", {}).get("data") or {})
    bda = inc.get((bd.get("type"), bd.get("id")), {}).get("attributes", {})
    build_ids.append((b["id"], at.get("version")))
    print(f"  build id={b['id']} marketing={pv.get('version')} platform={pv.get('platform')} build={at.get('version')}"
          f" state={at.get('processingState')} expired={at.get('expired')} uploaded={at.get('uploadedDate')}"
          f" expires={at.get('expirationDate')} minOS={at.get('minOsVersion')}"
          f" nonExemptEncryption={at.get('usesNonExemptEncryption')}"
          f" internalState={bda.get('internalBuildState')} externalState={bda.get('externalBuildState')}"
          f" autoNotify={bda.get('autoNotifyEnabled')}")

sect("Detail for builds 6 and newest")
for bid, ver in build_ids[:3]:
    print(f"- build {ver} (id {bid})")
    j = get(f"/v1/builds/{bid}/betaBuildLocalizations")
    for l in (j or {}).get("data", []):
        print("   localization:", l["attributes"].get("locale"), "whatsNew set:", bool(l["attributes"].get("whatsNew")))
    j = get("/v1/betaAppReviewSubmissions", **{"filter[build]": bid})
    print("   betaAppReviewSubmissions:", [s["attributes"].get("betaReviewState") for s in (j or {}).get("data", [])])
    j = get(f"/v1/builds/{bid}/individualTesters")
    print("   individual testers on this build:", len((j or {}).get("data", [])))
    j = get(f"/v1/builds/{bid}/betaGroups")
    print("   beta groups on this build:", [g["attributes"].get("name") for g in (j or {}).get("data", [])])
    j = get(f"/v1/builds/{bid}/appEncryptionDeclaration")
    d = (j or {}).get("data")
    print("   encryption declaration:", (d or {}).get("attributes", {}).get("appEncryptionDeclarationState") if d else None)

sect("Beta groups for the app")
gj = get(f"/v1/apps/{app_id}/betaGroups", limit=50)
for g in (gj or {}).get("data", []):
    at = g["attributes"]
    print(f"- group id={g['id']} name={at.get('name')!r} internal={at.get('isInternalGroup')}"
          f" allBuilds={at.get('hasAccessToAllBuilds')} publicLink={at.get('publicLinkEnabled')}")
    j = get(f"/v1/betaGroups/{g['id']}/builds", limit=50)
    print("   builds in group:", sorted((x["attributes"].get("version") or "?") for x in (j or {}).get("data", [])))
    j = get(f"/v1/betaGroups/{g['id']}/betaTesters", limit=200)
    ts = (j or {}).get("data", [])
    print("   testers:", len(ts))
    for t in ts:
        a = t["attributes"]
        print(f"     {mask(a.get('email'))} state={a.get('state')} invite={a.get('inviteType')}")

sect("All beta testers attached to the app")
j = get("/v1/betaTesters", **{"filter[apps]": app_id, "limit": 200})
for t in (j or {}).get("data", []):
    a = t["attributes"]
    print(f"  {mask(a.get('email'))} state={a.get('state')} invite={a.get('inviteType')}")

sect("App Store Connect users on the team (masked) and roles")
j = get("/v1/users", limit=100)
for u in (j or {}).get("data", []):
    a = u["attributes"]
    print(f"  user id={u['id']} {mask(a.get('username'))} roles={a.get('roles')} allApps={a.get('allAppsVisible')} provisioning={a.get('provisioningAllowed')}")
j = get("/v1/userInvitations", limit=50)
for u in (j or {}).get("data", []):
    a = u["attributes"]
    print(f"  pending invitation {mask(a.get('email'))} roles={a.get('roles')}")

sect("Each tester: id, groups, builds")
j = get("/v1/betaTesters", **{"filter[apps]": app_id, "limit": 200})
for t in (j or {}).get("data", []):
    a = t["attributes"]
    print(f"- tester id={t['id']} {mask(a.get('email'))} state={a.get('state')}")
    g = get(f"/v1/betaTesters/{t['id']}/betaGroups")
    print("   groups:", [x["attributes"].get("name") for x in (g or {}).get("data", [])])
    b = get(f"/v1/betaTesters/{t['id']}/builds")
    print("   direct builds:", [x["attributes"].get("version") for x in (b or {}).get("data", [])])
print("\nDONE")
