"""Dec 16 (Jon via chief): more room for the drawing - about 90% of the
window, every change one click away (View > Screen Space) - and
scrolling like a PDF reader (continuous, smooth, Space-drag pan)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz                                                    # noqa: E402
import pytest                                                  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt         # noqa: E402
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication                     # noqa: E402

from app import pagestrip, ribbon, roomy, settings             # noqa: E402

from test_gui import win as _win, qapp                         # noqa: E402,F401


@pytest.fixture
def win(_win, qapp, tmp_path):
    """The window, shown, on a six-sheet set."""
    path = str(tmp_path / "six.pdf")
    d = fitz.open()
    for i in range(6):
        p = d.new_page(width=792, height=612)
        p.insert_text((40, 60), f"SHEET {i + 1}", fontsize=24)
    d.save(path)
    _win.resize(1600, 950)
    _win.show()
    assert _win.open_path(path)
    _pump(qapp)
    return _win


def _pump(qapp, n=6):
    for _ in range(n):
        qapp.processEvents()


def _wheel(dy, mods=Qt.NoModifier, pixel=QPoint(0, 0), dx=0):
    return QWheelEvent(QPointF(200, 200), QPointF(200, 200), pixel,
                       QPoint(dx, dy), Qt.NoButton, mods, Qt.NoScrollPhase,
                       False)


# ---- room for the drawing ---------------------------------------------------------

def test_the_drawing_gets_most_of_the_window(win, qapp):
    while win.tabs.count() > 1:               # one PDF: no tab row
        win.tabs.removeTab(0)
    _pump(qapp)
    vp = win._scroll.viewport()
    share = vp.width() * vp.height() / (win.width() * win.height())
    # 0.43 with the old defaults; 0.86 with the slim ribbon, 0.83 with
    # the compact tiles (Dec 17, the default)
    assert share >= 0.82, share
    # no scrollbar gutter: the page reaches the window's edge
    assert vp.width() >= win._scroll.width() - 2
    assert not win.quick_bar.isVisible()
    assert not win.layouts.rail.isVisible()
    assert not win.props_dock.isVisible()


def test_properties_comes_and_goes_with_the_tool(win, qapp):
    pa = win.screen_space.props
    win.set_tool("add_cloud")
    pa.check()
    assert win.props_dock.isVisible()
    win.set_tool(None)
    pa.check()
    assert not win.props_dock.isVisible()
    # pinned: stays
    pa.pin_action.setChecked(True)
    assert win.props_dock.isVisible()
    win.set_tool("add_rect")
    pa.check()
    win.set_tool(None)
    pa.check()
    assert win.props_dock.isVisible()
    assert settings.get("props_pinned") is True
    pa.pin_action.setChecked(False)
    pa.check()
    assert not win.props_dock.isVisible()


def test_properties_opened_by_hand_stays_and_closed_by_hand_stays_shut(
        win, qapp):
    pa = win.screen_space.props
    win.props_dock.toggleViewAction().trigger()   # View > Properties
    pa.check()
    assert win.props_dock.isVisible()     # Select, but opened by hand
    win.set_tool("add_cloud")
    pa.check()
    win.props_dock.hide()                 # closed by hand while drawing
    pa.check()
    assert not win.props_dock.isVisible()
    win.set_tool("add_rect")              # the next tool brings it back
    pa.check()
    assert win.props_dock.isVisible()


def test_properties_shown_by_something_else_goes_with_select(win, qapp):
    """Dec 17 (Jon: Properties doesn't need to come up at start): a show
    that wasn't the person's own (a layout, a panel stack) doesn't stick."""
    pa = win.screen_space.props
    win.set_tool(None)
    pa.check()
    win.props_dock.show()
    pa.check()
    assert not win.props_dock.isVisible()


def test_every_bar_comes_back_from_the_menu(win, qapp):
    ss = win.screen_space
    ss.quick_action.setChecked(True)
    assert win.quick_bar.isVisible() and settings.get("quick_bar_on")
    ss.side.action.setChecked(False)
    assert not ss.side.bar.isVisible()
    ss.tabs_action.setChecked(True)
    assert not win.tabs.tabBarAutoHide()
    ss.default_layout()
    assert not win.quick_bar.isVisible() and ss.side.bar.isVisible()
    assert win.tabs.tabBarAutoHide()
    titles = [a.text() for a in ss.menu.actions()]
    for want in ("Full Screen", "Quick Bar", "Keep Properties Open",
                 "Continuous Scrolling", "Smooth Scrolling",
                 "Ribbon", "Save Layout…",
                 "Everything Showing"):
        assert want in titles
    assert ss.menu in [a.menu() for a in win._view_menu_bar.actions()]


def test_side_tabs_open_one_panel_at_a_time(win, qapp):
    side = win.screen_space.side
    by = {b.title: b for b in side.tabs}
    assert set(by) >= {"Pages", "Takeoff", "Bookmarks", "All Tools"}
    assert not win.thumb_dock.isVisible()
    side.clicked(by["Pages"])
    _pump(qapp)
    assert win.thumb_dock.isVisible()
    side.clicked(by["Takeoff"])
    _pump(qapp)
    assert win.takeoff_dock.isVisible() and not win.thumb_dock.isVisible()
    side.clicked(by["Takeoff"])
    _pump(qapp)
    assert not win.takeoff_dock.isVisible()


def test_side_tabs_bold_rounded_buttons_open_one_filled_green(win, qapp):
    """Dec 18 (Jon: "these should be bold fonts and look more like a tab
    ... modern tab buttons ... keep with the apple theme"): bold labels,
    each tab a rounded button, the open one filled with the app's green."""
    from PySide6.QtGui import QColor, QFont
    from app import theme
    side = win.screen_space.side
    by = {b.title: b for b in side.tabs}
    t = by["Takeoff"]
    assert t.label_font().weight() == QFont.Bold
    side.clicked(t)
    _pump(qapp)
    assert t.isChecked()
    img = t.grab().toImage()
    mid = QColor(img.pixel(img.width() // 2, 6))
    assert mid.name() == QColor(theme.color("accent")).name()
    off = by["Bookmarks"].grab().toImage()
    assert QColor(off.pixel(off.width() // 2, 6)).name() != mid.name()
    side.clicked(t)
    _pump(qapp)


def test_ribbon_compact_tiles_by_default_slim_and_large_on_the_menu(
        win, qapp):
    """Dec 17 (Jon: "I like all the buttons before ... bring the ribbon
    up, not as big but still legible"): the green tiles are back, smaller,
    with no group captions; Slim and Large Tiles are under View > Screen
    Space > Ribbon."""
    rb = win.ribbon
    ss = win.screen_space
    assert ribbon.style() == "compact" and not ribbon.slim()
    compact_h = rb.stack.height()
    b = next(iter(win.findChildren(ribbon.RibbonButton)))
    assert b.toolButtonStyle() == Qt.ToolButtonTextUnderIcon
    g = next(iter(win.findChildren(ribbon.RibbonGroup)))
    assert g.caption.isHidden() and g.toolTip()
    ss.ribbon_actions["tiles"].trigger()
    _pump(qapp)
    assert settings.get("ribbon_style") == "tiles"
    tiles_h = rb.stack.height()
    assert tiles_h >= compact_h + 40         # the full size: much taller
    ss.ribbon_actions["slim"].trigger()
    _pump(qapp)
    assert ribbon.slim() and rb.stack.height() < compact_h
    assert b.height() <= ribbon.SLIM_H + 2
    ss.ribbon_actions["compact"].trigger()
    _pump(qapp)
    assert rb.stack.height() == compact_h
    assert ss.ribbon_actions["compact"].isChecked()


def test_takeoff_tab_alone_opens_no_side_panel(win, qapp):
    """Dec 17 (Jon): side panels come up only for what needs them."""
    win.ribbon.show_page("Takeoff")
    _pump(qapp)
    assert not win.chest_dock.isVisible()
    assert not win.props_dock.isVisible()
    win.ribbon.show_page("Home")
    _pump(qapp)
    assert not win.chest_dock.isVisible()


def test_double_click_on_a_tab_folds_the_ribbon(win, qapp):
    rb = win.ribbon
    tab = rb.pages["Home"].tab_button
    ev = QMouseEvent(QEvent.MouseButtonDblClick, QPointF(5, 5),
                     QPointF(5, 5), Qt.LeftButton, Qt.LeftButton,
                     Qt.NoModifier)
    QApplication.sendEvent(tab, ev)
    assert rb.collapsed and not rb.stack.isVisible()
    QApplication.sendEvent(tab, ev)
    assert not rb.collapsed


# ---- opening ------------------------------------------------------------------------

def test_opens_at_fit_width_or_the_last_zoom(win, qapp, tmp_path):
    v = win._view
    vp = win._scroll.viewport()
    assert abs(v.width() - (vp.width() - 24)) <= 2           # Fit Width
    settings.set("open_zoom", "last")
    v.set_zoom(0.5)
    path = str(tmp_path / "two.pdf")
    d = fitz.open()
    d.new_page()
    d.new_page()
    d.save(path)
    win.open_path(path)
    _pump(qapp)
    assert win._view is not v and win._view.zoom == pytest.approx(0.5)


# ---- continuous scrolling -------------------------------------------------------------

def test_pages_scroll_one_after_another_without_snapping(win, qapp):
    st = win._tab.strip
    bar = win._tab.verticalScrollBar()
    v = win._view
    assert st.continuous()
    assert st.height() > 5 * v.height()             # every page in the strip
    assert v.page == 0
    vp = win._scroll.viewport()
    # scroll until page 3 crosses the middle of the window: the live page
    # moves there and nothing jumps
    target = st.page_rect(2).top() - vp.height() // 2 + 40
    bar.setValue(target)
    _pump(qapp)
    assert v.page == 2 and bar.value() == target
    assert v.pos().y() == st.page_rect(2).top()
    assert win._tab.page_label() == "Page 3 / 6"


def test_page_jumps_land_at_the_page_top(win, qapp):
    st = win._tab.strip
    bar = win._tab.verticalScrollBar()
    win.page_nav.go(4)
    _pump(qapp)
    assert win._view.page == 4
    assert bar.value() == st.page_rect(4).top() - pagestrip.GAP
    win._go_page(1)
    _pump(qapp)
    assert bar.value() == st.page_rect(1).top() - pagestrip.GAP


def test_the_live_page_stays_while_drawing(win, qapp):
    v = win._view
    v._pts = [fitz.Point(10, 10)]              # a polyline under way
    bar = win._tab.verticalScrollBar()
    bar.setValue(win._tab.strip.page_rect(3).top())
    _pump(qapp)
    assert v.page == 0
    v._pts = []


def test_one_wheel_notch_is_about_three_lines(win, qapp, monkeypatch):
    monkeypatch.setattr(QApplication, "wheelScrollLines", staticmethod(
        lambda: 3))
    settings.set("smooth_scroll", False)
    bar = win._tab.verticalScrollBar()
    bar.setValue(100)
    QApplication.sendEvent(win._scroll.viewport(), _wheel(-120))
    assert bar.value() == 100 + 3 * pagestrip.LINE_PX
    # Shift+wheel goes sideways
    win._view.set_zoom(win._view.zoom * 3)
    _pump(qapp)
    h = win._tab.horizontalScrollBar()
    h.setValue(0)
    QApplication.sendEvent(win._scroll.viewport(),
                           _wheel(-120, Qt.ShiftModifier))
    assert h.value() > 0


def test_smooth_wheel_eases_to_the_same_place(win, qapp):
    settings.set("smooth_scroll", True)
    bar = win._tab.verticalScrollBar()
    bar.setValue(0)
    lines = QApplication.wheelScrollLines()
    QApplication.sendEvent(win._scroll.viewport(), _wheel(-120))
    QApplication.sendEvent(win._scroll.viewport(), _wheel(-120))
    import time
    end = time.time() + 2
    while time.time() < end and win._tab._anim is not None:
        qapp.processEvents()
    assert bar.value() == 2 * lines * pagestrip.LINE_PX


def test_trackpad_pixels_scroll_directly(win, qapp):
    bar = win._tab.verticalScrollBar()
    bar.setValue(500)
    QApplication.sendEvent(win._scroll.viewport(),
                           _wheel(-30, pixel=QPoint(0, -37)))
    assert bar.value() == 537


def test_ctrl_wheel_still_zooms(win, qapp):
    v = win._view
    before = v.zoom
    QApplication.sendEvent(win._scroll.viewport(),
                           _wheel(120, Qt.ControlModifier))
    assert v.zoom == pytest.approx(before * 1.15)


def test_space_drag_pans_and_a_tap_still_repeats_the_tool(win, qapp):
    v = win._view
    v.set_zoom(v.zoom * 3)
    _pump(qapp)
    bar = win._tab.verticalScrollBar()
    bar.setValue(400)
    rep = []
    v.repeat_tool.connect(lambda: rep.append(1))
    press = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, " ")
    release = QKeyEvent(QEvent.KeyRelease, Qt.Key_Space, Qt.NoModifier, " ")
    QApplication.sendEvent(v, press)
    down = QMouseEvent(QEvent.MouseButtonPress, QPointF(300, 300),
                       v.mapToGlobal(QPointF(300, 300)), Qt.LeftButton,
                       Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(v, down)
    move = QMouseEvent(QEvent.MouseMove, QPointF(300, 200),
                       v.mapToGlobal(QPointF(300, 200)), Qt.NoButton,
                       Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(v, move)
    up = QMouseEvent(QEvent.MouseButtonRelease, QPointF(300, 200),
                     v.mapToGlobal(QPointF(300, 200)), Qt.LeftButton,
                     Qt.NoButton, Qt.NoModifier)
    QApplication.sendEvent(v, up)
    QApplication.sendEvent(v, release)
    assert bar.value() == 500                       # dragged up 100 px
    assert rep == []                                # a drag, not a tap
    QApplication.sendEvent(v, press)
    QApplication.sendEvent(v, release)
    assert rep == [1]


def test_single_page_mode_is_one_click_back(win, qapp):
    win.screen_space.cont_action.setChecked(False)
    st = win._tab.strip
    assert not st.continuous()
    assert st.size() == win._view.size()
    assert settings.get("scroll_mode") == "single"
    win.screen_space.cont_action.setChecked(True)
    assert st.continuous()


# ---- full screen and layouts --------------------------------------------------------------

def test_f11_shows_only_the_drawing_and_comes_back(win, qapp):
    ss = win.screen_space
    rb = win._ribbon_bar
    assert rb.isVisible() and win.statusBar().isVisible()
    ss.toggle_full_screen()
    _pump(qapp)
    assert ss.is_full_screen()
    assert not rb.isVisible() and not win.statusBar().isVisible()
    assert not ss.side.bar.isVisible()
    ss.toggle_full_screen()
    _pump(qapp)
    assert not ss.is_full_screen()
    assert rb.isVisible() and win.statusBar().isVisible()
    assert ss.side.bar.isVisible()


def test_saved_layouts_come_back(win, qapp):
    ss = win.screen_space
    ss.quick_action.setChecked(True)
    win.toggle_bottom_panels(True)
    assert ss.save_layout("Estimating")
    ss.default_layout()
    assert not win.quick_bar.isVisible()
    assert not win.markups_dock.isVisible()
    assert ss.load_layout("Estimating")
    _pump(qapp)
    assert win.quick_bar.isVisible()
    assert win.markups_dock.isVisible()
    assert "Estimating" in settings.get("saved_layouts")
    assert ss.delete_layout("Estimating")
    assert not ss.load_layout("Estimating")


def test_the_web_version_has_its_share():
    """Fit Width on open, panels closed, thin bars, the page number while
    scrolling and Space-drag pan (web-space.js; tried in a browser by
    tools/web_test/space_run.js)."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                    "tools"))
    import build_web_app
    assert "web-space.js" in build_web_app.SCRIPTS
    src = open(os.path.join(os.path.dirname(__file__), "..", "web_app",
                            "web-space.js"), encoding="utf-8").read()
    for want in ('"defaultZoomValue", "page-width"', '"sidebarViewOnLoad", 0',
                 "qsPageTip", "scrollbar-width:thin", '"Space"'):
        assert want in src


def test_one_click_between_tiles_and_slim(win, qapp):
    """Dec 17 (Jon): a button at the right end of the ribbon's bar flips
    between the compact tiles and the slim row."""
    rb = win.ribbon
    assert not rb.size_button.isChecked()
    rb.size_button.click()
    _pump(qapp)
    assert ribbon.slim() and rb.size_button.isChecked()
    assert win.screen_space.ribbon_actions["slim"].isChecked()
    rb.size_button.click()
    _pump(qapp)
    assert ribbon.style() == "compact" and not rb.size_button.isChecked()
    win.screen_space.ribbon_actions["slim"].trigger()
    assert rb.size_button.isChecked()
    win.screen_space.set_ribbon("compact")


def test_toggle_resizes_the_ribbon_with_no_pdf_open(qapp):
    """Dec 17 (chief, Windows 1.1.68): on the empty start window the
    toggle changed the button but not the ribbon's height."""
    import time
    from app.main_window import MainWindow
    settings.set("ribbon_style", "compact")
    w = MainWindow()
    w.resize(1400, 900)
    w.show()
    for _ in range(10):
        qapp.processEvents()
        time.sleep(0.01)
    assert w.tabs.count() == 0 or w._view is None
    bar = w._ribbon_bar
    tall = bar.height()
    size = w.size()
    for _ in range(3):              # chief's second check: the window
        w.ribbon.size_button.click()    # shrank to its title bar
        qapp.processEvents()
        assert ribbon.slim()
        assert bar.height() < tall - 20
        assert w.size() == size
        w.ribbon.size_button.click()
        qapp.processEvents()
        assert abs(bar.height() - tall) <= 1
        assert w.size() == size
    # a check flipped without a click (Windows UI Automation's Toggle)
    w.ribbon.size_button.setChecked(True)
    qapp.processEvents()
    assert ribbon.slim() and bar.height() < tall - 20
    w.ribbon.size_button.setChecked(False)
    qapp.processEvents()
    assert ribbon.style() == "compact" and abs(bar.height() - tall) <= 1
    assert w.size() == size
    w.close()
    w.deleteLater()
    qapp.processEvents()


def test_picking_count_opens_the_tool_chest(win, qapp, monkeypatch):
    """Chief's recheck (Dec 17): the Tool Chest comes up for a takeoff tool.
    Count asks what is being counted first; cancelled, no tool is on, the
    chest stays shut and the tile shows no ring that reads as "on"."""
    from PySide6.QtWidgets import QInputDialog
    win.ribbon.show_page("Takeoff")
    _pump(qapp)
    assert not win.chest_dock.isVisible()
    answer = [("", False)]
    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda *a, **k: answer[0]))
    btn = next(b for b in win.ribbon.pages["Takeoff"].findChildren(
        ribbon.RibbonButton) if b._plain() == "Count")
    btn.setFocus(Qt.MouseFocusReason)
    btn.click()
    _pump(qapp)
    assert win._view.tool is None and not btn.isChecked()
    assert not win.chest_dock.isVisible()
    assert not btn._states()[3]                      # no focus ring
    answer[0] = ("Outlets", True)
    btn.click()
    _pump(qapp)
    assert win._view.tool == "count" and btn.isChecked()
    assert win.chest_dock.isVisible()
    win.set_tool("measure_length", ask=False)
    _pump(qapp)
    assert win.chest_dock.isVisible()
    win.set_tool(None)
    _pump(qapp)
    assert not win.chest_dock.isVisible()


def test_large_tiles_from_ctrl_k(win, qapp):
    """View > Screen Space > Ribbon > Large Tiles is one Ctrl+K away."""
    rb = win.ribbon
    compact_h = rb.stack.height()
    dlg = win.command_search(show=False)
    dlg.input.setText("large tiles")
    assert dlg.list.count() >= 1
    dlg.run(dlg.list.item(0))
    _pump(qapp)
    assert ribbon.style() == "tiles"
    assert rb.stack.height() >= compact_h + 40
    g = next(iter(win.findChildren(ribbon.RibbonGroup)))
    assert not g.caption.isHidden()                  # group names back
    dlg = win.command_search(show=False)
    dlg.input.setText("compact tiles")
    dlg.run(dlg.list.item(0))
    _pump(qapp)
    assert ribbon.style() == "compact" and rb.stack.height() == compact_h
