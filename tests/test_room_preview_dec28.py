"""Room Preview (Dec 28, chief's takeoff brief; Jon: "YES"): with Auto Area
on, the room under the pointer is tinted with its name and area before
the click; a click inside it takes that very room off; the sheet is read
once, so later rooms are quick; the same answer as a plain room_at."""
import os
import random
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

pytest.importorskip("cv2")
pytest.importorskip("PySide6")

import fitz  # noqa: E402

import accuracy_real as ar  # noqa: E402
from app import annotate, autotakeoff  # noqa: E402


def _plan(tmp_path):
    doc = fitz.open()
    truth = ar.plan(doc, random.Random(7))
    annotate.apply_op(doc, annotate.new_op("set_scale", 0, ppu=ar.PPF,
                                           unit="ft"))
    p = str(tmp_path / "rooms.pdf")
    doc.save(p)
    return p, truth


def _centre(t):
    return fitz.Point((t["rect"].x0 + t["rect"].x1) / 2,
                      (t["rect"].y0 + t["rect"].y1) / 2)


def test_read_once_gives_the_same_rooms_quickly(tmp_path):
    p, truth = _plan(tmp_path)
    doc = fitz.open(p)
    sc = {"ppu": ar.PPF, "unit": "ft"}
    cp = autotakeoff.cached_page(doc[0])
    cp._memo["keep_plan"] = True
    autotakeoff.room_at(cp, sc, _centre(truth[0]))        # reads the sheet
    took = []
    for t in truth[1:6]:
        fresh = autotakeoff.room_at(doc[0], sc, _centre(t))
        t0 = time.perf_counter()
        quick = autotakeoff.room_at(cp, sc, _centre(t))
        took.append(time.perf_counter() - t0)
        assert round(quick["sqft"], 2) == round(fresh["sqft"], 2)
    assert max(took) < 0.4, took


@pytest.fixture
def win(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    qapp = QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, **k: 0))
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 900)
    yield w
    if w._view is not None:
        w._view.dirty = False
    w.close()
    w.deleteLater()
    qapp.processEvents()


def test_hover_tints_the_room_and_a_click_takes_it(win, tmp_path):
    from app import roompreview
    p, truth = _plan(tmp_path)
    win.open_path(p)
    v = win._view
    v.set_tool("auto_area")
    pv = roompreview.of(v)
    t = truth[2]
    pt = annotate.from_page(v.pg, _centre(t))
    pv.hover(pt)
    pv._look()                                     # the pointer rested
    assert pv.room is not None
    assert abs(pv.room["sqft"] - t["sf"]) / t["sf"] < 0.05
    img = v.grab().toImage()                       # the tint is painted
    assert not img.isNull()
    shown = pv.room
    pv.hover(fitz.Point(pt.x + 2, pt.y + 2))       # still inside: kept
    assert pv.room is shown and not pv.timer.isActive()
    n = v.commit_click("auto_area", pt)
    assert n
    areas = [i for i in annotate.takeoff_items(v.doc) if i["type"] == "area"]
    assert len(areas) == 1 and abs(areas[0]["value"] - shown["value"]) < 0.01
    assert pv.room is None
    pv.hover(pt)                                    # measured now: nothing
    pv._look()
    assert pv.room is None


def test_preview_can_be_turned_off(win, tmp_path):
    from app import roompreview, settings
    p, truth = _plan(tmp_path)
    win.open_path(p)
    v = win._view
    v.set_tool("auto_area")
    settings.set("room_preview", False)
    pv = roompreview.of(v)
    pv.hover(annotate.from_page(v.pg, _centre(truth[0])))
    assert not pv.timer.isActive() and pv.room is None
    assert v.commit_click("auto_area",
                          annotate.from_page(v.pg, _centre(truth[0])))
