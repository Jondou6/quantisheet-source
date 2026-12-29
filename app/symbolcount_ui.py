"""Smart Symbol Count on the desktop (Dec 28): the floating review bar and
the symbol tray. The search and the counting are symbolcount.py (the web
uses the same module).

Box a symbol with Count Symbol (or click one in the tray) and a bar
floats over the bottom of the sheet; nothing else opens. Every copy found
is outlined on the sheet:

- the Exact <-> Loose slider shows more or fewer copies at once (no new
  search);
- This Sheet / Every Sheet, or Box / Polygon to keep the search to part
  of the sheet;
- click a copy on the sheet to leave it out (click again to keep it);
- Count N puts them in as counts (one undo step): they flow to the
  estimate and Check Takeoff looks them over like any count;
- Save to Tray keeps the symbol for the next sheet or job (the Count
  Library, shared by the office when the price database is shared).

Esc or Cancel closes the bar and counts nothing.
"""
import logging

import fitz
from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtGui import (QBrush, QColor, QIcon, QImage, QKeySequence, QPen,
                           QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QComboBox, QDockWidget, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from . import annotate, symbolcount

log = logging.getLogger(__name__)

HIT_ON = QColor(200, 16, 46)          # QuantiSheet red
HIT_OFF = QColor(120, 120, 120)


def _accent():
    try:
        from . import theme
        return theme.tokens()["accent"]
    except Exception:                                     # noqa: BLE001
        return "#0e6a60"


class Review(QObject):
    """One symbol being counted: its hits, the slider, what's clicked off."""

    def __init__(self, view, sample, group, where="page"):
        super().__init__(view)
        self.view, self.sample, self.group = view, sample, group
        self.where = where                 # "page" | "all" | "area"
        self.area = None                   # {"page", "box"} / {"page", "poly"}
        self.hits = []
        self.tolerance = symbolcount.DEFAULT_TOLERANCE
        self.excluded = set()
        self.bar = None

    # ---- search ----------------------------------------------------------
    def search(self):
        v = self.view
        pages = None if self.where == "all" else {v.page}
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.hits = symbolcount.search(
                v.doc, self.sample, pages=pages,
                area=self.area if self.where == "area" else None,
                group=self.group or None)
        except Exception as e:                            # noqa: BLE001
            log.warning("symbol search failed", exc_info=True)
            self.hits = []
            v.status.emit(f"Couldn't look for that symbol: {e}")
        finally:
            QApplication.restoreOverrideCursor()
        self.excluded = set()
        self.changed()

    def kept(self):
        return symbolcount.kept(self.hits, self.tolerance, self.excluded)

    def changed(self):
        if self.bar is not None:
            self.bar.refresh()
        self.view.update()

    # ---- the sheet ---------------------------------------------------------
    def paint(self, p):
        v = self.view
        lo = symbolcount.min_score(self.tolerance)
        if self.where == "area" and self.area and \
                int(self.area["page"]) == v.page:
            poly = symbolcount.area_poly(self.area)
            p.setPen(QPen(QColor(_accent()), 2, Qt.DashLine))
            p.setBrush(QBrush(QColor(14, 106, 96, 18)))
            from PySide6.QtGui import QPolygonF
            pts = [v._q(annotate.from_page(v.pg, fitz.Point(x, y)))
                   for x, y in poly]
            p.drawPolygon(QPolygonF(pts))
        for h in self.hits:
            if h["page"] != v.page or h["score"] < lo:
                continue
            on = h["i"] not in self.excluded
            r = v._q(annotate.from_page(v.pg, fitz.Rect(h["rect"])))
            r = r.adjusted(-3, -3, 3, 3)
            if on:
                p.setPen(QPen(HIT_ON, 2))
                p.setBrush(QBrush(QColor(200, 16, 46, 40)))
                p.drawRect(r)
            else:
                p.setPen(QPen(HIT_OFF, 1.5, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r)
                p.drawLine(r.topLeft(), r.bottomRight())
                p.drawLine(r.topRight(), r.bottomLeft())
        p.setBrush(Qt.NoBrush)

    def click(self, screen_pt):
        """A click on the sheet: toggle the copy under it. True when it
        was on a copy (the click is used up)."""
        v = self.view
        pp = annotate.to_page(v.pg, fitz.Point(screen_pt))
        h = symbolcount.hit_at(self.hits, v.page, (pp.x, pp.y),
                               self.tolerance)
        if h is None:
            return False
        self.excluded ^= {h["i"]}
        self.changed()
        return True

    # ---- the end -----------------------------------------------------------
    def count(self):
        v = self.view
        name = (self.bar.name.text() if self.bar else self.group).strip()
        keep = self.kept()
        if not name:
            v.status.emit("Type a name for the symbol first (for example "
                          "Door).")
            if self.bar:
                self.bar.name.setFocus()
            return 0
        if not keep:
            v.status.emit("No copies are left to count.")
            return 0
        self.group = name
        try:
            from . import uncounted
            uncounted.save_sample(v.doc, name, self.sample)
        except Exception:                                 # noqa: BLE001
            log.warning("count sample not kept", exc_info=True)
        marks = symbolcount.marks(keep, name, v.doc, v._color("add_count"))
        n = v.apply_marks(marks)
        sheets = len({h["page"] for h in keep})
        v.status.emit(f"Counted {len(keep)} × {name}"
                      + (f" on {sheets} sheets" if sheets > 1 else "")
                      + ". It's in the takeoff and the estimate; Check "
                      "Takeoff (Ctrl+Alt+K) looks it over.")
        self.close()
        return n

    def save_to_tray(self):
        name = (self.bar.name.text() if self.bar else self.group).strip()
        if not name:
            self.view.status.emit("Type a name for the symbol first.")
            return False
        try:
            symbolcount.save_to_tray(name, self.sample,
                                     list(self.view._color("add_count")))
        except ValueError as e:
            self.view.status.emit(str(e))
            return False
        self.view.status.emit(f"{name} is in the symbol tray.")
        refresh_tray(self.view.window())
        return True

    def close(self):
        v = self.view
        if getattr(v, "symbol_review", None) is self:
            v.symbol_review = None
        if self.bar is not None:
            self.bar.hide()
            self.bar.deleteLater()
            self.bar = None
        if v.tool in ("symbol_area_box", "symbol_area_poly"):
            v.set_tool("symbol")
        v.update()


class Bar(QFrame):
    """The floating review bar over the bottom of the sheet."""

    def __init__(self, review, host):
        super().__init__(host)
        self.review, self.host = review, host
        self.setObjectName("qsSymbolBar")
        acc = _accent()
        self.setStyleSheet(
            "#qsSymbolBar{background:palette(window);border:1px solid "
            f"{acc};border-radius:10px}}"
            "#qsSymbolBar QPushButton{padding:4px 10px}"
            f"#qsSymbolBar QPushButton#go{{background:{acc};color:white;"
            "font-weight:600;border-radius:6px}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        top = QHBoxLayout()
        self.pic = QLabel()
        img = QImage.fromData(review.sample)
        if not img.isNull():
            self.pic.setPixmap(QPixmap.fromImage(img).scaled(
                36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        top.addWidget(self.pic)
        self.name = QLineEdit(review.group)
        self.name.setPlaceholderText("Name, e.g. Door")
        self.name.setMaximumWidth(200)
        top.addWidget(self.name)
        self.info = QLabel("")
        top.addWidget(self.info, 1)
        top.addWidget(QLabel("Exact"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(symbolcount.EXACT, symbolcount.LOOSE)
        self.slider.setValue(int(review.tolerance))
        self.slider.setFixedWidth(150)
        self.slider.setToolTip("Exact shows only copies that match closely; "
                               "Loose shows less certain ones too. No new "
                               "search: it's instant.")
        self.slider.valueChanged.connect(self._slide)
        top.addWidget(self.slider)
        top.addWidget(QLabel("Loose"))
        lay.addLayout(top)
        row = QHBoxLayout()
        row.addWidget(QLabel("Look on"))
        self.where = QComboBox()
        for text, key in (("This sheet", "page"), ("Every sheet", "all"),
                          ("A box I draw", "box"),
                          ("A polygon I draw", "poly")):
            self.where.addItem(text, key)
        self.where.setCurrentIndex(1 if review.where == "all" else 0)
        self.where.activated.connect(self._where)
        row.addWidget(self.where)
        row.addWidget(QLabel("Click a copy on the sheet to leave it out."))
        row.addStretch()
        self.tray_btn = QPushButton("Save to Tray")
        self.tray_btn.setToolTip("Keep this symbol in the tray to count it "
                                 "on other sheets and jobs")
        self.tray_btn.clicked.connect(review.save_to_tray)
        row.addWidget(self.tray_btn)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(review.close)
        row.addWidget(cancel)
        self.go = QPushButton("Count")
        self.go.setObjectName("go")
        self.go.setDefault(True)
        self.go.clicked.connect(review.count)
        row.addWidget(self.go)
        lay.addLayout(row)
        self._esc = QShortcut(QKeySequence(Qt.Key_Escape), host,
                              review.close,
                              context=Qt.WidgetWithChildrenShortcut)
        host.installEventFilter(self)
        self.refresh()
        self.show()
        self.place()

    def eventFilter(self, obj, ev):
        if obj is self.host and ev.type() == QEvent.Resize:
            self.place()
        return False

    def place(self):
        self.adjustSize()
        w = min(max(self.sizeHint().width(), 640), self.host.width() - 24)
        self.resize(w, self.sizeHint().height())
        # above the floating page bar, not over it
        nav = getattr(self.window(), "page_nav", None)
        try:
            below = nav.reserve() if nav is not None else 0
        except Exception:                                 # noqa: BLE001
            below = 0
        self.move((self.host.width() - w) // 2,
                  max(0, self.host.height() - self.height() - 18 - below))
        self.raise_()

    def _slide(self, v):
        self.review.tolerance = v
        self.review.changed()

    def _where(self, i):
        key = self.where.itemData(i)
        r, v = self.review, self.review.view
        if key in ("page", "all"):
            r.where, r.area = key, None
            r.search()
        else:
            v.set_tool("symbol_area_box" if key == "box" else
                       "symbol_area_poly")
            v.status.emit("Drag a box around where to look" if key == "box"
                          else "Click around where to look; double-click "
                          "or Enter to finish")

    def refresh(self):
        r = self.review
        n = len(r.kept())
        if not r.hits:
            self.info.setText("No copies found yet. Box the symbol a "
                              "little tighter, or look on every sheet.")
        else:
            self.info.setText(
                f"<b>{symbolcount.summary(r.hits, r.tolerance, r.excluded)}"
                f"</b> · {symbolcount.label(r.tolerance)}")
        self.go.setText(f"Count {n}")
        self.go.setEnabled(n > 0)


def _host(view):
    win = view.window()
    host = getattr(win, "_scroll", None)
    return host if isinstance(host, QWidget) else view


def start(view, sample, group="", where="page"):
    """Open the review bar for `sample` (PNG bytes) and search."""
    from .aitakeoff import picture_count_on
    if not picture_count_on():
        view.status.emit("Counting by picture is turned off (setting "
                         "'picture_count'). Count by tag or label instead.")
        return None
    old = getattr(view, "symbol_review", None)
    if old is not None:
        old.close()
    r = Review(view, sample, group or "", where)
    view.symbol_review = r
    r.bar = Bar(r, _host(view))
    r.search()
    if not r.group:
        r.bar.name.setFocus()
    return r


def start_from_rect(view, rect, group=None):
    """Count Symbol: the box (screen coordinates) the person dragged."""
    from . import autocount
    if rect.width < 4 or rect.height < 4:
        return None
    sample = autocount.symbol_template(view.pg, rect)
    return start(view, sample, group if group is not None else
                 (view.count_group if view.count_group not in ("", "Count")
                  else ""), "page")


def area_drawn(view, box=None, poly=None):
    """The search area the person drew (page coordinates)."""
    r = getattr(view, "symbol_review", None)
    if r is None:
        return 0
    if box is not None:
        r.area = {"page": view.page, "box": list(fitz.Rect(box))}
    else:
        r.area = {"page": view.page, "poly": [[p.x, p.y] for p in poly]}
    r.where = "area"
    view.set_tool("select")
    r.search()
    return 0


# ---- the tray ---------------------------------------------------------------

class Tray(QListWidget):
    """Saved symbols as tiles: click one to count it."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(48, 48))
        self.setGridSize(QSize(84, 80))
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setWordWrap(True)
        self.setToolTip("Click a symbol to count it on this sheet (right-"
                        "click: every sheet, or take it out of the tray)")
        self.itemClicked.connect(lambda it: self._use(it, "page"))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.fill()

    def fill(self):
        self.clear()
        ents = symbolcount.tray()
        for e in ents:
            img = QImage.fromData(e["png"])
            it = QListWidgetItem(QIcon(QPixmap.fromImage(img)), e["name"])
            it.setData(Qt.UserRole, e)
            self.addItem(it)
        for _ in range(max(0, symbolcount.TRAY_MIN - len(ents))):
            it = QListWidgetItem("(empty)")
            it.setFlags(Qt.NoItemFlags)
            it.setToolTip("Count a symbol, then Save to Tray")
            self.addItem(it)

    def _use(self, it, where):
        e = it.data(Qt.UserRole)
        v = getattr(self.win, "_view", None)
        if not e or v is None:
            return
        start(v, e["png"], e["name"], where)

    def _menu(self, pos):
        it = self.itemAt(pos)
        if it is None or not it.data(Qt.UserRole):
            return
        m = QMenu(self)
        m.addAction("Count on This Sheet", lambda: self._use(it, "page"))
        m.addAction("Count on Every Sheet", lambda: self._use(it, "all"))
        m.addSeparator()

        def drop():
            from . import count_library
            count_library.remove(it.data(Qt.UserRole)["name"])
            self.fill()
        m.addAction("Take Out of the Tray", drop)
        m.exec(self.viewport().mapToGlobal(pos))


def tray_dock(win):
    """The Symbol Tray dock (made once, hidden until asked for)."""
    d = getattr(win, "_symbol_tray", None)
    if d is None:
        d = QDockWidget("Symbol Tray", win)
        d.setObjectName("SymbolTrayDock")
        d.setWidget(Tray(win))
        win.addDockWidget(Qt.RightDockWidgetArea, d)
        d.hide()
        win._symbol_tray = d
    return d


def show_tray(win):
    d = tray_dock(win)
    d.widget().fill()
    d.show()
    d.raise_()
    return d


def refresh_tray(win):
    d = getattr(win, "_symbol_tray", None)
    if d is not None:
        d.widget().fill()
