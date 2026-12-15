#!/usr/bin/env python3
"""Submit the iOS version waiting in Prepare for Submission to App Review.

Only run this after Jon says yes. It submits exactly the version and build
named in packaging/ipad/store/listing.json and stops if App Store Connect
shows anything else. Release stays MANUAL: Apple's approval does not put it
on sale; Jon releases it.
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
import asc_status as asc  # noqa: E402

L = json.load(open(os.path.join(os.path.dirname(__file__), "..", "store", "listing.json")))


def call(method, path, body):
    asc.TOKEN = asc.TOKEN or asc.token()
    req = urllib.request.Request(
        asc.API + path, method=method, data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + asc.TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            print(f"  {method} {path} -> {r.status}")
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        print(f"  {method} {path} -> HTTP {e.code}: {e.read().decode(errors='replace')[:1500]}")
        sys.exit(1)


app = asc.get("/v1/apps", **{"filter[bundleId]": L["bundleId"]})["data"][0]
vers = asc.get(f"/v1/apps/{app['id']}/appStoreVersions",
               **{"filter[platform]": "IOS", "filter[appStoreState]": "PREPARE_FOR_SUBMISSION"})["data"]
if len(vers) != 1 or vers[0]["attributes"]["versionString"] != L["versionString"]:
    sys.exit(f"expected one IOS {L['versionString']} in Prepare for Submission, found "
             f"{[v['attributes']['versionString'] for v in vers]}")
v = vers[0]
if v["attributes"].get("releaseType") != "MANUAL":
    sys.exit("release type is not MANUAL; not submitting")
b = (asc.get(f"/v1/appStoreVersions/{v['id']}/build") or {}).get("data")
if not b or b["attributes"]["version"] != L["build"]:
    sys.exit(f"build {L['build']} is not attached")
print(f"SUBMIT IOS {L['versionString']} build {L['build']} (manual release)")

# reuse an open, unsubmitted IOS review submission if one exists
subs = asc.get("/v1/reviewSubmissions", **{"filter[app]": app["id"], "filter[platform]": "IOS",
                                          "filter[state]": "READY_FOR_REVIEW"})["data"]
if subs:
    sid = subs[0]["id"]
    print(f"  reusing review submission {sid}")
else:
    sid = call("POST", "/v1/reviewSubmissions", {"data": {
        "type": "reviewSubmissions", "attributes": {"platform": "IOS"},
        "relationships": {"app": {"data": {"type": "apps", "id": app["id"]}}}}})["data"]["id"]
items = asc.get(f"/v1/reviewSubmissions/{sid}/items")["data"]
if not items:
    call("POST", "/v1/reviewSubmissionItems", {"data": {
        "type": "reviewSubmissionItems",
        "relationships": {"reviewSubmission": {"data": {"type": "reviewSubmissions", "id": sid}},
                          "appStoreVersion": {"data": {"type": "appStoreVersions", "id": v["id"]}}}}})
r = call("PATCH", f"/v1/reviewSubmissions/{sid}", {"data": {
    "type": "reviewSubmissions", "id": sid, "attributes": {"submitted": True}}})
print(f"  review submission state: {r['data']['attributes'].get('state')}")
