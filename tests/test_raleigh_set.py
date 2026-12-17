"""The Raleigh benchmark set: its hand takeoff is the estimate workbook from the takeoff program, read for quantities only."""
import importlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def _ae():
    sys.argv = [sys.argv[0]]
    import aiken_eval
    return importlib.reload(aiken_eval)


def _book(path):
    """The estimate layout: title rows, a header row, section headings in column G, subheadings, items,
    lump sums, and price columns to the right with tell-tale values."""
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "NEW FIRE STATION"
    for _ in range(9):
        ws.append(["RALEIGH NC FIRE STATION NO. 15"])
    ws.append(["SR #", "REF", "DESCRIPTION", "QUANTITY", "UNIT", "WASTAGE", "QUANTITY W/ WASTAGE",
               "LABOR HOURS", "WAGES", "TOTAL LABOR HOUR", "TOTAL LABOUR COST", "MATERIAL RATE"])
    ws.append([None, None, None, None, None, None, "01. GENERAL REQUIREMENTS"])
    ws.append([1, None, "Supervision and Coordination", 1, "LS", 0, 1, 777.77, 88.88, 999, 123456.78, 55.55])
    ws.append([None, None, None, None, None, None, "03. CONCRETE"])
    ws.append([None, None, "Slab on Grade"])
    ws.append([1, "S-101", "5\" Slab on grade", 12450, "SF", 0.1, 13695, 777.77, 88.88, 999, 123456.78, 55.55])
    ws.append([2, "S-101", "Vapor barrier", 12450.5, "sf", 0.1, 13695.55, 777.77, 88.88, 999, 123456.78, 55.55])
    ws.append([None, None, None, None, None, None, "09. FINISHES"])
    ws.append([None, None, "Flooring"])
    ws.append([1, "A-600", "Porcelain Tile Flooring", 6194.25, "SF", 0.1, 6813.675, 777.77])
    ws.append([None, None, None, None, None, None, None, None, None, None, 999999.99])   # a total row
    wb.create_sheet("EXISTING FIRE STATION").append(["SR #", "REF", "DESCRIPTION", "QUANTITY", "UNIT"])
    other = wb.create_sheet("PARKING LOT RECONFIGURATION")
    other.append(["SR #", "REF", "DESCRIPTION", "QUANTITY", "UNIT"])
    other.append([None, None, None, None, None, None, "32. EXTERIOR IMPROVEMENTS"])
    other.append([1, "C-201", "Asphalt paving", 2100, "SY"])
    wb.save(path)


def test_reads_quantity_rows_only(tmp_path):
    ae = _ae()
    p = str(tmp_path / "ESTIMATE.xlsx"); _book(p)
    items = ae.read_estimate(p, ["NEW FIRE STATION", "PARKING LOT RECONFIGURATION"])
    got = [(i["row"], i["div"], i["desc"], i["qty"], i["unit"], i["group"]) for i in items]
    assert got == [
        ("NFS15", "03", "Slab on Grade - 5\" Slab on grade [S-101]", 12450.0, "SF", "RNFS15"),
        ("NFS16", "03", "Slab on Grade - Vapor barrier [S-101]", 12450.5, "SF", "RNFS16"),
        ("NFS19", "09", "Flooring - Porcelain Tile Flooring [A-600]", 6194.25, "SF", "RNFS19"),
        ("PLR3", "32", "Asphalt paving [C-201]", 2100.0, "SY", "RPLR3")]
    assert not any(i["mapped"] for i in items)
    # quantities before waste, lump sums left out, and no rate or cost value anywhere
    flat = repr(items)
    for v in ("13695", "777.77", "88.88", "123456", "55.55", "999999", "Supervision"):
        assert v not in flat


def test_price_columns_are_never_loaded(tmp_path, monkeypatch):
    ae = _ae()
    p = str(tmp_path / "ESTIMATE.xlsx"); _book(p)
    import openpyxl
    seen = []
    real = openpyxl.load_workbook

    def spy(*a, **k):
        wb = real(*a, **k)
        for ws in wb.worksheets:
            it = ws.iter_rows
            def wrapped(*aa, _it=it, **kk):
                seen.append(kk.get("max_col"))
                return _it(*aa, **kk)
            ws.iter_rows = wrapped
        return wb
    monkeypatch.setattr(openpyxl, "load_workbook", spy)
    ae.read_estimate(p, ["NEW FIRE STATION"])
    assert seen == [7]          # columns A..G (through QUANTITY W/ WASTAGE), never the rates and costs


def test_price_folder_allowed_only_for_the_estimate(tmp_path):
    ae = _ae()
    d = tmp_path / f"04. {ae.FORBIDDEN.pattern} Takeoff"; d.mkdir()   # the folder the guard refuses (it holds prices)
    p = str(d / "ESTIMATE.xlsx"); _book(p)
    assert ae.read_human(p, ae.load_map(ae.MAPS["raleigh"]))     # the estimate layout reads it
    import pytest
    with pytest.raises(SystemExit):
        ae.guard(str(d / "drawings.pdf"))                           # anything else there is still refused
    with pytest.raises(SystemExit):
        ae.read_human(p, ae.load_map(ae.MAPS["aiken"]))             # and a Mapping-sheet set can't read it


def test_raleigh_is_the_default_benchmark():
    import takeoff_bench
    assert takeoff_bench.SETS == ("raleigh",)
    assert set(takeoff_bench.KNOWN) == set(_ae().MAPS)
    assert takeoff_bench.main(["--sets", "dillon"]) == 2
    m = _ae().load_map(_ae().MAPS["raleigh"])[0]
    assert m["layout"] == "estimate" and "NEW FIRE STATION" in m["sheets"]
