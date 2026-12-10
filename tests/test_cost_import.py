"""Actual costs from an accounting export into Direct Costs (made-up
rows; no real accounting file was used)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.pm import cost_import as ci                          # noqa: E402

CSV = (
    "Job,Phase,Cost Type,Accounting Date,Vendor Name,Invoice,Description,"
    "Units,UM,Amount\n"
    "3059,03-3000,M,12/01/2026,Ready Mix Co,INV-77,Concrete 4000 psi,"
    "120,CY,\"$18,600.00\"\n"
    "3059,033000,L,12/02/2026,,,Place and finish,,,4200.50\n"
    "3059,26 05 00,S,2026-12-03,Volt LLC,A-9,Rough-in draw 1,,,"
    "\"(1,000.00)\"\n"
    "4000,03-3000,M,12/01/2026,Other Job Inc,X,Not ours,,,500\n"
    "3059,,M,12/04/2026,Nobody,,No code,,,10\n"
    "3059,31 20 00,E,12/04/2026,Dig Co,,Zero,,,0\n"
    "Total,,,,,,,,,22301.50\n")


class Store:
    def __init__(self, number="3059"):
        self.data = {"number": number}
        self.recs = []

    def list(self, coll):
        return list(self.recs) if coll == "cost" else []

    def save_record(self, coll, rec):
        assert coll == "cost"
        self.recs.append(dict(rec))
        return rec


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "jc.csv"
    p.write_text(CSV, encoding="utf-8")
    return str(p)


def test_rows_are_read_by_heading(path):
    recs, problems = ci.read(path, job="3059")
    assert len(recs) == 3
    a, b, c = recs
    assert a["date"] == "2026-12-01" and a["vendor"] == "Ready Mix Co"
    assert a["cost_code"] == "03 30 00" and a["amount"] == 18600.0
    assert a["category"] == "Material" and a["invoice"] == "INV-77"
    assert a["quantity"] == 120 and a["unit"] == "CY"
    assert a["status"] == "Approved"
    assert b["cost_code"] == "03 30 00" and b["category"] == "Labor"
    assert b["vendor"] == "(from accounting)" and b["amount"] == 4200.5
    assert c["amount"] == -1000.0 and c["category"] == "Subcontractor"
    text = "\n".join(problems)
    assert "No code: no cost code" in text and "Zero: no amount" in text
    assert "1 row(s) belong to other jobs" in text
    assert "Total" not in text


def test_same_export_twice_adds_nothing_new(path):
    store = Store()
    recs, _ = ci.read(path, job="3059")
    assert ci.run(store, recs) == (3, 0, 21800.5)
    recs, _ = ci.read(path, job="3059")
    assert ci.run(store, recs) == (0, 3, 0.0)
    assert len(store.recs) == 3


def test_job_numbered_differently_reads_every_row(path):
    recs, problems = ci.read(path, job="SC-12")
    assert len(recs) == 4
    assert any("2 jobs and none is numbered SC-12" in p for p in problems)


def test_debit_and_credit_columns(tmp_path):
    p = tmp_path / "gl.csv"
    p.write_text("Date,Cost Code,Description,Debit,Credit\n"
                 "12/1/26,01 50 00,Total station rental,850.00,\n"
                 "12/2/26,01 50 00,Refund,,50.00\n", encoding="utf-8")
    recs, problems = ci.read(str(p))
    assert [r["amount"] for r in recs] == [850.0, -50.0] and not problems
    assert recs[0]["date"] == "2026-12-01"


def test_wrong_file_says_so(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("Name,Phone\nA,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Cost Code"):
        ci.read(str(p))


def test_dialog(qtbot, path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QWidget
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: said.append(a[2]))

    class Center(QWidget):
        def show_tool(self, key):
            self.shown = key
    c = Center()
    qtbot.addWidget(c)
    c.store = Store()
    assert ci.run_dialog(c, path) == (3, 0, 21800.5)
    assert c.shown == "cost" and "3 cost(s) added, $21,800.50" in said[-1]
    assert ci.run_dialog(c, path)[:2] == (0, 3)
    assert "already here" in said[-1]
