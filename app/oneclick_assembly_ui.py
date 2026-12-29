"""Price With an Assembly (Dec 28): the one-click assembly window on the
desktop. Right-click a measurement on the sheet (or an item in the
Takeoff panel) > Price With an Assembly... The logic is
oneclick_assembly.py.

One window, opened only when asked: the assembly picker (only the ones
that fit the measurement: area, length or count), its waste, the priced
material and labor lines, the location factor, and Apply. Nothing changes
until Apply; Apply is one undo step.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QHeaderView, QLabel, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import annotate, oneclick_assembly as oc
from .dmoney import c2

RED = "#c8102e"
COLS = ("Line", "Qty", "Unit", "Material", "Labor", "Total")


class AssemblyDialog(QDialog):
    def __init__(self, doc, refs, mtype, group, parent=None):
        super().__init__(parent)
        self.doc, self.refs, self.mtype = doc, list(refs), mtype
        self.setWindowTitle("Price With an Assembly")
        self.resize(640, 460)
        lay = QVBoxLayout(self)
        n = len(self.refs)
        head = QLabel(f"<b>{group or mtype.title()}</b> - {n} "
                      f"measurement{'s' * (n != 1)} ({mtype})")
        lay.addWidget(head)
        form = QFormLayout()
        self.pick = QComboBox()
        for a in oc.choices(doc, mtype):
            self.pick.addItem(a["name"], a["name"])
        first = oc.best(doc, mtype, group)
        if first:
            self.pick.setCurrentIndex(max(0, self.pick.findData(first)))
        form.addRow("Assembly:", self.pick)
        self.waste = QDoubleSpinBox()
        self.waste.setRange(0, 100)
        self.waste.setSuffix(" %")
        self.waste.setDecimals(1)
        form.addRow("Waste:", self.waste)
        lay.addLayout(form)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        lay.addWidget(self.table, 1)
        self.total = QLabel()
        self.total.setStyleSheet(f"color:{RED}; font-weight:600")
        lay.addWidget(self.total)
        self.note = QLabel()
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.apply_btn = bb.addButton("Apply to the Estimate",
                                      QDialogButtonBox.AcceptRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.p = None
        self.pick.currentIndexChanged.connect(self._picked)
        self.waste.valueChanged.connect(self.refresh)
        self._picked()

    def name(self):
        return self.pick.currentData()

    def _assembly(self):
        return oc._all(self.doc).get(self.name()) or {}

    def _picked(self):
        props = self._assembly().get("props") or {}
        has = "Waste" in props
        self.waste.blockSignals(True)
        self.waste.setEnabled(has)
        self.waste.setValue(float(props.get("Waste") or 0) if has else 0)
        self.waste.blockSignals(False)
        self.refresh()

    def props(self):
        if not self.waste.isEnabled():
            return None
        old = (self._assembly().get("props") or {}).get("Waste")
        v = self.waste.value()
        return None if old is not None and float(old) == v else {"Waste": v}

    def refresh(self):
        if not self.name():
            self.apply_btn.setEnabled(False)
            self.note.setText(f"No assembly is measured by {self.mtype}.")
            return
        self.p = p = oc.preview(self.doc, self.refs, self.name(),
                                self.props())
        self.table.setRowCount(len(p["lines"]))
        for i, q in enumerate(p["lines"]):
            vals = (q["name"], f"{c2(q['qty']):,.2f}".rstrip("0").rstrip("."),
                    q["unit"], f"${c2(q['material']):,.2f}",
                    f"${c2(q['labor_cost']):,.2f}", f"${c2(q['total']):,.2f}")
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i, c, it)
        self.total.setText(
            f"Total ${c2(p['total']):,.2f}  (material ${c2(p['material']):,.2f}, "
            f"labor ${c2(p['labor_cost']):,.2f}, {p['labor_hours']:,.1f} hr)")
        bits = [f"Priced from {p['costbook']}."]
        if p["location"]:
            bits.append(p["location"] + ".")
        if p["framing"]:
            bits.append(p["framing"])
        if p["zero"]:
            bits.append("No price yet: " + ", ".join(p["zero"]) +
                        " - enter yours in Assemblies.")
        if p["pending"]:
            bits.append(f"{p['pending']} measurement(s) still in Check "
                        "Takeoff are priced once accepted (Ctrl+Alt+K).")
        bits += p["errors"][:3]
        self.note.setText(" ".join(bits))
        self.apply_btn.setEnabled(bool(p["lines"]))


def _apply(view, refs, dlg):
    name = dlg.name()
    oc.keep_props(view.doc, name, dlg.props())
    n = view.apply_marks(oc.marks(refs, name))
    win = view.window()
    try:
        win.statusBar().showMessage(oc.summary(dlg.p), 8000)
    except Exception:                                     # noqa: BLE001
        pass
    return n


def open_for_selection(view):
    """From the sheet: the selected measurement(s)."""
    refs, mtype, group = [], None, ""
    for r in view.selected_refs():
        for a in annotate.find_annots(view.pg, r):
            subj = (a.info or {}).get("subject", "")
            if not subj.startswith(annotate.TAKEOFF + ":"):
                continue
            parts = (subj.split(":", 5) + [""] * 6)
            t = parts[1]
            if mtype is None:
                mtype, group = t, parts[4].split(":")[0]
            if t == mtype:
                refs.append((view.page, r))
            break
    if not refs:
        return 0
    dlg = AssemblyDialog(view.doc, refs, mtype, group, view)
    if dlg.exec() != QDialog.Accepted:
        return 0
    return _apply(view, refs, dlg)


def open_for_item(tree, name, mtype):
    """From the Takeoff panel: every measurement of an item. The item
    itself is renamed to the assembly, so the panel and the Estimate show
    one priced line, not the old name with nothing under it."""
    from . import takeoff_items
    doc = tree.doc
    refs = [(it["page"], it["ref"]) for it in annotate.takeoff_items(doc)
            if it["group"] == name and it["type"] == mtype]
    if not refs:
        return 0
    dlg = AssemblyDialog(doc, refs, mtype, name, tree)
    if dlg.exec() != QDialog.Accepted:
        return 0
    new = dlg.name()
    oc.keep_props(doc, new, dlg.props())
    marks = takeoff_items.rename(doc, name, mtype, new) or \
        oc.marks(refs, new)
    n = tree._apply(marks)
    try:
        tree.window().statusBar().showMessage(oc.summary(dlg.p), 8000)
    except Exception:                                     # noqa: BLE001
        pass
    return n


def is_takeoff(view):
    return any((a.info or {}).get("subject", "").startswith(
        annotate.TAKEOFF + ":")
        for r in view.selected_refs()
        for a in annotate.find_annots(view.pg, r))
