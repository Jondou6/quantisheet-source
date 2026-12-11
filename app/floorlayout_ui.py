"""Takeoff > Flooring Layout: roll goods and tile laid out on the
selected area (floorlayout.py does the arithmetic)."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog,
                               QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import annotate, floorlayout, measure_tools, settings, takeoff

TITLE = "Flooring Layout"
SEAM = "Flooring seam"


def outline(view):
    """The selected area in real units: {pts, holes, unit, ppu, name,
    page, plain} or None. plain False: the sheet has a separate vertical
    scale, so the layout can't be drawn back on it."""
    m = measure_tools.selected_measure(view)
    if not m or not m["polygon"] or m["type"] not in ("area", "volume"):
        return None
    a = m["annot"]
    pts = [(q[0], q[1]) for q in (a.vertices or [])]
    sc = view.scale(at=pts) if hasattr(view, "scale") else None
    if not sc or not sc.get("ppu") or len(pts) < 3:
        return None
    ppu = sc["ppu"]

    def real(ps):
        return [(q[0] / ppu, q[1] / ppu) for q in takeoff.real_pts(ps, sc)]
    holes = []
    for b in annotate.iter_annots(view.pg):
        subj = (b.info or {}).get("subject", "")
        parts = (subj.split(":", 5) + [""] * 6)[:6]
        if parts[0] == annotate.TAKEOFF and parts[1] == annotate.CUTOUT \
                and parts[5] == m["tag"] and b.vertices:
            holes.append(real([(q[0], q[1]) for q in b.vertices]))
    return {"pts": real(pts), "holes": holes, "unit": sc.get("unit", "ft"),
            "ppu": ppu, "name": m["group"], "page": view.page,
            "plain": not takeoff.two_scales(sc)}


class Preview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.shape = None
        self.res = None
        self.setMinimumSize(360, 300)

    def show_layout(self, shape, res):
        self.shape, self.res = shape, res
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(250, 250, 252))
        if not self.shape:
            return
        pts = self.shape["pts"]
        xs = [q[0] for q in pts]
        ys = [q[1] for q in pts]
        w = max(max(xs) - min(xs), 1e-9)
        h = max(max(ys) - min(ys), 1e-9)
        k = min((self.width() - 30) / w, (self.height() - 30) / h)
        ox = (self.width() - w * k) / 2 - min(xs) * k
        oy = (self.height() - h * k) / 2 - min(ys) * k

        def poly(ps):
            return QPolygonF([QPointF(ox + q[0] * k, oy + q[1] * k)
                              for q in ps])
        from PySide6.QtGui import QPainterPath
        clip = QPainterPath()
        clip.addPolygon(poly(pts))
        clip.closeSubpath()
        for hole in self.shape["holes"]:
            hp = QPainterPath()
            hp.addPolygon(poly(hole))
            hp.closeSubpath()
            clip = clip.subtracted(hp)
        res = self.res
        p.save()
        p.setClipPath(clip)
        if res and res["kind"] == "roll":
            for i, s in enumerate(res["strips"]):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(205, 225, 245) if i % 2 else
                           QColor(225, 238, 250))
                p.drawPolygon(poly(s["box"]))
        elif res:
            for c in res["cells"][:6000]:
                p.setPen(QPen(QColor(120, 130, 140), 0.6))
                p.setBrush(QColor(232, 240, 232) if c["whole"] else
                           QColor(250, 222, 190))
                p.drawPolygon(poly(c["box"]))
        p.restore()
        if res and res["kind"] == "roll":
            pen = QPen(QColor(200, 40, 40), 2.0, Qt.DashLine)
            p.setPen(pen)
            for s in res["seams"]:
                a, b = s["line"]
                p.drawLine(QPointF(ox + a[0] * k, oy + a[1] * k),
                           QPointF(ox + b[0] * k, oy + b[1] * k))
        p.setPen(QPen(QColor(30, 30, 40), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(poly(pts))
        for hole in self.shape["holes"]:
            p.drawPolygon(poly(hole))


def _spin(lo, hi, val, step=0.5, dec=2, suffix=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(step)
    s.setValue(val)
    if suffix:
        s.setSuffix(suffix)
    return s


class FlooringDialog(QDialog):
    def __init__(self, view, shape, parent=None):
        super().__init__(parent)
        self.view = view
        self.shape = shape
        self.res = None
        self.setWindowTitle(TITLE)
        self.resize(900, 600)
        u = " " + shape["unit"]
        g = settings.get
        h = QHBoxLayout(self)
        left = QVBoxLayout()
        self.kind = QComboBox()
        self.kind.addItem("Roll goods (carpet, sheet vinyl)", "roll")
        self.kind.addItem("Tile or plank", "tile")
        left.addWidget(self.kind)
        self.stack = QStackedWidget()
        # roll goods
        rw = QWidget()
        rf = QFormLayout(rw)
        self.roll = _spin(0.5, 60, float(g("floor_roll", 12) or 12),
                          suffix=u)
        self.run = QComboBox()
        self.run.addItem("Along the sheet (left to right)", 0.0)
        self.run.addItem("Up the sheet", 90.0)
        self.trim = _spin(0, 5, float(g("floor_trim", 0.25) or 0), 0.25,
                          suffix=u)
        self.repeat = _spin(0, 20, 0, 0.25, suffix=u)
        rf.addRow("Roll width", self.roll)
        rf.addRow("Strips run", self.run)
        rf.addRow("Trim on each strip end", self.trim)
        rf.addRow("Pattern repeat (0 for none)", self.repeat)
        self.stack.addWidget(rw)
        # tile
        tw = QWidget()
        tf = QFormLayout(tw)
        self.tw = _spin(0.05, 20, float(g("floor_tile_w", 2) or 2), 0.25, 3,
                        suffix=u)
        self.tl = _spin(0.05, 40, float(g("floor_tile_l", 2) or 2), 0.25, 3,
                        suffix=u)
        self.joint = _spin(0, 1, 0, 0.005, 4, suffix=u)
        self.start = QComboBox()
        self.start.addItem("A whole piece in the corner", "corner")
        self.start.addItem("Centred (matching cuts at both walls)", "center")
        self.stag = QComboBox()
        self.stag.addItem("Straight (stacked)", 0.0)
        self.stag.addItem("Brick (half a piece)", 0.5)
        self.stag.addItem("Thirds (a third of a piece)", 1 / 3)
        self.turn = QComboBox()
        self.turn.addItem("Square to the sheet", 0.0)
        self.turn.addItem("On the diagonal (45 degrees)", 45.0)
        self.extra = QSpinBox()
        self.extra.setRange(0, 50)
        self.extra.setValue(int(g("floor_extra", 10) or 0))
        self.extra.setSuffix(" %")
        self.box = QSpinBox()
        self.box.setRange(0, 1000)
        self.box.setSpecialValueText("not by the box")
        tf.addRow("Piece width", self.tw)
        tf.addRow("Piece length", self.tl)
        tf.addRow("Joint", self.joint)
        tf.addRow("Start", self.start)
        tf.addRow("Pattern", self.stag)
        tf.addRow("Laid", self.turn)
        tf.addRow("Extra on the order", self.extra)
        tf.addRow("Pieces in a box", self.box)
        self.stack.addWidget(tw)
        left.addWidget(self.stack)
        self.out = QLabel()
        self.out.setWordWrap(True)
        self.out.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left.addWidget(self.out, 1)
        row = QHBoxLayout()
        self.draw_btn = QPushButton("Draw Seams on the Sheet")
        self.draw_btn.clicked.connect(lambda: self.draw_seams())
        copy = QPushButton("Copy Summary")
        copy.clicked.connect(self.copy)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for b in (self.draw_btn, copy, close):
            row.addWidget(b)
        left.addLayout(row)
        h.addLayout(left, 2)
        self.preview = Preview()
        h.addWidget(self.preview, 3)
        self.kind.currentIndexChanged.connect(lambda _i: self.work())
        for w in (self.roll, self.trim, self.repeat, self.tw, self.tl,
                  self.joint):
            w.valueChanged.connect(lambda _v: self.work())
        for w in (self.extra, self.box):
            w.valueChanged.connect(lambda _v: self.work())
        for w in (self.run, self.start, self.stag, self.turn):
            w.currentIndexChanged.connect(lambda _i: self.work())
        self.work()

    def work(self):
        s = self.shape
        kind = self.kind.currentData()
        self.stack.setCurrentIndex(0 if kind == "roll" else 1)
        try:
            if kind == "roll":
                self.res = floorlayout.roll_goods(
                    s["pts"], self.roll.value(), self.run.currentData(),
                    self.trim.value(), self.repeat.value(), s["holes"])
            else:
                self.res = floorlayout.tiles(
                    s["pts"], self.tw.value(), self.tl.value(),
                    self.joint.value(), self.start.currentData(),
                    self.stag.currentData(), self.turn.currentData(),
                    s["holes"], self.extra.value() / 100.0,
                    self.box.value())
        except floorlayout.LayoutError as e:
            self.res = None
            self.out.setText(str(e))
            self.preview.show_layout(s, None)
            self.draw_btn.setEnabled(False)
            return None
        for key, w in (("floor_roll", self.roll), ("floor_trim", self.trim),
                       ("floor_tile_w", self.tw), ("floor_tile_l", self.tl),
                       ("floor_extra", self.extra)):
            settings.set(key, w.value())
        self.lines = floorlayout.summary(self.res, s["unit"], s["name"])
        self.out.setText("<br>".join(
            ("<b>" + ln + "</b>") if i == 0 else ln
            for i, ln in enumerate(self.lines)))
        self.preview.show_layout(s, self.res)
        self.draw_btn.setEnabled(kind == "roll" and s["plain"]
                                 and bool(self.res["seams"]))
        self.draw_btn.setToolTip(
            "" if s["plain"] else "Not on a sheet with a separate "
            "vertical scale")
        return self.res

    def copy(self):
        QApplication.clipboard().setText("\n".join(getattr(self, "lines",
                                                           [])))

    def draw_seams(self):
        """The seams as dashed lines on the sheet (markups, not takeoff:
        they add to no quantity). One undo step."""
        res, s = self.res, self.shape
        if not res or res["kind"] != "roll" or not s["plain"]:
            return 0
        k = s["ppu"]
        marks = []
        for seam in res["seams"]:
            a, b = seam["line"]
            marks.append((s["page"], "add_line", {
                "pts": [[a[0] * k, a[1] * k], [b[0] * k, b[1] * k]],
                "subject": SEAM, "color": [0.8, 0.1, 0.1], "width": 1.5,
                "dashes": [6, 4],
                "note": f"{s['name'] or 'Flooring'} seam, "
                        f"{seam['length']:.1f} {s['unit']}"}))
        n = self.view.apply_marks(marks) if marks else 0
        self.view.status.emit(f"Drew {len(marks)} seam line(s) - Ctrl+Z "
                              "takes them off")
        return n


def open_dialog(win, show=True):
    v = getattr(win, "_view", None)
    if not v:
        return None
    shape = outline(v)
    if shape is None:
        QMessageBox.information(
            win, TITLE, "Select one area measurement first (click it), on "
            "a sheet with a scale. The layout is worked out for that "
            "area, less its cutouts.")
        return None
    d = FlooringDialog(v, shape, win)
    if show:
        d.exec()
    return d
