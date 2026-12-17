"""Customer Campaigns (Dec 12): past customers from the work orders, a message filled in for each,
sent one email each and never twice, postcards and a CSV."""
import csv
import datetime as dt
import os

import pytest

from test_gui import qapp  # noqa: F401

from app.service import campaigns as C

TODAY = dt.date(2026, 12, 12)
COMP = {"name": "Acme Heating", "phone": "330-555-0100",
        "address": "9 Main St, Akron OH"}


def orders():
    from app.service import workorder
    o = workorder.blank()
    o.update(_orders())
    return o


def _orders():
    return {"orders": [
        {"customer": "Dana Smith", "site": "12 Oak St",
         "address": "12 Oak St, Akron, OH 44301", "complaint": "Furnace no heat",
         "opened": "2025-10-02", "closed": "2025-10-03",
         "email": "dana@example.com"},
        {"customer": "dana  smith", "site": "12 Oak St",
         "address": "12 Oak St, Akron, OH 44301", "complaint": "AC tune-up",
         "opened": "2026-05-01", "closed": "2026-05-01"},
        {"customer": "Lakeview HOA", "site": "Clubhouse",
         "address": "1 Lake Rd, Kent, OH", "complaint": "Water heater leaking",
         "opened": "2024-01-10", "closed": "2024-01-12"},
        {"customer": "Smith, Pat", "site": "4 Elm", "address": "",
         "complaint": "Water heater pilot out", "opened": "2026-11-20",
         "email": "pat@example.com"},
    ], "invoices": [{"customer": "Dana Smith", "total": "250.00"},
                    {"customer": "DANA SMITH", "total": "89.50"}]}


def test_audience_one_row_per_customer_with_history():
    ppl = C.audience(orders(), C.blank(), TODAY)
    assert [p["customer"] for p in ppl] == ["Smith, Pat", "Dana Smith",
                                            "Lakeview HOA"]
    dana = ppl[1]
    assert dana["jobs"] == 2 and dana["spent"] == "339.50"
    assert dana["last_date"] == "2026-05-01" and dana["last_job"] == "AC tune-up"
    assert dana["email"] == "dana@example.com"     # from the older ticket
    assert dana["months"] == 7 and dana["first_name"] == "Dana"
    assert ppl[0]["first_name"] == "Pat"
    assert ppl[2]["first_name"] == "Lakeview HOA"


def test_filters():
    o, st = orders(), C.blank()
    assert [p["customer"] for p in C.audience(o, st, TODAY, min_months=12)] \
        == ["Lakeview HOA"]
    assert len(C.audience(o, st, TODAY, max_months=6)) == 1
    assert {p["customer"] for p in C.audience(o, st, TODAY,
                                               job_text="Water Heater")} == \
        {"Smith, Pat", "Lakeview HOA"}
    assert len(C.audience(o, st, TODAY, need="email")) == 2
    assert len(C.audience(o, st, TODAY, need="mail")) == 2


def test_contacts_and_unsubscribe():
    st = C.blank()
    C.set_contact(st, "Lakeview HOA", email="board@lakeview.org")
    with pytest.raises(C.CampaignError):
        C.set_contact(st, "Lakeview HOA", email="not an email")
    assert len(C.audience(orders(), st, TODAY, need="email")) == 3
    C.unsubscribe(st, "PAT@example.com")
    ppl = C.audience(orders(), st, TODAY)
    assert next(p for p in ppl if p["customer"] == "Smith, Pat")["unsubscribed"]
    assert len(C.audience(orders(), st, TODAY, need="email")) == 2


def test_message_fill_send_once_and_mailto():
    st = C.blank()
    c = C.from_template(st, "tune_up")
    ppl = C.audience(orders(), st, TODAY)
    s, b = C.message(c, ppl[1], COMP)
    assert s == "Time for your tune-up - Acme Heating"
    assert "7 months since Acme Heating last looked after 12 Oak St" in b
    assert "330-555-0100" in b and "reply STOP" in b
    sent = []
    assert C.send_all(c, ppl, COMP, sender=lambda *a: sent.append(a)) == 2
    assert {t for t, _s, _b in sent} == {"dana@example.com", "pat@example.com"}
    assert C.send_all(c, ppl, COMP, sender=lambda *a: sent.append(a)) == 0
    url = C.mailto(c, ppl[1], COMP)
    assert url.startswith("mailto:dana@example.com?subject=Time%20for%20your")
    assert "%0D%0A" in url and " " not in url
    with pytest.raises(C.CampaignError):
        C.new(st, "Bad", "Hi {nickname}", "x")


def test_postcards_and_csv(tmp_path):
    import fitz
    st = C.blank()
    c = C.from_template(st, "miss_you")
    ppl = C.audience(orders(), st, TODAY)
    pdf = str(tmp_path / "cards.pdf")
    assert C.postcards_pdf(c, ppl, pdf, COMP) == 2       # Pat has no address
    d = fitz.open(pdf)
    assert d.page_count == 1
    text = d[0].get_text()
    assert "Akron, OH 44301" in text and "Lakeview HOA" in text
    assert "STOP" not in text and "Acme Heating" in text
    out = str(tmp_path / "list.csv")
    C.export_csv(ppl, out, c, COMP)
    rows = list(csv.reader(open(out, encoding="utf-8")))
    assert rows[0][:3] == ["Customer", "First name", "Email"]
    assert len(rows) == 4 and rows[2][-2].startswith("It's been a while")


def test_window_desktop(qapp, tmp_path, monkeypatch):
    from app.service import campaigns_ui, workorder
    from app import mail
    op = str(tmp_path / "orders.json")
    workorder.save(orders(), op)
    w = campaigns_ui.CampaignsWindow(path=str(tmp_path / "c.json"),
                                     orders_path=op, today=TODAY, comp=COMP)
    assert w.table.rowCount() == 3, w.msg.text()
    w.kind.setCurrentIndex(0)
    w.new_clicked()
    assert w.pick.count() == 1 and "tune-up" in w.subject.text()
    monkeypatch.setattr(mail, "OUTBOX", [])
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.Yes))
    w.send_clicked()
    assert len(mail.OUTBOX) == 2, w.msg.text()
    assert "Emailed 2" in w.msg.text()
    w.send_clicked()
    assert len(mail.OUTBOX) == 2 and "Everyone shown" in w.msg.text()
    saved = C.load(str(tmp_path / "c.json"))
    assert len(saved["campaigns"][0]["sent"]) == 2
    w.close()


def test_window_on_the_web_opens_the_mail_app(tmp_path):
    """In the browser the window's Email Next opens a mailto: link, which
    the page opens in the device's own mail app."""
    import subprocess
    import sys
    code = f"""
import sys, datetime as dt
sys.path.insert(0, {os.getcwd()!r}); sys.path.insert(0, {os.path.join(os.getcwd(), 'tests')!r})
from app import webqt
webqt.install(force=True)
from app.service import campaigns_ui, workorder
from tests.test_campaigns_dec12 import orders, TODAY, COMP
workorder.save(orders(), {str(tmp_path / 'o.json')!r})
w = campaigns_ui.CampaignsWindow(path={str(tmp_path / 'c.json')!r},
                                 orders_path={str(tmp_path / 'o.json')!r},
                                 today=TODAY, comp=COMP)
assert w.web
w.new_clicked()
w.next_clicked()
assert len(webqt.LINKS) == 1 and webqt.LINKS[0].startswith('mailto:'), (webqt.LINKS, w.msg.text())
print('ok', w.msg.text())
"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, cwd=os.getcwd())
    assert r.returncode == 0, r.stderr[-2000:]
    assert "is open in your mail app" in r.stdout


def test_no_service_window_defines_done():
    """webqt keeps a dialog's Close/OK in `_done`: a window with a method
    of that name looked closed on the web the moment it opened (Reminders
    & Reviews, Dec 12)."""
    import ast
    import glob
    bad = []
    for p in glob.glob(os.path.join(os.path.dirname(__file__), "..", "app",
                                    "service", "*_ui.py")):
        for node in ast.walk(ast.parse(open(p, encoding="utf-8").read())):
            if isinstance(node, ast.FunctionDef) and node.name == "_done":
                bad.append(os.path.basename(p))
    assert not bad, bad
