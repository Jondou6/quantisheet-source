"""The stamp picker and stamp library window (stampkit.py does the work).

Pick a stamp (a picture of each one is shown), then drag a box on the
drawing or just click: a click puts it at its own size. "Make a New
Stamp" offers the three plain ways: from words, from a picture file, or
from the last Snapshot.
"""
import logging

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from . import settings, stampkit

log = logging.getLogger(__name__)
LAST_KEY = "last_stamp"


def _icon(png):
    pm = QPixmap()
    pm.loadFromData(png, "PNG")
    return QIcon(pm)


class WordStampDialog(QDialog):
    """Make or change a word stamp: name, words, colour, with a live
    preview and buttons that drop in the date, time or your name."""

    def __init__(self, parent=None, stamp=None):
        super().__init__(parent)
        self.setWindowTitle("Word Stamp")
        self.resize(460, 420)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Name in the stamp list:"))
        self.name = QLineEdit((stamp or {}).get("name", ""))
        self.name.setPlaceholderText("e.g. Received")
        lay.addWidget(self.name)
        lay.addWidget(QLabel("Words on the stamp (the first line is big):"))
        self.text = QPlainTextEdit((stamp or {}).get("text",
                                                     "RECEIVED\n{date}\n{name}"))
        self.text.setFixedHeight(90)
        lay.addWidget(self.text)
        row = QHBoxLayout()
        row.addWidget(QLabel("Fill in when placed:"))
        for code, label in stampkit.BLANKS[:4]:
            b = QPushButton(label.capitalize())
            b.setToolTip(f"Adds {code}: replaced with {label} each time "
                         "the stamp is placed")
            b.clicked.connect(lambda _c=False, c=code:
                              self.text.insertPlainText(c))
            row.addWidget(b)
        lay.addLayout(row)
        # the two that count up by themselves (Dec 10)
        row = QHBoxLayout()
        row.addWidget(QLabel("Counts up each time:"))
        for code, label, tip in (
                ("{number}", "Number (1, 2, 3)",
                 "Adds {number}: 1 on the first stamp placed, 2 on the "
                 "next, and so on. {number:3} gives 001, 002."),
                ("{letter}", "Letter (A, B, C)",
                 "Adds {letter}: A on the first stamp placed, B on the "
                 "next, and so on (after Z comes AA).")):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False, c=code:
                              self.text.insertPlainText(c))
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Colour:"))
        self.color = QComboBox()
        self.color.addItems(list(stampkit.COLORS))
        cur = (stamp or {}).get("color")
        for i, (_n, hx) in enumerate(stampkit.COLORS.items()):
            if hx == cur:
                self.color.setCurrentIndex(i)
        row.addWidget(self.color)
        row.addStretch(1)
        lay.addLayout(row)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(110)
        lay.addWidget(self.preview, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.text.textChanged.connect(self._show)
        self.color.currentIndexChanged.connect(self._show)
        self._show()

    def values(self):
        return (self.name.text().strip(), self.text.toPlainText().strip(),
                self.color.currentText())

    def _show(self):
        _n, text, color = self.values()
        if not text:
            self.preview.clear()
            return
        try:
            png, _w, _h = stampkit.text_png(stampkit.fill(text, page=1),
                                            stampkit.COLORS[color], zoom=2)
        except Exception:                               # noqa: BLE001
            log.debug("stamp preview failed", exc_info=True)
            return
        pm = QPixmap()
        pm.loadFromData(png, "PNG")
        if pm.width() > 400:
            pm = pm.scaledToWidth(400, Qt.SmoothTransformation)
        self.preview.setPixmap(pm)


def new_word_stamp(parent):
    dlg = WordStampDialog(parent)
    while dlg.exec() == QDialog.Accepted:
        name, text, color = dlg.values()
        try:
            return stampkit.add_text(name or text.splitlines()[0][:40],
                                     text, color)
        except stampkit.StampError as e:
            QMessageBox.warning(parent, "Word Stamp", str(e))
    return None


def new_picture_stamp(parent):
    path, _ = QFileDialog.getOpenFileName(
        parent, "Pick a picture for the stamp", "",
        "Pictures (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
    if not path:
        return None
    return _picture_from(parent, open(path, "rb").read(),
                         default=path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
                         .rsplit(".", 1)[0])


def _picture_from(parent, data, default="My stamp"):
    name, ok = QInputDialog.getText(parent, "Picture Stamp",
                                    "Name in the stamp list:", text=default)
    if not ok:
        return None
    clear = QMessageBox.question(
        parent, "Picture Stamp",
        "Make white parts see-through? (Best for logos and signatures on "
        "white paper.)") == QMessageBox.Yes
    try:
        return stampkit.add_picture(name, data, see_through_white=clear)
    except stampkit.StampError as e:
        QMessageBox.warning(parent, "Picture Stamp", str(e))
        return None


def stamp_from_png(parent, png):
    """Snapshot > Make a Stamp."""
    return _picture_from(parent, png, default="Snapshot stamp")


class StampPicker(QDialog):
    """Every stamp with a picture of it. Double-click (or Use) picks one."""

    def __init__(self, parent=None, choose=True):
        super().__init__(parent)
        self.setWindowTitle("Stamps" if choose else "My Stamps")
        self.resize(560, 560)
        self.chosen = None
        lay = QVBoxLayout(self)
        tip = QLabel("Pick a stamp, then drag a box on the drawing - or "
                     "just click to place it at its own size." if choose else
                     "Your stamps are kept for every job. Word stamps fill "
                     "in the date and your name when placed.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        self.list = QListWidget()
        self.list.setIconSize(QSize(180, 56))
        self.list.setSpacing(2)
        self.list.itemDoubleClicked.connect(lambda _i: self._use())
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        new = QPushButton("Make a New Stamp ▾")
        m = QMenu(new)
        m.addAction("From Words (with date / name)…", self._new_words)
        m.addAction("From a Picture File (logo, seal)…", self._new_picture)
        m.addAction("From the Last Snapshot", self._new_snapshot)
        new.setMenu(m)
        row.addWidget(new)
        self.change_btn = QPushButton("Change…")
        self.change_btn.clicked.connect(self._change)
        row.addWidget(self.change_btn)
        self.del_btn = QPushButton("Delete")
        self.del_btn.clicked.connect(self._delete)
        row.addWidget(self.del_btn)
        self.next_btn = QPushButton("Next Number…")
        self.next_btn.setToolTip("For a stamp that counts up ({number} or "
                                 "{letter} in its words): the number the "
                                 "next one placed will show")
        self.next_btn.clicked.connect(self._next)
        row.addWidget(self.next_btn)
        up = QPushButton("▲")
        up.setToolTip("Move up the list")
        up.clicked.connect(lambda: self._move(-1))
        down = QPushButton("▼")
        down.setToolTip("Move down the list")
        down.clicked.connect(lambda: self._move(1))
        row.addWidget(up)
        row.addWidget(down)
        row.addStretch(1)
        lay.addLayout(row)
        # the construction stamps and yours first; the 14 standard PDF
        # stamps (Approved, Draft, Confidential...) only when asked
        self.more = QCheckBox("More: show the 14 standard PDF stamps too")
        self.more.toggled.connect(lambda _on: self.fill())
        lay.addWidget(self.more)
        self.keep = QCheckBox("Keep using this stamp without asking "
                              "(until I pick the Stamp tool again)")
        self.keep.setVisible(choose)
        lay.addWidget(self.keep)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Close
                              if choose else QDialogButtonBox.Close)
        if choose:
            bb.button(QDialogButtonBox.Ok).setText("Use This Stamp")
            bb.accepted.connect(self._use)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.list.currentRowChanged.connect(lambda _r: self._sync())
        self.fill()

    def fill(self, select=None):
        self.list.clear()
        last = select or settings.get(LAST_KEY)
        if str(last or "").startswith("std-") and not self.more.isChecked():
            self.more.blockSignals(True)
            self.more.setChecked(True)          # the last one used shows
            self.more.blockSignals(False)
        pick = 0
        extra = stampkit.standard() if self.more.isChecked() else []
        for s in stampkit.library() + extra:
            note = "  (standard)" if s["kind"] == "standard" else ""
            if stampkit.counts(s):
                n = stampkit.next_number(s)
                note = (f"  (next: {n}" + ("" if "{letter}" not in
                        s["text"].lower() else f" / {stampkit.letters(n)}")
                        + ")")
            it = QListWidgetItem(s["name"] + note)
            try:
                it.setIcon(_icon(stampkit.preview_png(s)))
            except Exception:                           # noqa: BLE001
                log.debug("no preview for %s", s.get("name"), exc_info=True)
            it.setData(Qt.UserRole, s)
            self.list.addItem(it)
            if s["id"] == last:
                pick = self.list.count() - 1
        self.list.setCurrentRow(pick)
        self._sync()

    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _sync(self):
        s = self.current()
        own = bool(s) and s["kind"] != "standard"
        self.del_btn.setEnabled(own)
        self.change_btn.setEnabled(own)
        self.next_btn.setEnabled(own and stampkit.counts(s))

    def _use(self):
        s = self.current()
        if s:
            self.chosen = s
            settings.set(LAST_KEY, s["id"])
            self.accept()

    def _new_words(self):
        s = new_word_stamp(self)
        if s:
            self.fill(s["id"])

    def _new_picture(self):
        s = new_picture_stamp(self)
        if s:
            self.fill(s["id"])

    def _new_snapshot(self):
        win = self.parent().window() if self.parent() else None
        v = getattr(win, "_view", None) if win else None
        png = getattr(v, "_snapshot_png", None) or \
            getattr(self.parent(), "_snapshot_png", None)
        if not png:
            QMessageBox.information(
                self, "Stamps", "Take a Snapshot first: Edit > Snapshot "
                "(key G), drag a box around the logo or detail, then come "
                "back here.")
            return
        s = stamp_from_png(self, png)
        if s:
            self.fill(s["id"])

    def _change(self):
        s = self.current()
        if not s or s["kind"] == "standard":
            return
        try:
            if s["kind"] == "text":
                dlg = WordStampDialog(self, s)
                if dlg.exec() != QDialog.Accepted:
                    return
                name, text, color = dlg.values()
                stampkit.change_text(s["id"], text, color)
                if name and name != s["name"]:
                    stampkit.rename(s["id"], name)
            else:
                name, ok = QInputDialog.getText(self, "Stamp", "New name:",
                                                text=s["name"])
                if not ok:
                    return
                stampkit.rename(s["id"], name)
        except stampkit.StampError as e:
            QMessageBox.warning(self, "Stamps", str(e))
        self.fill(s["id"])

    def _next(self):
        s = self.current()
        if not s or not stampkit.counts(s):
            return
        n = stampkit.next_number(s)
        text, ok = QInputDialog.getText(
            self, "Next Number",
            f"\"{s['name']}\" counts up by one each time it is placed.\n"
            "The next one placed will show (a number, or a letter such "
            "as D):", text=str(n))
        if not ok:
            return
        try:
            stampkit.set_next(s["id"], text)
        except stampkit.StampError as e:
            QMessageBox.warning(self, "Stamps", str(e))
        self.fill(s["id"])

    def _delete(self):
        s = self.current()
        if not s or s["kind"] == "standard":
            return
        if QMessageBox.question(self, "Stamps", f"Delete the stamp "
                                f"\"{s['name']}\"? Stamps already on "
                                "drawings stay.") != QMessageBox.Yes:
            return
        stampkit.remove(s["id"])
        self.fill()

    def _move(self, d):
        s = self.current()
        if s and s["kind"] != "standard":
            stampkit.move(s["id"], d)
            self.fill(s["id"])


def pick_payload(view, rect, page_no):
    """Ask which stamp (unless "keep using" is on) and return the markup
    payload for placing it in `rect`, or None."""
    s = getattr(view, "_kept_stamp", None)
    if s is None:
        dlg = StampPicker(view)
        if dlg.exec() != QDialog.Accepted or not dlg.chosen:
            return None
        s = dlg.chosen
        if dlg.keep.isChecked():
            view._kept_stamp = s
    try:
        job = ""
        try:
            job = (view.doc.metadata or {}).get("title") or ""
        except Exception:                               # noqa: BLE001
            pass
        rot = getattr(getattr(view, "pg", None), "rotation", 0)
        return stampkit.payload(s, rect, rotation=rot, page=page_no, job=job)
    except stampkit.StampError as e:
        QMessageBox.warning(view, "Stamps", str(e))
        return None


def manage(parent):
    StampPicker(parent, choose=False).exec()
