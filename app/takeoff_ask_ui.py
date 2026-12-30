"""The windows for AI Takeoff's plan-first and ask-while-drawing steps,
the second pass and the measuring rules (gaps 8, 14 and 15, Dec 29
2026). The logic is in takeoff_ask.py, two_pass.py and
measure_rules.py; this file only shows it.

    PlanDialog(parent, steps, held)   what the run found, ticked, before
                                      anything is drawn
    AskPanel(parent)                  one question about a space, inside
                                      the AI Takeoff window
    MeasuringRulesDialog(win)         Takeoff > Measuring Rules
    open_rules(win)
    QueueDialog(parent, rows, cfg)    Run as a Queue: the AI jobs, each
                                      with its ticket and stop rules
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QDoubleSpinBox, QHeaderView, QLabel,
                               QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from . import measure_rules as mr
from . import qcost
from . import takeoff_ask as ta


class PlanDialog(QDialog):
    """The plan before AI Takeoff draws: one row per sheet and kind, all
    ticked; untick what you don't want drawn."""
    COLS = ["Draw", "Sheet", "What", "Found", "Not sure"]

    def __init__(self, parent, steps, held=(), ask=True):
        super().__init__(parent)
        self.steps = steps
        self.setWindowTitle("AI Takeoff - What It Found")
        self.resize(820, 520)
        v = QVBoxLayout(self)
        n = sum(s["n"] for s in steps)
        head = QLabel(
            f"<b>Nothing is drawn yet.</b> AI Takeoff found {n:,} "
            "measurement(s). Untick anything you don't want drawn. Each row "
            "goes on the drawing as its own Undo step, and everything stays "
            "dashed and out of the totals until you accept it.")
        head.setWordWrap(True)
        v.addWidget(head)
        t = self.table = QTableWidget(len(steps), len(self.COLS))
        t.setHorizontalHeaderLabels(self.COLS)
        t.verticalHeader().setVisible(False)
        for i, s in enumerate(steps):
            vals = ["", s["sheet"], s["title"], s["what"],
                    str(s["unsure"] or "")]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 0:
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(Qt.Checked)
                    it.setData(Qt.UserRole, s["key"])
                t.setItem(i, c, it)
        t.resizeColumnsToContents()
        t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        v.addWidget(t, 1)
        txt = ta.held_text(held)
        if txt:
            lab = QLabel(txt + " Your own measurements are never drawn over.")
            lab.setWordWrap(True)
            lab.setObjectName("muted")
            v.addWidget(lab)
        self.ask_box = QCheckBox("Ask me about rooms with no name and "
                                 "rooms it isn't sure of while it draws")
        self.ask_box.setChecked(ask)
        v.addWidget(self.ask_box)
        row = QHBoxLayout()
        for text, on in (("Tick All", True), ("Untick All", False)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, on=on: self.tick_all(on))
            row.addWidget(b)
        row.addStretch()
        bb = QDialogButtonBox()
        self.draw_btn = bb.addButton("Draw the Ticked Items",
                                     QDialogButtonBox.AcceptRole)
        bb.addButton("Draw Nothing", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        v.addLayout(row)

    def tick_all(self, on):
        for i in range(self.table.rowCount()):
            self.table.item(i, 0).setCheckState(Qt.Checked if on else
                                                Qt.Unchecked)

    def chosen(self):
        return {self.table.item(i, 0).data(Qt.UserRole)
                for i in range(self.table.rowCount())
                if self.table.item(i, 0).checkState() == Qt.Checked}


class AskPanel(QWidget):
    """One question about a space AI Takeoff isn't sure of. Its outline is
    already on the drawing (dashed), so it can be reshaped with the usual
    tools before answering."""
    answered = Signal(str, str)        # choice, name

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 4, 0, 4)
        self.text = QLabel()
        self.text.setWordWrap(True)
        v.addWidget(self.text)
        row = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name it (e.g. STORAGE 104)")
        self.name.returnPressed.connect(lambda: self._go("name"))
        row.addWidget(self.name, 1)
        self.buttons = {}
        for key, label, tip in (
                ("name", "Use This Name", "Draw it under the name typed"),
                ("keep", "Keep", "Keep it as drawn, for the Review Queue"),
                ("edit", "Keep, I'll Fix the Outline",
                 "Keep it; drag its corners on the drawing now or later"),
                ("skip", "Skip", "Take it off the drawing (one Undo step)"),
                ("keep_rest", "Add All the Rest",
                 "Keep this and every space not asked about yet"),
                ("skip_rest", "Skip All the Rest",
                 "Skip this and every space not asked about yet")):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, k=key: self._go(k))
            self.buttons[key] = b
            row.addWidget(b)
        v.addLayout(row)
        self.hide()

    def show_question(self, q, i, n):
        size = (f"{q['value']:,.0f} {q['unit']}" if isinstance(
            q.get("value"), (int, float)) else "")
        self.text.setText(
            f"<b>Question {i + 1} of {n}, {q['sheet']}:</b> "
            f"{q['group'] or 'a space'} {size} - {q['why']}"
            + (f" ({qcost.cost_text(q['cost'])} in your estimate)"
               if q.get("cost") else "")
            + ". It is shown on the drawing; reshape it there if it's "
            "wrong, then answer.")
        self.name.setText("" if ta._UNNAMED.match(q["group"] or "")
                          else q["group"])
        self.show()
        self.name.setFocus()

    def _go(self, key):
        self.answered.emit(key, self.name.text().strip())


class MeasuringRulesDialog(QDialog):
    """Every rule AI Takeoff measures by. The ones with a switch can be
    changed here; the change applies to the next run."""

    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle("Measuring Rules")
        self.resize(760, 560)
        v = QVBoxLayout(self)
        head = QLabel(
            "AI Takeoff measures by these rules. Each line it makes says "
            "the rule it used (the Measurement Audit's Measuring rule "
            "column, the Review Queue and the summary). Rules with a "
            "choice can be changed; the change applies to the next run.")
        head.setWordWrap(True)
        v.addWidget(head)
        # the job's measurement standard (gap 31): NRM2, CESMM, POMI
        from . import measure_standards as ms
        view = getattr(win, "_view", None)
        self.std = QComboBox()
        for st in ms.STANDARDS:
            self.std.addItem(st["name"] + (" - partial" if st["partial"]
                                           else ""), st["id"])
        cur = ms.get(view.doc) if view is not None else "none"
        self.std.setCurrentIndex(max(0, ms.ids().index(cur)))
        self.std.setEnabled(view is not None)
        self.std.setToolTip("Saved in this job. Small openings the standard "
                            "leaves in are not taken off your areas.")
        sform = QFormLayout()
        sform.addRow("Measurement standard for this job", self.std)
        v.addLayout(sform)
        self.std_text = QLabel()
        self.std_text.setWordWrap(True)
        self.std_text.setObjectName("std_text")
        v.addWidget(self.std_text)
        self._show_std(cur)
        self.std.currentIndexChanged.connect(self.std_changed)
        form = QFormLayout()
        self.combos = {}
        for r in mr.RULES:
            if r.get("choices"):
                cb = QComboBox()
                for val, words in r["choices"]:
                    cb.addItem(words, val)
                cur = mr.current(r["id"])
                idx = next((i for i, (val, _w) in enumerate(r["choices"])
                            if val == cur), -1)
                if idx < 0:
                    cb.addItem(mr.text(r["id"]), cur)
                    idx = cb.count() - 1
                cb.setCurrentIndex(idx)
                cb.currentIndexChanged.connect(
                    lambda _i, rid=r["id"], c=cb: self.changed(rid, c))
                self.combos[r["id"]] = cb
                form.addRow(r["title"], cb)
            else:
                lab = QLabel(r["fixed"])
                lab.setWordWrap(True)
                form.addRow(r["title"], lab)
        v.addLayout(form)
        self.note = QLabel()
        self.note.setObjectName("muted")
        v.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def changed(self, rid, cb):
        try:
            words = mr.set_choice(rid, cb.currentData())
        except ValueError as e:
            self.note.setText(str(e))
            return
        self.note.setText(f"Saved. Next run: {words}.")
        win = self.parent()
        act = getattr(win, "room_tag_act", None)
        if rid == "room_area" and act is not None:
            act.setChecked(bool(mr.current("room_area")))


    def _show_std(self, std):
        from . import measure_standards as ms
        self.std_text.setText("\n".join(ms.describe(std)[1:]))

    def std_changed(self, _i=None):
        std = self.std.currentData()
        n = set_standard(self.parent(), std)
        self._show_std(std)
        if n is not None:
            from . import measure_standards as ms
            self.note.setText(f"Saved in this job: {ms.name(std)}."
                              + (f" {n} area{'s' if n != 1 else ''} "
                                 "changed." if n else ""))


def set_standard(win, std):
    """Set the job's measurement standard and bring the totals and the
    area labels up to date. Returns how many area labels changed (None
    with no job open)."""
    from . import annotate, measure_standards as ms
    v = getattr(win, "_view", None)
    if v is None or v.doc is None:
        return None
    if ms.get(v.doc) == std:
        return 0
    ms.set(v.doc, std)
    n = 0
    for pno in range(v.doc.page_count):
        try:
            n += annotate.refresh_area_labels(v.doc, pno)
        except Exception:                                # noqa: BLE001
            pass
    try:
        v.history.snapshot()
    except Exception:                                    # noqa: BLE001
        pass
    v.mark_dirty()
    v.update()
    refresh = getattr(win, "_refresh_panels", None)
    if refresh:
        refresh()
    return n


def open_rules(win):
    dlg = MeasuringRulesDialog(win)
    dlg.show()
    win._rules_dlg = dlg
    return dlg


class QueueDialog(QDialog):
    """Run as a Queue (gaps 41, 37): tick the AI jobs, set each one's stop
    rules, and read its ticket - the sheets it takes off, the rules it
    measures by and what checks it. The review job always runs last."""
    COLS = ["Run", "Job", "Sheets", "Stop if no sheets", "Stop if off by %"]

    def __init__(self, parent, rows, cfg):
        from . import ai_queue as aq
        super().__init__(parent)
        self.setWindowTitle("Run AI Takeoff as a Queue")
        self.resize(900, 560)
        self.rows = rows
        self._cfg = {k: dict(v) for k, v in cfg.items()}
        v = QVBoxLayout(self)
        head = QLabel(
            "The jobs run one after another, top to bottom. Each is drawn "
            "as its own step you can check and correct before the next, "
            "and the queue ends with Review Takeoff (the second pass and "
            "the checks). A job stops to ask when the set has no sheets "
            "for it, or when one of its check figures is more than its "
            "limit off.")
        head.setWordWrap(True)
        v.addWidget(head)
        self.table = QTableWidget(len(aq.JOBS), len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)
        self.boxes, self.miss, self.lims = {}, {}, {}
        for i, j in enumerate(aq.JOBS):
            c = self._cfg.get(j["id"]) or aq.default_cfg()[j["id"]]
            t = aq.ticket(j["id"], rows, self._cfg)
            run = QCheckBox()
            run.setChecked(bool(c["on"]))
            run.setEnabled(j["id"] != aq.REVIEW)
            self.table.setCellWidget(i, 0, run)
            self.boxes[j["id"]] = run
            self.table.setItem(i, 1, QTableWidgetItem(j["title"]))
            self.table.setItem(i, 2, QTableWidgetItem(
                ", ".join(t["sheets"][:6]) + (" ..." if len(t["sheets"]) > 6
                                              else "")
                if j["id"] != aq.REVIEW else "everything the queue drew"))
            if j["id"] != aq.REVIEW:
                m = QCheckBox()
                m.setChecked(bool(c["stop_missing"]))
                self.table.setCellWidget(i, 3, m)
                self.miss[j["id"]] = m
                sp = QDoubleSpinBox()
                sp.setRange(1, 100)
                sp.setDecimals(0)
                sp.setSuffix(" %")
                sp.setValue(float(c["limit"]))
                self.table.setCellWidget(i, 4, sp)
                self.lims[j["id"]] = sp
        self.table.currentCellChanged.connect(
            lambda r, *_a: self.show_ticket(r))
        v.addWidget(self.table, 1)
        self.ticket = QLabel()
        self.ticket.setWordWrap(True)
        self.ticket.setObjectName("muted")
        v.addWidget(self.ticket)
        self.show_ticket(0)
        bb = QDialogButtonBox()
        go = bb.addButton("Run the Queue", QDialogButtonBox.AcceptRole)
        go.setObjectName("primary")
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def show_ticket(self, r):
        from . import ai_queue as aq
        if not 0 <= r < len(aq.JOBS):
            return
        jid = aq.JOBS[r]["id"]
        self.ticket.setText(aq.ticket_text(aq.ticket(jid, self.rows,
                                                     self.cfg())))

    def cfg(self):
        from . import ai_queue as aq
        out = aq.default_cfg()
        for jid in out:
            out[jid]["on"] = self.boxes[jid].isChecked() \
                if jid in self.boxes else True
            if jid in self.miss:
                out[jid]["stop_missing"] = self.miss[jid].isChecked()
                out[jid]["limit"] = float(self.lims[jid].value())
        out[aq.REVIEW]["on"] = True
        return out
