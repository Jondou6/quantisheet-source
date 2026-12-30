"""File > Email Plans In (Dec 29, gap 35): set up, the emailed takeoffs
waiting for review, and the look at the mailbox every few minutes
(emailin.py does the work)."""
import logging
import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QRadioButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget, QAbstractItemView)

from . import emailin

log = logging.getLogger(__name__)

HELP = ("Email your plans to your own address with +takeoff added "
        "(jon+takeoff@yourcompany.com reaches jon@yourcompany.com: nothing "
        "to set up at your mail provider), from your phone or anywhere. "
        "This PC reads that mailbox, takes the plans off here (nothing is "
        "uploaded) and keeps each takeoff in Emailed Plans for you to "
        "check. Nothing is sent back until you've checked it. The mailbox "
        "is only read: nothing in it is marked, moved or deleted.")


def add_menu(win, f):
    m = f.addMenu("Email Plans In")
    win._act(m, "Set Up…", None, lambda: setup(win), False)
    win._act(m, "Emailed Plans (check and send back)…", None,
             lambda: show(win), False)
    win._act(m, "Check Now", None, lambda: check(win, quiet=False), False)
    start_timer(win)
    return m


def start_timer(win):
    """Look at the mailbox every few minutes while Email In is on."""
    t = getattr(win, "_email_in_timer", None)
    if t is None:
        t = QTimer(win)
        t.timeout.connect(lambda: check(win, quiet=True))
        win._email_in_timer = t
    cfg = emailin.config()
    t.stop()
    if cfg.get("on") and not os.environ.get("QUANTISHEET_SMOKE"):
        t.setInterval(int(cfg.get("minutes") or 5) * 60_000)
        t.start()
    return t


def check(win, quiet=True, wait=False):
    """Look now, off the window's thread (a takeoff can take minutes)."""
    from . import bg
    cfg = emailin.config()
    if quiet and not cfg.get("on"):
        return None
    if getattr(win, "_email_in_busy", False):
        if not quiet:
            win._flash("Email In is already looking at the mailbox")
        return None
    win._email_in_busy = True
    if not quiet:
        win._flash("Looking for emailed plans…")
    state = {}

    def done(new):
        win._email_in_busy = False
        state["new"] = new
        took = [i for i in new if i["status"] == emailin.READY]
        if took:
            win._flash(f"{len(took)} emailed plan set(s) taken off and "
                       "waiting for your check: File > Email Plans In > "
                       "Emailed Plans", 15000)
            dlg = getattr(win, "_email_in_dlg", None)
            if dlg is not None and dlg.isVisible():
                dlg.fill()
        elif not quiet:
            win._flash("No new emailed plans" if not new else
                       f"{len(new)} email(s) looked at; nothing to take off")

    def failed(msg):
        win._email_in_busy = False
        state["error"] = msg
        log.info("email in: %s", msg)
        if not quiet:
            QMessageBox.warning(win, "Email Plans In", msg)

    bg.run(lambda: emailin.check_now(cfg), done, failed, win)
    if wait:
        import time
        from PySide6.QtWidgets import QApplication
        while win._email_in_busy:
            QApplication.processEvents()
            time.sleep(0.02)
    return state


def setup(win, show_it=True):
    dlg = SetupDialog(win)
    win._email_in_setup = dlg
    if show_it and dlg.exec() == QDialog.Accepted:
        start_timer(win)
    return dlg


def show(win, show_it=True):
    dlg = getattr(win, "_email_in_dlg", None)
    if dlg is None:
        dlg = EmailedPlansDialog(win)
        win._email_in_dlg = dlg
    dlg.fill()
    if show_it:
        dlg.show()
        dlg.raise_()
    return dlg


class SetupDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Email Plans In: Set Up")
        self.resize(620, 560)
        c = emailin.config()
        v = QVBoxLayout(self)
        lab = QLabel(HELP)
        lab.setWordWrap(True)
        v.addWidget(lab)
        self.on = QCheckBox("Take off plans that are emailed in")
        self.on.setChecked(bool(c["on"]))
        v.addWidget(self.on)
        row = QHBoxLayout()
        self.r_imap = QRadioButton("Read my mailbox (IMAP)")
        self.r_folder = QRadioButton("Use a folder my mail program saves "
                                     "emails or attachments into")
        g = QButtonGroup(self)
        g.addButton(self.r_imap)
        g.addButton(self.r_folder)
        (self.r_folder if c["how"] == "folder" else self.r_imap) \
            .setChecked(True)
        row.addWidget(self.r_imap)
        row.addWidget(self.r_folder)
        v.addLayout(row)
        self.imap_box = QWidget()
        fm = QFormLayout(self.imap_box)
        self.user = QLineEdit(c["user"])
        self.user.setPlaceholderText("you@yourcompany.com")
        self.user.editingFinished.connect(self._guess)
        fm.addRow("Email address", self.user)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText("saved" if emailin.password() else
                                   "app password")
        fm.addRow("Password", self.pw)
        hint = QLabel("Gmail, iCloud, Yahoo and Microsoft accounts with "
                      "two-step sign-in want an app password, made in the "
                      "account's security settings. Proton: run Proton "
                      "Mail Bridge and use the password it shows. It's "
                      "kept in this computer's key store.")
        hint.setWordWrap(True)
        fm.addRow("", hint)
        self.host = QLineEdit(c["host"])
        self.host.setPlaceholderText("worked out from the address")
        fm.addRow("Mail server (IMAP)", self.host)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(c["port"] or 993))
        fm.addRow("Port", self.port)
        self.mailbox = QLineEdit(c["mailbox"] or "INBOX")
        fm.addRow("Mail folder", self.mailbox)
        self.address = QLineEdit(c["address"])
        self.address.setPlaceholderText("you+takeoff@yourcompany.com")
        fm.addRow("Plans are emailed to", self.address)
        v.addWidget(self.imap_box)
        self.folder_box = QWidget()
        ff = QHBoxLayout(self.folder_box)
        self.folder = QLineEdit(c["folder"])
        ff.addWidget(QLabel("Folder"))
        ff.addWidget(self.folder, 1)
        b = QPushButton("Browse…")
        b.clicked.connect(lambda: self._pick(self.folder))
        ff.addWidget(b)
        v.addWidget(self.folder_box)
        fm2 = QFormLayout()
        self.keyword = QLineEdit(c["keyword"])
        fm2.addRow("Or a word in the subject", self.keyword)
        self.senders = QLineEdit(c["senders"])
        self.senders.setPlaceholderText("*@yourgc.com; estimator@other.com")
        fm2.addRow("Also take emails from", self.senders)
        outrow = QHBoxLayout()
        self.out = QLineEdit(c["out"])
        outrow.addWidget(self.out, 1)
        b = QPushButton("Browse…")
        b.clicked.connect(lambda: self._pick(self.out))
        outrow.addWidget(b)
        fm2.addRow("Save takeoffs in", outrow)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 240)
        self.minutes.setValue(int(c["minutes"] or 5))
        self.minutes.setSuffix(" minutes")
        fm2.addRow("Look every", self.minutes)
        v.addLayout(fm2)
        note = QLabel("Emails from you (your address, with or without "
                      "+takeoff) are always taken. Anyone else's are "
                      "skipped unless listed above.")
        note.setWordWrap(True)
        v.addWidget(note)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Save |
                              QDialogButtonBox.Cancel)
        t = bb.addButton("Test the Mailbox", QDialogButtonBox.ActionRole)
        t.clicked.connect(self.test)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.r_imap.toggled.connect(self._show)
        self._show()

    def _show(self):
        self.imap_box.setVisible(self.r_imap.isChecked())
        self.folder_box.setVisible(self.r_folder.isChecked())

    def _guess(self):
        u = self.user.text().strip()
        if u and not self.host.text().strip():
            h = emailin.guess_host(u)
            if h:
                self.host.setText(h)
                if h == "127.0.0.1":
                    self.port.setValue(1143)
        if u and not self.address.text().strip():
            self.address.setText(emailin.plus_address(u))

    def _pick(self, edit):
        d = QFileDialog.getExistingDirectory(self, "Folder",
                                             edit.text() or
                                             os.path.expanduser("~"))
        if d:
            edit.setText(d)

    def values(self):
        return {"on": self.on.isChecked(),
                "how": "folder" if self.r_folder.isChecked() else "imap",
                "host": self.host.text().strip(),
                "port": self.port.value(),
                "user": self.user.text().strip(),
                "mailbox": self.mailbox.text().strip() or "INBOX",
                "address": self.address.text().strip(),
                "keyword": self.keyword.text().strip(),
                "senders": self.senders.text().strip(),
                "folder": self.folder.text().strip(),
                "out": self.out.text().strip() or emailin.default_out(),
                "minutes": self.minutes.value()}

    def save(self):
        try:
            emailin.save_config(self.values())
            if self.pw.text():
                emailin.set_password(self.pw.text())
        except emailin.EmailInError as e:
            self.status.setText(str(e))
            return
        self.accept()

    def test(self):
        cfg = self.values()
        try:
            if cfg["how"] == "folder":
                n = len(emailin.fetch_folder(cfg, set()))
                self.status.setText(f"The folder is there; {n} email(s) or "
                                    "PDF(s) in it would be looked at.")
                return
            emailin.fetch_imap(dict(cfg, address=cfg["address"] or
                                    "no-such-address@invalid"), set(),
                               pw=self.pw.text() or None)
            self.status.setText("Signed in and opened the mail folder. "
                                "Nothing in it was changed.")
        except emailin.EmailInError as e:
            self.status.setText(str(e))


COLS = ["Received", "From", "Subject", "Status", "Lines", "To check"]


class EmailedPlansDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Emailed Plans")
        self.resize(900, 420)
        v = QVBoxLayout(self)
        lab = QLabel("Each emailed plan set, taken off on this PC. Open a "
                     "takeoff, check it (Check Takeoff steps through what "
                     "the AI was unsure of), save it, then Mark Reviewed. "
                     "Only a reviewed takeoff can be sent back, and Send "
                     "Back opens the reply for a last look before it goes.")
        lab.setWordWrap(True)
        v.addWidget(lab)
        t = QTableWidget(0, len(COLS))
        t.setHorizontalHeaderLabels(COLS)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setStretchLastSection(True)
        t.itemSelectionChanged.connect(self._sel)
        t.doubleClicked.connect(lambda *_: self.open_job())
        self.table = t
        v.addWidget(t, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        bb = QDialogButtonBox()
        self.b_open = bb.addButton("Open Takeoff", QDialogButtonBox.ActionRole)
        self.b_open.clicked.connect(self.open_job)
        self.b_xl = bb.addButton("Open Excel", QDialogButtonBox.ActionRole)
        self.b_xl.clicked.connect(lambda: self._external("xlsx"))
        self.b_dir = bb.addButton("Open Folder", QDialogButtonBox.ActionRole)
        self.b_dir.clicked.connect(lambda: self._external("folder"))
        self.b_rev = bb.addButton("Mark Reviewed",
                                  QDialogButtonBox.ActionRole)
        self.b_rev.clicked.connect(lambda: self.reviewed())
        self.b_send = bb.addButton("Send Back…", QDialogButtonBox.ActionRole)
        self.b_send.clicked.connect(lambda: self.send())
        self.b_ans = bb.addButton("Answer…", QDialogButtonBox.ActionRole)
        self.b_ans.setToolTip("A reply asking about a takeoff: read the "
                              "draft answer, change it, then Approve and "
                              "Send")
        self.b_ans.clicked.connect(lambda: self.answer())
        b = bb.addButton("Remove From List", QDialogButtonBox.ActionRole)
        b.clicked.connect(self.remove)
        b = bb.addButton("Check Now", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: check(self.win, quiet=False))
        bb.addButton(QDialogButtonBox.Close).clicked.connect(self.close)
        v.addWidget(bb)
        self.rows = []

    def fill(self):
        self.rows = emailin.items()
        t = self.table
        t.setRowCount(len(self.rows))
        for i, it in enumerate(self.rows):
            subj = it.get("subject", "")
            if it.get("kind") == "question":
                subj = "Question: " + " ".join(
                    (it.get("question") or "").split())[:70]
            vals = [it.get("taken", "")[:16].replace("T", " "),
                    it.get("from", ""), subj,
                    it.get("status", ""), str(it.get("lines", "")),
                    str(it.get("to_check", ""))]
            for j, val in enumerate(vals):
                t.setItem(i, j, QTableWidgetItem(val))
        t.resizeColumnsToContents()
        if self.rows and not t.selectedItems():
            t.selectRow(0)
        self._sel()

    def current(self):
        r = self.table.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def _sel(self):
        it = self.current()
        has_job = bool(it and it.get("job") and os.path.isfile(it["job"]))
        self.b_open.setEnabled(has_job)
        self.b_xl.setEnabled(bool(it and it.get("xlsx")))
        self.b_dir.setEnabled(bool(it and it.get("folder")))
        q = bool(it and it.get("kind") == "question")
        self.b_rev.setEnabled(has_job and not q and
                              it["status"] == emailin.READY)
        self.b_send.setEnabled(has_job and not q and it["status"] in
                               (emailin.REVIEWED, emailin.SENT))
        self.b_ans.setEnabled(q and it["status"] in
                              (emailin.READY, emailin.REVIEWED))
        if it:
            self.note.setText((it.get("summary") or "")[:600])
        else:
            addr = emailin.config().get("address")
            self.note.setText("Nothing emailed in yet." +
                              (f" Email plans to {addr}." if addr else
                               " Set it up first: File > Email Plans In > "
                               "Set Up."))

    def open_job(self):
        it = self.current()
        if it and it.get("job") and os.path.isfile(it["job"]):
            self.win.open_path(it["job"])

    def _external(self, key):
        it = self.current()
        if it and it.get(key):
            self.win._open_file_external(it[key])

    def reviewed(self, ask=True):
        it = self.current()
        if not it:
            return None
        try:
            got = emailin.excel(it)
        except Exception:                                 # noqa: BLE001
            got = {"to_check": 0}
        if got.get("to_check") and ask and QMessageBox.question(
                self, "Mark Reviewed",
                f"{got['to_check']} measurement(s) the AI was unsure of "
                "haven't been accepted or removed yet. Mark it reviewed "
                "anyway? They go back marked Check.") != QMessageBox.Yes:
            return None
        emailin.mark_reviewed(it["id"])
        self.fill()
        return True

    def send(self, review_copy=None):
        it = self.current()
        if not it:
            return None
        if review_copy is None:
            b = QMessageBox.question(
                self, "Send Back",
                "Send the Excel takeoff back to "
                f"{it.get('reply_to') or it.get('from')}?\n\nA Review Copy "
                "(no unit prices) of the drawings with the takeoff goes "
                "with it unless you say No. The reply opens for a last "
                "look before it's sent.",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if b == QMessageBox.Cancel:
                return None
            review_copy = b == QMessageBox.Yes
        try:
            from . import mail
            how = emailin.send_back(it["id"], review_copy=review_copy)
            self.win._flash(mail.describe(how))
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, "Send Back", str(e))
            return None
        self.fill()
        return how

    def answer(self, show_it=True):
        """A follow-up question: the draft answer to read and change; only
        Approve and Send lets it go (and that opens it for a last look)."""
        it = self.current()
        if not it or it.get("kind") != "question":
            return None
        dlg = AnswerDialog(self, it)
        self._answer_dlg = dlg
        if show_it and dlg.exec() == QDialog.Accepted:
            self.fill()
        return dlg

    def remove(self):
        it = self.current()
        if it:
            emailin.forget(it["id"])
            self.fill()


class AnswerDialog(QDialog):
    def __init__(self, parent, it):
        super().__init__(parent)
        from PySide6.QtWidgets import QPlainTextEdit
        self.it, self.owner = it, parent
        self.setWindowTitle("Answer a Question About a Takeoff")
        self.resize(640, 520)
        v = QVBoxLayout(self)
        who = it.get("from") or ""
        lab = QLabel(f"<b>{_esc(who)}</b> asked:")
        v.addWidget(lab)
        q = QLabel(_esc(it.get("question") or ""))
        q.setWordWrap(True)
        v.addWidget(q)
        src = ", ".join(it.get("sources") or [])
        v.addWidget(QLabel("Draft answer" + (f" (from {src})" if src else
                                             " (nothing found: check it)")
                           + ". Change anything before it goes:"))
        self.text = QPlainTextEdit(it.get("answer") or it.get("draft") or "")
        v.addWidget(self.text, 1)
        bb = QDialogButtonBox()
        b = bb.addButton("Approve and Send", QDialogButtonBox.AcceptRole)
        b.clicked.connect(self.send)
        b = bb.addButton("Open Takeoff", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.owner.open_job())
        bb.addButton(QDialogButtonBox.Cancel).clicked.connect(self.reject)
        v.addWidget(bb)
        self.how = None

    def send(self):
        from . import mail
        try:
            emailin.approve_answer(self.it["id"], self.text.toPlainText())
            self.how = emailin.send_answer(self.it["id"])
            self.owner.win._flash(mail.describe(self.how))
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, "Answer", str(e))
            return
        self.accept()


def _esc(t):
    import html
    return html.escape(str(t or "")).replace("\n", "<br>")
