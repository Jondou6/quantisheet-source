"""Add From Cost Book on phones, tablets and the web (Dec 22).

The web version never put the shipped QuantiSheet Starter cost book in
its price database (the desktop does it when it starts, main.py), so
Cost Books and the price suggestions had no book. Now the first call does
it, and Add From Cost Book runs the desktop's own picker; a tap on a row
ticks it (the web's table has no tick boxes)."""
import os

import fitz

from app import estimate_lines as E
from test_webqt import _run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_add_from_cost_book_on_the_web(tmp_path):
    job, out = tmp_path / "job.pdf", tmp_path / "out.pdf"
    d = fitz.open()
    d.new_page()
    d.save(str(job))
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
row = lambda s, k, t: next(r for r in s["rows"] if r["kind"] == k and (r.get("label") or r.get("text") or "").startswith(t))
s = call("dlg_open", name="costpick", path=%r)
o = {"books": row(s, "choice", "Cost book")["options"]}
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["n"] = len(t["rows"])
s = call("dlg_set", id=t["id"], value={"r": 3})
s = call("dlg_set", id=t["id"], value={"r": 5})
s = call("dlg_set", id=t["id"], value={"r": 5})          # untick
s = call("dlg_set", id=t["id"], value={"r": 6})
t = [r for r in s["rows"] if r["kind"] == "table"][0]
o["ticks"] = [t["rows"][i][0]["text"] for i in (3, 5, 6)]
o["codes"] = [t["rows"][i][1]["text"] for i in (3, 6)]
b = row(s, "button", "Add ")
o["button"] = b["text"]
s = call("dlg_set", id=b["id"], value=True)
o["changed"] = s["changed"]
call("dlg_save", path=%r, out=%r)
print(json.dumps(o))
""" % (str(job), str(job), str(out)), tmp_path)
    assert got["books"] and got["books"][0].startswith("QuantiSheet Starter")
    assert got["n"] > 1000
    assert got["ticks"] == ["\u2713", "", "\u2713"]
    assert got["button"] == "Add 2 item(s) to Estimate"
    assert got["changed"] == ["quantisheet_estimate_lines.json"]
    lines = E.read(fitz.open(str(out)))
    assert len(lines) == 2 and all(ln["source"].startswith("QuantiSheet Starter") for ln in lines)


def test_the_web_lists_it():
    est = open(os.path.join(ROOT, "web_app", "web-estimate.js"), encoding="utf-8").read()
    assert "<option value='costpick'>Add From Cost Book…</option>" in est
    from app import webapi
    assert webapi.DIALOGS["costpick"][:2] == ("app.estimate_ui", "CostBookPicker")
    assert "_shipped_books()" in open(os.path.join(ROOT, "app", "webapi.py"), encoding="utf-8").read()
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Add From Cost Book**" in guide
