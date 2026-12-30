"""Revision changes as named items (Dec 29, gap 18): each change area of
Compare Revisions gets a number and a name with its old and new value,
numbered clouds with a summary beside the sheet, and the changes the
architect didn't cloud or the change list doesn't name."""
import math
import os
import sys

import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("cv2")

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))

from app import overlay, revitems, webapi_pdf  # noqa: E402

try:
    from test_gui import ANSWERS, qapp, win  # noqa: E402,F401
except Exception:                                         # noqa: BLE001
    pass


def _cloud(page, rect, bumps=14):
    """A revision cloud drawn into the drawing: a ring of small arcs."""
    sh = page.new_shape()
    cx, cy = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
    rx, ry = rect.width / 2, rect.height / 2
    pts = [fitz.Point(cx + rx * math.cos(2 * math.pi * k / bumps),
                      cy + ry * math.sin(2 * math.pi * k / bumps))
           for k in range(bumps + 1)]
    for a, b in zip(pts, pts[1:]):
        mid = fitz.Point((a.x + b.x) / 2, (a.y + b.y) / 2)
        out = fitz.Point(mid.x + (mid.x - cx) * 0.15,
                         mid.y + (mid.y - cy) * 0.15)
        sh.draw_bezier(a, out, out, b)
    sh.finish(color=(0, 0, 0), width=0.8)
    sh.commit()


def _sheet(doc, number, dim="12'-0\"", note=None, tag="104A", wall=False,
           cloud=False):
    page = doc.new_page(width=792, height=612)
    sh = page.new_shape()
    sh.draw_rect(fitz.Rect(30, 30, 760, 580))
    sh.draw_rect(fitz.Rect(100, 100, 400, 300))
    if wall:
        sh.draw_line(fitz.Point(450, 400), fitz.Point(650, 400))
        sh.draw_line(fitz.Point(450, 404), fitz.Point(650, 404))
    sh.finish(color=(0, 0, 0), width=1)
    sh.commit()
    page.insert_text((230, 95), dim, fontsize=9)
    if tag:
        page.insert_text((150, 200), tag, fontsize=9)
    if note:
        page.insert_text((450, 150), note, fontsize=9)
    if cloud:
        _cloud(page, fitz.Rect(200, 70, 300, 110))
    page.insert_text((640, 560), number, fontsize=16)
    return page


def _issues(tmp_path):
    a = fitz.open()
    _sheet(a, "A-101")
    _sheet(a, "A-102")
    b = fitz.open()
    _sheet(b, "A-101", dim="14'-6\"", note="PROVIDE BLOCKING", tag=None,
           cloud=True)
    _sheet(b, "A-102", wall=True)
    pa, pb = str(tmp_path / "old.pdf"), str(tmp_path / "new.pdf")
    a.save(pa)
    b.save(pb)
    return fitz.open(pa), fitz.open(pb), pa, pb


def test_each_change_gets_a_name_with_old_and_new(tmp_path):
    old, new, _pa, _pb = _issues(tmp_path)
    res = overlay.compare(old, new)
    its = revitems.items(old, new, res)
    names = [i["name"] for i in its if i["sheet"] == "A-101"]
    assert any(n.startswith("Dimension: 12'-0\"") and n.endswith("14'-6\"")
               for n in names), names
    assert any(n == "Note added: \u201cPROVIDE BLOCKING\u201d" for n in names)
    assert any(n == "Tag removed: 104A" for n in names)
    a102 = [i for i in its if i["sheet"] == "A-102"]
    assert a102 and all(i["what"] == "Linework" for i in a102)
    assert any(i["name"] == "Linework added" for i in a102)
    # numbered from 1 on each sheet
    assert sorted(i["n"] for i in its if i["sheet"] == "A-101") == \
        list(range(1, len(names) + 1))


def test_kinds():
    assert revitems.what_kind("14'-6\"") == "Dimension"
    assert revitems.what_kind("EL. 102.50") == "Level"
    assert revitems.what_kind("D-104") == "Tag"
    assert revitems.what_kind("PROVIDE BLOCKING") == "Note"
    assert revitems.what_kind("") == "Linework"


def test_numbered_clouds_and_a_summary_beside_the_sheet(tmp_path):
    old, new, _pa, _pb = _issues(tmp_path)
    res = overlay.compare(old, new)
    its = revitems.items(old, new, res)
    marks = revitems.ops(new, its, "new")
    p0 = [m for m in marks if m[0] == 0]
    clouds = [m for m in p0 if m[1] == "add_cloud"]
    nums = [m for m in p0 if m[1] == "add_text"]
    box = [m for m in p0 if m[1] == "add_textbox"]
    assert len(clouds) == len(nums) == len([i for i in its
                                            if i["new_page"] == 0])
    assert [m[2]["text"] for m in nums] == \
        [str(k) for k in range(1, len(nums) + 1)]
    assert clouds[0][2]["note"].startswith("1. ")
    assert len(box) == 1
    text = box[0][2]["text"]
    assert text.startswith("Revision changes - A-101")
    assert "Tag removed: 104A" in text
    # the marks go on through the normal markup ops
    from app import annotate
    for pno, kind, p in marks:
        assert annotate.apply_op(new, annotate.new_op(kind, pno, **p))
    subj = [(a.info or {}).get("subject") for a in new[0].annots()]
    assert subj.count(overlay.CHANGE_SUBJECT) == len(clouds) + len(nums)
    # on the older issue the rects are moved back through the line-up
    om = revitems.ops(old, its, "old", res)
    assert len(om) == len(marks)


def test_changes_the_architect_did_not_cloud(tmp_path):
    old, new, _pa, _pb = _issues(tmp_path)
    clouds = revitems.architect_clouds(new[0])
    assert len(clouds) == 1
    res = overlay.compare(old, new)
    its = revitems.items(old, new, res)
    nc = revitems.not_clouded(new, its)
    dim = next(i for i in its if i["what"] == "Dimension")
    assert dim not in nc                       # under the cloud
    assert any(i["what"] == "Note" for i in nc)    # not clouded
    assert any(i["sheet"] == "A-102" for i in nc)


def test_sheets_missing_from_the_change_list(tmp_path):
    old, new, _pa, _pb = _issues(tmp_path)
    res = overlay.compare(old, new)
    its = revitems.items(old, new, res)
    text = "ADDENDUM 2\n1. Sheet A101: revised room dimension.\n"
    got = revitems.missing(its, res, text)
    assert got["sheets"] == ["A-102"]
    assert got["items"] and all(i["sheet"] == "A-102" for i in got["items"])
    assert revitems.missing(its, res, "A-101 and A.102")["sheets"] == []
    rep = revitems.check(new, its, res, text)
    rows = revitems.export_rows(its, rep)
    assert rows[0][-2:] == ["Clouded on the drawing", "On the change list"]
    assert {r[-1] for r in rows[1:]} == {"Yes", "No"}


def test_change_list_from_a_pdf(tmp_path):
    d = fitz.open()
    d.new_page().insert_text((72, 72), "Revised sheets: A-101, M-201")
    p = str(tmp_path / "narrative.pdf")
    d.save(p)
    assert revitems.listed_sheets(revitems.change_list_text(p)) == \
        {"A101", "M201"}


def test_web_compare_names_the_changes(tmp_path):
    _old, _new, pa, pb = _issues(tmp_path)
    out = str(tmp_path / "out.pdf")
    lst = str(tmp_path / "list.pdf")
    d = fitz.open()
    d.new_page().insert_text((72, 72), "Changed: A-101")
    d.save(lst)
    r = webapi_pdf.compare_overlay(pb, pa, out, open_is_newer=True,
                                   change_list=lst)
    assert any(i["name"] == "Tag removed: 104A" for i in r["items"])
    assert r["missing"]["sheets"] == ["A-102"]
    assert r["not_clouded"] >= 1
    doc = fitz.open(out)
    subj = [(a.info or {}).get("subject") for a in doc[0].annots()]
    assert revitems.SUMMARY_TITLE in subj
    # Check Against Change List afterwards, as the web page does
    got = webapi_pdf.compare_change_list(pb, lst, other=pa)
    assert got["sheets"] == ["A-102"]
    assert got["items"][0].startswith("A-102 #1 Linework")


def test_web_slip_sheet_numbers_the_clouds(tmp_path):
    _old, _new, pa, pb = _issues(tmp_path)
    out = str(tmp_path / "slipped.pdf")
    webapi_pdf.slip_sheet(pa, pb, out, label="Rev 1",
                          other_label="Rev 2")
    doc = fitz.open(out)
    notes = [(a.info or {}).get("content", "") for a in doc[0].annots()]
    assert any(n.startswith("Changed in Rev 2 - 1. ") for n in notes)



def test_changes_list_in_the_compare_window(win, tmp_path):
    """Desktop: Compare Revisions > Changes List names every change; Cloud
    Changes on This Document numbers the clouds and puts the summary beside
    the sheet."""
    _old, _new, pa, pb = _issues(tmp_path)
    win.open_path(pb)                         # this is the newer issue
    dlg = win.compare_revisions(pa)
    dlg.is_older.setChecked(True)             # the other file is older
    assert dlg.run()
    assert dlg.b_items.isEnabled()
    cl = dlg.changes_list(show=False)
    names = [cl.table.item(r, 2).text() for r in range(cl.table.rowCount())]
    assert "Tag removed: 104A" in names
    rep = cl.check("Revised: A-101")
    assert rep["not_listed"]["sheets"] == ["A-102"]
    assert "Not on the change list: A-102" in cl.head.text()
    out = cl.export(str(tmp_path / "changes.xlsx"))
    assert os.path.exists(out)
    assert cl.go(0) == 0
    dlg.only_new.setChecked(False)
    n = dlg.cloud()
    assert n == len(names)
    annots = list(win._view.doc[0].annots())
    assert any((a.info or {}).get("subject") == revitems.SUMMARY_TITLE
               for a in annots)
    assert any((a.info or {}).get("content", "").startswith(
        "Changed since") and ". Tag removed: 104A" in a.info["content"]
        for a in annots)
    win.undo()
