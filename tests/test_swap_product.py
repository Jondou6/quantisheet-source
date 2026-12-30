"""Swap a Product (gap 33, Dec 29): another product on a priced line with
the quantity as measured, the change to the bid shown first, a list of
swaps and undo - added lines and takeoff groups, cost book and price list
products, unit conversion. The engine (app/estimating/swap.py), the
desktop window and the same window on the web. Made-up drawings."""
import json
import os
from decimal import Decimal

import fitz
import pytest

from app import estimate, estimate_lines as EL, webapi, webmarks
from app.estimating import swap


def _job(tmp_path):
    doc = fitz.open()
    doc.new_page(width=800, height=800)
    marks = [{"page": 0, "type": "area", "group": "Carpet tile",
              "pts": [[100, 100], [400, 100], [400, 400], [100, 400]]}]
    doc.embfile_add(webmarks.EMBEDDED, json.dumps({
        "v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
        "marks": marks}).encode())
    p = str(tmp_path / "job.pdf")
    doc.save(p)
    return p


def _doc(tmp_path):
    doc = fitz.open(_job(tmp_path))
    webapi.take_web(doc)
    # takeoff: 900 sq ft of carpet tile at $3.10 material
    estimate.set_price(doc, "Carpet tile", "area", "sq ft", unit_cost=3.10,
                       cost_type="Material")
    # an added line: 40 ea of a light fixture, $185 mat + $62 lab
    EL.add(doc, [EL.new_line("2x4 LED troffer", qty=40, unit="ea",
                             code="26 51 13", mat=185, lab=62)])
    return doc


def _by(doc, desc):
    return next(x for x in swap.lines(doc) if x["desc"] == desc)


def test_preview_keeps_the_quantity(tmp_path):
    doc = _doc(tmp_path)
    line = _by(doc, "2x4 LED troffer")
    p = swap.preview(line, swap.product("2x4 LED flat panel", "ea", 129))
    assert p["qty"] == 40
    assert p["new_parts"]["lab"] == Decimal("62")      # labor kept
    assert p["change"] == Decimal("-2240.00")          # 40 x (129 - 185)
    assert "-$2,240.00" in swap.describe(line, p)


def test_swap_an_added_line_and_undo(tmp_path):
    doc = _doc(tmp_path)
    line = _by(doc, "2x4 LED troffer")
    rec = swap.apply(doc, line["id"], swap.product("2x4 LED flat panel",
                                                   "ea", 129),
                     note="VE item 3")
    ln = EL.get(doc, line["id"])
    assert ln["desc"] == "2x4 LED flat panel" and Decimal(ln["mat"]) == 129
    assert Decimal(ln["lab"]) == 62 and ln["qty"] == "40.0000"
    assert ln["source"] == "Swapped from 2x4 LED troffer"
    assert swap.total_change(swap.read(doc)) == Decimal("-2240.00")
    swap.undo(doc, rec["id"])
    ln = EL.get(doc, line["id"])
    assert ln["desc"] == "2x4 LED troffer" and Decimal(ln["mat"]) == 185
    assert swap.total_change(swap.read(doc)) == 0
    with pytest.raises(swap.SwapError):
        swap.undo(doc, rec["id"])


def test_swap_a_takeoff_group_without_remeasuring(tmp_path):
    doc = _doc(tmp_path)
    line = _by(doc, "Carpet tile")
    assert line["qty"] == 900
    # priced per square yard: $18 / sq yd is $2 / sq ft
    rec = swap.apply(doc, line["id"], swap.product("Broadloom carpet",
                                                   "sq yd", 18))
    assert Decimal(rec["change"]) == Decimal("-990.00")   # 900 x (2 - 3.10)
    g = next(x for x in estimate.lines(doc) if x["name"] == "Carpet tile")
    assert g["unit_cost"] == pytest.approx(2.0) and g["quantity"] == 900
    assert g["price_source"].startswith("Swapped to Broadloom carpet")
    swap.undo(doc, rec["id"])
    g = next(x for x in estimate.lines(doc) if x["name"] == "Carpet tile")
    assert g["unit_cost"] == pytest.approx(3.10)


def test_another_kind_of_unit_is_refused(tmp_path):
    doc = _doc(tmp_path)
    line = _by(doc, "Carpet tile")
    with pytest.raises(swap.SwapError, match="priced per 'ea'"):
        swap.preview(line, swap.product("Carpet box", "ea", 80))


def test_undo_only_the_latest_and_only_if_unchanged(tmp_path):
    doc = _doc(tmp_path)
    lid = _by(doc, "2x4 LED troffer")["id"]
    a = swap.apply(doc, lid, swap.product("Panel A", "ea", 150))
    swap.apply(doc, lid, swap.product("Panel B", "ea", 140))
    with pytest.raises(swap.SwapError, match="swapped again"):
        swap.undo(doc, a["id"])
    b = swap.read(doc)[-1]
    EL.update(doc, lid, mat=99)
    with pytest.raises(swap.SwapError, match="changed after"):
        swap.undo(doc, b["id"])


def test_take_the_new_products_labor_too(tmp_path):
    doc = _doc(tmp_path)
    line = _by(doc, "2x4 LED troffer")
    prod = swap.product("Panel", "ea", 129, lab=40)
    assert swap.preview(line, prod)["new_parts"]["lab"] == 62
    assert swap.preview(line, prod, take_labor=True)["new_parts"]["lab"] == 40


def test_price_list_search():
    pl = {"supplier": "Floor Depot", "items": [
        {"sku": "LV12", "desc": "LVT 12x24 Oak", "unit": "sq ft",
         "price": "2.45"},
        {"sku": "CP1", "desc": "Carpet tile 24x24", "unit": "sq ft",
         "price": "2.90"}]}
    got = swap.search_pricelist(pl, "lvt oak")
    assert [g["desc"] for g in got] == ["LVT 12x24 Oak"]
    assert got[0]["mat"] == Decimal("2.4500")
    assert got[0]["source"] == "Floor Depot #LV12"


def test_bad_input_says_why():
    with pytest.raises(swap.SwapError):
        swap.product("", "ea", 1)
    with pytest.raises(swap.SwapError):
        swap.product("X", "ea", "abc")


def test_the_desktop_window(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.estimating.swap_ui import SwapDialog
    doc = _doc(tmp_path)
    d = SwapDialog(doc)
    r = next(i for i, x in enumerate(d.lines) if x["desc"] == "Carpet tile")
    d.ltable.setCurrentCell(r, 0)
    d.desc.setText("LVT plank")
    d.mat.setText("2.45")
    assert "+" not in d.prev.text() and "-$585.00" in d.prev.text()
    d.do_swap()
    assert "Swaps: 1" in d.slab.text() and "-$585.00" in d.slab.text()
    d.stable.setCurrentCell(0, 0)
    d.do_undo()
    assert "+$0.00" not in d.slab.text() and "Swaps: 0" in d.slab.text()


def test_the_web_window(tmp_path):
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from test_webqt import _run
    job = _job(tmp_path)
    doc = fitz.open(job)
    EL.add(doc, [EL.new_line("Door hardware set", qty=12, unit="ea",
                             mat=310)])
    doc.saveIncr()
    doc.close()
    out = str(tmp_path / "out.pdf")
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
o = {}
s = call("dlg_open", name="swap", path=%r)
o["title"] = s["title"]
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["first"] = t["rows"][0][0]["text"]
s = call("dlg_set", id=t["id"], value={"r": 0})
def field(s, label):
    return [r for r in s["rows"] if r.get("label") == label][0]
s = call("dlg_set", id=field(s, "New product")["id"], value="Hardware set B")
s = call("dlg_set", id=field(s, "Material $/unit")["id"], value="260")
o["prev"] = [r["text"] for r in s["rows"] if r["kind"] == "label" and "->" in r.get("text", "")]
b = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Swap"][0]
s = call("dlg_set", id=b["id"], value=True)
call("dlg_save", path=%r, out=%r)
from app.estimating import swap
import fitz
o["swaps"] = [(x["new"]["desc"], x["change"]) for x in swap.read(fitz.open(%r))]
print(json.dumps(o))
""" % (job, job, out, out), tmp_path)
    assert got["title"] == "Swap a Product (Value Engineering)", got
    assert got["first"] == "Door hardware set", got
    assert got["prev"] and "-$600.00" in got["prev"][0], got
    assert got["swaps"] == [["Hardware set B", "-600.00"]], got


def test_the_web_build_carries_it():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt"),
                encoding="utf-8").read().split()
    assert {"app.estimating.swap", "app.estimating.swap_ui"} <= set(mods)
    js = open(os.path.join(root, "web_app", "web-estimate.js"),
              encoding="utf-8").read()
    assert "<option value='swap'>Swap a Product" in js
