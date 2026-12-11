"""Merge another company's marked-up copy: only what is new comes in
(made-up drawings and markups)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz                                                   # noqa: E402

from app import annotate, review_merge as rm                  # noqa: E402
from test_gui import win, qapp, ANSWERS                       # noqa: E402,F401


def _set(pages=2):
    d = fitz.open()
    for _ in range(pages):
        d.new_page(width=800, height=600)
    return d


def _mark(doc, pno, x, text="", kind="rect"):
    if kind == "rect":
        op = annotate.new_op("add_rect", pno, rect=[x, 100, x + 60, 160])
    else:
        op = annotate.new_op("add_note", pno, pt=[x, 300], text=text)
    annotate.apply_op(doc, op)


def _count(doc):
    return sum(1 for p in range(doc.page_count)
               for a in annotate.iter_annots(doc[p]))


def _copy(doc, tmp_path, name="theirs.pdf"):
    path = str(tmp_path / name)
    doc.save(path)
    return fitz.open(path)


def test_only_new_markups_come_in(tmp_path):
    mine = _set()
    _mark(mine, 0, 100)
    _mark(mine, 1, 200, "Verify in field", kind="text")
    theirs = _copy(mine, tmp_path)            # they got my marked-up set
    _mark(theirs, 0, 400)                     # and added two of their own
    _mark(theirs, 1, 500, "Sub: conflict with duct", kind="text")
    c = rm.compare(mine, theirs)
    assert (c["new"], c["same"], c["extra_pages"]) == (2, 2, 0)
    assert c["pages"] == [{"page": 0, "new": 1, "same": 1},
                          {"page": 1, "new": 1, "same": 1}]
    assert "2 new markup(s) on 2 sheet(s)." in rm.summary(c)
    assert "2 are already on your set" in rm.summary(c)
    marks = rm.new_marks(mine, theirs, rm.layer_name("Dig Co"))
    assert len(marks) == 2
    assert all(m[1] == "import_annots" and
               m[2]["layer"] == "Review: Dig Co" for m in marks)
    for pno, kind, payload in marks:
        annotate.apply_op(mine, annotate.new_op(kind, pno, **payload))
    assert _count(mine) == 4
    # merging the same copy again adds nothing
    assert rm.compare(mine, theirs)["new"] == 0
    assert rm.new_marks(mine, theirs) == []


def test_restyled_copy_still_matches_and_moved_one_is_new(tmp_path):
    mine = _set(1)
    _mark(mine, 0, 100)
    theirs = _copy(mine, tmp_path)
    page = theirs[0]
    a = next(annotate.iter_annots(page))
    a.set_colors(stroke=(0, 0, 1))
    a.update()
    assert rm.compare(mine, theirs)["new"] == 0
    moved = _set(1)
    _mark(moved, 0, 130)
    assert rm.compare(mine, moved) == {
        "pages": [{"page": 0, "new": 1, "same": 0}], "new": 1, "same": 0,
        "extra_pages": 0}


def test_longer_copy_is_said(tmp_path):
    mine = _set(1)
    theirs = _set(3)
    _mark(theirs, 0, 100)
    _mark(theirs, 2, 100)
    c = rm.compare(mine, theirs)
    assert c["new"] == 1 and c["extra_pages"] == 2
    assert "2 more page(s)" in rm.summary(c)
    assert rm.layer_name("  ") == "Review: other company"


def test_merge_in_the_window(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: said.append(a[2]))
    v = win._view
    theirs = fitz.open()
    for p in range(v.doc.page_count):
        r = v.doc[p].rect
        theirs.new_page(width=r.width, height=r.height)
    _mark(theirs, 0, 100)
    _mark(theirs, 0, 300, "By others", kind="text")
    path = str(tmp_path / "theirs.pdf")
    theirs.save(path)
    before = _count(v.doc)
    assert rm.merge(win, path, company="Volt LLC") == 2
    assert _count(v.doc) == before + 2
    assert rm.merge(win, path, company="Volt LLC") == 0
    assert "Nothing new" in said[-1]
    assert _count(v.doc) == before + 2
    assert win.command("Merge Another Company's Markups") is not None
