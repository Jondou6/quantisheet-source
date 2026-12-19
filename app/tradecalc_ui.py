"""The Calculators' new tabs (Dec 18, chief for Jon): Tiles & Flooring,
Plaster & Stucco, Framing & Lumber, Unit Converter and Steel & Rebar
Weight - and the card home they all open from.

Each new tab puts its answer first, updates as you type, and reads and
shows Imperial or Metric (calcunits.py): lengths accept 12' 6", 12.5 or
150" in Imperial and 3.8 m or 450 mm in Metric; the math (tradecalc.py)
always runs in feet and inches. Windows, Mac and Linux run these widgets;
the web build (iPhone, iPad, Android) runs the same code headless."""
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSpinBox, QVBoxLayout,
                               QWidget)

from . import calchome, calcunits as cu, structcalc as sc, \
    tradecalc as tc
from .calculators_ui import BAR_ITEMS, _FormTab, _combo, _spin
from .dmoney import c2

TEAL = "#0e6a60"


def tok():
    """QuantiSheet's own colour tokens (theme.py), dark or light."""
    from . import theme
    return theme.tokens()


def materials(head, rows, note=""):
    """The answer: a bold headline, then one row per material - a fine
    accent mark, quantity and what it is."""
    # no text colours of its own: the label's (the theme's, dark or light)
    body = "".join(
        "<tr><td style='padding-right:8px;color:gray'>\u2022</td>"
        f"<td align='right' style='padding-right:8px'><b>{qty}</b></td>"
        f"<td>{what}</td></tr>" for icon, qty, what in rows if qty)
    out = f"<span style='font-size:large'><b>{head}</b></span>"
    if body:
        out += f"<table>{body}</table>"
    if note:
        out += f"<small style='color:gray'>{note}</small>"
    return out


class _UnitTab(_FormTab):
    """A tab whose sizes are typed as text in the chosen units.

    FIELDS-like rows are added with _len(); set_units() converts what is
    typed to the other units, so switching never loses a size."""
    own_units = True

    def __init__(self, doc=None, mode=cu.IMPERIAL):
        super().__init__(doc)
        self.mode = mode
        self._typed = {}                  # key -> (kind, label, widget)
        self._quiet = False
        # the answer first (the Dec 15 Haul lesson)
        self.v.removeWidget(self.out)
        self.v.insertWidget(0, self.out)

    # -- typed sizes
    def _len(self, key, kind, label, imperial_text):
        """A size field: kind "len" (feet), "small" (inches) or "area"
        (SF). The default is written in Imperial and shown converted."""
        e = QLineEdit()
        val = self._parse(kind, imperial_text, cu.IMPERIAL)
        e.setText(self._fmt(kind, val, self.mode))
        self._typed[key] = (kind, label, e)
        return (key, self._label(kind, label), e)

    @staticmethod
    def _parse(kind, text, mode):
        if kind == "area":
            return cu.parse_area(text, mode)
        if kind == "small":
            return cu.parse_inches(text, mode)
        return cu.parse_length(text, mode)

    @staticmethod
    def _fmt(kind, v, mode):
        def num(x, dec):
            return f"{x:.{dec}f}".rstrip("0").rstrip(".") or "0"
        if kind == "area":
            return num(v * cu.SF_M2, 2) if mode == cu.METRIC else num(v, 2)
        if kind == "small":
            return num(v * cu.IN_MM, 1) if mode == cu.METRIC else \
                cu.small(v).rstrip('"')          # 1/8, 7/8, 1-1/2, 12
        if mode == cu.METRIC:
            return num(v * cu.FT_M, 3)
        if abs(v * 12 - round(v * 12)) < 1e-6 and v != int(v):
            return cu.ft_in(v).replace("'-", "' ")
        return num(v, 4) if v == int(v) else \
            cu.ft_in(v, sixteenths=True).replace("'-", "' ")

    def _label(self, kind, label):
        if kind == "area":
            return f"{label} ({'m²' if self.mode == cu.METRIC else 'SF'})"
        if kind == "small":
            return f"{label} ({'mm' if self.mode == cu.METRIC else 'in'})"
        return f"{label} ({'m' if self.mode == cu.METRIC else 'ft'})"

    def val(self, key):
        kind, label, e = self._typed[key]
        try:
            return self._parse(kind, e.text(), self.mode)
        except ValueError as err:
            raise ValueError(f"{label}: {err}")

    def set_units(self, mode):
        mode = cu.METRIC if mode == cu.METRIC else cu.IMPERIAL
        if mode == self.mode:
            return
        old, self._quiet = self.mode, True
        try:
            for kind, label, e in self._typed.values():
                try:
                    e.setText(self._fmt(kind, self._parse(kind, e.text(),
                                                          old), mode))
                except ValueError:
                    pass                  # a typo stays as typed
            self.mode = mode
            for kind, label, e in self._typed.values():
                lab = self.form.labelForField(e)
                if lab is not None:
                    lab.setText(self._label(kind, label))
        finally:
            self.mode, self._quiet = mode, False
        self.update()

    def update(self, *_):
        if self._quiet:
            return None
        return super().update()

    # -- shown answers in the chosen units
    def L(self, ft):
        return cu.lf(ft, self.mode)

    def A(self, sf):
        return cu.area(sf, self.mode)

    def size(self, inches):
        return cu.small(inches, self.mode)

    def mat(self, head, rows, note=""):
        """materials(), kept for Copy Results' plain wording."""
        self._mat = (head, [r for r in rows if r[1]])
        return materials(head, rows, note)

    def text(self):
        self.html(self.result())
        head, rows = self._mat
        return (f"{self.TITLE} - {head}: " +
                "; ".join(f"{q} {w}" for _i, q, w in rows))


class TilesTab(_UnitTab):
    """Tile, LVP or laminate for a floor or wall: tiles, boxes, thinset
    bags and grout, all rounded up."""
    TITLE = "Tiles & Flooring"

    def __init__(self, doc=None, mode=cu.IMPERIAL):
        super().__init__(doc, mode)
        self.how = _combo([("Area", "area"), ("Length x width", "lw")])
        self.form.addRow("Measure by", self.how)
        self._from_takeoff_row(("area",), self.use_takeoff)
        self.pattern = _combo([("Straight lay (10% waste)", 10),
                               ("Diagonal or herringbone (15% waste)", 15),
                               ("Plank: LVP or laminate (10% waste)", 10)])
        self.waste = _spin(10, " %", 50, 1)
        self.box_by = _combo([("Tiles per box", "tiles"),
                              ("SF per box", "sf")])
        self.per_box = _spin(10, "", 10000, 2)
        self.adhesive = _spin(tc.ADHESIVE_SF_PER_BAG, " SF per bag", 1000, 0)
        self.grout = _combo([("Yes", True), ("No (planks, click floors)",
                                             False)])
        self._rows_in((
            self._len("area", "area", "Area", "200"),
            self._len("length", "len", "Length", "20"),
            self._len("width", "len", "Width", "10"),
            ("pattern", "Pattern", self.pattern),
            self._len("tile_l", "small", "Tile length", "12"),
            self._len("tile_w", "small", "Tile width", "12"),
            self._len("joint", "small", "Grout joint", "1/8"),
            self._len("thick", "small", "Tile thickness", "3/8"),
            ("waste", "Waste", self.waste),
            ("box_by", "Boxes by", self.box_by),
            ("per_box", "In a box", self.per_box),
            ("adhesive", "Thinset coverage", self.adhesive),
            ("grout", "Grout", self.grout)))
        self.how.currentIndexChanged.connect(self._how_changed)
        self.pattern.currentIndexChanged.connect(self._pattern_changed)
        self._how_changed()

    def _how_changed(self, *_):
        area = self.how.currentData() == "area"
        keep = [k for k in self.rows if k not in (
            ("length", "width") if area else ("area",))]
        self._show(keep)
        self.update()

    def _pattern_changed(self, *_):
        self.waste.setValue(self.pattern.currentData())
        if self.pattern.currentIndex() == 2:          # planks: SF per box
            self.box_by.setCurrentIndex(1)
            self.grout.setCurrentIndex(1)
            self.per_box.setValue(20)
        self.update()

    def use_takeoff(self, mtype, unit, total):
        self.how.setCurrentIndex(0)
        self._typed["area"][2].setText(self._fmt("area", total, self.mode))

    def area_sf(self):
        if self.how.currentData() == "area":
            return self.val("area")
        return self.val("length") * self.val("width")

    def result(self):
        return tc.tiles(self.area_sf(), self.val("tile_l"), self.val("tile_w"),
                        self.val("joint"), self.waste.value(),
                        self.per_box.value(), self.box_by.currentData(),
                        self.val("thick"), self.adhesive.value(),
                        self.grout.currentData())

    def _tile(self):
        return f"{self.size(self.val('tile_l'))} x {self.size(self.val('tile_w'))}"

    def html(self, r):
        plank = self.pattern.currentIndex() == 2
        what = "planks" if plank else "tiles"
        return self.mat(
            f"{r['tiles']:,} {what} - {r['boxes']:,} boxes",
            [("\U0001F4D0", self.A(r["net_sf"]), "floor area, net"),
             ("\u2795", self.A(r["sf_with_waste"]),
              f"to buy with {self.waste.value():g}% waste"),
             ("\U0001F532", f"{r['tiles']:,}", f"{what} ({self._tile()})"),
             ("\U0001F4E6", f"{r['boxes']:,}", "boxes"),
             ("\U0001FAA3", f"{r['adhesive_bags']:,}",
              "bags of thinset (50 lb)" if not plank else
              "bags of thinset, if glued down"),
             ("\u26AA", cu.weight_lb(r["grout_lb"], self.mode),
              "grout" if r["grout_lb"] else "")],
            "Rounded up. Grout and thinset are starting points - check the "
            "bag.")

    def estimate_rows(self):
        r = self.result()
        plank = self.pattern.currentIndex() == 2
        rows = [((f"Resilient plank / laminate flooring" if plank else
                  f"Tile {self._tile()}") +
                 f", {self.waste.value():g}% waste", r["sf_with_waste"], "sf",
                 "09 65 00" if plank else "09 30 00")]
        if r["adhesive_bags"] and not plank:
            rows.append(("Thinset mortar, 50 lb bags", r["adhesive_bags"],
                         "bag", "09 30 00"))
        if r["grout_lb"]:
            rows.append(("Tile grout", r["grout_lb"], "lb", "09 30 00"))
        return rows


class PlasterTab(_UnitTab):
    """Portland cement plaster or stucco on a wall: wet and dry volume,
    cement bags and sand, by the mix."""
    TITLE = "Plaster & Stucco"

    def __init__(self, doc=None, mode=cu.IMPERIAL):
        super().__init__(doc, mode)
        self.system = _combo([(n, k) for k, (n, _c, _t) in
                              tc.SYSTEMS.items()])
        self.form.addRow("System", self.system)
        self.how = _combo([("Wall area", "area"),
                           ("Length x height, less openings", "lh")])
        self.form.addRow("Measure by", self.how)
        self._from_takeoff_row(("area", "length"), self.use_takeoff)
        self.mix = QLineEdit("1:3")
        self.waste = _spin(10, " %", 50, 1)
        self._rows_in((
            self._len("area", "area", "Wall area", "500"),
            self._len("length", "len", "Wall length", "60"),
            self._len("height", "len", "Wall height", "9"),
            self._len("openings", "area", "Openings", "40"),
            self._len("thick", "small", "Total thickness", "7/8"),
            ("mix", "Mix, cement:sand", self.mix),
            ("waste", "Waste", self.waste)))
        self.how.currentIndexChanged.connect(self._how_changed)
        self.system.currentIndexChanged.connect(self._system_changed)
        self._how_changed()

    def _how_changed(self, *_):
        area = self.how.currentData() == "area"
        self._show([k for k in self.rows if k not in (
            ("length", "height", "openings") if area else ("area",))])
        self.update()

    def _system_changed(self, *_):
        _n, _c, t = tc.SYSTEMS[self.system.currentData()]
        self._typed["thick"][2].setText(self._fmt("small", t, self.mode))

    def use_takeoff(self, mtype, unit, total):
        if mtype == "area":
            self.how.setCurrentIndex(0)
            self._typed["area"][2].setText(self._fmt("area", total,
                                                     self.mode))
        else:
            self.how.setCurrentIndex(1)
            self._typed["length"][2].setText(self._fmt("len", total,
                                                       self.mode))

    def area_sf(self):
        if self.how.currentData() == "area":
            return self.val("area")
        return max(0.0, self.val("length") * self.val("height") -
                   self.val("openings"))

    def result(self):
        c, s = tc.parse_mix(self.mix.text())
        return tc.plaster(self.area_sf(), self.val("thick"), c, s,
                          self.waste.value(), self.mode == cu.METRIC)

    def _name(self):
        return (f"{self.system.currentText()}, "
                f"{self.size(self.val('thick'))}")

    def html(self, r):
        m = self.mode
        bag = "50 kg" if m == cu.METRIC else "94 lb"
        return self.mat(
            f"{r['cement_bags']:,} bags of cement ({bag}) and "
            f"{cu.volume_cy(r['sand_cy'], m)} of sand",
            [("\U0001F4D0", self.A(r["area_sf"]),
              f"of wall ({r['sy']:,.1f} SY)" if m != cu.METRIC else
              "of wall"),
             ("\U0001F4A7", cu.volume_cy(r["wet_cy"], m),
              ("wet plaster" if m == cu.METRIC else
               f"wet plaster ({cu.volume_cf(r['wet_cf'], m)})") +
              f" with {self.waste.value():g}% waste"),
             ("\U0001F4E6", cu.volume_cf(r["dry_cf"], m),
              "dry materials (x 1.3)"),
             ("\U0001FAA3", f"{r['cement_bags']:,}",
              f"bags of portland cement ({bag})"),
             ("\u26F1\ufe0f", cu.volume_cy(r["sand_cy"], m),
              f"plaster sand ({cu.tons(r['sand_tons'], m)})")],
            f"{self._name()}, mix {self.mix.text()}. Rounded up.")

    def estimate_rows(self):
        r = self.result()
        bag = "50 kg" if self.mode == cu.METRIC else "94 lb"
        return [(self._name(), r["sy"], "sy", "09 24 00"),
                (f"Portland cement, {bag} bags", r["cement_bags"], "bag",
                 "09 24 00"),
                ("Plaster sand", r["sand_tons"], "ton", "09 24 00")]


SPACINGS = [('12" o.c.', 12), ('16" o.c.', 16), ('19.2" o.c.', 19.2),
            ('24" o.c.', 24)]
NOMINAL = [("2x4", (2, 4)), ("2x6", (2, 6)), ("2x8", (2, 8)),
           ("2x10", (2, 10)), ("2x12", (2, 12)), ("4x4", (4, 4)),
           ("4x6", (4, 6)), ("6x6", (6, 6)), ("1x4", (1, 4)),
           ("1x6", (1, 6))]


class FramingTab(_UnitTab):
    """Wood framing: a stud wall, joists, board feet, or sheet goods."""
    TITLE = "Framing & Lumber"

    def __init__(self, doc=None, mode=cu.IMPERIAL):
        super().__init__(doc, mode)
        self.kind = _combo([("Stud wall", "wall"),
                            ("Floor or ceiling joists", "joists"),
                            ("Board feet", "bf"),
                            ("Sheet goods (plywood, OSB)", "sheets")])
        self.form.addRow("Work out", self.kind)
        self._from_takeoff_row(("length", "area"), self.use_takeoff)
        self.stud = _combo(NOMINAL[:5], (2, 4))
        self.spacing = _combo(SPACINGS, 16)
        self.openings = QSpinBox()
        self.openings.setRange(0, 1000)
        self.openings.setValue(2)
        self.corners = QSpinBox()
        self.corners.setRange(0, 1000)
        self.corners.setValue(2)
        self.plates = _combo([("Double top plate", 2),
                              ("Single top plate", 1)])
        self.pieces = QSpinBox()
        self.pieces.setRange(0, 1000000)
        self.pieces.setValue(10)
        self.nominal = _combo(NOMINAL)
        self.sheet = _combo([("4' x 8'", (4, 8)), ("4' x 9'", (4, 9)),
                             ("4' x 10'", (4, 10))])
        self.waste = _spin(10, " %", 50, 1)
        self._rows_in((
            ("stud", "Lumber", self.stud),
            self._len("length", "len", "Wall length", "40"),
            self._len("height", "len", "Wall height", "8"),
            self._len("span", "len", "Joist span", "14"),
            self._len("width", "len", "Width of the floor", "24"),
            ("spacing", "Spacing", self.spacing),
            ("openings", "Openings (doors, windows)", self.openings),
            self._len("opening_w", "len", "Average opening width", "3"),
            ("corners", "Corners / intersections", self.corners),
            ("plates", "Top plate", self.plates),
            ("pieces", "Pieces", self.pieces),
            ("nominal", "Size (nominal)", self.nominal),
            self._len("piece_l", "len", "Piece length", "8"),
            self._len("area", "area", "Area to cover", "400"),
            ("sheet", "Sheet", self.sheet),
            ("waste", "Waste", self.waste)))
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self._kind_changed()

    SHOW = {"wall": ("stud", "length", "height", "spacing", "openings",
                     "opening_w", "corners", "plates", "waste"),
            "joists": ("stud", "span", "width", "spacing", "waste"),
            "bf": ("pieces", "nominal", "piece_l"),
            "sheets": ("area", "sheet", "waste")}

    def _kind_changed(self, *_):
        k = self.kind.currentData()
        if k == "joists" and self.stud.currentData() == (2, 4):
            self.stud.setCurrentIndex(self.stud.findData((2, 10)))
        elif k == "wall" and self.stud.currentData()[1] > 6:
            self.stud.setCurrentIndex(0)
        self.waste.setValue(5 if k == "joists" else 10)
        self._show(self.SHOW[k])
        self.update()

    def use_takeoff(self, mtype, unit, total):
        if mtype == "length":
            self.kind.setCurrentIndex(0)
            self._typed["length"][2].setText(self._fmt("len", total,
                                                       self.mode))
        else:
            self.kind.setCurrentIndex(3)
            self._typed["area"][2].setText(self._fmt("area", total,
                                                     self.mode))

    def result(self):
        k = self.kind.currentData()
        if k == "wall":
            return tc.wood_wall(self.val("length"), self.val("height"),
                                self.spacing.currentData(),
                                self.openings.value(), self.corners.value(),
                                self.val("opening_w"),
                                top_plates=self.plates.currentData(),
                                waste_pct=self.waste.value())
        if k == "joists":
            return tc.wood_joists(self.val("span"), self.val("width"),
                                  self.spacing.currentData(),
                                  self.waste.value())
        if k == "bf":
            t, w = self.nominal.currentData()
            return {"bf": tc.board_feet(self.pieces.value(), t, w,
                                        self.val("piece_l"))}
        w, h = self.sheet.currentData()
        return tc.sheets(self.val("area"), w, h, self.waste.value())

    def html(self, r):
        k, s = self.kind.currentData(), self.stud.currentText()
        if k == "wall":
            return self.mat(
                f"{r['studs']:,} studs ({s} x "
                f"{cu.length(self.val('height'), self.mode)})",
                [("\U0001FAB5", f"{r['studs']:,}", f"{s} studs at "
                  f"{self.spacing.currentText()}"),
                 ("\U0001F4CF", self.L(r["plate_lf"]),
                  f"{s} plates (bottom + {self.plates.currentText().lower()})"),
                 ("\U0001F6AA", self.L(r["header_lf"]),
                  "doubled headers over the openings")],
                f"With {self.waste.value():g}% waste. Headers are 6\" longer "
                "than the opening; size them with Beam / Header.")
        if k == "joists":
            return self.mat(
                f"{r['joists']:,} joists ({s} x "
                f"{cu.length(self.val('span'), self.mode)})",
                [("\U0001FAB5", f"{r['joists']:,}",
                  f"{s} joists at {self.spacing.currentText()}"),
                 ("\U0001F4CF", self.L(r["joist_lf"]), "of joist"),
                 ("\U0001F4CF", self.L(r["rim_lf"]), "of rim board")],
                f"With {self.waste.value():g}% waste.")
        if k == "bf":
            return self.mat(f"{r['bf']:,.1f} board feet", [
                ("\U0001FAB5", f"{self.pieces.value():,}",
                 f"pieces of {self.nominal.currentText()} x "
                 f"{cu.length(self.val('piece_l'), self.mode)}")],
                "Board feet = pieces x T x W (nominal inches) x L (ft) / 12.")
        return self.mat(f"{r['sheets']:,} sheets ({self.sheet.currentText()})", [
            ("\U0001F4D0", self.A(self.val("area")), "to cover"),
            ("\U0001F4E6", f"{r['sheets']:,}",
             f"{self.sheet.currentText()} sheets with "
             f"{self.waste.value():g}% waste")])

    def estimate_rows(self):
        r, k = self.result(), self.kind.currentData()
        s = self.stud.currentText()
        if k == "wall":
            ht = cu.length(self.val("height"), cu.IMPERIAL)
            rows = [(f"Wood studs {s} x {ht}", r["studs"], "ea", "06 11 00"),
                    (f"Wood plates {s}", r["plate_lf"], "lf", "06 11 00")]
            if r["header_lf"]:
                rows.append(("Wood headers, doubled", r["header_lf"], "lf",
                             "06 11 00"))
            return rows
        if k == "joists":
            return [(f"Wood joists {s} x "
                     f"{cu.length(self.val('span'), cu.IMPERIAL)}",
                     r["joists"], "ea", "06 11 00"),
                    (f"Rim board {s}", r["rim_lf"], "lf", "06 11 00")]
        if k == "bf":
            return [(f"Lumber {self.nominal.currentText()}", r["bf"], "bf",
                     "06 10 00")]
        return [(f"Sheathing {self.sheet.currentText()} sheets",
                 r["sheets"], "ea", "06 16 00")]


class SteelWeightTab(_UnitTab):
    """Plate and straight-bar weight: the Structural Steel and Rebar tabs'
    own math (structcalc.py) behind two short forms."""
    TITLE = "Steel & Rebar Weight"

    def __init__(self, doc=None, mode=cu.IMPERIAL):
        super().__init__(doc, mode)
        self.kind = _combo([("Steel plate", "plate"),
                            ("Rebar (straight bars)", "rebar")])
        self.form.addRow("Weigh", self.kind)
        self.count = QSpinBox()
        self.count.setRange(0, 1000000)
        self.count.setValue(1)
        self.bar = _combo(BAR_ITEMS, 4)
        self._rows_in((
            self._len("thick", "small", "Plate thickness", "1/2"),
            self._len("width", "small", "Plate width", "12"),
            ("bar", "Bar", self.bar),
            self._len("length", "len", "Length", "10"),
            ("count", "How many", self.count)))
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self._kind_changed()

    def _kind_changed(self, *_):
        plate = self.kind.currentData() == "plate"
        self._show(("thick", "width", "length", "count") if plate else
                   ("bar", "length", "count"))
        self.update()

    def result(self):
        if self.kind.currentData() == "plate":
            return tc.plate(self.val("thick"), self.val("width"),
                            self.val("length"), self.count.value())
        return tc.rebar_weight(self.bar.currentData(), self.val("length"),
                               self.count.value())

    def _name(self):
        if self.kind.currentData() == "plate":
            return (f"PL {self.size(self.val('thick'))} x "
                    f"{self.size(self.val('width'))} x "
                    f"{cu.length(self.val('length'), self.mode)}")
        return (f"#{self.bar.currentData()} x "
                f"{cu.length(self.val('length'), self.mode)}")

    def html(self, r):
        m, n = self.mode, self.count.value()
        if self.kind.currentData() == "plate":
            per = (f"{r['lb_ft'] * cu.LB_KG / cu.FT_M:,.1f} kg/m"
                   if m == cu.METRIC else f"{c2(r['lb_ft']):,.2f} lb/ft")
            return self.mat(
                f"{cu.weight_lb(r['lb'], m)} ({cu.tons(r['lb'] / 2000, m)})",
                [("\U0001F529", f"{n:,}", f"{self._name()} at {per}")],
                "Steel at 490 lb per cubic foot (40.8 lb per SF per inch).")
        return self.mat(
            f"{cu.weight_lb(r['lb'], m)} ({cu.tons(r['lb'] / 2000, m)})",
            [("\U0001F529", f"{n:,}", f"bars, {self._name()}"),
             ("\U0001F4CF", self.L(r["lf"]), "of bar")],
            f"#{self.bar.currentData()} at {sc.BARS[self.bar.currentData()][1]:g}"
            " lb/ft; no laps or waste (the Rebar calculator adds those).")

    def estimate_rows(self):
        r = self.result()
        if self.kind.currentData() == "plate":
            return [(f"Steel plate {self._name()} x {self.count.value()}",
                     r["lb"], "lb", "05 50 00")]
        return [(f"Reinforcing steel {self._name()} x {self.count.value()}",
                 r["lb"], "lb", "03 21 00")]


class ConverterTab(_UnitTab):
    """Length, area, volume and weight, every unit at once; feet-inch
    entry works for lengths."""
    TITLE = "Unit Converter"
    NO_ADD = "The converter has nothing to add to an estimate"

    def __init__(self, doc=None, mode=cu.IMPERIAL):
        super().__init__(doc, mode)
        self.kind = _combo([("Length", "length"), ("Area", "area"),
                            ("Volume", "volume"), ("Weight", "weight")])
        self.value = QLineEdit("12' 6\"")
        self.unit = QComboBox()
        self._rows_in((("kind", "Convert", self.kind),
                       ("value", "Value", self.value),
                       ("unit", "From", self.unit)))
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self._kind_changed()

    def _kind_changed(self, *_):
        self._quiet = True
        self.unit.clear()
        for u, name, _f in cu.KINDS[self.kind.currentData()]:
            self.unit.addItem(f"{u} - {name}", u)
        if self.kind.currentData() != "length" and \
                any(c in self.value.text() for c in "'\""):
            self.value.setText("1")
        self._quiet = False
        self.update()

    def set_units(self, mode):
        self.mode = mode
        self.update()

    def result(self):
        return cu.convert(self.kind.currentData(), self.value.text(),
                          self.unit.currentData())

    def html(self, r):
        first = next((s for u, _n, s in r if u == self.unit.currentData()),
                     self.value.text())
        return self.mat(f"{self.value.text()} {self.unit.currentData()} =",
                         [("=", s, name) for u, name, s in r
                          if u != self.unit.currentData() or not first])

    def text(self):
        r = self.result()
        return "Unit Converter - " + "; ".join(f"{s} {u}" for u, _n, s in r)


# ------------------------------------------------------------ the card home
def icon_tile(key, side=48, t=None):
    """A card's thin line icon in the app's accent on a soft accent tile,
    in the current theme's colours (QtSvg)."""
    from PySide6.QtCore import QByteArray, QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtWidgets import QApplication
    t = t or tok()
    dpr = QApplication.instance().devicePixelRatio() if \
        QApplication.instance() else 1.0
    pm = QPixmap(int(side * dpr), int(side * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QBrush(QColor(t["accent_soft"])))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, side, side), 12, 12)
    r = QSvgRenderer(QByteArray(
        calchome.svg(key, t["accent_text"], 1.5).encode()))
    inset = side * 0.25
    r.render(p, QRectF(inset, inset, side - 2 * inset, side - 2 * inset))
    p.end()
    return pm


def home_css(t):
    """The card home's style sheet from the theme tokens."""
    return (
        f"QWidget#calcHome{{background:{t['window']}}}"
        f"QLineEdit#calcSearch{{background:{t['surface']};border:1px solid "
        f"{t['border2']};border-radius:12px;padding:0 16px;font-size:14px;"
        f"color:{t['text']}}}"
        f"QLineEdit#calcSearch:focus{{border:1px solid {t['accent_text']}}}"
        f"QPushButton#calcCard{{background:{t['surface']};border:1px solid "
        f"{t['border']};border-radius:14px;text-align:left;"
        "min-height:80px;padding:0}"
        f"QPushButton#calcCard:hover{{border-color:{t['accent_text']};"
        f"background:{t['surface']}}}"
        f"QPushButton#calcCard:pressed{{background:{t['surface2']}}}"
        f"QPushButton#calcCard:focus{{border:1px solid {t['accent_text']}}}"
        "QPushButton#calcCard QLabel{background:transparent}")


class CardHome(QWidget):
    """A search box and one card per kind of work; open(card) is called
    with the card's dict (calchome.cards). Thin line icons, clean cards,
    in QuantiSheet's own colours (theme.py), so the cards follow the app's
    dark and light themes (Dec 18)."""

    def __init__(self, tab_titles, open_card):
        super().__init__()
        self.setObjectName("calcHome")
        self.setAttribute(__import__("PySide6.QtCore", fromlist=["Qt"])
                          .Qt.WA_StyledBackground, True)
        self.cards = calchome.cards(tab_titles)
        self.open_card = open_card
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)
        self.hello = QLabel()
        v.addWidget(self.hello)
        self.search = QLineEdit()
        self.search.setObjectName("calcSearch")
        self.search.setPlaceholderText("Search  -  tile, stucco, rebar, "
                                       "convert")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(44)
        self.search.textChanged.connect(self.filter)
        v.addWidget(self.search)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        v.addLayout(self.grid)
        v.addStretch(1)
        self.buttons = {}
        self._parts = {}
        for c in self.cards:
            self.buttons[c["key"]] = self._card(c)
        self.cols = 0
        self.restyle()
        self.filter()

    def restyle(self, *_):
        """Paint in the current theme (called again when it changes)."""
        t = tok()
        self.setStyleSheet(home_css(t))
        self.hello.setText(
            f"<span style='font-size:24px;font-weight:600;color:{t['text']}'>"
            f"Calculators</span><br><span style='color:{t['muted']}'>"
            "Choose one. The answer appears as you type - no PDF needed."
            "</span>")
        for c in self.cards:
            icon, words, go = self._parts[c["key"]]
            icon.setPixmap(icon_tile(c["key"], t=t))
            words.setText(
                f"<span style='font-size:15px;font-weight:600;"
                f"color:{t['text']}'>{c['title']}</span><br>"
                f"<span style='color:{t['muted']}'>{c['subtitle']}</span>")
            go.setStyleSheet(f"color:{t['faint']}; font-size: 22px;")

    def _card(self, c):
        b = QPushButton()
        b.setObjectName("calcCard")
        b.setMinimumHeight(80)
        b.setToolTip(c["subtitle"])
        b.setAccessibleName(f"{c['title']}: {c['subtitle']}")
        row = QHBoxLayout(b)
        row.setContentsMargins(14, 12, 16, 12)
        row.setSpacing(14)
        icon = QLabel()
        icon.setFixedSize(48, 48)
        words = QLabel()
        words.setWordWrap(True)
        go = QLabel("\u203A")
        row.addWidget(icon)
        row.addWidget(words, 1)
        row.addWidget(go)
        self._parts[c["key"]] = (icon, words, go)
        b.clicked.connect(lambda _c=False, card=c: self.open_card(card))
        return b

    def shown(self):
        """The keys of the cards the search leaves showing."""
        t = self.search.text()
        return [c["key"] for c in self.cards if calchome.matches(c, t)]

    def filter(self, *_):
        keep = self.shown()
        while self.grid.count():
            self.grid.takeAt(0)
        cols = self.columns()
        for i, key in enumerate(keep):
            self.grid.addWidget(self.buttons[key], i // cols, i % cols)
        for key, b in self.buttons.items():
            b.setVisible(key in keep)
        self.cols = cols

    def columns(self):
        w = self.width() or 560
        return 1 if w < 420 else 2 if w < 820 else 3 if w < 1150 else 4

    def resizeEvent(self, e):                             # noqa: N802
        super().resizeEvent(e)
        if self.columns() != self.cols:
            self.filter()
