"""Signing templates and Bulk Send, as used from Request Signatures."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QInputDialog, QLabel, QMessageBox,
                               QPlainTextEdit, QProgressDialog, QPushButton,
                               QVBoxLayout)

from . import esign, esign_bulk, mail

FILTER = "QuantiSheet signing template (*.qssign)"


# ------------------------------------------------------------- templates
def fill_combo(combo, pick=None):
    combo.blockSignals(True)
    combo.clear()
    names = sorted(esign_bulk.templates(), key=str.lower)
    for n in names:
        combo.addItem(n)
    if pick in names:
        combo.setCurrentIndex(names.index(pick))
    combo.blockSignals(False)
    combo.setEnabled(bool(names))
    if not names:
        combo.setPlaceholderText("No templates yet")
    return names


def save_template(dlg, name=None):
    """Save the open PDF's boxes, the signer names as roles, the subject
    and the message. `dlg` is the RequestDialog."""
    v = dlg.win._view
    if not v:
        return None
    if not esign.fields(v.doc):
        QMessageBox.information(dlg, "Save as Template", "Place the "
                                "signature boxes first, then save them as "
                                "a template.")
        return None
    ask = name is None
    if ask:
        name, ok = QInputDialog.getText(
            dlg, "Save as Template", "Template name (for example "
            "\"Lien waiver\" or \"Subcontract\"):",
            text=dlg.tpl.currentText() or dlg.title.text())
        if not ok or not name.strip():
            return None
    name = name.strip()
    if name in esign_bulk.templates() and QMessageBox.question(
            dlg, "Save as Template", f"Replace the template \"{name}\"?") \
            != QMessageBox.Yes:
        return None
    roles = list(getattr(dlg, "roles", None) or [])
    if ask:
        n = max(f["signer"] for f in esign.fields(v.doc)) + 1
        roles += [f"Signer {i + 1}" for i in range(len(roles), n)]
        got, ok = QInputDialog.getText(
            dlg, "Save as Template", "What each signer is, in order, "
            "separated by commas (for example \"Subcontractor, Project "
            "Manager\"):", text=", ".join(roles[:n]))
        if not ok:
            return None
        roles = [r.strip() for r in got.split(",")]
    try:
        tpl = esign_bulk.save(esign_bulk.make(
            v.doc, name, roles, dlg.title.text().strip(),
            dlg.msg.toPlainText().strip(), dlg.days.value()))
    except esign.ESignError as e:
        QMessageBox.warning(dlg, "Save as Template", str(e))
        return None
    fill_combo(dlg.tpl, name)
    dlg.win._flash(f"Saved the signing template \"{name}\" "
                   f"({len(tpl['fields'])} boxes)")
    return tpl


def use_template(dlg, name=None):
    """Put the template's boxes on the open PDF (one undo step) and fill
    the subject, message and signer rows."""
    v = dlg.win._view
    name = name or dlg.tpl.currentText()
    tpl = esign_bulk.templates().get(name)
    if not v or not tpl:
        return 0
    marks, skipped = esign_bulk.marks(v.doc, tpl)
    if marks:
        v.apply_marks(marks)
    while dlg.signers.rowCount() < len(tpl["roles"]):
        dlg.add_signer()
    dlg.roles = list(tpl["roles"])
    if tpl.get("message"):
        dlg.msg.setPlainText(tpl["message"])
    dlg.days.setValue(int(tpl.get("days") or 30))
    dlg._signer_names()
    dlg.refresh()
    said = f"Placed {len(marks)} box(es) from \"{name}\""
    if skipped:
        said += (f"; {skipped} left out because this PDF has fewer "
                 "pages than the template")
    if not marks and not skipped:
        said = f"The boxes from \"{name}\" are already on this PDF"
    dlg.win._flash(said + " - Ctrl+Z takes them off")
    return len(marks)


def manage(dlg, what):
    name = dlg.tpl.currentText()
    if what == "import":
        path, _ = QFileDialog.getOpenFileName(dlg, "Import Signing "
                                              "Template", "", FILTER)
        if not path:
            return
        try:
            tpl = esign_bulk.import_file(path)
        except esign.ESignError as e:
            QMessageBox.warning(dlg, "Import Signing Template", str(e))
            return
        fill_combo(dlg.tpl, tpl["name"])
    elif what == "export" and name:
        path, _ = QFileDialog.getSaveFileName(
            dlg, "Export Signing Template", name + esign_bulk.EXT, FILTER)
        if path:
            esign_bulk.export_file(name, path)
    elif what == "delete" and name:
        if QMessageBox.question(dlg, "Delete Template", "Delete the "
                                f"signing template \"{name}\"? PDFs "
                                "already sent are not changed.") \
                == QMessageBox.Yes:
            esign_bulk.delete(name)
            fill_combo(dlg.tpl)


# ------------------------------------------------------------- bulk send
class BulkDialog(QDialog):
    """Paste the list, choose which signer row each person fills."""

    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.setWindowTitle("Bulk Send")
        self.resize(560, 520)
        v = QVBoxLayout(self)
        intro = QLabel("Send this PDF to a list of people as separate "
                       "requests. Each person gets their own copy and "
                       "their own link, and you get one signed PDF back "
                       "from each. They do not see each other.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        f = QFormLayout()
        self.slot = QComboBox()
        for r in range(dlg.signers.rowCount()):
            self.slot.addItem(dlg.who.itemText(r))
        self.slot.setCurrentIndex(self._guess())
        f.addRow("Each person signs as", self.slot)
        v.addLayout(f)
        v.addWidget(QLabel("People, one on a line: name and email "
                           "(\"Lee Volt, lee@volt.example\"). Paste from "
                           "a spreadsheet or load a CSV file."))
        self.text = QPlainTextEdit()
        self.text.textChanged.connect(self._count)
        v.addWidget(self.text, 1)
        load = QPushButton("Load CSV or Text File…")
        load.clicked.connect(self._load)
        v.addWidget(load, 0, Qt.AlignLeft)
        self.count = QLabel()
        self.count.setWordWrap(True)
        v.addWidget(self.count)
        bb = QDialogButtonBox()
        self.go = bb.addButton("Send to Everyone", QDialogButtonBox.AcceptRole)
        self.go.clicked.connect(lambda: self.send())
        bb.addButton(QDialogButtonBox.Cancel).clicked.connect(self.reject)
        v.addWidget(bb)
        self.sent, self.failed = [], []
        self._count()

    def _guess(self):
        """The first row with no name and no email is the open seat."""
        d = self.dlg
        for r in range(d.signers.rowCount()):
            cells = [d.signers.item(r, c) for c in (0, 1)]
            if not any(c and c.text().strip() for c in cells):
                return r
        return 0

    def people(self):
        return esign_bulk.parse_people(self.text.toPlainText())

    def _count(self):
        people, bad = self.people()
        said = f"{len(people)} people"
        if bad:
            said += (f". {len(bad)} line(s) have no email and will be "
                     f"left out: {'; '.join(bad[:3])}"
                     + ("…" if len(bad) > 3 else ""))
        if len(people) > esign_bulk.MAX_BULK:
            said += (f". Bulk send takes up to {esign_bulk.MAX_BULK} at a "
                     "time.")
        self.count.setText(said)
        self.go.setEnabled(0 < len(people) <= esign_bulk.MAX_BULK)

    def _load(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load People", "", "Lists (*.csv *.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                self.text.setPlainText(f.read())
        except OSError as e:
            QMessageBox.warning(self, "Load People", str(e))

    def signers(self):
        """The dialog's signer rows, with the list's seat kept even when
        it is blank."""
        d, out = self.dlg, []
        for r in range(d.signers.rowCount()):
            vals = [(d.signers.item(r, c).text().strip()
                     if d.signers.item(r, c) else "") for c in range(3)]
            try:
                order = int(vals[2] or 1)
            except ValueError:
                order = 1
            out.append({"name": vals[0], "email": vals[1], "order": order})
        while out and len(out) - 1 > self.slot.currentIndex() \
                and not (out[-1]["name"] or out[-1]["email"]):
            out.pop()                       # blank rows at the end
        return out

    def send(self, client=None):
        d = self.dlg
        v = d.win._view
        people, _bad = self.people()
        signers = self.signers()
        slot = self.slot.currentIndex()
        if not v or not people:
            return
        others = [s for i, s in enumerate(signers) if i != slot]
        if any(not s["name"] or not mail.valid(s["email"])
               for s in others):
            QMessageBox.information(self, "Bulk Send", "The other signers "
                                    "need a name and a valid email. "
                                    "Remove rows you do not need.")
            return
        if v.dirty or not d.win._path:
            if not d.win.save_file():
                return
        provider = d.provider.currentData()
        if provider == "docusign":
            from . import esign_docusign as ds
            from .esign_ui import docusign_settings
            if not ds.configured() and not docusign_settings(self):
                return
        if QMessageBox.question(
                self, "Bulk Send", f"Send \"{d.title.text().strip()}\" to "
                f"{len(people)} people as {len(people)} separate "
                "requests?") != QMessageBox.Yes:
            return
        bar = QProgressDialog("Sending…", "Stop", 0, len(people), self)
        bar.setWindowModality(Qt.WindowModal)
        bar.setMinimumDuration(400)

        def step(i, n, p):
            bar.setValue(i)
            bar.setLabelText(f"Sending to {p['name']} ({i + 1} of {n})")
            QApplication.processEvents()
            return not bar.wasCanceled()
        try:
            self.sent, self.failed = esign_bulk.bulk_send(
                d.win._path, people, signers, slot, d.title.text().strip(),
                d.msg.toPlainText().strip(), d.days.value(),
                provider=provider, client=client, progress=step)
        except esign.ESignError as e:
            bar.close()
            QMessageBox.warning(self, "Bulk Send", str(e))
            return
        bar.setValue(len(people))
        said = f"Sent {len(self.sent)} of {len(people)} requests."
        if self.failed:
            said += "\n\nNot sent:\n" + "\n".join(
                f"{p['name']} <{p['email']}>: {why}"
                for p, why in self.failed[:12])
            if len(self.failed) > 12:
                said += f"\n… and {len(self.failed) - 12} more"
        said += ("\n\nTrack them in Document > Signature Requests. Each "
                 "one is listed with the person's name.")
        (QMessageBox.warning if self.failed else QMessageBox.information)(
            self, "Bulk Send", said)
        if self.sent:
            d.win.set_tool(None, ask=False)
            self.accept()


def open_bulk(dlg):
    v = dlg.win._view
    if not v:
        return None
    if not esign.fields(v.doc):
        QMessageBox.information(dlg, "Bulk Send", "Place the signature "
                                "boxes first, or use a template.")
        return None
    b = BulkDialog(dlg)
    if b.exec() == QDialog.Accepted:
        dlg.close()
    return b
