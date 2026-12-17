"""tools/takeoff_layout.py shows a takeoff workbook's layout and never its prices."""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import takeoff_layout  # noqa: E402


def _book(path):
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "Estimate"
    ws.append(["RALEIGH FIRE STATION NO. 15"])
    ws.append(["Item", "Description", "Qty", "Unit", "Unit Price", "Total Cost"])
    ws.append(["03 30 00", "Slab on grade 5in", 12450.0, "SF", 6.75, 84037.5])
    ws.append(["09 51 13", "ACT ceiling", 3210.0, "SF", 4.10, 13161.0])
    ws.cell(row=4, column=3).number_format = '"$"#,##0.00'  # a quantity cell formatted as money is hidden too
    wb.save(path)


def test_layout_hides_prices(tmp_path):
    p = str(tmp_path / "est.xlsx"); _book(p)
    out = io.StringIO(); takeoff_layout.layout(p, out=out); s = out.getvalue()
    assert "Sheets: Estimate" in s and "header (row 2)" in s
    assert "C:Qty" in s and "E:Unit Price [price]" in s and "F:Total Cost [price]" in s
    assert "Slab on grade 5in" in s and "C:12450" in s
    assert "6.75" not in s and "84037" not in s and "13161" not in s and "4.1" not in s
    assert "C:[price]" in s  # the currency-formatted cell


def test_layout_writes_nothing(tmp_path):
    p = str(tmp_path / "est.xlsx"); _book(p); before = os.path.getmtime(p)
    takeoff_layout.layout(p, out=io.StringIO())
    assert os.path.getmtime(p) == before and os.listdir(tmp_path) == ["est.xlsx"]
