"""Redaction colour (Dec 2, Jon: "need an option to use different colors
besides black"). The Redact box asks "Permanently remove everything inside
this box?" with a colour list. It starts from the markup colour picker's
colour when one is picked, else the colour used last; the pick is kept
(setting redact_fill) for the next redaction and for Search & Redact."""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QVBoxLayout)

from . import settings
from .redaction import FILL, fill_color

COLORS = [("Black", (0.0, 0.0, 0.0)), ("White", (1.0, 1.0, 1.0)),
          ("Gray", (0.5, 0.5, 0.5)), ("Red", (0.85, 0.1, 0.1)),
          ("Blue", (0.1, 0.25, 0.75)), ("Green", (0.1, 0.5, 0.2)),
          ("Yellow", (1.0, 0.85, 0.0))]


def _same(a, b):
    return all(abs(x - y) < 0.01 for x, y in zip(a, b))


def choices(picker=None):
    """[(name, colour)]: the markup colour first when it's not in the list."""
    out = list(COLORS)
    if picker is not None:
        c = fill_color(picker)
        if not any(_same(c, v) for _n, v in out):
            out.insert(0, ("Markup colour", c))
    return out


def start(picker=None):
    """The colour the box starts on."""
    if picker is not None:
        return fill_color(picker)
    return fill_color(None)


class RedactDialog(QDialog):
    def __init__(self, parent=None, picker=None):
        super().__init__(parent)
        self.setWindowTitle("Redact")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Permanently remove everything inside this "
                             "box?\n(Undo works until you save.)"))
        form = QFormLayout()
        self.color = QComboBox()
        first = start(picker)
        for i, (name, c) in enumerate(choices(picker)):
            self.color.addItem(name, c)
            if _same(c, first):
                self.color.setCurrentIndex(i)
        form.addRow("Box colour", self.color)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Redact")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def fill(self):
        return tuple(self.color.currentData() or FILL)


def ask_redact(parent=None, picker=None):
    """The colour to redact with, or None (Cancel). The pick is kept."""
    d = RedactDialog(parent, picker)
    if not d.exec():
        return None
    c = d.fill()
    settings.set("redact_fill", list(c))
    return c
