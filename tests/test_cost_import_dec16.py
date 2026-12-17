"""Gap release phase 2 (Dec 16): saved column mappings for price list and
supplier imports, and labor unit files (hours under normal / difficult /
very difficult work, per 100 or 1,000 units, rows with no code). Every file
here is made up; no licensed data."""
import os

import pytest

from app import colmaps, priceimport, settings

SOURCE, EDITION = "Test Labor Units", "2099"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    if hasattr(settings, "_cache"):
        monkeypatch.setattr(settings, "_cache", None, raising=False)


HEAD = ["Item #", "Description", "UOM", "Net Price"]


def test_a_saved_mapping_follows_its_columns_not_their_places():
    colmaps.save("supplier_prices", "Made-up Supply Co", HEAD,
                 {"sku": 0, "desc": 1, "unit": 2, "price": 3})
    # the same columns, moved, with an extra one
    head2 = ["Net Price", "Notes", "item #", "Description", "UOM"]
    entry, idx = colmaps.find("supplier_prices", head2)
    assert entry["name"] == "Made-up Supply Co"
    assert idx == {"sku": 2, "desc": 3, "unit": 4, "price": 0}
    # a file missing one of its columns doesn't use it
    assert colmaps.find("supplier_prices", ["Item #", "Description"]) == \
        (None, None)
    # other import kinds are separate
    assert colmaps.find("priceimport", HEAD) == (None, None)


def test_exact_same_columns_win_and_a_name_is_replaced():
    colmaps.save("priceimport", "Wide", HEAD + ["Extra"],
                 {"code": 0, "desc": 1, "unit": 2, "material": 3,
                  "crew": 4})
    colmaps.save("priceimport", "Narrow", HEAD,
                 {"code": 0, "desc": 1})
    entry, _ = colmaps.find("priceimport", HEAD + ["Extra"])
    assert entry["name"] == "Wide"
    entry, idx = colmaps.find("priceimport", HEAD)
    assert entry["name"] == "Narrow" and idx == {"code": 0, "desc": 1}
    colmaps.save("priceimport", "narrow", HEAD, {"code": 0, "desc": 1,
                                                  "unit": 2})
    assert [m["name"] for m in colmaps.saved("priceimport")] == \
        ["narrow", "Wide"]
    assert colmaps.delete("priceimport", "Wide")
    with pytest.raises(ValueError):
        colmaps.save("priceimport", "", HEAD, {"code": 0})
    with pytest.raises(ValueError):
        colmaps.save("priceimport", "Nothing", HEAD, {})


LU_HEAD = ["Item", "Description", "Unit", "Normal", "Difficult",
           "Very Difficult", "Per"]
LU_ROWS = [["", "Test conduit 3/4 in", "LF", "4.00", "5.00", "6.00", "C"],
           ["", "Test box 4 in square", "EA", "0.40", "0.50", "0.60", "E"],
           ["", "Test wire #12", "LF", "6.00", "7.50", "9.00", "M"]]


def test_labor_unit_columns_are_guessed():
    m = priceimport.guess_mapping(LU_HEAD)
    assert m["hours"] == 3 and m["hours_difficult"] == 4 and \
        m["hours_very"] == 5 and m["per"] == 6 and m["desc"] == 1
    assert "code" not in m


@pytest.mark.parametrize("cond,want", [
    ("normal", [0.04, 0.40, 0.006]),
    ("difficult", [0.05, 0.50, 0.0075]),
    ("very difficult", [0.06, 0.60, 0.009])])
def test_labor_units_by_condition_per_unit_under_a_section(cond, want):
    m = priceimport.guess_mapping(LU_HEAD)
    res = priceimport.build(LU_HEAD, LU_ROWS, m, "Test units", SOURCE,
                            EDITION, condition=cond, section="26 05 33")
    assert res["imported"] == ["26 05 33.00 0001", "26 05 33.00 0002",
                               "26 05 33.00 0003"]
    items = res["book"].items
    got = [round(items[c]["labor"], 6) for c in res["imported"]]
    assert got == want
    it = items["26 05 33.00 0001"]
    assert it["source"] == SOURCE and it["edition"] == EDITION and \
        it["imported"] and it["license"] == "local-only"
    assert it["basis"] == ("imported" if cond == "normal"
                           else f"imported, {cond} hours")
    # the same file gives the same codes again
    again = priceimport.build(LU_HEAD, LU_ROWS, m, "Test units", SOURCE,
                              condition=cond, section="26 05 33")
    assert again["imported"] == res["imported"]


def test_rows_with_no_code_and_no_section_still_need_one():
    m = priceimport.guess_mapping(LU_HEAD)
    with pytest.raises(ValueError, match="CSI section"):
        priceimport.build(LU_HEAD, LU_ROWS, m, "x", SOURCE)
    m["code"] = 0
    res = priceimport.build(LU_HEAD, LU_ROWS, m, "x", SOURCE)
    assert not res["imported"] and len(res["needs_code"]) == 3
    with pytest.raises(ValueError, match="condition"):
        priceimport.build(LU_HEAD, LU_ROWS, m, "x", SOURCE,
                          condition="awful", section="26 05 33")


def test_per_units_and_section_codes():
    assert [int(priceimport.per_units(v)) for v in
            ("", "E", "c", "M", "100", "per 1,000", "junk")] == \
        [1, 1, 100, 1000, 100, 1000, 1]
    assert priceimport.section_code("26 05 19.13", 6) == "26 05 19.13 0007"
    assert priceimport.section_code("260519", 0) == "26 05 19.00 0001"
    assert priceimport.section_code("not a code", 0) == ""


def test_old_price_lists_import_as_before():
    """A file with no labor unit columns: Hours are hours per unit."""
    head = ["Code", "Description", "Unit", "Material", "Hours"]
    rows = [["033113", "Test slab", "sf", "2.10", "0.02"]]
    res = priceimport.build(head, rows, priceimport.guess_mapping(head),
                            "b", SOURCE)
    it = res["book"].items["03 31 13"]
    assert it["labor"] == 0.02 and it["basis"] == "imported"


def test_import_dialog_saves_and_reuses_a_mapping(tmp_path):
    pytest.importorskip("PySide6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import csv
    from app import priceimport_ui
    p = tmp_path / "made-up labor units.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(LU_HEAD)
        w.writerows(LU_ROWS)
    d = priceimport_ui.ImportPriceListDialog(None, str(p))
    d.combos["desc"].setCurrentIndex(d.combos["desc"].findData(1))
    d.section.setText("26 05 33")
    d.condition.setCurrentIndex(d.condition.findData("difficult"))
    rows = d.refresh()
    assert rows[0]["code"] == "26 05 33.00 0001" and rows[0]["hours"] == "0.05"
    assert d.save_mapping("Made-up labor units")["name"] == \
        "Made-up labor units"
    # a new dialog on a file with the same columns, moved
    p2 = tmp_path / "made-up labor units 2.csv"
    with open(p2, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(list(reversed(LU_HEAD)))
        w.writerows([list(reversed(r)) for r in LU_ROWS])
    d2 = priceimport_ui.ImportPriceListDialog(None, str(p2))
    assert "Made-up labor units" in d2.saved_note.text()
    assert d2.mapping()["hours_difficult"] == len(LU_HEAD) - 1 - 4
