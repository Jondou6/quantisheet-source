"""Continuous scrolling (Dec 16, Jon via chief: "scrolling like a PDF
reader").

Every page of the document is laid out top to bottom in one strip, so
the wheel, a trackpad or the scrollbar move through the set smoothly with
no page snapping. The page being worked on is the real, live page view
(markups, takeoff, editing); the pages around it are its drawn-ahead
pictures (PdfView.want_pages), and the live view moves to whichever page
crosses the middle of the window as you scroll.

    DocTab (QScrollArea)
      PageStrip            every page's slot; paints the neighbours
        PdfView            the live page, placed in its own slot

View › Screen Space › Continuous Scrolling turns it off again (one page at
a time, as before; setting "scroll_mode" = "single").

The wheel: about three lines a notch (the system's own setting,
QApplication.wheelScrollLines), eased over a few frames ("smooth_scroll");
a trackpad scrolls by its own pixels, so the system's inertia carries on;
Shift+wheel scrolls sideways and Ctrl+wheel zooms at the cursor (zoombox).
"""
import logging

from PySide6.QtCore import (QEasingCurve, QEvent, QPoint, QRect, Qt,
                            QTimer, QVariantAnimation)
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QScrollArea, QScrollBar,
                               QToolTip, QWidget)

from . import settings

log = logging.getLogger(__name__)

GAP = 12                 # px between pages and above the first one
LINE_PX = 24             # one "line" of a wheel notch, logical pixels
SMOOTH_MS = 150          # one notch eases over this long


def continuous_on():
    return settings.get("scroll_mode", "continuous") != "single"


def smooth_on():
    return bool(settings.get("smooth_scroll", True))


def _unit_sizes(doc):
    """Each page's size in PDF points as shown (rotation applied), read
    without loading every page where the PDF allows it."""
    out = []
    for i in range(doc.page_count):
        try:
            r = doc[i].rect
            out.append((float(r.width), float(r.height)))
        except Exception:                                 # noqa: BLE001
            out.append(out[-1] if out else (612.0, 792.0))
    return out


class PageStrip(QWidget):
    """The pages of one document, one under the other."""

    def __init__(self, view, tab):
        super().__init__()
        self.setObjectName("PageStrip")
        self.view = view
        self.tab = tab
        self._sizes = None
        self._sizes_key = None
        self._tops = []
        self._busy = False
        self._from_scroll = False
        view.setParent(self)
        view.installEventFilter(self)
        view.page_turned.connect(self._page_turned)
        view.on_prefetched = self._drawn
        view.on_sized = self.relayout

    # ---- geometry ---------------------------------------------------------
    def continuous(self):
        doc = getattr(self.view, "doc", None)
        try:
            n = doc.page_count if doc is not None else 0
        except Exception:                                 # noqa: BLE001
            n = 0
        return continuous_on() and n > 1

    def _unit(self):
        v = self.view
        doc = v.doc
        key = (id(doc), doc.page_count, getattr(v, "_edits", 0))
        if key != self._sizes_key:
            self._sizes = _unit_sizes(doc)
            self._sizes_key = key
        return self._sizes

    def slot_size(self, i):
        v = self.view
        if i == v.page:
            return v.width(), v.height()
        w, h = self._unit()[i]
        z = v.zoom
        return max(1, int(round(w * z))), max(1, int(round(h * z)))

    def relayout(self):
        """Size the strip and put the live page in its slot."""
        if self._busy:
            return
        self._busy = True
        try:
            v = self.view
            if not self.continuous():
                self._tops = [0]
                self.setFixedSize(v.width(), v.height())
                if v.pos() != QPoint(0, 0):
                    v.move(0, 0)
                return
            n = v.doc.page_count
            cur = min(max(v.page, 0), n - 1)
            bar = self.tab.verticalScrollBar()
            # a zoom: keep the same spot of the live page in view (the
            # strip's height changes and would otherwise land elsewhere)
            keep = None
            was = getattr(self, "_was", None)
            if was and was[0] == cur and was[1] and \
                    abs(was[1] - v.zoom) > 1e-9:
                keep = (bar.value() - was[2]) * (v.zoom / was[1])
            tops, y, width = [], GAP, 1
            for i in range(n):
                w, h = self.slot_size(i)
                tops.append(y)
                y += h + GAP
                width = max(width, w)
            self._tops = tops
            self.setFixedSize(width, y)
            self._tell_area()
            x = (width - v.width()) // 2
            if v.pos() != QPoint(x, tops[cur]):
                v.move(x, tops[cur])
            if keep is not None:
                bar.setValue(int(round(tops[cur] + keep)))
            self._was = (cur, v.zoom, tops[cur])
        finally:
            self._busy = False
        self._tell_area()
        self.update()
        if self.continuous() and not getattr(self, "_want_queued", False):
            self._want_queued = True     # the pages now in view, drawn
            QTimer.singleShot(0, self._want_later)

    def _want_later(self):
        self._want_queued = False
        try:
            self._want_visible()
        except RuntimeError:
            pass                         # the tab closed meanwhile

    def _tell_area(self):
        """A hidden window gets no resize event: tell the scroll area the
        strip's new size (its scrollbars' range comes from it)."""
        if not self.isVisible():
            from PySide6.QtGui import QResizeEvent
            QApplication.sendEvent(self, QResizeEvent(self.size(),
                                                      self.size()))

    def page_rect(self, i):
        """Page `i`'s slot, in strip coordinates."""
        if not self.continuous():
            return QRect(0, 0, self.view.width(), self.view.height())
        if len(self._tops) != self.view.doc.page_count:
            self.relayout()
        w, h = self.slot_size(i)
        return QRect((self.width() - w) // 2, self._tops[i], w, h)

    def page_at(self, y):
        """The page whose slot holds strip height `y` (the nearest one
        when `y` falls in a gap)."""
        import bisect
        tops = self._tops
        if not tops:
            return self.view.page
        i = max(0, bisect.bisect_right(tops, y) - 1)
        return min(i, len(tops) - 1)

    def visible_pages(self):
        vp = self.tab.viewport()
        top = self.tab.verticalScrollBar().value()
        bottom = top + vp.height()
        a = self.page_at(top)
        b = self.page_at(bottom)
        return [i for i in range(a, b + 1)
                if self.page_rect(i).bottom() >= top and
                self.page_rect(i).top() <= bottom]

    # ---- following the scroll ----------------------------------------------
    def follow_scroll(self):
        """The live page follows the middle of the window."""
        if self._busy or not self.continuous():
            return
        v = self.view
        if v._pts or v._drag or getattr(v, "_stroke", None) or \
                getattr(v, "_vdrag", None) is not None or \
                getattr(v, "_band", None) is not None:
            return                       # something is being drawn: stay
        vp = self.tab.viewport()
        mid = self.tab.verticalScrollBar().value() + vp.height() // 2
        cur = self.page_rect(v.page)
        if cur.top() - GAP <= mid <= cur.bottom() + GAP:
            self._want_visible()
            return
        p = self.page_at(mid)
        if p != v.page:
            self._from_scroll = True
            try:
                v.go_to(p)
            finally:
                self._from_scroll = False
        self._want_visible()

    def _want_visible(self):
        try:
            self.view.want_pages(self.visible_pages())
        except Exception:                                 # noqa: BLE001
            log.debug("pages ahead", exc_info=True)

    def _page_turned(self, page):
        self.relayout()
        if self._from_scroll or not self.continuous():
            return
        self.scroll_to_page(page)

    def scroll_to_page(self, page, y=None):
        """Bring page `page` to the top of the window (or its height `y`,
        page pixels, there)."""
        bar = self.tab.verticalScrollBar()
        if not self.continuous():
            bar.setValue(bar.minimum() if y is None else int(y))
            return
        top = self.page_rect(page).top()
        self._busy = True                # no page switch on the way
        try:
            bar.setValue(top - GAP if y is None else top + int(y))
        finally:
            self._busy = False
        self._want_visible()

    def _drawn(self, _page):
        self.update()

    # ---- events ----------------------------------------------------------------
    def eventFilter(self, obj, ev):
        if obj is self.view and ev.type() == QEvent.Resize:
            self.relayout()
        return False

    def paintEvent(self, ev):
        if not self.continuous():
            return
        v = self.view
        p = QPainter(self)
        clip = ev.rect()
        shade = QColor(0, 0, 0, 28)
        for i in range(self.page_at(clip.top()),
                       self.page_at(clip.bottom()) + 1):
            r = self.page_rect(i)
            if not r.intersects(clip):
                continue
            p.fillRect(r.adjusted(1, 2, 2, 3), shade)        # soft shadow
            if i == v.page:
                continue                 # the live page draws itself
            pm = None
            try:
                pm = v.drawn_page(i)
            except Exception:                             # noqa: BLE001
                pm = None
            if pm is not None and not pm.isNull():
                p.drawPixmap(r, pm)
            else:
                p.fillRect(r, QColor("#ffffff"))
                p.setPen(QPen(QColor(0, 0, 0, 40), 1))
                p.drawRect(r.adjusted(0, 0, -1, -1))
        p.end()


class OverlayBar(QScrollBar):
    """A thin scrollbar that floats over the page (no gutter): 7 px,
    wider under the mouse, gone a moment after scrolling stops. It drives
    the scroll area's own (hidden) scrollbar."""

    THIN, WIDE = 7, 12
    HIDE_MS = 1200

    def __init__(self, area, real, orient):
        super().__init__(orient, area)
        self.setObjectName("OverlayBar")
        self.area, self.real = area, real
        self.setAttribute(Qt.WA_Hover, True)
        self._wide = False
        real.rangeChanged.connect(self._range)
        real.valueChanged.connect(self._from_real)
        self.valueChanged.connect(self._to_real)
        self.sliderMoved.connect(real.sliderMoved)
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.setInterval(self.HIDE_MS)
        self._hide.timeout.connect(self._fade)
        self._range(real.minimum(), real.maximum())
        self.hide()

    def _range(self, lo, hi):
        self.setRange(lo, hi)
        self.setPageStep(self.real.pageStep())
        self.setSingleStep(self.real.singleStep())
        if hi <= lo:
            self.hide()

    def _from_real(self, v):
        if self.value() != v:
            self.blockSignals(True)
            self.setValue(v)
            self.blockSignals(False)
            self.update()
        self.flash()

    def _to_real(self, v):
        if self.real.value() != v:
            self.real.setValue(v)

    def flash(self):
        """Show for a moment (scrolling, or the mouse near the edge)."""
        if self.maximum() <= self.minimum():
            return
        if not self.isVisible():
            self.place()
            self.show()
            self.raise_()
        self._hide.start()

    def _fade(self):
        if self.underMouse() or self.isSliderDown():
            self._hide.start()
            return
        self.hide()

    def place(self):
        vp = self.area.viewport()
        g = vp.geometry()
        w = self.WIDE if self._wide else self.THIN
        if self.orientation() == Qt.Vertical:
            self.setGeometry(g.right() - w - 1, g.top() + 2, w,
                             g.height() - 4)
        else:
            self.setGeometry(g.left() + 2, g.bottom() - w - 1,
                             g.width() - 4, w)

    def enterEvent(self, e):
        self._wide = True
        self.place()
        self._hide.stop()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._wide = False
        self.place()
        self._hide.start()
        super().leaveEvent(e)


class DocTab(QScrollArea):
    """One open document: its scrolling page view."""

    def __init__(self, view, path):
        super().__init__()
        self.view = view
        self.path = path
        self.setObjectName("docTab")
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setWidgetResizable(False)
        self.overlay = None
        self.strip = PageStrip(view, self)
        self.setWidget(self.strip)
        self.strip.relayout()
        bar = self.verticalScrollBar()
        bar.valueChanged.connect(lambda _v: self.strip.follow_scroll())
        bar.sliderMoved.connect(self._page_tip)
        self._anim = None
        self._target = None
        # thin bars over the page instead of a gutter (setting
        # overlay_scrollbars; off brings back the ordinary bars)
        self.overlay = None
        if settings.get("overlay_scrollbars", True):
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.overlay = (
                OverlayBar(self, bar, Qt.Vertical),
                OverlayBar(self, self.horizontalScrollBar(), Qt.Horizontal))
            self.viewport().setMouseTracking(True)
            for w in (self.viewport(), self.strip, view):
                w.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if getattr(self, "overlay", None) and \
                obj in (self.viewport(), self.strip, self.view):
            t = ev.type()
            if t == QEvent.Resize and obj is self.viewport():
                for b in self.overlay:
                    if b.isVisible():
                        b.place()
            elif t == QEvent.MouseMove:
                # the mouse near the right or bottom edge shows the bar
                vp = self.viewport()
                pos = obj.mapTo(vp, ev.position().toPoint()) \
                    if obj is not vp else ev.position().toPoint()
                if pos.x() > vp.width() - 24:
                    self.overlay[0].flash()
                if pos.y() > vp.height() - 24:
                    self.overlay[1].flash()
        return super().eventFilter(obj, ev)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        for b in self.overlay or ():
            b.place()

    # ---- coordinates for the window's code --------------------------------
    def view_to_strip(self, pt):
        """A point in the live page's pixels, in scroll coordinates."""
        return self.view.mapTo(self.strip, pt)

    def ensure_view_visible(self, x, y, xm=100, ym=150):
        p = self.view_to_strip(QPoint(int(x), int(y)))
        self.ensureVisible(p.x(), p.y(), xm, ym)

    def to_page_top(self, page=None):
        self.strip.scroll_to_page(self.view.page if page is None else page)

    # ---- the wheel ---------------------------------------------------------------
    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            super().wheelEvent(e)            # zoom is handled before this
            return
        pd, ad = e.pixelDelta(), e.angleDelta()
        shift = bool(e.modifiers() & Qt.ShiftModifier)
        sideways = shift or abs(ad.x()) > abs(ad.y())
        bar = self.horizontalScrollBar() if sideways else \
            self.verticalScrollBar()
        if not pd.isNull():
            # a trackpad: its own pixels (and the system's inertia)
            d = pd.y() if (shift or not sideways) and pd.y() else pd.x()
            self._stop_anim()
            bar.setValue(bar.value() - d)
            e.accept()
            return
        d = ad.y() if (shift or not sideways) and ad.y() else ad.x()
        if not d:
            e.ignore()
            return
        lines = max(1, QApplication.wheelScrollLines())
        dist = -d / 120.0 * lines * LINE_PX
        fine = abs(d) % 120 != 0          # a high-resolution wheel / pad
        if fine or not smooth_on() or e.phase() != Qt.NoScrollPhase:
            self._stop_anim()
            bar.setValue(int(round(bar.value() + dist)))
        else:
            self._glide(bar, dist)
        e.accept()

    def _stop_anim(self):
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
            self._target = None

    def _glide(self, bar, dist):
        """Ease to the new position; notches in a row add up."""
        start = bar.value()
        if self._anim is not None and self._target is not None and \
                self._target[0] is bar:
            goal = self._target[1] + dist
            self._anim.stop()
        else:
            goal = start + dist
        goal = int(round(max(bar.minimum(), min(bar.maximum(), goal))))
        a = QVariantAnimation(self)
        a.setDuration(SMOOTH_MS)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.setStartValue(start)
        a.setEndValue(goal)
        a.valueChanged.connect(lambda val, b=bar: b.setValue(int(val)))
        self._anim, self._target = a, (bar, goal)
        a.finished.connect(lambda: self._anim is a and self._stop_anim())
        a.start()

    # ---- the scrollbar ------------------------------------------------------------
    def page_label(self, value=None):
        """'Page 4 / 72' for the scrollbar at `value`."""
        st = self.strip
        n = self.view.doc.page_count
        if not st.continuous():
            return f"Page {self.view.page + 1} / {n}"
        bar = self.verticalScrollBar()
        y = (bar.value() if value is None else value) + \
            self.viewport().height() // 2
        return f"Page {st.page_at(y) + 1} / {n}"

    def _page_tip(self, value):
        try:
            QToolTip.showText(QCursor.pos() + QPoint(-110, 0),
                              self.page_label(value), self)
        except Exception:                                 # noqa: BLE001
            pass


def window_host(view):
    """The part of the window the page scrolls under (the scroll area's
    viewport): bars pinned over the page (text editing's format bar and
    Done button) sit here, not on the page strip, so they stay put."""
    w = view.parentWidget()
    while w is not None and not isinstance(w, QScrollArea):
        w = w.parentWidget()
    if w is not None:
        return w.viewport()
    return view.parentWidget() or view
