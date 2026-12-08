"""Estimate > Fill Bid Form from Excel (logic: bidform_fill.py).

Pick the bid form PDF (or the whole spec book) and the completed
spreadsheet; Fill & Check puts the prices on the form, makes the form do
its own math and shows every line checked before anything is saved. The
bid form's pages can also be saved as a file of their own."""
import os
import shutil
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                               QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import bidform_fill as BF

GREEN, GREY, RED = QColor("#d6f1de"), QColor("#ebebeb"), QColor("#fad6d2")


def _ranges(pages):
    """[13, 14, 16] -> "13-14, 16" (1-based in, text out)."""
    out = []
    for p in pages:
        if out and p == out[-1][1] + 1:
            out[-1][1] = p
        else:
            out.append([p, p])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


class FillBidForm(QDialog):
    COLS = ("Page", "Item", "Description", "Qty", "Unit", "Unit price",
            "Extended (PDF)", "Qty x price", "Spreadsheet", "Check")

    def __init__(self, parent=None, pdf=None, open_result=None, ai=None):
        super().__init__(parent)
        self.setWindowTitle("Fill Bid Form from Excel")
        self.resize(980, 620)
        self.open_result = open_result
        self.ai = ai                      # the picked AI's ask(prompt), or None
        self.result = None
        self.tmp = None
        lay = QVBoxLayout(self)
        g = QGridLayout()
        self.pdf = QLineEdit(pdf or "")
        self.sheet = QLineEdit()
        self.pages = QLineEdit()
        self.pages.setPlaceholderText("found for you, or type like 13-14")
        for r, (label, edit, fn) in enumerate((
                ("Bid form or spec book (PDF):", self.pdf, self.pick_pdf),
                ("Completed spreadsheet (Excel):", self.sheet,
                 self.pick_sheet),
                ("Bid form pages:", self.pages, self.find_pages))):
            g.addWidget(QLabel(label), r, 0)
            g.addWidget(edit, r, 1)
            b = QPushButton("Find" if edit is self.pages else "Pick…")
            b.clicked.connect(lambda _c=False, f=fn: f())
            g.addWidget(b, r, 2)
        lay.addLayout(g)
        self.only = QCheckBox("Save only the bid form pages (a file of its "
                              "own, not the whole spec book)")
        lay.addWidget(self.only)
        name, note = BF.ai_words()
        self.use_ai = QCheckBox(f"If the lines don't line up, ask {name} to "
                                f"match them. {note}")
        self.use_ai.setChecked(ai is not None)
        self.use_ai.setEnabled(ai is not None)
        lay.addWidget(self.use_ai)
        self.keep = QCheckBox("Keep the saved PDF up to date: fill it again "
                              "and check the math every time the spreadsheet "
                              "is saved (Estimate > Linked Bid Forms)")
        self.keep.setChecked(True)
        lay.addWidget(self.keep)
        row = QHBoxLayout()
        for text, fn in (("Fill && Check", self.fill),
                         ("Save Filled PDF…", self.save),
                         ("Save Bid Form Pages as Own File…", self.extract)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, f=fn: f())
            row.addWidget(b)
            if fn == self.save:
                self.save_btn = b
                b.setEnabled(False)
        row.addStretch(1)
        lay.addLayout(row)
        self.note = QLabel("Pick the PDF and the spreadsheet, then Fill & "
                           "Check. Nothing is saved until you choose Save.")
        self.note.setWordWrap(True)
        self.note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.note)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    # ---- picking ------------------------------------------------------------------
    def pick_pdf(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Bid Form or Spec "
                                                  "Book", "", "PDF (*.pdf)")
        if path:
            self.pdf.setText(path)
            self.pages.clear()
        return path

    def pick_sheet(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Completed Spreadsheet", os.path.dirname(
                    self.pdf.text()), "Spreadsheet (*.xlsx *.xlsm *.csv)")
        if path:
            self.sheet.setText(path)
        return path

    def _warn(self, text):
        QMessageBox.warning(self, self.windowTitle(), text)

    def _page_list(self):
        import fitz
        t = self.pages.text().strip()
        if not t:
            return None
        with fitz.open(self.pdf.text()) as d:
            return BF.parse_pages(t, d.page_count)

    def find_pages(self):
        import fitz
        if not os.path.isfile(self.pdf.text()):
            self._warn("Pick the bid form or spec book PDF first.")
            return None
        n = None
        if os.path.isfile(self.sheet.text()):
            try:
                n = len(BF.read_sheet(self.sheet.text())["items"])
            except BF.FillError:
                n = None
        with fitz.open(self.pdf.text()) as d:
            pages, how = BF.form_pages(d, n, ai=self._ai())
        if not pages:
            self.note.setText("No bid form found in that PDF. Type its pages "
                              "(like 13-14).")
            return []
        self.pages.setText(_ranges([p + 1 for p in pages]))
        self.note.setText(f"Bid form on page(s) {self.pages.text()} (found by "
                          f"{how}). Change them if that's not right.")
        return pages

    def _ai(self):
        return self.ai if self.use_ai.isChecked() else None

    # ---- fill and check ------------------------------------------------------------
    def fill(self):
        if not os.path.isfile(self.pdf.text()):
            self._warn("Pick the bid form or spec book PDF first.")
            return None
        if not os.path.isfile(self.sheet.text()):
            self._warn("Pick the completed spreadsheet first.")
            return None
        if self.tmp is None:
            self.tmp = tempfile.mkdtemp(prefix="qs-bidform-")
        out = os.path.join(self.tmp, "filled.pdf")
        try:
            pages = self._page_list()
            self.result = BF.run(self.pdf.text(), self.sheet.text(), out,
                                 pages=pages, ai=self._ai(),
                                 only_form=self.only.isChecked())
        except BF.FillError as e:
            self.note.setText(str(e))
            self.save_btn.setEnabled(False)
            return None
        self.pages.setText(_ranges([p + 1 for p in
                                    self.result["form"]["pages"]]))
        self.note.setText(BF.summary(self.result))
        self._show(self.result["check"])
        self.save_btn.setEnabled(True)
        return self.result

    def _show(self, c):
        rows = c["lines"]
        self.table.setRowCount(len(rows) + 1)
        for r, x in enumerate(rows):
            vals = (x["page"], x["no"], x["desc"], f"{x['qty']:,}", x["unit"],
                    BF.money(x["price"], BF._dp(x["price"])),
                    BF.money(x["ext_pdf"]),
                    BF.money(x["ext_calc"]), BF.money(x["ext_sheet"]),
                    ("OK" + (" - " + x["note"] if x["note"] else ""))
                    if x["ok"] else x["note"])
            color = (GREY if x["printed"] else GREEN) if x["ok"] else RED
            for col, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setBackground(color)
                if col in (0, 3, 5, 6, 7, 8):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, col, it)
        r = len(rows)
        for col, v in ((2, "Total"), (6, BF.money(c["total_pdf"])),
                       (7, BF.money(c["total_sum"])),
                       (8, BF.money(c["total_sheet"])),
                       (9, "OK" if c["ok"] else "CHECK")):
            it = QTableWidgetItem(v)
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            if col >= 6 and col < 9:
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(r, col, it)
        for x in c.get("after") or []:
            r = self.table.rowCount()
            self.table.setRowCount(r + 1)
            vals = {1: x["no"], 2: x["label"], 6: BF.money(x["amount_pdf"]),
                    7: BF.money(x["amount_calc"]),
                    8: BF.money(x["amount_sheet"]),
                    9: "OK" if x["ok"] else x["note"]}
            for col, v in vals.items():
                it = QTableWidgetItem(str(v))
                it.setBackground(GREEN if x["ok"] else RED)
                if 6 <= col < 9:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, col, it)
        self.table.resizeColumnsToContents()

    def _default_out(self, suffix):
        base = os.path.splitext(self.pdf.text())[0]
        return f"{base} - {suffix}.pdf"

    def save(self, path=None):
        if not self.result:
            return None
        if not self.result["check"]["ok"] and path is None and \
                QMessageBox.question(
                    self, self.windowTitle(), "The math check found "
                    "problems (the red lines). Save anyway?") != \
                QMessageBox.Yes:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save Filled Bid Form", self._default_out(
                    "Bid Form Filled"), "PDF (*.pdf)")
            if not path:
                return None
        shutil.copyfile(self.result["out"], path)
        self.note.setText(f"Saved {os.path.basename(path)}. "
                          + BF.summary(self.result))
        if self.keep.isChecked():
            self.link(path)
        if self.open_result:
            self.open_result(path)
        return path

    def link(self, out):
        """Link the bid form to the spreadsheet: `out` is filled again every
        time the spreadsheet is saved (bidform_link.py)."""
        from . import bidform_link as BL
        c = self.result["check"]
        try:
            link = BL.add(self.pdf.text(), self.sheet.text(), out,
                          pages=self.result["form"]["pages"],
                          only_form=self.only.isChecked(),
                          last={"ok": c["ok"], "total": str(BF.final_total(c)),
                                "total_words": BF.final_words(c),
                                "problems": c["problems"][:20]})
            BL.embed(out, link)
        except BF.FillError as e:
            self.note.setText(self.note.text() + "\n" + str(e))
            return None
        win = self.parent()
        if win is not None and hasattr(win, "_flash"):
            from . import bidform_link_ui
            bidform_link_ui.start(win).refresh()
        self.note.setText(self.note.text() + "\nLinked: it's filled again "
                          f"every time {os.path.basename(self.sheet.text())} "
                          "is saved, while QuantiSheet is open.")
        return link

    def extract(self, path=None):
        if not os.path.isfile(self.pdf.text()):
            self._warn("Pick the spec book PDF first.")
            return None
        try:
            pages = self._page_list()
            if pages is None:
                pages = self.find_pages()
            if not pages:
                return None
            if path is None:
                path, _ = QFileDialog.getSaveFileName(
                    self, "Save Bid Form Pages", self._default_out(
                        "Bid Form"), "PDF (*.pdf)")
                if not path:
                    return None
            BF.extract(self.pdf.text(), pages, path)
        except BF.FillError as e:
            self._warn(str(e))
            return None
        self.note.setText(f"Saved page(s) {_ranges([p + 1 for p in pages])} "
                          f"as {os.path.basename(path)}. To fill it, pick it "
                          "as the bid form above.")
        return path

    def done(self, r):
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None
        super().done(r)
