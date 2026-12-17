"""Takeoff > Estimating Link window and Find Estimate Line (Dec 12).

The work is in estlink.py; this is the window: map each takeoff
item to a Estimating Link phase and item once, save the rows (and keep the
file up to date), copy them for pasting, and go from a QS ref on a Job Cost
line back to the markups.
"""
import os

import fitz
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QFileDialog, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import annotate
from . import estlink as SE
from .dmoney import c2 as _c2

COLS = ["Takeoff item", "Unit", "Quantity", "Job Cost phase", "Job Cost item",
        "Description in Job Cost (optional)"]
EDIT = (3, 4, 5)


class EstimatingLinkDialog(QDialog):
    def __init__(self, win, doc, pdf_path=""):
        super().__init__(win)
        self.win, self.doc, self.pdf_path = win, doc, pdf_path or ""
        self.setWindowTitle("Estimating Link")
        self.resize(820, 520)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Give each takeoff item its Estimating Link phase and item once "
            "(QuantiSheet remembers them for the next job). Then save the "
            "quantities for Job Cost, or copy them and paste them into Item "
            "Takeoff. Every row carries a QS ref: put it in the Job Cost "
            "description, and Find Estimate Line takes you back to the "
            "markups.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table, 1)
        self.by_sheet = QCheckBox("One row per sheet (Location = the sheet "
                                  "it was measured on)")
        self.by_sheet.setChecked(True)
        lay.addWidget(self.by_sheet)
        self.keep = QCheckBox("Keep the saved file up to date as the "
                              "takeoff changes")
        cur = SE.link_for(self.pdf_path)
        self.keep.setChecked(bool(cur))
        self.keep.setEnabled(bool(self.pdf_path))
        self.keep.toggled.connect(self._keep_toggled)
        lay.addWidget(self.keep)
        self.note = QLabel(f"Kept up to date: {cur}" if cur else "")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: gray;")
        lay.addWidget(self.note)
        b = QHBoxLayout()
        find = QPushButton("Find Estimate Line…")
        find.clicked.connect(lambda: find_line(self.win))
        b.addWidget(find)
        b.addStretch()
        copy = QPushButton("Copy Rows for Job Cost")
        copy.clicked.connect(self.copy_rows)
        b.addWidget(copy)
        save = QPushButton("Save File for Job Cost…")
        save.setDefault(True)
        save.clicked.connect(lambda: self.save())
        b.addWidget(save)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        b.addWidget(close)
        lay.addLayout(b)
        self._fill()
        self.table.itemChanged.connect(self._edited)

    def _fill(self):
        self.table.blockSignals(True)
        gs = SE.groups(self.doc, by_sheet=False)
        self.table.setRowCount(len(gs))
        for r, g in enumerate(gs):
            m = SE.suggest(g["group"], g["csi"], self.doc)
            vals = [g["group"], g["unit"], f"{_c2(g['quantity']):,.2f}",
                    m["phase"], m["item"], m["desc"]]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if c not in EDIT:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 2:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, c, it)
        self.table.blockSignals(False)
        if not gs:
            self.note.setText("There's no takeoff on this drawing yet.")

    def _edited(self, item):
        if item.column() not in EDIT:
            return
        r = item.row()
        txt = [self.table.item(r, c).text() if self.table.item(r, c)
               else "" for c in range(len(COLS))]
        SE.set_mapping(txt[0], txt[3], txt[4], txt[5], doc=self.doc)
        v = getattr(self.win, "_view", None)
        if v is not None and v.doc is self.doc and hasattr(v, "mark_dirty"):
            v.mark_dirty()                  # the mapping is in the job
        self._update_linked()

    def _rows(self):
        return SE.rows(self.doc, self.pdf_path,
                       by_sheet=self.by_sheet.isChecked())

    def copy_rows(self):
        rs, missing = self._rows()
        QApplication.clipboard().setText(SE.paste_text(rs))
        msg = f"Copied {len(rs)} row(s) for Estimating Link."
        if missing:
            msg += (f" {len(missing)} item(s) left out until they have a "
                    "phase and item: " + ", ".join(missing[:5]))
        self.note.setText(msg)
        return len(rs)

    def save(self, path=None):
        if path is None:
            base = os.path.splitext(os.path.basename(self.pdf_path or
                                                     "takeoff.pdf"))[0]
            start = os.path.join(os.path.dirname(self.pdf_path) or
                                 os.path.expanduser("~"),
                                 f"{base} - Estimating Link.xlsx")
            path, _ = QFileDialog.getSaveFileName(
                self, "Save for Estimating Link", start,
                "Excel workbook (*.xlsx);;CSV (*.csv)")
            if not path:
                return None
        try:
            n, missing = SE.write(path, self.doc, self.pdf_path,
                                  by_sheet=self.by_sheet.isChecked())
        except PermissionError:
            QMessageBox.warning(self, "Estimating Link",
                                f"{os.path.basename(path)} is open in "
                                "another program. Close it and save again.")
            return None
        except OSError as e:
            QMessageBox.warning(self, "Estimating Link",
                                f"Couldn't save {path}: {e}")
            return None
        self._last = path
        if self.keep.isChecked() and self.pdf_path:
            SE.set_link(self.pdf_path, path)
        msg = f"Saved {n} row(s) to {path}."
        if missing:
            msg += (f" Not mapped yet (left out): {', '.join(missing[:5])}"
                    + ("…" if len(missing) > 5 else ""))
        self.note.setText(msg)
        return path

    def _keep_toggled(self, on):
        if not self.pdf_path:
            return
        if on:
            path = getattr(self, "_last", None) or SE.link_for(self.pdf_path)
            if not path:
                path = self.save()
            if path:
                SE.set_link(self.pdf_path, path)
                self.note.setText(f"Kept up to date: {path}")
            else:
                self.keep.setChecked(False)
        else:
            SE.set_link(self.pdf_path, None)
            self.note.setText("No longer kept up to date.")

    def _update_linked(self):
        msg = SE.update(self.doc, self.pdf_path)
        if msg:
            self.note.setText(msg)


def open_dialog(win):
    v = getattr(win, "_view", None)
    if v is None or v.doc is None:
        return None
    tab = getattr(win, "_tab", None)
    dlg = EstimatingLinkDialog(win, v.doc, getattr(tab, "path", "") or "")
    dlg.show()
    win._estlink_dlg = dlg
    return dlg


def show_item(win, g):
    """Go to the item's sheet, select its markups and zoom to them."""
    v = getattr(win, "_view", None)
    if v is None or not g or not g.get("refs"):
        return False
    pages = sorted({p for p, _r in g["refs"] if isinstance(p, int)})
    if not pages:
        return False
    page = g["page"] if g.get("page") in pages else pages[0]
    v.go_to(page)
    refs = [r for p, r in g["refs"] if p == page]
    box = None
    for r in refs:
        for a in annotate.find_annots(v.pg, r):
            rr = annotate.from_page(v.pg, fitz.Rect(a.rect))
            box = rr if box is None else box | rr
    found = annotate.find_annots(v.pg, refs[-1])
    v.selected = ({"ref": refs[-1], "rect": list(found[0].rect),
                   "type": found[0].type[1]} if found else None)
    v.multi = refs if len(refs) > 1 else []
    v.update()
    v.selection_changed.emit()
    if box is not None and hasattr(win, "zoom_to_rect"):
        pad = max(box.width, box.height) * 0.25 + 20
        win.zoom_to_rect(fitz.Rect(box.x0 - pad, box.y0 - pad,
                                   box.x1 + pad, box.y1 + pad))
    more = f" (and on sheets {', '.join(str(p + 1) for p in pages if p != page)})" \
        if g.get("page") is None and len(pages) > 1 else ""
    if hasattr(win, "_flash"):
        win._flash(f"{g['group']}: {len(refs)} markup(s) selected on "
                   f"{SE.sheet_label(v.doc, page)}{more}")
    return True


def find_line(win, text=None):
    """Takeoff > Estimating Link > Find Estimate Line: a QS ref (or a
    whole Job Cost description with one in it) -> the markups."""
    v = getattr(win, "_view", None)
    if v is None or v.doc is None:
        return False
    if text is None:
        text, ok = QInputDialog.getText(
            win, "Find Estimate Line",
            "Paste the QS ref from the Estimating Link line (QS-xxxxxx), or "
            "the whole description:")
        if not ok:
            return False
    ref = SE.parse_ref(text)
    g = SE.find(v.doc, ref) if ref else None
    if g is None:
        if hasattr(win, "_flash"):
            win._flash("No QS ref found in that." if not ref else
                       f"{ref} isn't on this drawing (was it measured on "
                       "another set, or deleted?)")
        return False
    return show_item(win, g)


def drill_after_open(win, pdf_path):
    """A quantisheet:// link with a ref opened this drawing: go there."""
    ref = SE.take_drill(pdf_path)
    if ref:
        QTimer.singleShot(400, lambda: find_line(win, ref))
    return ref
