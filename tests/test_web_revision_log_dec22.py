"""Revision Log on phones, tablets and the web (Dec 22): the desktop's
Review > Revision Log window (app/revisions_ui.py) through webqt, opened
from Compare Revisions after a Slip Sheet and from Bid Tools; a revision
recorded there is kept in the job. Made-up sets
(tests/test_web_slip_sheet_dec22.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)


def test_the_log_runs_on_the_web_and_records(tmp_path):
    from test_web_slip_sheet_dec22 import _sets
    from test_webqt import _run
    from app import webapi
    po, pn = _sets(tmp_path)
    job = str(tmp_path / "slipped.pdf")
    webapi.CALLS["slip_sheet"](po, pn, job, label="rev 0", other_label="Rev 1")
    out = str(tmp_path / "out.pdf")
    got = _run("""
from app import webapi, webqt
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
o = {}
s = call("dlg_open", name="revlog", path=%r)
o["title"] = s["title"]
tables = [r for r in s["rows"] if r["kind"] == "table"]
o["heads"] = tables[0]["heads"]
o["row"] = [c["text"] for c in tables[0]["rows"][0]][:6]
o["buttons"] = [r["text"] for r in s["rows"] if r["kind"] == "button"]
o["head"] = [r.get("text", "") for r in s["rows"] if r["kind"] == "label"][:1]
btn = [r for r in s["rows"] if r["kind"] == "button" and r["text"].startswith("Record a Revision")]
s = call("dlg_set", id=btn[0]["id"], value=True)
o["asked"] = (s.get("ask") or {}).get("title")
s = call("dlg_answer", value="Addendum 2")
tables = [r for r in s["rows"] if r["kind"] == "table"]
o["rows"] = [[c["text"] for c in r][:2] for r in tables[0]["rows"]]
call("dlg_save", path=%r, out=%r)
from app import revisions
import fitz
o["kept"] = [r["label"] for r in revisions.read(fitz.open(%r))["revisions"]]
print(json.dumps(o))
""" % (job, job, out, out), tmp_path)
    assert got["title"] == "Revision Log", got
    assert got["heads"][:4] == ["No", "Revision", "Date", "Sheets changed"], got
    assert got["row"][:2] == ["1", "Rev 1"] and got["row"][3] == "2", got
    # the room slab, taken off on the web, is flagged and still to check
    assert got["row"][4:6] == ["1", "1"], got
    assert "Show Takeoffs to Check" not in got["buttons"], got
    assert "Export to Excel…" in got["buttons"], got
    assert got["asked"] == "Record a Revision", got
    assert got["rows"] == [["1", "Rev 1"], ["2", "Addendum 2"]], got
    assert got["kept"] == ["Rev 1", "Addendum 2"], got


def test_the_page_offers_it():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert "openDialog(\"revlog\")" in js or "openDialog('revlog')" in js
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()
    assert "app.revisions_ui" in mods
