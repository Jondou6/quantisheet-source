"""Shared pieces for the service windows. Qt lives here and in the
window modules, not in the record-keeping modules."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout,
                               QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)


class Desk(QDialog):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(980, 700)
        self.root = QVBoxLayout(self)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)

    def finish(self):
        """Message line, then a Close button on the right - every service
        window can be closed with the mouse, not only Esc (Chief, Nov 6)."""
        row = QHBoxLayout()
        row.addWidget(self.msg, 1)
        self.close_button = QPushButton("Close")
        self.close_button.setAutoDefault(False)
        self.close_button.setDefault(False)
        self.close_button.clicked.connect(self.close)
        row.addWidget(self.close_button, 0, Qt.AlignBottom)
        self.root.addLayout(row)

    def buttons(self, *pairs):
        row = QHBoxLayout()
        for label, fn in pairs:
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        self.root.addLayout(row)

    def guard(self, fn):
        try:
            result = fn()
        except ValueError as e:
            self.msg.setText(str(e))
            return None
        except ArithmeticError:
            # decimal.InvalidOperation, Overflow...: never a Python error
            # in a window (Chief's re-test, Nov 7)
            self.msg.setText("A number there is too large to work with - "
                             "check what was typed.")
            return None
        return result


def table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(list(headers))
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    return t


def fill(widget, rows, ids=None):
    widget.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            item = QTableWidgetItem("" if val is None else str(val))
            if c == 0 and ids is not None:
                item.setData(Qt.UserRole, ids[r])
            widget.setItem(r, c, item)
    widget.resizeColumnsToContents()


def selected_id(widget):
    row = widget.currentRow()
    if row < 0:
        return None
    item = widget.item(row, 0)
    return None if item is None else item.data(Qt.UserRole)


def show(win):
    win.show()
    win.raise_()
    win.activateWindow()
    return win


def open_link(url):
    """Open a mailto:, sms: or map link in the computer's own app (on the
    web, the phone's Messages, Mail or Maps: app/webqt.py LINKS)."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    return bool(url) and bool(QDesktopServices.openUrl(QUrl(url)))


def copy_text(text):
    from PySide6.QtWidgets import QApplication
    cb = QApplication.clipboard()
    if cb is not None:
        cb.setText(text)


def on_web():
    import sys
    return sys.platform == "emscripten" or "PySide6" in sys.modules and \
        not hasattr(sys.modules["PySide6"], "__file__")
