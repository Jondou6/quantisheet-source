"""More from the walls Auto Walls finds (autowalls.walls): which are
existing, their two painted faces, the "unless noted otherwise" wall type,
windows drawn with no tag, and each wall run with its openings and net
area.

Engine code only (PyMuPDF, no Qt): the desktop app and the web build call
the same functions.

Existing walls (existing / mark_existing)
  Renovation plans draw the walls that stay screened - grey, or at a low
  opacity - or put them on an EXIST / DEMO layer. A wall is existing when
  most of its length has such a line along one of its faces. With
  colour alone the call is only made when the sheet also has walls drawn
  darker (a plan drawn all in grey says nothing about existing work).
  existing_mode(): "separate" (their own item, the default), "exclude"
  (listed, never taken off) or "include" (taken off with the new walls).

Paint faces (faces)
  One line on each face of a wall instead of the centerline x 2: at an L
  corner the inside face stops short of the corner by half the other
  wall and the outside face runs on by as much; at a tee both faces stop
  at the face of the wall they meet. Door and window openings cut the
  faces. A face on the outside of the building (outline given) is the
  exterior face, kept apart from interior paint.

Unless noted otherwise (uno_type)
  "ALL PARTITIONS ARE TYPE F2 UNLESS NOTED OTHERWISE" in the general notes
  names the type of every wall with no tag; autowalls.wall_types(uno=...)
  gives untagged walls that type and says so.

Windows with no tag (windows)
  A window in plan is a short run of lines inside the wall's thickness
  (the glass, and the frame or sill), between two jamb lines across the
  wall. Each is counted by its width.

Wall runs and net area (wall_runs)
  Walls on one line (a run through its openings) are numbered W1, W2...;
  each run's doors and windows are matched to it, and its gross and net
  area (gross less the openings) written for a given height.
"""
import math
import re

from .dmoney import c2 as _c2

_PER = {"ft": 1.0, "in": 12.0, "m": 0.3048, "yd": 1 / 3.0}

EXIST_LAYER = re.compile(r"(?:^|[^A-Z])(?:EXIST(?:ING)?|EXST|EX[-_ ]|"
                         r"E[-_]WALL|DEMO(?:LITION)?|REMOVE)", re.I)
DEMO_LAYER = re.compile(r"DEMO|REMOV", re.I)
EXIST_SHARE = 0.5            # of a wall's length along an existing line
NEW_MIN_SHARE = 0.10         # colour only: darker walls must be this much
DOOR_H_FT = 7.0              # opening heights when no schedule gives them
WINDOW_H_FT = 4.0
MODES = ("separate", "exclude", "include")


def per_foot(ppu, unit):
    return ppu * _PER.get(unit, 1.0)


def existing_mode():
    """The user's choice for existing walls (Takeoff settings / the AI
    Takeoff window): "separate", "exclude" or "include"."""
    try:
        from . import settings
        m = settings.get("existing_walls", "separate")
    except Exception:                                    # noqa: BLE001
        m = "separate"
    return m if m in MODES else "separate"


# ------------------------------------------------------------ existing
def _grey(rgb):
    if not rgb:
        return False
    r, g, b = (float(v) for v in rgb[:3])
    return max(r, g, b) - min(r, g, b) < 0.1 and 0.3 <= (r + g + b) / 3 \
        <= 0.9


def _parse_rgb(spec):
    """'#808080' / (0.5, 0.5, 0.5) -> rgb tuple, or None."""
    if not spec or spec == "auto":
        return None
    if isinstance(spec, (list, tuple)) and len(spec) >= 3:
        return tuple(float(v) for v in spec[:3])
    m = re.match(r"^#?([0-9a-f]{6})$", str(spec).strip(), re.I)
    if not m:
        return None
    h = m.group(1)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def existing_lines(page, color=None):
    """[(x0, y0, x1, y1, why)] of the page's solid lines drawn the way
    existing work is: on an EXIST / DEMO layer ("layer"), screened grey
    or faded ("colour"), or in `color` when the user picked one."""
    want = _parse_rgb(color)
    out = []
    try:
        paths = page.get_drawings()
    except Exception:                                    # noqa: BLE001
        return out
    for p in paths:
        if p.get("type") == "f":
            continue
        lay = p.get("layer") or ""
        col = p.get("color")
        why = None
        if lay and EXIST_LAYER.search(lay):
            why = "demo" if DEMO_LAYER.search(lay) else "layer"
        elif want is not None:
            if col and max(abs(float(a) - b) for a, b in
                           zip(col[:3], want)) < 0.08:
                why = "colour"
        elif _grey(col) or (p.get("stroke_opacity") is not None and
                            float(p.get("stroke_opacity")) <= 0.6):
            why = "colour"
        if not why:
            continue
        for it in p.get("items", ()):
            if it[0] == "l":
                a, b = it[1], it[2]
                out.append((a.x, a.y, b.x, b.y, why))
            elif it[0] == "re":
                r = it[1]
                q = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
                for i in range(4):
                    out.append(q[i] + q[(i + 1) % 4] + (why,))
    return out


def _frame(p0, p1):
    (x0, y0), (x1, y1) = p0, p1
    a = math.atan2(y1 - y0, x1 - x0)
    ux, uy = math.cos(a), math.sin(a)
    t0, t1 = x0 * ux + y0 * uy, x1 * ux + y1 * uy
    return ux, uy, -x0 * uy + y0 * ux, min(t0, t1), max(t0, t1)


def _covered(spans, lo, hi):
    """Length of lo..hi covered by the union of spans."""
    tot, cur = 0.0, lo
    for a, b in sorted(spans):
        a, b = max(a, cur), min(b, hi)
        if b > a:
            tot += b - a
            cur = b
    return tot


def mark_existing(page, ws, per_ft, color=None, lines=None):
    """Set w["existing"] (False, "existing" or "demo") on each wall of
    `ws` (autowalls.walls) and return a note, or "" - see the module
    notes. `lines`: existing_lines() when already read."""
    for w in ws:
        w["existing"] = False
    if not ws:
        return ""
    ex = existing_lines(page, color) if lines is None else lines
    if not ex:
        return ""
    # the lines bucketed on a grid, so each wall looks only at those near
    G = max(36.0, 4 * per_ft)
    grid = {}
    for k, (x0, y0, x1, y1, _why) in enumerate(ex):
        for gx in range(int(min(x0, x1) // G), int(max(x0, x1) // G) + 1):
            for gy in range(int(min(y0, y1) // G),
                            int(max(y0, y1) // G) + 1):
                grid.setdefault((gx, gy), []).append(k)
    hit = []
    for w in ws:
        ux, uy, off, t0, t1 = _frame(w["p0"], w["p1"])
        L = t1 - t0
        if L <= 0:
            continue
        half = w["thickness"] / 24 * per_ft
        tol = max(1.0, 0.35 * half)
        pad = half + tol
        xs = (w["p0"][0], w["p1"][0])
        ys = (w["p0"][1], w["p1"][1])
        near = set()
        for gx in range(int((min(xs) - pad) // G),
                        int((max(xs) + pad) // G) + 1):
            for gy in range(int((min(ys) - pad) // G),
                            int((max(ys) + pad) // G) + 1):
                near.update(grid.get((gx, gy), ()))
        spans, kinds = [], set()
        for x0, y0, x1, y1, why in (ex[k] for k in sorted(near)):
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln < 1e-6 or abs(dx * uy - dy * ux) > ln * 0.035:
                continue                              # not parallel
            o = -x0 * uy + y0 * ux
            if abs(abs(o - off) - half) > tol:
                continue                              # not on a face
            s0, s1 = sorted((x0 * ux + y0 * uy, x1 * ux + y1 * uy))
            if s1 <= t0 or s0 >= t1:
                continue
            spans.append((s0, s1))
            kinds.add(why)
        if spans and _covered(spans, t0, t1) >= EXIST_SHARE * L:
            hit.append((w, kinds))
    if not hit:
        return ""
    total = sum(w["length"] for w in ws)
    old = sum(w["length"] for w, _k in hit)
    by_colour_only = all(k <= {"colour"} for _w, k in hit)
    if by_colour_only and color is None and \
            total - old < NEW_MIN_SHARE * total:
        return ("every wall on this sheet is drawn grey - existing walls "
                "can't be told from new ones by colour; pick their colour "
                "or check them by hand")
    for w, k in hit:
        w["existing"] = "demo" if "demo" in k else "existing"
    return ""


def existing_color():
    """The colour existing walls are drawn in, when the user picked one
    (setting "existing_wall_color", "#rrggbb"), else None (auto)."""
    try:
        from . import settings
        c = settings.get("existing_wall_color", "auto")
    except Exception:                                    # noqa: BLE001
        c = "auto"
    return None if not c or c == "auto" else c


def group_for(w, base, mode=None):
    """The takeoff item for a wall: `base` for a new wall (or every wall
    when existing walls are included), "Existing <base>" when they are
    kept separate, None when they are left out."""
    if not w.get("existing"):
        return base
    mode = mode or existing_mode()
    if mode == "include":
        return base
    if mode == "exclude":
        return None
    return existing_label(w, base)


def split_existing(ws):
    """(new walls, existing walls)."""
    new = [w for w in ws if not w.get("existing")]
    return new, [w for w in ws if w.get("existing")]


def existing_label(w, base):
    return ("Demolished " if w.get("existing") == "demo" else
            "Existing ") + base


# ------------------------------------------------------------ UNO type
_UNO = re.compile(
    r"\b(?:ALL\s+)?(?P<what>(?:INTERIOR\s+|NEW\s+|INT\.?\s+)*(?:PARTITIONS?|"
    r"WALLS?|PARTITION\s+WALLS?))\s+(?:SHALL\s+BE|ARE|TO\s+BE|IS|SHALL\s+"
    r"BE\s+WALL|=|:)?\s*(?:WALL\s+|PARTITION\s+)?TYPE\s*['\"]?"
    r"(?P<code>[A-Z]{0,3}-?\d{1,3}[A-Z]{0,2}|[A-Z]{1,2})['\"]?[\s,.(]*"
    r"(?:UNLESS\s+(?:OTHERWISE\s+)?NOTED(?:\s+OTHERWISE)?|U\.?\s*N\.?\s*O\.?"
    r"|EXCEPT\s+(?:AS|WHERE)\s+(?:NOTED|SHOWN|TAGGED)|TYP(?:ICAL)?\.?(?:\s+"
    r"U\.?N\.?O\.?)?)", re.I)


def uno_type(text, legend=None):
    """(code, the note, interior_only) from an "unless noted otherwise"
    wall-type note, or None. A code the legend doesn't list is still
    given, but the caller should flag it."""
    t = re.sub(r"\s+", " ", text or "")
    for m in _UNO.finditer(t):
        code = m.group("code").upper()
        if code in ("A", "THE", "OF") and not (legend and code in legend):
            continue
        what = m.group("what").upper()
        interior = bool(re.search(r"PARTITION|INTERIOR|INT\b", what))
        start = max(t.rfind(".", 0, m.start()), t.rfind(":", 0, m.start()),
                    t.rfind(";", 0, m.start())) + 1
        return code, t[start:m.end()].strip()[:160], interior
    return None


UNO_MAX_IN = 7.25            # interior-only notes: thicker walls are not
#                              partitions (exterior, CMU)


# ------------------------------------------------------------ faces
def _ends(ws, per_ft):
    """{(wall index, 0 or 1): (other wall, corner, dx, dy, tc)} for wall
    ends that meet another wall: tc is where the other wall's centerline
    crosses this wall's line (points from p0); dx, dy the direction from
    the joint along the other wall's body (corners only)."""
    geo = []
    for w in ws:
        (x0, y0), (x1, y1) = w["p0"], w["p1"]
        L = math.hypot(x1 - x0, y1 - y0) or 1e-9
        geo.append(((x1 - x0) / L, (y1 - y0) / L, L))
    out = {}
    for i, w in enumerate(ws):
        ux, uy, _L = geo[i]
        px, py = w["p0"]
        for e, (ex, ey) in enumerate((w["p0"], w["p1"])):
            best = None
            for j, o in enumerate(ws):
                if j == i:
                    continue
                vx, vy, Lo = geo[j]
                den = ux * vy - uy * vx
                if abs(den) < 0.5:
                    continue                     # parallel: no corner
                reach = (w["thickness"] + o["thickness"]) / 24 * per_ft
                ax, ay = o["p0"]
                t = (ex - ax) * vx + (ey - ay) * vy
                if t < -reach or t > Lo + reach:
                    continue
                d = abs(-(ex - ax) * vy + (ey - ay) * vx)
                if d > reach:
                    continue
                if best is None or d < best[0]:
                    # this wall's line meets the other centerline at tc
                    tc = ((ax - px) * vy - (ay - py) * vx) / den
                    corner = t < reach or t > Lo - reach
                    if corner:
                        s = 1 if t < Lo / 2 else -1
                        dx, dy = s * vx, s * vy
                    else:
                        dx = dy = None
                    best = (d, j, corner, dx, dy, tc)
            if best:
                out[(i, e)] = best[1:]
    return out


def faces(ws, per_ft, openings=None, outline=None):
    """[{wall, side (+1/-1), p0, p1, length (points), exterior}] - the two
    face lines of each wall (see the module notes). `openings`: {wall
    index: [(t0, t1)]} spans along the wall (points from p0) to leave
    out. `outline`: the building's outer face loop [(x, y)] - a face
    outside it is the exterior face."""
    ends = _ends(ws, per_ft)
    # a wall that tees into another interrupts that wall's face on its
    # side by its own thickness
    tee = {}
    for (i, e), (j, corner, _dx, _dy, _tc) in ends.items():
        if corner:
            continue
        o = ws[j]
        (ax, ay), (bx, by) = o["p0"], o["p1"]
        Lo = math.hypot(bx - ax, by - ay) or 1e-9
        vx, vy = (bx - ax) / Lo, (by - ay) / Lo
        ex, ey = ws[i]["p0"] if e == 0 else ws[i]["p1"]
        fx, fy = ws[i]["p1"] if e == 0 else ws[i]["p0"]
        t = (ex - ax) * vx + (ey - ay) * vy
        side = 1 if (-(fx - ax) * vy + (fy - ay) * vx) > 0 else -1
        h = ws[i]["thickness"] / 24 * per_ft
        tee.setdefault((j, side), []).append((t - h, t + h))
    out = []
    for i, w in enumerate(ws):
        (x0, y0), (x1, y1) = w["p0"], w["p1"]
        L = math.hypot(x1 - x0, y1 - y0)
        if L <= 0:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -uy, ux
        half = w["thickness"] / 24 * per_ft
        for side in (1, -1):
            lo, hi = 0.0, L
            for e in (0, 1):
                got = ends.get((i, e))
                if not got:
                    continue
                j, corner, dx, dy, tc = got
                oh = ws[j]["thickness"] / 24 * per_ft
                # the face stops at the other wall's near face (a tee, or
                # the inside of a corner) or runs on to its far face (the
                # outside of a corner)
                inside = not corner or \
                    (side * nx * dx + side * ny * dy) > 0
                if e == 0:
                    lo = tc + oh if inside else tc - oh
                else:
                    hi = tc - oh if inside else tc + oh
            spans = [(lo, hi)]
            cuts = list((openings or {}).get(i, ())) + tee.get((i, side), [])
            for a, b in sorted(cuts):
                nxt = []
                for s0, s1 in spans:
                    if b <= s0 or a >= s1:
                        nxt.append((s0, s1))
                        continue
                    if a > s0:
                        nxt.append((s0, a))
                    if b < s1:
                        nxt.append((b, s1))
                spans = nxt
            for s0, s1 in spans:
                if s1 - s0 < 0.25 * per_ft:
                    continue
                ox, oy = side * nx * half, side * ny * half
                p0 = (x0 + ux * s0 + ox, y0 + uy * s0 + oy)
                p1 = (x0 + ux * s1 + ox, y0 + uy * s1 + oy)
                ext = False
                if outline:
                    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
                    ext = not _inside(outline, mx + nx * side * 2,
                                      my + ny * side * 2)
                out.append({"wall": i, "side": side, "p0": p0, "p1": p1,
                            "length": s1 - s0, "exterior": ext})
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


def face_marks(page_no, ws, fs, scale, height_ft, name_of=None):
    """Viewer marks for paint face lines: each face its own line, valued
    in wall area (face length x height). `name_of(wall)` names the item
    (default "Paint - <wall type>"); exterior faces are "... exterior
    face"."""
    from . import autowalls
    unit = scale.get("unit", "ft")
    ppu = scale["ppu"]
    k = 1.0 / _PER.get(unit, 1.0)               # unit -> ft
    out = []
    for f in fs:
        w = ws[f["wall"]]
        base = name_of(w) if name_of else \
            f"Paint - {autowalls.wall_type(w['thickness'])}"
        g = base + (" exterior face" if f["exterior"] else "")
        L = f["length"] / ppu                    # in `unit`
        sf = L * k * float(height_ft)
        out.append((page_no, "add_line", {
            "pts": [list(f["p0"]), list(f["p1"])],
            "color": [0.55, 0.2, 0.75], "width": 2, "opacity": 0.55,
            "measure": {"type": "area", "value": _c2(sf),
                        "unit": "sq ft", "group": g,
                        "method": "paint face line",
                        "basis": f"{_c2(L * k):,.2f} LF face x {height_ft:g} ft "
                                 "high"}}))
    return out


# ------------------------------------------------------------ windows
WIN_MIN_FT, WIN_MAX_FT = 1.5, 16.0


def _solid_segments(page):
    out = []
    try:
        paths = page.get_drawings()
    except Exception:                                    # noqa: BLE001
        return out
    from .tradetakeoff import _dash
    for p in paths:
        if p.get("type") == "f" or _dash(p.get("dashes")):
            continue
        for it in p.get("items", ()):
            if it[0] == "l":
                a, b = it[1], it[2]
                out.append((a.x, a.y, b.x, b.y))
            elif it[0] == "re":
                r = it[1]
                q = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
                for i in range(4):
                    out.append(q[i] + q[(i + 1) % 4])
    return out


def _run_geo(ws, per_ft):
    from . import autowalls
    rid = autowalls._runs(ws, per_ft) if ws else []
    runs = {}
    for i, r in enumerate(rid):
        runs.setdefault(r, []).append(i)
    geo = {}
    for r, idx in runs.items():
        w = max((ws[i] for i in idx), key=lambda q: q["length"])
        ux, uy, off, _t0, _t1 = _frame(w["p0"], w["p1"])
        spans = []
        for i in idx:
            a, b = ws[i]["p0"], ws[i]["p1"]
            s = sorted((a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy))
            spans.append(tuple(s))
        th = sorted(ws[i]["thickness"] for i in idx)[len(idx) // 2]
        geo[r] = {"walls": idx, "ux": ux, "uy": uy, "off": off,
                  "spans": sorted(spans), "half": th / 24 * per_ft,
                  "thickness": th}
    return rid, geo


def windows(page, ppu, unit="ft", ws=None, ds=None, segs=None):
    """[{pt (x, y), width (ft), run, t0, t1}] - windows drawn in the
    walls, tagged or not (see the module notes). `ws` / `ds`: walls() and
    doors() when already read."""
    from . import autowalls
    per_ft = per_foot(ppu, unit)
    if ws is None:
        ws = autowalls.walls(page, ppu, unit)
    if ds is None:
        ds = autowalls.doors(page, ppu, unit, include_narrow=True)
    if segs is None:
        segs = _solid_segments(page)
    _rid, geo = _run_geo(ws, per_ft)
    found = []
    for r, g in geo.items():
        ux, uy, off, half = g["ux"], g["uy"], g["off"], g["half"]
        if half <= 0:
            continue
        T0 = g["spans"][0][0] - WIN_MAX_FT * per_ft
        T1 = max(s[1] for s in g["spans"]) + WIN_MAX_FT * per_ft
        inner, jambs = [], []
        for x0, y0, x1, y1 in segs:
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln < 1e-6:
                continue
            cross = abs(dx * uy - dy * ux) / ln
            s0, s1 = sorted((x0 * ux + y0 * uy, x1 * ux + y1 * uy))
            o0, o1 = -x0 * uy + y0 * ux - off, -x1 * uy + y1 * ux - off
            if cross < 0.035:                      # parallel
                o = (o0 + o1) / 2
                if abs(o) > 0.7 * half or s1 < T0 or s0 > T1:
                    continue
                if not (WIN_MIN_FT * per_ft * 0.95 <= s1 - s0 <=
                        WIN_MAX_FT * per_ft):
                    continue
                inner.append((s0, s1, o))
            elif cross > 0.999:                    # across the wall
                lo, hi = sorted((o0, o1))
                if ln > 1.6 * 2 * half or lo > -0.6 * half or \
                        hi < 0.6 * half:
                    continue
                if (s0 + s1) / 2 < T0 or (s0 + s1) / 2 > T1:
                    continue
                jambs.append((s0 + s1) / 2)
        if not inner or len(jambs) < 2:
            continue
        jambs.sort()
        tol = max(1.0, 0.25 * per_ft)
        used = []
        for s0, s1, _o in sorted(inner, key=lambda q: q[1] - q[0]):
            j0 = [j for j in jambs if abs(j - s0) <= tol]
            j1 = [j for j in jambs if abs(j - s1) <= tol]
            if not j0 or not j1:
                continue
            # a glass line runs where the wall isn't (an opening) - a
            # middle layer of a composite wall runs inside a wall piece
            inside_wall = _covered(g["spans"], s0 + tol, s1 - tol)
            if inside_wall > 0.5 * (s1 - s0):
                # a piece paired from the sill lines can cover a window:
                # accept only when the pieces stop at its jambs
                if not any(abs(a - s0) <= tol and abs(b - s1) <= tol
                           for a, b in g["spans"]):
                    continue
            if any(min(b, s1) - max(a, s0) > 0.6 * (s1 - s0)
                   for a, b in used):
                continue
            used.append((s0, s1))
            mid = (s0 + s1) / 2
            pt = (mid * ux - off * uy, mid * uy + off * ux)
            if any(math.hypot(d["hinge"][0] - pt[0], d["hinge"][1] - pt[1])
                   <= (s1 - s0) / 2 + 2 * half for d in ds):
                continue                            # a door's opening
            found.append({"pt": pt, "width": (s1 - s0) / per_ft, "run": r,
                          "t0": s0, "t1": s1})
    return found


def window_type(width_ft):
    """3.0 ft -> "Window 3'-0\" (untagged)" (to the nearest 2 inches)."""
    inches = int(round(width_ft * 12 / 2) * 2)
    return f"Window {inches // 12}'-{inches % 12}\" (untagged)"


def window_marks(page_no, wins):
    out = []
    for i, w in enumerate(wins):
        out.append((page_no, "add_count", {
            "pt": list(w["pt"]), "n": i + 1, "color": [0.1, 0.55, 0.75],
            "measure": {"type": "count", "value": 1, "unit": "ea",
                        "group": window_type(w["width"]),
                        "method": "windows in the walls (no tag)"}}))
    return out


def near_tags(wins, tag_pts, reach_pt):
    """Windows with a tag (from a window schedule's keys on the plan)
    within reach: those are counted from the schedule already."""
    out = []
    for w in wins:
        if any(math.hypot(w["pt"][0] - x, w["pt"][1] - y) <= reach_pt
               for x, y in tag_pts):
            out.append(w)
    return out


# ------------------------------------------------------------ wall runs
def _door_span(d, g, per_ft):
    """(t0, t1) of a door's opening along a run, or None when the door
    isn't on it."""
    hx, hy = d["hinge"]
    ux, uy, off, half = g["ux"], g["uy"], g["off"], g["half"]
    if abs(-hx * uy + hy * ux - off) > half + 0.25 * per_ft:
        return None
    t = hx * ux + hy * uy
    w = d["width"] * per_ft
    lo = g["spans"][0][0] - w - 0.5 * per_ft
    hi = max(s[1] for s in g["spans"]) + w + 0.5 * per_ft
    if not lo <= t <= hi:
        return None
    # the leaf closes across the opening: the side the wall isn't on
    a, b = (t, t + w), (t - w, t)
    return a if _covered(g["spans"], *a) <= _covered(g["spans"], *b) else b


def wall_runs(ws, ppu, unit="ft", ds=(), wins=(), height_ft=None,
              door_h=DOOR_H_FT, window_h=WINDOW_H_FT, ds_heights=None):
    """[{no ("W1"), walls [index], lf (wall pieces: stops at the door
    jambs), gross_lf (with its openings), openings [{kind, width (ft),
    height, sf}], gross_sf, net_sf, thickness, p0, p1}] - longest first.
    SF are None without a height."""
    per_ft = per_foot(ppu, unit)
    k = 1.0 / _PER.get(unit, 1.0)
    _rid, geo = _run_geo(ws, per_ft)
    runs = []
    for r, g in geo.items():
        lf = sum(ws[i]["length"] for i in g["walls"]) * k
        ops = []
        gap_lf = 0.0
        for d in ds or ():
            sp = _door_span(d, g, per_ft)
            if sp is None:
                continue
            dw = d["width"]
            in_gap = _covered(g["spans"], *sp) < 0.5 * (sp[1] - sp[0])
            gap_lf += dw if in_gap else 0.0
            h = (ds_heights or {}).get(id(d)) or door_h
            ops.append({"kind": "door", "width": _c2(dw), "height": h,
                        "sf": dw * h, "t0": sp[0]})
        for w in wins or ():
            if w.get("run") != r:
                continue
            in_gap = _covered(g["spans"], w["t0"], w["t1"]) < \
                0.5 * (w["t1"] - w["t0"])
            gap_lf += w["width"] if in_gap else 0.0
            ops.append({"kind": "window", "width": _c2(w["width"]),
                        "height": window_h, "sf": w["width"] * window_h,
                        "t0": w["t0"]})
        ops.sort(key=lambda o: o["t0"])
        for o in ops:
            o.pop("t0")
        gross_lf = lf + gap_lf
        gsf = nsf = None
        if height_ft:
            gsf = gross_lf * float(height_ft)
            nsf = max(0.0, gsf - sum(o["sf"] for o in ops))
        a = g["spans"][0][0]
        b = max(s[1] for s in g["spans"])
        ux, uy, off = g["ux"], g["uy"], g["off"]
        runs.append({"walls": g["walls"], "lf": _c2(lf),
                     "gross_lf": _c2(gross_lf), "openings": ops,
                     "gross_sf": None if gsf is None else _c2(gsf),
                     "net_sf": None if nsf is None else _c2(nsf),
                     "thickness": g["thickness"],
                     "p0": (a * ux - off * uy, a * uy + off * ux),
                     "p1": (b * ux - off * uy, b * uy + off * ux)})
    runs.sort(key=lambda q: -q["gross_lf"])
    for n, q in enumerate(runs, 1):
        q["no"] = f"W{n}"
        for i in q["walls"]:
            ws[i]["run_no"] = q["no"]
    return runs


def runs_text(runs, unit_sf="SF"):
    """Plain lines for a report: one per wall run."""
    out = []
    for q in runs:
        ops = q["openings"]
        o = ", ".join(f"{x['kind']} {x['width']:g}' x {x['height']:g}'"
                      for x in ops) or "no openings"
        s = f"{q['no']}: {q['lf']:,.1f} LF to the jambs ({o})"
        if q["net_sf"] is not None:
            s += (f"; {q['gross_sf']:,.0f} {unit_sf} gross, "
                  f"{q['net_sf']:,.0f} {unit_sf} net")
        out.append(s)
    return out
