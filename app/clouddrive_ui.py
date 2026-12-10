"""File > Copies & Cloud: Open from OneDrive or SharePoint…, Open from
Google Drive…, Save Back to the Cloud, Save a Copy to the Cloud… and
Cloud Drive Settings… (the logic is in clouddrive.py).

Everything starts from a user's command: no network use at start-up and
no polling. Network work runs in a thread behind a progress box with
Cancel (dropbox_ui.run). When IT turns the cloud drives off (policy
DisableCloudDrives / OfflineMode) the commands are hidden.
"""
import logging
import os

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout)

from . import clouddrive as cd
from . import settings

log = logging.getLogger(__name__)

TITLE = "Cloud Drives"
OPEN_MS = "Open from OneDrive or SharePoint…"
OPEN_G = "Open from Google Drive…"
SAVE_BACK = "Save Back to the Cloud"
SAVE_COPY = "Save a Copy to the Cloud…"
SETTINGS = "Cloud Drive Settings…"
SIGNIN_WAIT_S = 600
ROLE = Qt.UserRole + 1

STEPS = {
    "microsoft": (
        "1. In the Microsoft Entra admin center open App registrations and "
        "choose New registration.\n"
        "2. Under Authentication add the platform \"Mobile and desktop "
        "applications\" with the redirect URI  http://localhost\n"
        "3. Under API permissions add the delegated Microsoft Graph "
        "permissions Files.ReadWrite.All, Sites.Read.All, User.Read and "
        "offline_access.\n"
        "4. Copy the Application (client) ID here. No secret is needed. "
        "For an app limited to your organization, also type the tenant ID "
        "or domain."),
    "google": (
        "1. In the Google Cloud console create a project and turn on the "
        "Google Drive API.\n"
        "2. Set up the OAuth consent screen (Internal for a Google "
        "Workspace company).\n"
        "3. Under Credentials create an OAuth client ID of type Desktop "
        "app.\n"
        "4. Copy the Client ID and the client secret here."),
}


def _run(parent, label, fn):
    from . import dropbox_ui
    return dropbox_ui.run(parent, label, fn)


def _say(parent, text, icon=QMessageBox.Information):
    QMessageBox(icon, TITLE, text, QMessageBox.Ok, parent).exec()


def _fail(parent, e):
    from . import policy
    if isinstance(e, (cd.CloudError, policy.Blocked)):
        msg = str(e)
    else:
        log.warning("cloud drive command failed", exc_info=True)
        msg = f"Something went wrong ({type(e).__name__}). Try again."
    _say(parent, msg, QMessageBox.Warning)


def _flash(win, text):
    f = getattr(win, "_flash", None)
    if callable(f):
        f(text, 8000)


def _blocked(parent):
    if cd.allowed():
        return False
    from . import policy
    try:
        cd.check_allowed()
    except policy.Blocked as e:
        _say(parent, str(e), QMessageBox.Warning)
    return True


# ---- menu ------------------------------------------------------------------
def add_actions(win, menu):
    """The File > Copies & Cloud commands. Hidden when IT turned the cloud
    drives off. Returns {text: QAction}."""
    out = {}
    for text, fn, needs_doc in (
            (OPEN_MS, lambda w: open_from(w, "microsoft"), False),
            (OPEN_G, lambda w: open_from(w, "google"), False),
            (SAVE_BACK, save_back, True),
            (SAVE_COPY, save_copy, True),
            (SETTINGS, cloud_settings, False)):
        a = QAction(text, win)
        a.triggered.connect(lambda _c=False, fn=fn: fn(win))
        menu.addAction(a)
        if needs_doc and isinstance(getattr(win, "_doc_actions", None),
                                    list):
            win._doc_actions.append(a)
        out[text] = a
    sep = menu.addSeparator()
    on = cd.allowed()
    for a in list(out.values()) + [sep]:
        a.setVisible(on)
    if not on:
        for a in out.values():
            a.setEnabled(False)
    win._cloud_actions = out
    return out


# ---- sign-in -----------------------------------------------------------------
class _Wait(QDialog):
    def __init__(self, parent, receiver, title):
        super().__init__(parent)
        self.receiver = receiver
        self.setWindowTitle(TITLE)
        v = QVBoxLayout(self)
        lab = QLabel(f"Your browser is open on the {title} sign-in. Sign "
                     "in and allow QuantiSheet there; this box closes by "
                     "itself.")
        lab.setWordWrap(True)
        v.addWidget(lab)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self._poll)
        self.timer.start()
        QTimer.singleShot(SIGNIN_WAIT_S * 1000, self.reject)

    def _poll(self):
        if self.receiver.done.is_set():
            self.timer.stop()
            self.accept()


def sign_in(parent, provider, open_url=None, wait=None):
    """The browser sign-in. Returns a signed-in client or None. `open_url`
    and `wait` are for tests."""
    title = cd.PROVIDERS[provider]["title"]
    try:
        rec, url, verifier, redirect = cd.begin_sign_in(provider)
    except cd.CloudError as e:
        _fail(parent, e)
        return None
    try:
        (open_url or (lambda u: QDesktopServices.openUrl(QUrl(u))))(url)
        if wait is not None:
            wait(rec)
        else:
            _Wait(parent, rec, title).exec()
        if rec.error:
            _say(parent, f"{title} did not sign you in: {rec.error}",
                 QMessageBox.Warning)
            return None
        if not rec.code:
            return None
        code = rec.code
    finally:
        rec.close()
    cl = cd.client(provider)
    try:
        _run(parent, f"Signing in to {title}…",
             lambda p, c: cl.exchange_code(code, verifier, redirect))
    except Exception as e:                                # noqa: BLE001
        _fail(parent, e)
        return None
    return cl


def ensure_client(win, provider):
    """A signed-in client, walking the user through set-up and sign-in
    when needed. None when they stop."""
    if _blocked(win):
        return None
    if not cd.client_id(provider):
        dlg = SettingsDialog(win, provider)
        dlg.exec()
        if not cd.client_id(provider):
            return None
    if cd.signed_in(provider):
        return cd.client(provider)
    return sign_in(win, provider)


# ---- the browser -------------------------------------------------------------
class CloudBrowser(QDialog):
    """Folders and files of one account. mode "open": pick files;
    "save": pick a folder and a name."""

    def __init__(self, parent, client, mode="open", name=""):
        super().__init__(parent)
        self.client = client
        self.mode = mode
        self.selected = []            # open: items; save: [folder ref]
        self.trail = []               # [(name, ref)] from the top
        self.setWindowTitle(("Open from " if mode == "open" else
                             "Save to ") + cd.PROVIDERS[client.provider]
                            ["title"])
        self.resize(640, 520)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.up = QPushButton("Up")
        self.up.clicked.connect(self._go_up)
        top.addWidget(self.up)
        self.where = QLabel()
        self.where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        top.addWidget(self.where, 1)
        v.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Changed", "Size"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setSelectionMode(
            QAbstractItemView.ExtendedSelection if mode == "open"
            else QAbstractItemView.SingleSelection)
        self.tree.itemDoubleClicked.connect(self._double)
        v.addWidget(self.tree, 1)
        self.name = QLineEdit(name)
        if mode == "save":
            f = QFormLayout()
            f.addRow("File name", self.name)
            v.addLayout(f)
        bb = QDialogButtonBox()
        self.ok = bb.addButton("Open" if mode == "open" else "Save Here",
                               QDialogButtonBox.AcceptRole)
        self.ok.clicked.connect(self._accept)
        bb.addButton(QDialogButtonBox.Cancel).clicked.connect(self.reject)
        v.addWidget(bb)

    def exec(self):
        if not self.load(None):
            return 0
        return super().exec()

    def folder(self):
        return self.trail[-1][1] if self.trail else None

    def load(self, entry):
        """Show a place or folder (None: the top). False when it failed."""
        try:
            if entry is None:
                rows, trail = self.client.places(), []
            else:
                rows = _run(self, f"Opening {entry['name']}…",
                            lambda p, c: self.client.list(entry["ref"]))
                trail = self.trail + [(entry["name"], entry["ref"])]
        except cd.Cancelled:
            return False
        except Exception as e:                            # noqa: BLE001
            _fail(self, e)
            return False
        self.trail = trail
        self.tree.clear()
        for it in rows:
            if self.mode == "save" and not it["folder"]:
                continue
            row = QTreeWidgetItem([
                ("\U0001F4C1 " if it["folder"] else "") + it["name"],
                (it.get("modified") or "")[:10],
                "" if it["folder"] else
                f"{(it.get('size') or 0) / 1048576:.1f} MB"])
            row.setData(0, ROLE, it)
            self.tree.addTopLevelItem(row)
        self.where.setText(" > ".join(n for n, _r in trail) or
                           cd.PROVIDERS[self.client.provider]["title"])
        self.up.setEnabled(bool(trail))
        return True

    def _double(self, row, _col=0):
        it = row.data(0, ROLE)
        if it["folder"]:
            self.load(it)
        elif self.mode == "open":
            self._accept()

    def _go_up(self):
        if not self.trail:
            return
        trail = self.trail[:-1]
        self.trail = trail[:-1]
        if trail:
            self.load({"name": trail[-1][0], "ref": trail[-1][1]})
        else:
            self.load(None)

    def _can_hold_files(self):
        ref = self.folder()
        return bool(ref) and not ref.get("site") and \
            ref.get("place") in (None, "me")

    def _accept(self):
        if self.mode == "open":
            picked = [r.data(0, ROLE) for r in self.tree.selectedItems()]
            files = [it for it in picked if not it["folder"]]
            if not files:
                if len(picked) == 1:
                    self.load(picked[0])
                return
            where = " > ".join(n for n, _r in self.trail)
            for it in files:
                it["where"] = where
            self.selected = files
            self.accept()
            return
        name = self.name.text().strip()
        if not name:
            _say(self, "Type a file name.")
            return
        if not self._can_hold_files():
            _say(self, "Open the folder to save in first.")
            return
        self.selected = [self.folder()]
        self.where_text = " > ".join(n for n, _r in self.trail)
        self.accept()


# ---- open ----------------------------------------------------------------------
def _tab_index(win, local):
    from . import dropbox_ui
    return dropbox_ui._tab_index(win, local)


def open_from(win, provider, client=None, pick=None):
    """Open files from a cloud drive. `client` and `pick` (the items to
    open, skipping the browser) are for tests."""
    cl = client or ensure_client(win, provider)
    if cl is None:
        return []
    title = cd.PROVIDERS[provider]["short"]
    if pick is None:
        b = CloudBrowser(win, cl, "open")
        if not b.exec():
            return []
        pick = b.selected
    opened = []
    for item in pick:
        local = cd.local_path_for(provider, item)
        i = _tab_index(win, local)
        if i is not None:
            if QMessageBox.question(
                    win, TITLE, f"{item['name']} is already open. Close it "
                    f"and get the version in {title}?") != QMessageBox.Yes:
                win.tabs.setCurrentIndex(i)
                continue
            if not win.close_tab(i):
                continue
        replace = False
        while True:
            try:
                _run(win, f"Downloading {item['name']}…",
                     lambda p, c, item=item, replace=replace: cd.fetch(
                         cl, item, p, c, replace_local=replace))
            except cd.LocalChanges as e:
                box = QMessageBox(QMessageBox.Question, TITLE,
                                  f"{e}\n\nOpen your copy, or replace it "
                                  f"with the version in {title} (your "
                                  "changes are lost)?", parent=win)
                keep = box.addButton("Open My Copy", QMessageBox.AcceptRole)
                repl = box.addButton(f"Replace With {title}'s",
                                     QMessageBox.DestructiveRole)
                box.addButton(QMessageBox.Cancel)
                box.exec()
                if box.clickedButton() is repl:
                    replace = True
                    continue
                if box.clickedButton() is not keep:
                    local = None
            except cd.Cancelled:
                local = None
            except Exception as e:                        # noqa: BLE001
                _fail(win, e)
                local = None
            break
        if local and win.open_path(local):
            opened.append(local)
    if opened:
        _flash(win, f"Opened from {title}: {len(opened)} file(s). Save, "
               "then File > Copies & Cloud > Save Back to the Cloud.")
    return opened


# ---- save ----------------------------------------------------------------------
def _save_open_doc(win):
    if getattr(win, "_view", None) is None:
        return None
    if getattr(win._view, "dirty", False) or not win._path:
        if not win.save_file():
            return None
    return win._path


def _conflict_choice(parent, name, title):
    box = QMessageBox(QMessageBox.Warning, TITLE,
                      f"Someone changed {name} in {title} since you opened "
                      "it. Nothing was overwritten.\n\nOverwrite their "
                      "version with yours, save yours as a copy next to "
                      "it, or cancel?", parent=parent)
    over = box.addButton("Overwrite", QMessageBox.DestructiveRole)
    copy = box.addButton("Save as a Copy", QMessageBox.AcceptRole)
    box.addButton(QMessageBox.Cancel)
    box.setDefaultButton(copy)
    box.exec()
    return {over: "overwrite", copy: "copy"}.get(box.clickedButton(),
                                                  "cancel")


def save_back(win, client=None, choice=None):
    """Send the open file back over the cloud file it was opened from.
    `client` and `choice` (the answer to a conflict) are for tests."""
    if _blocked(win):
        return False
    local = _save_open_doc(win)
    if not local:
        return False
    link = cd.read_link(local)
    if not link:
        _say(win, "This file was not opened from OneDrive, SharePoint or "
             "Google Drive. Use Save a Copy to the Cloud to put it there.")
        return False
    provider = link["provider"]
    title = cd.PROVIDERS[provider]["short"]
    cl = client or ensure_client(win, provider)
    if cl is None:
        return False
    name = link["name"]
    over = False
    while True:
        try:
            _run(win, f"Saving {name} to {title}…",
                 lambda p, c: cd.save_back(cl, local, p, c, overwrite=over))
        except cd.Conflict:
            pick = choice or _conflict_choice(win, name, title)
            choice = None
            if pick == "overwrite":
                over = True
                continue
            if pick == "copy" and link.get("parent"):
                from . import dropbox_sync
                copy = dropbox_sync.copy_name(name, settings.author())
                try:
                    _run(win, f"Saving {copy} to {title}…",
                         lambda p, c: cd.save_new(cl, local, link["parent"],
                                                  copy, p, c))
                except Exception as e:                    # noqa: BLE001
                    _fail(win, e)
                    return False
                _flash(win, f"Saved to {title} as {copy}")
                return True
            return False
        except cd.NotFound:
            _say(win, f"{name} isn't in {title} any more (moved, renamed "
                 "or deleted). Use Save a Copy to the Cloud to put it "
                 "there again.", QMessageBox.Warning)
            return False
        except cd.Cancelled:
            return False
        except Exception as e:                            # noqa: BLE001
            _fail(win, e)
            return False
        _flash(win, f"Saved to {title}: {name}")
        return True


def _which(win):
    """Ask which service when both are set up."""
    ready = [p for p in cd.PROVIDERS if cd.client_id(p)]
    if len(ready) == 1:
        return ready[0]
    box = QMessageBox(QMessageBox.Question, TITLE, "Save a copy where?",
                      parent=win)
    ms = box.addButton("OneDrive or SharePoint", QMessageBox.AcceptRole)
    g = box.addButton("Google Drive", QMessageBox.AcceptRole)
    box.addButton(QMessageBox.Cancel)
    box.exec()
    return {ms: "microsoft", g: "google"}.get(box.clickedButton())


def save_copy(win, provider=None, client=None, folder=None, name=None):
    """Save the open file as a new file in a cloud folder; later Save
    Back goes there. The last three arguments are for tests."""
    if _blocked(win):
        return False
    local = _save_open_doc(win)
    if not local:
        return False
    provider = provider or _which(win)
    if not provider:
        return False
    title = cd.PROVIDERS[provider]["short"]
    cl = client or ensure_client(win, provider)
    if cl is None:
        return False
    where = ""
    if folder is None:
        b = CloudBrowser(win, cl, "save", os.path.basename(local))
        if not b.exec():
            return False
        folder, name, where = b.selected[0], b.name.text().strip(), \
            b.where_text
    name = name or os.path.basename(local)
    ext = os.path.splitext(local)[1]
    if ext and not name.lower().endswith(ext.lower()):
        name += ext
    try:
        _run(win, f"Saving {name} to {title}…",
             lambda p, c: cd.save_new(cl, local, folder, name, p, c))
    except cd.Conflict:
        _say(win, f"{name} is already in that folder. Nothing was "
             "overwritten. Choose another name.", QMessageBox.Warning)
        return False
    except cd.Cancelled:
        return False
    except Exception as e:                                # noqa: BLE001
        _fail(win, e)
        return False
    _flash(win, f"Saved to {title}: {(where + ' > ') if where else ''}"
           f"{name}")
    return True


# ---- settings ------------------------------------------------------------------
class SettingsDialog(QDialog):
    def __init__(self, win, provider="microsoft"):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(SETTINGS.rstrip("…"))
        self.resize(600, 460)
        v = QVBoxLayout(self)
        intro = QLabel("Open and save PDFs straight in OneDrive, SharePoint "
                       "or Google Drive. Your company registers its own "
                       "free app with Microsoft or Google once and types "
                       "its ID here; then each person only signs in.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.which = QComboBox()
        for p, info in cd.PROVIDERS.items():
            self.which.addItem(info["title"], p)
        self.which.setCurrentIndex(list(cd.PROVIDERS).index(provider))
        self.which.currentIndexChanged.connect(lambda _i: self._show())
        v.addWidget(self.which)
        f = QFormLayout()
        self.id_label = QLabel()
        self.cid = QLineEdit()
        self.extra_label = QLabel()
        self.extra = QLineEdit()
        f.addRow(self.id_label, self.cid)
        f.addRow(self.extra_label, self.extra)
        v.addLayout(f)
        self.steps = QLabel()
        self.steps.setWordWrap(True)
        self.steps.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.steps)
        site = QPushButton("Open the Registration Page")
        site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(
            cd.PROVIDERS[self.provider()]["register"])))
        v.addWidget(site, 0, Qt.AlignLeft)
        self.state = QLabel()
        self.state.setWordWrap(True)
        v.addWidget(self.state)
        h = QHBoxLayout()
        self.sign = QPushButton()
        self.sign.clicked.connect(self._sign)
        h.addWidget(self.sign)
        h.addStretch()
        v.addLayout(h)
        v.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.accept)
        v.addWidget(bb)
        self._shown = None
        self._show()

    def provider(self):
        return self.which.currentData()

    def keep(self):
        """Store what is typed for the service on show."""
        p = self._shown
        if not p:
            return
        from . import policy
        info = cd.PROVIDERS[p]
        if not policy.get(info["id_policy"]):
            cd.set_client_id(p, self.cid.text())
        if p == "microsoft":
            settings.set("onedrive_tenant", self.extra.text().strip())
        else:
            settings.set("gdrive_client_secret", self.extra.text().strip())

    def _show(self):
        self.keep()
        from . import policy
        p = self._shown = self.provider()
        info = cd.PROVIDERS[p]
        self.id_label.setText(info["id_name"])
        self.cid.setText(cd.client_id(p))
        fixed = bool(policy.get(info["id_policy"]))
        self.cid.setReadOnly(fixed)
        self.cid.setToolTip("Set by your IT department" if fixed else "")
        if p == "microsoft":
            self.extra_label.setText("Tenant (optional)")
            self.extra.setEchoMode(QLineEdit.Normal)
            self.extra.setText(settings.get("onedrive_tenant") or "")
            self.extra.setPlaceholderText("leave empty for any Microsoft "
                                          "account")
        else:
            self.extra_label.setText("Client secret")
            self.extra.setEchoMode(QLineEdit.Password)
            self.extra.setText(cd.google_secret())
            self.extra.setPlaceholderText("")
        self.steps.setText(STEPS[p])
        self._state()

    def _state(self):
        p = self.provider()
        if cd.signed_in(p):
            t = cd.load_tokens(p)
            who = t.get("name") or t.get("email") or "an account"
            if t.get("name") and t.get("email"):
                who = f"{t['name']} ({t['email']})"
            self.state.setText(f"Signed in as {who}.")
            self.sign.setText("Sign Out")
        else:
            self.state.setText("Not signed in.")
            self.sign.setText("Sign In…")

    def _sign(self):
        self.keep()
        p = self.provider()
        if cd.signed_in(p):
            cd.client(p).sign_out()
        elif not cd.client_id(p):
            _say(self, f"Type the {cd.PROVIDERS[p]['id_name']} first.")
        elif not _blocked(self):
            sign_in(self, p)
        self._state()

    def done(self, r):
        self.keep()
        super().done(r)


def cloud_settings(win, provider="microsoft"):
    if _blocked(win):
        return None
    d = SettingsDialog(win, provider)
    d.exec()
    return d
