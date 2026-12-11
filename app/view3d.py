"""A 3D check view of the 2D takeoff (Dec 10, 2026: the competitor
review's "a 3D view of the 2D takeoff to catch mistakes").

The measurements on one sheet are stood up in 3D: an area is a slab (a
volume is a slab as deep as it was measured), a length is a wall as high
as its wall height (or the height you give for the ones without one), a
count is a post, and a cutout is a hole's outline on its slab. Turning
the model shows at a glance what was measured twice, what was missed and
which run has no height. checks() lists the likely mistakes in words.

It is a picture for checking, not a model: nothing here changes a
quantity. No Qt, no fitz objects in what it returns: the desktop dialog
(view3d_ui.py) and the web version (webapi, web-3d.js) draw the same
faces.
"""
import math

from . import annotate

POST = 1.0                    # a count's post: POST x POST x POST_H units
POST_H = 3.0
RIBBON = 0.35                 # a length shown without a height
SLAB = 0.5                    # an area's thickness
GREY = (0.55, 0.55, 0.6)
FT = {"ft": 1.0, "in": 1 / 12.0, "yd": 3.0, "m": 3.28084, "cm": 0.0328084,
      "mm": 0.00328084}


def _color(a):
    try:
        c = (a.colors or {}).get("stroke") or (a.colors or {}).get("fill")
        if c and len(c) == 3:
            return [round(float(v), 3) for v in c]
    except Exception:                                     # noqa: BLE001
        pass
    return list(GREY)


def measures(doc, pno):
    """The sheet's measurements in a plain form:
    [{type, pts [[x, y]] page points, group, color, value, unit, ppu,
      ppu_y, y_axis, height, pending}], and how many have no scale."""
    from . import measure_extra
    page = doc[pno]
    scales, vports = annotate.read_scales(doc), annotate.read_viewports(doc)
    out, no_scale = [], 0
    for a in annotate.iter_annots(page):
        if not annotate.maybe_takeoff(doc, a):
            continue
        subj = (a.info or {}).get("subject", "")
        if not subj.startswith(annotate.TAKEOFF + ":"):
            continue
        parts = subj.split(":", 5) + [""] * 6
        mtype, value, unit, group = parts[1:5]
        try:
            value = float(value)
        except ValueError:
            continue
        pts = [[float(v[0]), float(v[1])] for v in (a.vertices or [])]
        if mtype == "count" and not pts:
            r = a.rect
            pts = [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]]
        if not pts or mtype not in ("area", "volume", "length", "count",
                                    annotate.CUTOUT):
            continue
        try:
            is_open = a.type[1] == "PolyLine"
        except Exception:                                 # noqa: BLE001
            is_open = False
        ex = measure_extra.read(doc, a)
        if mtype in ("area", "volume") and is_open:
            mtype = "length"            # a wall: a run with a height
        sc = annotate.scale_at(doc, pno, [tuple(p) for p in pts], scales,
                               vports) or {}
        if not sc.get("ppu") and mtype != "count":
            no_scale += 1
        out.append({"type": "cutout" if mtype == annotate.CUTOUT else mtype,
                    "pts": pts, "group": group or "", "color": _color(a),
                    "value": value, "unit": unit,
                    "ppu": sc.get("ppu") or 0, "ppu_y": sc.get("ppu_y") or 0,
                    "y_axis": sc.get("y_axis") or "y",
                    "scale_unit": sc.get("unit") or "ft",
                    "height": ex.get("height") or 0,
                    "pending": bool(annotate.is_pending(doc, a))})
    return out, no_scale


def _real(m, fallback):
    """The measurement's corners in real units (x right, y down)."""
    px = m.get("ppu") or fallback
    py = m.get("ppu_y") or px
    if m.get("y_axis") == "x":
        px, py = py, px
    return [(p[0] / px, p[1] / py) for p in m["pts"]]


def _area(pts):
    n = len(pts)
    return abs(sum(pts[i][0] * pts[(i + 1) % n][1] -
                   pts[(i + 1) % n][0] * pts[i][1] for i in range(n))) / 2


def _inside(p, poly):
    x, y = p
    hit = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and \
                x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            hit = not hit
    return hit


def _overlap(a, b, n=28):
    """About how much of the smaller outline lies inside the other
    (0..1), on a grid."""
    small, big = (a, b) if _area(a) <= _area(b) else (b, a)
    xs = [p[0] for p in small]
    ys = [p[1] for p in small]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return 0.0
    inside = both = 0
    for i in range(n):
        for j in range(n):
            p = (x0 + (i + 0.5) * (x1 - x0) / n,
                 y0 + (j + 0.5) * (y1 - y0) / n)
            if _inside(p, small):
                inside += 1
                if _inside(p, big):
                    both += 1
    return both / inside if inside else 0.0


def build(ms, wall=9.0, walls=True):
    """Solids from measures(): {"solids": [...], "legend": [...],
    "size": the model's largest side, "unit": its unit}.
    A solid: {kind slab|wall|post|hole, pts [(x, y)] real units, z0, z1,
    color, group, pending, m: index into ms}. `wall`: the height for
    lengths that have none (0 or walls=False: shown as a low ribbon)."""
    ppus = [m["ppu"] for m in ms if m.get("ppu")]
    fallback = sorted(ppus)[len(ppus) // 2] if ppus else 72.0
    unit = next((m.get("scale_unit") for m in ms if m.get("ppu")), "ft")
    k = 1.0 / FT.get(unit, 1.0)       # the fixed sizes are in feet
    solids, legend = [], {}
    for i, m in enumerate(ms):
        pts = _real(m, fallback)
        base = {"color": m["color"], "group": m["group"],
                "pending": m.get("pending", False), "m": i}
        t = m["type"]
        if t in ("area", "volume") and len(pts) >= 3:
            top = SLAB * k
            if t == "volume":
                a = _area(pts)
                if a > 0 and m["value"] > 0:
                    top = max(SLAB * k * 0.2, min(m["value"] / a, 60 * k))
            solids.append(dict(base, kind="slab", pts=pts, z0=0.0, z1=top))
        elif t == "cutout" and len(pts) >= 3:
            solids.append(dict(base, kind="hole", pts=pts, z0=SLAB * k,
                               z1=SLAB * k, color=[0.15, 0.15, 0.18]))
        elif t == "length" and len(pts) >= 2:
            h = m.get("height") or (wall if walls else 0)
            solids.append(dict(base, kind="wall", pts=pts, z0=0.0,
                               z1=h if h > 0 else RIBBON * k,
                               no_height=not m.get("height")))
        elif t == "count":
            for p in pts:
                r = POST * k / 2
                box = [(p[0] - r, p[1] - r), (p[0] + r, p[1] - r),
                       (p[0] + r, p[1] + r), (p[0] - r, p[1] + r)]
                solids.append(dict(base, kind="post", pts=box, z0=0.0,
                                   z1=POST_H * k))
        else:
            continue
        row = legend.setdefault(m["group"] or "(no name)", {
            "group": m["group"] or "(no name)", "color": m["color"],
            "n": 0, "types": set()})
        row["n"] += 1
        row["types"].add("area" if t == "volume" else t)
    xs = [p[0] for s in solids for p in s["pts"]]
    ys = [p[1] for s in solids for p in s["pts"]]
    size = max(max(xs) - min(xs), max(ys) - min(ys)) if xs else 0.0
    return {"solids": solids, "unit": unit, "size": size,
            "legend": [dict(r, types=sorted(r["types"]))
                       for r in sorted(legend.values(),
                                       key=lambda r: r["group"].lower())]}


def checks(ms, no_scale=0):
    """Likely mistakes, in words: [{text, m: [indexes into ms]}]."""
    out = []
    ppus = [m["ppu"] for m in ms if m.get("ppu")]
    fallback = sorted(ppus)[len(ppus) // 2] if ppus else 72.0
    real = [_real(m, fallback) for m in ms]
    areas = [i for i, m in enumerate(ms)
             if m["type"] in ("area", "volume") and len(m["pts"]) >= 3]
    for n, i in enumerate(areas):
        for j in areas[n + 1:]:
            same = ms[i]["group"] == ms[j]["group"]
            ov = _overlap(real[i], real[j])
            if ov >= 0.9 and same:
                out.append({"m": [i, j], "text":
                            f"\"{ms[i]['group'] or 'An area'}\" looks "
                            "measured twice: two of its areas cover the "
                            "same place."})
            elif ov >= 0.25 and same:
                out.append({"m": [i, j], "text":
                            f"Two \"{ms[i]['group'] or 'unnamed'}\" areas "
                            f"overlap by about {round(ov * 100)}% of the "
                            "smaller one, so that part is counted twice."})
    runs = [i for i, m in enumerate(ms) if m["type"] == "length"]
    for n, i in enumerate(runs):
        for j in runs[n + 1:]:
            a, b = real[i], real[j]
            if len(a) != len(b):
                continue
            tol = max(0.02 * _len(a), 1e-6)
            if all(math.dist(p, q) <= tol for p, q in zip(a, b)) or \
                    all(math.dist(p, q) <= tol
                        for p, q in zip(a, reversed(b))):
                out.append({"m": [i, j], "text":
                            f"\"{ms[i]['group'] or 'A length'}\" and "
                            f"\"{ms[j]['group'] or 'a length'}\" run along "
                            "the same line: measured twice?"
                            if ms[i]["group"] != ms[j]["group"] else
                            f"\"{ms[i]['group'] or 'A length'}\" is drawn "
                            "twice along the same line."})
    walls = {}
    for i in runs:
        walls.setdefault(ms[i]["group"], []).append(i)
    for g, idx in walls.items():
        have = [i for i in idx if ms[i].get("height")]
        if have and len(have) < len(idx):
            miss = [i for i in idx if not ms[i].get("height")]
            out.append({"m": miss, "text":
                        f"{len(miss)} of the {len(idx)} \"{g or 'unnamed'}\""
                        " runs have no wall height, so they are lengths "
                        "while the others are wall areas."})
    cuts = [i for i, m in enumerate(ms) if m["type"] == "cutout"]
    for c in cuts:
        cx = sum(p[0] for p in real[c]) / len(real[c])
        cy = sum(p[1] for p in real[c]) / len(real[c])
        if not any(_inside((cx, cy), real[a]) for a in areas):
            out.append({"m": [c], "text": "A cutout is not inside any "
                        "area, so it takes nothing off."})
    if no_scale:
        out.append({"m": [], "text": f"{no_scale} measurement(s) sit where "
                    "the sheet has no scale; they are drawn at a guessed "
                    "size."})
    return out


def _len(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def faces(model):
    """Flat faces to draw: [{pts [[x, y, z]], color, kind, group, m,
    pending, top}]; z is up, the plan's y is kept (down the page)."""
    out = []
    for s in model["solids"]:
        pts, z0, z1 = s["pts"], s["z0"], s["z1"]
        base = {"color": s["color"], "kind": s["kind"], "group": s["group"],
                "m": s["m"], "pending": s["pending"]}
        if s["kind"] == "wall":
            for i in range(len(pts) - 1):
                a, b = pts[i], pts[i + 1]
                out.append(dict(base, top=False, pts=[
                    [a[0], a[1], z0], [b[0], b[1], z0],
                    [b[0], b[1], z1], [a[0], a[1], z1]]))
            continue
        out.append(dict(base, top=True,
                        pts=[[p[0], p[1], z1] for p in pts]))
        if s["kind"] == "hole" or z1 - z0 <= 0:
            continue
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            out.append(dict(base, top=False, pts=[
                [a[0], a[1], z0], [b[0], b[1], z0],
                [b[0], b[1], z1], [a[0], a[1], z1]]))
    return out


def project(fs, yaw=35.0, pitch=35.0):
    """The faces turned and flattened for drawing, far ones first:
    [{poly [[x, y]], shade 0..1, depth, + the face's own keys}], and the
    box (x0, y0, x1, y1) they fill. yaw turns the plan, pitch tips it
    (90 looks straight down: the plan itself)."""
    if not fs:
        return [], (0.0, 0.0, 1.0, 1.0)
    cx = sum(p[0] for f in fs for p in f["pts"]) / sum(len(f["pts"])
                                                      for f in fs)
    cy = sum(p[1] for f in fs for p in f["pts"]) / sum(len(f["pts"])
                                                      for f in fs)
    ya, pa = math.radians(yaw), math.radians(max(5.0, min(90.0, pitch)))
    cyw, syw, sp, cp = math.cos(ya), math.sin(ya), math.sin(pa), math.cos(pa)
    out = []
    for f in fs:
        poly, depth = [], 0.0
        for x, y, z in f["pts"]:
            x, y = x - cx, y - cy
            rx = x * cyw - y * syw
            ry = x * syw + y * cyw
            poly.append([rx, ry * sp - z * cp])
            depth += ry * cp + z * sp
        depth /= len(f["pts"])
        if f["top"]:
            shade = 1.0
        else:
            a, b = f["pts"][0], f["pts"][1]
            nx, ny = (b[1] - a[1]), -(b[0] - a[0])
            ln = math.hypot(nx, ny) or 1.0
            lit = abs((nx * cyw - ny * syw) * 0.6 +
                      (nx * syw + ny * cyw) * 0.8) / ln
            shade = 0.55 + 0.3 * lit
        out.append(dict({k: v for k, v in f.items() if k != "pts"},
                        poly=poly, shade=round(shade, 3), depth=depth))
    out.sort(key=lambda f: (f["depth"], f["top"]))
    xs = [p[0] for f in out for p in f["poly"]]
    ys = [p[1] for f in out for p in f["poly"]]
    return out, (min(xs), min(ys), max(xs), max(ys))


def scene(ms, no_scale=0, wall=9.0, walls=True):
    """Everything a viewer needs, as plain data."""
    model = build(ms, wall, walls)
    return {"faces": faces(model), "legend": model["legend"],
            "unit": model["unit"], "size": round(model["size"], 3),
            "checks": checks(ms, no_scale), "count": len(ms)}


def from_doc(doc, pno, wall=9.0, walls=True):
    ms, no_scale = measures(doc, pno)
    return scene(ms, no_scale, wall, walls), ms


def from_web(data, page=0, wall=9.0, walls=True):
    """The same scene from the web version's own marks (webmarks: the
    file "Save for QuantiSheet" writes). `page` counts from 0."""
    from . import webmarks
    got = webmarks.clean(data)
    if got is None:
        raise ValueError("That is not a QuantiSheet takeoff.")
    sc = None
    for s in got["scales"]:
        if s["page"] == page and not s.get("all"):
            sc = s
            break
        if s.get("all") and sc is None:
            sc = s
    ms, no_scale = [], 0
    for m in got["marks"]:
        if m["page"] != page:
            continue
        if not sc and m["type"] != "count":
            no_scale += 1
        ms.append({"type": m["type"], "pts": m["pts"], "group": m["group"],
                   "color": webmarks.color_for(
                       "area" if m["type"] == "cutout" else m["type"],
                       m["group"]),
                   "value": 0, "unit": "", "ppu": (sc or {}).get("ppu") or 0,
                   "ppu_y": (sc or {}).get("ppu_y") or 0,
                   "y_axis": (sc or {}).get("y_axis") or "y",
                   "scale_unit": (sc or {}).get("unit") or "ft",
                   "height": 0, "pending": False})
    return scene(ms, no_scale, wall, walls)
