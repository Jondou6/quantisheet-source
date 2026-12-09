"""Read-only: the macOS side of the App Store Connect record (Dec 8).
Never prints keys, JWTs, emails or names."""
import base64, os, time
import jwt, requests

BUNDLE = "com.quantisheet.app"
key = base64.b64decode(os.environ["ASC_KEY_P8_BASE64"]).decode()
tok = jwt.encode({"iss": os.environ["ASC_ISSUER_ID"], "iat": int(time.time()),
                  "exp": int(time.time()) + 900, "aud": "appstoreconnect-v1"},
                 key, algorithm="ES256",
                 headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})
H = {"Authorization": "Bearer " + tok}
B = "https://api.appstoreconnect.apple.com"


def get(path, **params):
    r = requests.get(B + path, headers=H, params=params, timeout=60)
    j = r.json() if r.content else {}
    if r.status_code != 200:
        print(f"  !! GET {path} -> {r.status_code}",
              [(e.get("code"), (e.get("detail") or "")[:160])
               for e in j.get("errors", [])])
        return None
    return j


apps = get("/v1/apps", **{"filter[bundleId]": BUNDLE})
app = apps["data"][0]
aid = app["id"]
print("app", aid, app["attributes"].get("name"),
      "primaryLocale", app["attributes"].get("primaryLocale"))

print("\n=== App info (shared by iOS and macOS) ===")
infos = get(f"/v1/apps/{aid}/appInfos", include="primaryCategory,ageRatingDeclaration")
for i in (infos or {}).get("data", []):
    print(" appInfo", i["id"], i["attributes"])
    rel = i.get("relationships", {})
    print("  category:", (rel.get("primaryCategory", {}).get("data") or {}).get("id"))
    locs = get(f"/v1/appInfos/{i['id']}/appInfoLocalizations")
    for l in (locs or {}).get("data", []):
        a = l["attributes"]
        print("  loc", a.get("locale"), "name:", a.get("name"), "| subtitle:",
              a.get("subtitle"), "| privacy:", a.get("privacyPolicyUrl"))
    age = get(f"/v1/appInfos/{i['id']}/ageRatingDeclaration")
    if age:
        print("  age rating:", age["data"]["attributes"])

print("\n=== App Store versions ===")
vs = get(f"/v1/apps/{aid}/appStoreVersions", limit=20)
for v in (vs or {}).get("data", []):
    a = v["attributes"]
    print(" ", v["id"], a.get("platform"), a.get("versionString"),
          a.get("appStoreState") or a.get("appVersionState"),
          "copyright:", a.get("copyright"))
    if a.get("platform") == "MAC_OS":
        b = get(f"/v1/appStoreVersions/{v['id']}/build")
        print("   attached build:", (b or {}).get("data") and
              b["data"]["attributes"].get("version"))
        locs = get(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")
        for l in (locs or {}).get("data", []):
            la = l["attributes"]
            print("   loc", la.get("locale"), {k: (str(la.get(k))[:60] if la.get(k) else None)
                  for k in ("description", "keywords", "promotionalText",
                            "supportUrl", "marketingUrl", "whatsNew")})
            ss = get(f"/v1/appStoreVersionLocalizations/{l['id']}/appScreenshotSets")
            for s in (ss or {}).get("data", []):
                print("    screenshots:", s["attributes"].get("screenshotDisplayType"))
        rd = get(f"/v1/appStoreVersions/{v['id']}/appStoreReviewDetail")
        print("   review detail:", bool(rd and rd.get("data")))
    elif a.get("platform") == "IOS":
        locs = get(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")
        for l in (locs or {}).get("data", []):
            la = l["attributes"]
            print("   iOS loc", la.get("locale"), {k: (la.get(k) or "")[:400]
                  for k in ("description", "keywords", "promotionalText",
                            "supportUrl", "marketingUrl")})

print("\n=== macOS builds ===")
bs = get("/v1/builds", **{"filter[app]": aid, "filter[preReleaseVersion.platform]": "MAC_OS",
                           "limit": 10, "sort": "-uploadedDate", "include": "preReleaseVersion"})
inc = {i["id"]: i for i in (bs or {}).get("included", [])}
for b in (bs or {}).get("data", []):
    a = b["attributes"]
    pv = inc.get((b["relationships"]["preReleaseVersion"]["data"] or {}).get("id"), {})
    print(" ", b["id"], "build", a.get("version"), "of",
          pv.get("attributes", {}).get("version"), a.get("processingState"),
          "encryption:", a.get("usesNonExemptEncryption"), "expired:", a.get("expired"))

print("\n=== Key role check (a harmless read of users needs Admin) ===")
get("/v1/users", limit=1)
