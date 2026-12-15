"""Take the macOS App Store version of QuantiSheet out of App Review, or
send it in (Dec 11). Only ever started by hand, with Jon's yes on the
exact build:

  ACTION=cancel   the macOS submission that is waiting for or in review
                  is cancelled, so the version can be edited
  ACTION=submit   the editable macOS version is submitted for review;
                  CONFIRM_BUILD must be the build attached to it
  ACTION=release  the approved macOS version (Pending Developer Release)
                  goes on sale; CONFIRM_BUILD must be its build

Never prints keys, tokens, emails or names.
"""
import base64
import json
import os
import sys
import time

import jwt
import requests

B = "https://api.appstoreconnect.apple.com"
_key = base64.b64decode(os.environ["ASC_KEY_P8_BASE64"]).decode()
TOK = jwt.encode({"iss": os.environ["ASC_ISSUER_ID"], "iat": int(time.time()),
                  "exp": int(time.time()) + 1150, "aud": "appstoreconnect-v1"},
                 _key, algorithm="ES256",
                 headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})
H = {"Authorization": "Bearer " + TOK, "Content-Type": "application/json"}


def call(method, path, body=None, **params):
    r = requests.request(method, B + path, headers=H, params=params or None,
                         data=json.dumps(body) if body is not None else None,
                         timeout=120)
    j = r.json() if r.content else {}
    ok = r.status_code in (200, 201, 204)
    print(f"  {method} {path.split('?')[0]} -> {r.status_code}")
    if not ok:
        print("     ", [(e.get("code"), (e.get("detail") or "")[:300])
                        for e in j.get("errors", [])])
        for e in j.get("errors", []):        # Apple's reasons, if it gives them
            more = (e.get("meta") or {}).get("associatedErrors")
            if more:
                print("      why:", json.dumps(more)[:1500])
    return ok, j


def mac_versions(aid):
    ok, j = call("GET", f"/v1/apps/{aid}/appStoreVersions",
                 **{"filter[platform]": "MAC_OS", "include": "build"})
    builds = {i["id"]: i["attributes"]["version"]
              for i in j.get("included", []) if i["type"] == "builds"}
    out = []
    for v in j.get("data", []):
        b = (v["relationships"].get("build", {}).get("data") or {}).get("id")
        out.append((v["id"], v["attributes"]["versionString"],
                    v["attributes"].get("appStoreState"), builds.get(b)))
    return out


def submissions(aid, states):
    ok, j = call("GET", "/v1/reviewSubmissions", **{
        "filter[app]": aid, "filter[platform]": "MAC_OS",
        "filter[state]": ",".join(states)})
    return j.get("data", []) if ok else []


def main():
    action = (os.environ.get("ACTION") or "").strip()
    ok, j = call("GET", "/v1/apps",
                 **{"filter[bundleId]": "com.quantisheet.app"})
    aid = j["data"][0]["id"]
    for v in mac_versions(aid):
        print("macOS version", v[1], v[2], "build", v[3])
    if action == "cancel":
        subs = submissions(aid, ["WAITING_FOR_REVIEW", "IN_REVIEW",
                                 "UNRESOLVED_ISSUES"])
        if not subs:
            print("nothing in review to cancel")
            return 1
        bad = 0
        for s in subs:
            print("cancelling submission in state", s["attributes"]["state"])
            ok, _ = call("PATCH", f"/v1/reviewSubmissions/{s['id']}", {
                "data": {"type": "reviewSubmissions", "id": s["id"],
                         "attributes": {"canceled": True}}})
            bad += not ok
        time.sleep(20)
        for v in mac_versions(aid):
            print("now: macOS version", v[1], v[2], "build", v[3])
        return 1 if bad else 0
    if action == "submit":
        want = (os.environ.get("CONFIRM_BUILD") or "").strip()
        v = next((x for x in mac_versions(aid) if x[2] in (
            "PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED",
            "METADATA_REJECTED")), None)
        if v is None:
            print("no editable macOS version to submit")
            return 1
        if not want or v[3] != want:
            print(f"NOT submitted: the version has build {v[3]}, "
                  f"confirmed build is {want or '(none)'}")
            return 1
        # after a rejection the old submission stays open with "unresolved
        # issues", still holding the version: send that one in again
        # (Dec 14: a new submission refused the version with a 409).
        # Otherwise reuse one being put together, else a new one.
        unresolved = submissions(aid, ["UNRESOLVED_ISSUES"])
        ready = submissions(aid, ["READY_FOR_REVIEW"])
        if unresolved:
            sid = unresolved[0]["id"]
            print("resubmitting the rejected submission")
            for r in ready:          # an empty one made by the failed try
                okr, jr = call("GET", f"/v1/reviewSubmissions/{r['id']}/items")
                if okr and not jr.get("data"):
                    call("PATCH", f"/v1/reviewSubmissions/{r['id']}", {
                        "data": {"type": "reviewSubmissions", "id": r["id"],
                                 "attributes": {"canceled": True}}})
            # its items stay marked with the rejection: mark them resolved
            # (the Resolution Center's "resolved" step), then send it in
            okr, jr = call("GET", f"/v1/reviewSubmissions/{sid}/items")
            for it in (jr.get("data") or []):
                print("  item state", it["attributes"])
                if it["attributes"].get("state") != "READY_FOR_REVIEW":
                    call("PATCH", f"/v1/reviewSubmissionItems/{it['id']}", {
                        "data": {"type": "reviewSubmissionItems",
                                 "id": it["id"],
                                 "attributes": {"resolved": True}}})
        elif ready:
            sid = ready[0]["id"]
        else:
            ok, j = call("POST", "/v1/reviewSubmissions", {"data": {
                "type": "reviewSubmissions",
                "attributes": {"platform": "MAC_OS"},
                "relationships": {"app": {"data": {
                    "type": "apps", "id": aid}}}}})
            if not ok:
                return 1
            sid = j["data"]["id"]
        ok, j = call("GET", f"/v1/reviewSubmissions/{sid}/items")
        if not (ok and j.get("data")):
            ok, _ = call("POST", "/v1/reviewSubmissionItems", {"data": {
                "type": "reviewSubmissionItems",
                "relationships": {
                    "reviewSubmission": {"data": {
                        "type": "reviewSubmissions", "id": sid}},
                    "appStoreVersion": {"data": {
                        "type": "appStoreVersions", "id": v[0]}}}}})
            if not ok:
                return 1
        ok, j = call("PATCH", f"/v1/reviewSubmissions/{sid}", {"data": {
            "type": "reviewSubmissions", "id": sid,
            "attributes": {"submitted": True}}})
        if not ok:
            return 1
        print("SUBMITTED: state", j["data"]["attributes"].get("state"))
        time.sleep(15)
        for x in mac_versions(aid):
            print("now: macOS version", x[1], x[2], "build", x[3])
        return 0
    if action == "release":
        # Jon, Dec 15: release the Mac app as soon as Apple approves it
        want = (os.environ.get("CONFIRM_BUILD") or "").strip()
        v = next((x for x in mac_versions(aid)
                  if x[2] == "PENDING_DEVELOPER_RELEASE"), None)
        if v is None:
            print("NOT released: no approved macOS version waiting for release")
            return 2
        if not want or v[3] != want:
            print(f"NOT released: the version has build {v[3]}, "
                  f"confirmed build is {want or '(none)'}")
            return 1
        ok, _ = call("POST", "/v1/appStoreVersionReleaseRequests", {"data": {
            "type": "appStoreVersionReleaseRequests",
            "relationships": {"appStoreVersion": {"data": {
                "type": "appStoreVersions", "id": v[0]}}}}})
        if not ok:
            return 1
        print("RELEASED: macOS", v[1], "build", v[3])
        time.sleep(15)
        for x in mac_versions(aid):
            print("now: macOS version", x[1], x[2], "build", x[3])
        return 0
    print("no ACTION: nothing done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
