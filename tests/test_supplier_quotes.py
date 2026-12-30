"""Supplier Quote Requests (gap 27, Dec 29): materials grouped by what each
supplier sells, at least three suppliers a package, and the request files
(PDF, Excel price sheet, unsent email drafts) - nothing sent. The engine
(app/estimating/rfq.py), the desktop window and the same window on the
web. Made-up drawings and suppliers."""
import email
import io
import json
import os
import zipfile
from decimal import Decimal

import fitz
import pytest

from app import buylength, buyqty, estimate, settings, webapi, webmarks
from app.estimating import rfq


@pytest.fixture(autouse=True)
def _own_settings(tmp_path, monkeypatch):
    store = {}
    monkeypatch.setattr(settings, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(settings, "set", lambda k, v: store.__setitem__(k, v))
    return store


def _job(tmp_path):
    doc = fitz.open()
    doc.new_page(width=800, height=800)
    marks = [{"page": 0, "type": "length", "group": "EMT 3/4",
              "pts": [[100, 100], [300, 100]]},
             {"page": 0, "type": "area", "group": "GWB 5/8 Type X",
              "pts": [[100, 200], [400, 200], [400, 500], [100, 500]]},
             {"page": 0, "type": "count", "group": "Duplex receptacle",
              "pts": [[600, 600]]},
             {"page": 0, "type": "length", "group": "2x6 stud wall",
              "pts": [[100, 600], [300, 600]]}]
    doc.embfile_add(webmarks.EMBEDDED, json.dumps({
        "v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
        "marks": marks}).encode())
    p = str(tmp_path / "job.pdf")
    doc.save(p)
    return p


def _doc(tmp_path):
    doc = fitz.open(_job(tmp_path))
    webapi.take_web(doc)
    # the drywall is priced as Material; the rest are not priced yet
    estimate.set_price(doc, "GWB 5/8 Type X", "area", "sq ft",
                       unit_cost=0.62, cost_type="Material")
    return doc


SUPS = [{"company": "Sparky Supply", "email": "q@sparky.test",
         "sells": "Electrical"},
        {"company": "Volt Wholesale", "email": "bids@volt.test",
         "sells": "elec"},
        {"company": "Board & Batten", "email": "desk@bb.test",
         "sells": "Drywall, Lumber"},
        {"company": "Everything Co", "email": "", "phone": "555-0100",
         "sells": "All"}]


def test_items_go_to_packages(tmp_path):
    doc = _doc(tmp_path)
    rows = {r["desc"]: r for r in rfq.items(doc)}
    assert rows["EMT 3/4"]["package"] == "Electrical"
    assert rows["Duplex receptacle"]["package"] == "Electrical"
    assert rows["GWB 5/8 Type X"]["package"] == "Drywall and ceilings"
    assert rows["GWB 5/8 Type X"]["priced"] is True
    assert rows["2x6 stud wall"]["package"] == "Lumber and framing"
    assert rows["EMT 3/4"]["priced"] is False
    assert rows["GWB 5/8 Type X"]["qty"] == Decimal("900")


def test_buy_quantities_ride_along(tmp_path):
    doc = _doc(tmp_path)
    buyqty.set_rule(doc, "GWB 5/8 Type X", 32, "sheets", 10)
    buyqty.set_special(doc, "EMT 3/4", buylength.stock_rule(10), "stock")
    rows = {r["desc"]: r for r in rfq.items(doc)}
    assert rows["GWB 5/8 Type X"]["buy"] == "31 sheets"
    assert rows["EMT 3/4"]["buy"] == "2 x 10 ft sticks"


def test_three_suppliers_a_package(tmp_path):
    doc = _doc(tmp_path)
    data = rfq.read(doc)
    data["suppliers"] = [rfq.clean_supplier(s) for s in SUPS]
    assert data["suppliers"][1]["sells"] == ["Electrical"]
    pk = {p["name"]: p for p in rfq.packages(doc, data)}
    assert [s["company"] for s in pk["Electrical"]["suppliers"]] == \
        ["Sparky Supply", "Volt Wholesale", "Everything Co"]
    assert pk["Electrical"]["short"] == 0
    assert pk["Drywall and ceilings"]["short"] == 1
    text = "\n".join(rfq.summary(pk.values()))
    assert "Drywall and ceilings: 1 item, 2 suppliers - add 1 more" in text


def test_move_an_item_and_leave_one_out(tmp_path):
    doc = _doc(tmp_path)
    data = rfq.read(doc)
    rows = {r["desc"]: r for r in rfq.items(doc, data)}
    rfq.move(data, rows["2x6 stud wall"]["key"], rfq.LEAVE_OUT)
    rfq.move(data, rows["Duplex receptacle"]["key"], "Other materials")
    rfq.write(doc, data)
    data = rfq.read(doc)
    names = [p["name"] for p in rfq.packages(doc, data)]
    assert "Lumber and framing" not in names and "Other materials" in names


def test_request_files_and_nothing_sent(tmp_path, monkeypatch):
    import smtplib
    monkeypatch.setattr(smtplib, "SMTP", None)        # nothing may send
    doc = _doc(tmp_path)
    data = rfq.read(doc)
    data["suppliers"] = [rfq.clean_supplier(s) for s in SUPS]
    data["details"] = {"due": "Friday 2 PM", "deliver_to": "12 Main St",
                       "needed_by": "", "note": ""}
    blob, prepared = rfq.make_zip(doc, data)
    z = zipfile.ZipFile(io.BytesIO(blob))
    names = z.namelist()
    assert "Electrical/Electrical - Quote Request.pdf" in names
    assert "Electrical/Electrical - Price Sheet.xlsx" in names
    assert "Electrical/Email to Volt Wholesale.eml" in names
    assert "Nothing has been sent" in z.read("README.txt").decode()
    pdf = fitz.open("pdf", z.read("Electrical/Electrical - Quote Request.pdf"))
    words = pdf[0].get_text()
    assert "Request for Quotation - Electrical" in words
    assert "EMT 3/4" in words and "Quote due: Friday 2 PM" in words
    m = email.message_from_bytes(z.read("Electrical/Email to Volt "
                                        "Wholesale.eml"))
    assert m["X-Unsent"] == "1" and m["To"] == "bids@volt.test"
    assert len([p for p in m.walk() if p.get_filename()]) == 2
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(
        z.read("Electrical/Electrical - Price Sheet.xlsx"))).active
    col_b = [c.value for c in ws["B"]]
    assert "EMT 3/4" in col_b and "Duplex receptacle" in col_b
    assert ("Electrical", "Everything Co") in prepared
    req = data["requests"][rfq.req_key("Electrical", data["suppliers"][0])]
    assert req["status"] == "Prepared"


def test_status_and_low_quote(tmp_path):
    doc = _doc(tmp_path)
    data = rfq.read(doc)
    data["suppliers"] = [rfq.clean_supplier(s) for s in SUPS]
    s0, s1 = data["suppliers"][:2]
    rfq.set_request(data, "Electrical", s0, status="sent")
    rfq.set_request(data, "Electrical", s0, amount="4,250")
    rfq.set_request(data, "Electrical", s1, amount="$3,980.50")
    with pytest.raises(rfq.RfqError):
        rfq.set_request(data, "Electrical", s1, status="maybe")
    with pytest.raises(rfq.RfqError):
        rfq.set_request(data, "Electrical", s1, amount="lots")
    pk = {p["name"]: p for p in rfq.packages(doc, data)}
    assert pk["Electrical"]["low"] == ("Volt Wholesale", Decimal("3980.50"))


def test_suppliers_remembered_for_the_next_job(tmp_path):
    doc = _doc(tmp_path)
    data = rfq.read(doc)
    data["suppliers"] = [rfq.clean_supplier(s) for s in SUPS]
    rfq.write(doc, data)
    fresh = fitz.open()
    fresh.new_page()
    assert [s["company"] for s in rfq.read(fresh)["suppliers"]][:2] == \
        ["Sparky Supply", "Volt Wholesale"]


def test_from_the_company_directory():
    got = rfq.from_directory([
        {"company": "Wire World", "type": "Supplier", "division": "26",
         "email": "a@w.test"},
        {"company": "Framers Inc", "type": "Subcontractor", "division": "06"},
        {"company": "Lumber Yard", "type": "", "trade": "Lumber"}])
    assert [(s["company"], s["sells"]) for s in got] == [
        ("Wire World", ["Electrical"]),
        ("Lumber Yard", ["Lumber and framing"])]


def test_the_desktop_window(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.estimating.rfq_ui import SupplierQuotesDialog
    doc = _doc(tmp_path)
    d = SupplierQuotesDialog(doc)
    assert d.tabs.count() == 3
    assert d.itable.rowCount() == 4
    d.add_supplier()
    d.stable.item(0, 0).setText("Sparky Supply")
    d.stable.item(0, 4).setText("electrical")
    assert rfq.read(doc)["suppliers"][0]["sells"] == ["Electrical"]
    assert d.rtable.rowCount() == 1
    d.rtable.item(0, 4).setText("1200")
    req = list(rfq.read(doc)["requests"].values())[0]
    assert req == {"status": "Quoted", "amount": "1200.00",
                   "date": req["date"]}
    assert "low quote Sparky Supply $1,200.00" in d.sumlab.text()


def test_the_web_window(tmp_path):
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from test_webqt import _run
    job = _job(tmp_path)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
o = {}
s = call("dlg_open", name="rfq", path=%r)
o["title"] = s["title"]
tabs = [r for r in s["rows"] if r["kind"] == "tabs"][0]
o["tabs"] = tabs["options"]
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["first"] = [c["text"] for c in t["rows"][0]][:2]
s = call("dlg_set", id=tabs["id"], value=1)
b = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Add Supplier"][0]
s = call("dlg_set", id=b["id"], value=True)
t = [r for r in s["rows"] if r["kind"] == "table"][0]
s = call("dlg_set", id=t["id"], value={"r": 0, "c": 4, "text": "Electrical"})
tabs = [r for r in s["rows"] if r["kind"] == "tabs"][0]
s = call("dlg_set", id=tabs["id"], value=2)
b = [r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith("Make Quote")][0]
s = call("dlg_set", id=b["id"], value=True)
o["saves"] = s.get("saves") or s.get("files") or []
print(json.dumps(o))
""" % (job,), tmp_path)
    assert got["title"] == "Supplier Quote Requests", got
    assert got["tabs"] == ["Packages", "Suppliers", "Requests"], got
    assert got["first"][0] == "Electrical", got


def test_the_web_build_carries_it():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt"),
                encoding="utf-8").read().split()
    assert {"app.estimating.rfq", "app.estimating.rfq_ui"} <= set(mods)
    js = open(os.path.join(root, "web_app", "web-estimate.js"),
              encoding="utf-8").read()
    assert "<option value='rfq'>Supplier Quote Requests" in js
