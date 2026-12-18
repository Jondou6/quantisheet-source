"""More room for the drawing (Dec 16, Jon via chief).

Goal: the drawing gets about 90% of the window, as in the leading PDF and
takeoff programs, with every piece one click away and every choice undoable
(View › Screen Space).

    Properties     hidden until it's needed: it slides in when a markup or
                   takeoff tool is picked or a markup is selected, and goes
                   again on Select. "Keep Properties Open" pins it.
    Quick bar      off unless turned on (View › Screen Space › Quick Bar).
    Tool rail      the left icon column (it repeats the ribbon) is off in
                   the ribbon layout unless turned on.
    Side panels    Pages, Takeoff, Bookmarks, Documents, Sets and All Tools
                   start closed, each one a slim tab on the left edge; a
                   click opens that panel, another click closes it. The
                   Takeoff panel opens itself when a job has takeoff.
    Doc tabs       the tab row hides while one document is open.
    Opening        a PDF opens at Fit Width (or Fit Page, or the last zoom).
    Full screen    F11: only the drawing; F11 or Esc comes back.
    Layouts        Save Layout… keeps panels and bars under a name; Default
                   Layout and Everything Showing put things back.

Settings (all restorable from the menu): props_auto, props_pinned,
quick_bar_on, tool_rail_on, side_tabs, doc_tabs_always, open_zoom,
last_zoom, saved_layouts, scroll_mode and smooth_scroll (pagestrip),
ribbon_style (ribbon).
"""
import base64
import logging

from PySide6.QtCore import QByteArray, QEasingCurve, QRectF, QSize, Qt, \
    QTimer, QVariantAnimation
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, \
    QFontMetrics, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QDockWidget, QInputDialog, QMenu, QToolBar,
                               QToolButton)

from . import settings

log = logging.getLogger(__name__)

# tools that don't draw anything: Properties stays out of the way
PLAIN_TOOLS = frozenset({None, "select_text", "zoom", "snapshot", "crop",
                         "viewport", "edit_text"})
SIDE_LEFT = ("Pages", "Takeoff", "Bookmarks", "Documents", "Sets",
             "All Tools")
SLIDE_MS = 160
OPEN_ZOOMS = (("fit_width", "Fit Width"), ("fit_page", "Fit Page"),
              ("last", "Last Zoom Used"))


def _on(key, default):
    return bool(settings.get(key, default))


# ---- Properties: in when needed, out on Select -----------------------------

class PropsAuto:
    def __init__(self, win):
        self.win = win
        self.dock = win.props_dock
        self._auto_shown = False
        self._changing = False
        self._dismissed = None           # the moment the user closed it
        self._last = None
        self._anim = None
        self.pin_action = QAction("Keep Properties Open", win)
        self.pin_action.setCheckable(True)
        self.pin_action.setChecked(_on("props_pinned", False))
        self.pin_action.setToolTip("Keep the Properties panel showing all "
                                   "the time, instead of only while a "
                                   "markup tool or a markup is picked")
        self.pin_action.toggled.connect(self.set_pinned)
        self.auto_action = QAction("Show Properties Only When Needed", win)
        self.auto_action.setCheckable(True)
        self.auto_action.setChecked(_on("props_auto", True))
        self.auto_action.toggled.connect(self.set_auto)
        self.dock.visibilityChanged.connect(self._seen)
        # opened by hand = the View menu's Properties (or its key); any
        # other show (a panel stack, a layout) is not a choice to keep it
        self.dock.toggleViewAction().triggered.connect(self._hand)
        self._timer = QTimer(win)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.check)
        self._timer.start()
        if not self.pinned() and self.auto():
            self._set_visible(False, animate=False)

    def auto(self):
        return self.auto_action.isChecked()

    def pinned(self):
        return self.pin_action.isChecked()

    def wanted(self):
        """(want it, what's going on) for the page on screen."""
        v = getattr(self.win, "_view", None)
        if v is None:
            return False, None
        tool = getattr(v, "tool", None)
        sel = getattr(v, "selected", None)
        multi = getattr(v, "multi", None) or []
        key = (id(v), tool, id(sel) if sel is not None else None,
               len(multi))
        return (tool not in PLAIN_TOOLS or sel is not None or
                bool(multi)), key

    def check(self):
        if self.pinned():
            if self.dock.isHidden():
                self._set_visible(True)
            return
        if not self.auto():
            return
        want, key = self.wanted()
        if key == self._last:
            return
        self._last = key
        if want:
            if self.dock.isHidden() and key != self._dismissed:
                self._auto_shown = True
                self._set_visible(True)
        elif self._auto_shown and not self.dock.isHidden():
            self._set_visible(False)

    def _seen(self, _vis):
        if self._changing:
            return
        if self.dock.isHidden():
            # closed by hand: not back until the tool or selection changes
            self._dismissed = self._last
            self._auto_shown = False
        else:
            # not asked for (the View menu's own action, which runs after
            # this, says when it was): goes again with Select
            self._auto_shown = True
            self._last = None            # look again on the next tick

    def _hand(self, on):
        # Qt shows the dock before this runs: count that show as by hand
        if on and not self.dock.isHidden():
            self._auto_shown = False

    def _set_visible(self, on, animate=True):
        self._changing = True
        try:
            if not on:
                if self._anim is not None:
                    self._anim.stop()
                    self._anim = None
                self.dock.hide()
                return
            self.dock.show()
            self.dock.raise_()
        finally:
            self._changing = False
        if animate and self.win.isVisible():
            self._slide_in()

    def _slide_in(self):
        """A short slide from the right edge (the window keeps its size)."""
        w = self.win
        width = max(220, int(settings.get("props_width", 260) or 260))
        a = QVariantAnimation(w)
        a.setDuration(SLIDE_MS)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.setStartValue(40)
        a.setEndValue(width)

        def step(val):
            if not self.dock.isHidden():
                w.resizeDocks([self.dock], [int(val)], Qt.Horizontal)
        a.valueChanged.connect(step)
        self._anim = a
        a.start()

    def set_pinned(self, on):
        settings.set("props_pinned", bool(on))
        self._last = None
        if on:
            self._set_visible(True)
        else:
            self._auto_shown = True      # back to coming and going
            self.check()

    def set_auto(self, on):
        settings.set("props_auto", bool(on))
        self._last = None
        if not on:
            self._set_visible(True, animate=False)
        else:
            self._auto_shown = True
            self.check()


# ---- the slim tabs on the left edge ----------------------------------------

class SideTab(QToolButton):
    """A tab on the left edge with its label written bottom to top.

    Dec 18 (Jon: "these should be bold fonts and look more like a tab ...
    modern tab buttons ... keep with the apple theme"): each tab is a
    rounded button in its own right, with a bold label. The open one
    is filled with the app's green with white text and a soft shadow,
    like the selected item of a macOS sidebar or segmented control."""

    RADIUS = 8

    def __init__(self, title, dock, parent=None):
        super().__init__(parent)
        self.setObjectName("SideTab")
        self.dock = dock
        self.title = title
        self.setCheckable(True)
        self.setToolTip(f"{title} panel")
        self.setAccessibleName(f"{title} panel tab")
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoRaise(True)

    def label_font(self):
        f = QFont(self.font())
        f.setWeight(QFont.Bold)
        return f

    def sizeHint(self):
        fm = QFontMetrics(self.label_font())
        return QSize(fm.height() + 18, fm.horizontalAdvance(self.title) + 30)

    def minimumSizeHint(self):
        return self.sizeHint()

    def enterEvent(self, ev):
        super().enterEvent(ev)
        self.update()

    def leaveEvent(self, ev):
        super().leaveEvent(ev)
        self.update()

    def paintEvent(self, _ev):
        from . import theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        hot = self.underMouse()
        dark = theme.is_dark()
        r = QRectF(self.rect()).adjusted(4, 2, -4, -2)
        rad = self.RADIUS
        if on:
            # a soft shadow under the lifted tab
            for grow, alpha in ((1.5, 30 if dark else 16),
                                (0.5, 50 if dark else 26)):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(r.adjusted(-grow, -grow + 1, grow,
                                             grow + 1), rad + grow, rad + grow)
            fill = QColor(theme.color("accent"))
            edge = fill
        else:
            fill = QColor(theme.color("raised" if hot else "surface2"))
            edge = QColor(theme.color("border2" if hot else "border"))
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawRoundedRect(r, rad, rad)
        p.setFont(self.label_font())
        p.setPen(QColor(theme.color("on_accent" if on else "text")))
        p.translate(self.width() / 2, self.height() / 2)
        p.rotate(-90)
        fm = QFontMetrics(self.label_font())
        tw = fm.horizontalAdvance(self.title)
        p.drawText(int(-tw / 2), int(fm.ascent() / 2 - 1), self.title)
        p.end()


class SideTabs:
    def __init__(self, win):
        self.win = win
        bar = QToolBar("Panel Tabs", win)
        bar.setObjectName("side_tabs")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setOrientation(Qt.Vertical)
        bar.toggleViewAction().setVisible(False)
        bar.setContextMenuPolicy(Qt.PreventContextMenu)
        self.bar = bar
        self.tabs = []
        docks = {d.windowTitle(): d for d in win.findChildren(QDockWidget)}
        for title in SIDE_LEFT:
            d = docks.get(title)
            if d is None:
                continue
            b = SideTab(title, d)
            b.clicked.connect(lambda _c=False, b=b: self.clicked(b))
            bar.addWidget(b)
            d.visibilityChanged.connect(lambda _v: self.sync())
            self.tabs.append(b)
        win.addToolBar(Qt.LeftToolBarArea, bar)
        mine = {b.dock for b in self.tabs}
        for d in docks.values():
            if d not in mine:
                d.visibilityChanged.connect(
                    lambda _v: QTimer.singleShot(0, self._tab_strips))
        self.action = QAction("Panel Tabs on the Left Edge", win)
        self.action.setCheckable(True)
        self.action.setChecked(_on("side_tabs", True))
        self.action.toggled.connect(self.set_on)
        bar.setVisible(self.action.isChecked())
        self.sync()

    def set_on(self, on):
        settings.set("side_tabs", bool(on))
        self.bar.setVisible(bool(on))

    def clicked(self, b):
        d = b.dock
        showing = d.isVisible() and not d.visibleRegion().isEmpty()
        if showing:
            d.hide()
        else:
            for other in self.tabs:      # one panel on the left at a time
                if other.dock is not d and not other.dock.isHidden():
                    other.dock.hide()
            d.show()
            d.raise_()
            if b.title == "All Tools":
                lay = getattr(self.win, "layouts", None)
                if lay is not None and not lay.panel._filled:
                    lay.panel.fill_soon()
        self.sync()

    def sync(self):
        for b in self.tabs:
            d = b.dock
            try:
                b.setChecked(d.isVisible() and
                             not d.visibleRegion().isEmpty())
            except RuntimeError:
                pass
        QTimer.singleShot(0, self._tab_strips)

    def _tab_strips(self):
        """A panel stack with two or more panels open keeps its tab
        strip (the start-up tidy hides the strips of closed stacks)."""
        from PySide6.QtWidgets import QTabBar
        w = self.win
        try:
            shown = {d.windowTitle() for d in w.findChildren(QDockWidget)
                     if not d.isHidden()}
            for bar in w.findChildren(QTabBar):
                if bar.parent() is not w or bar.isVisible():
                    continue
                titles = [bar.tabText(i) for i in range(bar.count())]
                if sum(t in shown for t in titles) >= 2:
                    bar.show()
        except RuntimeError:
            pass


def _ribbon_style():
    from . import ribbon as _ribbon
    return _ribbon.style()


# ---- the window -------------------------------------------------------------

class ScreenSpace:
    def __init__(self, win):
        self.win = win
        self._full = None
        self.props = PropsAuto(win)
        self._close_left_panels()
        self.side = SideTabs(win)
        self._quick_bar()
        self._tool_rail()
        self._doc_tabs()
        self.menu = self._build_menu()
        win.statusBar().setMaximumHeight(28)   # a slim bottom bar
        win._f11 = QShortcut(QKeySequence("F11"), win)
        win._f11.setContext(Qt.ApplicationShortcut)
        win._f11.activated.connect(self.toggle_full_screen)
        import sys
        if sys.platform == "darwin":
            # the Mac's own full-screen keys, Control+Command+F (F11 is
            # Show Desktop there); Qt's Meta is the Mac's Control key
            win._full_mac = QShortcut(QKeySequence("Meta+Ctrl+F"), win)
            win._full_mac.activated.connect(self.toggle_full_screen)
        try:
            from PySide6.QtWidgets import QApplication
            QApplication.instance().aboutToQuit.connect(self.remember_zoom)
        except Exception:                                 # noqa: BLE001
            pass

    # ---- defaults ----------------------------------------------------------
    def _close_left_panels(self):
        """The left panels start closed (their tabs are on the edge)."""
        if _on("left_panels_open", False):
            return
        for title in SIDE_LEFT:
            for d in self.win.findChildren(QDockWidget):
                if d.windowTitle() == title:
                    d.hide()

    def _quick_bar(self):
        w = self.win
        self.quick_action = QAction("Quick Bar", w)
        self.quick_action.setCheckable(True)
        self.quick_action.setChecked(_on("quick_bar_on", False))
        self.quick_action.setToolTip("The row of pinned commands under the "
                                     "ribbon")
        self.quick_action.toggled.connect(self.set_quick_bar)
        self.set_quick_bar(self.quick_action.isChecked(), save=False)

    def set_quick_bar(self, on, save=True):
        bar = getattr(self.win, "quick_bar", None)
        if bar is not None:
            bar.setVisible(bool(on))
        if save:
            settings.set("quick_bar_on", bool(on))

    def _tool_rail(self):
        w = self.win
        self.rail_action = QAction("Tool Rail (Left Icon Column)", w)
        self.rail_action.setCheckable(True)
        self.rail_action.setChecked(_on("tool_rail_on", False))
        self.rail_action.setToolTip("The column of tool icons on the left; "
                                    "the ribbon has the same tools")
        self.rail_action.toggled.connect(self.set_tool_rail)
        self.apply_rail()

    def set_tool_rail(self, on):
        settings.set("tool_rail_on", bool(on))
        self.apply_rail()

    def apply_rail(self):
        lay = getattr(self.win, "layouts", None)
        if lay is None:
            return
        from .modern_ui import WITH_RAIL
        lay.rail.setVisible(lay.name in WITH_RAIL and rail_wanted(lay.name))

    def _doc_tabs(self):
        w = self.win
        self.tabs_action = QAction("Always Show Document Tabs", w)
        self.tabs_action.setCheckable(True)
        self.tabs_action.setChecked(_on("doc_tabs_always", False))
        self.tabs_action.setToolTip("Show the row of document tabs even "
                                    "when only one PDF is open")
        self.tabs_action.toggled.connect(self.set_doc_tabs)
        self.set_doc_tabs(self.tabs_action.isChecked(), save=False)

    def set_doc_tabs(self, always, save=True):
        self.win.tabs.setTabBarAutoHide(not always)
        if save:
            settings.set("doc_tabs_always", bool(always))

    # ---- the menu ----------------------------------------------------------------
    def _build_menu(self):
        w = self.win
        m = QMenu("Screen Space", w)
        m.setToolTipsVisible(True)
        self.full_action = QAction("Full Screen", w)
        self.full_action.setShortcut(QKeySequence("F11"))
        self.full_action.setShortcutContext(Qt.WidgetShortcut)  # QShortcut
        self.full_action.triggered.connect(self.toggle_full_screen)
        m.addAction(self.full_action)
        m.addSeparator()
        m.addAction(self.props.auto_action)
        m.addAction(self.props.pin_action)
        m.addAction(self.quick_action)
        m.addAction(self.rail_action)
        m.addAction(self.side.action)
        m.addAction(self.tabs_action)
        from . import ribbon as _ribbon
        # Dec 17 (Jon): the tiles are back, smaller; the ribbon's size is
        # a choice of three
        from PySide6.QtGui import QActionGroup
        rm = m.addMenu("Ribbon")
        self.ribbon_group = QActionGroup(w)
        self.ribbon_actions = {}
        for key, title in _ribbon.RIBBON_STYLES:
            a = QAction(title, w)
            a.setCheckable(True)
            a.setChecked(_ribbon.style() == key)
            a.triggered.connect(lambda _c=False, k=key: self.set_ribbon(k))
            self.ribbon_group.addAction(a)
            rm.addAction(a)
            self.ribbon_actions[key] = a
        self.slim_action = self.ribbon_actions["slim"]
        m.addSeparator()
        from . import pagestrip
        self.cont_action = QAction("Continuous Scrolling", w)
        self.cont_action.setCheckable(True)
        self.cont_action.setChecked(pagestrip.continuous_on())
        self.cont_action.setToolTip("All pages one under the other; off "
                                    "shows one page at a time")
        self.cont_action.toggled.connect(self.set_continuous)
        m.addAction(self.cont_action)
        self.smooth_action = QAction("Smooth Scrolling", w)
        self.smooth_action.setCheckable(True)
        self.smooth_action.setChecked(pagestrip.smooth_on())
        self.smooth_action.toggled.connect(
            lambda on: settings.set("smooth_scroll", bool(on)))
        m.addAction(self.smooth_action)
        oz = m.addMenu("Open PDFs At")
        g = QActionGroup(oz)
        self.zoom_actions = {}
        now = open_zoom()
        for key, label in OPEN_ZOOMS:
            a = oz.addAction(label)
            a.setCheckable(True)
            a.setChecked(key == now)
            a.triggered.connect(
                lambda _c=False, k=key: settings.set("open_zoom", k))
            g.addAction(a)
            self.zoom_actions[key] = a
        m.addSeparator()
        self.layouts_menu = m.addMenu("Layouts")
        self.layouts_menu.aboutToShow.connect(self._fill_layouts)
        m.addAction("Save Layout…", self.save_layout_ask)
        m.addAction("Default Layout (Most Room for the Drawing)",
                    self.default_layout)
        m.addAction("Everything Showing", self.everything_layout)
        host = getattr(w, "_view_menu_bar", None)
        if host is not None:
            first = host.actions()[0] if host.actions() else None
            host.insertMenu(first, m)
            host.insertSeparator(first)
        return m

    def set_ribbon(self, name):
        from . import ribbon as _ribbon
        _ribbon.set_style(self.win, name)
        self.ribbon_actions[name].setChecked(True)

    def set_slim(self, on):
        self.set_ribbon("slim" if on else "compact")

    def set_continuous(self, on):
        settings.set("scroll_mode", "continuous" if on else "single")
        w = self.win
        for i in range(w.tabs.count()):
            t = w.tabs.widget(i)
            st = getattr(t, "strip", None)
            if st is not None:
                st.relayout()
                st.scroll_to_page(t.view.page)

    # ---- full screen ---------------------------------------------------------
    def toggle_full_screen(self):
        if self._full is None:
            self.enter_full_screen()
        else:
            self.leave_full_screen()

    def _chrome(self):
        w = self.win
        out = [w.statusBar(), w.menuBar()]
        out += [b for b in w.findChildren(QToolBar) if b.parent() is w]
        out += [d for d in w.findChildren(QDockWidget)]
        return out

    def enter_full_screen(self):
        w = self.win
        was = [(x, x.isVisible()) for x in self._chrome()]
        self._full = (was, w.isMaximized(), w.tabs.tabBar().isVisible())
        for x, vis in was:
            if vis:
                x.hide()
        w.tabs.tabBar().hide()
        nav = getattr(w, "page_nav", None)
        w.showFullScreen()
        if nav is not None:
            nav.raise_()
        self._esc = QShortcut(QKeySequence("Esc"), w)
        self._esc.activated.connect(self.leave_full_screen)
        if hasattr(w, "_flash"):
            w._flash("Full screen: F11 or Esc to come back")

    def leave_full_screen(self):
        if self._full is None:
            return
        w = self.win
        was, maxed, tabbar = self._full
        self._full = None
        if getattr(self, "_esc", None) is not None:
            self._esc.setEnabled(False)
            self._esc.deleteLater()
            self._esc = None
        w.showMaximized() if maxed else w.showNormal()
        for x, vis in was:
            try:
                x.setVisible(vis)
            except RuntimeError:
                pass
        if tabbar or not w.tabs.tabBarAutoHide():
            w.tabs.tabBar().show()
        self.apply_rail()

    def is_full_screen(self):
        return self._full is not None

    # ---- layouts -----------------------------------------------------------------
    def snapshot(self):
        w = self.win
        rb = w.active_ribbon() if hasattr(w, "active_ribbon") else None
        return {
            "state": base64.b64encode(bytes(w.saveState())).decode("ascii"),
            "quick_bar_on": self.quick_action.isChecked(),
            "tool_rail_on": self.rail_action.isChecked(),
            "side_tabs": self.side.action.isChecked(),
            "props_pinned": self.props.pin_action.isChecked(),
            "props_auto": self.props.auto_action.isChecked(),
            "ribbon_collapsed": bool(getattr(rb, "collapsed", False)),
            "ribbon_style": _ribbon_style(),
            "bottom_panels": any(d.isVisible() for d in w._bottom_docks()),
        }

    def restore(self, snap):
        w = self.win
        state = snap.get("state")
        if state:
            try:
                w.restoreState(QByteArray(base64.b64decode(state)))
            except Exception:                             # noqa: BLE001
                log.warning("layout not restored", exc_info=True)
        self.quick_action.setChecked(bool(snap.get("quick_bar_on")))
        self.set_quick_bar(bool(snap.get("quick_bar_on")))
        self.rail_action.setChecked(bool(snap.get("tool_rail_on")))
        self.apply_rail()
        self.side.action.setChecked(bool(snap.get("side_tabs", True)))
        self.side.set_on(self.side.action.isChecked())
        self.props.auto_action.setChecked(bool(snap.get("props_auto", True)))
        self.props.pin_action.setChecked(bool(snap.get("props_pinned")))
        if snap.get("ribbon_style") in self.ribbon_actions:
            self.set_ribbon(snap["ribbon_style"])
        rb = w.active_ribbon() if hasattr(w, "active_ribbon") else None
        if rb is not None and hasattr(rb, "set_collapsed"):
            rb.set_collapsed(bool(snap.get("ribbon_collapsed")))
        self.side.sync()
        return True

    def layouts(self):
        got = settings.get("saved_layouts") or {}
        return got if isinstance(got, dict) else {}

    def save_layout(self, name):
        name = (name or "").strip()
        if not name:
            return False
        all_ = dict(self.layouts())
        all_[name] = self.snapshot()
        settings.set("saved_layouts", all_)
        return True

    def save_layout_ask(self):
        name, ok = QInputDialog.getText(self.win, "Save Layout",
                                        "Name for this layout (panels, bars "
                                        "and ribbon as they are now):")
        if ok and self.save_layout(name):
            self.win._flash(f"Layout saved: {name.strip()}")

    def load_layout(self, name):
        snap = self.layouts().get(name)
        if not snap:
            return False
        return self.restore(snap)

    def delete_layout(self, name):
        all_ = dict(self.layouts())
        if all_.pop(name, None) is None:
            return False
        settings.set("saved_layouts", all_)
        return True

    def _fill_layouts(self):
        m = self.layouts_menu
        m.clear()
        names = sorted(self.layouts())
        if not names:
            a = m.addAction("No saved layouts yet (Save Layout…)")
            a.setEnabled(False)
            return
        for n in names:
            m.addAction(n, lambda n=n: self.load_layout(n))
        m.addSeparator()
        dm = m.addMenu("Delete")
        for n in names:
            dm.addAction(n, lambda n=n: self.delete_layout(n))

    def default_layout(self):
        """Back to the defaults: the most room for the drawing."""
        w = self.win
        for title in SIDE_LEFT:
            for d in w.findChildren(QDockWidget):
                if d.windowTitle() == title:
                    d.hide()
        if hasattr(w, "toggle_bottom_panels"):
            w.toggle_bottom_panels(False)
        w.chest_dock.hide()
        self.quick_action.setChecked(False)
        self.rail_action.setChecked(False)
        self.side.action.setChecked(True)
        self.props.pin_action.setChecked(False)
        self.props.auto_action.setChecked(True)
        self.set_ribbon("compact")
        self.tabs_action.setChecked(False)
        self.props._auto_shown = True
        self.props._last = None
        self.props.check()
        self.side.sync()

    def everything_layout(self):
        """Every bar and the usual panels showing (the older look)."""
        w = self.win
        self.quick_action.setChecked(True)
        self.rail_action.setChecked(True)
        self.props.pin_action.setChecked(True)
        self.tabs_action.setChecked(True)
        w.takeoff_dock.show()
        w.takeoff_dock.raise_()
        self.side.sync()

    # ---- zoom on open ------------------------------------------------------------
    def remember_zoom(self):
        from . import viewer
        z = getattr(viewer, "LAST_ZOOM", None)
        if z:
            settings.set("last_zoom", round(float(z), 4))


def rail_wanted(layout_name):
    """The tool rail shows in the modern layout (it's that layout's
    toolbox); in the ribbon layout only when turned on."""
    return layout_name == "modern" or _on("tool_rail_on", False)


def open_zoom():
    got = settings.get("open_zoom", "fit_width")
    return got if got in dict(OPEN_ZOOMS) else "fit_width"


def apply_open_zoom(win):
    """A PDF that has just opened: Fit Width, Fit Page or the last zoom."""
    how = open_zoom()
    if how == "fit_page":
        win.fit_page()
        return how
    if how == "last":
        from . import viewer
        z = getattr(viewer, "LAST_ZOOM", None) or settings.get("last_zoom")
        if z and win._view is not None:
            win._view.set_zoom(float(z))
            win._tab.to_page_top()
            return how
    win.fit_width()
    return "fit_width"


def install(win):
    win.screen_space = ScreenSpace(win)
    return win.screen_space
