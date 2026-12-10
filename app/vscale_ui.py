"""Separate Vertical Scale (Takeoff menu, Dec 10: Bluebeam and PlanSwift
let a sheet carry one scale across and another up and down). A road, pipe
or grading profile is drawn stretched, say 1" = 20' along and 1" = 4' up,
so heights can be read. With this set on a page, every length, area,
volume and wall measured by hand there uses the horizontal scale across
and the vertical scale up and down.

    open_dialog(win, show=True)         the window
    apply(view, ppu_y)                  set it (0 or None: one scale again)

Measurements already on the page keep their numbers, as they do when a
page's scale is set again; moving a corner or drawing one again works it
out with both scales. The window says how many there are.
"""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QLabel,
                               QMessageBox, QPushButton)

from . import annotate, takeoff


def _y_axis(view):
    """The page axis that is up and down as the sheet is shown."""
    try:
        return "x" if int(view.pg.rotation) % 180 == 90 else "y"
    except Exception:                                     # noqa: BLE001
        return "y"


def describe(sc):
    """' · vertical 5x' for the status bar, '' with one scale."""
    if not takeoff.two_scales(sc):
        return ""
    k = sc["ppu_y"] / sc["ppu"]
    return f" · vertical {k:g}x" if k >= 1 else f" · vertical 1/{1 / k:g}x"


def apply(view, ppu_y):
    """Set (or with 0/None remove) the separate vertical scale of the
    page showing. Returns the number of changes made (0: nothing to do,
    -1: no scale on the page)."""
    doc, pno = view.doc, view.page
    sc = annotate.read_scales(doc).get(pno)
    if not sc or not sc.get("ppu"):
        return -1
    payload = {"ppu": sc["ppu"], "unit": sc.get("unit", "ft")}
    if sc.get("name"):
        payload["name"] = sc["name"]
    if sc.get("geo"):
        payload["geo"] = sc["geo"]
    if ppu_y and ppu_y > 0:
        payload["ppu_y"] = float(ppu_y)
        payload["y_axis"] = _y_axis(view)
    return view.apply_marks([(pno, "set_scale", payload)])


def drawn_before(doc, pno):
    """How many hand measurements are already on the page: they keep the
    numbers they were measured with (as when a page's scale is set
    again), until a corner is moved or they are drawn again."""
    n = 0
    for it in annotate.takeoff_items(doc):
        if it["page"] == pno and it["type"] in ("length", "area", "volume"):
            n += 1
    return n


class VScaleDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        v = win._view
        self.sc = annotate.read_scales(v.doc).get(v.page) or {}
        self.setWindowTitle("Separate Vertical Scale")
        form = QFormLayout(self)
        tip = QLabel(
            "For a profile or section drawn stretched: one scale along the "
            "sheet and a bigger one up and down. Lengths, areas, volumes "
            "and walls you measure by hand on this page from now on use "
            "both. Automatic takeoff tools use the horizontal scale only, "
            "so do not run them on a page set up this way.")
        tip.setWordWrap(True)
        form.addRow(tip)
        unit = self.sc.get("unit", "ft")
        self.horizontal = QLabel(self.sc.get("name") or (
            f"{self.sc.get('ppu', 0):.3f} points per {unit}"))
        form.addRow("Horizontal scale (the page's):", self.horizontal)
        self.preset = QComboBox()
        self.preset.setAccessibleName("Vertical scale")
        self.preset.addItem("(type how many times bigger, below)", None)
        for fam in takeoff.PRESETS.values():
            for name, (ppu, u) in fam:
                self.preset.addItem(name, takeoff.convert(ppu, unit, u)
                                    if u != unit else ppu)
        self.preset.currentIndexChanged.connect(self._picked)
        form.addRow("Vertical scale:", self.preset)
        self.times = QDoubleSpinBox()
        self.times.setAccessibleName("Vertical is this many times bigger")
        self.times.setRange(0.01, 1000)
        self.times.setDecimals(3)
        cur = self.sc.get("ppu_y")
        self.times.setValue(cur / self.sc["ppu"] if cur and
                            self.sc.get("ppu") else 5.0)
        form.addRow("Vertical is this many times bigger:", self.times)
        self.before = drawn_before(v.doc, v.page)
        if self.before:
            note = QLabel(
                f"{self.before} measurement(s) already on this page keep "
                "their numbers. Move a corner of one, or draw it again, to "
                "work it out with both scales.")
            note.setWordWrap(True)
            form.addRow(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.remove_btn = QPushButton("One Scale Again")
        self.remove_btn.setToolTip("Take the separate vertical scale off "
                                   "this page")
        self.remove_btn.setEnabled(bool(cur))
        self.remove_btn.clicked.connect(self.remove)
        bb.addButton(self.remove_btn, QDialogButtonBox.ResetRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _picked(self, _i):
        ppu = self.preset.currentData()
        if ppu and self.sc.get("ppu"):
            self.times.setValue(ppu / self.sc["ppu"])

    def accept(self):
        k = self.times.value()
        n = apply(self.win._view, self.sc["ppu"] * k
                  if abs(k - 1) > 1e-9 else 0)
        self._done(n, f"Vertical scale set: {k:g} times the horizontal"
                   if abs(k - 1) > 1e-9 else "One scale on this page")
        super().accept()

    def remove(self):
        n = apply(self.win._view, 0)
        self._done(n, "One scale on this page again")
        super().accept()

    def _done(self, n, text):
        flash = getattr(self.win, "_flash", None)
        if flash and n and n > 0:
            flash(text + " · Ctrl+Z undoes it")
        refresh = getattr(self.win, "_refresh_status", None)
        if refresh:
            try:
                refresh()
            except Exception:                             # noqa: BLE001
                pass


def open_dialog(win, show=True):
    v = getattr(win, "_view", None)
    if v is None:
        return None
    sc = annotate.read_scales(v.doc).get(v.page)
    if not sc or not sc.get("ppu"):
        QMessageBox.information(
            win, "Separate Vertical Scale", "Set this page's scale first "
            "(Takeoff > Set Scale): that is the horizontal scale. Then "
            "come back here for the vertical one.")
        return None
    dlg = VScaleDialog(win)
    win._vscale_dlg = dlg
    if show:
        dlg.exec()
    return dlg
