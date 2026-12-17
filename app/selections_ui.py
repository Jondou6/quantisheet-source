"""Project > Client Selections (Dec 12): what
the client still has to pick for each job, against its allowance, with
options, pictures and approval. selections.py keeps them. The same
windows run on the web (app/webapi.py DIALOGS "selections")."""
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import selections as sl

COLS = ["Number", "Room", "Item", "Allowance", "Chosen", "Cost",
        "Over/under", "Pick by", "Status"]


class ItemDialog(QDialog):
    """Add or change one selection (room, thing, allowance, qty, date)."""

    def __init__(self, it=None, parent=None):
        super().__init__(parent)
        it = it or {}
        self.setWindowTitle("Selection")
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.f = {}
        for key, label, hint in (
                ("room", "Room", "Kitchen"),
                ("category", "Item", "Faucet"),
                ("allowance", "Allowance ($)", "350"),
                ("qty", "Quantity", "1"),
                ("unit", "Unit", "ea"),
                ("due", "Pick by (date)", "2026-03-15")):
            w = QLineEdit(str(it.get(key, "") or ""))
            w.setPlaceholderText(hint)
            w.setAccessibleName(label)
            form.addRow(label + ":", w)
            self.f[key] = w
        self.notes = QPlainTextEdit(it.get("notes", ""))
        self.notes.setAccessibleName("Notes")
        self.notes.setMaximumHeight(80)
        form.addRow("Notes:", self.notes)
        v.addLayout(form)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Save |
                              QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def values(self):
        out = {k: w.text() for k, w in self.f.items()}
        out["notes"] = self.notes.toPlainText()
        return out

    def _save(self):
        vals = self.values()
        try:
            if not vals["category"].strip():
                raise sl.SelectionError("Say what is to be picked "
                                        "(e.g. Faucet).")
            sl.money(vals["allowance"], "Allowance")
            sl.qty_of(vals["qty"])
            sl._date(vals["due"])
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return
        self.accept()


class OptionDialog(QDialog):
    """Add or change one option, with an optional picture."""

    def __init__(self, o=None, parent=None):
        super().__init__(parent)
        o = o or {}
        self.pic = None              # None: keep; "" clear; text: new
        self.setWindowTitle("Option")
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.f = {}
        for key, label, hint in (("name", "Option", "Delta Trinsic, "
                                  "matte black"),
                                 ("price", "Price each ($)", "489"),
                                 ("maker", "Maker", "Delta"),
                                 ("model", "Model", "9159-BL-DST"),
                                 ("link", "Link", "https://…")):
            w = QLineEdit(str(o.get(key, "") or ""))
            w.setPlaceholderText(hint)
            w.setAccessibleName(label)
            form.addRow(label + ":", w)
            self.f[key] = w
        self.notes = QLineEdit(o.get("notes", ""))
        self.notes.setAccessibleName("Notes")
        form.addRow("Notes:", self.notes)
        v.addLayout(form)
        row = QHBoxLayout()
        self.pic_label = QLabel("Picture: yes" if o.get("picture") else
                                "Picture: none")
        row.addWidget(self.pic_label, 1)
        b = QPushButton("Add Picture…")
        b.clicked.connect(lambda *_: self.pick_picture())
        row.addWidget(b)
        v.addLayout(row)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Save |
                              QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def pick_picture(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Picture of this option", "",
                "Pictures (*.jpg *.jpeg *.png *.gif *.bmp *.tif *.tiff)")
            if not path:
                return None
        try:
            self.pic = sl.picture(path)
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self.pic_label.setText("Picture: added")
        return self.pic

    def values(self):
        out = {k: w.text() for k, w in self.f.items()}
        out["notes"] = self.notes.text()
        return out

    def _save(self):
        vals = self.values()
        if not vals["name"].strip():
            self.msg.setText("Name the option.")
            return
        try:
            sl.money(vals["price"], "Price")
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return
        self.accept()


class OptionsDialog(QDialog):
    """The options offered for one selection; pick one."""

    def __init__(self, store, sid, parent=None):
        super().__init__(parent)
        self.store, self.sid = store, sid
        self.changed = False
        it = sl.item(store, sid)
        self.setWindowTitle(f"{it['number']} {it['room']} "
                            f"{it['category']}".strip())
        v = QVBoxLayout(self)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        v.addWidget(self.head)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Picked", "Option", "Maker / "
                                              "model", "Price each", "Cost",
                                              "Picture"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAccessibleName("Options")
        v.addWidget(self.table, 1)
        row = QHBoxLayout()
        for label, fn in (("Add Option…", self.add_clicked),
                          ("Change…", self.edit_clicked),
                          ("Remove", self.remove_clicked),
                          ("Pick This One", self.pick_clicked)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row.addWidget(b)
        v.addLayout(row)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.accept)
        v.addWidget(bb)
        self.draw()
        self.resize(680, 420)

    def it(self):
        return sl.item(self.store, self.sid)

    def draw(self):
        it = self.it()
        d = sl.difference(it)
        self.head.setText(
            f"Allowance {sl.fmt(it['allowance'])} for {it['qty']} "
            f"{it['unit']}." + ("" if d is None else
                                f" Picked: {sl.chosen(it)['name']}, "
                                f"{sl.fmt(d, True)} against the allowance."))
        self.table.setRowCount(len(it["options"]))
        for r, o in enumerate(it["options"]):
            from decimal import Decimal
            c = Decimal(o["price"]) * Decimal(it["qty"])
            for col, val in enumerate((
                    "Yes" if it["chosen"] == o["id"] else "",
                    o["name"], " ".join(x for x in (o["maker"], o["model"])
                                        if x),
                    sl.fmt(o["price"]), sl.fmt(c),
                    "yes" if o.get("picture") else "")):
                self.table.setItem(r, col, QTableWidgetItem(val))

    def selected(self):
        r = self.table.currentRow()
        opts = self.it()["options"]
        if r < 0 or r >= len(opts):
            self.msg.setText("Pick an option in the list.")
            return None
        return opts[r]

    def add_clicked(self):
        dlg = OptionDialog(parent=self)
        if not dlg.exec():
            return None
        try:
            o = sl.add_option(self.store, self.sid, picture=dlg.pic or "",
                              **dlg.values())
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self.changed = True
        self.draw()
        self.msg.setText(f"Added {o['name']}.")
        return o

    def edit_clicked(self):
        o = self.selected()
        if o is None:
            return None
        dlg = OptionDialog(o, self)
        if not dlg.exec():
            return None
        try:
            sl.update_option(self.store, self.sid, o["id"], picture=dlg.pic,
                             **dlg.values())
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self.changed = True
        self.draw()
        return o

    def remove_clicked(self):
        o = self.selected()
        if o is None:
            return None
        sl.remove_option(self.store, self.sid, o["id"])
        self.changed = True
        self.draw()
        self.msg.setText(f"Removed {o['name']}.")
        return o

    def pick_clicked(self):
        o = self.selected()
        if o is None:
            return None
        sl.choose(self.store, self.sid, o["id"])
        self.changed = True
        self.draw()
        self.msg.setText(f"Picked {o['name']}. Client Approved records "
                         "the client's yes.")
        return o


class SelectionsWindow(QDialog):
    def __init__(self, parent=None, path=None, comp=None, doc=None,
                 on_added=None):
        super().__init__(parent)
        self.path, self.comp, self.doc = path, comp, doc
        self.on_added = on_added
        self.setWindowTitle("Client Selections")
        self.store = sl.load(path)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Job:"))
        self.job = QComboBox()
        self.job.setAccessibleName("Job")
        top.addWidget(self.job, 1)
        nb = QPushButton("New Job…")
        nb.clicked.connect(lambda *_: self.new_job_clicked())
        top.addWidget(nb)
        v.addLayout(top)
        row = QHBoxLayout()
        for label, fn in (("Add Item…", self.add_clicked),
                          ("Starter List…", self.starter_clicked),
                          ("Change…", self.edit_clicked),
                          ("Options…", self.options_clicked),
                          ("Remove", self.remove_clicked)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row.addWidget(b)
        v.addLayout(row)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAccessibleName("Selections")
        v.addWidget(self.table, 1)
        row2 = QHBoxLayout()
        for label, fn in (("Client Approved…", self.approve_clicked),
                          ("Ordered", lambda: self.status_clicked("Ordered")),
                          ("Installed",
                           lambda: self.status_clicked("Installed"))):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row2.addWidget(b)
        v.addLayout(row2)
        row3 = QHBoxLayout()
        for label, fn in (("Save Client Sheet PDF…", self.pdf_clicked),
                          ("Save CSV…", self.csv_clicked),
                          ("Add Overages to Estimate", self.estimate_clicked)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row3.addWidget(b)
        v.addLayout(row3)
        self.sum = QLabel("")
        self.sum.setWordWrap(True)
        self.sum.setAccessibleName("Totals")
        v.addWidget(self.sum)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill_jobs()
        self.job.currentIndexChanged.connect(lambda *_: self.draw())
        self.draw()
        self.resize(900, 600)

    # ---- helpers ------------------------------------------------------------
    def _save(self):
        sl.save(self.store, self.path)

    def _fill_jobs(self, select=None):
        self.job.blockSignals(True)
        self.job.clear()
        for j in self.store["jobs"]:
            self.job.addItem(j)
        if select:
            self.job.setCurrentText(select)
        self.job.blockSignals(False)

    def current_job(self):
        return self.job.currentText() or None

    def rows(self):
        j = self.current_job()
        return sl.items_of(self.store, j) if j else []

    def draw(self):
        rows = self.rows()
        self.table.setRowCount(len(rows))
        for r, it in enumerate(rows):
            o = sl.chosen(it)
            c, d = sl.cost(it), sl.difference(it)
            st = it["status"] + (" (late)" if sl.late(it) else "")
            for col, val in enumerate((
                    it["number"], it["room"], it["category"],
                    sl.fmt(it["allowance"]), o["name"] if o else "",
                    sl.fmt(c) if c is not None else "",
                    sl.fmt(d, True) if d is not None else "", it["due"],
                    st)):
                self.table.setItem(r, col, QTableWidgetItem(str(val)))
        j = self.current_job()
        self.sum.setText(sl.summary_text(self.store, j) if j else
                         "Start with New Job (the client's name or the "
                         "address).")

    def selected(self):
        r = self.table.currentRow()
        rows = self.rows()
        if r < 0 or r >= len(rows):
            self.msg.setText("Pick a selection in the list.")
            return None
        return rows[r]

    def _need_job(self):
        j = self.current_job()
        if not j:
            self.msg.setText("Start with New Job.")
        return j

    def _select(self, sid):
        for r, it in enumerate(self.rows()):
            if it["id"] == sid:
                self.table.selectRow(r)
                self.table.setCurrentCell(r, 0)

    # ---- buttons ------------------------------------------------------------
    def new_job_clicked(self, name=None):
        if name is None:
            name, ok = QInputDialog.getText(self, "New Job",
                                            "Client or job name:")
            if not ok:
                return None
        try:
            name = sl.add_job(self.store, name)
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self._fill_jobs(name)
        self.draw()
        self.msg.setText(f"Made {name}. Add Item or Starter List next.")
        return name

    def add_clicked(self):
        j = self._need_job()
        if not j:
            return None
        dlg = ItemDialog(parent=self)
        if not dlg.exec():
            return None
        try:
            it = sl.add_item(self.store, j, **dlg.values())
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self.draw()
        self._select(it["id"])
        self.msg.setText(f"Added {it['number']}. Options… to offer choices.")
        return it

    def starter_clicked(self, which=None, room=None):
        j = self._need_job()
        if not j:
            return None
        if which is None:
            which, ok = QInputDialog.getItem(self, "Starter List",
                                             "The usual picks for:",
                                             list(sl.STARTERS), 0, False)
            if not ok:
                return None
            room, ok = QInputDialog.getText(self, "Starter List",
                                            "Room name:", text=which)
            if not ok:
                return None
        try:
            added = sl.add_starter(self.store, j, which, room)
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self.draw()
        self.msg.setText(f"Added {len(added)} items. Change… each to set "
                         "its allowance.")
        return added

    def edit_clicked(self):
        it = self.selected()
        if it is None:
            return None
        dlg = ItemDialog(it, self)
        if not dlg.exec():
            return None
        try:
            sl.update_item(self.store, it["id"], **dlg.values())
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self.draw()
        return it

    def options_clicked(self):
        it = self.selected()
        if it is None:
            return None
        dlg = OptionsDialog(self.store, it["id"], self)
        dlg.exec()
        if dlg.changed:
            self._save()
            self.draw()
            self._select(it["id"])
        return it

    def remove_clicked(self):
        it = self.selected()
        if it is None:
            return None
        sl.remove_item(self.store, it["id"])
        self._save()
        self.draw()
        self.msg.setText(f"Removed {it['number']}.")
        return it

    def approve_clicked(self, by=None):
        it = self.selected()
        if it is None:
            return None
        if not it["chosen"]:
            self.msg.setText("Pick an option first (Options…).")
            return None
        if by is None:
            by, ok = QInputDialog.getText(self, "Client Approved",
                                          "Client who approved it:",
                                          text=self.store.get("last_client",
                                                              ""))
            if not ok:
                return None
        try:
            sl.approve(self.store, it["id"], by)
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self.store["last_client"] = it["approved_by"]
        self._save()
        self.draw()
        self.msg.setText(f"{it['number']} approved by {it['approved_by']}.")
        return it

    def status_clicked(self, status):
        it = self.selected()
        if it is None:
            return None
        try:
            sl.set_status(self.store, it["id"], status)
        except sl.SelectionError as e:
            self.msg.setText(str(e))
            return None
        self._save()
        self.draw()
        return it

    def pdf_clicked(self, path=None):
        j = self._need_job()
        if not j:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save Client Sheet", f"{j} selections.pdf",
                "PDF (*.pdf)")
            if not path:
                return None
        sl.client_pdf(self.store, j, path, self.comp)
        self.msg.setText("Saved the client sheet: send it for review and "
                         "signature.")
        return path

    def csv_clicked(self, path=None):
        j = self._need_job()
        if not j:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save CSV", f"{j} selections.csv", "CSV (*.csv)")
            if not path:
                return None
        sl.export_csv(self.store, j, path)
        self.msg.setText("Saved as a CSV.")
        return path

    def estimate_clicked(self):
        j = self._need_job()
        if not j:
            return None
        if self.doc is None:
            self.msg.setText("Open the job's PDF first: the overages go "
                             "into its estimate.")
            return None
        lines = sl.estimate_lines(self.store, j)
        if not lines:
            self.msg.setText("No approved selection is over or under its "
                             "allowance yet.")
            return []
        from . import estimate_lines as el
        el.add(self.doc, lines)
        if self.on_added is not None:
            self.on_added()
        self.msg.setText(f"Added {len(lines)} lines to the estimate (an "
                         "overage is a cost, a credit is negative).")
        return lines


