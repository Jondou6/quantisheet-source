"""Review > Sealed Markup History: the window for app/markup_ledger.py,
and the hook that adds a record at each save when the file asks for it."""
import logging

from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QDialogButtonBox, QInputDialog, QLabel,
                               QListWidget, QVBoxLayout)

from . import markup_ledger as L, settings

log = logging.getLogger(__name__)

ABOUT = ("A record of who added, changed or removed markups and takeoff, "
         "kept inside this PDF. Each record is tied to the one before "
         "it, so a record that is changed, removed or reordered later "
         "shows up when you press Check. It can't stop someone from "
         "throwing the whole history away, so keep the seal code "
         "somewhere else (a transmittal, an email): a history rebuilt "
         "later won't end in that code.")


class LedgerDialog(QDialog):
    def __init__(self, win, doc):
        super().__init__(win)
        self.win, self.doc = win, doc
        self.setWindowTitle("Sealed Markup History")
        v = QVBoxLayout(self)
        top = QLabel(ABOUT)
        top.setWordWrap(True)
        v.addWidget(top)
        self.list = QListWidget()
        v.addWidget(self.list, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        self.seal = QLabel()
        self.seal.setTextInteractionFlags(self.seal.textInteractionFlags() |
                                          self.seal.textInteractionFlags()
                                          .TextSelectableByMouse)
        v.addWidget(self.seal)
        self.auto = QCheckBox("Add a record every time this file is saved")
        self.auto.setToolTip("Reading every page's markups takes a moment "
                             "on a very large set.")
        self.auto.toggled.connect(self._auto)
        v.addWidget(self.auto)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        for label, fn in (("Record Now", self.record_now),
                          ("Check", self.check),
                          ("Check Against a Seal Code…", self.check_seal),
                          ("Copy Seal Code", self.copy_seal)):
            b = bb.addButton(label, QDialogButtonBox.ActionRole)
            b.clicked.connect(lambda _c=False, f=fn: f())
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.resize(640, 420)
        self.refresh()

    def refresh(self, result=None):
        d = L.read(self.doc)
        self.list.clear()
        for rec in d["records"]:
            self.list.addItem(L.line(rec))
        self.list.scrollToBottom()
        self.auto.blockSignals(True)
        self.auto.setChecked(bool(d.get("auto")))
        self.auto.setEnabled(bool(d["records"]))
        self.auto.blockSignals(False)
        result = result or L.verify(self.doc)
        self.status.setText(L.summary(result))
        self.seal.setText(f"Seal code: {result['seal']}" if result["seal"]
                          else "Press Record Now to start the history.")
        return result

    def _edited(self):
        try:
            self.win._doc_edited()
        except Exception:                                 # noqa: BLE001
            log.debug("doc edited", exc_info=True)

    def _auto(self, on):
        L.set_auto(self.doc, on)
        self._edited()

    def record_now(self, note=None):
        if note is None:
            note, ok = QInputDialog.getText(
                self, self.windowTitle(), "A note for this record "
                "(optional), for example 'issued for pricing':")
            if not ok:
                return None
        try:
            rec = L.record(self.doc, settings.author(), note,
                           force=not L.read(self.doc)["records"])
        except ValueError as e:
            self.status.setText(str(e))
            return None
        if rec is not None:
            self._edited()
        self.refresh()
        if rec is None:
            self.status.setText("Nothing changed since the last record, "
                                "so no record was added.")
        return rec

    def check(self):
        return self.refresh(L.verify(self.doc))

    def check_seal(self, code=None):
        if code is None:
            code, ok = QInputDialog.getText(
                self, self.windowTitle(), "The seal code you kept:")
            if not ok or not code.strip():
                return None
        return self.refresh(L.verify(self.doc, code))

    def copy_seal(self):
        code = L.seal(self.doc)
        if code:
            QApplication.clipboard().setText(code)
            self.status.setText(f"Seal code {code} copied. Paste it "
                                "somewhere outside this file.")
        return code


def open_dialog(win, show=True):
    v = getattr(win, "_view", None)
    if v is None:
        return None
    dlg = LedgerDialog(win, v.doc)
    win._ledger_dlg = dlg
    if show:
        dlg.show()
    return dlg


def install(win):
    """A record just before each save, for files that ask for it. The
    save's own checks run first and decide whether there is a save."""
    guards = win._save_guards

    def with_record(path, ask=None):
        ok = guards(path, ask)
        if ok:
            v = getattr(win, "_view", None)
            if v is not None:
                L.before_save(v.doc, settings.author())
        return ok
    win._save_guards = with_record
    return with_record
