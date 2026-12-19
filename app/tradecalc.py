"""Tiles & Flooring, Plaster & Stucco, Framing & Lumber, Steel & Rebar
weight, and concrete's optional bag and site-mix lines (Dec 18, chief for
Jon: "fold these calculators into QuantiSheet. The app looks so user
friendly. try it").

Plain math, no Qt (calculators_ui.py is the dialog). Lengths in feet,
small sizes in inches, weights in pounds: calcunits.py turns typed metric
into these and answers back, so nothing drifts. Every rule of thumb is a
named default the person can change; check the maker's numbers.

Steel plate and rebar weight are front doors onto structcalc.py (the
Structural Steel and Rebar tabs' own math), not a second copy of it.
"""
import math

from . import structcalc as sc
from .calculators import CY, _pos


def _up(x):
    """Round up, but 12.0000000001 stays 12."""
    return int(math.ceil(round(x, 9))) if x > 0 else 0


# ------------------------------------------------------- concrete: bags
# Bagged concrete mix yields (cu ft per bag) - the numbers on US bags.
BAGS = {80: 0.60, 60: 0.45, 40: 0.30}
BAG_50KG_CF = 0.60 * (50 / 0.45359237) / 80        # ~0.83 cf (0.023 m3)
CONCRETE_BAG_CHOICES = (80, 60, 40, "50kg")


def concrete_bags(cf_with_waste, bag=80):
    """Bags of premixed concrete for small jobs, rounded up.
    {bags, bag, bag_cf}"""
    cf = _pos(cf_with_waste, "volume")
    each = BAG_50KG_CF if bag == "50kg" else BAGS.get(int(bag))
    if each is None:
        raise ValueError(f"{bag!r}: bag sizes are 80, 60 or 40 lb, or 50 kg")
    return {"bags": _up(cf / each), "bag": bag, "bag_cf": each}


# --------------------------------------------------- concrete: site mix
DRY_FACTOR = 1.54             # dry materials for a unit of wet concrete
CEMENT_BAG_LB = 94.0          # US portland cement bag, 1 cu ft
CEMENT_BAG_CF = 1.0
CEMENT_50KG_CF = 50 / 1440 / 0.028316846592        # 1440 kg/m3 -> 1.23 cf
SAND_TONS_CY = 1.35           # dry sand, about 2,700 lb per CY
STONE_TONS_CY = 1.40          # crushed stone / gravel, about 2,800 lb per CY
WATER_CEMENT = 0.50           # water : cement by weight
WATER_LB_GAL = 8.34
MIXES = {"1:2:3": (1, 2, 3), "1:2:4": (1, 2, 4), "1:1.5:3": (1, 1.5, 3)}


def site_mix(cf_with_waste, mix="1:2:3", metric_bags=False):
    """Cement, sand, aggregate and water to mix concrete on site from a
    wet volume (cu ft, waste already in). Dry volume = wet x 1.54, split
    by the mix's parts. {dry_cf, cement_cf, cement_bags, bag_lb, sand_cy,
    sand_tons, stone_cy, stone_tons, water_gal}"""
    if mix not in MIXES:
        raise ValueError(f"{mix!r}: mixes are " + ", ".join(MIXES))
    c, s, a = MIXES[mix]
    dry = _pos(cf_with_waste, "volume") * DRY_FACTOR
    parts = c + s + a
    cement_cf = dry * c / parts
    sand_cf = dry * s / parts
    stone_cf = dry * a / parts
    bag_cf = CEMENT_50KG_CF if metric_bags else CEMENT_BAG_CF
    cement_lb = cement_cf * CEMENT_BAG_LB           # 94 lb per cu ft
    return {"dry_cf": dry, "cement_cf": cement_cf,
            "cement_bags": _up(cement_cf / bag_cf),
            "bag_lb": 50 / 0.45359237 if metric_bags else CEMENT_BAG_LB,
            "sand_cy": sand_cf / CY, "sand_tons": sand_cf / CY * SAND_TONS_CY,
            "stone_cy": stone_cf / CY,
            "stone_tons": stone_cf / CY * STONE_TONS_CY,
            "water_gal": cement_lb * WATER_CEMENT / WATER_LB_GAL}


# ------------------------------------------------------ tiles & flooring
GROUT_PCF = 110.0             # mixed sanded grout, lb per cu ft
GROUT_WASTE_PCT = 10.0
ADHESIVE_SF_PER_BAG = 50.0    # 50 lb thinset, 1/4" x 3/8" notch, about


def tiles(area_sf, tile_l_in=12.0, tile_w_in=12.0, joint_in=0.125,
          waste_pct=10.0, per_box=10.0, box_by="tiles", thick_in=0.375,
          adhesive_sf_bag=ADHESIVE_SF_PER_BAG, grout=True):
    """Tile (or plank: LVP, laminate) for an area.

    box_by: "tiles" - per_box tiles in a box; "sf" - per_box SF in a box.
    Tile count uses the tile plus one joint each way. Grout: the joint
    volume (tile thickness deep) at GROUT_PCF with 10% waste.
    {net_sf, sf_with_waste, tiles, boxes, adhesive_bags, grout_lb}"""
    net = _pos(area_sf, "area")
    L, W = _pos(tile_l_in, "tile length"), _pos(tile_w_in, "tile width")
    J = _pos(joint_in, "grout joint")
    if L == 0 or W == 0:
        raise ValueError("Tile size: type the tile's length and width")
    gross = net * (1 + _pos(waste_pct, "waste") / 100)
    cell_sf = (L + J) * (W + J) / 144
    count = _up(gross / cell_sf)
    per = _pos(per_box, "per box")
    if box_by == "sf":
        boxes = _up(gross / per) if per else 0
    else:
        boxes = _up(count / per) if per else 0
    cov = _pos(adhesive_sf_bag, "adhesive coverage")
    bags = _up(gross / cov) if cov else 0
    grout_lb = 0.0
    if grout and J:
        # joint volume per SF: (L + W) x J x T per tile cell
        cu_in_sf = (L + W) * J * _pos(thick_in, "tile thickness") / \
            ((L + J) * (W + J))
        grout_lb = net * cu_in_sf / 1728 * 144 * GROUT_PCF * \
            (1 + GROUT_WASTE_PCT / 100)
    return {"net_sf": net, "sf_with_waste": gross, "tiles": count,
            "boxes": boxes, "adhesive_bags": bags,
            "grout_lb": math.ceil(grout_lb) if grout_lb else 0}


# ------------------------------------------------------ plaster & stucco
PLASTER_DRY_FACTOR = 1.30
STUCCO_IN = 0.875             # 3-coat stucco: scratch, brown and finish
PLASTER_IN = 0.5
SYSTEMS = {"stucco3": ("3-coat stucco", 3, STUCCO_IN),
           "stucco1": ("1-coat stucco", 1, 0.375),
           "plaster": ("Interior plaster", 2, PLASTER_IN)}


def plaster(area_sf, thick_in=STUCCO_IN, cement=1.0, sand=3.0,
            waste_pct=10.0, metric_bags=False):
    """Cement plaster or stucco on a wall: wet volume = area x total
    thickness, dry = wet x 1.3, split cement : sand by volume.
    {area_sf, sy, wet_cf, wet_cy, dry_cf, cement_bags, bag_lb, sand_cy,
    sand_tons}"""
    a = _pos(area_sf, "wall area")
    t = _pos(thick_in, "thickness")
    c, s = _pos(cement, "cement part"), _pos(sand, "sand part")
    if c + s == 0:
        raise ValueError("Mix: type the cement and sand parts, like 1:3")
    wet = a * t / 12 * (1 + _pos(waste_pct, "waste") / 100)
    dry = wet * PLASTER_DRY_FACTOR
    cement_cf = dry * c / (c + s)
    sand_cf = dry * s / (c + s)
    bag_cf = CEMENT_50KG_CF if metric_bags else CEMENT_BAG_CF
    return {"area_sf": a, "sy": a / 9, "wet_cf": wet, "wet_cy": wet / CY,
            "dry_cf": dry, "cement_bags": _up(cement_cf / bag_cf),
            "bag_lb": 50 / 0.45359237 if metric_bags else CEMENT_BAG_LB,
            "sand_cy": sand_cf / CY, "sand_tons": sand_cf / CY * SAND_TONS_CY}


def parse_mix(text):
    """'1:3' -> (1.0, 3.0)"""
    parts = str(text or "").replace(" ", "").split(":")
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError:
        vals = ()
    if len(vals) != 2 or min(vals) < 0:
        raise ValueError(f"{text!r}: write the mix as cement:sand, like 1:3")
    return vals


# ----------------------------------------------------- framing & lumber
def wood_wall(length_ft, height_ft, spacing_in=16, openings=0, corners=0,
              opening_ft=3.0, per_opening=2, per_corner=2, top_plates=2,
              waste_pct=10.0):
    """A wood stud wall: studs at the spacing plus one for the end (the
    same count rule as the Metal Studs tab), `per_opening` extra (king and
    jack) and `per_corner` extra; one bottom plate and `top_plates` top
    plates; a doubled header over each opening, 6" longer than it.
    {studs, plate_lf, header_lf}"""
    L = _pos(length_ft, "wall length")
    _pos(height_ft, "wall height")
    s = _pos(spacing_in, "spacing") / 12
    if s == 0:
        raise ValueError("spacing: must be more than 0")
    w = 1 + _pos(waste_pct, "waste") / 100
    n_open = int(_pos(openings, "openings"))
    if L == 0:
        return {"studs": 0, "plate_lf": 0.0, "header_lf": 0.0}
    studs = _up(L / s) + 1 + n_open * int(_pos(per_opening, "per opening")) \
        + int(_pos(corners, "corners")) * int(_pos(per_corner, "per corner"))
    return {"studs": _up(studs * w),
            "plate_lf": L * (1 + int(_pos(top_plates, "top plates"))) * w,
            "header_lf": n_open * (_pos(opening_ft, "opening width") + 0.5)
            * 2 * w}


def wood_joists(span_ft, width_ft, spacing_in=16, waste_pct=5.0):
    """Floor or ceiling joists across a width: {joists, joist_lf, rim_lf}"""
    S, Wd = _pos(span_ft, "span"), _pos(width_ft, "width")
    s = _pos(spacing_in, "spacing") / 12
    if s == 0:
        raise ValueError("spacing: must be more than 0")
    w = 1 + _pos(waste_pct, "waste") / 100
    if S == 0 or Wd == 0:
        return {"joists": 0, "joist_lf": 0.0, "rim_lf": 0.0}
    n = _up((_up(Wd / s) + 1) * w)
    return {"joists": n, "joist_lf": n * S, "rim_lf": 2 * Wd * w}


def board_feet(pieces, thick_in, width_in, length_ft):
    """Nominal board feet: pieces x T x W x L / 12."""
    return _pos(pieces, "pieces") * _pos(thick_in, "thickness") * \
        _pos(width_in, "width") * _pos(length_ft, "length") / 12


def sheets(area_sf, sheet_w_ft=4.0, sheet_l_ft=8.0, waste_pct=10.0):
    """4x8 (or other) sheets for an area, rounded up: {sheets, sf}"""
    a = _pos(area_sf, "area")
    each = _pos(sheet_w_ft, "sheet width") * _pos(sheet_l_ft, "sheet length")
    if each == 0:
        raise ValueError("sheet size: must be more than 0")
    sf = a * (1 + _pos(waste_pct, "waste") / 100)
    return {"sheets": _up(sf / each), "sf": sf}


# ---------------------------------------------- steel & rebar (front door)
def plate(thick_in, width_in, length_ft, count=1):
    """Steel plate weight through the Structural Steel tab's own PL math
    (490 pcf = 40.8 lb per SF per inch of thickness). {lb, lb_ft}"""
    t, w = _pos(thick_in, "thickness"), _pos(width_in, "width")
    lb_ft = sc.shape_lb_ft(f"PL{t!r}x{w!r}")
    return {"lb_ft": lb_ft, "lb": lb_ft * _pos(length_ft, "length") *
            _pos(count, "count")}


def rebar_weight(bar, length_ft, count=1):
    """Straight bars: the Rebar tab's lb/ft by bar size. {lb, lf}"""
    if int(bar) not in sc.BARS:
        raise ValueError(f"#{bar}: not a bar size")
    lf = _pos(length_ft, "length") * _pos(count, "count")
    return {"lf": lf, "lb": lf * sc.BARS[int(bar)][1]}
