"""Change Order Approvals Log (Dec 23): every step of every change -
raised, edited (with what changed), submitted, executed, rejected - with
when, who and the note typed (who signed it, the owner's email, why it was
turned down). Contract & Billing > Change Orders > Approvals Log, a second
sheet in the exported log, and a History block on the printed change.
The billing window is in the web build too. Made-up job."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import assemblies, money, settings, pdfcore           # noqa: E402
from test_gui import ANSWERS, win, qapp                        # noqa: E402,F401


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(assemblies, "LIBRARY_PATH", str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _job():
    d = fitz.open()
    d.new_page()
    money.set_info(d, 10, 10, project="Made-Up Clinic", owner="City", contractor="Acme")
    money.set_sov(d, [{"desc": "Sitework", "scheduled": 10000}])
    return d


def test_the_log(tmp_path):
    d = _job()
    a = money.new_change(d, "Extra door", amount=1200, days=1, by="Pat")
    b = money.new_change(d, "Owner upgrade", amount=800, by="Pat")
    money.update_change(d, a, amount=1450, days=2)
    money.submit(d, a, note="emailed to the owner's rep", by="Pat")
    money.execute(d, a, note="signed by J. Owner", by="Lee")
    money.reject(d, b, note="owner declined", by="Lee")
    rows = money.approvals_log(d)
    steps = [(r["change"], r["action"], r["note"]) for r in rows]
    assert ("CO-001", "edited: amount $1,200.00 -> $1,450.00, days 1 -> 2", "") in steps
    assert ("CO-001", "submitted as COR-001", "emailed to the owner's rep") in steps
    assert any(s[1].startswith("executed as CO-001") and s[2] == "signed by J. Owner" for s in steps)
    assert ("PCO-002", "rejected", "owner declined") in steps
    assert [r["who"] for r in rows if r["action"] == "rejected"] == ["Lee"]
    assert all("T" not in r["when"] for r in rows)
    assert [r["id"] for r in money.approvals_log(d, b)] == [b, b]
    # the exported log has the approvals sheet
    out = money.change_log_xlsx(d, str(tmp_path / "log.xlsx"))
    import openpyxl
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames == ["Change Orders", "Approvals Log"]
    log = [[c.value for c in r] for r in wb["Approvals Log"].iter_rows()]
    assert log[0] == ["When", "Who", "Change", "PCO", "Title", "Step", "Note"] and len(log) == 1 + len(rows)
    # the printed change carries its history
    pdf = money.change_pdf(d, a, str(tmp_path / "co.pdf"))
    with fitz.open(pdf) as p:
        text = p[0].get_text()
    assert "History" in text and "signed by J. Owner" in text and "emailed to the owner" in text


def test_in_the_billing_window(qapp, win, tmp_path, monkeypatch):
    path = str(tmp_path / "j.pdf")
    _job().save(path)
    win.open_path(path)
    v = win._view
    dlg = win.billing()
    money.new_change(v.doc, "Extra door", amount=500)
    dlg.refresh()
    dlg.cos.setCurrentCell(0, 0)
    ANSWERS["text"] = "  owner's email, Dec 22  "
    assert dlg._co_execute(amount=500)
    assert money.approvals_log(v.doc)[-1]["note"] == "owner's email, Dec 22"
    log = dlg._co_approvals(show=False)
    assert log.table.rowCount() == 2 and log.table.item(1, 5).text() == "owner's email, Dec 22"
    log.only.setChecked(True)
    assert log.table.rowCount() == 2
    log.close()
    # cancelling the note keeps the change as it was
    money.new_change(v.doc, "Paint", amount=90)
    dlg.refresh()
    dlg.cos.setCurrentCell(1, 0)
    from PySide6.QtWidgets import QInputDialog
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
    assert dlg._co_reject() is None
    assert money.changes(v.doc)[1]["stage"] == "pco"
    dlg.close()
