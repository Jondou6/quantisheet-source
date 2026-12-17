"""GC Portal file link: budget import workbook out, RFI and Submittal list
exports in. The files here are made up to the GC Portal's published
layout; no real GC Portal export or account was used."""
import os

import openpyxl
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import gcportal_files as pl                            # noqa: E402

LINES = [
    {"code": "03 30 00", "desc": "Slab on grade", "unit": "CY", "qty": 100,
     "category": "M", "total": 15000},
    {"code": "03 30 00", "desc": "Slab on grade", "unit": "CY", "qty": 100,
     "category": "L", "total": 8000.5},
    {"code": "", "desc": "No code", "unit": "EA", "qty": 1,
     "category": "M", "total": 10},
    {"code": "26 05 00", "desc": "=HYPERLINK(1)", "unit": "LS", "qty": 1,
     "category": "S", "total": 42000},
]


def test_budget_rows_follow_the_portals_columns():
    rows, problems = pl.budget_rows(LINES)
    assert [list(r) for r in rows] == [pl.BUDGET_HEADERS] * 3
    assert [(r["Cost Code"], r["Cost Type"]) for r in rows] == [
        ("03-3000", "L"), ("03-3000", "M"), ("26-0500", "S")]
    m = rows[1]
    assert m["Manual Calculation"] == "TRUE" and m["Unit Qty"] == 100
    assert m["UOM"] == "CY" and m["Unit Cost"] == 150
    assert m["Budget Amount"] == 15000
    assert rows[0]["Budget Amount"] == 8000.5
    assert len(problems) == 1 and "cost code" in problems[0]["reason"]
    s = pl.budget_summary(rows, problems)
    assert s == {"lines": 3, "total": 65000.5, "left_out": 1, "files": 1}


def test_plain_workbook(tmp_path):
    rows, _ = pl.budget_rows(LINES)
    (p,) = pl.write_budget(str(tmp_path / "b"), rows)
    assert p.endswith(".xlsx")
    ws = openpyxl.load_workbook(p).active
    got = list(ws.iter_rows(values_only=True))
    assert list(got[0]) == pl.BUDGET_HEADERS and len(got) == 4
    assert got[2][:2] == ("03-3000", "M") and got[2][7] == 15000
    # text that a spreadsheet would run is not written as a formula
    assert not str(got[3][2] or "").startswith("=")
    with pytest.raises(ValueError, match="no budget lines"):
        pl.write_budget(str(tmp_path / "x.xlsx"), [])


def _template(path, heads=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budget Import"
    ws.append(heads or ["Sub Job"] + pl.BUDGET_HEADERS)
    ws.append(["", "01-000", "L", "sample", "TRUE", 1, "LS", 1, 1])
    ws.append(["", "01-001", "M", "sample 2", "TRUE", 1, "LS", 1, 1])
    ref = wb.create_sheet("Importer Data Fields")
    ref.append(["do not edit"])
    wb.save(path)
    return path


def test_template_is_filled_and_its_other_sheet_left_alone(tmp_path):
    rows, _ = pl.budget_rows(LINES[:2])            # fewer than the samples
    t = _template(str(tmp_path / "template.xlsx"))
    (p,) = pl.write_budget(str(tmp_path / "out.xlsx"), rows, template=t)
    wb = openpyxl.load_workbook(p)
    assert wb.sheetnames == ["Budget Import", "Importer Data Fields"]
    assert wb["Importer Data Fields"]["A1"].value == "do not edit"
    got = [r for r in wb.worksheets[0].iter_rows(values_only=True)
           if any(v is not None for v in r)]
    assert got[0][0] == "Sub Job" and len(got) == 3   # samples gone
    assert got[1][1:4] == ("03-3000", "L", "Slab on grade")
    assert got[2][8] == 15000
    # the template itself is not changed
    assert openpyxl.load_workbook(t).active["B2"].value == "01-000"


def test_wrong_template_is_refused(tmp_path):
    rows, _ = pl.budget_rows(LINES)
    t = _template(str(tmp_path / "t.xlsx"), heads=["Name", "Amount"])
    with pytest.raises(ValueError, match="isn't a GC Portal budget"):
        pl.write_budget(str(tmp_path / "o.xlsx"), rows, template=t)
    t = _template(str(tmp_path / "t2.xlsx"),
                  heads=["Cost Code", "Cost Type", "Description"])
    with pytest.raises(ValueError, match="Manual Calculation"):
        pl.write_budget(str(tmp_path / "o.xlsx"), rows, template=t)


def test_over_500_lines_split(tmp_path):
    lines = [{"code": f"{d:02d} {a:02d} 00", "desc": "x", "unit": "EA",
              "qty": 1, "category": "M", "total": 5}
             for d in range(1, 13) for a in range(1, 51)]
    rows, problems = pl.budget_rows(lines)
    assert len(rows) == 600 and not problems
    out = pl.write_budget(str(tmp_path / "big.xlsx"), rows)
    assert [os.path.basename(p) for p in out] == [
        "big (part 1 of 2).xlsx", "big (part 2 of 2).xlsx"]
    assert openpyxl.load_workbook(out[1]).active.max_row == 101


class Store:
    def __init__(self):
        self.recs = {"rfi": [], "submittal": []}

    def list(self, coll):
        return list(self.recs[coll])

    def save_record(self, coll, rec):
        rec = dict(rec)
        if "_id" in rec:
            self.recs[coll] = [rec if r["_id"] == rec["_id"] else r
                               for r in self.recs[coll]]
        else:
            rec["_id"] = str(len(self.recs[coll]) + 1)
            self.recs[coll].append(rec)
        return rec


RFI_CSV = (
    "Number,Subject,Status,Ball In Court,Due Date,Date Initiated,"
    "Question,Official Response,Closed Date,Location\r\n"
    "12,Footing depth at grid C,Open,Ann Architect,12/18/2026,"
    "12/09/2026 at 03:15 pm,How deep?,,,Building A\r\n"
    "13,Door hardware,Closed,,2026-12-01,2026-11-20,Which set?,Set 4,"
    "sometime,\r\n"
    ",,,,,,,,,\r\n"
    "14,,Open,,,,,,,\r\n")


def test_rfi_list_comes_in_once(tmp_path):
    p = tmp_path / "rfis.csv"
    p.write_bytes(RFI_CSV.encode("utf-8-sig"))
    recs, notes = pl.read_log(str(p), "rfi")
    assert len(recs) == 2
    a, b = recs
    assert a == {"source": "GC Portal", "ext_no": "12",
                 "subject": "Footing depth at grid C", "status": "Open",
                 "to": "Ann Architect", "due": "2026-12-18",
                 "sent": "2026-12-09", "question": "How deep?",
                 "location": "Building A"}
    assert b["status"] == "Closed" and b["answer"] == "Set 4"
    assert "answered" not in b
    assert any("sometime" in n for n in notes)
    assert any("Number 14" in n and "no subject" in n for n in notes)
    store = Store()
    assert pl.import_log(store, recs, "rfi") == (2, 0)
    assert pl.import_log(store, recs, "rfi") == (0, 0)      # not twice
    recs[0]["answer"] = "42 in"
    recs[0]["status"] = "Closed"
    assert pl.import_log(store, recs, "rfi") == (0, 1)
    got = store.list("rfi")
    assert len(got) == 2 and got[0]["answer"] == "42 in"
    assert got[0]["question"] == "How deep?"


def test_submittal_list_and_wrong_file(tmp_path):
    p = tmp_path / "subs.csv"
    p.write_text("Number,Title,Spec Section,Status,Final Due Date\n"
                 "5,Rebar shop drawings,03 20 00,Open,1/15/2027\n",
                 encoding="utf-8")
    recs, notes = pl.read_log(str(p), "submittal")
    assert recs == [{"source": "GC Portal", "ext_no": "5",
                     "title": "Rebar shop drawings", "spec": "03 20 00",
                     "status": "In Review", "due": "2027-01-15"}]
    assert not notes
    with pytest.raises(ValueError, match="GC Portal RFI list"):
        pl.read_log(str(p), "rfi")
    with pytest.raises(ValueError):
        pl.read_log(str(p), "punch")


def test_dialogs(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QWidget
    from app import gcportal_files_ui
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: said.append(a[2]))
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a: said.append("WARN " + a[2]))

    class Center(QWidget):
        def show_tool(self, key):
            self.shown = key
    c = Center()
    qtbot.addWidget(c)
    c.store = Store()
    p = tmp_path / "rfis.csv"
    p.write_bytes(RFI_CSV.encode("utf-8-sig"))
    assert gcportal_files_ui.import_log(c, "rfi", str(p)) == (2, 0)
    assert c.shown == "rfi" and "2 RFI(s) added" in said[-1]
    assert gcportal_files_ui.import_log(c, "submittal", str(p)) is None
    assert said[-1].startswith("WARN")
