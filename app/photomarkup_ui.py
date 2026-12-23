"""Mark Up Photo (Dec 23): draw on a field photo before it goes into the
PDF. Pen, Arrow, Circle, Box and Text in red, yellow, black or white, with
Undo. The marks are burned into a new JPEG; the punch item keeps that
picture (a photo already saved in the PDF gets a marked-up copy, so the
original stays).

The marks are kept in image pixels, so the line width and text size follow
the photo's size, not the window's.
"""
import math

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QDialogButtonBox, QHBoxLayout, QInputDialog,
    QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

TOOLS = (("pen", "Pen"), ("arrow", "Arrow"), ("circle", "Circle"),
         ("box", "Box"), ("text", "Text"))
COLORS = (("Red", "#e0201b"), ("Yellow", "#ffd60a"), ("Black", "#111111"),
          ("White", "#ffffff"))
MAX_SIDE = 2400          # a marked-up photo is at most this many pixels


def stroke_width(img):
    return max(3.0, max(img.width(), img.height()) / 160.0)


def _arrow_head(a, b, size):
    ang = math.atan2(b.y() - a.y(), b.x() - a.x())
    pts = [b]
    for d in (2.6, -2.6):
        pts.append(QPointF(b.x() - size * math.cos(ang + d / 6),
                           b.y() - size * math.sin(ang + d / 6)))
    return QPolygonF(pts)


def paint_marks(p, img, marks):
    """Draw `marks` with painter `p` in image pixel coordinates."""
    w = stroke_width(img)
    p.setRenderHint(QPainter.Antialiasing)
    for m in marks:
        col = QColor(m.get("color") or COLORS[0][1])
        pen = QPen(col, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        pts = [QPointF(x, y) for x, y in m.get("pts") or []]
        kind = m.get("kind")
        if not pts:
            continue
        if kind == "pen":
            if len(pts) == 1:
                p.drawPoint(pts[0])
            else:
                p.drawPolyline(QPolygonF(pts))
        elif kind in ("arrow", "circle", "box") and len(pts) >= 2:
            a, b = pts[0], pts[-1]
            if kind == "arrow":
                p.drawLine(a, b)
                p.setBrush(col)
                p.drawPolygon(_arrow_head(a, b, w * 5))
            elif kind == "circle":
                p.drawEllipse(QRectF(a, b).normalized())
            else:
                p.drawRect(QRectF(a, b).normalized())
        elif kind == "text" and m.get("text"):
            f = QFont()
            f.setPixelSize(int(w * 7))
            f.setBold(True)
            p.setFont(f)
            # a dark or light edge so the words read on any photo
            edge = QColor("#000000" if col.lightness() > 110 else "#ffffff")
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                p.setPen(QPen(edge))
                p.drawText(pts[0] + QPointF(dx * w / 3, dy * w / 3),
                           m["text"])
            p.setPen(QPen(col))
            p.drawText(pts[0], m["text"])


def load_image(data):
    img = QImage()
    img.loadFromData(data)
    if img.isNull():
        raise ValueError("That picture couldn't be read.")
    if max(img.width(), img.height()) > MAX_SIDE:
        img = img.scaled(MAX_SIDE, MAX_SIDE, Qt.KeepAspectRatio,
                         Qt.SmoothTransformation)
    return img.convertToFormat(QImage.Format_RGB32)


def burn(data, marks, quality=88):
    """The photo bytes with `marks` drawn on, as JPEG bytes."""
    img = load_image(data)
    p = QPainter(img)
    paint_marks(p, img, marks)
    p.end()
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPG", quality)
    buf.close()
    return bytes(ba)


class _Canvas(QWidget):
    def __init__(self, img, owner):
        super().__init__()
        self.img, self.owner = img, owner
        self.marks, self.cur = [], None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 240)
        self.setCursor(Qt.CrossCursor)

    def _fit(self):
        k = min(self.width() / self.img.width(),
                self.height() / self.img.height())
        ox = (self.width() - self.img.width() * k) / 2
        oy = (self.height() - self.img.height() * k) / 2
        return k, ox, oy

    def to_img(self, pos):
        k, ox, oy = self._fit()
        x = min(max((pos.x() - ox) / k, 0), self.img.width())
        y = min(max((pos.y() - oy) / k, 0), self.img.height())
        return (round(x, 1), round(y, 1))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#20242a"))
        k, ox, oy = self._fit()
        p.translate(ox, oy)
        p.scale(k, k)
        p.drawImage(0, 0, self.img)
        paint_marks(p, self.img, self.marks + ([self.cur] if self.cur
                                               else []))
        p.end()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pt = self.to_img(e.position())
        tool, color = self.owner.tool(), self.owner.color
        if tool == "text":
            txt, ok = QInputDialog.getText(self, "Mark Up Photo",
                                           "Text to put on the photo:")
            if ok and txt.strip():
                self.marks.append({"kind": "text", "color": color,
                                   "pts": [pt], "text": txt.strip()})
                self.owner.changed()
            return
        self.cur = {"kind": tool, "color": color, "pts": [pt, pt]
                    if tool != "pen" else [pt]}
        self.update()

    def mouseMoveEvent(self, e):
        if not self.cur:
            return
        pt = self.to_img(e.position())
        if self.cur["kind"] == "pen":
            self.cur["pts"].append(pt)
        else:
            self.cur["pts"][-1] = pt
        self.update()

    def mouseReleaseEvent(self, _e):
        if not self.cur:
            return
        a, b = self.cur["pts"][0], self.cur["pts"][-1]
        tiny = self.cur["kind"] != "pen" and \
            abs(a[0] - b[0]) + abs(a[1] - b[1]) < 4
        if not tiny:
            self.marks.append(self.cur)
        self.cur = None
        self.owner.changed()


class PhotoMarkupDialog(QDialog):
    """Draw on one photo. result_bytes() is the marked-up JPEG (or None
    when nothing was drawn)."""

    def __init__(self, data, parent=None, title="Mark Up Photo"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.data = data
        self.color = COLORS[0][1]
        img = load_image(data)
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.tools = QButtonGroup(self)
        for i, (key, label) in enumerate(TOOLS):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setProperty("tool", key)
            b.setChecked(i == 1)
            self.tools.addButton(b, i)
            bar.addWidget(b)
        bar.addSpacing(12)
        self.color_btns = QButtonGroup(self)
        for i, (name, hexc) in enumerate(COLORS):
            b = QPushButton()
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setToolTip(name)
            b.setAccessibleName(name)
            b.setFixedSize(28, 28)
            b.setStyleSheet(f"QPushButton{{background:{hexc};border:2px solid"
                            f" #888;border-radius:14px}}QPushButton:checked"
                            f"{{border:3px solid #1a73e8}}")
            b.clicked.connect(lambda _c=False, h=hexc: self._pick(h))
            self.color_btns.addButton(b, i)
            bar.addWidget(b)
        bar.addSpacing(12)
        self.undo_btn = QPushButton("Undo")
        self.undo_btn.clicked.connect(self.undo)
        bar.addWidget(self.undo_btn)
        bar.addStretch()
        lay.addLayout(bar)
        self.canvas = _Canvas(img, self)
        lay.addWidget(self.canvas, 1)
        self.hint = QLabel("Drag on the photo to draw. Text: click where "
                           "the words go.")
        lay.addWidget(self.hint)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(min(1100, img.width() + 40), min(820, img.height() + 140))
        self.changed()

    def tool(self):
        b = self.tools.checkedButton()
        return b.property("tool") if b else "pen"

    def _pick(self, hexc):
        self.color = hexc

    def changed(self):
        self.undo_btn.setEnabled(bool(self.canvas.marks))
        self.canvas.update()

    def undo(self):
        if self.canvas.marks:
            self.canvas.marks.pop()
        self.changed()

    @property
    def marks(self):
        return self.canvas.marks

    def result_bytes(self):
        if not self.canvas.marks:
            return None
        return burn(self.data, self.canvas.marks)
