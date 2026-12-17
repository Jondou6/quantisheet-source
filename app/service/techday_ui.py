"""Technician Day (Dec 12). open_window(parent) shows it.

The tech's own screen: today's stops in route order, directions, clock
in and out, an "on my way" text, the maintenance checklist and notes.
On a phone (the web app) Clock in and Clock out carry the phone's
location: the page asks the phone for it and fills the Location box
before the press (web-calc.js). On a computer there is no GPS; the box
can be left empty or filled by hand.

The day comes from the office as a .qsday file and goes back as a
.qsdone file (Dispatch Calendar makes and reads them).
"""
from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QComboBox, QDateEdit, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit)

from . import checklists, messages, schedule, techday, uiutil, workorder


def parse_fix(text):
    """'41.08, -81.51, 12' (lat, lon, accuracy in metres) -> dict or None."""
    parts = [p.strip() for p in str(text or "").replace(";", ",").split(",")
             if p.strip()]
    if not parts:
        return None
    if len(parts) < 2:
        raise techday.TechDayError("Location: latitude, longitude.")
    try:
        lat, lon = float(parts[0]), float(parts[1])
        acc = float(parts[2]) if len(parts) > 2 else 0
    except ValueError:
        raise techday.TechDayError("Location: latitude, longitude.")
    return {"lat": lat, "lon": lon, "acc": acc}


class TechDayWindow(uiutil.Desk):
    def __init__(self, parent=None, today=None):
        super().__init__("Technician Day", parent)
        self.path = workorder.default_path()
        self.web = uiutil.on_web()
        top = QHBoxLayout()
        self.me = QComboBox()
        self.me.setEditable(True)
        self.me.setAccessibleName("Technician")
        self.day = QDateEdit()
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("yyyy-MM-dd")
        self.day.setDate(QDate.fromString(today, "yyyy-MM-dd") if today
                         else QDate.currentDate())
        self.day.setAccessibleName("Day")
        for w in (QLabel("I am"), self.me, QLabel("Day"), self.day):
            top.addWidget(w)
        top.addStretch(1)
        self.root.addLayout(top)
        self.me.currentTextChanged.connect(lambda *_: self.fill())
        self.day.dateChanged.connect(lambda *_: self.fill())
        self.table = uiutil.table(["#", "Time", "Ticket", "Customer",
                                   "Address", "Status"])
        self.table.setAccessibleName("My stops")
        self.table.currentCellChanged.connect(lambda *_: self.show_stop())
        self.root.addWidget(self.table, 1)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.root.addWidget(self.detail)
        self.fix = QLineEdit()
        self.fix.setAccessibleName("Location")
        self.fix.setPlaceholderText(
            "Filled from this phone's location when you clock in"
            if self.web else "Location (optional): latitude, longitude")
        r = QHBoxLayout()
        r.addWidget(QLabel("Location"))
        r.addWidget(self.fix, 1)
        self.root.addLayout(r)
        self.buttons(("Clock in", self.clock_in_clicked),
                     ("Clock out", self.clock_out_clicked),
                     ("Directions", self.directions_clicked),
                     ("Text \"on my way\"", self.omw_clicked),
                     ("Call customer", self.call_clicked))
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Work done, findings (goes on the "
                                      "work order)")
        self.notes.setAccessibleName("Notes")
        self.notes.setMaximumHeight(110)
        self.root.addWidget(self.notes)
        self.buttons(("Save notes", self.notes_clicked),
                     ("Checklist…", self.checklist_clicked))
        self.buttons(("Bring in day from office…", self.bring_clicked),
                     ("Send back to office…", self.send_clicked))
        self.finish()
        self.reload()

    def reload(self):
        self.store = workorder.load(self.path)
        keep = self.me.currentText() or self.store.get("my_tech") or ""
        self.me.blockSignals(True)
        self.me.clear()
        self.me.addItems(self.store.get("techs") or [])
        if keep:
            self.me.setCurrentText(keep)
        self.me.blockSignals(False)
        self.fill()

    def _key(self):
        return (self.me.currentText().strip(),
                self.day.date().toString("yyyy-MM-dd"))

    def fill(self):
        tech, day = self._key()
        self.rows = techday.stops(self.store, tech, day) if tech else []
        uiutil.fill(self.table, [
            [str(n), schedule.nice(w.get("start") or ""), w["number"],
             w["customer"], w.get("address") or w["site"],
             techday.state(w, tech)]
            for n, w in enumerate(self.rows, start=1)],
            ids=[w["id"] for w in self.rows])
        if self.rows:
            self.table.setCurrentCell(0, 0)
        else:
            self.detail.setText("Nothing scheduled for you that day." if tech
                                else "Pick who you are.")
        self.show_stop()

    def _wo(self):
        wo_id = uiutil.selected_id(self.table)
        if not wo_id:
            return None
        try:
            return workorder.get(self.store, wo_id)
        except workorder.WorkOrderError:
            return None

    def show_stop(self):
        wo = self._wo()
        if wo is None:
            return
        phone, email = messages.contact(self.store, wo)
        bits = [f"{wo['number']}  {wo['customer']}",
                wo.get("address") or wo["site"],
                f"Complaint: {wo['complaint']}"]
        if wo.get("unit"):
            bits.append(f"Unit: {wo['unit']}")
        if phone or email:
            bits.append("  ".join(x for x in (phone, email) if x))
        if schedule.window_text(wo):
            bits.append("Told: " + schedule.window_text(wo))
        self.detail.setText("\n".join(bits))
        self.notes.setPlainText(wo.get("notes") or "")

    def _save(self):
        workorder.save(self.store, self.path)

    def _need(self):
        wo = self._wo()
        if wo is None:
            self.msg.setText("Pick a stop first.")
        return wo

    def clock_in_clicked(self):
        wo = self._need()
        if wo is None:
            return
        tech = self._key()[0]
        p = self.guard(lambda: techday.clock_in(
            self.store, wo["id"], tech, parse_fix(self.fix.text())))
        if p:
            self._save()
            self.fix.clear()
            row = self.table.currentRow()
            self.fill()
            self.table.setCurrentCell(row, 0)
            where = (f" ({p['in_miles']} mi from the site)"
                     if p.get("in_miles") is not None else "")
            self.msg.setText(f"Clocked in on {wo['number']} at "
                             f"{p['in'][11:16]}{where}." +
                             (" " + p["flag"] if p.get("flag") else ""))

    def clock_out_clicked(self):
        wo = self._need()
        if wo is None:
            return
        tech = self._key()[0]
        p = self.guard(lambda: techday.clock_out(
            self.store, wo["id"], tech, parse_fix(self.fix.text())))
        if p:
            self._save()
            self.fix.clear()
            row = self.table.currentRow()
            self.fill()
            self.table.setCurrentCell(row, 0)
            self.msg.setText(f"Clocked out of {wo['number']}: {p['hours']} h "
                             "on the work order.")

    def directions_clicked(self):
        wo = self._need()
        if wo is not None:
            url = schedule.nav_url(wo)
            if not url:
                self.msg.setText("This ticket has no address.")
            elif not uiutil.open_link(url):
                uiutil.copy_text(url)
                self.msg.setText("Directions link copied: " + url)

    def omw_clicked(self):
        wo = self._need()
        if wo is None:
            return
        phone, email = messages.contact(self.store, wo)
        _subject, body = messages.render("on_my_way", wo)
        if phone and messages.texts_ok(self.store, wo):
            if messages.sms_ready():
                if self.guard(lambda: messages.sms_send(phone, body)) \
                        is None:
                    return
                how = "texted"
            else:
                uiutil.open_link(messages.sms_url(phone, body))
                how = "text opened"
            messages.mark(wo, "on_my_way", "text", phone)
            self._save()
            self.msg.setText(f"\"On my way\" {how} for {wo['customer']}.")
        else:
            uiutil.copy_text(body)
            self.msg.setText("No phone for texts on this ticket; the words "
                             "are copied.")

    def call_clicked(self):
        wo = self._need()
        if wo is None:
            return
        phone = messages.contact(self.store, wo)[0]
        if not phone:
            self.msg.setText("No phone number on this ticket.")
        elif not uiutil.open_link("tel:" + phone):
            self.msg.setText("Call " + phone)

    def notes_clicked(self):
        wo = self._need()
        if wo is not None and self.guard(lambda: techday.set_notes(
                self.store, wo["id"], self.notes.toPlainText())) is not None:
            self._save()
            self.msg.setText("Notes saved.")

    def checklist_clicked(self):
        wo = self._need()
        if wo is None:
            return
        from . import checklists_ui
        dlg = checklists_ui.ChecklistWindow(self, work_order_id=wo["id"])
        tech = self._key()[0]
        if tech and hasattr(dlg, "tech"):
            dlg.tech.setText(tech)
        dlg.exec()

    def bring_clicked(self, _checked=False, path=None):
        from PySide6.QtWidgets import QFileDialog
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Day from the office", "", "Tech day (*.qsday)")
        if not path:
            return None
        got = self.guard(lambda: techday.take_pack(self.store,
                                                   techday.read(path)))
        if not got:
            return None
        self._save()
        self.me.setCurrentText(got["tech"])
        if got["day"]:
            self.day.setDate(QDate.fromString(got["day"], "yyyy-MM-dd"))
        self.reload()
        self.msg.setText(f"{got['added'] + got['updated']} stop(s) for "
                         f"{got['tech']} on {got['day']}.")
        return got

    def send_clicked(self, _checked=False, path=None):
        from PySide6.QtWidgets import QFileDialog
        from . import files
        tech, day = self._key()
        data = self.guard(lambda: techday.results(
            self.store, checklists.load(), tech, day))
        if not data:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Send back to the office",
                files.path_for(techday.file_name(tech, day, done=True)),
                "Tech's day (*.qsdone)")
        if not path:
            return None
        techday.write(data, path)
        self.msg.setText(f"Saved {path}. Send it to the office; there, "
                         "Dispatch Calendar > Bring in tech's day.")
        return path


def open_window(parent=None):
    return uiutil.show(TechDayWindow(parent))
