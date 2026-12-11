"""Count Fittings on Drawn Runs (Takeoff menu, Dec 10): the bends, tees,
crosses and risers/drops on the length measurements you drew, by name,
with a button that puts each one on the drawing as a count
(runfittings.py does the counting). open_dialog(win)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox,
                               QDialog, QDialogButtonBox, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import runfittings

HEADS = ["Run", "90 bends", "45 bends", "Tees", "Crosses", "Risers / drops",
         "Ends", "Runs drawn"]


class RunFittingsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Count Fittings on Drawn Runs")
        self.resize(820, 460)
        lay = QVBoxLayout(self)
        tip = QLabel(
            "Counts the fittings on the length measurements you drew, by "
            "name: a corner turning about 90 or 45 degrees is a bend, a "
            "run that ends on the side of another with the same name is a "
            "tee, and a run with a Rise set on it is a riser or drop. A "
            "free end (a device, a panel, a cap) is listed, not counted. "
            "A plan can't show offsets or a bend hidden under a symbol, so "
            "check the numbers against the drawing.")
        tip.setWordWrap(True)
        tip.setObjectName("muted")
        lay.addWidget(tip)
        row = QHBoxLayout()
        row.addWidget(QLabel("Count on:"))
        self.scope = QComboBox()
        self.scope.addItems(["This page", "Every page"])
        self.scope.setAccessibleName("Pages to count on")
        self.scope.currentIndexChanged.connect(lambda _i: self.refresh())
        row.addWidget(self.scope)
        row.addStretch(1)
        lay.addLayout(row)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.table = QTableWidget(0, len(HEADS))
        self.table.setAccessibleName("Fittings by run")
        self.table.setHorizontalHeaderLabels(HEADS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.add_btn = QPushButton("Add as Counts")
        self.add_btn.setObjectName("primary")
        self.add_btn.setToolTip(
            "Puts a count on each fitting, named like \"EMT 3/4 - 90 "
            "bend\", so it totals, prices and exports like any count. One "
            "Undo takes them all off.")
        self.add_btn.clicked.connect(self.add)
        bb.addButton(self.add_btn, QDialogButtonBox.ActionRole)
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.clicked.connect(self.copy)
        bb.addButton(self.copy_btn, QDialogButtonBox.ActionRole)
        bb.rejected.connect(self.close)
        lay.addWidget(bb)
        self.result = {"rows": [], "spots": [], "unscaled": []}
        self.refresh()

    def _pages(self):
        v = self.win._view
        return None if self.scope.currentIndex() == 1 else [v.page]

    def refresh(self):
        v = self.win._view
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.result = runfittings.from_doc(v.doc, self._pages())
        finally:
            QApplication.restoreOverrideCursor()
        rows = self.result["rows"]
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["group"]] + [str(r[k]) for k in runfittings.KINDS] + \
                [str(r["ends"]), str(r["runs"])]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i, c, it)
        total = sum(r["total"] for r in rows)
        where = "this page" if self._pages() else "the whole PDF"
        if not rows:
            text = (f"No length measurements with a scale on {where}. Draw "
                    "runs with Length (L) or a Tool Chest tool, each under "
                    "its own name.")
        else:
            text = (f"{total} fitting(s) on {len(rows)} named run(s) on "
                    f"{where}.")
        if self.result["unscaled"]:
            text += (" Left out, no scale set: page(s) " +
                     ", ".join(str(p) for p in self.result["unscaled"]) + ".")
        self.head.setText(text)
        self.add_btn.setEnabled(total > 0)
        self.copy_btn.setEnabled(bool(rows))

    def add(self):
        v = self.win._view
        marks, skipped = runfittings.add_counts(v.doc, self.result)
        if marks:
            hint, v.method_hint = v.method_hint, None
            try:
                v.apply_marks(marks)
            finally:
                v.method_hint = hint
        msg = f"Added {len(marks)} fitting count(s)" if marks else \
            "Nothing new to add"
        if skipped:
            msg += (" · already on the drawing, left as they are: " +
                    ", ".join(skipped[:4]) +
                    ("…" if len(skipped) > 4 else ""))
        elif marks:
            msg += " · Undo takes them off"
        self.head.setText(msg + ".")
        flash = getattr(self.win, "_flash", None)
        if flash:
            flash(msg)
        self.add_btn.setEnabled(False)
        return len(marks)

    def copy(self):
        QApplication.clipboard().setText(
            "\n".join(runfittings.lines(self.result)))


def open_dialog(win, show=True):
    if getattr(win, "_view", None) is None:
        return None
    dlg = RunFittingsDialog(win)
    win._run_fittings = dlg
    if show:
        dlg.show()
    return dlg
