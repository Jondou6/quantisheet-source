"""Project > GC Portal Link: set up the GC Portal app, sign in, pick the
company, and send a bid PDF. RFIs and pay applications are sent from
their own records in the Project Center (Send to GC Portal). See gcportal.py.
"""
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout)

from . import extnames, policy, gcportal

TITLE = "GC Portal Link"


class GCPortalDialog(QDialog):
    def __init__(self, parent=None, store=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle(TITLE)
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        top = QLabel(
            "Send RFIs, pay applications and bids into a GC Portal project. "
            "GC Portal needs an app's Client ID and Secret "
            f"({extnames.GC_PORTAL_DEV_SITE}), installed by a GC Portal company admin "
            "in the company you send to. Your sign-in stays on this "
            "computer.")
        top.setWordWrap(True)
        v.addWidget(top)
        f = QFormLayout()
        self.cid = QLineEdit(gcportal.client_id())
        self.secret = QLineEdit(gcportal._secret())
        self.secret.setEchoMode(QLineEdit.Password)
        self.env = QComboBox()
        self.env.addItems(list(gcportal.ENVS))
        self.env.setCurrentText(gcportal.env())
        f.addRow("Client ID", self.cid)
        f.addRow("Client Secret", self.secret)
        f.addRow("GC Portal", self.env)
        v.addLayout(f)
        row = QHBoxLayout()
        self.b_in = QPushButton("Sign In…")
        self.b_in.clicked.connect(lambda: self.sign_in())
        self.b_co = QPushButton("Pick Company…")
        self.b_co.clicked.connect(lambda: self.pick_company())
        self.b_bid = QPushButton("Send a Bid PDF…")
        self.b_bid.clicked.connect(lambda: self.send_bid())
        self.b_out = QPushButton("Sign Out")
        self.b_out.clicked.connect(lambda: self.sign_out())
        for b in (self.b_in, self.b_co, self.b_bid, self.b_out):
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.state = QLabel()
        self.state.setWordWrap(True)
        v.addWidget(self.state)
        how = QLabel("RFIs and pay applications: open one in the Project "
                     "Center and click <b>Send to GC Portal</b>.")
        how.setWordWrap(True)
        how.setObjectName("muted")
        v.addWidget(how)
        self.refresh()

    # ------------------------------------------------------------ state
    def refresh(self):
        on = gcportal.signed_in()
        cid, cname = gcportal.company()
        bits = ["Signed in to GC Portal" + (" (sandbox)" if gcportal.env() ==
                                          "sandbox" else "") if on else
                "Not signed in."]
        if on:
            bits.append(f"Company: {cname}." if cid else
                        "Pick the company next.")
        if self.store is not None:
            pid, pname = gcportal.project_link(self.store)
            if pid:
                bits.append(f"This project sends to {pname}.")
        self.state.setText(" ".join(bits))
        self.b_co.setEnabled(on)
        self.b_bid.setEnabled(on and bool(cid))
        self.b_out.setEnabled(on)
        if not policy.allowed("gcportal"):
            self.state.setText("GC Portal Link is turned off by your IT "
                               "department (policy DisableGCPortal).")
            for b in (self.b_in, self.b_co, self.b_bid):
                b.setEnabled(False)

    def _err(self, e):
        QMessageBox.warning(self, TITLE, str(e))

    # ------------------------------------------------------------ steps
    def sign_in(self, code=None, open_page=True):
        try:
            gcportal.configure(self.cid.text(), self.secret.text(),
                              self.env.currentText())
            url = gcportal.authorize_url()
        except gcportal.GCPortalError as e:
            return self._err(e)
        if code is None:
            if open_page:
                QDesktopServices.openUrl(QUrl(url))
            code, ok = QInputDialog.getText(
                self, TITLE, "Sign in to GC Portal in the browser page that "
                "opened. GC Portal then shows a code: paste it here.")
            if not ok:
                return None
        try:
            gcportal.finish_sign_in(code)
        except (gcportal.GCPortalError, policy.Blocked) as e:
            return self._err(e)
        self.refresh()
        if not gcportal.company()[0]:
            self.pick_company()
        return True

    def pick_company(self, name=None):
        try:
            cs = gcportal.companies()
        except (gcportal.GCPortalError, policy.Blocked) as e:
            return self._err(e)
        if not cs:
            return self._err("This GC Portal account belongs to no company.")
        if name is None:
            if len(cs) == 1:
                name = cs[0]["name"]
            else:
                name, ok = QInputDialog.getItem(
                    self, TITLE, "GC Portal company to send to:",
                    [c["name"] for c in cs], 0, False)
                if not ok:
                    return None
        c = next((c for c in cs if c["name"] == name), None)
        if c is None:
            return None
        gcportal.set_company(c["id"], c["name"])
        self.refresh()
        return c

    def send_bid(self, path=None, project=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Bid or proposal PDF to send", "", "PDF (*.pdf)")
        if not path:
            return None
        try:
            ps = gcportal.projects()
            if not ps:
                return self._err("Your GC Portal company has no projects you "
                                 "can see.")
            labels = [(f"{p['number']} - " if p["number"] else "") +
                      p["name"] for p in ps]
            if project is None:
                default = 0
                if self.store is not None:
                    pid = gcportal.project_link(self.store)[0]
                    default = next((i for i, p in enumerate(ps)
                                    if p["id"] == pid), 0)
                project, ok = QInputDialog.getItem(
                    self, TITLE, "Send the bid to which GC Portal project?",
                    labels, default, False)
                if not ok:
                    return None
            p = ps[labels.index(project)] if project in labels else \
                next(x for x in ps if x["name"] == project)
            got = gcportal.send_document(p["id"], path, "bid")
        except (gcportal.GCPortalError, policy.Blocked) as e:
            return self._err(e)
        QMessageBox.information(self, TITLE, f"Put {got['name']} in "
                                f"{p['name']}'s Documents, in "
                                f"{got['folder']}.")
        return got

    def sign_out(self):
        gcportal.sign_out()
        self.refresh()


def show(parent=None, store=None, modal=True):
    d = GCPortalDialog(parent, store)
    if modal:
        d.exec()
    else:
        d.show()
    return d


def track_opens(win, on=None):
    """Project > Track When Bid Invitations Are Opened (on by default):
    a 1x1 picture in the invitation tells your own hub when it was opened.
    Only on projects shared through your hub."""
    from . import settings
    if on is None:
        on = not settings.get("bid_track_opens", True)
    settings.set("bid_track_opens", bool(on))
    act = getattr(win, "track_opens_act", None)
    if act is not None:
        act.setChecked(bool(on))
    return bool(on)


def show_for_window(win, modal=False):
    """GC Portal Link for the main window: with the Project Center project of
    the open file's folder, when it has one."""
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
