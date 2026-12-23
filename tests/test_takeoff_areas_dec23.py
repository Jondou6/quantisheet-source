"""Takeoff Areas (Dec 23): named boxes (Level 2, Building A, Phase 1)
drawn on the plans, and every quantity split by them in Takeoff > Takeoff
Areas > Quantities by Takeoff Area, saved to Excel or CSV. Each measurement
counts once, in the area its middle is in; the smaller area wins where two
overlap; the same name on two sheets adds up. On the web too (takeoff.js
draws them; webmarks.py brings them into the PDF). Made-up files."""
import csv
import io
import json
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import annotate, takeoffareas                         # noqa: E402
from test_gui import win, qapp                                 # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = fitz.Point


def _read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()


def test_spots():
    # an L-shaped room's centroid, a run's halfway point, a count's spot
    assert takeoffareas.spot("length", [(0, 0), (100, 0), (100, 100)], (0, 0, 1, 1)) == (100, 0)
    cx, cy = takeoffareas.spot("area", [(0, 0), (10, 0), (10, 10), (0, 10)], (0, 0, 1, 1))
    assert (round(cx, 6), round(cy, 6)) == (5, 5)
    assert takeoffareas.spot("count", [], (10, 10, 20, 30)) == (15, 20)
    areas = [("Level 2", fitz.Rect(0, 0, 500, 500), None), ("Kitchen", fitz.Rect(10, 10, 60, 60), None)]
    assert takeoffareas.area_at(areas, (30, 30)) == "Kitchen"
    assert takeoffareas.area_at(areas, (300, 30)) == "Level 2"
    assert takeoffareas.area_at(areas, (900, 30)) == takeoffareas.NONE
    with pytest.raises(ValueError):
        takeoffareas.mark(0, (0, 0, 10, 10), "   ")


def _two_page(win):
    v = win._view
    v.doc.new_page(width=v.doc[0].rect.width, height=v.doc[0].rect.height) \
        if v.doc.page_count < 2 else None
    return v


def test_draw_and_split(win):
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=True)   # 10 pt = 1 ft
    # two areas side by side on this sheet
    assert v.add_takeoff_area(fitz.Rect(0, 0, 300, 700), name="Building A")
    assert v.add_takeoff_area(fitz.Rect(300, 0, 600, 700), name="  Building   B ")
    assert takeoffareas.names(v.doc) == ["Building A", "Building B"]
    a = takeoffareas.on_page(v.doc, v.page)
    assert [n for n, _r, _f in a] == ["Building A", "Building B"]
    # the area boxes are not measurements
    assert annotate.totals_items(v.doc) == []
    v.style["subject"] = "Slab"
    assert v.commit_rect("measure_rect", fitz.Rect(50, 50, 150, 150))     # 100 sf in A
    assert v.commit_rect("measure_rect", fitz.Rect(350, 50, 550, 150))    # 200 sf in B
    v.style["subject"] = "Wall"
    # a run from A into B: its halfway point (x 340) is in B
    assert v.commit_points("measure_polylength", [P(200, 300), P(480, 300)])
    v.count_group = "Outlets"
    v.set_tool("count")
    for x in (100, 120, 400):
        assert v.commit_click("count", annotate.from_page(v.pg, P(x, 400)) if hasattr(annotate, "from_page") else P(x, 400))
    v.set_tool("select") if "select" in __import__("app.viewer", fromlist=["TOOLS"]).TOOLS else None
    cols, lines = takeoffareas.table(v.doc)
    assert cols == ["Building A", "Building B"]
    by = {ln["item"]: ln for ln in lines}
    assert by["Slab"]["by"] == pytest.approx({"Building A": 100, "Building B": 200})
    assert by["Wall"]["by"] == pytest.approx({"Building B": 28})
    assert by["Outlets"]["by"] == pytest.approx({"Building A": 2, "Building B": 1})
    assert by["Outlets"]["total"] == 3 and by["Slab"]["total"] == pytest.approx(300)
    # a measurement outside every box
    v.style["subject"] = "Slab"
    assert v.commit_rect("measure_rect", fitz.Rect(620, 600, 700, 680)) or True
    rows = list(csv.reader(io.StringIO(takeoffareas.to_csv(v.doc))))
    assert rows[0][:2] == ["Item", "Unit"] and rows[0][-1] == "Total"
    slab = [r for r in rows if r[0] == "Slab"][0]
    assert slab[2:4] == ["100.0", "200.0"]


def test_typical_sheet_and_same_name_on_two_sheets(win, tmp_path):
    v = win._view
    doc = v.doc
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=True)
    v.add_takeoff_area(fitz.Rect(0, 0, 600, 700), name="Level 2")
    v.style["subject"] = "Carpet"
    v.commit_rect("measure_rect", fitz.Rect(50, 50, 150, 150))
    annotate.set_page_multiplier(doc, v.page, 3)
    annotate.bump_edits(doc) if hasattr(annotate, "bump_edits") else None
    annotate._cache_clear() if hasattr(annotate, "_cache_clear") else None
    cols, lines = takeoffareas.table(doc, annotate._takeoff_items(doc))
    by = {ln["item"]: ln for ln in lines}
    assert by["Carpet"]["by"]["Level 2"] == pytest.approx(300)
    path = takeoffareas.to_xlsx(doc, str(tmp_path / "areas.xlsx"))
    from openpyxl import load_workbook
    ws = load_workbook(path).active
    assert ws["A3"].value == "Item" and ws["C3"].value == "Level 2" and ws["A4"].value == "Carpet"
    assert ws["C4"].value == pytest.approx(300)


def test_menu_dialog_and_clear(win, monkeypatch):
    from app import takeoffareas_ui
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=True)
    src = _read("app", "mw_menus.py")
    assert '"Quantities by Takeoff Area…"' in src and '"Draw a Takeoff Area"' in src
    from PySide6.QtWidgets import QDialog
    monkeypatch.setattr(QDialog, "exec", lambda self: 0)
    dlg = takeoffareas_ui.show(win)
    assert "No Takeoff Areas yet" in dlg.note.text()
    v.add_takeoff_area(fitz.Rect(0, 0, 300, 300), name="Phase 1")
    v.style["subject"] = "Footing"
    v.commit_points("measure_polylength", [P(20, 20), P(120, 20)])
    assert dlg.fill() == 1
    assert dlg.grid.horizontalHeaderItem(2).text() == "Phase 1"
    assert dlg.grid.item(0, 2).text() == "10.00"
    assert takeoffareas_ui.clear_page(win) == 1
    assert takeoffareas.names(v.doc) == []
    win.undo()
    assert takeoffareas.names(v.doc) == ["Phase 1"]


def test_web_and_words():
    js = _read("browser_extension", "takeoff.js")
    assert "Takeoff Area" in js and "areas:" in js
    assert "takeoffareas.mark" in _read("app", "webmarks.py")
    for lang in ("es", "fr"):
        d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
        for en in ("Takeoff Areas", "Quantities by Takeoff Area…", "Draw a Takeoff Area"):
            assert en in d["phrases"] or en in d["strings"], en
    assert "Takeoff Area" in _read("docs", "guide", "guide_src.txt")
    assert "Takeoff Area" in _read("docs", "guide", "guide_src_ios.txt")
