"""Find Similar: draw one room or one wall and find the ones like it on
the same sheet, for the same item (and so the same price).

Engine code only (PyMuPDF, no Qt): the desktop app and the web build call
the same functions. Points are in page (unrotated) coordinates, like the
markups the viewer draws.

Rooms (similar_rooms)
  The sheet's rooms are traced (autotakeoff.all_rooms). One is like the
  drawn room when it has the same name without its number ("BEDROOM 2"
  like "BEDROOM 1"), or - with no name to go by - an area within
  AREA_TOL and the same proportions (its outline's box within ASPECT_TOL).
  The drawn room itself and rooms already measured are left out.

Walls (similar_walls)
  The sheet's walls are read (autowalls.walls). The drawn line picks the
  wall under it; walls like it are those of the same wall type (when the
  sheet's tags give one) or else the same thickness class. Walls already
  drawn over are left out.

Each candidate is {"kind": "add_polygon" / "add_line", "pts", "value",
"unit", "conf", "why"} for the review queue.
"""
import math
import re

from .dmoney import c2 as _c2

AREA_TOL = 0.12
ASPECT_TOL = 0.15
_PER = {"ft": 1.0, "in": 12.0, "m": 0.3048, "yd": 1 / 3.0}


class NothingSimilar(Exception):
    pass


def _xy(p):
    try:
        return float(p.x), float(p.y)
    except AttributeError:
        return float(p[0]), float(p[1])


def _area(pts):
    a = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        a += x0 * y1 - x1 * y0
    return abs(a) / 2


def _box(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _aspect(pts):
    x0, y0, x1, y1 = _box(pts)
    w, h = x1 - x0, y1 - y0
    return min(w, h) / max(w, h) if max(w, h) > 0 else 0.0


def _inside(poly, x, y):
    c = False
    n = len(poly)
    for k in range(n):
        (ax, ay), (bx, by) = poly[k], poly[(k + 1) % n]
        if (ay > y) != (by > y) and \
                x < (bx - ax) * (y - ay) / ((by - ay) or 1e-12) + ax:
            c = not c
    return c


def _centroid(pts):
    return (sum(p[0] for p in pts) / len(pts),
            sum(p[1] for p in pts) / len(pts))


def name_key(name):
    """'BEDROOM 2' / 'BEDROOM 204' -> 'BEDROOM'; '' when no words."""
    toks = re.sub(r"[^A-Z& ]+", " ", (name or "").upper()).split()
    return " ".join(t for t in toks if len(t) > 1 or t == "&")


def similar_rooms(page, scale, drawn, measured=()):
    """Rooms on `page` like the room drawn (`drawn`: its outline, page
    coordinates). `measured`: outlines already on the sheet (left out).
    Raises NothingSimilar with a reason."""
    from . import annotate, autotakeoff
    drawn = [_xy(p) for p in drawn]
    if len(drawn) < 3:
        raise NothingSimilar("Select a room outline (an area) first.")
    found, _missed = autotakeoff.all_rooms(page, scale,
                                           skip_measured=False)
    if not found:
        raise NothingSimilar("No rooms could be traced on this sheet "
                             "(rooms are found from their room tags).")
    rooms = []
    for r in found:
        pts = [_xy(annotate.to_page(page, p)) for p in r["pts"]]
        rooms.append((r, pts))
    cx, cy = _centroid(drawn)
    mine = [q for q in rooms if _inside(q[1], cx, cy)]
    ref_name = name_key(mine[0][0].get("name")) if mine else ""
    a0, asp0 = _area(drawn), _aspect(drawn)
    taken = [m for m in (measured or ()) if len(m) >= 3]
    out = []
    for r, pts in rooms:
        rx, ry = _centroid(pts)
        if _inside(drawn, rx, ry) or (mine and r is mine[0][0]):
            continue
        if any(_inside([_xy(p) for p in m], rx, ry) for m in taken):
            continue
        a, asp = _area(pts), _aspect(pts)
        same_name = bool(ref_name) and name_key(r.get("name")) == ref_name
        same_shape = a0 > 0 and abs(a - a0) <= AREA_TOL * a0 and \
            abs(asp - asp0) <= ASPECT_TOL
        if not (same_name or same_shape):
            continue
        why = []
        if same_name:
            why.append(f"same name ({ref_name})")
        if same_shape:
            why.append(f"same size ({a / max(a0, 1e-9) * 100:.0f}% of the "
                       "drawn room) and shape")
        conf = 0.9 if same_name and same_shape else \
            0.8 if same_name else 0.6
        if r.get("review"):
            conf -= 0.2
        out.append({"kind": "add_polygon", "pts": pts,
                    "value": r["value"], "unit": r["unit"],
                    "conf": _c2(conf), "name": r.get("name") or "",
                    "why": "; ".join(why)})
    if not out:
        raise NothingSimilar("No other room on this sheet has the same "
                             "name or the same size and shape.")
    return out


def _seg_frame(p0, p1):
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0) or 1e-9
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    return ux, uy, -x0 * uy + y0 * ux, x0 * ux + y0 * uy, \
        x1 * ux + y1 * uy


def _under(w, p0, p1, per_ft):
    """True when the line p0-p1 runs along wall w (within its thickness,
    overlapping most of the shorter)."""
    ux, uy, off, a, b = _seg_frame(w["p0"], w["p1"])
    vx, vy, _o, _a, _b = _seg_frame(p0, p1)
    if abs(ux * vy - uy * vx) > 0.05:
        return False
    tol = w["thickness"] / 24 * per_ft + 0.5 * per_ft
    for x, y in (p0, p1):
        if abs(-x * uy + y * ux - off) > tol:
            return False
    s0, s1 = sorted((p0[0] * ux + p0[1] * uy, p1[0] * ux + p1[1] * uy))
    a, b = sorted((a, b))
    ov = min(b, s1) - max(a, s0)
    return ov >= 0.5 * min(b - a, s1 - s0)


def similar_walls(page, scale, drawn, measured=()):
    """Walls on `page` like the wall drawn (`drawn`: its line, two or
    more points, page coordinates). `measured`: lines already drawn
    (left out). Raises NothingSimilar with a reason."""
    import fitz
    from . import annotate, autowalls
    pts = [_xy(p) for p in drawn]
    if len(pts) < 2:
        raise NothingSimilar("Select a wall line (a length) first.")
    unit = scale.get("unit", "ft")
    ppu = scale["ppu"]
    per_ft = ppu * _PER.get(unit, 1.0)
    try:
        ws = autowalls.walls(page, ppu, unit)
    except autowalls.AutoWallsError as e:
        raise NothingSimilar(str(e))

    def scr(p):                       # page -> screen (walls are screen)
        q = annotate.from_page(page, fitz.Point(*p))
        return q.x, q.y
    sp = [scr(p) for p in pts]
    mine = [w for w in ws if any(_under(w, sp[i], sp[i + 1], per_ft)
                                 for i in range(len(sp) - 1))]
    if not mine:
        raise NothingSimilar("The selected line isn't on a wall Auto Walls "
                             "can read - draw it along a wall's centerline.")
    try:
        autowalls.wall_types(page, ppu, unit, ws=ws)    # sets w["type"]
    except Exception:                                    # noqa: BLE001
        pass
    ref = max(mine, key=lambda w: w["length"])
    code = ref.get("type")
    label = ref.get("class_label") or autowalls.wall_type(ref["thickness"])
    taken = []
    for m in measured or ():
        q = [scr(_xy(p)) for p in m]
        taken += [(q[i], q[i + 1]) for i in range(len(q) - 1)]
    out = []
    for w in ws:
        if any(w is m for m in mine):
            continue
        if code:
            if w.get("type") != code:
                continue
            why = f"wall type {code}"
            conf = 0.9 if w.get("type_source") == "tag" else 0.75
        else:
            if (w.get("class_label") or
                    autowalls.wall_type(w["thickness"])) != label:
                continue
            why = f"same thickness ({label})"
            conf = 0.7
        if w.get("existing") != ref.get("existing"):
            continue
        if any(_under(w, a, b, per_ft) for a, b in taken):
            continue
        a = annotate.to_page(page, fitz.Point(*w["p0"]))
        b = annotate.to_page(page, fitz.Point(*w["p1"]))
        out.append({"kind": "add_line", "pts": [[a.x, a.y], [b.x, b.y]],
                    "value": w["length"], "unit": unit,
                    "conf": _c2(conf - (0.3 if w["length"] < 2 else 0)),
                    "why": why})
    if not out:
        raise NothingSimilar(f"No other wall on this sheet is "
                             f"{'type ' + code if code else label}.")
    return out


# ------------------------------------------------------------ review queue
def _vertices(page, ref):
    from . import annotate
    found = annotate.find_annots(page, ref)
    if not found:
        return None, None
    a = found[0]
    pts = a.vertices or []
    col = (a.colors or {}).get("stroke")
    return [(float(p[0]), float(p[1])) for p in pts], col


def review_candidates(doc, pno, scale, item):
    """Review candidates like the measurement `item` (a takeoff_items()
    entry on page `pno`), in the shape autotakeoff_review's queue takes:
    type "similar", the item's own name and unit, its colour. Raises
    NothingSimilar."""
    from . import annotate
    page = doc[pno]
    pts, col = _vertices(page, item["ref"])
    if not pts:
        raise NothingSimilar("The selected markup has no outline to go "
                             "by.")
    same = [it for it in annotate.takeoff_items(doc)
            if it["page"] == pno and it["type"] == item["type"]]
    measured = []
    for it in same:
        q, _c = _vertices(page, it["ref"])
        if q:
            measured.append(q)
    if item["type"] == "area" and len(pts) < 3:
        raise NothingSimilar("That's a line (wall paint), not a room "
                             "outline: pick a room or a wall.")
    if item["type"] == "area":
        found = similar_rooms(page, scale, pts, measured)
    elif item["type"] == "length":
        found = similar_walls(page, scale, pts, measured)
    else:
        raise NothingSimilar("Select a room (an area) or a wall (a "
                             "length). For symbols use Count Symbol.")
    out = []
    for f in found:
        xs = [p[0] for p in f["pts"]]
        ys = [p[1] for p in f["pts"]]
        payload = {"pts": [list(p) for p in f["pts"]], "opacity": 0.5}
        if col:
            payload["color"] = list(col)
        if f["kind"] == "add_polygon":
            payload["fill"] = list(col or (0.1, 0.45, 0.85))
            payload["opacity"] = 0.25
        else:
            payload["width"] = 3
        out.append({"id": len(out), "type": "similar",
                    "mtype": item["type"], "group": item["group"],
                    "value": f["value"], "unit": item["unit"] or f["unit"],
                    "conf": f["conf"], "page": pno, "kind": f["kind"],
                    "payload": payload, "state": "pending",
                    "rect": [min(xs) - 6, min(ys) - 6, max(xs) + 6,
                             max(ys) + 6], "missing": False,
                    "why": f.get("why", "")})
    return out
