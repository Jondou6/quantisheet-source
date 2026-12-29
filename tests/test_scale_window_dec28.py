"""Takeoff > Scale… (Dec 28, chief's takeoff brief; Jon: "YES"): one window
with three ways - a standard scale, draw a known length, read the sheet
(which sets nothing until Use This Scale) - and detail regions drawn at
another scale that leave the sheet's own scale alone."""
import os

import pytest

pytest.importorskip("PySide6")

import fitz  # noqa: E402

from app import annotate  # noqa: E402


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
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(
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


def _sheet(tmp_path, note=True):
    d = fitz.open()
    p = d.new_page(width=792, height=612)
    p.insert_text((600, 580), "FLOOR PLAN", fontsize=12)
    if note:
        p.insert_text((600, 595), "SCALE: 1/4\" = 1'-0\"", fontsize=9)
    p.draw_rect(fitz.Rect(100, 100, 280, 316), width=2)      # 10' x 12'
    d.new_page(width=792, height=612)
    path = str(tmp_path / "sheet.pdf")
    d.save(path)
    return path


def test_read_the_sheet_sets_nothing_until_approved(win, tmp_path):
    from app import scale_dialog
    win.open_path(_sheet(tmp_path))
    v = win._view
    dlg = scale_dialog.open_dialog(win)
    f = dlg.read()
    assert abs(f["ppu"] - 18.0) < 0.01
    assert "1/4" in dlg.result.text() and dlg.use.isEnabled()
    assert not v.scale()                       # not set yet
    dlg.approve()
    assert abs(v.scale()["ppu"] - 18.0) < 0.01
    assert not win.asked
    dlg.close()


def test_no_scale_note_says_so(win, tmp_path):
    from app import scale_dialog
    win.open_path(_sheet(tmp_path, note=False))
    dlg = scale_dialog.open_dialog(win)
    dlg.read()
    assert not dlg.use.isEnabled() and dlg.result.text()
    assert not win._view.scale()
    dlg.close()


def test_standard_scale_on_every_sheet(win, tmp_path):
    from app import scale_dialog
    win.open_path(_sheet(tmp_path))
    v = win._view
    dlg = scale_dialog.open_dialog(win)
    dlg.fam.setCurrentText("Architectural")
    dlg.std.setCurrentText('1/8" = 1\'-0"')
    dlg.every.setChecked(True)
    dlg.set_standard()
    sc = annotate.read_scales(v.doc)
    assert abs(sc[0]["ppu"] - 9.0) < 0.01 and abs(sc[1]["ppu"] - 9.0) < 0.01
    dlg.close()


def test_draw_a_known_length_starts_calibrate(win, tmp_path):
    from app import scale_dialog
    win.open_path(_sheet(tmp_path))
    dlg = scale_dialog.open_dialog(win)
    dlg.draw_length()
    assert win._view.tool == "calibrate"


def test_detail_region_measures_at_its_own_scale(win, tmp_path):
    from app import scale_dialog
    win.open_path(_sheet(tmp_path))
    v = win._view
    win.apply_scale_preset('1/4" = 1\'-0"', 18.0, "ft", all_pages=False)
    dlg = scale_dialog.open_dialog(win)
    dlg.region.setCurrentIndex(dlg.region.findText('1/2" = 1\'-0"'))
    dlg.draw_region()
    assert v.tool == "viewport"
    n = v.commit_rect("viewport", annotate.from_page(
        v.pg, fitz.Rect(400, 100, 700, 400)))
    assert n and not win.asked                   # no more questions
    vps = annotate.read_viewports(v.doc, v.page)
    assert len(vps) == 1 and vps[0]["name"] == "Detail 1"
    assert abs(vps[0]["ppu"] - 36.0) < 0.01
    inside = annotate.scale_at(v.doc, v.page, [(450, 150), (650, 150)])
    outside = annotate.scale_at(v.doc, v.page, [(100, 100), (280, 100)])
    assert abs(inside["ppu"] - 36.0) < 0.01       # the detail's scale
    assert abs(outside["ppu"] - 18.0) < 0.01      # the sheet's stays
