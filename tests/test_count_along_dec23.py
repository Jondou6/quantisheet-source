"""Count Along a Run (Dec 23): click along a fence, a wall or a row of
lights, type the spacing, and count markers go on, evenly spaced, no more
than that far apart, one at each end - fence posts every 8', joists at 16"
o.c. They are ordinary counts under the count name in use. On the web too
(takeoff.js). Made-up files."""
import json
import math
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import annotate, takeoff, viewer                     # noqa: E402
from test_gui import win, qapp, ANSWERS                        # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = fitz.Point


def test_points_along():
    # 100 long, at most 8 apart: 13 gaps of 7.69, 14 spots
    pts = takeoff.points_along([(0, 0), (100, 0)], 8)
    assert len(pts) == 14 and pts[0] == (0, 0) and pts[-1] == pytest.approx((100, 0))
    gaps = [b[0] - a[0] for a, b in zip(pts, pts[1:])]
    assert max(gaps) <= 8 and max(gaps) - min(gaps) < 1e-9
    # exactly 96 at 8: 13 spots, round a corner
    pts = takeoff.points_along([(0, 0), (48, 0), (48, 48)], 8)
    assert len(pts) == 13 and pts[6] == pytest.approx((48, 0)) and pts[-1] == pytest.approx((48, 48))
    # shorter than the spacing: its two ends
    assert takeoff.points_along([(0, 0), (3, 4)], 8) == [(0, 0), pytest.approx((3, 4))]


def test_in_the_app(win):
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)   # 10 pt = 1 ft
    v.count_group = "Fence Posts"
    # a 60 ft fence, posts at most 8' apart: 8 gaps of 7.5 ft, 9 posts
    assert v.count_along([P(100, 100), P(700, 100)], spacing=8)
    items = [i for i in annotate.takeoff_items(v.doc) if i["type"] == "count"]
    assert len(items) == 9 and all(i["group"] == "Fence Posts" for i in items)
    # typed: 16" o.c. on a 10 ft wall (feet drawing): 8 gaps of 15", 9 joists
    v.count_group = "Joists"
    ANSWERS["text"] = '16"'
    assert v.commit_points("count_along", [P(100, 300), P(200, 300)])
    joists = [i for i in annotate.takeoff_items(v.doc) if i["group"] == "Joists"]
    assert len(joists) == 9
    win.undo()
    assert not [i for i in annotate.takeoff_items(win._view.doc) if i["group"] == "Joists"]


def test_in_the_menus_and_web():
    from app import main_window, quickaccess
    src = open(os.path.join(ROOT, "app", "main_window.py"), encoding="utf-8").read()
    assert '("Takeoff", "Count Along a Run", "count_along"' in src
    assert "count_along" in main_window.TAKEOFF_MODE_TOOLS and "count_along" in quickaccess.NEEDS_SCALE
    assert viewer.TOOLS["count_along"] == ("Count Along a Run", "points")
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "data-tool='along'" in js and "function pointsAlong(" in js


@pytest.mark.parametrize("lang", ["es", "fr"])
def test_words(lang):
    d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
    for en in ("Count Along a Run", "Along a Run", "Spacing"):
        assert en in d["phrases"] or en in d["strings"], en
