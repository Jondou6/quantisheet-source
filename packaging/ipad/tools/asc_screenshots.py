#!/usr/bin/env python3
"""Upload the App Store screenshots in packaging/ipad/store/screenshots/
(iphone69 = 6.9-inch iPhone, ipad13 = 13-inch iPad) to the iOS version in
Prepare for Submission, en-US. Replaces what is already in those two sets.
Never submits anything."""
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
import asc_status as asc  # noqa: E402
from asc_metadata import send  # noqa: E402

HERE = os.path.join(os.path.dirname(__file__), "..", "store", "screenshots")
TYPES = {"iphone69": "APP_IPHONE_67", "ipad13": "APP_IPAD_PRO_3GEN_129"}


def post(path, body):
    asc.TOKEN = asc.TOKEN or asc.token()
    req = urllib.request.Request(asc.API + path, method="POST", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + asc.TOKEN,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print(f"  POST {path} -> HTTP {e.code}: {e.read().decode(errors='replace')[:600]}")
        return None


def delete(path):
    asc.TOKEN = asc.TOKEN or asc.token()
    req = urllib.request.Request(asc.API + path, method="DELETE",
                                 headers={"Authorization": "Bearer " + asc.TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status
    except urllib.error.HTTPError as e:
        print(f"  DELETE {path} -> HTTP {e.code}")
        return e.code


def main():
    app = asc.get("/v1/apps", **{"filter[bundleId]": "com.quantisheet.app"})["data"][0]
    v = asc.get(f"/v1/apps/{app['id']}/appStoreVersions",
                **{"filter[platform]": "IOS", "filter[appStoreState]": "PREPARE_FOR_SUBMISSION"})["data"][0]
    loc = next(l for l in asc.get(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")["data"]
               if l["attributes"]["locale"] == "en-US")
    sets = {s["attributes"]["screenshotDisplayType"]: s["id"]
            for s in asc.get(f"/v1/appStoreVersionLocalizations/{loc['id']}/appScreenshotSets")["data"]}
    bad = 0
    for folder, dtype in TYPES.items():
        print(f"{folder} -> {dtype}")
        if dtype in sets:
            sid = sets[dtype]
            for old in asc.get(f"/v1/appScreenshotSets/{sid}/appScreenshots")["data"]:
                delete(f"/v1/appScreenshots/{old['id']}")
        else:
            r = post("/v1/appScreenshotSets", {"data": {"type": "appScreenshotSets",
                     "attributes": {"screenshotDisplayType": dtype},
                     "relationships": {"appStoreVersionLocalization": {"data": {
                         "type": "appStoreVersionLocalizations", "id": loc["id"]}}}}})
            if not r:
                bad += 1
                continue
            sid = r["data"]["id"]
        for name in sorted(os.listdir(os.path.join(HERE, folder))):
            path = os.path.join(HERE, folder, name)
            data = open(path, "rb").read()
            r = post("/v1/appScreenshots", {"data": {"type": "appScreenshots",
                     "attributes": {"fileName": name, "fileSize": len(data)},
                     "relationships": {"appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": sid}}}}})
            if not r:
                bad += 1
                continue
            shot = r["data"]
            for op in shot["attributes"]["uploadOperations"]:
                part = data[op["offset"]:op["offset"] + op["length"]]
                req = urllib.request.Request(op["url"], method=op["method"], data=part,
                                             headers={h["name"]: h["value"] for h in op["requestHeaders"]})
                urllib.request.urlopen(req, timeout=120).read()
            ok, _ = send("PATCH", f"/v1/appScreenshots/{shot['id']}", {"data": {
                "type": "appScreenshots", "id": shot["id"],
                "attributes": {"uploaded": True, "sourceFileChecksum": hashlib.md5(data).hexdigest()}}})
            print(f"  {name}: {'uploaded' if ok else 'FAILED'}")
            bad += 0 if ok else 1
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
