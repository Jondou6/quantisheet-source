"""Takeoff > Buy Quantities (the window; the rules: buyqty.py): per item,
the size of one and the waste; the totals then show what to order. The
same window runs on the desktop and, through webqt, on phones, tablets
and the web (Dec 22).

Dec 29 (gap 26): two more tabs. Stock Lengths nests each length item's
runs onto stock lengths (steel, pipe, conduit, rebar) and shows the
sticks, the leftover and the cut plan; Mesh Sheets gives whole sheets of
welded wire mesh with the lap (buylength.py)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget)

from . import annotate, buylength, buyqty
from .dmoney import c2 as _c2


def item_totals(doc):
    """{(item, unit): total} of the job's named takeoff (cut-outs left out)."""
    totals = {}
    for it in annotate.totals_items(doc):
        if it["group"] and it["type"] != "cutout":
            k = (it["group"], it["unit"])
            totals[k] = totals.get(k, 0) + it["value"]
    return totals


def item_types(doc):
    """{(item, unit): type} of the job's named takeoff."""
    return {(it["group"], it["unit"]): it["type"]
            for it in annotate.totals_items(doc)
            if it["group"] and it["type"] != "cutout"}


def _cell(table, r, c, text, editable=True):
    it = QTableWidgetItem(str(text))
    if not editable:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    table.setItem(r, c, it)


def _txt(table, r, c):
    it = table.item(r, c)
    return (it.text() if it is not None else "").strip()


def _g(v):
    return "" if v in (None, "", 0, 0.0) else f"{float(v):g}"


class BuyQuantitiesDialog(QDialog):
    COLS = ["Item", "Total", "Size of one", "Buy unit", "Waste %", "Buy"]

    def __init__(self, doc, parent=None, on_saved=None):
        super().__init__(parent)
        self.doc = doc
        self.on_saved = on_saved
        self.setWindowTitle("Buy Quantities")
        self.resize(860, 520)
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        page = QWidget()
        lay = QVBoxLayout(page)
        self.tabs.addTab(page, "Sheets, Boxes, Rolls")
        self.totals = item_totals(doc)
        self.types = item_types(doc)
        rs = buyqty.rules(doc)
        self.rules = rs
        # an item nested on stock lengths or bought as mesh is on its tab
        self.keys = sorted(k for k in self.totals
                           if not (rs.get(k[0]) or {}).get("mode"))
        lay.addWidget(QLabel(
            "For each item, type the size of one (32 for a 4x8 sheet in "
            "sq ft, 10 for a box of tile) and the waste; Buy is what to "
            "order, rounded up to whole ones." if self.keys else
            "Nothing named is taken off yet: name a measurement (Drywall, "
            "Tile) and it is listed here."))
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
        self._stock_tab()
        self._mesh_tab()
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)

    # ---- Stock Lengths (gap 26) --------------------------------------------
    SCOLS = ["Item", "Total", "Runs", "Stock length", "Lap at joints",
             "Kerf", "Keep offcuts from", "Waste %", "Buy", "Leftover"]

    def _stock_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        self.tabs.addTab(page, "Stock Lengths (Steel, Pipe, Conduit)")
        items = annotate.totals_items(self.doc)
        self.skeys = sorted(k for k in self.totals
                            if self.types.get(k) == "length")
        self.pieces = {k: buylength.pieces_of(items, k[0])
                       for k in self.skeys}
        lay.addWidget(QLabel(
            "Each run you measured is a cut. Type the stock length (20 for "
            "20 ft sticks of conduit; several, such as 20, 40, and the "
            "one that buys least is used), the lap or coupling allowance "
            "at each joint of a run longer than a stick, the saw kerf, and "
            "the shortest offcut worth keeping, all in the item's unit. "
            "Buy is the sticks to order; the cut plan is below."
            if self.skeys else
            "No named lengths yet: measure a run and name it (Conduit 3/4 "
            "EMT, Angle L3x3) and it is listed here."))
        t = self.stable = QTableWidget(len(self.skeys), len(self.SCOLS))
        t.setHorizontalHeaderLabels(self.SCOLS)
        for r, (g, u) in enumerate(self.skeys):
            rule = self.rules.get(g) or {}
            rule = rule if rule.get("mode") == "stock" else {}
            for c, val in enumerate((
                    g, f"{_c2(self.totals[(g, u)]):,.2f} {u}",
                    f"{len(self.pieces[(g, u)]):,}",
                    ", ".join(f"{x:g}" for x in rule.get("stock") or []),
                    _g(rule.get("lap")), _g(rule.get("kerf")),
                    _g(rule.get("min_drop")), _g(rule.get("waste")),
                    "", "")):
                _cell(t, r, c, val, c in (3, 4, 5, 6, 7))
        t.itemChanged.connect(lambda _i: self.recalc_stock())
        lay.addWidget(t, 1)
        self.plan = QPlainTextEdit()
        self.plan.setReadOnly(True)
        self.plan.setPlaceholderText("The cut plan, stick by stick")
        lay.addWidget(self.plan, 1)
        row = QHBoxLayout()
        b = QPushButton("Save Cut List (CSV)…")
        b.clicked.connect(self.export_cuts)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.recalc_stock()

    def _stock_rule(self, r):
        """The row's rule, None when no stock length is typed (raises
        LengthError when something typed can't be used)."""
        t = self.stable
        if not _txt(t, r, 3):
            return None
        return buylength.stock_rule(_txt(t, r, 3), _txt(t, r, 4) or 0,
                                    _txt(t, r, 5) or 0, _txt(t, r, 6) or 0,
                                    "sticks", _txt(t, r, 7) or 0)

    def stock_results(self):
        """[(key, rule, result or None, problem)] for the rows."""
        out = []
        for r, k in enumerate(self.skeys):
            try:
                rule = self._stock_rule(r)
            except buylength.LengthError as e:
                out.append((k, None, None, str(e)))
                continue
            res = buylength.best_nest(self.pieces[k], rule) if rule else None
            out.append((k, rule, res, ""))
        return out

    def recalc_stock(self):
        t = self.stable
        t.blockSignals(True)
        plan = []
        for r, ((g, u), rule, res, problem) in enumerate(self.stock_results()):
            if problem:
                buy, left = "?", problem
            elif res is None:
                buy, left = "", ""
            else:
                buy = f"{res['buy']:,} x {res['stock']:g} {u}"
                left = f"{_c2(res['leftover']):,.2f} {u}"
                if res["drops"]:
                    left += f" ({len(res['drops'])} to keep)"
                plan += buylength.plan_text(g, u, res) + [""]
            t.item(r, 8).setText(buy)
            t.item(r, 9).setText(left)
        t.blockSignals(False)
        self.plan.setPlainText("\n".join(plan).strip())

    def export_cuts(self):
        rows = [(k, res) for k, _r, res, _p in self.stock_results() if res]
        if not rows:
            QMessageBox.information(self, "Buy Quantities",
                                    "Type a stock length for an item first.")
            return
        path, _f = QFileDialog.getSaveFileName(
            self, "Save Cut List", "cut-list.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Item", "Stick", "Stock length", "Cuts", "Leftover",
                        "Unit"])
            for (g, u), res in rows:
                for _i in range(res["whole"]):
                    w.writerow([g, "whole", f"{res['stock']:g}",
                                f"{res['stock']:g}", "0", u])
                for i, cuts in enumerate(res["plan"], 1):
                    w.writerow([g, i, f"{res['stock']:g}",
                                " + ".join(f"{_c2(c):.2f}" for c in cuts),
                                f"{_c2(res['leftovers'][i - 1]):.2f}", u])
                for _i in range(res["extra"]):
                    w.writerow([g, "waste", f"{res['stock']:g}", "", "", u])
        QMessageBox.information(self, "Buy Quantities", f"Saved {path}")

    # ---- Mesh Sheets (gap 26) ----------------------------------------------
    MCOLS = ["Item", "Total", "Sheet width", "Sheet length", "Lap",
             "Waste %", "Buy"]

    def _mesh_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        self.tabs.addTab(page, "Mesh Sheets")
        self.mkeys = sorted(k for k in self.totals
                            if self.types.get(k) == "area")
        lay.addWidget(QLabel(
            "Welded wire mesh in whole sheets: type the sheet's width and "
            "length (8 and 20 for an 8 x 20 ft sheet) and the lap (0.5 for "
            "6 in), in the item's length unit. Each sheet covers its width "
            "and length less one lap; Buy is rounded up to whole sheets."
            if self.mkeys else
            "No named areas yet: measure a slab and name it (Slab Mesh) "
            "and it is listed here."))
        t = self.mtable = QTableWidget(len(self.mkeys), len(self.MCOLS))
        t.setHorizontalHeaderLabels(self.MCOLS)
        for r, (g, u) in enumerate(self.mkeys):
            rule = self.rules.get(g) or {}
            rule = rule if rule.get("mode") == "mesh" else {}
            for c, val in enumerate((
                    g, f"{_c2(self.totals[(g, u)]):,.2f} {u}",
                    _g(rule.get("width")), _g(rule.get("length")),
                    _g(rule.get("lap")), _g(rule.get("waste")), "")):
                _cell(t, r, c, val, c in (2, 3, 4, 5))
        t.itemChanged.connect(lambda _i: self.recalc_mesh())
        lay.addWidget(t, 1)
        self.recalc_mesh()

    def _mesh_rule(self, r):
        t = self.mtable
        if not (_txt(t, r, 2) or _txt(t, r, 3)):
            return None
        return buylength.mesh_rule(_txt(t, r, 2), _txt(t, r, 3),
                                   _txt(t, r, 4) or 0, "sheets",
                                   _txt(t, r, 5) or 0)

    def recalc_mesh(self):
        t = self.mtable
        t.blockSignals(True)
        for r, k in enumerate(self.mkeys):
            try:
                rule = self._mesh_rule(r)
            except buylength.LengthError as e:
                txt = f"? {e}"
            else:
                txt = "" if rule is None else \
                    f"{buylength.mesh_sheets(self.totals[k], rule):,} sheets"
            t.item(r, 6).setText(txt)
        t.blockSignals(False)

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
        # the stock and mesh tabs first: a rule there replaces the item's
        # sheets rule, and clearing one there leaves a sheets rule alone
        special = []
        for k, rule, _res, problem in self.stock_results():
            if problem:
                self.tabs.setCurrentIndex(1)
                QMessageBox.warning(self, "Buy Quantities", f"{k[0]}: {problem}")
                return False
            special.append((k[0], rule, "stock"))
        for r, k in enumerate(self.mkeys):
            try:
                rule = self._mesh_rule(r)
            except buylength.LengthError as e:
                self.tabs.setCurrentIndex(2)
                QMessageBox.warning(self, "Buy Quantities", f"{k[0]}: {e}")
                return False
            special.append((k[0], rule, "mesh"))
        moved = set()
        for g, rule, mode in special:
            if rule is not None or (self.rules.get(g) or {}).get("mode") \
                    == mode:
                buyqty.set_special(self.doc, g, rule, mode)
            if rule is not None:
                moved.add(g)
        for r, (g, u) in enumerate(self.keys):
            if g in moved:
                continue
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
