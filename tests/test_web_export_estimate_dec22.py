"""Export My Estimate with saved layouts on phones, tablets and the web
(Dec 22): the desktop's own window, run through app/webqt.py as the web
version runs it: pick a layout, save PDF / Excel / CSV as downloads, and
make a layout of your own that is kept inside the job."""
import os

import fitz

from app import estimate_lines as E, estimate_layouts as L
from test_webqt import _run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _job(path):
    d = fitz.open()
    d.new_page()
    E.add(d, [E.new_line("Drywall 5/8", 1000, "sf", "09 29 00", "material", mat=1.25),
              E.new_line("Paint", 1000, "sf", "09 91 00", "labor", lab=0.8),
              E.new_line("Concrete slab", 20, "cy", "03 30 00", "material", mat=150)])
    d.save(str(path))


def test_export_my_estimate_on_the_web(tmp_path):
    job, out = tmp_path / "job.pdf", tmp_path / "out.pdf"
    _job(job)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
row = lambda s, k, t: next(r for r in s["rows"] if r["kind"] == k and (r.get("label") or r.get("text") or "").startswith(t))
out = {}
s = call("dlg_open", name="export", path=%r)
out["title"] = s["title"]
lay = row(s, "choice", "Layout")
out["layouts"] = lay["options"]
s = call("dlg_set", id=lay["id"], value=lay["options"].index("By cost type"))
out["labels"] = [r.get("text") or r.get("label") for r in s["rows"] if r["kind"] == "label"]
t = [r for r in s["rows"] if r["kind"] == "table"][0]
out["cells"] = [c["text"] for r in t["rows"] for c in r]
dl = []
for b in ("Save to PDF", "Save to Excel", "Save to CSV"):
    s = call("dlg_set", id=row(s, "button", b)["id"], value=True)
    dl += [x["name"] for x in s.get("downloads") or []]
out["dl"] = dl
out["ql"] = any((r.get("text") or "").startswith("Send with") for r in s["rows"])
s = call("dlg_set", id=row(s, "button", "Manage Layouts")["id"], value=True)
out["child"] = [s["title"], s["depth"]]
s = call("dlg_set", id=row(s, "button", "New")["id"], value=True)
s = call("dlg_set", id=row(s, "text", "Name")["id"], value="Owner by trade")
s = call("dlg_set", id=row(s, "button", "Save Layout")["id"], value=True)
s = call("dlg_set", id=row(s, "button", "Use This Layout")["id"], value=True)
lay = row(s, "choice", "Layout")
out["picked"] = lay["options"][lay["value"]]
s = call("dlg_set", id=row(s, "button", "Close")["id"], value=True)
out["changed"] = s["changed"]
call("dlg_save", path=%r, out=%r)
import fitz
from app import estimate_layouts as L
out["kept"] = [x["name"] for x in L.layouts(fitz.open(%r))]
print(json.dumps(out))
""" % (str(job), str(job), str(out), str(out)), tmp_path)
    assert got["title"] == "Export My Estimate"
    assert got["layouts"][0] == "Standard summary" and "By cost type" in got["layouts"]
    assert any("Grand total: $5,050.00" in x for x in got["labels"])
    assert "Subtotal - Material" in got["cells"] and "$4,250.00" in got["cells"]
    assert [os.path.splitext(n)[1] for n in got["dl"]] == [".pdf", ".xlsx", ".csv"]
    assert got["child"] == ["Estimate Layouts", 1]
    # a layout of your own, kept inside the job (as on a computer)
    assert got["picked"] == "Owner by trade"
    assert got["changed"] == ["quantisheet_estimate_layouts.json"]
    assert "Owner by trade" in got["kept"]


def test_the_web_lists_it():
    est = open(os.path.join(ROOT, "web_app", "web-estimate.js"), encoding="utf-8").read()
    assert "<option value='export'>Export My Estimate (Layouts)…</option>" in est
    from app import webapi
    assert webapi.DIALOGS["export"][:2] == ("app.estimate_ui", "ExportEstimateDialog")
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Export My Estimate (Layouts)**" in guide
    assert L.BUILTIN_NAMES
