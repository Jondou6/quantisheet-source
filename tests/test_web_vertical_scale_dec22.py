"""A separate vertical scale set on phones, tablets and the web (Dec 22).

A profile or section drawn stretched (1" = 40' across, 1" = 4' up) could
only get its vertical scale on a computer; the web honoured one but
couldn't set it. Now a Vertical scale list and Vertical by two points set
it, and the job carries it to the desktop's scale."""
import json
import os
import shutil
import subprocess

import fitz
import pytest

from app import annotate, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAKEOFF_JS = os.path.join(ROOT, "browser_extension", "takeoff.js")

needs_node = pytest.mark.skipif(shutil.which("node") is None,
                                reason="node isn't installed")


def _node(js):
    r = subprocess.run(["node", "-e", "const t = require(process.argv[1]);" + js,
                        TAKEOFF_JS], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_web_sets_a_vertical_scale():
    got = _node("""
      t.state.scales = {0: {ppu: 72 / 40, unit: "ft", name: "1\\" = 40'"}};
      t.state.everyPage = null;
      t.state.marks = [];
      const said = [t.setVertical(0, t.ppuIn(72 / 4, "ft", "ft"), false)];
      t.state.marks = [{page: 0, type: "length", pts: [[0, 0], [0, 72]], group: "Up"},
                       {page: 0, type: "length", pts: [[0, 0], [72, 0]], group: "Across"}];
      const rows = t.totals(), out = t.data().scales;
      said.push(t.setVertical(1, 5, false));          // no scale on page 2
      t.state.marks = [];
      said.push(t.setVertical(0, null, false));       // one scale again
      console.log(JSON.stringify({said, rows, out, after: t.state.scales[0],
        metric: t.ppuIn(72 / 0.3048, "m", "ft")}));
    """)
    rows = {r["group"]: r["value"] for r in got["rows"]}
    assert round(rows["Up"], 6) == 4 and round(rows["Across"], 6) == 40
    assert got["out"][0]["ppu_y"] == 18 and got["out"][0]["y_axis"] == "y"
    assert got["said"] == ["set", "no scale", "set"]
    assert "ppu_y" not in got["after"] and got["after"]["ppu"] == 1.8
    assert round(got["metric"], 6) == 72          # points per metre to per foot


def test_web_panel_and_guide():
    js = open(TAKEOFF_JS, encoding="utf-8").read()
    assert "id='qsPresetY'" in js and "id='qsCalY'" in js
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Vertical scale**" in guide


def test_the_desktop_takes_the_vertical_scale():
    doc = fitz.open()
    doc.new_page(width=600, height=400)
    data = webmarks.clean({"v": 1, "scales": [{"page": 0, "ppu": 1.8, "unit": "ft", "all": True,
                                               "ppu_y": 18, "y_axis": "y"}],
                           "marks": [{"page": 0, "type": "length", "pts": [[100, 100], [100, 172]],
                                      "group": "Up"},
                                     {"page": 0, "type": "length", "pts": [[100, 100], [172, 100]],
                                      "group": "Across"}]})
    marks, _s = webmarks.build(doc, data)
    for pno, kind, payload in marks:
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    its = {i["group"]: i for i in annotate.takeoff_items(doc)}
    assert round(its["Up"]["value"], 2) == 4.0
    assert round(its["Across"]["value"], 2) == 40.0
