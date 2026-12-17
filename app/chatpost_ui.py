"""Project > Team Chat: the channels (team chat
incoming webhooks), which updates each one gets, Who's Who for mentions,
the workflow steps, and what was sent. Project > Post an Update to Team
Chat types a note, a question or a field report about the open sheet.

The posting itself, the cards and the workflow steps are in chatpost.py.
start(win) keeps a timer in the main window: it sends what waited in the
outbox and posts the morning summary (Monday to Friday, at the time set
here) while QuantiSheet is open.
"""
import logging
import os
import threading

from PySide6.QtCore import QObject, Qt, QTime, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QDialog, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QSplitter, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTimeEdit,
                               QVBoxLayout, QWidget)

from . import chatpost, policy

log = logging.getLogger(__name__)
TITLE = "Team Chat"
HOWTO = (
    "<b>Chat A:</b> add the <i>Incoming WebHooks</i> app to the workspace "
    "(or your own Chat A app's Incoming Webhooks), pick the job's channel "
    "and copy the Webhook URL.<br>"
    "<b>Chat B:</b> in the channel, <i>... &gt; Workflows &gt; Post "
    "to a channel when a webhook request is received</i>, then copy the "
    "address it gives.<br>"
    "<b>Chat C:</b> in the space, <i>Apps &amp; integrations &gt; "
    "Webhooks &gt; Add webhook</i>, then copy its URL.<br>"
    "Nothing is sent until a channel is added. The address is kept "
    "encrypted on this computer.")
MENTIONS = ["", "@here", "@channel"]


def _blocked(parent):
    if policy.allowed("teamchat"):
        return False
    QMessageBox.information(parent, TITLE, "Team Chat is turned off by "
                            "your IT department (policy DisableTeamChat).")
    return True


class _Bridge(QObject):
    done = Signal(object)


class TeamChatDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.resize(980, 680)
        self._cur = None
        self.bridge = _Bridge()
        self.bridge.done.connect(self._sent)
        v = QVBoxLayout(self)
        top = QLabel(
            "Post job updates to the job's team chat channel (Chat A, "
            "Chat B or Chat C): new and answered RFIs, submittals, punch items, "
            "daily logs, change events, bid results, addenda and a morning "
            "summary, each with buttons that open the item in QuantiSheet. "
            "Posts go straight from this computer to the channel.")
        top.setWordWrap(True)
        v.addWidget(top)
        self.tabs = QTabWidget()
        v.addWidget(self.tabs, 1)
        self.tabs.addTab(self._channels_tab(), "Channels")
        self.tabs.addTab(self._people_tab(), "Who's Who")
        self.tabs.addTab(self._flows_tab(), "Workflow")
        self.tabs.addTab(self._sent_tab(), "Sent")
        row = QHBoxLayout()
        self.status = QLabel("")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        b = QPushButton("Close")
        b.clicked.connect(self.accept)
        row.addWidget(b)
        v.addLayout(row)
        self.refresh()

    # ---- channels ---------------------------------------------------------
    def _channels_tab(self):
        w = QWidget()
        h = QHBoxLayout(w)
        sp = QSplitter()
        h.addWidget(sp)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setSpacing(3)
        self.list.currentRowChanged.connect(self._pick)
        lv.addWidget(self.list, 1)
        b = QPushButton("Add Channel")
        b.clicked.connect(lambda: self.new_channel())
        lv.addWidget(b)
        sp.addWidget(left)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        f = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. #job-104-riverbend")
        self.url = QLineEdit()
        self.url.setEchoMode(QLineEdit.Password)
        self.url.setPlaceholderText("Paste the channel's incoming webhook "
                                    "address")
        self.url.textChanged.connect(self._url_changed)
        self.kind = QLabel("")
        self.jobs = QLineEdit()
        self.jobs.setPlaceholderText("Every job (or type job names, comma "
                                     "between)")
        self.mention = QComboBox()
        self.mention.setEditable(True)
        self.mention.addItems(MENTIONS)
        self.mention.setToolTip("Who to notify on every post: @here, "
                                "@channel, a Chat A group ID (S...) or "
                                "nobody")
        self.ball = QCheckBox("Mention whoever has the ball (from Who's Who)")
        f.addRow("Channel", self.name)
        f.addRow("Webhook", self.url)
        f.addRow("", self.kind)
        f.addRow("Jobs", self.jobs)
        f.addRow("Also mention", self.mention)
        f.addRow("", self.ball)
        rv.addLayout(f)
        g = QGroupBox("Post these updates")
        gl = QGridLayout(g)
        self.ev = {}
        for i, (k, (lab, grp)) in enumerate(chatpost.EVENTS.items()):
            cb = QCheckBox(lab)
            cb.setToolTip(grp)
            self.ev[k] = cb
            gl.addWidget(cb, i // 2, i % 2)
        rv.addWidget(g)
        row = QHBoxLayout()
        self.b_save = QPushButton("Save")
        self.b_save.clicked.connect(lambda: self.save_channel())
        self.b_test = QPushButton("Send Test")
        self.b_test.clicked.connect(lambda: self.send_test())
        self.b_del = QPushButton("Remove")
        self.b_del.clicked.connect(lambda: self.remove_channel())
        for b in (self.b_save, self.b_test, self.b_del):
            row.addWidget(b)
        row.addStretch()
        rv.addLayout(row)
        how = QLabel(HOWTO)
        how.setWordWrap(True)
        how.setTextFormat(Qt.RichText)
        how.setStyleSheet("color: palette(placeholder-text)")
        rv.addWidget(how)
        rv.addStretch()
        sp.addWidget(right)
        sp.setSizes([260, 700])
        return w

    def _url_changed(self, t):
        k = chatpost.kind_of(t)
        if k:
            self.kind.setText(chatpost.KINDS[k])
        elif t.strip():
            self.kind.setText(chatpost.why_not(t))
        else:
            self.kind.setText("" if self._cur else
                              "Paste the address to add the channel.")
        self.kind.setWordWrap(True)

    def refresh(self, select=None):
        c = chatpost.config()
        self.list.blockSignals(True)
        self.list.clear()
        for ch in c["channels"]:
            it = QListWidgetItem(f"{ch['name']}\n"
                                 f"{chatpost.KINDS.get(ch['kind'], '')}"
                                 f" · {', '.join(ch.get('jobs') or []) or 'every job'}")
            it.setData(Qt.UserRole, ch["id"])
            self.list.addItem(it)
        self.list.blockSignals(False)
        ids = [ch["id"] for ch in c["channels"]]
        if select in ids:
            self.list.setCurrentRow(ids.index(select))
        elif ids:
            self.list.setCurrentRow(0)
        else:
            self.new_channel()
        self._fill_people(c)
        self._fill_flows(c)
        self._fill_sent(c)

    def _pick(self, row):
        c = chatpost.config()
        if row < 0 or row >= len(c["channels"]):
            return
        ch = c["channels"][row]
        self._cur = ch["id"]
        self.name.setText(ch.get("name", ""))
        self.url.clear()
        self.url.setPlaceholderText("Saved (paste a new address to change "
                                    "it)")
        self.kind.setText(chatpost.KINDS.get(ch.get("kind"), ""))
        self.jobs.setText(", ".join(ch.get("jobs") or []))
        self.mention.setCurrentText(ch.get("mention", ""))
        self.ball.setChecked(ch.get("ball", True))
        for k, cb in self.ev.items():
            cb.setChecked(k in (ch.get("events") or []))
        self.b_test.setEnabled(True)
        self.b_del.setEnabled(True)

    def new_channel(self):
        self._cur = None
        self.list.clearSelection()
        self.name.clear()
        self.url.clear()
        self.url.setPlaceholderText("Paste the channel's incoming webhook "
                                    "address")
        self.kind.setText("Paste the address to add the channel.")
        self.jobs.clear()
        self.mention.setCurrentText("")
        self.ball.setChecked(True)
        for k, cb in self.ev.items():
            cb.setChecked(k in chatpost.DEFAULT_EVENTS)
        self.b_test.setEnabled(False)
        self.b_del.setEnabled(False)
        self.name.setFocus()

    def _values(self):
        return dict(name=self.name.text().strip(),
                    events=[k for k, cb in self.ev.items() if cb.isChecked()],
                    jobs=[j.strip() for j in self.jobs.text().split(",")
                          if j.strip()],
                    mention=self.mention.currentText().strip(),
                    ball=self.ball.isChecked())

    def save_channel(self, url=None):
        if _blocked(self):
            return None
        url = self.url.text().strip() if url is None else url
        vals = self._values()
        try:
            if self._cur is None:
                ch = chatpost.add_channel(vals.pop("name"), url, **vals)
                self.say(f"Added {ch['name']} ({chatpost.KINDS[ch['kind']]})."
                         " Send Test checks it.")
            else:
                ch = chatpost.update_channel(self._cur, url=url or None,
                                             **vals)
                self.say(f"Saved {ch['name']}.")
        except chatpost.ChatError as e:
            self.say(str(e), warn=True)
            return None
        self.refresh(select=ch["id"])
        return ch

    def send_test(self, wait=False):
        if self._cur is None or _blocked(self):
            return None
        ch = next((x for x in chatpost.config()["channels"]
                   if x["id"] == self._cur), None)
        if ch is None:
            return None
        self.say(f"Sending a test to {ch['name']}…")

        def work():
            try:
                got = chatpost.post(ch, chatpost.test_card(ch), wait=True)
                if got.get("failed"):
                    res = "!" + "; ".join(got["failed"][:2])
                elif got.get("waiting"):
                    res = ("!No connection now: the test waits and goes "
                           "when the connection is back.")
                else:
                    res = f"Test sent to {ch['name']}: look in the channel."
            except Exception as e:                        # noqa: BLE001
                res = "!" + str(e)
            self.bridge.done.emit(res)
        if wait:
            work()
            return True
        threading.Thread(target=work, daemon=True).start()
        return True

    def _sent(self, res):
        try:
            if res.startswith("!"):
                self.say(res[1:], warn=True)
            else:
                self.say(res)
        except RuntimeError:                  # the window closed meanwhile
            pass

    def remove_channel(self, confirm=True):
        if self._cur is None:
            return
        if confirm and QMessageBox.question(
                self, TITLE, "Stop posting to this channel and forget its "
                "address?") != QMessageBox.Yes:
            return
        chatpost.remove_channel(self._cur)
        self._cur = None
        self.say("Removed.")
        self.refresh()

    # ---- who's who --------------------------------------------------------
    def _people_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        lab = QLabel(
            "So a post can mention the person who has the ball (the RFI's "
            "Assigned to, the punch item's Assignee, the submittal's "
            "reviewer), say who each person is in your chat. Chat A: the "
            "member ID (profile > ... > Copy member ID, U...). Chat C: "
            "the user ID (users/123...). Chat B: their sign-in email. The "
            "name is as it is in Project Center.")
        lab.setWordWrap(True)
        v.addWidget(lab)
        t = QTableWidget(0, 4)
        t.setHorizontalHeaderLabels(["Name in Project Center", "Chat A",
                                     "Chat C", "Chat B email"])
        t.horizontalHeader().setStretchLastSection(True)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.people = t
        v.addWidget(t, 1)
        row = QHBoxLayout()
        b = QPushButton("Add Person")
        b.clicked.connect(lambda: self._add_person_row())
        row.addWidget(b)
        b = QPushButton("Add Project Center People")
        b.setToolTip("Everyone in the open project's Directory")
        b.clicked.connect(lambda: self.add_directory())
        row.addWidget(b)
        b = QPushButton("Remove")
        b.clicked.connect(lambda: self.people.removeRow(
            self.people.currentRow()))
        row.addWidget(b)
        row.addStretch()
        b = QPushButton("Save Who's Who")
        b.clicked.connect(lambda: self.save_people())
        row.addWidget(b)
        v.addLayout(row)
        return w

    def _add_person_row(self, name="", h=None):
        h = h or {}
        r = self.people.rowCount()
        self.people.insertRow(r)
        for i, k in enumerate(("", "chat_a", "chat_c", "chat_b")):
            self.people.setItem(r, i, QTableWidgetItem(
                name if i == 0 else h.get(k, "")))
        return r

    def _fill_people(self, c):
        self.people.setRowCount(0)
        for name, h in sorted(c["people"].items()):
            self._add_person_row(name, h if isinstance(h, dict) else {})

    def add_directory(self, names=None):
        if names is None:
            names = []
            try:
                from .pm import center
                for w in center._WINDOWS:
                    names += [p.get("name") or p.get("email") or ""
                              for p in w.store.people()]
            except Exception:                             # noqa: BLE001
                log.debug("no project open", exc_info=True)
        have = {(self.people.item(r, 0).text() if self.people.item(r, 0)
                 else "").lower() for r in range(self.people.rowCount())}
        n = 0
        for nm in names:
            if nm and nm.lower() not in have:
                self._add_person_row(nm)
                have.add(nm.lower())
                n += 1
        self.say(f"{n} people added: fill in their chat names, then Save "
                 "Who's Who." if n else "Open a project in Project Center "
                 "first, or Add Person.")
        return n

    def save_people(self):
        out = {}
        for r in range(self.people.rowCount()):
            cell = [(self.people.item(r, i).text().strip()
                     if self.people.item(r, i) else "") for i in range(4)]
            if cell[0]:
                out[cell[0]] = {"chat_a": cell[1], "chat_c": cell[2],
                                "chat_b": cell[3]}
        c = chatpost.config()
        c["people"] = out
        chatpost.save_config(c)
        self.say(f"Who's Who saved ({len(out)} people).")
        return out

    # ---- workflow ---------------------------------------------------------
    def _flows_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        lab = QLabel("Steps QuantiSheet takes by itself when an update "
                     "happens. They run on this computer.")
        lab.setWordWrap(True)
        v.addWidget(lab)
        self.flow = {}
        for k, text in chatpost.FLOWS.items():
            cb = QCheckBox(text)
            self.flow[k] = cb
            v.addWidget(cb)
        f = QFormLayout()
        self.digest_at = QTimeEdit()
        self.digest_at.setDisplayFormat("h:mm AP")
        f.addRow("Morning summary at (Monday to Friday)", self.digest_at)
        self.link_base = QLineEdit()
        self.link_base.setToolTip(
            "The page the chat buttons open. It opens QuantiSheet on a "
            "computer; your IT can host their own copy of open.html")
        f.addRow("Buttons open", self.link_base)
        v.addLayout(f)
        self.paused = QCheckBox("Pause all posting (updates are not kept "
                                "while paused)")
        v.addWidget(self.paused)
        note = QLabel(
            "The morning summary lists, for each recent Project Center "
            "project, the RFIs, submittals and punch items that are overdue "
            "or due this week (with who has the ball), and tomorrow's bids "
            "from the Bid Board. It is posted while QuantiSheet is open; if "
            "it opens later in the day, the summary goes then.")
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text)")
        v.addWidget(note)
        v.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton("Post the Summary Now")
        b.clicked.connect(lambda: self.digest_now())
        row.addWidget(b)
        b = QPushButton("Save Workflow")
        b.clicked.connect(lambda: self.save_flows())
        row.addWidget(b)
        v.addLayout(row)
        return w

    def _fill_flows(self, c):
        for k, cb in self.flow.items():
            cb.setChecked(bool(c["flows"].get(k)))
        hh, mm = (int(x) for x in c["digest_time"].split(":")[:2])
        self.digest_at.setTime(QTime(hh, mm))
        self.link_base.setText(c.get("link_base") or chatpost.LINK_BASE)
        self.paused.setChecked(bool(c.get("paused")))

    def save_flows(self):
        c = chatpost.config()
        c["flows"] = {k: cb.isChecked() for k, cb in self.flow.items()}
        c["digest_time"] = self.digest_at.time().toString("HH:mm")
        base = self.link_base.text().strip() or chatpost.LINK_BASE
        if not base.startswith("https://"):
            self.say("The buttons' page must be an https:// address.",
                     warn=True)
            return None
        c["link_base"] = base
        c["paused"] = self.paused.isChecked()
        chatpost.save_config(c)
        self.say("Workflow saved." + (" Posting is paused." if c["paused"]
                                      else ""))
        return c

    def digest_now(self, wait=False):
        if _blocked(self):
            return None
        folders = _recent_projects()

        def work():
            try:
                n = chatpost.run_digest(folders)
                res = (f"Morning summary posted to {n} channel(s)." if n else
                       "Nothing to post: no channel takes the summary, or "
                       "nothing is overdue or due this week.")
            except Exception as e:                        # noqa: BLE001
                res = "!" + str(e)
            self.bridge.done.emit(res)
        if wait:
            work()
            return True
        threading.Thread(target=work, daemon=True).start()
        return True

    # ---- sent -------------------------------------------------------------
    def _sent_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        t = QTableWidget(0, 5)
        t.setHorizontalHeaderLabels(["When", "Channel", "Job", "Update",
                                     "Result"])
        t.horizontalHeader().setStretchLastSection(True)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sent = t
        v.addWidget(t, 1)
        row = QHBoxLayout()
        self.waiting = QLabel("")
        row.addWidget(self.waiting, 1)
        b = QPushButton("Send Waiting Updates Now")
        b.clicked.connect(lambda: self.flush_now())
        row.addWidget(b)
        v.addLayout(row)
        return w

    def _fill_sent(self, c):
        rows = list(reversed(c.get("log") or []))
        self.sent.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, k in enumerate(("at", "channel", "job", "title",
                                   "result")):
                self.sent.setItem(i, j, QTableWidgetItem(
                    str(r.get(k, "")).replace("T", " ")))
        self.sent.resizeColumnsToContents()
        n = chatpost.waiting()
        self.waiting.setText(f"{n} update(s) waiting to be sent (no "
                             "connection when they happened)." if n else
                             "Nothing waiting.")

    def flush_now(self):
        if _blocked(self):
            return None
        res = chatpost.flush()
        self._fill_sent(chatpost.config())
        msg = f"{res['sent']} sent, {res['waiting']} still waiting."
        if res["failed"]:
            msg += " Not sent: " + "; ".join(res["failed"][:3])
        self.say(msg, warn=bool(res["failed"]))
        return res

    def say(self, text, warn=False):
        self.status.setText(text)
        self.status.setStyleSheet("color:#b3261e" if warn else "")


def _recent_projects():
    from . import settings
    from .pm.store import ProjectStore
    return [f for f in settings.get("pm_recent", []) or []
            if isinstance(f, str) and os.path.isdir(f) and
            ProjectStore.exists(f)]


def show(win=None, modal=False):
    dlg = TeamChatDialog(win)
    if win is not None:
        win._team_chat_dlg = dlg
    if modal:
        dlg.exec()
    else:
        dlg.show()
    return dlg


# ---- Post an Update ---------------------------------------------------------

class PostUpdateDialog(QDialog):
    """A note, question, field report or problem about the open sheet, to
    a channel, with a button that opens that sheet."""
    KINDS = [("note", "Update"), ("daily", "Field report"),
             ("question", "Question"), ("issue", "Problem on site")]

    def __init__(self, win=None, job="", sheet="", page=None, file=""):
        super().__init__(win)
        self.setWindowTitle("Post an Update to Team Chat")
        self.resize(560, 380)
        self.job, self.sheet, self.page, self.file = job, sheet, page, file
        self.bridge = _Bridge()
        self.bridge.done.connect(self._done)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.chan = QComboBox()
        for ch in chatpost.config()["channels"]:
            self.chan.addItem(f"{ch['name']} ({chatpost.KINDS[ch['kind']]})",
                              ch["id"])
        self.kind = QComboBox()
        for k, lab in self.KINDS:
            self.kind.addItem(lab, k)
        self.jobbox = QLineEdit(job)
        f.addRow("Channel", self.chan)
        f.addRow("Kind", self.kind)
        f.addRow("Job", self.jobbox)
        if sheet or page:
            self.attach = QCheckBox(
                f"Link to {sheet or 'page ' + str(page)} of "
                f"{os.path.basename(file) or 'this PDF'}")
            self.attach.setChecked(True)
            f.addRow("", self.attach)
        else:
            self.attach = None
        v.addLayout(f)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("What's happening? (crew on site, work "
                                     "done, a question for the office...)")
        v.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.status = QLabel("" if self.chan.count() else
                             "Add a channel first: Project > Team Chat.")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        self.b = QPushButton("Post")
        self.b.setDefault(True)
        self.b.setEnabled(self.chan.count() > 0)
        self.b.clicked.connect(lambda: self.post())
        row.addWidget(self.b)
        b = QPushButton("Close")
        b.clicked.connect(self.reject)
        row.addWidget(b)
        v.addLayout(row)

    def post(self, wait=False):
        if _blocked(self):
            return None
        text = self.text.toPlainText().strip()
        if not text:
            self.status.setText("Type the update first.")
            return None
        cid = self.chan.currentData()
        c = chatpost.config()
        ch = next((x for x in c["channels"] if x["id"] == cid), None)
        if ch is None:
            return None
        linked = self.attach is not None and self.attach.isChecked()
        m = chatpost.update_card(
            self.kind.currentData(), self.jobbox.text().strip(), text,
            self.sheet if linked else "",
            self.page if linked else None,
            self.file if linked else "", c=c)
        self.b.setEnabled(False)
        self.status.setText("Posting…")

        def work():
            try:
                res = chatpost.post(ch, m, c, wait=True)
                if res.get("failed"):
                    self.bridge.done.emit("!Not posted: " +
                                          "; ".join(res["failed"][:2]))
                elif res.get("waiting"):
                    self.bridge.done.emit("No connection: it will go when "
                                          "the connection is back.")
                else:
                    self.bridge.done.emit(f"Posted to {ch['name']}.")
            except Exception as e:                        # noqa: BLE001
                self.bridge.done.emit("!" + str(e))
        if wait:
            work()
            return True
        threading.Thread(target=work, daemon=True).start()
        return True

    def _done(self, res):
        try:
            self.b.setEnabled(True)
            self.status.setText(res.lstrip("!"))
            if not res.startswith("!") and res.startswith("Posted"):
                self.text.clear()
        except RuntimeError:
            pass


def post_update(win, show_it=True):
    """Project > Post an Update to Team Chat, about the open sheet."""
    if _blocked(win):
        return None
    job, sheet, page, file = "", "", None, ""
    v = getattr(win, "_view", None)
    path = getattr(win, "_path", None)
    if v is not None and getattr(v, "doc", None) is not None:
        page = v.page + 1
        try:
            from . import rfilog
            sheet = rfilog.sheet_of(v.doc, v.page) or ""
        except Exception:                                 # noqa: BLE001
            sheet = ""
    if path:
        file = os.path.basename(path)
        job = _job_of(path) or os.path.splitext(file)[0]
    dlg = PostUpdateDialog(win, job, sheet, page, file)
    if win is not None:
        win._post_update_dlg = dlg
    if show_it:
        dlg.show()
    return dlg


def _job_of(path):
    """The Project Center job a PDF belongs to (its folder or the one
    above), by name; '' when none."""
    try:
        from .pm.store import ProjectStore
        d = os.path.dirname(os.path.abspath(path))
        for folder in (d, os.path.dirname(d)):
            if ProjectStore.exists(folder):
                return ProjectStore(folder).name
    except Exception:                                     # noqa: BLE001
        log.debug("no job", exc_info=True)
    return ""


# ---- the timer, and links back from the chat --------------------------------

def start(win):
    """Every five minutes while QuantiSheet is open: send what waited in
    the outbox, and the morning summary when it's time."""
    t = QTimer(win)
    t.setInterval(5 * 60 * 1000)

    def tick():
        if not chatpost.active():
            return

        def work():
            try:
                if chatpost.waiting():
                    chatpost.flush()
                if chatpost.digest_due():
                    chatpost.run_digest(_recent_projects())
            except Exception:                             # noqa: BLE001
                log.info("team chat timer", exc_info=True)
        threading.Thread(target=work, daemon=True,
                         name="team-chat-timer").start()
    t.timeout.connect(tick)
    t.start()
    QTimer.singleShot(45 * 1000, tick)      # after start-up settles
    win._team_chat_timer = t
    return t


def find_project(job, folders=None):
    """The folder of the Project Center job with this name, among the
    recent projects; '' when this computer doesn't have it."""
    from .pm.store import ProjectStore
    for f in folders if folders is not None else _recent_projects():
        try:
            if ProjectStore(f).name.strip().lower() == \
                    (job or "").strip().lower():
                return f
        except Exception:                                 # noqa: BLE001
            continue
    return ""


def open_link(win, item, folders=None):
    """A button in the chat (quantisheet://item?...): open the RFI,
    submittal, punch item... in Project Center, or the PDF at its page.
    Returns what was opened, or None (and says why)."""
    from .pm import center
    job = item.get("job", "")
    folder = find_project(job, folders)
    tool = item.get("tool", "")
    if tool == "pdf":
        name = item.get("file", "")
        path = ""
        roots = [folder] if folder else []
        if win is not None and getattr(win, "_path", None):
            roots.append(os.path.dirname(win._path))
        for root in roots:
            for dirpath, _dirs, files in os.walk(root):
                if name in files:
                    path = os.path.join(dirpath, name)
                    break
                if dirpath.count(os.sep) - root.count(os.sep) >= 3:
                    _dirs[:] = []
            if path:
                break
        if not path:
            _say(win, f"{name or 'That PDF'} isn't in the job's folder on "
                      "this computer" + (f" ({job})" if job else "") + ".")
            return None
        win.open_path(path)
        try:
            pg = int(item.get("page") or 0) - 1
            if pg >= 0 and win._view is not None:
                win._view.go_to(pg)
        except (TypeError, ValueError):
            pass
        return path
    if not folder:
        _say(win, f"The job {job!r} isn't among this computer's recent "
                  "Project Center projects. Open its folder in Project "
                  "Center once, then the chat's buttons find it.")
        return None
    w = center.open_center(folder, win)
    w.show()
    w.raise_()
    w.activateWindow()
    rid = item.get("id", "")
    from .pm import schema
    if tool in schema.TOOLS and rid:
        if w.store.get(tool, rid) is None:
            _say(win, f"{item.get('no') or 'That item'} isn't in {job} on "
                      "this computer yet (Sync brings it).")
            w.show_tool(tool)
        else:
            w.open_record(tool, rid)
    return w


def _say(win, text):
    try:
        if win is not None and hasattr(win, "_flash"):
            win._flash(text, 9000)
        else:
            QMessageBox.information(win, TITLE, text)
    except Exception:                                     # noqa: BLE001
        log.info("%s", text)
