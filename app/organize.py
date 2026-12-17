"""Organize Pages: every page as a big thumbnail. Drag to
reorder, select several with Ctrl/Shift, rotate, duplicate or delete
them, then Apply - one undoable step. Extract saves the selected pages
as a new PDF, as they are shown, and leaves this one alone.

The dialog only edits a plan, [(source page, extra rotation)], so Cancel
leaves the document untouched; apply_plan() makes it so.
"""
import logging
import os

import fitz
from PySide6.QtCore import QItemSelectionModel, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QImage, QPixmap, QTransform
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QSlider,
                               QVBoxLayout)

from . import icons, jobdata, safeio

ROLE = Qt.UserRole
log = logging.getLogger(__name__)


def apply_plan(doc, plan):
    """plan: [(source page index, extra rotation in degrees)] in the new
    order. Pages left out are deleted; a page listed twice is copied."""
    if not plan:
        raise ValueError("A document needs at least one page.")
    seen = set()
    order = []
    # each new page takes the scale of the page it came from - copies
    # included. Nov 30, Chief of Staff: keep_scales' "page replaced in the
    # same slot" rule gave a copy the scale of a page deleted in the same
    # Apply, with no warning, and its takeoffs came out wrong.
    scales = jobdata._scales(doc)
    with jobdata.keep_scales(doc):           # (and every embedded file)
        for src, _rot in plan:
            if src in seen:
                doc.fullcopy_page(src, -1)       # a real copy at the end
                order.append(doc.page_count - 1)
            else:
                seen.add(src)
                order.append(src)
        doc.select(order)
    if scales or jobdata._scales(doc):
        jobdata._write_scales(doc, {i: scales[src]
                                    for i, (src, _r) in enumerate(plan)
                                    if src in scales})
    for i, (_src, rot) in enumerate(plan):
        if rot % 360:
            p = doc[i]
            p.set_rotation((p.rotation + rot) % 360)
    return len(plan)


def extract_plan(doc, plan, out_path):
    """Save the pages of `plan` - [(source page index, extra rotation)],
    in that order - as a new PDF at `out_path`. `doc` isn't changed. Each
    page keeps its scale, and the job data comes along, as with Pages >
    Extract Pages. Returns the number of pages saved."""
    if not plan:
        raise ValueError("Select the pages to extract first.")
    own = getattr(doc, "name", "") or ""
    if own and os.path.exists(out_path) and os.path.samefile(own, out_path):
        raise ValueError("That is the PDF open here. Save the extracted "
                         "pages under a different name.")
    scales = jobdata._scales(doc)
    out = fitz.open()
    try:
        for k, (src, rot) in enumerate(plan):
            out.insert_pdf(doc, from_page=src, to_page=src)
            if rot % 360:
                p = out[k]
                p.set_rotation((p.rotation + rot) % 360)
        jobdata.copy_job(doc, out, {})           # the job files
        mine = {k: scales[src] for k, (src, _r) in enumerate(plan)
                if src in scales}
        if mine:                                 # (a copy keeps its scale too)
            jobdata._write_scales(out, mine)
        safeio.atomic_save(out, out_path, garbage=safeio.gc_level(out),
                           deflate=True)
    finally:
        out.close()
    return len(plan)


class PageGrid(QListWidget):
    """The Organize Pages grid. Dragging pages reorders them
    (app/pagedrag.py: Qt's own snap mode only moved the pictures)."""

    def startDrag(self, actions):                         # noqa: N802
        from . import pagedrag
        pagedrag.start_drag(self)

    def dragEnterEvent(self, e):                          # noqa: N802
        from . import pagedrag
        if pagedrag.is_own_drag(self, e):
            e.setDropAction(Qt.MoveAction)
            e.accept()
            return
        e.ignore()

    def dragMoveEvent(self, e):                           # noqa: N802
        from . import pagedrag
        if pagedrag.is_own_drag(self, e):
            super().dragMoveEvent(e)                 # draws the drop line
            e.setDropAction(Qt.MoveAction)
            e.accept()
            return
        e.ignore()

    def dropEvent(self, e):                               # noqa: N802
        from . import pagedrag
        if not pagedrag.is_own_drag(self, e):
            e.ignore()
            return
        to = pagedrag.target_row(self, e.position().toPoint())
        rows = sorted(self.row(it) for it in self.selectedItems())
        e.setDropAction(Qt.MoveAction)
        e.accept()
        self.parent_dialog.move_rows(rows, to)


class OrganizeDialog(QDialog):
    def __init__(self, doc, parent=None, current=0):
        super().__init__(parent)
        self.setWindowTitle("Organize Pages")
        self.doc = doc
        self.resize(1100, 760)
        self._thumbs = {}
        v = QVBoxLayout(self)
        bar = QHBoxLayout()
        for label, icon, fn, tip in (
                ("Rotate Left", "rotate_left", lambda: self.rotate(-90),
                 "Ctrl+["),
                ("Rotate Right", "rotate", lambda: self.rotate(90), "Ctrl+]"),
                ("Duplicate", "duplicate", self.duplicate, "Ctrl+D"),
                ("Delete", "page_delete", self.delete, "Delete"),
                ("Reverse", "redo", self.reverse, ""),
                ("Extract", "extract", self.extract, "Ctrl+E")):
            b = QPushButton(label)
            b.setIcon(icons.icon(icon))
            b.setToolTip(("Save the selected pages as a new PDF"
                          if label == "Extract"
                          else f"{label} the selected pages") +
                         (f" ({tip})" if tip else ""))
            if tip:
                b.setShortcut(tip)
            b.clicked.connect(lambda _c=False, f=fn: f())
            bar.addWidget(b)
        bar.addStretch()
        self.info = QLabel()
        self.info.setObjectName("muted")
        bar.addWidget(self.info)
        bar.addWidget(QLabel("Size"))
        self.size = QSlider(Qt.Horizontal)
        self.size.setRange(90, 320)
        self.size.setValue(170)
        self.size.setFixedWidth(140)
        self.size.valueChanged.connect(self._resize)
        bar.addWidget(self.size)
        v.addLayout(bar)
        self.list = PageGrid()
        self.list.parent_dialog = self
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setResizeMode(QListWidget.Adjust)
        from . import pagedrag
        pagedrag.setup(self.list)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setSpacing(12)
        self.list.setWordWrap(True)
        # not uniform sizes: Qt would size every cell from the first item
        # before its picture arrived, and the pictures drew blank (Chief's
        # user test, Nov 6)
        self.list.model().rowsMoved.connect(self._renumber)
        self.list.itemSelectionChanged.connect(self._status)
        v.addWidget(self.list, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Apply")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        for i in range(doc.page_count):
            self.list.addItem(self._item(i, 0))
        self._resize(self.size.value())
        if 0 <= current < self.list.count():
            self.list.setCurrentRow(current)
        self._renumber()
        self._queue = list(range(doc.page_count))
        QTimer.singleShot(0, self._load_some)

    # ------------------------------------------------------------ items
    def _item(self, src, rot):
        it = QListWidgetItem()
        it.setData(ROLE, (int(src), int(rot)))
        it.setFlags(it.flags() | Qt.ItemIsDragEnabled)
        it.setFlags(it.flags() & ~Qt.ItemIsDropEnabled)
        it.setTextAlignment(Qt.AlignHCenter)
        self._paint(it)
        return it

    def _thumb(self, src):
        pm = self._thumbs.get(src)
        if pm is None:
            page = self.doc[src]
            z = 260 / max(page.rect.width, page.rect.height, 1)
            pix = page.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                         QImage.Format_RGB888).copy()
            pm = self._thumbs[src] = QPixmap.fromImage(img)
        return pm

    def _blank(self, src):
        """A white page the shape of the real one, shown until its picture
        is drawn - never an empty cell."""
        page = self.doc[src]
        w, h = page.rect.width or 1, page.rect.height or 1
        z = 260 / max(w, h)
        pm = QPixmap(max(1, int(w * z)), max(1, int(h * z)))
        pm.fill(Qt.white)
        return pm

    def _paint(self, it, load=False):
        src, rot = self._data(it)
        try:
            pm = (self._thumb(src) if load or src in self._thumbs
                  else self._blank(src))
        except Exception:                                 # noqa: BLE001
            log.warning("page %s thumbnail failed", src + 1, exc_info=True)
            pm = self._blank(src)
        if rot % 360:
            pm = pm.transformed(QTransform().rotate(rot))
        it.setIcon(QIcon(pm))
        px = self.list.iconSize().width() if hasattr(self, "list") else 170
        it.setSizeHint(QSize(px + 26, px + 52))

    @staticmethod
    def _data(it):
        """(source page, rotation) - Qt may hand a stored tuple back as a
        list, which never equals the tuple plan()'s callers compare with."""
        src, rot = it.data(ROLE)
        return int(src), int(rot)

    def release(self):
        """Free the page pictures and the window itself (it was made with
        the main window as its parent, which would otherwise keep it, and
        every thumbnail in it, until QuantiSheet closes)."""
        self._queue = []
        self._closed = True
        self._thumbs.clear()
        try:
            self.list.clear()
        except RuntimeError:
            pass
        self.setParent(None)
        self.deleteLater()

    def done(self, result):                               # noqa: D401
        """Closing stops the thumbnails still waiting to be drawn (Nov 30,
        Chief of Staff: on a big PDF they went on loading after the window
        closed, then failed)."""
        self._queue = []
        self._closed = True
        super().done(result)

    def _load_some(self):
        """Render thumbnails a few at a time so big sets open at once."""
        if getattr(self, "_closed", False):
            return
        try:
            self.list.count()
        except RuntimeError:                     # the window is gone
            return
        for _ in range(6):
            if not self._queue or getattr(self, "_closed", False):
                return
            src = self._queue.pop(0)
            for it in self.items():
                if self._data(it)[0] == src:
                    self._paint(it, load=True)
        self.list.viewport().update()
        QTimer.singleShot(0, self._load_some)

    def items(self):
        return [self.list.item(i) for i in range(self.list.count())]

    def plan(self):
        return [self._data(it) for it in self.items()]

    def _resize(self, px):
        self.list.setIconSize(QSize(px, px))
        self.list.setGridSize(QSize(px + 26, px + 52))
        for it in self.items():
            it.setSizeHint(QSize(px + 26, px + 52))

    def _renumber(self, *_):
        for n, it in enumerate(self.items()):
            src, rot = self._data(it)
            moved = "" if src == n else f"  (was {src + 1})"
            it.setText(f"{n + 1}{moved}")
        self._status()

    def _status(self):
        sel = len(self.list.selectedItems())
        changed = self.plan() != [(i, 0) for i in range(self.doc.page_count)]
        self.info.setText(f"{self.list.count()} pages" +
                          (f" · {sel} selected" if sel > 1 else "") +
                          (" · not applied yet" if changed else ""))

    def _selected(self):
        return sorted(self.list.row(it) for it in self.list.selectedItems())

    # ------------------------------------------------------------ actions
    def rotate(self, deg):
        for r in self._selected():
            it = self.list.item(r)
            src, rot = self._data(it)
            it.setData(ROLE, (src, (rot + deg) % 360))
            self._paint(it, load=True)
        self._status()

    def duplicate(self):
        rows = self._selected()
        for k, r in enumerate(rows):
            src, rot = self._data(self.list.item(r + k))
            self.list.insertItem(r + k + 1, self._item(src, rot))
        self._renumber()

    def delete(self):
        rows = self._selected()
        if len(rows) >= self.list.count():
            self.info.setText("A document needs at least one page.")
            return
        for r in reversed(rows):
            self.list.takeItem(r)
        self._renumber()

    def reverse(self):
        rows = self._selected() or list(range(self.list.count()))
        data = [self._data(self.list.item(r)) for r in rows]
        for r, d in zip(rows, reversed(data)):
            it = self.list.item(r)
            it.setData(ROLE, d)
            self._paint(it, load=d[0] in self._thumbs)
        self._renumber()

    def extract(self, out=None):
        """Save the selected pages as a new PDF, in the order and turned
        the way they are shown here. The PDF being organized isn't
        changed, and nothing here needs Apply first. Returns the file's
        path, or None."""
        rows = self._selected()
        if not rows:
            self.info.setText("Select the pages to extract first.")
            return None
        picked = [self._data(self.list.item(r)) for r in rows]
        if not out:
            base = os.path.splitext(getattr(self.doc, "name", "") or
                                    "document")[0]
            out, _ = QFileDialog.getSaveFileName(
                self, "Extract Pages", f"{base}_pages.pdf", "PDF (*.pdf)")
            if not out:
                return None
        try:
            n = extract_plan(self.doc, picked, out)
        except Exception as e:                            # noqa: BLE001
            log.warning("extract pages failed", exc_info=True)
            self.info.setText(f"Not saved: {e}")
            return None
        self.info.setText(f"Saved {n} page{'s' if n != 1 else ''} to "
                          f"{os.path.basename(out)}")
        return out

    def move(self, row, to):
        """Move one page so it ends up at row `to`."""
        it = self.list.takeItem(row)
        self.list.insertItem(to, it)
        self._renumber()

    def move_rows(self, rows, to):
        """What a drag does: the pages at `rows` go before row `to` (as
        they stood before the move), still in their order and selected."""
        from . import pagedrag
        n = self.list.count()
        order = pagedrag.new_order(n, rows, to)
        if order == list(range(n)):
            return False
        items = [self.list.takeItem(0) for _ in range(n)]
        for r in order:
            self.list.addItem(items[r])
        self.list.clearSelection()
        moved = set(rows)
        for new, old in enumerate(order):
            if old in moved:
                self.list.item(new).setSelected(True)
        self.list.setCurrentRow(order.index(sorted(moved)[0]),
                                QItemSelectionModel.NoUpdate)
        self._renumber()
        return True
