"""Request Signatures and Signature Requests (tracking) dialogs."""
import html
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import esign, extnames, icons, mail, settings, theme


class RequestDialog(QDialog):
    """Who signs, where, and the message. Stays open while you draw
    fields on the page."""

    def __init__(self, win, signers=None, title=""):
        """`signers` [{name, email, order}], `title`: a signature packet
        (main_window.open_signature_packet) that already has its boxes."""
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Request Signatures")
        self.setModal(False)
        self.resize(640, 640)
        v = QVBoxLayout(self)
        intro = QLabel("Send this PDF to be signed. Signers get an email "
                       "link and sign in any browser - no account needed. "
                       "You get the signed copy with a certificate of "
                       "completion.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        g = QGroupBox("1. Signers (in signing order)")
        gv = QVBoxLayout(g)
        self.signers = QTableWidget(0, 3)
        self.signers.setHorizontalHeaderLabels(["Name", "Email", "Order"])
        self.signers.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch)
        self.signers.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeToContents)
        self.signers.verticalHeader().setVisible(False)
        self.signers.setFixedHeight(130)
        self.signers.itemChanged.connect(lambda _i: self._signer_names())
        gv.addWidget(self.signers)
        h = QHBoxLayout()
        add = QPushButton("Add signer")
        add.clicked.connect(lambda: self.add_signer())
        rm = QPushButton("Remove")
        rm.clicked.connect(self._remove_signer)
        h.addWidget(add)
        h.addWidget(rm)
        h.addStretch()
        tip = QLabel("Same order number = sign at the same time")
        tip.setObjectName("muted")
        h.addWidget(tip)
        gv.addLayout(h)
        v.addWidget(g)
        g2 = QGroupBox("2. Fields")
        g2v = QVBoxLayout(g2)
        h2 = QHBoxLayout()
        h2.addWidget(QLabel("Place"))
        self.kind = QComboBox()
        for k in esign.KINDS:
            self.kind.addItem(esign.KIND_LABEL[k], k)
        h2.addWidget(self.kind)
        h2.addWidget(QLabel("for"))
        self.who = QComboBox()
        h2.addWidget(self.who, 1)
        draw = QPushButton("Draw on Page")
        draw.setIcon(icons.icon("fs_signature"))
        draw.clicked.connect(self._draw)
        h2.addWidget(draw)
        g2v.addLayout(h2)
        h3 = QHBoxLayout()
        auto = QPushButton("Find Signature Lines")
        auto.setToolTip("Puts fields on blanks next to 'Signature', "
                        "'Date', 'Initials' and 'Name'")
        auto.clicked.connect(self._auto)
        h3.addWidget(auto)
        h3.addStretch()
        self.count = QLabel()
        h3.addWidget(self.count)
        g2v.addLayout(h3)
        from . import esign_bulk_ui as bulk
        h4 = QHBoxLayout()
        h4.addWidget(QLabel("Template"))
        self.tpl = QComboBox()
        self.tpl.setToolTip("Saved box layouts, signer roles and message")
        bulk.fill_combo(self.tpl)
        h4.addWidget(self.tpl, 1)
        use = QPushButton("Use")
        use.setToolTip("Put this template's boxes on the open PDF")
        use.clicked.connect(lambda: bulk.use_template(self))
        h4.addWidget(use)
        keep = QPushButton("Save as Template…")
        keep.clicked.connect(lambda: bulk.save_template(self))
        h4.addWidget(keep)
        more = QPushButton("More")
        mm = QMenu(more)
        mm.addAction("Import Template…", lambda: bulk.manage(self, "import"))
        mm.addAction("Export Template…", lambda: bulk.manage(self, "export"))
        mm.addAction("Delete Template", lambda: bulk.manage(self, "delete"))
        more.setMenu(mm)
        h4.addWidget(more)
        g2v.addLayout(h4)
        v.addWidget(g2)
        g3 = QGroupBox("3. Message")
        f = QFormLayout(g3)
        self.title = QLineEdit(os.path.splitext(os.path.basename(
            win._path or "Document"))[0])
        self.msg = QPlainTextEdit()
        self.msg.setFixedHeight(70)
        self.msg.setPlaceholderText("Please review and sign.")
        self.days = QSpinBox()
        self.days.setRange(1, 180)
        self.days.setValue(30)
        self.days.setSuffix(" days")
        self.provider = QComboBox()
        self.provider.addItem("QuantiSheet relay (no account needed)", "hub")
        self.provider.addItem("the signature service (your the signature service account)",
                              "esignsvc")
        f.addRow("Subject", self.title)
        f.addRow("Message", self.msg)
        f.addRow("Expires after", self.days)
        f.addRow("Send with", self.provider)
        v.addWidget(g3)
        bb = QDialogButtonBox()
        send = bb.addButton("Send for Signature", QDialogButtonBox.AcceptRole)
        send.setObjectName("primary")
        send.setStyleSheet(f"background:{theme.color('accent').name()};"
                           f"color:white;font-weight:600;padding:6px 14px")
        send.clicked.connect(self._send)
        many = bb.addButton("Bulk Send…", QDialogButtonBox.ActionRole)
        many.setToolTip("Send this PDF to a list of people, one separate "
                        "request each")
        many.clicked.connect(lambda: bulk.open_bulk(self))
        bb.addButton(QDialogButtonBox.Close).clicked.connect(self.close)
        v.addWidget(bb)
        self.roles = []
        if title:
            self.title.setText(title)
        if signers:
            for s in signers:
                self.add_signer(s["name"], s["email"], s["order"])
        else:
            self.add_signer(settings.author(), settings.get("email", ""), 2)
            self.add_signer()
        self.refresh()

    def add_signer(self, name="", email="", order=1):
        self.signers.blockSignals(True)
        r = self.signers.rowCount()
        self.signers.insertRow(r)
        self.signers.setItem(r, 0, QTableWidgetItem(name))
        self.signers.setItem(r, 1, QTableWidgetItem(email))
        self.signers.setItem(r, 2, QTableWidgetItem(str(order)))
        self.signers.blockSignals(False)
        self._signer_names()

    def _remove_signer(self):
        r = self.signers.currentRow()
        if r >= 0:
            self.signers.removeRow(r)
            self._signer_names()

    def _signer_names(self):
        cur = self.who.currentIndex()
        self.who.clear()
        for r in range(self.signers.rowCount()):
            it = self.signers.item(r, 0)
            roles = getattr(self, "roles", None) or []
            role = roles[r] if r < len(roles) else ""
            shown = (it.text() if it else "") or role or "(no name)"
            self.who.addItem(f"Signer {r + 1}: {shown}")
        if 0 <= cur < self.who.count():
            self.who.setCurrentIndex(cur)

    def signer_list(self):
        out = []
        for r in range(self.signers.rowCount()):
            vals = [(self.signers.item(r, c).text().strip()
                     if self.signers.item(r, c) else "") for c in range(3)]
            if not any(vals):
                continue
            try:
                order = int(vals[2] or 1)
            except ValueError:
                order = 1
            out.append({"name": vals[0], "email": vals[1], "order": order})
        return out

    def refresh(self):
        v = self.win._view
        if not v:
            self.count.setText("Open a PDF first.")
            return
        fl = esign.fields(v.doc)
        per = {}
        for f in fl:
            per[f["signer"]] = per.get(f["signer"], 0) + 1
        self.count.setText(f"{len(fl)} field(s): " + ", ".join(
            f"signer {k + 1}: {n}" for k, n in sorted(per.items()))
            if fl else "No fields yet.")

    def _draw(self):
        v = self.win._view
        if not v:
            return
        v.esign_spec = (self.kind.currentData(), max(0,
                                                     self.who.currentIndex()))
        self.win.set_tool("esign_field", ask=False)
        self.win._flash("Drag a box where they should "
                        f"{self.kind.currentText().lower()} - press Esc "
                        "when done")
        try:
            v.page_changed.connect(self.refresh, Qt.UniqueConnection)
        except (RuntimeError, TypeError):
            pass

    def _auto(self):
        v = self.win._view
        if not v:
            return
        marks = esign.auto_place(v.doc, len(self.signer_list()))
        if not marks:
            QMessageBox.information(self, "Find Signature Lines",
                                    "No signature lines found - draw the "
                                    "fields instead.")
            return
        v.apply_marks(marks)
        self.refresh()
        self.win._flash(f"Placed {len(marks)} field(s) for signer 1 - "
                        "drag them or change who signs in the Markups List")

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def _send(self):
        v = self.win._view
        signers = self.signer_list()
        if not v or not signers:
            return
        bad = [s["email"] for s in signers if not mail.valid(s["email"])]
        if bad or any(not s["name"] for s in signers):
            QMessageBox.information(self, "Signers", "Every signer needs a "
                                    "name and a valid email.")
            return
        if v.dirty or not self.win._path:
            if not self.win.save_file():
                return
        provider = self.provider.currentData()
        if provider == "esignsvc":
            from . import esign_esignsvc as ds
            if not ds.configured() and not esignsvc_settings(self):
                return
        try:
            env = esign.send(self.win._path, signers, self.title.text()
                             .strip(), self.msg.toPlainText().strip(),
                             self.days.value(), provider=provider)
        except Exception as e:
            QMessageBox.warning(self, "Request Signatures", str(e))
            return
        self.win.set_tool(None, ask=False)
        QMessageBox.information(
            self, "Sent", f"Sent \"{env['title']}\" to "
            f"{', '.join(s['name'] for s in env['signers'])}.\n\n"
            "Track it in Document > Signature Requests. When everyone has "
            "signed, get the signed copy there.")
        self.close()


def open_packet(win, spots, data, comp):
    """The proposal in `win`'s front tab, ready to sign: signature and date
    boxes on its acceptance lines, saved next to the job under a name of its
    own, and Request Signatures filled in. Nothing leaves this PC until Send
    for Signature is pressed there; the saved PDF can be sent or printed
    instead. Returns the dialog, or None when not saved."""
    win._view.apply_marks(esign.acceptance_marks(spots))
    path = getattr(win._tab, "suggest", "") or ""
    if os.path.isabs(path) and os.path.isdir(os.path.dirname(path)):
        base, ext = os.path.splitext(path)
        n = 2
        while os.path.exists(path):             # never over an earlier one
            path = f"{base} ({n}){ext}"
            n += 1
    else:
        path = None                             # the job has no folder: ask
    if not win.save_as(path):
        win._flash("The signature packet is open but not saved yet")
        return None
    old = getattr(win, "_esign_dlg", None)
    if old is not None:
        old.close()
    d = win._esign_dlg = RequestDialog(win, [
        {"name": data.get("attention") or data.get("client") or "",
         "email": data.get("client_email") or "", "order": 1},
        {"name": comp.get("signer") or comp.get("name") or settings.author(),
         "email": comp.get("email") or settings.get("email", ""),
         "order": 2}],
        f"Proposal {data.get('number', '')} - "
        f"{data.get('project', '')}".strip(" -"))
    d.show()
    d.raise_()
    win._flash("Signature packet saved: " + os.path.basename(win._path) +
               ". Nothing has been sent")
    return d


def local_time(stamp):
    """A signing time from the relay or service (UTC, ISO) in this PC's
    own time, e.g. 'Nov 23, 2026 11:28 AM' (Chief, Nov 23: the Track
    details showed UTC with no label)."""
    import datetime as _dt
    t = str(stamp or "").strip()
    try:
        d = _dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return t[:16].replace("T", " ")
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    d = d.astimezone()
    return f"{d:%b} {d.day}, {d.year} {d.hour % 12 or 12}:{d:%M} " + \
        ("AM" if d.hour < 12 else "PM")


class TrackerDialog(QDialog):
    COLS = ["Document", "Status", "Signed", "Sent", "Waiting on", "With"]

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Signature Requests")
        self.resize(900, 460)
        v = QVBoxLayout(self)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._detail)
        v.addWidget(self.table, 1)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
        self.info.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.info.setOpenExternalLinks(True)
        v.addWidget(self.info)
        h = QHBoxLayout()
        for label, fn in (("Refresh", self.refresh_all),
                          ("Remind", self._remind),
                          ("Get Signed PDF", self._finish),
                          ("Cancel Request", self._void)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        h.addWidget(close)
        v.addLayout(h)
        self.envs = []
        self.fill()

    def fill(self):
        reg = esign.registry()
        self.envs = sorted(reg.values(), key=lambda e: e["created"],
                           reverse=True)
        self.table.setRowCount(len(self.envs))
        for i, e in enumerate(self.envs):
            st = e.get("last_status") or {}
            sg = st.get("signers") or [{"status": "sent", **s}
                                       for s in e["signers"]]
            n_signed = sum(1 for s in sg if s.get("status") == "signed")
            waiting = [s["name"] for s in sg
                       if s.get("status") in ("sent", "viewed")]
            vals = [e["title"], e.get("status", "sent").title(),
                    f"{n_signed} of {len(sg)}", e["created"][:10],
                    ", ".join(waiting), "the signature service" if
                    e["provider"] == "esignsvc" else "QuantiSheet relay"]
            for c, val in enumerate(vals):
                self.table.setItem(i, c, QTableWidgetItem(val))

    def _cur(self):
        r = self.table.currentRow()
        return self.envs[r] if 0 <= r < len(self.envs) else None

    def _detail(self):
        e = self._cur()
        if not e:
            return
        st = e.get("last_status") or {}
        rows = []
        for s in st.get("signers") or e["signers"]:
            rows.append(f"<b>{html.escape(s['name'])}</b> "
                        f"&lt;{html.escape(s['email'])}&gt; - "
                        f"{html.escape(s.get('status', 'sent'))}"
                        + (f", signed {local_time(s['signed'])}"
                           if s.get("signed") else ""))
        if e.get("signed_path"):
            rows.append(f"Signed copy: <a href='{QUrl.fromLocalFile(e['signed_path']).toString()}'>"
                        f"{html.escape(os.path.basename(e['signed_path']))}"
                        "</a>")
        if e.get("batch"):
            from . import esign_bulk
            b = esign_bulk.summary(self.envs).get(e["batch"])
            if b:
                rows.append(f"Part of a bulk send of {b['total']}: "
                            f"{b['completed']} signed, "
                            f"{len(b['waiting'])} still out.")
        self.info.setText("<br>".join(rows))

    def refresh_all(self):
        errors = []
        for e in self.envs:
            if e.get("status") in ("completed", "voided", "declined",
                                   "expired"):
                continue
            try:
                st = esign.status(e)
                if e["provider"] == "hub" and st["status"] == "sent":
                    esign.notify_ready(e, st)
            except Exception as ex:
                errors.append(f"{e['title']}: {ex}")
        self.fill()
        if errors:
            QMessageBox.warning(self, "Signature Requests",
                                "\n".join(errors[:5]))

    def _remind(self):
        e = self._cur()
        if not e or e["provider"] != "hub":
            return
        try:
            st = esign.status(e)
            n = esign.notify_ready(e, st, remind=True)
        except Exception as ex:
            QMessageBox.warning(self, "Signature Requests", str(ex))
            return
        self.win._flash(f"Reminded {n} signer(s).")
        self.fill()

    def _finish(self):
        e = self._cur()
        if not e:
            return
        try:
            path = esign.finish(e)
        except Exception as ex:
            QMessageBox.information(self, "Get Signed PDF", str(ex))
            return
        self.fill()
        self.win.open_path(path)

    def _void(self):
        e = self._cur()
        if not e or QMessageBox.question(
                self, "Cancel Request", f"Cancel \"{e['title']}\"? Signers "
                "can no longer open it.") != QMessageBox.Yes:
            return
        try:
            esign.void(e, "Cancelled by sender")
        except Exception as ex:
            QMessageBox.warning(self, "Cancel Request", str(ex))
        self.fill()


def esignsvc_settings(parent):
    """Ask for the signature service account details (kept in Settings)."""
    d = QDialog(parent)
    d.setWindowTitle("the signature service")
    f = QFormLayout(d)
    note = QLabel("From the signature service Admin > Apps and Keys: the account's base "
                  "URI and API account ID, and an access token.")
    note.setWordWrap(True)
    f.addRow(note)
    base = QLineEdit(settings.get("esignsvc_base") or
                     extnames.ESIGN_SANDBOX)
    acct = QLineEdit(settings.get("esignsvc_account") or "")
    from . import secretstore
    tok = QLineEdit(secretstore.get_secret("esignsvc_token"))
    tok.setEchoMode(QLineEdit.Password)
    f.addRow("Base URI", base)
    f.addRow("API account ID", acct)
    f.addRow("Access token", tok)
    bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    f.addRow(bb)
    if not d.exec():
        return False
    base_url = base.text().strip().rstrip("/")
    if not base_url.endswith("/restapi"):
        base_url += "/restapi"
    settings.set("esignsvc_base", base_url)
    settings.set("esignsvc_account", acct.text().strip())
    secretstore.set_secret("esignsvc_token", tok.text().strip())
    return True
