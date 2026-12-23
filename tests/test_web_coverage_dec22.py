"""Coverage Map and Second Check on phones, tablets and the web (Dec 22):
Bid Tools > Coverage, the desktop's Takeoff > Coverage Map and Second
Check (app/coverage.py, app/prebid.py) through app/webapi.py. Made-up
drawings."""
import json
import os

import fitz

from app import settings, webapi, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _job(tmp_path):
    doc = fitz.open()
    doc.new_page(width=600, height=400)
    doc.new_page(width=600, height=400)
    doc.embfile_add(webmarks.EMBEDDED, json.dumps({
        "v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
        "marks": [{"page": 0, "type": "area", "group": "Slab",
                   "pts": [[60, 40], [240, 40], [240, 200], [60, 200]]}]}).encode())
    p = str(tmp_path / "job.pdf")
    doc.save(p)
    return p


def test_status_marks_and_the_second_check(tmp_path, monkeypatch):
    store = {}
    monkeypatch.setattr(settings, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(settings, "set", lambda k, v: store.__setitem__(k, v))
    job = _job(tmp_path)
    got = webapi.coverage_status(job)
    a, b = got["rows"]
    assert a["color"] == "amber" and a["takeoff"] == 1 and 0 < a["coverage"] < 1
    assert b["color"] == "red" and b["boxes"] == []
    x, y, w, h = a["boxes"][0]          # from the top left, as the page shows
    assert abs(x - 0.1) < 0.02 and abs(y - 0.5) < 0.02 and abs(w - 0.3) < 0.02 and abs(h - 0.4) < 0.02
    out1 = str(tmp_path / "1.pdf")
    r = webapi.coverage_mark(job, out1, [0], "reviewed", by="Dana")
    assert r["done"] == 1 and not r["refused"]
    assert webapi.coverage_status(out1)["rows"][0]["color"] == "green"
    # with the second check required, a reviewed sheet is amber until
    # someone else checks it; its own reviewer can't
    got = webapi.coverage_status(out1, second=True, over=0)
    assert got["second"] and got["rows"][0]["color"] == "amber"
    out2 = str(tmp_path / "2.pdf")
    r = webapi.coverage_mark(out1, out2, [0, 1], "checked", by="Dana")
    assert r["done"] == 0 and len(r["refused"]) == 2
    assert "someone else" in r["refused"][0] and "hasn't been reviewed" in r["refused"][1]
    r = webapi.coverage_mark(out1, out2, [0], "checked", by="Lee")
    row = webapi.coverage_status(out2)["rows"][0]
    assert r["done"] == 1 and row["color"] == "green" and row["checked_by"] == "Lee" and row["by"] == "Dana"
    out3 = str(tmp_path / "3.pdf")
    webapi.coverage_mark(out2, out3, [0], "unreviewed")
    assert webapi.coverage_status(out3)["rows"][0]["reviewed"] is False


def test_the_page_offers_it():
    js = open(os.path.join(ROOT, "web_app", "web-bid.js"), encoding="utf-8").read()
    assert '["cov", "Coverage", coverageTab]' in js
    assert 'call("coverage_status"' in js and 'write("coverage_mark"' in js
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()
    assert "app.coverage" in mods
