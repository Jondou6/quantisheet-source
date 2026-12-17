"""Ask the Project window (Nov 23, Jon: on the AI tab, the Review menu and
the Project Analysis tab). Type a question in plain words. The answer is
read straight out of the open PDF, the job's Project Center records and
the job folder, and shown first: the figure, the sentence it comes from
with the words marked, and the page (Dec 11, Jon: asked the contract
duration several ways and got six walls of text). Under it, the few
other places that match. When an AI is running it adds a written
summary; nothing here waits for it or needs it.

Dec 11 (the fix list for "it doesn't get you answers ... looks very
computer like"): it reads as a conversation - the question in a bubble,
then the answer on a card: the badge Bid Prep gives it, the answer in a
sentence, the words it was read from with the figure marked, and the
page as a chip (one click opens it). The other passages are behind
"Show sources". A panel at the side says what is being searched and
offers questions to try."""
import html
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTextBrowser, QVBoxLayout)

from . import askproject as ap
from . import settings
from .ai import review

TRY = ("contract time", "liquidated damages", "bid bond", "retainage",
       "when are bids due", "pre-bid meeting", "roofing warranty")


def _colors():
    from . import theme
    try:
        dark = theme.is_dark()
    except Exception:                                     # noqa: BLE001
        dark = False
    if dark:
        return {"muted": "#9fb0ad", "accent": "#5fd0c0", "card": "#1f2b2a",
                "line": "#35504c", "word": "#8fe3d6", "warn": "#f2c14e",
                "bad": "#ff8a80", "quote": "#d7e2e0", "bubble": "#0e6a60",
                "on_bubble": "#ffffff", "chip": "#173430",
                "ok": "#3fb27f"}
    return {"muted": "#5d6d69", "accent": "#0e6a60", "card": "#f1f7f6",
            "line": "#c5d8d4", "word": "#0e6a60", "warn": "#8a5a00",
            "bad": "#b3261e", "quote": "#2c3b39", "bubble": "#0e6a60",
            "on_bubble": "#ffffff", "chip": "#d5ebe7", "ok": "#0d6b47"}


def marked(text, marks=(), value_mark=None, c=None):
    """The text as HTML with the question's words in bold and the figure
    that answers it on a yellow marker."""
    c = c or _colors()
    spans = [(s, e, "w") for s, e in marks or ()]
    if value_mark:
        vs, ve = value_mark
        spans = [(s, e, k) for s, e, k in spans if e <= vs or s >= ve]
        spans.append((vs, ve, "v"))
    out, at = [], 0
    for s, e, k in sorted(spans):
        if s < at:
            continue
        out.append(html.escape(text[at:s]))
        piece = html.escape(text[s:e])
        if k == "v":
            out.append("<span style='background-color:#ffe066;"
                       f"color:#1d2b29;font-weight:600'>&nbsp;{piece}&nbsp;"
                       "</span>")
        else:
            out.append(f"<span style='color:{c['word']};font-weight:600'>"
                       f"{piece}</span>")
        at = e
    out.append(html.escape(text[at:]))
    return "".join(out)


def short_where(where, ref, doc_name=""):
    """"Page 3" for the open PDF (its long name is said once, above)."""
    if ref and ref[0] == "page":
        return f"Page {ref[1] + 1}"
    return where


def ai_trouble(error):
    """Why there is no AI-written summary, and what to do about it, in
    words that don't make the answer above look broken."""
    name = review.ai_name(cap=True)
    tail = (" The answer above is read straight from the documents and "
            "doesn't need the AI.")
    low = (error or "").lower()
    if "reach the local ai" in low or "connection" in low or "refused" in low:
        if review.where() == "pc":
            return (f"{name} isn't running, so there is no AI-written "
                    "summary." + tail + " To get summaries too, start "
                    "the local AI runtime (Help > Help Center & Tutorials > Set up the "
                    "local AI), or pick another AI in Review > AI "
                    "Connection.")
        return (f"{name} can't be reached, so there is no AI-written "
                "summary." + tail + " Check Review > AI Connection.")
    return f"No AI-written summary: {(error or '')[:200]}" + tail


class AskDialog(QDialog):
    def __init__(self, win=None, doc=None, store=None):
        super().__init__(win)
        self.win = win
        self.doc = doc
        self.store = store
        self._chunks = None
        self._facts = None
        self.result = None
        self.folder = None
        self._folder_chunks = []
        self._folder_report = None
        self.spoken = ""
        self.setWindowTitle("Ask the Project")
        self.resize(940, 680)
        c = self._c = _colors()
        v = QVBoxLayout(self)
        v.setSpacing(8)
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
        self.intro.setStyleSheet(f"color:{c['muted']}")
        v.addWidget(self.intro)
        h = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("e.g. contract time, liquidated damages, "
                                  "What is the warranty on the roofing?")
        self.q.setMinimumHeight(34)
        self.q.setClearButtonEnabled(True)
        self.q.returnPressed.connect(lambda: self.ask())
        h.addWidget(self.q, 1)
        self.ask_btn = QPushButton("Ask")
        self.ask_btn.setMinimumHeight(34)
        self.ask_btn.setDefault(True)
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
        o = QHBoxLayout()
        self.use_ai = QCheckBox(f"Add a summary written by "
                                f"{review.ai_name()} (when it's running)")
        self.use_ai.setToolTip(
            "The answer is read from the documents with or without this. "
            "With an AI running, a short written summary is added under "
            "it.")
        self.use_ai.setChecked(True)
        o.addWidget(self.use_ai)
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
        # the answer on its own card, what was searched, then the other
        # places that match: one page that scrolls
        mid = QHBoxLayout()
        mid.setSpacing(12)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.setFrameShape(QFrame.NoFrame)
        self.view.anchorClicked.connect(
            lambda u: self.open_link(u.toString()))
        mid.addWidget(self.view, 1)
        # the side panel: what is being searched, and questions to try
        self.side = QTextBrowser()
        self.side.setOpenLinks(False)
        self.side.setFrameShape(QFrame.NoFrame)
        self.side.setFixedWidth(250)
        self.side.anchorClicked.connect(
            lambda u: self.open_link(u.toString()))
        mid.addWidget(self.side)
        v.addLayout(mid, 1)
        self.turns = []            # the conversation: one per question
        self._parts = {"answer": "", "ai": "", "scope": "", "sources": ""}
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._idle()

    # ---- what is searched ---------------------------------------------------

    def _doc_name(self):
        return os.path.basename(getattr(self.doc, "name", "") or "") \
            if self.doc is not None else ""

    def chunks(self):
        if self._chunks is None:
            self._chunks = ap.sources(self.doc, self.store, self._doc_name())
        return self._chunks + self._folder_chunks

    def facts(self):
        """The open book's bid facts (bidfacts.py, the ones Bid Prep
        shows), read once; {} with no PDF open."""
        if self._facts is None:
            self._facts = {}
            if self.doc is not None:
                from PySide6.QtWidgets import QApplication
                from PySide6.QtCore import Qt
                from . import bidprep
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    self._facts = (bidprep.read(self.doc).get("facts")
                                   or {}).get("facts") or {}
                except Exception:                         # noqa: BLE001
                    self._facts = {}
                finally:
                    QApplication.restoreOverrideCursor()
        return self._facts

    def facts_for(self, question):
        """The facts, only when the question is about one (reading them
        takes a moment on a big book)."""
        from . import bidfacts
        return self.facts() if bidfacts.for_questions(question) else None

    def searched(self):
        pages = None
        if self.doc is not None:
            try:
                pages = self.doc.page_count
            except Exception:                             # noqa: BLE001
                pages = None
        return ap.searched(self.chunks(), pages, self._doc_name(),
                           self._folder_report)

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
        self._folder_report = report
        settings.set("ask_folder", folder)
        self.folder_lbl.setText(f"<b>{os.path.basename(folder) or folder}"
                                f"</b>: {ap.folder_report_text(report)}")
        return report

    # ---- asking ---------------------------------------------------------------

    def ask(self, question=None, ask=None, wait=False):
        """Answer from the documents now; the AI's summary follows when
        it's done. `ask` and `wait` are for tests."""
        from . import bg
        question = (question if question is not None else self.q.text()) \
            .strip()
        if not question:
            return None
        self.q.setText(question)
        facts = self.facts_for(question)
        found = ap.answer(question, self.chunks(), use_ai=False,
                          facts=facts)
        self.turns.append({"q": question, "res": found, "ai": "",
                           "open": False})
        self._show(found)
        self.result = found
        if not found["hits"] or not self.use_ai.isChecked():
            self._speak(found)
            return found
        c = self._c
        self._ai(f"<span style='color:{c['muted']}'>Asking "
                 f"{html.escape(review.ai_name())} for a written "
                 "summary…</span>")
        self.ask_btn.setEnabled(False)

        def ok(res):
            self.ask_btn.setEnabled(True)
            self.result = res
            if self.turns:
                self.turns[-1]["res"] = res
            self._speak(res)
            if res["error"]:
                self._ai(f"<span style='color:{c['muted']}'>"
                         f"{html.escape(ai_trouble(res['error']))}</span>")
            elif res["answer"]:
                self._ai(f"<b>Summary written by "
                         f"{html.escape(review.ai_name())}</b> "
                         f"<span style='color:{c['muted']}'>(check it "
                         "against the sources)</span><br>"
                         + html.escape(res["answer"]))
            else:
                self._ai("")
            return res

        def bad(msg):
            self.ask_btn.setEnabled(True)
            self._ai(f"<span style='color:{c['muted']}'>"
                     f"{html.escape(ai_trouble(str(msg)))}</span>")
            return None

        work = (lambda: ap.answer(question, self.chunks(), ask=ask,
                                  facts=facts))
        if wait:
            try:
                return ok(work())
            except Exception as e:                        # noqa: BLE001
                return bad(str(e))
        bg.run(work, ok, bad, self)
        return found

    def _ai(self, text):
        self._parts["ai"] = text
        if self.turns:
            self.turns[-1]["ai"] = text
        self._render()

    def _render(self):
        """The conversation: each question in a bubble, then its answer
        on a card (tables: Qt's rich text has no boxes); the passages
        behind "Show sources". The newest is at the bottom."""
        c = self._c
        out = []
        last = len(self.turns) - 1
        for i, t in enumerate(self.turns):
            self._turn = i
            res = t["res"]
            ai = (f"<div style='margin-top:10px'>{t['ai']}</div>"
                  if t["ai"] else "")
            n = len(res.get("hits") or [])
            src = ""
            if n:
                src = (f"<p style='margin:6px 0 0 0'><a href='{i}~s:0' "
                       f"style='color:{c['accent']};text-decoration:none;"
                       "font-weight:600'>"
                       + ("Hide sources" if t["open"] else
                          f"Show sources ({n})") + "</a></p>"
                       + (self.sources_html(res) if t["open"] else ""))
            out.append(
                "<table width='100%' cellspacing='0' cellpadding='0'><tr>"
                "<td width='22%'></td><td align='right'>"
                "<table cellspacing='0' cellpadding='0'><tr>"
                f"<td bgcolor='{c['bubble']}' style='padding:8px 14px;"
                f"color:{c['on_bubble']};font-weight:600'>"
                f"{html.escape(t['q'])}</td></tr></table></td></tr></table>"
                "<table width='100%' cellspacing='0' cellpadding='0' "
                "style='margin-top:8px'><tr>"
                f"<td width='5' bgcolor='{c['accent']}'></td>"
                f"<td bgcolor='{c['card']}' style='padding:12px 16px'>"
                f"{self.answer_html(res)}{ai}</td></tr></table>{src}"
                + ("<p style='margin:14px 0'></p>" if i < last else ""))
        self._turn = last
        self.view.setHtml("".join(out))
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum() if last > 0 else 0)
        self._side()

    def _side(self):
        """What is being searched, and questions to try."""
        c = self._c
        s = self.searched()
        head = (f"<p style='color:{c['muted']};font-size:11px;"
                "font-weight:600;margin-bottom:2px'>%s</p>")
        tries = "".join(
            f"<p style='margin:3px 0'><a href='q:{html.escape(t)}' "
            f"style='color:{c['accent']};text-decoration:none'>"
            f"{html.escape(t[:1].upper() + t[1:])}</a></p>" for t in TRY)
        self.side.setHtml(
            head % "WHAT'S SEARCHED"
            + f"<p style='margin-top:0'>{html.escape(s['text'])}</p>"
            + (f"<p style='color:{c['warn']};font-weight:600'>"
               f"{html.escape(s['warn'])}</p>" if s["warn"] else "")
            + head % "TRY ASKING" + tries
            + f"<p style='color:{c['muted']};margin-top:10px'>Every answer "
            "is words found on a page. Click a page to open it.</p>")

    def text(self):
        """Everything shown, as plain text (for tests and copying)."""
        return self.view.toPlainText() + "\n" + self.side.toPlainText()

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

    # ---- showing ---------------------------------------------------------------

    def _idle(self):
        """Before the first question: what it does; the questions to
        try are in the side panel."""
        c = self._c
        self.view.setHtml(
            f"<p style='font-size:15px;font-weight:600'>Ask a bid-day "
            "question, in your own words.</p>"
            f"<p style='color:{c['muted']}'>You get the answer with the "
            "sentence it comes from and its page. If the form leaves a "
            "blank for the bidder, or the documents don't say, it tells "
            "you that instead of guessing.</p>")
        self._side()

    def answer_html(self, res):
        """The answer card's words for a result."""
        c, d = self._c, res.get("direct")
        if not d:
            return (f"<b>{html.escape(res.get('answer') or ap.NOT_FOUND)}"
                    "</b><br><span style='color:" + c["muted"] + "'>Try "
                    "other words for it, or add the job's folder so the "
                    "rest of the documents are searched.</span>")

        def quote(x, link):
            if not x["quote"]:
                return ""
            where = html.escape(short_where(x["where"], x["ref"]))
            link = f"{self._turn}~{link}"
            # the page as a chip: one click opens it
            return (f"<div style='margin-top:6px;color:{c['quote']}'>“"
                    + marked(x["quote"], x["marks"], x["value_mark"], c)
                    + f"”</div><div style='margin-top:6px'><a href='{link}'"
                    f" style='background-color:{c['chip']};color:"
                    f"{c['accent']};font-weight:600;text-decoration:none'>"
                    f"&nbsp;&nbsp;{where}&nbsp;&nbsp;</a></div>")
        label = (f"<div style='color:{c['muted']};font-size:11px;"
                 f"font-weight:600'>{html.escape(d['label'].upper())}</div>"
                 if d["label"] else "")
        if d["kind"] == "closest":
            return (f"<div style='color:{c['muted']};font-size:11px;"
                    "font-weight:600'>CLOSEST MATCH</div>"
                    + quote(d, "d:0")
                    + f"<div style='margin-top:6px;color:{c['muted']}'>"
                    "This is the sentence that matches your words best - "
                    "read it to check it answers the question.</div>")
        color = {"value": c["accent"], "blank": c["warn"],
                 "check": c["warn"],
                 "missing": c["muted"] if d.get("fact") else c["bad"]}[
                     d["kind"]]
        head = d["headline"][:1].upper() + d["headline"][1:]
        if d.get("badge"):
            # the same badge Bid Prep puts on this item
            label = (f"<div style='color:{c['muted']};font-size:11px;"
                     f"font-weight:600'>{html.escape(d['label'].upper())}"
                     f" &nbsp;<span style='color:{color}'>"
                     f"{html.escape(d['badge'].upper())}</span></div>")
        detail = d["detail"]
        if d.get("badge") and detail and head.lower() == d["badge"].lower():
            # "Not in this book" is on the badge: lead with where to look
            head, detail = detail, ""
        out = (label + f"<div style='font-size:19px;font-weight:600;"
               f"color:{color}'>{html.escape(head)}</div>")
        if detail:
            out += (f"<div style='margin-top:4px'>"
                    f"{html.escape(self._short_detail(d))}</div>")
        out += quote(d, "d:0")
        for i, m in enumerate(d["more"]):
            if m.get("fact") and m["kind"] != "also":
                out += (f"<div style='margin-top:10px'><b>"
                        f"{html.escape(m['value'])}</b> &nbsp;<span style="
                        f"'color:{c['muted']};font-size:11px;font-weight:"
                        f"600'>{html.escape(m['badge'].upper())}</span>"
                        "</div>" + quote(m, f"m:{i}"))
                continue
            what = ("a blank to fill in" if m["kind"] == "blank"
                    else m["value"] + (f" ({m['what']})" if m.get("what")
                                       else ""))
            out += (f"<div style='margin-top:8px'><b>Also: "
                    f"{html.escape(what)}</b></div>" + quote(m, f"m:{i}"))
        return out

    def _short_detail(self, d):
        """The detail with the open PDF's long name as "Page 3"."""
        if d.get("ref") and d["ref"][0] == "page" and d["where"]:
            return d["detail"].replace(d["where"],
                                       short_where(d["where"], d["ref"]))
        return d["detail"]

    def sources_html(self, res):
        c, hits = self._c, res["hits"]
        if not hits:
            return ""
        d = res.get("direct")
        title = ("Where else it comes up" if d and d["kind"] in
                 ("value", "blank") else "Best matches")
        shown = ([d] + list(d.get("more") or [])) if d else []
        turn = getattr(self, "_turn", 0)
        rows = [f"<p style='color:{c['muted']};font-size:11px;"
                f"font-weight:600'>{title.upper()} &nbsp;"
                "<span style='font-weight:400'>- click a page to go there"
                "</span></p>",
                "<table cellspacing='0' cellpadding='6' width='100%'>"]
        for i, h in enumerate(hits):
            if any(x.get("ref") == h["ref"] and x["quote"] and (
                    x["quote"] == h["quote"] or x["quote"].strip("… ")
                    in h["text"]) for x in shown):
                continue                    # already quoted in the answer
            where = html.escape(short_where(h["where"], h["ref"]))
            rows.append(
                f"<tr><td width='110' valign='top'><a href='{turn}~h:{i}' "
                f"style='color:{c['accent']};font-weight:600;"
                f"text-decoration:none'>{where} ›</a></td>"
                f"<td valign='top' style='color:{c['quote']};"
                f"border-bottom:1px solid {c['line']}'>"
                + marked(h["quote"], h["marks"], None, c) + "</td></tr>")
        rows.append("</table>")
        return "".join(rows) if len(rows) > 3 else ""

    def _show(self, res):
        if self.turns:
            self.turns[-1]["res"] = res
        else:
            self.turns.append({"q": self.q.text(), "res": res, "ai": "",
                               "open": False})
        self._parts = {"answer": "", "ai": "", "scope": "", "sources": ""}
        self._render()

    # ---- going to a page -----------------------------------------------------------

    def open_link(self, link):
        """q:<question> asks it; d:0 the answer's page; m:<n> another
        figure's page; h:<n> a passage's page."""
        link = str(link)
        res = self.result or {}
        if "~" in link.split(":")[0]:
            # a link in an earlier answer goes by that answer
            turn, _, link = link.partition("~")
            try:
                res = self.turns[int(turn)]["res"]
            except (IndexError, ValueError):
                return None
            if link.startswith("s:"):
                t = self.turns[int(turn)]
                t["open"] = not t["open"]
                self._render()
                return t["open"]
            if link.startswith("h:"):
                hits = res.get("hits") or []
                try:
                    return self._go_ref(hits[int(link[2:])]["ref"])
                except (IndexError, ValueError):
                    return None
        kind, _, arg = link.partition(":")
        if kind == "q":
            return self.ask(arg)
        d = res.get("direct") or {}
        try:
            if kind == "d":
                return self._go_ref(d.get("ref"))
            if kind == "m":
                return self._go_ref(d["more"][int(arg)]["ref"])
            if kind == "h":
                return self.go(int(arg))
        except (IndexError, KeyError, ValueError):
            pass
        return None

    def go(self, row):
        hits = (self.result or {}).get("hits") or []
        if not (0 <= row < len(hits)):
            return None
        return self._go_ref(hits[row]["ref"])

    def _go_ref(self, ref):
        if not ref:
            return None
        kind, target = ref[:2]
        if kind == "file":
            path, page = target, ref[2]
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
            self.win._go_page(target)
            return target
        return None


def show(win=None, doc=None, store=None):
    dlg = AskDialog(win, doc, store)
    dlg.setAttribute(Qt.WA_DeleteOnClose)
    dlg.show()
    return dlg
