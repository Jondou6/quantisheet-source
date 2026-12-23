"""Angled Rectangle (Dec 23): click two corners along one side of a
building, slab or room drawn at an angle, then a point on the opposite
side, and it is an ordinary area with four square corners. On the web too
(takeoff.js). Made-up files."""
import json
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import annotate, takeoff, viewer                     # noqa: E402
from test_gui import win, qapp                                 # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = fitz.Point


def test_rect3_points():
    # a 3-4-5 side, the far side 10 away: 5 x 10 = 50
    box = takeoff.rect3_points((0, 0), (3, 4), (3 - 8, 4 + 6))
    assert takeoff.polygon_area([P(x, y) for x, y in box]) == pytest.approx(50)
    assert box[2] == pytest.approx((-5, 10)) and box[3] == pytest.approx((-8, 6))
    # the third point slid along the far side changes nothing
    again = takeoff.rect3_points((0, 0), (3, 4), (-8 + 30, 6 + 40))
    assert again[2] == pytest.approx(box[2])
    # three points in a line: a flat box
    flat = takeoff.rect3_points((0, 0), (10, 0), (20, 0))
    assert takeoff.polygon_area([P(x, y) for x, y in flat]) == pytest.approx(0)


def test_in_the_app(win):
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)   # 10 pt = 1 ft
    # a 30 ft side at 45 degrees, 20 ft deep: 600 sf
    s = 300 / 2 ** 0.5
    a, b = P(100, 400), P(100 + s, 400 - s)
    c = P(b.x + 200 / 2 ** 0.5, b.y + 200 / 2 ** 0.5)
    to_v = lambda q: annotate.from_page(v.pg, q) if hasattr(annotate, "from_page") else q   # noqa: E731
    assert v.commit_points("measure_rect3", [to_v(a), to_v(b), to_v(c)])
    items = [i for i in annotate.takeoff_items(v.doc) if i["type"] == "area"]
    assert len(items) == 1 and items[0]["value"] == pytest.approx(600, rel=1e-3)
    # the third click on the first side: nothing
    assert not v.commit_points("measure_rect3", [to_v(a), to_v(b), to_v(P((a.x + b.x) / 2, (a.y + b.y) / 2))])


def test_in_the_menus_and_web():
    from app import main_window, quickaccess
    src = open(os.path.join(ROOT, "app", "main_window.py"), encoding="utf-8").read()
    assert '("Takeoff", "Angled Rectangle", "measure_rect3"' in src
    assert "measure_rect3" in main_window.TAKEOFF_MODE_TOOLS and "measure_rect3" in quickaccess.NEEDS_SCALE
    assert main_window.MEASURE_NAMED["measure_rect3"] == main_window.MEASURE_NAMED["measure_area"]
    assert viewer.TOOLS["measure_rect3"] == ("Angled Rectangle", "points")
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "data-tool='rect3'" in js and "function rect3Points(" in js


@pytest.mark.parametrize("lang", ["es", "fr"])
def test_words(lang):
    d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
    for en in ("Angled Rectangle", "Angled Rect"):
        assert en in d["phrases"] or en in d["strings"], en
