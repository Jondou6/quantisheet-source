"""Help > Guided First Job (plan item 9): a first takeoff in about ten
minutes, on a made-up practice plan, with each step ticking itself off.

    1. Open the practice plan     (a made-up two-room plan, made here)
    2. Set the scale              (drag along the 24'-0" dimension)
    3. Measure a wall             (a length)
    4. Measure Room 101's area    (it is 384 SF: the step says how close)
    5. Count the doors            (there are 3)
    6. See your totals            (the Takeoff panel)

The window stays beside the drawing and watches the takeoff: nothing has
to be clicked to move on. The plan is not a real drawing, and it is
written to a temporary folder, never into a job.
"""
import logging
import os
import tempfile
import time

import fitz
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QLabel, QPushButton, QVBoxLayout)

log = logging.getLogger(__name__)

FT = 9.0                        # points per foot: 1/8" = 1'-0"
ROOM_SF = 384.0                 # Room 101: 24 ft x 16 ft
DOORS = 3
NAME = "QuantiSheet practice plan.pdf"

STEPS = [
    ("open", "Open the practice plan",
     "Click <b>Open the Practice Plan</b> below. It is a made-up two-room "
     "plan, not a real job."),
    ("scale", "Set the scale",
     "Click <b>Set Scale</b> on the left bar. Drag from one end of the "
     "<b>24'-0\"</b> dimension under Room 101 to the other end, then "
     "type <b>24</b> feet."),
    ("length", "Measure a wall",
     "Click <b>Length</b>, then drag along a wall from one corner to "
     "the next."),
    ("area", "Measure Room 101's area",
     "Click <b>Area</b>, click each corner of Room 101 and double-click "
     "the last one. The room is 24 ft by 16 ft."),
    ("count", "Count the doors",
     "Click <b>Count</b>, then click each door swing. There are three. "
     "Press Esc when you're done."),
    ("totals", "See your totals",
     "Open the <b>Takeoff</b> tab in the panel on the left: every "
     "measurement, added up for you."),
]


def make_plan(path):
    """The practice plan: two rooms, three doors, one dimension."""
    doc = fitz.open()
    p = doc.new_page(width=792, height=612)
    x0, y0 = 150.0, 180.0
    a = fitz.Rect(x0, y0, x0 + 24 * FT, y0 + 16 * FT)         # Room 101
    b = fitz.Rect(a.x1, y0, a.x1 + 16 * FT, y0 + 16 * FT)     # Room 102
    for r in (a, b):
        p.draw_rect(r, color=(0, 0, 0), width=2)
    p.insert_text((a.x0 + 70, a.y0 + 70), "ROOM 101", fontsize=11)
    p.insert_text((b.x0 + 40, b.y0 + 70), "ROOM 102", fontsize=11)
    for cx, cy in ((a.x0 + 40, a.y1), (b.x0 + 30, b.y1), (a.x1, a.y0 + 50)):
        p.draw_line((cx, cy), (cx + 27, cy), color=(1, 1, 1), width=3)
        p.draw_line((cx, cy), (cx, cy - 27), width=1)
        p.draw_curve((cx, cy - 27), (cx + 20, cy - 24), (cx + 27, cy),
                     width=0.6)
    dy = a.y1 + 40                              # the dimension to set by
    p.draw_line((a.x0, dy), (a.x1, dy), width=0.7)
    for x in (a.x0, a.x1):
        p.draw_line((x, dy - 6), (x, dy + 6), width=0.7)
    p.insert_text((a.x0 + 90, dy - 5), "24'-0\"", fontsize=10)
    p.insert_text((150, 90), "PRACTICE PLAN", fontsize=18)
    p.insert_text((150, 110), "Made up for the Guided First Job. Not a "
                  "real drawing.   SCALE: 1/8\" = 1'-0\"", fontsize=9)
    p.insert_text((640, 580), "A-101", fontsize=14)
    doc.save(path)
    doc.close()
    return path


def practice_path():
    d = os.path.join(tempfile.gettempdir(), "quantisheet-practice")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, NAME)


def progress(doc, path="", totals_shown=False):
    """{step key: (done, note)} for the open document."""
    from . import annotate
    out = {k: (False, "") for k, _t, _h in STEPS}
    if doc is None or os.path.basename(path or "") != NAME:
        return out
    out["open"] = (True, "")
    try:
        sc = annotate.read_scales(doc).get(0)
        items = [it for it in annotate.takeoff_items(doc)
                 if it.get("page") == 0]
    except Exception:                                     # noqa: BLE001
        log.debug("guided job progress", exc_info=True)
        return out
    if sc:
        off = abs(sc["ppu"] - FT) / FT
        out["scale"] = (True, "Spot on." if off <= 0.02 else
                        "Set, but it looks off: the dimension is 24 ft. "
                        "Set Scale again to fix it.")
    kinds = {}
    for it in items:
        kinds.setdefault(str(it.get("type") or ""), []).append(it)
    lengths = kinds.get("length") or kinds.get("perimeter") or []
    if lengths:
        out["length"] = (True, f"{float(lengths[0].get('value') or 0):.1f} "
                               f"{lengths[0].get('unit') or ''}".strip())
    if kinds.get("area"):
        best = min(kinds["area"],
                   key=lambda it: abs(float(it.get("value") or 0) - ROOM_SF))
        v = float(best.get("value") or 0)
        off = abs(v - ROOM_SF) / ROOM_SF
        out["area"] = (True, f"{v:,.0f} SF. The room is {ROOM_SF:,.0f} SF"
                       + (": spot on." if off <= 0.03 else
                          f", so you're {off * 100:.0f}% off. Check the "
                          "scale and the corners."))
    n = sum(int(round(float(it.get("value") or 0)))
            for it in kinds.get("count", []))
    if n:
        out["count"] = (n >= DOORS, f"{n} of {DOORS}" if n != DOORS
                        else "All 3.")
    done_before = all(out[k][0] for k in ("scale", "length", "area", "count"))
    out["totals"] = (bool(totals_shown and done_before), "")
    return out


class GuidedJob(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Guided First Job")
        self.setWindowFlag(Qt.Tool, True)
        self.started = None
        self.finished = None
        v = QVBoxLayout(self)
        self.head = QLabel("<h3>Your first takeoff, in about 10 minutes"
                           "</h3>Do each step on the drawing. They tick "
                           "themselves off.")
        self.head.setWordWrap(True)
        v.addWidget(self.head)
        self.rows = {}
        for key, title, _hint in STEPS:
            lab = QLabel()
            lab.setWordWrap(True)
            lab.setTextFormat(Qt.RichText)
            v.addWidget(lab)
            self.rows[key] = lab
        self.open_btn = QPushButton("Open the Practice Plan")
        self.open_btn.clicked.connect(lambda: self.open_plan())
        v.addWidget(self.open_btn)
        self.clock = QLabel()
        v.addWidget(self.clock)
        v.addStretch(1)
        self.resize(340, 520)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def open_plan(self):
        path = make_plan(practice_path())
        ok = self.win.open_path(path)
        if self.started is None:
            self.started = time.time()
        self.refresh()
        return ok

    def state(self):
        w = self.win
        v = getattr(w, "_view", None)
        dock = getattr(w, "takeoff_dock", None)
        shown = False
        try:
            shown = dock is not None and dock.isVisible() and \
                not dock.visibleRegion().isEmpty()
        except Exception:                                 # noqa: BLE001
            pass
        return progress(v.doc if v is not None else None,
                        getattr(w, "_path", "") or "", shown)

    def refresh(self):
        st = self.state()
        current = next((k for k, _t, _h in STEPS if not st[k][0]), None)
        for i, (key, title, hint) in enumerate(STEPS, 1):
            done, note = st[key]
            mark = "✓" if done else ("➜" if key == current else "○")
            text = f"<b>{mark} {i}. {title}</b>"
            if note:
                text += f" <span style='color:#0f766e'>{note}</span>"
            if key == current:
                text += f"<br>{hint}"
            self.rows[key].setText(text)
        self.open_btn.setVisible(not st["open"][0])
        if current is None and self.finished is None and self.started:
            self.finished = time.time()
        if self.started:
            end = self.finished or time.time()
            mins, secs = divmod(int(end - self.started), 60)
            self.clock.setText(
                (f"<b>Done in {mins} min {secs:02d} s.</b> That is a real "
                 "takeoff: the same steps work on your own drawings. Close "
                 "the practice plan without saving."
                 if self.finished else f"Time so far: {mins}:{secs:02d}"))
            self.clock.setWordWrap(True)
        return st


def start(win, show=True):
    dlg = GuidedJob(win)
    win._guided_job = dlg
    if show:
        dlg.show()
    return dlg
