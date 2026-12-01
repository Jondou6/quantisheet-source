"""Bid-Day Spec Checklist window (Review > Bid-Day Spec Checklist…, Dec 1,
Jon): the spec book's required items that the takeoff never counted, each
decided on bid day (logic: specgap.py)."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QProgressDialog, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import specgap

COLS = ["Section", "Required item", "From", "Page", "In the takeoff",
        "Decision", "Note"]
RED, GREEN, GREY = QColor(250, 214, 210), QColor(214, 241, 222), \
    QColor(235, 235, 235)
YELLOW = QColor(255, 241, 189)          # only the same kind was found


def _it(text, tip=""):
    it = QTableWidgetItem(str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if tip:
        it.setToolTip(tip)
    return it


class SpecChecklistDialog(QDialog):
    def __init__(self, window, spec_path=None):
        super().__init__(window)
        self.win = window
        self.doc = window._view.doc
        self.spec_doc = None
        self.items = self.secs = None
        self.report = None
        self._rows = []
        self.setWindowTitle("Bid-Day Spec Checklist")
        self.resize(1150, 680)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Reads what each spec section requires (Section Includes and "
            "the Part 2 products) and looks for it in this job's takeoff "
            "and estimate. Decide every item not counted before the bid "
            "goes out. Double-click a line to see it in the spec book."))
        row = QHBoxLayout()
        kept = specgap.read(self.doc).get("spec") or ""
        self.path = QLineEdit(spec_path or (kept if os.path.exists(kept)
                                            else ""))
        self.path.setPlaceholderText("Spec book (project manual) PDF")
        b = QPushButton("Browse…")
        b.clicked.connect(self.browse)
        self.front = QCheckBox("Include Divisions 00-01")
        go = QPushButton("Read Spec Book")
        go.setDefault(True)
        go.clicked.connect(lambda: self.run())
        row.addWidget(self.path, 1)
        row.addWidget(b)
        row.addWidget(self.front)
        row.addWidget(go)
        lay.addLayout(row)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.Stretch)
        self.table.itemDoubleClicked.connect(self.show_in_spec)
        self.table.itemChanged.connect(self._note_changed)
        lay.addWidget(self.table, 1)
        self.show_counted = QCheckBox("Show items the takeoff counted too")
        self.show_counted.toggled.connect(self.fill)
        lay.addWidget(self.show_counted)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.xl = bb.addButton("Export to Excel…",
                               QDialogButtonBox.ActionRole)
        self.xl.clicked.connect(lambda: self.export())
        self.xl.setEnabled(False)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._filling = False

    def browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "Spec Book", "",
                                           "PDF (*.pdf)")
        if p:
            self.path.setText(p)

    def run(self, vocab=None):
        import fitz
        p = self.path.text().strip()
        if not p or not os.path.exists(p):
            QMessageBox.warning(self, self.windowTitle(),
                                "Pick the spec book (project manual) PDF.")
            return None
        try:
            if self.spec_doc is not None:
                self.spec_doc.close()
            self.spec_doc = fitz.open(p)
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        dlg = QProgressDialog("Reading the spec book…", "Stop", 0, 1, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(400)

        def progress(k, n, sec):
            dlg.setMaximum(n)
            dlg.setValue(k)
            dlg.setLabelText(f"Reading section {sec} ({k + 1} of {n})…")
            QApplication.processEvents()
            return dlg.wasCanceled()

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.items, self.secs = specgap.read_book(
                self.spec_doc, front_end=self.front.isChecked(),
                progress=progress)
            self.report = specgap.checklist(
                self.doc, items=self.items, secs=self.secs, vocab=vocab,
                front_end=self.front.isChecked())
        except Exception as e:                            # noqa: BLE001
            self.report = None
            QMessageBox.warning(self, self.windowTitle(),
                                f"The spec book couldn't be read: {e}")
        finally:
            QApplication.restoreOverrideCursor()
            dlg.close()
        if self.report is not None:
            data = specgap.read(self.doc)
            if data.get("spec") != p:
                data["spec"] = p
                specgap.write(self.doc, data)
                self._changed()
            if not self.secs:
                self.head.setText("No CSI sections were found in that "
                                  "PDF - is it the spec book?")
        self.fill()
        self.xl.setEnabled(self.report is not None)
        return self.report

    def refresh(self):
        """Decisions changed: rebuild from what was read."""
        if self.items is None:
            return None
        self.report = specgap.checklist(
            self.doc, items=self.items, secs=self.secs,
            front_end=self.front.isChecked())
        self.fill()
        return self.report

    def fill(self):
        rep = self.report
        self._filling = True
        try:
            self.table.setRowCount(0)
            if not rep:
                return
            if self.secs:
                self.head.setText(specgap.summary(rep))
            show = self.show_counted.isChecked()
            self._rows = [("empty", s) for s in rep["empty"]] + \
                [("item", r) for r in rep["rows"] if show or not r["counted"]]
            self.table.setRowCount(len(self._rows))
            for i, (kind, r) in enumerate(self._rows):
                if kind == "empty":
                    vals = [r["number"], f"{r['title']} - nothing of "
                            f"division {r['division']} in the takeoff",
                            "whole section", r["start"] + 1, "no"]
                    for c, v in enumerate(vals):
                        it = _it(v)
                        it.setBackground(RED)
                        self.table.setItem(i, c, it)
                    self.table.setItem(i, 5, _it(""))
                    self.table.setItem(i, 6, _it(""))
                    continue
                vals = [r["section"], r["text"],
                        "Section Includes" if r["kind"] == "includes" else
                        "Part 2 product", r["page"] + 1,
                        f"yes - {r['by']}" if r["counted"] else
                        f"CHECK - only {r['by']} (same kind)" if r.get("maybe")
                        else "NOT COUNTED"]
                for c, v in enumerate(vals):
                    it = _it(v, r["title"] if c == 0 else "")
                    it.setBackground(GREEN if r["counted"] else
                                     GREY if r["decision"] else
                                     YELLOW if r.get("maybe") else RED)
                    self.table.setItem(i, c, it)
                if r["counted"]:
                    self.table.setItem(i, 5, _it(""))
                    self.table.setItem(i, 6, _it(""))
                    continue
                box = QComboBox()
                box.addItems(["(decide)"] + list(specgap.DECISIONS))
                if r["decision"]:
                    box.setCurrentText(r["decision"])
                box.currentIndexChanged.connect(
                    lambda _k, row=r, b=box: self.set_decision(
                        row, "" if b.currentIndex() == 0 else
                        b.currentText()))
                self.table.setCellWidget(i, 5, box)
                note = QTableWidgetItem(r["note"])
                note.setData(Qt.UserRole, i)
                self.table.setItem(i, 6, note)
            self.table.resizeColumnsToContents()
            self.table.horizontalHeader().setSectionResizeMode(
                1, QHeaderView.Stretch)
        finally:
            self._filling = False

    def set_decision(self, row, decision, note=None):
        specgap.decide(self.doc, row, decision,
                       row.get("note", "") if note is None else note)
        self._changed()
        return self.refresh()

    def _note_changed(self, item):
        if self._filling or item.column() != 6:
            return
        i = item.data(Qt.UserRole)
        if i is None or not 0 <= i < len(self._rows):
            return
        r = self._rows[i][1]
        # a note is kept even before a decision is picked (Chief's B2)
        specgap.decide(self.doc, r, r.get("decision", ""), item.text())
        r["note"] = item.text()
        self._changed()

    def show_in_spec(self, *_):
        i = self.table.currentRow()
        if not 0 <= i < len(self._rows):
            return None
        kind, r = self._rows[i]
        page = r["start"] if kind == "empty" else r["page"]
        rect = (0, 0, 612, 120) if kind == "empty" else r["rect"]
        from . import source_view
        return source_view.show(
            self, {"file": self.path.text().strip(), "page": page,
                   "rect": list(rect)},
            r["number"] if kind == "empty" else
            f"{r['section']}: {r['text']}", modal=False)

    def export(self, path=None):
        if not self.report:
            return None
        if not path:
            from .reportname import report_file_name
            proj = os.path.splitext(os.path.basename(
                getattr(self.win, "_path", "") or
                getattr(self.doc, "name", "") or ""))[0]
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Spec Checklist",
                report_file_name("Spec Checklist", proj, ext=".xlsx"),
                "Excel (*.xlsx)")
        if not path:
            return None
        return specgap.export_xlsx(self.report, path)

    def _changed(self):
        try:
            self.win._doc_edited()
        except Exception:                                 # noqa: BLE001
            pass

    def done(self, r):
        if self.spec_doc is not None:
            try:
                self.spec_doc.close()
            except Exception:                             # noqa: BLE001
                pass
            self.spec_doc = None
        super().done(r)
