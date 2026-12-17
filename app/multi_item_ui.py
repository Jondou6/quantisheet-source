"""Takeoff > Multi-Item Takeoff... (multi_item.py): pick the items one
traced shape is taken off as, then draw."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QVBoxLayout)

from . import multi_item

WORD = {"area": "area", "length": "length", "volume": "volume"}


class MultiItemDialog(QDialog):
    def __init__(self, parent=None, chest=None, last=None):
        super().__init__(parent)
        self.setWindowTitle("Multi-Item Takeoff")
        self.resize(460, 560)
        v = QVBoxLayout(self)
        intro = QLabel(
            "Trace once, take off several items: a room's outline as "
            "Carpet and Ceiling (areas) and Base (its perimeter, a length). "
            "Each item gets its own measurement, name and colour.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        f = QFormLayout()
        self.draw = QComboBox()
        self.draw.addItem("An area (closed outline)", "area")
        self.draw.addItem("A length (a run)", "length")
        f.addRow("Draw", self.draw)
        v.addLayout(f)
        v.addWidget(QLabel("Tool Chest items:"))
        self.list = QListWidget()
        last = last or {}
        for group, tool, kind in multi_item.chest_items(chest):
            it = QListWidgetItem(f"{tool['name']}  ({WORD[kind]}, {group})")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if tool["name"] in
                             last.get("tools", ()) else Qt.Unchecked)
            it.setData(Qt.UserRole, tool)
            self.list.addItem(it)
        v.addWidget(self.list, 1)
        v.addWidget(QLabel("Other items, one per line (Carpet; Base: length;"
                           " Slab: volume):"))
        self.typed = QPlainTextEdit(last.get("typed", ""))
        self.typed.setMaximumHeight(90)
        v.addWidget(self.typed)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: gray;")
        v.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Draw")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.draw.currentIndexChanged.connect(self._hint)
        self._hint()
        self.styles = []

    def _hint(self, *_):
        self.note.setText(
            "Draw the outline and double-click to finish." if
            self.draw.currentData() == "area" else
            "Click along the run and double-click to finish. Only length "
            "items take part: an area or volume needs an outline.")

    def picked(self):
        """(styles, tool names, typed text) or ValueError."""
        drawn = self.draw.currentData()
        styles, names = [], []
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.checkState() == Qt.Checked:
                tool = it.data(Qt.UserRole)
                styles.append(multi_item.style_for_tool(tool))
                names.append(tool["name"])
        for name, kind in multi_item.parse_typed(self.typed.toPlainText(),
                                                 drawn):
            styles.append(multi_item.style_for_name(name, kind))
        take, _skipped = multi_item.plan(drawn, styles)
        if len(take) < 2:
            raise ValueError("Pick at least two items (a length drawing "
                             "takes only length items).")
        return styles, names, self.typed.toPlainText()

    def _ok(self):
        try:
            self.styles, self.names, self.text = self.picked()
        except ValueError as e:
            QMessageBox.information(self, "Multi-Item Takeoff", str(e))
            return
        self.accept()
