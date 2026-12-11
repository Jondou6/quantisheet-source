"""Hours from a payroll or time clock export into Time Cards (made-up
people and hours)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.pm import time_import as ti                          # noqa: E402

CSV = (
    "Job,Work Date,Employee Name,Class,Regular Hours,Overtime Hours,"
    "Cost Code,Notes\n"
    "3059,12/07/2026,Al Able,CARP,8,2,06 10 00,Framing L2\n"
    "3059,12/07/2026,Al Able,CARP,0,1,03 30 00,\n"
    "3059,12/07/2026,Bo Baker,LAB,8,,03 30 00,\n"
    "3059,12/08/2026,Al Able,CARP,8,,06 10 00,\n"
    "4000,12/08/2026,Cy Other,LAB,8,,01 00 00,\n"
    "3059,sometime,Dee Date,LAB,8,,,\n"
    "3059,12/08/2026,Ed Empty,LAB,0,,,\n"
    "Total,,,,32,3,,\n")


class Store:
    def __init__(self):
        self.data = {"number": "3059"}
        self.recs = []

    def list(self, coll):
        return list(self.recs) if coll == "timecard" else []

    def save_record(self, coll, rec):
        assert coll == "timecard"
        self.recs.append(dict(rec))
        return rec


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "hours.csv"
    p.write_text(CSV, encoding="utf-8")
    return str(p)


def test_one_card_a_day(path):
    cards, problems = ti.read(path, job="3059")
    assert [c["date"] for c in cards] == ["2026-12-07", "2026-12-08"]
    a = cards[0]
    assert a["crew"] == [{"name": "Al Able", "class": "CARP", "hours": 11.0},
                         {"name": "Bo Baker", "class": "LAB", "hours": 8.0}]
    assert a["production"] == [
        {"cost_code": "03 30 00", "qty": "", "unit": "", "hours": 9.0},
        {"cost_code": "06 10 00", "qty": "", "unit": "", "hours": 10.0}]
    assert a["status"] == "Submitted" and a["notes"] == "Framing L2"
    assert ti.total_hours(a) == 19.0 and ti.total_hours(cards[1]) == 8.0
    text = "\n".join(problems)
    assert 'Dee Date: date "sometime" not understood' in text
    assert "2026-12-08 Ed Empty: no hours" in text
    assert "1 row(s) belong to other jobs" in text


def test_same_file_twice_and_a_changed_day(path, tmp_path):
    store = Store()
    cards, _ = ti.read(path, job="3059")
    assert ti.run(store, cards) == (2, 0, [], 27.0)
    cards, _ = ti.read(path, job="3059")
    assert ti.run(store, cards) == (0, 2, [], 0.0)
    p2 = tmp_path / "later.csv"
    p2.write_text(CSV.replace("Bo Baker,LAB,8", "Bo Baker,LAB,10")
                  + "3059,12/09/2026,Al Able,CARP,8,,,\n", encoding="utf-8")
    cards, _ = ti.read(str(p2), job="3059")
    assert ti.run(store, cards) == (1, 1, ["2026-12-07"], 8.0)
    assert len(store.recs) == 3
    old = next(r for r in store.recs if r["date"] == "2026-12-07")
    assert ti.total_hours(old) == 19.0          # not overwritten


def test_wrong_file_and_dialog(qtbot, path, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QWidget
    bad = tmp_path / "x.csv"
    bad.write_text("Name,Phone\nA,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Date column"):
        ti.read(str(bad))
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
    assert ti.run_dialog(c, path)[:2] == (2, 0)
    assert c.shown == "timecard"
    assert "2 day(s) added as time cards, 27 hours" in said[-1]
    assert ti.run_dialog(c, str(bad)) is None and said[-1].startswith("WARN")
