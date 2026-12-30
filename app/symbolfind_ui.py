"""Takeoff > Find Symbols With No Legend: the symbols drawn again and again
on this sheet, found with no legend and no sample (symbolfind.py), named
from their shape where they are common ones. Tick the ones to count,
rename any, and they are counted under those names."""
import logging

import fitz
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog,
                               QDialogButtonBox, QHeaderView, QLabel,
                               QMessageBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import annotate, autocount, symbolfind

log = logging.getLogger(__name__)
TITLE = "Find Symbols With No Legend"


class SymbolsDialog(QDialog):
    COLS = ["Count", "Name", "Copies", "Why"]

    def __init__(self, groups, parent=None, show=None):
        super().__init__(parent)
        self.groups = groups
        self.show_cb = show
        self.setWindowTitle(f"{TITLE} - {len(groups)} found")
        self.resize(760, 420)
        v = QVBoxLayout(self)
        h = QLabel("Symbols drawn the same way again and again on this "
                   "sheet, found with no legend and no sample. Common ones "
                   "are named from their shape or the letters in them - "
                   "check each name (click a row to see one), rename any, "
                   "and untick what isn't a symbol to count.")
        h.setWordWrap(True)
        h.setObjectName("muted")
        v.addWidget(h)
        t = self.table = QTableWidget(len(groups), len(self.COLS))
        t.setHorizontalHeaderLabels(self.COLS)
        t.verticalHeader().setVisible(False)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        for i, g in enumerate(groups):
            c = QTableWidgetItem()
            c.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            c.setCheckState(Qt.Checked if g["known"] else Qt.Unchecked)
            t.setItem(i, 0, c)
            t.setItem(i, 1, QTableWidgetItem(g["name"]))
            n = QTableWidgetItem(str(g["n"]))
            n.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            t.setItem(i, 2, n)
            w = QTableWidgetItem(g["why"])
            w.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            w.setToolTip(g["why"])
            t.setItem(i, 3, w)
        t.currentCellChanged.connect(self._show)
        v.addWidget(t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Count Ticked")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _show(self, row, *_):
        if self.show_cb and 0 <= row < len(self.groups):
            self.show_cb(self.groups[row])

    def chosen(self):
        out = []
        for i, g in enumerate(self.groups):
            if self.table.item(i, 0).checkState() != Qt.Checked:
                continue
            name = (self.table.item(i, 1).text() or "").strip() or g["name"]
            out.append(dict(g, name=name))
        return out


def count_marks(pno, groups, doc):
    """Count marks for the ticked groups, counted (a person chose them)."""
    out = []
    for g in groups:
        hits = [{"page": pno, "rect": list(r), "score": g["conf"],
                 "method": "symbols with no legend"} for r in g["rects"]]
        out += autocount.count_marks(hits, g["name"], doc)
    return out


def run(win):
    v = getattr(win, "_view", None)
    if v is None or v.doc is None:
        return 0
    sc = v.scale() if hasattr(v, "scale") else None
    per_ft = None
    if sc:
        per_ft = sc["ppu"] / {"ft": 1.0, "in": 1 / 12.0, "m": 3.28084,
                              "yd": 3.0}.get(sc.get("unit", "ft"), 1.0)
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        groups = symbolfind.find(v.doc[v.page], per_ft)
    except Exception as e:                               # noqa: BLE001
        log.warning("symbols with no legend failed", exc_info=True)
        QApplication.restoreOverrideCursor()
        QMessageBox.information(win, TITLE, f"It couldn't run on this "
                                f"sheet: {e}")
        return 0
    finally:
        if QApplication.overrideCursor():
            QApplication.restoreOverrideCursor()
    # leave out what is already counted under the same name
    counted = {i["group"] for i in annotate.takeoff_items(v.doc)
               if i["page"] == v.page and i["type"] == "count"}
    groups = [g for g in groups if g["name"] not in counted]
    if not groups:
        QMessageBox.information(
            win, TITLE, "No symbol is drawn the same way three or more "
            "times on this sheet (outside the title block, legends and "
            "schedules). A scanned sheet needs Make Searchable and Count "
            "Symbol with a sample instead.")
        return 0

    def show(g):
        try:
            r = fitz.Rect(g["sample"]) + (-30, -30, 30, 30)
            win.zoom_to_rect(r)
        except Exception:                                 # noqa: BLE001
            pass
    dlg = SymbolsDialog(groups, win, show=show)
    if dlg.exec() != QDialog.Accepted:
        return 0
    mk = count_marks(v.page, dlg.chosen(), v.doc)
    if mk:
        v.apply_marks(mk)
        if hasattr(win, "_refresh_panels"):
            win._refresh_panels()
    return len(mk)
