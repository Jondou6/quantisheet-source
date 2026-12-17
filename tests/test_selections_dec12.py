"""Client Selections (Dec 12): what the client
picks for each room against its allowance, options with pictures, the
client's approval, the over/under, the client sheet PDF, CSV, overages as
estimate lines, the window on the desktop and under webqt (the web)."""
import csv
import datetime as dt
import os
import subprocess
import sys
from decimal import Decimal

import fitz
import pytest

from app import selections as sl
from test_gui import qapp  # noqa: F401

JOB = "Smith Kitchen"


def _png(tmp_path, w=1600, h=1200):
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, w, h), False)
    pix.set_rect(pix.irect, (180, 40, 40))
    p = str(tmp_path / "pic.png")
    pix.save(p)
    return p


def _job():
    st = sl.blank()
    sl.add_job(st, JOB)
    items = sl.add_starter(st, JOB, "Kitchen")
    return st, {i["category"]: i for i in items}


def test_starter_list_and_numbers():
    st, by = _job()
    assert list(by)[:3] == ["Cabinets", "Cabinet hardware", "Countertops"]
    assert by["Cabinets"]["number"] == "SEL-001"
    assert sl.add_starter(st, JOB, "Kitchen") == []        # no doubles
    assert len(sl.add_starter(st, JOB, "Bathroom", "Hall Bath")) == 11
    with pytest.raises(sl.SelectionError, match="already a job"):
        sl.add_job(st, "smith kitchen")
    for bad, says in (({"allowance": "lots"}, "can't read"),
                      ({"allowance": "-5"}, "negative"),
                      ({"qty": "0"}, "more than 0"),
                      ({"due": "next week"}, "2026-03-15")):
        with pytest.raises(sl.SelectionError, match=says):
            sl.update_item(st, by["Faucet"]["id"], **bad)


def test_over_under_approval_and_status(tmp_path):
    st, by = _job()
    fau, cab, tile = by["Faucet"], by["Cabinets"], by["Backsplash tile"]
    sl.update_item(st, fau["id"], allowance="350")
    sl.update_item(st, cab["id"], allowance="$12,000")
    sl.update_item(st, tile["id"], allowance="900", qty="45", unit="sf",
                   due="2026-12-01")
    pic = sl.picture(_png(tmp_path))
    raw = sl.picture_bytes({"picture": pic})
    assert raw[:2] == b"\xff\xd8" and len(pic) < 60000      # a small JPEG
    a = sl.add_option(st, fau["id"], "Delta Trinsic", "489", "Delta",
                      "9159", "delta.com/9159", picture=pic)
    assert a["link"] == "https://delta.com/9159"
    sl.add_option(st, fau["id"], "Moen Align", "312")
    t = sl.add_option(st, tile["id"], "Zellige 4x4", "24")
    o = sl.add_option(st, cab["id"], "Shaker white", "10500")
    with pytest.raises(sl.SelectionError, match="pick an option first"):
        sl.approve(st, fau["id"], "Pat Smith")
    sl.choose(st, fau["id"], a["id"])
    sl.choose(st, cab["id"], o["id"])
    sl.choose(st, tile["id"], t["id"])
    assert sl.difference(fau) == Decimal("139.00")
    assert sl.difference(tile) == Decimal("180.00")         # 24 x 45 - 900
    with pytest.raises(sl.SelectionError, match="hasn't approved"):
        sl.set_status(st, fau["id"], "Ordered")
    now = dt.datetime(2026, 12, 12, 9, 15)
    sl.approve(st, fau["id"], "Pat Smith", now)
    sl.approve(st, cab["id"], "Pat Smith", now)
    sl.set_status(st, fau["id"], "Ordered")
    s = sl.summary(st, JOB, dt.date(2026, 12, 12))
    assert (s["over"], s["under"], s["net"]) == \
        (Decimal("319.00"), Decimal("1500.00"), Decimal("-1181.00"))
    assert [i["category"] for i in s["late"]] == ["Backsplash tile"]
    assert [i["category"] for i in s["to_approve"]] == ["Backsplash tile"]
    assert "Late: Kitchen Backsplash tile" in sl.summary_text(
        st, JOB, dt.date(2026, 12, 12))
    # changing the pick takes the approval away
    sl.choose(st, fau["id"], fau["options"][1]["id"])
    assert fau["status"] == "Chosen" and not fau["approved_by"]
    # overages and credits, approved only
    lines = sl.estimate_lines(st, JOB)
    assert [Decimal(x["mat"]) for x in lines] == [Decimal("-1500")]
    assert "under the $12,000.00 allowance" in lines[0]["desc"]
    assert len(sl.estimate_lines(st, JOB, approved_only=False)) == 3


def test_client_sheet_csv_and_store(tmp_path):
    st, by = _job()
    fau = by["Faucet"]
    sl.update_item(st, fau["id"], allowance="350")
    a = sl.add_option(st, fau["id"], "=Delta", "489",
                      picture=sl.picture(_png(tmp_path)))
    sl.choose(st, fau["id"], a["id"])
    sl.approve(st, fau["id"], "Pat Smith")
    pdf = sl.client_pdf(st, JOB, str(tmp_path / "sheet.pdf"),
                        {"name": "Acme Builders"})
    doc = fitz.open(pdf)
    text = "".join(p.get_text() for p in doc)
    assert "Selections" in text and JOB in text and "Acme Builders" in text
    assert "Over allowance $139.00" in text and "Client" in text
    assert "Still to pick" in text
    assert doc[0].get_images()                               # the picture
    rows = list(csv.reader(open(sl.export_csv(
        st, JOB, str(tmp_path / "s.csv")), encoding="utf-8")))
    assert rows[0][:4] == ["Number", "Room", "Item", "Allowance"]
    faucet = next(r for r in rows if r[2] == "Faucet")
    assert faucet[6] == "'=Delta" and faucet[11] == "139.00"
    p = str(tmp_path / "sel.json")
    sl.save(st, p)
    again = sl.load(p)
    assert again["jobs"] == [JOB] and len(again["items"]) == 9


def test_window_on_the_desktop(qapp, tmp_path, monkeypatch):  # noqa: F811
    from app import estimate_lines as el
    from app import selections_ui as ui
    p = str(tmp_path / "sel.json")
    doc = fitz.open()
    doc.new_page()
    hits = []
    w = ui.SelectionsWindow(path=p, doc=doc, on_added=lambda: hits.append(1))
    assert "New Job" in w.sum.text()
    assert w.new_job_clicked("Lee Bath") == "Lee Bath"
    assert len(w.starter_clicked("Bathroom", "Primary Bath")) == 11
    assert w.table.rowCount() == 11

    def item(self):
        self.f["room"].setText("Primary Bath")
        self.f["category"].setText("Heated floor")
        self.f["allowance"].setText("800")
        self._save()
        return self.result() == 1 or not self.msg.text()
    monkeypatch.setattr(ui.ItemDialog, "exec", item)
    it = w.add_clicked()
    assert it["allowance"] == "800.00" and w.table.rowCount() == 12

    def opts(self):
        dlg_exec = ui.OptionDialog.exec
        ui.OptionDialog.exec = lambda d: (d.f["name"].setText("Nuheat"),
                                          d.f["price"].setText("1,050"),
                                          d.pick_picture(_png(tmp_path)),
                                          True)[-1]
        try:
            self.add_clicked()
        finally:
            ui.OptionDialog.exec = dlg_exec
        self.table.setCurrentCell(0, 0)
        self.pick_clicked()
        return True
    monkeypatch.setattr(ui.OptionsDialog, "exec", opts)
    w.table.setCurrentCell(11, 0)
    w.options_clicked()
    assert w.table.item(11, 4).text() == "Nuheat"
    assert w.table.item(11, 6).text() == "+$250.00"
    assert w.approve_clicked("Kim Lee")["status"] == "Approved"
    assert w.status_clicked("Installed")["status"] == "Installed"
    lines = w.estimate_clicked()
    assert len(lines) == 1 and hits == [1]
    assert any("Heated floor" in x["desc"] for x in el.read(doc))
    assert os.path.isfile(w.pdf_clicked(str(tmp_path / "c.pdf")))
    assert os.path.isfile(w.csv_clicked(str(tmp_path / "c.csv")))
    assert sl.load(p)["items"][-1]["approved_by"] == "Kim Lee"
    w.close()


def test_window_runs_on_the_web(tmp_path):
    code = f"""
import sys, os
sys.path.insert(0, {os.getcwd()!r})
from app import webqt
webqt.install(force=True)
from app import settings
settings.DIR = {str(tmp_path)!r}
from app import webapi
s = webapi.CALLS['dlg_open'](name='selections')
assert s['title'] == 'Client Selections', s['title']
labels = [r.get('text') or r.get('label') for r in s['rows']]
assert 'New Job…' in labels and 'Client Approved…' in labels, labels
print('ok')
"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, cwd=os.getcwd())
    assert r.returncode == 0, r.stderr[-2000:]
