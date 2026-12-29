"""The start page shown when no document is open.

Stage 3 (Oct 19): same content, restyled - cards with an icon tile, a bold
title and a quiet subtitle; recent files with the name first and the
folder after it in grey.
"""
import os

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea,
                               QSizePolicy,
                               QStyle, QStyledItemDelegate, QToolButton,
                               QVBoxLayout, QWidget)

from . import icons, settings, theme


RECENT_SHOWN = 5          # recent files on the start page (Jon, Oct 18)
CARD_HEIGHT = 72
ROW_HEIGHT = 40

# the first screen's cards: (menu command, title, subtitle, icon); a card
# shows only when its command is there (main_window._build_start_page)
START_CARDS = (
    ("Open", "Open a PDF", "Drawings, specs or any PDF", "open"),
    ("Open Project Folder", "Open a project folder",
     "Every sheet of a job in one list", "folder"),
    ("Compare", "Compare revisions",
     "Overlay, changes and text in one window", "overlay"),
    # the service desk and Back Office belong on the first
    # screen too (review 2, Nov 4); each shows only when there
    ("Service Work Order", "Service desk",
     "Calls, dispatch, agreements, backflow tests", "crew"),
    # the calculators need no drawing (chief, Dec 9: a user
    # looked for them on the first screen)
    ("Calculators", "Calculators",
     "Concrete, tile, stucco, framing, steel, metric - no PDF needed",
     "measure_volume"),
    ("QuantiSheet Back Office", "Back Office",
     "Time, payables, job cost, payroll", "dollar"),
    ("New From Form Library", "New from a form",
     "RFIs, transmittals, daily reports", "form"),
    ("Aerial Photo Page", "Aerial photo of a site",
     "Free USGS photo, scaled for takeoff", "photo"),
    ("Generate Set", "Generate a starter set",
     "A brief in, ten sheets out", "layers"),
    ("Scheduler (Gantt)", "Build a schedule",
     "Gantt chart and critical path - no PDF needed", "gantt"),
    # the homeowner side of a residential job (Dec 12)
    ("Leads & Homeowners", "Leads & homeowners",
     "Follow-ups, selections, change orders to sign", "crew"),
    ("Bid Tabs", "Bid tabs and pricing",
     "Unit prices from public bids", "bidtabs"),
    ("Command Search", "Find a command",
     "Ctrl+K, then type", "command"),
    ("Help Center & Tutorials", "Tutorials",
     "Step-by-step, with Show Me (F1)", "info"),
    ("Open Practice Drawings", "Practice drawings",
     "A safe set to try every tool on", "layers"),
)


class StartCard(QToolButton):
    """A quick-start card: icon tile, bold title, grey subtitle. The labels
    let clicks through, so the whole card is one button."""

    def __init__(self, label, subtitle, icon, parent=None):
        super().__init__(parent)
        self.setObjectName("StartCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{label}: {subtitle}")
        self.setToolTip(f"{label}: {subtitle}")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        tile = QLabel()
        tile.setObjectName("StartCardIcon")
        tile.setFixedSize(40, 40)
        tile.setAlignment(Qt.AlignCenter)
        tile.setPixmap(icons.icon(icon).pixmap(22, 22))
        self.tile = tile
        self._icon = icon
        text = QVBoxLayout()
        text.setSpacing(1)
        self.title = QLabel(label)
        self.title.setObjectName("StartCardTitle")
        self.sub = QLabel(subtitle)
        self.sub.setObjectName("StartCardSub")
        self.sub.setMinimumWidth(10)        # long subtitles elide, not grow
        self._sub_full = subtitle
        text.addStretch(1)
        text.addWidget(self.title)
        text.addWidget(self.sub)
        text.addStretch(1)
        row.addWidget(tile)
        row.addLayout(text, 1)
        for w in (tile, self.title, self.sub):
            w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        theme.hub.changed.connect(self._retint)

    def fit(self):
        """Tall enough for both lines at the size Windows actually draws
        them (Jon, Oct 30: with larger text the bottoms of g, p and y were
        cut off). Every card has the same fonts, so the same height."""
        for lab in (self.title, self.sub):
            lab.ensurePolished()
            lab.setMinimumHeight(lab.fontMetrics().height() + 2)
        m = self.layout().contentsMargins()
        text = self.title.minimumHeight() + 1 + self.sub.minimumHeight()
        need = m.top() + m.bottom() + max(text, self.tile.height()) + 4
        self.setFixedHeight(max(CARD_HEIGHT, need))
        return self.height()

    def showEvent(self, e):
        self.fit()                   # the style sheet's fonts are in now
        super().showEvent(e)

    def changeEvent(self, e):
        super().changeEvent(e)
        from PySide6.QtCore import QEvent
        if e.type() in (QEvent.FontChange, QEvent.StyleChange):
            self.fit()

    def text(self):                          # what the old cards returned
        return f"{self.title.text()}\n{self._sub_full}"

    def _retint(self, *_):
        try:
            self.tile.setPixmap(icons.icon(self._icon).pixmap(22, 22))
        except RuntimeError:                 # card already deleted
            pass

    def resizeEvent(self, e):
        super().resizeEvent(e)
        room = max(10, self.width() - 14 - 40 - 12 - 14)
        fm = QFontMetrics(self.sub.font())
        self.sub.setText(fm.elidedText(self._sub_full, Qt.ElideRight, room))


class RecentDelegate(QStyledItemDelegate):
    """File name in the text colour, its folder after it in grey."""

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width(), ROW_HEIGHT)

    def paint(self, p, option, index):
        path = index.data(Qt.UserRole)
        if not path:
            return super().paint(p, option, index)
        p.save()
        r = option.rect.adjusted(4, 2, -4, -2)
        if option.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color("surface2"))
            p.drawRoundedRect(r, 8, 8)
        icon = index.data(Qt.DecorationRole)
        x = r.left() + 10
        if icon is not None:
            icon.paint(p, QRect(x, r.center().y() - 9, 18, 18))
            x += 30
        name = os.path.basename(path)
        folder = os.path.dirname(path)
        f = QFont(option.font)
        f.setWeight(QFont.DemiBold)
        fm = QFontMetrics(f)
        room = r.right() - 10 - x
        name_txt = fm.elidedText(name, Qt.ElideMiddle, int(room * 0.6))
        p.setFont(f)
        p.setPen(theme.color("text"))
        nr = QRect(x, r.top(), fm.horizontalAdvance(name_txt) + 2, r.height())
        p.drawText(nr, Qt.AlignVCenter | Qt.AlignLeft, name_txt)
        f2 = QFont(option.font)
        fm2 = QFontMetrics(f2)
        x2 = nr.right() + 14
        folder_txt = fm2.elidedText(folder, Qt.ElideMiddle,
                                    max(0, r.right() - 10 - x2))
        p.setFont(f2)
        p.setPen(theme.color("faint" if theme.is_dark() else "muted"))
        p.drawText(QRect(x2, r.top(), r.right() - 10 - x2, r.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, folder_txt)
        p.restore()


def christmas(day=None):
    """Christmas on the start page: Dec 1 to Jan 6 on this computer's
    calendar. Off by itself on Jan 7, back on Dec 1; the web app's first
    screen uses the same days (web_app/web-qs.js christmas())."""
    import datetime
    day = day or datetime.date.today()
    return day.month == 12 or (day.month == 1 and day.day <= 6)


def paint_hat(p):
    """The Santa hat (the web app's), on a 48 x 40 grid, with the painter
    already placed and scaled."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QBrush, QColor, QPainterPath, QPen
    cone = QPainterPath(QPointF(5, 31))
    cone.cubicTo(7, 18, 15, 6, 28, 5)
    cone.cubicTo(36, 4.5, 42, 9, 42, 17)
    cone.cubicTo(42, 21, 40, 24, 39, 25)
    cone.cubicTo(38, 19, 35, 15, 31, 15)
    cone.cubicTo(33, 21, 36, 26, 39, 31)
    cone.closeSubpath()
    p.setPen(QPen(QColor("#8f0b20"), 1))
    p.setBrush(QBrush(QColor("#c8102e")))
    p.drawPath(cone)
    p.setPen(QPen(QColor("#c9d3d1"), 1))
    p.setBrush(QBrush(QColor("#ffffff")))
    p.drawRoundedRect(QRectF(2, 28, 40, 9), 4.5, 4.5)
    p.drawEllipse(QPointF(40, 27), 5, 5)


class MerryLabel(QLabel):
    """"Merry Christmas" with the Santa hat worn by the "M": the brim sits
    on top of the letter, tilted a little, touching it with no gap (chief,
    Dec 15; the web app's first screen does the same). The hat is never on
    the QuantiSheet name or icon."""
    BRIM_X, BRIM_Y = 22, 37        # middle and bottom of the brim (48 x 40)

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignLeft | Qt.AlignBottom)

    def _geometry(self):
        from PySide6.QtGui import QFontMetricsF
        fm = QFontMetricsF(self.font())
        hat_w = fm.height() * 1.15
        k = hat_w / 48
        sink = max(1.0, fm.height() * 0.05)          # fur over the letter's top
        lift = self.BRIM_Y * k - sink - (fm.ascent() - fm.capHeight())
        # the brim's left end reaches past the M's left edge: room for it
        left = self.BRIM_X * k + 2 - fm.horizontalAdvance("M") / 2
        return fm, k, sink, max(0, int(lift + 0.999) + 2), max(0, int(left + 0.999))

    def changeEvent(self, ev):
        super().changeEvent(ev)
        from PySide6.QtCore import QEvent
        if ev.type() in (QEvent.FontChange, QEvent.StyleChange, QEvent.PolishRequest):
            self._margins()

    def _margins(self):
        g = self._geometry()
        self.setContentsMargins(g[4], g[3], 0, 0)

    def showEvent(self, ev):
        self._margins()
        super().showEvent(ev)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        from PySide6.QtGui import QPainter
        fm, k, sink, _, _ = self._geometry()
        r = self.contentsRect()
        x0 = r.left()
        baseline = r.bottom() + 1 - fm.descent()
        cap_top = baseline - fm.capHeight()
        m_mid = x0 + fm.horizontalAdvance("M") / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(m_mid, cap_top + sink)           # the brim's middle, on the M
        p.rotate(8)                                  # tipped toward the hat's tip
        p.scale(k, k)
        p.translate(-self.BRIM_X, -self.BRIM_Y)
        paint_hat(p)
        p.end()


# the family of apps QuantiSheet is part of (web_app/web-qs.js SUITE_URL)
SUITE_URL = "https://quantisuite.com/"


class StartPage(QWidget):
    open_path = Signal(str)

    def __init__(self, actions, parent=None):
        """actions: [(label, subtitle, icon, QAction)]"""
        super().__init__(parent)
        self.setObjectName("StartPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        # the page scrolls inside the window instead of making the window
        # taller than the screen (Stage 3 cards are taller)
        wrap = QVBoxLayout(self)
        wrap.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("StartScroll")
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("StartBody")
        body.setAttribute(Qt.WA_StyledBackground, True)
        scroll.setWidget(body)
        wrap.addWidget(scroll)
        self.scroll = scroll
        outer = QHBoxLayout(body)
        outer.addStretch(1)
        col = QVBoxLayout()
        col.setSpacing(10)
        col.addStretch(1)
        title = QLabel("QuantiSheet")
        title.setObjectName("StartTitle")
        sub = QLabel("Drawings, takeoff, estimating and project control "
                     "in one place.")
        sub.setObjectName("StartSub")
        self.xmas = None
        # QuantiSheet is one of the QuantiSuite apps (Jon, Dec 29: the
        # start screen "says nothing about quantisuite"): one quiet line
        suite = QLabel("Part of QuantiSuite")
        suite.setObjectName("StartSuite")
        self.suite = suite
        col.addWidget(title)
        col.addWidget(sub)
        col.addWidget(suite)
        heads = [title, sub, suite]
        if christmas():
            merry = MerryLabel("Merry Christmas")
            merry.setObjectName("StartXmasMerry")
            merry.setStyleSheet("color:#c8102e;font-size:16pt;font-weight:700;")
            reason = QLabel("Jesus is the reason for the season")
            reason.setObjectName("StartXmasReason")
            reason.setStyleSheet("color:#1f8a5b;font-size:12pt;font-weight:600;")
            col.addSpacing(4)
            col.addWidget(merry)
            col.addWidget(reason)
            heads += [merry, reason]
            self.xmas = (merry, reason)
        self._heads = tuple(heads)
        # a newer team build waiting (Nov 2, updatecheck_ui): one line
        self.update_line = QPushButton()
        self.update_line.setObjectName("StartUpdate")
        self.update_line.setCursor(Qt.PointingHandCursor)
        self.update_line.setFlat(True)
        self.update_line.setStyleSheet(
            "QPushButton#StartUpdate{text-align:left;padding:6px 10px;"
            "border:1px solid #2f6fdf;border-radius:6px;color:#2f6fdf;}")
        self.update_line.setVisible(False)
        self._update_click = None
        self.update_line.clicked.connect(self._update_clicked)
        col.addWidget(self.update_line)
        col.addSpacing(12)
        col.addWidget(self._section("Get started"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.cards = []
        for i, (label, subtitle, icon, action) in enumerate(actions):
            b = StartCard(label, subtitle, icon)
            # every card the same size, whatever its text (Jon, Oct 18)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setMinimumWidth(300)
            b.fit()                   # at least CARD_HEIGHT, more for big text
            b.clicked.connect(action.trigger)
            grid.addWidget(b, i // 2, i % 2)
            self.cards.append(b)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        col.addLayout(grid)
        col.addSpacing(14)
        col.addWidget(self._section("Recent files"))
        self.recent = QListWidget()
        self.recent.setObjectName("StartRecent")
        self.recent.setItemDelegate(RecentDelegate(self.recent))
        self.recent.setMouseTracking(True)
        self.recent.setCursor(Qt.PointingHandCursor)
        self.recent.setIconSize(QSize(18, 18))
        self.recent.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # a click opens it; Enter too. A double-click sends both signals
        # (and a second click), so the same file within a second is ignored
        self._last_open = (None, 0.0)
        self.recent.itemActivated.connect(self._open_item)
        self.recent.itemClicked.connect(self._open_item)
        col.addWidget(self.recent)
        col.addSpacing(6)
        tip = QLabel("Tip: press <b>Ctrl+K</b> and type to find any command. "
                     "New here? Press <b>F1</b> for tutorials.")
        tip.setObjectName("StartTip")
        tip.setWordWrap(True)          # large text: wrap, never cut
        col.addWidget(tip)
        # and at the foot, a quiet link to QuantiSuite and its other apps
        links = QLabel(
            f'<a href="{SUITE_URL}" style="text-decoration:none">QuantiSuite</a>'
            f'&nbsp;&nbsp;·&nbsp;&nbsp;'
            f'<a href="{SUITE_URL}#apps" style="text-decoration:none">'
            f'QuantiSuite apps</a>')
        links.setObjectName("StartSuiteLinks")
        links.setTextFormat(Qt.RichText)
        links.setOpenExternalLinks(True)
        links.setToolTip("QuantiSuite, the family of apps QuantiSheet "
                         "belongs to, opens in your web browser")
        self.suite_links = links
        col.addSpacing(4)
        col.addWidget(links)
        col.addStretch(2)
        w = QWidget()
        w.setLayout(col)
        w.setMaximumWidth(780)
        outer.addWidget(w, 3)
        outer.addStretch(1)
        self.refresh()

    def showEvent(self, e):
        # the big title and the line under it: never shorter than their
        # text (Jon, Oct 30: the top of "QuantiSheet" was cut off)
        for lab in self._heads:
            lab.ensurePolished()
            lab.setMinimumHeight(lab.fontMetrics().height() + 4)
        super().showEvent(e)

    def set_update(self, text, on_click=None):
        """Show the 'update available' line (text), or hide it (None)."""
        self._update_click = on_click
        self.update_line.setText(text or "")
        self.update_line.setVisible(bool(text))

    def _update_clicked(self):
        if self._update_click:
            self._update_click()

    @staticmethod
    def _section(text):
        lab = QLabel(text.upper())
        lab.setObjectName("StartSection")
        return lab

    def _open_item(self, it):
        import time
        path = it.data(Qt.UserRole)
        if not path:
            return False
        last, when = self._last_open
        now = time.monotonic()
        if path == last and now - when < 1.0:
            return False
        self._last_open = (path, now)
        self.open_path.emit(path)
        return True

    def refresh(self):
        self.recent.clear()
        items = settings.recent(RECENT_SHOWN)
        for p in items:
            it = QListWidgetItem(icons.icon("open"), f"{os.path.basename(p)}"
                                 f"    —    {os.path.dirname(p)}")
            it.setData(Qt.UserRole, p)
            it.setToolTip(p)
            self.recent.addItem(it)
        if not items:
            it = QListWidgetItem("Files you open will appear here.")
            it.setFlags(Qt.NoItemFlags)
            self.recent.addItem(it)
        # tall enough for every row shown - no scroll bar, no empty space
        rows = max(1, self.recent.count())
        f = self.recent.frameWidth() * 2
        self.recent.setFixedHeight(rows * ROW_HEIGHT + f + 12)
