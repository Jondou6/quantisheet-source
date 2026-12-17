"""Company Directory window: search your subcontractor contacts, mark
favorites, keep certifications, insurance and prequalification, import from
Excel. The list stays on this computer (see app/subdir.py)."""
import html
import os
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import icons, subdir

COLS = [("favorite", "★"), ("company", "Company"), ("contact", "Contact"),
        ("division", "Div"), ("trade", "Trade"), ("phone", "Phone"),
        ("email", "Email"), ("city", "City"), ("state", "State"),
        ("certs", "Certs"), ("_prequal", "Prequal"),
        ("insurance_exp", "Insurance exp.")]
DIVISIONS = ["", "02", "03", "04", "05", "06", "07", "08", "09", "10",
             "11", "12", "13", "14", "21", "22", "23", "26", "27", "28",
             "31", "32", "33", "40", "43", "46"]
EDIT = [("company", "Company"), ("contact", "Contact"),
        ("division", "CSI division"), ("trade", "Trade"), ("type", "Type"),
        ("phone", "Phone"), ("email", "Email"), ("address", "Address"),
        ("city", "City"), ("state", "State"), ("zip", "ZIP"),
        ("certs", "Certifications"), ("license", "License no."),
        ("license_exp", "License expires"),
        ("insurance_exp", "Insurance expires"),
        ("bond_limit", "Bonding limit $"), ("rating", "Rating (1-5)"),
        ("prequal", "Prequalification"), ("prequal_limit",
                                          "Prequalified up to $"),
        ("prequal_exp", "Prequalified until")]


class ContactDialog(QDialog):
    """Add or edit one contact."""

    def __init__(self, parent=None, contact=None):
        super().__init__(parent)
        self.contact = dict(contact or {})
        self.setWindowTitle("Edit Contact" if contact else "New Contact")
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.w = {}
        for key, label in EDIT:
            if key == "prequal":
                w = QComboBox()
                w.addItems(subdir.PREQUAL)
                w.setCurrentText(self.contact.get(key) or "")
            elif key == "certs":
                w = QLineEdit(self.contact.get(key) or "")
                w.setPlaceholderText(", ".join(subdir.CERTS))
            else:
                w = QLineEdit(str(self.contact.get(key) or ""))
                if key.endswith("_exp"):
                    w.setPlaceholderText("YYYY-MM-DD")
            self.w[key] = w
            f.addRow(label, w)
        self.fav = QCheckBox("Favorite (listed first)")
        self.fav.setChecked(bool(self.contact.get("favorite")))
        f.addRow("", self.fav)
        self.notes = QPlainTextEdit(self.contact.get("notes") or "")
        self.notes.setFixedHeight(70)
        f.addRow("Notes", self.notes)
        v.addLayout(f)
        if self.contact.get("company"):
            st = subdir.stats(self.contact["company"])
            rate = f"{st['win_rate']:.0%}" if st["win_rate"] is not None \
                else "-"
            hist = QLabel(f"Bid history: {st['bids']} bid(s), {st['wins']} "
                          f"won ({rate})" + (f", last {st['last']}"
                                              if st["last"] else ""))
            hist.setObjectName("muted")
            v.addWidget(hist)
        pq = self.contact.get("prequal_data")
        if isinstance(pq, dict) and pq:
            from . import prequal
            pts, notes, _st, _lim = prequal.score(pq)
            appr = prequal.approval_summary(self.contact)
            lab = QLabel(f"Prequal answers received {pq.get('received', '')}"
                         f": score {pts}/100. " + " ".join(notes) +
                         (f"\nApprovals: {appr}." if appr else ""))
            lab.setWordWrap(True)
            v.addWidget(lab)
        bb = QDialogButtonBox(QDialogButtonBox.Save |
                              QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def values(self):
        c = dict(self.contact)
        for k, w in self.w.items():
            c[k] = w.currentText() if isinstance(w, QComboBox) else \
                w.text().strip()
        c["favorite"] = "1" if self.fav.isChecked() else ""
        c["notes"] = self.notes.toPlainText().strip()
        return c

    def _ok(self):
        if not self.w["company"].text().strip():
            QMessageBox.warning(self, "Contact", "Enter the company name.")
            return
        self.accept()


class BulkDialog(QDialog):
    """Edit Selected: tick a field to change it on every selected
    company; an unticked field is left as each company has it."""

    def __init__(self, parent=None, count=0):
        super().__init__(parent)
        self.setWindowTitle("Edit Selected Companies")
        v = QVBoxLayout(self)
        top = QLabel(f"Tick what to change on the <b>{count}</b> selected "
                     "companies. Anything not ticked stays as it is.")
        top.setWordWrap(True)
        v.addWidget(top)
        form = QFormLayout()
        self.rows = {}
        for key, label in (("division", "CSI division"), ("trade", "Trade"),
                           ("type", "Type"), ("city", "City"),
                           ("state", "State"),
                           ("prequal", "Prequalification"),
                           ("favorite", "★ Favorite"),
                           ("certs", "Add certification")):
            if key == "division":
                w = QComboBox()
                w.addItems(DIVISIONS)
            elif key == "prequal":
                w = QComboBox()
                w.addItems(subdir.PREQUAL)
            elif key == "favorite":
                w = QComboBox()
                w.addItems(["Yes", "No"])
            elif key == "certs":
                w = QComboBox()
                w.addItems(subdir.CERTS)
            else:
                w = QLineEdit()
            tick = QCheckBox(label)
            w.setEnabled(False)
            tick.toggled.connect(w.setEnabled)
            form.addRow(tick, w)
            self.rows[key] = (tick, w)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def values(self):
        """(changes, certifications to add) for the ticked rows."""
        changes, certs = {}, []
        for key, (tick, w) in self.rows.items():
            if not tick.isChecked():
                continue
            val = w.currentText() if isinstance(w, QComboBox) \
                else w.text().strip()
            if key == "certs":
                certs.append(val)
            elif key == "favorite":
                changes[key] = val == "Yes"
            else:
                changes[key] = val
        return changes, certs


class DirectoryWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText("Search company, contact, trade, city, "
                                     "phone… (close spellings count)")
        self.text.setClearButtonEnabled(True)
        # filter 250 ms after the last keystroke, not per keystroke over a
        # 36,000-company list (review 3b C5)
        from PySide6.QtCore import QTimer
        self._typing = QTimer(self)
        self._typing.setSingleShot(True)
        self._typing.setInterval(250)
        self._typing.timeout.connect(self.refresh)
        self.text.textChanged.connect(self._typed)
        row.addWidget(self.text, 1)
        row.addWidget(QLabel("Division:"))
        self.div = QComboBox()
        self.div.addItems(["All"] + DIVISIONS[1:])
        self.div.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.div)
        row.addWidget(QLabel("State:"))
        self.state = QComboBox()
        self.state.setEditable(True)
        self.state.addItems(["All", "NC", "SC", "GA", "VA", "TN", "FL"])
        self.state.currentTextChanged.connect(self.refresh)
        row.addWidget(self.state)
        row.addWidget(QLabel("Cert:"))
        self.cert = QComboBox()
        self.cert.addItems(["Any"] + subdir.CERTS)
        self.cert.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.cert)
        self.favs = QCheckBox("★ only")
        self.favs.toggled.connect(self.refresh)
        row.addWidget(self.favs)
        self.pq = QCheckBox("Prequalified only")
        self.pq.toggled.connect(self.refresh)
        row.addWidget(self.pq)
        v.addLayout(row)
        row = QHBoxLayout()
        for label, icon, fn, tip in (
                ("New", "new", self.add, "Add a company"),
                ("Edit", "edit", self.edit, "Edit the selected company"),
                ("Edit Selected…", "edit", self.edit_many,
                 "Change the division, trade, state and more on every "
                 "selected company at once (Ctrl or Shift+click to "
                 "select several)"),
                ("★ Favorite", "star", self.favorite,
                 "Favorites are listed first and offered first for bids"),
                ("Delete", "delete", self.delete, ""),
                ("Send Prequal Form…", "mail", self.send_prequal,
                 "Email a fillable prequalification PDF"),
                ("Read Returned Prequal…", "import", self.read_prequal,
                 "Read a filled-in prequalification PDF and score it"),
                ("Prequal Approvals…", "checklist", self.prequal_approvals,
                 "Each department approves or rejects the selected "
                 "company's prequalification"),
                ("Approval Steps…", "settings", self.approval_steps,
                 "Who has to approve a prequalification (Estimating, "
                 "Safety, Risk...). None: one person decides"),
                ("Import from Excel…", "import", self.import_file, ""),
                ("Add From This Job…", "people", self.from_job,
                 "Add the companies already on this job (bidders, the "
                 "project team, subcontracts, costs) that aren't in your "
                 "directory yet"),
                ("Unlock Company Contacts…", "lock", self.unlock_contacts,
                 "Add the company's contact list that came with this "
                 "build (needs the password)")):
            if fn == self.unlock_contacts:
                from . import sealed_contacts
                if not sealed_contacts.available():
                    continue
            b = QPushButton(label)
            try:
                b.setIcon(icons.icon(icon))
            except Exception:
                pass
            if tip:
                b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, f=fn: f())
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.alerts = QLabel()
        self.alerts.setWordWrap(True)
        v.addWidget(self.alerts)
        self.table = QTableWidget(0, len(COLS))
        self.table.setObjectName("pcList")
        self.table.setHorizontalHeaderLabels([c[1] for c in COLS])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.Stretch)
        self.table.doubleClicked.connect(lambda _i: self.edit())
        v.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setObjectName("muted")
        v.addWidget(self.note)
        self.contacts = subdir.load()
        self.refresh()

    # ----------------------------------------------------------- list
    DEBOUNCE_OVER = 2000          # companies; smaller lists filter at once

    def _typed(self, *_):
        if len(getattr(self, "contacts", None) or ()) > self.DEBOUNCE_OVER:
            self._typing.start()
        else:
            self.refresh()

    def refresh(self, *_):
        self._typing.stop()
        div = self.div.currentText()
        st = self.state.currentText()
        cert = self.cert.currentText()
        rows = subdir.search(self.text.text(),
                             "" if div == "All" else div,
                             "" if st in ("All", "") else st,
                             contacts=self.contacts,
                             favorites=self.favs.isChecked(),
                             cert="" if cert == "Any" else cert,
                             prequalified=self.pq.isChecked())
        self.table.setSortingEnabled(False)
        self.table.setRowCount(min(len(rows), 3000))
        for i, c in enumerate(rows[:3000]):
            for j, (k, _l) in enumerate(COLS):
                if k == "favorite":
                    val = "★" if c.get("favorite") else ""
                elif k == "_prequal":
                    val = subdir.prequal_status(c)
                    if val == "Pending" and c.get("prequal_approvals") \
                            is not None:
                        from . import prequal
                        val = prequal.approval_summary(c) or val
                    if val == "Not prequalified":
                        val = ""
                else:
                    val = str(c.get(k) or "")
                it = QTableWidgetItem(val)
                it.setData(Qt.UserRole, c.get("id"))
                self.table.setItem(i, j, it)
        self.table.setSortingEnabled(True)
        al = subdir.alerts(self.contacts)
        if al:
            bits = [f"{html.escape(c.get('company') or '')}: {what} "
                    f"{'expired' if ex else 'expires'} {d}"
                    for c, what, d, ex in al[:6]]
            more = f" and {len(al) - 6} more" if len(al) > 6 else ""
            self.alerts.setText("<span style='color:#b45309'>⚠ " +
                                "; ".join(bits) + more + "</span>")
        else:
            self.alerts.setText("")
        meant = subdir.did_you_mean(self.text.text(), self.contacts) \
            if rows and self.text.text().strip() else ""
        self.note.setText(
            (f"Showing {meant}. " if meant else "") +
            f"{len(rows)} of {len(self.contacts)} contacts. Kept only on this "
            f"computer ({subdir.path()}) - never in the program or an "
            "installer.")
        return rows

    def selected(self):
        r = self.table.currentRow()
        if r < 0 or self.table.item(r, 0) is None:
            return None
        return subdir.get(self.table.item(r, 0).data(Qt.UserRole),
                          self.contacts)

    def selected_ids(self):
        """Every selected row's contact id, top to bottom."""
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.table.item(r, 0).data(Qt.UserRole) for r in rows
                if self.table.item(r, 0) is not None]

    def _reload(self):
        self.contacts = subdir.load()
        self.refresh()

    # ------------------------------------------------- from the job
    store = None                    # set by the Project Center page

    def job_new(self):
        """Companies on the open job that the directory lacks."""
        if self.store is None:
            return []
        try:
            return subdir.new_from_project(self.store, self.contacts)
        except Exception:                                 # noqa: BLE001
            return []

    def from_job(self, confirm=True):
        """Add the job's companies that aren't here yet. Returns how many
        were added."""
        title = "Add From This Job"
        if self.store is None:
            QMessageBox.information(
                self, title, "Open a project in the Project Center first: "
                "its bidders, team, subcontracts and costs are read from "
                "there.")
            return 0
        rows = self.job_new()
        if not rows:
            QMessageBox.information(
                self, title, "Every company on this job is already in "
                "your directory.")
            return 0
        if confirm:
            names = "\n".join(
                "  " + r["company"] + (f" ({r['trade']})" if r["trade"]
                                       else "") for r in rows[:15])
            more = f"\n  and {len(rows) - 15} more" if len(rows) > 15 else ""
            if QMessageBox.question(
                    self, title, f"Add {len(rows)} company(ies) from this "
                    f"job to your directory?\n\n{names}{more}\n\nThey "
                    "stay on this computer, like the rest of the "
                    "directory.") != QMessageBox.Yes:
                return 0
        n = subdir.add_from_project(self.store, rows)
        self._reload()
        return n

    # ----------------------------------------------------------- edits
    def add(self, values=None):
        if values is None:
            dlg = ContactDialog(self)
            if not dlg.exec():
                return None
            values = dlg.values()
        c = subdir.upsert(values)
        self._reload()
        return c

    def edit(self, values=None):
        c = self.selected()
        if c is None:
            return None
        if values is None:
            dlg = ContactDialog(self, c)
            if not dlg.exec():
                return None
            values = dlg.values()
        out = subdir.upsert(dict(values, id=c["id"]))
        self._reload()
        return out

    def edit_many(self, changes=None, add_certs=None):
        """Change the same fields on every selected company."""
        ids = self.selected_ids()
        if not ids:
            QMessageBox.information(
                self, "Company Directory",
                "Select the companies first. Ctrl+click or Shift+click "
                "selects several, Ctrl+A selects the whole list shown.")
            return 0
        if changes is None:
            dlg = BulkDialog(self, len(ids))
            if not dlg.exec():
                return 0
            changes, add_certs = dlg.values()
        if not changes and not add_certs:
            return 0
        n = subdir.update_many(ids, changes, add_certs or ())
        self._reload()
        return n

    def favorite(self):
        ids = self.selected_ids()
        if len(ids) > 1:                # several: all on, or all off
            picked = [subdir.get(i, self.contacts) for i in ids]
            on = not all(c and c.get("favorite") for c in picked)
            subdir.update_many(ids, {"favorite": on})
            self._reload()
            return on
        c = self.selected()
        if c is None:
            return None
        on = subdir.toggle_favorite(c["id"])
        self._reload()
        return on

    def delete(self, confirm=True):
        ids = self.selected_ids()
        if len(ids) > 1:
            if confirm and QMessageBox.question(
                    self, "Company Directory",
                    f"Delete the {len(ids)} selected companies? This "
                    "can't be undone.") != QMessageBox.Yes:
                return 0
            n = subdir.remove_many(ids)
            self._reload()
            return n
        c = self.selected()
        if c is None:
            return 0
        if confirm and QMessageBox.question(
                self, "Company Directory",
                f"Delete {c.get('company')} "
                f"({c.get('contact') or c.get('email') or ''})?") \
                != QMessageBox.Yes:
            return 0
        n = subdir.remove(c["id"])
        self._reload()
        return n

    # ----------------------------------------------------------- prequal
    def send_prequal(self, gc=None):
        from . import mail, prequal, settings
        c = self.selected()
        if c is None:
            QMessageBox.information(self, "Prequalification",
                                    "Select a company first.")
            return None
        if not c.get("email"):
            QMessageBox.warning(self, "Prequalification",
                                f"{c.get('company')} has no email.")
            return None
        gc = gc if gc is not None else (settings.get("company_name") or "")
        safe = "".join(ch for ch in c.get("company", "") if ch.isalnum()
                       or ch in " -")[:40].strip() or "company"
        path = os.path.join(tempfile.gettempdir(),
                            f"Prequalification - {safe}.pdf")
        prequal.make_form(path, c.get("company", ""), gc)
        how = mail.send([c["email"]],
                        "Subcontractor prequalification" +
                        (f" - {gc}" if gc else ""),
                        f"{c.get('contact') or c.get('company')},\n\n"
                        "Please fill in the attached prequalification form, "
                        "save it and email it back to us. Thank you.",
                        attachments=[path])
        if how:
            c["prequal"] = c.get("prequal") if c.get("prequal") in (
                "Approved",) else "Sent"
            subdir.upsert(c)
            self._reload()
        return how

    def read_prequal(self, path=None, decide=None):
        """Read a returned form onto the selected company (or the one the
        form names). decide(score, notes, status, limit) -> (status,
        limit) or None; without it you're asked."""
        from . import prequal
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Returned Prequalification", "", "PDF (*.pdf)")
        if not path:
            return None
        try:
            ans = prequal.read_form(path)
        except Exception as e:
            QMessageBox.warning(self, "Prequalification", str(e))
            return None
        c = self.selected()
        name = (ans.get("legal_name") or "").strip().lower()
        if name and (c is None or name not in (c.get("company") or "")
                     .lower()):
            c = next((x for x in self.contacts if name and
                      (x.get("company") or "").lower() == name), c)
        if c is None:
            c = {"company": ans.get("legal_name") or "?"}
        pts, notes, status, limit = prequal.score(ans)
        if decide is not None:
            got = decide(pts, notes, status, limit)
        else:
            msg = (f"{c.get('company')}: score {pts}/100.\n\n" +
                   ("\n".join("• " + n for n in notes) or "No concerns.") +
                   f"\n\nSuggested: {status}" +
                   (f", up to ${limit:,.0f}" if limit else "") + ".")
            opts = ["Approve", "Keep pending", "Reject"]
            pick, ok = QInputDialog.getItem(self, "Prequalification", msg,
                                            opts, 0 if status == "Approved"
                                            else 1, False)
            got = None if not ok else (
                {"Approve": "Approved", "Keep pending": "Pending",
                 "Reject": "Rejected"}[pick], limit)
        if got is None:
            return None
        st, lim = got
        names = prequal.steps()
        if names and st == "Approved":
            # with approval steps, "Approve" starts them; the company is
            # approved when the last step says yes
            st = "Pending"
        prequal.apply(c, ans, st, lim)
        if names:
            prequal.restart(c)
        out = subdir.upsert(c)
        self._reload()
        if names and st == "Pending" and decide is None:
            QMessageBox.information(
                self, "Prequalification",
                f"{c.get('company')} is waiting on "
                f"{', '.join(names)}. Each one approves or rejects under "
                "Prequal Approvals.")
        return out

    def approval_steps(self, names=None):
        """Company Directory > Approval Steps: the departments that must
        approve a prequalification, one per line (none: one person
        decides)."""
        from . import prequal
        if names is None:
            cur = prequal.steps()
            text, ok = QInputDialog.getMultiLineText(
                self, "Prequal Approval Steps",
                "Who has to approve a prequalification, in order, one per "
                "line.\nLeave it empty and one person approves, as "
                "before.", "\n".join(cur or prequal.DEFAULT_STEPS))
            if not ok:
                return None
            names = text.splitlines()
        return prequal.set_steps(names)

    def prequal_approvals(self, step=None, decision=None, note=None,
                          by=None):
        """Approve or reject one step of the selected company's
        prequalification (asked when not given)."""
        from . import prequal, settings
        c = self.selected()
        if c is None:
            QMessageBox.information(self, "Prequal Approvals",
                                    "Select a company first.")
            return None
        names = prequal.steps()
        if not names:
            QMessageBox.information(
                self, "Prequal Approvals",
                "No approval steps are set up, so one person approves: "
                "use Edit, or Read Returned Prequal. Set up steps with "
                "Approval Steps.")
            return None
        if step is None:
            rows = prequal.approvals(c)
            labels = [f"{r['step']}: " + (
                f"{r['decision']} by {r['by'] or '?'} {r['on']}"
                + (f" - {r['note']}" if r['note'] else "")
                if r["decision"] else "waiting") for r in rows]
            pick, ok = QInputDialog.getItem(
                self, "Prequal Approvals",
                f"{c.get('company')}: {prequal.approval_summary(c)}\n\n"
                "Pick the step to decide:", labels, 0, False)
            if not ok:
                return None
            step = rows[labels.index(pick)]["step"]
        if decision is None:
            pick, ok = QInputDialog.getItem(
                self, "Prequal Approvals", f"{step}:",
                ["Approve", "Reject", "Clear this step"], 0, False)
            if not ok:
                return None
            decision = {"Approve": "Approved", "Reject": "Rejected"}.get(
                pick, "")
        if note is None:
            note = ""
            if decision == "Rejected":
                note, ok = QInputDialog.getText(
                    self, "Prequal Approvals", "Why is it rejected?")
                if not ok or not note.strip():
                    return None
        if by is None:
            by = settings.get("author") or ""
        try:
            prequal.decide(c, step, decision, by, note)
        except ValueError as e:
            QMessageBox.warning(self, "Prequal Approvals", str(e))
            return None
        out = subdir.upsert(c)
        self._reload()
        return out

    def unlock_contacts(self, password=None):
        """Add the password-protected contact list shipped with this
        build to this computer's directory."""
        from . import sealed_contacts
        if password is None:
            password = _ask_password(self)
            if password is None:
                return None
        try:
            added, updated, total = sealed_contacts.import_into_directory(
                password)
        except sealed_contacts.WrongPassword as e:
            QMessageBox.warning(self, "Company Contacts", str(e))
            return None
        except Exception as e:
            QMessageBox.warning(self, "Company Contacts",
                                f"Couldn't open the contact list: {e}")
            return None
        self.contacts = subdir.load()
        self.refresh()
        QMessageBox.information(self, "Company Contacts",
                                f"{added} contacts added, {updated} "
                                f"updated. {total} in the directory.")
        return added, updated, total

    def import_file(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self, "Import Contacts", "", "Excel (*.xlsx *.xlsm)")
        if not path:
            return None
        try:
            rep = subdir.import_xlsx(path)
        except Exception as e:
            QMessageBox.warning(self, "Company Directory", str(e))
            return None
        self.contacts = subdir.load()
        self.refresh()
        QMessageBox.information(
            self, "Company Directory",
            f"Read {rep['rows']} contacts from sheet \"{rep['sheet']}\": "
            f"{rep['added']} added, {rep['updated']} updated. "
            f"{rep['total']} in the directory.")
        return rep


def _ask_password(parent):
    from PySide6.QtWidgets import QLineEdit
    pw, ok = QInputDialog.getText(parent, "Company Contacts",
                                  "Password:", QLineEdit.Password)
    return pw if ok else None


class DirectoryDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Company Directory")
        self.resize(1300, 760)
        v = QVBoxLayout(self)
        self.w = DirectoryWidget(self)
        v.addWidget(self.w)
        from .closebutton import ensure       # (Chief, Nov 7)
        self.close_button = ensure(self)


class DirectoryPage(QWidget):
    """Project Center page."""

    def __init__(self, center):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        t = QLabel("Company Directory")
        t.setObjectName("pcH1")
        v.addWidget(t)
        self.w = DirectoryWidget(self)
        self.w.store = getattr(center, "store", None)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        v.addWidget(self.hint)
        v.addWidget(self.w, 1)

    def refresh(self):
        self.w.contacts = subdir.load()
        self.w.refresh()
        n = len(self.w.job_new())
        self.hint.setText(
            f"{n} company(ies) on this job aren't in your directory yet. "
            "Add From This Job brings them in." if n else "")
        self.hint.setVisible(bool(n))
