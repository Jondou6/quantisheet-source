"""Check Model Clashes window (Dec 12, Jon: "build all"). Model A and
model B (the same model for a check within one model), which kinds of
element to check against which, a tolerance and a clearance; the clashes
listed by storey with where they are; CSV and BCF (for model coordination programs,
Model Cloud and BIM) out. ifcclash.py does the work."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import ifcclash as ic
from . import ifcmodel as im

COLS = ["#", "Kind", "Storey", "Element A", "Element B", "Where (X, Y, Z ft)",
        "Gap (in)"]
# a usual first check: the building's frame and walls against the trades
DEFAULT_A = {"Beams", "Columns", "Framing members", "Walls", "Slabs and floors",
             "Footings", "Roofs", "Stairs"}
DEFAULT_B = {"Duct", "Pipe", "Pipe and duct", "Light fixtures",
             "Fixtures and terminals", "Plumbing fixtures"}


class ClashDialog(QDialog):
    def __init__(self, win=None, path_a=None, path_b=None):
        super().__init__(win)
        self.win = win
        self.ma = self.mb = None
        self.hits = []
        self.setWindowTitle("Check Model Clashes")
        self.resize(1080, 680)
        v = QVBoxLayout(self)
        intro = QLabel(
            "Find where elements run into each other before they are built: "
            "duct through a beam, pipe in a wall. Open the structure or "
            "architecture model as A and a trade's model as B, or one model "
            "for both. Elements that only touch, and doors in their walls, "
            "aren't clashes.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        f = QFormLayout()
        ha = QHBoxLayout()
        self.a_label = QLabel("(none)")
        ba = QPushButton("Open Model A…")
        ba.clicked.connect(lambda: self.open_model("a"))
        ha.addWidget(self.a_label, 1)
        ha.addWidget(ba)
        f.addRow("Model A:", ha)
        hb = QHBoxLayout()
        self.b_label = QLabel("Same as A")
        bb_ = QPushButton("Open Model B…")
        bb_.clicked.connect(lambda: self.open_model("b"))
        same = QPushButton("Same as A")
        same.clicked.connect(lambda: self.use_same())
        hb.addWidget(self.b_label, 1)
        hb.addWidget(bb_)
        hb.addWidget(same)
        f.addRow("Model B:", hb)
        self.tol = QDoubleSpinBox()
        self.tol.setRange(0, 12)
        self.tol.setDecimals(2)
        self.tol.setValue(0.5)
        self.tol.setSuffix(" in")
        self.tol.setToolTip("A cut-in shallower than this is ignored")
        f.addRow("Tolerance:", self.tol)
        self.clear = QDoubleSpinBox()
        self.clear.setRange(0, 120)
        self.clear.setDecimals(1)
        self.clear.setValue(0)
        self.clear.setSuffix(" in")
        self.clear.setToolTip("Also list elements closer than this "
                              "(service and access space); 0 for hard "
                              "clashes only")
        f.addRow("Clearance:", self.clear)
        v.addLayout(f)
        lists = QHBoxLayout()
        self.cats_a, self.cats_b = QListWidget(), QListWidget()
        for lab, w in (("Check these in A", self.cats_a),
                       ("against these in B", self.cats_b)):
            col = QVBoxLayout()
            col.addWidget(QLabel(lab))
            w.setMaximumHeight(130)
            col.addWidget(w)
            lists.addLayout(col)
        v.addLayout(lists)
        t = self.table = QTableWidget(0, len(COLS))
        t.setHorizontalHeaderLabels(COLS)
        for c in (3, 4):
            t.horizontalHeader().setSectionResizeMode(c, QHeaderView.Stretch)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        v.addWidget(t, 1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        self.run_btn = box.addButton("Find Clashes", QDialogButtonBox.ActionRole)
        self.run_btn.clicked.connect(lambda: self.run())
        self.csv_btn = box.addButton("Export CSV…", QDialogButtonBox.ActionRole)
        self.csv_btn.clicked.connect(lambda: self.export_csv())
        self.bcf_btn = box.addButton("Export BCF…", QDialogButtonBox.ActionRole)
        self.bcf_btn.setToolTip("Open in Model Cloud and other BCF-reading "
                                "coordination programs")
        self.bcf_btn.clicked.connect(lambda: self.export_bcf())
        box.rejected.connect(self.reject)
        v.addWidget(box)
        if path_a:
            self.open_model("a", path_a)
        if path_b:
            self.open_model("b", path_b)
        self._enable()

    def _enable(self):
        self.run_btn.setEnabled(self.ma is not None)
        self.csv_btn.setEnabled(bool(self.hits))
        self.bcf_btn.setEnabled(bool(self.hits))

    def _fill_cats(self):
        ma = self.ma
        mb = self.mb or ma
        for w, m, pick in ((self.cats_a, ma, DEFAULT_A),
                           (self.cats_b, mb, DEFAULT_B)):
            w.clear()
            cats = m.categories() if m else []
            if mb is ma or self.mb is None:
                use = pick if any(c in pick for c in cats) else set(cats)
            else:
                use = set(cats)
            for c in cats:
                it = QListWidgetItem(c)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if c in use else Qt.Unchecked)
                w.addItem(it)

    def open_model(self, which, path=None):
        if path is None:
            path, _f = QFileDialog.getOpenFileName(
                self, f"Open Model {which.upper()}", "",
                "IFC model (*.ifc *.ifczip)")
            if not path:
                return None
        try:
            m = ic.load(path, label=os.path.basename(path))
        except im.IfcError as e:
            QMessageBox.information(self, self.windowTitle(), str(e))
            return None
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, self.windowTitle(),
                                f"That model couldn't be read: {e}")
            return None
        note = f"{os.path.basename(path)} - {len(m.elements)} elements" + (
            f" ({len(m.skipped)} with shapes not read)" if m.skipped else "")
        if which == "a":
            self.ma = m
            self.a_label.setText(note)
        else:
            self.mb = m
            self.b_label.setText(note)
        self._fill_cats()
        self._enable()
        return m

    def use_same(self):
        self.mb = None
        self.b_label.setText("Same as A")
        self._fill_cats()

    @staticmethod
    def _ticked(w):
        return {w.item(i).text() for i in range(w.count())
                if w.item(i).checkState() == Qt.Checked}

    def run(self):
        if self.ma is None:
            return []
        mb = self.mb or self.ma
        self.hits = ic.run(self.ma, mb, self._ticked(self.cats_a),
                           self._ticked(self.cats_b),
                           tolerance_ft=self.tol.value() / 12,
                           clearance_ft=self.clear.value() / 12)
        t = self.table
        t.setRowCount(len(self.hits))
        for i, r in enumerate(ic.plain(self.hits)):
            vals = [str(r["n"]), r["kind"], r["storey"],
                    r["a"] + (f" ({r['a_name']})" if r["a_name"] and
                              r["a_name"] not in r["a"] else ""),
                    r["b"] + (f" ({r['b_name']})" if r["b_name"] and
                              r["b_name"] not in r["b"] else ""),
                    ", ".join(f"{c:,.1f}" for c in r["point"]),
                    f"{r['gap_in']:.1f}" if r["kind"] != "hard" else ""]
            for c, val in enumerate(vals):
                t.setItem(i, c, QTableWidgetItem(val))
        n_hard = sum(1 for h in self.hits if h["kind"] == "hard")
        self.status.setText(
            f"{n_hard} hard clash(es)" + (
                f" and {len(self.hits) - n_hard} within the clearance"
                if len(self.hits) > n_hard else "") + ".  " +
            "; ".join(f"{a} / {b}: {h + c}"
                      for a, b, h, c in ic.summary(self.hits)[:6]))
        self._enable()
        return self.hits

    def _save(self, title, ext, filt):
        base = os.path.splitext(self.ma.path if self.ma else "model")[0]
        path, _f = QFileDialog.getSaveFileName(
            self, title, base + " - clashes" + ext, filt)
        return path or None

    def export_csv(self, path=None):
        path = path or self._save("Export CSV", ".csv", "CSV (*.csv)")
        return ic.to_csv(self.hits, path) if path else None

    def export_bcf(self, path=None):
        path = path or self._save("Export BCF", ".bcfzip",
                                  "BCF (*.bcfzip *.bcf)")
        if not path:
            return None
        return ic.to_bcf(self.hits, path, os.path.basename(
            self.ma.path if self.ma else ""))


def show(win=None, path_a=None, path_b=None, modal=False):
    dlg = ClashDialog(win, path_a, path_b)
    dlg.setAttribute(Qt.WA_DeleteOnClose)
    if modal:
        dlg.exec()
    else:
        dlg.show()
    return dlg
