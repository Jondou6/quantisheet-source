"""Slip Sheet (Takeoff > Carry Takeoff Forward) on phones, tablets and the
web (Dec 22): Compare Revisions > Slip Sheet runs the desktop's
overlay.slip_sheet on the web's job through webapi_pdf.slip_sheet.
Browser run: tools/web_test/slip_run.js with the two sets made here
(python3 tests/test_web_slip_sheet_dec22.py DIR writes them)."""
import json
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import annotate, revisions, webapi  # noqa: E402

WEB = {"v": 1, "scales": [{"page": 0, "all": True, "ppu": 10, "unit": "ft", "name": "made up"}],
       "marks": [{"page": 0, "type": "area", "group": "Room slab",
                  "pts": [[1050, 500], [1250, 500], [1250, 800], [1050, 800]]},
                 {"page": 0, "type": "area", "group": "Slab",
                  "pts": [[200, 300], [800, 300], [800, 900], [200, 900]]}]}


def made_up(newer=False):
    d = fitz.open()
    for k, n in enumerate(["A1.1", "A2.1"] + (["A3.1"] if newer else [])):
        pg = d.new_page(width=1728, height=1152)
        pg.draw_rect(fitz.Rect(40, 40, 1688, 1112), width=3)
        pg.draw_rect(fitz.Rect(1450, 950, 1688, 1112), width=2)
        pg.insert_text((1480, 1080), n, fontsize=36)
        pg.insert_text((1480, 1000), "MADE-UP PROJECT", fontsize=14)
        for i in range(6):
            pg.draw_line((200 + i * 150, 200), (200 + i * 150, 800), width=4)
        pg.draw_rect(fitz.Rect(200, 300, 800, 900), width=2)
        if newer and k == 0:
            pg.draw_rect(fitz.Rect(1000, 300, 1300, 600), width=6)
            pg.insert_text((1020, 650), "NEW ROOM", fontsize=20)
    if not newer:
        d.embfile_add("quantisheet_webmarks.json", json.dumps(WEB).encode())
    return d


def _sets(tmp_path, desktop_marks=False):
    old = made_up()
    if desktop_marks:            # the takeoff as a computer saves it
        webapi.take_web(old)
        if "quantisheet_webmarks.json" in old.embfile_names():
            old.embfile_del("quantisheet_webmarks.json")
    po, pn = str(tmp_path / "old.pdf"), str(tmp_path / "new.pdf")
    old.save(po)
    made_up(True).save(pn)
    return po, pn


def test_slip_sheet_web_takeoff(tmp_path):
    po, pn = _sets(tmp_path)
    out = str(tmp_path / "out.pdf")
    r = webapi.CALLS["slip_sheet"](po, pn, out, label="rev 0", other_label="rev 1")
    assert r["replaced"] == 2 and r["added"] == 1 and r["left_out"] == 0
    assert [a["name"] for a in r["affected"]] == ["Room slab"]
    assert r["layer"] == "Previous drawing (rev 0)"
    d = fitz.open(out)
    assert len(d) == 3 and "NEW ROOM" in d[0].get_text() and "A3.1" in d[2].get_text()
    layers = {c["text"]: c["on"] for c in d.layer_ui_configs()}
    assert layers.get("Previous drawing (rev 0)") == 0
    assert sum(1 for a in d[0].annots() if a.info.get("subject") == "Revision change") >= 1
    # the browser's takeoff is left as it was, lined up with the page
    # ...and the one on the changed area is marked revised (Dec 22)
    saved = json.loads(d.embfile_get("quantisheet_webmarks.json"))
    assert [m.get("revised", False) for m in saved["marks"]] == [True, False]
    assert [{k: v for k, v in m.items() if k != "revised"} for m in saved["marks"]] == WEB["marks"]
    assert r["flagged"] == 1
    # a computer opening the job sees it as "Check - drawing revised", and
    # the Revision Log counts it as still to check
    webapi.take_web(d)
    assert len(revisions.flagged_refs(d)) == 1
    assert revisions.log_rows(d)[-1]["open"] == 1
    log = revisions.read(d)["revisions"]
    assert log and log[-1]["label"] == "rev 1" and "A1.1" in log[-1]["sheets"]
    assert log[-1]["before"]["measurements"] >= 2


def test_slip_sheet_flags_desktop_takeoff(tmp_path):
    po, pn = _sets(tmp_path, desktop_marks=True)
    out = str(tmp_path / "out.pdf")
    r = webapi.CALLS["slip_sheet"](po, pn, out)
    assert r["flagged"] >= 1
    d = fitz.open(out)
    revised = [a for a in annotate.iter_annots(d[0])
               if (a.info.get("subject") or "").startswith(annotate.TAKEOFF + ":Area")
               or (a.info.get("subject") or "").startswith(annotate.TAKEOFF + ":area")]
    assert any(annotate.status_of(d, a) == annotate.REVISED for a in revised)


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'write("slip_sheet"' in js and "Slip Sheet: Update This Set to the Newer Revision" in js


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    made_up().save(os.path.join(out, "Made-up set rev 0.pdf"))
    made_up(True).save(os.path.join(out, "Made-up set rev 1.pdf"))
