"""Bid day on the Civil tab (Dec 12, Jon: "build it all" after the Civil Estimating
comparison): pay item unbalancing inside guardrails, what-if margins,
quotes compared by vendor with plugs, the e-bid price file, and the crew
estimate out to and back from a CivilBid-style workbook. The same window
runs on the web through app/webqt.py."""
import csv
import json
import os
from decimal import Decimal

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import bidday, heavy, settings          # noqa: E402

D = Decimal


@pytest.fixture(autouse=True)
def _cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {"author": "Pat Morgan"})
    os.makedirs(settings.DIR, exist_ok=True)


def _job():
    job = heavy.blank()
    job["pay_items"] = [
        {"no": "1", "desc": "Mobilization", "unit": "LS", "owner_qty": "1",
         "weight": "1"},
        {"no": "2", "desc": "8 in PVC sewer", "unit": "LF",
         "owner_qty": "1000", "weight": "1", "ee_price": "40"},
        {"no": "3", "desc": "Rock excavation", "unit": "CY",
         "owner_qty": "200", "weight": "1"},
        {"no": "4", "desc": "Seeding", "unit": "SY", "owner_qty": "5000",
         "weight": "1"}]
    heavy.add_activity(job, "Mob", qty=1, unit="LS", sub=20000, pay_item="1")
    heavy.add_activity(job, "Pipe", qty=1000, unit="LF", sub=30000,
                       pay_item="2")
    # your takeoff says rock overruns (400 vs 200) and seed underruns
    heavy.add_activity(job, "Rock", qty=400, unit="CY", sub=20000,
                       pay_item="3")
    heavy.add_activity(job, "Seed", qty=3000, unit="SY", sub=6000,
                       pay_item="4")
    return job


def test_balanced_until_asked_and_export_unchanged(tmp_path):
    lib, job = heavy.library(), _job()
    u = bidday.unbalance(job, lib)
    s = heavy.spread(job, lib)
    assert [r["unit_price"] for r in u["items"]] == \
        [i["unit_price"] for i in s["items"]]
    assert u["bid"] == u["balanced_bid"] == s["bid"] and u["gain"] == 0
    assert not bidday.active(job)


def test_quantity_bet_keeps_the_total_inside_the_guardrails():
    lib, job = heavy.library(), _job()
    got = bidday.suggest(job, lib, 10)
    assert got == {"3": D(10), "4": D(-10)}
    u = bidday.unbalance(job, lib)
    by = {r["no"]: r for r in u["items"]}
    assert u["bid"] == u["balanced_bid"]                 # total held
    assert by["3"]["unit_price"] == by["3"]["balanced"] * D("1.1")
    # seeding can't go below its direct cost ($1.20/SY): held there
    assert by["4"]["unit_price"] == D("1.20")
    assert "held by the guardrail" in by["4"]["flags"]
    # the untouched items took up the difference
    assert by["1"]["unit_price"] < by["1"]["balanced"]
    # rock overruns, so the bet pays if the takeoff is right
    assert u["gain"] > 0
    assert bidday.active(job)


def test_lock_plug_engineers_estimate_and_impossible_targets():
    lib, job = heavy.library(), _job()
    bidday.set_item(job, "2", lock="35")
    u = bidday.unbalance(job, lib)
    by = {r["no"]: r for r in u["items"]}
    assert by["2"]["unit_price"] == D("35.00") and not by["2"]["flags"]
    assert u["bid"] == u["balanced_bid"] and not u["notes"]
    # far over the engineer's estimate, and more than the others can give
    bidday.set_item(job, "2", lock="55")
    u = bidday.unbalance(job, lib)
    by = {r["no"]: r for r in u["items"]}
    assert by["2"]["unit_price"] == D("55.00")
    assert any("engineer" in f for f in by["2"]["flags"])
    assert by["2"]["ee_diff_pct"] == D("37.5")
    assert "locked outside the guardrails" in by["2"]["flags"]
    assert u["bid"] > u["balanced_bid"] and "can't hold" in u["notes"][0]
    bidday.set_item(job, "2", lock="")
    job["bidday"]["plug"] = "-1500"
    u = bidday.unbalance(job, lib)
    assert u["bid"] == u["balanced_bid"] - 1500 and not u["notes"]
    # every item pinned at its cost floor: a cut can't be absorbed
    job["bidday"]["guard"]["max_down_pct"] = "0"
    job["bidday"]["plug"] = "-50000"
    u = bidday.unbalance(job, lib)
    assert u["bid"] == u["balanced_bid"] and u["left_over"] == -50000
    assert "can't hold the total" in u["notes"][0]
    bidday.reset(job)
    assert not bidday.active(job)


def test_what_if_matches_the_estimate_and_finds_the_winning_markup():
    lib, job = heavy.library(), _job()
    job["settings"]["bond_pct"] = 1
    w = bidday.what_if(job, lib, markups=[job["settings"]["markup_pct"]])
    assert w["rows"][0]["bid"] == heavy.totals(job, lib)["total"]
    w = bidday.what_if(job, lib, markups=[0, 10], production_pct=25,
                       material_pct=5, competitor="80000")
    assert w["rows"][0]["bid"] == w["break_even"]["bid"]
    assert w["rows"][1]["vs_competitor"] == D(80000) - w["rows"][1]["bid"]
    m = w["max_markup_to_win"]
    best = bidday.what_if(job, lib, markups=[m, m + D("0.2")],
                          competitor="80000")["rows"]
    assert best[0]["bid"] <= 80000 < best[1]["bid"]


def test_vendor_comparison_plugs_missing_scope(tmp_path):
    job = _job()
    pipe, rock = job["activities"][1], job["activities"][2]
    heavy.add_quote(pipe, "Ferguson", 28, "material")
    heavy.add_quote(pipe, "Core & Main", 27, "material")
    heavy.add_quote(rock, "Ferguson", 20, "material",
                    valid_until="2020-01-01")
    c = bidday.compare_vendors(job, today="2026-12-12")
    assert c["vendors"] == ["Ferguson", "Core & Main"]
    r_rock = [r for r in c["rows"] if r["activity"] == "Rock"][0]
    plug = r_rock["cells"]["Core & Main"]
    assert plug["plug"] and plug["amount"] == D("8000.00")
    assert r_rock["cells"]["Ferguson"]["expired"]
    assert c["totals"]["Core & Main"]["plugged"] == D("35000.00")
    assert c["best_vendor"]["material"] == "Core & Main"
    assert c["expired_in_use"]["material"] == 1      # Ferguson's rock
    assert c["best_mix"]["material"] == D("35000.00")
    assert bidday.use_vendor(job, "Ferguson") == 1
    assert [q for q in pipe["quotes"] if q["use"]][0]["vendor"] == "Ferguson"
    out = bidday.export_comparison(job, str(tmp_path / "q.csv"),
                                   today="2026-12-12")
    rows = list(csv.reader(open(out)))
    assert rows[0][:5] == ["Activity", "Pay item", "Kind", "Ferguson",
                           "Core & Main"]
    assert "(plug)" in rows[2][4]
    # quotes from a spreadsheet
    p = tmp_path / "quotes.csv"
    p.write_text("Vendor,Activity,Price,Per,Kind,Valid until\n"
                 "Hanson,Rock,19000,LS,sub,2027-01-31\n"
                 "Nobody,Nothing,5,unit,material,\n")
    r = bidday.add_quotes(job, bidday.read_quotes(str(p)))
    assert r["added"] == 1 and len(r["missed"]) == 1
    q = rock["quotes"][-1]
    assert q["kind"] == "sub" and q["per"] == "LS" and q["use"]


def test_ebid_price_file_and_owner_schedule_lines(tmp_path):
    lib = heavy.library()
    sched = tmp_path / "items.csv"
    sched.write_text("Line,Item,Description,Unit,Quantity,Engineer's "
                     "Estimate\n0010,201-01,Mobilization,LS,1,25000\n"
                     "0020,601-08,8 in PVC sewer,LF,1000,40\n")
    job = heavy.blank()
    job["pay_items"] = heavy.read_pay_items(str(sched))
    assert job["pay_items"][0]["line"] == "0010"
    assert job["pay_items"][1]["no"] == "601-08"
    assert job["pay_items"][1]["ee_price"] == "40"
    heavy.add_activity(job, "Mob", qty=1, unit="LS", sub=20000,
                       pay_item="201-01")
    heavy.add_activity(job, "Pipe", qty=1000, unit="LF", sub=30000,
                       pay_item="601-08")
    bidday.set_item(job, "201-01", adjust_pct=20)
    r = bidday.export_ebid(job, lib, str(tmp_path / "e.csv"))
    rows = list(csv.reader(open(r["path"])))
    assert rows[0] == ["Line", "Item", "Description", "Unit", "Quantity",
                       "Unit Price", "Amount"]
    assert rows[1][:2] == ["0010", "201-01"] and not r["problems"]
    assert D(rows[-1][-1]) == r["bid"] == bidday.unbalance(job, lib)["bid"]
    # the priced bid schedule follows the bid-day prices too
    x = heavy.export_schedule(job, lib, str(tmp_path / "s.csv"))
    srows = list(csv.reader(open(x)))
    assert D(srows[1][4]) == D(rows[1][5])
    xl = bidday.export_ebid(job, lib, str(tmp_path / "e.xlsx"))
    import openpyxl
    assert openpyxl.load_workbook(xl["path"]).worksheets[0]["B2"].value == \
        "201-01"


def test_civilbid_estimate_round_trip(tmp_path):
    lib, job = heavy.library(), _job()
    crew = next(iter(lib["crews"]))
    a = heavy.add_activity(job, "Lay pipe", qty=1000, unit="LF", crew=crew,
                           rate=40, code="0210", pay_item="2")
    path = bidday.export_estimate(job, lib, str(tmp_path / "hb.xlsx"))
    import openpyxl
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Biditems", "Activities", "Resources",
                             "Indirects"]
    acts = list(wb["Activities"].iter_rows(values_only=True))
    lay = [r for r in acts if r[2] == "Lay pipe"][0]
    assert lay[1] == "0210" and lay[5] == crew and lay[8] == 25.0
    got = bidday.import_estimate(path)
    new = got["job"]
    assert got["pay_items"] == 4 and got["activities"] == 5
    assert [p["no"] for p in new["pay_items"]] == ["1", "2", "3", "4"]
    back = [x for x in new["activities"] if x["name"] == "Lay pipe"][0]
    assert back["crew"] == crew and D(back["rate"]) == 40 and \
        back["pay_item"] == "2" and back["per"] == "hour"
    assert heavy.activity_cost(back, lib, new)["hours"] == \
        heavy.activity_cost(a, lib, job)["hours"]
    with pytest.raises(heavy.HeavyError):
        bad = tmp_path / "bad.csv"
        bad.write_text("a,b\n1,2\n")
        bidday.import_estimate(str(bad))


def test_bid_day_and_quote_compare_tabs(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QWidget
    from app import heavy_ui
    QApplication.instance() or QApplication([])

    def no_popup(*a, **k):
        raise AssertionError(f"unexpected message box: {a[1:3]}")
    for n in ("warning", "information", "question"):
        monkeypatch.setattr(heavy_ui.QMessageBox, n, no_popup)
    doc = fitz.open()
    doc.new_page()
    heavy.write(doc, _job())

    class View:
        def __init__(self):
            self.doc, self.dirty = doc, 0

        def mark_dirty(self):
            self.dirty += 1

    class Win:
        _view = View()
    holder = QWidget()
    dlg = heavy_ui.HeavyDialog(holder, 13)
    dlg.win = Win()
    dlg._doc = doc
    dlg.job = heavy.read(doc)
    dlg.refresh()
    assert heavy_ui.TABS[13] == "Bid Day" and dlg.bd.rowCount() == 4
    # type +10% on rock: the total holds
    dlg.bd.item(2, 7).setText("10")
    u = bidday.unbalance(heavy.read(doc), dlg.lib)
    assert u["bid"] == u["balanced_bid"]
    assert {r["no"]: r for r in u["items"]}["3"]["change_pct"] == D("10.0")
    dlg.bd.item(2, 7).setText("ten")              # a typo isn't saved
    assert "Can't read" in dlg.problems.text()
    assert dlg.bd_suggest(10) == {"3": D(10), "4": D(-10)}
    dlg.bd_plug.setValue(-1000)
    dlg._guard_changed()
    assert heavy.read(doc)["bidday"]["plug"] == "-1000.00"
    dlg.wi_comp.setText("80000")
    dlg._comp_changed()
    assert "most markup that beats" in dlg.wi_note.text()
    r = dlg.export_ebid(str(tmp_path / "e.csv"))
    assert r["lines"] == 4 and "the e-bid portal" in dlg.bd_note.text()
    assert dlg.export_civilbid(str(tmp_path / "hb.xlsx"))
    dlg.bd_reset()
    assert not bidday.active(dlg.job)
    # quotes by vendor
    heavy.add_quote(dlg.job["activities"][1], "Ferguson", 28)
    heavy.add_quote(dlg.job["activities"][1], "Core & Main", 27)
    dlg.save()
    dlg.refresh()
    assert dlg.qc.columnCount() == 7 and dlg.qc.rowCount() == 2
    assert "best single vendor Core & Main" in dlg.qc_note.text()
    assert dlg.qc_use_vendor("Ferguson") == 1
    assert dlg.export_comparison(str(tmp_path / "q.xlsx"))


def test_bid_day_on_the_web(tmp_path):
    """The web (computer, iPad, iPhone, Android) runs the same window:
    open it on Bid Day, type an adjustment and the plug, export the
    e-bid file as a download."""
    from test_webqt import _run
    p = tmp_path / "job.pdf"
    d = fitz.open()
    d.new_page()
    heavy.write(d, _job())
    d.save(str(p))
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
s = call("dlg_open", name="heavy", path=%r, tab=13)
out["ok"] = s["ok"]
tabs = [r for r in s["rows"] if r["kind"] == "tabs"]
out["tab"] = tabs[0]["value"] if tabs else None
tables = [r for r in s["rows"] if r["kind"] == "table"]
out["heads"] = tables[0]["heads"][:8] if tables else []
t = tables[0]
s = call("dlg_set", id=t["id"], value={"r": 2, "c": 7, "text": "10"})
plug = [r for r in s["rows"] if r["kind"] == "number" and "plug" in r["label"].lower()]
s = call("dlg_set", id=plug[0]["id"], value=-1000)
btn = [r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith("Export E-Bid")]
s = call("dlg_set", id=btn[0]["id"], value=True)
out["downloads"] = [x["name"] for x in s.get("downloads") or []]
out["changed"] = s.get("changed")
call("dlg_save", path=%r, out=%r)
from app import heavy
import fitz
j = heavy.read(fitz.open(%r))
out["saved"] = [j["bidday"]["items"]["3"]["adjust_pct"], j["bidday"]["plug"]]
print(json.dumps(out))
""" % (str(p), str(p), str(tmp_path / "out.pdf"), str(tmp_path / "out.pdf")),
        tmp_path)
    assert got["ok"] and got["tab"] == 13, got
    assert got["heads"][:2] == ["Item", "Description"], got
    assert got["saved"] == ["10", "-1000.00"], got
    assert any(n.lower().endswith(".csv") for n in got["downloads"]), got
