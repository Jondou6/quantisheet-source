"""Online Booking & Payments (Dec 12). open_window(parent).

Both are opt-in.

Booking: the office's email and the services offered make a booking page
(one .html file for the company website). A request that comes in by
email is pasted here and becomes an unassigned work order.

Payments: with the office's the card processor account turned on, an invoice gets a
pay link (card or bank transfer); Text / Email sends it with the
invoice's words, and Check for payment marks it paid. Pay links are made
on a computer; the web shows them.
"""
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QTabWidget, QVBoxLayout,
                               QWidget)

from . import booking, messages, payments, uiutil, workorder


class OnlineWindow(uiutil.Desk):
    def __init__(self, parent=None):
        super().__init__("Online Booking & Payments", parent)
        self.path = workorder.default_path()
        self.web = uiutil.on_web()
        self.tabs = QTabWidget()
        self.root.addWidget(self.tabs, 1)
        self.tabs.addTab(self._booking_tab(), "Online booking")
        self.tabs.addTab(self._pay_tab(), "Card & bank payments")
        self.finish()
        self.reload()

    # ---- booking ----------------------------------------------------------------

    def _booking_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.office = QLineEdit(booking.office_email())
        self.office.setPlaceholderText("Email booking requests go to")
        self.office.setAccessibleName("Booking email")
        self.svc = QPlainTextEdit("\n".join(booking.services()))
        self.svc.setAccessibleName("Services offered, one a line")
        self.svc.setMaximumHeight(110)
        lay.addWidget(QLabel("Booking requests go to"))
        lay.addWidget(self.office)
        lay.addWidget(QLabel("Services offered (one a line)"))
        lay.addWidget(self.svc)
        lay.addLayout(self._row(("Save booking page…", self.page_clicked)))
        lay.addWidget(QLabel(
            "Put the page on your website and link to it. A customer's "
            "request arrives as an email; paste it below."))
        self.paste = QPlainTextEdit()
        self.paste.setPlaceholderText("Paste the booking email here")
        self.paste.setAccessibleName("Booking email pasted")
        lay.addWidget(self.paste, 1)
        lay.addLayout(self._row(("Make work order", self.request_clicked)))
        return w

    def _row(self, *pairs):
        from PySide6.QtWidgets import QPushButton
        row = QHBoxLayout()
        for label, fn in pairs:
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        return row

    def page_clicked(self, _checked=False, path=None):
        from PySide6.QtWidgets import QFileDialog
        from .. import proposal
        from . import files

        def go():
            booking.set_office_email(self.office.text())
            booking.set_services(self.svc.toPlainText())
            return booking.page_html(proposal.company())
        page = self.guard(go)
        if not page:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Booking page", files.path_for("booking.html"),
                "Web page (*.html)")
        if not path:
            return None
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
        self.msg.setText(f"Saved {path}. Put it on your website.")
        return path

    def request_clicked(self):
        def go():
            req = booking.parse(self.paste.toPlainText())
            return booking.make_work_order(self.store, req)
        wo_id = self.guard(go)
        if wo_id:
            workorder.save(self.store, self.path)
            wo = workorder.get(self.store, wo_id)
            self.paste.clear()
            self.msg.setText(f"{wo['number']} made for {wo['customer']}. Put "
                             "it on a day in the Dispatch Calendar.")

    # ---- payments ---------------------------------------------------------------

    def _pay_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.pay_state = QLabel("")
        self.pay_state.setWordWrap(True)
        lay.addWidget(self.pay_state)
        k = QHBoxLayout()
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("the card processor secret key (sk_live_... / "
                                    "sk_test_...)")
        self.key.setAccessibleName("the card processor key")
        self.on = QCheckBox("Card & bank payments on")
        from .. import settings
        self.on.setChecked(bool(settings.get("service_cardpay_on")))
        k.addWidget(self.key, 1)
        k.addWidget(self.on)
        if not self.web:
            lay.addLayout(k)
            lay.addLayout(self._row(("Save the card processor account", self.key_clicked)))
        self.inv = uiutil.table(["Invoice", "Date", "Customer", "Total",
                                 "Payment"])
        self.inv.setAccessibleName("Invoices")
        lay.addWidget(self.inv, 1)
        lay.addLayout(self._row(("Make pay link", self.link_clicked),
                                ("Text link", self.text_clicked),
                                ("Email link", self.email_clicked),
                                ("Copy link", self.copy_clicked),
                                ("Check for payment", self.check_clicked)))
        return w

    def _pay_text(self):
        if self.web:
            return ("Pay links are made in QuantiSheet on a computer (a "
                    "the card processor key never goes in a web page). Links made there "
                    "show here once the work orders are on this device.")
        if not payments.ready():
            return ("Off. With a card processor account (no monthly fee; the card processor "
                    "charges per payment), an invoice gets a link the "
                    "customer pays by card or bank transfer. Turn the "
                    "methods on in the card processor's dashboard under Payment "
                    "methods.")
        return ("On" + (" - TEST mode: no real money moves." if
                        payments.test_mode() else "."))

    def reload(self):
        self.store = workorder.load(self.path)
        self.pay_state.setText(self._pay_text())
        self.invoices = list(reversed(self.store.get("invoices") or []))
        uiutil.fill(self.inv, [[i["number"], i.get("date", ""),
                                i.get("customer", ""), str(i.get("total", "")),
                                payments.status(i)] for i in self.invoices],
                    ids=[i["id"] for i in self.invoices])

    def _invoice(self):
        inv_id = uiutil.selected_id(self.inv)
        for i in self.invoices:
            if i["id"] == inv_id:
                return i
        self.msg.setText("Pick an invoice first.")
        return None

    def _keep(self):
        row = self.inv.currentRow()
        workorder.save(self.store, self.path)
        self.reload()
        if row >= 0:
            self.inv.setCurrentCell(row, 0)

    def key_clicked(self):
        if self.guard(lambda: payments.set_key(self.key.text(),
                                               self.on.isChecked()) or True):
            self.key.clear()
            self.reload()
            self.msg.setText("Saved.")

    def link_clicked(self, _checked=False, fetch=None):
        inv = self._invoice()
        if inv is None:
            return None
        url = self.guard(lambda: payments.make_link(inv, fetch=fetch))
        if url:
            self._keep()
            self.msg.setText(f"Pay link for {inv['number']}: {url}")
        return url

    def _wo_for(self, inv):
        try:
            return workorder.get(self.store, inv.get("work_order_id"))
        except workorder.WorkOrderError:
            return {"customer": inv.get("customer", ""),
                    "site": inv.get("site", "")}

    def _ready_link(self):
        inv = self._invoice()
        if inv is None:
            return None, None
        if not inv.get("pay_url"):
            self.msg.setText("Make the pay link first.")
            return None, None
        return inv, self._wo_for(inv)

    def text_clicked(self):
        inv, wo = self._ready_link()
        if inv is None:
            return
        phone = messages.contact(self.store, wo)[0]
        if not phone:
            self.msg.setText("No mobile for this customer (Reminders & "
                             "Reviews > Save contact).")
            return
        body = messages.render("invoice", wo, inv["pay_url"])[1]
        if messages.sms_ready() and not self.web:
            if self.guard(lambda: messages.sms_send(phone, body)) is None:
                return
        elif not uiutil.open_link(messages.sms_url(phone, body)):
            uiutil.copy_text(body)
            self.msg.setText("The words are copied.")
        inv["pay_sent"] = True
        self._keep()

    def email_clicked(self):
        inv, wo = self._ready_link()
        if inv is None:
            return
        email = messages.contact(self.store, wo)[1]
        if not email:
            self.msg.setText("No email for this customer (Reminders & "
                             "Reviews > Save contact).")
            return
        subject, body = messages.render("invoice", wo, inv["pay_url"])
        if self.web:
            uiutil.open_link(messages.mailto_url(email, subject, body))
        else:
            from .. import mail
            try:
                self.msg.setText(mail.describe(mail.send([email], subject,
                                                         body)))
            except mail.MailError as e:
                self.msg.setText(str(e))
                return
        inv["pay_sent"] = True
        self._keep()

    def copy_clicked(self):
        inv, _wo = self._ready_link()
        if inv is not None:
            uiutil.copy_text(inv["pay_url"])
            self.msg.setText("Copied: " + inv["pay_url"])

    def check_clicked(self, _checked=False, fetch=None):
        inv = self._invoice()
        if inv is None:
            return None
        got = self.guard(lambda: payments.check_paid(inv, fetch=fetch))
        if got is None:
            return None
        self._keep()
        self.msg.setText(payments.status(inv) if got else
                         "Not paid yet." + (" A bank payment is on its way."
                                            if inv.get("pay_pending") else ""))
        return got


def open_window(parent=None):
    return uiutil.show(OnlineWindow(parent))
