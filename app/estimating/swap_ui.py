"""Estimate > Swap a Product (Value Engineering) (gap 33, Dec 29): the
window for swap.py. Pick a priced line, pick or type the new product, see
the change to the line and the bid, Swap; the Swaps list below keeps each
one with Undo. The same window runs on the desktop and, through webqt, on
phones, tablets and the web."""
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import dmoney
from . import swap

TITLE = "Swap a Product (Value Engineering)"


def _cell(table, r, c, text):
    it = QTableWidgetItem("" if text is None else str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    table.setItem(r, c, it)


def _qty(q):
    t = f"{Decimal(q):,.4f}".rstrip("0").rstrip(".")
    return t or "0"


class SwapDialog(QDialog):
    LCOLS = ["Item", "Quantity", "Unit", "Unit cost", "Total"]
    FCOLS = ["Product", "Unit", "Material $/unit", "Labor $/unit", "From"]
    SCOLS = ["Date", "Item", "Was", "Now", "Change", "Note", ""]

    def __init__(self, doc, parent=None, on_change=None):
        super().__init__(parent)
        self.doc = doc
        self.on_change = on_change
        self.setWindowTitle(TITLE)
        self.resize(920, 680)
        self.found = []
        self._from = "typed"
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "1. Pick the priced line. Its quantity stays as measured: only "
            "the product and its price change."))
        self.ltable = QTableWidget(0, len(self.LCOLS))
        self.ltable.setHorizontalHeaderLabels(self.LCOLS)
        self.ltable.cellClicked.connect(lambda *_a: self.update_preview())
        lay.addWidget(self.ltable, 2)

        lay.addWidget(QLabel(
            "2. Find the new product in your cost books or a supplier price "
            "list, or type it below."))
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Words in its name, such as LVT 12x24")
        row.addWidget(self.query, 1)
        b = QPushButton("Search Cost Books")
        b.clicked.connect(self.search)
        row.addWidget(b)
        b = QPushButton("Search a Price List File…")
        b.clicked.connect(self.search_file)
        row.addWidget(b)
        lay.addLayout(row)
        self.ftable = QTableWidget(0, len(self.FCOLS))
        self.ftable.setHorizontalHeaderLabels(self.FCOLS)
        self.ftable.cellClicked.connect(self.use_found)
        lay.addWidget(self.ftable, 1)

        form = QFormLayout()
        self.desc = QLineEdit()
        self.unit = QLineEdit()
        self.unit.setPlaceholderText("blank: the line's unit")
        self.mat = QLineEdit()
        self.mat.setPlaceholderText("material $ per unit")
        self.lab = QLineEdit()
        self.lab.setPlaceholderText("blank: keep the line's labor")
        self.code = QLineEdit()
        self.note = QLineEdit()
        self.note.setPlaceholderText("Why: owner VE list item 4, approved "
                                     "equal...")
        self.take_labor = QCheckBox("Use the new product's labor too")
        form.addRow("New product", self.desc)
        form.addRow("Priced per", self.unit)
        form.addRow("Material $/unit", self.mat)
        form.addRow("Labor $/unit", self.lab)
        form.addRow("Cost code", self.code)
        form.addRow("Note", self.note)
        form.addRow("", self.take_labor)
        lay.addLayout(form)
        for w in (self.desc, self.unit, self.mat, self.lab):
            w.textChanged.connect(lambda *_a: self.update_preview())
        self.take_labor.toggled.connect(lambda *_a: self.update_preview())

        self.prev = QLabel("")
        self.prev.setWordWrap(True)
        lay.addWidget(self.prev)
        row = QHBoxLayout()
        b = QPushButton("Swap")
        b.clicked.connect(self.do_swap)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.slab = QLabel("")
        lay.addWidget(self.slab)
        self.stable = QTableWidget(0, len(self.SCOLS))
        self.stable.setHorizontalHeaderLabels(self.SCOLS)
        lay.addWidget(self.stable, 1)
        row = QHBoxLayout()
        b = QPushButton("Undo Selected Swap")
        b.clicked.connect(self.do_undo)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.accept)
        lay.addWidget(bb)
        self.refresh()

    # ---- the lists ---------------------------------------------------------
    def refresh(self):
        self.lines = swap.lines(self.doc)
        t = self.ltable
        t.setRowCount(len(self.lines))
        for r, ln in enumerate(self.lines):
            for c, v in enumerate((ln["desc"], _qty(ln["qty"]), ln["unit"],
                                   swap.per_unit(ln["unit_cost"]),
                                   dmoney.fmt(ln["total"]))):
                _cell(t, r, c, v)
        self.swaps = swap.read(self.doc)
        s = self.stable
        s.setRowCount(len(self.swaps))
        for r, rec in enumerate(reversed(self.swaps)):
            ch = Decimal(rec.get("change") or 0)
            for c, v in enumerate((
                    rec.get("when", ""), rec.get("item", ""),
                    rec["old"]["desc"], rec["new"]["desc"],
                    ("+" if ch > 0 else "") + dmoney.fmt(ch),
                    rec.get("note", ""),
                    "undone" if rec.get("undone") else "")):
                _cell(s, r, c, v)
        tot = swap.total_change(self.swaps)
        n = sum(1 for x in self.swaps if not x.get("undone"))
        self.slab.setText(
            f"Swaps: {n}, changing the bid by "
            f"{'+' if tot > 0 else ''}{dmoney.fmt(tot)} (direct cost)"
            if self.swaps else "Swaps: none yet.")
        self.update_preview()

    def _line(self):
        r = self.ltable.currentRow()
        return self.lines[r] if 0 <= r < len(self.lines) else None

    def _product(self):
        return swap.product(self.desc.text(), self.unit.text(),
                            self.mat.text() or "0",
                            lab=self.lab.text().strip() or None,
                            code=self.code.text(),
                            source=getattr(self, "_from", "typed"))

    def update_preview(self):
        line = self._line()
        if line is None:
            self.prev.setText("Pick a line to swap.")
            return
        if not self.desc.text().strip():
            self.prev.setText(f"{line['desc']}: {swap.per_unit(line['unit_cost'])}"
                              f" per {line['unit'] or 'unit'}. Now pick or "
                              "type the new product.")
            return
        try:
            p = swap.preview(line, self._product(),
                             self.take_labor.isChecked())
        except swap.SwapError as e:
            self.prev.setText(str(e))
            return
        self.prev.setText(swap.describe(line, p))

    # ---- finding a product -------------------------------------------------
    def _show_found(self, found, none_text):
        self.found = found
        t = self.ftable
        t.setRowCount(len(found))
        for r, f in enumerate(found):
            for c, v in enumerate((f["desc"], f["unit"],
                                   swap.per_unit(f["mat"]),
                                   "" if f["lab"] is None else
                                   swap.per_unit(f["lab"]), f["source"])):
                _cell(t, r, c, v)
        if not found:
            QMessageBox.information(self, TITLE, none_text)

    def search(self):
        if not self.query.text().strip():
            QMessageBox.information(self, TITLE, "Type words to look for.")
            return
        self._show_found(swap.search_books(self.query.text()),
                         "Nothing in your cost books has those words. Try "
                         "fewer words, a price list file, or type it.")

    def search_file(self):
        path, _f = QFileDialog.getOpenFileName(
            self, "Supplier price list file", "", "JSON (*.json)")
        if not path:
            return
        from . import supplier_prices
        try:
            pl = supplier_prices.load(path)
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, TITLE, f"That file can't be read: {e}")
            return
        self._show_found(swap.search_pricelist(pl, self.query.text()),
                         "Nothing in that price list has those words.")

    def use_found(self, r, _c=0):
        if not 0 <= r < len(self.found):
            return
        f = self.found[r]
        self._from = f["source"]
        self.desc.setText(f["desc"])
        self.unit.setText(f["unit"])
        self.mat.setText(f"{f['mat']}")
        self.lab.setText("" if f["lab"] is None else f"{f['lab']}")
        self.code.setText(f.get("code") or "")
        self.update_preview()

    # ---- doing it ----------------------------------------------------------
    def do_swap(self):
        line = self._line()
        if line is None:
            QMessageBox.information(self, TITLE, "Pick the line to swap.")
            return
        try:
            prod = self._product()
            rec = swap.apply(self.doc, line["id"], prod,
                             self.take_labor.isChecked(), self.note.text())
        except swap.SwapError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return
        self._from = "typed"
        for w in (self.desc, self.unit, self.mat, self.lab, self.code,
                  self.note):
            w.setText("")
        self._changed()
        ch = Decimal(rec["change"])
        self.refresh()
        self.prev.setText(f"Swapped {rec['old']['desc']} for "
                          f"{rec['new']['desc']}: "
                          f"{'+' if ch > 0 else ''}{dmoney.fmt(ch)}.")

    def do_undo(self):
        r = self.stable.currentRow()
        recs = list(reversed(self.swaps))
        if not 0 <= r < len(recs):
            QMessageBox.information(self, TITLE, "Pick a swap in the list.")
            return
        try:
            swap.undo(self.doc, recs[r]["id"])
        except swap.SwapError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return
        self._changed()
        self.refresh()

    def _changed(self):
        if self.on_change:
            self.on_change()


def show(win, modal=True):
    v = getattr(win, "_view", None)
    doc = getattr(v, "doc", None) if v is not None else None
    if doc is None:
        QMessageBox.information(win, TITLE, "Open a drawing first.")
        return None
    dlg = SwapDialog(doc, win, on_change=lambda: getattr(
        win, "_doc_edited", lambda: None)())
    if modal:
        dlg.exec()
    return dlg
