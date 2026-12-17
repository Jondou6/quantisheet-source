"""Estimate > Regional Cost Database... (Dec 12): every state and 365
metro areas with their materials / labor / equipment factors and each
state's trade labor rates, where the numbers come from, Use for This Job,
and Check for Update. The core is regionaldb.py; this runs on Windows,
Mac and Linux and, through webqt, in the web build (iPhone, iPad,
Android)."""
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import regionaldb
from .dmoney import c2

HEAD = ["Region", "Kind", "Materials", "Labor", "Equipment"]


def _cell(text, right=False):
    it = QTableWidgetItem(str(text))
    try:
        from PySide6.QtCore import Qt
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        if right:
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    except Exception:                                     # noqa: BLE001
        pass
    return it


def _pct(f):
    return f"{float(f):.3f}"


class RegionalCostDialog(QDialog):
    def __init__(self, parent=None, doc=None, search=""):
        super().__init__(parent)
        self.doc = doc
        self.rows = []
        self.setWindowTitle("Regional Cost Database")
        self.resize(980, 640)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Material, labor and equipment cost factors for every state "
            "and 365 metro areas, from free public government data "
            "(national = 1.000). Type a city, state or abbreviation.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        top = QHBoxLayout()
        self.search = QLineEdit(search)
        self.search.setPlaceholderText("City, metro or state (Austin, "
                                       "TX, Ohio...)")
        self.search.textChanged.connect(lambda _t: self.fill())
        top.addWidget(self.search, 1)
        lay.addLayout(top)
        self.table = QTableWidget(0, len(HEAD))
        self.table.setHorizontalHeaderLabels(HEAD)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self.show_selected)
        lay.addWidget(self.table, 3)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        lay.addWidget(self.detail)
        self.trades = QTableWidget(0, 3)
        self.trades.setHorizontalHeaderLabels(
            ["Trade", "Burdened $/hr", "Wage vs US"])
        self.trades.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        lay.addWidget(self.trades, 2)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        lay.addWidget(self.message)
        self.about = QLabel("")
        self.about.setWordWrap(True)
        lay.addWidget(self.about)
        bar = QHBoxLayout()
        self.use_btn = None
        if doc is not None:
            self.use_btn = QPushButton("Use for This Job")
            self.use_btn.clicked.connect(lambda: self.use_for_job())
            bar.addWidget(self.use_btn)
        self.edit_btn = QPushButton("Edit Factors...")
        self.edit_btn.setToolTip("Change a factor with your own figures "
                                 "(Location Factors); yours win")
        self.edit_btn.clicked.connect(lambda: self.edit_factors())
        bar.addWidget(self.edit_btn)
        self.update_btn = QPushButton("Check for Update")
        self.update_btn.clicked.connect(lambda: self.check_update())
        bar.addWidget(self.update_btn)
        self.file_btn = QPushButton("Update from File...")
        self.file_btn.clicked.connect(lambda: self.update_from_file())
        bar.addWidget(self.file_btn)
        self.export_btn = QPushButton("Export (Excel CSV)...")
        self.export_btn.clicked.connect(lambda: self.export())
        bar.addWidget(self.export_btn)
        bar.addStretch(1)
        lay.addLayout(bar)
        bb = QDialogButtonBox()
        bb.addButton(QDialogButtonBox.Close).clicked.connect(self.reject)
        lay.addWidget(bb)
        self.fill()
        self._show_about()

    # ---- the table -----------------------------------------------------------
    def _factors(self):
        """Search through Location Factors, so your own edits show."""
        from . import locfactors
        text = self.search.text().strip()
        kinds = {r["region"]: r["kind"] for r in regionaldb.search("")}
        rows = locfactors.search(text) if text else locfactors.rows()
        out = []
        for r in rows:
            if r["region"] == "national":
                continue
            kind = kinds.get(r["region"], "yours")
            if r.get("origin") == "edited":
                kind += " (edited)"
            out.append(dict(r, kind=kind))
        return out

    def fill(self):
        self.rows = self._factors()
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            self.table.setItem(i, 0, _cell(r["region"]))
            self.table.setItem(i, 1, _cell(r["kind"]))
            for c, k in enumerate(("materials", "labor", "equipment"), 2):
                self.table.setItem(i, c, _cell(_pct(r[k]), True))
        if self.rows:
            self.table.selectRow(0)
        self.show_selected()
        n = len(self.rows)
        self.message.setText(
            "" if n else "Nothing matches. Try the state, or the largest "
            "nearby city.")
        return n

    def selected(self):
        i = self.table.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def show_selected(self):
        r = self.selected()
        if r is None:
            self.detail.setText("")
            self.trades.setRowCount(0)
            return None
        from .costbook import US_STATES
        st = US_STATES.get(r.get("state") or "", r["region"])
        s = regionaldb.state(st) or {}
        rates = regionaldb.trade_rates(st)
        self.detail.setText(
            f"<b>{r['region']}</b>: materials {_pct(r['materials'])}, "
            f"labor {_pct(r['labor'])}, equipment {_pct(r['equipment'])}"
            f"<br>{r.get('source') or ''}" +
            (f"<br>Labor rates below are {st}'s." if r["kind"] != "state"
             and rates else ""))
        names = sorted(set(rates) | set(s.get("trades") or {}))
        self.trades.setRowCount(len(names))
        for i, t in enumerate(names):
            self.trades.setItem(i, 0, _cell(t))
            self.trades.setItem(i, 1, _cell(
                f"{c2(rates[t]):,.2f}" if t in rates else "", True))
            v = (s.get("trades") or {}).get(t)
            self.trades.setItem(i, 2, _cell(f"{c2(v):.2f}" if v else "", True))
        return r

    def select_region(self, region):
        for i, r in enumerate(self.rows):
            if r["region"] == region:
                self.table.selectRow(i)
                self.show_selected()
                return True
        return False

    def _show_about(self):
        d = regionaldb.load()
        src = regionaldb.sources(d)
        self.about.setText(
            f"Database {d.get('version', '(none)')}. Materials: "
            f"{src.get('materials', '')}. Labor: {src.get('labor', '')}")

    # ---- actions -------------------------------------------------------------
    def use_for_job(self, region=None):
        if self.doc is None:
            return None
        r = self.selected()
        region = region or (r["region"] if r else None)
        if not region:
            self.message.setText("Select a region first.")
            return None
        from . import jobinfo
        jobinfo.write(self.doc, location_region=region)
        par = self.parent()
        if hasattr(par, "_doc_edited"):
            par._doc_edited()
        self.message.setText(f"This job is priced for {region} now.")
        return region

    def edit_factors(self):
        from .location_ui import LocationFactorsDialog
        r = self.selected()
        dlg = LocationFactorsDialog(self, self.doc,
                                    r["region"] if r else "")
        dlg.exec()
        self.fill()
        return dlg

    def _offer(self, data, diff, newer, where):
        if not newer:
            self.message.setText(
                f"You have the latest regional cost database "
                f"({regionaldb.version()}).")
            return False
        ok = QMessageBox.question(
            self, "Regional Cost Database",
            f"A newer database is available {where}.\n\n" +
            regionaldb.describe(diff) + "\n\nInstall it?")
        if ok != QMessageBox.Yes:
            self.message.setText("Not installed; nothing changed.")
            return False
        regionaldb.install(data)
        self.fill()
        self._show_about()
        self.message.setText(f"Installed {data['version']}.")
        return True

    def check_update(self, get=None):
        try:
            data, diff, newer = regionaldb.check_update(get=get)
        except Exception as e:                            # noqa: BLE001
            self.message.setText(str(e))
            return None
        return self._offer(data, diff, newer, "from quantisheet.com")

    def update_from_file(self, path=None):
        if not path:
            path, _f = QFileDialog.getOpenFileName(
                self, "Regional cost database file", "",
                "Regional cost database (*.json)")
        if not path:
            return None
        try:
            data = regionaldb.read_file(path)
        except regionaldb.RegionalError as e:
            self.message.setText(str(e))
            return None
        diff = regionaldb.compare(regionaldb.load(), data)
        newer = regionaldb._ver(data["version"]) > regionaldb._ver(
            regionaldb.version())
        return self._offer(data, diff, newer, "in that file")

    def export(self, path=None):
        if not path:
            path, _f = QFileDialog.getSaveFileName(
                self, "Export regional costs", "Regional Cost Database.csv",
                "CSV (*.csv)")
        if not path:
            return None
        regionaldb.export_csv(path)
        self.message.setText(f"Saved {path}.")
        return path
