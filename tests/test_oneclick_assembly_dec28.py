"""One-click assemblies (Dec 28): a measured area, length or count priced
by a trade assembly in one step, with no duplicate $0 row."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import (annotate, assemblies, estimate, oneclick_assembly as oc,  # noqa: E402
                 quanticore_link)

DRY = oc.AREA_DEFAULT


@pytest.fixture(autouse=True)
def _own_library(tmp_path, monkeypatch):
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.delenv("QUANTICORE_DLL", raising=False)


def _room(group="Room 101", wall=False):
    """A 1/4" sheet with a 13' x 13' room (169 sq ft)."""
    d = fitz.open()
    d.new_page(width=2592, height=1728)
    op = annotate.new_op
    annotate.apply_op(d, op("set_scale", 0, ppu=18, unit="ft"))
    s = 18 * 13
    annotate.apply_op(d, op("add_polygon", 0,
                            pts=[[200, 200], [200 + s, 200],
                                 [200 + s, 200 + s], [200, 200 + s]],
                            measure={"type": "area", "value": 169,
                                     "unit": "sq ft", "group": group}))
    if wall:
        annotate.apply_op(d, op("add_polyline", 0,
                                pts=[[900, 300], [900 + 18 * 20, 300]],
                                measure={"type": "length", "value": 20,
                                         "unit": "ft", "group": "Wall A"}))
    return d


def _refs(d, group):
    return [(it["page"], it["ref"]) for it in annotate.takeoff_items(d)
            if it["group"] == group]


def test_169_sq_ft_room_breaks_into_priced_drywall_lines():
    d = _room()
    refs = _refs(d, "Room 101")
    assert oc.best(d, "area", "Room 101") == DRY
    p = oc.preview(d, refs, DRY)
    lines = {q["name"]: q for q in p["lines"]}
    assert lines["Drywall Boards"]["qty"] == 6          # 169/32*1.1 = 5.8
    assert lines["Drywall Screws"]["qty"] == 1
    assert lines["Joint Compound (4.5 gal)"]["qty"] == 1
    assert lines["Paper Tape (500 ft)"]["qty"] == 1
    assert lines["Hang Board"]["labor_cost"] > 0
    assert not p["zero"], "no $0 blank lines"
    assert p["total"] == pytest.approx(p["material"] + p["labor_cost"])
    assert p["material"] == pytest.approx(6 * 14.5 + 6.25 + 18 + 4.5)
    # nothing changed by looking
    assert _refs(d, "Room 101") == refs


def test_waste_can_be_tried_and_kept():
    d = _room()
    refs = _refs(d, "Room 101")
    p = oc.preview(d, refs, DRY, props={"Waste": 25})
    assert {q["name"]: q["qty"] for q in p["lines"]}["Drywall Boards"] == 7
    assert DRY not in assemblies.read_job(d)["assemblies"]   # only tried
    oc.keep_props(d, DRY, {"Waste": 25})
    assert assemblies.read_job(d)["assemblies"][DRY]["props"]["Waste"] == 25


def test_apply_replaces_the_raw_line_no_duplicate_zero_row():
    d = _room()
    refs = _refs(d, "Room 101")
    for pno, kind, payload in oc.marks(refs, DRY):
        annotate.apply_op(d, annotate.new_op(kind, pno, **payload))
    names = [g["name"] for g in estimate.lines(d)]
    assert "Room 101" not in names and DRY in names
    rows, totals, errors = assemblies.rollup(d)
    assert [r["name"] for r in rows] == [DRY]
    assert rows[0]["total"] > 0 and not errors


def test_only_matching_assemblies_are_offered():
    d = _room(wall=True)
    assert all(a.get("measure") in ("area", None, "")
               for a in oc.choices(d, "area"))
    assert oc.best(d, "length", "Wall A").startswith("Interior Wall")
    p = oc.preview(d, _refs(d, "Wall A"), 'Interior Wall - 2x4 @ 16" O.C.')
    assert p["total"] > 0
    # no QuantiCore library here: the formulas price it and say so
    assert "formulas" in p["framing"]


def test_quanticore_missing_is_reported_not_fatal(monkeypatch, tmp_path):
    monkeypatch.setenv("QUANTICORE_DLL", str(tmp_path / "nope.dll"))
    ok, why = quanticore_link.available()
    assert not ok and why
    assert quanticore_link.generate({"wall": {}})["ok"] is False
    req = quanticore_link.wall_request(20, 9, 16)
    assert req["wall"]["length_in"] == 240 and req["wall"]["height_in"] == 108


# ---- the window -------------------------------------------------------------

@pytest.fixture
def win(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QMessageBox
    qapp = QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 900)
    yield w
    if w._view is not None:
        w._view.dirty = False
    w.close()
    w.deleteLater()
    qapp.processEvents()


def _open_room(w, tmp_path):
    path = str(tmp_path / "room.pdf")
    d = _room()
    d.save(path)
    w.open_path(path)
    return w._view


def test_window_prices_selected_room_in_one_undo_step(win, tmp_path,
                                                      monkeypatch):
    from PySide6.QtWidgets import QDialog
    from app import oneclick_assembly_ui as ui
    v = _open_room(win, tmp_path)
    refs = _refs(v.doc, "Room 101")
    seen = {}

    def run(dlg):
        seen["pick"] = dlg.name()
        dlg.waste.setValue(25)
        seen["boards"] = {q["name"]: q["qty"]
                          for q in dlg.p["lines"]}["Drywall Boards"]
        seen["rows"] = dlg.table.rowCount()
        return QDialog.Accepted
    monkeypatch.setattr(ui.AssemblyDialog, "exec", run)
    v.selected = {"ref": refs[0][1]}
    v.multi = None
    assert ui.is_takeoff(v)
    assert v.price_selected()
    assert seen == {"pick": DRY, "boards": 7, "rows": 6}
    assert [it["group"] for it in annotate.takeoff_items(v.doc)] == [DRY]
    win.undo()
    assert [it["group"] for it in annotate.takeoff_items(v.doc)] == \
        ["Room 101"]


def test_takeoff_panel_item_is_renamed_to_the_assembly(win, tmp_path,
                                                       monkeypatch):
    from PySide6.QtWidgets import QDialog
    from app import oneclick_assembly_ui as ui, takeoff_items
    v = _open_room(win, tmp_path)
    monkeypatch.setattr(ui.AssemblyDialog, "exec",
                        lambda dlg: QDialog.Accepted)
    tree = win.takeoff_tree
    assert tree.price_item("Room 101", "area")
    names = [it["name"] for it in takeoff_items.items(v.doc)]
    assert DRY in names and "Room 101" not in names
    assert [g["name"] for g in estimate.lines(v.doc)] == [DRY]
