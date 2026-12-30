"""The Changes List (Dec 29, gap 18): every change Compare Revisions found,
named with its old and new value (revitems.py), opened from the Compare
Revisions window. Double-click a row to go to that change; Check Against
Change List reads the addendum narrative or revision list and says which
changes it doesn't name, and which the architect didn't cloud."""
import csv
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import revitems

COLS = ["Sheet", "#", "Change", "Old", "New", "Clouded on the drawing",
        "On the change list"]


class RevisionItemsDialog(QDialog):
    def __init__(self, compare, items, new_doc, results, side="new"):
        super().__init__(compare)
        self.cmp = compare
        self.items = list(items or [])
        self.new_doc = new_doc
        self.results = results
        self.side = side
        self.report = None
        self.setWindowTitle("Changes List")
        self.resize(900, 520)
        lay = QVBoxLayout(self)
        self.head = QLabel()
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(self.go)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        b = QPushButton("Check Against Change List\u2026")
        b.setToolTip("Pick the addendum narrative or revision list (PDF), "
                     "or paste it: QuantiSheet lists the changed sheets it "
                     "doesn't name and the changes no revision cloud "
                     "covers")
        b.clicked.connect(lambda: self.check())
        row.addWidget(b)
        b = QPushButton("Export\u2026")
        b.clicked.connect(lambda: self.export())
        row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.report = revitems.check(new_doc, self.items, results, None)
        self.fill()

    def fill(self):
        rows = revitems.export_rows(self.items, self.report)[1:]
        self.table.setRowCount(len(rows))
        for r, vals in enumerate(rows):
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if v == "No":
                    it.setForeground(Qt.red)
                self.table.setItem(r, c, it)
        nc = len((self.report or {}).get("not_clouded") or [])
        text = (f"{len(self.items)} change(s), each numbered on its sheet as "
                "the clouds and the summary beside the sheet are. "
                f"{nc} sit under no revision cloud on the newer drawing.")
        nl = (self.report or {}).get("not_listed")
        if nl is not None:
            text += (" The change list names every changed sheet."
                     if not nl["sheets"] else
                     f" Not on the change list: {', '.join(nl['sheets'])}.")
        self.head.setText(text + " Double-click a change to go to it.")

    def go(self, row, _col=0):
        if not 0 <= row < len(self.items):
            return None
        it = self.items[row]
        if self.side == "old":
            it = revitems.on_older(it, self.results)
        pno = it["new_page"] if self.side == "new" else it["old_page"]
        view = self.cmp.view
        if pno is None:
            return None
        view.go_to(pno)
        return pno

    def check(self, source=None):
        """`source`: a PDF path or the change list's text (asked for when
        not given)."""
        if source is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Change list (addendum narrative or revision list)",
                "", "PDF (*.pdf);;All files (*)")
            if path:
                source = path
            else:
                text, ok = QInputDialog.getMultiLineText(
                    self, "Change list", "Or paste the change list:")
                if not ok or not text.strip():
                    return None
                source = text
        try:
            text = revitems.change_list_text(source)
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, "Change list", str(e))
            return None
        self.report = revitems.check(self.new_doc, self.items, self.results,
                                     text)
        self.fill()
        return self.report

    def export(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Changes List", "Revision changes.xlsx",
                "Excel (*.xlsx);;CSV (*.csv)")
            if not path:
                return None
        rows = revitems.export_rows(self.items, self.report)
        if path.lower().endswith(".csv"):
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerows(rows)
        else:
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = "Revision changes"
            for r in rows:
                ws.append(r)
            wb.save(path)
        return os.path.abspath(path)
