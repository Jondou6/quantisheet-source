"""Marquee Zoom and the wheel, and Search This PDF on the right-click menu.

Dec 8 (Roger): after a marquee zoom the plain wheel zooms in and out at the
pointer, until a click, Esc, another tool or another sheet. Dec 29 (Jon):
that left no way to move around the zoomed-in sheet. The wheel keeps
zooming; a drag on the page moves it left, right, up or down, and Shift +
wheel or a sideways swipe moves it left and right."""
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


def _hwheel(dx, mods=Qt.NoModifier):
    return QWheelEvent(QPointF(100, 100), QPointF(100, 100), QPoint(0, 0),
                       QPoint(dx, 0), Qt.NoButton, mods, Qt.NoScrollPhase,
                       False)


def _send_to_viewport(win, ev):
    """A wheel notch as the window gets it: over the scroll area's page."""
    vp = win._tab.viewport()
    if not win.eventFilter(vp, ev):
        win._tab.wheelEvent(ev)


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


@pytest.mark.parametrize("how", ["shift", "tilt"])
def test_after_a_marquee_zoom_the_sheet_moves_sideways(win, how,
                                                      monkeypatch):
    from app import pagestrip
    monkeypatch.setattr(pagestrip, "smooth_on", lambda: False)  # no glide
    v = win._view
    _marquee(win)
    QApplication.processEvents()
    h = win._tab.horizontalScrollBar()
    assert h.maximum() > 0                 # wider than the window
    h.setValue(h.maximum() // 2)
    start, z = h.value(), v.zoom
    win._wheel_zoom_t = 0.0
    ev = _wheel(-120, Qt.ShiftModifier) if how == "shift" else _hwheel(-120)
    _send_to_viewport(win, ev)
    assert h.value() > start and v.zoom == z
    ev = _wheel(120, Qt.ShiftModifier) if how == "shift" else _hwheel(120)
    _send_to_viewport(win, ev)
    assert h.value() == pytest.approx(start, abs=2)


def test_wheel_zooms_while_marquee_zoom_is_the_tool(win):
    v = win._view
    win.set_tool("zoom")
    z = v.zoom
    QApplication.sendEvent(v, _wheel(120))
    assert v.zoom == pytest.approx(z * 1.15)
    ev = _wheel(120, Qt.ShiftModifier)     # Shift still scrolls sideways
    v.wheelEvent(ev)
    assert not ev.isAccepted() and v.zoom == pytest.approx(z * 1.15)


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
    assert zoombox.wheel_zooms(v) and zoombox.drag_pans(v)
    z = v.zoom
    QApplication.sendEvent(v, _wheel(120))
    assert v.zoom == pytest.approx(z * 1.15)


def _drag(v, p0, p1, button=Qt.LeftButton):
    # screen points fixed up front, as a real mouse's are (the sheet moves
    # under it while dragging)
    g0, g1 = QPointF(v.mapToGlobal(p0)), QPointF(v.mapToGlobal(p1))
    QApplication.sendEvent(v, QMouseEvent(
        QEvent.MouseButtonPress, p0, g0, button, button, Qt.NoModifier))
    QApplication.sendEvent(v, QMouseEvent(
        QEvent.MouseMove, p1, g1, Qt.NoButton, button, Qt.NoModifier))
    QApplication.sendEvent(v, QMouseEvent(
        QEvent.MouseButtonRelease, p1, g1, button, Qt.NoButton,
        Qt.NoModifier))


def _middle_of_scroll(win):
    QApplication.processEvents()
    h, b = win._tab.horizontalScrollBar(), win._tab.verticalScrollBar()
    h.setValue(h.maximum() // 2)
    b.setValue(b.value() + 200)
    return h, b


@pytest.mark.parametrize("dx,dy", [(-60, 0), (60, 0), (0, -60), (0, 60),
                                   (-40, -50)])
def test_drag_moves_the_sheet_after_a_marquee_zoom(win, dx, dy):
    """Dec 29 (Jon): zoomed in with the box, drag the page to move left,
    right, up or down; the wheel keeps zooming."""
    v = win._view
    _marquee(win)
    h, b = _middle_of_scroll(win)
    h0, b0, z = h.value(), b.value(), v.zoom
    p0 = QPointF(400, 400)
    _drag(v, p0, p0 + QPointF(dx, dy))
    assert h.value() == pytest.approx(h0 - dx, abs=1)
    assert b.value() == pytest.approx(b0 - dy, abs=1)
    assert v.zoom == z and v.page == 0
    assert zoombox.wheel_zooms(v)          # still zooming after a drag
    win._wheel_zoom_t = 0.0
    QApplication.sendEvent(v, _wheel(120))
    assert v.zoom == pytest.approx(z * 1.15)


def test_a_click_without_dragging_ends_wheel_zooming(win):
    v = win._view
    _marquee(win)
    _drag(v, QPointF(400, 400), QPointF(401, 401))
    assert not zoombox.wheel_zooms(v) and not zoombox.drag_pans(v)


def test_no_drag_pan_while_marquee_zoom_is_the_tool(win):
    v = win._view
    win.set_tool("zoom")
    assert zoombox.wheel_zooms(v) and not zoombox.drag_pans(v)


def test_marquee_zoom_says_how_to_move_around(win, monkeypatch):
    said = []
    monkeypatch.setattr(win, "_flash", lambda t, *a, **k: said.append(t))
    win._marquee_tip_shown = False
    _marquee(win)
    assert said and "Shift" in said[-1] and "drag" in said[-1]


def test_middle_drag_pans_after_a_marquee_zoom(win):
    v = win._view
    _marquee(win)
    h, b = _middle_of_scroll(win)
    h0, b0 = h.value(), b.value()
    _drag(v, QPointF(200, 200), QPointF(150, 160), Qt.MiddleButton)
    assert h.value() > h0 and b.value() > b0
    assert zoombox.wheel_zooms(v)


@pytest.mark.parametrize("how", ["click", "esc", "tool", "sheet"])
def test_the_wheel_scrolls_again_after(win, how):
    v = win._view
    _marquee(win)
    assert zoombox.wheel_zooms(v)
    if how == "click":
        _drag(v, QPointF(50, 50), QPointF(50, 50))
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
