"""Civil > Check Pipe Crossings (Dec 29, gap 16): the crossings read off
the open set's plan-and-profile sheets (crossings.py), with the clearance
to the main pipe and both readings of a blurred digit. Double-click a row
to go to its sheet; Mark on Drawing clouds the clashes and close calls."""
import csv

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import crossings

COLORS = {"clash": "#ffd9d9", "too close": "#fff1c2", "note": "#e8eefc"}


class PipeCrossingsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.results = []
        self.setWindowTitle("Check Pipe Crossings")
        self.resize(1000, 520)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Reads each profile on the plan-and-profile sheets: the main "
            "pipe's inverts and slope, every crossing's level (written, or "
            "where it is drawn on the elevation scale) and the clearance "
            "between the two pipes (nominal sizes, walls not counted). A "
            "number from a scan with a blurred digit is tried both ways.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        row.addWidget(QLabel("Separation needed:"))
        self.need = QDoubleSpinBox()
        self.need.setRange(0, 10)
        self.need.setDecimals(2)
        self.need.setSingleStep(0.25)
        self.need.setSuffix(" ft")
        self.need.setValue(crossings.MIN_CLEAR_FT)
        self.need.setToolTip("18 inches (1.5 ft) is the usual vertical "
                             "separation between water and sewer; use your "
                             "owner's or utility's rule")
        row.addWidget(self.need)
        b = QPushButton("Check")
        b.setDefault(True)
        b.clicked.connect(lambda: self.run())
        row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Sheet", "Station", "Crossing", "Level", "Main invert",
             "Clearance (ft)", "Status", "Note"])
        self.table.horizontalHeader().setSectionResizeMode(
            7, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(self.go)
        lay.addWidget(self.table, 1)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        row = QHBoxLayout()
        self.b_mark = QPushButton("Mark on Drawing")
        self.b_mark.setToolTip("A cloud on each clash, close call and "
                               "blurred level, with its note")
        self.b_mark.clicked.connect(lambda: self.mark())
        self.b_mark.setEnabled(False)
        row.addWidget(self.b_mark)
        self.b_export = QPushButton("Export…")
        self.b_export.clicked.connect(lambda: self.export())
        self.b_export.setEnabled(False)
        row.addWidget(self.b_export)
        row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def run(self):
        v = self.win._view
        if not v:
            return []
        self.results = crossings.check(v.doc, None, self.need.value())
        rows = crossings.rows(self.results)[1:]
        t = self.table
        t.setRowCount(len(rows))
        for r, vals in enumerate(rows):
            vals = vals[:5] + vals[6:]          # main crown in the export
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                col = COLORS.get(self.results[r]["status"])
                if col and c == 6:
                    from PySide6.QtGui import QColor
                    it.setBackground(QColor(col))
                t.setItem(r, c, it)
        self.head.setText(crossings.summary(self.results) if self.results
                          else "No profile with a crossing was found: the "
                          "check reads profile views with an elevation "
                          "scale and a station row.")
        self.b_mark.setEnabled(bool(crossings.marks(self.results)))
        self.b_export.setEnabled(bool(self.results))
        return self.results

    def go(self, row, _col=0):
        if 0 <= row < len(self.results):
            self.win._view.go_to(self.results[row]["page"])
            return self.results[row]["page"]
        return None

    def mark(self):
        m = crossings.marks(self.results)
        n = self.win._view.apply_marks(m) if m else 0
        self.win._flash(f"Clouded {len(m)} crossing(s) to check")
        return len(m) if n else 0

    def export(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Pipe Crossings", "Pipe crossings.xlsx",
                "Excel (*.xlsx);;CSV (*.csv)")
            if not path:
                return None
        rows = crossings.rows(self.results)
        if path.lower().endswith(".csv"):
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerows(rows)
        else:
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = "Pipe crossings"
            for r in rows:
                ws.append(r)
            wb.save(path)
        return path


def open_for_window(win, show=True):
    dlg = PipeCrossingsDialog(win)
    if show:
        dlg.show()
        dlg.run()
    return dlg


def add_menu(mw, parent):
    mw._act(parent, "Check Pipe Crossings…", None,
            lambda: open_for_window(mw))
