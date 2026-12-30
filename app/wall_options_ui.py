"""The wall and ceiling choices in the AI Takeoff window: a default wall
height, what to do with existing walls, painting as a line on each wall
face, windows with no tag, net wall area, the "unless noted otherwise"
wall type and ceilings off the reflected ceiling plan. They are kept in
settings (aitakeoff.wall_options reads them), so the next run starts
from the same choices."""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox,
                               QHBoxLayout, QLabel, QWidget)

from . import settings

EXISTING = (("separate", "Existing walls: their own item"),
            ("exclude", "Existing walls: leave out"),
            ("include", "Existing walls: take off with the new"))


class WallOptions(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(QLabel("Default wall height"))
        self.height = QDoubleSpinBox()
        self.height.setRange(0, 40)
        self.height.setDecimals(2)
        self.height.setSingleStep(0.5)
        self.height.setSuffix(" ft")
        self.height.setSpecialValueText("none")
        try:
            self.height.setValue(float(settings.get("ai_wall_height", 0)
                                       or 0))
        except (TypeError, ValueError):
            self.height.setValue(0)
        self.height.setToolTip(
            "Used for wall SF (drywall, paint) where neither the wall-type "
            "legend nor a note gives the height, and for rooms with no "
            "height in the finish schedule or on the reflected ceiling "
            "plan. 'none' leaves those for review.")
        self.height.valueChanged.connect(
            lambda v: settings.set("ai_wall_height", float(v)))
        h.addWidget(self.height)
        self.existing = QComboBox()
        for key, text in EXISTING:
            self.existing.addItem(text, key)
        cur = settings.get("existing_walls", "separate")
        keys = [k for k, _t in EXISTING]
        self.existing.setCurrentIndex(keys.index(cur) if cur in keys else 0)
        self.existing.setToolTip(
            "Walls drawn grey or screened, or on an EXIST / DEMO layer, "
            "are existing walls (renovation plans).")
        self.existing.currentIndexChanged.connect(
            lambda _i: settings.set("existing_walls",
                                    self.existing.currentData()))
        h.addWidget(self.existing)
        self.boxes = {}
        for key, text, default, tip in (
                ("ai_paint_faces", "Painting (each face)", False,
                 "Painting as a line on each face of every wall, valued at "
                 "the wall height: each side its own line, corners and "
                 "openings right."),
                ("ai_untagged_windows", "Windows with no tag", True,
                 "Count windows drawn in the walls even with no tag. With a "
                 "window schedule they are listed to check its count."),
                ("ai_wall_net", "Net wall area", True,
                 "Wall SF less the doors and windows found in each wall "
                 "run (wall runs stop at the door jambs)."),
                ("ai_wall_uno", "\"Unless noted\" type", True,
                 "Untagged walls take the type a general note gives "
                 "('all partitions are type F2 unless noted otherwise')."),
                ("ai_rcp_ceilings", "Ceilings off the RCP", True,
                 "Ceiling outlines by type and the room heights written on "
                 "the reflected ceiling plan."),
                ("ai_symbols_no_legend", "Symbols with no legend", True,
                 "On trade plans with no legend, count the symbols drawn "
                 "again and again (named from their shape), all in review "
                 "until you accept them.")):
            b = QCheckBox(text)
            cur = settings.get(key)
            b.setChecked(default if cur is None else bool(cur))
            b.setToolTip(tip)
            b.toggled.connect(lambda on, k=key: settings.set(k, bool(on)))
            self.boxes[key] = b
            h.addWidget(b)
        h.addStretch()
