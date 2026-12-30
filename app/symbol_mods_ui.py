"""Takeoff > Split Counts by Symbol Letters (Dec 29, gap 29): the counts
already on the drawings, split by the letters in or beside each symbol -
WP, GFCI and the like as their own items, J and S as junction boxes and
switches instead of receptacles (symbol_mods.py). Tick what to move;
Apply is one undoable step."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView,
                               QLabel, QMessageBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import symbol_mods as SM


class SymbolLettersDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.rows, self.moves = [], []
        self.setWindowTitle("Split Counts by Symbol Letters")
        self.resize(900, 460)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "The letters written in or beside each counted symbol: a "
            "modifier (WP, GFCI, TR, IG, USB, +48\") makes it its own item; "
            "a device letter (J, S, S3, $, T, OS) means it is that device, "
            "not the one it was counted as. The set's legends and "
            "abbreviation lists add their own letters.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Move", "Counted as",
                                              "Becomes", "Why"])
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        lay.addWidget(self.table, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.b_apply = bb.addButton("Apply", QDialogButtonBox.AcceptRole)
        self.b_apply.clicked.connect(lambda: self.apply())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def run(self):
        doc = self.win._view.doc
        self.rows = SM.plan(doc)
        self.moves = SM.summary(self.rows)
        t = self.table
        t.setRowCount(len(self.moves))
        for i, m in enumerate(self.moves):
            vals = ["", m["old"], m["new"], f"{m['n']} - {m['why']}"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 0:
                    it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                    it.setCheckState(Qt.Checked)
                else:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                t.setItem(i, c, it)
        self.b_apply.setEnabled(bool(self.moves))
        self.note.setText(
            f"{len(self.rows)} counted symbol(s) carry letters that change "
            f"them." if self.rows else "No count on the drawings carries "
            "a modifier or device letter in or beside its symbol.")
        return self.moves

    def apply(self):
        only = {(m["old"], m["new"]) for i, m in enumerate(self.moves)
                if self.table.item(i, 0).checkState() == Qt.Checked}
        marks = SM.marks(self.rows, only)
        if not marks:
            return 0
        n = self.win._view.apply_marks(marks)
        self.win._flash(f"Moved {len(marks)} count(s) to their own items. "
                        f"Ctrl+Z puts them back.")
        self.accept()
        return len(marks) if n else 0


def open_for_window(win, show=True):
    if getattr(getattr(win, "_view", None), "doc", None) is None:
        QMessageBox.information(win, "Split Counts by Symbol Letters",
                                "Open a drawing first.")
        return None
    dlg = SymbolLettersDialog(win)
    if show:
        dlg.show()
    dlg.run()
    return dlg


def add_menu(mw, parent):
    mw._act(parent, "Split Counts by Symbol Letters (WP, GFCI, J, S)…",
            None, lambda: open_for_window(mw))
