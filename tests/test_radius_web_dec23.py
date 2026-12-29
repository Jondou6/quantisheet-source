"""Radius and Diameter on the web (Dec 23): the desktop's Takeoff > Radius
(center, then the edge) and Diameter (across the circle) in the web build's
takeoff tools. Each is a length of its own kind in the totals ("R 10.00 ft",
"⌀ 20.00 ft"); saved for QuantiSheet it lands as the desktop's own circle
markup (add_ellipse, measure type radius/diameter), as viewer._measure_circle
makes. The browser test is tools/web_test/radius_run.js (4 sizes). Made-up data."""
import os

import fitz

from app import annotate, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCALE = {"page": 0, "ppu": 18.0, "unit": "ft", "name": "", "all": False}
R = {"page": 0, "type": "radius", "group": "Tank", "pts": [[200, 300], [380, 300], [9, 9]]}
D = {"page": 0, "type": "diameter", "group": "Column", "pts": [[100, 600], [100, 690]]}


def test_a_web_radius_and_diameter_land_as_the_desktops():
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    data = webmarks.clean({"v": 1, "scales": [SCALE], "marks": [R, D, dict(D, pts=[[1, 1]])]})
    assert [len(m["pts"]) for m in data["marks"]] == [2, 2]
    marks, skipped = webmarks.build(doc, data)
    assert skipped == 0
    marks = [x for x in marks if x[1] != "set_scale"]
    assert [k for _, k, _ in marks] == ["add_ellipse", "add_ellipse"]
    assert marks[0][2]["label"].startswith("Tank: R 10")
    assert marks[1][2]["label"].startswith("Column: \u2300 5")
    for pno, kind, payload in marks:
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    got = {it["type"]: it["value"] for it in annotate.takeoff_items(doc)}
    assert abs(got["radius"] - 10) < 1e-6 and abs(got["diameter"] - 5) < 1e-6


def test_no_scale_is_never_guessed():
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    marks, skipped = webmarks.build(doc, webmarks.clean({"v": 1, "scales": [], "marks": [R]}))
    assert marks == [] and skipped == 1


def test_the_web_has_it():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    for bit in ("data-tool='radius'", "data-tool='diameter'", 'if (m.type === "radius" || m.type === "diameter") {'):
        assert bit in js, bit
