"""Compare Revisions follow-ups from chief's second pass on the takeoff
videos (Dec 30): each sheet's line-up is checked (a poor one tried again
finer, then named), each change is linked to its spot in the comparison
PDF, and a measurement whose note beside it changed is listed even when
its quantity is the same."""
import os
import sys

import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("cv2")
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))
from app import annotate, overlay, revitems  # noqa: E402

try:
    from test_gui import ANSWERS, qapp, win  # noqa: E402,F401
except Exception:                                         # noqa: BLE001
    pass


def _sheet(doc, note, dx=0.0, dy=0.0):
    """A made-up plan: walls, a porch and the porch's decking note. `dx`,
    `dy` move the whole drawing (a sheet re-plotted off by a little)."""
    doc.new_page(width=1224, height=792)
    p = doc[-1]
    for k in range(6):
        p.draw_rect(fitz.Rect(80 + dx + k * 150, 80 + dy, 200 + dx + k * 150,
                              260 + dy))
    p.draw_rect(fitz.Rect(100 + dx, 400 + dy, 400 + dx, 560 + dy))  # porch
    p.draw_line(fitz.Point(100 + dx, 640 + dy), fitz.Point(1100 + dx,
                                                           640 + dy))
    p.insert_text((120 + dx, 590 + dy), note, fontsize=10)
    p.insert_text((1000 + dx, 760 + dy), "A-101", fontsize=14)


def _sets(tmp_path, dx=14.0, dy=-9.0):
    old, new = fitz.open(), fitz.open()
    _sheet(old, "CEDAR DECKING")
    _sheet(new, "COMPOSITE DECKING", dx, dy)
    annotate.apply_op(old, annotate.new_op("set_scale", 0, ppu=18,
                                           unit="ft"))
    annotate.apply_op(old, annotate.new_op(
        "add_polygon", 0, pts=[[100, 400], [400, 400], [400, 560],
                               [100, 560]],
        measure={"type": "area", "value": 205.0, "unit": "sf",
                 "group": "Porch decking"}))
    po, pn = str(tmp_path / "old.pdf"), str(tmp_path / "new.pdf")
    old.save(po)
    new.save(pn)
    return po, pn


def test_a_moved_sheet_is_lined_up_and_checked(tmp_path):
    po, pn = _sets(tmp_path)
    old, new = fitz.open(po), fitz.open(pn)
    res = overlay.compare(old, new)
    r = res[0]
    a, b, tx, ty = overlay.affine(r["align"])
    assert tx == pytest.approx(14, abs=1.5) and ty == pytest.approx(-9,
                                                                    abs=1.5)
    assert r["align_poor"] is False
    assert overlay.align_note(r).startswith("moved, lined up")
    # only the note changed: the moved walls are not changes
    named = revitems.items(old, new, res)
    assert [it["what"] for it in named] == ["Note"]


def test_a_sheet_that_does_not_line_up_is_named(tmp_path):
    old, new = fitz.open(), fitz.open()
    _sheet(old, "CEDAR DECKING")
    new.new_page(width=1224, height=792)
    pg = new[0]
    for k in range(40):                      # a different drawing
        pg.draw_circle(fitz.Point(60 + k * 27, 100 + (k * 53) % 600), 9)
    pg.insert_text((1000, 760), "A-101", fontsize=14)
    m, poor = overlay.checked_align(old[0], new[0])
    assert poor and m[3] < overlay.ALIGN_OK
    note = overlay.align_note({"old": 0, "new": 0, "align": m,
                               "align_poor": True})
    assert "lines up poorly" in note and "Align Manually" in note


def test_each_change_links_to_its_spot(tmp_path):
    po, pn = _sets(tmp_path)
    old, new = fitz.open(po), fitz.open(pn)
    res = overlay.compare(old, new)
    named = revitems.items(old, new, res)
    out = overlay.overlay_document(old, new, res, items=named)
    toc = out.get_toc(simple=False)
    assert toc[0][0] == 1 and toc[1][0] == 2
    assert toc[1][1] == "1. Note: \u201cCEDAR\u201d \u2192 \u201cCOMPOSITE\u201d"
    dest = toc[1][3]
    spot = fitz.Rect(named[0]["rect"])
    # the bookmark opens near the cloud (PDF destinations run bottom up)
    assert dest["kind"] == fitz.LINK_GOTO
    assert abs(dest["to"].x - (spot.x0 - 36)) < 2
    pg = out[0]
    links = [ln for ln in pg.get_links() if ln["kind"] == fitz.LINK_GOTO]
    assert len(links) == 1 and links[0]["page"] == 0


def test_a_note_only_change_lists_the_takeoff_beside_it(tmp_path):
    po, pn = _sets(tmp_path)
    old, new = fitz.open(po), fitz.open(pn)
    res = overlay.compare(old, new)
    named = revitems.items(old, new, res)
    # the porch's outline didn't move, so on its own it isn't affected
    assert overlay.affected_takeoff(old, res, "old") == []
    got = overlay.affected_takeoff(old, res, "old", named)
    assert len(got) == 1 and got[0]["name"] == "Porch decking"
    assert got[0]["value"] == 205.0
    assert "CEDAR" in got[0]["why"] and "COMPOSITE" in got[0]["why"]
    assert "note changed" in overlay.affected_text(got)
    # a note far from any measurement is not pinned on one
    far = [dict(named[0], rect=[1000, 40, 1100, 60])]
    assert revitems.note_only(old, far, res, "new") == {}


def test_web_compare_says_so(tmp_path):
    """iPhone, iPad, Android and the website: the same checks."""
    from app import webapi
    po, pn = _sets(tmp_path)
    out = str(tmp_path / "cmp.pdf")
    r = webapi.CALLS["compare_overlay"](po, pn, out, open_is_newer=False)
    assert r["rows"][0]["lined_up"].startswith("moved") and \
        r["rows"][0]["poor"] is False
    assert [a["name"] for a in r["affected"]] == ["Porch decking"]
    assert "COMPOSITE" in r["affected"][0]["why"]
    assert len(fitz.open(out).get_toc()) == 2


def test_the_desktop_window(win, tmp_path):
    po, pn = _sets(tmp_path)
    win.open_path(po)
    dlg = win.compare_revisions(pn)
    dlg.run()
    t = dlg.summary.text()
    assert "Porch decking (area) 205.00 sf" in t and "COMPOSITE" in t
