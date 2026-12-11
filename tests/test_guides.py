"""The Features and How-To Guides (Jon, Dec 9: one each for Windows, Mac,
Linux, and iPad and iPhone, brought up to date with every update). These read the
guide sources only: no PDF is built, nothing is opened."""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDE = os.path.join(ROOT, "docs", "guide")
sys.path.insert(0, GUIDE)

import build                                              # noqa: E402


def test_the_guides_read():
    names = set(build.platforms())
    assert names == {"windows", "mac", "linux", "ios", "android"}
    for name in names:
        src = build.source(name)
        body, toc = build.parse(src)
        assert len(toc) > 10 and "<h1" in body
        assert "{{" not in src and "@if" not in src and "@endif" not in src


def test_a_guide_never_names_a_later_version():
    """The Mac build lags: its guide leaves out what it doesn't have."""
    p = build.platforms()["mac"]
    v = build.platform_version(p)
    src = build.source("mac")
    assert build.newer_tags(src, v) == []
    text = build.for_platform("- A made-up tool (1.1.99).", {"mac"}, v)
    assert [t[1] for t in build.newer_tags(text, v)] == ["1.1.99"]


def test_lines_for_one_platform_only():
    src = "\n".join([
        "[win] - Windows line with Ctrl+K on this PC",
        "[mac] - Mac line, as the Windows guide says Ctrl",
        "[1.1.61] - New in 1.1.61",
        "[!1.1.61] - Before 1.1.61",
        "- Both: press Ctrl+S{{win| on Windows}}{{mac| on the Mac}}.",
        "@if mac", "- Mac block", "@endif"])
    win = build.for_platform(src, {"win", "desktop"}, "1.1.61")
    mac = build.for_platform(src, {"mac", "desktop"}, "1.1.58")
    assert "Windows line with Ctrl+K on this PC" in win
    assert "New in 1.1.61" in win and "Before 1.1.61" not in win
    assert "Mac line" not in win and "Mac block" not in win
    assert "press Ctrl+S on Windows." in win
    assert "Windows line" not in mac and "New in 1.1.61" not in mac
    assert "Before 1.1.61" in mac and "Mac block" in mac
    assert "press Command+S on the Mac." in mac
    # words written for the Mac are left as typed
    assert "as the Windows guide says Ctrl" in mac


def test_store_build_marks():
    build.P = {"store_build": "1.1.60-w6p"}
    src = "- Tool{{store<w6s| Next update.}}{{store<w6p| Never.}}"
    assert build.for_platform(src, {"ios"}, "1.1.61-w6t") == \
        "- Tool Next update."
    build.P = {"store_build": "1.1.61-w6t"}
    assert build.for_platform(src, {"ios"}, "1.1.61-w6t") == "- Tool"


def test_the_mac_guide_covers_this_version():
    """Every Mac build carries its own guide, so the Mac guide is for the
    program's version, and says what the Mac App Store version lacks."""
    p = build.platforms()["mac"]
    assert build.platform_version(p) == build.app_version()
    text = build.source("mac")
    assert "not in the Mac App Store version" in text
    # no IT policies on a Mac, and it cannot make a scan searchable itself
    assert "IT department can turn" not in text
    assert "need Make Searchable (OCR) first" not in text
    assert "run **Make Searchable (OCR)** first" not in text


def test_android_guide_words_and_lines():
    """The Android guide is the iPad and iPhone source: its own lines, and
    a phone and a tablet for an iPhone and an iPad."""
    build.P = {"store_build": "1.1.62-w6v"}
    src = ("On an iPhone tap More; on an iPad the >> menu.\n"
           "[ios] From the App Store.\n"
           "[android] From quantisheet.com, not an iPhone.\n"
           "Save.{{android| Android asks where.}}{{ios| iOS asks where.}}")
    assert build.for_platform(src, {"android"}, "1.1.63-w6w") == (
        "On a phone tap More; on a tablet the >> menu.\n"
        "From quantisheet.com, not an iPhone.\n"
        "Save. Android asks where.")
    assert build.for_platform(src, {"ios"}, "1.1.63-w6w") == (
        "On an iPhone tap More; on an iPad the >> menu.\n"
        "From the App Store.\n"
        "Save. iOS asks where.")
    text = build.source("android")
    assert "iPhone" not in text and "iPad" not in text and "iOS" not in text
    assert "App Store" not in text
    assert "Save to device" in text and "cannot print" in text


def test_this_version_has_its_menus():
    """A version bump reads the menus again (python tools/build_guides.py),
    so chapter 8 lists what this version really has."""
    v = build.app_version()
    path = os.path.join(GUIDE, "menus", v + ".json")
    assert os.path.isfile(path), (
        f"docs/guide/menus/{v}.json is missing: run "
        "python tools/build_guides.py to bring the guides up to date")
    data = json.load(open(path, encoding="utf-8"))
    assert data["menus"] and data["ribbon"]


def test_this_version_is_in_the_guide():
    """When this version's release notes list something new, the Windows
    guide has at least one line marked with the version."""
    v = build.app_version()
    notes = os.path.join(ROOT, "docs", f"TEAM_NOTES_{v}.txt")
    if not os.path.isfile(notes):
        pytest.skip("no release notes for this version yet")
    text = open(notes, encoding="utf-8").read()
    if not re.search(r"^- New\b", text, re.M):
        pytest.skip("nothing new in this version's notes")
    src = open(os.path.join(GUIDE, "guide_src.txt"), encoding="utf-8").read()
    assert f"({v})" in src or f"({v};" in src, (
        f"docs/TEAM_NOTES_{v}.txt lists new features, but "
        f"docs/guide/guide_src.txt has no line marked ({v}). Add them "
        "(docs/guide/README.md), then run python tools/build_guides.py")


def test_guide_pictures_exist():
    for name in build.platforms():
        for m in re.finditer(r"^@img ([^|]+)", build.source(name), re.M):
            for f in m.group(1).split("+"):
                assert os.path.isfile(os.path.join(GUIDE, "img", f.strip()))


def test_linux_guide_is_the_windows_one_in_linux_words():
    """Same program, same keys; no Windows-only tools; a PC is a
    computer; OCR stays (Linux has Tesseract, the Mac App Store copy
    doesn't)."""
    src = "\n".join([
        "[win] - Voice commands on a PC",
        "[mac] - Mac line",
        "[linux] - Linux line, on a PC as typed",
        "[!mac] - Make Searchable (OCR) on your PC: press Ctrl+F",
        "- Open a Command Prompt{{win| in Windows}}{{linux| on Linux}}."])
    lin = build.for_platform(src, {"linux", "desktop"}, "1.1.61")
    assert "Voice" not in lin and "Mac line" not in lin
    assert "Linux line, on a PC as typed" in lin
    assert "(OCR) on your computer: press Ctrl+F" in lin      # keys stay
    assert "Open a terminal on Linux." in lin
    win = build.for_platform(src, {"win", "desktop"}, "1.1.61")
    assert "(OCR) on your PC" in win and "Command Prompt in Windows." in win
    mac = build.for_platform(src, {"mac", "desktop"}, "1.1.61")
    assert "OCR" not in mac and "Linux" not in mac

    p = build.platforms()["linux"]
    assert p["version"] == "app" and "QuantiSheet Printer" in p["menu_skip"]
    guide = build.source("linux")
    for word in ("AppImage", ".deb", "snap install quantisheet",
                 "Make Searchable (OCR)", "no license key"):
        assert word in guide, word
    body = guide.split("@h1 8. Every command")[0]
    for word in ("Microsoft Store", "Outlook message", "Voice commands.",
                 "Add the QuantiSheet Printer", "Command+", " PC"):
        assert word not in body, word
    ref = guide.split("@h1 8. Every command")[1]
    assert "QuantiSheet Printer" not in ref and "License Key" not in ref
