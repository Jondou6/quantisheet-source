"""Dec 8 (Roger, reading a spec book): after a marquee zoom the plain mouse
wheel zooms in and out at the pointer, until a click, Esc, another tool or
another sheet; and the right-click menu has Search This PDF."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz                                                    # noqa: E402
import pytest                                                  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt         # noqa: E402
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication                     # noqa: E402

from app import viewsearch, zoombox                            # noqa: E402

from test_gui import win, qapp                                 # noqa: E402,F401


def _wheel(dy, mods=Qt.NoModifier):
    return QWheelEvent(QPointF(100, 100), QPointF(100, 100), QPoint(0, 0),
                       QPoint(0, dy), Qt.NoButton, mods, Qt.NoScrollPhase,
                       False)


def _marquee(win):
    """Pick Marquee Zoom and drag a box over part of sheet 1."""
    v = win._view
    win.set_tool("zoom")
    v.commit_rect("zoom", fitz.Rect(100, 100, 300, 250))
    QApplication.processEvents()


def test_wheel_zooms_after_a_marquee_zoom(win):
    v = win._view
    _marquee(win)
    assert v.tool is None                  # the tool still drops off
    z = v.zoom
    win._wheel_zoom_t = 0.0
    QApplication.sendEvent(v, _wheel(120))
    assert v.zoom == pytest.approx(z * 1.15)
    QApplication.sendEvent(v, _wheel(-120))
    QApplication.sendEvent(v, _wheel(-120))
    assert v.zoom == pytest.approx(z / 1.15, rel=1e-3)
    assert v.page == 0                     # never a page turn


def test_wheel_zooms_while_marquee_zoom_is_the_tool(win):
    v = win._view
    win.set_tool("zoom")
    z = v.zoom
    QApplication.sendEvent(v, _wheel(120))
    assert v.zoom == pytest.approx(z * 1.15)


def test_right_drag_marquee_also_lets_the_wheel_zoom(win):
    v = win._view
    for t, pt in ((QEvent.MouseButtonPress, QPointF(100, 100)),
                  (QEvent.MouseMove, QPointF(300, 260)),
                  (QEvent.MouseButtonRelease, QPointF(300, 260))):
        btn = Qt.RightButton if t != QEvent.MouseMove else Qt.NoButton
        btns = Qt.NoButton if t == QEvent.MouseButtonRelease else \
            Qt.RightButton
        QApplication.sendEvent(v, QMouseEvent(t, pt, pt, btn, btns,
                                              Qt.NoModifier))
    assert zoombox.wheel_zooms(v)
    z = v.zoom
    QApplication.sendEvent(v, _wheel(120))
    assert v.zoom == pytest.approx(z * 1.15)


@pytest.mark.parametrize("how", ["click", "esc", "tool", "sheet"])
def test_the_wheel_scrolls_again_after(win, how):
    v = win._view
    _marquee(win)
    assert zoombox.wheel_zooms(v)
    if how == "click":
        pt = QPointF(50, 50)
        QApplication.sendEvent(v, QMouseEvent(
            QEvent.MouseButtonPress, pt, pt, Qt.LeftButton, Qt.LeftButton,
            Qt.NoModifier))
        QApplication.sendEvent(v, QMouseEvent(
            QEvent.MouseButtonRelease, pt, pt, Qt.LeftButton, Qt.NoButton,
            Qt.NoModifier))
    elif how == "esc":
        QApplication.sendEvent(v, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape,
                                            Qt.NoModifier))
    elif how == "tool":
        win.set_tool("select_text")
    else:
        win._go_page(1)
    assert not zoombox.wheel_zooms(v)
    win._wheel_zoom_t = 0.0
    z = v.zoom
    ev = _wheel(-120)
    v.wheelEvent(ev)
    assert not ev.isAccepted() and v.zoom == z   # left to the scroll area


def test_plain_wheel_without_a_marquee_is_unchanged(win):
    v = win._view
    assert not zoombox.wheel_zooms(v)
    ev = _wheel(-120)
    v.wheelEvent(ev)
    assert not ev.isAccepted()


# ---- Search This PDF on the right-click menu -----------------------------------

def _labels(m):
    return [a.text() for a in m.actions() if a.text()]


def test_right_click_menu_has_search_this_pdf(win):
    v = win._view
    v._menu_pt = fitz.Point(1500, 1100)      # blank paper
    win._menu_no_exec = True
    m = win._view_menu(QPoint(10, 10))
    labels = _labels(m)
    assert labels[0] == "Search This PDF…\tCtrl+F"
    assert "Marquee Zoom" in labels
    m.actions()[0].trigger()
    assert win.search.isVisibleTo(win)


def test_right_click_on_a_word_searches_for_it(win):
    v = win._view
    v._menu_pt = fitz.Point(60, 95)          # on "General"
    win._menu_no_exec = True
    m = win._view_menu(QPoint(10, 10))
    first = m.actions()[0]
    assert first.text() == "Search This PDF for “General”"
    first.trigger()
    QApplication.processEvents()
    assert win.search.edit.text() == "General"
    assert win.search.hits                   # found and listed
    assert v.search_current is not None


def test_selected_text_wins_over_the_word(win, monkeypatch):
    v = win._view
    monkeypatch.setattr(type(v), "selected_text",
                        lambda self: "SAMPLE  PLAN\n")
    v._menu_pt = fitz.Point(60, 95)
    assert viewsearch.term_at(v) == "SAMPLE PLAN"
    monkeypatch.setattr(type(v), "selected_text", lambda self: "x" * 200)
    assert viewsearch.term_at(v) == ""      # a paragraph is no search


def test_markup_menu_ends_with_search_this_pdf(win, monkeypatch):
    from PySide6.QtWidgets import QMenu
    v = win._view
    v.commit_rect("add_rect", fitz.Rect(100, 100, 200, 200))
    a = v.annot_at(fitz.Point(100, 150))
    assert a is not None
    v.select(a)
    seen = {}

    class Menu(QMenu):
        def exec(self, *a):
            seen["m"] = _labels(self)
    monkeypatch.setattr("app.viewer.QMenu", Menu)
    v._context_menu(QPoint(10, 10))
    assert seen["m"][-1] == "Search This PDF…\tCtrl+F"
