"""Bid Prep window (Project Analysis > Bid Prep; logic: bidprep.py).

Reads the open spec book and lists, item by item, what was found and on
which pages - double-click a line to go to its page. Found items are
green, items only mentioned in passing yellow, items not found red. The
contents pages can be made clickable from here.
"""
import os
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox,
                               QFileDialog, QHeaderView, QLabel,
                               QMessageBox, QProgressDialog, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from . import bidprep

COLORS = {bidprep.FOUND: "#d6f1de", bidprep.MENTIONED: "#fff1bd",
          bidprep.NOT_FOUND: "#fad6d2", bidprep.NOT_READ: "#fad6d2"}
PAGE = Qt.UserRole + 1


class BidPrepDialog(QDialog):
    def __init__(self, window, report=None):
        super().__init__(window)
        self.win = window
        self.view = window._view
        self.report = report
        self.setWindowTitle("Bid Prep")
        self.resize(980, 640)
        lay = QVBoxLayout(self)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        self.head.setTextFormat(Qt.RichText)
        lay.addWidget(self.head)
        t = self.tree = QTreeWidget()
        t.setColumnCount(3)
        t.setHeaderLabels(["What", "Page", "Where / the words"])
        t.header().setSectionResizeMode(0, QHeaderView.Interactive)
        t.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        t.header().setStretchLastSection(True)
        t.setColumnWidth(0, 420)
        t.setWordWrap(True)
        t.itemDoubleClicked.connect(lambda it, _c: self.go(it))
        lay.addWidget(t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.b_toc = bb.addButton("Make Contents Clickable",
                                  QDialogButtonBox.ActionRole)
        self.b_toc.clicked.connect(lambda: self.make_toc_links())
        self.b_untoc = bb.addButton("Remove Contents Links",
                                    QDialogButtonBox.ActionRole)
        self.b_untoc.clicked.connect(lambda: self.remove_toc_links())
        self.b_pdf = bb.addButton("Bid Prep Packet PDF…",
                                  QDialogButtonBox.ActionRole)
        self.b_pdf.clicked.connect(lambda: self.packet())
        self.b_copy = bb.addButton("Copy as Text",
                                   QDialogButtonBox.ActionRole)
        self.b_copy.clicked.connect(lambda: self.copy())
        self.b_ocr = bb.addButton("Make Searchable (OCR)…",
                                  QDialogButtonBox.ActionRole)
        self.b_ocr.clicked.connect(lambda: self.ocr())
        self.b_again = bb.addButton("Read Again", QDialogButtonBox.ActionRole)
        self.b_again.clicked.connect(lambda: self.load())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if report is None:
            self.load()
        else:
            self.fill()

    # ---- reading ------------------------------------------------------------
    def load(self, doc=None):
        doc = doc or self.view.doc
        n = doc.page_count
        prog = None
        if n > 40:
            prog = QProgressDialog("Reading the spec book…", "Stop", 0, n,
                                   self)
            prog.setWindowTitle("Bid Prep")
            prog.setMinimumDuration(400)

        def step(i, total):
            if prog is None:
                return True
            prog.setValue(i)
            prog.setLabelText(f"Reading page {i + 1} of {total}…")
            QApplication.processEvents()
            return not prog.wasCanceled()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.report = bidprep.read(doc, step)
        finally:
            QApplication.restoreOverrideCursor()
            if prog is not None:
                prog.close()
        if self.report["pages"] < n:
            self.report["warning"] = (
                f"Stopped after {self.report['pages']} of {n} pages: the rest "
                "weren't read. " + (self.report.get("warning") or ""))
        self.fill()
        return self.report

    def _item(self, parent, text, page=None, words="", color=None,
              bold=False):
        it = QTreeWidgetItem(parent, [text, "" if page is None else
                                      str(page + 1), words])
        it.setData(0, PAGE, page)
        it.setToolTip(0, text)
        it.setToolTip(2, words)
        if color:
            for c in range(3):
                it.setBackground(c, QBrush(QColor(color)))
        if bold:
            f = it.font(0)
            f.setBold(True)
            it.setFont(0, f)
        return it

    def fill(self):
        r = self.report
        self.tree.clear()
        counts = {k: 0 for k in COLORS}
        for it in r["items"]:
            counts[it["status"]] += 1
        head = (f"Read {r['pages']} page(s). <b>{counts[bidprep.FOUND]} "
                f"found</b>, {counts[bidprep.MENTIONED]} only mentioned, "
                f"<b style='color:#b3261e'>{counts[bidprep.NOT_FOUND]} not "
                "found</b>. Double-click a line to go to its page. Every "
                "line is words found on a page: check it in the book.")
        if r.get("warning"):
            head = (f"<p style='color:#b3261e'><b>{r['warning']}</b></p>" +
                    head)
        if r.get("error"):
            head = (f"<p style='color:#b3261e;font-size:15px'><b>"
                    f"{r['error']}</b></p>" + head)
        for a in r.get("addenda", []):
            head += (f"<br><b>{a['label']}</b> is in this file "
                     f"({bidprep.page_range(a['start'], a['end'])}): it can "
                     "change anything below; its hits say so.")
        self.head.setText(head)
        for it in r["items"]:
            top = self._item(self.tree, it["label"], None, it["summary"],
                             COLORS[it["status"]], True)
            for s in it["sections"]:
                name = " ".join(x for x in (s["number"], s["title"]) if x)
                self._item(top, name, s["start"],
                           bidprep.page_range(s["start"], s["end"]) +
                           (f" - {s['where']}" if s.get("where") else ""))
            for v in it["values"]:
                self._item(top, v["text"], v["page"],
                           (f"{v['where']}: " if v.get("where") else "") +
                           v["quote"])
            if it["mentions"]:
                more = self._item(top, f"Also mentioned on "
                                       f"{it['mentions_total']} page(s)")
                for m in it["mentions"]:
                    self._item(more, m["where"] or "Mentioned", m["page"],
                               m["quote"])
            top.setExpanded(True)
        t = r["toc"]
        if t["pages"]:
            ok = len(t["entries"]) - len(t["unlinked"])
            top = self._item(
                self.tree, "Table of contents", t["pages"][0],
                f"{len(t['entries'])} section(s) listed on "
                f"{bidprep.page_range(t['pages'][0], t['pages'][-1])}; {ok} "
                "found in this file can be made clickable.",
                COLORS[bidprep.FOUND], True)
            if t["unlinked"]:
                un = self._item(top, f"{len(t['unlinked'])} listed but not "
                                     "found in this file (no link)")
                for e in t["unlinked"]:
                    self._item(un, f"{e['number']} {e['title']}", e["page"],
                               "Listed in the contents; no section page "
                               "found - another volume, or a scanned "
                               "heading.")
            top.setExpanded(True)
        else:
            self._item(self.tree, "Table of contents", None,
                       "No contents page listing section numbers was found.",
                       COLORS[bidprep.MENTIONED], True)
        self.b_toc.setEnabled(bool(t["entries"]) and
                              len(t["entries"]) > len(t["unlinked"]))
        self.b_untoc.setEnabled(bool(t["entries"]))
        self.b_ocr.setVisible(bool(r.get("no_text")))

    def go(self, it):
        page = it.data(0, PAGE)
        if page is None:
            return None
        self.win._go_page(int(page))
        return page

    # ---- 7. the contents ------------------------------------------------------
    def make_toc_links(self):
        res = self.win._page_change(
            lambda: bidprep.toc_links(self.view.doc, self.report),
            "Contents made clickable")
        if res is None:
            return None
        msg = (f"{res['added']} contents line(s) now open their section. "
               "Save the PDF to keep the links.")
        if res["unlinked"]:
            msg += (f" {len(res['unlinked'])} listed section(s) weren't "
                    "found in this file and have no link (listed in the "
                    "window).")
        self.head.setText(self.head.text() + "<br><b>" + msg + "</b>")
        return res

    def remove_toc_links(self):
        return self.win._page_change(
            lambda: bidprep.remove_toc_links(self.view.doc, self.report),
            "Contents links removed")

    # ---- out ------------------------------------------------------------------
    def _project(self):
        p = getattr(self.win, "_path", "") or ""
        return os.path.splitext(os.path.basename(p))[0]

    def packet(self, path=None):
        if path is None:
            base = os.path.dirname(getattr(self.win, "_path", "") or "")
            if not base or not os.access(base, os.W_OK):
                base = tempfile.gettempdir()
            name = f"{self._project() or 'Spec Book'} - Bid Prep.pdf"
            path, _ = QFileDialog.getSaveFileName(
                self, "Bid Prep Packet", os.path.join(base, name),
                "PDF (*.pdf)")
            if not path:
                return None
        try:
            bidprep.packet_pdf(self.view.doc, self.report, path,
                               self._project())
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, "Bid Prep", f"The packet couldn't be "
                                f"saved: {e}")
            return None
        opener = getattr(self.win, "open_path", None)
        if opener and self.isVisible():
            opener(path)
        return path

    def copy(self):
        t = bidprep.text(self.report, self._project())
        QApplication.clipboard().setText(t)
        if hasattr(self.win, "_flash"):
            self.win._flash("Bid Prep copied")
        return t

    def ocr(self):
        fn = getattr(self.win, "make_searchable", None)
        if fn is None:
            return None
        done = fn()
        if done:
            self.load()
        return done
