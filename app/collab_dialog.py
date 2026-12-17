from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QRadioButton, QButtonGroup, QWidget, QFrame, QMessageBox
)
from .collab.session import CollabSession
from .collab import invite


PHONE_WARNING = (
    "The first time on a phone or tablet, it may say “This Connection Is "
    "Not Private”. That is expected for a link from a PC on your own "
    "network. iPhone/iPad: tap Show Details, then “visit this website”. "
    "Android: tap Advanced, then Proceed.")


OUTSIDE_NOTE = (
    "Guests from another company open the link in any browser, with "
    "nothing to install and no account. The document and markups pass "
    "through QuantiSheet's review server, encrypted, to the people with "
    "the link. The server keeps no copy.")


def qr_pixmap(text, box=5):
    """A QPixmap of the QR code for `text`, or None without segno."""
    rows = invite.qr_matrix(text)
    if not rows:
        return None
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter, QPixmap, QColor
    n = len(rows)
    img = QImage(n * box, n * box, QImage.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    for y, row in enumerate(rows):
        for x, dark in enumerate(row):
            if dark:
                p.fillRect(x * box, y * box, box, box, Qt.black)
    p.end()
    return QPixmap.fromImage(img)


class CollabDialog(QDialog):
    """Share this document live, or join someone else's (Dec 5 redesign).

    The main path has no jargon and nothing to type: "Share this document"
    starts this PC's relay if needed, opens a new room with a random key
    and shows a QR code and an invite link that carry everything
    (collab/invite.py). Joining is pasting that link (phones scan the QR).
    The old fields (address, token, certificate code, room, password) are
    under "More connection options" for company relays.

    The session lives on the view, so it keeps running after this dialog
    closes and the person can carry on editing. Status shows in the main
    window's status bar.
    """

    def __init__(self, view, parent=None, relay=None, on_status=None,
                 start_relay=None):
        super().__init__(parent)
        self.view = view
        self.on_status = on_status
        self.relay = relay
        self.start_relay = start_relay
        self.setWindowTitle("Live Collaboration")
        self.resize(480, 300)
        self._root = QVBoxLayout(self)
        self._page = None
        self._timer = None
        self._rebuild()

    # ---- layout ----------------------------------------------------------
    def _rebuild(self):
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self._page is not None:
            self._page.setParent(None)
            self._page.deleteLater()
        self._page = QWidget(self)
        layout = QVBoxLayout(self._page)
        layout.setContentsMargins(0, 0, 0, 0)
        self._root.addWidget(self._page)
        session = getattr(self.view, "session", None)
        if session:
            self._build_connected(layout, session)
        else:
            self._build_start(layout)
        self.adjustSize()

    def _build_start(self, layout):
        title = QLabel("<b>Work on this document together, live.</b>")
        layout.addWidget(title)
        self.share_btn = QPushButton("Share with people here")
        self.share_btn.setDefault(True)
        self.share_btn.setMinimumHeight(40)
        self.share_btn.setToolTip(
            "For people on the same network as this computer (the office "
            "Wi-Fi). The document goes straight from this computer to them.")
        self.share_btn.clicked.connect(self._share)
        layout.addWidget(self.share_btn)
        here = QLabel(
            "People on your own network join by scanning a code with their "
            "phone or opening a link. Nothing to type.")
        here.setWordWrap(True)
        layout.addWidget(here)
        try:            # Mac App Store copy: no hosting here (2.4.5)
            from . import macstore
            if macstore.is_store_build():
                self.share_btn.hide()
                here.hide()
        except Exception:                                 # noqa: BLE001
            pass
        # Dec 10: guests from another company, or anyone not on this
        # network, through QuantiSheet's review server (invite.py)
        self.share_out_btn = QPushButton("Share with people outside the office")
        self.share_out_btn.setMinimumHeight(40)
        self.share_out_btn.setToolTip(
            "For another company, a job site or anyone not on your "
            "network. They open a link in their browser: nothing to "
            "install, no account.")
        self.share_out_btn.clicked.connect(self._share_outside)
        layout.addWidget(self.share_out_btn)
        out = QLabel(OUTSIDE_NOTE)
        out.setWordWrap(True)
        layout.addWidget(out)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        layout.addWidget(line)

        layout.addWidget(QLabel("Joining someone else's? Paste the link "
                                "they sent you:"))
        r = QHBoxLayout()
        self.invite = QLineEdit()
        self.invite.setPlaceholderText("https://… invite link")
        r.addWidget(self.invite, 1)
        join = QPushButton("Join")
        join.clicked.connect(self._join)
        r.addWidget(join)
        layout.addLayout(r)
        self.join_err = QLabel()
        self.join_err.setWordWrap(True)
        self.join_err.setStyleSheet("color: #c0392b;")
        layout.addWidget(self.join_err)
        try:                          # a link already copied: fill it in
            from PySide6.QtWidgets import QApplication
            clip = QApplication.clipboard().text()
            if invite.parse(clip):
                self.invite.setText(clip.strip())
        except Exception:                                 # noqa: BLE001
            pass
        self.invite.returnPressed.connect(self._join)

        self.more = QPushButton("More connection options…")
        self.more.setFlat(True)
        self.more.setCheckable(True)
        layout.addWidget(self.more)
        self.advanced = QWidget()
        adv = QVBoxLayout(self.advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        self._build_advanced(adv)
        self.advanced.setVisible(False)
        self.more.toggled.connect(self._show_advanced)
        layout.addWidget(self.advanced)

        b = QHBoxLayout()
        b.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        b.addWidget(close)
        layout.addLayout(b)

    def _show_advanced(self, on):
        self.advanced.setVisible(on)
        self.adjustSize()

    def _build_advanced(self, layout):
        """The by-hand fields (company relays, older versions)."""
        from . import settings
        relay = self.relay
        if relay:
            ws_url, web_url = relay.urls()
            layout.addWidget(QLabel(
                f"Relay running on this computer"
                f"{' (encrypted)' if relay.tls else ''}.\n"
                f"Desktop peers connect to: {ws_url}"))
            s = "s" if relay.tls else ""
            default_url = f"ws{s}://localhost:{relay.ws_port}"
            host_default = True
        else:
            layout.addWidget(QLabel(
                "For a company relay: enter its address, token and "
                "certificate code."))
            from .collab.relaycert import own_relay_url
            default_url = own_relay_url(settings.get("collab_last_url")) \
                or "wss://localhost:8765"
            host_default = False

        r = QHBoxLayout()
        r.addWidget(QLabel("Relay URL:"))
        self.url = QLineEdit(default_url)
        r.addWidget(self.url, 1)
        layout.addLayout(r)

        rt = QHBoxLayout()
        rt.addWidget(QLabel("Relay token:"))
        self.token = QLineEdit((getattr(relay, "token", None) if relay
                                else None) or settings.get("collab_token")
                               or "")
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("from whoever runs the relay")
        rt.addWidget(self.token, 1)
        layout.addLayout(rt)

        rc = QHBoxLayout()
        rc.addWidget(QLabel("Relay certificate code:"))
        self.cert_code = QLineEdit(self._known_code(default_url))
        self.cert_code.setPlaceholderText(
            "for wss:// - from whoever runs the relay (AB:CD:...)")
        self.cert_code.setToolTip(
            "Start Relay shows this code. It lets this PC check it is "
            "really talking to that relay. Not needed for a relay with a "
            "certificate from a public authority, or one IT set up.")
        rc.addWidget(self.cert_code, 1)
        layout.addLayout(rc)
        self.url.textChanged.connect(
            lambda t: self.cert_code.setText(self._known_code(t)))

        from PySide6.QtWidgets import QCheckBox
        self.plain_lan = QCheckBox(
            "In-house network: allow unencrypted connections (ws://)")
        self.plain_lan.setToolTip(
            "Without a wss:// relay, the relay token, room password and "
            "drawings cross the network readable by anyone on it. Only for a "
            "trusted office network.")
        from .collab.relaycert import forget_old_plain_optin
        forget_old_plain_optin()     # Dec 4: an old silent Yes is cleared
        self.plain_lan.setChecked(bool(settings.get("collab_allow_plain_lan")))
        self.plain_lan.toggled.connect(
            lambda on: settings.set("collab_allow_plain_lan", bool(on)))
        layout.addWidget(self.plain_lan)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Room:"))
        self.room = QLineEdit("default")
        r2.addWidget(self.room)
        r2.addWidget(QLabel("Password:"))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText("first to join sets it")
        r2.addWidget(self.pw, 1)
        layout.addLayout(r2)

        r3 = QHBoxLayout()
        self.as_host = QRadioButton("Host (share my document)")
        self.as_peer = QRadioButton("Join (get the host's document)")
        group = QButtonGroup(self)
        group.addButton(self.as_host)
        group.addButton(self.as_peer)
        (self.as_host if host_default else self.as_peer).setChecked(True)
        r3.addWidget(self.as_host)
        r3.addWidget(self.as_peer)
        layout.addLayout(r3)

        self.note = QLabel()
        layout.addWidget(self.note)
        self._update_note(default_url)
        self.url.textChanged.connect(self._update_note)

        b = QHBoxLayout()
        connect = QPushButton("Connect")
        connect.clicked.connect(self._connect)
        b.addStretch()
        b.addWidget(connect)
        layout.addLayout(b)

    def _build_connected(self, layout, session):
        c = session.client
        link = getattr(session, "invite_link", "")
        hosted = getattr(session, "hosted", False)
        if session.role == "host" and link:
            layout.addWidget(QLabel(
                "<b>You are sharing this document with people outside the "
                "office.</b>" if hosted else
                "<b>You are sharing this document.</b>"))
            pix = qr_pixmap(link)
            if pix is not None:
                from PySide6.QtCore import Qt
                qr = QLabel()
                qr.setPixmap(pix)
                qr.setAlignment(Qt.AlignCenter)
                layout.addWidget(qr)
                how = QLabel(
                    "Email or text this link to your guests. They open it "
                    "in any browser, on a computer, tablet or phone. "
                    "Someone with QuantiSheet can paste it into Live "
                    "Collaboration > Join instead." if hosted else
                    "Phones and tablets: point the camera at this code. "
                    "Other PCs: send them the link.")
                how.setWordWrap(True)
                layout.addWidget(how)
            else:
                layout.addWidget(QLabel("Send this link to anyone who "
                                        "should join:"))
            r = QHBoxLayout()
            self.link = QLineEdit(link)
            self.link.setReadOnly(True)
            self.link.setCursorPosition(0)
            r.addWidget(self.link, 1)
            copy = QPushButton("Copy link")
            copy.clicked.connect(self._copy_link)
            r.addWidget(copy)
            layout.addLayout(r)
            if getattr(session, "phone_warning", False):
                warn = QLabel(PHONE_WARNING)
                warn.setWordWrap(True)
                warn.setStyleSheet("color: gray;")
                layout.addWidget(warn)
            note = QLabel("Anyone with this link or code can see and mark up "
                          "this document until you stop sharing. Each new "
                          "share makes a new link." +
                          (" It passes through QuantiSheet's review server, "
                           "encrypted; the server keeps no copy."
                           if hosted else ""))
            note.setWordWrap(True)
            note.setStyleSheet("color: gray;")
            layout.addWidget(note)
        elif link or getattr(session, "joined_by_link", False):
            layout.addWidget(QLabel("<b>You are in a shared document.</b>"))
        else:
            layout.addWidget(QLabel(f"Room “{c.room}” on {c.url}\n"
                                    f"Role: {session.role}"))
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        if hasattr(session, "locks"):
            self._build_team(layout, session)
        self._refresh_status()
        from PySide6.QtCore import QTimer
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh_status)
        self._timer.start(1000)

        b = QHBoxLayout()
        if session.role == "host":
            send = QPushButton("Resend Document to Everyone")
            send.clicked.connect(lambda: (session.push_document(force=True),
                                          self.accept()))
            b.addWidget(send)
        disc = QPushButton("Stop sharing" if session.role == "host" and link
                           else "Leave" if link or
                           getattr(session, "joined_by_link", False)
                           else "Disconnect")
        disc.clicked.connect(self._disconnect)
        close = QPushButton("Close")
        close.setToolTip("Close this window and keep working together")
        close.clicked.connect(self.accept)
        b.addStretch()
        b.addWidget(disc)
        b.addWidget(close)
        layout.addLayout(b)

    # ---- who is measuring what (Dec 12, multi-estimator takeoff) ---------
    def _build_team(self, layout, session):
        from PySide6.QtWidgets import QListWidget
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        layout.addWidget(line)
        layout.addWidget(QLabel("<b>Who's measuring what</b>"))
        self.team = QListWidget()
        self.team.setMinimumHeight(110)
        layout.addWidget(self.team)
        r = QHBoxLayout()
        self.trade = QLineEdit(getattr(session, "trade", "") or "")
        self.trade.setPlaceholderText("Trade (e.g. Drywall) - blank for "
                                      "the whole sheet")
        r.addWidget(self.trade, 1)
        claim = QPushButton("Claim This Sheet")
        claim.setToolTip("Tell everyone you're measuring this trade on the "
                         "sheet you're on. Anyone about to measure the same "
                         "trade there is warned.")
        claim.clicked.connect(self._claim)
        r.addWidget(claim)
        rel = QPushButton("Release My Sheets")
        rel.clicked.connect(lambda: (session.release_sheets(),
                                     self._refresh_team()))
        r.addWidget(rel)
        layout.addLayout(r)
        self.claim_err = QLabel()
        self.claim_err.setWordWrap(True)
        self.claim_err.setStyleSheet("color: #c05000;")
        layout.addWidget(self.claim_err)
        tip = QLabel("A markup someone has selected is locked for everyone "
                     "else (orange dashed outline with their name) until "
                     "they click off it.")
        tip.setWordWrap(True)
        tip.setStyleSheet("color: gray;")
        layout.addWidget(tip)
        self.resize(520, 520)

    def _sheet_label(self, page):
        doc = getattr(self.view, "doc", None)
        try:
            lab = doc[page].get_label() if doc is not None else ""
        except Exception:                                 # noqa: BLE001
            lab = ""
        return lab or f"page {page + 1}"

    def _claim(self):
        session = getattr(self.view, "session", None)
        if session is None:
            return
        page = getattr(self.view, "page", 0) or 0
        other = session.claim_sheet(page, self.trade.text())
        from .collab import locks
        self.claim_err.setText(
            "" if other is None else
            "Already claimed: " + locks.claim_text(other, self._sheet_label))
        self._refresh_team()

    def _refresh_team(self):
        session = getattr(self.view, "session", None)
        team = getattr(self, "team", None)
        if session is None or team is None or not hasattr(session, "locks"):
            return
        from .collab import locks
        rows = []
        for r in session.locks.roster():
            where = (f"on {self._sheet_label(r['page'])}"
                     if r["page"] is not None else "")
            bits = [r["name"]]
            if where:
                bits.append(where)
            if r["claims"]:
                bits.append("claimed: " + "; ".join(
                    locks.claim_text(e, self._sheet_label).split(" - ", 1)[1]
                    for e in r["claims"]))
            if r["markups"]:
                bits.append(f"editing {r['markups']} markup(s)")
            rows.append(" - ".join(bits))
        try:
            if [team.item(i).text() for i in range(team.count())] != rows:
                team.clear()
                team.addItems(rows)
        except RuntimeError:          # the list is gone (page rebuilt)
            pass

    def _refresh_status(self):
        self._refresh_team()
        session = getattr(self.view, "session", None)
        if session is None or not hasattr(self, "status"):
            return
        c = session.client
        if getattr(session, "ended", False):
            text = ("The person sharing ended this review. Your copy stays "
                    "open here as it is.")
        elif c.error:
            text = invite.friendly(c.error, invite.is_hosted(c.url))
        elif c.connected:
            text = invite.people_text(c.peer_count, session.people()
                                      if hasattr(session, "people") else ())
        else:
            text = "Connecting…"
        try:
            self.status.setText(text)
        except RuntimeError:          # the label is gone (page rebuilt)
            pass

    def _copy_link(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.link.text())
        self.link.selectAll()

    # ---- actions ---------------------------------------------------------
    def _share(self):
        """One click: start this PC's relay (encrypted, its own
        certificate), open a new room with a random key, join it as host
        and show the QR code and link."""
        from . import settings
        if self.start_relay is None:
            return
        try:
            handle, fp = self.start_relay()
        except Exception as ex:                           # noqa: BLE001
            QMessageBox.warning(
                self, "Share this document",
                f"Couldn't start sharing from this computer.\n\n{ex}\n\n"
                "Is another copy of QuantiSheet already sharing?")
            return
        self.relay = handle
        room, key = invite.new_room()
        link = invite.make(handle, room, key, fp)
        s = "s" if handle.tls else ""
        url = settings.get("relay_local_url") or \
            f"ws{s}://127.0.0.1:{handle.ws_port}"
        session = CollabSession(
            self.view, url, room=room, token=handle.token, password=key,
            role="host", on_status=self.on_status)
        session.invite_link = link
        session.phone_warning = bool(handle.tls and fp)  # own certificate
        self.view.session = session
        session.start()
        if self.on_status:
            self.on_status("sharing")
        self._rebuild()

    def _share_outside(self):
        """One click: open a new room on QuantiSheet's review server and
        show the link guests open in a browser. This PC's own relay isn't
        used, so nothing has to be opened on the office network."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        from .collab.hubclient import _off_ui
        base = invite.review_server()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            why = _off_ui(lambda: invite.review_reachable(base))
        finally:
            QApplication.restoreOverrideCursor()
        if why:
            QMessageBox.warning(self, "Share with people outside the office",
                                why)
            return
        room, key = invite.new_room(hosted=True)
        session = CollabSession(
            self.view, invite.review_ws(base), room=room, token=None,
            password=key, role="host", on_status=self.on_status)
        session.invite_link = invite.make_hosted(room, key, base)
        session.hosted = True
        self.view.session = session
        session.start()
        if self.on_status:
            self.on_status("sharing")
        self._rebuild()

    def _join(self):
        from . import settings
        info = invite.parse(self.invite.text())
        if not info:
            self.join_err.setText(
                "That isn't a QuantiSheet invite link. Copy the whole link "
                "the person sharing sent you and paste it here.")
            return
        invite.accept(info)       # pin its certificate before sending
        settings.set("collab_last_url", info["url"])
        session = CollabSession(
            self.view, info["url"], room=info["room"], token=info["token"],
            password=info["password"], role="peer", on_status=self.on_status)
        session.joined_by_link = True
        session.hosted = invite.is_hosted(info["url"])
        self.view.session = session
        session.start()
        if self.on_status:
            self.on_status("joining…")
        self._rebuild()

    @staticmethod
    def _known_code(url):
        from .collab import pin
        want = pin.pinned(url) if str(url).lower().startswith("wss://") \
            else ""
        return ":".join(want[i:i + 2] for i in range(0, len(want), 2))

    def _update_note(self, url):
        if str(url).strip().lower().startswith("wss://"):
            self.note.setText("Connections to this relay are encrypted.")
        else:
            self.note.setText("Note: ws:// is not encrypted. Use it only on "
                              "networks you trust.")

    def _connect(self):
        from . import settings
        from .collab import pin
        url = self.url.text().strip()
        tok = self.token.text().strip() or None
        if tok:
            settings.set("collab_token", tok)
        code = self.cert_code.text().strip()
        if url.lower().startswith("wss://") and code:
            if not pin.remember(url, code):
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(
                    self, "Live Collaboration",
                    "The relay certificate code should be 64 letters and "
                    "digits (0-9, A-F), usually written in pairs like "
                    "AB:CD:... Copy it again from whoever runs the relay.")
                return
        elif url.lower().startswith("wss://"):
            pin.remember(url, "")    # code cleared: forget the saved one
        if url:
            settings.set("collab_last_url", url)
        session = CollabSession(
            self.view, url,
            room=self.room.text().strip() or "default", token=tok,
            password=self.pw.text() or None,
            role="host" if self.as_host.isChecked() else "peer",
            on_status=self.on_status)
        self.view.session = session
        session.start()
        if self.on_status:
            self.on_status("connecting…")
        self.accept()

    def _disconnect(self):
        if self._timer is not None:
            self._timer.stop()
        self.view.session.stop()
        self.view.session = None
        if self.on_status:
            self.on_status("disconnected")
        self.accept()
