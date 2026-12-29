"""Set Typical Count on the web (Dec 23): the desktop's Set Typical Count
(viewer.ask_typical_count - one measurement standing for N identical units,
a typical hotel room x 200) in the web build's Copy As box. A web
measurement carries "mult" to the computer, which sets it as the desktop
does (PSMult), and the web reads a desktop measurement's PSMult back. The
browser test is tools/web_test/typical_run.js (4 sizes). Made-up data."""
import os

import fitz

from app import annotate, webmarks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCALE = {"page": 0, "ppu": 18.0, "unit": "ft", "name": "", "all": False}
ROOM = {"page": 0, "type": "area", "group": "Typical Room", "mult": 200,
        "pts": [[72, 400], [252, 400], [252, 580], [72, 580]]}
RUN = {"page": 0, "type": "length", "group": "Base", "mult": 4, "pts": [[72, 700], [252, 700]]}
TUB = {"page": 0, "type": "count", "group": "Tub", "mult": 200, "pts": [[300, 300]]}


def test_a_web_typical_count_lands_as_the_desktops():
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    data = webmarks.clean({"v": 1, "scales": [SCALE], "marks": [ROOM, RUN, TUB, dict(RUN, mult=1, group="Once"),
                                                                 dict(RUN, mult=-3, group="Bad")]})
    assert [m.get("mult") for m in data["marks"]] == [200, 4, 200, None, None]
    marks, skipped = webmarks.build(doc, data)
    assert skipped == 0
    for pno, kind, payload in marks:
        assert annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    got = {it["group"]: (it["value"], it.get("multiplier")) for it in annotate.takeoff_items(doc)}
    assert got["Typical Room"][1] == 200 and got["Typical Room"][0] == 100 * 200
    assert got["Base"][1] == 4 and got["Base"][0] == 10 * 4
    assert got["Tub"][1] == 200
    assert got["Once"][1] in (None, 1, 1.0) and got["Once"][0] == 10
    shapes = [a for a in annotate.iter_annots(doc[0]) if (a.info or {}).get("subject", "").startswith("Takeoff:area")]
    assert annotate.multiplier_of(doc, shapes[0]) == 200


def test_the_web_has_it():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "function markMult(" in js and "id='qsMultOk'" in js and "multOf(m.page) * markMult(m)" in js
    jobs = open(os.path.join(ROOT, "web_app", "web-jobs.js"), encoding="utf-8").read()
    assert 'N.of("PSMult")' in jobs and "(m.mult || 1) === (m.deskMult || 1)" in jobs
