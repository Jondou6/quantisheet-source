"""Estimating Tools > Live Supplier Prices: your own ABC Supply prices,
asked for live (supplier_abc.py), kept in a supplier price list file.

ui.py makes the page with page_class(ui) once its own Page is defined
(this file can't import ui: ui imports it)."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem)

from .. import policy, settings, supplier_abc as abc
from ..acctlink import LinkError
from . import supplier_prices as sp

HEAD = ["", "Item number", "Description", "Unit", "Your price"]


def page_class(ui):
    """The page, as a subclass of ui.Page."""
    Page, _fill, _item = ui.Page, ui._fill, ui._item
    _open_name, _save_name = ui._open_name, ui._save_name

    class LivePricesPage(Page):
        key = "live_prices"
        needs_doc = False

        def __init__(self, tools, client=None):
            super().__init__(tools)
            self.client = client or abc.Client()
            self.accounts, self.found = [], []
            self.pl, self.path = None, ""
            intro = QLabel(
                "Your own prices from ABC Supply, asked for live: search the "
                "catalogue, tick what you buy, and the prices for your account "
                "at your branch go in a supplier price list file. Update "
                "Prices asks again for every item in the file. It only reads "
                "prices; nothing is ordered. One-time setup: sign up at "
                "partners-developer.abcsupply.com (free), make an app, request "
                "Production access with your ABC account number, and copy its "
                "Client ID and Client Secret here. They stay on this computer, "
                "encrypted. Home Depot and Lowe's give prices only to their "
                "partner programs, so they are not here.")
            intro.setWordWrap(True)
            intro.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.lay.addWidget(intro)
            form = QFormLayout()
            self.cid = QLineEdit(self.client.client_id)
            self.secret = QLineEdit(self.client.secret)
            self.secret.setEchoMode(QLineEdit.Password)
            self.sandbox = QCheckBox("These are sandbox keys (ABC's test "
                                     "accounts, not your prices)")
            self.sandbox.setChecked(self.client.sandbox)
            form.addRow("Client ID:", self.cid)
            form.addRow("Client Secret:", self.secret)
            form.addRow("", self.sandbox)
            self.account = QComboBox()
            self.branch = QComboBox()
            self.account.currentIndexChanged.connect(lambda _i: self._branches())
            form.addRow("Your ABC account:", self.account)
            form.addRow("Branch:", self.branch)
            self.lay.addLayout(form)
            self.b_connect, = self.buttons(("Connect and List My Accounts",
                                            self.connect))
            row = QHBoxLayout()
            self.text = QLineEdit()
            self.text.setPlaceholderText("Search ABC Supply: a description or "
                                         "an item number")
            self.text.returnPressed.connect(lambda: self._safe(self.search))
            row.addWidget(self.text, 1)
            b = QPushButton("Search")
            b.clicked.connect(lambda _c=False: self._safe(self.search))
            row.addWidget(b)
            self.lay.addLayout(row)
            self.table = QTableWidget()
            self.lay.addWidget(self.table)
            self.buttons(("Price Ticked and Add to Price List…", self.add),
                         ("Open a Price List…", self.open_list),
                         ("Update Prices in the Price List", self.update))
            self.file_lab = QLabel("No price list open yet: the first Add asks "
                                   "where to save it.")
            self.file_lab.setWordWrap(True)
            self.lay.addWidget(self.file_lab)
            self.lay.addWidget(self.msg)

        # ---- helpers -----------------------------------------------------------
        def _safe(self, slot):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                slot()
            except (LinkError, policy.Blocked, sp.PriceListError, OSError) as e:
                self.msg.setText(str(e))
            except Exception as e:                            # noqa: BLE001
                import logging
                logging.getLogger(__name__).warning("live prices failed",
                                                    exc_info=True)
                self.msg.setText(str(e))
            finally:
                QApplication.restoreOverrideCursor()

        def _keys(self):
            c = self.client
            new = (self.cid.text().strip(), self.secret.text().strip(),
                   self.sandbox.isChecked())
            if (c.client_id, c.secret, c.sandbox) != new:
                c.client_id, c.secret, c.sandbox = new
                c._token = ""
                if not c._fixed_hosts:
                    c.auth, c.api = abc.HOSTS[c.sandbox]
                c.save_keys()

        def _branches(self):
            self.branch.clear()
            a = self.account.currentData()
            for b in (a or {}).get("branches") or []:
                self.branch.addItem(
                    f"{b['number']}  {b['name']}"
                    + ("  (home branch)" if b["home"] else ""), b["number"])

        def _where(self):
            a = self.account.currentData()
            if not a or self.branch.currentData() is None:
                raise LinkError("Click Connect and List My Accounts, then pick "
                                "your account and branch.")
            return a["ship_to"], self.branch.currentData(), a["name"]

        def _show_file(self):
            self.file_lab.setText(
                f"Price list: {self.path}  ({len(self.pl['items'])} item(s), "
                f"prices as of {self.pl.get('effective') or '?'})")

        # ---- steps -------------------------------------------------------------
        def connect(self):
            self._keys()
            self.accounts = self.client.accounts()
            saved = settings.get(abc.S_ACCOUNT) or {}
            self.account.blockSignals(True)
            self.account.clear()
            for a in self.accounts:
                self.account.addItem(f"{a['ship_to']}  {a['name']}", a)
            i = next((n for n, a in enumerate(self.accounts)
                      if a["ship_to"] == saved.get("ship_to")), 0)
            self.account.setCurrentIndex(i if self.accounts else -1)
            self.account.blockSignals(False)
            self._branches()
            j = self.branch.findData(saved.get("branch"))
            if j >= 0:
                self.branch.setCurrentIndex(j)
            self.msg.setText(
                f"Connected to ABC Supply: {len(self.accounts)} account(s)."
                if self.accounts else
                "Connected, but ABC Supply lists no account for these keys. "
                "Production keys see the account they were approved for; "
                "sandbox keys see ABC's test accounts.")

        def search(self):
            self._keys()
            branch = self.branch.currentData() or ""
            self.found, total = self.client.search(self.text.text(), branch)
            rows = []
            for it in self.found:
                tick = QTableWidgetItem()
                tick.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                tick.setCheckState(Qt.Unchecked)
                rows.append([tick, it["sku"], it["desc"]
                             + ("  (sold by length)" if it["by_length"] else ""),
                             _item("", True), ""])
            _fill(self.table, HEAD, rows)
            for r, it in enumerate(self.found):
                cb = QComboBox()
                cb.addItems(it["units"] or [""])
                self.table.setCellWidget(r, 3, cb)
            self.table.setColumnWidth(3, 84)      # room for the unit box
            self.msg.setText(
                f"{total} item(s) found" + (f"; the first {len(self.found)} "
                                            "are shown. Narrow the search to "
                                            "see the rest." if total >
                                            len(self.found) else ".")
                if total else "Nothing found. Try fewer words, or the item "
                "number.")

        def ticked(self):
            out = []
            for r, it in enumerate(self.found):
                t = self.table.item(r, 0)
                if t is not None and t.checkState() == Qt.Checked:
                    cb = self.table.cellWidget(r, 3)
                    out.append(dict(it, unit=cb.currentText() if cb else ""))
            return out

        def add(self, path=None):
            picks = self.ticked()
            if not picks:
                raise LinkError("Tick the items to price first.")
            ship_to, branch, name = self._where()
            if self.pl is None:
                path = path or _save_name(self, "Save the ABC Supply price "
                                          "list", "ABC Supply prices.json",
                                          "JSON (*.json)")
                if not path:
                    return None
                if os.path.exists(path):
                    self.open_list(path)
                else:
                    self.pl, self.path = abc.new_list(ship_to, branch,
                                                      name), path
            if (self.pl["abc"]["ship_to"], self.pl["abc"]["branch"]) != \
                    (ship_to, branch):
                raise LinkError(
                    "The open price list is for account "
                    f"{self.pl['abc']['ship_to']}, branch "
                    f"{self.pl['abc']['branch']}. Pick that account and "
                    "branch, or open another price list.")
            res = abc.add_items(self.client, self.pl, picks)
            for r, it in enumerate(self.found):
                hit = sp.find(self.pl, sku=it["sku"])
                if hit and any(p["sku"] == it["sku"] for p in picks):
                    self.table.setItem(r, 4, _item(
                        f"{hit['price']} / {hit['unit']}"))
            if res["added"] or res["updated"]:
                sp._save(self.pl, self.path, overwrite=True)
                settings.set(abc.S_ACCOUNT, {"ship_to": ship_to,
                                             "branch": branch, "name": name})
            self._show_file()
            msg = (f"{res['added']} item(s) added and {res['updated']} "
                   "re-priced in the price list.")
            if res["skipped"]:
                msg += " Left out: " + "; ".join(
                    f"{sku} ({why})" for sku, why in res["skipped"][:8]) + "."
            self.msg.setText(msg)
            return res

        def open_list(self, path=None):
            path = path or _open_name(self, "ABC Supply price list file",
                                      "JSON (*.json)")
            if not path:
                return None
            pl = sp.load(path)
            if not abc.is_abc(pl):
                raise LinkError("That price list wasn't made from ABC Supply "
                                "here, so there is nothing to ask ABC about. "
                                "Open one this page saved.")
            self.pl, self.path = pl, path
            self._show_file()
            self.msg.setText("")
            return pl

        def update(self):
            if self.pl is None and self.open_list() is None:
                return None
            self._keys()
            res = abc.update_prices(self.client, self.pl)
            sp._save(self.pl, self.path, overwrite=True)
            self._show_file()
            rows = [["", sku, desc, "", f"{old} → {new}"]
                    for sku, desc, old, new in res["changed"]]
            self.found = []
            _fill(self.table, HEAD, rows)
            msg = (f"{len(res['changed'])} price(s) changed, {res['same']} the "
                   "same. The file is saved; the one before is in the data "
                   "folder's backups.")
            if res["skipped"]:
                msg += " No price from ABC Supply for: " + "; ".join(
                    f"{sku} ({why})" for sku, why in res["skipped"][:8]) + "."
            self.msg.setText(msg)
            return res

    return LivePricesPage
