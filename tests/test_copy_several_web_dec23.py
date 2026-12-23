"""Copy Several Times on the web (Dec 23): the desktop's Copy Several Times
(viewer.multiply_dialog) on QuantiSheet on the web, in the Copy As box -
n copies a set real distance apart toward Right / Down / Left / Up, counts
too. The browser test is tools/web_test/copyrep_run.js (4 sizes)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_web_has_it():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "function copySeveral(" in js and "id='qsRepOk'" in js
    assert 'm.type === "count") ? i : -1' in js          # Copy As picks a count
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Copy several**" in guide


def test_the_desktop_has_it():
    src = open(os.path.join(ROOT, "app", "viewer.py"), encoding="utf-8").read()
    assert "def multiply_dialog(self):" in src and '"Copy Several Times"' in src


def test_words():
    for lang in ("es", "fr"):
        d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
        assert "Copy several" in d["phrases"]
