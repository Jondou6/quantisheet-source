"""Room Preview (Dec 28, chief's takeoff brief; Jon: "YES"): with Auto Area
(Click a Room) on, the room under the pointer is tinted before you click,
with its name and area, so you can see what a click will take off.

- The pointer stops for a moment; the room it's in is found with the
  same autotakeoff.room_at a click uses, and shown finished (never drawn
  growing - the patent design rule in autotakeoff.py).
- The sheet is read once (the first stop takes about a second on a busy
  sheet; after that a room takes a few hundredths of a second), and a
  click inside the tinted room takes that very room off, at once.
- Moving within the tinted room asks nothing new. A spot that's already
  measured, or no room, shows nothing.
- Setting 'room_preview' (on by default) turns it off.

Desktop only (Windows, Mac, Linux): the room finder is one of the automatic
takeoff engines kept out of the public web files (Jon, Dec 10: "no code
public"; tools/build_web_app.py NEVER).
"""
import logging

import fitz
from PySide6.QtCore import QObject, QPointF, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPen, QPolygonF

from . import autotakeoff, settings

log = logging.getLogger(__name__)

PAUSE_MS = 140              # how long the pointer rests before a look
TINT = QColor(200, 16, 46, 46)
EDGE = QColor(200, 16, 46)


def on():
    return bool(settings.get("room_preview", True))


def _inside(pt, poly):
    return autotakeoff._inside(pt, poly)


class Preview(QObject):
    """One viewer's room preview."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.pages = {}             # (id(doc), page, scale key) -> cached
        self.room = None            # the room shown: room_at's result
        self.room_page = None
        self.pt = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._look)

    # ---- the sheet, read once ------------------------------------------
    def page(self, sc):
        v = self.view
        key = (id(v.doc), v.page, float(sc.get("ppu") or 0),
               sc.get("unit"), sc.get("ppu_y"))
        cp = self.pages.get(key)
        if cp is not None and cp._page is not v.pg:
            # the viewer reloaded the page (an edit, Undo): a copy kept of
            # the old one would stop MuPDF from showing the change
            self.release()
            cp = None
        if cp is None:
            if len(self.pages) > 6:
                self.release()
            cp = autotakeoff.cached_page(v.pg)
            cp._memo["keep_plan"] = True
            self.pages[key] = cp
        return cp

    def release(self):
        """Let go of the pages read. What was read of a page refers back
        to it, so the memo is emptied too: otherwise the page lives on
        until Python's cycle collector runs, and while MuPDF has it, Undo
        can't put the page's markups back."""
        for cp in self.pages.values():
            try:
                cp._memo.clear()
            except AttributeError:
                pass
        self.pages.clear()

    def forget(self):
        """The sheet's drawing changed (a page edited, another file)."""
        self.release()
        self.clear()

    def clear(self):
        self.timer.stop()
        if self.room is not None:
            self.room = None
            self.view.update()

    # ---- the pointer ------------------------------------------------------
    def hover(self, pt):
        if not on():
            return
        if self.room is not None and self.room_page == self.view.page and \
                _inside(pt, self.room["pts"]):
            self.timer.stop()
            return                          # still in the room shown
        if self.room is not None:
            self.room = None
            self.view.update()
        self.pt = fitz.Point(pt)
        self.timer.start(PAUSE_MS)

    def find(self, pt):
        """The room at `pt` (screen point) through the read-once sheet;
        raises autotakeoff.AutoTakeoffError as room_at does."""
        v = self.view
        sc = v.scale(at=[_to_page(v, pt)])
        if not sc:
            raise autotakeoff.AutoTakeoffError(
                "Set the scale for this page first.")
        return autotakeoff.room_at(self.page(sc), sc, fitz.Point(pt))

    def _look(self):
        v = self.view
        if v.tool != "auto_area" or self.pt is None:
            return
        try:
            room = self.find(self.pt)
        except autotakeoff.AutoTakeoffError:
            room = None
        except Exception:                                 # noqa: BLE001
            log.debug("room preview", exc_info=True)
            room = None
        if room is not None and room.get("pts"):
            self.room, self.room_page = room, v.page
            v.update()

    def take(self, pt):
        """The room a click at `pt` takes off: the one shown when the click
        is inside it (no second look), else found now."""
        if self.room is not None and self.room_page == self.view.page and \
                _inside(pt, self.room["pts"]):
            room = self.room
        else:
            room = self.find(pt)
        self.room = None
        self.timer.stop()
        # the click adds a markup: let go of the page we read, so Undo can
        # put the page back (MuPDF keeps a page alive while it is held)
        self.release()
        return room

    # ---- drawing ------------------------------------------------------------
    def paint(self, p):
        v = self.view
        r = self.room
        if r is None or self.room_page != v.page or v.tool != "auto_area":
            return
        poly = QPolygonF([v._q(fitz.Point(q)) for q in r["pts"]])
        p.setPen(QPen(EDGE, 2))
        p.setBrush(QBrush(TINT))
        p.drawPolygon(poly)
        p.setBrush(QBrush())
        text = (f"{r['name']}  " if r.get("name") else "") + \
            f"{r['value']:,.0f} {r['unit']}"
        b = poly.boundingRect()
        c = QPointF(b.center())
        f = QFont(p.font())
        f.setBold(True)
        p.setFont(f)
        w = p.fontMetrics().horizontalAdvance(text) + 12
        h = p.fontMetrics().height() + 6
        box = (c.x() - w / 2, c.y() - h / 2, w, h)
        p.setPen(QPen(EDGE, 1))
        p.setBrush(QBrush(QColor(255, 255, 255, 235)))
        from PySide6.QtCore import QRectF
        rr = QRectF(*box)
        p.drawRoundedRect(rr, 4, 4)
        p.setPen(QPen(EDGE))
        from PySide6.QtCore import Qt
        p.drawText(rr, Qt.AlignCenter, text)
        p.setBrush(QBrush())


def _to_page(view, pt):
    from . import annotate
    return annotate.to_page(view.pg, fitz.Point(pt))


def drop(view):
    """Let go of the pages a viewer's preview read (before Undo/Redo)."""
    pv = getattr(view, "_room_preview", None)
    if pv is not None:
        pv.forget()


def of(view):
    pv = getattr(view, "_room_preview", None)
    if pv is None:
        pv = view._room_preview = Preview(view)
    return pv
