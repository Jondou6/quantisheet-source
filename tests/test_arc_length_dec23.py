"""Arc Length (Dec 23): a curved wall, curb, pipe run or handrail taken off
with three clicks - one end, the other end, a point on the curve. It is an
ordinary length (it prices, totals, exports and takes a wall height like any
run), drawn as the curve. On the web too (takeoff.js). Made-up files."""
import json
import math
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import annotate, takeoff, viewer                     # noqa: E402
from test_gui import win, qapp                                 # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = fitz.Point


def _len(pts):
    return takeoff.path_length([P(x, y) for x, y in pts])


def test_arc_points():
    # a half circle of radius 10 from (-10, 0) to (10, 0) through (0, 10)
    pts = takeoff.arc_points((-10, 0), (10, 0), (0, 10))
    assert pts[0] == pytest.approx((-10, 0)) and pts[-1] == pytest.approx((10, 0))
    assert all(math.hypot(x, y) == pytest.approx(10) for x, y in pts)
    assert all(y >= -1e-9 for _x, y in pts)                      # the side through (0, 10)
    assert _len(pts) == pytest.approx(math.pi * 10, rel=1e-3)
    # the other way round: through (0, -10)
    low = takeoff.arc_points((-10, 0), (10, 0), (0, -10))
    assert all(y <= 1e-9 for _x, y in low)
    # a quarter circle, and the long way round (three quarters)
    q = takeoff.arc_points((10, 0), (0, 10), (10 * math.cos(math.pi / 4), 10 * math.sin(math.pi / 4)))
    assert _len(q) == pytest.approx(math.pi * 5, rel=1e-3)
    big = takeoff.arc_points((10, 0), (0, 10), (-10, 0))
    assert _len(big) == pytest.approx(math.pi * 15, rel=1e-3)
    # three points in a line: the straight line
    assert takeoff.arc_points((0, 0), (10, 0), (5, 0)) == [(0, 0), (10, 0)]


def test_arc_in_the_app(win):
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)   # 10 pt = 1 ft
    v.style["subject"] = "Curved Curb"
    # a half circle, radius 100 pt = 10 ft: 31.42 ft
    assert v.commit_points("measure_arc", [P(200, 300), P(400, 300), P(300, 200)])
    it = annotate.takeoff_items(v.doc)[0]
    assert it["type"] == "length" and it["group"] == "Curved Curb"
    assert it["value"] == pytest.approx(math.pi * 10, rel=2e-3)
    # two clicks are not an arc
    assert not v.commit_points("measure_arc", [P(10, 10), P(50, 10)])
    win.undo()
    assert annotate.takeoff_items(win._view.doc) == []


def test_in_the_menus_and_web():
    from app import main_window, quickaccess
    src = open(os.path.join(ROOT, "app", "main_window.py"), encoding="utf-8").read()
    assert '("Takeoff", "Arc Length", "measure_arc"' in src
    assert "measure_arc" in main_window.TAKEOFF_MODE_TOOLS
    assert "measure_arc" in quickaccess.MEASURING and "measure_arc" in quickaccess.NEEDS_SCALE
    assert main_window.MEASURE_NAMED["measure_arc"][0] == "Length"
    assert viewer.TOOLS["measure_arc"] == ("Arc Length", "points")
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "data-tool='arc'" in js and "function arcPoints(" in js


@pytest.mark.parametrize("lang", ["es", "fr"])
def test_words(lang):
    d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
    for en in ("Arc Length", "Arc"):
        assert en in d["phrases"] or en in d["strings"], en
