"""Daily Logs in This PDF (desktop, Dec 22): the daily logs written on a
phone in the field (web build: Field > Daily Log) and kept inside the PDF,
seen, written and changed here too, printed as a PDF report or an Excel
workbook, and copied into Project Center as daily log records. The engine
is app/fielddaily.py.
"""
import logging
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
    QSplitter,
    QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from . import fielddaily

log = logging.getLogger(__name__)

LINE_TITLES = {"manpower": "Manpower", "delays": "Delays",
               "deliveries": "Deliveries", "visitors": "Visitors",
               "equipment": "Equipment"}
COL_TITLES = {"company": "Company", "trade": "Trade", "workers": "Workers",
              "hours": "Hours", "location": "Location", "notes": "Notes",
              "item": "Equipment", "idle": "Idle hours", "time": "Time",
              "supplier": "Supplier", "contents": "Contents",
              "received_by": "Received by", "name": "Name",
              "purpose": "Purpose", "cause": "Cause",
              "description": "Description"}


def _esc(t):
    return (str(t if t is not None else "").replace("&", "&amp;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def day_html(d):
    """A day, read-only, for the window's right side."""
    out = [f"<h3>{_esc(d['id'])} &nbsp; {_esc(fielddaily.weekday(d))} "
           f"{_esc(d.get('date'))}</h3>",
           f"<p><b>Status:</b> {_esc(d.get('status'))} &nbsp; "
           f"<b>Author:</b> {_esc(d.get('author'))}<br>"
           f"<b>Weather:</b> "
           f"{_esc(fielddaily.weather_text(d.get('weather')) or '-')}<br>"
           f"<b>Workers:</b> {fielddaily.workers(d)} "
           f"({fielddaily.man_hours(d)} man-hours)"
           + (f" &nbsp; <b>Hours lost:</b> {fielddaily.hours_lost(d)}"
              if fielddaily.hours_lost(d) else "") + "</p>"]
    if (d.get("copied") or {}).get("no"):
        out.append(f"<p><i>In Project Center as {_esc(d['copied']['no'])} "
                   f"({_esc(d['copied'].get('at', ''))})</i></p>")
    for key in ("manpower", "delays", "deliveries", "visitors", "equipment"):
        rows = d.get(key) or []
        if not rows:
            continue
        cols = fielddaily.LINES[key]
        out.append(f"<h4>{LINE_TITLES[key]}</h4><table border='1' "
                   "cellspacing='0' cellpadding='3'><tr>" +
                   "".join(f"<th>{COL_TITLES[c]}</th>" for c in cols) +
                   "</tr>" + "".join(
                       "<tr>" + "".join(f"<td>{_esc(r.get(c, ''))}</td>"
                                        for c in cols) + "</tr>"
                       for r in rows) + "</table>")
    for key, title in (("work", "Work performed"),
                       ("safety", "Safety and incidents"),
                       ("inspections_note", "Inspections today"),
                       ("notes", "Field notes")):
        if d.get(key):
            out.append(f"<h4>{title}</h4><p>" +
                       _esc(d[key]).replace("\n", "<br>") + "</p>")
    if d.get("photos") or d.get("voice"):
        out.append(f"<p><b>Photos:</b> {len(d.get('photos') or [])} &nbsp; "
                   f"<b>Voice notes:</b> {len(d.get('voice') or [])} "
                   "(kept in the PDF; PDF Report prints the photos)</p>")
    return "".join(out)


class LinesTable(QTableWidget):
    """One of the day's line lists (crews, delays...) as an editable grid."""

    def __init__(self, key, rows, parent=None):
        self.key = key
        self.cols = fielddaily.LINES[key]
        super().__init__(0, len(self.cols), parent)
        self.setHorizontalHeaderLabels([COL_TITLES[c] for c in self.cols])
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.verticalHeader().setVisible(False)
        self.setMinimumHeight(96)
        for r in rows or []:
            self.add(r)

    def add(self, r=None):
        r = r or {}
        i = self.rowCount()
        self.insertRow(i)
        for j, c in enumerate(self.cols):
            if c == "cause":
                cb = QComboBox()
                cb.addItems([""] + list(fielddaily.DELAY_CAUSES))
                cb.setCurrentText(str(r.get(c) or ""))
                self.setCellWidget(i, j, cb)
            else:
                v = r.get(c, "")
                self.setItem(i, j, QTableWidgetItem("" if v is None
                                                    else str(v)))

    def remove_current(self):
        i = self.currentRow()
        if i >= 0:
            self.removeRow(i)

    def rows(self):
        out = []
        for i in range(self.rowCount()):
            r = {}
            for j, c in enumerate(self.cols):
                w = self.cellWidget(i, j)
                if isinstance(w, QComboBox):
                    r[c] = w.currentText()
                else:
                    it = self.item(i, j)
                    r[c] = it.text().strip() if it else ""
            out.append(r)
        return out


class DayDialog(QDialog):
    """A day written or changed on the desktop."""

    def __init__(self, doc, day=None, parent=None):
        super().__init__(parent)
        self.doc, self.day = doc, day
        self.setWindowTitle("Daily Log" + (f" {day['id']}" if day else
                                           " - New Day"))
        self.resize(900, 760)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        v = QVBoxLayout(body)
        form = QFormLayout()
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        from PySide6.QtCore import QDate
        self.date.setDate(QDate.fromString(day["date"], "yyyy-MM-dd")
                          if day else QDate.currentDate())
        form.addRow("Date", self.date)
        self.author = QLineEdit((day or {}).get("author", ""))
        form.addRow("Author", self.author)
        wx = QHBoxLayout()
        self.wx = {}
        w0 = (day or {}).get("weather") or {}
        for k, label in (("sky", "Sky"), ("high", "High °F"),
                         ("low", "Low °F"), ("precip", "Rain in"),
                         ("wind", "Wind mph")):
            e = QLineEdit(str(w0.get(k) or ""))
            e.setPlaceholderText(label)
            e.setToolTip(label)
            self.wx[k] = e
            wx.addWidget(e)
        form.addRow("Weather", wx)
        v.addLayout(form)
        v.addWidget(QLabel("Field notes (one per line) - Draft from Notes "
                           "sorts them into crews, work, delays, deliveries, "
                           "visitors, safety and inspections:"))
        self.notes = QPlainTextEdit((day or {}).get("notes", ""))
        self.notes.setMaximumHeight(90)
        v.addWidget(self.notes)
        b = QPushButton("Draft from Notes")
        b.clicked.connect(self.draft)
        crew = QPushButton("Same Crew as Last Time")
        crew.clicked.connect(self.same_crew)
        row = QHBoxLayout()
        row.addWidget(b)
        row.addWidget(crew)
        aib = QPushButton("Clean Up with AI")
        aib.setToolTip("Work, safety and inspections reworded as clear log "
                       "entries by the AI in Review > AI Connection")
        aib.clicked.connect(self.ai_clean)
        row.addWidget(aib)
        row.addStretch(1)
        v.addLayout(row)
        self.tables = {}
        self.texts = {}

        def lines(key):
            v.addWidget(QLabel(f"<b>{LINE_TITLES[key]}</b>"))
            t = LinesTable(key, (day or {}).get(key), self)
            self.tables[key] = t
            v.addWidget(t)
            r = QHBoxLayout()
            a = QPushButton("Add Row")
            a.clicked.connect(lambda: t.add())
            x = QPushButton("Remove Row")
            x.clicked.connect(t.remove_current)
            r.addWidget(a)
            r.addWidget(x)
            r.addStretch(1)
            v.addLayout(r)

        def text(key, title):
            v.addWidget(QLabel(f"<b>{title}</b>"))
            e = QPlainTextEdit((day or {}).get(key, ""))
            e.setMaximumHeight(90)
            self.texts[key] = e
            v.addWidget(e)

        lines("manpower")
        text("work", "Work performed")
        lines("delays")
        lines("deliveries")
        lines("visitors")
        lines("equipment")
        text("safety", "Safety and incidents")
        text("inspections_note", "Inspections today")
        self.photos = []
        pr = QHBoxLayout()
        self.photo_lbl = QLabel(self._photo_text())
        pb = QPushButton("Add Photos…")
        pb.clicked.connect(self.add_photos)
        pr.addWidget(self.photo_lbl)
        pr.addStretch(1)
        pr.addWidget(pb)
        mb = QPushButton("Mark Up Photo…")
        mb.setToolTip("Draw arrows, circles, boxes and notes on a photo "
                      "you are adding")
        mb.clicked.connect(lambda: self.mark_up())
        pr.addWidget(mb)
        v.addLayout(pr)
        scroll.setWidget(body)
        outer.addWidget(scroll)
        bb = QDialogButtonBox(QDialogButtonBox.Save |
                              QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)
        self.saved = None

    def _photo_text(self):
        have = len((self.day or {}).get("photos") or [])
        new = len(getattr(self, "photos", []))
        return (f"Photos on this day: {have}" +
                (f", {new} to add" if new else ""))

    def fields(self):
        f = {"date": self.date.date().toString("yyyy-MM-dd"),
             "author": self.author.text(), "notes": self.notes.toPlainText(),
             "weather": {k: e.text() for k, e in self.wx.items()}}
        for k, t in self.tables.items():
            f[k] = t.rows()
        for k, e in self.texts.items():
            f[k] = e.toPlainText()
        return f

    def ai_clean(self):
        """Clean Up with AI (Dec 22): shown first, used on Use This."""
        from . import fieldai
        got = fieldai.run_desktop(self, "Clean Up with AI",
                                  fieldai.daily_prompt, fieldai.daily_check,
                                  self.fields())
        if not got:
            return
        rows = [(t, got[k]) for k, t in fieldai.DAILY_KEYS if got[k]]
        if fieldai.offer(self, "Clean Up with AI", rows):
            for k, _t in fieldai.DAILY_KEYS:
                if got[k] and k in self.texts:
                    self.texts[k].setPlainText(got[k])

    def draft(self):
        notes = self.notes.toPlainText().strip()
        if not notes:
            QMessageBox.information(self, "Draft from Notes",
                                    "Type the day's notes first, one per "
                                    "line.")
            return
        cur = fielddaily.clean(self.fields())
        got = fielddaily.merge_draft(
            cur, fielddaily.draft(notes, cur.get("date")))
        for k, rows in got.items():
            if k in self.tables:
                t = self.tables[k]
                t.setRowCount(0)
                for r in rows:
                    t.add(r)
            elif k in self.texts:
                self.texts[k].setPlainText(rows)

    def same_crew(self):
        rows = fielddaily.last_crew(self.doc, self.fields()["date"])
        if not rows:
            QMessageBox.information(self, "Same Crew as Last Time",
                                    "No earlier day has crews on it yet.")
            return
        t = self.tables["manpower"]
        have = {(r.get("company") or "").lower() for r in t.rows()}
        for r in rows:
            if (r.get("company") or "").lower() not in have:
                t.add(r)

    def add_photos(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add Photos", "", "Photos (*.jpg *.jpeg *.png *.heic "
            "*.webp)")
        self.photos.extend(files)
        self.photo_lbl.setText(self._photo_text())

    def mark_up(self, which=None, data_fn=None):
        """Draw on one of the photos being added (a file or one already
        marked up); the marked-up picture is added instead."""
        from .photomarkup_ui import PhotoMarkupDialog
        if not self.photos:
            QMessageBox.information(self, "Mark Up Photo",
                                    "Add photos first, then mark one up.")
            return None
        names = [p if isinstance(p, str) else p[0] for p in self.photos]
        if which is None:
            which = len(names) - 1
            if len(names) > 1:
                pick, ok = QInputDialog.getItem(
                    self, "Mark Up Photo", "Photo:",
                    [os.path.basename(n) for n in names], which, False)
                if not ok:
                    return None
                which = [os.path.basename(n) for n in names].index(pick)
        src = self.photos[which]
        try:
            if isinstance(src, str):
                with open(src, "rb") as fh:
                    data = fh.read()
            else:
                data = src[1]
            dlg = PhotoMarkupDialog(data, self)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Mark Up Photo", str(e))
            return None
        out = data_fn(dlg) if data_fn else (
            dlg.result_bytes() if dlg.exec() == QDialog.Accepted else None)
        if out:
            base = os.path.splitext(os.path.basename(names[which]))[0]
            self.photos[which] = (base + "-marked.jpg", out)
        return out

    def save(self):
        try:
            d = fielddaily.save_day(self.doc, self.fields(),
                                    (self.day or {}).get("id"))
            for p in self.photos:
                if not isinstance(p, str):
                    fielddaily.add_photo(self.doc, d["id"], p[1], p[0])
                    continue
                with open(p, "rb") as fh:
                    fielddaily.add_photo(self.doc, d["id"], fh.read(),
                                         os.path.basename(p))
        except (fielddaily.DailyError, ValueError, OSError) as e:
            QMessageBox.warning(self, "Daily Log", str(e))
            return
        self.saved = d
        self.accept()


class FieldDailyDialog(QDialog):
    """Project > Daily Logs in This PDF."""
    edited = Signal()

    def __init__(self, doc, main=None):
        super().__init__(main)
        self.doc, self.main = doc, main
        self.setWindowTitle("Daily Logs in This PDF")
        self.resize(1100, 680)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(
            "Daily logs written on a phone (Field > Daily Log on "
            "QuantiSheet on the web) or here, kept inside this PDF with "
            "their photos and voice notes. Save the PDF to a Sync Folder "
            "and the field and the office use the same file."))
        sp = QSplitter(Qt.Horizontal)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Log", "Date", "Day", "Weather", "Workers", "Hours lost",
             "Status", "Project Center"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self.show_day)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit())
        sp.addWidget(self.table)
        self.view = QTextBrowser()
        sp.addWidget(self.view)
        sp.setSizes([620, 480])
        v.addWidget(sp, 1)
        row = QHBoxLayout()
        self.btns = {}
        for key, text, fn in (
                ("new", "New Day…", self.new),
                ("edit", "Edit…", self.edit),
                ("submit", "Submit", lambda: self.status("Submitted")),
                ("reopen", "Reopen", lambda: self.status("Draft")),
                ("delete", "Delete", self.delete),
                ("pdf", "PDF Report…", lambda: self.export("pdf")),
                ("xlsx", "Excel…", lambda: self.export("xlsx")),
                ("copy", "Copy to Project Center", self._copy_clicked),
                ("merge", "Merge Another Copy…", self.merge)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            self.btns[key] = b
            row.addWidget(b)
        row.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        row.addWidget(close)
        v.addLayout(row)
        self.days = []
        self.refresh()

    def merge(self):
        """Another copy of this PDF's days and punch items, joined in
        (the main window's Merge Field Work From Another Copy)."""
        if self.main is not None and hasattr(self.main, "merge_field_copy"):
            self.main.merge_field_copy()
            self.refresh()

    # ---- the list
    def refresh(self):
        keep = self.current_id()
        self.days = fielddaily.days(self.doc)
        self.table.setRowCount(len(self.days))
        for i, d in enumerate(self.days):
            vals = [d["id"], d.get("date", ""), fielddaily.weekday(d),
                    fielddaily.weather_text(d.get("weather")),
                    str(fielddaily.workers(d)),
                    str(fielddaily.hours_lost(d) or ""),
                    d.get("status", ""),
                    (d.get("copied") or {}).get("no", "")]
            for j, t in enumerate(vals):
                self.table.setItem(i, j, QTableWidgetItem(t))
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        if self.days:
            idx = next((i for i, d in enumerate(self.days)
                        if d["id"] == keep), 0)
            self.table.selectRow(idx)
        else:
            self.view.setHtml("<p>No daily logs in this PDF yet. New Day "
                              "starts one here; on a phone, open this PDF "
                              "in QuantiSheet on the web and use Field > "
                              "Daily Log.</p>")
        self.show_day()

    def current_id(self):
        rows = self.table.selectionModel().selectedRows() \
            if self.table.selectionModel() else []
        if rows and rows[0].row() < len(self.days):
            return self.days[rows[0].row()]["id"]
        return None

    def selected_ids(self):
        ids = []
        for r in self.table.selectionModel().selectedRows():
            if r.row() < len(self.days):
                ids.append(self.days[r.row()]["id"])
        return ids

    def current(self):
        did = self.current_id()
        return next((d for d in self.days if d["id"] == did), None)

    def show_day(self):
        d = self.current()
        has = d is not None
        sub = has and d.get("status") == "Submitted"
        for k in ("edit", "delete", "submit"):
            self.btns[k].setEnabled(has and not sub)
        self.btns["reopen"].setEnabled(sub)
        for k in ("pdf", "xlsx", "copy"):
            self.btns[k].setEnabled(bool(self.days))
        if has:
            self.view.setHtml(day_html(d))

    def _changed(self):
        self.edited.emit()
        self.refresh()

    # ---- commands
    def new(self):
        dlg = DayDialog(self.doc, None, self)
        if dlg.exec() and dlg.saved:
            self._changed()
        return dlg

    def edit(self):
        d = self.current()
        if not d:
            return None
        if d.get("status") == "Submitted":
            QMessageBox.information(self, "Daily Log", f"{d['id']} is "
                                    "submitted. Reopen it to change it.")
            return None
        dlg = DayDialog(self.doc, d, self)
        if dlg.exec() and dlg.saved:
            self._changed()
        return dlg

    def status(self, st):
        d = self.current()
        if d:
            fielddaily.set_status(self.doc, d["id"], st)
            self._changed()

    def delete(self):
        d = self.current()
        if not d:
            return
        if QMessageBox.question(
                self, "Delete Daily Log",
                f"Delete {d['id']} ({d.get('date')}), with its photos and "
                "voice notes, from this PDF?") != QMessageBox.Yes:
            return
        try:
            fielddaily.remove_day(self.doc, d["id"])
        except fielddaily.DailyError as e:
            QMessageBox.warning(self, "Daily Log", str(e))
            return
        self._changed()

    def export(self, kind, path=None):
        ids = self.selected_ids() if len(self.selected_ids()) > 1 else None
        if path is None:
            ext = "PDF (*.pdf)" if kind == "pdf" else "Excel (*.xlsx)"
            path, _ = QFileDialog.getSaveFileName(
                self, "Daily Log Report", f"Daily Log.{kind}", ext)
            if not path:
                return None
        try:
            if kind == "pdf":
                fielddaily.report_pdf(self.doc, path, ids)
            else:
                fielddaily.report_xlsx(self.doc, path, ids)
        except (fielddaily.DailyError, OSError) as e:
            QMessageBox.warning(self, "Daily Log Report", str(e))
            return None
        return path

    def _store(self):
        from .pm.scope_sheet_ui import choose_project, store_for_path
        store = store_for_path(getattr(self.main, "_path", None))
        if store is None:
            store = choose_project(self)
        return store

    def _copy_clicked(self):
        # a button passes checked=False, which copy() would take as store
        self.copy()

    def copy(self, store=None, quiet=False):
        """Each selected day (all when one or none is selected) into
        Project Center as a Draft daily log record, photos attached."""
        store = store or self._store()
        if store is None:
            return None
        ids = self.selected_ids()
        ids = ids if len(ids) > 1 else None
        try:
            got = fielddaily.copy_to_store(self.doc, store, ids)
        except Exception as e:                            # noqa: BLE001
            log.warning("daily logs not copied", exc_info=True)
            QMessageBox.warning(self, "Copy to Project Center", str(e))
            return None
        self._changed()
        if not quiet:
            lines = []
            if got["added"]:
                lines.append("Added: " + ", ".join(got["added"]))
            if got["updated"]:
                lines.append("Updated: " + ", ".join(got["updated"]))
            if got["skipped"]:
                lines.append("Skipped:\n" + "\n".join(got["skipped"]))
            QMessageBox.information(
                self, "Copy to Project Center",
                ("\n\n".join(lines) or "Nothing to copy.") +
                "\n\nThey're Draft daily logs in Project Center: check them "
                "there and submit them. Save the PDF to keep the note of "
                "what was copied.")
        return got
