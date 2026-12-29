"""Angle on the web (Dec 23): the desktop's Takeoff > Angle (one end, the
corner, the other end) in the web build's takeoff tools. The angle shows on
the drawing and is not a quantity in the totals. Saved for QuantiSheet, it
lands as the desktop's own Angle markup (measure type "angle", in degrees).
The browser test is tools/web_test/angle_run.js (4 sizes). Made-up data."""
import os

import fitz

from app import annotate, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RIGHT = {"page": 0, "type": "angle", "group": "Corner", "pts": [[252, 400], [72, 400], [72, 220], [9, 9]]}


def test_a_web_angle_lands_as_the_desktops():
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    data = webmarks.clean({"v": 1, "scales": [], "marks": [RIGHT, dict(RIGHT, pts=[[1, 1], [2, 2]]),
                                                           dict(RIGHT, group="Flat", pts=[[0, 0], [50, 0], [100, 0]])]})
    assert [len(m["pts"]) for m in data["marks"]] == [3, 3]
    marks, skipped = webmarks.build(doc, data)
    assert skipped == 1                    # a straight line is no angle
    for pno, kind, payload in marks:
        assert kind == "add_polyline"
        assert payload["label"] == "Corner: 90.0\u00b0"
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    got = [it for it in annotate.takeoff_items(doc) if it["type"] == "angle"]
    assert len(got) == 1 and abs(got[0]["value"] - 90) < 1e-6 and got[0]["group"] == "Corner"


def test_the_web_has_it():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    for bit in ("data-tool='angle'", "function angleOf(", 'if (m.type === "angle") continue;'):
        assert bit in js, bit
