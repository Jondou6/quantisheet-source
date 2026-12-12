"""Bid Prep window (Project Analysis > Bid Prep; logic: bidprep.py).

Reads the open spec book and lists, item by item, what was found and on
which pages - double-click a line to go to its page. Each item is a band
with its name, a Found / Only mentioned / Not found tag and its answer
in a line ("$1,500.00 per calendar day"); under it the places, the words
read off the pages and, when there is no answer, the next step. Scanned
pages that weren't read are said in a banner with the button that reads
them. The contents pages can be made clickable from here.

Dec 11 (Jon: "needs to look more modern ... more professional"): the
plain three-column list with pale bands (unreadable in the dark theme)
became this; the colours are the theme's own, so both themes read.
"""
import os
import tempfile

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QProgressDialog, QPushButton,
                               QStyle, QStyledItemDelegate, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from . import bidprep, theme

PAGE = Qt.UserRole + 1
KIND = Qt.UserRole + 2             # "item" | "row" | "more" | "next"
STATUS = Qt.UserRole + 3
ANSWER = Qt.UserRole + 4           # an item's answer in a line
TONE = {bidprep.FOUND: "ok", bidprep.MENTIONED: "warn",
        bidprep.NOT_FOUND: "danger", bidprep.NOT_READ: "danger"}
WORD = {bidprep.FOUND: "Found", bidprep.MENTIONED: "Only mentioned",
        bidprep.NOT_FOUND: "Not found", bidprep.NOT_READ: "Not read"}
ITEM_H, ROW_H, LINE_H = 44, 30, 17


def mix(a, b, t):
    """Colour `a` laid over `b` at strength t (0-1)."""
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() * t + b.red() * (1 - t)),
                  round(a.green() * t + b.green() * (1 - t)),
                  round(a.blue() * t + b.blue() * (1 - t)))


class _Rows(QStyledItemDelegate):
    """Draws the list: an item's band (name, tag, answer), and under it
    rows of words with the page as a chip and the quote on two lines."""

    def _lines(self, index, opt):
        """How many lines the quote takes at this width (1 or 2)."""
        if index.column() != 2 or index.data(KIND) != "row":
            return 1
        w = max(60, opt.rect.width() - 16)
        fm = QFontMetrics(opt.font)
        return 2 if fm.horizontalAdvance(index.data() or "") > w else 1

    def sizeHint(self, opt, index):
        kind = index.data(KIND)
        if kind == "item":
            return QSize(200, ITEM_H)
        tree = self.parent()
        h = ROW_H
        if kind == "row" and tree is not None:
            w = tree.columnWidth(2) - 16
            fm = QFontMetrics(opt.font)
            words = index.sibling(index.row(), 2).data() or ""
            if fm.horizontalAdvance(words) > max(60, w):
                h = ROW_H + LINE_H
        return QSize(120, h)

    def paint(self, p, opt, index):
        t = theme.tokens()
        kind, col = index.data(KIND), index.column()
        r = QRect(opt.rect)
        sel = bool(opt.state & QStyle.State_Selected)
        hot = bool(opt.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        if kind == "item":
            self._item(p, opt, index, r, t, sel)
            p.restore()
            return
        if sel or hot:
            p.fillRect(r, QColor(t["accent_soft"] if sel else t["surface2"]))
        text = index.data() or ""
        fm = QFontMetrics(opt.font)
        p.setFont(opt.font)
        if kind == "next":
            f = QFont(opt.font)
            f.setItalic(True)
            p.setFont(f)
            p.setPen(QColor(t["muted"]))
            p.drawText(r.adjusted(8, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(f).elidedText(
                           "Next step:  " + text, Qt.ElideRight,
                           r.width() - 16))
        elif col == 1:
            if text:
                label = "p. " + text
                w = fm.horizontalAdvance(label) + 16
                chip = QRectF(r.x() + 4, r.center().y() - 10, w, 21)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(t["accent_soft"]))
                p.drawRoundedRect(chip, 10, 10)
                f = QFont(opt.font)
                f.setBold(True)
                p.setFont(f)
                p.setPen(QColor(t["accent_text"]))
                p.drawText(chip, Qt.AlignCenter, label)
        elif col == 2:
            p.setPen(QColor(t["muted"]))
            box = r.adjusted(8, 4, -8, -4)
            if r.height() > ROW_H:
                self._two_lines(p, fm, box, text)
            else:
                p.drawText(box, Qt.AlignVCenter | Qt.AlignLeft,
                           fm.elidedText(text, Qt.ElideRight, box.width()))
        else:
            p.setPen(QColor(t["muted"] if kind == "more" else t["text"]))
            p.drawText(r.adjusted(6, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(text, Qt.ElideRight, r.width() - 14))
        # a hairline under every row
        p.setPen(QPen(QColor(t["border"]), 1))
        p.setRenderHint(QPainter.Antialiasing, False)
        p.drawLine(r.left(), r.bottom(), r.right(), r.bottom())
        p.restore()

    @staticmethod
    def _two_lines(p, fm, box, text):
        """`text` on two lines, cut with "…" at the end of the second."""
        words, first = text.split(), ""
        while words and fm.horizontalAdvance(
                (first + " " + words[0]).strip()) <= box.width():
            first = (first + " " + words.pop(0)).strip()
        if not first and words:
            first = words.pop(0)
        rest = fm.elidedText(" ".join(words), Qt.ElideRight, box.width())
        top = box.center().y() - LINE_H
        p.drawText(QRect(box.x(), top, box.width(), LINE_H),
                   Qt.AlignVCenter | Qt.AlignLeft, first)
        p.drawText(QRect(box.x(), top + LINE_H, box.width(), LINE_H),
                   Qt.AlignVCenter | Qt.AlignLeft, rest)

    def _item(self, p, opt, index, r, t, sel):
        tone = QColor(t[TONE.get(index.data(STATUS), "muted")]) \
            if index.data(STATUS) else QColor(t["muted"])
        band = QRectF(r.x(), r.y() + 6, r.width() - 2, r.height() - 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["accent_soft"] if sel else t["surface2"]))
        p.drawRoundedRect(band, 8, 8)
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(band.x(), band.y() + 7, 4,
                                 band.height() - 14), 2, 2)
        f = QFont(opt.font)
        f.setBold(True)
        f.setPointSizeF(opt.font.pointSizeF() + 1.5)
        fm = QFontMetrics(f)
        x = int(band.x()) + 16
        name = index.data() or ""
        p.setFont(f)
        p.setPen(QColor(t["text"]))
        p.drawText(QRect(x, int(band.y()), fm.horizontalAdvance(name) + 4,
                         int(band.height())), Qt.AlignVCenter, name)
        x += fm.horizontalAdvance(name) + 14
        word = WORD.get(index.data(STATUS), "")
        small = QFont(opt.font)
        small.setBold(True)
        small.setPointSizeF(max(7.0, opt.font.pointSizeF() - 1.5))
        sfm = QFontMetrics(small)
        if word:
            w = sfm.horizontalAdvance(word) + 18
            pill = QRectF(x, band.center().y() - 10, w, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(mix(tone, t["surface2"], 0.2))
            p.drawRoundedRect(pill, 10, 10)
            p.setFont(small)
            p.setPen(tone)
            p.drawText(pill, Qt.AlignCenter, word)
            x += w + 14
        answer = index.data(ANSWER) or ""
        room = int(band.right()) - x - 12
        if room > 40:
            if answer:
                f2 = QFont(opt.font)
                f2.setBold(True)
                p.setFont(f2)
                p.setPen(QColor(t["accent_text"]))
                fm2 = QFontMetrics(f2)
                p.drawText(QRect(x, int(band.y()), room, int(band.height())),
                           Qt.AlignVCenter, fm2.elidedText(
                               answer, Qt.ElideRight, room))
                x += min(room, fm2.horizontalAdvance(answer)) + 14
                room = int(band.right()) - x - 12
            note = index.sibling(index.row(), 2).data() or ""
            if note and room > 120:
                p.setFont(opt.font)
                p.setPen(QColor(t["muted"]))
                p.drawText(QRect(x, int(band.y()), room, int(band.height())),
                           Qt.AlignVCenter | (Qt.AlignRight if answer
                                              else Qt.AlignLeft),
                           QFontMetrics(opt.font).elidedText(
                               note, Qt.ElideRight, room))


class BidPrepDialog(QDialog):
    def __init__(self, window, report=None):
        super().__init__(window)
        self.win = window
        self.view = window._view
        self.report = report
        self.setWindowTitle("Bid Prep")
        self.resize(1120, 760)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)
        # ---- the heading: the book, and the count of each kind ----------
        top = QHBoxLayout()
        top.setSpacing(12)
        self.title = QLabel("Bid Prep")
        f = self.title.font()
        f.setPointSizeF(f.pointSizeF() + 7)
        f.setBold(True)
        self.title.setFont(f)
        top.addWidget(self.title)
        self.book = QLabel("")
        self.book.setTextFormat(Qt.PlainText)
        top.addWidget(self.book, 1, Qt.AlignBottom)
        self.stats = QLabel("")
        self.stats.setTextFormat(Qt.RichText)
        top.addWidget(self.stats, 0, Qt.AlignBottom)
        lay.addLayout(top)
        # ---- what wasn't read, with the button that reads it ---------------
        self.banner = QFrame()
        self.banner.setObjectName("bidPrepBanner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 10, 12, 10)
        bl.setSpacing(14)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        self.head.setTextFormat(Qt.RichText)
        bl.addWidget(self.head, 1)
        self.b_ocr = QPushButton("Read the Scanned Pages (OCR)…")
        self.b_ocr.setToolTip("Make the scanned pages searchable (Document > "
                              "Make Searchable), then read the book again")
        self.b_ocr.setAutoDefault(False)
        self.b_ocr.clicked.connect(lambda: self.ocr())
        bl.addWidget(self.b_ocr, 0, Qt.AlignVCenter)
        lay.addWidget(self.banner)
        self.addenda = QLabel("")
        self.addenda.setWordWrap(True)
        self.addenda.setTextFormat(Qt.RichText)
        lay.addWidget(self.addenda)
        # ---- the list ---------------------------------------------------------
        t = self.tree = QTreeWidget()
        t.setObjectName("bidPrepList")
        t.setColumnCount(3)
        t.setHeaderLabels(["What", "Page", "Where / the words"])
        t.header().setSectionResizeMode(0, QHeaderView.Interactive)
        t.header().setSectionResizeMode(1, QHeaderView.Fixed)
        t.header().setStretchLastSection(True)
        t.header().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        t.header().setHighlightSections(False)
        t.header().sectionResized.connect(
            lambda *_: t.scheduleDelayedItemsLayout())
        t.setColumnWidth(0, 440)
        t.setColumnWidth(1, 84)
        t.setIndentation(18)
        t.setUniformRowHeights(False)
        t.setMouseTracking(True)
        t.setAllColumnsShowFocus(True)
        t.setFrameShape(QFrame.NoFrame)
        t.setItemDelegate(_Rows(t))
        t.itemDoubleClicked.connect(lambda it, _c: self.go(it))
        t.itemActivated.connect(lambda it, _c: self.go(it))
        lay.addWidget(t, 1)
        self.note = QLabel("Double-click a line to open its page. Every line "
                           "is words found on a page: check it in the book.")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.RichText)
        lay.addWidget(self.note)
        # ---- the buttons: reading on the left, what it makes on the right --
        row = QHBoxLayout()
        row.setSpacing(8)

        def button(text, slot, tip=""):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.clicked.connect(lambda: slot())
            return b
        self.b_again = button("Read Again", self.load,
                              "Read the spec book again")
        self.b_copy = button("Copy as Text", self.copy,
                             "Copy the list, to paste into an email")
        self.b_untoc = button("Remove Contents Links", self.remove_toc_links,
                              "Take the links Bid Prep made off the contents "
                              "pages")
        self.b_toc = button("Make Contents Clickable", self.make_toc_links,
                            "Each table of contents line opens its section")
        self.b_pdf = button("Bid Prep Packet PDF…", self.packet,
                            "A summary page, then the pages found, "
                            "bookmarked - one PDF to hand on")
        self.b_pdf.setDefault(True)
        self.b_close = button("Close", self.reject)
        row.addWidget(self.b_again)
        row.addWidget(self.b_copy)
        row.addStretch(1)
        row.addWidget(self.b_untoc)
        row.addWidget(self.b_toc)
        row.addWidget(self.b_pdf)
        row.addWidget(self.b_close)
        lay.addLayout(row)
        self._restyle()
        theme.hub.changed.connect(self._restyle)
        if report is None:
            self.load()
        else:
            self.fill()

    def _restyle(self, *_):
        """The theme's colours for the parts a style sheet draws (the
        delegate reads them as it paints)."""
        t = theme.tokens()
        r = self.report or {}
        tone = t["danger"] if r.get("error") else t["warn"]
        self.banner.setStyleSheet(
            "#bidPrepBanner { background: %s; border: 1px solid %s; "
            "border-radius: 8px; }" % (mix(tone, t["window"], 0.13).name(),
                                       mix(tone, t["window"], 0.4).name()))
        self.book.setStyleSheet(f"color: {t['muted']};")
        self.note.setStyleSheet(f"color: {t['muted']};")
        self.tree.setStyleSheet(
            "#bidPrepList { background: transparent; border: none; }"
            "#bidPrepList::item { border: none; }"
            "#bidPrepList QHeaderView::section { background: transparent; "
            f"color: {t['muted']}; border: none; border-bottom: 1px solid "
            f"{t['border']}; padding: 4px 8px; font-weight: 600; }}")
        if self.report is not None:
            self._heading()
        self.tree.viewport().update()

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

    def _item(self, parent, text, page=None, words="", kind="row",
              status=None, answer=""):
        it = QTreeWidgetItem(parent, [text, "" if page is None else
                                      str(page + 1), words])
        it.setData(0, PAGE, page)
        for c in range(3):
            it.setData(c, KIND, kind)
        if status:
            it.setData(0, STATUS, status)
        if answer:
            it.setData(0, ANSWER, answer)
        it.setToolTip(0, text)
        it.setToolTip(2, words)
        if kind in ("item", "next"):
            it.setFirstColumnSpanned(True)
            if kind == "item":
                it.setToolTip(0, " - ".join(x for x in (text, answer, words)
                                            if x))
        return it

    def _heading(self):
        """The counts, the banner and the addenda above the list."""
        r, t = self.report, theme.tokens()
        counts = {k: 0 for k in TONE}
        for it in r["items"]:
            counts[it["status"]] += 1
        self.counts = counts
        dot = "<span style='color:%s'>&#9679;</span>&nbsp;<b>%d</b> %s"
        bits = [dot % (t["ok"], counts[bidprep.FOUND], "found"),
                dot % (t["warn"], counts[bidprep.MENTIONED],
                       "only mentioned"),
                dot % (t["danger"], counts[bidprep.NOT_FOUND], "not found")]
        if counts[bidprep.NOT_READ]:
            bits.append(dot % (t["danger"], counts[bidprep.NOT_READ],
                               "not read"))
        self.stats.setText(
            "&nbsp;&nbsp;&nbsp;&nbsp;".join(bits) + "&nbsp;&nbsp;&nbsp;&nbsp;"
            f"<span style='color:{t['muted']}'>{r['pages']} page(s) read"
            "</span>")
        self.book.setText(self._project())
        said = []
        for msg, tone in ((r.get("error"), t["danger"]),
                          (r.get("warning"), t["warn"])):
            if not msg:
                continue
            first, _dot, rest = msg.partition(". ")
            said.append(f"<b style='color:{tone}'>{first}"
                        f"{'.' if rest else ''}</b>"
                        + (f"<br>{rest}" if rest else ""))
        self.head.setText("<br>".join(said))
        self.banner.setVisible(bool(said))
        self.b_ocr.setVisible(bool(r.get("no_text")))
        adds = [f"<b style='color:{t['warn']}'>{a['label']}</b> is in this "
                f"file ({bidprep.page_range(a['start'], a['end'])}): it can "
                "change anything below; lines read inside it say so."
                for a in r.get("addenda", [])]
        self.addenda.setText("<br>".join(adds))
        self.addenda.setVisible(bool(adds))

    def fill(self):
        r = self.report
        self.tree.clear()
        self._restyle()
        for it in r["items"]:
            note = it["summary"]
            if it["status"] == bidprep.FOUND and note.startswith("Found: "):
                note = note[7:8].upper() + note[8:]
            top = self._item(self.tree, it["label"], None, note, "item",
                             it["status"], it.get("headline") or "")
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
                # all there is for the item: its mentions shown, not folded
                lone = not it["sections"] and not it["values"]
                more = self._item(top, ("Mentioned on " if lone else
                                        "Also mentioned on ") +
                                  f"{it['mentions_total']} page(s)",
                                  kind="more")
                for m in it["mentions"]:
                    self._item(more, m["where"] or "Mentioned", m["page"],
                               m["quote"])
                more.setExpanded(lone and len(it["mentions"]) <= 8)
            for a in it.get("advice") or []:
                self._item(top, a["text"], a["page"], kind="next")
            top.setExpanded(True)
        t = r["toc"]
        if t["pages"]:
            ok = len(t["entries"]) - len(t["unlinked"])
            top = self._item(
                self.tree, "Table of contents", t["pages"][0],
                f"{ok} found in this file can be made clickable.", "item",
                None, f"{len(t['entries'])} section(s) listed on " +
                bidprep.page_range(t["pages"][0], t["pages"][-1]))
            if t["unlinked"]:
                un = self._item(top, f"{len(t['unlinked'])} listed but not "
                                     "found in this file (no link)",
                                kind="more")
                for e in t["unlinked"]:
                    self._item(un, f"{e['number']} {e['title']}", e["page"],
                               "Listed in the contents; no section page "
                               "found - another volume, or a scanned "
                               "heading.")
            top.setExpanded(True)
        else:
            self._item(self.tree, "Table of contents", None,
                       "No contents page listing section numbers was found.",
                       "item")
        self.b_toc.setEnabled(bool(t["entries"]) and
                              len(t["entries"]) > len(t["unlinked"]))
        self.b_untoc.setEnabled(bool(t["entries"]))
        self.tree.scheduleDelayedItemsLayout()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.tree.scheduleDelayedItemsLayout()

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
        self.note.setText(f"<b style='color:{theme.tokens()['ok']}'>"
                          + msg + "</b>")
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
