"""Markups that show their cost (plan item 18, step 2).

Select one or several takeoff measurements and the status bar says what
they cost and what they'd be at bid price, the same numbers Change Order
From Selected Markup starts from. Click it to make that change order.

    selection_cost(doc, refs) -> {"count", "cost", "price", "markup_pct",
                                  "unpriced", "text"} or None

Nothing is written: this only reads the takeoff and the estimate.
"""
import logging
from .dmoney import c2 as _c2

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QToolButton

from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

MOST = 300          # more selected than this: not priced on every click
EACH = 25           # up to this many are also priced one by one


def _money(v):
    return f"-${_c2(-v):,.2f}" if v < 0 else f"${_c2(v):,.2f}"


def job_markup(doc):
    """The job's overhead and profit as one percentage."""
    try:
        from . import proposal
        data = proposal.read(doc)
        oh = float(data.get("overhead") or 0)
        pr = float(data.get("profit") or 0)
        return ((1 + oh / 100) * (1 + pr / 100) - 1) * 100
    except Exception:                                     # noqa: BLE001
        log.debug("job markup", exc_info=True)
        return 0.0


def selection_cost(doc, refs):
    """What the selected takeoff measurements cost. None when none of
    `refs` is a takeoff measurement (a cloud, a note...)."""
    from . import annotate, money
    refs = [r for r in refs if r]
    if not refs or len(refs) > MOST:
        return None
    try:
        mine = [it for it in annotate.totals_items(doc)
                if it["ref"] in refs]
    except Exception:                                     # noqa: BLE001
        log.debug("selection items", exc_info=True)
        return None
    if not mine:
        return None
    pct = job_markup(doc)
    use = [it["ref"] for it in mine]
    try:
        cost, price, _problems = money.price_markups(doc, use, pct)
        unpriced = 0
        if len(use) <= EACH and len(use) > 1:
            unpriced = sum(1 for r in use if not float(
                money.price_markups(doc, [r], 0)[0]))
        elif not float(cost):
            unpriced = len(use)
    except Exception:                                     # noqa: BLE001
        log.warning("selection not priced", exc_info=True)
        return None
    cost, price, n = float(cost), float(price), len(use)
    what = "1 measurement" if n == 1 else f"{n} measurements"
    if unpriced == n:
        text = (f"{what}: not priced yet. Give it an assembly to see "
                "its cost.")
    else:
        text = f"{what}: {_money(cost)} cost"
        if abs(price - cost) >= 0.005:
            text += f", {_money(price)} at bid price"
        if unpriced:
            text += f" ({unpriced} not priced)"
    return {"count": n, "cost": cost, "price": price, "markup_pct": pct,
            "unpriced": unpriced, "text": text}


class CostChip(QToolButton):
    """The status bar button: the selection's cost; click for a change
    order from it."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.info = None
        self.setObjectName("CostChip")
        self.setAutoRaise(True)
        self.setToolTip("What the selected takeoff costs, priced through "
                        "its assemblies. Click to start a change order "
                        "from it.")
        self.clicked.connect(self.make_change)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.refresh)
        self._seen = set()

    def watch(self, view=None):
        """Follow the open drawing's selection (each drawing once)."""
        v = view or getattr(self.win, "_view", None)
        if v is not None and id(v) not in self._seen and \
                hasattr(v, "selection_changed"):
            self._seen.add(id(v))
            v.selection_changed.connect(self._timer.start)
        self._timer.start()

    def refresh(self):
        v = getattr(self.win, "_view", None)
        info = None
        if v is not None:
            try:
                info = selection_cost(v.doc, v.selected_refs())
            except Exception:                             # noqa: BLE001
                log.debug("cost chip", exc_info=True)
        self.info = info
        if info is None:
            self.hide()
        else:
            self.setText(info["text"])
            self.show()
        return info

    def make_change(self):
        try:
            return self.win.change_from_markup()
        except Exception:                                 # noqa: BLE001
            log.warning("change order from the cost chip", exc_info=True)
            return None


def install(win):
    chip = CostChip(win)
    win.cost_chip = chip

    def late():
        try:
            win.statusBar().addPermanentWidget(chip)
            win.tabs.currentChanged.connect(lambda _i: chip.watch())
            chip.watch()
        except Exception:                                 # noqa: BLE001
            log.warning("cost chip not installed", exc_info=True)
    QTimer.singleShot(0, late)
    return chip
