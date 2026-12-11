"""Bid Prep window (Project Analysis > Bid Prep; logic: bidprep.py and
bidfacts.py).

Reads the open spec book and shows what an estimator needs on bid day as
cards: each has its name, a badge (Answered / You fill in / Needs your
check / Not in this book), the answer in one line, the words it was read
from and the page as a chip - one click opens that page. Above the
cards: the job, a short summary in plain words and the count of each
badge. What isn't in the book folds into one line at the bottom with
where to look. Scanned pages that weren't read are said once, in a calm
note with the button that reads them. The contents pages can be made
clickable from here, and the packet PDF is made from here.

Dec 11 (Jon: "needs to look more modern ... more professional", "it also
doesnt get you answers"): the tree of sections and mentions became these
cards, and the answers come from bidfacts - the same ones Ask the
Project gives. The colours are the theme's own, so both themes read.
"""
import html
import os
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QProgressDialog, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from . import bidfacts, bidprep, theme

TWO_COLUMNS = 860                  # the cards go side by side from here
QUOTE_CHARS = 300
# badge -> the theme colour it is drawn in
TONE = {bidfacts.ANSWERED: "ok", bidfacts.BLANK: "accent_text",
        bidfacts.CHECK: "warn", bidfacts.MISSING: "muted"}
PURPLE = ("#5b45c9", "#b9abff")    # the scan note: light theme, dark theme


def mix(a, b, t):
    """Colour `a` laid over `b` at strength t (0-1)."""
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() * t + b.red() * (1 - t)),
                  round(a.green() * t + b.green() * (1 - t)),
                  round(a.blue() * t + b.blue() * (1 - t)))


def _lum(c):
    c = QColor(c)

    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + \
        0.0722 * ch(c.blue())


def contrast(a, b):
    """The WCAG contrast of two colours (1 to 21)."""
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def readable(fg, bg, text, want=4.6):
    """`fg` as it is when it reads on `bg`, else moved toward the
    theme's text colour until it does."""
    c = QColor(fg)
    for i in range(1, 11):
        if contrast(c, bg) >= want:
            break
        c = mix(text, fg, i / 10)
    return c


def purple():
    t = theme.tokens()
    return PURPLE[1] if QColor(t["window"]).lightness() < 128 else PURPLE[0]


def _clip(text, n=QUOTE_CHARS):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


class _Chip(QPushButton):
    """A page number that opens its page in one click."""

    def __init__(self, dlg, page):
        super().__init__(f"p. {page + 1}")
        self.page = page
        self.setObjectName("bpChip")
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoDefault(False)
        self.setToolTip(f"Open page {page + 1}")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.clicked.connect(lambda: dlg.go(page))


class _Card(QFrame):
    """One bid fact."""

    def __init__(self, dlg, card):
        super().__init__()
        self.card = card
        self.setObjectName("bpCard")
        self.setProperty("status", card["status"])
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 13, 16, 13)
        v.setSpacing(7)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.label = QLabel(card["label"].upper())
        self.label.setObjectName("bpLabel")
        top.addWidget(self.label)
        top.addStretch(1)
        self.badge = QLabel(card["badge"])
        self.badge.setObjectName("bpBadge")
        self.badge.setProperty("status", card["status"])
        top.addWidget(self.badge)
        v.addLayout(top)
        self.answer = QLabel(card["answer"])
        self.answer.setObjectName("bpAnswer")
        self.answer.setWordWrap(True)
        self.answer.setTextFormat(Qt.PlainText)
        self.answer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.answer)
        self.changed = None
        ch = card.get("changed")
        if ch:
            self.changed = QLabel(
                f"<b>Changed by {html.escape(ch['by'])}</b> &nbsp;was "
                f"<s>{html.escape(ch['was'])}</s>")
            self.changed.setObjectName("bpChanged")
            self.changed.setTextFormat(Qt.RichText)
            v.addWidget(self.changed)
        self.where = None
        if card["where"]:
            self.where = QLabel(card["where"])
            self.where.setObjectName("bpWhere")
            self.where.setWordWrap(True)
            v.addWidget(self.where)
        self.rows = []
        for r in card["rows"]:
            line = QHBoxLayout()
            line.setSpacing(8)
            t = QLabel(_clip(r["text"], 150))
            t.setObjectName("bpRow")
            t.setWordWrap(True)
            line.addWidget(t, 1)
            line.addWidget(_Chip(dlg, r["page"]), 0, Qt.AlignTop)
            v.addLayout(line)
            self.rows.append(t)
        self.quote = None
        if card["quote"] and not card["rows"]:
            self.quote = QLabel("“" + _clip(card["quote"]) + "”")
            self.quote.setObjectName("bpQuote")
            self.quote.setWordWrap(True)
            self.quote.setTextFormat(Qt.PlainText)
            self.quote.setToolTip(card["quote"])
            v.addWidget(self.quote)
        self.chips = []
        foot = QHBoxLayout()
        foot.setSpacing(6)
        for p in card["pages"]:
            c = _Chip(dlg, p)
            self.chips.append(c)
            foot.addWidget(c)
        self.more = None
        self.also = None
        if card["also"]:
            n = len(card["also"])
            self.more = QPushButton()
            self.more.setObjectName("bpLink")
            self.more.setCursor(Qt.PointingHandCursor)
            self.more.setAutoDefault(False)
            self.more.setFlat(True)
            self.more.clicked.connect(lambda: self.show_also())
            foot.addStretch(1)
            foot.addWidget(self.more)
            self.also = QWidget()
            al = QVBoxLayout(self.also)
            al.setContentsMargins(0, 2, 0, 0)
            al.setSpacing(5)
            for a in card["also"]:
                line = QHBoxLayout()
                line.setSpacing(8)
                line.addWidget(_Chip(dlg, a["page"]), 0, Qt.AlignTop)
                t = QLabel(_clip(a["text"], 170) or "Mentioned")
                t.setObjectName("bpAlso")
                t.setWordWrap(True)
                line.addWidget(t, 1)
                al.addLayout(line)
            self.also.setVisible(False)
            self._n_also = n
            self._also_text()
        else:
            foot.addStretch(1)
        if card["pages"] or card["also"]:
            v.addLayout(foot)
        if self.also is not None:
            v.addWidget(self.also)

    def _also_text(self):
        open_ = self.also.isVisibleTo(self) or self._open
        self.more.setText(("Hide where else it's mentioned" if open_ else
                           f"Show where else it's mentioned "
                           f"({self._n_also})"))

    _open = False

    def show_also(self, on=None):
        """Open or fold "where else it's mentioned" (folded at first)."""
        self._open = (not self._open) if on is None else bool(on)
        self.also.setVisible(self._open)
        self._also_text()
        return self._open

    def text(self):
        return "\n".join(w.text() for w in self.findChildren(QLabel))


class BidPrepDialog(QDialog):
    def __init__(self, window, report=None):
        super().__init__(window)
        self.win = window
        self.view = window._view
        self.report = report
        self.cards = {}
        self.counts = {}
        self._made = []
        self.setWindowTitle("Bid Prep")
        self.resize(1120, 780)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)
        # ---- the heading: the job, the summary, the count of each badge --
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
        self.people = QLabel("")
        self.people.setTextFormat(Qt.PlainText)
        self.people.setWordWrap(True)
        lay.addWidget(self.people)
        self.summary = QLabel("")
        self.summary.setObjectName("bpSummary")
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.summary)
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
        # ---- the cards ----------------------------------------------------------
        self.scroll = QScrollArea()
        self.scroll.setObjectName("bidPrepCards")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body.setObjectName("bidPrepBody")
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(0, 0, 6, 0)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(12)
        self.scroll.setWidget(self.body)
        lay.addWidget(self.scroll, 1)
        self.note = QLabel("Click a page number to open that page. Every "
                           "answer is words found on a page: check it in "
                           "the book.")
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
                             "Copy the answers, to paste into an email")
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

    # ---- the look -----------------------------------------------------------
    def colours(self):
        """The colours in use, by name (the tests check they read)."""
        t = theme.tokens()
        card = QColor(t["surface"])
        out = {"card": card, "window": QColor(t["window"]),
               "text": QColor(t["text"]),
               "muted": readable(t["muted"], card, t["text"]),
               "accent": readable(t["accent_text"], card, t["text"]),
               "purple": QColor(purple())}
        out["note_bg"] = mix(out["purple"], t["window"], 0.12)
        out["note_fg"] = readable(out["purple"], out["note_bg"], t["text"])
        for status, tone in TONE.items():
            bg = mix(t[tone], card, 0.14)
            out["badge_bg_" + status] = bg
            out["badge_fg_" + status] = readable(t[tone], bg, t["text"])
            out["answer_" + status] = QColor(t["text"])
        out["answer_" + bidfacts.MISSING] = out["muted"]
        return out

    def _restyle(self, *_):
        t, c = theme.tokens(), self.colours()
        r = self.report or {}
        err = bool(r.get("error"))
        tone = QColor(t["danger"]) if err else c["purple"]
        self.banner.setStyleSheet(
            "#bidPrepBanner { background: %s; border: 1px solid %s; "
            "border-radius: 8px; }" % (mix(tone, t["window"], 0.12).name(),
                                       mix(tone, t["window"], 0.38).name()))
        self.book.setStyleSheet(f"color: {c['muted'].name()};")
        self.people.setStyleSheet(f"color: {c['muted'].name()};")
        self.note.setStyleSheet(f"color: {c['muted'].name()};")
        css = [
            "#bidPrepCards, #bidPrepBody { background: transparent; }",
            f"#bpCard, #bpFold {{ background: {c['card'].name()}; border: "
            f"1px solid {t['border']}; border-radius: 10px; }}",
            f"#bpLabel {{ color: {c['muted'].name()}; font-weight: 700; "
            "font-size: 11px; letter-spacing: 1px; }",
            "#bpBadge { border-radius: 9px; padding: 2px 10px; font-weight: "
            "700; font-size: 11px; }",
            "#bpAnswer { font-size: 17px; font-weight: 600; }",
            f"#bpWhere, #bpAlso, #bpFoldText {{ color: {c['muted'].name()}; "
            "}",
            f"#bpChanged {{ color: {c['badge_fg_' + bidfacts.CHECK].name()}"
            "; }",
            f"#bpRow {{ color: {t['text']}; }}",
            f"#bpQuote {{ color: {c['muted'].name()}; border: none; "
            f"border-left: 3px solid {t['border2']}; padding-left: 10px; "
            "margin-left: 1px; }",
            f"#bpChip {{ background: {t['accent_soft']}; color: "
            f"{readable(t['accent_text'], t['accent_soft'], t['text']).name()}"
            f"; border: 1px solid {mix(t['accent_text'], t['surface'], 0.35).name()}"
            "; border-radius: 11px; padding: 3px 11px; font-weight: 600; "
            "min-height: 18px; }",
            f"#bpChip:hover {{ background: {t['accent']}; color: "
            f"{t['on_accent']}; }}",
            f"#bpLink {{ color: {c['accent'].name()}; border: none; "
            "background: transparent; text-align: right; padding: 2px 0; }",
            "#bpLink:hover { text-decoration: underline; }",
            f"#bpSummary {{ font-size: 14px; color: {t['text']}; }}",
        ]
        for status in TONE:
            css.append(
                f"#bpBadge[status=\"{status}\"] {{ background: "
                f"{c['badge_bg_' + status].name()}; color: "
                f"{c['badge_fg_' + status].name()}; }}")
            css.append(f"#bpCard[status=\"{status}\"] #bpAnswer {{ color: "
                       f"{c['answer_' + status].name()}; }}")
        self.scroll.setStyleSheet("\n".join(css))
        if self.report is not None:
            self._heading()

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

    def facts(self):
        return (self.report or {}).get("facts") or {
            "cards": [], "counts": {s: 0 for s in bidfacts.BADGE},
            "summary": "", "people": {}}

    def _heading(self):
        """The job, the summary, the counts, the scan note and the
        addenda above the cards."""
        r, t, c = self.report, theme.tokens(), self.colours()
        fx = self.facts()
        self.counts = dict(fx["counts"])
        dot = "<span style='color:%s'>&#9679;</span>&nbsp;<b>%d</b> %s"
        words = {bidfacts.ANSWERED: "answered", bidfacts.BLANK: "you fill in",
                 bidfacts.CHECK: "need your check",
                 bidfacts.MISSING: "not in this book"}
        bits = [dot % (c["badge_fg_" + s].name(), self.counts.get(s, 0),
                       words[s]) for s in bidfacts.BADGE
                if self.counts.get(s, 0) or s == bidfacts.ANSWERED]
        self.stats.setText(
            "&nbsp;&nbsp;&nbsp;&nbsp;".join(bits) + "&nbsp;&nbsp;&nbsp;&nbsp;"
            f"<span style='color:{c['muted'].name()}'>{r['pages']} page(s) "
            "read</span>")
        self.book.setText(self._project())
        who = fx.get("people") or {}
        said = [f"{k.capitalize()}: {who[k]}"
                for k in ("project", "owner", "architect", "engineer")
                if who.get(k)]
        self.people.setText("   ·   ".join(said))
        self.people.setVisible(bool(said))
        self.summary.setText(fx.get("summary") or "")
        self.summary.setVisible(bool(fx.get("summary")))
        said = []
        for msg, tone in ((r.get("error"), QColor(t["danger"])),
                          (r.get("warning"), c["note_fg"])):
            if not msg:
                continue
            first, _dot, rest = msg.partition(". ")
            said.append(f"<b style='color:{tone.name()}'>"
                        f"{html.escape(first)}{'.' if rest else ''}</b>"
                        + (f"<br>{html.escape(rest)}" if rest else ""))
        self.head.setText("<br>".join(said))
        self.banner.setVisible(bool(said))
        self.b_ocr.setVisible(bool(r.get("no_text")))
        adds = [f"<b style='color:{c['badge_fg_' + bidfacts.CHECK].name()}'>"
                f"{html.escape(a['label'])}</b> is in this file ("
                f"{bidprep.page_range(a['start'], a['end'])}): an answer it "
                "changes says so on its card."
                for a in r.get("addenda", [])]
        self.addenda.setText("<br>".join(adds))
        self.addenda.setVisible(bool(adds))

    def fill(self):
        """The cards, in order; what isn't in the book folded into one
        line under them; then the contents."""
        for w in self._made:
            self.grid.removeWidget(w)
            w.setParent(None)
            w.deleteLater()
        self._made, self.cards = [], {}
        self._restyle()
        fx = self.facts()
        shown = [c for c in fx["cards"] if c["status"] != bidfacts.MISSING]
        gone = [c for c in fx["cards"] if c["status"] == bidfacts.MISSING]
        for c in shown:
            w = _Card(self, c)
            self.cards[c["key"]] = w
            self._made.append(w)
        self.fold = self._fold(gone)
        self.contents = self._contents()
        self._place()
        t = self.report["toc"]
        self.b_toc.setEnabled(bool(t["entries"]) and
                              len(t["entries"]) > len(t["unlinked"]))
        self.b_untoc.setEnabled(bool(t["entries"]))

    def _box(self, title, line, more=()):
        """A wide card of one line with a link that opens the rest."""
        box = QFrame()
        box.setObjectName("bpFold")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 11, 16, 11)
        v.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(10)
        lab = QLabel(title.upper())
        lab.setObjectName("bpLabel")
        top.addWidget(lab)
        text = QLabel(line)
        text.setObjectName("bpFoldText")
        text.setWordWrap(True)
        top.addWidget(text, 1)
        v.addLayout(top)
        box.line = text
        box.more = None
        box.rest = None
        if more:
            link = QPushButton()
            link.setObjectName("bpLink")
            link.setFlat(True)
            link.setAutoDefault(False)
            link.setCursor(Qt.PointingHandCursor)
            top.addWidget(link, 0, Qt.AlignTop)
            rest = QWidget()
            rl = QVBoxLayout(rest)
            rl.setContentsMargins(0, 2, 0, 0)
            rl.setSpacing(5)
            for page, words in more:
                ln = QHBoxLayout()
                ln.setSpacing(8)
                if page is not None:
                    ln.addWidget(_Chip(self, page), 0, Qt.AlignTop)
                w = QLabel(words)
                w.setObjectName("bpAlso")
                w.setWordWrap(True)
                w.setTextFormat(Qt.RichText)
                ln.addWidget(w, 1)
                rl.addLayout(ln)
            rest.setVisible(False)
            v.addWidget(rest)
            names = more.name if hasattr(more, "name") else "Show"

            def flip(on=None):
                box.open = (not box.open) if on is None else bool(on)
                rest.setVisible(box.open)
                link.setText("Hide" if box.open else names)
                return box.open
            box.open = False
            box.flip = flip
            link.clicked.connect(lambda: flip())
            link.setText(names)
            box.more, box.rest = link, rest
        self._made.append(box)
        return box

    def _fold(self, gone):
        if not gone:
            return None

        class Rows(list):
            name = "Show where to look"
        rows = Rows((None, f"<b>{html.escape(c['label'])}</b>: "
                     f"{html.escape(c['where'])}") for c in gone)
        return self._box(f"Not in this book ({len(gone)})",
                         "  ·  ".join(c["label"] for c in gone), rows)

    def _contents(self):
        t = self.report["toc"]
        if not t["pages"]:
            return None
        ok = len(t["entries"]) - len(t["unlinked"])
        scanned = [e for e in t["entries"] if e.get("how") == "scanned"]
        line = (f"{len(t['entries'])} section(s) listed on "
                + bidprep.page_range(t["pages"][0], t["pages"][-1]) +
                f". {ok} can be made clickable")
        if scanned:
            line += (f" ({len(scanned)} of them in the scanned pages)")
        line += "."

        class Rows(list):
            name = f"Show the {len(t['unlinked'])} not in this file"
        rows = Rows()
        for e in t["unlinked"]:
            why = ("in the scanned pages "
                   + bidprep.page_range(*e["scan"]).replace("pages ", "")
                   if e.get("scan") else
                   "listed in the contents, but not in this file "
                   "(another volume)")
            rows.append((e["page"], f"<b>{html.escape(e['number'])} "
                         f"{html.escape(e['title'])}</b>: {why}"))
        if t["unlinked"]:
            line += f" {len(t['unlinked'])} listed are not in this file."
        return self._box("Table of contents", line, rows)

    def _place(self):
        """One column, or two from TWO_COLUMNS wide: the cards in
        reading order, each put in the shorter column so no gaps open
        between them; the wide ones under them."""
        if not hasattr(self, "cols"):
            self.cols = []
            for i in range(2):
                w = QWidget()
                v = QVBoxLayout(w)
                v.setContentsMargins(0, 0, 0, 0)
                v.setSpacing(12)
                self.cols.append(w)
                self.grid.addWidget(w, 0, i, Qt.AlignTop)
        two = self._two()
        self.columns = 2 if two else 1
        for w in self.cols:
            lay = w.layout()
            while lay.count():
                lay.takeAt(0)
        self.cols[1].setVisible(two)
        width = max(300, (self.width() - 70) // self.columns - 12)
        tall = [0, 0]
        for w in self.cards.values():
            i = 0 if not two or tall[0] <= tall[1] else 1
            self.cols[i].layout().addWidget(w)
            h = w.heightForWidth(width)
            tall[i] += (h if h > 0 else w.sizeHint().height()) + 12
        row = 1
        for w in (self.fold, self.contents):
            if w is not None:
                self.grid.addWidget(w, row, 0, 1, 2)
                row += 1
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1 if two else 0)
        for r in range(row):
            self.grid.setRowStretch(r, 0)
        self.grid.setRowStretch(row, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.report is not None and self._made:
            if (2 if self._two() else 1) != getattr(self, "columns", 0):
                self._place()

    def _two(self):
        return self.width() - 60 >= TWO_COLUMNS

    def text(self):
        """Everything shown, as plain text (for tests)."""
        out = [self.summary.text()]
        for w in list(self.cards.values()) + [x for x in (
                self.fold, self.contents) if x is not None]:
            out.append("\n".join(lab.text() for lab in
                                 w.findChildren(QLabel)))
        return "\n".join(out)

    def go(self, page):
        if page is None:
            return None
        self.win._go_page(int(page))
        return page

    # ---- the contents ---------------------------------------------------------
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
