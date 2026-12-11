"""The Client Page window (clientpage.py does the work)."""
import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QApplication, QColorDialog, QDialog,
                               QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QMessageBox,
                               QPlainTextEdit, QProgressDialog, QPushButton,
                               QVBoxLayout)

from . import clientpage as cp
from . import proposal, settings

TITLE = "Client Page"


class ClientPageDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(TITLE)
        self.resize(640, 680)
        self.result_info = None
        comp = proposal.company()
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Makes one folder to send a client: a page with your company "
            "name, logo and colour, the files you add, a search box that "
            "finds words in the PDFs, and any questions and answers you "
            "type below. Nothing is put on the internet; you send or "
            "share the folder (or its zip) yourself.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        path = getattr(win, "_path", "") or ""
        self.project = QLineEdit(
            os.path.splitext(os.path.basename(path))[0] if path else "")
        self.project.setPlaceholderText("The job's name, as the client "
                                        "knows it")
        self.company = QLineEdit(comp.get("name", ""))
        self.logo = QLineEdit(comp.get("logo", ""))
        self.logo.setPlaceholderText("PNG or JPG file (optional)")
        pick_logo = QPushButton("Choose…")
        pick_logo.clicked.connect(lambda: self.choose_logo())
        lrow = QHBoxLayout()
        lrow.addWidget(self.logo)
        lrow.addWidget(pick_logo)
        self.tint = cp.color(settings.get("client_page_color"))
        self.tint_btn = QPushButton()
        self.tint_btn.clicked.connect(lambda: self.choose_color())
        self._show_color()
        form.addRow("Project", self.project)
        form.addRow("Company", self.company)
        form.addRow("Logo", lrow)
        form.addRow("Colour", self.tint_btn)
        lay.addLayout(form)
        lay.addWidget(QLabel("Files for the client"))
        self.files = QListWidget()
        self.files.setSelectionMode(QListWidget.ExtendedSelection)
        lay.addWidget(self.files, 2)
        if path and os.path.isfile(path):
            self.files.addItem(path)
        frow = QHBoxLayout()
        add = QPushButton("Add Files…")
        add.clicked.connect(lambda: self.add_files())
        rem = QPushButton("Remove")
        rem.clicked.connect(lambda: self.remove_selected())
        frow.addWidget(add)
        frow.addWidget(rem)
        frow.addStretch(1)
        lay.addLayout(frow)
        lay.addWidget(QLabel("A note to the client (optional)"))
        self.note = QPlainTextEdit()
        self.note.setMaximumHeight(70)
        lay.addWidget(self.note)
        lay.addWidget(QLabel(
            "Questions and answers (optional): a question on one line, "
            "its answer under it, a blank line before the next"))
        self.answers = QPlainTextEdit()
        self.answers.setPlaceholderText(
            "When do you start?\nMonday, March 3, weather allowing.\n\n"
            "What is the roof warranty?\nTwenty years from the "
            "manufacturer; see the Specs, page 2.")
        lay.addWidget(self.answers, 1)
        self.state = QLabel("")
        self.state.setWordWrap(True)
        lay.addWidget(self.state)
        brow = QHBoxLayout()
        self.make_btn = QPushButton("Make the Client Page…")
        self.make_btn.setDefault(True)
        self.make_btn.clicked.connect(lambda: self.make())
        self.open_btn = QPushButton("Open the Page")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: self.open_page())
        self.folder_btn = QPushButton("Show the Folder")
        self.folder_btn.setEnabled(False)
        self.folder_btn.clicked.connect(lambda: self.open_folder())
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for b in (self.make_btn, self.open_btn, self.folder_btn):
            brow.addWidget(b)
        brow.addStretch(1)
        brow.addWidget(close)
        lay.addLayout(brow)

    # ---- small pieces ----------------------------------------------------
    def _show_color(self):
        self.tint_btn.setText(self.tint)
        light = QColor(self.tint).lightness() > 150
        self.tint_btn.setStyleSheet(
            f"background:{self.tint};color:{'#000' if light else '#fff'};")

    def choose_color(self, picked=None):
        c = picked or QColorDialog.getColor(QColor(self.tint), self,
                                            "Page colour")
        if isinstance(c, QColor):
            if not c.isValid():
                return
            c = c.name()
        self.tint = cp.color(c)
        self._show_color()

    def choose_logo(self, path=None):
        path = path or QFileDialog.getOpenFileName(
            self, "Logo", "", "Pictures (*.png *.jpg *.jpeg *.gif)")[0]
        if path:
            self.logo.setText(path)

    def paths(self):
        return [self.files.item(i).text() for i in range(self.files.count())]

    def add_files(self, paths=None):
        if paths is None:
            start = os.path.dirname(getattr(self.win, "_path", "") or "")
            paths = QFileDialog.getOpenFileNames(
                self, "Files for the client", start,
                "PDF and other files (*.*)")[0]
        have = {p.lower() for p in self.paths()}
        for p in paths or []:
            p = os.path.abspath(p)
            if p.lower() not in have and os.path.isfile(p):
                have.add(p.lower())
                self.files.addItem(p)

    def remove_selected(self):
        for it in self.files.selectedItems():
            self.files.takeItem(self.files.row(it))

    # ---- making it -------------------------------------------------------
    def make(self, folder=None):
        """Build the folder. Returns clientpage.build's result or None."""
        paths = self.paths()
        if not paths:
            QMessageBox.information(self, TITLE, "Add at least one file "
                                    "for the client.")
            return None
        if folder is None:
            base = QFileDialog.getExistingDirectory(
                self, "Where to make the client page folder",
                os.path.dirname(paths[0]))
            if not base:
                return None
            taken = set()
            name = cp.safe_name((self.project.text().strip() or "Project")
                                + " - client page", taken)
            folder, n = os.path.join(base, name), 2
            while os.path.exists(folder):
                folder = os.path.join(base, f"{name} ({n})")
                n += 1
        comp = proposal.company()
        comp["name"] = self.company.text().strip()
        comp["logo"] = self.logo.text().strip()
        bar = QProgressDialog("Copying…", "Stop", 0, len(paths), self)
        bar.setMinimumDuration(600)

        def step(i, n, name):
            bar.setValue(i)
            bar.setLabelText(f"File {i + 1} of {n}: {name[:60]}")
            QApplication.processEvents()
            return not bar.wasCanceled()
        try:
            got = cp.build(folder, paths, project=self.project.text(),
                           note=self.note.toPlainText(),
                           answers=self.answers.toPlainText(),
                           tint=self.tint, company=comp, progress=step)
        except (cp.ClientPageError, OSError) as e:
            bar.close()
            QMessageBox.warning(self, TITLE, str(e))
            return None
        bar.setValue(len(paths))
        settings.set("client_page_color", self.tint)
        self.result_info = got
        self.open_btn.setEnabled(True)
        self.folder_btn.setEnabled(True)
        notes = [f"{f['name']}: {f['note']}" for f in got["files"]
                 if f["note"]]
        logo = self.logo.text().strip()
        if logo and not cp._logo(logo):
            notes.append("the logo was left off (a PNG, JPG or GIF under "
                         "1.5 MB is needed)")
        self.state.setText(
            f"Made {got['folder']} with {len(got['files'])} file(s), "
            f"{got['searchable_pages']} searchable page(s) and "
            f"{got['answers']} answer(s). The zip beside it is the one "
            "to send." + (" Note: " + "; ".join(notes) + "." if notes
                          else ""))
        return got

    def open_page(self):
        if self.result_info:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(self.result_info["index"]))

    def open_folder(self):
        if self.result_info:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(self.result_info["folder"]))


def open_dialog(win):
    d = ClientPageDialog(win)
    win._client_page = d
    d.show()
    return d
