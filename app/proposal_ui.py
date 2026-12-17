"""Create Proposal dialog."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from . import proposal


def _text(value="", height=70):
    t = QPlainTextEdit(value)
    t.setFixedHeight(height)
    return t


class ProposalDialog(QDialog):
    def __init__(self, doc, parent=None, page=None, warning=None):
        super().__init__(parent)
        self.setWindowTitle("Create Proposal")
        self.resize(700, 600)
        self.doc = doc
        self.page = page
        data = proposal.read(doc)
        comp = proposal.company()
        lay = QVBoxLayout(self)
        # a warning shown in the dialog, not as a second modal box before
        # it (review 0.12.35 #20: a stacked modal could hang a sweep)
        self.warning_label = None
        if warning:
            self.warning_label = QLabel(warning)
            self.warning_label.setWordWrap(True)
            self.warning_label.setStyleSheet(
                "QLabel { background: #fff4ce; color: #5c4400; "
                "border: 1px solid #e0c060; padding: 6px; }")
            lay.addWidget(self.warning_label)
        tabs = QTabWidget()
        lay.addWidget(tabs)

        # --- your company (saved once, used on every proposal) ---
        w = QWidget()
        f = QFormLayout(w)
        self.c = {}
        for key, label in (("name", "Company"), ("phone", "Phone"),
                           ("email", "Email"), ("website", "Website"),
                           ("license", "License no."),
                           ("signer", "Signed by"), ("title", "Title")):
            self.c[key] = QLineEdit(comp.get(key, ""))
            f.addRow(label + ":", self.c[key])
        self.c["address"] = _text(comp.get("address", ""), 54)
        f.insertRow(1, "Address:", self.c["address"])
        row = QHBoxLayout()
        self.c["logo"] = QLineEdit(comp.get("logo", ""))
        self.c["logo"].setPlaceholderText("PNG or JPG file (optional)")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._logo)
        row.addWidget(self.c["logo"])
        row.addWidget(browse)
        f.addRow("Logo:", row)
        f.addRow(QLabel("<small>Saved for all your proposals.</small>"))
        tabs.addTab(w, "Your Company")

        # --- client and project ---
        w = QWidget()
        f = QFormLayout(w)
        self.d = {}
        for key, label in (("client", "Client"), ("attention", "Attention"),
                           ("project", "Project"), ("number", "Proposal no.")):
            self.d[key] = QLineEdit(str(data.get(key, "")))
            f.addRow(label + ":", self.d[key])
        self.d["client_address"] = _text(data.get("client_address", ""), 54)
        f.insertRow(2, "Client address:", self.d["client_address"])
        self.d["project_address"] = _text(data.get("project_address", ""), 54)
        f.insertRow(4, "Project address:", self.d["project_address"])
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        from PySide6.QtCore import QDate
        d = QDate.fromString(str(data.get("date", "")), "yyyy-MM-dd")
        self.date.setDate(d if d.isValid() else QDate.currentDate())
        f.addRow("Date:", self.date)
        self.valid = QSpinBox()
        self.valid.setRange(1, 365)
        self.valid.setValue(int(proposal._num(data.get("valid_days"), 30)))
        self.valid.setSuffix(" days")
        f.addRow("Valid for:", self.valid)
        tabs.addTab(w, "Client && Project")
        self._job_info_tab(tabs, data)

        # --- pricing ---
        w = QWidget()
        f = QFormLayout(w)
        self.detail = QComboBox()
        for k, label in proposal.DETAIL.items():
            self.detail.addItem(label, k)
        self.detail.setCurrentIndex(
            max(0, list(proposal.DETAIL).index(data.get("detail", "trade"))
                if data.get("detail") in proposal.DETAIL else 0))
        f.addRow("Show prices:", self.detail)
        self.pct = {}
        for key, label in (("tax", "Sales tax on materials"),
                           ("overhead", "Overhead"), ("profit", "Profit")):
            s = QDoubleSpinBox()
            s.setRange(0, 100)
            s.setDecimals(2)
            s.setSuffix(" %")
            s.setValue(proposal._num(data.get(key)))
            s.valueChanged.connect(self._update_total)
            self.pct[key] = s
            f.addRow(label + ":", s)
        more = QPushButton("Bid Build-up…")
        more.setToolTip("General conditions, insurance, contingency, "
                        "escalation, bond, trade margins and front-loading")
        more.clicked.connect(lambda: self.build_up())
        f.addRow("More markups:", more)
        self.extra = {}
        self.breakdown = QCheckBox("Show material, labor and every markup "
                                   "on the proposal")
        self.breakdown.setChecked(bool(data.get("show_breakdown")))
        f.addRow(self.breakdown)
        self.summary = QLabel("")
        self.summary.setTextFormat(Qt.RichText)
        f.addRow(self.summary)
        tabs.addTab(w, "Pricing")

        # --- wording ---
        w = QWidget()
        f = QFormLayout(w)
        self.t = {}
        for key, label, h in (("scope", "Scope of work", 70),
                              ("qualifications",
                               "Qualifications (one per line)", 60),
                              ("inclusions", "Inclusions (one per line)", 70),
                              ("exclusions", "Exclusions (one per line)", 90),
                              ("terms", "Terms", 70)):
            self.t[key] = _text(data.get(key, ""), h)
            f.addRow(label + ":", self.t[key])
        self.notes = QCheckBox("Add what the takeoff assumed to the "
                               "qualifications")
        self.notes.setChecked(bool(data.get("takeoff_notes", True)))
        found = proposal.takeoff_notes(self.doc)
        self.notes.setToolTip("\n".join(found) if found else
                              "Nothing to add for this takeoff yet.")
        f.addRow(self.notes)
        self.sched = QCheckBox("Show a rough schedule from the estimate's "
                               "labor hours, crew of")
        self.sched.setChecked(bool(data.get("show_schedule")))
        self.crew = QSpinBox()
        self.crew.setRange(1, 200)
        self.crew.setValue(int(proposal._num(data.get("crew_size"), 4)))
        row = QHBoxLayout()
        row.addWidget(self.sched)
        row.addWidget(self.crew)
        row.addStretch(1)
        f.addRow(row)
        tabs.addTab(w, "Scope && Terms")
        self._why_us_tab(tabs, data)

        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        make = bb.addButton("Create Proposal", QDialogButtonBox.AcceptRole)
        make.setDefault(True)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._update_total()

    def _logo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Company Logo", "",
                                              "Images (*.png *.jpg *.jpeg)")
        if path:
            self.c["logo"].setText(path)

    def values(self):
        data = proposal.read(self.doc)
        for k, w in self.d.items():
            data[k] = w.toPlainText() if isinstance(w, QPlainTextEdit) \
                else w.text()
        data["date"] = self.date.date().toString("yyyy-MM-dd")
        data["valid_days"] = self.valid.value()
        data["detail"] = self.detail.currentData()
        for k, s in self.pct.items():
            data[k] = s.value()
        data.update(self.extra)
        data["show_breakdown"] = self.breakdown.isChecked()
        for k, w in self.t.items():
            data[k] = w.toPlainText()
        data["takeoff_notes"] = self.notes.isChecked()
        data["show_schedule"] = self.sched.isChecked()
        data["crew_size"] = self.crew.value()
        data["show_whyus"] = self.why_on.isChecked()
        data["why_us"] = self.why_job.toPlainText()
        if getattr(self, "job_info", None) is not None:
            data.update(self.job_info.values())
        return data

    def _job_info_tab(self, tabs, data):
        """Job Info: description, website / contact, job ZIP (picks the
        location region), project image (jobinfo_ui.py)."""
        from .jobinfo_ui import JobInfoWidget
        self.job_info = JobInfoWidget(self.doc, data)
        tabs.addTab(self.job_info, "Job Info")

    # ---- Why Us (Dec 11): whyus.py --------------------------------------
    def _why_us_tab(self, tabs, data):
        """What isn't the price: this job's own lines, then the company's
        past projects, customer quotes, certifications and awards (saved
        once, used on every proposal)."""
        from PySide6.QtWidgets import QScrollArea, QTableWidget
        from . import whyus
        prof = whyus.profile()
        inner = QWidget()
        f = QFormLayout(inner)
        self.why_on = QCheckBox("Add the Why Us section to this proposal")
        self.why_on.setChecked(bool(data.get("show_whyus", True)))
        f.addRow(self.why_on)
        self.why_job = _text(data.get("why_us", ""), 60)
        self.why_job.setPlaceholderText(
            "For this client: what they said matters most, and how you "
            "will deliver it")
        meet = QPushButton("From Client Meeting…")
        meet.setToolTip("Show the notes of a client meeting kept on the "
                        "Bid Board, to write these lines from")
        meet.clicked.connect(lambda: self.meeting_notes())
        f.addRow("For this job:", self.why_job)
        f.addRow("", meet)
        self.why_notes = QPlainTextEdit()
        self.why_notes.setReadOnly(True)
        self.why_notes.setFixedHeight(96)
        self.why_notes.setVisible(False)
        self.why_notes.setToolTip("Your meeting notes, to write from. "
                                  "They are not printed on the proposal")
        f.addRow("", self.why_notes)
        f.addRow(QLabel("<b>Your company</b> <small>(saved for all your "
                        "proposals)</small>"))
        self.why = {}
        for key, label, h, hint in (
                ("intro", "About us", 60, "Who you are and what you do "
                 "best, in a few lines"),
                ("certifications", "Certifications and licenses (one per "
                 "line)", 54, ""),
                ("awards", "Awards (one per line)", 54, "")):
            self.why[key] = _text(prof[key], h)
            self.why[key].setPlaceholderText(hint)
            f.addRow(label + ":", self.why[key])
        self.why_quotes = _text("\n".join(
            q["text"] + (" | " + q["who"] if q["who"] else "")
            for q in prof["quotes"]), 60)
        self.why_quotes.setPlaceholderText(
            "They finished two weeks early. | Pat Lee, Owner, Lee Dental")
        f.addRow("Customer quotes (one per line: the words | who said "
                 "it):", self.why_quotes)
        self.why_projects = QTableWidget(0, 3)
        self.why_projects.setHorizontalHeaderLabels(
            ["Project", "What you did", "Photo"])
        self.why_projects.horizontalHeader().setStretchLastSection(False)
        self.why_projects.setColumnWidth(0, 170)
        self.why_projects.setColumnWidth(1, 300)
        self.why_projects.setMinimumHeight(130)
        self._why_photo = []                 # one stored file name per row
        for x in prof["projects"]:
            self._why_add(x)
        f.addRow("Past projects like this:", self.why_projects)
        row = QHBoxLayout()
        for text, fn in (("Add Project", lambda: self._why_add()),
                         ("Photo…", lambda: self.why_photo()),
                         ("Remove", lambda: self._why_remove())):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, f_=fn: f_())
            row.addWidget(b)
        row.addStretch(1)
        f.addRow("", row)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(inner)
        tabs.addTab(area, "Why Us")

    def _why_add(self, x=None):
        from PySide6.QtWidgets import QTableWidgetItem
        x = x or {}
        t = self.why_projects
        r = t.rowCount()
        t.insertRow(r)
        t.setItem(r, 0, QTableWidgetItem(x.get("name", "")))
        t.setItem(r, 1, QTableWidgetItem(x.get("description", "")))
        it = QTableWidgetItem("Yes" if x.get("photo") else "")
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        t.setItem(r, 2, it)
        self._why_photo.append(x.get("photo", ""))
        t.setCurrentCell(r, 0)
        return r

    def _why_remove(self):
        r = self.why_projects.currentRow()
        if r < 0:
            return False
        self.why_projects.removeRow(r)
        del self._why_photo[r]
        return True

    def why_photo(self, path=None):
        """Pick the selected project's photo; a copy is kept with your
        settings, sized to print well."""
        from . import whyus
        r = self.why_projects.currentRow()
        if r < 0:
            QMessageBox.information(self, "Why Us", "Add or select a "
                                    "project first.")
            return None
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Project Photo", "", "Images (*.png *.jpg *.jpeg)")
            if not path:
                return None
        try:
            name = whyus.store_photo(path)
        except ValueError as e:
            QMessageBox.warning(self, "Why Us", str(e))
            return None
        self._why_photo[r] = name
        self.why_projects.item(r, 2).setText("Yes")
        return name

    def why_us_values(self):
        quotes = []
        for ln in self.why_quotes.toPlainText().split("\n"):
            text, _bar, who = ln.partition("|")
            if text.strip():
                quotes.append({"text": text.strip(), "who": who.strip()})
        t = self.why_projects
        projects = [{"name": t.item(r, 0).text() if t.item(r, 0) else "",
                     "description": t.item(r, 1).text()
                     if t.item(r, 1) else "",
                     "photo": self._why_photo[r]}
                    for r in range(t.rowCount())]
        out = {k: w.toPlainText() for k, w in self.why.items()}
        out.update(quotes=quotes, projects=projects)
        return out

    def meeting_notes(self, opp=None):
        """The notes of a client meeting on the Bid Board, shown under the
        job's own lines to write from (not printed)."""
        from PySide6.QtWidgets import QInputDialog
        from . import bidboard
        if opp is None:
            met = [o for o in bidboard.load() if o.get("meeting")]
            if not met:
                QMessageBox.information(
                    self, "Why Us", "No client meeting is on the Bid Board "
                    "yet (Estimate > Bid Board > Client Meeting).")
                return None
            names = [o["project"] + (f" ({o['gc']})" if o["gc"] else "")
                     for o in met]
            pick, ok = QInputDialog.getItem(self, "Client Meeting",
                                            "Whose notes?", names, 0, False)
            if not ok:
                return None
            opp = met[names.index(pick)]
        text = bidboard.meeting_text(opp)
        # shown beside the box, never put in the proposal: the notes say
        # who else is bidding, which the client shouldn't read back
        self.why_notes.setPlainText(text)
        self.why_notes.setVisible(bool(text))
        return text

    def company_values(self):
        return {k: (w.toPlainText() if isinstance(w, QPlainTextEdit)
                    else w.text()) for k, w in self.c.items()}

    def _update_total(self):
        p = proposal.price(self.doc, self.values(), self.page)
        if not p["lines"]:
            self.summary.setText("<b>No assembly takeoff yet.</b> Take off "
                                 "with assemblies first (Takeoff > Assembly "
                                 "Library).")
            return
        rows = "".join(f"<br>+ {st['label'].lower()} "
                       f"{proposal._money(st['amount'])}"
                       for st in p["steps"] if st["key"] != "tax")
        self.summary.setText(
            f"Cost {proposal._money(p['cost'])} (material "
            f"{proposal._money(p['material'])} + tax "
            f"{proposal._money(p['tax'])} + labor "
            f"{proposal._money(p['labor'])}){rows}<br><b>Proposal total "
            f"{proposal._money(p['total'])}</b>")

    def build_up(self, dlg=None):
        """Open the Bid Build-up with what's on this dialog; OK brings the
        markups back here (saved with the job when the proposal is made)."""
        from .bidbuild_ui import BidBuildDialog
        given = dlg is not None
        dlg = dlg or BidBuildDialog(self.doc, self, self.values(), self.page)
        if given or dlg.exec():
            vals = dlg.values()
            for k in ("tax", "overhead", "profit"):
                self.pct[k].setValue(vals.pop(k))
            self.extra.update(vals)
            self._update_total()
        return dlg

    def accept(self):
        data = self.values()
        if not proposal.price(self.doc, data, self.page)["lines"]:
            QMessageBox.information(
                self, "Proposal", "There's nothing to price yet. Take off "
                "with assemblies first (Takeoff > Assembly Library).")
            return
        if getattr(self, "job_info", None) is not None:
            if not self.job_info.commit():      # image refused: say so
                return
            data = self.values()                # with the image's name
        try:                               # Why Us is saved once, for all
            from . import whyus
            whyus.save_profile(self.why_us_values())
        except Exception:                                 # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("Why Us not saved",
                                                exc_info=True)
        self.result_data = data
        super().accept()
