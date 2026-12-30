"""Takeoff > Base Bid && Alternates (Dec 29, gap 28): the alternates read
from the bid form, the takeoff tagged to them (by Takeoff Area, sheet,
item or markup), the quantities and cost of each, and the prices sent to
the proposal and the bid form (bidparts.py)."""
import fitz
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from . import bidparts as BP
from .dmoney import c2 as _c2

KINDS = [("", "Alternate"), ("add", "Add"), ("deduct", "Deduct")]


def _ro(text):
    it = QTableWidgetItem(str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


class BidPartsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.hits = []
        self.setWindowTitle("Base Bid & Alternates")
        self.resize(1000, 640)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "The takeoff split into the base bid and each alternate on the "
            "bid form. A measurement goes to an alternate when its markup "
            "is tagged, when it sits in a Takeoff Area named for the "
            "alternate (\"Alternate 1\"), when its item is tagged, or when "
            "its sheet is; everything else is the base bid.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._alts_tab()
        self._find_tab()
        self._tag_tab()
        self._qty_tab()
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.tabs.currentChanged.connect(lambda _i: self._on_tab())
        self.load()

    # ---- the job -----------------------------------------------------------
    @property
    def doc(self):
        return self.win._view.doc

    def _changed(self):
        getattr(self.win, "_doc_edited", lambda: None)()

    def load(self):
        self.data = BP.read(self.doc)
        self._fill_alts()
        self.keep.setChecked(self.data["keep_out"])

    def save(self):
        self.data["alternates"] = self.alt_rows()
        self.data["keep_out"] = self.keep.isChecked()
        BP.write(self.doc, self.data)
        self.data = BP.read(self.doc)
        self._changed()

    def _on_tab(self):
        self.save()
        i = self.tabs.currentIndex()
        if i == 2:
            self.fill_tags()
        elif i == 3:
            self.fill_qty()

    # ---- alternates -------------------------------------------------------
    def _alts_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        for text, fn, tip in (
                ("Read From This Set", lambda: self.read_from(self.doc),
                 "The bid form or spec in the open PDF"),
                ("Read From a Bid Form PDF…", self.read_from_file, ""),
                ("Add", self.add_alt, ""), ("Remove", self.remove_alt, "")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, f=fn: f())
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        self.alts = QTableWidget(0, 3)
        self.alts.setHorizontalHeaderLabels(["No.", "Add / Deduct",
                                             "Description"])
        self.alts.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        v.addWidget(self.alts, 1)
        self.keep = QCheckBox("Leave add-alternate work out of the base "
                              "bid (estimate, proposal, exports)")
        self.keep.setToolTip("A deduct alternate's work stays in the base "
                             "bid: its price is what comes off")
        self.keep.toggled.connect(lambda _on: self.save())
        v.addWidget(self.keep)
        self.tabs.addTab(w, "Alternates")

    def _fill_alts(self):
        t = self.alts
        t.setRowCount(0)
        for a in self.data["alternates"]:
            self._alt_row(a)

    def _alt_row(self, a):
        t = self.alts
        r = t.rowCount()
        t.insertRow(r)
        t.setItem(r, 0, QTableWidgetItem(a["no"]))
        cb = QComboBox()
        for k, label in KINDS:
            cb.addItem(label, k)
        cb.setCurrentIndex(max(0, [k for k, _l in KINDS].index(
            a.get("kind") or "")))
        t.setCellWidget(r, 1, cb)
        t.setItem(r, 2, QTableWidgetItem(a.get("desc", "")))

    def alt_rows(self):
        out, seen = [], set()
        t = self.alts
        for r in range(t.rowCount()):
            no = t.item(r, 0).text().strip().upper() if t.item(r, 0) else ""
            if not no or no in seen:
                continue
            seen.add(no)
            out.append(BP.clean_alt({
                "no": no, "kind": t.cellWidget(r, 1).currentData(),
                "desc": t.item(r, 2).text() if t.item(r, 2) else ""}))
        return out

    def read_from(self, doc):
        found = BP.read_alternates(doc)
        have = {a["no"] for a in self.alt_rows()}
        new = [a for a in found if a["no"] not in have]
        for a in new:
            self._alt_row(a)
        self.save()
        self.note.setText(f"Read {len(found)} alternate(s); added "
                          f"{len(new)}." if found else
                          "No numbered alternate was found (Alternate No. "
                          "1 - ..., Add Alternate 2: ...).")
        return new

    def read_from_file(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Bid Form", "",
                                                  "PDF (*.pdf)")
        if not path:
            return []
        with fitz.open(path) as d:
            got = self.read_from(d)
        return got

    def add_alt(self):
        n = self.alts.rowCount() + 1
        self._alt_row({"no": str(n), "kind": "add", "desc": ""})

    def remove_alt(self):
        for r in sorted({i.row() for i in self.alts.selectedIndexes()},
                        reverse=True):
            self.alts.removeRow(r)
        self.save()

    # ---- find on the drawings ---------------------------------------------
    def _find_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        h = QLabel("Notes on the plans that mark alternate work (ADD "
                   "ALTERNATE #1, BID ALT. 2 - CANOPY). Apply draws a "
                   "Takeoff Area round the box or cloud each note is in, or "
                   "tags the sheet when its title is the alternate's.")
        h.setWordWrap(True)
        v.addWidget(h)
        b = QPushButton("Find Alternates on the Drawings")
        b.setObjectName("primary")
        b.clicked.connect(lambda: self.find())
        v.addWidget(b, 0, Qt.AlignLeft)
        self.found = QTableWidget(0, 5)
        self.found.setHorizontalHeaderLabels(["Use", "Sheet", "Alternate",
                                              "Note", "What happens"])
        self.found.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        self.found.cellDoubleClicked.connect(
            lambda r, _c: self.win._view.go_to(self.hits[r]["page"])
            if r < len(self.hits) else None)
        v.addWidget(self.found, 1)
        a = QPushButton("Apply")
        a.clicked.connect(lambda: self.apply_found())
        v.addWidget(a, 0, Qt.AlignRight)
        self.tabs.addTab(w, "Find on Drawings")

    def find(self):
        self.save()
        if not self.data["alternates"]:
            self.note.setText("Read or type the alternates first.")
            return []
        from . import estlink
        self.hits = BP.find_on_drawings(self.doc, self.data["alternates"])
        what = {"area": "Takeoff Area round the box the note is in",
                "sheet": "the whole sheet",
                "note": "nothing found round it: draw a Takeoff Area"}
        t = self.found
        t.setRowCount(len(self.hits))
        for r, h in enumerate(self.hits):
            it = QTableWidgetItem("")
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked if h["kind"] != "note"
                             else Qt.Unchecked)
            t.setItem(r, 0, it)
            t.setItem(r, 1, _ro(estlink.sheet_label(self.doc, h["page"])))
            t.setItem(r, 2, _ro(BP.part_name(self.data, h["no"])))
            t.setItem(r, 3, _ro(h["text"]))
            t.setItem(r, 4, _ro(what[h["kind"]]))
        self.note.setText(f"{len(self.hits)} note(s) found." if self.hits
                          else "No note marking alternate work was found "
                          "on the drawings.")
        return self.hits

    def apply_found(self):
        use = [h for r, h in enumerate(self.hits)
               if self.found.item(r, 0).checkState() == Qt.Checked]
        marks, sheets = BP.suggestion_marks(self.doc, use, self.data)
        if marks:
            self.win._view.apply_marks(marks)
        if sheets:
            BP.save_tags(self.doc, sheets=sheets)
            self.data = BP.read(self.doc)
        self._changed()
        self.note.setText(f"Drew {len(marks)} Takeoff Area(s) and tagged "
                          f"{len(sheets)} sheet(s).")
        return len(marks), len(sheets)

    # ---- tagging ------------------------------------------------------------
    def _tag_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("Selected markups on this sheet:"))
        self.sel_part = QComboBox()
        row.addWidget(self.sel_part)
        b = QPushButton("Tag Selected")
        b.clicked.connect(lambda: self.tag_selected())
        row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        cols = QHBoxLayout()
        self.t_sheets = QTableWidget(0, 2)
        self.t_sheets.setHorizontalHeaderLabels(["Sheet", "Whole sheet in"])
        self.t_items = QTableWidget(0, 2)
        self.t_items.setHorizontalHeaderLabels(["Takeoff item",
                                                "Whole item in"])
        for t in (self.t_sheets, self.t_items):
            t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
            cols.addWidget(t)
        v.addLayout(cols, 1)
        b = QPushButton("Save Tags")
        b.clicked.connect(lambda: self.save_tags())
        v.addWidget(b, 0, Qt.AlignRight)
        self.tabs.addTab(w, "Tag Sheets && Items")

    def _part_combo(self, current):
        cb = QComboBox()
        cb.addItem("(as drawn)" if current is None else BP.BASE_NAME,
                   BP.BASE)
        for a in self.data["alternates"]:
            cb.addItem(BP.alt_name(a), a["no"])
        i = cb.findData(current) if current else 0
        cb.setCurrentIndex(max(0, i))
        return cb

    def fill_tags(self):
        from . import annotate, estlink
        self.sel_part.clear()
        for a in self.data["alternates"]:
            self.sel_part.addItem(BP.alt_name(a), a["no"])
        self.sel_part.addItem(BP.BASE_NAME, BP.BASE)
        t = self.t_sheets
        t.setRowCount(self.doc.page_count)
        for p in range(self.doc.page_count):
            t.setItem(p, 0, _ro(estlink.sheet_label(self.doc, p)))
            cb = self._part_combo(None)
            no = self.data["sheets"].get(str(p))
            if no:
                cb.setCurrentIndex(max(0, cb.findData(no)))
            t.setCellWidget(p, 1, cb)
        names = sorted({it.get("group") or it["type"].title()
                        for it in annotate.totals_items(self.doc,
                                                        all_parts=True)})
        self._names = names
        t = self.t_items
        t.setRowCount(len(names))
        for r, n in enumerate(names):
            t.setItem(r, 0, _ro(n))
            cb = self._part_combo(None)
            no = self.data["items"].get(n)
            if no:
                cb.setCurrentIndex(max(0, cb.findData(no)))
            t.setCellWidget(r, 1, cb)

    def save_tags(self):
        sheets = {p: self.t_sheets.cellWidget(p, 1).currentData()
                  for p in range(self.t_sheets.rowCount())}
        items = {n: self.t_items.cellWidget(r, 1).currentData()
                 for r, n in enumerate(getattr(self, "_names", []))}
        BP.save_tags(self.doc, sheets=sheets, items=items)
        self.data = BP.read(self.doc)
        self._changed()
        self.note.setText("Tags saved.")

    def tag_selected(self):
        v = self.win._view
        refs = v.selected_refs()
        if not refs:
            self.note.setText("Select markups on the sheet first (drag a "
                              "box round them or Ctrl+click).")
            return 0
        no = self.sel_part.currentData()
        marks = {BP.mark_key(v.page, r): no for r in refs
                 if BP.mark_key(v.page, r)}
        BP.save_tags(self.doc, marks=marks)
        self.data = BP.read(self.doc)
        self._changed()
        self.note.setText(f"Tagged {len(marks)} markup(s) as "
                          f"{BP.part_name(self.data, no)}.")
        return len(marks)

    # ---- quantities ------------------------------------------------------------
    def _qty_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.qty = QTableWidget(0, 0)
        v.addWidget(self.qty, 1)
        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton("Export to Excel…")
        b.clicked.connect(lambda: self.export())
        row.addWidget(b)
        b = QPushButton("Send Prices to Proposal && Bid Form")
        b.setToolTip("Each alternate's cost at the estimate's prices goes "
                     "on the proposal's Alternates; Bid Form Autopilot "
                     "fills the form's alternate blanks with them")
        b.clicked.connect(lambda: self.send())
        row.addWidget(b)
        v.addLayout(row)
        self.tabs.addTab(w, "Quantities && Prices")

    def fill_qty(self):
        parts, lines = BP.table(self.doc, self.data)
        cs = BP.costs(self.doc, self.data, lines)
        t = self.qty
        t.clear()
        t.setColumnCount(2 + len(parts))
        t.setHorizontalHeaderLabels(["Item", "Unit"] + [n for _no, n in
                                                        parts])
        t.setRowCount(len(lines) + 1)
        for r, ln in enumerate(lines):
            t.setItem(r, 0, _ro(ln["item"]))
            t.setItem(r, 1, _ro(ln["unit"]))
            for c, (no, _n) in enumerate(parts):
                q = ln["by"].get(no)
                txt = "" if q is None else (
                    f"{q:,.0f}" if ln["type"] == "count" else f"{_c2(q):,.2f}")
                it = _ro(txt)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, 2 + c, it)
        r = len(lines)
        t.setItem(r, 0, _ro("Cost at the estimate's prices"))
        for c, (no, _n) in enumerate(parts[1:]):
            it = _ro(f"${_c2(cs[no]['cost']):,.2f}")
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(r, 3 + c, it)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        unpriced = sorted({i for v in cs.values() for i in v["unpriced"]})
        self.note.setText(
            ("Not priced yet (no unit cost in the estimate): " +
             ", ".join(unpriced[:8]) + ".") if unpriced else
            "Each alternate's cost uses the estimate's own unit costs, "
            "waste and multipliers.")
        return parts, lines, cs

    def export(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Base Bid & Alternates",
                "Base bid and alternates.xlsx", "Excel (*.xlsx)")
            if not path:
                return None
        from .pdfcore import write_xlsx
        write_xlsx(path, [("Base Bid & Alternates",
                           BP.rows_for_export(self.doc, self.data))])
        self.note.setText(f"Saved {path}")
        return path

    def send(self):
        self.save()
        alts = BP.to_proposal(self.doc, self.data)
        amounts = BP.bid_form_amounts(self.doc, self.data)
        self._changed()
        self.note.setText(
            f"Put {len([a for a in alts if a.get('bidpart')])} alternate(s) "
            f"on the proposal (Create Proposal > Alternates). Bid Form "
            f"Autopilot fills the form's alternate blanks: " +
            ", ".join(f"{n}: ${_c2(v):,.2f}" for n, v in sorted(amounts.items()))
            + ".")
        return amounts


def open_for_window(win, show=True):
    if getattr(getattr(win, "_view", None), "doc", None) is None:
        QMessageBox.information(win, "Base Bid & Alternates",
                                "Open a drawing first.")
        return None
    dlg = BidPartsDialog(win)
    if show:
        dlg.show()
    return dlg


def add_menu(mw, parent):
    mw._act(parent, "Base Bid && Alternates…", None,
            lambda: open_for_window(mw))
