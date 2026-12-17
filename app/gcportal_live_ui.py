"""Project Center > GC Portal Sign-In and Sync: the window for the live
GC Portal link (gcportal_live)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout)

from . import extnames, gcportal_live as api, settings

TITLE = "GC Portal Sign-In and Sync"


class GCPortalLiveDialog(QDialog):
    def __init__(self, center, client=None, open_url=None):
        super().__init__(center)
        self.center = center
        self.store = center.store
        self.client = client or api.Client()
        self._open_url = open_url
        self.setWindowTitle(TITLE)
        self.resize(620, 480)
        v = QVBoxLayout(self)
        intro = QLabel(
            "For a job the owner or GC runs in the GC Portal. Sign in with "
            "your company's own GC Portal app keys (the same sign-in as "
            "Project > GC Portal Link), pick the project, and its "
            "RFIs and Submittals come into this job. It only reads from "
            "GC Portal.<br><br><b>One-time setup:</b> at "
            f"{extnames.GC_PORTAL_DEV_SITE} create an app (free), add the redirect "
            f"<tt>{api.OOB}</tt>, and copy its Client ID and Client Secret "
            "here. They stay on this computer, encrypted.")
        intro.setWordWrap(True)
        intro.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(intro)
        form = QFormLayout()
        self.cid = QLineEdit(self.client.client_id)
        self.secret = QLineEdit(self.client.secret)
        self.secret.setEchoMode(QLineEdit.Password)
        self.sandbox = QCheckBox("Use the GC Portal's developer sandbox (for "
                                 "testing)")
        self.sandbox.setChecked(self.client.sandbox)
        form.addRow("Client ID:", self.cid)
        form.addRow("Client Secret:", self.secret)
        form.addRow("", self.sandbox)
        v.addLayout(form)
        row = QHBoxLayout()
        self.b_open = QPushButton("1. Open GC Portal Sign-In…")
        self.b_open.clicked.connect(lambda: self.open_sign_in())
        row.addWidget(self.b_open)
        self.code = QLineEdit()
        self.code.setPlaceholderText("2. Paste the code GC Portal shows")
        row.addWidget(self.code, 1)
        self.b_code = QPushButton("3. Finish Sign-In")
        self.b_code.clicked.connect(lambda: self.finish_sign_in())
        row.addWidget(self.b_code)
        v.addLayout(row)
        self.state = QLabel()
        self.state.setWordWrap(True)
        v.addWidget(self.state)
        pick = QFormLayout()
        self.company = QComboBox()
        self.company.currentIndexChanged.connect(lambda _i: self.load_projects())
        self.project = QComboBox()
        pick.addRow("Company:", self.company)
        pick.addRow("Project:", self.project)
        v.addLayout(pick)
        row = QHBoxLayout()
        self.b_sync = QPushButton("Bring In RFIs and Submittals")
        self.b_sync.clicked.connect(lambda: self.sync())
        row.addWidget(self.b_sync)
        self.b_out = QPushButton("Sign Out")
        self.b_out.clicked.connect(lambda: self.sign_out())
        row.addWidget(self.b_out)
        row.addStretch()
        v.addLayout(row)
        self.result = QLabel()
        self.result.setWordWrap(True)
        v.addWidget(self.result)
        v.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._show_state()
        if self.client.signed_in:
            self.load_companies()

    # ---- helpers ---------------------------------------------------------
    def _keys(self):
        """Take the typed keys into the client and keep them."""
        c = self.client
        changed = (c.client_id, c.secret, c.sandbox) != (
            self.cid.text().strip(), self.secret.text().strip(),
            self.sandbox.isChecked())
        c.client_id = self.cid.text().strip()
        c.secret = self.secret.text().strip()
        c.sandbox = self.sandbox.isChecked()
        if not c._fixed_hosts:
            c.login, c.api = api.HOSTS[c.sandbox]
        if changed and c._save:
            c.save_keys()

    def _busy(self, fn):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return fn()
        except (api.GCPortalLiveError, api.policy.Blocked) as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, TITLE, str(e))
            return None
        finally:
            QApplication.restoreOverrideCursor()

    def _show_state(self):
        on = self.client.signed_in
        self.state.setText("Signed in to GC Portal." if on else
                           "Not signed in.")
        for w in (self.company, self.project, self.b_sync, self.b_out):
            w.setEnabled(on)

    # ---- steps -----------------------------------------------------------
    def open_sign_in(self):
        self._keys()
        try:
            url = self.client.authorize_url()
        except api.GCPortalLiveError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        if self._open_url:
            self._open_url(url)
        else:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(url))
        self.state.setText("Sign in on the page that opened, allow access, "
                           "then paste the code here.")
        return url

    def finish_sign_in(self):
        self._keys()
        if self._busy(lambda: self.client.exchange(self.code.text())):
            self.code.clear()
            self._show_state()
            self.load_companies()
            return True
        return False

    def sign_out(self):
        self.client.sign_out()
        self.company.clear()
        self.project.clear()
        self._show_state()

    def load_companies(self):
        cs = self._busy(self.client.companies)
        if cs is None:
            self._show_state()
            return
        saved = (settings.get(api.S_COMPANY) or {}).get("id")
        self.company.blockSignals(True)
        self.company.clear()
        for c in cs:
            self.company.addItem(c["name"] or str(c["id"]), c["id"])
        i = self.company.findData(saved)
        self.company.setCurrentIndex(max(0, i))
        self.company.blockSignals(False)
        self.load_projects()

    def load_projects(self):
        self.project.clear()
        cid = self.company.currentData()
        if cid is None:
            return
        ps = self._busy(lambda: self.client.projects(cid))
        linked = (self.store.setting("gcportal_live") or {}).get("project")
        for p in ps or []:
            label = (f"{p['number']}  " if p["number"] else "") + p["name"]
            self.project.addItem(label, p["id"])
        i = self.project.findData(linked)
        self.project.setCurrentIndex(max(0, i) if self.project.count()
                                     else -1)

    def sync(self):
        cid, pid = self.company.currentData(), self.project.currentData()
        if cid is None or pid is None:
            QMessageBox.information(self, TITLE, "Pick the company and the "
                                    "project first.")
            return None
        res = self._busy(lambda: api.sync(self.client, self.store, cid, pid))
        if res is None:
            return None
        if self.client._save:
            settings.set(api.S_COMPANY,
                         {"id": cid, "name": self.company.currentText()})
        self.store.set_setting("gcportal_live", {
            "company": cid, "project": pid,
            "name": self.project.currentText()})
        lines = []
        for kind, word in (("rfi", "RFIs"), ("submittal", "Submittals")):
            r = res.get(kind)
            lines.append(f"{word}: {r[0]} added, {r[1]} updated."
                         if isinstance(r, tuple) else f"{word}: {r}")
        self.result.setText("<br>".join(lines))
        try:
            self.center.home_dirty = True
        except Exception:                                 # noqa: BLE001
            pass
        return res


def open_dialog(center):
    from . import policy
    try:
        policy.check("gcportal", extnames.GC_PORTAL_ENVS["production"][1])
    except policy.Blocked as e:
        QMessageBox.information(center, TITLE, str(e))
        return None
    dlg = GCPortalLiveDialog(center)
    dlg.exec()
    return dlg
