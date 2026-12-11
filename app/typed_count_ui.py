"""Takeoff > Count From a Typed List."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QDialogButtonBox, QHeaderView, QLabel,
                               QMessageBox, QPlainTextEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import settings, typed_count

TITLE = "Count From a Typed List"
EXAMPLE = ("Water closets: WC, WC-#\nExit signs = EXIT\nP-#\n"
           "floor drains")


class TypedCountDialog(QDialog):
    def __init__(self, view, parent=None, text=""):
        super().__init__(parent)
        self.view = view
        self.rows = []
        self.counted = 0
        self.setWindowTitle(TITLE)
        self.resize(620, 640)
        v = QVBoxLayout(self)
        intro = QLabel(
            "Type what to count, one thing on a line, then Find. Write a "
            "line as <b>item name: labels to look for</b> (commas between "
            "labels; * any letters, ? one letter, # a number). A line with "
            "only a label is counted under that label. A plain name such "
            "as \"floor drains\" looks for the usual abbreviation and "
            "tells you which. Nothing is counted until you press Count.")
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.RichText)
        v.addWidget(intro)
        self.text = QPlainTextEdit(text or settings.get("typed_count_list",
                                                        ""))
        self.text.setPlaceholderText(EXAMPLE)
        self.text.setFixedHeight(150)
        v.addWidget(self.text)
        self.plan_only = QCheckBox("Leave out the title block, schedules, "
                                   "legends and notes")
        self.plan_only.setChecked(True)
        v.addWidget(self.plan_only)
        self.this_page = QCheckBox("This page only")
        v.addWidget(self.this_page)
        find = QPushButton("Find")
        find.clicked.connect(lambda: self.find())
        v.addWidget(find, 0, Qt.AlignLeft)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Count", "Item", "Found", "Looked for"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.itemChanged.connect(lambda _i: self._changed())
        v.addWidget(self.table, 1)
        self.summary = QLabel("Nothing found yet.")
        self.summary.setWordWrap(True)
        v.addWidget(self.summary)
        bb = QDialogButtonBox()
        self.count_btn = bb.addButton("Count", QDialogButtonBox.AcceptRole)
        self.count_btn.setEnabled(False)
        self.count_btn.clicked.connect(lambda: self.count())
        bb.addButton(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._filling = False

    def find(self, quiet=False):
        rows, bad = typed_count.parse(self.text.toPlainText())
        if not rows:
            if not quiet:
                QMessageBox.information(self, TITLE, "Type at least one "
                                        "thing to count, for example:\n\n"
                                        + EXAMPLE)
            return 0
        pages = [self.view.page] if self.this_page.isChecked() else None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.rows, info = typed_count.find(
                self.view.doc, rows, pages=pages,
                plan_area_only=self.plan_only.isChecked())
        except Exception as e:                            # noqa: BLE001
            QApplication.restoreOverrideCursor()
            if not quiet:
                QMessageBox.warning(self, TITLE, str(e))
            return 0
        QApplication.restoreOverrideCursor()
        settings.set("typed_count_list", self.text.toPlainText()[:8000])
        self._filling = True
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            n = len(r["hits"])
            tick = QTableWidgetItem()
            tick.setFlags(Qt.ItemIsUserCheckable | (Qt.ItemIsEnabled if n
                                                    else Qt.NoItemFlags))
            tick.setCheckState(Qt.Checked if n else Qt.Unchecked)
            found = str(n) + (f"  (+{r['left_out']} in schedules or notes)"
                              if r["left_out"] else "")
            looked = ", ".join(f"{la} ({c})"
                               for la, c in r["by_label"].items())
            if r["guessed"]:
                looked += "  - the usual abbreviation; check it"
            self.table.setItem(i, 0, tick)
            self.table.setItem(i, 1, QTableWidgetItem(r["name"]))
            self.table.setItem(i, 2, QTableWidgetItem(found))
            self.table.setItem(i, 3, QTableWidgetItem(looked))
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)
        self._filling = False
        self.extra = ""
        if bad:
            self.extra += f" {len(bad)} line(s) could not be used."
        if info.get("ocr_error"):
            self.extra += " Scanned pages were not searched: " + \
                info["ocr_error"]
        self._changed()
        return sum(len(r["hits"]) for r in self.rows)

    def ticked(self):
        return [r for i, r in enumerate(self.rows)
                if self.table.item(i, 0) is not None
                and self.table.item(i, 0).checkState() == Qt.Checked
                and r["hits"]]

    def _changed(self):
        if self._filling:
            return
        t = self.ticked()
        n = sum(len(r["hits"]) for r in t)
        none = [r["name"] for r in self.rows if not r["hits"]]
        said = f"{n} to count in {len(t)} item(s)."
        if none:
            said += " Nothing found for: " + ", ".join(none[:8]) + \
                ("…" if len(none) > 8 else "") + "."
        self.summary.setText(said + getattr(self, "extra", ""))
        self.count_btn.setEnabled(n > 0)

    def count(self):
        rows = self.ticked()
        if not rows:
            return 0
        made = typed_count.marks(self.view.doc, rows)
        n = self.view.apply_marks(made) if made else 0
        self.counted = n
        self.view.status.emit(
            f"Counted {n} in {len(rows)} item(s) from the typed list - "
            "Ctrl+Z takes them all back" if n else "Nothing counted")
        self.accept()
        return n


def open_dialog(win, show=True, text=""):
    v = getattr(win, "_view", None)
    if not v:
        return None
    dlg = TypedCountDialog(v, win, text)
    if show:
        dlg.exec()
    return dlg
