"""Reminders & Reviews (Dec 12). open_window(parent).

One list of what's due: appointment reminders for the day picked
(tomorrow to start) and review requests for tickets closed in the last
two weeks. Pick a row: the message is filled in and can be changed;
Text opens it in Messages (or sends it through the office's the text service
account when that is turned on), Email sends it through Outlook or the
mail program (on a phone, the Mail app). Each ticket remembers what was
sent. The words, the review link and the text service account are below.
"""
import datetime as dt

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QHBoxLayout,
                               QLabel, QLineEdit, QPlainTextEdit)

from . import messages, schedule, uiutil, workorder


class MessagesWindow(uiutil.Desk):
    def __init__(self, parent=None, today=None):
        super().__init__("Reminders & Reviews", parent)
        self.path = workorder.default_path()
        self.web = uiutil.on_web()
        self.today = dt.date.fromisoformat(today) if today else dt.date.today()
        top = QHBoxLayout()
        self.day = QDateEdit()
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("yyyy-MM-dd")
        t = self.today + dt.timedelta(days=1)
        self.day.setDate(QDate(t.year, t.month, t.day))
        self.day.setAccessibleName("Reminders for")
        self.day.dateChanged.connect(lambda *_: self.reload())
        top.addWidget(QLabel("Reminders for"))
        top.addWidget(self.day)
        top.addStretch(1)
        self.root.addLayout(top)
        self.table = uiutil.table(["Send", "Ticket", "Customer", "When",
                                   "Phone", "Email"])
        self.table.setAccessibleName("Due")
        self.table.currentCellChanged.connect(lambda *_: self.show_row())
        self.root.addWidget(self.table, 1)
        c = QHBoxLayout()
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("Customer's mobile")
        self.phone.setAccessibleName("Phone")
        self.email = QLineEdit()
        self.email.setPlaceholderText("Customer's email")
        self.email.setAccessibleName("Email")
        self.ok = QCheckBox("Texts OK")
        self.ok.setChecked(True)
        for w in (self.phone, self.email, self.ok):
            c.addWidget(w)
        self.root.addLayout(c)
        self.buttons(("Save contact", self.contact_clicked))
        self.body = QPlainTextEdit()
        self.body.setAccessibleName("Message")
        self.body.setMaximumHeight(110)
        self.root.addWidget(self.body)
        self.buttons(("Text", self.text_clicked),
                     ("Email", self.email_clicked),
                     ("Copy", self.copy_clicked),
                     ("Mark sent", self.mark_clicked),
                     ("Don't ask for a review", self.skip_clicked))
        # ---- the words and the accounts
        w = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.setAccessibleName("Message to change")
        for k in messages.KINDS:
            self.kind.addItem(messages.NAMES[k], k)
        self.kind.currentIndexChanged.connect(lambda *_: self.show_words())
        w.addWidget(QLabel("Words for"))
        w.addWidget(self.kind)
        w.addStretch(1)
        self.root.addLayout(w)
        self.words = QPlainTextEdit()
        self.words.setAccessibleName("Words")
        self.words.setMaximumHeight(90)
        self.root.addWidget(self.words)
        self.root.addWidget(QLabel("Fill-ins: " + " ".join(
            "{" + f + "}" for f in messages.FIELDS)))
        self.link = QLineEdit(messages.review_link())
        self.link.setPlaceholderText("Google review link (https://g.page/r/"
                                     "...)")
        self.link.setAccessibleName("Review link")
        r = QHBoxLayout()
        r.addWidget(QLabel("Review link"))
        r.addWidget(self.link, 1)
        self.root.addLayout(r)
        self.buttons(("Save words", self.words_clicked),
                     ("Put back the starting words", self.reset_clicked),
                     ("Save review link", self.link_clicked))
        tw = QHBoxLayout()
        self.tw_on = QCheckBox("Send texts from the program (the text service, "
                               "charged per text)")
        from .. import settings
        self.tw_on.setChecked(bool(settings.get("service_sms_on")))
        self.tw_sid = QLineEdit(settings.get("service_sms_sid") or "")
        self.tw_sid.setPlaceholderText("Account SID (AC...)")
        self.tw_token = QLineEdit()
        self.tw_token.setPlaceholderText("Auth token (kept with your "
                                         "secrets)")
        self.tw_token.setEchoMode(QLineEdit.Password)
        self.tw_from = QLineEdit(settings.get("service_sms_from") or "")
        self.tw_from.setPlaceholderText("the text service number")
        for x in (self.tw_on, self.tw_sid, self.tw_token, self.tw_from):
            tw.addWidget(x)
        if not self.web:
            self.root.addLayout(tw)
            self.buttons(("Save the text service account", self.sms_clicked))
        self.finish()
        self.show_words()
        self.reload()

    def reload(self):
        self.store = workorder.load(self.path)
        day = self.day.date().toString("yyyy-MM-dd")
        self.due = [("reminder", w) for w in
                    messages.due_reminders(self.store, day)]
        self.due += [("review", w) for w in
                     messages.due_reviews(self.store, self.today)]
        rows = []
        for kind, w in self.due:
            phone, email = messages.contact(self.store, w)
            when = (f"{w['scheduled']} {schedule.window_text(w)}"
                    if kind == "reminder" else f"closed {w.get('closed')}")
            rows.append([messages.NAMES[kind], w["number"], w["customer"],
                         when, phone, email])
        uiutil.fill(self.table, rows, ids=[f"{k}:{w['id']}"
                                           for k, w in self.due])
        if rows:
            self.table.setCurrentCell(0, 0)
        else:
            self.body.setPlainText("")
            self.msg.setText("Nothing due: no appointments that day without "
                             "a reminder, and no closed tickets waiting "
                             "for a review request.")
        self.show_row()

    def _row(self):
        key = uiutil.selected_id(self.table)
        if not key:
            return None, None
        kind, wo_id = key.split(":", 1)
        try:
            return kind, workorder.get(self.store, wo_id)
        except workorder.WorkOrderError:
            return None, None

    def show_row(self):
        kind, wo = self._row()
        if wo is None:
            return
        phone, email = messages.contact(self.store, wo)
        self.phone.setText(phone)
        self.email.setText(email)
        self.ok.setChecked(messages.texts_ok(self.store, wo))
        self.body.setPlainText(messages.render(kind, wo)[1])
        if kind == "review" and not messages.review_link():
            self.msg.setText("Save your Google review link below first.")

    def _need(self):
        kind, wo = self._row()
        if wo is None:
            self.msg.setText("Pick a row first.")
        return kind, wo

    def _mark_sent(self, kind, wo, how, to):
        messages.mark(wo, kind, how, to)
        workorder.save(self.store, self.path)
        self.reload()

    def contact_clicked(self):
        kind, wo = self._need()
        if wo is not None and self.guard(lambda: messages.set_contact(
                self.store, wo["id"], self.phone.text(), self.email.text(),
                self.ok.isChecked())) is not None:
            workorder.save(self.store, self.path)
            self.msg.setText("Contact saved for this customer.")
            row = self.table.currentRow()
            self.reload()
            self.table.setCurrentCell(row, 0)

    def text_clicked(self):
        kind, wo = self._need()
        if wo is None:
            return
        phone = messages.contact(self.store, wo)[0]
        if not phone:
            self.msg.setText("Type the customer's mobile and Save contact.")
            return
        if not messages.texts_ok(self.store, wo):
            self.msg.setText("This customer said no to texts. Use Email.")
            return
        body = " ".join(self.body.toPlainText().split())
        if messages.sms_ready() and not self.web:
            if self.guard(lambda: messages.sms_send(phone, body)) is None:
                return
            self._mark_sent(kind, wo, "text (the text service)", phone)
            self.msg.setText(f"Texted {wo['customer']}.")
            return
        url = self.guard(lambda: messages.sms_url(phone, body))
        if not url:
            return
        if uiutil.open_link(url):
            self._mark_sent(kind, wo, "text", phone)
            self.msg.setText(f"The text to {wo['customer']} is open in "
                             "Messages: press Send there.")
        else:
            uiutil.copy_text(body)
            self.msg.setText("This computer has no Messages app for texts; "
                             "the words are copied. Mark sent once sent.")

    def email_clicked(self):
        kind, wo = self._need()
        if wo is None:
            return
        email = messages.contact(self.store, wo)[1]
        if not email:
            self.msg.setText("Type the customer's email and Save contact.")
            return
        subject = messages.render(kind, wo)[0]
        body = self.body.toPlainText().strip()
        if self.web:
            uiutil.open_link(messages.mailto_url(email, subject, body))
            self._mark_sent(kind, wo, "email", email)
            self.msg.setText("The email is open in Mail: press Send there.")
            return
        from .. import mail
        try:
            how = mail.send([email], subject, body)
        except mail.MailError as e:
            self.msg.setText(str(e))
            return
        self._mark_sent(kind, wo, "email", email)
        self.msg.setText(mail.describe(how))

    def copy_clicked(self):
        uiutil.copy_text(self.body.toPlainText())
        self.msg.setText("Copied.")

    def mark_clicked(self):
        kind, wo = self._need()
        if wo is not None:
            self._mark_sent(kind, wo, "by hand", "")
            self.msg.setText("Marked sent.")

    def skip_clicked(self):
        kind, wo = self._need()
        if wo is None:
            return
        if kind != "review":
            self.msg.setText("That's for review requests.")
            return
        wo["no_review"] = True
        workorder.save(self.store, self.path)
        self.reload()
        self.msg.setText(f"No review request for {wo['number']}.")

    # ---- words and accounts ----------------------------------------------------

    def show_words(self):
        self.words.setPlainText(messages.template(self.kind.currentData()))

    def words_clicked(self):
        k = self.kind.currentData()
        if self.guard(lambda: messages.set_template(
                k, self.words.toPlainText()) or True):
            self.msg.setText(f"{messages.NAMES[k]} words saved.")
            self.show_row()

    def reset_clicked(self):
        k = self.kind.currentData()
        messages.set_template(k, messages.DEFAULTS[k])
        self.show_words()
        self.show_row()

    def link_clicked(self):
        if self.guard(lambda: messages.set_review_link(self.link.text())
                      or True):
            self.msg.setText("Review link saved.")
            self.show_row()

    def sms_clicked(self):
        if self.guard(lambda: messages.set_sms(
                self.tw_sid.text(), self.tw_token.text(), self.tw_from.text(),
                self.tw_on.isChecked()) or True):
            self.tw_token.clear()
            self.msg.setText("the text service account saved." if self.tw_on.isChecked()
                             else "Texts from the program are off.")


def open_window(parent=None):
    return uiutil.show(MessagesWindow(parent))
