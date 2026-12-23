"""Quantities by Takeoff Area (Dec 23): the window that splits every
takeoff item by the Takeoff Areas drawn on the plans (takeoffareas.py),
with Save to Excel and CSV."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import takeoffareas
from .dmoney import c2 as _c2


def _fmt(v, kind):
    return f"{round(v):,}" if kind == "count" else f"{_c2(v):,.2f}"


class AreasDialog(QDialog):
    def __init__(self, doc, parent=None, draw=None):
        super().__init__(parent)
        self.doc, self.draw = doc, draw
        self.setWindowTitle("Quantities by Takeoff Area")
        self.resize(900, 560)
        lay = QVBoxLayout(self)
        self.note = QLabel()
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.grid = QTableWidget()
        self.grid.setEditTriggers(QTableWidget.NoEditTriggers)
        self.grid.verticalHeader().setVisible(False)
        lay.addWidget(self.grid, 1)
        row = QHBoxLayout()
        b = QPushButton("Draw a Takeoff Area")
        b.setToolTip("Drag a box around Level 2, Building A or Phase 1 on "
                     "the drawing and name it")
        b.clicked.connect(self._draw)
        row.addWidget(b)
        b = QPushButton("Refresh")
        b.clicked.connect(self.fill)
        row.addWidget(b)
        row.addStretch()
        for label, kind in (("Save to Excel…", "xlsx"),
                            ("Save CSV…", "csv")):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, k=kind: self.save(k))
            row.addWidget(b)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.fill()

    def fill(self):
        cols, lines = takeoffareas.table(self.doc)
        self.cols, self.lines = cols, lines
        n_areas = len(takeoffareas.names(self.doc))
        if not n_areas:
            self.note.setText(
                "No Takeoff Areas yet. Click <b>Draw a Takeoff Area</b>, drag "
                "a box around a floor, building, phase or alternate on the "
                "drawing and name it. Use the same name on other sheets to "
                "add them together. Each measurement counts in the area its "
                "middle is in.")
        else:
            self.note.setText(
                f"{n_areas} Takeoff Area(s). Each measurement counts once, in "
                "the area its middle is in (the smaller one where two "
                "overlap).")
        heads = ["Item", "Unit"] + cols + ["Total"]
        self.grid.clear()
        self.grid.setColumnCount(len(heads))
        self.grid.setHorizontalHeaderLabels(heads)
        self.grid.setRowCount(len(lines))
        for i, ln in enumerate(lines):
            vals = [ln["item"], ln["unit"]] + [
                _fmt(ln["by"][c], ln["type"]) if c in ln["by"] else ""
                for c in cols] + [_fmt(ln["total"], ln["type"])]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j >= 2:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.grid.setItem(i, j, it)
        h = self.grid.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for j in range(1, len(heads)):
            h.setSectionResizeMode(j, QHeaderView.ResizeToContents)
        return len(lines)

    def _draw(self):
        if self.draw:
            self.draw()
        self.accept()

    def save(self, kind, path=None):
        if not self.lines:
            QMessageBox.information(self, "Quantities by Takeoff Area",
                                    "There is no takeoff to save yet.")
            return None
        if path is None:
            name = "Quantities by Takeoff Area." + kind
            path, _ = QFileDialog.getSaveFileName(
                self, "Save", os.path.join(os.path.expanduser("~"), name),
                "Excel (*.xlsx)" if kind == "xlsx" else "CSV (*.csv)")
            if not path:
                return None
        try:
            if kind == "xlsx":
                takeoffareas.to_xlsx(self.doc, path)
            else:
                with open(path, "w", encoding="utf-8-sig", newline="") as f:
                    f.write(takeoffareas.to_csv(self.doc))
        except (OSError, ImportError) as e:
            QMessageBox.warning(self, "Quantities by Takeoff Area", str(e))
            return None
        return path


def show(win):
    v = getattr(win, "_view", None)
    if v is None or v.doc is None:
        QMessageBox.information(win, "Quantities by Takeoff Area",
                                "Open a drawing first.")
        return None
    dlg = AreasDialog(v.doc, win, draw=lambda: v.set_tool("takeoff_area"))
    dlg.exec()
    return dlg


def clear_page(win):
    v = getattr(win, "_view", None)
    if v is None or v.doc is None:
        return 0
    refs = [ref for _n, _r, ref in takeoffareas.on_page(v.doc, v.page)]
    if not refs:
        v.status.emit("No Takeoff Areas on this page.")
        return 0
    return v.apply_marks([(v.page, "delete_annot", r) for r in refs])
