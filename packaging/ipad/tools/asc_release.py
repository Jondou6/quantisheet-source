#!/usr/bin/env python3
"""Put the approved iOS version (Pending Developer Release) on sale.

    CONFIRM_VERSION=1.1.66 CONFIRM_BUILD=17.2 asc_release.py

Releases only when the version waiting for release has exactly that
version string and build; otherwise it changes nothing.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
import asc_status as asc  # noqa: E402

want_v = (os.environ.get("CONFIRM_VERSION") or "").strip()
want_b = (os.environ.get("CONFIRM_BUILD") or "").strip()
app = asc.get("/v1/apps", **{"filter[bundleId]": "com.quantisheet.app"})["data"][0]
vers = asc.get(f"/v1/apps/{app['id']}/appStoreVersions",
               **{"filter[platform]": "IOS", "filter[appStoreState]": "PENDING_DEVELOPER_RELEASE"})["data"]
if not vers:
    sys.exit("NOT released: no approved iOS version waiting for release")
v = vers[0]
b = (asc.get(f"/v1/appStoreVersions/{v['id']}/build") or {}).get("data") or {}
got_v, got_b = v["attributes"]["versionString"], (b.get("attributes") or {}).get("version")
if got_v != want_v or got_b != want_b:
    sys.exit(f"NOT released: waiting version is {got_v} build {got_b}, confirmed {want_v or '-'} build {want_b or '-'}")
asc.TOKEN = asc.TOKEN or asc.token()
req = urllib.request.Request(
    asc.API + "/v1/appStoreVersionReleaseRequests", method="POST",
    data=json.dumps({"data": {"type": "appStoreVersionReleaseRequests", "relationships": {
        "appStoreVersion": {"data": {"type": "appStoreVersions", "id": v["id"]}}}}}).encode(),
    headers={"Authorization": "Bearer " + asc.TOKEN, "Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        print(f"RELEASED: iOS {got_v} build {got_b} (HTTP {r.status})")
except urllib.error.HTTPError as e:
    sys.exit(f"release refused: HTTP {e.code}: {e.read().decode(errors='replace')[:1500]}")
time.sleep(15)
for x in asc.get(f"/v1/apps/{app['id']}/appStoreVersions", **{"filter[platform]": "IOS", "limit": 3})["data"]:
    print("now:", x["attributes"]["versionString"], x["attributes"]["appStoreState"])
