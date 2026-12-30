"""Buy lengths (gap 26, Dec 29): steel, pipe and conduit nested onto stock
lengths with the leftover, and mesh in whole sheets - the engine
(app/buylength.py), the rules kept with Buy Quantities, the desktop window's
new tabs and the same window on the web. Made-up drawings."""
import json
import os

import fitz
import pytest

from app import buylength, buyqty, webapi, webmarks


def test_cuts_nest_tightest_first():
    rule = buylength.stock_rule("20")
    res = buylength.best_nest([12, 8, 7, 6, 5, 2], rule)
    # 40 ft of cuts on 20 ft sticks: 12+8, 7+6+5+2 -> two sticks, no waste
    assert res["buy"] == 2 and res["sticks"] == 2
    assert sorted(map(sorted, res["plan"])) == [[2, 5, 6, 7], [8, 12]]
    assert res["leftover"] == pytest.approx(0)


def test_kerf_takes_its_share():
    res = buylength.best_nest([10, 10], buylength.stock_rule(20, kerf=0.01))
    assert res["buy"] == 2            # 10 + kerf + 10 is over 20


def test_long_runs_use_whole_sticks_and_lap():
    # 50 ft of #5 bar on 20 ft sticks with a 2.1 ft lap: 20, then 17.9
    # more per stick -> 37.9 on two whole sticks; the last 12.1 ft needs its
    # lap too, a 14.2 ft cut
    res = buylength.best_nest([50], buylength.stock_rule(20, lap=2.1))
    assert res["whole"] == 2 and res["plan"] == [[pytest.approx(14.2)]]
    assert res["buy"] == 3
    assert res["leftover"] == pytest.approx(5.8)


def test_several_stock_lengths_pick_the_least_bought():
    rule = buylength.stock_rule("20, 40")
    # 30 + 30 on 20s: 20 whole + 10 each, the two 10s on one stick: 60 ft
    res = buylength.best_nest([30, 30], rule)
    assert res["stock"] == 20 and res["buy"] == 3
    # a 39 ft run with a 5 ft lap: 3 x 20 (60 ft) or 1 x 40
    res = buylength.best_nest([39], buylength.stock_rule("20, 40", lap=5))
    assert res["stock"] == 40 and res["buy"] == 1
    # 40 ft either way (2 x 20 or 1 x 40): the fewer sticks win the tie
    res = buylength.best_nest([19, 19], rule)
    assert res["stock"] == 40 and res["buy"] == 1


def test_offcuts_worth_keeping_and_waste():
    rule = buylength.stock_rule(20, min_drop=3, waste=10)
    res = buylength.best_nest([15, 15, 18], rule)
    assert res["sticks"] == 3 and res["extra"] == 1 and res["buy"] == 4
    assert res["drops"] == [5, 5]                   # the 2 ft one is scrap
    assert res["scrap"] == pytest.approx(2)
    text = "\n".join(buylength.plan_text("Angle", "ft", res))
    assert "buy 4 x 20 ft" in text and "Keep: 5, 5" in text


def test_mesh_sheets_with_the_lap():
    rule = buylength.mesh_rule(8, 20, lap=0.5)
    assert rule["per"] == pytest.approx(7.5 * 19.5)
    assert buylength.mesh_sheets(1000, rule) == 7        # 1000 / 146.25
    assert buyqty.buy(1000, rule) == 7          # an older build agrees


@pytest.mark.parametrize("bad", [dict(stock=""), dict(stock="x"),
                                 dict(stock="20", lap=20),
                                 dict(stock="-5")])
def test_bad_rules_say_why(bad):
    with pytest.raises(buylength.LengthError):
        buylength.stock_rule(**bad)


def _job(tmp_path):
    # 3/4 EMT: runs of 12, 8 and 30 ft, one of them standing for 2 copies;
    # Slab: a 40 x 25 ft area (1000 sq ft)
    doc = fitz.open()
    doc.new_page(width=800, height=800)
    marks = [{"page": 0, "type": "length", "group": "EMT 3/4",
              "pts": [[100, 100], [220, 100]]},
             {"page": 0, "type": "length", "group": "EMT 3/4",
              "pts": [[100, 200], [180, 200]]},
             {"page": 0, "type": "length", "group": "EMT 3/4",
              "pts": [[100, 300], [400, 300]]},
             {"page": 0, "type": "area", "group": "Slab Mesh",
              "pts": [[100, 400], [500, 400], [500, 650], [100, 650]]}]
    doc.embfile_add(webmarks.EMBEDDED, json.dumps({
        "v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
        "marks": marks}).encode())
    p = str(tmp_path / "job.pdf")
    doc.save(p)
    return p


def test_the_estimate_says_sticks_and_sheets(tmp_path):
    job = _job(tmp_path)
    doc = fitz.open(job)
    buyqty.set_special(doc, "EMT 3/4", buylength.stock_rule(10), "stock")
    buyqty.set_special(doc, "Slab Mesh", buylength.mesh_rule(8, 20, 0.5),
                       "mesh")
    doc.saveIncr()
    doc.close()
    est = webapi.estimate(job)
    # 12 -> 10 whole + 2; 8; 30 -> 3 whole: 4 whole + (8 + 2) on one = 5
    assert est["buy"]["EMT 3/4"] == "5 x 10 ft sticks", est["buy"]
    assert est["buy"]["Slab Mesh"] == "7 sheets"


def test_a_blank_sheets_row_keeps_a_stock_rule(tmp_path):
    doc = fitz.open(_job(tmp_path))
    webapi.take_web(doc)
    buyqty.set_special(doc, "EMT 3/4", buylength.stock_rule(10), "stock")
    buyqty.set_rule(doc, "EMT 3/4", 0)
    assert buyqty.rules(doc)["EMT 3/4"]["mode"] == "stock"
    buyqty.set_special(doc, "EMT 3/4", None, "stock")
    assert "EMT 3/4" not in buyqty.rules(doc)


def test_the_desktop_window_tabs(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.buyqty_ui import BuyQuantitiesDialog
    doc = fitz.open(_job(tmp_path))
    webapi.take_web(doc)               # the marks as the desktop draws them
    d = BuyQuantitiesDialog(doc)
    assert d.tabs.count() == 3
    assert [k[0] for k in d.skeys] == ["EMT 3/4"]
    assert [k[0] for k in d.mkeys] == ["Slab Mesh"]
    d.stable.item(0, 3).setText("10")
    assert d.stable.item(0, 8).text() == "5 x 10 ft"
    assert "Stick 1:" in d.plan.toPlainText()
    d.mtable.item(0, 2).setText("8")
    d.mtable.item(0, 3).setText("20")
    d.mtable.item(0, 4).setText("0.5")
    assert d.mtable.item(0, 6).text() == "7 sheets"
    assert d.save()
    rs = buyqty.rules(doc)
    assert rs["EMT 3/4"]["stock"] == [10.0]
    assert rs["Slab Mesh"]["mode"] == "mesh"
    # opened again: both are on their tabs, not on the sheets tab
    d2 = BuyQuantitiesDialog(doc)
    assert d2.keys == [] and d2.stable.item(0, 3).text() == "10"


def test_the_web_window_nests_too(tmp_path):
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from test_webqt import _run
    job = _job(tmp_path)
    out = str(tmp_path / "out.pdf")
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
o = {}
s = call("dlg_open", name="buyqty", path=%r)
tabs = [r for r in s["rows"] if r["kind"] == "tabs"][0]
o["tabs"] = tabs["options"]
s = call("dlg_set", id=tabs["id"], value=1)
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["heads"] = t["heads"]
s = call("dlg_set", id=t["id"], value={"r": 0, "c": 3, "text": "10"})
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["buy"] = t["rows"][0][8]["text"]
btn = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Save"]
s = call("dlg_set", id=btn[0]["id"], value=True)
o["closed"] = s.get("closed")
call("dlg_save", path=%r, out=%r)
from app import buyqty
import fitz
o["rule"] = buyqty.rules(fitz.open(%r)).get("EMT 3/4")
print(json.dumps(o))
""" % (job, job, out, out), tmp_path)
    assert got["tabs"] == ["Sheets, Boxes, Rolls",
                           "Stock Lengths (Steel, Pipe, Conduit)",
                           "Mesh Sheets"], got
    assert got["heads"][3] == "Stock length" and got["buy"] == "5 x 10 ft"
    assert got["closed"] and got["rule"]["mode"] == "stock", got


def test_the_web_build_carries_it():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt"),
                encoding="utf-8").read().split()
    assert "app.buylength" in mods
