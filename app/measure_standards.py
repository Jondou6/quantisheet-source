"""Measurement standard presets: NRM2, CESMM, POMI (gap 31, Dec 30 2026).

A contract often names the standard its bill of quantities is measured
by, and each standard says which openings are taken out of an area and
which are left in. This module holds those rules, sets one standard for
the job (it is saved in the PDF, so it travels with the job file), and
answers the one question the takeoff totals ask: is this cutout taken
off its area, or left in under the standard?

Only rules that could be checked against the standard's own words are
built in. Each preset says where it stops (PARTIAL), and anything not
covered is measured as drawn, the same as with no standard.

    STANDARDS                 the presets, in menu order
    get(doc) -> id            the job's standard ("none" by default)
    set(doc, id)              save it in the job
    section_of(group, unit)   "masonry" / "finishes" / "paint" /
                              "formwork" / "" (from the line's name)
    void_rule(std, group, unit) -> (limit_m2, strict, words) or None
    keeps_void(std, group, unit, value, at_edge=False) -> bool
                              True when a cutout of `value` (in the
                              area's unit) is NOT taken off
    opening_kept(std, section, w_ft, h_ft) -> bool  (AI envelope)
    describe(std) -> [lines]  what the preset does and where it stops
    line_note(std, group, unit) -> str  the rule as it goes on a line

Nothing here imports Qt, so the web build can use it.
"""
import re

KEY = "PSMeasStd"                  # on the PDF catalog: /PSMeasStd /nrm2

M2 = {"m2": 1.0, "sq m": 1.0, "sqm": 1.0, "m²": 1.0,
      "sf": 10.7639, "sq ft": 10.7639, "sqft": 10.7639, "ft2": 10.7639,
      "ft²": 10.7639, "sy": 1.19599, "sq yd": 1.19599, "yd2": 1.19599,
      "sq in": 1550.0031, "in2": 1550.0031, "cm2": 10000.0}

# Each void rule: (limit in m2, strict) - strict means "less than" the
# limit, otherwise "not exceeding" (equal to or less than).
STANDARDS = [
    {"id": "none", "name": "None (QuantiSheet's own rules)",
     "short": "None",
     "about": "Every cutout is taken off the area it is drawn in.",
     "voids": {}, "general": None, "notes": [], "partial": []},
    {"id": "nrm2", "name": "NRM2 (RICS, detailed measurement for building "
                           "works)", "short": "NRM2",
     "about": "RICS New Rules of Measurement 2.",
     "voids": {
         "masonry": (0.50, False,
                     "NRM2 14 Masonry: no deduction for voids or built-in "
                     "items of 0.50 m2 or less; walls on their centre line"),
         "finishes": (1.00, False,
                      "NRM2 28 Floor, wall, ceiling finishes: measured net "
                      "in contact with the base; no deduction for voids of "
                      "1.00 m2 or less"),
         "formwork": (5.00, False,
                      "NRM2 11 Formwork: no deduction for voids of 5.00 m2 "
                      "or less"),
     },
     "general": None,
     "notes": ["In-situ concrete (NRM2 11) is measured net, with no "
               "deduction for reinforcement, cast-in accessories, or voids "
               "of 0.05 m3 or less (except in troughed and coffered "
               "slabs)."],
     "partial": ["Painting and decoration (section 29) and the other work "
                 "sections are not built in: their cutouts are taken off "
                 "as drawn.",
                 "The 0.05 m3 concrete void rule is listed, not applied: "
                 "QuantiSheet doesn't measure concrete voids."]},
    {"id": "cesmm", "name": "CESMM (ICE, civil engineering)",
     "short": "CESMM",
     "about": "Civil Engineering Standard Method of Measurement. Checked "
              "against the CESMM3 text; the CESMM4 (2012) text could not "
              "be checked, so a rule changed in CESMM4 is not reflected.",
     "voids": {},
     "general": None,
     "notes": ["Quantities are computed net from the drawings, with no "
               "allowance for bulking, shrinkage or waste (CESMM3 5.18).",
               "Pipe lengths are measured along their centre lines and "
               "include the lengths taken by fittings and valves (CESMM3 "
               "class I, M3)."],
     "partial": ["Pipes entering manholes and other chambers are measured "
                 "to the inside faces of the chambers (CESMM3 class I, M5). "
                 "AI Takeoff traces civil pipe to the structure as drawn, "
                 "so check those lengths: this is noted on each civil pipe "
                 "line, not applied.",
                 "No area void rules (concrete, brickwork, painting) are "
                 "built in: cutouts are taken off as drawn."]},
    {"id": "pomi", "name": "POMI (RICS, Principles of Measurement "
                           "International, 1979)", "short": "POMI",
     "about": "Principles of Measurement (International) for works of "
              "construction.",
     "voids": {},
     "general": (1.00, True,
                 "POMI GP3.2: no deduction from items measured by area for "
                 "voids of less than 1.00 m2; GP3.3: voids at the edge of "
                 "an area are always deducted"),
     "notes": ["Work is measured net as fixed in position, to the nearest "
               "10 mm (GP3.1).",
               "Concrete: no deduction for voids of less than 1.00 m3 "
               "(C1.3).",
               "Drains and pipework are measured along the centre line "
               "over all fittings (B19.1, Q2.1)."],
     "partial": ["A work section that states its own void rule (GP3.2's "
                 "\"unless otherwise stated\") is not built in: the general "
                 "1.00 m2 rule is used for every area.",
                 "The 1.00 m3 concrete void rule is listed, not applied."]},
]
_BY_ID = {s["id"]: s for s in STANDARDS}

_SECTIONS = [
    ("paint", r"paint|decorat|stain|coating|primer"),
    ("formwork", r"formwork|shutter|\bforms?\b"),
    ("masonry", r"brick|block|\bcmu\b|masonry|stone|veneer|walling"),
    ("finishes", r"plaster|drywall|gypsum|\bgwb\b|board|tile|carpet|"
                 r"floor|ceiling|finish|vinyl|\blvt\b|vct|screed|render|"
                 r"wall ?cover|terrazzo|epoxy|resilient|acoustic|act\b"),
]


def ids():
    return [s["id"] for s in STANDARDS]


def name(std):
    return _BY_ID.get(std, _BY_ID["none"])["name"]


def get(doc):
    """The job's standard: "none" unless one was set."""
    try:
        t, v = doc.xref_get_key(doc.pdf_catalog(), KEY)
    except Exception:                                    # noqa: BLE001
        return "none"
    v = (v or "").lstrip("/")
    return v if t == "name" and v in _BY_ID else "none"


def set(doc, std):                                       # noqa: A001
    """Save the standard in the job (the PDF). Returns the id."""
    if std not in _BY_ID:
        raise ValueError(f"Unknown measurement standard: {std}")
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, KEY, "null" if std == "none" else f"/{std}")
    return std


def section_of(group, unit=""):
    """Which work section a line's name points to ("" when none)."""
    g = str(group or "").lower()
    for sec, rx in _SECTIONS:
        if re.search(rx, g):
            return sec
    return ""


def to_m2(value, unit):
    """An area in the line's unit, in m2 (None when the unit isn't an
    area unit)."""
    f = M2.get(str(unit or "").strip().lower())
    if not f:
        return None
    try:
        return float(value) / f
    except (TypeError, ValueError):
        return None


def void_rule(std, group, unit=""):
    """(limit_m2, strict, words) for an area line under `std`, or None
    when the standard has no void rule for it (cutouts are taken off as
    drawn)."""
    s = _BY_ID.get(std)
    if not s or std == "none":
        return None
    sec = section_of(group, unit)
    if sec and sec in s["voids"]:
        return s["voids"][sec]
    return s["general"]


def keeps_void(std, group, unit, value, at_edge=False):
    """True when a cutout of `value` (in `unit`) is left in the area
    under the standard: smaller than the standard's limit for that work.
    A void at the edge of the area is always taken off under POMI
    (GP3.3); the others say nothing about edges, so the size decides."""
    rule = void_rule(std, group, unit)
    if rule is None:
        return False
    if at_edge and std == "pomi":
        return False
    m2 = to_m2(value, unit)
    if m2 is None:
        return False
    limit, strict = rule[0], rule[1]
    eps = 1e-9
    return m2 < limit - eps if strict else m2 <= limit + eps


def opening_kept(std, section, w_ft, h_ft):
    """For AI Takeoff's wall area: True when a door or window opening
    (feet) is too small to be taken off under the standard."""
    s = _BY_ID.get(std)
    if not s or std == "none":
        return False
    rule = s["voids"].get(section) or s["general"]
    if not rule:
        return False
    try:
        m2 = float(w_ft) * float(h_ft) / 10.7639
    except (TypeError, ValueError):
        return False
    return m2 < rule[0] if rule[1] else m2 <= rule[0]


def line_note(std, group, unit=""):
    """The standard's rule for one line, as it goes on the line ("" when
    the standard doesn't cover it)."""
    if std == "none" or std not in _BY_ID:
        return ""
    rule = void_rule(std, group, unit)
    if rule:
        return rule[2]
    return ""


def describe(std):
    """Lines saying what the preset does and where it stops."""
    s = _BY_ID.get(std) or _BY_ID["none"]
    out = [s["name"], s["about"]]
    rules = [w for _l, _s, w in s["voids"].values()]
    if s["general"]:
        rules.append(s["general"][2])
    if rules:
        out.append("Cutouts in your areas follow:")
        out += [f"  - {w}" for w in rules]
    if s["notes"]:
        out.append("Also in this standard:")
        out += [f"  - {w}" for w in s["notes"]]
    if s["partial"]:
        out.append("Partial - not built in:")
        out += [f"  - {w}" for w in s["partial"]]
    return out


def is_partial(std):
    return bool((_BY_ID.get(std) or {}).get("partial"))


def edge_void(parent_pts, cut_pts, tol=1.0):
    """True when the cutout reaches the edge of its area: a corner of the
    cutout lies outside the area or within `tol` points of its edge."""
    if not parent_pts or len(parent_pts) < 3 or not cut_pts:
        return False
    n = len(parent_pts)

    def inside(x, y):
        c = False
        for i in range(n):
            x1, y1 = parent_pts[i]
            x2, y2 = parent_pts[(i + 1) % n]
            if (y1 > y) != (y2 > y) and \
                    x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
                c = not c
        return c

    def near(x, y):
        for i in range(n):
            x1, y1 = parent_pts[i]
            x2, y2 = parent_pts[(i + 1) % n]
            dx, dy = x2 - x1, y2 - y1
            ll = dx * dx + dy * dy
            t = 0.0 if not ll else max(0.0, min(1.0, ((x - x1) * dx +
                                                      (y - y1) * dy) / ll))
            px, py = x1 + t * dx - x, y1 + t * dy - y
            if px * px + py * py <= tol * tol:
                return True
        return False

    return any(not inside(x, y) or near(x, y) for x, y in cut_pts)


def apply_to_cutouts(std, parent, cuts, parent_pts=None, cut_pts=None):
    """Split an area's cutouts into (taken_off, kept) under `std`. Sets
    parent["voids_kept"], ["voids_kept_value"] and ["standard_rule"] when
    any is kept."""
    if std == "none" or not cuts:
        return list(cuts), []
    took, kept = [], []
    for i, c in enumerate(cuts):
        pts = cut_pts[i] if cut_pts and i < len(cut_pts) else None
        edge = edge_void(parent_pts, pts) if std == "pomi" else False
        if keeps_void(std, parent.get("group"), parent.get("unit"),
                      c.get("value"), at_edge=edge):
            kept.append(c)
        else:
            took.append(c)
    if kept:
        parent["cutouts"] = max(0, int(parent.get("cutouts") or 0)
                                - len(kept))
        parent["voids_kept"] = len(kept)
        parent["voids_kept_value"] = sum(float(c.get("value") or 0)
                                         for c in kept)
        parent["standard_rule"] = line_note(std, parent.get("group"),
                                            parent.get("unit"))
    return took, kept
