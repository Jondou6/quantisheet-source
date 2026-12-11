"""Question Sets (from Ask the Project) and the spoken answer."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog,
                               QFileDialog, QHBoxLayout, QInputDialog,
                               QLabel, QMenu, QMessageBox, QPlainTextEdit,
                               QProgressDialog, QPushButton, QVBoxLayout)

from . import askroutines as ar
from . import readaloud

TITLE = "Question Sets"
FILTER = "QuantiSheet question set (*.qsask)"


def say(win, text, engine=None):
    """Read a short text out with the Read Aloud voice. Returns how many
    pieces were queued (0: no voice here)."""
    if win is None:
        return 0
    from . import readaloud_ui
    r = readaloud_ui.reader(win, engine)
    items = [(None, p) for p in readaloud.pieces(text)]
    if not items:
        return 0
    return r._start(items, "the answer")


class RoutinesDialog(QDialog):
    """Pick a set, change its questions, run it, keep the report."""

    def __init__(self, ask_dialog):
        super().__init__(ask_dialog)
        self.ask_dialog = ask_dialog
        self.results = []
        self.setWindowTitle(TITLE)
        self.resize(820, 640)
        v = QVBoxLayout(self)
        intro = QLabel("A question set asks the project a list of "
                       "questions in one go and gives one report, with "
                       "where each answer came from. Write a set once and "
                       "run it on every job.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        h = QHBoxLayout()
        self.pick = QComboBox()
        self.pick.currentIndexChanged.connect(lambda _i: self._load())
        h.addWidget(self.pick, 1)
        for text, fn in (("New…", self.new), ("Save", self.save)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            h.addWidget(b)
        more = QPushButton("More")
        m = QMenu(more)
        m.addAction("Import a Set…", self.import_set)
        m.addAction("Export This Set…", self.export_set)
        m.addAction("Delete This Set", self.delete)
        m.addAction("Bring Back the Built-in Sets", self.restore)
        more.setMenu(m)
        h.addWidget(more)
        v.addLayout(h)
        v.addWidget(QLabel("Questions, one on a line:"))
        self.text = QPlainTextEdit()
        self.text.setFixedHeight(170)
        v.addWidget(self.text)
        r = QHBoxLayout()
        self.run_btn = QPushButton("Run on This Project")
        self.run_btn.clicked.connect(lambda: self.run())
        r.addWidget(self.run_btn)
        r.addStretch()
        self.state = QLabel("")
        r.addWidget(self.state)
        v.addLayout(r)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setPlaceholderText("The report shows here.")
        v.addWidget(self.report, 1)
        b = QHBoxLayout()
        for text, fn in (("Copy Report", self.copy),
                         ("Save Report as Text…", self.save_report)):
            x = QPushButton(text)
            x.clicked.connect(lambda _=False, fn=fn: fn())
            b.addWidget(x)
        b.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        b.addWidget(close)
        v.addLayout(b)
        self.fill()

    def fill(self, pick=None):
        names = sorted(ar.routines(), key=str.lower)
        self.pick.blockSignals(True)
        self.pick.clear()
        self.pick.addItems(names)
        if pick in names:
            self.pick.setCurrentIndex(names.index(pick))
        self.pick.blockSignals(False)
        self._load()

    def _load(self):
        qs = ar.routines().get(self.pick.currentText()) or []
        self.text.setPlainText("\n".join(qs))

    def new(self, name=None):
        if name is None:
            name, ok = QInputDialog.getText(self, TITLE, "Name of the new "
                                            "question set:")
            if not ok:
                return None
        name = " ".join((name or "").split())
        if not name:
            return None
        if name not in ar.routines():
            self.pick.addItem(name)
        self.pick.blockSignals(True)
        self.pick.setCurrentIndex(self.pick.findText(name))
        self.pick.blockSignals(False)
        self.text.setPlainText("\n".join(ar.routines().get(name) or []))
        self.text.setFocus()
        return name

    def save(self):
        name = self.pick.currentText()
        try:
            ar.save(name, self.text.toPlainText())
        except ar.RoutineError as e:
            QMessageBox.information(self, TITLE, str(e))
            return False
        self.fill(name)
        self.state.setText(f"Saved \"{name}\".")
        return True

    def delete(self):
        name = self.pick.currentText()
        if name and QMessageBox.question(
                self, TITLE, f"Delete the question set \"{name}\"?") \
                == QMessageBox.Yes:
            ar.delete(name)
            self.fill()

    def restore(self):
        ar.restore_built_in()
        self.fill(self.pick.currentText())

    def import_set(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Import a Question "
                                                  "Set", "", FILTER)
        if not path:
            return None
        try:
            name = ar.import_file(path)
        except ar.RoutineError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        self.fill(name)
        return name

    def export_set(self, path=None):
        name = self.pick.currentText()
        if not name or not self.save():
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export This Set", name + ar.EXT, FILTER)
        if not path:
            return None
        return ar.export_file(name, path)

    def run(self, ask=None):
        """Ask every question. `ask` is the test's stand-in for the AI."""
        qs = ar.clean_questions(self.text.toPlainText())
        if not qs:
            QMessageBox.information(self, TITLE, "Type at least one "
                                    "question.")
            return []
        d = self.ask_dialog
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            chunks = d.chunks()
        finally:
            QApplication.restoreOverrideCursor()
        use_ai = d.use_ai.isChecked()
        bar = QProgressDialog("Asking…", "Stop", 0, len(qs), self)
        bar.setWindowModality(Qt.WindowModal)
        bar.setMinimumDuration(600)

        def step(i, n, q):
            bar.setValue(i)
            bar.setLabelText(f"Question {i + 1} of {n}: {q[:70]}")
            QApplication.processEvents()
            return not bar.wasCanceled()
        from . import bidfacts
        facts = d.facts() if any(bidfacts.for_questions(q) for q in qs) \
            else None
        self.results = ar.run(qs, chunks, ask=ask, use_ai=use_ai,
                              progress=step, facts=facts)
        bar.setValue(len(qs))
        job = ""
        path = getattr(getattr(d, "win", None), "_path", "") or ""
        if path:
            job = os.path.splitext(os.path.basename(path))[0]
        self.report.setPlainText(ar.report_text(
            self.pick.currentText() or "Questions", self.results, job))
        self.state.setText(ar.counts_text(self.results))
        return self.results

    def copy(self):
        QApplication.clipboard().setText(self.report.toPlainText())
        self.state.setText("Report copied.")

    def save_report(self, path=None):
        text = self.report.toPlainText()
        if not text:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save Report as Text",
                (self.pick.currentText() or "Questions") + ".txt",
                "Text (*.txt)")
        if not path:
            return None
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path


def open_dialog(ask_dialog, show=True):
    d = RoutinesDialog(ask_dialog)
    if show:
        d.exec()
    return d
