"""Bid Prep > Watch List… (Dec 15; logic: watchlist.py): say once what to
look for in every spec book - a name, the words, and optionally that the
sentence must state a number, dollars, a percent, days or years - and
whether it's for every job or this book only. Save reads the book again
with it."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import watchlist

COLS = ("What to look for", "The words (commas between)", "Must state",
        "And one of these words", "For")
SCOPES = (("company", "Every job"), ("job", "This book only"))


class WatchListDialog(QDialog):
    def __init__(self, parent=None, fingerprint="", store=None, file=None):
        super().__init__(parent)
        self.fp = fingerprint
        self.file = file
        self.store = store if store is not None else watchlist.load(file)
        self.setWindowTitle("Bid Prep Watch List")
        self.resize(1040, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 12)
        intro = QLabel(
            "Say once what to look for. Bid Prep reads every page of the "
            "spec book for it and lists each sentence that states it, with "
            "its section and page - click one to see it highlighted in the "
            "book. Plain word matching: no AI, nothing leaves this PC.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        t = self.table = QTableWidget(0, len(COLS))
        t.setHorizontalHeaderLabels(COLS)
        t.verticalHeader().setVisible(False)
        h = t.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setStretchLastSection(False)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        t.setColumnWidth(0, 200)
        t.setColumnWidth(2, 150)
        t.setColumnWidth(4, 130)
        lay.addWidget(t, 1)
        row = QHBoxLayout()

        def button(text, slot, tip=""):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.clicked.connect(lambda: slot())
            row.addWidget(b)
            return b
        button("Add", self.add, "A new line to fill in")
        button("Remove", self.remove, "Remove the selected line(s)")
        button("Starter List", self.starter,
               "Put back the starter entries (door hardware, warranty "
               "terms, bid bond %, retainage, prevailing wage, testing)")
        button("Import…", self.import_file, "Add a watch list file a "
               "teammate exported")
        button("Export…", self.export_file, "Save this list as a file for "
               "the rest of the team")
        row.addStretch(1)
        self.b_save = button("Save and Read the Book", self.accept)
        self.b_save.setDefault(True)
        button("Cancel", self.reject)
        lay.addLayout(row)
        for e in watchlist.for_book(self.store, self.fp):
            self.add(e)

    # ---- the rows --------------------------------------------------------
    def add(self, e=None):
        e = e or {"name": "", "words": [], "needs": "", "also": [],
                  "scope": "company"}
        t = self.table
        r = t.rowCount()
        t.insertRow(r)
        t.setItem(r, 0, QTableWidgetItem(e.get("name", "")))
        t.setItem(r, 1, QTableWidgetItem(", ".join(e.get("words") or [])))
        need = QComboBox()
        for k, label in watchlist.NEEDS.items():
            need.addItem(label, k)
        need.setCurrentIndex(max(0, need.findData(e.get("needs") or "")))
        t.setCellWidget(r, 2, need)
        t.setItem(r, 3, QTableWidgetItem(", ".join(e.get("also") or [])))
        scope = QComboBox()
        for k, label in SCOPES:
            scope.addItem(label, k)
        scope.setCurrentIndex(max(0, scope.findData(e.get("scope") or
                                                    "company")))
        scope.setEnabled(bool(self.fp))
        t.setCellWidget(r, 4, scope)
        if not e.get("name"):
            t.setCurrentCell(r, 0)
            t.editItem(t.item(r, 0))
        return r

    def remove(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()},
                      reverse=True)
        if not rows and self.table.currentRow() >= 0:
            rows = [self.table.currentRow()]
        for r in rows:
            self.table.removeRow(r)
        return len(rows)

    def starter(self):
        have = {e["name"].lower() for e in self.entries()}
        n = 0
        for e in watchlist.STARTER:
            if e["name"].lower() not in have:
                self.add(dict(e, scope="company"))
                n += 1
        return n

    def entries(self):
        t, out = self.table, []
        for r in range(t.rowCount()):
            def text(c):
                it = t.item(r, c)
                return it.text() if it else ""
            out.append({"name": text(0), "words": text(1),
                        "needs": t.cellWidget(r, 2).currentData(),
                        "also": text(3),
                        "scope": t.cellWidget(r, 4).currentData()})
        return watchlist.clean(out)

    # ---- files -----------------------------------------------------------
    def import_file(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Import a Watch List", "", "Watch list (*.json)")
            if not path:
                return None
        try:
            with open(path, encoding="utf-8") as f:
                got = watchlist.import_text(f.read())
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, "Watch List",
                                f"That file couldn't be read: {e}")
            return None
        have = {e["name"].lower() for e in self.entries()}
        n = 0
        for e in got:
            if e["name"].lower() not in have:
                self.add(e)
                n += 1
        return n

    def export_file(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export the Watch List", "Bid Prep watch list.json",
                "Watch list (*.json)")
            if not path:
                return None
        with open(path, "w", encoding="utf-8") as f:
            f.write(watchlist.export_text(self.entries()))
        return path

    def accept(self):
        missing = []
        t = self.table
        for r in range(t.rowCount()):
            it = t.item(r, 1)
            name = t.item(r, 0)
            if not (it and it.text().strip()) and name and \
                    name.text().strip():
                missing.append(name.text().strip())
        if missing:
            QMessageBox.information(
                self, "Watch List", "Give the words to look for on: " +
                ", ".join(missing) + ".")
            return
        self.store = watchlist.set_book(self.store, self.fp, self.entries())
        try:
            watchlist.save(self.store, self.file)
        except OSError as e:
            QMessageBox.warning(self, "Watch List",
                                f"The list couldn't be saved: {e}")
            return
        super().accept()
