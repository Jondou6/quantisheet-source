"""Takeoff > 3D Check View: the sheet's takeoff stood up in 3D to turn
and look over (view3d.py does the geometry)."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QDoubleSpinBox, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from . import settings, view3d

TITLE = "3D Check View"


class Canvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.faces = []
        self.yaw, self.pitch, self.zoom = 35.0, 35.0, 1.0
        self.mark = set()             # measurements to show in red
        self._drag = None
        self.setMinimumSize(420, 320)
        self.setCursor(Qt.OpenHandCursor)
        self.drawn = 0

    def set_faces(self, faces):
        self.faces = faces
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(248, 249, 251))
        flat, box = view3d.project(self.faces, self.yaw, self.pitch)
        self.drawn = 0
        if not flat:
            p.setPen(QColor(110, 110, 120))
            p.drawText(self.rect(), Qt.AlignCenter,
                       "No measurements on this sheet yet.")
            return
        w = max(box[2] - box[0], 1e-9)
        h = max(box[3] - box[1], 1e-9)
        k = min((self.width() - 40) / w, (self.height() - 40) / h) * \
            self.zoom
        ox = self.width() / 2 - (box[0] + box[2]) / 2 * k
        oy = self.height() / 2 - (box[1] + box[3]) / 2 * k
        for f in flat:
            poly = QPolygonF([QPointF(ox + x * k, oy + y * k)
                              for x, y in f["poly"]])
            r, g, b = (f["color"] + [0.5, 0.5, 0.5])[:3]
            hot = f["m"] in self.mark
            if hot:
                r, g, b = 0.92, 0.15, 0.15
            s = f["shade"]
            col = QColor(int(255 * min(1, r * s + (1 - s) * 0.1)),
                         int(255 * min(1, g * s + (1 - s) * 0.1)),
                         int(255 * min(1, b * s + (1 - s) * 0.1)))
            col.setAlpha(150 if f["pending"] and not hot else
                         (150 if f["kind"] == "wall" else (235 if f["kind"] != "slab" else 205)))
            p.setBrush(col)
            pen = QPen(QColor(40, 40, 50, 170), 1.0)
            if f["pending"]:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawPolygon(poly)
            self.drawn += 1

    def mousePressEvent(self, e):
        self._drag = e.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        d = e.position() - self._drag
        self._drag = e.position()
        self.turn(d.x() * 0.5, d.y() * 0.4)

    def mouseReleaseEvent(self, _e):
        self._drag = None
        self.setCursor(Qt.OpenHandCursor)

    def wheelEvent(self, e):
        self.zoom = max(0.3, min(8.0, self.zoom *
                                 (1.15 if e.angleDelta().y() > 0 else 0.87)))
        self.update()

    def turn(self, dyaw, dpitch):
        self.yaw = (self.yaw + dyaw) % 360
        self.pitch = max(8.0, min(90.0, self.pitch + dpitch))
        self.update()


class View3DDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.view = win._view
        self.ms = []
        self.scene = {}
        self.setWindowTitle(TITLE)
        self.resize(980, 640)
        self.setModal(False)
        h = QHBoxLayout(self)
        left = QVBoxLayout()
        self.canvas = Canvas()
        left.addWidget(self.canvas, 1)
        row = QHBoxLayout()
        for text, fn in (("Plan", lambda: self.look(0, 90)),
                         ("Corner", lambda: self.look(35, 35)),
                         ("Other Corner", lambda: self.look(215, 35)),
                         ("Low", lambda: self.look(35, 15))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        tip = QLabel("Drag to turn, wheel to zoom")
        tip.setObjectName("muted")
        row.addWidget(tip)
        left.addLayout(row)
        h.addLayout(left, 3)
        side = QVBoxLayout()
        self.head = QLabel()
        self.head.setWordWrap(True)
        side.addWidget(self.head)
        self.walls = QCheckBox("Stand lengths up as walls")
        self.walls.setChecked(bool(settings.get("view3d_walls", True)))
        self.walls.toggled.connect(lambda _c: self.reload())
        side.addWidget(self.walls)
        hr = QHBoxLayout()
        hr.addWidget(QLabel("Height for runs that have none"))
        self.height = QDoubleSpinBox()
        self.height.setRange(0.5, 100)
        self.height.setDecimals(1)
        self.height.setValue(float(settings.get("view3d_wall", 9.0) or 9.0))
        self.height.valueChanged.connect(lambda _v: self.reload())
        hr.addWidget(self.height)
        side.addLayout(hr)
        side.addWidget(QLabel("Worth a look:"))
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.currentRowChanged.connect(self._pick)
        side.addWidget(self.list, 2)
        side.addWidget(QLabel("Items on this sheet:"))
        self.legend = QListWidget()
        self.legend.currentRowChanged.connect(self._pick_group)
        side.addWidget(self.legend, 2)
        note = QLabel("A picture for checking only. Nothing here changes "
                      "a quantity. Areas are slabs, volumes are as deep as "
                      "measured, counts are posts, and dashed shapes are "
                      "AI measurements not accepted yet.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        side.addWidget(note)
        bb = QHBoxLayout()
        again = QPushButton("Refresh")
        again.clicked.connect(self.reload)
        copy = QPushButton("Copy Picture")
        copy.clicked.connect(self.copy_picture)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for b in (again, copy, close):
            bb.addWidget(b)
        side.addLayout(bb)
        h.addLayout(side, 2)
        try:
            self.view.page_changed.connect(self.reload, Qt.UniqueConnection)
        except (RuntimeError, TypeError, AttributeError):
            pass
        self.reload()

    def look(self, yaw, pitch):
        self.canvas.yaw, self.canvas.pitch = float(yaw), float(pitch)
        self.canvas.update()

    def reload(self, *_a):
        v = self.win._view
        if not v:
            return
        self.view = v
        settings.set("view3d_walls", self.walls.isChecked())
        settings.set("view3d_wall", self.height.value())
        self.height.setEnabled(self.walls.isChecked())
        self.scene, self.ms = view3d.from_doc(
            v.doc, v.page, self.height.value(), self.walls.isChecked())
        self.canvas.mark = set()
        self.canvas.set_faces(self.scene["faces"])
        unit = self.scene["unit"]
        self.height.setSuffix(" " + unit)
        self.head.setText(
            f"<b>Page {v.page + 1}</b>: {self.scene['count']} "
            f"measurement(s), about {self.scene['size']:,.0f} {unit} across.")
        self.list.clear()
        for c in self.scene["checks"]:
            self.list.addItem(QListWidgetItem(c["text"]))
        if not self.scene["checks"]:
            it = QListWidgetItem("Nothing stands out. Turn the model and "
                                 "look for gaps and doubles yourself.")
            it.setFlags(Qt.NoItemFlags)
            self.list.addItem(it)
        self.legend.clear()
        for r in self.scene["legend"]:
            it = QListWidgetItem(f"{r['group']}  ({r['n']} "
                                 f"{', '.join(r['types'])})")
            c = r["color"]
            it.setForeground(QColor(int(c[0] * 200), int(c[1] * 200),
                                    int(c[2] * 200)))
            self.legend.addItem(it)

    def _pick(self, row):
        cs = self.scene.get("checks") or []
        self.canvas.mark = set(cs[row]["m"]) if 0 <= row < len(cs) else set()
        self.canvas.update()

    def _pick_group(self, row):
        lg = self.scene.get("legend") or []
        if not 0 <= row < len(lg):
            return
        g = lg[row]["group"]
        self.canvas.mark = {i for i, m in enumerate(self.ms)
                            if (m["group"] or "(no name)") == g}
        self.canvas.update()

    def copy_picture(self):
        QApplication.clipboard().setPixmap(self.canvas.grab())
        self.win._flash("3D picture copied")


def open_dialog(win, show=True):
    if not getattr(win, "_view", None):
        return None
    d = getattr(win, "_view3d_dlg", None)
    if d is None or not d.isVisible():
        d = win._view3d_dlg = View3DDialog(win)
    else:
        d.reload()
    if show:
        d.show()
        d.raise_()
    return d
