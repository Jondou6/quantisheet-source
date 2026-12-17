"""Project > Model Cloud Link: set up the Model Cloud (APS) app, sign in,
pick the account, and send a bid PDF. RFIs, submittals and pay
applications are sent from their own records in the Project Center (Send
to Model Cloud). See mcloud.py."""
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QFileDialog, QFormLayout,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout)

from . import extnames, mcloud, policy

TITLE = "Model Cloud Link"


class AccDialog(QDialog):
    def __init__(self, parent=None, store=None):
        super().__init__(parent)
        self.store = store
        self._wait = None
        self.setWindowTitle(TITLE)
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        top = QLabel(
            "Send RFIs, submittal packages, pay applications and bids into "
            "a Model Cloud project. Model Cloud needs an app's Client ID "
            f"({extnames.MODEL_CLOUD_DEV_SITE}: a Desktop app, with the "
            f"Callback URL {mcloud.CALLBACK}), added by an account admin of "
            "the Model Cloud account you send to (Account Admin > Custom "
            "Integrations). Your sign-in stays on this computer.")
        top.setWordWrap(True)
        v.addWidget(top)
        f = QFormLayout()
        self.cid = QLineEdit(mcloud.client_id())
        self.secret = QLineEdit(mcloud._secret())
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setPlaceholderText("Only for a web app; leave empty for "
                                       "a Desktop app")
        f.addRow("Client ID", self.cid)
        f.addRow("Client Secret", self.secret)
        v.addLayout(f)
        row = QHBoxLayout()
        self.b_in = QPushButton("Sign In…")
        self.b_in.clicked.connect(lambda: self.sign_in())
        self.b_hub = QPushButton("Pick Account…")
        self.b_hub.clicked.connect(lambda: self.pick_hub())
        self.b_bid = QPushButton("Send a Bid PDF…")
        self.b_bid.clicked.connect(lambda: self.send_bid())
        self.b_out = QPushButton("Sign Out")
        self.b_out.clicked.connect(lambda: self.sign_out())
        for b in (self.b_in, self.b_hub, self.b_bid, self.b_out):
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.state = QLabel()
        self.state.setWordWrap(True)
        v.addWidget(self.state)
        how = QLabel("RFIs, submittals and pay applications: open one in "
                     "the Project Center and click <b>Send to Model Cloud "
                     "Build</b>.")
        how.setWordWrap(True)
        how.setObjectName("muted")
        v.addWidget(how)
        self.refresh()

    # ------------------------------------------------------------ state
    def refresh(self):
        on = mcloud.signed_in()
        hid, hname = mcloud.hub()
        bits = ["Signed in to Model Cloud." if on else "Not signed in."]
        if on:
            bits.append(f"Account: {hname}." if hid else
                        "Pick the account next.")
        if self.store is not None:
            pid, pname = mcloud.project_link(self.store)
            if pid:
                bits.append(f"This project sends to {pname}.")
        self.state.setText(" ".join(bits))
        self.b_hub.setEnabled(on)
        self.b_bid.setEnabled(on and bool(hid))
        self.b_out.setEnabled(on)
        if not policy.allowed("mcloud"):
            self.state.setText("Model Cloud Link is turned off by your "
                               "IT department (policy DisableModelCloud).")
            for b in (self.b_in, self.b_hub, self.b_bid):
                b.setEnabled(False)

    def _err(self, e):
        QMessageBox.warning(self, TITLE, str(e))

    # ------------------------------------------------------------ steps
    def sign_in(self, pasted=None, open_page=True):
        """Opens the Model Cloud's sign-in page and answers its callback on this
        computer; if that can't be answered, asks for the address the
        browser shows."""
        try:
            policy.check("mcloud")
            mcloud.configure(self.cid.text(), self.secret.text())
            url = mcloud.authorize_url()
        except (mcloud.ModelCloudError, policy.Blocked) as e:
            return self._err(e)
        if pasted is None:
            got = self._catch(url, open_page)
            if got is True:
                return self._signed_in()
            if isinstance(got, Exception):
                return self._err(got)
            pasted, ok = QInputDialog.getText(
                self, TITLE, "Sign in to Model Cloud in the browser page that "
                "opened. If the page after that doesn't say you're signed "
                "in, copy its address from the browser and paste it here.")
            if not ok:
                return None
        try:
            mcloud.finish_sign_in(pasted)
        except (mcloud.ModelCloudError, policy.Blocked) as e:
            return self._err(e)
        return self._signed_in()

    def _catch(self, url, open_page):
        """Wait (up to 5 minutes, the window still answering) for Model Cloud
        to send the browser back here. True, an error, or None."""
        from PySide6.QtCore import QEventLoop
        loop = QEventLoop()
        done = []

        def finish(res):
            done.append(res)

        try:
            self._wait = mcloud.wait_in_background(finish, timeout=300)
        except Exception as e:                            # noqa: BLE001
            return e
        if open_page:
            QDesktopServices.openUrl(QUrl(url))
        self.state.setText("Waiting for you to sign in to Model Cloud in the "
                           "browser…")
        t = QTimer(self)
        t.setInterval(200)
        t.timeout.connect(lambda: loop.quit() if done else None)
        t.start()
        loop.exec()
        t.stop()
        res = done[0] if done else None
        return True if res is True else (res if isinstance(res, Exception)
                                         else None)

    def _signed_in(self):
        self.refresh()
        if not mcloud.hub()[0]:
            self.pick_hub()
        return True

    def pick_hub(self, name=None):
        try:
            hs = mcloud.hubs()
        except (mcloud.ModelCloudError, policy.Blocked) as e:
            return self._err(e)
        if not hs:
            return self._err("This Model Cloud sign-in sees no Model Cloud "
                             "account. An account admin has to add the app "
                             "(Account Admin > Custom Integrations).")
        if name is None:
            if len(hs) == 1:
                name = hs[0]["name"]
            else:
                name, ok = QInputDialog.getItem(
                    self, TITLE, "Model Cloud account to send to:",
                    [h["name"] for h in hs], 0, False)
                if not ok:
                    return None
        h = next((h for h in hs if h["name"] == name), None)
        if h is None:
            return None
        mcloud.set_hub(h["id"], h["name"])
        self.refresh()
        return h

    def send_bid(self, path=None, project=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Bid or proposal PDF to send", "", "PDF (*.pdf)")
        if not path:
            return None
        try:
            ps = mcloud.projects()
            if not ps:
                return self._err("Your Model Cloud account has no "
                                 "projects you can see.")
            labels = [p["name"] for p in ps]
            if project is None:
                default = 0
                if self.store is not None:
                    pid = mcloud.project_link(self.store)[0]
                    default = next((i for i, p in enumerate(ps)
                                    if p["id"] == pid), 0)
                project, ok = QInputDialog.getItem(
                    self, TITLE, "Send the bid to which Model Cloud "
                    "project?", labels, default, False)
                if not ok:
                    return None
            p = ps[labels.index(project)]
            got = mcloud.send_document(p["id"], path, "bid")
        except (mcloud.ModelCloudError, policy.Blocked) as e:
            return self._err(e)
        QMessageBox.information(self, TITLE, f"Put {got['name']} in "
                                f"{p['name']}'s Files, in Project Files > "
                                f"{got['folder']}.")
        return got

    def sign_out(self):
        mcloud.sign_out()
        self.refresh()


def show(parent=None, store=None, modal=True):
    d = AccDialog(parent, store)
    if modal:
        d.exec()
    else:
        d.show()
    return d


def show_for_window(win, modal=False):
    """Model Cloud Link for the main window: with the Project Center
    project of the open file's folder, when it has one."""
    import os
    from .pm.store import ProjectStore
    store = None
    path = getattr(win, "_path", None)
    if path:
        d = os.path.dirname(os.path.abspath(path))
        for folder in (d, os.path.dirname(d)):
            if ProjectStore.exists(folder):
                try:
                    store = ProjectStore(folder)
                except Exception:                         # noqa: BLE001
                    store = None
                break
    return show(win, store, modal)
