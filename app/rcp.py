"""Ceilings off the reflected ceiling plan: each room's ceiling outline
by type, and the ceiling height written in it.

Engine code only (PyMuPDF and numpy, no Qt): the desktop app and the web
build call the same functions.

How it works
  A reflected ceiling plan (RCP) is the floor plan again, with the
  ceilings drawn in. The rooms are already traced on the floor plan
  (autotakeoff.all_rooms), so they are not traced again here: the room
  numbers printed on the RCP are matched to the floor plan's, and when
  they agree on one shift (the RCP is the floor plan moved on its sheet,
  at the same scale) every room's outline is moved onto the RCP.

  Inside each outline on the RCP:
    type    - a ceiling label (ACT, ACT-1, GWB, GYP BD, EXPOSED / OPEN TO
              STRUCTURE...), else the lay-in grid (actgrid) - "ACT 2x2" or
              "ACT 2x4" - else "type not shown";
    height  - a height written in the room ("9'-0\"", "CLG @ 9'-0\" AFF",
              "+10'-6\""); sill, head and scale notes are not heights.
  Two different labels or heights in one room are flagged: the ceiling
  changes inside the room (a soffit, a bulkhead) and is split by hand.

  ceilings(rcp_page, scale, rooms, plan_page) -> {"rooms": [...],
  "shift": (dx, dy) or None, "matched": n, "flags": [...]}
"""
import math
import re

from .dmoney import c2 as _c2

_PER = {"ft": 1.0, "in": 12.0, "m": 0.3048, "yd": 1 / 3.0}
RCP_TITLE = re.compile(r"\bREFLECTED\s+CEILING\b|\bR\.?C\.?P\b|"
                       r"\bCEILING\s+PLAN\b", re.I)

# a height: 9'-0", 9' - 0", 10'-6 1/2", 9', +9'-0"
_HT = re.compile(r"(?<![\d/])\+?(\d{1,2})\s*'\s*(?:-?\s*(\d{1,2})"
                 r"(?:\s+(\d)/(\d{1,2}))?\s*\"?)?")
_NOT_HT = re.compile(r"\b(?:SILL|HEAD|HDR|SCALE|MTD|MOUNT|SIM|DETAIL|"
                     r"SECTION|BOTT?OM|B\.?O\.?|T\.?O\.?S|SLAB|DECK|"
                     r"STRUCT|JOIST|BEAM|DUCT|DIFF|O\.?C\.?)\b|=", re.I)
_CLG = re.compile(r"\b(?:CLG|CEILING|CEIL|AFF|A\.F\.F)\b", re.I)
MIN_H, MAX_H = 7.0, 30.0

KINDS = [
    ("Open to structure", re.compile(
        r"\b(?:OPEN\s+TO\s+(?:STRUCT\w*|DECK|ABOVE)|EXPOSED|NO\s+CEILING|"
        r"OTS)\b", re.I)),
    ("Gypsum board", re.compile(
        r"\b(?:GWB|GYP(?:SUM)?\.?(?:\s*BD\.?|\s*BOARD)?|G\.?W\.?B\.?|"
        r"GB-?\d*|DRYWALL|GPDW)\b", re.I)),
    ("ACT", re.compile(r"\b(?:ACT|ACP|ACOUSTIC(?:AL)?\s+(?:CEILING|TILE|"
                       r"PANEL)|LAY-?IN|SAT)(?:-?\d{1,2}[A-Z]?)?\b",
                       re.I)),
    ("Wood", re.compile(r"\b(?:WOOD|WD)\s+(?:CEILING|SLATS?|PLANKS?)\b",
                        re.I)),
    ("Metal", re.compile(r"\bMETAL\s+(?:CEILING|PANELS?|PAN)\b", re.I)),
]
_CODE = re.compile(r"^(?:ACT|ACP|GWB|GB|GYP|CLG|C|PT|WD|MTL)-?\d{1,2}[A-Z]?$",
                   re.I)


def is_rcp(title):
    return bool(RCP_TITLE.search(title or ""))


def parse_height(text):
    """Feet from a ceiling-height note, or None."""
    t = re.sub(r"\s+", " ", text or "").strip()
    if not t or _NOT_HT.search(t):
        return None
    m = _HT.search(t)
    if not m:
        return None
    ft = float(m.group(1))
    if m.group(2):
        ft += float(m.group(2)) / 12
    if m.group(3) and m.group(4) and float(m.group(4)):
        ft += float(m.group(3)) / float(m.group(4)) / 12
    return round(ft, 4) if MIN_H <= ft <= MAX_H else None


def _lines(page):
    """[(text, (x, y) screen center)] - the page's text lines."""
    import fitz
    out = []
    rot = page.rotation_matrix
    try:
        d = page.get_text("dict")
    except Exception:                                    # noqa: BLE001
        return out
    for b in d.get("blocks", ()):
        for ln in b.get("lines", ()):
            t = " ".join(s.get("text", "") for s in ln.get("spans", ()))
            t = re.sub(r"\s+", " ", t).strip()
            if not t:
                continue
            x0, y0, x1, y1 = ln["bbox"]
            c = fitz.Point((x0 + x1) / 2, (y0 + y1) / 2) * rot
            out.append((t, (c.x, c.y)))
    return out


def _words(page):
    import fitz
    rot = page.rotation_matrix
    out = []
    for w in page.get_text("words"):
        c = fitz.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) * rot
        out.append((w[4].strip(), (c.x, c.y)))
    return out


def _inside(poly, x, y):
    c = False
    n = len(poly)
    for k in range(n):
        (ax, ay), (bx, by) = poly[k], poly[(k + 1) % n]
        if (ay > y) != (by > y) and \
                x < (bx - ax) * (y - ay) / ((by - ay) or 1e-12) + ax:
            c = not c
    return c


def _xy(p):
    try:
        return float(p.x), float(p.y)
    except AttributeError:
        return float(p[0]), float(p[1])


def _number_at(words, number, near=None, reach=None):
    hits = [pt for t, pt in words if t.strip(".,:;").upper() == number]
    if near is not None and reach is not None:
        hits = [pt for pt in hits
                if math.hypot(pt[0] - near[0], pt[1] - near[1]) <= reach]
        hits.sort(key=lambda pt: math.hypot(pt[0] - near[0],
                                            pt[1] - near[1]))
        return hits[:1]
    return hits


def shift(rcp_page, plan_page, rooms, per_ft):
    """(dx, dy, matched): the move that puts the floor plan's rooms on the
    RCP, from room numbers printed on both; None when fewer than two
    numbers agree (or under half of those found)."""
    rw = _words(rcp_page)
    pw = _words(plan_page)
    moves = []
    for r in rooms:
        n = (r.get("number") or "").upper()
        if not n or not r.get("tag_pt"):
            continue
        at_rcp = _number_at(rw, n)
        if len(at_rcp) != 1:
            continue
        at_plan = _number_at(pw, n, r["tag_pt"], 4 * per_ft)
        if not at_plan:
            continue
        (rx, ry), (px, py) = at_rcp[0], at_plan[0]
        moves.append((rx - px, ry - py))
    if len(moves) < 2:
        return None
    xs = sorted(m[0] for m in moves)
    ys = sorted(m[1] for m in moves)
    mx, my = xs[len(xs) // 2], ys[len(ys) // 2]
    tol = 1.5 * per_ft
    good = [m for m in moves if abs(m[0] - mx) <= tol and
            abs(m[1] - my) <= tol]
    if len(good) < 2 or len(good) < 0.5 * len(moves):
        return None
    return (sum(m[0] for m in good) / len(good),
            sum(m[1] for m in good) / len(good), len(good))


def _grid_share(grid, poly_draw, per_ft):
    """Share of a room (drawing coordinates) the lay-in grid covers."""
    if not grid:
        return 0.0
    mask, (ox, oy, k) = grid["mask"], grid["origin"]
    H, W = mask.shape
    xs = [p[0] for p in poly_draw]
    ys = [p[1] for p in poly_draw]
    step = max(per_ft, 1.0)
    n = hit = 0
    y = min(ys) + step / 2
    while y < max(ys):
        x = min(xs) + step / 2
        while x < max(xs):
            if _inside(poly_draw, x, y):
                n += 1
                cx, cy = int((x - ox) * k), int((y - oy) * k)
                if 0 <= cx < W and 0 <= cy < H and mask[cy, cx]:
                    hit += 1
            x += step
        y += step
    return hit / n if n else 0.0


def kind_of(texts):
    """(kind, label text) from the labels in a room, or (None, None)."""
    found = []
    for t in texts:
        for kind, rx in KINDS:
            if rx.search(t):
                found.append((kind, t))
                break
    kinds = []
    for k, t in found:
        if k not in [q[0] for q in kinds]:
            kinds.append((k, t))
    return kinds


def ceilings(rcp_page, scale, rooms, plan_page, plan_scale=None):
    """See the module notes. `rooms`: the floor plan's rooms
    (autotakeoff.all_rooms, screen coordinates); `scale` {"ppu",
    "unit"} the RCP's, `plan_scale` the floor plan's (the same when
    None)."""
    import fitz
    per_ft = scale["ppu"] * _PER.get(scale.get("unit", "ft"), 1.0)
    out = {"rooms": [], "shift": None, "matched": 0, "flags": []}
    if plan_scale:
        pf = plan_scale["ppu"] * _PER.get(plan_scale.get("unit", "ft"), 1.0)
        if abs(pf - per_ft) > 0.02 * per_ft:
            out["flags"].append("the reflected ceiling plan is at another "
                                "scale than the floor plan - its ceilings "
                                "are not matched to the rooms")
            return out
    sh = shift(rcp_page, plan_page, rooms, per_ft)
    if sh is None:
        out["flags"].append("the room numbers on the reflected ceiling plan "
                            "don't line up with the floor plan's - "
                            "ceilings not matched to rooms")
        return out
    dx, dy, n = sh
    out["shift"], out["matched"] = (dx, dy), n
    lines = _lines(rcp_page)
    try:
        from . import actgrid
        grid = actgrid.grid_area(rcp_page, per_ft)
        spacing = grid["spacing_ft"] if grid else None
    except Exception:                                    # noqa: BLE001
        grid, spacing = None, None
    derot = rcp_page.derotation_matrix
    for r in rooms:
        pts = [_xy(p) for p in r.get("pts") or ()]
        if len(pts) < 3:
            continue
        poly = [(x + dx, y + dy) for x, y in pts]
        texts = [t for t, (x, y) in lines if _inside(poly, x, y)]
        flags = []
        hts = []
        for t in texts:
            h = parse_height(t)
            if h is not None and (_CLG.search(t) or kind_of([t]) or
                                  re.fullmatch(r"\+?[\d'\s\-\"/]+", t)):
                if h not in [q[0] for q in hts]:
                    hts.append((h, t))
        kinds = kind_of(texts)
        draw = []
        for x, y in poly:
            q = fitz.Point(x, y) * derot
            draw.append((q.x, q.y))
        share = _grid_share(grid, draw, per_ft)
        kind, label = (kinds[0] if kinds else (None, None))
        if share >= 0.5 and spacing:
            grid_kind = f"ACT {min(spacing)}x{max(spacing)}"
            if kind in (None, "ACT"):
                kind = grid_kind
            else:
                flags.append(f"labelled {label!r} but the lay-in grid is "
                             "drawn in it - check")
        if len(kinds) > 1:
            flags.append("more than one ceiling in the room (" +
                         ", ".join(t for _k, t in kinds) +
                         ") - split it by hand")
        if len(hts) > 1:
            flags.append("more than one ceiling height (" +
                         ", ".join(t for _h, t in hts) + ") - the lowest "
                         "is used; check")
        height = min(h for h, _t in hts) if hts else None
        out["rooms"].append({
            "number": r.get("number") or "", "name": r.get("name") or "",
            "pts": poly, "sf": r.get("net_sf", r.get("sqft")),
            "kind": kind or "type not shown", "label": label,
            "height_ft": height,
            "height_text": hts[0][1] if hts else None,
            "grid_share": _c2(share), "flags": flags,
            "review": bool(flags) or kind is None or bool(r.get("review")),
            "room": r})
    return out


def marks(page_no, page, found, scale, review_suffix=""):
    """Viewer marks: each room's ceiling outline on the RCP, grouped
    "Ceiling - <type>"."""
    import fitz
    metric = scale.get("unit") == "m"
    out = []
    colors = {"ACT": (0.2, 0.55, 0.85), "Gypsum board": (0.85, 0.55, 0.1),
              "Open to structure": (0.5, 0.5, 0.5)}
    derot = page.derotation_matrix
    for c in found["rooms"]:
        if not c.get("sf"):
            continue
        g = f"Ceiling - {c['kind']}"
        col = next((v for kk, v in colors.items()
                    if c["kind"].startswith(kk)), (0.45, 0.3, 0.7))
        pts = [fitz.Point(x, y) * derot for x, y in c["pts"]]
        label = (c["name"] or c["number"] or "Room") + f": {c['kind']}"
        if c.get("height_ft"):
            label += f", {c['height_ft']:g} ft"
        val = c["sf"] * 0.09290304 if metric else c["sf"]
        out.append((page_no, "add_polygon", {
            "pts": [[p.x, p.y] for p in pts], "color": list(col),
            "fill": list(col), "opacity": 0.2, "label": label,
            "measure": {"type": "area", "value": _c2(val),
                        "unit": "sq m" if metric else "sq ft",
                        "group": g,
                        "method": "AI takeoff: ceilings (RCP)" + (
                            review_suffix if c.get("review") else "")}}))
    return out
