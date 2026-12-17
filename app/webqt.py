"""A headless stand-in for the few Qt widgets the desktop's form dialogs use,
so that QuantiSheet on the web (Pyodide, no Qt) runs those dialogs' own
code - the calculators first (web stage W5) - and gets the same numbers
and the same wording as the desktop.

install() puts it in sys.modules as PySide6 only where the real PySide6
isn't there (the browser). Nothing here draws: a widget keeps its value,
its options and whether it's shown, and signals fire as Qt fires them
(setValue on a change only, the first addItem selects item 0). form()
walks a widget's layouts into rows the web page draws, and set() changes
one widget the way a person typing or picking would.

The host app never imports this on a PC (it has the real Qt)."""
import os
import sys
import types
import itertools

_ids = itertools.count(1)


class Signal:
    def __init__(self):
        self._slots = []

    def connect(self, fn):
        self._slots.append(fn)

    def disconnect(self, fn=None):
        self._slots = [] if fn is None else [s for s in self._slots
                                             if s is not fn]

    def emit(self, *args):
        if getattr(self, "_blocked", False):
            return
        for fn in list(self._slots):
            try:
                fn(*args)
            except TypeError:
                # a slot taking fewer arguments (Qt drops the extras)
                fn(*args[:max(0, len(args) - 1)]) if args else fn()


class _Zeros(type):
    """Class constants a dialog only passes along (QMessageBox.Yes...)."""

    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return 0


_SIGNAL_ENDS = ("Changed", "Clicked", "Pressed", "Released", "Activated",
                "Triggered", "Finished", "Edited", "Entered", "Moved",
                "Toggled", "Selected", "Requested", "Expanded", "Collapsed",
                "Accepted", "Rejected", "Highlighted", "Canceled", "Hovered")

_NOOPS = {"resize", "move", "adjustSize", "raise_", "activateWindow",
          "repaint", "updateGeometry", "ensurePolished"}


class _Obj(metaclass=_Zeros):
    def __init__(self, *a, **k):
        self._qid = next(_ids)
        self._visible = True
        self._enabled = True
        self._tip = ""
        self._parent = None

    def __getattr__(self, name):
        # setObjectName, setStyleSheet, resize, setMinimumHeight... -
        # appearance only: accepted and ignored
        if name.startswith("_"):
            raise AttributeError(name)
        if (name.startswith(("set", "add", "insert")) and name != "setParent"
                or name in _NOOPS):
            return lambda *a, **k: None
        if name.endswith(_SIGNAL_ENDS) or name in ("clicked", "toggled",
                                                   "timeout", "triggered"):
            sig = Signal()                # made on first use, then kept
            self.__dict__[name] = sig
            return sig
        if name in ("font", "palette", "fontMetrics", "style", "viewport",
                    "sizePolicy", "selectionModel", "model", "window"):
            return lambda *a, **k: _Inert()
        if name.startswith(("sort", "resize", "scroll", "select", "clear",
                            "update", "repaint", "close", "show", "hide",
                            "raise", "lower", "adjust")):
            return lambda *a, **k: None
        raise AttributeError(name)

    def setVisible(self, v):
        self._visible = bool(v)

    def hide(self):
        self._visible = False

    def show(self):
        self._visible = True

    def isVisible(self):
        return self._visible

    def isVisibleTo(self, _other=None):
        return self._visible

    def setEnabled(self, v):
        self._enabled = bool(v)

    def isEnabled(self):
        return self._enabled

    def setToolTip(self, t):
        self._tip = str(t)

    def toolTip(self):
        return self._tip

    def parent(self):
        return self._parent

    def blockSignals(self, b):
        """Qt's: while blocked, this widget's signals don't fire."""
        was = getattr(self, "_signals_blocked", False)
        self._signals_blocked = bool(b)
        for v in list(self.__dict__.values()):
            if isinstance(v, Signal):
                v._blocked = bool(b)
        return was

    def signalsBlocked(self):
        return getattr(self, "_signals_blocked", False)


class QWidget(_Obj):
    def __init__(self, parent=None, *a, **k):
        super().__init__()
        self._layout = None
        self._parent = parent if isinstance(parent, _Obj) else None

    def setLayout(self, lay):
        self._layout = lay

    def setWindowTitle(self, t):
        self._title_ = str(t)

    def windowTitle(self):
        return getattr(self, "_title_", "")

    def layout(self):
        return self._layout


class QDialog(QWidget):
    Accepted, Rejected = 1, 0

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent)
        self.accepted = Signal()
        self.rejected = Signal()

    def accept(self):
        self._done = "accepted"
        self.accepted.emit()

    def reject(self):
        self._done = "rejected"
        self.rejected.emit()

    def done(self, r):
        self.accept() if r else self.reject()

    def exec(self):
        """A dialog that opens another and waits for it (the Assemblies
        panel's editor and library): the first time, the action stops with
        NeedDialog and the page shows this dialog; when the person closes
        it, the same action runs again and this exec - on the new copy the
        action makes - takes over the person's dialog (its fields, as they
        left them) and returns their answer."""
        if ANSWERS and isinstance(ANSWERS[0], dict) and "dialog" in ANSWERS[0]:
            stored, result = DIALOG_RESULTS.pop(ANSWERS.pop(0)["dialog"])
            if type(stored) is type(self):
                self.__dict__ = stored.__dict__
            return result
        raise NeedDialog(self)

    exec_ = exec

    def open(self):
        return self.exec()

    def result(self):
        return 1 if getattr(self, "_done", "") == "accepted" else 0


class QLabel(QWidget):
    def __init__(self, text="", parent=None, *a, **k):
        super().__init__(parent)
        self._text = str(text)

    def setText(self, t):
        self._text = str(t)

    def text(self):
        return self._text


class QPushButton(QWidget):
    def __init__(self, text="", parent=None, *a, **k):
        super().__init__(parent)
        self._text = str(text)
        self.clicked = Signal()

    def setText(self, t):
        self._text = str(t)

    def text(self):
        return self._text

    def click(self):
        self.clicked.emit(False)


class QLineEdit(QWidget):
    def __init__(self, text="", parent=None, *a, **k):
        super().__init__(parent)
        self._text = str(text) if not isinstance(text, _Obj) else ""
        self._ph = ""
        self.textChanged = Signal()
        self.editingFinished = Signal()

    def setText(self, t):
        t = str(t)
        if t != self._text:
            self._text = t
            self.textChanged.emit(t)

    def text(self):
        return self._text

    def setPlaceholderText(self, t):
        self._ph = str(t)


class QPlainTextEdit(QLineEdit):
    def toPlainText(self):
        return self._text

    def setPlainText(self, t):
        self.setText(t)


class QCheckBox(QWidget):
    def __init__(self, text="", parent=None, *a, **k):
        super().__init__(parent)
        self._text = str(text)
        self._on = False
        self.toggled = Signal()
        self.stateChanged = Signal()

    def setChecked(self, v):
        v = bool(v)
        if v != self._on:
            self._on = v
            self.toggled.emit(v)
            self.stateChanged.emit(2 if v else 0)

    def isChecked(self):
        return self._on

    def text(self):
        return self._text


class QComboBox(QWidget):
    def __init__(self, parent=None, *a, **k):
        super().__init__(parent)
        self._items = []          # [text, data]
        self._cur = -1
        self.currentIndexChanged = Signal()
        self.currentTextChanged = Signal()
        self.activated = Signal()

    def _select(self, i):
        if i != self._cur:
            self._cur = i
            if getattr(self, "_edit", None) is not None and i >= 0:
                self._edit.setText(self._items[i][0])
            self.currentIndexChanged.emit(i)
            self.currentTextChanged.emit(self.currentText())

    def addItem(self, text, data=None):
        self._items.append([str(text), data])
        if self._cur < 0:
            self._select(0)

    def addItems(self, texts):
        for t in texts:
            self.addItem(t)

    def insertItem(self, i, text, data=None):
        self._items.insert(i, [str(text), data])
        if self._cur < 0:
            self._select(0)
        elif i <= self._cur:
            self._cur += 1

    def clear(self):
        self._items = []
        self._select(-1)

    def count(self):
        return len(self._items)

    def currentIndex(self):
        return self._cur

    def setCurrentIndex(self, i):
        i = int(i)
        if -1 <= i < len(self._items):
            self._select(i)

    def currentText(self):
        if getattr(self, "_editable", False) and getattr(self, "_edit", None) is not None:
            return self._edit.text()
        return self._items[self._cur][0] if self._cur >= 0 else ""

    def setEditable(self, v):
        self._editable = bool(v)
        if self._editable and getattr(self, "_edit", None) is None:
            self._edit = QLineEdit(self._items[self._cur][0] if self._cur >= 0 else "")
            self._edit.textChanged.connect(lambda t: (
                self.editTextChanged.emit(t), self.currentTextChanged.emit(t)))

    def isEditable(self):
        return getattr(self, "_editable", False)

    def lineEdit(self):
        if getattr(self, "_edit", None) is None:
            self.setEditable(True)
        return self._edit

    def setEditText(self, t):
        self.lineEdit().setText(t)

    def setCurrentText(self, t):
        i = self.findText(t)
        if i >= 0:
            self._select(i)

    def currentData(self, *_):
        return self._items[self._cur][1] if self._cur >= 0 else None

    def itemText(self, i):
        return self._items[i][0]

    def itemData(self, i, *_):
        return self._items[i][1]

    def findData(self, d, *_):
        for i, (_t, v) in enumerate(self._items):
            if v == d:
                return i
        return -1

    def findText(self, t, *_):
        for i, (v, _d) in enumerate(self._items):
            if v == t:
                return i
        return -1


class QDoubleSpinBox(QWidget):
    _int = False

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent)
        self._min, self._max = 0.0, 99.99
        self._dec = 2
        self._val = 0.0
        self._suffix = self._prefix = ""
        self._step = 1.0
        self.valueChanged = Signal()
        self.editingFinished = Signal()

    def _fix(self, v):
        v = min(max(float(v), self._min), self._max)
        return int(round(v)) if self._int else round(v, self._dec)

    def setRange(self, lo, hi):
        self._min, self._max = float(lo), float(hi)
        self._set(self._val)

    def setMinimum(self, lo):
        self.setRange(lo, max(self._max, lo))

    def setMaximum(self, hi):
        self.setRange(min(self._min, hi), hi)

    def minimum(self):
        return int(self._min) if self._int else self._min

    def maximum(self):
        return int(self._max) if self._int else self._max

    def setDecimals(self, d):
        self._dec = int(d)
        self._set(self._val)

    def decimals(self):
        return 0 if self._int else self._dec

    def setSingleStep(self, s):
        self._step = float(s)

    def setSuffix(self, s):
        self._suffix = str(s)

    def suffix(self):
        return self._suffix

    def setPrefix(self, s):
        self._prefix = str(s)

    def _set(self, v):
        v = self._fix(v)
        if v != self._val:
            self._val = v
            self.valueChanged.emit(v)

    def setValue(self, v):
        self._set(v)

    def value(self):
        return self._val


class QSpinBox(QDoubleSpinBox):
    _int = True

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent)
        self._min, self._max = 0.0, 99.0
        self._val = 0


class _Layout(_Obj):
    def __init__(self, parent=None, *a, **k):
        super().__init__()
        self._items = []          # widgets, layouts or ("stretch",)
        if isinstance(parent, QWidget):
            parent.setLayout(self)

    def addWidget(self, w, *a, **k):
        self._items.append(w)

    def insertWidget(self, i, w, *a, **k):
        self._items.insert(i, w)

    def addLayout(self, lay, *a, **k):
        self._items.append(lay)

    def addStretch(self, *a, **k):
        pass

    def addSpacing(self, *a, **k):
        pass

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return _LayoutItem(self._items[i]) if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        if 0 <= i < len(self._items):
            return _LayoutItem(self._items.pop(i))
        return None

    def removeWidget(self, w):
        if w in self._items:
            self._items.remove(w)


class _LayoutItem:
    def __init__(self, it):
        self._it = it

    def widget(self):
        return self._it if isinstance(self._it, QWidget) else None

    def layout(self):
        return self._it if isinstance(self._it, _Layout) else None


class QVBoxLayout(_Layout):
    pass


class QHBoxLayout(_Layout):
    pass


class QGridLayout(_Layout):
    def addWidget(self, w, *a, **k):
        self._items.append(w)


class QFormLayout(_Layout):
    def __init__(self, parent=None, *a, **k):
        super().__init__(parent)
        self._rows = []           # [label or None, field]

    def addRow(self, a, b=None):
        if b is None:
            self._rows.append([None, a])
        else:
            lab = QLabel(a) if isinstance(a, str) else a
            self._rows.append([lab, b])

    def insertRow(self, i, a, b=None):
        self.addRow(a, b)
        self._rows.insert(i, self._rows.pop())

    def rowCount(self):
        return len(self._rows)

    def removeRow(self, i):
        del self._rows[i]

    def labelForField(self, field):
        for lab, f in self._rows:
            if f is field:
                return lab
        return None


class QScrollArea(QWidget):
    def setWidget(self, w):
        self._w = w

    def widget(self):
        return getattr(self, "_w", None)


class QTabWidget(QWidget):
    def __init__(self, parent=None, *a, **k):
        super().__init__(parent)
        self._tabs = []
        self._cur = -1
        self.currentChanged = Signal()

    def addTab(self, w, name):
        self._tabs.append((w, name))
        if self._cur < 0:
            self._cur = 0
            self.currentChanged.emit(0)
        return len(self._tabs) - 1

    def count(self):
        return len(self._tabs)

    def widget(self, i):
        return self._tabs[i][0]

    def tabText(self, i):
        return self._tabs[i][1]

    def currentIndex(self):
        return self._cur

    def setCurrentIndex(self, i):
        if i != self._cur and 0 <= i < len(self._tabs):
            self._cur = i
            self.currentChanged.emit(i)

    def currentWidget(self):
        return self._tabs[self._cur][0] if self._cur >= 0 else None


class QDialogButtonBox(QWidget):
    Ok, Cancel, Close, Save = 1, 2, 4, 8
    ActionRole, AcceptRole, RejectRole = 0, 1, 2

    _STD = ((1, "OK", "accepted"), (8, "Save", "accepted"),
            (2, "Cancel", "rejected"), (4, "Close", "rejected"))

    def __init__(self, flags=0, *a, **k):
        super().__init__()
        self.accepted = Signal()
        self.rejected = Signal()
        self._buttons = []
        self._std = {}
        flags = flags if isinstance(flags, int) else 0
        for bit, text, sig in self._STD:
            if flags & bit:
                b = QPushButton(text)
                b.clicked.connect(lambda _c=False, s=sig: getattr(self, s).emit())
                self._std[bit] = b
                self._buttons.append(b)

    def addButton(self, text, role=None):
        if isinstance(text, int):         # a standard button added later
            bit = text
            name, sig = next(((t, g) for b_, t, g in self._STD if b_ == bit),
                             ("OK", "accepted"))
            b = QPushButton(name)
            b.clicked.connect(lambda _c=False, s=sig: getattr(self, s).emit())
            self._std[bit] = b
        else:
            b = QPushButton(text)
            if role == self.AcceptRole:
                b.clicked.connect(lambda _c=False: self.accepted.emit())
            elif role == self.RejectRole:
                b.clicked.connect(lambda _c=False: self.rejected.emit())
        self._buttons.append(b)
        return b

    def button(self, bit):
        return self._std.get(bit)

    def buttons(self):
        return list(self._buttons)


class _Clipboard:
    def __init__(self):
        self._t = ""

    def setText(self, t):
        self._t = str(t)

    def text(self):
        return self._t


class QApplication:
    _clip = _Clipboard()

    @staticmethod
    def processEvents(*a, **k):
        pass

    @staticmethod
    def setOverrideCursor(*a, **k):
        pass

    @staticmethod
    def restoreOverrideCursor(*a, **k):
        pass

    @classmethod
    def clipboard(cls):
        return cls._clip

    @staticmethod
    def instance():
        return None


class _Qt:
    PlainText, RichText, AutoText = 0, 1, 2
    ItemIsSelectable, ItemIsEditable, ItemIsEnabled = 1, 2, 32
    ItemIsUserCheckable = 16
    Checked, Unchecked, PartiallyChecked = 2, 0, 1
    DisplayRole, EditRole, UserRole = 0, 2, 256
    AlignLeft = AlignRight = AlignCenter = AlignTop = 0

    def __getattr__(self, name):
        return 0


# ---- questions and messages: answered by the person on the web page ----------
#
# A dialog's code asks synchronously (QInputDialog.getText, QMessageBox.
# question). Here the first ask stops the action with NeedAnswer; the page
# shows the question in itself, and the same action runs again with the
# answers so far in ANSWERS, which the asks take in order. Messages
# (information, warning) are kept in NOTES for the page to show.

ANSWERS = []
NOTES = []
SAVES = []                   # files a "Save as..." wrote: the page downloads them


DIALOG_RESULTS = {}          # token: (the person's dialog, 1 or 0)


class NeedDialog(Exception):
    def __init__(self, child):
        super().__init__(type(child).__name__)
        self.child = child


class NeedAnswer(Exception):
    def __init__(self, ask):
        super().__init__(ask.get("label") or ask.get("title") or "question")
        self.ask = ask


def _answer(ask):
    if ANSWERS:
        return ANSWERS.pop(0)
    raise NeedAnswer(ask)


def _txt(x):
    return str(x) if isinstance(x, str) else ""


class QMessageBox(metaclass=_Zeros):
    Ok, Yes, No, Cancel = 0x400, 0x4000, 0x10000, 0x400000
    Save, Discard, Close, Abort, Retry, Ignore = (0x800, 0x800000, 0x200000,
                                                  0x40000, 0x80000, 0x100000)
    YesToAll, NoToAll = 0x8000, 0x20000
    Information = Warning = Critical = Question = NoIcon = 0
    StandardButton = int

    @staticmethod
    def _note(kind, a):
        NOTES.append({"kind": kind, "title": _txt(a[1]) if len(a) > 1 else "",
                      "text": _txt(a[2]) if len(a) > 2 else ""})
        return QMessageBox.Ok

    @staticmethod
    def information(*a, **k):
        return QMessageBox._note("info", a)

    @staticmethod
    def warning(*a, **k):
        return QMessageBox._note("warning", a)

    @staticmethod
    def critical(*a, **k):
        return QMessageBox._note("error", a)

    @staticmethod
    def about(*a, **k):
        return QMessageBox._note("info", a)

    @staticmethod
    def question(*a, **k):
        yes = _answer({"kind": "yesno", "title": _txt(a[1]) if len(a) > 1
                       else "", "label": _txt(a[2]) if len(a) > 2 else ""})
        return QMessageBox.Yes if yes else QMessageBox.No


class QInputDialog(metaclass=_Zeros):
    """Asks the person on the page (see NeedAnswer); an answer of None is
    Cancel."""

    @staticmethod
    def getText(parent=None, title="", label="", *a, **k):
        default = k.get("text", next((x for x in a if isinstance(x, str)), ""))
        v = _answer({"kind": "text", "title": _txt(title), "label": _txt(label),
                     "value": default})
        return ("", False) if v is None else (str(v), True)

    @staticmethod
    def getMultiLineText(parent=None, title="", label="", text="", *a, **k):
        v = _answer({"kind": "textarea", "title": _txt(title),
                     "label": _txt(label), "value": _txt(text)})
        return ("", False) if v is None else (str(v), True)

    @staticmethod
    def getItem(parent=None, title="", label="", items=(), current=0,
                editable=True, *a, **k):
        items = [str(i) for i in items]
        v = _answer({"kind": "item", "title": _txt(title),
                     "label": _txt(label), "options": items,
                     "value": int(current or 0)})
        if v is None:
            return "", False
        if isinstance(v, int) and 0 <= v < len(items):
            return items[v], True
        return str(v), True

    @staticmethod
    def getInt(parent=None, title="", label="", value=0, minValue=-2147483647,
               maxValue=2147483647, step=1, *a, **k):
        v = _answer({"kind": "number", "title": _txt(title),
                     "label": _txt(label), "value": value, "min": minValue,
                     "max": maxValue, "decimals": 0})
        return (0, False) if v is None else (int(float(v)), True)

    @staticmethod
    def getDouble(parent=None, title="", label="", value=0.0,
                  minValue=-2147483647.0, maxValue=2147483647.0, decimals=1,
                  *a, **k):
        v = _answer({"kind": "number", "title": _txt(title),
                     "label": _txt(label), "value": value, "min": minValue,
                     "max": maxValue, "decimals": decimals})
        return (0.0, False) if v is None else (float(v), True)


class QFileDialog(metaclass=_Zeros):
    """Files on the web page: "Save as..." writes into a folder here and
    the page downloads what was written (SAVES); "Open..." asks the person
    for a file (NeedAnswer, kind "file") and the page puts it here."""

    @staticmethod
    def _out_dir():
        import tempfile
        d = os.path.join(tempfile.gettempdir(), "qs-web-out")
        os.makedirs(d, exist_ok=True)
        return d

    @staticmethod
    def _ext(filt):
        import re
        m = re.search(r"\*\.([A-Za-z0-9]{1,8})", str(filt or ""))
        return "." + m.group(1).lower() if m else ""

    @staticmethod
    def getSaveFileName(parent=None, caption="", directory="", filt="",
                        *a, **k):
        name = os.path.basename(str(directory or "")) or (
            _txt(caption) or "QuantiSheet file")
        name = "".join(c for c in name if c not in '\\/:*?"<>|').strip() \
            or "QuantiSheet file"
        ext = QFileDialog._ext(filt)
        if ext and not name.lower().endswith(ext):
            name += ext
        path = os.path.join(QFileDialog._out_dir(), name)
        if os.path.exists(path):
            os.remove(path)
        SAVES.append(path)
        return path, str(filt or "")

    @staticmethod
    def getOpenFileName(parent=None, caption="", directory="", filt="",
                        *a, **k):
        v = _answer({"kind": "file", "title": _txt(caption) or "Open a file",
                     "label": "", "filter": str(filt or "")})
        if not v or not os.path.isfile(str(v)):
            return "", ""
        return str(v), str(filt or "")

    @staticmethod
    def getOpenFileNames(parent=None, caption="", directory="", filt="",
                         *a, **k):
        path, f = QFileDialog.getOpenFileName(parent, caption, directory, filt)
        return ([path] if path else []), f

    @staticmethod
    def getExistingDirectory(*a, **k):
        return ""


# ---- dates, tables, group boxes (the desktop's other form dialogs) ---------

import datetime as _dt


class QDate:
    def __init__(self, y=None, m=None, d=None):
        self._d = _dt.date(int(y), int(m), int(d)) if y else None

    @classmethod
    def _of(cls, d):
        q = cls()
        q._d = d
        return q

    @classmethod
    def currentDate(cls):
        return cls._of(_dt.date.today())

    @classmethod
    def fromString(cls, text, fmt="yyyy-MM-dd"):
        try:
            return cls._of(_dt.date.fromisoformat(str(text)[:10]))
        except ValueError:
            return cls()

    def isValid(self):
        return self._d is not None

    def year(self):
        return self._d.year

    def month(self):
        return self._d.month

    def day(self):
        return self._d.day

    def dayOfWeek(self):
        return self._d.isoweekday()

    def addDays(self, n):
        return QDate._of(self._d + _dt.timedelta(days=int(n)))

    def addMonths(self, n):
        import calendar
        m = self._d.month - 1 + int(n)
        y, m = self._d.year + m // 12, m % 12 + 1
        day = min(self._d.day, calendar.monthrange(y, m)[1])
        return QDate._of(_dt.date(y, m, day))

    def addYears(self, n):
        return self.addMonths(12 * int(n))

    def daysTo(self, other):
        return (other._d - self._d).days

    def toPython(self):
        return self._d

    toPyDate = toPython

    def toString(self, fmt="yyyy-MM-dd"):
        if self._d is None:
            return ""
        import re
        d = self._d
        val = {"yyyy": f"{d.year:04d}", "yy": f"{d.year % 100:02d}",
               "MMMM": d.strftime("%B"), "MMM": d.strftime("%b"),
               "MM": f"{d.month:02d}", "M": str(d.month),
               "dddd": d.strftime("%A"), "ddd": d.strftime("%a"),
               "dd": f"{d.day:02d}", "d": str(d.day)}
        return re.sub(r"yyyy|yy|MMMM|MMM|MM|M|dddd|ddd|dd|d",
                      lambda m: val[m.group(0)], str(fmt))

    def __eq__(self, o):
        return isinstance(o, QDate) and o._d == self._d

    def __lt__(self, o):
        return self._d < o._d

    def __le__(self, o):
        return self._d <= o._d

    def __hash__(self):
        return hash(self._d)


class QTime:
    def __init__(self, h=0, m=0, s=0):
        self._t = _dt.time(int(h), int(m), int(s))

    def hour(self):
        return self._t.hour

    def minute(self):
        return self._t.minute

    def second(self):
        return self._t.second

    def toString(self, fmt="HH:mm"):
        return self._t.strftime("%H:%M")

    def toPython(self):
        return self._t


class QDateEdit(QWidget):
    def __init__(self, date=None, parent=None, *a, **k):
        super().__init__(parent if isinstance(parent, _Obj) else None)
        self._date = date if isinstance(date, QDate) else QDate.currentDate()
        self.dateChanged = Signal()
        self.editingFinished = Signal()

    def setDate(self, d):
        if d != self._date:
            self._date = d
            self.dateChanged.emit(d)

    def date(self):
        return self._date


class QTimeEdit(QWidget):
    def __init__(self, time=None, parent=None, *a, **k):
        super().__init__(parent if isinstance(parent, _Obj) else None)
        self._time = time if isinstance(time, QTime) else QTime(0, 0)
        self.timeChanged = Signal()

    def setTime(self, t):
        if t.toString() != self._time.toString():
            self._time = t
            self.timeChanged.emit(t)

    def time(self):
        return self._time


class QGroupBox(QWidget):
    def __init__(self, title="", parent=None, *a, **k):
        super().__init__(parent if isinstance(parent, _Obj) else None)
        self._title = str(title) if isinstance(title, str) else ""
        self._checkable = False
        self._on = True
        self.toggled = Signal()

    def setTitle(self, t):
        self._title = str(t)

    def title(self):
        return self._title

    def setCheckable(self, v):
        self._checkable = bool(v)

    def isCheckable(self):
        return self._checkable

    def setChecked(self, v):
        v = bool(v)
        if v != self._on:
            self._on = v
            self.toggled.emit(v)

    def isChecked(self):
        return self._on


class QTableWidgetItem:
    def __init__(self, text="", *a, **k):
        self._text = str(text)
        self._flags = 1 | 2 | 32          # selectable, editable, enabled
        self._data = {}
        self._table = None
        self._check = None

    def text(self):
        return self._text

    def setText(self, t):
        self._text = str(t)
        if self._table is not None:
            self._table._edited(self)

    def flags(self):
        return self._flags

    def setFlags(self, f):
        self._flags = int(f)

    def data(self, role=0):
        return self._text if role in (0, 2) and role not in self._data \
            else self._data.get(role)

    def setData(self, role, value):
        self._data[role] = value

    def setCheckState(self, st):
        self._check = st

    def checkState(self):
        return self._check

    def row(self):
        return self._table._where(self)[0] if self._table else -1

    def column(self):
        return self._table._where(self)[1] if self._table else -1

    def __getattr__(self, name):
        if name.startswith("set"):
            return lambda *a, **k: None
        raise AttributeError(name)


class QHeaderView(_Obj):
    ResizeToContents = Stretch = Interactive = Fixed = 0

    def __getattr__(self, name):
        if name.startswith(("set", "resize")) or name in ("hide", "show"):
            return lambda *a, **k: None
        raise AttributeError(name)


class QAbstractItemView(metaclass=_Zeros):
    NoEditTriggers = 0
    AllEditTriggers = DoubleClicked = 1
    SelectRows = SingleSelection = ExtendedSelection = 0


class QTableWidget(QWidget):
    NoEditTriggers = 0
    AllEditTriggers = DoubleClicked = 1
    SelectRows = SingleSelection = ExtendedSelection = 0

    def __init__(self, rows=0, cols=0, parent=None, *a, **k):
        super().__init__(parent if isinstance(parent, _Obj) else None)
        self._r, self._c = int(rows or 0), int(cols or 0)
        self._items = {}
        self._widgets = {}
        self._heads = []
        self._edit = 1
        self._cur = -1
        self.itemChanged = Signal()
        self.cellChanged = Signal()
        self.cellClicked = Signal()
        self.itemSelectionChanged = Signal()
        self.currentCellChanged = Signal()
        self._h, self._v = QHeaderView(), QHeaderView()

    def _where(self, it):
        for k, v in self._items.items():
            if v is it:
                return k
        return (-1, -1)

    def _edited(self, it):
        r, c = self._where(it)
        if r >= 0:
            self.itemChanged.emit(it)
            self.cellChanged.emit(r, c)

    def horizontalHeader(self):
        return self._h

    def verticalHeader(self):
        return self._v

    def setEditTriggers(self, t):
        self._edit = int(t)

    def setRowCount(self, n):
        self._r = int(n)
        for k in [k for k in self._items if k[0] >= n]:
            del self._items[k]
        for k in [k for k in self._widgets if k[0] >= n]:
            del self._widgets[k]

    def setColumnCount(self, n):
        self._c = int(n)

    def rowCount(self):
        return self._r

    def columnCount(self):
        return self._c

    def insertRow(self, i):
        self._items = {((r + 1 if r >= i else r), c): v
                       for (r, c), v in self._items.items()}
        self._widgets = {((r + 1 if r >= i else r), c): v
                         for (r, c), v in self._widgets.items()}
        self._r += 1

    def removeRow(self, i):
        self._items = {((r - 1 if r > i else r), c): v
                       for (r, c), v in self._items.items() if r != i}
        self._widgets = {((r - 1 if r > i else r), c): v
                         for (r, c), v in self._widgets.items() if r != i}
        self._r = max(0, self._r - 1)

    def horizontalHeaderItem(self, c):
        while len(self._heads) <= c:
            self._heads.append("")
        it = QTableWidgetItem(self._heads[c])
        return it

    def setHorizontalHeaderItem(self, c, it):
        while len(self._heads) <= c:
            self._heads.append("")
        self._heads[c] = it.text() if isinstance(it, QTableWidgetItem) else str(it)

    def setVerticalHeaderLabels(self, _labels):
        pass

    def visualItemRect(self, *_):
        return _Inert()

    def setHorizontalHeaderLabels(self, heads):
        self._heads = [str(h) for h in heads]
        self._c = max(self._c, len(self._heads))

    def setItem(self, r, c, it):
        it._table = self
        self._items[(r, c)] = it

    def item(self, r, c):
        return self._items.get((r, c))

    def takeItem(self, r, c):
        return self._items.pop((r, c), None)

    def setCellWidget(self, r, c, w):
        self._widgets[(r, c)] = w

    def cellWidget(self, r, c):
        return self._widgets.get((r, c))

    def clearContents(self):
        self._items, self._widgets = {}, {}

    def clear(self):
        self.clearContents()
        self._heads = []

    def currentRow(self):
        return self._cur

    def setCurrentCell(self, r, c=0):
        self._cur = int(r)

    def selectRow(self, r):
        self._cur = int(r)

    def selectedItems(self):
        return [v for (r, _c), v in self._items.items() if r == self._cur]

    def setSortingEnabled(self, _v):
        pass




# ---- lists, splitters and the small helpers other dialogs use ---------------

class QRadioButton(QCheckBox):
    pass


class QToolButton(QPushButton):
    pass


class QSplitter(QWidget):
    """Its widgets, one after another (a page has no splitter to drag)."""

    def __init__(self, *a, **k):
        super().__init__()
        self._layout = QVBoxLayout()

    def addWidget(self, w):
        self._layout.addWidget(w)

    def insertWidget(self, i, w):
        self._layout.insertWidget(i, w)

    def widget(self, i):
        return self._layout._items[i]

    def count(self):
        return len(self._layout._items)


class QListWidgetItem:
    def __init__(self, text="", parent=None, *a, **k):
        self._text = str(text) if isinstance(text, str) else ""
        self._data = {}
        self._check = None
        self._flags = 1 | 32
        if isinstance(parent, QListWidget):
            parent.addItem(self)

    def text(self):
        return self._text

    def setText(self, t):
        self._text = str(t)

    def data(self, role=0):
        return self._text if role == 0 and role not in self._data \
            else self._data.get(role)

    def setData(self, role, value):
        self._data[role] = value

    def setCheckState(self, st):
        self._check = st

    def checkState(self):
        return self._check

    def flags(self):
        return self._flags

    def setFlags(self, f):
        self._flags = int(f)

    def __getattr__(self, name):
        if name.startswith("set"):
            return lambda *a, **k: None
        raise AttributeError(name)


class QListWidget(QWidget):
    def __init__(self, parent=None, *a, **k):
        super().__init__(parent if isinstance(parent, _Obj) else None)
        self._items = []
        self._cur = -1
        self.currentRowChanged = Signal()
        self.currentItemChanged = Signal()
        self.itemSelectionChanged = Signal()
        self.itemClicked = Signal()
        self.itemDoubleClicked = Signal()
        self.itemChanged = Signal()

    def addItem(self, it):
        if not isinstance(it, QListWidgetItem):
            it = QListWidgetItem(str(it))
        self._items.append(it)

    def addItems(self, texts):
        for t in texts:
            self.addItem(t)

    def insertItem(self, i, it):
        if not isinstance(it, QListWidgetItem):
            it = QListWidgetItem(str(it))
        self._items.insert(i, it)

    def item(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeItem(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def count(self):
        return len(self._items)

    def clear(self):
        self._items = []
        self.setCurrentRow(-1)

    def row(self, it):
        return self._items.index(it) if it in self._items else -1

    def currentRow(self):
        return self._cur

    def currentItem(self):
        return self.item(self._cur)

    def setCurrentRow(self, i):
        i = int(i)
        if i != self._cur:
            old = self.currentItem()
            self._cur = i
            self.currentRowChanged.emit(i)
            self.currentItemChanged.emit(self.currentItem(), old)
            self.itemSelectionChanged.emit()

    def setCurrentItem(self, it):
        self.setCurrentRow(self.row(it))

    def selectedItems(self):
        it = self.currentItem()
        return [it] if it is not None else []

    def findItems(self, text, *_):
        return [i for i in self._items if i.text() == text]


class QProgressDialog(QWidget):
    def __init__(self, *a, **k):
        super().__init__()
        self.canceled = Signal()

    def wasCanceled(self):
        return False

    def setValue(self, _v):
        pass

    def close(self):
        pass


class QTimer(_Obj):
    """A timer here runs its work at once (nothing waits in a page call)."""

    def __init__(self, *a, **k):
        super().__init__()
        self.timeout = Signal()

    @staticmethod
    def singleShot(_ms, *args):
        fn = args[-1] if args else None
        if callable(fn):
            fn()
        elif hasattr(fn, "emit"):
            fn.emit()

    def start(self, *_):
        pass

    def stop(self):
        pass

    def isActive(self):
        return False


class QColor:
    def __init__(self, *a):
        self._v = a[0] if len(a) == 1 and isinstance(a[0], str) else \
            "#%02x%02x%02x" % tuple(int(x) for x in (list(a) + [0, 0, 0])[:3]) \
            if a else "#000000"

    def name(self):
        return self._v

    def isValid(self):
        return True

    def __getattr__(self, name):
        return lambda *a, **k: 0


class _Inert:
    """QFont, QIcon, QPixmap, QUrl...: accepted, nothing done."""

    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: None

    def __or__(self, o):
        return self


class QUrl:
    """A link, kept as text (a mailto:, sms: or map link a window opens)."""

    def __init__(self, url="", *a, **k):
        self._url = url._url if isinstance(url, QUrl) else str(url or "")

    def toString(self, *a):
        return self._url

    def isEmpty(self):
        return not self._url

    @staticmethod
    def fromLocalFile(path):
        return QUrl("file:" + str(path))

    def __getattr__(self, name):
        return lambda *a, **k: None


# links a window opened (QDesktopServices.openUrl): the page opens them -
# a mailto: or sms: link in the phone's own Mail or Messages, a map link
# in Maps (Dec 12). A file on this device is not a link.
LINKS = []


class QDesktopServices:
    @staticmethod
    def openUrl(*a):
        url = a[0] if a else ""
        url = url.toString() if isinstance(url, QUrl) else str(url or "")
        if url.split(":", 1)[0].lower() in ("https", "http", "mailto", "sms",
                                            "tel"):
            LINKS.append(url)
            return True
        return False


# ---- trees, menus, text views and the rest -----------------------------------

class QFrame(QWidget):
    HLine = VLine = Sunken = Plain = Raised = StyledPanel = NoFrame = Box = 0


class QTextEdit(QPlainTextEdit):
    def setHtml(self, h):
        self.setText(h)

    def toHtml(self):
        return self._text

    def setReadOnly(self, _v):
        pass

    def append(self, t):
        self.setText((self._text + "<br>" if self._text else "") + str(t))


class QTextBrowser(QTextEdit):
    def __init__(self, *a, **k):
        super().__init__("")
        self.anchorClicked = Signal()


class QButtonGroup(_Obj):
    def __init__(self, *a, **k):
        super().__init__()
        self._b = []
        self.buttonClicked = Signal()
        self.idClicked = Signal()
        self.buttonToggled = Signal()

    def addButton(self, b, i=-1):
        self._b.append((b, i))
        if isinstance(b, QCheckBox):
            def on(v, b=b, i=i):
                if v:
                    for o, _j in self._b:
                        if o is not b and isinstance(o, QCheckBox):
                            o.setChecked(False)
                    self.buttonClicked.emit(b)
                    self.idClicked.emit(i)
                self.buttonToggled.emit(b, v)
            b.toggled.connect(on)

    def buttons(self):
        return [b for b, _i in self._b]

    def checkedButton(self):
        return next((b for b, _i in self._b if isinstance(b, QCheckBox)
                     and b.isChecked()), None)

    def checkedId(self):
        return next((i for b, i in self._b if isinstance(b, QCheckBox)
                     and b.isChecked()), -1)


class QAction(_Obj):
    def __init__(self, text="", *a, **k):
        super().__init__()
        self._text = str(text) if isinstance(text, str) else ""
        self.triggered = Signal()
        self.toggled = Signal()

    def text(self):
        return self._text

    def trigger(self):
        self.triggered.emit(False)


class QMenu(QWidget):
    """A menu is never popped up in a page call: exec picks nothing."""

    def __init__(self, *a, **k):
        super().__init__()
        self._acts = []

    def addAction(self, text, *a, **k):
        act = text if isinstance(text, QAction) else QAction(text)
        fn = next((x for x in a if callable(x)), None)
        if fn is not None:
            act.triggered.connect(lambda _c=False, f=fn: f())
        self._acts.append(act)
        return act

    def addMenu(self, *a, **k):
        return QMenu()

    def addSeparator(self):
        return QAction("")

    def actions(self):
        return list(self._acts)

    def exec(self, *a, **k):
        return None

    exec_ = popup = exec


class QTreeWidgetItem:
    def __init__(self, parent=None, texts=None, *a, **k):
        if isinstance(parent, (list, tuple)):
            parent, texts = None, parent
        self._texts = [str(t) for t in (texts or [])]
        self._kids = []
        self._parent = None
        self._tree = None
        self._data = {}
        self._checks = {}
        self._flags = 1 | 32
        if isinstance(parent, QTreeWidgetItem):
            parent.addChild(self)
        elif isinstance(parent, QTreeWidget):
            parent.addTopLevelItem(self)

    def text(self, c=0):
        return self._texts[c] if c < len(self._texts) else ""

    def setText(self, c, t):
        while len(self._texts) <= c:
            self._texts.append("")
        self._texts[c] = str(t)
        tree = self.treeWidget()
        if tree is not None:
            tree.itemChanged.emit(self, c)

    def data(self, c, role=0):
        if role == 0 and (c, role) not in self._data:
            return self.text(c)
        return self._data.get((c, role))

    def setData(self, c, role, v):
        self._data[(c, role)] = v

    def checkState(self, c=0):
        return self._checks.get(c, 0)

    def setCheckState(self, c, st):
        self._checks[c] = st

    def flags(self):
        return self._flags

    def setFlags(self, f):
        self._flags = int(f)

    def addChild(self, it):
        it._parent = self
        self._kids.append(it)

    def addChildren(self, its):
        for it in its:
            self.addChild(it)

    def insertChild(self, i, it):
        it._parent = self
        self._kids.insert(i, it)

    def takeChild(self, i):
        return self._kids.pop(i)

    def removeChild(self, it):
        if it in self._kids:
            self._kids.remove(it)

    def child(self, i):
        return self._kids[i] if 0 <= i < len(self._kids) else None

    def childCount(self):
        return len(self._kids)

    def indexOfChild(self, it):
        return self._kids.index(it) if it in self._kids else -1

    def parent(self):
        return self._parent if isinstance(self._parent, QTreeWidgetItem) \
            and not getattr(self._parent, "_root", False) else None

    def treeWidget(self):
        it = self
        while it is not None and it._tree is None:
            it = it._parent
        return it._tree if it is not None else None

    def columnCount(self):
        return len(self._texts)

    def __getattr__(self, name):
        if name.startswith("set") or name in ("sortChildren",):
            return lambda *a, **k: None
        raise AttributeError(name)


class QTreeWidget(QWidget):
    def __init__(self, parent=None, *a, **k):
        super().__init__(parent if isinstance(parent, _Obj) else None)
        self._root = QTreeWidgetItem()
        self._root._root = True
        self._root._tree = self
        self._heads = []
        self._cur = None
        self._edit = 1
        self._cols = 1
        self.itemChanged = Signal()
        self.itemClicked = Signal()
        self.itemDoubleClicked = Signal()
        self.currentItemChanged = Signal()
        self.itemSelectionChanged = Signal()
        self.itemExpanded = Signal()
        self._h = QHeaderView()

    def header(self):
        return self._h

    def setHeaderLabels(self, h):
        self._heads = [str(x) for x in h]
        self._cols = max(self._cols, len(self._heads))

    def setHeaderLabel(self, h):
        self.setHeaderLabels([h])

    def setColumnCount(self, n):
        self._cols = int(n)

    def columnCount(self):
        return self._cols

    def setEditTriggers(self, t):
        self._edit = int(t)

    def invisibleRootItem(self):
        return self._root

    def addTopLevelItem(self, it):
        self._root.addChild(it)

    def addTopLevelItems(self, its):
        for it in its:
            self._root.addChild(it)

    def insertTopLevelItem(self, i, it):
        self._root.insertChild(i, it)

    def topLevelItem(self, i):
        return self._root.child(i)

    def topLevelItemCount(self):
        return self._root.childCount()

    def takeTopLevelItem(self, i):
        return self._root.takeChild(i)

    def indexOfTopLevelItem(self, it):
        return self._root.indexOfChild(it)

    def clear(self):
        self._root._kids = []
        self._cur = None

    def currentItem(self):
        return self._cur

    def setCurrentItem(self, it, *_):
        if it is not self._cur:
            old, self._cur = self._cur, it
            self.currentItemChanged.emit(it, old)
            self.itemSelectionChanged.emit()

    def selectedItems(self):
        return [self._cur] if self._cur is not None else []

    def _flat(self):
        out = []

        def walk(it, depth):
            for k in it._kids:
                out.append((k, depth))
                walk(k, depth + 1)
        walk(self._root, 0)
        return out

    def __getattr__(self, name):
        if name in ("expandAll", "collapseAll", "expandItem",
                    "collapseItem", "resizeColumnToContents",
                    "scrollToItem", "sortItems"):
            return lambda *a, **k: None
        return super().__getattr__(name)


class QAbstractItemDelegate(_Obj):
    EndEditHint = NoHint = 0

    def __init__(self, *a, **k):
        super().__init__()
        self.closeEditor = Signal()
        self.commitData = Signal()


QStyledItemDelegate = QItemDelegate = QAbstractItemDelegate


class QCompleter(_Obj):
    pass


class QDateTime:
    def __init__(self, d=None, t=None):
        self._d = d if isinstance(d, QDate) else QDate.currentDate()
        self._t = t if isinstance(t, QTime) else QTime(0, 0)

    @classmethod
    def currentDateTime(cls):
        now = _dt.datetime.now()
        return cls(QDate(now.year, now.month, now.day),
                   QTime(now.hour, now.minute))

    def date(self):
        return self._d

    def time(self):
        return self._t

    def toString(self, fmt="yyyy-MM-dd HH:mm"):
        return self._d.toString("yyyy-MM-dd") + " " + self._t.toString()

    def toPython(self):
        return _dt.datetime.combine(self._d.toPython(), self._t.toPython())


class QDateTimeEdit(QDateEdit):
    def __init__(self, dt=None, *a, **k):
        super().__init__(dt.date() if isinstance(dt, QDateTime) else None)
        self._time = dt.time() if isinstance(dt, QDateTime) else QTime(0, 0)
        self.dateTimeChanged = Signal()

    def dateTime(self):
        return QDateTime(self._date, self._time)

    def setDateTime(self, dt):
        self.setDate(dt.date())
        self._time = dt.time()
        self.dateTimeChanged.emit(dt)


class QCalendarWidget(QWidget):
    """A month calendar: on the page it's a date picker; picking a day in
    another month turns the page, as clicking it does on a PC."""

    def __init__(self, *a, **k):
        super().__init__()
        self._sel = QDate.currentDate()
        self._y, self._m = self._sel.year(), self._sel.month()
        self.selectionChanged = Signal()
        self.currentPageChanged = Signal()
        self.clicked = Signal()
        self.activated = Signal()

    def selectedDate(self):
        return self._sel

    def setSelectedDate(self, d):
        if d != self._sel:
            self._sel = d
            self.setCurrentPage(d.year(), d.month())
            self.selectionChanged.emit()

    def setCurrentPage(self, y, m):
        if (y, m) != (self._y, self._m):
            self._y, self._m = int(y), int(m)
            self.currentPageChanged.emit(self._y, self._m)

    def yearShown(self):
        return self._y

    def monthShown(self):
        return self._m

    def showSelectedDate(self):
        self.setCurrentPage(self._sel.year(), self._sel.month())

    def showNextMonth(self):
        m = self._m % 12 + 1
        self.setCurrentPage(self._y + (self._m == 12), m)

    def showPreviousMonth(self):
        m = (self._m - 2) % 12 + 1
        self.setCurrentPage(self._y - (self._m == 1), m)


class _Unknown(QWidget):
    """A widget this stand-in doesn't know (QCalendarWidget...): it shows
    nothing, and anything asked of it is a harmless nothing."""

    def __getattr__(self, name):
        try:
            return super().__getattr__(name)
        except AttributeError:
            if name.startswith("_"):
                raise
            return lambda *a, **k: 0


WIDGETS = ("QWidget", "QDialog", "QLabel", "QPushButton", "QLineEdit",
           "QPlainTextEdit", "QCheckBox", "QComboBox", "QDoubleSpinBox",
           "QSpinBox", "QVBoxLayout", "QHBoxLayout", "QGridLayout",
           "QFormLayout", "QScrollArea", "QTabWidget", "QDialogButtonBox",
           "QApplication", "QMessageBox", "QFileDialog", "QDateEdit",
           "QTimeEdit", "QGroupBox", "QTableWidget", "QTableWidgetItem",
           "QHeaderView", "QAbstractItemView", "QRadioButton", "QToolButton",
           "QSplitter", "QListWidget", "QListWidgetItem", "QProgressDialog",
           "QInputDialog", "QFrame", "QTextEdit", "QTextBrowser",
           "QButtonGroup", "QMenu", "QTreeWidget", "QTreeWidgetItem",
           "QAbstractItemDelegate", "QStyledItemDelegate", "QItemDelegate",
           "QCompleter", "QDateTimeEdit", "QAction", "QCalendarWidget")


def install(force=False):
    """PySide6 -> this stand-in, where there's no real Qt (the browser).
    Returns True when installed."""
    if not force:
        try:
            import PySide6.QtWidgets  # noqa: F401
            return False
        except ImportError:
            pass
    root = types.ModuleType("PySide6")
    w = types.ModuleType("PySide6.QtWidgets")
    for n in WIDGETS:
        setattr(w, n, globals()[n])
    core = types.ModuleType("PySide6.QtCore")
    core.Qt = _Qt()
    core.QDate, core.QTime = QDate, QTime
    core.QTimer, core.QUrl, core.QSize = QTimer, QUrl, _Inert
    core.QDateTime, core.QObject = QDateTime, _Obj
    core.QCoreApplication = QApplication
    for n in ("QPoint", "QPointF", "QRect", "QRectF", "QSizeF", "QThread",
              "QEventLoop", "QByteArray", "QBuffer", "QIODevice",
              "QModelIndex", "QItemSelectionModel", "QSettings",
              "QMimeData", "QStringListModel"):
        setattr(core, n, _Inert)
    core.Slot = lambda *a, **k: (lambda f: f)
    core.Signal = lambda *a, **k: Signal()
    core.QObject = _Obj
    gui = types.ModuleType("PySide6.QtGui")
    w.QGuiApplication = gui.QGuiApplication = QApplication
    gui.QColor, gui.QDesktopServices = QColor, QDesktopServices
    for n in ("QFont", "QIcon", "QPixmap", "QImage", "QBrush", "QPen",
              "QPainter", "QKeySequence", "QFontMetrics", "QPalette",
              "QTextCharFormat", "QTextCursor", "QTextDocument",
              "QStandardItemModel", "QStandardItem", "QShortcut",
              "QIntValidator", "QDoubleValidator", "QRegularExpressionValidator",
              "QCursor", "QClipboard", "QPolygonF", "QPainterPath",
              "QTransform", "QFontDatabase", "QCloseEvent", "QKeyEvent"):
        setattr(gui, n, _Inert)
    gui.QAction = QAction
    # anything else a dialog imports: a plain widget (QtWidgets) or an
    # inert stand-in (QtCore, QtGui) - shown as nothing, doing nothing
    w.__getattr__ = lambda n: type(n, (_Unknown,), {}) if n.startswith("Q") \
        else (_ for _ in ()).throw(AttributeError(n))
    core.__getattr__ = gui.__getattr__ = lambda n: _Inert if n.startswith(
        "Q") else (_ for _ in ()).throw(AttributeError(n))
    root.QtWidgets, root.QtCore, root.QtGui = w, core, gui
    root.WEB = True                       # the browser: dialogs can check
    svg = types.ModuleType("PySide6.QtSvg")
    svg.__getattr__ = core.__getattr__
    root.QtSvg = svg
    root.__path__ = []                    # a package, for "PySide6.QtSvg"
    sys.modules.update({"PySide6": root, "PySide6.QtWidgets": w,
                        "PySide6.QtCore": core, "PySide6.QtGui": gui,
                        "PySide6.QtSvg": svg})
    return True


# ---- the web page's view of a form -------------------------------------------

def _plain_label(lab):
    t = lab.text() if isinstance(lab, QLabel) else str(lab or "")
    return t.replace("&&", "&")


def _walk(item, out, reg, label=None, shown=True):
    if item is None:
        return
    if isinstance(item, QFormLayout):
        for lab, f in item._rows:
            vis = shown and (lab is None or lab.isVisible()) and (
                not isinstance(f, _Obj) or isinstance(f, _Layout)
                or f.isVisible())
            if lab is not None and not isinstance(f, _Layout) and \
                    isinstance(f, QLabel):
                # a label beside a label: show both as one note
                if vis:
                    out.append({"kind": "note", "label": _plain_label(lab),
                                "text": f.text()})
                continue
            _walk(f, out, reg, _plain_label(lab) if lab else None, vis)
        return
    if isinstance(item, _Layout):
        items = item._items
        fields = (QComboBox, QDoubleSpinBox, QLineEdit, QDateEdit, QTimeEdit,
                  QCalendarWidget)
        skip = set()
        for n, it in enumerate(items):
            if n in skip:
                continue
            nxt = items[n + 1] if n + 1 < len(items) else None
            # a short plain label just before a field (in one row) is that
            # field's label, as it reads on screen
            if (isinstance(it, QLabel) and isinstance(nxt, fields)
                    and it.isVisible() and "<" not in it.text()
                    and 0 < len(it.text()) <= 40):
                _walk(nxt, out, reg, it.text().rstrip(":").replace("&&", "&"),
                      shown)
                skip.add(n + 1)
            else:
                _walk(it, out, reg, label, shown)
            label = None          # only the first item carries the label
        return
    if isinstance(item, QScrollArea):
        return _walk(item.widget(), out, reg, label, shown)
    if isinstance(item, QTabWidget):
        if not (shown and item.isVisible()):
            return
        reg[item._qid] = item
        out.append({"id": item._qid, "kind": "tabs", "label": "",
                    "value": item.currentIndex(), "enabled": True, "tip": "",
                    "options": [item.tabText(i).replace("&&", "&")
                                for i in range(item.count())]})
        cur = item.currentWidget()
        if isinstance(cur, QScrollArea):
            cur = cur.widget()
        if cur is not None and cur.layout() is not None:
            _walk(cur.layout(), out, reg, None, shown)
        return
    if isinstance(item, QDialogButtonBox):
        for b in item._buttons:
            _walk(b, out, reg, None, shown)
        return
    if isinstance(item, QGroupBox):
        if not (shown and item.isVisible()):
            return
        reg[item._qid] = item
        out.append({"id": item._qid, "kind": "group", "label": item.title()
                    .replace("&&", "&"), "check": item.isCheckable(),
                    "value": item.isChecked(), "enabled": item.isEnabled(),
                    "tip": item.toolTip()})
        if item.layout() is not None and item.isChecked() or \
                not item.isCheckable():
            _walk(item.layout(), out, reg, None, shown)
        return
    if not isinstance(item, QWidget):
        return
    if not (shown and item.isVisible()):
        if item.layout() is None:
            return
    reg[item._qid] = item
    row = {"id": item._qid, "label": label or "", "enabled": item.isEnabled(),
           "tip": item.toolTip()}
    if isinstance(item, QComboBox) and item.isEditable():
        # a list you can also type into
        row.update(kind="combo", value=item.currentText(),
                   placeholder=item.lineEdit()._ph,
                   options=[item.itemText(i).replace("&&", "&")
                            for i in range(item.count())])
    elif isinstance(item, QComboBox):
        row.update(kind="choice", value=item.currentIndex(),
                   options=[item.itemText(i).replace("&&", "&")
                            for i in range(item.count())])
    elif isinstance(item, QDoubleSpinBox):
        row.update(kind="number", value=item.value(), min=item.minimum(),
                   max=item.maximum(), decimals=item.decimals(),
                   suffix=item.suffix().replace("&&", "&"))
    elif isinstance(item, QPlainTextEdit):
        row.update(kind="textarea", value=item.toPlainText(),
                   placeholder=item._ph)
    elif isinstance(item, QLineEdit):
        row.update(kind="text", value=item.text(), placeholder=item._ph)
    elif isinstance(item, QCheckBox):
        row.update(kind="check", value=item.isChecked(),
                   text=item.text().replace("&&", "&"))
    elif isinstance(item, QPushButton):
        row.update(kind="button", text=item.text().replace("&&", "&"))
    elif isinstance(item, QListWidget):
        row.update(kind="list", options=[i.text() for i in item._items],
                   value=item.currentRow(),
                   checks=[i.checkState() for i in item._items])
    elif isinstance(item, QTreeWidget):
        flat = item._flat()
        row.update(kind="tree", heads=[h.replace("&&", "&")
                                       for h in item._heads],
                   rows=[{"depth": d, "cells": [
                       {"text": it.text(c), "edit": bool(
                           item._edit and it.flags() & 2)}
                       for c in range(item.columnCount())],
                       "check": it._checks.get(0)} for it, d in flat],
                   current=next((i for i, (it, _d) in enumerate(flat)
                                 if it is item._cur), -1))
    elif isinstance(item, QDateEdit):
        row.update(kind="date", value=item.date().toString("yyyy-MM-dd"))
    elif isinstance(item, QCalendarWidget):
        row.update(kind="date", value=item.selectedDate().toString("yyyy-MM-dd"))
    elif isinstance(item, QTimeEdit):
        row.update(kind="time", value=item.time().toString())
    elif isinstance(item, QTableWidget):
        rows = []
        for r in range(item.rowCount()):
            cells = []
            for c in range(item.columnCount()):
                w = item.cellWidget(r, c)
                if w is not None:
                    sub = []
                    _walk(w, sub, reg, None, True) if not isinstance(
                        w, _Layout) else None
                    cells.append({"widget": sub[0] if sub else None})
                    continue
                it = item.item(r, c)
                cells.append({"text": it.text() if it else "",
                              "edit": bool(it and item._edit and
                                           it.flags() & 2)})
            rows.append(cells)
        row.update(kind="table", heads=[h.replace("&&", "&")
                                        for h in item._heads],
                   rows=rows, current=item.currentRow())
    elif isinstance(item, QLabel):
        if not item.text():
            return
        row.update(kind="label", text=item.text())
    else:
        if item.layout() is not None and shown and item.isVisible():
            _walk(item.layout(), out, reg, label, shown)
        return
    out.append(row)


def form(widget):
    """(rows, {id: widget}) of a widget's layout, in order, shown ones only."""
    rows, reg = [], {}
    _walk(widget.layout(), rows, reg)
    return rows, reg


def set_value(w, value):
    """Change one widget as a person would; a button is pressed."""
    if isinstance(w, QComboBox) and w.isEditable() and isinstance(value, str):
        i = w.findText(value)
        if i >= 0:
            w.setCurrentIndex(i)
        w.lineEdit().setText(value)
    elif isinstance(w, QComboBox):
        w.setCurrentIndex(int(value))
    elif isinstance(w, QDoubleSpinBox):
        w.setValue(float(value or 0))
        # the page sends a value when the person is done with the box,
        # which is when Qt says editingFinished (the Civil window's markup,
        # bond and bid-day boxes save on it)
        w.editingFinished.emit()
    elif isinstance(w, QCheckBox):
        w.setChecked(bool(value))
    elif isinstance(w, QLineEdit):
        w.setText(str(value or ""))
        if not isinstance(w, QPlainTextEdit):
            w.editingFinished.emit()
    elif isinstance(w, QPushButton):
        w.click()
    elif isinstance(w, (QDateEdit, QCalendarWidget)):
        q = QDate.fromString(str(value or ""))
        if not q.isValid():
            raise ValueError("Type the date as year-month-day.")
        if isinstance(w, QCalendarWidget):
            w.setSelectedDate(q)
            w.clicked.emit(q)
        else:
            w.setDate(q)
    elif isinstance(w, QTimeEdit):
        h, _, m = str(value or "0:0").partition(":")
        w.setTime(QTime(int(h or 0), int(m or 0)))
    elif isinstance(w, QGroupBox):
        w.setChecked(bool(value))
    elif isinstance(w, QTabWidget):
        w.setCurrentIndex(int(value))
    elif isinstance(w, QTreeWidget):
        v = value if isinstance(value, dict) else {"i": value}
        flat = w._flat()
        i = int(v.get("i", -1))
        if not 0 <= i < len(flat):
            raise ValueError("That row isn't there any more.")
        it = flat[i][0]
        c = int(v.get("c", 0))
        if "text" in v:
            if not (w._edit and it.flags() & 2):
                raise ValueError("That cell can't be changed.")
            it.setText(c, str(v["text"]))
        elif "check" in v:
            it.setCheckState(c, 2 if v["check"] else 0)
            w.itemChanged.emit(it, c)
        else:
            w.setCurrentItem(it)
            w.itemClicked.emit(it, c)
    elif isinstance(w, QListWidget):
        # {"row"} picks a row; {"row", "check"} ticks it
        v = value if isinstance(value, dict) else {"row": value}
        r = int(v.get("row", -1))
        if "check" in v and w.item(r) is not None:
            w.item(r).setCheckState(2 if v["check"] else 0)
            w.itemChanged.emit(w.item(r))
        else:
            w.setCurrentRow(r)
            if w.item(r) is not None:
                w.itemClicked.emit(w.item(r))
    elif isinstance(w, QTableWidget):
        # {"r", "c", "text"} edits a cell; {"r"} picks a row
        v = value if isinstance(value, dict) else {}
        r = int(v.get("r", -1))
        if "text" in v:
            it = w.item(r, int(v.get("c", 0)))
            if it is None or not (w._edit and it.flags() & 2):
                raise ValueError("That cell can't be changed.")
            it.setText(str(v["text"]))
        else:
            w.setCurrentCell(r, int(v.get("c", 0)))
            w.cellClicked.emit(r, int(v.get("c", 0)))
            w.itemSelectionChanged.emit()
    else:
        raise ValueError("that can't be changed")
