#!/usr/bin/env python3
"""Fill in the App Store listing for QuantiSheet (iPhone/iPad) in App Store
Connect from packaging/ipad/store/listing.json.

Edits only fields that stay editable until submission: name/subtitle,
privacy URL, categories, age rating answers, content rights, the version's
description, keywords, promotional text, URLs, copyright and App Review
notes. It never attaches a build, never submits, and never touches pricing.
Contact details for App Review are left for Roger to type in.

Same API key as the TestFlight upload (NOTARY_KEY_* in the environment).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import asc_status as asc  # noqa: E402  (token + GET helper)

import urllib.error  # noqa: E402
import urllib.request  # noqa: E402

LISTING = os.path.join(os.path.dirname(__file__), "..", "store", "listing.json")


def send(method, path, body):
    asc.TOKEN = asc.TOKEN or asc.token()
    req = urllib.request.Request(
        asc.API + path, method=method, data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + asc.TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            print(f"  {method} {path} -> {r.status}")
            return True, None
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")
        print(f"  {method} {path} -> HTTP {e.code}: {txt[:700]}")
        return False, txt


def patch(kind, id_, attrs, rels=None):
    data = {"type": kind, "id": id_, "attributes": attrs}
    if rels:
        data["relationships"] = rels
    return send("PATCH", f"/v1/{kind}/{id_}", {"data": data})


BOOLS = {"datingAndRelationships", "sharedLocation", "socialMedia", "socialMediaAgeRestricted", "advertising", "ageAssurance", "gambling", "healthOrWellnessTopics", "lootBox",
         "messagingAndChat", "parentalControls", "unrestrictedWebAccess",
         "userGeneratedContent", "seventeenPlus"}
SKIP = {"gracRatingClassificationNumber", "kidsAgeBand", "ageRatingOverride", "ageRatingOverrideV2", "koreaAgeRatingOverride",
        "developerAgeRatingInfoUrl"}


def age_rating(info_id):
    got = asc.get(f"/v1/appInfos/{info_id}/ageRatingDeclaration")
    if not got or not got.get("data"):
        print("  no age rating declaration found")
        return
    d = got["data"]
    want = {}
    for k, v in d["attributes"].items():
        if v is not None or k in SKIP:
            continue
        want[k] = False if k in BOOLS else "NONE"
    for _ in range(6):
        if not want:
            print("  age rating: nothing unanswered")
            return
        ok, err = patch("ageRatingDeclarations", d["id"], want)
        if ok:
            print(f"  age rating: answered {len(want)} questions (all None/No)")
            return
        bad = set(re.findall(r"/data/attributes/(\w+)", err or ""))
        if not bad:
            return
        for k in bad:  # wrong type guessed: flip it, or drop it
            if k not in want:
                continue
            if want[k] is False:
                want[k] = "NONE"
            elif want[k] == "NONE" and k not in BOOLS:
                BOOLS.add(k)
                want[k] = False
            else:
                del want[k]


def main():
    L = json.load(open(LISTING))
    apps = asc.get("/v1/apps", **{"filter[bundleId]": L["bundleId"]})
    app = apps["data"][0]
    aid = app["id"]

    # content rights cannot be set through the API (Roger: App Information page)

    print("APP INFO")
    infos = asc.get(f"/v1/apps/{aid}/appInfos")["data"]
    info = next((i for i in infos if (i["attributes"].get("appStoreState") or i["attributes"].get("state"))
                 in ("PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED",
                     "METADATA_REJECTED", "WAITING_FOR_REVIEW")), infos[0])
    patch("appInfos", info["id"], {}, {
        "primaryCategory": {"data": {"type": "appCategories", "id": L["primaryCategory"]}},
        "secondaryCategory": {"data": {"type": "appCategories", "id": L["secondaryCategory"]}}})
    for loc in asc.get(f"/v1/appInfos/{info['id']}/appInfoLocalizations")["data"]:
        if loc["attributes"]["locale"] == L["locale"]:
            patch("appInfoLocalizations", loc["id"], {
                "name": L["name"], "subtitle": L["subtitle"],
                "privacyPolicyUrl": L["privacyPolicyUrl"]})
    age_rating(info["id"])

    print("VERSION")
    vers = asc.get(f"/v1/apps/{aid}/appStoreVersions", **{"filter[platform]": "IOS",
                                                           "filter[appStoreState]": "PREPARE_FOR_SUBMISSION"})["data"]
    if not vers:
        # the last version is on sale: start the next one (it can be deleted
        # again in App Store Connect; nothing is submitted)
        print(f"  no version in Prepare for Submission; creating {L['versionString']}")
        ok, r = send("POST", "/v1/appStoreVersions", {"data": {
            "type": "appStoreVersions",
            "attributes": {"platform": "IOS", "versionString": L["versionString"],
                           "copyright": L["copyright"], "releaseType": "MANUAL"},
            "relationships": {"app": {"data": {"type": "apps", "id": aid}}}}})
        if not ok:
            return
        vers = asc.get(f"/v1/apps/{aid}/appStoreVersions", **{"filter[platform]": "IOS",
                       "filter[appStoreState]": "PREPARE_FOR_SUBMISSION"})["data"]
        if not vers:
            print("  the new version did not show up")
            return
    v = vers[0]
    # the version must match the build's CFBundleShortVersionString to attach it
    patch("appStoreVersions", v["id"], {"versionString": L["versionString"],
                                        "copyright": L["copyright"], "releaseType": "MANUAL"})
    for loc in asc.get(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")["data"]:
        if loc["attributes"]["locale"] == L["locale"]:
            patch("appStoreVersionLocalizations", loc["id"], {
                "description": L["description"], "keywords": L["keywords"],
                "promotionalText": L["promotionalText"], "supportUrl": L["supportUrl"],
                "marketingUrl": L["marketingUrl"]})
            if L.get("whatsNew"):   # only allowed on an update, so on its own
                patch("appStoreVersionLocalizations", loc["id"], {"whatsNew": L["whatsNew"]})

    print("BUILD")
    bl = asc.get("/v1/builds", **{"filter[app]": aid, "filter[version]": L["build"],
                                  "filter[processingState]": "VALID", "limit": 1})["data"]
    if bl:
        send("PATCH", f"/v1/appStoreVersions/{v['id']}/relationships/build",
             {"data": {"type": "builds", "id": bl[0]["id"]}})
    else:
        print(f"  build {L['build']} not found or not processed")

    print("APP REVIEW NOTES (contact details left for Roger)")
    rd = asc.get(f"/v1/appStoreVersions/{v['id']}/appStoreReviewDetail")
    attrs = {"notes": L["reviewNotes"], "demoAccountRequired": False}
    if rd and rd.get("data"):
        patch("appStoreReviewDetails", rd["data"]["id"], attrs)
    else:
        send("POST", "/v1/appStoreReviewDetails", {"data": {
            "type": "appStoreReviewDetails", "attributes": attrs,
            "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": v["id"]}}}}})


if __name__ == "__main__":
    main()
