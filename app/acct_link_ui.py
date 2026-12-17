"""Project Center > Accounting Link: the window for the live accounting
links (acct_books, acct_xero, acct_jobcost, acct_acumatica) and the Gusto
payroll report file (acct_gusto). Pick the accounting
program, sign in, pick the job there, Bring In Actual Costs."""
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from . import (acct_acumatica as acu, acct_gusto as gusto, acct_books as qbo,
               extnames,
               acct_jobcost as jobcost, acct_xero as xero, acctlink, policy,
               settings)
from .acctlink import LinkError

TITLE = "Accounting Link"
S_SYSTEM = "acctlink_system"
SYSTEMS = (("qbo", "Books Online"),
           ("jobcost", "Job Cost (read on this PC)"),
           ("acumatica", "Acumatica"),
           ("xero", "Xero"),
           ("gusto", "Gusto payroll (report file)"))


def _label(text):
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lab


def _secret():
    e = QLineEdit()
    e.setEchoMode(QLineEdit.Password)
    return e


class _Page(QWidget):
    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)

    def busy(self, fn):
        return self.dlg.busy(fn)

    def bring_in(self, since):
        raise NotImplementedError


class BooksPage(_Page):
    key = "qbo"

    def __init__(self, dlg, client=None, open_url=None):
        super().__init__(dlg)
        self.client = client or qbo.Client()
        self._open_url = open_url
        self._jobs = []
        self.v.addWidget(_label(
            "Costs marked for a customer or project in Books Online "
            "(bills, expenses, checks and vendor credits) come into this "
            "job's Direct Costs. It only reads from Books Online.<br><br>"
            f"<b>One-time setup:</b> at {extnames.BOOKS_DEV_SITE} create an app "
            "(free) with the Accounting scope, add the Redirect URI below "
            "to it, and copy its Client ID and Client Secret here. They "
            "stay on this computer, encrypted. Development keys work with "
            "the service's sandbox company; for your real books the "
            "service asks a short questionnaire before it gives "
            "Production keys."))
        form = QFormLayout()
        self.cid = QLineEdit(self.client.client_id)
        self.secret = _secret()
        self.secret.setText(self.client.secret)
        self.sandbox = QCheckBox("These are Development keys (the "
                                 "service's sandbox company)")
        self.sandbox.setChecked(self.client.sandbox)
        self.redirect = QLineEdit(self.client.redirect)
        form.addRow("Client ID:", self.cid)
        form.addRow("Client Secret:", self.secret)
        form.addRow("", self.sandbox)
        form.addRow("Redirect URI:", self.redirect)
        self.v.addLayout(form)
        row = QHBoxLayout()
        self.b_open = QPushButton("1. Open Books Online Sign-In…")
        self.b_open.clicked.connect(lambda: self.open_sign_in())
        row.addWidget(self.b_open)
        self.pasted = QLineEdit()
        self.pasted.setPlaceholderText(
            "2. Paste the address of the page you land on")
        row.addWidget(self.pasted, 1)
        self.b_finish = QPushButton("3. Finish Sign-In")
        self.b_finish.clicked.connect(lambda: self.finish_sign_in())
        row.addWidget(self.b_finish)
        self.v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Or a refresh token from the service's "
                             "OAuth Playground:"))
        self.token = _secret()
        row.addWidget(self.token, 1)
        row.addWidget(QLabel("Company ID:"))
        self.realm = QLineEdit(self.client.realm)
        self.realm.setMaximumWidth(170)
        row.addWidget(self.realm)
        self.b_token = QPushButton("Use Token")
        self.b_token.clicked.connect(lambda: self.use_token())
        row.addWidget(self.b_token)
        self.v.addLayout(row)
        self.state = _label("")
        self.v.addWidget(self.state)
        pick = QFormLayout()
        self.job = QComboBox()
        self.job.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.code_from = QComboBox()
        for key, text in (("auto", "Automatic (the item, class or account "
                           "that starts with a code)"),
                          ("item", "The product or service on the line"),
                          ("class", "The class on the line"),
                          ("account", "The account on the line")):
            self.code_from.addItem(text, key)
        i = self.code_from.findData(settings.get(qbo.S_CODE_FROM) or "auto")
        self.code_from.setCurrentIndex(max(0, i))
        pick.addRow("Customer or project:", self.job)
        pick.addRow("Cost code comes from:", self.code_from)
        self.v.addLayout(pick)
        row = QHBoxLayout()
        self.b_items = QPushButton("Save Item Costs as a Price List…")
        self.b_items.clicked.connect(lambda: self.save_items())
        row.addWidget(self.b_items)
        self.b_out = QPushButton("Sign Out")
        self.b_out.clicked.connect(lambda: self.sign_out())
        row.addWidget(self.b_out)
        row.addStretch()
        self.v.addLayout(row)
        self.v.addStretch()
        self.show_state()
        if self.client.signed_in:
            self.load_jobs()

    def _keys(self):
        c = self.client
        new = (self.cid.text().strip(), self.secret.text().strip(),
               self.sandbox.isChecked(),
               self.redirect.text().strip() or qbo.PLAYGROUND)
        changed = (c.client_id, c.secret, c.sandbox, c.redirect) != new
        c.client_id, c.secret, c.sandbox, c.redirect = new
        if not c._fixed_hosts:
            c.api = qbo.API[c.sandbox]
        if changed and c._save:
            c.save_keys()

    def show_state(self, name=""):
        on = self.client.signed_in
        self.state.setText(
            ("Signed in to Books Online" + (f": {name}." if name else "."))
            if on else "Not signed in.")
        for w in (self.job, self.code_from, self.b_items, self.b_out):
            w.setEnabled(on)

    def open_sign_in(self):
        self._keys()
        try:
            url = self.client.authorize_url()
        except LinkError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        if self._open_url:
            self._open_url(url)
        else:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(url))
        self.state.setText(
            "Sign in on the page that opened and choose Connect. Then copy "
            "the whole address from the browser's address bar (it has "
            "code= in it) and paste it here.")
        return url

    def _signed_in(self):
        self.pasted.clear()
        self.token.clear()
        self.realm.setText(self.client.realm)
        self.load_jobs()
        return True

    def finish_sign_in(self):
        self._keys()
        if self.busy(lambda: self.client.finish(self.pasted.text(),
                                                self.realm.text())):
            return self._signed_in()
        return False

    def use_token(self):
        self._keys()
        if self.busy(lambda: self.client.use_refresh_token(
                self.token.text(), self.realm.text())):
            return self._signed_in()
        return False

    def sign_out(self):
        self.client.sign_out()
        self.job.clear()
        self._jobs = []
        self.show_state()

    def load_jobs(self):
        got = self.busy(lambda: (self.client.jobs(),
                                 self.client.company_name()))
        if got is None:
            self.show_state()
            return
        self._jobs, name = got
        linked = self.dlg.linked("qbo")
        self.job.clear()
        for j in self._jobs:
            self.job.addItem(j["name"] + ("  (project)" if j["project"]
                                          else ""), j["id"])
        i = self.job.findData(linked)
        self.job.setCurrentIndex(max(0, i) if self.job.count() else -1)
        self.show_state(name)

    def bring_in(self, since):
        jid = self.job.currentData()
        if jid is None:
            raise LinkError("Sign in and pick the customer or project "
                            "first.")
        how = self.code_from.currentData()
        rows, notes = self.client.cost_rows(jid, self._jobs, since, how)
        if self.client._save:
            settings.set(qbo.S_CODE_FROM, how)
        res = acctlink.bring_in(self.dlg.store, rows, "Books Online")
        res["notes"] = notes
        return res, "Books Online", jid, self.job.currentText()

    def save_items(self, path=None):
        got = self.busy(lambda: (self.client.items(),
                                 self.client.company_name()))
        if got is None:
            return None
        (items, blank), company = got
        if not items:
            QMessageBox.information(
                self, TITLE, "No product or service in Books Online has a "
                "purchase cost, so there is nothing to put in a price "
                "list.")
            return None
        if not path:
            import os
            path, _ = QFileDialog.getSaveFileName(
                self, "Save the price list", os.path.join(
                    settings.DIR, "Books Online items.json"), "JSON (*.json)")
            if not path:
                return None
        from .estimating import supplier_prices as sp
        try:
            out, _bak = sp._save(qbo.price_list(items, company), path,
                                 overwrite=True)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        msg = (f"{len(items)} item(s) with their purchase cost saved as a "
               "supplier price list. Use it in Estimating Tools > Material "
               "Order List and when linking cost items.")
        if blank:
            msg += f" {blank} item(s) have no purchase cost and were left out."
        self.dlg.result.setText(msg)
        return out


class JobCostPage(_Page):
    key = "jobcost"

    def __init__(self, dlg, run=None, sources=None):
        super().__init__(dlg)
        self._run = run
        ok = jobcost.available() or run is not None
        self.v.addWidget(_label(
            "Reads this job's cost transactions straight from the job "
            "cost accounting program on this PC, through the data "
            "source its setup made for its reports. No export file, no "
            "internet, and it only reads. Estimates, commitments and "
            "billing stay out." + (
                "" if ok else
                "<br><br><b>This works on Windows, on a PC where the job "
                "cost program is installed.</b> On this computer, export "
                "the job cost transactions from it and use Project Center > "
                "Import Actual Costs from Accounting.")))
        form = QFormLayout()
        self.source = QComboBox()
        self.source.addItem("(type the program's data folder below)", "")
        for s in (jobcost.data_sources() if sources is None else sources):
            self.source.addItem(
                f"{s['name']}  [{s['driver']}"
                + (f", {s['bits']}-bit" if s["bits"] else "") + "]",
                s["name"])
        saved = settings.get(jobcost.S_SOURCE)
        i = self.source.findData(saved) if saved else -1
        if i < 0:
            i = next((n for n in range(1, self.source.count())
                      if jobcost.is_jobcost({"name": self.source.itemText(n),
                                             "driver": ""})), 0)
        self.source.setCurrentIndex(i)
        self.folder = QLineEdit(settings.get(jobcost.S_FOLDER) or "")
        self.folder.setPlaceholderText("e.g. " + extnames.JOBCOST_FOLDER_EXAMPLE
                                       + "\\Your Company")
        self.user = QLineEdit(settings.get(jobcost.S_USER) or "")
        self.password = _secret()
        self.password.setPlaceholderText("only if the program asks you to sign in; "
                                         "not saved")
        self.job = QLineEdit(str((getattr(dlg.store, "data", None) or {})
                                 .get("number") or dlg.linked("jobcost")
                                 or ""))
        self.table = QLineEdit(settings.get(jobcost.S_TABLE) or "")
        self.table.setPlaceholderText(jobcost.TABLE)
        form.addRow("Data source:", self.source)
        form.addRow("or data folder:", self.folder)
        form.addRow("User name:", self.user)
        form.addRow("Password:", self.password)
        form.addRow("Job number there:", self.job)
        form.addRow("Table:", self.table)
        self.v.addLayout(form)
        self.v.addStretch()
        for w in (self.source, self.folder, self.user, self.password,
                  self.job, self.table):
            w.setEnabled(ok)

    def bring_in(self, since):
        job = self.job.text().strip()
        src = self.source.currentData() or ""
        head, rows = jobcost.read_table(
            job, source=src, folder=self.folder.text(),
            user=self.user.text(), password=self.password.text(),
            table=self.table.text(), run=self._run)
        settings.set(jobcost.S_SOURCE, src)
        settings.set(jobcost.S_FOLDER, self.folder.text().strip())
        settings.set(jobcost.S_USER, self.user.text().strip())
        settings.set(jobcost.S_TABLE, self.table.text().strip())
        if not rows:
            raise LinkError(f"The job cost program has no job cost "
                            f"transactions for job {job}. Type the job's "
                            "number just as it "
                            "shows it, dashes included.")
        res = jobcost.bring_in(self.dlg.store, head, rows, since)
        return res, jobcost.NAME, job, job


class AcumaticaPage(_Page):
    key = "acumatica"

    def __init__(self, dlg, client=None):
        super().__init__(dlg)
        self.client = client or acu.Client()
        self.v.addWidget(_label(
            "Released AP bill lines marked for a project in Acumatica come "
            "into this job's Direct Costs, with the cost code, quantity "
            "and unit. It only reads, and signs out of Acumatica after "
            "every read.<br><br>No keys to set up: type the address you "
            "sign in to Acumatica at, and an Acumatica user that may see "
            "Projects and Bills. New in this version: built from "
            "Acumatica's published guide and not yet tried against a real "
            "Acumatica site, so check the first import against a report."))
        form = QFormLayout()
        self.url = QLineEdit(self.client.url)
        self.url.setPlaceholderText("https://yourcompany.acumatica.com")
        self.user = QLineEdit(self.client.user)
        self.password = _secret()
        self.password.setText(self.client.password)
        self.keep = QCheckBox("Keep the password on this computer "
                              "(encrypted)")
        self.keep.setChecked(bool(self.client.password))
        self.tenant = QLineEdit(self.client.tenant)
        self.tenant.setPlaceholderText("only if your site has more than "
                                       "one company")
        self.branch = QLineEdit(self.client.branch)
        self.branch.setPlaceholderText("optional")
        form.addRow("Site address:", self.url)
        form.addRow("User name:", self.user)
        form.addRow("Password:", self.password)
        form.addRow("", self.keep)
        form.addRow("Tenant:", self.tenant)
        form.addRow("Branch:", self.branch)
        self.v.addLayout(form)
        row = QHBoxLayout()
        self.b_list = QPushButton("Sign In and List Projects")
        self.b_list.clicked.connect(lambda: self.load_projects())
        row.addWidget(self.b_list)
        self.project = QComboBox()
        row.addWidget(self.project, 1)
        self.v.addLayout(row)
        self.state = _label("")
        self.v.addWidget(self.state)
        self.v.addStretch()

    def _keys(self):
        c = self.client
        c.url = acu.clean_url(self.url.text())
        c.user, c.password = self.user.text().strip(), self.password.text()
        c.tenant = self.tenant.text().strip()
        c.branch = self.branch.text().strip()
        self.url.setText(c.url)
        if c._save:
            c.save_keys(keep_password=self.keep.isChecked())

    def load_projects(self):
        self._keys()

        def go():
            with self.client:
                return self.client.projects()
        ps = self.busy(go)
        if ps is None:
            return None
        linked = self.dlg.linked("acumatica")
        self.project.clear()
        for p in ps:
            self.project.addItem(f"{p['id']}  {p['name']}".strip(), p["id"])
        i = self.project.findData(linked)
        self.project.setCurrentIndex(max(0, i) if ps else -1)
        self.state.setText(f"{len(ps)} project(s) in Acumatica.")
        return ps

    def bring_in(self, since):
        pid = self.project.currentData()
        if pid is None:
            raise LinkError("Click Sign In and List Projects, then pick "
                            "the project.")
        self._keys()
        with self.client:
            rows, notes = self.client.cost_rows(pid, since)
        res = acctlink.bring_in(self.dlg.store, rows, "Acumatica")
        res["notes"] = notes
        return res, "Acumatica", pid, self.project.currentText()


class XeroPage(_Page):
    key = "xero"

    def __init__(self, dlg, client=None, open_url=None):
        super().__init__(dlg)
        self.client = client or xero.Client()
        self._open_url = open_url
        self.v.addWidget(_label(
            "Bills (accounts payable invoices) and spend money lines in "
            "Xero that carry this job's tracking option (such as Job: "
            "Smith Kitchen) come into this job's Direct Costs. It only "
            "reads from Xero.<br><br><b>One-time setup:</b> at "
            "developer.xero.com create a Web app, add the Redirect URI "
            "below to it (http://localhost:5050/callback is fine), and "
            "copy its Client ID and Client Secret here. They stay on this "
            "computer, encrypted. Xero lets a company's own app connect "
            "free to a few organisations."))
        form = QFormLayout()
        self.cid = QLineEdit(self.client.client_id)
        self.secret = _secret()
        self.secret.setText(self.client.secret)
        self.redirect = QLineEdit(self.client.redirect)
        self.scope = QLineEdit(self.client.scope)
        form.addRow("Client ID:", self.cid)
        form.addRow("Client Secret:", self.secret)
        form.addRow("Redirect URI:", self.redirect)
        form.addRow("Scopes:", self.scope)
        self.v.addLayout(form)
        row = QHBoxLayout()
        b = QPushButton("1. Open Xero Sign-In…")
        b.clicked.connect(lambda: self.open_sign_in())
        row.addWidget(b)
        self.pasted = QLineEdit()
        self.pasted.setPlaceholderText(
            "2. Paste the address of the page you land on")
        row.addWidget(self.pasted, 1)
        b = QPushButton("3. Finish Sign-In")
        b.clicked.connect(lambda: self.finish_sign_in())
        row.addWidget(b)
        self.v.addLayout(row)
        self.state = _label("")
        self.v.addWidget(self.state)
        pick = QFormLayout()
        self.org = QComboBox()
        self.org.activated.connect(lambda _i: self.pick_org())
        self.job = QComboBox()
        self.job.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.code_from = QComboBox()
        for key, text in (("auto", "Automatic (the item or account that "
                           "starts with a code)"),
                          ("item", "The item on the line"),
                          ("account", "The account on the line")):
            self.code_from.addItem(text, key)
        pick.addRow("Organisation:", self.org)
        pick.addRow("Job (tracking option):", self.job)
        pick.addRow("Cost code comes from:", self.code_from)
        self.v.addLayout(pick)
        row = QHBoxLayout()
        self.b_out = QPushButton("Sign Out")
        self.b_out.clicked.connect(lambda: self.sign_out())
        row.addWidget(self.b_out)
        row.addStretch()
        self.v.addLayout(row)
        self.v.addStretch()
        self.show_state()
        if self.client.signed_in:
            self.load_jobs()

    def _keys(self):
        c = self.client
        new = (self.cid.text().strip(), self.secret.text().strip(),
               self.redirect.text().strip() or xero.REDIRECT,
               " ".join(self.scope.text().split()) or xero.SCOPE)
        changed = (c.client_id, c.secret, c.redirect, c.scope) != new
        c.client_id, c.secret, c.redirect, c.scope = new
        if changed and c._save:
            c.save_keys()

    def show_state(self):
        on = self.client.signed_in
        self.state.setText(f"Signed in to Xero: {self.client.tenant_name}."
                           if on else "Not signed in.")
        for w in (self.org, self.job, self.code_from, self.b_out):
            w.setEnabled(on)

    def open_sign_in(self):
        self._keys()
        try:
            url = self.client.authorize_url()
        except LinkError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        if self._open_url:
            self._open_url(url)
        else:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(url))
        self.state.setText(
            "Sign in on the page that opened, pick the organisation and "
            "choose Allow access. The browser then shows a page that "
            "doesn't load: copy its whole address (it has code= in it) "
            "and paste it here.")
        return url

    def finish_sign_in(self):
        self._keys()
        if self.busy(lambda: self.client.finish(self.pasted.text())):
            self.pasted.clear()
            self.load_jobs()
            return True
        return False

    def pick_org(self):
        tid = self.org.currentData()
        if tid and tid != self.client.tenant:
            self.client.use_organisation(tid)
            self.load_jobs()

    def sign_out(self):
        self.client.sign_out()
        self.job.clear()
        self.org.clear()
        self.show_state()

    def load_jobs(self):
        got = self.busy(lambda: self.client.jobs())
        if got is None:
            self.show_state()
            return
        self.org.clear()
        for o in self.client.tokens.get("orgs") or []:
            self.org.addItem(o["name"], o["id"])
        self.org.setCurrentIndex(max(0, self.org.findData(
            self.client.tenant)))
        self.job.clear()
        for j in got:
            self.job.addItem(j["name"], j["id"])
        i = self.job.findData(self.dlg.linked("xero"))
        self.job.setCurrentIndex(max(0, i) if self.job.count() else -1)
        self.show_state()
        if not got:
            self.state.setText(self.state.text() + " This organisation has "
                               "no tracking categories: in Xero, add one "
                               "(such as Job) with an option for each job "
                               "and pick it on each cost line.")

    def bring_in(self, since):
        jid = self.job.currentData()
        if not jid:
            raise LinkError("Sign in and pick the job's tracking option "
                            "first.")
        rows, notes = self.client.cost_rows(jid, since,
                                            self.code_from.currentData())
        res = acctlink.bring_in(self.dlg.store, rows, "Xero")
        res["notes"] = notes
        return res, "Xero", jid, self.job.currentText()


class GustoPage(_Page):
    key = "gusto"

    def __init__(self, dlg):
        super().__init__(dlg)
        self.report = None
        self.v.addWidget(_label(
            "Labor from Gusto payroll comes into this job's Direct Costs "
            "as Labor: one cost per employee per pay date, with the hours. "
            "Gusto opens its own connection only to apps it has approved "
            "as partners, so this reads the report Gusto saves for you: in "
            "Gusto, <b>Reports &gt; Payroll Journal</b> (or a labor cost by "
            "project report if Gusto's time tracking puts hours on "
            "projects), <b>Export CSV</b>. Bringing in the same or a later "
            "file again updates and never doubles. Social security, bank "
            "and pay-rate columns are never read."))
        row = QHBoxLayout()
        b = QPushButton("Choose the Report File…")
        b.clicked.connect(lambda: self.choose())
        row.addWidget(b)
        self.file = _label("No file chosen.")
        row.addWidget(self.file, 1)
        self.v.addLayout(row)
        form = QFormLayout()
        self.project = QComboBox()
        self.code = QLineEdit(settings.get("gusto_cost_code") or "Labor")
        self.employer = QCheckBox("Add employer taxes and company-paid "
                                  "benefits (the true cost of the hour)")
        self.employer.setChecked(True)
        form.addRow("Rows for this job:", self.project)
        form.addRow("Cost code:", self.code)
        form.addRow("", self.employer)
        self.v.addLayout(form)
        self.v.addStretch()

    def choose(self, path=None):
        import os
        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self, "Gusto payroll report", settings.last_dir(),
                "CSV files (*.csv)")
            if not path:
                return None
        try:
            with open(path, "rb") as f:
                self.report = gusto.read(f.read())
        except (OSError, gusto.GustoError) as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        self.file.setText(f"{os.path.basename(path)}: "
                          f"{len(self.report['rows'])} row(s).")
        self.project.clear()
        self.project.addItem("Every row (the whole file is this job)", "")
        for p in self.report["projects"]:
            self.project.addItem(p, p)
        if self.report["projects"]:
            want = str(self.dlg.linked("gusto") or "")
            i = self.project.findData(want)
            self.project.setCurrentIndex(max(0, i))
        return self.report

    def bring_in(self, since):
        if not self.report:
            raise LinkError("Choose the Gusto payroll report file first.")
        proj = self.project.currentData() or ""
        rows, notes = gusto.cost_rows(self.report, proj,
                                      self.code.text().strip() or "Labor",
                                      self.employer.isChecked())
        if since:
            rows = [r for r in rows if r[0] >= since]
        settings.set("gusto_cost_code", self.code.text().strip() or "Labor")
        if not rows:
            raise LinkError("The file has no payroll for "
                            + (f"\"{proj}\"" if proj else "this job")
                            + (f" from {since}" if since else "") + ".")
        res = acctlink.bring_in(self.dlg.store, rows, "Gusto")
        res["notes"] = notes
        return res, "Gusto", proj, proj or "every row"


class AccountingLinkDialog(QDialog):
    def __init__(self, center, books_client=None, acu_client=None,
                 jobcost_run=None, jobcost_sources=None, open_url=None,
                 xero_client=None):
        super().__init__(center)
        self.center = center
        self.store = center.store
        self.setWindowTitle(TITLE)
        self.resize(760, 640)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        lab = QLabel("Accounting &program:")
        self.system = QComboBox()
        lab.setBuddy(self.system)
        for key, text in SYSTEMS:
            self.system.addItem(text, key)
        top.addWidget(lab)
        top.addWidget(self.system, 1)
        v.addLayout(top)
        self.stack = QStackedWidget()
        self.pages = {
            "qbo": BooksPage(self, books_client, open_url),
            "jobcost": JobCostPage(self, jobcost_run, jobcost_sources),
            "acumatica": AcumaticaPage(self, acu_client),
            "xero": XeroPage(self, xero_client, open_url),
            "gusto": GustoPage(self)}
        for key, _t in SYSTEMS:
            self.stack.addWidget(self.pages[key])
        v.addWidget(self.stack, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Only costs dated from:"))
        self.since = QLineEdit()
        self.since.setPlaceholderText("YYYY-MM-DD (blank: all)")
        self.since.setMaximumWidth(190)
        row.addWidget(self.since)
        self.b_go = QPushButton("Bring In Actual Costs")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(lambda: self.bring_in())
        row.addWidget(self.b_go)
        row.addStretch()
        v.addLayout(row)
        self.result = _label("")
        v.addWidget(self.result)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.system.currentIndexChanged.connect(self.stack.setCurrentIndex)
        was = (self.store.setting("acctlink") or {}).get("system") or \
            settings.get(S_SYSTEM)
        self.system.setCurrentIndex(max(0, self.system.findData(was)))

    def linked(self, system):
        """The job picked for this project last time, for that program."""
        link = self.store.setting("acctlink") or {}
        return link.get("job") if link.get("system") == system else None

    def busy(self, fn):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return fn()
        except (LinkError, policy.Blocked) as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, TITLE, str(e))
            return None
        finally:
            QApplication.restoreOverrideCursor()

    def bring_in(self):
        since = self.since.text().strip()
        if since and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
            QMessageBox.information(self, TITLE, "Type the date as "
                                    "YYYY-MM-DD, such as 2026-12-01, or "
                                    "leave it blank.")
            return None
        page = self.stack.currentWidget()
        got = self.busy(lambda: page.bring_in(since))
        if got is None:
            return None
        res, what, job, name = got
        self.store.set_setting("acctlink", {"system": page.key, "job": job,
                                            "name": name})
        settings.set(S_SYSTEM, page.key)
        lines = [acctlink.summary(res, what)]
        lines += list(res.get("notes") or [])
        problems = res.get("problems") or []
        lines += problems[:10]
        if len(problems) > 10:
            lines.append(f"…and {len(problems) - 10} more.")
        self.result.setText("<br>".join(lines))
        try:
            self.center.home_dirty = True
            if res["added"] or res["updated"]:
                self.center.show_tool("cost")
        except Exception:                                 # noqa: BLE001
            pass
        return res


def open_dialog(center):
    dlg = AccountingLinkDialog(center)
    dlg.exec()
    return dlg
