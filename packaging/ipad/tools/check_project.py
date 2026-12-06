#!/usr/bin/env python3
"""Linux-friendly checks for the iPhone + iPad XcodeGen project.

    python3 packaging/ipad/tools/check_project.py

Exit 0 if the universal-device settings, document types, test host and
workflow destinations look right. Does not need Xcode.
"""
from __future__ import annotations

import os
import sys

try:
    import yaml
except ImportError:
    yaml = None

try:
    import plistlib
except ImportError:
    plistlib = None

HERE = os.path.dirname(os.path.abspath(__file__))
IPAD = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(IPAD))


class Fail(Exception):
    pass


def load_yaml(path):
    if yaml is None:
        raise Fail("PyYAML is required")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_plist(path):
    if plistlib is None:
        raise Fail("plistlib is required")
    with open(path, "rb") as fh:
        return plistlib.load(fh)


def check_project_yml(errors):
    path = os.path.join(IPAD, "project.yml")
    spec = load_yaml(path)
    family = (spec.get("settings") or {}).get("base", {}).get("TARGETED_DEVICE_FAMILY")
    if family != "1,2":
        errors.append(f"project.yml TARGETED_DEVICE_FAMILY should be '1,2' (iPhone+iPad), got {family!r}")
    app = spec["targets"]["QuantiSheetiPad"]
    name = app.get("settings", {}).get("base", {}).get("PRODUCT_NAME")
    if name != "QuantiSheet":
        errors.append(f"PRODUCT_NAME should stay QuantiSheet, got {name!r}")
    tests = spec["targets"]["QuantiSheetiPadTests"]["settings"]["base"]
    host = tests.get("TEST_HOST", "")
    if "QuantiSheet.app/QuantiSheet" not in host:
        errors.append(f"TEST_HOST must point at QuantiSheet.app/QuantiSheet, got {host!r}")
    ui = spec["targets"]["QuantiSheetiPadUITests"]["settings"]["base"]
    if ui.get("TEST_TARGET_NAME") != "QuantiSheetiPad":
        errors.append(f"UI TEST_TARGET_NAME should be the app target, got {ui.get('TEST_TARGET_NAME')!r}")
    tdeps = {d.get("target") for d in spec["targets"]["QuantiSheetiPadTests"].get("dependencies") or []}
    if "QuantiSheetiPad" not in tdeps:
        errors.append("unit tests must depend on the QuantiSheetiPad target")


def check_info_plist(errors):
    path = os.path.join(IPAD, "QuantiSheetiPad", "Info.plist")
    info = load_plist(path)
    types = info.get("CFBundleDocumentTypes") or []
    utis = [u for t in types for u in (t.get("LSItemContentTypes") or [])]
    if "com.adobe.pdf" not in utis:
        errors.append("Info.plist must declare com.adobe.pdf so Mail/Files can Open in QuantiSheet")
    if not info.get("LSSupportsOpeningDocumentsInPlace"):
        errors.append("LSSupportsOpeningDocumentsInPlace should be true")
    phone = info.get("UISupportedInterfaceOrientations") or []
    if "UIInterfaceOrientationPortrait" not in phone:
        errors.append(f"iPhone orientations must include portrait, got {phone}")
    pad = info.get("UISupportedInterfaceOrientations~ipad") or []
    if "UIInterfaceOrientationPortrait" not in pad:
        errors.append(f"iPad orientations must include portrait, got {pad}")
    launch = info.get("UILaunchScreen") or {}
    if launch.get("UIColorName") != "LaunchBackground":
        errors.append(f"UILaunchScreen should use LaunchBackground, got {launch}")
    color = os.path.join(IPAD, "QuantiSheetiPad", "Assets.xcassets",
                         "LaunchBackground.colorset", "Contents.json")
    if not os.path.isfile(color):
        errors.append(f"missing {color}")


def check_workflow(errors):
    path = os.path.join(REPO, ".github", "workflows", "ipad-build.yml")
    text = open(path, encoding="utf-8").read()
    if "steps.sim.outputs.ipad" not in text or "steps.sim.outputs.iphone" not in text:
        errors.append("workflow must test both an iPad and an iPhone simulator destination")
    if "TestResults-iphone.xcresult" not in text:
        errors.append("workflow should save the iPhone simulator test results")


def check_export_options(errors):
    path = os.path.join(IPAD, "ExportOptions.plist")
    opts = load_plist(path)
    if opts.get("method") not in ("app-store-connect", "app-store"):
        errors.append(f"ExportOptions method should be app-store-connect, got {opts.get('method')!r}")
    if opts.get("signingStyle") != "manual":
        errors.append(f"ExportOptions signingStyle should be manual, got {opts.get('signingStyle')!r}")
    if opts.get("teamID") != "U92FU2PF24":
        errors.append(f"ExportOptions teamID should be U92FU2PF24, got {opts.get('teamID')!r}")
    profiles = opts.get("provisioningProfiles") or {}
    if "com.quantisheet.app" not in profiles:
        errors.append("ExportOptions must name the com.quantisheet.app profile")


def main():
    errors = []
    for fn in (check_project_yml, check_info_plist, check_workflow, check_export_options):
        try:
            fn(errors)
        except Fail as e:
            errors.append(str(e))
        except Exception as e:
            errors.append(f"{fn.__name__}: {type(e).__name__}: {e}")
    if errors:
        print("check_project: FAIL")
        for e in errors:
            print("  - " + e)
        return 1
    print("check_project: ok (universal iPhone+iPad settings, PDF document type, TEST_HOST, workflow destinations)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
