"""Captions on the web (Dec 23): the desktop's Takeoff > Captions (Name and
Quantity / Quantity Only / Name Only, measure_extra.CAPTIONS) as a Labels
choice in the web takeoff panel, kept on the device. The browser test is
tools/web_test/captions_run.js (4 sizes)."""
import os

from app import measure_extra

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_same_three_choices_as_the_desktop():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "id='qsCaption'" in js and "function captionOf(" in js
    for key in measure_extra.CAPTIONS:
        assert "value='%s'" % key in js
    assert measure_extra.join("Curb", "39.33 ft", "value") == "39.33 ft"
    assert measure_extra.join("Curb", "39.33 ft", "name") == "Curb"
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Labels** (under **Side lengths**)" in guide
