"""Add More to This Count on the web (Dec 23): the desktop's Add More to This
Count (measure_tools.resume_count) in the web build's Copy As box, for a
picked count. The browser test is tools/web_test/addmore_run.js (4 sizes)."""
import os

from app import measure_tools

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_both_have_it():
    assert callable(measure_tools.resume_count)
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "function addMore(" in js and "id='qsAddMore'" in js
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Add More to This Count** (in **Copy As**" in guide
