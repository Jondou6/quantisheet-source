"""Duplicate As and Offset Copy on a measurement (Dec 10). Made-up
shapes at 10 points to the foot."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import measure_tools  # noqa: E402
from test_gui import ANSWERS, win, qapp  # noqa: E402,F401
from test_scope_nov2 import P, SQ, _items, _scaled, _select_tag  # noqa: E402


def test_offset_points_of_a_square_outside_and_inside():
    sq = [(100, 100), (300, 100), (300, 300), (100, 300)]
    out = measure_tools.offset_points(sq, 20, True)
    assert sorted(out) == [(80, 80), (80, 320), (320, 80), (320, 320)]
    ins = measure_tools.offset_points(sq, -20, True)
    assert sorted(ins) == [(120, 120), (120, 280), (280, 120), (280, 280)]
    # drawn the other way round, outside is still outside
    out = measure_tools.offset_points(sq[::-1], 20, True)
    assert sorted(out) == [(80, 80), (80, 320), (320, 80), (320, 320)]


def test_offset_inside_with_no_room_is_refused():
    sq = [(100, 100), (300, 100), (300, 300), (100, 300)]
    assert measure_tools.offset_points(sq, -100, True) is None
    assert measure_tools.offset_points(sq, -150, True) is None
    thin = [(0, 0), (400, 0), (400, 30), (0, 30)]
    assert measure_tools.offset_points(thin, -20, True) is None


def test_offset_points_of_a_run():
    run = [(100, 100), (300, 100), (300, 300)]
    left = measure_tools.offset_points(run, 10, False)
    assert left == [pytest.approx((100, 90)), pytest.approx((310, 90)),
                    pytest.approx((310, 300))]
    right = measure_tools.offset_points(run, -10, False)
    assert right == [pytest.approx((100, 110)), pytest.approx((290, 110)),
                     pytest.approx((290, 300))]
    assert measure_tools.offset_points([(0, 0)], 5, False) is None


def test_a_hairpin_corner_is_cut_short():
    run = [(0, 0), (200, 0), (0, 2)]
    got = measure_tools.offset_points(run, 10, False)
    x, y = got[1]
    far = abs(x - 200) + abs(y)
    assert far <= 10 * measure_tools.MITER + 1


def test_duplicate_as_keeps_the_first(win):
    v = _scaled(win)
    v.style["subject"] = "Room"
    assert v.commit_points("measure_area", SQ)
    it = _items(v, group="Room")[0]
    _select_tag(v, it["tag"])
    assert measure_tools.convert(v, "length", keep=True) == 1
    got = sorted((i["type"], round(i["value"])) for i in _items(v, group="Room"))
    assert got == [("area", 400), ("length", 80)]
    win.undo()
    assert [i["type"] for i in _items(v, group="Room")] == ["area"]


def test_duplicate_as_wall_area(win):
    v = _scaled(win)
    v.style["subject"] = "Room"
    assert v.commit_points("measure_area", SQ)
    _select_tag(v, _items(v, group="Room")[0]["tag"])
    assert measure_tools.convert(v, "wall", wall={"height": 9}, keep=True) == 1
    vals = sorted(round(i["value"]) for i in _items(v, group="Room"))
    assert vals == [400, 720]                 # 20 x 20 floor, 80 ft x 9 ft


def test_offset_copy_outside_an_area(win):
    v = _scaled(win)
    v.style["subject"] = "Slab"
    assert v.commit_points("measure_area", SQ)
    it = _items(v, group="Slab")[0]
    _select_tag(v, it["tag"])
    m = measure_tools.selected_measure(v)
    assert measure_tools.offset_choices(m) == ("Outside", "Inside")
    assert measure_tools.offset_copy(v, 2, "Outside", "Footing") == 1
    foot = _items(v, group="Footing")
    assert len(foot) == 1 and foot[0]["type"] == "area"
    assert foot[0]["value"] == pytest.approx(24 * 24)
    assert _items(v, group="Slab")[0]["value"] == pytest.approx(400)
    _select_tag(v, it["tag"])
    assert measure_tools.offset_copy(v, 5, "Inside") == 1
    assert sorted(round(i["value"]) for i in _items(v, group="Slab")) == \
        [100, 400]
    _select_tag(v, it["tag"])
    assert measure_tools.offset_copy(v, 10, "Inside") == -1
    win.undo()
    assert len(_items(v, group="Slab")) == 1


def test_offset_copy_beside_a_run(win):
    v = _scaled(win)
    v.style["subject"] = "Conduit"
    assert v.commit_points("measure_polylength",
                           [P(100, 100), P(300, 100), P(300, 300)])
    it = _items(v, group="Conduit")[0]
    assert it["value"] == pytest.approx(40)
    _select_tag(v, it["tag"])
    assert measure_tools.offset_choices(
        measure_tools.selected_measure(v)) == ("Left", "Right")
    assert measure_tools.offset_copy(v, 1, "Left") == 1
    vals = sorted(round(i["value"], 2) for i in _items(v, group="Conduit"))
    assert vals == [40, 42]                   # outside the corner: 21 + 21
    _select_tag(v, it["tag"])
    assert measure_tools.offset_copy(v, 1, "Right") == 1
    assert 38 in [round(i["value"], 2) for i in _items(v, group="Conduit")]


def test_the_right_click_commands(win):
    v = _scaled(win)
    v.style["subject"] = "Slab"
    assert v.commit_points("measure_area", SQ)
    _select_tag(v, _items(v, group="Slab")[0]["tag"])
    from PySide6.QtWidgets import QMenu
    m = QMenu()
    v._measure_menu(m)
    texts = [a.text() for a in m.actions()]
    assert "Duplicate As" in texts and "Offset Copy…" in texts
    assert v.offset_selected("2'", "Outside", "Footing") == 1
    assert _items(v, group="Footing")[0]["value"] == pytest.approx(576)
    assert v.offset_selected("nonsense", "Outside") == 0
    _select_tag(v, _items(v, group="Slab")[0]["tag"])
    assert v.convert_selected("length", keep=True) == 1
    assert len(_items(v, group="Slab")) == 2
