"""The windows for gaps 11, 12, 17, 19, 20 and 21 (Dec 29): Line Sources &
Assumptions, Low / Expected / High, Scope Sweep, Who Supplies It?, Bill
Review and Job Walk Memo to Good / Better / Best.

Logic: linesource.py, ranges.py, scopesweep.py, supplyby.py,
billreview.py, jobwalk.py. Only widgets the web build hosts too
(quanticalc.ui.webqt): tables with text cells and combo boxes, plain
buttons and boxes - so iPhone, iPad and Android show the same windows.
"""
import csv
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from ..dmoney import c2 as _c2
from .. import dmoney
from . import billreview, jobwalk, linesource as LS, ranges, scopesweep
from . import supplyby

log = logging.getLogger(__name__)
RO = Qt.ItemIsSelectable | Qt.ItemIsEnabled
RW = RO | Qt.ItemIsEditable


def _table(heads):
    t = QTableWidget(0, len(heads))
    t.setHorizontalHeaderLabels(heads)
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    t.setEditTriggers(QTableWidget.DoubleClicked |
                      QTableWidget.EditKeyPressed |
                      QTableWidget.SelectedClicked)
    return t


def _cell(text, edit=False):
    it = QTableWidgetItem(str(text))
    it.setFlags(RW if edit else RO)
    return it


def _combo(items, current, on_change):
    cb = QComboBox()
    for label, data in items:
        cb.addItem(label, data)
    i = next((n for n, (_l, d) in enumerate(items) if d == current), 0)
    cb.setCurrentIndex(i)
    cb.currentIndexChanged.connect(lambda n: on_change(items[n][1]))
    return cb


def _money(v):
    return dmoney.fmt(v or 0)


def _save_path(parent, title, name):
    path, _ = QFileDialog.getSaveFileName(parent, title, name, "CSV (*.csv)")
    return path


# ---- gap 11 (+19): Line Sources & Assumptions ------------------------------

class LineSourcesDialog(QDialog):
    """Every estimate line with where its number came from and how sure it
    is; the assumptions list that goes out with the price; the share of
    the bid that is allowances; low / expected / high."""

    COLS = ["Item", "Qty", "Amount", "Share", "Source", "Status",
            "Measuring rule", "From", "Assumption", ""]
    EDIT = {6: "rule", 7: "ref", 8: "assumption"}

    def __init__(self, doc, parent=None, on_change=None):
        super().__init__(parent)
        self.doc = doc
        self.on_change = on_change
        self.setWindowTitle("Line Sources & Assumptions")
        self.resize(1100, 640)
        lay = QVBoxLayout(self)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.range = QLabel("")
        self.range.setWordWrap(True)
        lay.addWidget(self.range)
        row = QHBoxLayout()
        self.big = QCheckBox("Biggest first (check the line that drives the "
                             "bid)")
        self.big.toggled.connect(lambda _on: self.refresh())
        row.addWidget(self.big)
        row.addStretch()
        lay.addLayout(row)
        self.table = _table(self.COLS)
        self.table.itemChanged.connect(self._edited)
        lay.addWidget(self.table, 1)
        self.lower = QTabWidget()
        ni, hw = QWidget(), QWidget()
        lni, lhw = QVBoxLayout(ni), QVBoxLayout(hw)
        self.notinc_head = QLabel("")
        self.notinc_head.setWordWrap(True)
        lni.addWidget(self.notinc_head)
        self.notinc = _table(["Not included", "Would add", "Why"])
        lni.addWidget(self.notinc)
        self.held_head = QLabel("")
        self.held_head.setWordWrap(True)
        lhw.addWidget(self.held_head)
        self.held_t = _table(["Held out of the total", "Qty",
                              "Would add", "Why (double-click)", ""])
        self.held_t.itemChanged.connect(self._held_edited)
        lhw.addWidget(self.held_t)
        self.lower.addTab(ni, "Not included, and why")
        self.lower.addTab(hw, "Held out of the total")
        self.lower.setMaximumHeight(190)
        lay.addWidget(self.lower)
        lay.addWidget(QLabel("<b>The job's own assumptions</b> (one per "
                             "line; they go first on the list):"))
        self.general = QPlainTextEdit()
        self.general.setMaximumHeight(90)
        self.general.setPlainText("\n".join(LS.read(doc)["general"]))
        lay.addWidget(self.general)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b = bb.addButton("Save Assumptions", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.save_general())
        b = bb.addButton("Show Assumptions List…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.show_list())
        b = bb.addButton("Low / Expected / High…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.open_ranges())
        b = bb.addButton("Export CSV…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.export())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()

    def refresh(self):
        self.rows = LS.rows(self.doc)
        if self.big.isChecked():
            self.rows.sort(key=lambda r: r["total"], reverse=True)
        s = LS.summary(self.doc, self.rows)
        self.missing = LS.not_included(self.doc, self.rows)
        c = s["count"]
        self.head.setText(
            f"<b>{len(self.rows)}</b> line(s): {c['confirmed']} confirmed, "
            f"{c['assumed']} assumed ({_money(s['amount']['assumed'])}), "
            f"{c['open']} open. <b>{LS.share_text(s)}</b> "
            f"{LS.biggest_text(self.rows)} "
            f"{LS.not_included_text(self.missing)} "
            "Set a line's source or status "
            "in its row; double-click the rule, From or Assumption to "
            "change them. <b>Hold</b> keeps a line priced for reference but "
            "out of the bid total.")
        self.range.setText(ranges.text(ranges.totals(self.doc, self.rows)))
        t = self.table
        t.blockSignals(True)
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            q = f"{r['qty'].normalize():,f}" if r["qty"] else "0"
            vals = [r["full_desc"] or r["desc"], f"{q} {r['unit']}".strip(),
                    _money(r["total"]) if r["total"] else "not priced",
                    f"{r['share']}%" if r["total"] else ""]
            for c_, v in enumerate(vals):
                t.setItem(i, c_, _cell(v))
            t.setCellWidget(i, 4, _combo(
                [(LS.BASIS_LABEL[b] + (" (auto)" if b == r["auto_basis"]
                                       else ""), b) for b in LS.BASES],
                r["basis"], lambda v, k=r["key"], a=r["auto_basis"]:
                self.set_field(k, basis=None if v == a else v)))
            t.setCellWidget(i, 5, _combo(
                [(LS.STATUS_LABEL[s_] + (" (auto)" if s_ == r["auto_status"]
                                         else ""), s_) for s_ in LS.STATUSES],
                r["status"], lambda v, k=r["key"], a=r["auto_status"]:
                self.set_field(k, status=None if v == a else v)))
            t.setItem(i, 6, _cell(r["rule"], True))
            t.setItem(i, 7, _cell(r["ref"], True))
            t.setItem(i, 8, _cell(r["assumption"], True))
            if r["total"] and r["kind"] in ("added", "takeoff"):
                b = QPushButton("Hold")
                b.clicked.connect(lambda _c=False, k=r["key"]: self.hold(k))
                t.setCellWidget(i, 9, b)
            else:
                t.setItem(i, 9, _cell(""))
        t.blockSignals(False)
        self.held = LS.held(self.doc)
        hs = sum((h["amount"] for h in self.held), 0)
        self.held_head.setText(
            f"<b>{len(self.held)}</b> line(s) held out of the total, "
            f"{_money(hs)} that would be added. They go on the assumptions "
            "list as not in the price." if self.held else
            "No lines held out of the total.")
        h = self.held_t
        h.blockSignals(True)
        h.setRowCount(len(self.held))
        for i, x in enumerate(self.held):
            q = f"{x['qty'].normalize():,f}" if x["qty"] else ""
            for c_, v in enumerate((x["desc"], f"{q} {x['unit']}".strip(),
                                    _money(x["amount"]))):
                h.setItem(i, c_, _cell(v))
            h.setItem(i, 3, _cell(x["reason"], True))
            b = QPushButton("Put Back")
            b.clicked.connect(lambda _c=False, k=x["key"]: self.put_back(k))
            h.setCellWidget(i, 4, b)
        h.blockSignals(False)
        self.notinc_head.setText(
            (f"Total {_money(s['total'])}. " +
             LS.not_included_text(self.missing)) if self.missing else
            f"Total {_money(s['total'])}. Nothing is left out of it.")
        t = self.notinc
        t.setRowCount(len(self.missing))
        for i, x in enumerate(self.missing):
            for c_, v in enumerate((x["item"], _money(x["amount"])
                                    if x["amount"] else "", x["why"])):
                t.setItem(i, c_, _cell(v))
        return self.rows

    def hold(self, key):
        try:
            LS.hold(self.doc, key)
        except ValueError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        if self.on_change:
            self.on_change()
        self.refresh()
        return key

    def put_back(self, key):
        LS.put_back(self.doc, key)
        if self.on_change:
            self.on_change()
        self.refresh()

    def _held_edited(self, item):
        r = item.row()
        if item.column() == 3 and 0 <= r < len(self.held):
            LS.set_held_reason(self.doc, self.held[r]["key"], item.text())

    def _edited(self, item):
        r, c = item.row(), item.column()
        if not (0 <= r < len(self.rows)) or c not in self.EDIT:
            return
        field = self.EDIT[c]
        self.set_field(self.rows[r]["key"], **{field: item.text(),
                                               "by": "user"})

    def set_field(self, key, **fields):
        LS.set_fields(self.doc, key, **fields)
        if self.on_change:
            self.on_change()
        self.refresh()

    def save_general(self):
        LS.set_general(self.doc, self.general.toPlainText().splitlines())
        if self.on_change:
            self.on_change()
        self.refresh()

    def text(self):
        return "\n".join(f"- {a}" for a in LS.assumptions(self.doc,
                                                          self.rows))

    def show_list(self):
        items = LS.assumptions(self.doc, self.rows)
        QMessageBox.information(
            self, "Assumptions", "These go on the proposal (Create "
            "Proposal > the assumptions box):\n\n" +
            ("\n".join(f"• {a}" for a in items) if items else
             "None yet: every line is confirmed."))
        return items

    def open_ranges(self):
        dlg = RangesDialog(self.doc, self)
        dlg.exec()
        self.refresh()
        return dlg

    def export(self, path=None):
        path = path or _save_path(self, "Export Line Sources",
                                  "Line Sources.csv")
        if not path:
            return None
        return LS.export_csv(self.doc, path, self.rows)


# ---- gap 19: Low / Expected / High -----------------------------------------

class RangesDialog(QDialog):
    """Low, expected and high totals, from how sure each line is."""

    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle("Low / Expected / High")
        self.resize(820, 560)
        lay = QVBoxLayout(self)
        self.total = QLabel("")
        self.total.setWordWrap(True)
        lay.addWidget(self.total)
        f = QFormLayout()
        self.pct = {}
        for k, (lo, hi) in ranges.defaults().items():
            row = QHBoxLayout()
            a, b = QDoubleSpinBox(), QDoubleSpinBox()
            for sb, v, top in ((a, lo, 100), (b, hi, 500)):
                sb.setRange(0, top)
                sb.setDecimals(1)
                sb.setValue(v)
                sb.valueChanged.connect(lambda _v: self.refresh())
                row.addWidget(sb)
            a.setPrefix("− ")
            a.setSuffix(" %")
            b.setPrefix("+ ")
            b.setSuffix(" %")
            self.pct[k] = (a, b)
            f.addRow(ranges.LABELS[k] + ":", row)
        lay.addLayout(f)
        self.table = _table(["Item", "Status", "Expected", "Low", "High"])
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b = bb.addButton("Keep These Percentages", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.save())
        b = bb.addButton("Export CSV…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.export())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()

    def values(self):
        return {k: (a.value(), b.value()) for k, (a, b) in self.pct.items()}

    def refresh(self):
        self.result = ranges.totals(self.doc, pct=self.values())
        r = self.result
        self.total.setText(
            f"<b>{ranges.text(r)}</b><br>Direct cost, before markups. Each "
            "line moves by its own status (a line's own range is set in "
            "Line Sources > its row).")
        t = self.table
        t.setRowCount(len(r["rows"]))
        for i, x in enumerate(r["rows"]):
            for c, v in enumerate((x["desc"], LS.STATUS_LABEL[x["status"]] + (
                    " · allowance" if x["basis"] == "allowance" else ""),
                    _money(x["total"]),
                    f"{_money(x['low'])} (−{x['low_pct']:g}%)",
                    f"{_money(x['high'])} (+{x['high_pct']:g}%)")):
                t.setItem(i, c, _cell(v))
        return r

    def save(self):
        ranges.save_defaults(self.values())
        return self.values()

    def text(self):
        return ranges.text(self.result)

    def export(self, path=None):
        path = path or _save_path(self, "Export Low / Expected / High",
                                  "Low Expected High.csv")
        if not path:
            return None
        r = self.result
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Item", "Status", "Expected", "Low", "High"])
            for x in r["rows"]:
                w.writerow([x["desc"], x["status"], f"{_c2(x['total']):.2f}",
                            f"{_c2(x['low']):.2f}", f"{_c2(x['high']):.2f}"])
            w.writerow(["Total", "", f"{_c2(r['expected']):.2f}",
                        f"{_c2(r['low']):.2f}", f"{_c2(r['high']):.2f}"])
        return path


# ---- gap 12: Scope Sweep ----------------------------------------------------

class ScopeSweepDialog(QDialog):
    """Work on the drawings with no estimate line, and estimate lines no
    sheet mentions."""

    MISS = [("Ask me", ""), ("Add to estimate", "add"),
            ("It's covered", "covered"), ("Not ours", "not ours")]
    UNF = [("Ask me", ""), ("It belongs", "covered"),
           ("Remove from estimate", "remove")]
    NEED = [("Ask me", ""), ("Add to estimate", "add"),
            ("It's covered", "covered"), ("Excluded (say why)", "excluded")]
    ZERO = [("Ask me", ""), ("Keep at $0", "covered"),
            ("Remove from estimate", "remove")]

    def __init__(self, doc, parent=None, on_change=None):
        super().__init__(parent)
        self.doc = doc
        self.on_change = on_change
        self.setWindowTitle("Scope Sweep")
        self.resize(1000, 600)
        lay = QVBoxLayout(self)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.tabs = QTabWidget()
        a, b, c, z = QWidget(), QWidget(), QWidget(), QWidget()
        la, lb = QVBoxLayout(a), QVBoxLayout(b)
        lc, lz = QVBoxLayout(c), QVBoxLayout(z)
        self.miss = _table(["Item", "Sheets", "Mentions", "Stated qty",
                            "What the sheet says", "Do"])
        la.addWidget(self.miss)
        self.unf = _table(["Estimate line", "From", "Do"])
        lb.addWidget(self.unf)
        lc.addWidget(QLabel("For each counted item, what it usually needs "
                            "that has no line yet. Price it, or pick "
                            "Excluded and type why in Reason: the reason "
                            "goes on the assumptions list."))
        self.need_t = _table(["Counted item", "Needs", "Qty", "Do",
                              "Reason (double-click)"])
        self.need_t.itemChanged.connect(self._need_reason)
        lc.addWidget(self.need_t)
        self.zero_t = _table(["Line at $0", "Do"])
        lz.addWidget(self.zero_t)
        self.tabs.addTab(a, "On the drawings, not in the estimate")
        self.tabs.addTab(b, "In the estimate, not on the drawings")
        self.tabs.addTab(c, "What counted items need")
        self.tabs.addTab(z, "Testing / survey at $0")
        lay.addWidget(self.tabs, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b_ = bb.addButton("Sweep Again", QDialogButtonBox.ActionRole)
        b_.clicked.connect(lambda: self.refresh())
        b_ = bb.addButton("Export CSV…", QDialogButtonBox.ActionRole)
        b_.clicked.connect(lambda: self.export())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.reasons = {}
        self.refresh()

    def refresh(self):
        self.res = scopesweep.sweep(self.doc)
        miss = [m for m in self.res["missing"] if m["decision"] == ""]
        unf = [u for u in self.res["unfound"] if u["decision"] == ""]
        need = [n for n in self.res["needs"] if n["decision"] == ""]
        dec = scopesweep.decisions(self.doc)
        zero = [x for x in self.res["zero"] if not dec.get(x["key"])]
        self.shown_miss, self.shown_unf = miss, unf
        self.shown_need, self.shown_zero = need, zero
        done = len(self.res["missing"]) - len(miss) + \
            len(self.res["unfound"]) - len(unf)
        self.head.setText(
            f"Read {self.res['sheets']} sheet(s). <b>{len(miss)}</b> item(s) "
            "on the drawings have no estimate line; <b>"
            f"{len(unf)}</b> estimate line(s) aren't on any sheet; <b>"
            f"{len(need)}</b> thing(s) counted items need aren't priced; <b>"
            f"{len(zero)}</b> testing or survey line(s) are at $0."
            + (f" {done} already decided (Ask me again from the CSV)."
               if done else ""))
        t = self.miss
        t.setRowCount(len(miss))
        for i, m in enumerate(miss):
            for c, v in enumerate((m["item"], m["sheets"], m["count"],
                                   f"{m['qty']:g} {m['unit'].upper()}"
                                   if m["qty"] else "",
                                   " / ".join(m["quotes"]))):
                t.setItem(i, c, _cell(v))
            t.setCellWidget(i, 5, _combo(
                self.MISS, "", lambda v, f=m: self.decide_missing(f, v)))
        t = self.unf
        t.setRowCount(len(unf))
        for i, u in enumerate(unf):
            t.setItem(i, 0, _cell(u["item"]))
            t.setItem(i, 1, _cell(u["source"]))
            t.setCellWidget(i, 2, _combo(
                self.UNF, "", lambda v, f=u: self.decide_unfound(f, v)))
        t = self.need_t
        t.blockSignals(True)
        t.setRowCount(len(need))
        for i, n in enumerate(need):
            for c, v in enumerate((f"{n['have']} ({n['item']})", n["need"],
                                   f"{n['qty']:g} {n['unit']}")):
                t.setItem(i, c, _cell(v))
            t.setCellWidget(i, 3, _combo(
                self.NEED, "", lambda v, f=n: self.decide_need(f, v)))
            t.setItem(i, 4, _cell(self.reasons.get(n["key"], ""), True))
        t.blockSignals(False)
        t = self.zero_t
        t.setRowCount(len(zero))
        for i, x in enumerate(zero):
            t.setItem(i, 0, _cell(x["item"]))
            t.setCellWidget(i, 1, _combo(
                self.ZERO, "", lambda v, f=x: self.decide_zero(f, v)))
        return self.res

    def _need_reason(self, item):
        r = item.row()
        if item.column() == 4 and 0 <= r < len(self.shown_need):
            self.reasons[self.shown_need[r]["key"]] = item.text()

    def decide_need(self, f, v):
        if not v:
            return
        if v == "add":
            scopesweep.add_need_lines(self.doc, [f])
        elif v == "excluded":
            why = self.reasons.pop(f["key"], "").strip() or \
                f"{f['need']} for {f['have']} by others"
            scopesweep.decide(self.doc, f["key"], "excluded", why)
        else:
            scopesweep.decide(self.doc, f["key"], v)
        self._changed()

    def decide_zero(self, f, v):
        if not v:
            return
        if v == "remove":
            from .. import estimate_lines as EL
            EL.delete(self.doc, [f["line_id"]])
        else:
            scopesweep.decide(self.doc, f["key"], v)
        self._changed()

    def _changed(self):
        if self.on_change:
            self.on_change()
        self.refresh()

    def decide_missing(self, f, v):
        if not v:
            return
        if v == "add":
            scopesweep.add_lines(self.doc, [f])
            scopesweep.decide(self.doc, f["key"], "covered")
        else:
            scopesweep.decide(self.doc, f["key"], v)
        self._changed()

    def decide_unfound(self, f, v):
        if not v:
            return
        if v == "remove":
            from .. import estimate_lines as EL
            EL.delete(self.doc, [f["line_id"]])
        else:
            scopesweep.decide(self.doc, f["key"], v)
        self._changed()

    def text(self):
        return "\n".join(m["text"] for m in self.shown_miss + self.shown_unf
                         + self.shown_need + self.shown_zero)

    def export(self, path=None):
        path = path or _save_path(self, "Export Scope Sweep",
                                  "Scope Sweep.csv")
        if not path:
            return None
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Finding", "Item", "Sheets", "Stated qty", "Unit",
                        "Decision"])
            for m in self.res["missing"]:
                w.writerow(["On the drawings, not in the estimate",
                            m["item"], m["sheets"], m["qty"] or "",
                            m["unit"], m["decision"]])
            for u in self.res["unfound"]:
                w.writerow(["In the estimate, not on the drawings",
                            u["item"], "", "", "", u["decision"]])
            for n in self.res["needs"]:
                w.writerow([f"{n['have']} needs {n['need']}", n["item"], "",
                            n["qty"], n["unit"],
                            n["decision"] + (f": {n['reason']}"
                                             if n["reason"] else "")])
            for x in self.res["zero"]:
                w.writerow(["At $0", x["item"], "", "", "", ""])
        return path


# ---- gap 17: Who Supplies It? ---------------------------------------------

class SupplyByDialog(QDialog):
    """Items the owner furnishes or that come with the equipment, as
    procurement questions."""

    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle("Who Supplies It?")
        self.resize(980, 520)
        lay = QVBoxLayout(self)
        self.qs = supplyby.questions(doc)
        at = sum((q["amount"] for q in self.qs), 0)
        lay.addWidget(QLabel(
            f"<b>{len(self.qs)}</b> procurement question(s)" +
            (f"; <b>{_money(at)}</b> of the estimate depends on the "
             "answers" if at else "") + ". Ask them before the bid: "
            "something the owner buys, or that ships with the equipment, "
            "is priced twice or by nobody." if self.qs else
            "No owner-furnished items or parts that usually ship with the "
            "equipment were found on the sheets or in the estimate."))
        self.table = _table(["Kind", "Item", "Sheets", "In the estimate",
                             "Question"])
        self.table.setRowCount(len(self.qs))
        for i, q in enumerate(self.qs):
            for c, v in enumerate((
                    "Owner furnishes?" if q["kind"] == "owner" else
                    f"With the {q['with']}?", q["item"], q["sheets"],
                    _money(q["amount"]) if q["amount"] else "",
                    q["question"])):
                self.table.setItem(i, c, _cell(v))
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b = bb.addButton("Export CSV…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.export())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def text(self):
        return "\n".join(q["question"] for q in self.qs)

    def export(self, path=None):
        path = path or _save_path(self, "Export Procurement Questions",
                                  "Who Supplies It.csv")
        if not path:
            return None
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Kind", "Item", "With", "Sheets", "Amount",
                        "Question"])
            for q in self.qs:
                w.writerow([q["kind"], q["item"], q["with"], q["sheets"],
                            f"{_c2(q['amount']):.2f}", q["question"]])
        return path


# ---- gap 20: Bill Review --------------------------------------------------

class BillReviewDialog(QDialog):
    """Measuring aids in the bill, and short item names."""

    AID = [("Keep in the bill", ""), ("Leave out of totals", "out")]

    def __init__(self, doc, parent=None, on_change=None):
        super().__init__(parent)
        self.doc = doc
        self.on_change = on_change
        self.setWindowTitle("Bill Review")
        self.resize(980, 600)
        lay = QVBoxLayout(self)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.tabs = QTabWidget()
        a, b, c = QWidget(), QWidget(), QWidget()
        la, lb, lc = QVBoxLayout(a), QVBoxLayout(b), QVBoxLayout(c)
        self.aids = _table(["Takeoff item", "Quantity", "Pages", "Why",
                            "Do"])
        la.addWidget(self.aids)
        self.left = _table(["Left out of totals", "Type", "Unit", ""])
        lb.addWidget(self.left)
        self.short = _table(["Name now", "Fuller description (double-click "
                             "to change)", ""])
        self.short.itemChanged.connect(self._typed)
        lc.addWidget(self.short)
        d = QWidget()
        ld = QVBoxLayout(d)
        self.dupes = _table(["Line", "Amount", "Other line", "Amount",
                             "Why it looks the same", ""])
        ld.addWidget(self.dupes)
        # Dec 30 (HERON's bill review): rates, missing items, a question
        rt, ms, ak = QWidget(), QWidget(), QWidget()
        lrt, lms, lak = QVBoxLayout(rt), QVBoxLayout(ms), QVBoxLayout(ak)
        self.rates_t = _table(["Line", "Check", "What was found"])
        lrt.addWidget(self.rates_t)
        self.miss_note = QLabel("Reads every sheet's words for scope with no "
                                "line, what counted items need, and lines at "
                                "$0. Scope Sweep is where you add or decide "
                                "them.")
        self.miss_note.setWordWrap(True)
        lms.addWidget(self.miss_note)
        bm = QPushButton("Look for Missing Items")
        bm.clicked.connect(lambda: self.find_missing())
        lms.addWidget(bm)
        self.miss_t = _table(["Missing item", "Why", "Sheets"])
        lms.addWidget(self.miss_t)
        row = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setPlaceholderText(
            "Ask about this bill: how much drywall? biggest lines? what's "
            "not priced? division 09?")
        self.question.returnPressed.connect(lambda: self.ask())
        row.addWidget(self.question, 1)
        ba = QPushButton("Ask")
        ba.clicked.connect(lambda: self.ask())
        row.addWidget(ba)
        lak.addLayout(row)
        self.answer = QLabel("Answered from the bill itself; nothing leaves "
                             "the device.")
        self.answer.setWordWrap(True)
        lak.addWidget(self.answer)
        self.answer_t = _table(["Line", "Qty", "Amount", "Share"])
        lak.addWidget(self.answer_t)
        self.tabs.addTab(a, "Measuring aids in the bill")
        self.tabs.addTab(c, "Short item names")
        self.tabs.addTab(d, "Same scope, two names")
        self.tabs.addTab(rt, "Rates to check")
        self.tabs.addTab(ms, "Missing items")
        self.tabs.addTab(ak, "Ask about this bill")
        self.tabs.addTab(b, "Left out")
        lay.addWidget(self.tabs, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bt = bb.addButton("Use All Descriptions", QDialogButtonBox.ActionRole)
        bt.clicked.connect(lambda: self.use_all())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.typed = {}
        self.refresh()

    def refresh(self):
        self.res = billreview.review(self.doc)
        self.rates = billreview.rates(self.doc)
        r = self.res
        self.head.setText(
            f"<b>{len(r['aids'])}</b> takeoff item(s) look like measuring "
            f"aids, <b>{len(r['short'])}</b> name(s) are short, "
            f"<b>{len(r['dupes'])}</b> pair(s) of lines may be the same "
            f"scope under two names, <b>{len(self.rates)}</b> rate(s) are "
            "worth a second look, "
            f"{len(r['left_out'])} item(s) are left out of totals. A "
            "measuring aid left out stays on the sheet; it's only taken out "
            "of quantities, the estimate and exports. These are suggestions: "
            "nothing in the estimate changes until you pick a change.")
        t = self.aids
        t.setRowCount(len(r["aids"]))
        for i, x in enumerate(r["aids"]):
            for c, v in enumerate((x["name"],
                                   f"{_c2(float(x['qty'] or 0)):,.2f} {x['unit']}",
                                   x["pages"], x["why"])):
                t.setItem(i, c, _cell(v))
            t.setCellWidget(i, 4, _combo(
                self.AID, "", lambda v, f=x: self.leave_out(f, v == "out")))
        t = self.left
        t.setRowCount(len(r["left_out"]))
        for i, x in enumerate(r["left_out"]):
            for c, v in enumerate((x["name"], x["type"], x["unit"])):
                t.setItem(i, c, _cell(v))
            b = QPushButton("Put Back")
            b.clicked.connect(lambda _c=False, f=x: self.leave_out(f, False))
            t.setCellWidget(i, 3, b)
        t = self.short
        t.blockSignals(True)
        t.setRowCount(len(r["short"]))
        for i, x in enumerate(r["short"]):
            t.setItem(i, 0, _cell(x["desc"]))
            t.setItem(i, 1, _cell(self.typed.get(x["key"], x["suggest"]),
                                  True))
            b = QPushButton("Use It")
            b.clicked.connect(lambda _c=False, f=x: self.use(f))
            t.setCellWidget(i, 2, b)
        t.blockSignals(False)
        t = self.dupes
        t.setRowCount(len(r["dupes"]))
        for i, x in enumerate(r["dupes"]):
            for c, v in enumerate((x["a"], _money(x["amount_a"]), x["b"],
                                   _money(x["amount_b"]), x["why"])):
                t.setItem(i, c, _cell(v))
            b = QPushButton("Hold the Other Line")
            b.clicked.connect(lambda _c=False, k=x["keys"][1]: self.hold(k))
            t.setCellWidget(i, 5, b)
        t = self.rates_t
        t.setRowCount(len(self.rates))
        for i, x in enumerate(self.rates):
            for c, v in enumerate((x["item"], x["label"], x["why"])):
                t.setItem(i, c, _cell(v))
        return r

    def find_missing(self):
        self.missing = billreview.missing(self.doc)
        t = self.miss_t
        t.setRowCount(len(self.missing))
        for i, x in enumerate(self.missing):
            for c, v in enumerate((x["item"], x["why"], x["where"])):
                t.setItem(i, c, _cell(v))
        self.miss_note.setText(
            f"<b>{len(self.missing)}</b> item(s) may be missing from the "
            "bill. Scope Sweep is where you add or decide them."
            if self.missing else "Nothing missing found on the sheets.")
        return self.missing

    def ask(self, question=None):
        if question is not None:
            self.question.setText(question)
        got = billreview.ask(self.doc, self.question.text())
        self.answer.setText(got["answer"])
        t = self.answer_t
        t.setRowCount(len(got["lines"]))
        for i, x in enumerate(got["lines"]):
            q = f"{x['qty'].normalize():,f}" if x["qty"] else ""
            for c, v in enumerate((x["desc"], f"{q} {x['unit']}".strip(),
                                   _money(x["total"]) if x["total"] else
                                   "not priced",
                                   f"{x['share']}%" if x["total"] else "")):
                t.setItem(i, c, _cell(v))
        self.last_answer = got
        return got

    def hold(self, key):
        try:
            LS.hold(self.doc, key, "Looks like the same scope as another "
                                   "line (Bill Review)")
        except ValueError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        self._changed()
        return key

    def _typed(self, item):
        r = item.row()
        if item.column() == 1 and 0 <= r < len(self.res["short"]):
            self.typed[self.res["short"][r]["key"]] = item.text()

    def _changed(self):
        if self.on_change:
            self.on_change()
        self.refresh()

    def leave_out(self, f, on=True):
        billreview.leave_out(self.doc, f["name"], f["type"], f["unit"], on)
        self._changed()

    def use(self, f):
        billreview.use_description(self.doc, f, self.typed.pop(f["key"],
                                                               None))
        self._changed()

    def use_all(self):
        for f in list(self.res["short"]):
            billreview.use_description(self.doc, f,
                                       self.typed.pop(f["key"], None))
        self._changed()

    def text(self):
        return "\n".join([x["text"] for x in self.res["aids"]] +
                         [x["text"] for x in self.res["dupes"]] +
                         [x["text"] for x in self.rates] +
                         [f"{x['desc']} -> {x['suggest']}"
                          for x in self.res["short"]])


# ---- Dec 30: Labor Hours, each line opening its place on the sheet ------

class LaborHoursDialog(QDialog):
    """Every labor line with its hours and how they were worked out; Show
    on Sheet goes to the markups the hours come from."""

    def __init__(self, doc, parent=None, on_show=None):
        super().__init__(parent)
        self.doc = doc
        self.on_show = on_show
        self.shown = None
        self.setWindowTitle("Labor Hours")
        self.resize(1050, 560)
        lay = QVBoxLayout(self)
        self.head = QLabel("")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.table = _table(["Item", "Part", "Qty", "Hr / unit", "Hours",
                             "Labor $", "How the hours were worked out",
                             "Sheets", ""])
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b = bb.addButton("Export CSV…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.export())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()

    def refresh(self):
        from . import laborhours
        self.rows = laborhours.rows(self.doc)
        hrs = laborhours.total(self.rows)
        on = sum(1 for r in self.rows if r["refs"])
        self.head.setText(
            f"<b>{_c2(hrs):,.2f} labor hour(s)</b> ({hrs / 8:,.1f} crew-days at "
            f"8 h) on {len(self.rows)} line(s); {on} open their place on "
            "the sheet with <b>Show on Sheet</b>. A line with no markup was "
            "typed in the Estimate." if self.rows else
            "No labor hours in this estimate yet: assemblies with labor "
            "parts, or estimate lines with hours per unit, put them here.")
        t = self.table
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for c, v in enumerate((r["item"], r["part"],
                                   f"{_c2(r['qty']):,.2f} {r['unit']}",
                                   f"{r['per_unit']:,.4g}",
                                   f"{_c2(r['hours']):,.2f}",
                                   _money(r["cost"]), r["basis"],
                                   r["sheets"])):
                t.setItem(i, c, _cell(v))
            if r["refs"]:
                b = QPushButton("Show on Sheet")
                b.clicked.connect(lambda _c=False, x=r: self.show_on_sheet(x))
                t.setCellWidget(i, 8, b)
            else:
                t.setItem(i, 8, _cell("typed"))
        return self.rows

    def show_on_sheet(self, row):
        from . import laborhours
        tgt = laborhours.target(row)
        self.shown = tgt
        if tgt is not None and self.on_show:
            self.on_show(tgt)
        return tgt

    def text(self):
        return "\n".join(f"{r['item']} {r['part']}: {r['basis']}"
                         for r in self.rows)

    def export(self, path=None):
        path = path or _save_path(self, "Export Labor Hours",
                                  "Labor Hours.csv")
        if not path:
            return None
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Item", "Part", "Qty", "Unit", "Hr per unit",
                        "Hours", "Labor $", "Crew", "Basis", "Sheets"])
            for r in self.rows:
                w.writerow([r["item"], r["part"], r["qty"], r["unit"],
                            r["per_unit"], r["hours"], r["cost"], r["crew"],
                            r["basis"], r["sheets"]])
        return path


# ---- gap 21: Job Walk Memo to Good / Better / Best ------------------------

class JobWalkDialog(QDialog):
    """Type, paste or dictate what you saw on the job walk; get a Good /
    Better / Best estimate."""

    COLS = ["Item", "Qty", "Unit", "Good (each)", "Better (each)",
            "Best (each)", "Price from", "You said"]

    def __init__(self, doc=None, parent=None, on_change=None, book=None):
        super().__init__(parent)
        self.doc = doc
        self.on_change = on_change
        self.book = book
        self.items = []
        self.setWindowTitle("Job Walk Memo to Good / Better / Best")
        self.resize(1050, 680)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Type or paste the memo, or dictate it with your keyboard's "
            "microphone (iPhone, iPad, Android), Win+H (Windows) or Fn Fn "
            "(Mac). Nothing is sent anywhere."))
        self.memo = QPlainTextEdit()
        self.memo.setPlaceholderText(
            "Replace three windows in the back bedroom. About 400 square "
            "feet of deck. Water heater is 15 years old. Gutters on the "
            "front, 60 feet.")
        self.memo.setMaximumHeight(120)
        lay.addWidget(self.memo)
        row = QHBoxLayout()
        b = QPushButton("Read the Memo")
        b.clicked.connect(lambda: self.read())
        row.addWidget(b)
        self.voice_btn = QPushButton("Add This Job's Voice Notes")
        self.voice_btn.clicked.connect(lambda: self.add_voice())
        self.voice_btn.setEnabled(doc is not None)
        row.addWidget(self.voice_btn)
        row.addStretch()
        lay.addLayout(row)
        self.table = _table(self.COLS)
        self.table.itemChanged.connect(self._edited)
        lay.addWidget(self.table, 1)
        self.total = QLabel("")
        self.total.setWordWrap(True)
        lay.addWidget(self.total)
        f = QFormLayout()
        self.customer = QLineEdit()
        self.site = QLineEdit()
        f.addRow("Customer:", self.customer)
        f.addRow("Site:", self.site)
        self.tier = QComboBox()
        self.tier.addItems(list(jobwalk.TIERS))
        self.tier.setCurrentIndex(1)
        f.addRow("Choice for the estimate:", self.tier)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b = bb.addButton("Make the Quote", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.make_quote())
        b = bb.addButton("Save Quote PDF…", QDialogButtonBox.ActionRole)
        b.clicked.connect(lambda: self.save_pdf())
        self.est_btn = bb.addButton("Add Choice to Estimate",
                                    QDialogButtonBox.ActionRole)
        self.est_btn.clicked.connect(lambda: self.add_to_estimate())
        self.est_btn.setEnabled(doc is not None)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.quote_id = None
        self.fill()

    def _book(self):
        if self.book is None:
            try:
                from ..service import pricebook
                self.book = pricebook.load()
            except Exception:                             # noqa: BLE001
                self.book = {}
        return self.book

    def read(self, text=None):
        if text is not None:
            self.memo.setPlainText(text)
        self.items = jobwalk.price(jobwalk.parse(self.memo.toPlainText()),
                                   self._book())
        self.fill()
        return self.items

    def add_voice(self):
        got = jobwalk.voice_texts(self.doc)
        if not got:
            QMessageBox.information(self, self.windowTitle(),
                                    "This job has no transcribed voice "
                                    "notes yet.")
            return []
        cur = self.memo.toPlainText().strip()
        self.memo.setPlainText((cur + "\n" if cur else "") + "\n".join(got))
        self.read()
        return got

    def fill(self):
        t = self.table
        t.blockSignals(True)
        t.setRowCount(len(self.items))
        for i, it in enumerate(self.items):
            q = f"{it['qty'].normalize():f}" if it["qty"] else "1"
            vals = [(it["name"], False), (q, True), (it["unit"], False)]
            for k in ("good", "better", "best"):
                vals.append(("" if it.get(k) is None else
                             f"{_c2(dmoney.D(it[k])):.2f}", True))
            vals += [(it.get("price_from") or "type the Good price", False),
                     (it["said"], False)]
            for c, (v, e) in enumerate(vals):
                t.setItem(i, c, _cell(v, e))
        t.blockSignals(False)
        tot = jobwalk.totals(self.items)
        miss = jobwalk.unpriced(self.items)
        self.total.setText(
            ("<b>" + " · ".join(f"{k} {_money(v)}" for k, v in tot.items())
             + "</b>" if self.items else "Read a memo to start.") +
            (f" ({len(miss)} item(s) need a Good price.)" if miss else ""))
        return tot

    def _edited(self, item):
        r, c = item.row(), item.column()
        if not (0 <= r < len(self.items)):
            return
        it = self.items[r]
        try:
            if c == 1:
                it["qty"] = dmoney.D(item.text().replace(",", "") or 1)
            elif c == 3:
                jobwalk.set_good(it, item.text().replace("$", "")
                                 .replace(",", "") or 0)
            elif c in (4, 5):
                it[("better", "best")[c - 4]] = dmoney.cents(dmoney.D(
                    item.text().replace("$", "").replace(",", "") or 0))
        except Exception:                                 # noqa: BLE001
            QMessageBox.warning(self, self.windowTitle(),
                                f"Can't read {item.text()!r} as a number.")
        self.fill()

    def make_quote(self):
        from ..service import gbb
        try:
            self.quote_id = jobwalk.make_quote(
                self.items, self.customer.text(), self.site.text(),
                notes=self.memo.toPlainText()[:2000])
        except gbb.QuoteRecordError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        QMessageBox.information(self, self.windowTitle(),
                                "Saved with your service quotes (Service > "
                                "Quotes), ready to send or sign.")
        return self.quote_id

    def save_pdf(self, path=None):
        from ..service import gbb
        if self.quote_id is None and self.make_quote() is None:
            return None
        q = gbb.get(gbb.load(), self.quote_id)
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save Quote PDF", f"{q['number']} options.pdf",
                "PDF (*.pdf)")
            if not path:
                return None
        gbb.save_pdf(q, path)
        return path

    def add_to_estimate(self):
        if self.doc is None:
            return []
        ids = jobwalk.add_to_estimate(self.doc, self.items,
                                      self.tier.currentText())
        if self.on_change:
            self.on_change()
        QMessageBox.information(
            self, self.windowTitle(),
            f"{len(ids)} line(s) added to the estimate, marked as from the "
            "job walk and assumed.")
        return ids

    def text(self):
        return "\n".join(f"{i['name']}: {i['qty']} {i['unit']}"
                         for i in self.items)


# ---- the main window's menu -------------------------------------------------

WINDOWS = {"sources": LineSourcesDialog, "ranges": RangesDialog,
           "sweep": ScopeSweepDialog, "supply": SupplyByDialog,
           "billreview": BillReviewDialog, "jobwalk": JobWalkDialog,
           "labor": LaborHoursDialog}


def show(win, name, modal=True):
    """Open one of the windows for the main window's open drawing."""
    v = getattr(win, "_view", None)
    doc = getattr(v, "doc", None) if v is not None else None
    cls = WINDOWS[name]
    if doc is None and name != "jobwalk":
        QMessageBox.information(win, "Estimate", "Open a drawing first.")
        return None
    kw = {}
    if name in ("sources", "sweep", "billreview", "jobwalk"):
        kw["on_change"] = lambda: getattr(win, "_doc_edited",
                                          lambda: None)()
    if name == "labor":
        # beside the sheet, not in front of it: Show on Sheet goes there
        from ..estlink_ui import show_item
        kw["on_show"] = lambda tgt: show_item(win, tgt)
        modal = False
    dlg = cls(doc, win, **kw)
    if not modal:
        setattr(win, f"_{name}_dlg", dlg)
        dlg.show()
    if modal:
        dlg.exec()
    return dlg
