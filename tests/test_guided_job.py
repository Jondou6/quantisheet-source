"""Guided First Job (plan item 9): each step ticks itself off as the
takeoff is done on the made-up practice plan."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, guided_job as G                     # noqa: E402

op = annotate.new_op


def _plan(tmp_path):
    f = G.make_plan(str(tmp_path / G.NAME))
    return fitz.open(f), f


def _done(st):
    return [k for k, _t, _h in G.STEPS if st[k][0]]


def test_plan_is_a_one_sheet_made_up_plan(tmp_path):
    d, f = _plan(tmp_path)
    text = d[0].get_text()
    assert d.page_count == 1 and "Not a real drawing" in text
    assert "ROOM 101" in text and "24'-0\"" in text


def test_steps_tick_off_in_order(tmp_path):
    d, f = _plan(tmp_path)
    assert _done(G.progress(None)) == []
    assert _done(G.progress(d, "some other file.pdf")) == []
    assert _done(G.progress(d, f)) == ["open"]
    annotate.apply_op(d, op("set_scale", 0, ppu=G.FT, unit="ft"))
    st = G.progress(d, f)
    assert _done(st) == ["open", "scale"] and st["scale"][1] == "Spot on."
    annotate.apply_op(d, op("add_polyline", 0, pts=[[150, 180], [366, 180]],
                            measure={"type": "length", "value": 24.0,
                                     "unit": "ft", "group": "Wall"}))
    annotate.apply_op(d, op("add_polygon", 0,
                            pts=[[150, 180], [366, 180], [366, 324],
                                 [150, 324]],
                            measure={"type": "area", "value": 384.0,
                                     "unit": "sq ft", "group": "Floor"}))
    st = G.progress(d, f)
    assert _done(st) == ["open", "scale", "length", "area"]
    assert "24.0 ft" in st["length"][1] and "spot on" in st["area"][1]
    for x in (190, 396):
        annotate.apply_op(d, op("add_count", 0, pt=[x, 324], n=1,
                                measure={"type": "count", "value": 1,
                                         "unit": "ea", "group": "Door"}))
    st = G.progress(d, f)
    assert not st["count"][0] and st["count"][1] == "2 of 3"
    annotate.apply_op(d, op("add_count", 0, pt=[366, 230], n=1,
                            measure={"type": "count", "value": 1,
                                     "unit": "ea", "group": "Door"}))
    assert G.progress(d, f)["count"] == (True, "All 3.")
    assert not G.progress(d, f)["totals"][0]
    assert _done(G.progress(d, f, totals_shown=True)) == \
        [k for k, _t, _h in G.STEPS]


def test_a_wrong_scale_or_area_says_so(tmp_path):
    d, f = _plan(tmp_path)
    annotate.apply_op(d, op("set_scale", 0, ppu=18.0, unit="ft"))
    assert "looks off" in G.progress(d, f)["scale"][1]
    annotate.apply_op(d, op("add_polygon", 0,
                            pts=[[150, 180], [366, 180], [366, 324],
                                 [150, 324]],
                            measure={"type": "area", "value": 96.0,
                                     "unit": "sq ft", "group": "Floor"}))
    assert "75% off" in G.progress(d, f)["area"][1]


def test_window_opens_the_plan_and_shows_the_next_step(tmp_path,
                                                       monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    _app = QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    monkeypatch.setattr(G, "practice_path",
                        lambda: str(tmp_path / G.NAME))
    from app.main_window import MainWindow
    w = MainWindow()
    w.show()
    assert w.command("Guided First Job (10 Minutes)") is not None
    dlg = G.start(w, show=False)
    assert "➜ 1. Open the practice plan" in dlg.rows["open"].text()
    assert dlg.open_plan() and dlg.started
    st = dlg.refresh()
    assert st["open"][0] and "➜ 2. Set the scale" in dlg.rows["scale"].text()
    assert "Drag from one end" in dlg.rows["scale"].text()
    assert "Time so far" in dlg.clock.text()
    annotate.apply_op(w._view.doc, op("set_scale", 0, ppu=G.FT, unit="ft"))
    dlg.refresh()
    assert "✓ 2." in dlg.rows["scale"].text()
    dlg._timer.stop()
    w._view.dirty = False
    w.close()
