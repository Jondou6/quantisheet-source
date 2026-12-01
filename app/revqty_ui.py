"""Revision Quantity Tracker window (Takeoff > Revision Quantity
Tracker…, Dec 1, Jon): pick the newer set or addendum, and every sheet's
quantity change and bid price change is listed - "A-201: +42 LF Wall,
-1 EA Door, +$3,180"."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QProgressDialog, QPushButton, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import dmoney, revqty

COLS = ["Sheet", "What changed", "Measured by", "Quantity change",
        "Bid price change"]
DETAIL = ["Quantity", "Unit", "Before", "After", "Change", "Rate",
          "Bid price change"]


def _it(text, right=False):
    it = QTableWidgetItem(str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if right:
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return it


def _n(v):
    return f"{v:,.1f}".rstrip("0").rstrip(".") if v else "0"


class RevisionQtyDialog(QDialog):
    def __init__(self, window, other=None):
        super().__init__(window)
        self.win = window
        self.doc = window._view.doc
        self.other_doc = None
        self.report = None
        self.setWindowTitle("Revision Quantity Tracker")
        self.resize(1080, 660)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Pick the newer plan set or addendum. Each sheet is lined up "
            "with this drawing's sheet; for every sheet that changed, the "
            "takeoff is measured on both versions and the difference is "
            "priced at this job's own rates (with overhead and profit)."))
        row = QHBoxLayout()
        self.path = QLineEdit(other or "")
        self.path.setPlaceholderText("Newer set or addendum (PDF)")
        pick = QPushButton("Browse…")
        pick.clicked.connect(self.browse)
        self.swap = QCheckBox("This drawing is the newer set")
        self.swap.setToolTip("Leave unticked when this drawing is the job "
                             "and the file picked is the newer set. "
                             "Prices always come from this drawing's "
                             "estimate.")
        go = QPushButton("Compare")
        go.setDefault(True)
        go.clicked.connect(lambda: self.run())
        row.addWidget(self.path, 1)
        row.addWidget(pick)
        row.addWidget(self.swap)
        row.addWidget(go)
        lay.addLayout(row)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        split = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.itemSelectionChanged.connect(self.show_detail)
        self.table.itemDoubleClicked.connect(self.go_to)
        split.addWidget(self.table)
        self.detail = QTableWidget(0, len(DETAIL))
        self.detail.setHorizontalHeaderLabels(DETAIL)
        self.detail.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self.detail.verticalHeader().hide()
        split.addWidget(self.detail)
        split.setSizes([400, 200])
        lay.addWidget(split, 1)
        self.unchanged = QCheckBox("Show unchanged sheets")
        self.unchanged.toggled.connect(self.fill)
        lay.addWidget(self.unchanged)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.copy_btn = bb.addButton("Copy as Text",
                                     QDialogButtonBox.ActionRole)
        self.copy_btn.clicked.connect(self.copy_text)
        self.xl_btn = bb.addButton("Export to Excel…",
                                   QDialogButtonBox.ActionRole)
        self.xl_btn.clicked.connect(lambda: self.export())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._rows = []
        self._enable()

    def _enable(self):
        on = self.report is not None
        self.copy_btn.setEnabled(on)
        self.xl_btn.setEnabled(on)

    def browse(self):
        p, _ = QFileDialog.getOpenFileName(
            self, "Newer Set or Addendum", "", "PDF (*.pdf)")
        if p:
            self.path.setText(p)

    def sides(self):
        if self.swap.isChecked():
            return self.other_doc, self.doc
        return self.doc, self.other_doc

    def run(self, rate=None):
        import fitz
        p = self.path.text().strip()
        if not p or not os.path.exists(p):
            QMessageBox.warning(self, "Revision Quantity Tracker",
                                "Pick the newer set or addendum's PDF.")
            return None
        try:
            if self.other_doc is not None:
                self.other_doc.close()
            self.other_doc = fitz.open(p)
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, "Revision Quantity Tracker", str(e))
            return None
        old, new = self.sides()
        dlg = QProgressDialog("Comparing sheets…", "Stop", 0, 1, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(400)

        def progress(k, n, sheet):
            dlg.setMaximum(n)
            dlg.setValue(k)
            dlg.setLabelText(f"Measuring {sheet or f'sheet {k + 1}'} on "
                             f"both sets ({k + 1} of {n})…")
            QApplication.processEvents()
            return dlg.wasCanceled()

        if rate is None:
            rate = revqty.rates(self.doc)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.report = revqty.track(old, new, rate=rate,
                                       progress=progress)
        except Exception as e:                            # noqa: BLE001
            self.report = None
            QMessageBox.warning(self, "Revision Quantity Tracker",
                                f"Could not compare the sets: {e}")
        finally:
            QApplication.restoreOverrideCursor()
            dlg.close()
        self.fill()
        self._enable()
        return self.report

    def fill(self):
        rep = self.report
        if not rep:
            self.head.setText("")
            self.table.setRowCount(0)
            return
        self.head.setText(revqty.summary(rep))
        # an incomplete total must not look complete (Chief's B3)
        self.head.setStyleSheet("color:#b3261e;font-weight:600"
                                if rep.get("unmeasured") else "")
        show_all = self.unchanged.isChecked()
        self._rows = [s for s in rep["sheets"]
                      if show_all or s["status"] != "same"]
        self.table.setRowCount(len(self._rows))
        what = {"same": "no change", "new": "new sheet",
                "removed": "removed", "changed": "changed"}
        for r, s in enumerate(self._rows):
            text = revqty.line(s).split(": ", 1)[-1]
            qty = ", ".join(
                f"{revqty._qty(x['change'], x['unit'])} {x['unit']} "
                f"{x['name']}" for x in s["rows"]) or (s["why"] or "-")
            if s["status"] == "changed" and s.get("changed_pct"):
                state = f"changed ({s['changed_pct']:.0f}% of the sheet)"
            else:
                state = what[s["status"]]
            money = ("" if s["status"] == "same" else
                     revqty.money(s["dollars"]) +
                     ("" if s["priced_all"] else " + not priced")
                     if s["dollars"] is not None else
                     ("not priced" if s["rows"] else ""))
            vals = [s["sheet"] or "", state, s["source"], qty, money]
            for c, v in enumerate(vals):
                it = _it(v, right=c == 4)
                if c == 3:
                    it.setToolTip(text)
                self.table.setItem(r, c, it)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        if self._rows:
            self.table.selectRow(0)
        else:
            self.detail.setRowCount(0)

    def show_detail(self):
        r = self.table.currentRow()
        rows = self._rows[r]["rows"] if 0 <= r < len(self._rows) else []
        self.detail.setRowCount(len(rows))
        for i, x in enumerate(rows):
            rate = "not priced" if x["rate"] is None else \
                f"{dmoney.fmt(dmoney.cents(x['rate']))}/{x['unit']}"
            money = "" if x["dollars"] is None else revqty.money(x["dollars"])
            vals = [x["name"], x["unit"], _n(x["before"]), _n(x["after"]),
                    revqty._qty(x["change"], x["unit"]), rate, money]
            for c, v in enumerate(vals):
                self.detail.setItem(i, c, _it(v, right=c >= 2))
        self.detail.resizeColumnsToContents()
        self.detail.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)

    def go_to(self, *_):
        """Double-click: this drawing's version of the sheet."""
        r = self.table.currentRow()
        if not 0 <= r < len(self._rows):
            return
        s = self._rows[r]
        page = s["new"] if self.swap.isChecked() else s["old"]
        if page is not None:
            self.win._go_page(page)

    def text(self):
        rep = self.report
        lines = [revqty.summary(rep)]
        lines += [revqty.line(s) for s in rep["sheets"]
                  if s["status"] != "same"]
        return "\n".join(lines)

    def copy_text(self):
        if self.report:
            QApplication.clipboard().setText(self.text())

    def export(self, path=None):
        if not self.report:
            return None
        if not path:
            from .reportname import report_file_name
            proj = os.path.splitext(os.path.basename(
                getattr(self.win, "_path", "") or
                getattr(self.doc, "name", "") or ""))[0]
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Revision Quantities",
                report_file_name("Revision Quantities", proj, ext=".xlsx"),
                "Excel (*.xlsx)")
        if not path:
            return None
        return revqty.export_xlsx(self.report, path)

    def done(self, r):
        if self.other_doc is not None:
            try:
                self.other_doc.close()
            except Exception:                             # noqa: BLE001
                pass
            self.other_doc = None
        super().done(r)
