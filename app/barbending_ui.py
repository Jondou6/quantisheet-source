"""Takeoff > Bar Bending Schedule (Dec 29, gap 30): the members typed or
read off the drawings, and their bar marks with shapes and cut lengths, a
lap schedule, links counted zone by zone and the weight by size
(barbending.py). Saved with the job; Export to Excel; Add to Estimate puts
the weight by bar size on the estimate."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout)

from . import barbending as BB
from .dmoney import c2 as _c2

COLS = ["Mark", "Kind", "Count", "Length", "Width", "Depth",
        "Main bars (as written)", "Links / mesh (as written)", "Bar ends"]
KEYS = ["mark", "kind", "count", "length", "width", "depth", "bars_text",
        "links_text", "ends"]


def _show_len(sysm, v):
    """A base-unit length as typed back in the table."""
    if v in (None, ""):
        return ""
    if isinstance(v, str):
        return v
    if sysm == "us":
        ft, inch = divmod(_c2(float(v)), 12)
        return f"{int(ft)}'-{inch:g}\"" if ft else f"{inch:g}\""
    return f"{float(v):g}"


class BarBendingDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.sched = None
        self.setWindowTitle("Bar Bending Schedule")
        self.resize(1180, 720)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Each member's bars as bar marks with their shape and cut "
            "length, the laps, and links counted zone by zone. Type the "
            "reinforcement as the drawing writes it (2-16 TOP, 3 #5 BOT, "
            "8Φ @ 100 C/C UPTO 1000 FROM FACE, REST @ 150 C/C; #4 @ 12\" "
            "E.W. on a slab) or read it off the schedules on the sheets. "
            "Lengths: 16'-6\", 5.2 m or 4500 (mm); L/4 and 2d work for a "
            "zone.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        for text, fn, tip in (
                ("Read From Drawings", self.read_drawings,
                 "Beam, column and footing schedule rows: a mark (B1, C2, "
                 "F3), the size and the reinforcement"),
                ("Lengths From Takeoff", self.from_takeoff,
                 "A length measured under a group named by the mark (B1, "
                 "Beam B1) gives the member's length and count; a count "
                 "of C1 or F1 gives how many"),
                ("Add Member", self.add_member, ""),
                ("Remove", self.remove, "")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, f=fn: f())
            row.addWidget(b)
        row.addStretch()
        row.addWidget(QLabel("Lap:"))
        self.lap = QDoubleSpinBox()
        self.lap.setRange(10, 120)
        self.lap.setDecimals(0)
        self.lap.setSuffix(" bar dia.")
        self.lap.setToolTip("Lap splice length in bar diameters (US 40, "
                            "metric 50 by default; use your engineer's)")
        row.addWidget(self.lap)
        row.addWidget(QLabel("Stock:"))
        self.stock = QDoubleSpinBox()
        self.stock.setRange(1, 60)
        self.stock.setDecimals(1)
        self.stock.setToolTip("Stock bar length: 20 or 40 ft, 12 m")
        row.addWidget(self.stock)
        self.stock_u = QLabel("ft")
        row.addWidget(self.stock_u)
        calc = QPushButton("Work Out")
        calc.setObjectName("primary")
        calc.setDefault(True)
        calc.clicked.connect(lambda: self.run())
        row.addWidget(calc)
        lay.addLayout(row)
        self.members = QTableWidget(0, len(COLS))
        self.members.setHorizontalHeaderLabels(COLS)
        hh = self.members.horizontalHeader()
        hh.setSectionResizeMode(6, QHeaderView.Stretch)
        hh.setSectionResizeMode(7, QHeaderView.Stretch)
        lay.addWidget(self.members, 2)
        self.tabs = QTabWidget()
        self.t_bars = self._table(["Bar mark", "Member", "Description",
                                   "Shape", "Size", "No. each", "Total no.",
                                   "Cut length", "Total length", "Weight",
                                   "Laps", "How the length was worked out"])
        self.t_laps = self._table(["Size", "Lap length", "Bar diameters",
                                   "Laps", "Extra length"])
        self.t_zones = self._table(["Member", "Zone", "From", "To",
                                    "Spacing", "Links per member",
                                    "Members", "Total links"])
        self.t_tot = self._table(["Size", "Bars", "Length", "Weight",
                                  "Stock lengths"])
        self.tabs.addTab(self.t_bars, "Bar Bending Schedule")
        self.tabs.addTab(self.t_laps, "Lap Schedule")
        self.tabs.addTab(self.t_zones, "Links by Zone")
        self.tabs.addTab(self.t_tot, "Totals by Size")
        lay.addWidget(self.tabs, 3)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.b_export = bb.addButton("Export to Excel…",
                                     QDialogButtonBox.ActionRole)
        self.b_export.clicked.connect(lambda: self.export())
        self.b_est = bb.addButton("Add to Estimate",
                                  QDialogButtonBox.ActionRole)
        self.b_est.setToolTip("One estimate line per bar size: the weight")
        self.b_est.clicked.connect(lambda: self.add_to_estimate())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._load()

    # ---- helpers -----------------------------------------------------------
    def _table(self, cols):
        t = QTableWidget(0, len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.horizontalHeader().setSectionResizeMode(len(cols) - 1,
                                                  QHeaderView.Stretch)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        return t

    def _doc(self):
        v = getattr(self.win, "_view", None)
        return getattr(v, "doc", None)

    def _load(self):
        doc = self._doc()
        data = BB.read(doc) if doc is not None else {"members": [],
                                                     "rules": {}}
        self.rules_over = data.get("rules") or {}
        self._set_members(data["members"])
        self._set_rules()

    def _sys(self):
        ms = self.member_rows()
        for m in ms:
            s = BB.from_texts(m).get("system")
            if s:
                return s
        return "us"

    def _set_rules(self):
        sysm = self._sys()
        r = BB.rules(sysm, self.rules_over)
        self.lap.setValue(r["lap_db"])
        self.stock.setValue(BB.long_len(sysm, r["stock"]))
        self.stock_u.setText(BB.unit_names(sysm)[1])

    def _set_members(self, members):
        t = self.members
        t.setRowCount(0)
        for m in members:
            self._add_row(m)

    def _add_row(self, m):
        t = self.members
        r = t.rowCount()
        t.insertRow(r)
        sysm = m.get("system") or "us"
        for c, k in enumerate(KEYS):
            if k == "kind":
                cb = QComboBox()
                cb.addItems(BB.KINDS)
                cb.setCurrentText(m.get("kind") or "beam")
                t.setCellWidget(r, c, cb)
                continue
            if k == "ends":
                cb = QComboBox()
                cb.addItems(BB.ENDS)
                cb.setCurrentText(m.get("ends") or (
                    "lap" if m.get("kind") == "column" else "straight"))
                cb.setToolTip("straight; hook (90 deg each end); hook180; "
                              "bent (down the depth); crank; lap (a "
                              "column's bars lap onto the next lift)")
                t.setCellWidget(r, c, cb)
                continue
            v = m.get(k)
            if k in ("length", "width", "depth"):
                v = _show_len(sysm, v)
            t.setItem(r, c, QTableWidgetItem("" if v is None else str(v)))

    def member_rows(self):
        out = []
        t = self.members
        for r in range(t.rowCount()):
            m = {}
            for c, k in enumerate(KEYS):
                w = t.cellWidget(r, c)
                if w is not None:
                    m[k] = w.currentText()
                else:
                    it = t.item(r, c)
                    m[k] = it.text().strip() if it else ""
            if not (m["mark"] or m["bars_text"] or m["links_text"]):
                continue
            out.append(m)
        return out

    # ---- actions -----------------------------------------------------------
    def add_member(self, m=None):
        self._add_row(m or {"mark": f"B{self.members.rowCount() + 1}",
                            "kind": "beam", "count": 1})
        return self.members.rowCount()

    def remove(self):
        rows = sorted({i.row() for i in self.members.selectedIndexes()},
                      reverse=True)
        for r in rows:
            self.members.removeRow(r)
        return len(rows)

    def read_drawings(self):
        doc = self._doc()
        if doc is None:
            return []
        found = BB.read_doc(doc)
        have = {m["mark"].upper() for m in self.member_rows()}
        new = [m for m in found if m["mark"].upper() not in have]
        for m in new:
            self._add_row(m)
        self.note.setText(
            f"Read {len(found)} member(s) from the drawings; added "
            f"{len(new)}. Each needs its length: measure it under a group "
            f"named by its mark and press Lengths From Takeoff, or type it."
            if found else "No reinforcement written beside a mark (B1, "
            "C1, F1) was found on the sheets.")
        self._set_rules()
        return new

    def from_takeoff(self):
        doc = self._doc()
        if doc is None:
            return 0
        rows = self.member_rows()
        filled = BB.from_takeoff(doc, [BB.from_texts(m) for m in rows])
        n = 0
        t = self.members
        for r, (m, f) in enumerate(zip(rows, filled)):
            if f.get("from_takeoff"):
                n += 1
                t.item(r, 3).setText(_show_len(f["system"], f["length"]))
                t.item(r, 2).setText(str(f["count"]))
        self.note.setText(f"{n} member(s) took their length or count from "
                          f"the takeoff." if n else
                          "No takeoff group is named by a member's mark.")
        return n

    def run(self):
        ms = [BB.from_texts(m) for m in self.member_rows()]
        sysm = ms[0]["system"] if ms else "us"
        self.rules_over = {"lap_db": self.lap.value(),
                           "stock": self.stock.value() * (
                               12 if sysm == "us" else 1000)}
        self.sched = s = BB.schedule(ms, self.rules_over)
        u, lu, wu = s["units"]
        self._fill(self.t_bars, [[b["mark"], b["member"], b["desc"],
                                  f"{b['shape']} {b['shape_name']}",
                                  b["size_name"], b["each"], b["number"],
                                  f"{b['cut']:,.1f} {u}",
                                  f"{_c2(b['total_len']):,.2f} {lu}",
                                  f"{b['weight']:,.1f} {wu}", b["laps"],
                                  b["basis"]] for b in s["bars"]])
        self._fill(self.t_laps, [[lp["size_name"], f"{lp['lap_len']:g} {u}",
                                  f"{lp['lap_db']:g}", lp["laps"],
                                  f"{_c2(lp['extra']):,.2f} {lu}"]
                                 for lp in s["laps"]])
        self._fill(self.t_zones, [[z["member"], z["zone"],
                                   f"{z['from']:g}", f"{z['to']:g}",
                                   f"{z['spacing']:g} {u}", z["links"],
                                   z["members"], z["total"]]
                                  for z in s["zones"]])
        self._fill(self.t_tot, [[x["size_name"], x["number"],
                                 f"{_c2(x['total_len']):,.2f} {lu}",
                                 f"{x['weight']:,.1f} {wu}",
                                 x["stock_pieces"]] for x in s["sizes"]] +
                   [["Total", "", "", f"{s['total_weight']:,.1f} {wu}",
                     ""]])
        msg = f"{len(s['bars'])} bar mark(s), {s['total_weight']:,.1f} {wu}"
        if sysm == "us":
            msg += f" ({_c2(s['total_weight'] / 2000):,.2f} tons)"
        if s["problems"]:
            msg += ". To check: " + "; ".join(s["problems"][:6])
        self.note.setText(msg + ".")
        doc = self._doc()
        if doc is not None:
            BB.write(doc, {"members": self.member_rows(),
                           "rules": self.rules_over})
            getattr(self.win, "_doc_edited", lambda: None)()
        return s

    def _fill(self, t, rows):
        t.setRowCount(len(rows))
        for r, vals in enumerate(rows):
            for c, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if isinstance(v, (int, float)):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, c, it)

    def export(self, path=None):
        s = self.sched or self.run()
        if not s["bars"]:
            QMessageBox.information(self, self.windowTitle(),
                                    "No bars yet: add members first.")
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Bar Bending Schedule",
                "Bar bending schedule.xlsx", "Excel (*.xlsx)")
            if not path:
                return None
        from .pdfcore import write_xlsx
        write_xlsx(path, BB.sheets(s))
        self.note.setText(f"Saved {path}")
        return path

    def add_to_estimate(self):
        s = self.sched or self.run()
        doc = self._doc()
        if doc is None or not s["sizes"]:
            return []
        from . import estimate_lines
        ids = estimate_lines.add(doc, BB.estimate_lines(s))
        getattr(self.win, "_doc_edited", lambda: None)()
        self.note.setText(f"Added {len(ids)} line(s) to the estimate, one "
                          f"per bar size.")
        return ids


def open_for_window(win, show=True):
    if getattr(getattr(win, "_view", None), "doc", None) is None:
        QMessageBox.information(win, "Bar Bending Schedule",
                                "Open a drawing first.")
        return None
    dlg = BarBendingDialog(win)
    if show:
        dlg.show()
    return dlg


def add_menu(mw, parent):
    mw._act(parent, "Bar Bending Schedule (Rebar)…", None,
            lambda: open_for_window(mw))
