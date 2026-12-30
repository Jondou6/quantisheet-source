"""Estimate > Supplier Quote Requests (gap 27, Dec 29): the window for
rfq.py. Three tabs - Packages (the materials by package; move an item to
another one), Suppliers (who sells what) and Requests (the details, Make
Quote Requests, and each request's status and quote). The same window runs
on the desktop and, through webqt, on phones, tablets and the web. Nothing
is sent from here: it makes files for you to send."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from . import rfq

TITLE = "Supplier Quote Requests"


def _cell(table, r, c, text, editable=False):
    it = QTableWidgetItem("" if text is None else str(text))
    if not editable:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    table.setItem(r, c, it)


def _txt(table, r, c):
    it = table.item(r, c)
    return (it.text() if it is not None else "").strip()


class SupplierQuotesDialog(QDialog):
    ICOLS = ["Package", "Item", "Quantity", "Unit", "Buy", "Code", "Priced"]
    SCOLS = ["Company", "Contact", "Email", "Phone", "Sells"]
    RCOLS = ["Package", "Supplier", "Email", "Status", "Quote $"]

    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle(TITLE)
        self.resize(940, 600)
        self.data = rfq.read(doc)
        self._busy = False
        outer = QVBoxLayout(self)
        self.top = QLabel("")
        self.top.setWordWrap(True)
        outer.addWidget(self.top)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self._items_tab()
        self._suppliers_tab()
        self._requests_tab()
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.close_saved)
        outer.addWidget(bb)
        self.refresh()

    # ---- Packages ----------------------------------------------------------
    def _items_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        self.tabs.addTab(page, "Packages")
        lay.addWidget(QLabel(
            "The job's materials (priced as Material, assembly parts, and "
            "named takeoff with no price yet), grouped by what each kind of "
            "supplier sells. To move an item, pick its row, choose the "
            "package and Move."))
        self.itable = QTableWidget(0, len(self.ICOLS))
        self.itable.setHorizontalHeaderLabels(self.ICOLS)
        lay.addWidget(self.itable, 1)
        row = QHBoxLayout()
        self.pick = QComboBox()
        self.pick.addItems(rfq.NAMES + [rfq.LEAVE_OUT])
        row.addWidget(QLabel("Package"))
        row.addWidget(self.pick, 1)
        b = QPushButton("Move")
        b.clicked.connect(lambda: self.move_item())
        row.addWidget(b)
        b = QPushButton("Back to Its Own Package")
        b.clicked.connect(lambda: self.move_item(reset=True))
        row.addWidget(b)
        lay.addLayout(row)
        self.sumlab = QLabel("")
        self.sumlab.setWordWrap(True)
        lay.addWidget(self.sumlab)

    def move_item(self, reset=False):
        r = self.itable.currentRow()
        if not 0 <= r < len(self.rows):
            QMessageBox.information(self, TITLE, "Pick an item's row first.")
            return
        it = self.rows[r]
        rfq.move(self.data, it["key"], None if reset or
                 self.pick.currentText() == it["auto"] else
                 self.pick.currentText())
        self.save()
        self.refresh()

    # ---- Suppliers ---------------------------------------------------------
    def _suppliers_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        self.tabs.addTab(page, "Suppliers")
        lay.addWidget(QLabel(
            "Your suppliers and what each sells: in Sells type package names "
            "or their first word, with commas (Electrical, Lumber), or All. "
            "Ask at least three for each package. They are kept with the job "
            "and remembered on this device for the next one."))
        self.stable = QTableWidget(0, len(self.SCOLS))
        self.stable.setHorizontalHeaderLabels(self.SCOLS)
        self.stable.itemChanged.connect(self._supplier_edited)
        lay.addWidget(self.stable, 1)
        row = QHBoxLayout()
        for text, fn in (("Add Supplier", self.add_supplier),
                         ("Remove Supplier", self.remove_supplier),
                         ("Add From Company Directory",
                          self.from_directory)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

    def _supplier_edited(self, _it=None):
        if self._busy:
            return
        t = self.stable
        sups = []
        for r in range(t.rowCount()):
            old = self.data["suppliers"][r] if r < len(
                self.data["suppliers"]) else {}
            sups.append(rfq.clean_supplier(dict(
                id=old.get("id"), company=_txt(t, r, 0),
                contact=_txt(t, r, 1), email=_txt(t, r, 2),
                phone=_txt(t, r, 3), sells=_txt(t, r, 4))))
        self.data["suppliers"] = sups
        self.save()
        self.refresh(keep_suppliers=True)

    def add_supplier(self):
        self.data["suppliers"].append(rfq.clean_supplier(
            {"company": "New supplier"}))
        self.save()
        self.refresh()
        self.tabs.setCurrentIndex(1)

    def remove_supplier(self):
        r = self.stable.currentRow()
        if not 0 <= r < len(self.data["suppliers"]):
            QMessageBox.information(self, TITLE,
                                    "Pick a supplier's row first.")
            return
        self.data["suppliers"].pop(r)
        self.save()
        self.refresh()

    def from_directory(self):
        try:
            from .. import subdir
            contacts = subdir.load()
        except ImportError:
            QMessageBox.information(
                self, TITLE, "The Company Directory is in QuantiSheet on a "
                "computer. Type your suppliers here instead.")
            return
        got = rfq.from_directory(contacts)
        have = {(s["company"].lower(), s["email"].lower())
                for s in self.data["suppliers"]}
        new = [s for s in got if (s["company"].lower(), s["email"].lower())
               not in have]
        if not new:
            QMessageBox.information(
                self, TITLE, "No new suppliers or vendors in the Company "
                "Directory (a contact whose Type is Supplier or Vendor, or "
                "has no type).")
            return
        self.data["suppliers"] += new
        self.save()
        self.refresh()
        QMessageBox.information(self, TITLE,
                                f"Added {len(new)} from the Company "
                                "Directory. Check what each sells.")

    # ---- Requests ----------------------------------------------------------
    def _requests_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        self.tabs.addTab(page, "Requests")
        form = QFormLayout()
        det = self.data.get("details") or {}
        self.due = QLineEdit(det.get("due", ""))
        self.due.setPlaceholderText("Friday 2 PM, or 2027-01-08")
        self.deliver = QLineEdit(det.get("deliver_to", ""))
        self.needed = QLineEdit(det.get("needed_by", ""))
        self.note = QPlainTextEdit(det.get("note", ""))
        self.note.setPlaceholderText("Anything else for every supplier "
                                     "(approved brands, Buy American...)")
        form.addRow("Quote due", self.due)
        form.addRow("Deliver to", self.deliver)
        form.addRow("Needed on site", self.needed)
        form.addRow("Note", self.note)
        lay.addLayout(form)
        row = QHBoxLayout()
        b = QPushButton("Make Quote Requests (.zip)…")
        b.setToolTip("A PDF and an Excel price sheet per package, and an "
                     "unsent email draft to each supplier. Nothing is sent.")
        b.clicked.connect(self.make)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(QLabel(
            "After you send a request, type Sent in its Status; when the "
            "supplier answers, type the quote (Status becomes Quoted), or "
            "No bid."))
        self.rtable = QTableWidget(0, len(self.RCOLS))
        self.rtable.setHorizontalHeaderLabels(self.RCOLS)
        self.rtable.itemChanged.connect(self._request_edited)
        lay.addWidget(self.rtable, 1)

    def _details(self):
        self.data["details"] = {"due": self.due.text(),
                                "deliver_to": self.deliver.text(),
                                "needed_by": self.needed.text(),
                                "note": self.note.toPlainText()}

    def _request_edited(self, it):
        if self._busy:
            return
        r, c = it.row(), it.column()
        if not 0 <= r < len(self.rmap):
            return
        pkg, sup = self.rmap[r]
        try:
            if c == 3:
                rfq.set_request(self.data, pkg, sup, status=it.text())
            elif c == 4:
                rfq.set_request(self.data, pkg, sup, amount=it.text())
        except rfq.RfqError as e:
            QMessageBox.warning(self, TITLE, str(e))
        self.save()
        self.refresh()

    def make(self):
        self._details()
        try:
            data, prepared = rfq.make_zip(self.doc, self.data)
        except rfq.RfqError as e:
            QMessageBox.information(self, TITLE, str(e))
            return
        path, _f = QFileDialog.getSaveFileName(
            self, "Save Quote Requests", "Quote Requests.zip",
            "Zip (*.zip)")
        if not path:
            return
        with open(path, "wb") as f:
            f.write(data)
        self.save()
        self.refresh()
        short = [p for p in rfq.packages(self.doc, self.data) if p["short"]]
        msg = (f"Saved {path}: {len(prepared)} email draft"
               f"{'s' if len(prepared) != 1 else ''} with the requests "
               "attached. Nothing was sent: open each .eml, check it and "
               "send it, then mark it Sent here.")
        if short:
            msg += "\n\nFewer than three suppliers: " + ", ".join(
                p["name"] for p in short)
        QMessageBox.information(self, TITLE, msg)

    # ---- both --------------------------------------------------------------
    def refresh(self, keep_suppliers=False):
        self._busy = True
        try:
            self.rows = rfq.items(self.doc, self.data)
            t = self.itable
            t.setRowCount(len(self.rows))
            for r, it in enumerate(self.rows):
                pkg = it["package"] + ("" if it["package"] == it["auto"]
                                       else " (moved)")
                for c, v in enumerate((pkg, it["desc"], rfq._qty(it["qty"]),
                                       it["unit"], it["buy"], it["code"],
                                       "yes" if it["priced"] else
                                       "not yet")):
                    _cell(t, r, c, v)
            pkgs = rfq.packages(self.doc, self.data, self.rows)
            lines = rfq.summary(pkgs)
            self.sumlab.setText("\n".join(lines) if lines else
                                "No materials yet: price takeoff as "
                                "Material, or name some takeoff.")
            short = sum(1 for p in pkgs if p["short"])
            self.top.setText(
                f"{len(pkgs)} package{'s' if len(pkgs) != 1 else ''}, "
                f"{len(self.data['suppliers'])} supplier"
                f"{'s' if len(self.data['suppliers']) != 1 else ''}"
                + (f"; {short} package{'s' if short != 1 else ''} with fewer "
                   f"than {rfq.MIN_SUPPLIERS} suppliers" if short else "")
                + ". Nothing is sent from QuantiSheet.")
            if not keep_suppliers:
                s = self.stable
                s.setRowCount(len(self.data["suppliers"]))
                for r, sup in enumerate(self.data["suppliers"]):
                    for c, v in enumerate((sup["company"], sup["contact"],
                                           sup["email"], sup["phone"],
                                           ", ".join(sup["sells"]))):
                        _cell(s, r, c, v, True)
            self.rmap = []
            rows = []
            reqs = self.data.get("requests") or {}
            for p in pkgs:
                for sup in p["suppliers"]:
                    q = reqs.get(rfq.req_key(p["name"], sup)) or {}
                    self.rmap.append((p["name"], sup))
                    rows.append((p["name"], sup["company"], sup["email"],
                                 q.get("status", ""), q.get("amount", "")))
            rt = self.rtable
            rt.setRowCount(len(rows))
            for r, vals in enumerate(rows):
                for c, v in enumerate(vals):
                    _cell(rt, r, c, v, c in (3, 4))
        finally:
            self._busy = False

    def save(self):
        self._details()
        self.data = dict(rfq.write(self.doc, self.data))

    def close_saved(self):
        self.save()
        self.accept()


def show(win, modal=True):
    """Open the window for the main window's open drawing."""
    v = getattr(win, "_view", None)
    doc = getattr(v, "doc", None) if v is not None else None
    if doc is None:
        QMessageBox.information(win, TITLE, "Open a drawing first.")
        return None
    dlg = SupplierQuotesDialog(doc, win)
    if modal:
        dlg.exec()
        getattr(win, "_doc_edited", lambda: None)()
    return dlg
