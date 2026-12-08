"""Windows for the link, accessibility and page clean-up tools
(pdflinks.py, a11y_tags.py, pageclean.py do the work).

Written for estimators, not PDF experts: plain words, one window per job,
the common thing one click away.
"""
import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox,
                               QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QRadioButton, QSpinBox,
                               QSplitter, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from . import a11y_tags, pdflinks

log = logging.getLogger(__name__)


# ---- where a link goes ----------------------------------------------------------

class LinkTargetDialog(QDialog):
    """Where should this link go? A web address, a page of this PDF, or
    another PDF - one choice, one box."""

    def __init__(self, parent, page_count, current_page=0, link=None,
                 words=""):
        super().__init__(parent)
        self.setWindowTitle("Link")
        self.resize(460, 260)
        self.page_count = page_count
        lay = QVBoxLayout(self)
        head = QLabel(f"Where should <b>{words}</b> go when clicked?"
                      if words else "Where should this link go when clicked?")
        head.setWordWrap(True)
        lay.addWidget(head)
        self.kind = QButtonGroup(self)
        self.web = QRadioButton("A web address or email")
        self.page = QRadioButton("A page in this PDF")
        self.file = QRadioButton("Another PDF on this computer")
        for i, b in enumerate((self.web, self.page, self.file)):
            self.kind.addButton(b, i)
        form = QFormLayout()
        self.url = QLineEdit()
        self.url.setPlaceholderText("www.example.com/specs  or  name@company.com")
        self.page_no = QSpinBox()
        self.page_no.setRange(1, max(1, page_count))
        self.page_no.setValue(min(page_count, current_page + 1))
        frow = QHBoxLayout()
        self.path = QLineEdit()
        self.path.setPlaceholderText("Pick a PDF…")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        frow.addWidget(self.path, 1)
        frow.addWidget(browse)
        lay.addWidget(self.web)
        lay.addWidget(self.url)
        prow = QHBoxLayout()
        prow.addWidget(self.page)
        prow.addWidget(self.page_no)
        prow.addStretch(1)
        lay.addLayout(prow)
        lay.addWidget(self.file)
        lay.addLayout(frow)
        lay.addLayout(form)
        self.msg = QLabel("")
        self.msg.setStyleSheet("color:#b3261e")
        lay.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Make Link")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.web.setChecked(True)
        if link:
            k = link.get("kind")
            if k in ("web", "email"):
                self.url.setText(link.get("target", ""))
            elif k == "page":
                self.page.setChecked(True)
                try:
                    self.page_no.setValue(int(link["target"].split()[-1]))
                except (ValueError, IndexError, KeyError):
                    pass
            elif k == "file":
                self.file.setChecked(True)
                self.path.setText(link.get("target", ""))
        self.url.textEdited.connect(lambda _t: self.web.setChecked(True))
        self.page_no.valueChanged.connect(lambda _v: self.page.setChecked(True))
        self.path.textEdited.connect(lambda _t: self.file.setChecked(True))
        self.result_kw = None

    def _browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "Link to a PDF", "",
                                           "PDF (*.pdf)")
        if p:
            self.path.setText(p)
            self.file.setChecked(True)

    def target(self):
        """The keyword arguments for pdflinks.add / change."""
        if self.web.isChecked():
            return {"url": self.url.text()}
        if self.page.isChecked():
            return {"page": self.page_no.value() - 1}
        return {"file": self.path.text()}

    def _ok(self):
        kw = self.target()
        try:
            if "url" in kw:
                pdflinks.clean_url(kw["url"])
            elif "file" in kw:
                pdflinks.clean_file(kw["file"])
        except pdflinks.LinkError as e:
            self.msg.setText(str(e))
            return
        self.result_kw = kw
        self.accept()


# ---- every link in the file ---------------------------------------------------------

class LinksWindow(QDialog):
    """All the links in the PDF, with the link tools along the top.

    `win` is the main window: changes go through its one-undo-step page
    change, so Undo takes any of them back.
    """

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Links")
        self.resize(820, 520)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        for text, tip, fn in (
                ("Draw a Link", "Drag a box over what should be clickable",
                 self._draw),
                ("Link Words…", "Link every place some words appear (a spec "
                 "section, \"SEE A-501\") to a web page, page or PDF",
                 self._words),
                ("Find Web Addresses", "Make every typed web address and "
                 "email clickable", self._auto),
                ("From QR Codes", "QR codes and barcodes that hold a web "
                 "address become clickable", self._codes),
                ("Add a QR Code…", "Put a QR code on this page that opens a "
                 "web address when scanned", self._qr)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            top.addWidget(b)
        top.addStretch(1)
        lay.addLayout(top)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Page", "Kind", "Goes to",
                                              "Words on the link"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.doubleClicked.connect(lambda _i: self._go())
        lay.addWidget(self.table, 1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        bot = QHBoxLayout()
        for text, fn in (("Go There", self._go), ("Change…", self._change),
                         ("Delete", self._delete),
                         ("Check Links", self._check),
                         ("Remove All Web Links", self._remove_web),
                         ("Save List (CSV)…", self._csv)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bot.addWidget(b)
        bot.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        bot.addWidget(close)
        lay.addLayout(bot)
        self.refresh()

    # -- helpers
    def _doc(self):
        v = self.win._view
        return v.doc if v else None

    def refresh(self, message=None):
        doc = self._doc()
        self.rows = pdflinks.links(doc) if doc else []
        self.table.setRowCount(len(self.rows))
        names = {"web": "Web", "email": "Email", "page": "Page",
                 "file": "PDF file", "other": "Other"}
        for r, ln in enumerate(self.rows):
            for c, val in enumerate((str(ln["page"] + 1),
                                     names.get(ln["kind"], ln["kind"]),
                                     ln["target"], ln["words"])):
                it = QTableWidgetItem(val)
                if c == 0:
                    it.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, c, it)
        self.table.resizeColumnToContents(0)
        self.table.resizeColumnToContents(1)
        if message is not None:
            self.msg.setText(message)
        elif not self.rows:
            self.msg.setText("No links yet. Draw one, link some words, or "
                             "let QuantiSheet find the web addresses.")
        else:
            self.msg.setText(f"{len(self.rows)} link(s). Double-click one "
                             "to go to it.")

    def _sel(self):
        r = self.table.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def _change_doc(self, fn, done):
        out = self.win._pdftools_change(fn, done)
        self.refresh()
        return out

    # -- actions
    def _go(self):
        ln = self._sel()
        if ln:
            self.win._go_rect(ln["page"], ln["rect"])

    def _draw(self):
        self.win.set_tool("add_link")
        self.win._flash("Drag a box over what should be clickable.")
        self.hide()

    def _words(self):
        dlg = LinkWordsDialog(self, self._doc().page_count,
                              self.win._view.page)
        if dlg.exec() != QDialog.Accepted:
            return
        text, kw = dlg.values()
        n = self._change_doc(lambda: pdflinks.link_text(
            self._doc(), text, doc_path=self.win._pdftools_path(), **kw),
            "Linked words")
        if n is not None:
            self.refresh(f"Linked {n} place(s) where \"{text}\" appears."
                         if n else f"\"{text}\" wasn't found (or it's "
                         "already linked everywhere).")

    def _auto(self):
        made = self._change_doc(lambda: pdflinks.autolink(self._doc()),
                                "Web addresses linked")
        if made is not None:
            self.refresh(f"Made {len(made)} web address(es) and email(s) "
                         "clickable." if made else
                         "No new web addresses or emails were found.")

    def _codes(self):
        got = self._change_doc(lambda: pdflinks.from_codes(self._doc()),
                               "QR codes linked")
        if got is None:
            return
        extra = ""
        if got["other"]:
            extra = (f" {len(got['other'])} code(s) hold other text: " +
                     "; ".join(o["text"][:40] for o in got["other"][:5]))
        self.refresh(f"Linked {len(got['linked'])} QR code(s) / "
                     f"barcode(s).{extra}" if got["linked"] or extra else
                     "No QR codes or barcodes with a web address were "
                     "found.")

    def _qr(self):
        dlg = QrDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        url, caption, where = dlg.values()
        v = self.win._view
        page = v.doc[v.page]
        side = 72.0
        pr = page.rect * page.derotation_matrix if page.rotation else \
            page.rect
        r = page.rect
        spots = {"Bottom right": (r.x1 - side - 36, r.y1 - side - 48),
                 "Bottom left": (r.x0 + 36, r.y1 - side - 48),
                 "Top right": (r.x1 - side - 36, r.y0 + 36),
                 "Top left": (r.x0 + 36, r.y0 + 36)}
        x, y = spots[where]
        import fitz
        box = fitz.Rect(x, y, x + side, y + side + 12)
        if page.rotation:
            box = fitz.Rect(box * page.derotation_matrix).normalize()
        del pr
        try:
            pdflinks.clean_url(url)
        except pdflinks.LinkError as e:
            QMessageBox.warning(self, "QR Code", str(e))
            return
        if self._change_doc(lambda: pdflinks.add_qr(v.doc, v.page, box, url,
                                                    caption),
                            "QR code added") is not None:
            self.refresh("QR code added to this page. Drag Edit PDF's "
                         "picture handles to move it.")

    def _change(self):
        ln = self._sel()
        if not ln:
            return
        dlg = LinkTargetDialog(self, self._doc().page_count, ln["page"], ln,
                               ln["words"])
        if dlg.exec() != QDialog.Accepted:
            return
        self._change_doc(lambda: pdflinks.change(
            self._doc(), ln["page"], ln["index"],
            doc_path=self.win._pdftools_path(), **dlg.result_kw),
            "Link changed")

    def _delete(self):
        ln = self._sel()
        if ln:
            self._change_doc(lambda: pdflinks.delete(
                self._doc(), ln["page"], ln["index"]), "Link deleted")

    def _check(self):
        bad = pdflinks.check(self._doc(), self.win._pdftools_path())
        if not bad:
            self.refresh("Every link goes somewhere. Nothing to fix.")
            return
        lines = [f"Page {b['page'] + 1}: {b['problem']} ({b['target']})"
                 for b in bad[:12]]
        more = f"\n…and {len(bad) - 12} more." if len(bad) > 12 else ""
        QMessageBox.information(self, "Check Links",
                                f"{len(bad)} link(s) need a look:\n\n" +
                                "\n".join(lines) + more)

    def _remove_web(self):
        n = sum(1 for ln in self.rows if ln["kind"] in ("web", "email",
                                                        "other"))
        if not n:
            self.refresh("There are no web links to remove.")
            return
        if QMessageBox.question(
                self, "Remove All Web Links",
                f"Take out all {n} web and email link(s)? Links to pages and "
                "sheets stay. (Undo brings them back.)") != QMessageBox.Yes:
            return
        got = self._change_doc(lambda: pdflinks.remove_web_links(self._doc()),
                               "Web links removed")
        if got is not None:
            self.refresh(f"Removed {got} web link(s).")

    def _csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save the link list",
                                              "links.csv", "CSV (*.csv)")
        if path:
            pdflinks.to_csv(self._doc(), path)
            self.msg.setText(f"Saved {path}")


class LinkWordsDialog(QDialog):
    """Link every place some words appear."""

    def __init__(self, parent, page_count, current_page=0):
        super().__init__(parent)
        self.setWindowTitle("Link Words")
        self.resize(460, 300)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Link every place these words appear:"))
        self.words = QLineEdit()
        self.words.setPlaceholderText("e.g. SECTION 09 21 16   or   SEE A-501")
        lay.addWidget(self.words)
        self.inner = LinkTargetDialog(self, page_count, current_page)
        # reuse the "where to" part of the link window
        for w in (self.inner.web, self.inner.url, self.inner.page,
                  self.inner.page_no, self.inner.file, self.inner.path):
            w.setParent(None)
        lay.addWidget(QLabel("…so that clicking them goes to:"))
        lay.addWidget(self.inner.web)
        lay.addWidget(self.inner.url)
        pr = QHBoxLayout()
        pr.addWidget(self.inner.page)
        pr.addWidget(self.inner.page_no)
        pr.addStretch(1)
        lay.addLayout(pr)
        self.msg = QLabel("")
        self.msg.setStyleSheet("color:#b3261e")
        lay.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Link Them")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        kw = self.inner.target()
        kw.pop("file", None)
        return self.words.text().strip(), kw

    def _ok(self):
        text, kw = self.values()
        if len(text) < 2:
            self.msg.setText("Type the words to look for.")
            return
        try:
            if "url" in kw:
                pdflinks.clean_url(kw["url"])
        except pdflinks.LinkError as e:
            self.msg.setText(str(e))
            return
        self.accept()


class QrDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add a QR Code")
        lay = QFormLayout(self)
        self.url = QLineEdit()
        self.url.setPlaceholderText("www.example.com/model")
        self.caption = QLineEdit()
        self.caption.setPlaceholderText("Optional, e.g. Scan for the 3D model")
        self.where = QComboBox()
        self.where.addItems(["Bottom right", "Bottom left", "Top right",
                             "Top left"])
        lay.addRow("Web address it opens:", self.url)
        lay.addRow("Words under it:", self.caption)
        lay.addRow("Where on this page:", self.where)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Add QR Code")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)

    def values(self):
        return (self.url.text().strip(), self.caption.text().strip(),
                self.where.currentText())


# ---- tags, reading order and alternate text -----------------------------------------

class TagsWindow(QDialog):
    """The document's tags in reading order, a picture of each figure and
    a box for its description; the title and language at the top."""

    changed = Signal()

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.rows, self.all_rows = [], []
        self.setWindowTitle("Tags, Reading Order & Alt Text")
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        top = QFormLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText("e.g. Smith Residence - Bid Set")
        self.lang = QComboBox()
        self.lang.setEditable(True)
        for code, name in a11y_tags.LANGUAGES:
            self.lang.addItem(f"{name} ({code})", code)
        trow = QHBoxLayout()
        trow.addWidget(self.title, 1)
        save_info = QPushButton("Save Title && Language")
        save_info.clicked.connect(self._save_info)
        trow.addWidget(QLabel("Language:"))
        trow.addWidget(self.lang)
        trow.addWidget(save_info)
        top.addRow("Title (shown instead of the file name):", trow)
        lay.addLayout(top)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        split = QSplitter()
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        frow = QHBoxLayout()
        frow.addWidget(QLabel("Show:"))
        self.show_kind = QComboBox()
        for code, label in a11y_tags.SHOW:
            self.show_kind.addItem(label, code)
        self.show_kind.currentIndexChanged.connect(
            lambda _i: self._fill())
        frow.addWidget(self.show_kind)
        frow.addWidget(QLabel("Page:"))
        self.show_page = QComboBox()
        self.show_page.currentIndexChanged.connect(lambda _i: self._fill())
        frow.addWidget(self.show_page)
        frow.addStretch(1)
        ll.addLayout(frow)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Read in this order", "Page",
                                              "Words / description"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        self.table.currentCellChanged.connect(lambda *_a: self._show())
        ll.addWidget(self.table, 1)
        orow = QHBoxLayout()
        self.up = QPushButton("▲ Read Earlier")
        self.up.clicked.connect(lambda: self._move(-1))
        self.down = QPushButton("▼ Read Later")
        self.down.clicked.connect(lambda: self._move(1))
        self.tag_btn = QPushButton("Tag This PDF")
        self.tag_btn.setToolTip("Build the tags from the page content "
                                "(headings, paragraphs, figures, links)")
        self.tag_btn.clicked.connect(self._tag)
        nxt = QPushButton("Next Figure Without a Description")
        nxt.clicked.connect(self._next_figure)
        for b in (self.up, self.down, nxt, self.tag_btn):
            orow.addWidget(b)
        orow.addStretch(1)
        ll.addLayout(orow)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        self.pic = QLabel("")
        self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setMinimumHeight(180)
        self.pic.setStyleSheet("background:#f4f6f6;border:1px solid #d5dedc")
        rl.addWidget(self.pic)
        krow = QHBoxLayout()
        krow.addWidget(QLabel("This is a:"))
        self.role = QComboBox()
        for code, name in a11y_tags.ROLES:
            self.role.addItem(name, code)
        self.role.activated.connect(lambda _i: self._set_role())
        krow.addWidget(self.role, 1)
        rl.addLayout(krow)
        rl.addWidget(QLabel("Description a screen reader says (alt text):"))
        self.alt = QPlainTextEdit()
        self.alt.setPlaceholderText("Say what the picture shows, e.g. "
                                    "\"Floor plan of level 2 showing four "
                                    "classrooms and the stair\"")
        self.alt.setFixedHeight(110)
        rl.addWidget(self.alt)
        self.save_alt_btn = QPushButton("Save Description")
        self.save_alt_btn.clicked.connect(self._save_alt)
        rl.addWidget(self.save_alt_btn)
        rl.addStretch(1)
        split.addWidget(right)
        split.setSizes([560, 340])
        lay.addWidget(split, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.accept)
        lay.addWidget(bb)
        self.refresh()

    def _doc(self):
        return self.win._view.doc

    def refresh(self, keep_xref=None):
        doc = self._doc()
        inf = a11y_tags.info(doc)
        self.title.setText(inf["title"])
        i = self.lang.findData(inf["language"])
        if i >= 0:
            self.lang.setCurrentIndex(i)
        elif inf["language"]:
            self.lang.setEditText(inf["language"])
        self.all_rows = a11y_tags.elements(doc)
        # a big drawing set has hundreds of tags: start on the page showing
        self.show_page.blockSignals(True)
        keep = self.show_page.currentData() if self.show_page.count() \
            else ("start",)
        self.show_page.clear()
        self.show_page.addItem("All pages", None)
        for p in range(doc.page_count):
            self.show_page.addItem(str(p + 1), p)
        if keep == ("start",):
            keep = (getattr(self.win._view, "page", 0)
                    if len(self.all_rows) > 200 else None)
        i = self.show_page.findData(keep)
        self.show_page.setCurrentIndex(max(0, i))
        self.show_page.blockSignals(False)
        self._fill(keep_xref)
        tagged = inf["tagged"]
        self.tag_btn.setVisible(not tagged)
        if not tagged:
            self.status.setText("This PDF has no tags yet, so screen "
                                "readers can't tell headings from text or "
                                "describe pictures. Click Tag This PDF to "
                                "build them.")
        else:
            self.status.setText(a11y_tags.summary(self.all_rows) + ".")

    def _fill(self, keep_xref=None):
        """The table: the tags the Show and Page choices pick."""
        if keep_xref is None:
            e = self._cur() if self.table.rowCount() else None
            keep_xref = e["xref"] if e else None
        self.rows = a11y_tags.pick(self.all_rows,
                                   self.show_kind.currentData(),
                                   self.show_page.currentData())
        self.table.setRowCount(len(self.rows))
        pick = 0
        for r, e in enumerate(self.rows):
            name = "    " * e["depth"] + e["name"]
            desc = e["alt"] if e["role"] == "Figure" else e["text"]
            if a11y_tags.needs_description(e):
                desc = "(no description yet)"
            for c, val in enumerate((name, "" if e["page"] is None else
                                     str(e["page"] + 1), desc)):
                self.table.setItem(r, c, QTableWidgetItem(val))
            if e["xref"] == keep_xref:
                pick = r
        self.table.resizeColumnToContents(0)
        self.table.resizeColumnToContents(1)
        if self.rows:
            self.table.setCurrentCell(pick, 0)
        self._show()

    def _cur(self):
        r = self.table.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def _show(self):
        e = self._cur()
        fig = bool(e) and e["role"] == "Figure"
        self.alt.setEnabled(bool(e))
        self.save_alt_btn.setEnabled(bool(e))
        self.up.setEnabled(bool(e))
        self.down.setEnabled(bool(e))
        if not e:
            self.pic.clear()
            self.alt.setPlainText("")
            return
        self.alt.setPlainText(e["alt"] if not e["alt"].lower() in
                              ("image", "drawing") else "")
        i = self.role.findData(e["role"])
        self.role.setCurrentIndex(i if i >= 0 else self.role.findData("Span"))
        png = a11y_tags.figure_png(self._doc(), e, 170) if (fig or e["bbox"]) \
            else None
        if png:
            pm = QPixmap()
            pm.loadFromData(png, "PNG")
            if pm.width() > 330:
                pm = pm.scaledToWidth(330, Qt.SmoothTransformation)
            self.pic.setPixmap(pm)
        else:
            self.pic.setText("(no picture for this tag)")

    def _change(self, fn, done, keep=None):
        out = self.win._pdftools_change(fn, done, refresh_view=False)
        self.refresh(keep)
        self.changed.emit()
        return out

    def _save_info(self):
        code = self.lang.currentData()
        if self.lang.currentText() != self.lang.itemText(
                self.lang.currentIndex()):
            code = self.lang.currentText().strip()
        try:
            self._change(lambda: a11y_tags.set_info(
                self._doc(), self.title.text(), code or ""),
                "Title and language saved")
        except a11y_tags.TagError as e:
            QMessageBox.warning(self, "Accessibility", str(e))

    def _save_alt(self):
        e = self._cur()
        if e:
            self._change(lambda: a11y_tags.set_alt(
                self._doc(), e["xref"], self.alt.toPlainText()),
                "Description saved", e["xref"])

    def _set_role(self):
        e = self._cur()
        code = self.role.currentData()
        if e and code and code != e["role"]:
            self._change(lambda: a11y_tags.set_role(self._doc(), e["xref"],
                                                    code),
                         "Tag changed", e["xref"])

    def _move(self, d):
        e = self._cur()
        if e:
            self._change(lambda: a11y_tags.move(self._doc(), e["xref"], d),
                         "Reading order changed", e["xref"])

    def _tag(self):
        from . import autotag
        self._change(lambda: autotag.tag(self._doc()), "Tagged the PDF")

    def _next_figure(self):
        if not any(a11y_tags.needs_description(e) for e in self.rows) and \
                any(a11y_tags.needs_description(e) for e in self.all_rows):
            self.show_page.setCurrentIndex(0)           # look everywhere
        start = self.table.currentRow() + 1
        n = len(self.rows)
        for k in range(n):
            r = (start + k) % max(1, n)
            e = self.rows[r]
            if e["role"] == "Figure" and e["alt"].strip().lower() in (
                    "", "image", "drawing", "figure", "picture"):
                self.table.setCurrentCell(r, 0)
                self.alt.setFocus()
                return
        self.status.setText("Every figure has a description.")


# ---- small result windows -----------------------------------------------------------

def pages_text(pages):
    """[0, 1, 2, 5] -> "1-3, 6"."""
    out, run = [], []
    for p in sorted(pages):
        if run and p == run[-1] + 1:
            run.append(p)
            continue
        if run:
            out.append(str(run[0] + 1) if len(run) == 1 else
                       f"{run[0] + 1}-{run[-1] + 1}")
        run = [p]
    if run:
        out.append(str(run[0] + 1) if len(run) == 1 else
                   f"{run[0] + 1}-{run[-1] + 1}")
    return ", ".join(out)
