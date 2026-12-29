"""Takeoff > Scale… (Dec 28, chief's takeoff brief; Jon: "YES"): one window
for the three ways to set a sheet's scale, and for details drawn at
another scale.

1. Pick a standard scale (architectural, engineering, metric), for this
   sheet or every sheet.
2. Draw a known length: the window steps aside and Calibrate starts (draw
   along a dimension, type what it measures).
3. Read the sheet: the sheet's own scale note, graphic scale and
   dimensions are read (autoscale.detect: from text, never from counting
   pixels - the patent design rule in takeoff.py). What was found and
   where it came from is shown, and NOTHING is set until you press Use
   This Scale.

A detail at another scale (an enlarged plan, a section): pick its scale
here and drag a box around it. Measurements inside the box use the
detail's scale; the sheet's own scale doesn't change (a viewport, the
same as Takeoff > Viewport, with no further questions).

The logic for each way is the existing one (apply_scale_preset, the
calibrate tool, autoscale, add_viewport); this is the window.
"""
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QGroupBox, QHBoxLayout, QLabel, QPushButton,
                               QRadioButton, QVBoxLayout)

from . import annotate, takeoff

log = logging.getLogger(__name__)


def _presets():
    return [(fam, n, ppu, u) for fam, items in takeoff.PRESETS.items()
            for n, (ppu, u) in items]


def describe(sc):
    if not sc:
        return "No scale set on this sheet yet."
    name = sc.get("name") or takeoff.scale_text(sc["ppu"], sc["unit"])
    return f"This sheet: {name}"


def read_sheet(doc, page):
    """What Read the Sheet found on `page`: {label, ppu, unit, source,
    status, note} or None. Never sets anything."""
    from . import autoscale
    rows = autoscale.detect(doc, [page])
    r = rows[0] if rows else None
    if not r or not r.get("ppu"):
        return {"none": True, "note": (r or {}).get("note") or
                "No scale found on this sheet. Pick one or draw a known "
                "length.", "why": (r or {}).get("why")}
    return r


SOURCES = {"text": "the scale note", "ocr": "the scale note (read from "
           "the scan)", "civil": "the scale note", "graphic": "the graphic "
           "scale", "bar": "the graphic scale's numbers", "close-up":
           "the scale note, read close up", "dimensions": "the dimensions "
           "on the sheet"}


class ScaleDialog(QDialog):
    def __init__(self, win, parent=None):
        super().__init__(parent or win)
        self.win = win
        self.view = win._view
        self.found = None
        self.setWindowTitle("Scale")
        lay = QVBoxLayout(self)
        self.now = QLabel(describe(self.view.scale() if self.view else None))
        self.now.setStyleSheet("font-weight:600")
        lay.addWidget(self.now)

        # 1. standard
        g1 = QGroupBox("1. Pick a standard scale")
        l1 = QHBoxLayout(g1)
        self.fam = QComboBox()
        self.fam.addItems(list(takeoff.PRESETS))
        self.std = QComboBox()
        self.fam.currentTextChanged.connect(self._fill)
        l1.addWidget(self.fam)
        l1.addWidget(self.std, 1)
        self.every = QRadioButton("Every sheet")
        self.this = QRadioButton("This sheet")
        self.this.setChecked(True)
        l1.addWidget(self.this)
        l1.addWidget(self.every)
        b = QPushButton("Set")
        b.clicked.connect(self.set_standard)
        l1.addWidget(b)
        lay.addWidget(g1)

        # 2. draw
        g2 = QGroupBox("2. Draw a known length")
        l2 = QHBoxLayout(g2)
        l2.addWidget(QLabel("Draw along a dimension or a door you know, "
                            "then type what it measures."), 1)
        b = QPushButton("Draw a Line")
        b.clicked.connect(self.draw_length)
        l2.addWidget(b)
        lay.addWidget(g2)

        # 3. read
        g3 = QGroupBox("3. Read the sheet (you approve it)")
        l3 = QVBoxLayout(g3)
        r = QHBoxLayout()
        r.addWidget(QLabel("Reads the scale note, the graphic scale and the "
                           "dimensions. Nothing is set until you say so."),
                    1)
        b = QPushButton("Read This Sheet")
        b.clicked.connect(self.read)
        r.addWidget(b)
        l3.addLayout(r)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        l3.addWidget(self.result)
        self.use = QPushButton("Use This Scale")
        self.use.setEnabled(False)
        self.use.clicked.connect(self.approve)
        l3.addWidget(self.use, 0, Qt.AlignRight)
        lay.addWidget(g3)

        # detail regions
        g4 = QGroupBox("A detail drawn at another scale")
        l4 = QHBoxLayout(g4)
        self.region = QComboBox()
        for fam, n, ppu, u in _presets():
            self.region.addItem(n, (n, ppu, u))
        self.region.setCurrentIndex(max(0, self.region.findText(
            '1/2" = 1\'-0"')))
        l4.addWidget(QLabel("Its scale:"))
        l4.addWidget(self.region, 1)
        b = QPushButton("Draw Its Box")
        b.setToolTip("Drag a box around the detail: measurements inside it "
                     "use this scale; the sheet's own scale stays")
        b.clicked.connect(self.draw_region)
        l4.addWidget(b)
        lay.addWidget(g4)
        n = len(annotate.read_viewports(self.view.doc, self.view.page)) \
            if self.view else 0
        self.regions = QLabel(f"{n} detail region(s) on this sheet "
                              "(Takeoff > Viewports on This Page to remove "
                              "one)." if n else "")
        lay.addWidget(self.regions)

        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._fill(self.fam.currentText())
        cur = self.view.scale() if self.view else None
        if cur and cur.get("name"):
            for fam, n, _p, _u in _presets():
                if n == cur["name"]:
                    self.fam.setCurrentText(fam)
                    self.std.setCurrentText(n)
        else:
            i = self.std.findText('1/4" = 1\'-0"')
            if i >= 0:
                self.std.setCurrentIndex(i)

    def _fill(self, fam):
        self.std.clear()
        for n, (ppu, u) in takeoff.PRESETS.get(fam, []):
            self.std.addItem(n, (n, ppu, u))

    # ---- the ways -----------------------------------------------------
    def set_standard(self):
        d = self.std.currentData()
        if not d:
            return 0
        n = self.win.apply_scale_preset(d[0], d[1], d[2],
                                        all_pages=self.every.isChecked())
        self.now.setText(describe(self.view.scale()))
        return n

    def draw_length(self):
        self.accept()
        act = getattr(self.win, "_tool_actions", {}).get("calibrate")
        if act is not None:
            act.trigger()
        else:
            self.view.set_tool("calibrate")

    def read(self):
        v = self.view
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.found = read_sheet(v.doc, v.page)
        except Exception as e:                            # noqa: BLE001
            log.warning("read the sheet", exc_info=True)
            self.found = {"none": True, "note": f"Couldn't read it: {e}"}
        finally:
            QApplication.restoreOverrideCursor()
        f = self.found
        if f.get("none"):
            self.result.setText(f["note"])
            self.use.setEnabled(False)
            return f
        src = SOURCES.get(f.get("source"), f.get("source") or "the sheet")
        txt = f"Found <b>{f.get('label') or takeoff.scale_text(f['ppu'], f['unit'])}</b> from {src}."
        if f.get("status") == "check":
            txt += " <span style='color:#b54708'>Check it: " + \
                (f.get("note") or "it wasn't certain") + "</span>"
        dims = f.get("dims") or {}
        if dims.get("n"):
            txt += (" The dimensions agree." if dims.get("agree") else
                    " The dimensions don't agree - check before using it.")
        self.result.setText(txt)
        self.use.setEnabled(True)
        return f

    def approve(self):
        """Use This Scale: the person said yes."""
        f = self.found
        if not f or f.get("none"):
            return 0
        name = f.get("label") or takeoff.scale_text(f["ppu"], f["unit"])
        n = self.win.apply_scale_preset(name, f["ppu"], f["unit"],
                                        all_pages=False)
        self.now.setText(describe(self.view.scale()))
        self.use.setEnabled(False)
        return n

    def draw_region(self):
        d = self.region.currentData()
        v = self.view
        n = len(annotate.read_viewports(v.doc, v.page)) + 1
        v._region_next = {"scale": d, "name": f"Detail {n}"}
        self.accept()
        v.set_tool("viewport")
        v.status.emit(f"Drag a box around the detail drawn at {d[0]}")


def open_dialog(win):
    if not getattr(win, "_view", None):
        return None
    dlg = ScaleDialog(win)
    win._scale_dialog = dlg
    dlg.show()
    return dlg
