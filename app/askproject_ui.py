"""Ask the Project window (Nov 23, Jon: on the AI tab, the Review menu and
the Project Analysis tab). Type a question; the best passages from the open
PDF and the job's Project Center records are listed with where each is,
and the AI on this PC writes a short answer from them when it's running."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import askproject as ap
from . import settings
from .ai import review


class AskDialog(QDialog):
    def __init__(self, win=None, doc=None, store=None):
        super().__init__(win)
        self.win = win
        self.doc = doc
        self.store = store
        self._chunks = None
        self.result = None
        self.setWindowTitle("Ask the Project")
        self.resize(900, 600)
        v = QVBoxLayout(self)
        have = []
        if doc is not None:
            have.append("the open PDF")
        if store is not None:
            have.append("this job's RFIs, submittals, daily logs, meetings "
                        "and issues")
        self.intro = QLabel(
            "Ask a question in plain words. Answers come only from "
            + (" and ".join(have) or "nothing yet - open the specs or a "
               "drawing of the job first") + ". Add a Job Folder to "
            "search all of the job's files too. " + review.privacy_note())
        self.intro.setWordWrap(True)
        v.addWidget(self.intro)
        h = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("e.g. What is the warranty on the roofing?")
        self.q.returnPressed.connect(lambda: self.ask())
        h.addWidget(self.q, 1)
        self.ask_btn = QPushButton("Ask")
        self.ask_btn.clicked.connect(lambda: self.ask())
        h.addWidget(self.ask_btn)
        v.addLayout(h)
        f = QHBoxLayout()
        self.folder_btn = QPushButton("Add a Job Folder…")
        self.folder_btn.setToolTip(
            "Also search every PDF and text file in a folder and its "
            "sub-folders (specs, addenda, geotech report, contract). "
            "Read on this computer; nothing is uploaded.")
        self.folder_btn.clicked.connect(lambda: self.add_folder())
        f.addWidget(self.folder_btn)
        self.folder_lbl = QLabel("")
        self.folder_lbl.setWordWrap(True)
        f.addWidget(self.folder_lbl, 1)
        v.addLayout(f)
        self.folder = None
        self._folder_chunks = []
        self.use_ai = QCheckBox(f"Write an answer with {review.ai_name()} "
                                "(when it's running)")
        self.use_ai.setChecked(True)
        v.addWidget(self.use_ai)
        o = QHBoxLayout()
        self.speak = QCheckBox("Read the answer aloud")
        self.speak.setToolTip(
            "Says the answer with the Read Aloud voice. To ask out loud, "
            "use your computer's own dictation in the question box "
            "(Windows: the Windows key and H; Mac: press the microphone "
            "or Fn key twice).")
        self.speak.setChecked(bool(settings.get("ask_speak", False)))
        self.speak.toggled.connect(
            lambda on: settings.set("ask_speak", bool(on)))
        o.addWidget(self.speak)
        o.addStretch()
        self.sets_btn = QPushButton("Question Sets…")
        self.sets_btn.setToolTip("Saved lists of questions, asked in one "
                                 "go with one report")
        self.sets_btn.clicked.connect(lambda: self.question_sets())
        o.addWidget(self.sets_btn)
        v.addLayout(o)
        self.spoken = ""
        self.answer = QLabel("")
        self.answer.setWordWrap(True)
        self.answer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.answer)
        t = self.table = QTableWidget(0, 2)
        t.setHorizontalHeaderLabels(["Where", "What it says"])
        t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setWordWrap(True)
        t.cellDoubleClicked.connect(lambda r, _c: self.go(r))
        v.addWidget(t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def chunks(self):
        if self._chunks is None:
            name = os.path.basename(getattr(self.doc, "name", "") or "") \
                if self.doc is not None else ""
            self._chunks = ap.sources(self.doc, self.store, name)
        return self._chunks + self._folder_chunks

    def add_folder(self, folder=None):
        """Read a job folder's PDFs and text files into the search.
        Returns the report, or None when cancelled."""
        from PySide6.QtWidgets import (QApplication, QFileDialog,
                                       QProgressDialog)
        from . import settings
        if folder is None:
            folder = QFileDialog.getExistingDirectory(
                self, "The job's folder", settings.get("ask_folder") or "")
            if not folder:
                return None
        if not os.path.isdir(folder):
            self.folder_lbl.setText("That folder isn't there any more.")
            return None
        prog = QProgressDialog("Reading the folder…", "Cancel", 0, 100,
                               self)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(600)

        def step(i, n, name):
            prog.setMaximum(max(1, n))
            prog.setValue(i)
            prog.setLabelText(f"Reading {name}")
            QApplication.processEvents()
        chunks, report = ap.folder_sources(folder, progress=step,
                                           cancelled=prog.wasCanceled)
        stopped = prog.wasCanceled()
        prog.close()
        if stopped:
            self.folder_lbl.setText("Stopped. The folder was not added.")
            return None
        self.folder = folder
        self._folder_chunks = chunks
        settings.set("ask_folder", folder)
        self.folder_lbl.setText(f"<b>{os.path.basename(folder) or folder}"
                                f"</b>: {ap.folder_report_text(report)}")
        return report

    def ask(self, question=None, ask=None, wait=False):
        """Search now; the AI's answer follows when it's done. `ask` and
        `wait` are for tests."""
        from . import bg
        question = (question if question is not None else self.q.text()) \
            .strip()
        if not question:
            return None
        self.q.setText(question)
        found = ap.answer(question, self.chunks(), use_ai=False)
        self._show(found)
        self.result = found
        if not found["hits"] or not self.use_ai.isChecked():
            self.result = found
            self._speak(found)
            return found
        self.answer.setText(f"<i>Best passages below. Asking "
                            f"{review.ai_name()} for a short answer...</i>")
        self.ask_btn.setEnabled(False)

        def ok(res):
            self.ask_btn.setEnabled(True)
            self.result = res
            self._speak(res)
            if res["error"]:
                self.answer.setText(
                    f"<i>{review.ai_name(cap=True)} isn't answering "
                    f"({res['error'][:120]}) - the best passages are "
                    "below.</i>")
            elif res["answer"]:
                self.answer.setText(
                    f"<b>Answer ({review.ai_name()} - check the sources):"
                    "</b> "
                    + res["answer"])
            return res

        def bad(msg):
            self.ask_btn.setEnabled(True)
            self.answer.setText(f"<i>No AI answer: {msg}</i>")
            return None

        work = (lambda: ap.answer(question, self.chunks(), ask=ask))
        if wait:
            try:
                return ok(work())
            except Exception as e:                        # noqa: BLE001
                return bad(str(e))
        bg.run(work, ok, bad, self)
        return found

    def _speak(self, res, engine=None):
        """Say the answer when Read the answer aloud is ticked."""
        from . import askroutines, askroutines_ui
        self.spoken = ""
        if not self.speak.isChecked():
            return 0
        self.spoken = askroutines.spoken(res)
        return askroutines_ui.say(self.win, self.spoken, engine)

    def question_sets(self, show=True):
        from . import askroutines_ui
        return askroutines_ui.open_dialog(self, show=show)

    def _show(self, res):
        hits = res["hits"]
        if not hits:
            self.answer.setText(res["answer"])
        else:
            self.answer.setText(f"{len(hits)} best passage(s) below - "
                                "double-click a page to go there.")
        t = self.table
        t.setRowCount(len(hits))
        for i, h in enumerate(hits):
            t.setItem(i, 0, QTableWidgetItem(f"[{i + 1}] {h['where']}"))
            t.setItem(i, 1, QTableWidgetItem(h["text"]))
        t.resizeRowsToContents()

    def go(self, row):
        res = self.result or {}
        hits = res.get("hits") or []
        if not (0 <= row < len(hits)):
            return None
        kind, ref = hits[row]["ref"][:2]
        if kind == "file":
            path, page = ref, hits[row]["ref"][2]
            if self.win is None or not path.lower().endswith(".pdf"):
                return (path, page)
            try:
                self.win.open_path(path)
                self.win._go_page(page)
            except Exception:                             # noqa: BLE001
                pass
            return (path, page)
        if kind == "page" and self.win is not None and \
                hasattr(self.win, "_go_page"):
            self.win._go_page(ref)
            return ref
        return None


def show(win=None, doc=None, store=None):
    dlg = AskDialog(win, doc, store)
    dlg.setAttribute(Qt.WA_DeleteOnClose)
    dlg.show()
    return dlg
