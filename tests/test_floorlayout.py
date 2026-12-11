"""Flooring layouts: roll goods and tile (made-up rooms, sizes in feet)."""
import math

import pytest

from app import floorlayout as fl

ROOM = [(0, 0), (30, 0), (30, 20), (0, 20)]                 # 600 sq ft
ELL = [(0, 0), (30, 0), (30, 10), (12, 10), (12, 20), (0, 20)]  # 420 sq ft


def test_clip_keeps_the_right_area_for_a_notched_room():
    assert fl.area(ELL) == pytest.approx(420)
    assert fl.area(fl.clip_box(ELL, 0, 0, 12, 20)) == pytest.approx(240)
    assert fl.area(fl.clip_box(ELL, 12, 0, 24, 20)) == pytest.approx(120)
    assert fl.clip_box(ELL, 40, 40, 50, 50) == []
    assert fl.area(fl.clip_box(ELL, 10, 8, 14, 12)) == pytest.approx(12)


def test_roll_goods_in_a_plain_room():
    r = fl.roll_goods(ROOM, 12, direction=90, trim=0.25)
    # strips run up the sheet (20 ft), stacked across 30 ft: 12 + 12 + 6
    assert len(r["strips"]) == 3
    assert [s["length"] for s in r["strips"]] == pytest.approx([20, 20, 20])
    assert [s["cut"] for s in r["strips"]] == pytest.approx([20.5] * 3)
    assert r["roll_length"] == pytest.approx(61.5)
    assert r["bought"] == pytest.approx(61.5 * 12)
    assert len(r["seams"]) == 2 and r["seam_length"] == pytest.approx(40)
    assert r["waste"] == pytest.approx(1 - 600 / 738)
    # the other way: strips run along 30 ft, stacked across 20: 2 strips
    r2 = fl.roll_goods(ROOM, 12, direction=0, trim=0)
    assert len(r2["strips"]) == 2 and r2["roll_length"] == pytest.approx(60)
    assert r2["seam_length"] == pytest.approx(30)
    assert r2["bought"] < r["bought"]


def test_roll_goods_in_an_l_room_and_with_a_pattern():
    r = fl.roll_goods(ELL, 12, direction=90, trim=0)
    assert [s["length"] for s in r["strips"]] == pytest.approx([20, 10, 10])
    # floor on both sides of each line for 10 ft only: from y=10 up, the
    # line at x=12 is the room's own wall, not a seam
    assert [s["length"] for s in r["seams"]] == pytest.approx([10, 10],
                                                              abs=0.01)
    p = fl.roll_goods(ELL, 12, direction=90, trim=0.25, repeat=3)
    assert [s["cut"] for s in p["strips"]] == pytest.approx([21, 12, 12])
    for s in r["strips"]:
        assert len(s["box"]) == 4
    assert r["seams"][0]["line"][0][0] == pytest.approx(12)


def test_roll_goods_refuses_nonsense():
    with pytest.raises(fl.LayoutError):
        fl.roll_goods(ROOM, 0)
    with pytest.raises(fl.LayoutError):
        fl.roll_goods(ROOM[:2], 12)
    with pytest.raises(fl.LayoutError):
        fl.roll_goods(ROOM, 0.001)
    with pytest.raises(fl.LayoutError):
        fl.roll_goods([(0, 0), (1, 0), (2, 0)], 12)


def test_tiles_that_fit_exactly():
    t = fl.tiles(ROOM, 2, 2, extra=0.10, per_box=10)
    assert (t["whole"], t["cut"], t["slivers"]) == (150, 0, 0)
    assert t["order"] == 165 and t["boxes"] == 17
    assert t["bought"] == pytest.approx(170 * 4)


def test_tiles_with_cuts_centered_and_from_a_corner():
    room = [(0, 0), (11, 0), (11, 9), (0, 9)]
    c = fl.tiles(room, 2, 2, start="corner", extra=0)
    # 5 whole + 1 cut across, 4 whole + 1 cut up
    assert c["whole"] == 20 and c["cut"] == 5 + 4 + 1
    m = fl.tiles(room, 2, 2, start="center", extra=0)
    # centred: a half piece at both walls each way
    assert m["whole"] == 4 * 3 and m["cut"] == 2 * 3 + 2 * 4 + 4
    assert m["pieces"] == c["pieces"] == 30


def test_tiles_staggered_with_a_joint_and_a_hole():
    plank = fl.tiles(ROOM, 0.5, 4, stagger=0.5, extra=0.05)
    assert plank["whole"] + plank["cut"] >= 300
    assert plank["cut"] == 40          # every other row: a half at each end
    j = fl.tiles(ROOM, 1, 1, joint=1 / 96, extra=0)
    assert j["whole"] < 600 and j["whole"] + j["cut"] <= 600
    hole = [(10, 8), (14, 8), (14, 12), (10, 12)]
    h = fl.tiles(ROOM, 2, 2, holes=[hole], extra=0)
    assert h["whole"] == 150 - 4 and h["cut"] == 0
    assert h["net"] == pytest.approx(600 - 16)


def test_tiles_slivers_and_limits():
    room = [(0, 0), (10.02, 0), (10.02, 10), (0, 10)]
    t = fl.tiles(room, 2, 2, extra=0)
    assert t["whole"] == 25 and t["slivers"] == 5 and t["cut"] == 0
    assert t["pieces"] == 26
    with pytest.raises(fl.LayoutError):
        fl.tiles(ROOM, 0, 2)
    with pytest.raises(fl.LayoutError):
        fl.tiles(ROOM, 0.01, 0.01)


def test_turned_layouts_keep_the_area():
    t = fl.tiles(ROOM, 2, 2, direction=45, extra=0)
    assert (t["whole"] + t["cut"]) * 4 >= 600
    assert t["cut"] > 0
    r = fl.roll_goods(ROOM, 12, direction=45, trim=0)
    assert r["bought"] >= 600
    assert all(len(s["box"]) == 4 for s in r["strips"])


def test_summary_reads_right():
    r = fl.roll_goods(ROOM, 12, direction=0, trim=0.25)
    text = fl.summary(r, "ft", "Carpet")
    assert text[0] == "Carpet: 600 sq ft to cover"
    assert "2 strip(s) from a 12 ft roll: 61 ft of roll (732 sq ft, 81.3 " \
        "sq yd)" in text[1]
    assert text[3] == "1 seam(s), 30 ft in all"
    assert text[4] == "Waste: 18% of what is bought"
    t = fl.summary(fl.tiles(ROOM, 2, 2, per_box=10), "ft")
    assert t[1] == "150 whole and 0 cut pieces"
    assert t[2] == "Order 165 pieces with 10% extra: 17 boxes of 10"
    assert "installer's layout governs" in t[-1]


# ---- the window -----------------------------------------------------------
import os                                                     # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
fitz = pytest.importorskip("fitz")

from app import annotate                                      # noqa: E402
from test_gui import ANSWERS, qapp, win                       # noqa: E402,F401
from test_scope_nov2 import _items, _select_tag               # noqa: E402

P = fitz.Point


def test_dialog_on_a_measured_room(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app import floorlayout_ui as ui
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: said.append(a[2]))
    d = fitz.open()
    d.new_page(width=612, height=792)
    path = str(tmp_path / "floor.pdf")
    d.save(path)
    win.open_path(path)
    v = win._view
    assert ui.open_dialog(win, show=False) is None        # nothing picked
    assert "Select one area measurement first" in said[-1]
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)  # 10/ft
    v.style["subject"] = "Carpet"
    assert v.commit_points("measure_area", [P(100, 100), P(400, 100),
                                            P(400, 300), P(100, 300)])
    it = _items(v, group="Carpet")[0]
    _select_tag(v, it["tag"])
    dlg = ui.open_dialog(win, show=False)
    assert dlg is not None and dlg.shape["name"] == "Carpet"
    assert fl.area(dlg.shape["pts"]) == pytest.approx(600)
    dlg.roll.setValue(12)
    dlg.trim.setValue(0.25)
    dlg.run.setCurrentIndex(1)                            # up the sheet
    res = dlg.work()
    assert len(res["strips"]) == 3 and len(res["seams"]) == 2
    assert dlg.lines[0] == "Carpet: 600 sq ft to cover"
    assert "3 strip(s) from a 12 ft roll" in dlg.out.text()
    dlg.preview.resize(400, 320)
    assert not dlg.preview.grab().isNull()
    assert dlg.draw_btn.isEnabled()
    before = len(list(annotate.iter_annots(v.pg)))
    assert dlg.draw_seams() == 2
    seams = [a for a in annotate.iter_annots(v.pg)
             if (a.info or {}).get("subject") == ui.SEAM]
    assert len(seams) == 2
    xs = sorted(round(a.rect.x0 + a.rect.width / 2) for a in seams)
    assert xs == [220, 340]                               # 12 and 24 ft in
    # seams are markups: the takeoff is what it was
    assert [i["group"] for i in annotate.takeoff_items(v.doc)] == ["Carpet"]
    win.undo()
    assert len(list(annotate.iter_annots(v.pg))) == before
    # tile
    _select_tag(v, it["tag"])
    dlg.kind.setCurrentIndex(1)
    dlg.tw.setValue(2)
    dlg.tl.setValue(2)
    dlg.extra.setValue(10)
    dlg.box.setValue(10)
    res = dlg.work()
    assert res["whole"] == 150 and res["order"] == 165 and res["boxes"] == 17
    assert not dlg.draw_btn.isEnabled()
    dlg.copy()
    from PySide6.QtWidgets import QApplication
    assert "Order 165 pieces with 10% extra: 17 boxes of 10" in \
        QApplication.clipboard().text()
    dlg.close()
