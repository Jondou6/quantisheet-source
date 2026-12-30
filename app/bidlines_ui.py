"""Bid Tools > Bid Form Lines: Where Each Comes From (Dec 30, gap 37):
each line of the owner's bid form tagged from drawings, from spec, by a
sub or not ours, with the untagged lines flagged (bidlines.py)."""
import fitz
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import bidlines as BL

COLS = ["Item", "Description", "Unit", "Qty", "Comes from", "Takeoff item",
        "Sub", "Note", "To do"]


def _ro(v):
    it = QTableWidgetItem("" if v is None else str(v))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


class BidLinesDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.lines, self.rows = [], []
        self.setWindowTitle("Bid Form Lines: Where Each Comes From")
        self.resize(1150, 620)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Say where each line of the owner's bid form gets its number: "
            "from the drawings (a takeoff item), from the spec, from a sub, "
            "or not ours (an allowance, owner-furnished, NIC). Suggestions "
            "are in italics until you confirm them; untagged lines are red, "
            "and Bid Form Autopilot's last check counts them.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        for text, fn in (("Read From This Set", lambda: self.read_from(None)),
                         ("Read From a Bid Form PDF…", self.read_file),
                         ("Confirm All Suggestions", self.confirm_all)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, f=fn: f())
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.Stretch)
        lay.addWidget(self.table, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b = bb.addButton("Save Tags", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.save())
        b = bb.addButton("Export to Excel…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.export())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        saved = BL.read(self.doc)["lines"]
        if saved:
            self.lines = saved
            self.fill()
        else:
            self.read_from(None, quiet=True)

    @property
    def doc(self):
        return self.win._view.doc

    def read_from(self, other, quiet=False):
        src = other if other is not None else self.doc
        self.lines = BL.read_lines(src)
        if self.lines:
            BL.keep_lines(self.doc, self.lines)
            getattr(self.win, "_doc_edited", lambda: None)()
        elif not quiet:
            QMessageBox.information(self, self.windowTitle(),
                                    "No bid form price table was found.")
        self.fill()
        return self.lines

    def read_file(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Bid Form", "",
                                                  "PDF (*.pdf)")
        if not path:
            return []
        with fitz.open(path) as d:
            return self.read_from(d)

    def fill(self):
        from . import annotate
        names = sorted({it.get("group") or it["type"].title()
                        for it in annotate.totals_items(self.doc,
                                                        all_parts=True)})
        self.rows = BL.rows(self.doc, self.lines)
        t = self.table
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for c, v in enumerate([r["no"], r["desc"], r["unit"],
                                   "" if r["qty"] is None else f"{r['qty']:g}"]):
                t.setItem(i, c, _ro(v))
            cb = QComboBox()
            for k in ("",) + BL.SOURCES:
                cb.addItem(BL.NAMES[k], k)
            cb.setCurrentIndex(max(0, cb.findData(r["source"])))
            if r["why"]:
                cb.setToolTip("Suggested: " + r["why"])
            f = cb.font()
            f.setItalic(r["suggested"])
            cb.setFont(f)
            t.setCellWidget(i, 4, cb)
            ib = QComboBox()
            ib.setEditable(True)
            ib.addItems([""] + names)
            ib.setCurrentText(r["item"])
            t.setCellWidget(i, 5, ib)
            t.setItem(i, 6, QTableWidgetItem(r["sub"]))
            t.setItem(i, 7, QTableWidgetItem(r["note"]))
            p = _ro(r["problem"])
            if r["problem"]:
                p.setForeground(QColor("#b3261e"))
            t.setItem(i, 8, p)
        self.note.setText(BL.summary_text(self.rows))
        return self.rows

    def _tags(self, confirm_all=False):
        out = {}
        for i, r in enumerate(self.rows):
            src = self.table.cellWidget(i, 4).currentData()
            changed = src != r["source"] or r["confirmed"]
            if not (changed or confirm_all) and r["suggested"]:
                continue
            out[r["key"]] = {"source": src,
                             "item": self.table.cellWidget(i, 5)
                             .currentText(),
                             "sub": self.table.item(i, 6).text(),
                             "note": self.table.item(i, 7).text()}
        return out

    def save(self, confirm_all=False):
        BL.set_tags(self.doc, self._tags(confirm_all))
        getattr(self.win, "_doc_edited", lambda: None)()
        return self.fill()

    def confirm_all(self):
        return self.save(confirm_all=True)

    def export(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Bid Form Lines", "Bid form lines.xlsx",
                "Excel (*.xlsx)")
            if not path:
                return None
        from .pdfcore import write_xlsx
        write_xlsx(path, [("Bid Form Lines", BL.export_rows(self.rows))])
        self.note.setText(f"Saved {path}")
        return path


def open_for_window(win, show=True):
    if getattr(getattr(win, "_view", None), "doc", None) is None:
        QMessageBox.information(win, "Bid Form Lines", "Open a drawing "
                                "first.")
        return None
    dlg = BidLinesDialog(win)
    if show:
        dlg.show()
    return dlg


def add_menu(mw, parent):
    mw._act(parent, "Bid Form Lines: Where Each Comes From…", None,
            lambda: open_for_window(mw))
