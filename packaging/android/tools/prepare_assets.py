#!/usr/bin/env python3
"""Put the pinned QuantiSheet web build into the Android app's assets.

The Android app's pin is packaging/android/web-manifest.sha256 (one
SHA-256 per file of the web build). The iPhone and iPad app's
fetch-and-check tool (packaging/ipad/tools/fetch_web_bundle.py) does the
work: each file is downloaded from the live site, or copied from
--source DIR, and its SHA-256 is checked. Files of the pinned build that
the live site does not serve yet are kept in packaging/android/web-overlay
and are checked the same way. The page bridge is the iPhone and iPad
app's native-bridge.js, copied unchanged.

    python3 packaging/android/tools/prepare_assets.py [--source DIR]

Fills (both are git-ignored):
    packaging/android/app/src/main/assets/web/
    packaging/android/app/src/main/assets/native/native-bridge.js
"""
import argparse
import importlib.util
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ANDROID = os.path.dirname(HERE)
IPAD = os.path.join(os.path.dirname(ANDROID), "ipad")
ASSETS = os.path.join(ANDROID, "app", "src", "main", "assets")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", help="local folder with the unpacked web build")
    args = ap.parse_args(argv)

    spec = importlib.util.spec_from_file_location(
        "fetch_web_bundle", os.path.join(IPAD, "tools", "fetch_web_bundle.py"))
    fetch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetch)

    fetch.MANIFEST = os.path.join(ANDROID, "web-manifest.sha256")
    dest = os.path.join(ASSETS, "web")
    os.makedirs(dest, exist_ok=True)
    # files of the pinned build that are not live yet (checked below like
    # every other file: a wrong one is fetched again or fails the check)
    overlay = os.path.join(ANDROID, "web-overlay")
    carried = 0
    for root, _dirs, files in os.walk(overlay):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), overlay)
            if rel == "README.md":
                continue
            out = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            shutil.copyfile(os.path.join(root, name), out)
            carried += 1
    if carried:
        print(f"{carried} files taken from web-overlay (not live yet)")
    fetch_args = ["--dest", dest]
    if args.source:
        fetch_args += ["--source", args.source]
    code = fetch.main(fetch_args)
    if code:
        return code

    os.makedirs(os.path.join(ASSETS, "native"), exist_ok=True)
    shutil.copyfile(
        os.path.join(IPAD, "QuantiSheetiPad", "Web", "native-bridge.js"),
        os.path.join(ASSETS, "native", "native-bridge.js"))
    with open(os.path.join(dest, "version.json"), encoding="utf-8") as fh:
        print("web build in the Android assets:", fh.read().strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
