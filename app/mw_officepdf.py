"""Main-window commands for the office PDF editor gaps (Dec 12: what
office PDF editors have that QuantiSheet didn't):

  Document > Find and Replace Text...   findreplace.py
  Document > Enhance Scans...           scanfix.py (deskew, despeckle,
                                        white background)
  View > Read Aloud                     the computer's own voice
                                        (Qt Text to Speech)

The work is in findreplace.py and scanfix.py (no Qt, shared with the web
version, which runs them through Pyodide).
"""
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton,
                               QVBoxLayout)

log = logging.getLogger(__name__)


class FindReplaceDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Find and Replace Text")
        self.resize(560, 520)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Words to find (December 18, 2026)")
        self.repl = QLineEdit()
        self.repl.setPlaceholderText("Replace with (blank removes them)")
        f.addRow("Find", self.find)
        f.addRow("Replace with", self.repl)
        row = QHBoxLayout()
        self.case = QCheckBox("Match case")
        self.whole = QCheckBox("Whole words")
        row.addWidget(self.case)
        row.addWidget(self.whole)
        row.addStretch(1)
        f.addRow("", row)
        v.addLayout(f)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._go)
        v.addWidget(self.list, 1)
        self.note = QLabel("Type the words and press Find. Each line with a "
                           "match is written again in its own font and "
                           "size; Undo takes the change back.")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: gray;")
        v.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.find_btn = bb.addButton("Find", QDialogButtonBox.ActionRole)
        self.sel_btn = bb.addButton("Replace Ticked",
                                    QDialogButtonBox.ActionRole)
        self.all_btn = bb.addButton("Replace All",
                                    QDialogButtonBox.ActionRole)
        self.find_btn.clicked.connect(lambda: self.search())
        self.sel_btn.clicked.connect(lambda: self.replace(only_ticked=True))
        self.all_btn.clicked.connect(lambda: self.replace())
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.find.returnPressed.connect(lambda: self.search())
        self.hits = []

    def _opts(self):
        return dict(case=self.case.isChecked(), whole=self.whole.isChecked())

    def search(self):
        from . import findreplace
        v = self.win._view
        self.list.clear()
        self.hits = []
        if not v:
            return []
        try:
            self.hits = findreplace.find(v.doc, self.find.text(),
                                         **self._opts())
        except ValueError as e:
            self.note.setText(str(e))
            return []
        for h in self.hits:
            t = h["text"]
            ctx = (t[:h["start"]][-40:] + "[" + t[h["start"]:h["end"]] +
                   "]" + t[h["end"]:][:40]).strip()
            it = QListWidgetItem(f"Page {h['page'] + 1}:  {ctx}")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            it.setData(Qt.UserRole, h)
            self.list.addItem(it)
        pages = len({h["page"] for h in self.hits})
        self.note.setText(
            f"{len(self.hits):,} match(es) on {pages} page(s). Untick any "
            "to leave alone; double-click one to see it." if self.hits else
            "No matches in the PDF's text. A scanned page has no text: "
            "Document > Make Searchable (OCR) first.")
        return self.hits

    def _go(self, it):
        h = it.data(Qt.UserRole)
        self.win._go_rect(h["page"], h["rect"])

    def replace(self, only_ticked=False):
        from . import findreplace
        v = self.win._view
        if not v:
            return 0
        if not self.hits:
            self.search()
        if not self.hits:
            return 0
        only = None
        if only_ticked:
            only = [self.list.item(i).data(Qt.UserRole)["id"]
                    for i in range(self.list.count())
                    if self.list.item(i).checkState() == Qt.Checked]
            if not only:
                self.note.setText("Nothing ticked.")
                return 0
        find, new, opts = self.find.text(), self.repl.text(), self._opts()
        n = self.win._pdftools_change(
            lambda: findreplace.replace(v.doc, find, new, only=only,
                                        **opts),
            f"Replaced \"{find}\"")
        self.win.find_replace_count = n
        self.search()
        self.note.setText(f"Replaced {n or 0:,} match(es). Undo takes them "
                          "back." + (f" {len(self.hits)} left." if
                                     self.hits else ""))
        return n or 0


class EnhanceScansDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle("Enhance Scans")
        v = QVBoxLayout(self)
        intro = QLabel("Fix scanned pages on this computer: straighten a "
                       "crooked scan, take off specks and make a grey or "
                       "yellowed background white. Pages that aren't scans "
                       "are left alone; markups stay.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.deskew = QCheckBox("Straighten (deskew)")
        self.speck = QCheckBox("Remove specks (despeckle)")
        self.white = QCheckBox("White background")
        self.bw = QCheckBox("Black and white (smaller file)")
        for b in (self.deskew, self.speck, self.white):
            b.setChecked(True)
            v.addWidget(b)
        v.addWidget(self.bw)
        f = QFormLayout()
        self.pages = QComboBox()
        self.pages.addItem("This page", "this")
        self.pages.addItem("Every page", "all")
        f.addRow("Pages", self.pages)
        v.addLayout(f)
        note = QLabel("A straightened page loses its searchable text (it "
                      "belonged to the old picture): run Make Searchable "
                      "(OCR) again after. Undo takes the change back.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Enhance")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def options(self):
        return dict(deskew=self.deskew.isChecked(),
                    despeckle=self.speck.isChecked(),
                    whiten=self.white.isChecked(),
                    black_white=self.bw.isChecked())


class OfficePdfMixin:
    """Find and Replace Text, Enhance Scans and Read Aloud."""

    def _officepdf_document_menu(self, dm):
        self._act(dm, "Find and Replace Text…", "Ctrl+H",
                  lambda: self.find_replace_text())
        self._act(dm, "Enhance Scans (Straighten, Clean Up)…", None,
                  lambda: self.enhance_scans())

    def _officepdf_view_menu(self, vm):
        ra = vm.addMenu("Read Aloud")
        self._act(ra, "Read This Page", "Ctrl+Shift+Y",
                  lambda: self.read_aloud("page"))
        self._act(ra, "Read to the End", None,
                  lambda: self.read_aloud("end"))
        self._act(ra, "Pause / Resume", None, lambda: self.read_aloud_pause())
        self._act(ra, "Stop Reading", None, lambda: self.read_aloud_stop())

    # ---- find and replace --------------------------------------------------------
    def find_replace_text(self, show=True):
        if not self._view or self._collab_blocked("Replacing text"):
            return None
        dlg = getattr(self, "_find_replace_dlg", None)
        if dlg is None:
            dlg = self._find_replace_dlg = FindReplaceDialog(self)
        if show:
            dlg.show()
            dlg.raise_()
            dlg.find.setFocus()
        return dlg

    # ---- enhance scans -----------------------------------------------------------
    def enhance_scans(self, options=None, all_pages=None):
        from . import scanfix
        v = self._view
        if not v or self._collab_blocked("Enhancing scans"):
            return None
        if options is None:
            dlg = EnhanceScansDialog(self)
            if dlg.exec() != QDialog.Accepted:
                return None
            options = dlg.options()
            all_pages = dlg.pages.currentData() == "all"
        pages = list(range(v.doc.page_count)) if all_pages else [v.page]
        scans = [p for p in pages if scanfix.is_scan(v.doc[p])]
        if not scans:
            QMessageBox.information(
                self, "Enhance Scans", "No scanned pages there: this tool "
                "works on pages that are a picture of paper.")
            return []
        try:
            got = self._pdftools_change(
                lambda: scanfix.enhance(v.doc, scans, **options),
                "Enhanced scans")
        except ValueError as e:
            QMessageBox.information(self, "Enhance Scans", str(e))
            return None
        if got:
            turned = [r for r in got if r.get("angle")]
            lost = [r for r in got if r.get("ocr_removed")]
            msg = f"Enhanced {len(got)} page(s)"
            if turned:
                msg += f", straightened {len(turned)}"
            if lost:
                msg += " · run Make Searchable (OCR) again"
            self._flash(msg + " · Undo puts them back", 6000)
        return got

    # ---- read aloud ---------------------------------------------------------------
    def _speech(self):
        sp = getattr(self, "_tts", None)
        if sp is not None:
            return sp
        try:
            from PySide6.QtTextToSpeech import QTextToSpeech
        except Exception:                                 # noqa: BLE001
            return None
        engines = [e for e in QTextToSpeech.availableEngines()
                   if e != "mock"]
        if not engines:
            return None
        sp = self._tts = QTextToSpeech(engines[0], self)
        sp.stateChanged.connect(self._read_aloud_state)
        return sp

    def read_aloud_text(self, page):
        """The words of page `page` in reading order."""
        v = self._view
        try:
            text = v.doc[page].get_text("text", sort=True)
        except Exception:                                 # noqa: BLE001
            return ""
        return " ".join(text.split())

    def read_aloud(self, how="page"):
        v = self._view
        if not v:
            return None
        sp = self._speech()
        if sp is None:
            QMessageBox.information(
                self, "Read Aloud", "This computer has no voice for "
                "QuantiSheet to read with. On Linux, install "
                "speech-dispatcher (sudo apt install speech-dispatcher); "
                "Windows and Mac have one built in.")
            return None
        self._read_to_end = how == "end"
        self._read_page = v.page
        return self._read_next(first=True)

    def _read_next(self, first=False):
        v = self._view
        sp = getattr(self, "_tts", None)
        if not v or sp is None:
            return None
        page = self._read_page
        while page < v.doc.page_count:
            text = self.read_aloud_text(page)
            if text:
                break
            if not self._read_to_end:
                break
            page += 1
        if page >= v.doc.page_count or not text:
            if first:
                QMessageBox.information(
                    self, "Read Aloud", "This page has no words to read. "
                    "A scanned page needs Document > Make Searchable "
                    "(OCR) first.")
            return None
        self._read_page = page
        if page != v.page:
            v.go_to(page) if hasattr(v, "go_to") else None
        self._flash(f"Reading page {page + 1} aloud · View > Read Aloud > "
                    "Stop Reading", 4000)
        sp.say(text)
        return text

    def _read_aloud_state(self, state):
        from PySide6.QtTextToSpeech import QTextToSpeech
        if state == QTextToSpeech.State.Ready and \
                getattr(self, "_read_to_end", False) and \
                not getattr(self, "_read_stopped", False):
            self._read_page += 1
            self._read_next()
        self._read_stopped = False

    def read_aloud_pause(self):
        from PySide6.QtTextToSpeech import QTextToSpeech
        sp = getattr(self, "_tts", None)
        if sp is None:
            return None
        if sp.state() == QTextToSpeech.State.Speaking:
            sp.pause()
        elif sp.state() == QTextToSpeech.State.Paused:
            sp.resume()
        return sp.state()

    def read_aloud_stop(self):
        sp = getattr(self, "_tts", None)
        if sp is not None:
            self._read_stopped = True
            self._read_to_end = False
            sp.stop()


__all__ = ["OfficePdfMixin", "FindReplaceDialog", "EnhanceScansDialog",
           "QApplication", "QPushButton"]
