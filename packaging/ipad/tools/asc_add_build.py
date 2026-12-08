#!/usr/bin/env python3
"""Add a build to the internal TestFlight group, so internal testers can
install it. The group does not get every build automatically (Dec 8: builds
8 and 13 were uploaded but never added, so testers only saw build 6).

    asc_add_build.py              newest valid build
    asc_add_build.py --version 14 --wait 45   wait up to 45 min for build 14
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
import asc_status as asc  # noqa: E402
from asc_metadata import send  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--version")
ap.add_argument("--wait", type=int, default=0, help="minutes to wait for Apple's processing")
a = ap.parse_args()

app = asc.get("/v1/apps", **{"filter[bundleId]": "com.quantisheet.app"})["data"][0]
deadline = time.time() + a.wait * 60
while True:
    q = {"filter[app]": app["id"], "sort": "-uploadedDate", "limit": 1}
    if a.version:
        q["filter[version]"] = a.version
    found = (asc.get("/v1/builds", **q) or {}).get("data", [])
    state = found[0]["attributes"].get("processingState") if found else "NOT YET LISTED"
    if state == "VALID":
        break
    if time.time() > deadline or state in ("FAILED", "INVALID"):
        print(f"::error::build {a.version or 'newest'} is {state}; not added to the internal TestFlight group")
        sys.exit(1)
    print(f"build {a.version or 'newest'}: {state}; waiting")
    time.sleep(60)
    asc.TOKEN = None  # tokens last 18 minutes
b = found[0]
print(f"build {b['attributes']['version']} processed by Apple")
ok = False
for g in asc.get(f"/v1/apps/{app['id']}/betaGroups", limit=50)["data"]:
    if g["attributes"].get("isInternalGroup"):
        ok, _ = send("POST", f"/v1/betaGroups/{g['id']}/relationships/builds",
                     {"data": [{"type": "builds", "id": b["id"]}]})
print("INSTALLABLE: build %s is in the internal TestFlight group" % b["attributes"]["version"] if ok
      else "::error::could not add the build to the internal TestFlight group")
sys.exit(0 if ok else 1)
