"""Fill in the macOS App Store version of QuantiSheet in App Store Connect
from .github/asc/mac_listing.json (Dec 8).

Writes only the macOS version's own fields: version string (it must match
the build), copyright, manual release, description, keywords, promotional
text, support and marketing URLs, App Review notes, the build, and the
Mac screenshots (PNG files in SHOTS_DIR, 2880 x 1800). It never touches
the app-level fields iOS and macOS share (name, subtitle, privacy URL,
categories, age rating: the iPhone/iPad listing sets those), never
submits for review, and never prints keys, tokens, emails or names.
App Review contact details are left for Roger to type in.
"""
import base64
import glob
import hashlib
import json
import os
import sys
import time

import jwt
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
L = json.load(open(os.path.join(HERE, "mac_listing.json"), encoding="utf-8"))
B = "https://api.appstoreconnect.apple.com"
_key = base64.b64decode(os.environ["ASC_KEY_P8_BASE64"]).decode()
TOK = jwt.encode({"iss": os.environ["ASC_ISSUER_ID"], "iat": int(time.time()),
                  "exp": int(time.time()) + 1150, "aud": "appstoreconnect-v1"},
                 _key, algorithm="ES256",
                 headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})
H = {"Authorization": "Bearer " + TOK, "Content-Type": "application/json"}
PROBLEMS = []


def call(method, path, body=None, **params):
    r = requests.request(method, B + path, headers=H, params=params or None,
                         data=json.dumps(body) if body is not None else None,
                         timeout=120)
    j = r.json() if r.content else {}
    ok = r.status_code in (200, 201, 204)
    print(f"  {method} {path.split('?')[0]} -> {r.status_code}")
    if not ok:
        errs = [(e.get("code"), (e.get("detail") or "")[:300])
                for e in j.get("errors", [])]
        print("     ", errs)
        PROBLEMS.append(f"{method} {path}: {r.status_code} {errs}")
    return ok, j


def get(path, **params):
    ok, j = call("GET", path, **params)
    return j if ok else None


def main():
    app = get("/v1/apps", **{"filter[bundleId]": L["bundleId"]})["data"][0]
    aid = app["id"]
    vers = get(f"/v1/apps/{aid}/appStoreVersions",
               **{"filter[platform]": "MAC_OS"})["data"]
    v = next((x for x in vers if (x["attributes"].get("appStoreState") or "")
              in ("PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED",
                  "METADATA_REJECTED")), None)
    if v is None:
        print("no editable macOS version")
        return 1
    vid = v["id"]
    print("VERSION", v["attributes"].get("versionString"))
    call("PATCH", f"/v1/appStoreVersions/{vid}", {"data": {
        "type": "appStoreVersions", "id": vid, "attributes": {
            "versionString": L["versionString"],
            "copyright": L["copyright"],
            "releaseType": L["releaseType"]}}})

    print("LOCALIZATION")
    locs = get(f"/v1/appStoreVersions/{vid}/appStoreVersionLocalizations")
    loc = next(x for x in locs["data"] if x["attributes"]["locale"] == L["locale"])
    attrs = {k: L[k] for k in ("description", "keywords", "promotionalText",
                                "supportUrl", "marketingUrl")}
    call("PATCH", f"/v1/appStoreVersionLocalizations/{loc['id']}", {"data": {
        "type": "appStoreVersionLocalizations", "id": loc["id"],
        "attributes": attrs}})

    print("BUILD")
    bs = get("/v1/builds", **{"filter[app]": aid, "filter[version]": L["buildVersion"],
                              "filter[preReleaseVersion.platform]": "MAC_OS"})
    if bs and bs["data"]:
        b = bs["data"][0]
        print("  build", b["attributes"]["version"], b["attributes"]["processingState"])
        call("PATCH", f"/v1/appStoreVersions/{vid}/relationships/build",
             {"data": {"type": "builds", "id": b["id"]}})
    else:
        PROBLEMS.append("build not found")

    print("APP REVIEW NOTES")
    rd = get(f"/v1/appStoreVersions/{vid}/appStoreReviewDetail")
    attrs = {"notes": L["reviewNotes"], "demoAccountRequired": False}
    if rd and rd.get("data"):
        call("PATCH", f"/v1/appStoreReviewDetails/{rd['data']['id']}", {"data": {
            "type": "appStoreReviewDetails", "id": rd["data"]["id"],
            "attributes": attrs}})
    else:
        call("POST", "/v1/appStoreReviewDetails", {"data": {
            "type": "appStoreReviewDetails", "attributes": attrs,
            "relationships": {"appStoreVersion": {"data": {
                "type": "appStoreVersions", "id": vid}}}}})

    shots = sorted(glob.glob(os.path.join(os.environ.get("SHOTS_DIR", ""), "*.png")))
    print("SCREENSHOTS", len(shots))
    if shots:
        upload_screenshots(loc["id"], shots)

    print("\nRESULT:", "all written" if not PROBLEMS else
          f"{len(PROBLEMS)} problem(s)")
    for p in PROBLEMS:
        print(" -", p[:400])
    return 1 if PROBLEMS else 0


def upload_screenshots(loc_id, shots):
    sets = get(f"/v1/appStoreVersionLocalizations/{loc_id}/appScreenshotSets")
    s = next((x for x in (sets or {}).get("data", [])
              if x["attributes"]["screenshotDisplayType"] == "APP_DESKTOP"), None)
    if s is None:
        ok, j = call("POST", "/v1/appScreenshotSets", {"data": {
            "type": "appScreenshotSets",
            "attributes": {"screenshotDisplayType": "APP_DESKTOP"},
            "relationships": {"appStoreVersionLocalization": {"data": {
                "type": "appStoreVersionLocalizations", "id": loc_id}}}}})
        if not ok:
            return
        s = j["data"]
    # replace what is there: same four pictures, in order
    old = get(f"/v1/appScreenshotSets/{s['id']}/appScreenshots")
    for o in (old or {}).get("data", []):
        call("DELETE", f"/v1/appScreenshots/{o['id']}")
    for path in shots:
        data = open(path, "rb").read()
        ok, j = call("POST", "/v1/appScreenshots", {"data": {
            "type": "appScreenshots",
            "attributes": {"fileName": os.path.basename(path), "fileSize": len(data)},
            "relationships": {"appScreenshotSet": {"data": {
                "type": "appScreenshotSets", "id": s["id"]}}}}})
        if not ok:
            continue
        sid = j["data"]["id"]
        for op in j["data"]["attributes"]["uploadOperations"]:
            part = data[op["offset"]:op["offset"] + op["length"]]
            hdrs = {h["name"]: h["value"] for h in op.get("requestHeaders", [])}
            r = requests.request(op["method"], op["url"], headers=hdrs,
                                 data=part, timeout=120)
            if r.status_code not in (200, 201, 204):
                PROBLEMS.append(f"upload part of {path}: {r.status_code}")
        call("PATCH", f"/v1/appScreenshots/{sid}", {"data": {
            "type": "appScreenshots", "id": sid, "attributes": {
                "uploaded": True,
                "sourceFileChecksum": hashlib.md5(data).hexdigest()}}})
        print("   uploaded", os.path.basename(path))


if __name__ == "__main__":
    sys.exit(main())
