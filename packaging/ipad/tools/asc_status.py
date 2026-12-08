#!/usr/bin/env python3
"""Read-only App Store Connect report for the QuantiSheet iPhone/iPad app.

Uses the App Store Connect API key the TestFlight upload already uses
(NOTARY_KEY_P8_BASE64, NOTARY_KEY_ID, NOTARY_ISSUER_ID in the environment).
Only GET requests. Prints what is filled in and what is still missing for
an App Store submission. Never prints the key.

    python3 packaging/ipad/tools/asc_status.py [--bundle com.quantisheet.app]
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import jwt  # PyJWT with cryptography (ES256)

API = "https://api.appstoreconnect.apple.com"


def token():
    # Prefer the App Manager key (ASC_KEY_*, can edit the listing) shared
    # with the Mac thread; fall back to the upload key (NOTARY_KEY_*, read-only)
    pre = "ASC_KEY_" if os.environ.get("ASC_KEY_P8_BASE64") else "NOTARY_KEY_"
    iss = os.environ["ASC_ISSUER_ID"] if pre == "ASC_KEY_" else os.environ["NOTARY_ISSUER_ID"]
    print(f"(using the {pre}* key)")
    key = base64.b64decode(os.environ[pre + "P8_BASE64"]).decode()
    now = int(time.time())
    return jwt.encode(
        {"iss": iss, "iat": now, "exp": now + 1100, "aud": "appstoreconnect-v1"},
        key, algorithm="ES256",
        headers={"kid": os.environ[pre + "ID"], "typ": "JWT"})


TOKEN = None


def get(path, **params):
    global TOKEN
    TOKEN = TOKEN or token()
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:600]
        print(f"  GET {path} -> HTTP {e.code}: {body}")
        return None


def show(label, value):
    print(f"  {label}: {value if value not in (None, '', []) else 'MISSING'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", default="com.quantisheet.app")
    a = ap.parse_args()

    apps = get("/v1/apps", **{"filter[bundleId]": a.bundle})
    if not apps or not apps["data"]:
        print(f"APP: no App Store Connect app record for {a.bundle}")
        return
    app = apps["data"][0]
    aid = app["id"]
    at = app["attributes"]
    print(f"APP: {at.get('name')} id={aid} sku={at.get('sku')} primaryLocale={at.get('primaryLocale')}")
    show("contentRightsDeclaration", at.get("contentRightsDeclaration"))

    print("\nAPP INFO (name, subtitle, privacy URL, category, age rating)")
    infos = get(f"/v1/apps/{aid}/appInfos", include="primaryCategory,secondaryCategory")
    for info in (infos or {}).get("data", []):
        ia = info["attributes"]
        print(f"  appInfo {info['id']} state={ia.get('appStoreState') or ia.get('state')} "
              f"ageRating={ia.get('appStoreAgeRating')}")
        rel = info.get("relationships", {})
        show("primaryCategory", (rel.get("primaryCategory", {}).get("data") or {}).get("id"))
        show("secondaryCategory", (rel.get("secondaryCategory", {}).get("data") or {}).get("id"))
        locs = get(f"/v1/appInfos/{info['id']}/appInfoLocalizations")
        for l in (locs or {}).get("data", []):
            la = l["attributes"]
            print(f"  [{la.get('locale')}]")
            for k in ("name", "subtitle", "privacyPolicyUrl", "privacyChoicesUrl"):
                show(k, la.get(k))
        age = get(f"/v1/appInfos/{info['id']}/ageRatingDeclaration")
        if age and age.get("data"):
            aa = age["data"]["attributes"]
            unset = [k for k, v in aa.items() if v is None]
            print(f"  ageRatingDeclaration: {len(aa) - len(unset)} answered, {len(unset)} unanswered"
                  + (f" ({', '.join(unset[:12])}{'...' if len(unset) > 12 else ''})" if unset else ""))

    print("\nAPP STORE VERSIONS")
    vers = get(f"/v1/apps/{aid}/appStoreVersions", **{"filter[platform]": "IOS", "limit": 5})
    for v in (vers or {}).get("data", []):
        va = v["attributes"]
        print(f"  version {va.get('versionString')} id={v['id']} state={va.get('appStoreState') or va.get('appVersionState')} "
              f"release={va.get('releaseType')} copyright={va.get('copyright')}")
        b = get(f"/v1/appStoreVersions/{v['id']}/build")
        show("build attached", b and b.get("data") and b["data"]["attributes"].get("version"))
        rd = get(f"/v1/appStoreVersions/{v['id']}/appStoreReviewDetail")
        if rd and rd.get("data"):
            ra = rd["data"]["attributes"]
            for k in ("contactFirstName", "contactLastName", "demoAccountRequired", "notes"):
                show("review " + k, "(set)" if k.startswith("contact") and ra.get(k) else ra.get(k))
            show("review contactEmail", "(set)" if ra.get("contactEmail") else None)
            show("review contactPhone", "(set)" if ra.get("contactPhone") else None)
        else:
            print("  review details: MISSING")
        locs = get(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")
        for l in (locs or {}).get("data", []):
            la = l["attributes"]
            print(f"  [{la.get('locale')}] localization id={l['id']}")
            for k in ("description", "keywords", "promotionalText", "supportUrl", "marketingUrl", "whatsNew"):
                val = la.get(k)
                show(k, (val[:70] + "...") if isinstance(val, str) and len(val) > 70 else val)
            sets = get(f"/v1/appStoreVersionLocalizations/{l['id']}/appScreenshotSets")
            for s in (sets or {}).get("data", []):
                shots = get(f"/v1/appScreenshotSets/{s['id']}/appScreenshots")
                print(f"    screenshots {s['attributes'].get('screenshotDisplayType')}: {len((shots or {}).get('data', []))}")
            if not (sets or {}).get("data"):
                print("    screenshots: MISSING")

    print("\nBUILDS (newest 6)")
    builds = get("/v1/builds", **{"filter[app]": aid, "sort": "-uploadedDate", "limit": 6})
    for b in (builds or {}).get("data", []):
        ba = b["attributes"]
        print(f"  build {ba.get('version')} id={b['id']} state={ba.get('processingState')} "
              f"uploaded={ba.get('uploadedDate')} expired={ba.get('expired')} "
              f"usesNonExemptEncryption={ba.get('usesNonExemptEncryption')}")
        bd = get(f"/v1/builds/{b['id']}/buildBetaDetail")
        if bd and bd.get("data"):
            da = bd["data"]["attributes"]
            print(f"    TestFlight: internal={da.get('internalBuildState')} external={da.get('externalBuildState')} "
                  f"autoNotify={da.get('autoNotifyEnabled')}")

    print("\nTESTFLIGHT GROUPS (tester counts only, no addresses)")
    groups = get(f"/v1/apps/{aid}/betaGroups", limit=50)
    for g in (groups or {}).get("data", []):
        ga = g["attributes"]
        gb = get(f"/v1/betaGroups/{g['id']}/builds", limit=50)
        nums = sorted({x["attributes"].get("version") for x in (gb or {}).get("data", [])}, key=lambda v: float(v) if v else 0)
        gt = get(f"/v1/betaGroups/{g['id']}/betaTesters", limit=200)
        print(f"  group id={g['id']} internal={ga.get('isInternalGroup')} allBuilds={ga.get('hasAccessToAllBuilds')} "
              f"testers={len((gt or {}).get('data', []))} builds={nums}")
    for b in (builds or {}).get("data", [])[:3]:
        it = get(f"/v1/builds/{b['id']}/individualTesters", limit=50)
        print(f"  build {b['attributes'].get('version')}: individual testers={len((it or {}).get('data', []))}")
        bundle = get(f"/v1/builds/{b['id']}/buildBundles")
        for bb in (bundle or {}).get("data", []):
            print(f"    bundle {bb['attributes'].get('bundleId')} families={bb['attributes'].get('deviceProtocols') or bb['attributes'].get('supportedArchitectures')} "
                  f"platformBuild={bb['attributes'].get('platformBuild')} minOS={bb['attributes'].get('minOsVersion')}")

    print("\nPRICING / AVAILABILITY")
    av = get(f"/v1/apps/{aid}/appAvailabilityV2")
    print(f"  availability record: {'present' if av and av.get('data') else 'MISSING'}")
    ps = get(f"/v1/apps/{aid}/appPriceSchedule")
    print(f"  price schedule: {'present' if ps and ps.get('data') else 'MISSING'}")

    print("\nAPP PRIVACY: not readable through the public API; check in App Store Connect > App Privacy.")


if __name__ == "__main__":
    sys.exit(main())
