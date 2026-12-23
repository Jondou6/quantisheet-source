"""Count in an Area (Dec 23): click around a room or slab, type the
spacing (8' x 10', or one size both ways), and count markers go on a grid
inside it, spaced evenly, no more than that far apart, with half a space at
the edges - lights, sprinkler heads, piers, ceiling grid. Ordinary counts
under the count name in use. On the web too (takeoff.js). Made-up files."""
import json
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import annotate, takeoff, viewer                     # noqa: E402
from test_gui import win, qapp, ANSWERS                        # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = fitz.Point


def test_parse_spacing():
    assert takeoff.parse_spacing("8' x 10'") == ((8, "ft"), (10, "ft"))
    assert takeoff.parse_spacing("1.2 m by 2.4m") == ((1.2, "m"), (2.4, "m"))
    assert takeoff.parse_spacing("600x1200 mm") == ((600, "mm"), (1200, "mm"))
    assert takeoff.parse_spacing("10'") == ((10, "ft"), (10, "ft"))
    assert takeoff.parse_spacing("") is None and takeoff.parse_spacing("a x b") is None


def test_points_in():
    # 40 x 30 at 8 x 10: 5 x 3 spots, cells 8 x 10, half a space at the edges
    pts = takeoff.points_in([(0, 0), (40, 0), (40, 30), (0, 30)], 8, 10)
    assert len(pts) == 15 and pts[0] == pytest.approx((4, 5)) and pts[-1] == pytest.approx((36, 25))
    # 42 wide at 8: 6 across, 7 apart
    assert len(takeoff.points_in([(0, 0), (42, 0), (42, 10), (0, 10)], 8, 10)) == 6
    # an L: the missing corner gets none
    L = [(0, 0), (40, 0), (40, 20), (20, 20), (20, 40), (0, 40)]
    pts = takeoff.points_in(L, 10, 10)
    assert len(pts) == 12 and not any(x > 20 and y > 20 for x, y in pts)


def test_in_the_app(win):
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)   # 10 pt = 1 ft
    v.count_group = "Lights"
    # a 40 x 30 ft room, lights at most 8' x 10': 15
    room = [P(100, 100), P(500, 100), P(500, 400), P(100, 400)]
    assert v.count_grid(room, spacing=(8, 10))
    items = [i for i in annotate.takeoff_items(v.doc) if i["type"] == "count"]
    assert len(items) == 15 and all(i["group"] == "Lights" for i in items)
    # typed in inches on a feet drawing: 48" both ways on 20 x 20 ft: 25
    v.count_group = "Piers"
    ANSWERS["text"] = '48"'
    assert v.commit_points("count_grid", [P(100, 500), P(300, 500), P(300, 700), P(100, 700)])
    assert len([i for i in annotate.takeoff_items(v.doc) if i["group"] == "Piers"]) == 25
    win.undo()
    assert not [i for i in annotate.takeoff_items(win._view.doc) if i["group"] == "Piers"]


def test_in_the_menus_and_web():
    from app import main_window, quickaccess
    src = open(os.path.join(ROOT, "app", "main_window.py"), encoding="utf-8").read()
    assert '("Takeoff", "Count in an Area", "count_grid"' in src
    assert "count_grid" in main_window.TAKEOFF_MODE_TOOLS and "count_grid" in quickaccess.NEEDS_SCALE
    assert viewer.TOOLS["count_grid"] == ("Count in an Area", "points")
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "data-tool='grid'" in js and "function pointsIn(" in js and "function spacingOf(" in js


@pytest.mark.parametrize("lang", ["es", "fr"])
def test_words(lang):
    d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
    for en in ("Count in an Area", "In an Area", "Count in Area"):
        assert en in d["phrases"] or en in d["strings"], en
