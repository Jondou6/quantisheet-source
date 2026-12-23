"""Save Job on phones, tablets and the web keeps each measurement's own
scale, colour, wall height, depth, roof pitch, rise and openings (Dec 22).

They were dropped when the job was written (web-jobs.js built each saved
mark from its clicks only) and not read back on opening (takeoff.js kept
the saved names, height/depth/..., instead of its own h/d/...). So a
measurement taken at a detail's scale came back at the page's scale (a
wrong quantity, on the web and on a computer) and a wall area came back
as a plain length. Browser run: tools/web_test/savejob_run.js."""
import json
import os
import shutil
import subprocess

import fitz
import pytest

from app import annotate, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAKEOFF_JS = os.path.join(ROOT, "browser_extension", "takeoff.js")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node isn't installed")

SAVED = {"v": 1, "scales": [{"page": 0, "all": True, "ppu": 10, "unit": "ft", "name": "page"}],
         "marks": [
             # 40 ft at a detail's own scale (20 px/ft), 9 ft high, 12 sq ft of openings
             {"page": 0, "type": "length", "group": "Wall", "pts": [[100, 100], [900, 100]],
              "color": [1, 0, 0], "sc": {"ppu": 20, "unit": "ft"},
              "height": 9, "height_unit": "ft", "openings": 12, "openings_unit": "ft"},
             {"page": 0, "type": "area", "group": "Slab",
              "pts": [[0, 0], [300, 0], [300, 300], [0, 300]], "depth": 4, "depth_unit": "in"},
             {"page": 0, "type": "area", "group": "Roof",
              "pts": [[0, 0], [100, 0], [100, 100], [0, 100]], "pitch": 6},
             {"page": 0, "type": "length", "group": "Stair",
              "pts": [[0, 500], [300, 500]], "rise": 10, "rise_unit": "ft"}]}


@needs_node
def test_a_saved_job_opens_with_its_details_and_saves_them_again():
    js = """
      const t = require(process.argv[1]);
      const saved = JSON.parse(process.argv[2]);
      t.load(saved);
      console.log(JSON.stringify({marks: t.state.marks, again: t.data().marks, rows: t.totals()}));
    """
    r = subprocess.run(["node", "-e", js, TAKEOFF_JS, json.dumps(SAVED)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    wall, slab, roof, stair = got["marks"]
    assert wall["h"] == {"v": 9, "u": "ft"} and wall["o"] == 12 and wall["sc"]["ppu"] == 20
    assert wall["color"] == [1, 0, 0] and "height" not in wall
    assert slab["d"] == {"v": 4, "u": "in"} and roof["p"] == 6 and stair["r"] == {"v": 10, "u": "ft"}
    # and data() (what Save Job writes) gives the same back
    for want, back in zip(SAVED["marks"], got["again"]):
        for k, v in want.items():
            if k == "sc":
                assert back["sc"]["ppu"] == v["ppu"]
            else:
                assert back[k] == v, (k, back)
    rows = {(x["group"], x["type"]): x for x in got["rows"]}
    # 40 ft x 9 ft - 12 ft of openings ... measured at the detail's scale
    assert ("Wall", "wall area") in rows and ("Slab", "volume") in rows


def test_save_job_writes_what_data_carries():
    js = open(os.path.join(ROOT, "web_app", "web-jobs.js"), encoding="utf-8").read()
    i = js.index("async function jobBytes")
    body = js[i:js.index("removeEmbedded(PDFLib, doc, EMB)", i)]
    assert "const full = (d && d.marks) || [];" in body
    assert "group: m.group || \"\", pts: m.pts }));\n" not in body.split("const full")[0]


def test_the_desktop_measures_the_saved_detail_at_its_own_scale():
    doc = fitz.open()
    doc.new_page(width=1000, height=800)
    marks, skipped = webmarks.build(doc, SAVED)
    assert skipped == 0
    for pno, kind, payload in marks:
        annotate.apply_op(doc, annotate.new_op(kind, pno, **payload), fresh=True)
    items = {it["group"]: it for it in annotate.takeoff_items(doc)}
    # 800 px at 20 px/ft = 40 ft (not 80 ft at the page's 10 px/ft):
    # 40 ft x 9 ft of wall less 12 sq ft of openings
    wall = items["Wall"]
    assert wall["unit"] == "sq ft" and round(wall["value"], 2) == 348.0, wall
