"""Custom Forms (Dec 12): forms written one
field to a line, calculations, required fields, signatures, PDF and CSV,
the windows on the desktop and under webqt (the web)."""
import csv
import datetime as dt
import os
import subprocess
import sys

import fitz
import pytest

from app import fieldforms as ff
from test_gui import qapp  # noqa: F401

POUR = ff.BUILT_IN["Concrete Pour Log"]


def test_parse_and_round_trip():
    fields = ff.parse(POUR)
    kinds = {f["label"]: f["type"] for f in fields}
    assert kinds["Total yards"] == "calc" and kinds["Weather"] == "choice"
    assert [f["section"] for f in fields][-1] == "Sign-off"
    assert ff.text_of(fields) == POUR
    for bad, says in (("A | money", "isn't a field type"),
                      ("A | choice", "list the choices"),
                      ("A | number\nB | calc | A * C", '"C" is not a field'),
                      ("A | calc | B\nB | calc | A", "itself"),
                      ("A | text\nA | number", "already a field"),
                      ("", "at least one field")):
        with pytest.raises(ff.FormError, match=says):
            ff.parse(bad)


def test_calculations_in_order_and_blank():
    f = ff.parse("A | number\nB | number\nSum | calc | A + B\n"
                 "Half | calc | Sum / 2\nNeg | calc | -(A - B) * 1.5\n"
                 "Div | calc | A / (B - B)")
    got = ff.calculate(f, {"a": "3", "b": "7"})
    assert (got["sum"], got["half"], got["neg"], got["div"]) == \
        ("10", "5", "6", "")
    assert ff.calculate(f, {"a": "3"})["sum"] == ""


def test_fill_submit_sign_pdf_csv(tmp_path):
    st = ff.blank()
    assert ff.add_built_ins(st) == 4 and ff.add_built_ins(st) == 0
    tid = st["templates"][0]["id"]
    with pytest.raises(ff.FormError, match="Pour location is required"):
        ff.new_form(st, tid, {"trucks": "9"}, submit=True)
    draft = ff.new_form(st, tid, {"trucks": "9", "yards_per_truck": "10"})
    assert draft["status"] == "Draft" and draft["number"] == "CF-0001"
    assert draft["values"]["total_yards"] == "90"
    now = dt.datetime(2026, 12, 12, 14, 30)
    ff.update_form(st, draft["id"], dict(
        draft["values"], pour_location="Grid B-4", pour_date="2026-12-12",
        superintendent="Pat Lee", yards_ordered="88"), submit=True, now=now)
    assert draft["status"] == "Submitted"
    assert draft["values"]["over_or_under"] == "2"
    assert draft["signed"]["superintendent"] == "2026-12-12T14:30"
    with pytest.raises(ff.FormError, match="submitted"):
        ff.update_form(st, draft["id"], {})
    pdf = ff.pdf(st, draft["id"], str(tmp_path / "pour.pdf"),
                 {"name": "Acme Builders"})
    text = fitz.open(pdf)[0].get_text()
    assert "Concrete Pour Log" in text and "Grid B-4" in text
    assert "signed 2026-12-12 14:30" in text and "Acme Builders" in text
    out = ff.export_csv(st, tid, str(tmp_path / "pour.csv"))
    rows = list(csv.reader(open(out, encoding="utf-8")))
    assert rows[0][:5] == ["Number", "Status", "Made", "By", "Pour location"]
    assert rows[1][0] == "CF-0001" and "Grid B-4" in rows[1]


def test_store_round_trip(tmp_path):
    p = str(tmp_path / "forms.json")
    st = ff.blank()
    ff.add_template(st, "Daily Check", "Done | check | required")
    ff.save(st, p)
    again = ff.load(p)
    assert again["templates"][0]["name"] == "Daily Check"
    with pytest.raises(ff.FormError, match="already a form"):
        ff.add_template(again, "daily check", "X | text")


def test_windows_on_the_desktop(qapp, tmp_path, monkeypatch):  # noqa: F811
    from app import fieldforms_ui as ui
    p = str(tmp_path / "forms.json")
    w = ui.FormsWindow(path=p)
    assert w.pick.count() == 4                      # the ready-made ones
    fill = ui.FillDialog(w.tmpl())
    fill.w["trucks"].setText("4")
    fill.w["yards_per_truck"].setText("9.5")
    assert fill.w["total_yards"].text() == "38"
    fill._done_with("submit")
    assert fill.choice is None and "required" in fill.msg.text()

    def run(self):
        self.w["pour_location"].setText("Footing F-2")
        self.w["trucks"].setText("2")
        self.w["superintendent"].setText("Pat Lee")
        self._done_with("submit")
        return self.choice is not None
    monkeypatch.setattr(ui.FillDialog, "exec", run)
    f = w.new_clicked()
    assert f["status"] == "Submitted" and w.table.rowCount() == 1
    w.table.setCurrentCell(0, 0)
    assert os.path.isfile(w.pdf_clicked(str(tmp_path / "f.pdf")))
    assert os.path.isfile(w.csv_clicked(str(tmp_path / "f.csv")))

    def design(self):
        self.name.setText("Ladder Check")
        self.text.setPlainText("Ladder ID | text | required\nFeet OK | yesno")
        return True
    monkeypatch.setattr(ui.TemplateDialog, "exec", design)
    t = w.make_clicked()
    assert t["name"] == "Ladder Check" and w.pick.currentText() == \
        "Ladder Check"
    w.close()


def test_window_runs_on_the_web(tmp_path):
    """Under webqt (the browser's stand-in for Qt), with the data folder
    in a temporary place."""
    code = f"""
import sys, os
sys.path.insert(0, {os.getcwd()!r})
from app import webqt
webqt.install(force=True)
from app import settings
settings.DIR = {str(tmp_path)!r}
from app import webapi
s = webapi.CALLS['dlg_open'](name='fieldforms')
assert s['title'] == 'Custom Forms', s['title']
labels = [r.get('text') or r.get('label') for r in s['rows']]
assert 'Fill In New' in labels, labels
print('ok')
"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, cwd=os.getcwd())
    assert r.returncode == 0, r.stderr[-2000:]
