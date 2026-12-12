"""Takeoff > Stitch Sheets at Match Lines: the window for app/stitch.py.
Lists the runs of sheets that share match lines, makes the strip as a
new PDF beside the set, and opens it. The set itself is only read."""
import logging
import os

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog,
                               QLabel, QListWidget, QMessageBox,
                               QVBoxLayout)

from . import stitch

log = logging.getLogger(__name__)


class StitchDialog(QDialog):
    def __init__(self, win, doc, path=""):
        super().__init__(win)
        self.win, self.doc, self.path = win, doc, path or ""
        self.made = None                # (file, info) once a strip is made
        self.setWindowTitle("Stitch Sheets at Match Lines")
        v = QVBoxLayout(self)
        top = QLabel(
            "Joins the sheets of a road, pipeline or site plan at their "
            "match lines into one long page, so a run can be measured end "
            "to end. Your drawing set is not changed: the strip is a new "
            "PDF.")
        top.setWordWrap(True)
        v.addWidget(top)
        self.list = QListWidget()
        v.addWidget(self.list, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.go = bb.addButton("Stitch These Sheets…",
                               QDialogButtonBox.ActionRole)
        self.go.clicked.connect(lambda: self.make())
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.resize(560, 360)
        self.find()

    def find(self):
        self.edges = stitch.pairs(self.doc)
        self.runs = stitch.chains(self.edges)
        self.list.clear()
        for run in self.runs:
            ats = [stitch._edge(self.edges, a, b)[2]
                   for a, b in zip(run, run[1:])]
            self.list.addItem(
                f"{len(run)} sheets: pages " +
                ", ".join(str(i + 1) for i in run) +
                "  (joined at " + ", ".join(ats) + ")")
        if self.runs:
            self.list.setCurrentRow(0)
            self.note.setText("Pick a run, then Stitch These Sheets.")
        else:
            self.note.setText(
                "No sheets that share a match line were found. This looks "
                "for the words MATCH LINE with a station (STA 15+00), a "
                "letter, or a See Sheet note, as text on two sheets. "
                "Scanned sheets need Make Searchable (OCR) first.")
        self.go.setEnabled(bool(self.runs))
        return self.runs

    def default_file(self):
        base = os.path.splitext(self.path)[0] if self.path else \
            os.path.join(os.path.expanduser("~"), "drawings")
        run = self.runs[max(self.list.currentRow(), 0)]
        return f"{base} - stitched pages {run[0] + 1}-{run[-1] + 1}.pdf"

    def make(self, file=None, show=True):
        if not self.runs:
            return None
        run = self.runs[max(self.list.currentRow(), 0)]
        if file is None:
            file, _f = QFileDialog.getSaveFileName(
                self, "Save the Stitched Strip", self.default_file(),
                "PDF (*.pdf)")
            if not file:
                return None
        if self.path and os.path.abspath(file) == os.path.abspath(self.path):
            QMessageBox.warning(self, self.windowTitle(),
                                "Pick a different name: the strip can't "
                                "replace the drawing set.")
            return None
        try:
            out, info = stitch.stitch(self.doc, run, self.edges)
            out.save(file, garbage=3, deflate=True)
            out.close()
        except stitch.StitchError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        except Exception as e:                            # noqa: BLE001
            log.warning("stitch failed", exc_info=True)
            QMessageBox.warning(self, self.windowTitle(),
                                f"The strip couldn't be made: {e}")
            return None
        self.made = (file, info)
        text = stitch.summary(info)
        self.note.setText(text)
        if show:
            QMessageBox.information(self, self.windowTitle(), text)
            try:
                self.win.open_path(file)
            except Exception:                             # noqa: BLE001
                log.warning("strip not opened", exc_info=True)
            self.accept()
        return self.made


def open_dialog(win, show=True):
    v = getattr(win, "_view", None)
    if v is None:
        return None
    dlg = StitchDialog(win, v.doc, getattr(win, "_path", "") or
                       getattr(v.doc, "name", "") or "")
    win._stitch_dlg = dlg
    if show:
        dlg.show()
    return dlg
