"""Gaps 38-40 (Dec 30, the auto takeoff comparison): floor area checked
against the architect's area schedule, the roof pitch read from the
plan, and common symbols found with no legend and no sample."""
import os
import subprocess
import sys

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_gui import win, qapp                               # noqa: E402,F401
from test_walls_rooms_heights_dec29 import rcp_set            # noqa: E402
from app import (aitakeoff as ait, annotate, areasched,        # noqa: E402
                 roof, roofpitch, settings, symbolfind)


# ------------------------------------------------------------ 38 area
def _schedule_page(d, rows, head="AREA SCHEDULE", x=80, y=100):
    p = d.new_page(width=792, height=612)
    p.insert_text((x, y), head, fontsize=10)
    for i, (label, val) in enumerate(rows):
        yy = y + 16 * (i + 1)
        p.insert_text((x, yy), label, fontsize=9)
        p.insert_text((x + 220, yy), val, fontsize=9)
    return p


def test_area_schedule_table_is_read():
    d = fitz.open()
    p = _schedule_page(d, [("FIRST FLOOR", "5,210 SF"),
                           ("SECOND FLOOR", "4,980 SF"),
                           ("MEZZANINE", "600 SF"),
                           ("OCCUPANT LOAD", "68"),
                           ("TOTAL GROSS AREA", "10,790 SF")])
    got = areasched.find_page(p)
    assert len(got) == 1
    s = got[0]
    assert [(r["label"], r["sf"], r["level"]) for r in s["rows"]] == [
        ("FIRST FLOOR", 5210, "1"), ("SECOND FLOOR", 4980, "2"),
        ("MEZZANINE", 600, "MEZZANINE"), ("TOTAL GROSS AREA", 10790, "")]
    assert s["total_sf"] == 10790
    assert s["rows"][-1]["total"] and s["rows"][-1]["kind"] == "gross"


def test_code_analysis_line_and_metric_schedule():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((60, 80), "CODE ANALYSIS", fontsize=10)
    p.insert_text((60, 100), "GROSS BUILDING AREA: 12,450 SF", fontsize=9)
    got = areasched.find_page(p)
    assert got and got[0]["total_sf"] == 12450
    p2 = _schedule_page(d, [("LEVEL 1", "500 M2"), ("TOTAL", "500 M2")],
                        head="AREA SCHEDULE (M2)")
    got = areasched.find_page(p2)
    assert got[0]["unit"] == "m2"
    assert got[0]["total_sf"] == pytest.approx(500 * 10.7639, abs=1)


def test_compare_floor_by_floor_and_in_total():
    sched = [{"page": 0, "sheet": "G-001", "rows": [
        {"label": "FIRST FLOOR", "sf": 5000, "level": "1", "kind": "",
         "total": False},
        {"label": "SECOND FLOOR", "sf": 5000, "level": "2", "kind": "",
         "total": False},
        {"label": "TOTAL", "sf": 10000, "level": "", "kind": "",
         "total": True}], "total_sf": 10000}]
    ok = areasched.compare(sched, {"1": (5010, "A-101"),
                                   "2": (4995, "A-102")})
    assert [c["ok"] for c in ok] == [True, True, True]
    off = areasched.compare(sched, {"1": (5010, "A-101"),
                                    "2": (4400, "A-102")})
    bad = [c for c in off if not c["ok"]]
    assert [c["name"] for c in bad] == ["Floor area, Second Floor",
                                        "Building floor area (total)"]
    assert "G-001" in bad[0]["why"] and "-12.0%" in bad[0]["why"]
    # a floor the schedule lists that the takeoff never measured
    miss = areasched.compare(sched, {"1": (5000, "A-101")})
    assert any("level(s) 2" in c["why"] for c in miss)


def test_ai_takeoff_checks_its_gross_area_against_the_schedule():
    d = rcp_set()
    p = _schedule_page(d, [("FIRST FLOOR", "600 SF"),
                           ("TOTAL GROSS AREA", "600 SF")])
    assert p.number == 2
    rows = ait.plan_set(d)
    rows[0].update(number="A-101", title="FIRST FLOOR PLAN",
                   engines=["rooms"])
    rows[1].update(number="A-201",
                   title="FIRST FLOOR REFLECTED CEILING PLAN", engines=[])
    rows[2].update(number="G-001", title="COVER SHEET", engines=[])
    res = ait.run(d, rows)
    gross = [q["qty"] for q in res["quantities"]
             if q["name"] == "Gross floor area"]
    assert gross
    checks = res["area_schedule"]["checks"]
    assert len(checks) == 1 and checks[0]["theirs"] == 600
    assert not checks[0]["ok"]                   # 536 SF drawn vs 600
    assert any(r["name"].startswith("Area schedule check")
               for r in res["review"])
    text = ait.summary_text(rows, res)
    assert "Area schedule check" in text and "G-001" in str(checks)
    # the schedule agrees: no review line
    d2 = rcp_set()
    _schedule_page(d2, [("FIRST FLOOR", f"{gross[0]:,.0f} SF")])
    rows2 = ait.plan_set(d2)
    for a, b in zip(rows2, rows):
        a.update(number=b["number"], title=b["title"], engines=b["engines"])
    res2 = ait.run(d2, rows2)
    assert res2["area_schedule"]["checks"][0]["ok"]
    assert not any(r["name"].startswith("Area schedule check")
                   for r in res2["review"])


# ------------------------------------------------------------ 39 pitch
PPU = 4.0


def _roof_plan():
    """Two facets drawn as areas with "4/12" and "6:12" written inside,
    a hip along their shared edge, and a third facet with no label."""
    d = fitz.open()
    p = d.new_page(width=1224, height=792)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=PPU, unit="ft"))
    p.insert_text((120, 150), "4/12", fontsize=8)
    p.insert_text((320, 150), "6:12", fontsize=8)

    def poly(x0, group):
        annotate.apply_op(d, annotate.new_op(
            "add_polygon", 0, pts=[[x0, 100], [x0 + 200, 100],
                                   [x0 + 200, 200], [x0, 200]],
            color=[0.5, 0, 0.5],
            measure={"type": "area", "value": 1250, "unit": "sq ft",
                     "group": group}))
    poly(100, "Roof A")
    poly(300, "Roof B")
    poly(600, "Roof C")
    annotate.apply_op(d, annotate.new_op(
        "add_polyline", 0, pts=[[300, 100], [300, 200]], color=[1, 0.5, 0],
        roof={"type": "hip", "run": "hipvalley"},
        measure={"type": "length", "value": 25, "unit": "ft",
                 "group": "Hip"}))
    return d


def test_pitch_is_read_from_inside_each_facet():
    d = _roof_plan()
    items = annotate.takeoff_items(d)
    found = roofpitch.read(d, 0, items)
    by = {it["group"]: (r, why) for it, r, why in found}
    assert by["Roof A"][0]["pitch"] == "4" and \
        by["Roof A"][0]["type"] == "facet"
    assert by["Roof B"][0]["pitch"] == "6"
    assert by["Roof C"][0] is None and "no pitch label" in by["Roof C"][1]
    assert by["Hip"][0]["pitch"] == "4,6"
    for p, kind, payload in roofpitch.marks(0, found):
        annotate.apply_op(d, annotate.new_op(kind, p, **payload))
    items = {i["group"]: i for i in annotate.takeoff_items(d)}
    assert items["Roof A"]["value"] == pytest.approx(
        1250 * roof.slope_factor(4), rel=0.01)
    assert items["Roof B"]["value"] == pytest.approx(
        1250 * roof.slope_factor(6), rel=0.01)
    assert items["Roof C"]["value"] == pytest.approx(1250)
    rep = roofpitch.report(found)
    assert "Pitch read for 3" in rep and "1 without one" in rep


def test_a_typed_pitch_is_kept_and_two_labels_say_so():
    d = _roof_plan()
    p = d[0]
    p.insert_text((150, 180), "8/12", fontsize=8)     # a second one in A
    items = annotate.takeoff_items(d)
    found = {it["group"]: (r, w) for it, r, w in
             roofpitch.read(d, 0, items)}
    assert "2 pitches" in found["Roof A"][1]
    for it in items:
        if it["group"] == "Roof B":
            it["roof"] = {"type": "facet", "pitch": "10"}
    found = {it["group"]: r for it, r, _w in roofpitch.read(d, 0, items)}
    assert "Roof B" not in found                       # typed: kept


def test_roof_dialog_reads_the_pitch(qapp, win, tmp_path):
    from app import roof_ui
    path = str(tmp_path / "roof.pdf")
    _roof_plan().save(path)
    win.open_path(path)
    dlg = roof_ui.RoofDialog(win)
    assert dlg.tag.read_pitch() >= 3
    assert "Pitch read for 3" in dlg.tag.status.text()
    items = {i["group"]: i for i in annotate.takeoff_items(win._view.doc)}
    assert roof.pitch_text(items["Roof A"]["roof"]) == "4/12"
    dlg.close()


def test_roof_apply_with_no_pitch_typed_reads_it(qapp, win, tmp_path):
    from app import roof_ui
    path = str(tmp_path / "roof2.pdf")
    _roof_plan().save(path)
    win.open_path(path)
    dlg = roof_ui.RoofDialog(win)
    t = dlg.tag
    rows = [i for i, it in enumerate(t.items) if it["group"] == "Roof B"]
    t.table.selectRow(rows[0])
    t.kind.setCurrentIndex(t.kind.findData("facet"))
    t.pitch.setText("")
    assert t.apply() == 1
    assert "6/12" in t.status.text()
    items = {i["group"]: i for i in annotate.takeoff_items(win._view.doc)}
    assert roof.pitch_text(items["Roof B"]["roof"]) == "6/12"
    # a facet with no label still needs the pitch typed
    rows = [i for i, it in enumerate(t.items) if it["group"] == "Roof C"]
    t.table.clearSelection()
    t.table.selectRow(rows[0])
    assert t.apply() == 0 and "pitch" in t.status.text().lower()
    dlg.close()


# ------------------------------------------------------------ 40 symbols
def symbols_plan():
    d = fitz.open()
    p = d.new_page(width=1224, height=792)
    sh = p.new_shape()
    sh.draw_rect(fitz.Rect(100, 100, 900, 600))
    sh.finish(color=(0, 0, 0), width=1.2)
    sh.commit()

    def recept(x, y):
        s = p.new_shape()
        s.draw_circle((x, y), 4)
        s.draw_line((x - 2, y - 5), (x - 2, y + 5))
        s.draw_line((x + 2, y - 5), (x + 2, y + 5))
        s.finish(color=(0, 0, 0), width=0.5)
        s.commit()

    def diff(x, y):
        s = p.new_shape()
        s.draw_rect(fitz.Rect(x - 8, y - 8, x + 8, y + 8))
        s.draw_line((x - 8, y - 8), (x + 8, y + 8))
        s.draw_line((x - 8, y + 8), (x + 8, y - 8))
        s.finish(color=(0, 0, 0), width=0.5)
        s.commit()

    def smoke(x, y):
        s = p.new_shape()
        s.draw_circle((x, y), 7)
        s.finish(color=(0, 0, 0), width=0.5)
        s.commit()
        p.insert_text((x - 5, y + 2.5), "SD", fontsize=6)

    def odd(x, y):
        s = p.new_shape()
        s.draw_polyline([(x, y), (x + 6, y - 6), (x + 12, y), (x + 6, y + 9),
                         (x + 3, y + 3)])
        s.finish(color=(0, 0, 0), width=0.5)
        s.commit()
    for i in range(5):
        recept(150 + i * 120, 110)
    for i in range(4):
        diff(200 + i * 150, 300)
    for i in range(3):
        smoke(250 + i * 200, 450)
    for i in range(3):
        odd(180 + i * 210, 520)
    recept(950, 300)                        # once, outside: not a group
    return d


def test_symbols_are_found_and_named_with_no_legend():
    d = symbols_plan()
    got = {g["name"]: g for g in symbolfind.find(d[0], per_ft=18)}
    assert got["Duplex receptacle"]["n"] == 6
    assert got["Ceiling diffuser (supply)"]["n"] == 4
    assert got["Smoke detector"]["n"] == 3
    assert "SD" in got["Smoke detector"]["why"]
    assert got["Symbol A"]["n"] == 3 and not got["Symbol A"]["known"]
    assert "name it" in got["Symbol A"]["why"]


def test_copies_already_counted_are_left_out():
    from app import autocount
    d = symbols_plan()
    g = [x for x in symbolfind.find(d[0], per_ft=18)
         if x["name"] == "Ceiling diffuser (supply)"][0]
    hits = [{"page": 0, "rect": list(r)} for r in g["rects"][:2]]
    for p, k, pl in autocount.count_marks(hits, "Diffuser", d):
        annotate.apply_op(d, annotate.new_op(k, p, **pl))
    # a room measured round all of them doesn't hide them
    annotate.apply_op(d, annotate.new_op(
        "add_polygon", 0, pts=[[100, 100], [900, 100], [900, 600],
                               [100, 600]],
        measure={"type": "area", "value": 1000, "unit": "sq ft",
                 "group": "Office"}))
    got = {x["name"]: x["n"] for x in symbolfind.find(d[0], per_ft=18)}
    assert "Ceiling diffuser (supply)" not in got      # 2 left: under 3
    assert got["Duplex receptacle"] == 6


def test_ai_takeoff_puts_them_in_review_where_there_is_no_legend():
    old = settings.get("ai_symbols_no_legend")
    try:
        settings.set("ai_symbols_no_legend", None)
        d = symbols_plan()
        rows = ait.plan_set(d)
        rows[0].update(number="E-101", title="FIRST FLOOR POWER PLAN",
                       discipline="electrical", engines=["devices"],
                       scale=("1/4\"", 18.0, "ft"), kind="plan")
        res = ait.run(d, rows)
        marks = [m for m in res["marks"]
                 if m[2]["measure"]["group"].endswith("(no legend)")]
        assert len(marks) == 6 + 4 + 3 + 3
        assert all(m[2]["measure"]["method"].endswith(
            annotate.REVIEW_SUFFIX) for m in marks)
        assert any("Duplex receptacle (no legend)" == r["name"]
                   for r in res["review"])
        settings.set("ai_symbols_no_legend", False)
        res = ait.run(d, rows)
        assert not [m for m in res["marks"]
                    if m[2]["measure"]["group"].endswith("(no legend)")]
    finally:
        settings.set("ai_symbols_no_legend", old)


def test_find_symbols_in_the_app(qapp, win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from app import symbolfind_ui
    path = str(tmp_path / "e.pdf")
    symbols_plan().save(path)
    win.open_path(path)
    monkeypatch.setattr(symbolfind_ui.SymbolsDialog, "exec",
                        lambda self: QDialog.Accepted)
    # the named ones are ticked, the unknown one is not
    assert win.find_symbols_no_legend() == 6 + 4 + 3
    groups = {i["group"] for i in annotate.takeoff_items(win._view.doc)}
    assert {"Duplex receptacle", "Smoke detector"} <= groups
    # counted names are not offered again: only the unnamed one is left,
    # and it isn't ticked
    assert win.find_symbols_no_legend() == 0


def test_find_symbols_on_the_web(tmp_path):
    from test_web_auto import Job

    class SymJob(Job):
        def __init__(self, tmp_path):
            self.path = str(tmp_path / "job.pdf")
            self.out = str(tmp_path / "next.pdf")
            symbols_plan().save(self.path)
    j = SymJob(tmp_path)
    got = j.call("auto_symbols", page=0)
    names = {r["name"]: r for r in got["rows"]}
    assert names["Duplex receptacle"]["n"] == 6
    assert all(r["rect"] for r in got["rows"])
    pick = [{"id": names["Duplex receptacle"]["id"], "name": "Duplex"},
            {"id": names["Symbol A"]["id"], "name": "Floor box"}]
    out = j.write("auto_symbols_add", picks=pick)
    assert out["added"] == 9
    groups = [i[2] for i in j.items()]
    assert groups.count("Duplex") == 6 and groups.count("Floor box") == 3
    assert "Nothing was found" in j.fails("auto_symbols_add", out=j.out,
                                          picks=[])


def test_the_engines_load_without_qt():
    code = ("import sys; from app import areasched, roofpitch, symbolfind;"
            " assert 'PySide6' not in sys.modules, 'Qt loaded'")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-c", code], cwd=root,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
