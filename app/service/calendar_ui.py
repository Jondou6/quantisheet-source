"""Dispatch Calendar (Dec 12). open_window(parent) shows it.

A week of technicians by day. On a computer each day of each tech is a
box the tickets are dragged between (and to Unassigned); on the web,
where a finger can't drag between boxes, a tap picks the ticket and Move
puts it on the tech and day picked below - the same as on a computer.

Below the week: the picked ticket's time, length, arrival window and
location; the route for one tech's day (order, drive miles, arrival
times, Google Maps link); and the files that take a day to the tech's
phone and bring the tech's punches and checklists back.
"""
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QDateEdit, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QSpinBox, QWidget)

from . import checklists, schedule, techday, uiutil, workorder

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class _Cell(QListWidget):
    """One tech's day (or Unassigned): drop a ticket here to move it."""

    def __init__(self, win, tech, day):
        super().__init__()
        self.win, self.tech, self.day = win, tech, day
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setMinimumWidth(120)
        self.setMinimumHeight(70)
        self.setWordWrap(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAccessibleName(f"{tech or 'Unassigned'} {day or ''}".strip())
        self.itemClicked.connect(
            lambda it: self.win.pick(it.data(Qt.UserRole)))

    def mimeData(self, items):
        mime = super().mimeData(items)
        if items:
            mime.setText(items[0].data(Qt.UserRole) or "")
        return mime

    def dropEvent(self, event):
        wo_id = event.mimeData().text() if event.mimeData() else ""
        if not wo_id and event.source() is not None:
            it = event.source().currentItem()
            wo_id = it.data(Qt.UserRole) if it else ""
        event.accept()
        if wo_id:
            from PySide6.QtCore import QTimer
            tech, day = self.tech, self.day
            QTimer.singleShot(0, lambda: self.win.drop(wo_id, tech, day))


class CalendarWindow(uiutil.Desk):
    def __init__(self, parent=None, today=None):
        super().__init__("Dispatch Calendar", parent)
        self.resize(1200, 820)
        self.path = workorder.default_path()
        self.web = uiutil.on_web()
        self.sel = ""
        self.result = None
        # ---- the week shown
        top = QHBoxLayout()
        self.week_of = QDateEdit()
        self.week_of.setCalendarPopup(True)
        self.week_of.setDisplayFormat("yyyy-MM-dd")
        self.week_of.setDate(QDate.fromString(today, "yyyy-MM-dd") if today
                             else QDate.currentDate())
        self.week_of.setAccessibleName("Week of")
        self.week_of.dateChanged.connect(lambda *_: self.reload())
        top.addWidget(QLabel("Week of"))
        top.addWidget(self.week_of)
        top.addStretch(1)
        self.root.addLayout(top)
        self.buttons(("< Week", lambda: self.step(-7)),
                     ("Week >", lambda: self.step(7)),
                     ("This week", self.this_week))
        # ---- the grid (a computer) or a table and a picker (the web)
        self.grid = QGridLayout()
        self.grid_host = QWidget()
        self.grid_host.setLayout(self.grid)
        self.table = uiutil.table(["Technician"] + list(DAYS))
        self.table.setAccessibleName("The week")
        if self.web:
            self.root.addWidget(self.table, 1)
        else:
            self.root.addWidget(self.grid_host, 1)
        # ---- the picked ticket
        self.ticket = QComboBox()
        self.ticket.setAccessibleName("Ticket")
        self.ticket.currentIndexChanged.connect(lambda *_: self._show())
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Ticket"))
        r1.addWidget(self.ticket, 1)
        self.root.addLayout(r1)
        self.tech = QComboBox()
        self.tech.setEditable(True)
        self.tech.setAccessibleName("Technician")
        self.day = QDateEdit()
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("yyyy-MM-dd")
        self.day.setAccessibleName("Day")
        self.day.setDate(self.week_of.date())
        self.start = QLineEdit()
        self.start.setPlaceholderText("Start (8:30)")
        self.minutes = QSpinBox()
        self.minutes.setRange(5, 24 * 60)
        self.minutes.setSingleStep(15)
        self.minutes.setValue(schedule.DEFAULT_MINUTES)
        self.minutes.setSuffix(" min")
        self.minutes.setAccessibleName("Length")
        self.window = QLineEdit()
        self.window.setPlaceholderText("Arrival window told (8 - 10 am)")
        r2 = QHBoxLayout()
        for w in (QLabel("Tech"), self.tech, QLabel("Day"), self.day,
                  self.start, self.minutes, self.window):
            r2.addWidget(w)
        self.root.addLayout(r2)
        self.place = QLineEdit()
        self.place.setPlaceholderText("Location: latitude, longitude or a "
                                      "map link")
        self.place.setAccessibleName("Location")
        r3 = QHBoxLayout()
        r3.addWidget(self.place, 1)
        self.root.addLayout(r3)
        self.buttons(("Move / save ticket", self.save_clicked),
                     ("Unassign", self.unassign_clicked),
                     ("Look up address", self.lookup_clicked),
                     ("Directions", self.directions_clicked))
        # ---- the route
        self.route_tech = QComboBox()
        self.route_tech.setAccessibleName("Route for")
        self.route_day = QDateEdit()
        self.route_day.setCalendarPopup(True)
        self.route_day.setDisplayFormat("yyyy-MM-dd")
        self.route_day.setAccessibleName("Route day")
        self.route_day.setDate(self.week_of.date())
        r4 = QHBoxLayout()
        for w in (QLabel("Route for"), self.route_tech, QLabel("on"),
                  self.route_day):
            r4.addWidget(w)
        r4.addStretch(1)
        self.root.addLayout(r4)
        self.buttons(("Plan route", self.plan_clicked),
                     ("Use this order and times", self.apply_clicked),
                     ("Open route in Maps", self.maps_clicked),
                     ("Send day to tech…", self.send_clicked),
                     ("Bring in tech's day…", self.bring_clicked))
        self.route = uiutil.table(["Stop", "Arrive", "Ticket", "Customer",
                                   "Drive mi", "Drive min"])
        self.route.setAccessibleName("Route")
        self.route.setMaximumHeight(200)
        self.root.addWidget(self.route)
        self.route_text = QLabel("")
        self.route_text.setWordWrap(True)
        self.root.addWidget(self.route_text)
        # ---- route settings
        self.shop = QLineEdit(self._shop_text())
        self.shop.setPlaceholderText("Shop: latitude, longitude or a map link")
        self.shop.setAccessibleName("Shop location")
        self.geo = QCheckBox("Look up addresses on OpenStreetMap (sends the "
                             "address there; free)")
        self.geo.setChecked(schedule.geocode_on())
        self.geo.toggled.connect(self._geo_toggled)
        r5 = QHBoxLayout()
        r5.addWidget(QLabel("Shop"))
        r5.addWidget(self.shop, 1)
        r5.addWidget(self.geo)
        self.root.addLayout(r5)
        self.buttons(("Save shop location", self.shop_clicked))
        self.finish()
        self.reload()

    # ---- the week -----------------------------------------------------------

    def _week_day(self):
        return self.week_of.date().toString("yyyy-MM-dd")

    def step(self, n):
        self.week_of.setDate(self.week_of.date().addDays(n))

    def this_week(self):
        self.week_of.setDate(QDate.currentDate())

    def reload(self):
        self.store = workorder.load(self.path)
        if schedule.fill_known(self.store):
            workorder.save(self.store, self.path)
        self.wk = schedule.week(self.store, self._week_day())
        for combo in (self.tech, self.route_tech):
            keep = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(self.wk["techs"])
            if keep:
                i = combo.findText(keep)
                if i >= 0:
                    combo.setCurrentIndex(i)
            combo.blockSignals(False)
        if self.web:
            self._fill_table()
        else:
            self._fill_grid()
        self._fill_picker()

    def _rows(self):
        out = [("", None)]
        for t in self.wk["techs"]:
            out.append((t, self.wk["cells"][t]))
        return out

    def _fill_grid(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for c, d in enumerate(self.wk["days"], start=1):
            name = DAYS[c - 1] + " " + d[5:]
            self.grid.addWidget(QLabel(f"<b>{name}</b>"), 0, c)
        self.grid.addWidget(QLabel("<b>Unassigned</b>"), 1, 0)
        cell = _Cell(self, "", "")
        self._put(cell, self.wk["unassigned"])
        self.grid.addWidget(cell, 1, 1, 1, 7)
        for r, tech in enumerate(self.wk["techs"], start=2):
            self.grid.addWidget(QLabel(tech), r, 0)
            for c, d in enumerate(self.wk["days"], start=1):
                cell = _Cell(self, tech, d)
                self._put(cell, self.wk["cells"][tech][d])
                self.grid.addWidget(cell, r, c)

    def _put(self, cell, rows):
        from PySide6.QtWidgets import QListWidgetItem
        for wo in rows:
            it = QListWidgetItem(schedule.label(wo))
            it.setData(Qt.UserRole, wo["id"])
            it.setToolTip(f"{wo['site']}\n{wo['complaint']}")
            cell.addItem(it)

    def _fill_table(self):
        rows = [["Unassigned"] + ["\n".join(
            schedule.label(w) for w in self.wk["unassigned"])] +
            [""] * 6]
        for t in self.wk["techs"]:
            rows.append([t] + ["\n".join(schedule.label(w) for w in
                                         self.wk["cells"][t][d])
                               for d in self.wk["days"]])
        heads = ["Technician"] + [DAYS[i] + " " + d[5:]
                                  for i, d in enumerate(self.wk["days"])]
        self.table.setHorizontalHeaderLabels(heads)
        uiutil.fill(self.table, rows)

    def _fill_picker(self):
        keep = self.sel
        self.ticket.blockSignals(True)
        self.ticket.clear()
        self.ticket.addItem("(pick a ticket)", "")
        for wo in self.wk["unassigned"]:
            self.ticket.addItem("Unassigned  " + schedule.label(wo), wo["id"])
        for t in self.wk["techs"]:
            for d in self.wk["days"]:
                for wo in self.wk["cells"][t][d]:
                    self.ticket.addItem(f"{t}  {d[5:]}  " +
                                        schedule.label(wo), wo["id"])
        i = self.ticket.findData(keep) if keep else 0
        self.ticket.setCurrentIndex(max(i, 0))
        self.ticket.blockSignals(False)
        self._show()

    # ---- the picked ticket ----------------------------------------------------

    def pick(self, wo_id):
        i = self.ticket.findData(wo_id)
        if i >= 0:
            self.ticket.setCurrentIndex(i)

    def _wo(self):
        wo_id = self.ticket.currentData()
        self.sel = wo_id or ""
        if not wo_id:
            return None
        try:
            return workorder.get(self.store, wo_id)
        except workorder.WorkOrderError:
            return None

    def _show(self):
        wo = self._wo()
        if wo is None:
            return
        if wo.get("tech"):
            self.tech.setCurrentText(wo["tech"])
        if wo.get("scheduled"):
            self.day.setDate(QDate.fromString(wo["scheduled"], "yyyy-MM-dd"))
        else:
            self.day.setDate(self.week_of.date())
        self.start.setText(wo.get("start") or "")
        self.minutes.setValue(schedule.length(wo))
        self.window.setText(wo.get("window") or "")
        self.place.setText(f"{wo['lat']}, {wo['lon']}"
                           if schedule.has_location(wo) else "")
        self.msg.setText(f"{wo['number']}  {wo['customer']}  -  "
                         f"{wo.get('address') or wo['site']}  -  "
                         f"{wo['complaint'][:120]}")

    def _save(self, fn):
        if self.guard(fn) is not None:
            workorder.save(self.store, self.path)
            self.reload()
            return True
        return False

    def drop(self, wo_id, tech, day):
        """A ticket dropped on a box (and tests)."""
        self.sel = wo_id
        if self._save(lambda: schedule.move(self.store, wo_id, tech, day)):
            wo = workorder.get(self.store, wo_id)
            self.msg.setText(f"{wo['number']} to {tech} on {day}."
                             if tech else f"{wo['number']} unassigned.")

    def save_clicked(self):
        wo = self._wo()
        if wo is None:
            self.msg.setText("Pick a ticket first.")
            return
        tech = self.tech.currentText().strip()
        day = self.day.date().toString("yyyy-MM-dd")

        def go():
            if not tech:
                raise schedule.ScheduleError("Pick or type the technician.")
            schedule.move(self.store, wo["id"], tech, day)
            schedule.set_time(self.store, wo["id"], self.start.text(),
                              self.minutes.value(), self.window.text())
            schedule.set_location(self.store, wo["id"], self.place.text())
            return True
        if self._save(go):
            self.msg.setText(f"{wo['number']}: {tech}, {day}"
                             f"{' at ' + schedule.nice(wo['start']) if wo.get('start') else ''}.")

    def unassign_clicked(self):
        wo = self._wo()
        if wo is not None:
            self.drop(wo["id"], "", "")

    def lookup_clicked(self):
        wo = self._wo()
        if wo is None:
            self.msg.setText("Pick a ticket first.")
            return
        got = self.guard(lambda: schedule.geocode(wo.get("address") or
                                                  wo["site"]))
        if got:
            self.place.setText(f"{got[0]}, {got[1]}")
            self.msg.setText("Found it. Press Move / save ticket to keep it.")

    def directions_clicked(self):
        wo = self._wo()
        if wo is None:
            self.msg.setText("Pick a ticket first.")
            return
        url = schedule.nav_url(wo)
        if url and not uiutil.open_link(url):
            uiutil.copy_text(url)
            self.msg.setText("The directions link is copied: " + url)

    # ---- the route ------------------------------------------------------------

    def _route_key(self):
        return (self.route_tech.currentText().strip(),
                self.route_day.date().toString("yyyy-MM-dd"))

    def plan_clicked(self):
        tech, day = self._route_key()
        if not tech:
            self.msg.setText("Pick the technician whose day to plan.")
            return
        self.result = self.guard(lambda: schedule.plan(
            self.store, tech, day, home=schedule.shop() or False))
        if not self.result:
            return
        r = self.result
        rows = [[str(n), s["arrive"], s["wo"]["number"], s["wo"]["customer"],
                 f"{s['miles']:.1f}", str(s["drive_min"])]
                for n, s in enumerate(r["stops"], start=1)]
        uiutil.fill(self.route, rows)
        text = (f"{len(r['stops'])} stop(s), about {r['miles']:.1f} miles and "
                f"{r['drive_min']} minutes of driving"
                f"{' from the shop and back' if r['home'] else ''} "
                f"(straight-line miles x {schedule.ROAD_FACTOR}, an estimate).")
        if r["unplaced"]:
            text += (" No location yet, so not in the route: " +
                     ", ".join(w["number"] for w in r["unplaced"]) + ".")
        if not r["home"]:
            text += " Save the shop's location to start and end there."
        self.route_text.setText(text)

    def apply_clicked(self):
        if not self.result or not self.result["stops"]:
            self.msg.setText("Plan the route first.")
            return
        n = schedule.apply_plan(self.store, self.result)
        workorder.save(self.store, self.path)
        self.reload()
        self.msg.setText(f"{n} ticket(s) put in route order with their "
                         "arrival times.")

    def maps_clicked(self):
        if not self.result or not self.result["url"]:
            self.msg.setText("Plan the route first (stops need a location).")
            return
        if not uiutil.open_link(self.result["url"]):
            uiutil.copy_text(self.result["url"])
            self.msg.setText("The route link is copied: " + self.result["url"])

    def send_clicked(self, _checked=False, path=None):
        from PySide6.QtWidgets import QFileDialog
        from .. import proposal
        tech, day = self._route_key()
        data = self.guard(lambda: techday.pack(
            self.store, tech, day, proposal.company().get("name", "")))
        if not data:
            return None
        if path is None:
            from . import files
            path, _ = QFileDialog.getSaveFileName(
                self, "Day for the tech",
                files.path_for(techday.file_name(tech, day)),
                "Tech day (*.qsday)")
        if not path:
            return None
        techday.write(data, path)
        self.msg.setText(f"Saved {path}. Send it to {tech} (email, text, "
                         "AirDrop or a shared folder); on the phone, open "
                         "Technician Day > Bring in day from office.")
        return path

    def bring_clicked(self, _checked=False, path=None):
        from PySide6.QtWidgets import QFileDialog
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "The tech's day", "", "Tech's day (*.qsdone)")
        if not path:
            return None
        cl = checklists.load()
        self.store = workorder.load(self.path)     # what's on disk now

        def go():
            return techday.take_results(self.store, cl,
                                        techday.read(path))
        got = self.guard(go)
        if not got:
            return None
        workorder.save(self.store, self.path)
        checklists.save(cl)
        self.reload()
        text = (f"Brought in {got['punches']} punch(es), {got['hours']} time "
                f"entr(ies), {got['checklists']} checklist(s), "
                f"{got['notes']} note(s).")
        if got["closed"]:
            text += " Already closed, left alone: " + ", ".join(got["closed"]) + "."
        if got["missing"]:
            text += " Not on file here: " + ", ".join(got["missing"]) + "."
        if got["flags"]:
            text += " Look at: " + "; ".join(got["flags"])
        self.msg.setText(text)
        return got

    # ---- settings ---------------------------------------------------------------

    def _shop_text(self):
        s = schedule.shop()
        return f"{s[0]}, {s[1]}" if s else ""

    def shop_clicked(self):
        got = self.guard(lambda: schedule.set_shop(self.shop.text()) or "cleared")
        if got:
            self.msg.setText("Shop location saved." if got != "cleared"
                             else "Shop location cleared.")

    def _geo_toggled(self, on):
        from .. import settings
        settings.set("service_geocode", bool(on))


def open_window(parent=None):
    return uiutil.show(CalendarWindow(parent))
