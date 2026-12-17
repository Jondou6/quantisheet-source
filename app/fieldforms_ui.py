"""Project > Custom Forms (Dec 12): make
forms, fill them in, save them as PDFs. fieldforms.py keeps them. The
same windows run on the web (app/webapi.py DIALOGS "fieldforms")."""
import datetime as dt

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QAbstractItemView)

from . import fieldforms as ff

HOW = ("One field to a line: its name, | and its type - text, long, "
       "number, calc, yesno, choice, check, date or signature. A choice "
       "lists its options after a second |; a calc has its formula there "
       "(Trucks * Yards per truck). Add | required to make a field "
       "required. ## starts a section.")


class TemplateDialog(QDialog):
    """Make or change one form."""

    def __init__(self, name="", text="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Form Design")
        v = QVBoxLayout(self)
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("Form name (e.g. Concrete Pour Log)")
        self.name.setAccessibleName("Form name")
        v.addWidget(self.name)
        how = QLabel(HOW)
        how.setWordWrap(True)
        v.addWidget(how)
        self.text = QPlainTextEdit()
        self.text.setPlainText(text)
        self.text.setAccessibleName("Fields")
        self.text.setPlaceholderText("Pour location | text | required\n"
                                     "Trucks | number\nYards per truck | "
                                     "number\nTotal yards | calc | Trucks * "
                                     "Yards per truck")
        v.addWidget(self.text, 1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Save |
                              QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.resize(560, 520)

    def _save(self):
        if not self.name.text().strip():
            self.msg.setText("Name the form.")
            return
        try:
            ff.parse(self.text.toPlainText())
        except ff.FormError as e:
            self.msg.setText(str(e))
            return
        self.accept()


class FillDialog(QDialog):
    """Fill in one form. result: "draft" or "submit" in self.choice."""

    def __init__(self, tmpl, values=None, by="", parent=None):
        super().__init__(parent)
        self.tmpl, self.choice = tmpl, None
        self.setWindowTitle(tmpl["name"])
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.by = QLineEdit(by)
        self.by.setAccessibleName("Filled in by")
        form.addRow("Filled in by:", self.by)
        self.w = {}
        values = values or {}
        section = None
        for f in tmpl["fields"]:
            if f["section"] != section:
                section = f["section"]
                if section:
                    h = QLabel(f"<b>{section}</b>")
                    form.addRow(h)
            val = values.get(f["key"], "")
            t = f["type"]
            if t in ("yesno", "choice"):
                w = QComboBox()
                for o in (ff.YESNO if t == "yesno" else [""] + f["options"]):
                    w.addItem(o)
                if val:
                    w.setCurrentText(val)
                w.currentIndexChanged.connect(lambda *_: self.recalc())
            elif t == "check":
                w = QCheckBox("")
                w.setChecked(val == "Yes")
            elif t == "date":
                w = QDateEdit()
                w.setCalendarPopup(True)
                w.setDisplayFormat("yyyy-MM-dd")
                d = val or dt.date.today().isoformat()
                w.setDate(QDate.fromString(d, "yyyy-MM-dd"))
            elif t == "long":
                w = QPlainTextEdit()
                w.setPlainText(val)
            else:
                w = QLineEdit(val)
                if t == "calc":
                    w.setReadOnly(True)
                    w.setPlaceholderText("works itself out")
                elif t == "signature":
                    w.setPlaceholderText("Type your name to sign")
                elif t == "number":
                    w.setPlaceholderText("0")
                    w.textChanged.connect(lambda *_: self.recalc())
            w.setAccessibleName(f["label"])
            self.w[f["key"]] = w
            form.addRow(f["label"] + (" *" if f["required"] else "") + ":",
                        w)
        v.addLayout(form)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        row = QHBoxLayout()
        for label, what in (("Save Draft", "draft"), ("Submit", "submit")):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, what=what: self._done_with(
                what))
            row.addWidget(b)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        v.addLayout(row)
        self.recalc()
        self.resize(520, 640)

    def values(self):
        out = {}
        for f in self.tmpl["fields"]:
            w = self.w[f["key"]]
            t = f["type"]
            if t in ("yesno", "choice"):
                out[f["key"]] = w.currentText()
            elif t == "check":
                out[f["key"]] = "Yes" if w.isChecked() else ""
            elif t == "date":
                out[f["key"]] = w.date().toString("yyyy-MM-dd")
            elif t == "long":
                out[f["key"]] = w.toPlainText()
            else:
                out[f["key"]] = w.text()
        return out

    def recalc(self):
        try:
            vals = ff.calculate(self.tmpl["fields"], self.values())
        except (ff.FormError, ValueError):
            return
        for f in self.tmpl["fields"]:
            if f["type"] == "calc":
                self.w[f["key"]].setText(vals.get(f["key"], ""))

    def _done_with(self, what):
        self.recalc()
        if what == "submit":
            bad = ff.check(self.tmpl["fields"],
                           ff.calculate(self.tmpl["fields"], self.values()))
            if bad:
                self.msg.setText("Not submitted yet: " + " ".join(bad))
                return
        self.choice = what
        self.accept()


class FormsWindow(QDialog):
    def __init__(self, parent=None, path=None, comp=None):
        super().__init__(parent)
        self.path, self.comp = path, comp
        self.setWindowTitle("Custom Forms")
        self.store = ff.load(path)
        if not self.store["templates"]:
            ff.add_built_ins(self.store)
            ff.save(self.store, path)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Form:"))
        self.pick = QComboBox()
        self.pick.setAccessibleName("Form")
        top.addWidget(self.pick, 1)
        v.addLayout(top)
        row = QHBoxLayout()
        for label, fn in (("Fill In New", self.new_clicked),
                          ("Make a Form…", self.make_clicked),
                          ("Change This Form…", self.edit_clicked)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row.addWidget(b)
        v.addLayout(row)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Number", "Status", "Made",
                                              "By", "First answer"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAccessibleName("Filled forms")
        v.addWidget(self.table, 1)
        row2 = QHBoxLayout()
        for label, fn in (("Open", self.open_clicked),
                          ("Save PDF…", self.pdf_clicked),
                          ("Save All as CSV…", self.csv_clicked)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row2.addWidget(b)
        v.addLayout(row2)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill_pick()
        self.pick.currentIndexChanged.connect(lambda *_: self.draw())
        self.draw()
        self.resize(760, 560)

    # ---- helpers ------------------------------------------------------------
    def _save(self):
        ff.save(self.store, self.path)

    def _fill_pick(self, select=None):
        self.pick.blockSignals(True)
        self.pick.clear()
        for t in self.store["templates"]:
            self.pick.addItem(t["name"], t["id"])
        if select:
            for i in range(self.pick.count()):
                if self.pick.itemData(i) == select:
                    self.pick.setCurrentIndex(i)
        self.pick.blockSignals(False)

    def tmpl(self):
        tid = self.pick.currentData()
        return ff.template(self.store, tid) if tid else None

    def rows(self):
        t = self.tmpl()
        return ff.forms_of(self.store, t["id"]) if t else []

    def draw(self):
        t = self.tmpl()
        rows = self.rows()
        self.table.setRowCount(len(rows))
        first = t["fields"][0]["key"] if t and t["fields"] else ""
        for r, f in enumerate(rows):
            for c, val in enumerate((f["number"], f["status"],
                                     f["made"].replace("T", " "), f["by"],
                                     f["values"].get(first, ""))):
                self.table.setItem(r, c, QTableWidgetItem(str(val)))
        self.msg.setText(f"{len(rows)} filled in." if rows else
                         "None filled in yet: Fill In New.")

    def selected(self):
        r = self.table.currentRow()
        rows = self.rows()
        if r < 0 or r >= len(rows):
            self.msg.setText("Pick a filled form in the list.")
            return None
        return rows[r]

    # ---- buttons ------------------------------------------------------------
    def new_clicked(self):
        t = self.tmpl()
        if t is None:
            return None
        dlg = FillDialog(t, by=self.store.get("last_by", ""), parent=self)
        if not dlg.exec() or not dlg.choice:
            return None
        try:
            f = ff.new_form(self.store, t["id"], dlg.values(),
                            by=dlg.by.text(), submit=dlg.choice == "submit")
        except ff.FormError as e:
            self.msg.setText(str(e))
            return None
        self.store["last_by"] = dlg.by.text()
        self._save()
        self.draw()
        self.msg.setText(f"{f['number']} {f['status'].lower()}.")
        return f

    def open_clicked(self):
        f = self.selected()
        if f is None:
            return None
        t = ff.template(self.store, f["template_id"])
        if f["status"] == "Submitted":
            QMessageBox.information(self, f["number"], "\n".join(
                f"{x['label']}: {f['values'].get(x['key'], '')}"
                for x in t["fields"]))
            return f
        dlg = FillDialog(t, f["values"], f["by"], parent=self)
        if not dlg.exec() or not dlg.choice:
            return None
        try:
            ff.update_form(self.store, f["id"], dlg.values(),
                           submit=dlg.choice == "submit")
        except ff.FormError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self.draw()
        return f

    def make_clicked(self):
        dlg = TemplateDialog(parent=self)
        if not dlg.exec():
            return None
        try:
            t = ff.add_template(self.store, dlg.name.text(),
                                dlg.text.toPlainText())
        except ff.FormError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self._fill_pick(t["id"])
        self.draw()
        self.msg.setText(f"Made {t['name']}: Fill In New to use it.")
        return t

    def edit_clicked(self):
        t = self.tmpl()
        if t is None:
            return None
        dlg = TemplateDialog(t["name"], ff.text_of(t["fields"]), self)
        if not dlg.exec():
            return None
        try:
            ff.update_template(self.store, t["id"], dlg.text.toPlainText(),
                               dlg.name.text())
        except ff.FormError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self._fill_pick(t["id"])
        self.draw()
        self.msg.setText("Saved. Forms already filled in keep their answers.")
        return t

    def pdf_clicked(self, path=None):
        f = self.selected()
        if f is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save PDF", f"{f['template']} {f['number']}.pdf",
                "PDF (*.pdf)")
            if not path:
                return None
        ff.pdf(self.store, f["id"], path, self.comp)
        self.msg.setText(f"Saved {f['number']} as a PDF.")
        return path

    def csv_clicked(self, path=None):
        t = self.tmpl()
        if t is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save CSV", f"{t['name']}.csv", "CSV (*.csv)")
            if not path:
                return None
        ff.export_csv(self.store, t["id"], path)
        self.msg.setText(f"Saved every {t['name']} as a CSV.")
        return path


def open_window(parent=None):
    w = FormsWindow(parent)
    w.show()
    return w
