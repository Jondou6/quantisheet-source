"""Site Walk window (desktop): 360 photos pinned to the plan, looked
around in by dragging, and each spot's walks side by side to see what
changed (Dec 12). The engine is app/sitewalk.py.

The 360 view turns the equirectangular photo into what a camera looking
that way would see (a rectilinear view), worked out with numpy for each
frame: drag to look around, the wheel (or pinch) to zoom. An ordinary
photo on the walk is simply shown whole.
"""
import io
import logging
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog,
    QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QSplitter, QVBoxLayout, QWidget)

from . import fieldpins, sitewalk

log = logging.getLogger(__name__)

MAX_W = 4096                    # the photo is looked at in at most this


def _array(data):
    """The photo as an (h, w, 3) uint8 numpy array."""
    import numpy as np
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if im.width > MAX_W:
            im = im.resize((MAX_W, max(1, int(im.height * MAX_W /
                                              im.width))))
        return np.asarray(im, dtype=np.uint8).copy()
    except ImportError:
        pass
    q = QImage.fromData(data)
    if q.isNull():
        raise ValueError("photo not readable")
    if q.width() > MAX_W:
        q = q.scaledToWidth(MAX_W, Qt.SmoothTransformation)
    q = q.convertToFormat(QImage.Format_RGB888)
    w, h, bpl = q.width(), q.height(), q.bytesPerLine()
    buf = np.frombuffer(q.constBits(), dtype=np.uint8,
                        count=bpl * h).reshape(h, bpl)
    return buf[:, :w * 3].reshape(h, w, 3).copy()


def project(pano, yaw, pitch, fov, out_w, out_h):
    """The rectilinear view of equirectangular `pano` looking at `yaw`
    (degrees, 0 = the photo's middle, positive to the right) and `pitch`
    (degrees up), `fov` degrees across: an (out_h, out_w, 3) array."""
    import numpy as np
    H, W = pano.shape[:2]
    f = 0.5 * out_w / math.tan(math.radians(fov) / 2)
    xs = (np.arange(out_w, dtype=np.float32) - out_w / 2 + 0.5) / f
    ys = (np.arange(out_h, dtype=np.float32) - out_h / 2 + 0.5) / f
    x, y = np.meshgrid(xs, ys)
    z = np.ones_like(x)
    n = np.sqrt(x * x + y * y + z * z)
    x, y, z = x / n, -y / n, z / n
    p, t = math.radians(pitch), math.radians(yaw)
    # pitch: turn about the x axis; yaw: about the y axis
    y2 = y * math.cos(p) + z * math.sin(p)
    z2 = -y * math.sin(p) + z * math.cos(p)
    x3 = x * math.cos(t) + z2 * math.sin(t)
    z3 = -x * math.sin(t) + z2 * math.cos(t)
    lon = np.arctan2(x3, z3)
    lat = np.arcsin(np.clip(y2, -1, 1))
    u = ((lon / (2 * math.pi) + 0.5) * W).astype(np.int32) % W
    v = np.clip(((0.5 - lat / math.pi) * H).astype(np.int32), 0, H - 1)
    return pano[v, u]


class PanoView(QWidget):
    """One photo of the walk. A 360 photo is looked around in; an
    ordinary one is shown whole."""
    view_changed = Signal(float, float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 220)
        self.pano = None
        self.flat = None
        self.is360 = False
        self.yaw, self.pitch, self.fov = 0.0, 0.0, 90.0
        self._drag = None
        self._fast = False
        self.label = ""
        self.setCursor(Qt.OpenHandCursor)

    def set_photo(self, data, is360, label=""):
        self.label = label
        self.is360 = bool(is360)
        self.pano = self.flat = None
        if data is None:
            self.update()
            return
        if self.is360:
            try:
                self.pano = _array(data)
            except Exception:                             # noqa: BLE001
                log.warning("360 photo not readable", exc_info=True)
                self.is360 = False
        if not self.is360:
            q = QImage.fromData(data)
            self.flat = None if q.isNull() else q
        self.update()

    def set_view(self, yaw, pitch, fov, quiet=True):
        self.yaw, self.pitch = yaw % 360, max(-85.0, min(85.0, pitch))
        self.fov = max(30.0, min(115.0, fov))
        self.update()
        if not quiet:
            self.view_changed.emit(self.yaw, self.pitch, self.fov)

    def frame(self, w=None, h=None):
        """The current view as a QImage (also used by tests)."""
        import numpy as np
        w = w or max(1, self.width())
        h = h or max(1, self.height())
        k = 2 if self._fast else 1
        img = project(self.pano, self.yaw, self.pitch, self.fov,
                      max(1, w // k), max(1, h // k))
        img = np.ascontiguousarray(img)
        q = QImage(img.data, img.shape[1], img.shape[0],
                   img.shape[1] * 3, QImage.Format_RGB888).copy()
        return q.scaled(w, h) if k > 1 else q

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(24, 25, 28))
        if self.pano is not None:
            p.drawImage(0, 0, self.frame())
        elif self.flat is not None:
            img = self.flat.scaled(self.size(), Qt.KeepAspectRatio,
                                   Qt.SmoothTransformation)
            p.drawImage((self.width() - img.width()) // 2,
                        (self.height() - img.height()) // 2, img)
        else:
            p.setPen(QColor(200, 200, 200))
            p.drawText(self.rect(), Qt.AlignCenter, "No photo")
        if self.label:
            p.setPen(QColor(255, 255, 255))
            p.fillRect(8, 8, min(self.width() - 16, 9 * len(self.label) +
                                 16), 24, QColor(0, 0, 0, 140))
            p.drawText(16, 25, self.label)
        p.end()

    def mousePressEvent(self, e):
        if self.pano is not None and e.button() == Qt.LeftButton:
            self._drag = (e.position(), self.yaw, self.pitch)
            self._fast = True
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        start, yaw, pitch = self._drag
        d = e.position() - start
        per = self.fov / max(1, self.width())
        self.set_view(yaw - d.x() * per, pitch + d.y() * per, self.fov,
                      quiet=False)

    def mouseReleaseEvent(self, _e):
        self._drag = None
        self._fast = False
        self.setCursor(Qt.OpenHandCursor)
        self.update()

    def wheelEvent(self, e):
        if self.pano is None:
            return
        steps = e.angleDelta().y() / 120.0
        self.set_view(self.yaw, self.pitch, self.fov - steps * 6,
                      quiet=False)

    def keyPressEvent(self, e):
        k = e.key()
        moves = {Qt.Key_Left: (-10, 0), Qt.Key_Right: (10, 0),
                 Qt.Key_Up: (0, 8), Qt.Key_Down: (0, -8)}
        if k in moves and self.pano is not None:
            dy, dp = moves[k]
            self.set_view(self.yaw + dy, self.pitch + dp, self.fov,
                          quiet=False)
        else:
            super().keyPressEvent(e)


class SiteWalkDialog(QDialog):
    edited = Signal()
    go_to = Signal(int, object)

    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle("Site Walk (360 Photos)")
        self.resize(1180, 720)
        lay = QHBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(QLabel("<b>Spots on the plan</b>"))
        self.spots = QListWidget()
        self.spots.currentRowChanged.connect(lambda *_: self._spot())
        self.spots.itemDoubleClicked.connect(lambda *_: self.show_on_plan())
        lv.addWidget(self.spots)
        self.hint = QLabel("Right-click the drawing > Add 360 Photo Here. "
                           "Drop next week's photo on the same pin and the "
                           "spot keeps both walks.")
        self.hint.setWordWrap(True)
        lv.addWidget(self.hint)
        for label, fn in (("Show on Plan", self.show_on_plan),
                          ("Report (PDF)…", self.report)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            lv.addWidget(b)
        split.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(QLabel("Walk:"))
        self.walk = QComboBox()
        self.walk.currentIndexChanged.connect(lambda *_: self._shot())
        top.addWidget(self.walk, 1)
        self.compare = QCheckBox("Side by side with:")
        self.compare.toggled.connect(lambda *_: self._shot())
        top.addWidget(self.compare)
        self.other = QComboBox()
        self.other.currentIndexChanged.connect(lambda *_: self._shot())
        top.addWidget(self.other, 1)
        rv.addLayout(top)
        views = QHBoxLayout()
        self.view = PanoView()
        self.view2 = PanoView()
        self.view2.hide()
        # both sides look the same way: one drag turns both
        self.view.view_changed.connect(
            lambda y, p, f: self.view2.set_view(y, p, f))
        self.view2.view_changed.connect(
            lambda y, p, f: self.view.set_view(y, p, f))
        views.addWidget(self.view, 1)
        views.addWidget(self.view2, 1)
        rv.addLayout(views, 1)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        rv.addWidget(self.info)
        row = QHBoxLayout()
        for label, fn in (("Add a Walk to This Spot…", self.add_here),
                          ("Caption…", self.caption),
                          ("Open Photo", self.open_photo),
                          ("Remove Photo", self.remove)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            row.addWidget(b)
        row.addStretch()
        rv.addLayout(row)
        split.addWidget(right)
        split.setSizes([300, 880])
        self._spots = []
        self.refresh()

    # -- lists
    def refresh(self):
        from .qa import _sheet_names
        names = _sheet_names(self.doc)
        keep = self.current_spot()
        self._spots = sitewalk.spots(self.doc)
        self.spots.blockSignals(True)
        self.spots.clear()
        for sp in self._spots:
            cap = next((s.get("caption") for s in reversed(sp["shots"])
                        if s.get("caption")), "")
            sheet = names.get(sp["page"]) or f"Page {sp['page'] + 1}"
            it = QListWidgetItem(f"{sp['spot']}  {sheet}" +
                                 (f" · {cap}" if cap else "") +
                                 f"\n{len(sp['shots'])} walk(s), last "
                                 f"{sitewalk._fmt_day(sitewalk.when(sp['shots'][-1]))}")
            it.setData(Qt.UserRole, sp["spot"])
            self.spots.addItem(it)
        self.spots.blockSignals(False)
        self.hint.setVisible(not self._spots)
        if self._spots:
            self.open_spot(keep or self._spots[0]["spot"])
        else:
            self.walk.clear()
            self.view.set_photo(None, False)
            self.info.setText("")

    def current_spot(self):
        it = self.spots.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _sp(self):
        k = self.current_spot()
        return next((sp for sp in self._spots if sp["spot"] == k), None)

    def open_spot(self, spot):
        for i in range(self.spots.count()):
            if self.spots.item(i).data(Qt.UserRole) == spot:
                self.spots.setCurrentRow(i)
                self._spot()
                return True
        return False

    def _spot(self):
        sp = self._sp()
        for box in (self.walk, self.other):
            box.blockSignals(True)
            box.clear()
        if sp:
            for s in reversed(sp["shots"]):             # newest first
                label = sitewalk._fmt_day(sitewalk.when(s)) + \
                    ("" if s.get("is360") else " (photo)")
                self.walk.addItem(label, s["id"])
                self.other.addItem(label, s["id"])
            if self.other.count() > 1:
                self.other.setCurrentIndex(1)
        for box in (self.walk, self.other):
            box.blockSignals(False)
        self.compare.setEnabled(bool(sp) and len(sp["shots"]) > 1)
        self._shot()

    def current_shot(self):
        return self.walk.currentData()

    def _load(self, view, sid):
        if not sid:
            view.set_photo(None, False)
            return None
        s = sitewalk.get(self.doc, sid)
        try:
            data = fieldpins.get_media(self.doc, s["sha"])
        except fieldpins.FieldPinError:
            data = None
        view.set_photo(data, s.get("is360"),
                       sitewalk._fmt_day(sitewalk.when(s)))
        return s

    def _shot(self):
        s = self._load(self.view, self.current_shot())
        side = self.compare.isChecked() and self.compare.isEnabled()
        self.view2.setVisible(side)
        if side:
            self._load(self.view2, self.other.currentData())
            self.view2.set_view(self.view.yaw, self.view.pitch,
                                self.view.fov)
        if s:
            self.info.setText(
                f"{s['id']} · {s.get('caption') or 'no caption'} · "
                f"{'360 photo - drag to look around, wheel to zoom' if s.get('is360') else 'photo'}"
                f" · by {s.get('by') or '-'}")

    # -- actions
    def show_on_plan(self):
        sp = self._sp()
        if sp:
            self.go_to.emit(sp["page"], sp.get("ref"))

    def add_here(self, path=None):
        sp = self._sp()
        if not sp:
            return None
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Add a Walk to This Spot", "",
                "Photos (*.jpg *.jpeg *.png)")
        if not path:
            return None
        try:
            with open(path, "rb") as f:
                shot = sitewalk.add(self.doc, sp["page"], sp["pt"], f.read(),
                                    spot=sp["spot"])
        except (OSError, sitewalk.SiteWalkError) as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return None
        self.edited.emit()
        self.refresh()
        self.open_spot(shot["spot"])
        return shot

    def caption(self, text=None):
        sid = self.current_shot()
        if not sid:
            return None
        if text is None:
            text, ok = QInputDialog.getText(
                self, "Caption", "What this photo shows:",
                text=sitewalk.get(self.doc, sid).get("caption") or "")
            if not ok:
                return None
        sitewalk.update(self.doc, sid, caption=text)
        self.edited.emit()
        self.refresh()
        return text

    def open_photo(self):
        sid = self.current_shot()
        if sid:
            from .fieldpins_ui import open_media
            open_media(sitewalk.photo(self.doc, sid), "image/jpeg", sid)

    def remove(self, ask=True):
        sid = self.current_shot()
        if not sid:
            return None
        if ask and QMessageBox.question(
                self, "Remove Photo", f"Take {sid} off the walk?") != \
                QMessageBox.Yes:
            return None
        sitewalk.remove(self.doc, sid)
        self.edited.emit()
        self.refresh()
        return True

    def report(self, path=None):
        if not self._spots:
            return None
        if path is None:
            import os
            from .reportname import report_file_name
            path, _ = QFileDialog.getSaveFileName(
                self, "Site Walk Report", os.path.join(
                    os.path.dirname(self.doc.name or "") or
                    os.path.expanduser("~"),
                    report_file_name("Site Walk", "", None, None, ".pdf")),
                "PDF (*.pdf)")
        if not path:
            return None
        sitewalk.report_pdf(self.doc, path)
        return path
