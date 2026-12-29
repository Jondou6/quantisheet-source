"""Smart Symbol Count in the desktop window (Dec 28): box a door with Count
Symbol and the review bar floats over the sheet (no popup); the slider,
a click on a copy, a box search area, Count (one undo step), the tray."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "web_test"))

pytest.importorskip("cv2")
pytest.importorskip("PySide6")

import fitz  # noqa: E402

import symbol_plan as sp  # noqa: E402


@pytest.fixture
def win(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
    qapp = QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    asked = []
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, **k: asked.append(a) or 0))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(
        lambda *a, **k: asked.append(a) or ("", False)))
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 900)
    w.asked = asked
    yield w
    if w._view is not None:
        w._view.dirty = False
    w.close()
    w.deleteLater()
    qapp.processEvents()


def _open(w, tmp_path):
    path = sp.make(str(tmp_path / "doors.pdf"))
    w.open_path(path)
    v = w._view
    v.go_to(0)
    return v


def _screen(v, r):
    from app import annotate
    return annotate.from_page(v.pg, fitz.Rect(r))


def test_box_a_door_review_bar_click_off_and_count(win, tmp_path):
    from app import annotate
    v = _open(win, tmp_path)
    v.set_tool("symbol")
    v.count_group = "Door"
    v.commit_rect("symbol", _screen(v, sp.SAMPLE))
    r = v.symbol_review
    assert r is not None and r.bar is not None and not r.bar.isHidden()
    assert not win.asked                       # nothing popped up
    on_sheet = [h for h in r.hits if h["page"] == 0]
    assert len(on_sheet) == 6                  # this sheet's six doors
    # slider at Exact shows only the closest; at Loose, all of them
    r.bar.slider.setValue(0)
    exact = len(r.kept())
    r.bar.slider.setValue(100)
    assert len(r.kept()) == 6 >= exact
    # click a copy on the sheet: it is left out
    h = on_sheet[0]
    c = fitz.Rect(_screen(v, h["rect"]))
    assert r.click(fitz.Point((c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2))
    assert len(r.kept()) == 5 and "Count 5" in r.bar.go.text()
    v.grab()                                   # paints the outlines
    r.count()
    assert v.symbol_review is None
    items = [i for i in annotate.takeoff_items(v.doc) if i["type"] ==
             "count" and i["group"] == "Door"]
    assert len(items) == 5
    win.undo()                                 # one undo step
    assert not [i for i in annotate.takeoff_items(v.doc)
                if i["type"] == "count"]


def test_every_sheet_box_area_and_tray(win, tmp_path):
    from app import symbolcount_ui as ui, symbolcount
    v = _open(win, tmp_path)
    v.count_group = "Door"
    v.commit_rect("symbol", _screen(v, sp.SAMPLE))
    r = v.symbol_review
    r.bar.where.setCurrentIndex(1)
    r.bar._where(1)
    assert len(r.hits) == len(sp.DOORS)        # both sheets
    r.bar._where(2)                             # A box I draw
    assert v.tool == "symbol_area_box"
    v.commit_rect("symbol_area_box", _screen(v, (60, 60, 380, 200)))
    assert r.where == "area" and len(r.hits) == 2
    assert r.save_to_tray()
    d = ui.show_tray(win)
    tray = d.widget()
    assert tray.count() >= symbolcount.TRAY_MIN
    assert tray.item(0).text() == "Door"
    r.close()
    tray._use(tray.item(0), "all")
    assert v.symbol_review is not None and \
        len(v.symbol_review.hits) == len(sp.DOORS)
    v.symbol_review.close()


def test_the_older_window_is_still_there(win, tmp_path, monkeypatch):
    from app import settings
    v = _open(win, tmp_path)
    settings.set("symbol_review_window", True)
    called = {}
    monkeypatch.setattr(v, "count_symbol", lambda rect, review=False:
                        called.setdefault("review", review) and 0)
    v.commit_rect("symbol", _screen(v, sp.SAMPLE))
    assert called == {"review": True} and v.symbol_review is None
