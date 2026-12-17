"""The Leads & Homeowners window (Estimate > Leads & Homeowners…, and the
start page): the sales list (leads.py) and the homeowner packets
(homeowner.py). Nothing here sends anything: a follow-up email opens in
the user's own email program, and a packet is a file the user sends."""
import datetime as _dt
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QColorDialog, QComboBox,
                               QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit,
                               QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget)

from . import homeowner as H
from . import leads as L
from . import proposal, settings
from .dmoney import c2

TITLE = "Leads & Homeowners"
STAGE_BG = {"Won": "#cdf0cd", "Lost": "#ffcdcd", "Estimate sent": "#c8e6ff",
            "Site visit": "#fff1bd"}


def _money(v):
    if v is None or v == "":
        return ""
    return ("-" if v < 0 else "") + f"${abs(v):,.0f}" if float(v).is_integer() \
        else ("-" if v < 0 else "") + f"${c2(abs(v)):,.2f}"


def _num(v):
    return "" if v is None else (f"{c2(v):.2f}".rstrip("0").rstrip(".")
                                 if isinstance(v, float) else str(v))


def _ro(text):
    it = QTableWidgetItem(str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


# ---- leads ---------------------------------------------------------------

class LeadDialog(QDialog):
    def __init__(self, parent, lead=None):
        super().__init__(parent)
        self.lead = dict(lead or {"stage": "New"})
        self.setWindowTitle("Lead" if lead else "New Lead")
        self.resize(560, 620)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.w = {}
        for k, label in (("name", "Name *"), ("phone", "Phone"),
                         ("email", "Email"), ("address", "Address"),
                         ("project_type", "Project (kitchen, addition…)"),
                         ("value", "Value $ (what it might be worth)")):
            e = QLineEdit(_num(self.lead.get(k)) if k == "value"
                          else str(self.lead.get(k) or ""))
            f.addRow(label, e)
            self.w[k] = e
        for k, label, items in (("source", "Source", ("",) + L.SOURCES),
                                ("stage", "Stage", L.STAGES),
                                ("lost_reason", "If lost: why",
                                 ("",) + L.LOST_REASONS)):
            c = QComboBox()
            c.setEditable(k == "source")
            c.addItems(list(items))
            c.setCurrentText(str(self.lead.get(k) or ""))
            f.addRow(label, c)
            self.w[k] = c
        self.w["next_date"] = QLineEdit(self.lead.get("next_date", ""))
        self.w["next_date"].setPlaceholderText("2026-12-14 or 12/14/2026 "
                                               "(blank: set from the stage)")
        self.w["next_what"] = QLineEdit(self.lead.get("next_what", ""))
        f.addRow("Next follow-up", self.w["next_date"])
        f.addRow("Next step", self.w["next_what"])
        self.w["notes"] = QPlainTextEdit(self.lead.get("notes", ""))
        self.w["notes"].setMaximumHeight(90)
        f.addRow("Notes", self.w["notes"])
        v.addLayout(f)
        self.w["stage"].currentTextChanged.connect(self._lost_on)
        self._lost_on()
        if self.lead.get("activity"):
            v.addWidget(QLabel("Activity"))
            act = QPlainTextEdit("\n".join(
                f"{a['at']}  {a['what']}" for a in
                reversed(self.lead["activity"])))
            act.setReadOnly(True)
            act.setMaximumHeight(120)
            v.addWidget(act)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _lost_on(self):
        self.w["lost_reason"].setEnabled(
            self.w["stage"].currentText() == "Lost")

    def values(self):
        out = dict(self.lead)
        for k, e in self.w.items():
            if isinstance(e, QComboBox):
                out[k] = e.currentText() if e.isEnabled() else ""
            elif isinstance(e, QPlainTextEdit):
                out[k] = e.toPlainText()
            else:
                out[k] = e.text()
        return out

    def save(self):
        try:
            self.lead = L.save(self.values())
        except L.LeadError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return
        self.accept()


class LeadsTab(QWidget):
    COLS = ("Name", "Project", "Value", "Source", "Stage", "Next follow-up",
            "Next step", "Phone", "Email")

    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        for text, fn in (("Add a Lead…", self.add), ("Edit…", self.edit),
                         ("Follow-up Done", self.done),
                         ("Follow-up Email", self.email),
                         ("Add a Note…", self.note),
                         ("Homeowner Packet", self.packet),
                         ("Remove", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
        top.addStretch(1)
        self.show_ = QComboBox()
        self.show_.addItems(["Open leads", "Follow-ups due", "Everything"])
        self.show_.currentIndexChanged.connect(self.load)
        top.addWidget(self.show_)
        v.addLayout(top)
        self.info = QLabel()
        self.info.setWordWrap(True)
        v.addWidget(self.info)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)
        self.table.doubleClicked.connect(self.edit)
        v.addWidget(self.table)
        io = QHBoxLayout()
        for text, fn in (("Import CSV…", self.import_csv),
                         ("Export CSV…", self.export_csv)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            io.addWidget(b)
        io.addStretch(1)
        v.addLayout(io)
        self.items = []
        self.load()

    def load(self):
        items = sorted(L.load(), key=L.sort_key)
        due = {o["id"]: late for o, late in L.due(items)}
        mode = self.show_.currentIndex()
        if mode == 0:
            shown = [o for o in items if o["stage"] in L.OPEN]
        elif mode == 1:
            shown = [o for o in items if o["id"] in due]
        else:
            shown = items
        self.items = shown
        self.table.setRowCount(len(shown))
        for r, o in enumerate(shown):
            nxt = o["next_date"]
            if o["id"] in due:
                nxt += " (today)" if not due[o["id"]] else \
                    f" ({due[o['id']]} days late)"
            stage = o["stage"] + (f" ({o['lost_reason'].lower()})"
                                  if o["stage"] == "Lost" and
                                  o["lost_reason"] else "")
            for c, t in enumerate((o["name"], o["project_type"],
                                   _money(o["value"]), o["source"], stage,
                                   nxt, o["next_what"], o["phone"],
                                   o["email"])):
                it = _ro(t)
                if c == 4 and o["stage"] in STAGE_BG:
                    it.setBackground(QColor(STAGE_BG[o["stage"]]))
                if c == 5 and o["id"] in due:
                    it.setForeground(QColor("#b3261e"))
                self.table.setItem(r, c, it)
        s = L.summary(items)
        self.info.setText(
            f"{s['open']} open lead(s) worth {_money(s['open_value']) or '$0'}"
            f" · {len(due)} follow-up(s) due · win rate "
            + (f"{s['rate']}%" if s["rate"] is not None else "not enough yet")
            + " · Moving a lead to a stage sets its next follow-up; Follow-up "
            "Email writes the email in your own email program.")

    def current(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.items):
            return self.items[r]
        QMessageBox.information(self, TITLE, "Pick a lead in the list "
                                "first.")
        return None

    def add(self):
        d = LeadDialog(self)
        if d.exec():
            self.load()
            self.dlg.refresh_pipeline()

    def edit(self, *_a):
        o = self.current()
        if o and LeadDialog(self, o).exec():
            self.load()
            self.dlg.refresh_pipeline()

    def done(self):
        o = self.current()
        if o:
            L.done_follow_up(o["id"])
            self.load()

    def note(self):
        o = self.current()
        if not o:
            return
        t, ok = QInputDialog.getText(self, TITLE, f"What happened with "
                                     f"{o['name']}? (a call, a visit…)")
        if ok and t.strip():
            L.note(o["id"], t)
            self.load()

    def email(self):
        o = self.current()
        if not o:
            return
        subject, _body, link = L.follow_up_email(
            o, proposal.company(), settings.get("author") or "")
        QDesktopServices.openUrl(QUrl(link))
        L.note(o["id"], f"Email opened: {subject}")
        self.load()

    def packet(self):
        o = self.current()
        if not o:
            return
        if o["packet"]:
            try:
                p = H.get(o["packet"])
            except H.PacketError:
                p = H.from_lead(o)
        else:
            p = H.from_lead(o)
        d = PacketDialog(self, p)
        d.exec()
        if d.saved and not o["packet"]:
            L.link_packet(o["id"], d.saved["id"])
        self.load()
        self.dlg.packets.load()

    def remove(self):
        o = self.current()
        if o and QMessageBox.question(
                self, TITLE, f"Take {o['name']} off the list? This can't be "
                "undone.") == QMessageBox.Yes:
            L.remove(o["id"])
            self.load()
            self.dlg.refresh_pipeline()

    def import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Leads",
                                              settings.last_dir(),
                                              "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                r = L.from_csv(f.read())
        except (OSError, L.LeadError) as e:
            QMessageBox.warning(self, TITLE, str(e))
            return
        self.load()
        self.dlg.refresh_pipeline()
        QMessageBox.information(
            self, TITLE, f"Added {r['added']} lead(s)"
            + (f", {r['skipped']} already on the list" if r["skipped"]
               else "") + "." + ("\n\n" + "\n".join(r["problems"][:20])
                                 if r["problems"] else ""))

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Leads", os.path.join(settings.last_dir(),
                                               "Leads.csv"),
            "CSV files (*.csv)")
        if path:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write(L.to_csv())


class PipelineTab(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        self.head = QLabel()
        self.head.setWordWrap(True)
        v.addWidget(self.head)
        self.stages = QTableWidget(0, 3)
        self.stages.setHorizontalHeaderLabels(["Stage", "Leads", "Value"])
        self.sources = QTableWidget(0, 7)
        self.sources.setHorizontalHeaderLabels(
            ["Source", "Leads", "Open", "Won", "Lost", "Win rate", "Won $"])
        self.lost = QTableWidget(0, 2)
        self.lost.setHorizontalHeaderLabels(["Why lost", "Leads"])
        for t, label in ((self.stages, "By stage"),
                         (self.sources, "Where your work comes from"),
                         (self.lost, "Why leads were lost")):
            t.setEditTriggers(QAbstractItemView.NoEditTriggers)
            t.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeToContents)
            v.addWidget(QLabel(f"<b>{label}</b>"))
            v.addWidget(t)
        self.load()

    def load(self):
        s = L.summary()
        self.head.setText(
            f"<b>{s['open']} open lead(s), {_money(s['open_value']) or '$0'}"
            "</b> · win rate " + (f"{s['rate']}%" if s["rate"] is not None
                                  else "not enough yet")
            + " (won ÷ (won + lost))"
            + (f" · {s['days_to_win']} days from first contact to won, on "
               "average" if s["days_to_win"] is not None else ""))
        self.stages.setRowCount(len(s["stages"]))
        for r, x in enumerate(s["stages"]):
            for c, t in enumerate((x["stage"], x["n"], _money(x["value"]))):
                self.stages.setItem(r, c, _ro(t))
        self.sources.setRowCount(len(s["sources"]))
        for r, x in enumerate(s["sources"]):
            for c, t in enumerate((x["source"], x["leads"], x["open"],
                                   x["won"], x["lost"],
                                   "" if x["rate"] is None
                                   else f"{x['rate']}%",
                                   _money(x["won_value"]))):
                self.sources.setItem(r, c, _ro(t))
        self.lost.setRowCount(len(s["lost_reasons"]))
        for r, (k, n) in enumerate(s["lost_reasons"]):
            self.lost.setItem(r, 0, _ro(k))
            self.lost.setItem(r, 1, _ro(n))


# ---- packets ---------------------------------------------------------------

class RowsTable(QWidget):
    """A list of rows to type into: (key, heading, kind) with kind "text",
    "money", "status:<choices>" or "long". Keeps each row's other keys
    (id, photos, signed...). `locked(row)` makes a row read-only."""

    def __init__(self, cols, add_text, rows=(), locked=None, new=None):
        super().__init__()
        self.cols, self.locked, self.new = cols, locked, new or (lambda: {})
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.t = QTableWidget(0, len(cols))
        self.t.setHorizontalHeaderLabels([c[1] for c in cols])
        self.t.horizontalHeader().setSectionResizeMode(
            QHeaderView.Interactive)
        self.t.horizontalHeader().setStretchLastSection(True)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        v.addWidget(self.t)
        h = QHBoxLayout()
        self.add_btn = QPushButton(add_text)
        self.add_btn.clicked.connect(lambda: self.add(self.new()))
        rm = QPushButton("Remove")
        rm.clicked.connect(self.remove)
        h.addWidget(self.add_btn)
        h.addWidget(rm)
        self.extra = h
        h.addStretch(1)
        v.addLayout(h)
        self.rows = []
        for r in rows:
            self.add(r)
        self.t.resizeColumnsToContents()

    def add(self, row):
        r = self.t.rowCount()
        self.t.insertRow(r)
        self.rows.append(dict(row))
        lock = bool(self.locked and self.locked(row))
        for c, (k, _h, kind) in enumerate(self.cols):
            val = row.get(k)
            if kind.startswith("status:"):
                box = QComboBox()
                choices = kind[7:].split("|")
                if lock:
                    choices = [x for x in choices if x in ("Approved",
                                                           "Void")]
                box.addItems(choices)
                box.setCurrentText(str(val or choices[0]))
                self.t.setCellWidget(r, c, box)
                continue
            text = _num(val) if kind == "money" else str(val if val is
                                                         not None else "")
            it = QTableWidgetItem(text)
            if lock or kind == "ro":
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.t.setItem(r, c, it)

    def remove(self):
        r = self.t.currentRow()
        if r < 0:
            return
        if self.locked and self.locked(self.rows[r]):
            QMessageBox.information(self, TITLE, "A signed change order "
                                    "can't be removed. Set it to Void.")
            return
        self.t.removeRow(r)
        del self.rows[r]

    def values(self):
        out = []
        for r, base in enumerate(self.rows):
            row = dict(base)
            for c, (k, _h, kind) in enumerate(self.cols):
                if kind == "ro":
                    continue
                w = self.t.cellWidget(r, c)
                if w is not None:
                    row[k] = w.currentText()
                else:
                    it = self.t.item(r, c)
                    row[k] = it.text() if it else ""
            out.append(row)
        return out


class SelectionsEditor(QWidget):
    """Selections on the left; the one picked, its options and their
    photos on the right."""

    def __init__(self, sels):
        super().__init__()
        self.sels = [dict(s, options=[dict(o) for o in s.get("options")
                                      or []]) for s in sels]
        self.cur = -1
        h = QHBoxLayout(self)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.show_sel)
        left.addWidget(self.list)
        lb = QHBoxLayout()
        for text, fn in (("Add", self.add), ("Remove", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            lb.addWidget(b)
        left.addLayout(lb)
        h.addLayout(left, 1)
        right = QVBoxLayout()
        f = QFormLayout()
        self.cat, self.loc = QLineEdit(), QLineEdit()
        self.allow, self.due, self.note = QLineEdit(), QLineEdit(), \
            QLineEdit()
        self.due.setPlaceholderText("2026-12-14")
        f.addRow("What (flooring, tile…)", self.cat)
        f.addRow("Where", self.loc)
        f.addRow("Allowance $", self.allow)
        f.addRow("Choose by", self.due)
        f.addRow("Note", self.note)
        right.addLayout(f)
        self.chosen = QLabel()
        self.chosen.setWordWrap(True)
        right.addWidget(self.chosen)
        self.opts = QTableWidget(0, 4)
        self.opts.setHorizontalHeaderLabels(["Option", "Price $",
                                             "Details", "Photo"])
        self.opts.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        self.opts.setSelectionBehavior(QAbstractItemView.SelectRows)
        right.addWidget(self.opts)
        ob = QHBoxLayout()
        for text, fn in (("Add an Option", self.add_opt),
                         ("Photo…", self.photo),
                         ("Remove Option", self.rm_opt)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            ob.addWidget(b)
        ob.addStretch(1)
        right.addLayout(ob)
        h.addLayout(right, 3)
        self.cat.textEdited.connect(self._label)
        self.refill()

    def refill(self):
        self.list.blockSignals(True)
        self.list.clear()
        for s in self.sels:
            self.list.addItem(self._name(s))
        self.list.blockSignals(False)
        self.cur = -1
        if self.sels:
            self.list.setCurrentRow(0)
        else:
            self.show_sel(-1)

    @staticmethod
    def _name(s):
        return (s.get("category") or "(new)") + (
            f" · {s['location']}" if s.get("location") else "") + (
            " ✓" if s.get("choice") else "")

    def _label(self):
        if self.cur >= 0:
            self.sels[self.cur]["category"] = self.cat.text()
            self.list.item(self.cur).setText(self._name(self.sels[self.cur]))

    def keep(self):
        if not 0 <= self.cur < len(self.sels):
            return
        s = self.sels[self.cur]
        s.update(category=self.cat.text(), location=self.loc.text(),
                 allowance=self.allow.text(), due=self.due.text(),
                 note=self.note.text())
        opts = []
        for r in range(self.opts.rowCount()):
            base = self.opts.item(r, 0).data(Qt.UserRole) or {}
            o = dict(base)
            o["name"] = self.opts.item(r, 0).text()
            o["price"] = self.opts.item(r, 1).text()
            o["description"] = self.opts.item(r, 2).text()
            opts.append(o)
        s["options"] = opts

    def show_sel(self, i):
        self.keep()
        self.cur = i
        on = 0 <= i < len(self.sels)
        for w in (self.cat, self.loc, self.allow, self.due, self.note,
                  self.opts):
            w.setEnabled(on)
        s = self.sels[i] if on else {}
        self.cat.setText(s.get("category", "") or "")
        self.loc.setText(s.get("location", "") or "")
        self.allow.setText(_num(s.get("allowance")))
        self.due.setText(s.get("due", "") or "")
        self.note.setText(s.get("note", "") or "")
        ch = s.get("choice")
        self.chosen.setText(
            f"<b>Chosen: {ch['name']}</b> {_money(ch['price'])}"
            + (f" by {ch['by']}" if ch.get("by") else "")
            + (f" · {ch['note']}" if ch.get("note") else "") if ch else "")
        self.opts.setRowCount(0)
        for o in s.get("options", []):
            self._opt_row(o)

    def _opt_row(self, o):
        r = self.opts.rowCount()
        self.opts.insertRow(r)
        it = QTableWidgetItem(o.get("name", ""))
        it.setData(Qt.UserRole, o)
        self.opts.setItem(r, 0, it)
        self.opts.setItem(r, 1, QTableWidgetItem(_num(o.get("price"))))
        self.opts.setItem(r, 2, QTableWidgetItem(o.get("description", "")))
        self.opts.setItem(r, 3, self._photo_cell(o.get("photo")))

    @staticmethod
    def _photo_cell(name):
        ph = _ro("photo" if name else "")
        p = H.photo_path(name)
        if p:
            ph.setData(Qt.DecorationRole, QPixmap(p).scaled(
                48, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        return ph

    def add(self):
        self.keep()
        self.sels.append({"category": "", "options": [], "choice": None})
        self.list.addItem("(new)")
        self.list.setCurrentRow(len(self.sels) - 1)
        self.cat.setFocus()

    def remove(self):
        i = self.cur
        if 0 <= i < len(self.sels):
            self.cur = -1
            del self.sels[i]
            self.refill()

    def add_opt(self):
        if self.cur >= 0:
            self._opt_row({"name": "", "price": None, "description": "",
                           "photo": ""})

    def rm_opt(self):
        r = self.opts.currentRow()
        if r >= 0:
            self.opts.removeRow(r)

    def photo(self):
        r = self.opts.currentRow()
        if r < 0:
            QMessageBox.information(self, TITLE, "Pick an option first.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Photo for this option", settings.last_dir(),
            "Pictures (*.jpg *.jpeg *.png)")
        if not path:
            return
        try:
            name = H.store_photo(path)
        except H.PacketError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return
        o = dict(self.opts.item(r, 0).data(Qt.UserRole) or {})
        o["photo"] = name
        self.opts.item(r, 0).setData(Qt.UserRole, o)
        self.opts.setItem(r, 3, self._photo_cell(name))

    def values(self):
        self.keep()
        return self.sels


class PacketDialog(QDialog):
    def __init__(self, parent, packet):
        super().__init__(parent)
        self.p = dict(packet)
        self.saved = None
        self.setWindowTitle("Homeowner Packet")
        self.resize(980, 720)
        v = QVBoxLayout(self)
        intro = QLabel(
            "One file for the homeowner: they open it in any browser, with "
            "no account, pick their selections, approve or decline change "
            "orders with their name and a drawn signature, see the schedule "
            "and photos, and send their answers back as a small file (Read "
            "a Reply). There is no online portal and no payments are taken.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        tabs = QTabWidget()
        # details
        d = QWidget()
        f = QFormLayout(d)
        self.f = {}
        for k, label in (("project", "Project *"), ("client", "Homeowner"),
                         ("client_email", "Homeowner's email"),
                         ("address", "Job address"),
                         ("contract", "Contract amount $")):
            e = QLineEdit(_num(self.p.get(k)) if k == "contract"
                          else str(self.p.get(k) or ""))
            f.addRow(label, e)
            self.f[k] = e
        self.color = H.color(self.p.get("color"))
        self.color_btn = QPushButton()
        self.color_btn.clicked.connect(self.pick_color)
        self._show_color()
        f.addRow("Colour", self.color_btn)
        self.welcome = QPlainTextEdit(self.p.get("welcome", ""))
        self.welcome.setMaximumHeight(90)
        f.addRow("A note at the top", self.welcome)
        self.pay_how = QPlainTextEdit(self.p.get("pay_how", ""))
        self.pay_how.setMaximumHeight(70)
        self.pay_how.setPlaceholderText(
            "How to pay you: checks to…, bank transfer details on request… "
            "(no payments are taken in the packet)")
        f.addRow("How to pay you", self.pay_how)
        tabs.addTab(d, "Details")
        self.sels = SelectionsEditor(self.p.get("selections") or [])
        tabs.addTab(self.sels, "Selections")
        co = QWidget()
        cv = QVBoxLayout(co)
        lab = QLabel("Only change orders set to Sent are asked in the "
                     "packet; Draft ones stay out. A signed change order "
                     "can't be reworded: add a new one, or set it to Void.")
        lab.setWordWrap(True)
        cv.addWidget(lab)
        self.cos = RowsTable(
            [("number", "No.", "text"), ("title", "Title", "text"),
             ("amount", "Amount $", "money"), ("days", "Days", "text"),
             ("status", "Status", "status:" + "|".join(H.CO_STATUS)),
             ("_signed", "Signed", "ro"),
             ("description", "What changes and why", "text")],
            "Add a Change Order",
            [dict(c, _signed=(f"{c['signed']['decision']} by "
                              f"{c['signed']['name']} "
                              f"{H._when(c['signed']['at'])}"
                              if c.get("signed") else ""))
             for c in self.p.get("change_orders") or []],
            locked=lambda c: bool(c.get("signed")) and
            c.get("status") in ("Approved", "Void"),
            new=lambda: {"number": str(len(self.cos.rows) + 1),
                         "status": "Draft", "days": 0})
        cv.addWidget(self.cos)
        tabs.addTab(co, "Change Orders")
        self.sched = RowsTable(
            [("what", "What", "text"), ("start", "Start", "text"),
             ("finish", "Finish", "text"),
             ("status", "Status", "status:" + "|".join(H.SCHEDULE_STATUS)),
             ("note", "Note", "text")], "Add a Step",
            self.p.get("schedule") or [])
        tabs.addTab(self.sched, "Schedule")
        self.ups = RowsTable(
            [("date", "Date", "text"), ("_n", "Photos", "ro"),
             ("text", "What happened", "text")], "Add an Update",
            [dict(u, _n=str(len(u.get("photos") or [])))
             for u in self.p.get("updates") or []],
            new=lambda: {"date": _dt.date.today().isoformat(),
                         "photos": []})
        b = QPushButton("Add Photos…")
        b.clicked.connect(self.add_photos)
        self.ups.extra.insertWidget(2, b)
        tabs.addTab(self.ups, "Updates && Photos")
        self.pays = RowsTable(
            [("what", "For", "text"), ("amount", "Amount $", "money"),
             ("due", "Due", "text"),
             ("status", "Status", "status:" + "|".join(H.PAY_STATUS))],
            "Add a Payment", self.p.get("payments") or [])
        tabs.addTab(self.pays, "Payments")
        if self.p.get("replies"):
            rp = QPlainTextEdit("\n\n".join(
                f"{r.get('at')}  {r.get('from')}\n"
                + "\n".join("  + " + x for x in r.get("applied") or [])
                + "".join("\n  - " + x for x in r.get("skipped") or [])
                + (f"\n  “{r['questions']}”"
                   if r.get("questions") else "")
                for r in reversed(self.p["replies"])))
            rp.setReadOnly(True)
            tabs.addTab(rp, "Replies")
        v.addWidget(tabs)
        self.status = QLabel()
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        row = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(lambda: self.save())
        row.addWidget(save)
        for text, fn in (("Make Packet…", self.make),
                         ("Read a Reply…", self.read_reply),
                         ("Decisions PDF…", self.pdf)):
            bt = QPushButton(text)
            bt.clicked.connect(fn)
            row.addWidget(bt)
        row.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        v.addLayout(row)
        self._say_totals()

    def _show_color(self):
        self.color_btn.setText(self.color)
        self.color_btn.setStyleSheet(f"background:{self.color};color:#fff")

    def pick_color(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Packet colour")
        if c.isValid():
            self.color = c.name()
            self._show_color()

    def add_photos(self):
        r = self.ups.t.currentRow()
        if r < 0:
            QMessageBox.information(self, TITLE, "Pick an update first (or "
                                    "Add an Update).")
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Photos for this update", settings.last_dir(),
            "Pictures (*.jpg *.jpeg *.png)")
        row = self.ups.rows[r]
        row.setdefault("photos", [])
        for pth in paths[:H.MAX_PHOTOS_PER_UPDATE - len(row["photos"])]:
            try:
                row["photos"].append(H.store_photo(pth))
            except H.PacketError as e:
                QMessageBox.warning(self, TITLE, str(e))
                break
        self.ups.t.item(r, 1).setText(str(len(row["photos"])))

    def values(self):
        p = dict(self.p)
        for k, e in self.f.items():
            p[k] = e.text()
        p["color"] = self.color
        p["welcome"] = self.welcome.toPlainText()
        p["pay_how"] = self.pay_how.toPlainText()
        p["selections"] = self.sels.values()
        p["change_orders"] = self.cos.values()
        p["schedule"] = self.sched.values()
        p["updates"] = self.ups.values()
        p["payments"] = self.pays.values()
        return p

    def save(self, quiet=False):
        try:
            self.p = H.save(self.values())
        except H.PacketError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        self.saved = self.p
        if not quiet:
            self.status.setText("Saved.")
        self._say_totals()
        return self.p

    def _say_totals(self):
        p = H.clean(self.p)
        t, w = H.totals(p), H.waiting(p)
        bits = []
        if p.get("made"):
            bits.append(f"Last made {p['made']}.")
        if w["selections"] + w["change_orders"]:
            bits.append(f"Waiting on the homeowner: {w['selections']} "
                        f"selection(s), {w['change_orders']} change "
                        "order(s).")
        if t["picked"]:
            d = t["difference"]
            bits.append(f"Selections {_money(abs(d))} "
                        + ("over" if d > 0 else "under") + " the allowances."
                        if abs(d) > 0.004 else "Selections on the "
                        "allowances.")
        if t["approved"]:
            bits.append(f"Approved change orders {_money(t['approved'])}.")
        self.status.setText(self.status.text() + " " + " ".join(bits)
                            if self.status.text() == "Saved." else
                            " ".join(bits))

    def make(self):
        if not self.save(quiet=True):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Make Homeowner Packet",
            os.path.join(settings.last_dir(), H.file_name(self.p)),
            "Web page (*.html)")
        if not path:
            return
        try:
            r = H.make(self.p["id"], path, proposal.company())
        except (H.PacketError, OSError) as e:
            QMessageBox.warning(self, TITLE, str(e))
            return
        self.p = H.get(self.p["id"])
        msg = (f"Saved {os.path.basename(path)} "
               f"({max(1, r['bytes'] // 1024)} KB). Send it to the homeowner "
               "by email or text; it opens in any browser, on a phone too. "
               + (f"{r['asks']} thing(s) for them to answer." if r["asks"]
                  else "Nothing for them to answer: it's an update.")
               + (f" {r['drafts']} change order(s) still Draft and left out."
                  if r["drafts"] else ""))
        if not proposal.company().get("email"):
            msg += ("\n\nYour company has no email address set (Create "
                    "Proposal > Company), so the page can't offer to email "
                    "the reply to you; the homeowner sends the file back "
                    "the way they got it.")
        box = QMessageBox(QMessageBox.Information, TITLE, msg,
                          QMessageBox.Ok, self)
        show = box.addButton("Open It", QMessageBox.ActionRole)
        box.exec()
        if box.clickedButton() is show:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def read_reply(self):
        if not self.save(quiet=True):
            return
        reply = read_reply_file(self)
        if reply and reply["packet"]["id"] == self.p["id"]:
            self.p = reply["packet"]
            self.done(2)                  # reopened fresh by the caller

    def pdf(self):
        if not self.save(quiet=True):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Decisions PDF", os.path.join(
                settings.last_dir(), H.file_name(self.p).replace(
                    " - Homeowner Packet.html",
                    " - Homeowner Decisions.pdf")), "PDF (*.pdf)")
        if path:
            H.decisions_pdf(self.p["id"], path, proposal.company())
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def read_reply_file(parent):
    path, _ = QFileDialog.getOpenFileName(
        parent, "Read a Homeowner's Reply", settings.last_dir(),
        "Homeowner replies (*.qsreply.json *.json)")
    if not path:
        return None
    try:
        with open(path, "rb") as f:
            r = H.apply_reply(f.read())
    except (OSError, H.PacketError) as e:
        QMessageBox.warning(parent, TITLE, str(e))
        return None
    lines = [f"Reply from {r['from']} for {r['packet']['project']}."]
    lines.append("Brought in:\n" + "\n".join("  " + x for x in r["applied"])
                 if r["applied"] else "Nothing new to bring in.")
    if r["skipped"]:
        lines.append("Not brought in:\n" + "\n".join("  " + x for x in
                                                      r["skipped"]))
    if r["questions"]:
        lines.append(f"They wrote:\n  {r['questions']}")
    if r["seal_ok"] is False:
        lines.append("The reply file was changed after it was saved; "
                     "check it with the homeowner.")
    (QMessageBox.warning if r["skipped"] or r["seal_ok"] is False
     else QMessageBox.information)(parent, TITLE, "\n\n".join(lines))
    return r


class PacketsTab(QWidget):
    def __init__(self, dlg):
        super().__init__()
        self.dlg = dlg
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        for text, fn in (("New Packet…", self.new), ("Open…", self.open_),
                         ("Read a Reply…", self.reply),
                         ("Remove", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
        top.addStretch(1)
        v.addLayout(top)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Project", "Homeowner", "Made", "Waiting on them",
             "Selections chosen", "Approved change orders"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)
        self.table.doubleClicked.connect(self.open_)
        v.addWidget(self.table)
        self.items = []
        self.load()

    def load(self):
        self.items = H.load()
        self.table.setRowCount(len(self.items))
        for r, p in enumerate(self.items):
            t, w = H.totals(p), H.waiting(p)
            n = w["selections"] + w["change_orders"]
            for c, x in enumerate((p["project"], p["client"],
                                   p["made"] or "not yet", n or "",
                                   f"{t['picked']} of {t['selections']}",
                                   _money(t["approved"]))):
                self.table.setItem(r, c, _ro(x))

    def edit(self, p):
        while True:
            d = PacketDialog(self, p)
            got = d.exec()
            if got != 2:
                break
            p = d.p                       # after a reply: show it fresh
        self.load()

    def new(self):
        self.edit(H.new())

    def open_(self, *_a):
        r = self.table.currentRow()
        if 0 <= r < len(self.items):
            self.edit(self.items[r])

    def reply(self):
        r = read_reply_file(self)
        if r:
            self.load()

    def remove(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.items) and QMessageBox.question(
                self, TITLE, f"Delete the packet for "
                f"{self.items[r]['project']} and its replies from this "
                "computer? Files already sent aren't touched.") == \
                QMessageBox.Yes:
            H.remove(self.items[r]["id"])
            self.load()


class HomeownersDialog(QDialog):
    def __init__(self, win, tab=0):
        super().__init__(win)
        self.setWindowTitle(TITLE)
        self.resize(1080, 640)
        v = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.leads = LeadsTab(self)
        self.pipe = PipelineTab()
        self.packets = PacketsTab(self)
        self.tabs.addTab(self.leads, "Leads")
        self.tabs.addTab(self.pipe, "Pipeline")
        self.tabs.addTab(self.packets, "Homeowner Packets")
        self.tabs.setCurrentIndex(tab)
        v.addWidget(self.tabs)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def refresh_pipeline(self):
        self.pipe.load()


def show(win, tab=0):
    d = HomeownersDialog(win, tab)
    d.exec()
    return d

