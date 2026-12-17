"""3D Model Quantities window (Nov 23, Jon: its own "3D Model" tab after
AI, and in the Takeoff menu). Open an IFC model, see its elements by kind,
type and storey with the quantities the model carries, tick rows and add
them to the open drawing's estimate (adding again updates the quantities
and keeps the prices typed).

Dec 12 (Jon, "build it all"): quantities worked out from the model's
shapes when it has no quantity sets (the From column says which), zipped
models (.ifczip), Model vs Drawings (the model's quantities beside the
open drawing's 2D takeoff, a difference over 10% to check) and Check
Clashes (ifcclash_ui.py)."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QTabWidget, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import ifcmodel as im
from .dmoney import c2 as _c2

SOURCE = im.SOURCE
COLS = ["Category", "Type", "Storey", "Count", "Length (LF)", "Area (SF)",
        "Volume (CY)", "From"]
CMP_COLS = ["Category", "Unit", "Model", "Drawings (2D takeoff)",
            "Difference", "Check", "Takeoff groups"]
MODEL_FILTER = "IFC model (*.ifc *.ifczip)"


def from_text(r):
    """Where a row's numbers came from, in a word or two."""
    n, shape, none = r["count"], r.get("shape", 0), r.get("no_qty", 0)
    if none >= n:
        return "count only"
    if not shape:
        return "quantity sets"
    word = "shape (approx)" if r.get("approx") else "shape"
    return word if shape >= n and not r["has_qty"] else "sets + " + word


def compare_rows(doc, rows):
    """The model beside the drawing's 2D takeoff (ifcmodel.compare)."""
    from . import estimate
    groups = estimate.lines(doc) if doc is not None else []
    return im.compare(rows, groups)


def cmp_cells(c):
    def q(v):
        return "" if v is None else f"{_c2(v):,.2f}"
    diff = "" if c["diff_pct"] is None else f"{c['diff_pct']:+.0f}%"
    check = {"match": "OK", "check": "Check - over 10% apart",
             "model only": "Not taken off on the drawings",
             "drawings only": "Not in the model"}[c["status"]]
    return [c["category"], c["unit"].upper(), q(c["model"]), q(c["drawings"]),
            diff, check, ", ".join(c["groups"])]


class IfcDialog(QDialog):
    def __init__(self, win=None, path=None):
        super().__init__(win)
        self.win = win
        self.path = None
        self.rows = []
        self.setWindowTitle("3D Model Quantities")
        self.resize(1000, 620)
        v = QVBoxLayout(self)
        self.intro = QLabel(
            "Open an IFC model (the open building-model format most design "
            "programs export). Quantities are the ones the model carries in "
            "its quantity sets; nothing is guessed from the geometry.")
        self.intro.setWordWrap(True)
        v.addWidget(self.intro)
        h = QHBoxLayout()
        h.addWidget(QLabel("Storey:"))
        self.storey = QComboBox()
        self.storey.currentIndexChanged.connect(lambda _i: self.fill())
        h.addWidget(self.storey)
        h.addStretch(1)
        v.addLayout(h)
        self.tabs = QTabWidget()
        t = self.table = QTableWidget(0, len(COLS))
        t.setHorizontalHeaderLabels(COLS)
        t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabs.addTab(t, "Quantities")
        c = self.cmp = QTableWidget(0, len(CMP_COLS))
        c.setHorizontalHeaderLabels(CMP_COLS)
        c.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        c.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabs.addTab(c, "Model vs Drawings")
        v.addWidget(self.tabs, 1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.open_btn = bb.addButton("Open Model…", QDialogButtonBox.ActionRole)
        self.open_btn.clicked.connect(lambda: self.open_model())
        self.add_btn = bb.addButton("Add Ticked to Estimate",
                                    QDialogButtonBox.ActionRole)
        self.add_btn.clicked.connect(lambda: self.add_to_estimate())
        self.csv_btn = bb.addButton("Export CSV…", QDialogButtonBox.ActionRole)
        self.csv_btn.clicked.connect(lambda: self.export_csv())
        self.cmp_btn = bb.addButton("Compare with Drawings",
                                    QDialogButtonBox.ActionRole)
        self.cmp_btn.setToolTip(
            "The model's quantities beside the open drawing's 2D takeoff, "
            "matched by name (walls, slabs, doors...): a difference over "
            "10% is marked to check")
        self.cmp_btn.clicked.connect(lambda: self.compare())
        self.clash_btn = bb.addButton("Check Clashes…",
                                      QDialogButtonBox.ActionRole)
        self.clash_btn.clicked.connect(lambda: self.clashes())
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        if path:
            self.open_model(path)
        else:
            self._enable()

    def _enable(self):
        self.add_btn.setEnabled(bool(self.rows))
        self.csv_btn.setEnabled(bool(self.rows))
        self.cmp_btn.setEnabled(bool(self.rows))

    def open_model(self, path=None):
        if path is None:
            path, _f = QFileDialog.getOpenFileName(
                self, "Open IFC Model", "", MODEL_FILTER)
            if not path:
                return None
        try:
            text = im.load(path)
            rows = im.read(path, text)
            info = im.summary(path, text, rows)
        except im.IfcError as e:
            QMessageBox.information(self, self.windowTitle(), str(e))
            return None
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, self.windowTitle(),
                                f"That model couldn't be read: {e}")
            return None
        self.path, self.rows, self.info = path, rows, info
        self.storey.blockSignals(True)
        self.storey.clear()
        self.storey.addItem("All storeys", None)
        for s in sorted({r["storey"] for r in rows if r["storey"]}):
            self.storey.addItem(s, s)
        self.storey.blockSignals(False)
        self.intro.setText(intro_text(info, rows, path))
        self.fill()
        self._enable()
        return rows

    def shown(self):
        st = self.storey.currentData()
        return [r for r in self.rows if st is None or r["storey"] == st]

    def fill(self):
        rows = self.shown()
        t = self.table
        t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["category"], r["type"], r["storey"], str(r["count"]),
                    f"{_c2(r['length']):,.2f}" if r["length"] else "",
                    f"{_c2(r['area']):,.2f}" if r["area"] else "",
                    f"{_c2(r['volume']):,.2f}" if r["volume"] else "",
                    from_text(r)]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c == 0:
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(Qt.Checked)
                if 3 <= c <= 6:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if r["names"]:
                    it.setToolTip(", ".join(r["names"]))
                t.setItem(i, c, it)

    def ticked(self):
        rows = self.shown()
        return [rows[i] for i in range(self.table.rowCount())
                if self.table.item(i, 0).checkState() == Qt.Checked]

    def _doc(self):
        view = getattr(self.win, "_view", None) if self.win else None
        return getattr(view, "doc", None) if view is not None else None

    def add_to_estimate(self):
        """Ticked rows as estimate lines on the open drawing. A line this
        window added before (same description) gets the new quantity and
        keeps its price. Returns (added, updated)."""
        doc = self._doc()
        if doc is None:
            self.status.setText("Open the drawing whose estimate these go "
                                "in first (the estimate is kept in its PDF).")
            return 0, 0
        added, updated = im.add_to_estimate(doc, self.ticked(), self.path)
        if self.win is not None and hasattr(self.win, "_doc_edited"):
            self.win._doc_edited()
        self.status.setText(f"Added {added} line(s) and updated "
                            f"{updated} on the estimate - price them there.")
        return added, updated

    def compare(self):
        """Model vs Drawings: fills that tab and shows it. Returns the
        rows (ifcmodel.compare)."""
        doc = self._doc()
        if doc is None:
            self.status.setText("Open the drawing with the 2D takeoff to "
                                "compare the model with first.")
            return []
        got = compare_rows(doc, self.rows)
        c = self.cmp
        c.setRowCount(len(got))
        for i, row in enumerate(got):
            for j, val in enumerate(cmp_cells(row)):
                it = QTableWidgetItem(val)
                if 2 <= j <= 4:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if row["status"] == "check":
                    it.setForeground(QColor("#b00020"))
                c.setItem(i, j, it)
        self.tabs.setCurrentIndex(1)
        n = sum(1 for r in got if r["status"] == "check")
        self.status.setText(
            f"{len(got)} line(s) compared; {n} over 10% apart. Drawing "
            "groups are matched by their names (walls, slab, doors...) and "
            "unit." if got else "Nothing on the drawing's takeoff matches "
            "the model's kinds by name.")
        return got

    def clashes(self):
        from . import ifcclash_ui
        return ifcclash_ui.show(self.win, self.path)

    def export_csv(self, path=None):
        if path is None:
            base = os.path.splitext(self.path or "model")[0]
            path, _f = QFileDialog.getSaveFileName(
                self, "Export CSV", base + " - quantities.csv", "CSV (*.csv)")
            if not path:
                return None
        return im.to_csv(self.shown(), path)


def intro_text(info, rows, path):
    """The line over the table: the model, and where its numbers came
    from."""
    shape, none = info.get("from_shape", 0), info.get("count_only", 0)
    approx = info.get("approx", 0)
    return (f"<b>{info['project'] or os.path.basename(path)}</b> - "
            f"{info['schema'] or 'IFC'}, lengths in {info['units']}. "
            f"{info['elements']} elements in {len(rows)} groups; "
            f"{info['with_qty']} carry quantity sets" + (
                f", {shape} worked out from their shapes" if shape else "")
            + "." + (f" {approx} are cut solids taken whole (marked "
                     "approx): check those." if approx else "") + (
                f" <span style='color:#b00020'>{none} have neither a "
                "quantity set nor a shape this can read (curved surfaces), "
                "so only their count is known.</span>" if none else ""))


def show(win=None, path=None, modal=False):
    dlg = IfcDialog(win, path)
    dlg.setAttribute(Qt.WA_DeleteOnClose)
    if modal:
        dlg.exec()
    else:
        dlg.show()
    return dlg
