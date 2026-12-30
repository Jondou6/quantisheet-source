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


def sideways(ev):
    """Shift + wheel, a tilt wheel or a sideways trackpad swipe: always a
    sideways scroll, never a zoom (Dec 29, Jon: zoomed in with the box there
    was no way to move left or right on the sheet)."""
    if ev.modifiers() & Qt.ShiftModifier:
        return True
    ad = ev.angleDelta()
    return abs(ad.x()) > abs(ad.y())


def wheel_zooms(view):
    """The plain wheel zooms (no Ctrl needed) while Marquee Zoom is the tool
    and after a marquee zoom, until a click, Esc, another tool or another
    sheet (Dec 8, Roger; Dec 29, Jon: "scroll button can stay zooming in and
    out on marquee"). Moving around meanwhile: drag the page (any direction,
    zoombox.drag_pans), Shift + wheel or a sideways swipe (left and right),
    or hold the wheel or Space and drag."""
    if view is None:
        return False
    return getattr(view, "tool", None) == "zoom" or \
        getattr(view, "_wheel_zoom_page", None) == getattr(view, "page", -1)


def drag_pans(view):
    """After a marquee zoom a left-drag on the page moves the sheet (a hand),
    in all four directions (Dec 29, Jon: zoomed in with the box there was no
    way to move left, right, up or down). Only once the box has zoomed in,
    not while Marquee Zoom is the tool (a drag there draws the next box)."""
    return view is not None and getattr(view, "tool", None) != "zoom" and \
        getattr(view, "_wheel_zoom_page", None) == getattr(view, "page", -1)


DRAG_SLOP = 4      # px: less than this is a click (ends wheel zooming)


def marquee_done(view):
    """A box zoom just happened: the wheel zooms from here, the page drags,
    the scrollbars show and (the first time) a note says so."""
    if view is None:
        return
    view._wheel_zoom_page = view.page
    win = view.window()
    tab = getattr(win, "_tab", None)
    for b in getattr(tab, "overlay", None) or ():
        try:
            b.flash()
        except Exception:                                 # noqa: BLE001
            pass
    if not getattr(win, "_marquee_tip_shown", False) and \
            hasattr(win, "_flash"):
        win._marquee_tip_shown = True
        win._flash(PAN_TIP)


PAN_TIP = ("Zoomed in. The mouse wheel zooms in and out; drag the page to "
           "move left, right, up or down (Shift + wheel moves sideways). "
           "Click the page or press Esc to scroll with the wheel again.")


def wheel_zoom_off(view):
    """Back to a scrolling wheel."""
    if view is not None:
        view._wheel_zoom_page = None


def wheel_zoom(win, ev, vp_pos):
    """Ctrl + wheel (or the plain wheel after a marquee zoom, wheel_zooms): zoom the window's sheet at `vp_pos` (viewport point). True
    if it was one (the caller then takes the event). Shift + wheel and
    sideways swipes are never a zoom without Ctrl."""
    import time
    if not ctrl_held(ev) and (sideways(ev) or
                              not wheel_zooms(getattr(win, "_view", None))):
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
