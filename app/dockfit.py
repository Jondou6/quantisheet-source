"""The bottom panels (Markups List, Quantities, Estimate...) at a usable
height (stress test, Dec 5).

They start closed, so the window's first size for them never took and
they opened about two rows high. And a drag on a panel's title bar pulled
it off the window into a floating box, which an everyday user rarely
means and can't easily undo. Now a bottom panel opens at about a third
of the window, and stays docked: it can still be closed, or moved to
another side of the window.
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDockWidget

SHARE = 0.3              # of the window's height
LEAST = 260              # pixels


def want_height(win):
    return max(LEAST, int(win.height() * SHARE))


def fit(win, dock):
    """Give `dock` a usable height when it opened squeezed."""
    if dock.isFloating() or not dock.isVisible():
        return False
    want = want_height(win)
    if dock.height() >= 0.8 * want:
        return False
    win.resizeDocks([dock], [want], Qt.Vertical)
    return True


def install(win):
    for d in win._bottom_docks():
        d.setFeatures(d.features() & ~QDockWidget.DockWidgetFloatable)
        d.visibilityChanged.connect(
            lambda vis, dd=d: vis and QTimer.singleShot(
                0, lambda: fit(win, dd)))
