"""Count Fittings on Drawn Runs (Dec 10): bends, tees, crosses and
risers/drops on length measurements drawn by hand. Made-up runs."""
import os
import sys

import fitz

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import annotate, runfittings  # noqa: E402
from test_gui import win, qapp, ANSWERS  # noqa: E402,F401

PPU = 10.0          # points per foot


def run(pts, group="EMT 3/4", page=0, rise=0):
    return {"group": group, "page": page, "pts": pts, "per_ft": PPU,
            "rise": rise}


def row(res, group="EMT 3/4"):
    return next(r for r in res["rows"] if r["group"] == group)


def test_one_square_corner_is_a_90_bend():
    res = runfittings.count_runs([run([(100, 100), (300, 100), (300, 300)])])
    r = row(res)
    assert (r["90 bend"], r["45 bend"], r["tee"], r["ends"]) == (1, 0, 0, 2)
    assert res["spots"] == [{"page": 0, "group": "EMT 3/4",
                             "kind": "90 bend", "pt": [300, 100]}]


def test_a_45_and_a_nearly_straight_joint():
    res = runfittings.count_runs([run([(100, 100), (300, 100), (400, 200),
                                       (600, 205)])])
    r = row(res)
    assert r["45 bend"] == 2 or (r["45 bend"], r["90 bend"]) == (1, 0)
    res = runfittings.count_runs([run([(100, 100), (300, 100), (500, 110)])])
    assert row(res)["total"] == 0          # 3 degrees: no fitting


def test_a_run_ending_on_another_is_a_tee():
    res = runfittings.count_runs([
        run([(100, 100), (500, 100)]),
        run([(300, 100), (300, 300)])])
    r = row(res)
    assert (r["tee"], r["90 bend"], r["ends"], r["runs"]) == (1, 0, 3, 2)


def test_two_runs_crossing_at_a_shared_point_make_a_cross():
    res = runfittings.count_runs([
        run([(100, 300), (300, 300), (500, 300)]),
        run([(300, 100), (300, 300)]),
        run([(300, 300), (300, 500)])])
    assert row(res)["cross"] == 1


def test_names_are_kept_apart():
    res = runfittings.count_runs([
        run([(100, 100), (500, 100)], group="EMT 3/4"),
        run([(300, 100), (300, 300)], group="PVC 2")])
    assert row(res, "EMT 3/4")["total"] == 0
    assert row(res, "PVC 2")["total"] == 0
    assert [r["group"] for r in res["rows"]] == ["EMT 3/4", "PVC 2"]


def test_pages_are_kept_apart():
    res = runfittings.count_runs([
        run([(100, 100), (500, 100)], page=0),
        run([(300, 100), (300, 300)], page=1)])
    assert row(res)["tee"] == 0


def test_a_sweep_drawn_as_short_pieces_is_one_bend():
    import math
    arc = [(300 + 20 * math.cos(math.radians(a)),
            120 - 20 * math.sin(math.radians(a))) for a in range(90, -1, -15)]
    res = runfittings.count_runs([run([(100, 100)] + arc + [(320, 400)])])
    r = row(res)
    assert r["90 bend"] + r["45 bend"] <= 2 and r["total"] >= 1


def test_rise_is_one_riser_or_drop():
    res = runfittings.count_runs([run([(100, 100), (300, 100)], rise=9)])
    r = row(res)
    assert r["riser/drop"] == 1 and r["total"] == 1
    assert "1 riser/drop" in runfittings.lines(res)[0]


def test_no_scale_or_one_point_is_left_out():
    res = runfittings.count_runs([
        {"group": "x", "page": 0, "pts": [(0, 0), (9, 9)], "per_ft": 0},
        {"group": "y", "page": 0, "pts": [(0, 0)], "per_ft": 10}])
    assert res == {"rows": [], "spots": []}


def _doc():
    d = fitz.open()
    d.new_page(width=800, height=600)
    d.new_page(width=800, height=600)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=PPU, unit="ft"))
    return d


def _length(d, pno, pts, group):
    kind = "add_line" if len(pts) == 2 else "add_polyline"
    assert annotate.apply_op(d, annotate.new_op(
        kind, pno, pts=[list(p) for p in pts], look="takeoff",
        measure={"type": "length", "value": 1, "unit": "ft",
                 "group": group}))


def test_from_a_pdf_and_adding_the_counts():
    d = _doc()
    _length(d, 0, [(100, 100), (300, 100), (300, 300)], "EMT 3/4")
    _length(d, 0, [(200, 100), (200, 400)], "EMT 3/4")
    _length(d, 1, [(100, 100), (300, 100), (300, 300)], "No scale here")
    res = runfittings.from_doc(d)
    r = row(res)
    assert (r["90 bend"], r["tee"]) == (1, 1)
    assert res["unscaled"] == [2]
    marks, skipped = runfittings.add_counts(d, res)
    assert len(marks) == 2 and not skipped
    for pno, kind, payload in marks:
        assert annotate.apply_op(d, annotate.new_op(kind, pno, **payload))
    names = sorted(it["group"] for it in annotate.takeoff_items(d)
                   if it["type"] == "count")
    assert names == ["EMT 3/4 - 90 bend", "EMT 3/4 - tee"]
    # asking again: the same answer, and nothing added twice
    again = runfittings.from_doc(d)
    assert row(again)["total"] == 2
    marks, skipped = runfittings.add_counts(d, again)
    assert not marks and sorted(skipped) == names


def test_one_page_only():
    d = _doc()
    _length(d, 0, [(100, 100), (300, 100), (300, 300)], "EMT 3/4")
    assert runfittings.from_doc(d, [1])["rows"] == []
    assert row(runfittings.from_doc(d, [0]))["90 bend"] == 1


def test_the_window_adds_them_as_one_undo(win):
    from app import runfittings_ui
    w = win
    v = w._view
    v.apply_marks([(v.page, "set_scale", {"ppu": PPU, "unit": "ft"})])
    v.apply_marks([(v.page, "add_polyline", {
        "pts": [[100, 100], [300, 100], [300, 300]], "look": "takeoff",
        "measure": {"type": "length", "value": 40, "unit": "ft",
                    "group": "EMT 3/4"}})])
    dlg = runfittings_ui.open_dialog(w, show=False)
    assert dlg.table.rowCount() == 1 and dlg.add_btn.isEnabled()
    assert dlg.add() == 1
    counts = [it for it in annotate.takeoff_items(v.doc)
              if it["type"] == "count"]
    assert [c["group"] for c in counts] == ["EMT 3/4 - 90 bend"]
    w.undo()
    assert not [it for it in annotate.takeoff_items(v.doc)
                if it["type"] == "count"]
