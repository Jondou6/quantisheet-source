"""Document > Field Calculations (Dec 11, the Acrobat gaps): give a form's
text fields a number format and a calculation, the way Acrobat's field
properties do (Format and Calculate tabs). The scripts are written by
formcalc.setup; this window only asks."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QRadioButton, QSpinBox, QVBoxLayout)

from . import formcalc


class FieldCalcDialog(QDialog):
    """apply(payload) is called with {"name", "calc", "fmt"} for each
    field the person changes (main_window puts it through the op
    pipeline, so it is one Undo step and goes to live collaboration)."""

    def __init__(self, doc, apply, parent=None, start=None):
        super().__init__(parent)
        self.doc, self._apply = doc, apply
        self.setWindowTitle("Field Calculations")
        self.resize(720, 460)
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Text fields</b>"))
        self.fields = QListWidget()
        left.addWidget(self.fields, 1)
        lay.addLayout(left, 2)

        right = QVBoxLayout()
        fbox = QGroupBox("Format")
        ff = QFormLayout(fbox)
        self.kind = QComboBox()
        for k, label in formcalc.FORMATS.items():
            self.kind.addItem(label, k)
        self.decimals = QSpinBox()
        self.decimals.setRange(0, 6)
        self.decimals.setValue(2)
        self.symbol = QLineEdit("$")
        self.symbol.setMaxLength(4)
        ff.addRow("Shown as", self.kind)
        ff.addRow("Decimal places", self.decimals)
        ff.addRow("Currency sign", self.symbol)
        right.addWidget(fbox)

        cbox = QGroupBox("Calculate")
        cl = QVBoxLayout(cbox)
        self.mode = QButtonGroup(self)
        self.r_none = QRadioButton("Not calculated (typed in)")
        self.r_simple = QRadioButton("Value is the")
        self.r_sfn = QRadioButton("Simplified field notation:")
        self.r_custom = QRadioButton("Its own script (kept as it is)")
        for i, r in enumerate((self.r_none, self.r_simple, self.r_sfn,
                               self.r_custom)):
            self.mode.addButton(r, i)
        cl.addWidget(self.r_none)
        row = QHBoxLayout()
        row.addWidget(self.r_simple)
        self.op = QComboBox()
        for k, label in formcalc.OPS.items():
            self.op.addItem(label.split(" ")[0].lower(), k)
        row.addWidget(self.op)
        row.addWidget(QLabel("of the fields ticked:"))
        row.addStretch(1)
        cl.addLayout(row)
        self.pick = QListWidget()
        self.pick.setMaximumHeight(130)
        cl.addWidget(self.pick)
        cl.addWidget(self.r_sfn)
        self.expr = QLineEdit()
        self.expr.setPlaceholderText("Labor + Material + Equipment * 1.1")
        cl.addWidget(self.expr)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        cl.addWidget(self.note)
        cl.addWidget(self.r_custom)
        right.addWidget(cbox, 1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        right.addWidget(self.msg)
        bb = QDialogButtonBox()
        self.apply_btn = bb.addButton("Apply",
                                      QDialogButtonBox.ApplyRole)
        bb.addButton(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        self.apply_btn.clicked.connect(self.apply)
        right.addWidget(bb)
        lay.addLayout(right, 3)

        self.expr.textChanged.connect(self._check)
        self.expr.textEdited.connect(lambda _t: self.r_sfn.setChecked(True))
        self.pick.itemChanged.connect(
            lambda _i: self.r_simple.setChecked(True))
        self.fields.currentTextChanged.connect(self._load)
        self.reload(start)

    # ---- the list -------------------------------------------------------------
    def reload(self, select=None):
        cur = select or (self.fields.currentItem().data(Qt.UserRole)
                         if self.fields.currentItem() else None)
        self.fields.blockSignals(True)
        self.fields.clear()
        self.names = formcalc.text_fields(self.doc)
        for n in self.names:
            d = formcalc.describe(self.doc, n) or {}
            mark = "  =" if d.get("calc") else ""
            it = QListWidgetItem(n + mark)
            it.setData(Qt.UserRole, n)
            self.fields.addItem(it)
        self.fields.blockSignals(False)
        if not self.names:
            self.msg.setText("This PDF has no text fields. Add them with "
                             "Document > Forms > Add Text Field, or "
                             "Prepare Form.")
            self.apply_btn.setEnabled(False)
            return
        row = self.names.index(cur) if cur in self.names else 0
        self.fields.setCurrentRow(row)
        self._load()

    def name(self):
        it = self.fields.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _load(self, *_a):
        name = self.name()
        if not name:
            return
        d = formcalc.describe(self.doc, name) or {}
        f = d.get("format") or {"kind": "none"}
        k = f["kind"] if f["kind"] in formcalc.FORMATS else "none"
        self.kind.setCurrentIndex(self.kind.findData(k))
        self.decimals.setValue(int(f.get("decimals", 2)))
        self.symbol.setText(f.get("symbol") or "$")
        c = d.get("calc")
        self.pick.blockSignals(True)
        self.pick.clear()
        ticked = set(c.get("fields") or []) if c else set()
        for n in self.names:
            if n == name:
                continue
            it = QListWidgetItem(n)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if n in ticked else Qt.Unchecked)
            self.pick.addItem(it)
        self.pick.blockSignals(False)
        self.expr.blockSignals(True)
        self.expr.setText(c.get("expr", "") if c and c["op"] == "SFN" else "")
        self.expr.blockSignals(False)
        self.r_custom.setVisible(bool(c and c["op"] == "CUSTOM"))
        if not c:
            self.r_none.setChecked(True)
        elif c["op"] in formcalc.OPS:
            self.r_simple.setChecked(True)
            self.op.setCurrentIndex(self.op.findData(c["op"]))
        elif c["op"] == "SFN":
            self.r_sfn.setChecked(True)
        else:
            self.r_custom.setChecked(True)
        self.msg.setText("")
        self._check()

    def _check(self, *_a):
        t = self.expr.text().strip()
        if not t:
            self.note.setText("Use field names, numbers, + - * / and "
                              "brackets. A name with spaces can be typed "
                              "as it is.")
            return True
        try:
            toks = formcalc.sfn_tokens(t, self.names)
        except ValueError as e:
            self.note.setText(f"<span style='color:#c0392b'>{e}</span>")
            return False
        used = sorted({v for k, v in toks if k == "field"})
        self.note.setText("Uses: " + ", ".join(used) if used else
                          "A number on its own.")
        return True

    # ---- apply ------------------------------------------------------------
    def payload(self):
        name = self.name()
        fmt = {"kind": self.kind.currentData(),
               "decimals": self.decimals.value(),
               "symbol": self.symbol.text() or "$"}
        mode = self.mode.checkedId()
        if mode == 0:
            calc = {"op": "NONE"}
        elif mode == 1:
            calc = {"op": self.op.currentData(),
                    "fields": [self.pick.item(i).text()
                               for i in range(self.pick.count())
                               if self.pick.item(i).checkState() ==
                               Qt.Checked]}
        elif mode == 2:
            calc = {"op": "SFN", "expr": self.expr.text().strip()}
        else:
            calc = None                       # its own script stays
        return {"name": name, "calc": calc, "fmt": fmt}

    def apply(self):
        p = self.payload()
        if not p["name"]:
            return False
        # check here first, so the message is shown (the op is quiet)
        try:
            self._dry_run(p)
        except ValueError as e:
            self.msg.setText(f"<span style='color:#c0392b'>{e}</span>")
            return False
        ok = self._apply(p)
        self.msg.setText(f"{p['name']}: saved. The form works it out as "
                         "you fill it in." if ok else
                         "Nothing was changed.")
        self.reload(p["name"])
        return bool(ok)

    def _dry_run(self, p):
        calc = p.get("calc")
        if not calc or calc["op"] == "NONE":
            return
        if calc["op"] == "SFN":
            toks = formcalc.sfn_tokens(calc["expr"], self.names)
            if any(k == "field" and v == p["name"] for k, v in toks):
                raise ValueError("A field can't use its own value.")
        elif not calc.get("fields"):
            raise ValueError("Tick the fields to work it out from.")
