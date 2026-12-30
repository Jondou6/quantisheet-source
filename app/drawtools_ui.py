"""Desktop side of the small drawing tools (gap 22, Dec 29): Copy Snippet,
Paste Snippet at True Scale and Door Symbol. The work is in snippet.py and
doorsym.py, which the web build calls too.

The viewer's "snippet_copy" (a box), "paste_snippet" (a click) and "door"
(a drag across the opening) tools come here when they finish.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QMimeData
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLabel, QLineEdit)

from . import annotate, doorsym, snippet

log = logging.getLogger(__name__)
_DOOR = {"width": "3'-0\"", "double": False, "hinge": "a", "side": 1,
         "angle": 90.0}


def copy_area(view, rect):
    """The viewer's snippet_copy tool: box (screen coordinates) -> the
    clipboard, as a vector snippet and as a picture for other apps."""
    try:
        snip = snippet.copy(view.doc, view.page,
                            annotate.to_page(view.pg, rect),
                            name=f"page {view.page + 1}")
    except ValueError as e:
        view.status.emit(str(e))
        return 0
    md = QMimeData()
    md.setData(snippet.MIME, snippet.to_mime(snip))
    try:
        from PySide6.QtGui import QImage
        pix = view.pg.get_pixmap(dpi=150, clip=rect, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                     QImage.Format_RGB888).copy()
        md.setImageData(img)
    except Exception:                                     # noqa: BLE001
        log.warning("snippet picture not made", exc_info=True)
    QApplication.clipboard().setMimeData(md)
    sc = "at its scale" if snip.get("ppu") else "(this sheet has no scale)"
    view.status.emit("Snippet copied as vector " + sc + ". Pick Paste "
                     "Snippet at True Scale and click where it goes.")
    return 1


def clipboard_snippet():
    md = QApplication.clipboard().mimeData()
    if md is not None and md.hasFormat(snippet.MIME):
        got = snippet.from_mime(md.data(snippet.MIME))
        if got:
            return got
    return snippet.last()


def paste_at(view, pp):
    """The viewer's paste_snippet tool: a click at `pp` (op coordinates)."""
    snip = clipboard_snippet()
    if not snip:
        view.status.emit("No snippet to paste: pick Copy Snippet and drag a "
                         "box first.")
        return 0
    try:
        op, note = snippet.paste_op(snip, view.doc, view.page, (pp.x, pp.y))
    except ValueError as e:
        view.status.emit(str(e))
        return 0
    done = view.apply_marks([op])
    view.status.emit(note)
    return done


class DoorDialog(QDialog):
    def __init__(self, parent, drag_ft=None):
        super().__init__(parent)
        self.setWindowTitle("Door Symbol")
        f = QFormLayout(self)
        tip = ("Width of the door (3'-0\", 36\", 900 mm)." if drag_ft is None
               else f"Your drag measured {doorsym.ft_in(drag_ft)}.")
        f.addRow(QLabel(tip))
        self.width = QLineEdit(_DOOR["width"] if drag_ft is None
                               else doorsym.ft_in(drag_ft))
        f.addRow("Width:", self.width)
        self.kind = QComboBox()
        self.kind.addItems(["Single", "Pair (double)"])
        self.kind.setCurrentIndex(1 if _DOOR["double"] else 0)
        f.addRow("Door:", self.kind)
        self.hinge = QComboBox()
        self.hinge.addItems(["Where the drag started", "Where it ended"])
        self.hinge.setCurrentIndex(1 if _DOOR["hinge"] == "b" else 0)
        f.addRow("Hinge:", self.hinge)
        self.side = QComboBox()
        self.side.addItems(["To the left of the drag",
                            "To the right of the drag"])
        self.side.setCurrentIndex(0 if _DOOR["side"] >= 0 else 1)
        f.addRow("Swings:", self.side)
        self.angle = QDoubleSpinBox()
        self.angle.setRange(15, 180)
        self.angle.setValue(_DOOR["angle"])
        self.angle.setSuffix("\u00b0")
        f.addRow("Opens:", self.angle)
        self.keep = QCheckBox("Same settings next time")
        self.keep.setChecked(True)
        f.addRow(self.keep)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return {"width": self.width.text(),
                "double": self.kind.currentIndex() == 1,
                "hinge": "b" if self.hinge.currentIndex() == 1 else "a",
                "side": 1 if self.side.currentIndex() == 0 else -1,
                "angle": self.angle.value()}


def place_door(view, pa, pb, values=None):
    """The viewer's door tool: a drag from `pa` to `pb` (op coordinates)
    across the opening. `values` skips the dialog (tests)."""
    a, b = (pa.x, pa.y), (pb.x, pb.y)
    if values is None:
        dlg = DoorDialog(view, doorsym.drag_width_ft(view.doc, view.page,
                                                     a, b))
        if dlg.exec() != QDialog.Accepted:
            return 0
        values = dlg.values()
        if dlg.keep.isChecked():
            _DOOR.update(values)
    wft = doorsym.parse_width(values.get("width"))
    color = tuple(view.style.get("color") or (0, 0, 0))
    op, note = doorsym.op(view.doc, view.page, a, b, wft,
                          values.get("double"), values.get("hinge", "a"),
                          values.get("side", 1), values.get("angle", 90),
                          color, view.style.get("width") or 1.0)
    done = view.apply_marks([op])
    view.status.emit(note or op[2]["subject"] + " drawn.")
    return done


def add_menu(mw, edit, markup=None):
    """Edit > Copy Snippet / Paste Snippet at True Scale, and Markup >
    Door Symbol."""
    mw._act(edit, "Copy Snippet (Vector, Keeps Scale)", None,
            lambda: mw.set_tool("snippet_copy"))
    mw._act(edit, "Paste Snippet at True Scale", None,
            lambda: mw.set_tool("paste_snippet"))
    if markup is not None:
        mw._act(markup, "Door Symbol (Drag Across the Opening)", None,
                lambda: mw.set_tool("door"))
