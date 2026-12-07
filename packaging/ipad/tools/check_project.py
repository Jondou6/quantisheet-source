#!/usr/bin/env python3
"""Linux- and CI-friendly checks for the iPhone + iPad XcodeGen project.

    python3 packaging/ipad/tools/check_project.py

Exit 0 if the universal-device settings, document types, test host and
workflow destinations look right. Uses only the Python standard library
(no PyYAML). Does not need Xcode.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
IPAD = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(IPAD))


class Fail(Exception):
    pass


def _strip_comment(text):
    """Drop an unquoted # comment, keeping # inside quotes."""
    in_single = in_double = False
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'" and not in_double:
            in_single = not in_single
            out.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "#" and not in_single and not in_double:
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out).rstrip()


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def parse_simple_yaml_file(path):
    """Like parse_simple_yaml, but promote empty-dict values to lists when
    their children are dash-items. Implemented with a two-token walk that
    records the key to replace."""
    text = open(path, encoding="utf-8").read()
    root = {}
    stack = [(-1, root, None, None)]  # indent, container, parent_dict, key_in_parent

    for lineno, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        lead = raw[: len(raw) - len(raw.lstrip(" \t"))]
        if "\t" in lead:
            raise Fail(f"line {lineno}: tabs in indentation are not supported")
        indent = len(stripped) - len(stripped.lstrip(" "))
        body = stripped.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        indent0, parent, parent_dict, parent_key = stack[-1]

        is_list = body.startswith("- ")
        if is_list:
            body = body[2:].strip()
            if isinstance(parent, dict) and parent == {} and parent_dict is not None:
                # The empty dict was a placeholder for "key:"; promote to list.
                new_list = []
                parent_dict[parent_key] = new_list
                stack[-1] = (indent0, new_list, parent_dict, parent_key)
                parent = new_list
            if not isinstance(parent, list):
                raise Fail(f"line {lineno}: list item under a mapping with no list key")
            # Scalar item: - "Info.plist"  or  - QuantiSheetiPadTests
            if ":" not in body:
                parent.append(_unquote(body))
                continue
            item = {}
            parent.append(item)
            stack.append((indent, item, None, None))
            parent = item

        if ":" not in body:
            raise Fail(f"line {lineno}: expected 'key:' or 'key: value', got {body!r}")
        key, rest = body.split(":", 1)
        key = key.strip()
        if not key:
            raise Fail(f"line {lineno}: empty key")
        rest = rest.strip()
        if not isinstance(parent, dict):
            raise Fail(f"line {lineno}: key {key!r} is not inside a mapping")
        if rest == "":
            placeholder = {}
            parent[key] = placeholder
            stack.append((indent, placeholder, parent, key))
        else:
            parent[key] = _unquote(rest)

    return root


def load_plist(path):
    import plistlib
    with open(path, "rb") as fh:
        return plistlib.load(fh)


def check_project_yml(errors):
    path = os.path.join(IPAD, "project.yml")
    try:
        spec = parse_simple_yaml_file(path)
    except Fail as e:
        errors.append(f"project.yml: {e}")
        return
    family = (spec.get("settings") or {}).get("base", {}).get("TARGETED_DEVICE_FAMILY")
    if family != "1,2":
        errors.append(f"project.yml TARGETED_DEVICE_FAMILY should be '1,2' (iPhone+iPad), got {family!r}")
    try:
        app = spec["targets"]["QuantiSheetiPad"]
    except (KeyError, TypeError):
        errors.append("project.yml is missing targets.QuantiSheetiPad")
        return
    name = ((app.get("settings") or {}).get("base") or {}).get("PRODUCT_NAME")
    if name != "QuantiSheet":
        errors.append(f"PRODUCT_NAME should stay QuantiSheet, got {name!r}")
    try:
        tests = spec["targets"]["QuantiSheetiPadTests"]["settings"]["base"]
    except (KeyError, TypeError):
        errors.append("project.yml is missing QuantiSheetiPadTests settings")
        return
    host = tests.get("TEST_HOST", "")
    if "QuantiSheet.app/QuantiSheet" not in host:
        errors.append(f"TEST_HOST must point at QuantiSheet.app/QuantiSheet, got {host!r}")
    try:
        ui = spec["targets"]["QuantiSheetiPadUITests"]["settings"]["base"]
    except (KeyError, TypeError):
        errors.append("project.yml is missing QuantiSheetiPadUITests settings")
        return
    if ui.get("TEST_TARGET_NAME") != "QuantiSheetiPad":
        errors.append(f"UI TEST_TARGET_NAME should be the app target, got {ui.get('TEST_TARGET_NAME')!r}")
    try:
        tdeps = {d.get("target") for d in spec["targets"]["QuantiSheetiPadTests"].get("dependencies") or []}
    except (TypeError, AttributeError):
        tdeps = set()
    if "QuantiSheetiPad" not in tdeps:
        errors.append("unit tests must depend on the QuantiSheetiPad target")


def check_info_plist(errors):
    path = os.path.join(IPAD, "QuantiSheetiPad", "Info.plist")
    info = load_plist(path)
    types = info.get("CFBundleDocumentTypes") or []
    utis = [u for t in types for u in (t.get("LSItemContentTypes") or [])]
    if "com.adobe.pdf" not in utis:
        errors.append("Info.plist must declare com.adobe.pdf so Mail/Files can Open in QuantiSheet")
    pdf = [t for t in types if "com.adobe.pdf" in (t.get("LSItemContentTypes") or [])]
    # Editor + Default (Dec 7): Roger wants PDFs to open in QuantiSheet by
    # default, as they do in Acrobat today. iOS 26 Files "Always Open With"
    # and the Mac Finder "Change All" list apps that declare the type.
    if pdf and (pdf[0].get("CFBundleTypeRole") != "Editor" or pdf[0].get("LSHandlerRank") != "Default"):
        errors.append("the PDF document type should be role Editor, rank Default")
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
