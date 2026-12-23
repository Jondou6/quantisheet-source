"""Takeoff > Buy Quantities (the window; the rules: buyqty.py): per item,
the size of one and the waste; the totals then show what to order. The
same window runs on the desktop and, through webqt, on phones, tablets
and the web (Dec 22)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel,
                               QMessageBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import annotate, buyqty
from .dmoney import c2 as _c2


def item_totals(doc):
    """{(item, unit): total} of the job's named takeoff (cut-outs left out)."""
    totals = {}
    for it in annotate.totals_items(doc):
        if it["group"] and it["type"] != "cutout":
            k = (it["group"], it["unit"])
            totals[k] = totals.get(k, 0) + it["value"]
    return totals


class BuyQuantitiesDialog(QDialog):
    COLS = ["Item", "Total", "Size of one", "Buy unit", "Waste %", "Buy"]

    def __init__(self, doc, parent=None, on_saved=None):
        super().__init__(parent)
        self.doc = doc
        self.on_saved = on_saved
        self.setWindowTitle("Buy Quantities")
        self.resize(720, 420)
        lay = QVBoxLayout(self)
        self.totals = item_totals(doc)
        self.keys = sorted(self.totals)
        lay.addWidget(QLabel(
            "For each item, type the size of one (32 for a 4x8 sheet in "
            "sq ft, 10 for a box of tile) and the waste; Buy is what to "
            "order, rounded up to whole ones." if self.keys else
            "Nothing named is taken off yet: name a measurement (Drywall, "
            "Tile) and it is listed here."))
        rs = buyqty.rules(doc)
        t = self.table = QTableWidget(len(self.keys), len(self.COLS))
        t.setHorizontalHeaderLabels(self.COLS)
        for r, (g, u) in enumerate(self.keys):
            rule = rs.get(g, {})
            for c, val in enumerate((g, f"{_c2(self.totals[(g, u)]):,.2f} {u}",
                                     f"{rule.get('per', '') or ''}",
                                     rule.get("unit", ""),
                                     f"{rule.get('waste', '') or ''}", "")):
                it = QTableWidgetItem(str(val))
                if c in (0, 1, 5):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                t.setItem(r, c, it)
        t.itemChanged.connect(lambda _i: self.recalc())
        self.recalc()
        lay.addWidget(t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _num(self, r, c):
        return float((self.table.item(r, c).text() or "0").replace(",", "")
                     .replace("%", "").strip() or 0)

    def recalc(self):
        t = self.table
        for r, (g, u) in enumerate(self.keys):
            try:
                per, waste = self._num(r, 2), self._num(r, 4)
            except ValueError:
                txt = "?"
            else:
                n = buyqty.buy(self.totals[(g, u)],
                               {"per": per, "waste": waste}) if per > 0 \
                    else None
                txt = "" if n is None else \
                    f"{n:,} {t.item(r, 3).text() or 'each'}"
            t.blockSignals(True)
            t.item(r, 5).setText(txt)
            t.blockSignals(False)

    def save(self):
        for r, (g, u) in enumerate(self.keys):
            try:
                buyqty.set_rule(self.doc, g, self._num(r, 2),
                                self.table.item(r, 3).text(),
                                self._num(r, 4))
            except ValueError as e:
                QMessageBox.warning(self, "Buy Quantities", f"{g}: {e}")
                return False
        if self.on_saved:
            self.on_saved()
        self.accept()
        return True
