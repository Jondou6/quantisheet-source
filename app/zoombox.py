"""The zoom percentage as a box you can type in (Dec 5).

The page bar and the status bar showed the zoom as plain text: clicking it
and typing "600" left the keys with the drawing, where 6 picked Tool Chest
tool 6 (the Count tool on that PC). Now the box takes the focus, a typed
number (600, 600%, 6x) zooms to it on Enter, Esc puts the old value back,
and either way the keys go back to the drawing.
"""
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QLineEdit

MIN_PCT, MAX_PCT = 20, 800          # what the viewer allows (set_zoom)


def ctrl_held(ev):
    """Ctrl on this wheel event, or held down right now: some Windows mouse
    drivers send part of a Ctrl+wheel burst without it, and those notches
    landed at the top of the sheet and turned to the previous one (the
    window also turns no page for a moment after a zoom)."""
    if ev.modifiers() & Qt.ControlModifier:
        return True
    try:
        from PySide6.QtGui import QGuiApplication
        return bool(QGuiApplication.queryKeyboardModifiers()
                    & Qt.ControlModifier)
    except Exception:                                     # noqa: BLE001
        return False


ZOOM_WHEEL_GRACE = 0.6     # s after a Ctrl+wheel zoom: no page turns


def wheel_zooms(view):
    """The plain wheel zooms (no Ctrl needed) while Marquee Zoom is the tool
    and after a marquee zoom, until a click, Esc, another tool or another
    sheet (Dec 8: zooming into a spec book page with the box, then wanting
    to go a bit closer or back out with the wheel)."""
    if view is None:
        return False
    return getattr(view, "tool", None) == "zoom" or \
        getattr(view, "_wheel_zoom_page", None) == getattr(view, "page", -1)


def marquee_done(view):
    """A box zoom just happened: the wheel zooms from here."""
    if view is None:
        return
    first = getattr(view, "_wheel_zoom_page", None) is None
    view._wheel_zoom_page = view.page
    win = view.window()
    if first and hasattr(win, "_flash"):
        win._flash("Mouse wheel zooms in and out now. Click the page or "
                   "press Esc to scroll with it again.")


def wheel_zoom_off(view):
    """Back to a scrolling wheel."""
    if view is not None:
        view._wheel_zoom_page = None


def wheel_zoom(win, ev, vp_pos):
    """Ctrl + wheel (or the plain wheel after a marquee zoom, wheel_zooms):
    zoom the window's sheet at `vp_pos` (viewport point). True if it was
    one (the caller then takes the event)."""
    import time
    if not ctrl_held(ev) and not wheel_zooms(getattr(win, "_view", None)):
        return False
    dy = ev.angleDelta().y() or ev.angleDelta().x()
    if dy:
        win._zoom_at(1.15 ** (dy / 120), vp_pos)
    win._wheel_zoom_t = time.monotonic()
    return True


def just_zoomed(win):
    """A wheel notch this soon after a Ctrl+wheel zoom is the zoom's tail:
    never a page turn."""
    import time
    return time.monotonic() - getattr(win, "_wheel_zoom_t", 0.0) < \
        ZOOM_WHEEL_GRACE


def set_zoom_percent(win, pct):
    """Zoom the window's sheet to `pct` percent, keeping the middle of the
    window still."""
    v = getattr(win, "_view", None)
    if v is None or not pct:
        return
    vp = win._scroll.viewport()
    win._zoom_at((pct / 100.0) / (v.zoom or 1), vp.rect().center())


def text_has_focus():
    """A box you type in has the keyboard: keys are text, not tools."""
    from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox,
                                   QPlainTextEdit, QTextEdit)
    fw = QApplication.focusWidget()
    return isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit,
                           QAbstractSpinBox)) or \
        (isinstance(fw, QComboBox) and fw.isEditable())


def parse_percent(text):
    """'600' / '600%' / ' 75 % ' / '6x' / '1.5x' -> percent (float), or
    None when it isn't a zoom."""
    t = (text or "").strip().lower().replace(",", ".")
    m = re.fullmatch(r"(\d+(?:\.\d*)?|\.\d+)\s*(%|x)?", t)
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2) == "x":
        v *= 100
    if v <= 0:
        return None
    return max(MIN_PCT, min(MAX_PCT, v))


class ZoomBox(QLineEdit):
    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self._shown = "100%"
        self.setText(self._shown)
        self.setAlignment(Qt.AlignCenter)
        self.setToolTip("Zoom: type a percentage and press Enter")
        self.setAccessibleName("Zoom percent")
        self.setFocusPolicy(Qt.ClickFocus)
        self.returnPressed.connect(self._apply)

    def show_zoom(self, zoom):
        """The view's zoom (1.0 = 100 %); left alone while being typed in."""
        self._shown = f"{zoom * 100:.0f}%"
        if not self.hasFocus():
            self.setText(self._shown)

    def event(self, e):
        # every plain key belongs to the box while it has the focus: no
        # single-key tool shortcut (C, 1-9 ...) may fire from here
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.ShortcutOverride and \
                not (e.modifiers() & (Qt.ControlModifier | Qt.AltModifier |
                                      Qt.MetaModifier)) and \
                not e.matches(QKeySequence.Undo):
            e.accept()
            return True
        return super().event(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.setText(self._shown)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.setText(self._shown)
            self._back()
            return
        super().keyPressEvent(e)

    def _apply(self):
        pct = parse_percent(self.text())
        if pct is not None:
            set_zoom_percent(self.win, pct)
        self._back()

    def _back(self):
        v = getattr(self.win, "_view", None)
        if v is not None:
            v.setFocus()
        else:
            self.clearFocus()
        v = getattr(self.win, "_view", None)
        if v is not None:
            self._shown = f"{v.zoom * 100:.0f}%"
        self.setText(self._shown)
