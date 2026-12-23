"""Rectangle Area and Circle Area (Dec 23, Jon: "build whatever you think
is next"): a room or slab taken off by dragging a box, a round area (tank
pad, round slab, planter, manhole) by dragging from its center to its edge.
Both are ordinary area measurements (a
polygon with its value), so they price, total, export, take cutouts and edit
like an area drawn point by point. On the web too (takeoff.js). Made-up
files."""
import json
import math
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import annotate, viewer                              # noqa: E402
from test_gui import win, qapp                                 # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = fitz.Point


def test_shapes():
    pts = viewer.rect_points(fitz.Rect(300, 300, 100, 100))
    assert pts == [P(100, 100), P(300, 100), P(300, 300), P(100, 300)]
    c = viewer.circle_points(P(0, 0), 10)
    assert len(c) == viewer.CIRCLE_SIDES
    assert all(abs(abs(q) - 10) < 1e-9 for q in c)
    from app import takeoff
    assert takeoff.polygon_area(c) == pytest.approx(math.pi * 100, rel=0.002)


def test_rectangle_and_circle_in_the_app(win):
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)   # 10/ft
    v.style["subject"] = "Slab"
    assert v.commit_rect("measure_rect", fitz.Rect(300, 300, 100, 100))
    it = annotate.takeoff_items(v.doc)[0]
    assert it["value"] == pytest.approx(400) and it["type"] == "area"
    # a click (no box) measures nothing
    assert not v.commit_rect("measure_rect", fitz.Rect(50, 50, 50.5, 50.5))
    v.style["subject"] = "Tank Pad"
    assert v.commit_line("measure_circle", P(500, 500), P(600, 500))  # r 10 ft
    items = {i["group"]: i for i in annotate.takeoff_items(v.doc)}
    assert items["Tank Pad"]["value"] == pytest.approx(math.pi * 100, rel=0.002)
    assert items["Tank Pad"]["type"] == "area"
    # a cutout inside the drawn box comes off it, as with any area
    assert v.commit_points("measure_cutout", [P(150, 150), P(200, 150),
                                              P(200, 200), P(150, 200)])
    items = {i["group"]: i for i in annotate.takeoff_items(v.doc)}
    assert items["Slab"]["value"] == pytest.approx(375)
    win.undo()
    win.undo()
    items = {i["group"]: i for i in annotate.takeoff_items(win._view.doc)}
    assert "Tank Pad" not in items and items["Slab"]["value"] == pytest.approx(400)


def test_tools_are_in_the_takeoff_menus():
    from app import main_window, quickaccess
    names = {t[2]: t[1] for t in main_window.TOOL_DEFS} if hasattr(main_window, "TOOL_DEFS") else None
    src = open(os.path.join(ROOT, "app", "main_window.py"), encoding="utf-8").read()
    assert '("Takeoff", "Rectangle Area", "measure_rect"' in src
    assert '("Takeoff", "Circle Area", "measure_circle"' in src
    assert "measure_rect" in main_window.TAKEOFF_MODE_TOOLS
    assert "measure_circle" in quickaccess.MEASURING
    assert main_window.MEASURE_NAMED["measure_circle"][0] == "Area"
    assert viewer.TOOLS["measure_rect"] == ("Rectangle Area", "rect")
    assert names is None or names.get("measure_circle") == "Circle Area"


def test_web_takeoff_has_both():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "Rectangle Area" in js and "Circle Area" in js


@pytest.mark.parametrize("lang", ["es", "fr"])
def test_names_in_spanish_and_french(lang):
    d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
    for en in ("Rectangle Area", "Circle Area"):
        assert en in d["phrases"] or en in d["strings"], en
