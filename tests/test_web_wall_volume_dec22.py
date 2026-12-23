"""Wall area and volume on phones, tablets and the web (Dec 22).

An estimator's two most-used measurements beyond length and area: a
drywall run taken off as wall area (length x wall height), and a slab as
volume (area x depth, cubic yards on a sheet in feet). The web takeoff
panel has Wall height and Depth boxes; the Tool Chest's Wall Area and
Volume tools (once greyed "on a computer") now measure, filling them in.
What goes to QuantiSheet on a computer is still the clicks plus the
height or depth as typed; the desktop works the quantity out itself, as
its own Wall Area and Volume tools do. Made-up drawings."""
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


SC = {"ppu": 10, "unit": "ft", "name": "test"}


@needs_node
def test_web_totals_wall_area_and_volume():
    got = _node("""
      const sc = %s;
      t.state.everyPage = sc;
      t.state.marks = [
        // 100 ft of wall at 9'-6" high: 950 sq ft of wall
        {page: 0, type: "length", pts: [[0, 0], [1000, 0]], group: "Drywall", h: t.dimOf("9'-6\\"")},
        // 40 ft more of the same wall
        {page: 0, type: "length", pts: [[0, 50], [400, 50]], group: "Drywall", h: t.dimOf("9'-6\\"")},
        // a 30' x 30' slab 4" deep: 900 x 1/3 = 300 cu ft = 11.11 cu yd
        {page: 0, type: "area", pts: [[0, 0], [300, 0], [300, 300], [0, 300]], group: "Slab", d: t.dimOf('4"')},
        // a 3' x 3' pit cut out of it: 3 cu ft less
        {page: 0, type: "cutout", pts: [[10, 10], [40, 10], [40, 40], [10, 40]], group: ""},
        // a plain run stays a length
        {page: 0, type: "length", pts: [[0, 0], [100, 0]], group: "Base"}];
      console.log(JSON.stringify({rows: t.totals(), data: t.data().marks,
        prev: [t.preview(t.state.marks[0]), t.preview(t.state.marks[2])],
        metric: t.amount({type: "area", pts: [[0,0],[100,0],[100,100],[0,100]], d: t.dimOf("150 mm")}, {ppu: 10, unit: "m"}),
        tools: [t.WEB_KIND.measure_wall, t.WEB_KIND.measure_volume],
        dims: t.toolDims({tool: "measure_wall", height: "10'"})}));
    """ % json.dumps(SC))
    rows = {(r["group"], r["type"]): r for r in got["rows"]}
    wall = rows[("Drywall", "wall area")]
    assert round(wall["value"], 2) == 1330.0 and wall["unit"] == "sq ft" and wall["n"] == 2
    slab = rows[("Slab", "volume")]
    assert slab["unit"] == "cu yd" and round(slab["value"], 3) == round((300 - 3) / 27, 3)
    assert rows[("Base", "length")]["value"] == 10
    assert "x 9'-6\" = 950.00 sq ft wall" in got["prev"][0]
    assert "4\" deep = 11.11 cu yd" in got["prev"][1]
    assert got["metric"]["unit"] == "cu m" and round(got["metric"]["value"], 4) == 15.0
    assert got["tools"] == ["length", "area"]
    assert got["dims"]["h"] == {"v": 10, "u": "ft"}
    # what goes to QuantiSheet: the height and depth as typed, no quantity
    d = got["data"]
    assert d[0]["height"] == 9.5 and d[0]["height_unit"] == "ft"
    assert d[2]["depth"] == 4 and d[2]["depth_unit"] == "in"
    assert "height" not in d[4] and "value" not in d[0]


def _doc():
    doc = fitz.open()
    doc.new_page(width=600, height=400)
    return doc


def test_the_desktop_works_out_wall_area_and_volume():
    doc = _doc()
    data = webmarks.clean({"v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
                           "marks": [
        {"page": 0, "type": "length", "pts": [[10, 10], [110, 10], [110, 60]], "group": "Drywall",
         "height": 9.5, "height_unit": "ft"},
        {"page": 0, "type": "area", "pts": [[200, 100], [500, 100], [500, 400], [200, 400]],
         "group": "Slab", "depth": 4, "depth_unit": "in"},
        {"page": 0, "type": "length", "pts": [[10, 300], [60, 300]], "group": "Curb",
         "height": "lots"},
        {"page": 0, "type": "count", "pts": [[5, 5]], "group": "Doors", "depth": 3}]})
    assert (data["marks"][0]["height"], data["marks"][0]["height_unit"]) == (9.5, "ft")
    assert (data["marks"][1]["depth"], data["marks"][1]["depth_unit"]) == (4, "in")
    assert "height" not in data["marks"][2] and "depth" not in data["marks"][3]
    marks, skipped = webmarks.build(doc, data)
    assert skipped == 0
    for pno, kind, payload in marks:
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    items = {it["group"]: it for it in annotate.takeoff_items(doc)}
    # 15 ft of wall x 9.5 ft: the desktop's own Wall Area quantity
    assert items["Drywall"]["type"] == "area" and round(items["Drywall"]["value"], 2) == 142.5
    assert "wall" in items["Drywall"].get("label", "") or items["Drywall"].get("extra", {}).get("height") == 9.5
    # 30' x 30' x 4": 300 cu ft
    assert items["Slab"]["type"] == "volume" and round(items["Slab"]["value"], 2) == 300.0
    assert items["Curb"]["type"] == "length" and items["Curb"]["value"] == 5


def test_web_pages_and_guide():
    tools = open(os.path.join(ROOT, "web_app", "web-tools.js"), encoding="utf-8").read()
    assert 'measure_wall: "length", measure_volume: "area"' in tools
    assert "T.takeWith(t.subject || t.name, kind, t)" in tools
    js = open(TAKEOFF_JS, encoding="utf-8").read()
    assert "id='qsHeight'" in js and "id='qsDepth'" in js
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Wall height**" in guide and "**Depth**" in guide and "**Roof pitch**" in guide
    assert "id='qsPitch'" in js and "id='qsRise'" in js and "**Rise/drop**" in guide
    assert "id='qsOpen'" in js and "**Openings**" in guide
    assert "Tools that only work on a computer (stamps, text boxes and other markups the editing tools don't draw) are shown greyed" in guide


@needs_node
def test_web_roof_pitch():
    got = _node("""
      t.state.everyPage = {ppu: 10, unit: "ft", name: "test"};
      t.state.marks = [{page: 0, type: "area", pts: [[0, 0], [400, 0], [400, 300], [0, 300]], group: "Roof", p: t.pitchOf("6/12")}];
      console.log(JSON.stringify({rows: t.totals(), prev: t.preview(t.state.marks[0]), data: t.data().marks,
        p: ["6", "6:12", "4 in 12", "1/4:12", "13", "x", ""].map(t.pitchOf)}));
    """)
    r = got["rows"][0]
    assert r["type"] == "roof area" and round(r["value"], 2) == round(1200 * (1 + 0.25) ** 0.5, 2)
    assert "plan at 6/12" in got["prev"] and "squares" in got["prev"]
    assert got["data"][0]["pitch"] == 6
    assert got["p"] == [6, 6, 4, 0.25, None, None, None]


def test_the_desktop_takes_a_roof_facet():
    doc = _doc()
    data = webmarks.clean({"v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
                           "marks": [{"page": 0, "type": "area", "pts": [[100, 100], [500, 100], [500, 400], [100, 400]],
                                      "group": "Roof", "pitch": 6, "depth": 4}]})
    assert data["marks"][0]["pitch"] == 6 and "depth" not in data["marks"][0]
    marks, _skipped = webmarks.build(doc, data)
    for pno, kind, payload in marks:
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    it = annotate.takeoff_items(doc)[0]
    assert it["roof"]["pitch"] == "6" and round(it["plan_value"], 2) == 1200
    assert round(it["value"], 2) == round(1200 * 1.25 ** 0.5, 2)


@needs_node
def test_web_rise_and_drop():
    got = _node("""
      t.state.everyPage = {ppu: 10, unit: "ft", name: "test"};
      t.state.marks = [{page: 0, type: "length", pts: [[0, 0], [300, 0]], group: "Conduit", r: t.dimOf("10'")},
                       {page: 0, type: "length", pts: [[0, 0], [200, 0]], group: "Conduit", r: t.dimOf("10'")}];
      console.log(JSON.stringify({rows: t.totals(), prev: t.preview(t.state.marks[0]), data: t.data().marks,
        tool: t.toolDims({tool: "measure_polylength", rise: "-8'"})}));
    """)
    assert got["rows"][0]["value"] == 70 and got["rows"][0]["type"] == "length"
    assert got["prev"] == "40.00 ft (incl. 10' rise/drop)"
    assert got["data"][0]["rise"] == 10 and got["data"][0]["rise_unit"] == "ft"
    assert got["tool"]["r"] == {"v": 8, "u": "ft"}


def test_the_desktop_takes_a_rise():
    doc = _doc()
    data = webmarks.clean({"v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
                           "marks": [{"page": 0, "type": "length", "pts": [[10, 10], [310, 10]],
                                      "group": "Conduit", "rise": 120, "rise_unit": "in"}]})
    marks, _s = webmarks.build(doc, data)
    for pno, kind, payload in marks:
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    it = annotate.takeoff_items(doc)[0]
    assert it["type"] == "length" and round(it["value"], 2) == 40.0


@needs_node
def test_web_wall_openings():
    got = _node("""
      t.state.everyPage = {ppu: 10, unit: "ft", name: "test"};
      // 50 ft of wall 10' high, less two 3x7 doors and a 6x4 window: 500 - 42 - 24 = 434
      t.state.marks = [{page: 0, type: "length", pts: [[0, 0], [500, 0]], group: "Drywall",
                        h: t.dimOf("10'"), o: t.openingsOf("3x7 x2, 6x4", "ft"), ou: "ft"}];
      console.log(JSON.stringify({rows: t.totals(), prev: t.preview(t.state.marks[0]), data: t.data().marks,
        sizes: [t.openingsOf("2 x 3'x7'", "ft"), t.openingsOf("42", "ft"), t.openingsOf('36"x84"', "ft"),
                t.openingsOf("door", "ft"), t.openingsOf("", "ft")],
        tool: t.toolDims({tool: "measure_wall", height: "9'", openings: "3x7"})}));
    """)
    assert got["rows"][0]["value"] == 434 and got["rows"][0]["type"] == "wall area"
    assert "less 66.0 sq ft openings" in got["prev"]
    assert got["data"][0]["openings"] == 66 and got["data"][0]["openings_unit"] == "ft"
    assert [None if v is None else round(v, 6) for v in got["sizes"]] == [42, 42, 21, None, 0]
    assert got["tool"]["ot"] == "3x7"


def test_the_desktop_takes_openings():
    doc = _doc()
    data = webmarks.clean({"v": 1, "scales": [{"page": 0, "ppu": 10, "unit": "ft", "all": True}],
                           "marks": [{"page": 0, "type": "length", "pts": [[10, 10], [510, 10]],
                                      "group": "Drywall", "height": 10, "height_unit": "ft",
                                      "openings": 66, "openings_unit": "ft"},
                                     {"page": 0, "type": "length", "pts": [[10, 40], [110, 40]],
                                      "group": "Base", "openings": 5}]})
    assert "openings" not in data["marks"][1]      # no wall height, no openings
    marks, _s = webmarks.build(doc, data)
    for pno, kind, payload in marks:
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    its = {i["group"]: i for i in annotate.takeoff_items(doc)}
    assert round(its["Drywall"]["value"], 2) == 434.0


def test_copy_as_takes_the_wall_height_and_depth():
    js = open(TAKEOFF_JS, encoding="utf-8").read()
    body = js[js.index("function copyAs()"):js.index("function copyOffset()")]
    assert body.count("withDims(withScale(") == 2
    off = js[js.index("function copyOffset()"):]
    assert '["h", "d", "r", "o", "ou", "p"]' in off[:2500]
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "Wall area and volume copies are made on a computer" not in guide
    assert "gives a room's walls as wall area" in guide
