"""Customer Campaigns window (Dec 12): email or postcards to past
customers, picked from the work orders. open_window(parent).

On a PC each email goes through Outlook or the mail program (app/mail.py,
"review before sending" honoured). In the browser (iPhone, iPad, Android,
the web) there is no mail program to drive, so Email Next opens one
email at a time in the device's own mail app."""
import datetime as dt

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QSpinBox)

from . import campaigns, files, uiutil, workorder


def on_web():
    import PySide6
    return bool(getattr(PySide6, "WEB", False))


class CampaignsWindow(uiutil.Desk):
    def __init__(self, parent=None, path=None, orders_path=None, today=None,
                 comp=None):
        super().__init__("Customer Campaigns", parent)
        self.path, self.orders_path = path, orders_path
        self.today = today or dt.date.today()
        self.comp = comp
        self.store = campaigns.load(path)
        self.people = []
        self.web = on_web()

        top = QHBoxLayout()
        self.pick = QComboBox()
        self.pick.setAccessibleName("Campaign")
        self.kind = QComboBox()
        self.kind.setAccessibleName("Ready-made campaign")
        for k, (label, _s, _b) in campaigns.TEMPLATES.items():
            self.kind.addItem(label, k)
        self.kind.addItem("Blank", "custom")
        top.addWidget(QLabel("Campaign"))
        top.addWidget(self.pick, 2)
        top.addWidget(QLabel("New from"))
        top.addWidget(self.kind, 1)
        self.root.addLayout(top)
        self.buttons(("New Campaign", self.new_clicked),
                     ("Save Message", self.save_clicked))
        self.subject = QLineEdit()
        self.subject.setAccessibleName("Subject")
        self.subject.setPlaceholderText("Subject")
        self.body = QPlainTextEdit()
        self.body.setAccessibleName("Message")
        self.body.setPlaceholderText(
            "The message. Words in braces are filled in for each customer: "
            + " ".join("{" + f + "}" for f in campaigns.FIELDS))
        self.root.addWidget(self.subject)
        self.root.addWidget(self.body, 1)

        who = QHBoxLayout()
        self.min_m = QSpinBox()
        self.min_m.setRange(0, 240)
        self.min_m.setAccessibleName("Last visit at least this many months ago")
        self.max_m = QSpinBox()
        self.max_m.setRange(0, 240)
        self.max_m.setAccessibleName("And at most this many months ago (0: any)")
        self.words = QLineEdit()
        self.words.setAccessibleName("Jobs with these words")
        self.words.setPlaceholderText("Jobs with these words (furnace, water heater...)")
        self.need = QComboBox()
        self.need.setAccessibleName("Who")
        for label, v in (("Everyone", "any"), ("With an email", "email"),
                         ("With a mailing address", "mail")):
            self.need.addItem(label, v)
        for lbl, w in (("Last visit at least (months)", self.min_m),
                       ("at most (0: any)", self.max_m)):
            who.addWidget(QLabel(lbl))
            who.addWidget(w)
        who.addWidget(self.words, 2)
        who.addWidget(self.need)
        self.root.addLayout(who)
        self.buttons(("Show Customers", self.show_clicked),
                     ("Set Email…", self.email_clicked),
                     ("Stop Emails to Them", self.stop_clicked),
                     ("Preview", self.preview_clicked))
        self.table = uiutil.table(["Customer", "Email", "Last visit",
                                   "Last job", "Months", "Jobs", "Spent",
                                   "Mailing address", "Emailed"])
        self.table.setAccessibleName("Customers")
        self.root.addWidget(self.table, 2)
        send = ("Email Next (mail app)", self.next_clicked) if self.web else \
            ("Email Everyone Not Yet Sent", self.send_clicked)
        more = [send]
        if not self.web:
            more.append(("Email Next (mail app)", self.next_clicked))
        more += [("Postcards (PDF)…", self.postcards_clicked),
                 ("Save List (CSV)…", self.csv_clicked)]
        self.buttons(*more)
        self.finish()
        self._fill_pick()
        self.pick.currentIndexChanged.connect(self._picked)
        self._picked()
        self.show_clicked()

    # ---- helpers ------------------------------------------------------------
    def _save(self):
        campaigns.save(self.store, self.path)

    def _fill_pick(self, select=None):
        self.pick.blockSignals(True)
        self.pick.clear()
        for c in reversed(self.store["campaigns"]):
            self.pick.addItem(c["name"], c["id"])
        if select:
            for i in range(self.pick.count()):
                if self.pick.itemData(i) == select:
                    self.pick.setCurrentIndex(i)
        self.pick.blockSignals(False)

    def campaign(self):
        cid = self.pick.currentData()
        if not cid:
            raise campaigns.CampaignError("Make a campaign first: pick a "
                                          "ready-made one and New Campaign.")
        return campaigns.get(self.store, cid)

    def _picked(self, *_):
        cid = self.pick.currentData()
        c = campaigns.get(self.store, cid) if cid else None
        self.subject.setText(c["subject"] if c else "")
        self.body.setPlainText(c["body"] if c else "")
        if self.people:
            self._draw()

    def selected(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.people):
            raise campaigns.CampaignError("Pick a customer in the list.")
        return self.people[row]

    def _draw(self):
        cid = self.pick.currentData()
        c = campaigns.get(self.store, cid) if cid else {"sent": {}}
        sent = c.get("sent") or {}
        rows = []
        for p in self.people:
            e = p["email"]
            rows.append([p["customer"], (e + " (stopped)") if
                         p.get("unsubscribed") else e,
                         p["last_date"], p["last_job"], p["months"],
                         p["jobs"], "$" + p["spent"], p["address"],
                         sent.get(e.lower(), "") if e else ""])
        uiutil.fill(self.table, rows)

    # ---- buttons ------------------------------------------------------------
    def new_clicked(self):
        def go():
            k = self.kind.currentData()
            if k == "custom":
                c = campaigns.new(self.store, f"Campaign {self.today:%b %d %Y}",
                                  "A note from {company}",
                                  "Hi {first_name},\n\n\n\n{company}")
            else:
                c = campaigns.from_template(self.store, k)
            self._save()
            self._fill_pick(c["id"])
            self._picked()
            self.msg.setText(f"Made “{c['name']}”. Change the words "
                             "if you like, then Save Message.")
        self.guard(go)

    def save_clicked(self):
        def go():
            c = campaigns.update(self.store, self.campaign()["id"],
                                 self.subject.text(), self.body.toPlainText())
            self._save()
            self.msg.setText(f"Saved “{c['name']}”.")
        self.guard(go)

    def show_clicked(self):
        def go():
            orders = workorder.load(self.orders_path)
            self.people = campaigns.audience(
                orders, self.store, self.today, self.min_m.value(),
                self.max_m.value() or None, self.words.text(),
                self.need.currentData() or "any")
            self._draw()
            emails = sum(1 for p in self.people
                         if campaigns.valid_email(p["email"])
                         and not p.get("unsubscribed"))
            mail = sum(1 for p in self.people if p["address"])
            self.msg.setText(
                f"{len(self.people)} customer(s): {emails} with an email, "
                f"{mail} with a mailing address." if self.people else
                "No past customers match. Customers come from the service "
                "work orders.")
        self.guard(go)

    def email_clicked(self):
        def go():
            p = self.selected()
            text, ok = QInputDialog.getText(
                self, "Email", f"Email address for {p['customer']} (blank "
                "takes it off):", text=p["email"])
            if not ok:
                return
            campaigns.set_contact(self.store, p["customer"], email=text)
            self._save()
            self.show_clicked()
        self.guard(go)

    def stop_clicked(self):
        def go():
            p = self.selected()
            if not p["email"]:
                raise campaigns.CampaignError(f"{p['customer']} has no email.")
            campaigns.unsubscribe(self.store, p["email"],
                                  on=not p.get("unsubscribed"))
            self._save()
            self.show_clicked()
            self.msg.setText(("Emails to " if not p.get("unsubscribed") else
                              "Emails can go to ") + p["email"] +
                             (" are stopped for good." if not
                              p.get("unsubscribed") else " again."))
        self.guard(go)

    def preview_clicked(self):
        def go():
            c = self.campaign()
            p = self.selected() if self.table.currentRow() >= 0 else \
                (self.people[0] if self.people else None)
            if p is None:
                raise campaigns.CampaignError("Show the customers first.")
            s, b = campaigns.message(
                {"subject": self.subject.text() or c["subject"],
                 "body": self.body.toPlainText() or c["body"]}, p, self.comp)
            QMessageBox.information(self, "Preview: " + p["customer"],
                                    f"Subject: {s}\n\n{b}")
        self.guard(go)

    def _ready(self):
        c = self.campaign()
        if (self.subject.text(), self.body.toPlainText()) != (c["subject"],
                                                               c["body"]):
            c = campaigns.update(self.store, c["id"], self.subject.text(),
                                 self.body.toPlainText())
            self._save()
        todo = campaigns.to_send(c, self.people)
        if not todo:
            raise campaigns.CampaignError(
                "Everyone shown with an email has had this campaign. Show "
                "more customers, or Set Email for the ones without.")
        return c, todo

    def send_clicked(self):
        def go():
            from .. import mail
            c, todo = self._ready()
            if QMessageBox.question(
                    self, "Email customers",
                    f"Email “{c['name']}” to {len(todo)} "
                    "customer(s), one email each?") != QMessageBox.Yes:
                return
            n = 0
            try:
                n = campaigns.send_all(c, todo, self.comp)
            except mail.MailError as e:
                raise campaigns.CampaignError(str(e))
            finally:
                self._save()
                self._draw()
            self.msg.setText(f"Emailed {n} customer(s). Each is marked, so "
                             "nobody gets this campaign twice.")
        self.guard(go)

    def next_clicked(self):
        def go():
            c, todo = self._ready()
            p = todo[0]
            QDesktopServices.openUrl(QUrl(campaigns.mailto(c, p, self.comp)))
            campaigns.mark_sent(c, p)
            self._save()
            self._draw()
            left = len(todo) - 1
            self.msg.setText(f"An email to {p['customer']} is open in your "
                             "mail app: check it and send. " +
                             (f"{left} to go: Email Next again." if left else
                              "That was the last one."))
        self.guard(go)

    def postcards_clicked(self):
        def go():
            c = self.campaign()
            path, _ = QFileDialog.getSaveFileName(
                self, "Postcards", files.path_for(f"{c['name']} postcards.pdf"),
                "PDF (*.pdf)")
            if not path:
                return
            n = campaigns.postcards_pdf(c, self.people, path, self.comp)
            self._save()
            self.msg.setText(f"{n} postcard(s), four to a letter sheet. Print "
                             "on card stock and cut on the dashed lines.")
        self.guard(go)

    def csv_clicked(self):
        def go():
            c = self.campaign() if self.pick.currentData() else None
            name = (c["name"] if c else "Customers") + " list.csv"
            path, _ = QFileDialog.getSaveFileName(
                self, "Customer list", files.path_for(name), "CSV (*.csv)")
            if not path:
                return
            campaigns.export_csv(self.people, path, c, self.comp)
            self.msg.setText(f"Saved {len(self.people)} customer(s) for a "
                             "mailing service.")
        self.guard(go)


def open_window(parent=None):
    return uiutil.show(CampaignsWindow(parent))
