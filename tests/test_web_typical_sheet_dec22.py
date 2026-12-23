"""Typical Sheet on phones, tablets and the web (Dec 22): a typical floor
plan's takeoff counted N times in the totals, the desktop's Takeoff >
Typical Sheet. The web keeps it on the page itself (PSPageMult, as the
desktop does), so the estimate, the desktop and a reopened job all see
it. Made-up drawings."""
import json
import os
import shutil
import subprocess

import fitz
import pytest

from app import annotate, webapi, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAKEOFF_JS = os.path.join(ROOT, "browser_extension", "takeoff.js")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node isn't installed")


@needs_node
def test_the_web_totals_count_a_typical_sheet_n_times():
    js = """
      const t = require(process.argv[1]);
      t.state.everyPage = {ppu: 10, unit: "ft", name: "test"};
      t.state.marks = [
        {page: 0, type: "length", pts: [[0, 0], [200, 0]], group: "Wall"},
        {page: 1, type: "length", pts: [[0, 0], [200, 0]], group: "Wall"},
        {page: 0, type: "count", pts: [[5, 5]], group: "Door"},
        {page: 0, type: "area", pts: [[0, 0], [100, 0], [100, 100], [0, 100]], group: "Floor"}];
      const before = t.totals();
      const n = t.setPageMult(0, 5);
      const after = t.totals(), data = t.data();
      t.setPageMult(0, 1);
      const cleared = t.data();
      t.load({scales: [], marks: [], page_mult: [{page: 2, n: 3}, {page: 4, n: "x"}]});
      console.log(JSON.stringify({before, n, after, data, cleared, loaded: t.state.pageMult, m2: t.multOf(2), m0: t.multOf(0)}));
    """
    r = subprocess.run(["node", "-e", js, TAKEOFF_JS], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    rows = lambda key: {(x["group"], x["type"]): x for x in got[key]}
    assert rows("before")[("Wall", "length")]["value"] == 40
    a = rows("after")
    assert got["n"] == 5
    assert a[("Wall", "length")]["value"] == 120          # 20 ft x 5 + 20 ft
    assert a[("Door", "count")]["n"] == 5
    assert a[("Floor", "area")]["value"] == 500
    assert got["data"]["page_mult"] == [{"page": 0, "n": 5}]
    assert "page_mult" not in got["cleared"]
    assert got["loaded"] == {"2": 3} and got["m2"] == 3 and got["m0"] == 1


def _job(tmp_path, data, mult=None):
    doc = fitz.open()
    doc.new_page(width=600, height=400)
    doc.new_page(width=600, height=400)
    if mult:
        annotate.set_page_multiplier(doc, 0, mult)
    doc.embfile_add(webmarks.EMBEDDED, json.dumps(data).encode())
    p = str(tmp_path / "job.pdf")
    doc.save(p)
    return p


MARKS = {"v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
         "marks": [{"page": 0, "type": "length", "pts": [[10, 10], [210, 10]], "group": "Wall"},
                   {"page": 1, "type": "length", "pts": [[10, 10], [210, 10]], "group": "Wall"}]}


def _wall(doc):
    return sum(it["value"]
               for it in annotate.takeoff_items(doc) if it["group"] == "Wall")


def test_the_estimate_counts_the_page_key_the_web_writes(tmp_path):
    # the web's saved job: the key on the page, the takeoff inside the PDF
    doc = webapi._open(_job(tmp_path, MARKS, mult=5))
    try:
        assert annotate.page_multiplier(doc, 0) == 5
        assert round(_wall(doc), 2) == 120
    finally:
        doc.close()


def test_the_takeoff_file_carries_it_to_the_desktop(tmp_path):
    data = dict(MARKS, page_mult=[{"page": 0, "n": 4}, {"page": 9, "n": 2}, {"page": 1, "n": -1}])
    clean = webmarks.clean(data)
    assert clean["page_mult"] == [{"page": 0, "n": 4}, {"page": 9, "n": 2}]
    doc = webapi._open(_job(tmp_path, data))
    try:
        assert annotate.page_multiplier(doc, 0) == 4 and annotate.page_multiplier(doc, 1) == 1
        assert round(_wall(doc), 2) == 100
    finally:
        doc.close()


def test_the_page_offers_it():
    js = open(TAKEOFF_JS, encoding="utf-8").read()
    assert "id='qsTyp'" in js and "Typical sheet" in js
    jobs = open(os.path.join(ROOT, "web_app", "web-jobs.js"), encoding="utf-8").read()
    assert "PSPageMult" in jobs and "writePageMults(PDFLib, doc, T)" in jobs
