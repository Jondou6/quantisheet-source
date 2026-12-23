"""Buy Quantities on phones, tablets and the web (Dec 22): the desktop's
Takeoff > Buy Quantities window (app/buyqty_ui.py) run through webqt from
the Estimate window's More tools, the rules kept in the job, and the web
Estimate showing what to order under each item. Made-up drawings."""
import json
import os

import fitz

from app import buyqty, webapi, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _job(tmp_path):
    # the takeoff as the web saves it: a 30 x 30 ft Drywall area, 900 sq ft
    doc = fitz.open()
    doc.new_page(width=600, height=600)
    doc.embfile_add(webmarks.EMBEDDED, json.dumps({
        "v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
        "marks": [{"page": 0, "type": "area", "group": "Drywall",
                   "pts": [[100, 100], [400, 100], [400, 400], [100, 400]]}]}).encode())
    p = str(tmp_path / "job.pdf")
    doc.save(p)
    return p


def test_the_window_runs_on_the_web_and_saves_the_rule(tmp_path):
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
o["title"] = s["title"]
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["heads"] = t["heads"]
o["first"] = [c["text"] for c in t["rows"][0]][:2]
for col, v in ((2, "32"), (3, "sheets"), (4, "10")):
    s = call("dlg_set", id=t["id"], value={"r": 0, "c": col, "text": v})
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["buy"] = t["rows"][0][5]["text"]
btn = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Save"]
s = call("dlg_set", id=btn[0]["id"], value=True)
o["closed"], o["changed"] = s.get("closed"), s.get("changed")
call("dlg_save", path=%r, out=%r)
from app import buyqty
import fitz
o["rule"] = buyqty.rules(fitz.open(%r)).get("Drywall")
print(json.dumps(o))
""" % (job, job, out, out), tmp_path)
    assert got["title"] == "Buy Quantities", got
    assert got["heads"] == ["Item", "Total", "Size of one", "Buy unit", "Waste %", "Buy"]
    assert got["first"] == ["Drywall", "900.00 sq ft"], got
    assert got["buy"] == "31 sheets", got
    assert got["closed"] and "quantisheet_buy.json" in got["changed"], got
    assert got["rule"] == {"per": 32.0, "unit": "sheets", "waste": 10.0}, got


def test_the_estimate_says_what_to_buy(tmp_path):
    job = _job(tmp_path)
    doc = fitz.open(job)
    buyqty.set_rule(doc, "Drywall", 32, "sheets", 10)
    doc.saveIncr()
    doc.close()
    est = webapi.estimate(job)
    assert est["buy"] == {"Drywall": "31 sheets"}


def test_the_page_offers_it():
    js = open(os.path.join(ROOT, "web_app", "web-estimate.js"), encoding="utf-8").read()
    assert "<option value='buyqty'>Buy Quantities" in js and "\"buy \" + buy[gname]" in js
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()
    assert {"app.buyqty", "app.buyqty_ui", "app.scriptfont"} <= set(mods)
