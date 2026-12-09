"""Organize Pages: reorder, rotate, duplicate, delete as one step."""
import os

import fitz

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate                                     # noqa: E402
from app.organize import (OrganizeDialog, apply_plan,        # noqa: E402
                          extract_plan)
from test_gui import win, qapp                               # noqa: E402,F401


def _doc(path, n=4):
    d = fitz.open()
    for i in range(n):
        d.new_page().insert_text((72, 72), f"PAGE {i + 1}", fontsize=20)
    d.save(path)
    return path


def _texts(doc):
    return [doc[i].get_text().strip() for i in range(doc.page_count)]


def test_apply_plan(tmp_path):
    d = fitz.open(_doc(str(tmp_path / "a.pdf")))
    apply_plan(d, [(2, 0), (0, 90), (0, 0), (3, 0)])
    assert _texts(d) == ["PAGE 3", "PAGE 1", "PAGE 1", "PAGE 4"]
    assert d[1].rotation == 90 and d[2].rotation == 0


def test_organize_dialog(qapp, win, tmp_path):
    path = _doc(str(tmp_path / "org.pdf"))
    win.open_path(path)
    v = win._view
    annotate.apply_op(v.doc, annotate.new_op("set_scale", 3, ppu=18,
                                             unit="ft", name="1/4"))
    dlg = OrganizeDialog(v.doc, win)
    qapp.processEvents()
    assert dlg.list.count() == 4
    dlg.move(3, 0)                                    # page 4 first
    dlg.list.item(1).setSelected(True)                # old page 1
    dlg.rotate(90)
    dlg.duplicate()
    dlg.list.clearSelection()
    dlg.list.item(4).setSelected(True)                # old page 3
    dlg.delete()
    assert [s for s, _r in dlg.plan()] == [3, 0, 0, 1]
    assert win.organize_pages(dialog=dlg) == 4
    assert _texts(v.doc) == ["PAGE 4", "PAGE 1", "PAGE 1", "PAGE 2"]
    assert v.doc[1].rotation == 90
    assert annotate.read_scales(v.doc).get(0)          # scale moved along
    win.undo()
    assert _texts(v.doc) == ["PAGE 1", "PAGE 2", "PAGE 3", "PAGE 4"]
    dlg.close()


def test_extract_plan_saves_the_picked_pages_and_leaves_the_pdf(tmp_path):
    d = fitz.open(_doc(str(tmp_path / "a.pdf"), 5))
    annotate.apply_op(d, annotate.new_op("set_scale", 3, ppu=18, unit="ft",
                                         name="1/4"))
    out = str(tmp_path / "picked.pdf")
    assert extract_plan(d, [(3, 0), (1, 90), (3, 0)], out) == 3
    got = fitz.open(out)
    assert _texts(got) == ["PAGE 4", "PAGE 2", "PAGE 4"]
    assert got[1].rotation == 90 and got[0].rotation == 0
    scales = annotate.read_scales(got)
    assert scales.get(0) and scales.get(2) and not scales.get(1)
    got.close()
    assert _texts(d) == [f"PAGE {i}" for i in range(1, 6)]   # untouched
    assert d[1].rotation == 0


def test_extract_plan_wont_save_over_the_open_pdf(tmp_path):
    import pytest
    path = _doc(str(tmp_path / "a.pdf"))
    d = fitz.open(path)
    with pytest.raises(ValueError, match="different name"):
        extract_plan(d, [(0, 0)], path)
    with pytest.raises(ValueError, match="Select"):
        extract_plan(d, [], str(tmp_path / "b.pdf"))
    d.close()
    assert fitz.open(path).page_count == 4


def test_organize_dialog_extract_button(qapp, win, tmp_path):
    """Extract in Organize Pages: the selected pages, as shown (moved and
    turned, before Apply), go to a new PDF; the open one isn't changed."""
    from PySide6.QtWidgets import QPushButton
    path = _doc(str(tmp_path / "org.pdf"), 6)
    win.open_path(path)
    v = win._view
    dlg = OrganizeDialog(v.doc, win)
    qapp.processEvents()
    assert "Extract" in [b.text() for b in dlg.findChildren(QPushButton)]
    dlg.move(5, 0)                                    # page 6 first
    dlg.list.clearSelection()
    dlg.list.item(0).setSelected(True)                # old page 6
    dlg.rotate(90)
    dlg.list.item(3).setSelected(True)                # old page 3
    out = str(tmp_path / "two.pdf")
    assert dlg.extract(out) == out
    assert "Saved 2 pages to two.pdf" in dlg.info.text()
    got = fitz.open(out)
    assert _texts(got) == ["PAGE 6", "PAGE 3"]
    assert got[0].rotation == 90 and got[1].rotation == 0
    got.close()
    # nothing selected: says so, saves nothing
    dlg.list.clearSelection()
    assert dlg.extract(str(tmp_path / "none.pdf")) is None
    assert not (tmp_path / "none.pdf").exists()
    # the open PDF is as it was, and the plan is still there to Apply
    assert _texts(v.doc) == [f"PAGE {i}" for i in range(1, 7)]
    assert [s for s, _r in dlg.plan()] == [5, 0, 1, 2, 3, 4]
    dlg.close()
