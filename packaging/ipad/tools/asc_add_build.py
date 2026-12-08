#!/usr/bin/env python3
"""Add the newest valid build to the internal TestFlight group, so internal
testers can install it (the group does not get every build automatically).
Only this one change; prints the result."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import asc_status as asc  # noqa: E402
from asc_metadata import send  # noqa: E402

app = asc.get("/v1/apps", **{"filter[bundleId]": "com.quantisheet.app"})["data"][0]
builds = asc.get("/v1/builds", **{"filter[app]": app["id"], "sort": "-uploadedDate", "limit": 1,
                                  "filter[processingState]": "VALID"})["data"]
b = builds[0]
print(f"newest valid build: {b['attributes']['version']}")
for g in asc.get(f"/v1/apps/{app['id']}/betaGroups", limit=50)["data"]:
    if g["attributes"].get("isInternalGroup"):
        send("POST", f"/v1/betaGroups/{g['id']}/relationships/builds",
             {"data": [{"type": "builds", "id": b["id"]}]})
