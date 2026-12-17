"""Quantities worked out from an IFC model's shapes (Dec 12, Jon: "build it
all" - the 3D model quantities a model-based takeoff reads, for a
model exported without quantity sets).

A model's quantity sets (Qto_...BaseQuantities) are still used first
(ifcmodel.py): this is only for an element that has none, or lacks one
kind (a wall with a length but no area). It reads the element's "Body"
shape the way design programs write it:

* an extrusion (IfcExtrudedAreaSolid) of a profile - rectangle, circle,
  I/L/C/T/U/Z steel shapes, hollow sections, or any outline (polyline,
  indexed curve, composite curve), with voids - is exact: volume is the
  profile's area times the depth; a vertical extrusion's profile is a
  slab's or room's plan area, a wall's footprint (length x thickness);
  a horizontal one is a wall's elevation, a beam's section;
* a closed mesh (IfcFacetedBrep, IfcTriangulatedFaceSet,
  IfcPolygonalFaceSet, closed shells) gives its exact volume, its top
  (plan) area, its side area and its size;
* a swept disk (pipe, rebar, conduit) gives its length and volume;
* a mapped (instanced) shape is scaled as placed;
* a clipped or cut solid (IfcBooleanClippingResult) gives the solid
  before the cut - an upper bound - and says so ("approx").

A wall's or slab's doors, windows and other openings (IfcRelVoidsElement)
are taken out of an extruded wall's or slab's area and volume, as a
quantity set's "Net" values are; a mesh body is the shape as built, with
its openings already cut, so nothing is taken out of it.

Everything is in the model's length unit (squared, cubed); ifcmodel
converts to feet. Curved surfaces (IfcAdvancedBrep, NURBS) and revolved
solids are not worked out: such an element keeps its count only.

Pure Python, no Qt, no numpy - runs on the web too.
"""
import math

# ------------------------------------------------------------ small helpers


def _ref(v):
    return v[1] if isinstance(v, tuple) and v and v[0] == "#" else None


def _f(v, default=None):
    """A number (Decimal, typed measure) as float."""
    if isinstance(v, tuple) and v and v[0] == "TYPED":
        v = v[2]
    try:
        return float(v) if v is not None and not isinstance(
            v, (str, tuple, list)) else default
    except (TypeError, ValueError):
        return default


def _arg(a, i):
    return a[i] if len(a) > i else None


def _vec(ents, r, default):
    e = ents.get(_ref(r))
    if not e or e[0] != "IFCDIRECTION" or not isinstance(_arg(e[1], 0), list):
        return default
    v = [(_f(x, 0.0) or 0.0) for x in e[1][0]] + [0.0, 0.0, 0.0]
    v = v[:3]
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v) if n else default


def _point(ents, r):
    e = ents.get(_ref(r))
    if not e or e[0] != "IFCCARTESIANPOINT" or not isinstance(
            _arg(e[1], 0), list):
        return None
    return tuple((_f(x, 0.0) or 0.0) for x in e[1][0])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _axes(ents, placement):
    """(x, y, z) unit axes of an IfcAxis2Placement3D (identity when not
    given)."""
    e = ents.get(_ref(placement))
    z, x = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)
    if e and e[0] == "IFCAXIS2PLACEMENT3D":
        z = _vec(ents, _arg(e[1], 1), z)
        x = _vec(ents, _arg(e[1], 2), x)
    # x made square to z
    d = sum(x[i] * z[i] for i in range(3))
    x = tuple(x[i] - d * z[i] for i in range(3))
    n = math.sqrt(sum(c * c for c in x))
    if n < 1e-9:
        x = (1.0, 0.0, 0.0) if abs(z[0]) < 0.9 else (0.0, 1.0, 0.0)
        d = sum(x[i] * z[i] for i in range(3))
        x = tuple(x[i] - d * z[i] for i in range(3))
        n = math.sqrt(sum(c * c for c in x))
    x = tuple(c / n for c in x)
    return x, _cross(z, x), z


def _rot(axes, v):
    x, y, z = axes
    return tuple(v[0] * x[i] + v[1] * y[i] + v[2] * z[i] for i in range(3))


# ------------------------------------------------------------------ curves

def _arc_points(p0, p1, p2, n=8):
    """Points along the arc through three points (2D), p0 to p2."""
    ax, ay = p0[0], p0[1]
    bx, by = p1[0], p1[1]
    cx, cy = p2[0], p2[1]
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [p1, p2]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) +
          (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) +
          (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0 = math.atan2(ay - uy, ax - ux)
    a1 = math.atan2(by - uy, bx - ux)
    a2 = math.atan2(cy - uy, cx - ux)

    def ccw_span(s, e):
        return (e - s) % (2 * math.pi)
    span = ccw_span(a0, a2)
    if ccw_span(a0, a1) > span:          # the middle point is the other way
        span -= 2 * math.pi
    return [(ux + r * math.cos(a0 + span * k / n),
             uy + r * math.sin(a0 + span * k / n)) for k in range(1, n + 1)]


def curve_points(ents, r, depth=0):
    """A curve as a list of points (2D or 3D, as the model gives them).
    None when the curve isn't one this reads."""
    e = ents.get(_ref(r))
    if not e or depth > 6:
        return None
    t, a = e
    if t == "IFCPOLYLINE":
        pts = [_point(ents, p) for p in (_arg(a, 0) or [])]
        return [p for p in pts if p is not None] or None
    if t == "IFCINDEXEDPOLYCURVE":
        lst = ents.get(_ref(_arg(a, 0)))
        if not lst or not isinstance(_arg(lst[1], 0), list):
            return None
        coords = [tuple((_f(x, 0.0) or 0.0) for x in c) for c in lst[1][0]]
        segs = _arg(a, 1)
        if not isinstance(segs, list) or not segs:
            return coords
        out = []
        for s in segs:
            if not (isinstance(s, tuple) and s and s[0] == "TYPED"):
                continue
            idx = [int(_f(i, 0)) - 1 for i in (s[2] or [])]
            if any(i < 0 or i >= len(coords) for i in idx):
                return None
            if s[1] == "IFCARCINDEX" and len(idx) == 3:
                p = [coords[i] for i in idx]
                if not out:
                    out.append(p[0])
                out.extend(_arc_points(p[0], p[1], p[2]))
            else:
                for k, i in enumerate(idx):
                    if k == 0 and out and out[-1] == coords[i]:
                        continue
                    out.append(coords[i])
        return out or coords
    if t == "IFCCOMPOSITECURVE":
        out = []
        for s in (_arg(a, 0) or []):
            se = ents.get(_ref(s))
            if not se or len(se[1]) < 3:
                return None
            pts = curve_points(ents, se[1][2], depth + 1)
            if not pts:
                return None
            same = se[1][1]
            if isinstance(same, tuple) and same[1] == "F":
                pts = list(reversed(pts))
            if out and pts and _close(out[-1], pts[0]):
                pts = pts[1:]
            out.extend(pts)
        return out or None
    if t == "IFCTRIMMEDCURVE":
        basis = ents.get(_ref(_arg(a, 0)))
        p1 = next((_point(ents, x) for x in (_arg(a, 1) or [])
                   if _point(ents, x)), None)
        p2 = next((_point(ents, x) for x in (_arg(a, 2) or [])
                   if _point(ents, x)), None)
        if basis and basis[0] == "IFCLINE" and p1 and p2:
            return [p1, p2]
        if basis and basis[0] == "IFCCIRCLE":
            # an arc trimmed by points or angles: its points on the circle
            pos = ents.get(_ref(_arg(basis[1], 0)))
            c = _point(ents, _arg(pos[1], 0)) if pos else None
            rad = _f(_arg(basis[1], 1))
            if c is None or not rad:
                return None
            if p1 and p2:
                a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
                a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
            else:
                t1 = next((_f(x) for x in (_arg(a, 1) or [])
                           if _f(x) is not None), None)
                t2 = next((_f(x) for x in (_arg(a, 2) or [])
                           if _f(x) is not None), None)
                if t1 is None or t2 is None:
                    return None
                # parameters in degrees or radians: degrees when either is
                # past a full turn in radians
                k = math.pi / 180 if max(abs(t1), abs(t2)) > 2 * math.pi \
                    else 1.0
                a1, a2 = t1 * k, t2 * k
            sense = _arg(a, 3)
            ccw = not (isinstance(sense, tuple) and sense[1] == "F")
            span = (a2 - a1) % (2 * math.pi) if ccw else \
                -((a1 - a2) % (2 * math.pi))
            if abs(span) < 1e-9:
                span = 2 * math.pi
            n = max(4, int(abs(span) / (math.pi / 16)))
            return [(c[0] + rad * math.cos(a1 + span * i / n),
                     c[1] + rad * math.sin(a1 + span * i / n))
                    for i in range(n + 1)]
        return None
    if t in ("IFCCIRCLE", "IFCELLIPSE"):
        pos = ents.get(_ref(_arg(a, 0)))
        c = _point(ents, _arg(pos[1], 0)) if pos else (0.0, 0.0)
        c = c or (0.0, 0.0)
        r1 = _f(_arg(a, 1)) or 0.0
        r2 = _f(_arg(a, 2)) if t == "IFCELLIPSE" else r1
        r2 = r2 or r1
        return [(c[0] + r1 * math.cos(2 * math.pi * k / 32),
                 c[1] + r2 * math.sin(2 * math.pi * k / 32))
                for k in range(33)]
    return None


def _close(p, q, tol=1e-6):
    return all(abs(p[i] - q[i]) <= tol for i in range(min(len(p), len(q))))


def polyline_length(pts):
    if not pts:
        return 0.0
    return sum(math.dist(pts[i][:3], pts[i + 1][:3]) if len(pts[i]) == len(
        pts[i + 1]) else math.dist(pts[i][:2], pts[i + 1][:2])
        for i in range(len(pts) - 1))


def _shoelace(pts):
    n = len(pts)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def _perimeter(pts):
    if len(pts) < 2:
        return 0.0
    ring = list(pts) + ([pts[0]] if not _close(pts[0], pts[-1]) else [])
    return sum(math.dist(ring[i][:2], ring[i + 1][:2])
               for i in range(len(ring) - 1))


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return max(xs) - min(xs), max(ys) - min(ys)


# ----------------------------------------------------------------- profiles

def thin_length(area, perimeter):
    """The length of a thin shape (a wall's footprint, an L-shaped wall
    too) from its area and perimeter: L = P/2 - t and t = A/L. Exact for a
    rectangle."""
    if area <= 0 or perimeter <= 0:
        return 0.0
    h = perimeter / 2
    disc = h * h - 4 * area
    if disc < 0:                                  # a square-ish shape
        return math.sqrt(area)
    return (h + math.sqrt(disc)) / 2


def profile(ents, r, depth=0):
    """A profile's {"area", "x", "y", "perimeter"} (its own x and y extent),
    or None when it isn't one this reads."""
    e = ents.get(_ref(r))
    if not e or depth > 6:
        return None
    t, a = e
    g = lambda i: _f(_arg(a, i), 0.0) or 0.0           # noqa: E731
    if t in ("IFCRECTANGLEPROFILEDEF", "IFCROUNDEDRECTANGLEPROFILEDEF",
             "IFCRECTANGLEHOLLOWPROFILEDEF"):
        x, y = g(3), g(4)
        area = x * y
        if t == "IFCROUNDEDRECTANGLEPROFILEDEF":
            area -= (4 - math.pi) * g(5) ** 2
        if t == "IFCRECTANGLEHOLLOWPROFILEDEF":
            w = g(5)
            area -= max(0.0, x - 2 * w) * max(0.0, y - 2 * w)
        return {"area": area, "x": x, "y": y, "perimeter": 2 * (x + y)}
    if t in ("IFCCIRCLEPROFILEDEF", "IFCCIRCLEHOLLOWPROFILEDEF"):
        rad = g(3)
        area = math.pi * rad * rad
        if t == "IFCCIRCLEHOLLOWPROFILEDEF":
            area -= math.pi * max(0.0, rad - g(4)) ** 2
        return {"area": area, "x": 2 * rad, "y": 2 * rad,
                "perimeter": 2 * math.pi * rad}
    if t == "IFCELLIPSEPROFILEDEF":
        ra, rb = g(3), g(4)
        return {"area": math.pi * ra * rb, "x": 2 * ra, "y": 2 * rb,
                "perimeter": math.pi * (3 * (ra + rb) - math.sqrt(
                    (3 * ra + rb) * (ra + 3 * rb)))}
    steel = None
    if t == "IFCISHAPEPROFILEDEF":
        w, d, tw, tf = g(3), g(4), g(5), g(6)
        steel = (2 * w * tf + max(0.0, d - 2 * tf) * tw, w, d)
    elif t == "IFCASYMMETRICISHAPEPROFILEDEF":
        bw, d, tw, btf, topw, ttf = g(3), g(4), g(5), g(6), g(8), g(9)
        ttf = ttf or btf
        topw = topw or bw
        steel = (bw * btf + topw * ttf + max(0.0, d - btf - ttf) * tw,
                 max(bw, topw), d)
    elif t == "IFCLSHAPEPROFILEDEF":
        d, w, th = g(3), g(4) or g(3), g(5)
        steel = (th * (d + w - th), w, d)
    elif t in ("IFCUSHAPEPROFILEDEF", "IFCZSHAPEPROFILEDEF"):
        d, fw, tw, tf = g(3), g(4), g(5), g(6)
        steel = (2 * fw * tf + max(0.0, d - 2 * tf) * tw, fw, d)
    elif t == "IFCTSHAPEPROFILEDEF":
        d, fw, tw, tf = g(3), g(4), g(5), g(6)
        steel = (fw * tf + max(0.0, d - tf) * tw, fw, d)
    elif t == "IFCCSHAPEPROFILEDEF":
        d, w, th, girth = g(3), g(4), g(5), g(6)
        steel = (th * (d + 2 * w + 2 * girth) - 4 * th * th, w, d)
    if steel:
        area, x, y = steel
        return {"area": max(0.0, area), "x": x, "y": y,
                "perimeter": 2 * (x + y)}
    if t in ("IFCARBITRARYCLOSEDPROFILEDEF", "IFCARBITRARYPROFILEDEFWITHVOIDS"):
        pts = curve_points(ents, _arg(a, 2))
        if not pts or len(pts) < 3:
            return None
        area = _shoelace(pts)
        per = _perimeter(pts)
        if t == "IFCARBITRARYPROFILEDEFWITHVOIDS":
            for inner in (_arg(a, 3) or []):
                ip = curve_points(ents, inner)
                if ip and len(ip) >= 3:
                    area -= _shoelace(ip)
        x, y = _bbox(pts)
        return {"area": max(0.0, area), "x": x, "y": y, "perimeter": per}
    if t == "IFCDERIVEDPROFILEDEF":
        p = profile(ents, _arg(a, 2), depth + 1)
        op = ents.get(_ref(_arg(a, 3)))
        s = (_f(_arg(op[1], 3)) if op else None) or 1.0
        if p:
            return {"area": p["area"] * s * s, "x": p["x"] * s,
                    "y": p["y"] * s, "perimeter": p["perimeter"] * s}
        return None
    if t == "IFCCOMPOSITEPROFILEDEF":
        parts = [profile(ents, x, depth + 1) for x in (_arg(a, 2) or [])]
        parts = [p for p in parts if p]
        if not parts:
            return None
        return {"area": sum(p["area"] for p in parts),
                "x": max(p["x"] for p in parts),
                "y": max(p["y"] for p in parts),
                "perimeter": sum(p["perimeter"] for p in parts)}
    return None


# ------------------------------------------------------------------- meshes

def _mesh(tris):
    """Stats of a closed triangle mesh: tris = [(p0, p1, p2), ...]."""
    vol = 0.0
    up = down = side = slope_up = 0.0
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    norms = []
    for p0, p1, p2 in tris:
        for p in (p0, p1, p2):
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
        vol += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1]) -
                p0[1] * (p1[0] * p2[2] - p1[2] * p2[0]) +
                p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])) / 6
        u = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        v = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
        norms.append(_cross(u, v))
    sgn = 1.0 if vol >= 0 else -1.0
    for n in norms:
        nz = n[2] * sgn
        mag = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
        if nz > 0:
            up += nz / 2
            if mag and nz / mag > 0.1:
                slope_up += mag / 2
        else:
            down += -nz / 2
        side += math.hypot(n[0], n[1]) / 2
    if not tris:
        return None
    size = [hi[i] - lo[i] for i in range(3)]
    return {"volume": abs(vol), "plan_area": up, "top_area": slope_up,
            "side_area": side / 2, "x": size[0], "y": size[1], "z": size[2]}


def _fan(loop):
    return [(loop[0], loop[i], loop[i + 1]) for i in range(1, len(loop) - 1)]


def _brep_tris(ents, shell_ref):
    """Triangles of an IfcClosedShell / IfcOpenShell / IfcConnectedFaceSet
    (each face's loops fanned; a hole loop's own winding takes it out)."""
    sh = ents.get(_ref(shell_ref))
    if not sh or not isinstance(_arg(sh[1], 0), list):
        return None
    tris = []
    for fr in sh[1][0]:
        face = ents.get(_ref(fr))
        if not face or not isinstance(_arg(face[1], 0), list):
            continue
        for br in face[1][0]:
            b = ents.get(_ref(br))
            if not b or b[0] not in ("IFCFACEOUTERBOUND", "IFCFACEBOUND"):
                continue
            loop = ents.get(_ref(_arg(b[1], 0)))
            if not loop or loop[0] != "IFCPOLYLOOP":
                return None                      # curved edges: not read
            pts = [_point(ents, p) for p in (_arg(loop[1], 0) or [])]
            pts = [p + (0.0,) * (3 - len(p)) for p in pts if p]
            if len(pts) < 3:
                continue
            ori = _arg(b[1], 1)
            if isinstance(ori, tuple) and ori[1] == "F":
                pts = list(reversed(pts))
            tris.extend(_fan(pts))
    return tris


def _coords(ents, r):
    e = ents.get(_ref(r))
    if not e or not isinstance(_arg(e[1], 0), list):
        return None
    return [tuple((_f(x, 0.0) or 0.0) for x in c) + (0.0,) * (3 - len(c))
            for c in e[1][0]]


def _faceset_tris(ents, t, a):
    coords = _coords(ents, _arg(a, 0))
    if not coords:
        return None
    if t == "IFCTRIANGULATEDFACESET":
        idx, pn = _arg(a, 3), _arg(a, 4)
        loops = [list(x) for x in (idx or []) if isinstance(x, list)]
    else:
        pn = _arg(a, 3)
        loops = []
        for fr in (_arg(a, 2) or []):
            f = ents.get(_ref(fr))
            if not f:
                continue
            if isinstance(_arg(f[1], 0), list):
                loops.append(list(f[1][0]))
            if f[0] == "IFCINDEXEDPOLYGONALFACEWITHVOIDS":
                for inner in (_arg(f[1], 1) or []):
                    if isinstance(inner, list):
                        loops.append(list(inner))
    pn = [int(_f(x, 0)) for x in pn] if isinstance(pn, list) and pn else None
    tris = []
    for lp in loops:
        try:
            ii = [int(_f(x, 0)) for x in lp]
            if pn:
                ii = [pn[i - 1] for i in ii]
            pts = [coords[i - 1] for i in ii]
        except (IndexError, TypeError):
            return None
        if len(pts) >= 3:
            tris.extend(_fan(pts))
    return tris


# ------------------------------------------------------------------- solids

def solid(ents, r, depth=0):
    """One shape item's stats, or None. Keys: volume, and for an extrusion
    vertical, depth, profile (dict) and axes; for a mesh plan_area,
    side_area, top_area, x, y, z; for a swept disk length. "approx" when
    a cut was left out."""
    e = ents.get(_ref(r))
    if not e or depth > 8:
        return None
    t, a = e
    if t in ("IFCEXTRUDEDAREASOLID", "IFCEXTRUDEDAREASOLIDTAPERED"):
        p = profile(ents, _arg(a, 0))
        d = _f(_arg(a, 3))
        if not p or d is None:
            return None
        axes = _axes(ents, _arg(a, 1))
        dirv = _rot(axes, _vec(ents, _arg(a, 2), (0.0, 0.0, 1.0)))
        if t == "IFCEXTRUDEDAREASOLIDTAPERED":
            p2 = profile(ents, _arg(a, 4))
            if p2:
                area = (p["area"] + p2["area"] + math.sqrt(
                    p["area"] * p2["area"])) / 3
                p = dict(p, area=area)
        d = abs(d)
        # the profile's x direction, to know which way is along a wall
        px = axes[0]
        pe = ents.get(_ref(_arg(a, 0)))
        pos = ents.get(_ref(_arg(pe[1], 2))) if pe else None
        if pos and pos[0] == "IFCAXIS2PLACEMENT2D":
            rd = _vec(ents, _arg(pos[1], 1), (1.0, 0.0, 0.0))
            px = _rot(axes, (rd[0], rd[1], 0.0))
        # volume is the profile's area times the depth along the
        # extrusion; a slanted extrusion's depth is along its slant, so
        # its volume is area x depth x the slant's cosine to the profile
        # normal (the profile is in the local XY plane)
        lz = _vec(ents, _arg(a, 2), (0.0, 0.0, 1.0))[2]
        return {"kind": "extrusion", "volume": p["area"] * d * abs(lz),
                "depth": d, "profile": p, "vertical": abs(dirv[2]) > 0.9,
                "profile_x_horizontal": abs(px[2]) < 0.5}
    if t in ("IFCFACETEDBREP", "IFCFACETEDBREPWITHVOIDS"):
        tris = _brep_tris(ents, _arg(a, 0))
        if not tris:
            return None
        m = _mesh(tris)
        if m and t == "IFCFACETEDBREPWITHVOIDS":
            for v in (_arg(a, 1) or []):
                vt = _brep_tris(ents, v)
                vm = _mesh(vt) if vt else None
                if vm:
                    m["volume"] = max(0.0, m["volume"] - vm["volume"])
        return dict(m, kind="mesh") if m else None
    if t in ("IFCTRIANGULATEDFACESET", "IFCPOLYGONALFACESET"):
        tris = _faceset_tris(ents, t, a)
        m = _mesh(tris) if tris else None
        return dict(m, kind="mesh") if m else None
    if t in ("IFCSHELLBASEDSURFACEMODEL", "IFCFACEBASEDSURFACEMODEL"):
        tris = []
        for s in (_arg(a, 0) or []):
            got = _brep_tris(ents, s)
            if got is None:
                return None
            tris.extend(got)
        m = _mesh(tris) if tris else None
        return dict(m, kind="mesh") if m else None
    if t == "IFCSWEPTDISKSOLID":
        pts = curve_points(ents, _arg(a, 0))
        rad = _f(_arg(a, 1)) or 0.0
        inner = _f(_arg(a, 2)) or 0.0
        if not pts:
            return None
        ln = polyline_length(pts)
        return {"kind": "disk", "length": ln,
                "volume": math.pi * (rad * rad - inner * inner) * ln,
                "diameter": 2 * rad}
    if t in ("IFCBOOLEANCLIPPINGRESULT", "IFCBOOLEANRESULT"):
        op = _arg(a, 0)
        op = op[1] if isinstance(op, tuple) else ""
        first = solid(ents, _arg(a, 1), depth + 1)
        if first is None:
            return None
        if op == "UNION":
            second = solid(ents, _arg(a, 2), depth + 1)
            if second:
                first = dict(first, volume=first["volume"] + second["volume"])
            return first
        return dict(first, approx=True)
    return None


# ------------------------------------------------------- an element's shape

def _items(ents, rep_ref, scale=1.0, depth=0):
    """[(item ref, scale)] of a shape representation, mapped items opened."""
    rep = ents.get(_ref(rep_ref))
    if not rep or depth > 4:
        return []
    out = []
    for it in (_arg(rep[1], 3) or []):
        ie = ents.get(_ref(it))
        if not ie:
            continue
        if ie[0] == "IFCMAPPEDITEM":
            src = ents.get(_ref(_arg(ie[1], 0)))
            op = ents.get(_ref(_arg(ie[1], 1)))
            s = (_f(_arg(op[1], 3)) if op else None) or 1.0
            if src:
                out.extend(_items(ents, _arg(src[1], 1), scale * s,
                                  depth + 1))
        else:
            out.append((it, scale))
    return out


def _reps(ents, eid):
    """{identifier: shape representation ref} of an element."""
    e = ents.get(eid)
    if not e:
        return {}
    pds = ents.get(_ref(_arg(e[1], 6)))
    if not pds or pds[0] != "IFCPRODUCTDEFINITIONSHAPE":
        return {}
    out = {}
    for r in (_arg(pds[1], 2) or []):
        re_ = ents.get(_ref(r))
        if not re_ or re_[0] not in ("IFCSHAPEREPRESENTATION",
                                     "IFCTOPOLOGYREPRESENTATION"):
            continue
        ident = (_arg(re_[1], 1) or "") if isinstance(
            _arg(re_[1], 1), str) else ""
        out.setdefault(ident.lower(), r)
    return out


def _scaled(s, k):
    """A solid's stats with lengths times k."""
    if k == 1.0:
        return s
    s = dict(s)
    s["volume"] *= k ** 3
    for n in ("depth", "length", "x", "y", "z", "diameter"):
        if n in s:
            s[n] *= k
    for n in ("plan_area", "side_area", "top_area"):
        if n in s:
            s[n] *= k * k
    if "profile" in s:
        p = s["profile"]
        s["profile"] = {"area": p["area"] * k * k, "x": p["x"] * k,
                        "y": p["y"] * k, "perimeter": p["perimeter"] * k}
    return s


def shape(ents, eid):
    """The element's body solids [stats] and its axis length (or None)."""
    reps = _reps(ents, eid)
    body = reps.get("body") or next(
        (r for k, r in reps.items() if k not in ("axis", "box", "footprint",
                                                  "annotation", "profile")),
        None)
    solids = []
    if body is not None:
        for it, k in _items(ents, body):
            s = solid(ents, it)
            if s:
                solids.append(_scaled(s, k))
    axis = None
    if "axis" in reps:
        for it, k in _items(ents, reps["axis"]):
            pts = curve_points(ents, it)
            if pts:
                axis = (axis or 0.0) + polyline_length(pts) * k
    return solids, axis


WALL = {"Walls", "Curtain walls", "Plates and panels"}
PLAN = {"Slabs and floors", "Roofs", "Footings", "Coverings (ceilings, "
        "flooring, cladding)", "Rooms and spaces", "Ramps", "Stairs"}
LINEAR = {"Columns", "Beams", "Framing members", "Piles", "Pipe", "Duct",
          "Pipe and duct", "Railings"}


def element(ents, eid, category, openings=()):
    """{"length", "area", "volume", "approx", "how"} worked out from the
    element's shape, in model units (area: unit², volume: unit³), or None
    when its shape isn't one this reads. `openings` are the element's
    voids (IfcOpeningElement ids)."""
    solids, axis = shape(ents, eid)
    if not solids and axis is None:
        return None
    vol = sum(s["volume"] for s in solids)
    approx = any(s.get("approx") for s in solids)
    length = area = None
    thick = None
    how = "mesh" if any(s["kind"] == "mesh" for s in solids) else "extrusion"
    if category in WALL:
        length, area = 0.0, 0.0
        for s in solids:
            if s["kind"] == "extrusion":
                p = s["profile"]
                if s["vertical"]:
                    ln = thin_length(p["area"], p["perimeter"])
                    length += ln
                    area += ln * s["depth"]
                    thick = p["area"] / ln if ln else None
                else:
                    area += p["area"]
                    length += p["x"] if s["profile_x_horizontal"] else p["y"]
                    thick = s["depth"]
            elif s["kind"] == "mesh":
                area += s["side_area"]
                length += max(s["x"], s["y"])
        if axis:
            length = axis
    elif category in PLAN:
        area = 0.0
        for s in solids:
            if s["kind"] == "extrusion":
                p = s["profile"]
                if s["vertical"]:
                    area += p["area"]
                    thick = s["depth"]
                    if category == "Footings":
                        length = (length or 0.0) + thin_length(
                            p["area"], p["perimeter"])
                else:                  # a sloped slab drawn as a section
                    area += s["depth"] * thin_length(p["area"],
                                                     p["perimeter"])
                    if category == "Footings":
                        length = (length or 0.0) + s["depth"]
            elif s["kind"] == "mesh":
                area += s["top_area"] if category == "Roofs" else \
                    s["plan_area"]
                if category == "Footings":
                    length = (length or 0.0) + max(s["x"], s["y"])
    elif category in LINEAR:
        runs = []
        for s in solids:
            if s["kind"] == "extrusion":
                runs.append(s["depth"])
            elif s["kind"] == "disk":
                runs.append(s["length"])
            elif s["kind"] == "mesh":
                runs.append(max(s["x"], s["y"], s["z"]))
        if axis:
            length = axis
        elif runs:
            # pipe and railings run on in pieces; a beam or column is one
            length = sum(runs) if category in (
                "Pipe", "Duct", "Pipe and duct", "Railings") else max(runs)
    # doors, windows and openings out of an extruded wall or slab
    cut = 0
    if openings and how == "extrusion" and (category in WALL or
                                            category in PLAN):
        for oid in openings:
            for s in shape(ents, oid)[0]:
                if s["kind"] != "extrusion":
                    continue
                face = s["profile"]["area"]
                deep = s["depth"] if thick is None else min(s["depth"], thick)
                vol -= face * deep
                if area is not None:
                    area -= face
                cut += 1
        vol = max(0.0, vol)
        if area is not None:
            area = max(0.0, area)
    return {"length": length, "area": area, "volume": vol if solids else None,
            "approx": approx, "how": how, "openings": cut}


def voids(ents):
    """host element id -> [opening element ids] (IfcRelVoidsElement)."""
    out = {}
    for _id, (t, a) in ents.items():
        if t == "IFCRELVOIDSELEMENT" and len(a) >= 6:
            h, o = _ref(a[4]), _ref(a[5])
            if h is not None and o is not None:
                out.setdefault(h, []).append(o)
    return out
