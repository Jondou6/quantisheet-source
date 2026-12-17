"""Clash detection between building models (Dec 12, Jon: "build all" -
what model coordination programs do: find where the
ductwork runs through a beam before it's built).

    models = [load(path_a), load(path_b)]   (or one model twice)
    hits = run(model_a, model_b, cats_a, cats_b, tolerance_ft=0,
               clearance_ft=0)
    to_csv(hits, path); to_bcf(hits, path)  (BCF 2.1: the model
                                             coordination programs
                                             open it)

Each element's shape is placed in the building (its placement chain) as
triangles: extrusions as prisms of their outline (parametric steel shapes
by their outline box), closed meshes as they are, pipes as square tubes.
Elements whose boxes meet are tested face against face (the separating
axis test for two triangles); an element wholly inside another (a pipe
stub inside a wall) is found by a ray from one of its corners.

* hard clash: the shapes cut into each other by more than the tolerance
  (faces that only touch - a beam sitting on a column - aren't clashes);
* clearance clash (when a clearance is given): the shapes don't touch,
  but their boxes are closer than the clearance.

A door or window and the wall it sits in, an opening and its host, and an
element and itself (one model checked against itself) are never reported.
Curved surfaces (IfcAdvancedBrep) and revolved solids aren't read; such an
element is listed as "not checked". Pure Python: runs on the web too.
"""
import csv
import io
import math
import uuid
import zipfile
from datetime import datetime, timezone

from . import ifcgeom as ig
from . import ifcmodel as im
from .dmoney import c2 as _c2

_ref = ig._ref
_arg = ig._arg
_f = ig._f

# ----------------------------------------------------------------- matrices
# 4x4 as 12 numbers: rows (r0 r1 r2 | t) - x' = R x + t


def _ident():
    return (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0)


def _mul(a, b):
    """a then b: (a * b)(x) = a(b(x))."""
    out = []
    for r in range(3):
        row = a[r * 4:r * 4 + 4]
        for c in range(3):
            out.append(row[0] * b[c] + row[1] * b[4 + c] + row[2] * b[8 + c])
        out.append(row[0] * b[3] + row[1] * b[7] + row[2] * b[11] + row[3])
    return tuple(out)


def _apply(m, p):
    x, y = p[0], p[1]
    z = p[2] if len(p) > 2 else 0.0
    return (m[0] * x + m[1] * y + m[2] * z + m[3],
            m[4] * x + m[5] * y + m[6] * z + m[7],
            m[8] * x + m[9] * y + m[10] * z + m[11])


def _from_axes(origin, x, y, z, s=1.0):
    return (x[0] * s, y[0] * s, z[0] * s, origin[0],
            x[1] * s, y[1] * s, z[1] * s, origin[1],
            x[2] * s, y[2] * s, z[2] * s, origin[2])


def _axis2(ents, r):
    """An IfcAxis2Placement3D / 2D as a matrix."""
    e = ents.get(_ref(r))
    if not e:
        return _ident()
    o = ig._point(ents, _arg(e[1], 0)) or (0.0, 0.0, 0.0)
    o = tuple(o) + (0.0,) * (3 - len(o))
    if e[0] == "IFCAXIS2PLACEMENT2D":
        x = ig._vec(ents, _arg(e[1], 1), (1.0, 0.0, 0.0))
        x = (x[0], x[1], 0.0)
        return _from_axes(o, x, (-x[1], x[0], 0.0), (0.0, 0.0, 1.0))
    x, y, z = ig._axes(ents, r)
    return _from_axes(o, x, y, z)


def _operator(ents, r):
    """IfcCartesianTransformationOperator3D (uniform scale) as a matrix."""
    e = ents.get(_ref(r))
    if not e:
        return _ident()
    a = e[1]
    x = ig._vec(ents, _arg(a, 0), (1.0, 0.0, 0.0))
    z = ig._vec(ents, _arg(a, 4), (0.0, 0.0, 1.0))
    y = ig._vec(ents, _arg(a, 1), ig._cross(z, x))
    o = ig._point(ents, _arg(a, 2)) or (0.0, 0.0, 0.0)
    o = tuple(o) + (0.0,) * (3 - len(o))
    s = _f(_arg(a, 3)) or 1.0
    return _from_axes(o, x, y, z, s)


def placement(ents, r, depth=0, memo=None):
    """IfcLocalPlacement chain as one matrix."""
    memo = {} if memo is None else memo
    rid = _ref(r)
    if rid in memo:
        return memo[rid]
    e = ents.get(rid)
    if not e or e[0] != "IFCLOCALPLACEMENT" or depth > 40:
        return _ident()
    parent = placement(ents, _arg(e[1], 0), depth + 1, memo) \
        if _arg(e[1], 0) is not None else _ident()
    m = _mul(parent, _axis2(ents, _arg(e[1], 1)))
    memo[rid] = m
    return m


# ------------------------------------------------------------ outlines

def _outline(ents, r):
    """A profile's outline as 2D points, in its own placement."""
    e = ents.get(_ref(r))
    if not e:
        return None
    t, a = e
    pm = _axis2(ents, _arg(a, 2)) if t not in (
        "IFCARBITRARYCLOSEDPROFILEDEF", "IFCARBITRARYPROFILEDEFWITHVOIDS",
        "IFCDERIVEDPROFILEDEF", "IFCCOMPOSITEPROFILEDEF") else _ident()
    if t in ("IFCARBITRARYCLOSEDPROFILEDEF", "IFCARBITRARYPROFILEDEFWITHVOIDS"):
        pts = ig.curve_points(ents, _arg(a, 2))
        if not pts:
            return None
        if len(pts) > 2 and ig._close(pts[0], pts[-1]):
            pts = pts[:-1]
        return [(p[0], p[1]) for p in pts]
    if t in ("IFCCIRCLEPROFILEDEF", "IFCCIRCLEHOLLOWPROFILEDEF",
             "IFCELLIPSEPROFILEDEF"):
        r1 = _f(_arg(a, 3)) or 0.0
        r2 = (_f(_arg(a, 4)) or r1) if t == "IFCELLIPSEPROFILEDEF" else r1
        pts = [(r1 * math.cos(2 * math.pi * k / 16),
                r2 * math.sin(2 * math.pi * k / 16)) for k in range(16)]
    elif t == "IFCDERIVEDPROFILEDEF":
        return _outline(ents, _arg(a, 2))
    elif t == "IFCCOMPOSITEPROFILEDEF":
        allp = [p for x in (_arg(a, 2) or []) for p in (_outline(ents, x)
                                                        or [])]
        if not allp:
            return None
        xs, ys = [p[0] for p in allp], [p[1] for p in allp]
        return [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)),
                (min(xs), max(ys))]
    else:
        p = ig.profile(ents, r)
        if not p:
            return None
        hx, hy = p["x"] / 2, p["y"] / 2
        pts = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
        if t == "IFCLSHAPEPROFILEDEF":            # an L is drawn from its
            pts = [(q[0] + hx, q[1] + hy) for q in pts]   # corner, not centre
    return [tuple(_apply(pm, q)[:2]) for q in pts]


def _prism(pts2d, m, d, dirv):
    """Triangles of an outline extruded by d along dirv, placed by m."""
    n = len(pts2d)
    if n < 3:
        return []
    lo = [_apply(m, (p[0], p[1], 0.0)) for p in pts2d]
    off = (dirv[0] * d, dirv[1] * d, dirv[2] * d)
    hi = [_apply(m, (p[0] + off[0], p[1] + off[1], off[2])) for p in pts2d]
    tris = []
    for i in range(1, n - 1):
        tris.append((lo[0], lo[i + 1], lo[i]))
        tris.append((hi[0], hi[i], hi[i + 1]))
    for i in range(n):
        j = (i + 1) % n
        tris.append((lo[i], lo[j], hi[j]))
        tris.append((lo[i], hi[j], hi[i]))
    return tris


def _tube(pts, rad, m):
    tris = []
    for i in range(len(pts) - 1):
        a = tuple(pts[i]) + (0.0,) * (3 - len(pts[i]))
        b = tuple(pts[i + 1]) + (0.0,) * (3 - len(pts[i + 1]))
        d = [b[k] - a[k] for k in range(3)]
        ln = math.sqrt(sum(c * c for c in d))
        if ln < 1e-9:
            continue
        z = tuple(c / ln for c in d)
        x = ig._cross(z, (0.0, 0.0, 1.0) if abs(z[2]) < 0.9 else
                      (1.0, 0.0, 0.0))
        xl = math.sqrt(sum(c * c for c in x))
        x = tuple(c / xl for c in x)
        y = ig._cross(z, x)
        seg = _from_axes(a, x, y, z)
        sq = [(-rad, -rad), (rad, -rad), (rad, rad), (-rad, rad)]
        tris.extend(_prism(sq, _mul(m, seg), ln, (0.0, 0.0, 1.0)))
    return tris


def _item_tris(ents, r, m, depth=0):
    """World triangles of one shape item, or None if it can't be read."""
    e = ents.get(_ref(r))
    if not e or depth > 8:
        return None
    t, a = e
    if t in ("IFCEXTRUDEDAREASOLID", "IFCEXTRUDEDAREASOLIDTAPERED"):
        pts = _outline(ents, _arg(a, 0))
        d = _f(_arg(a, 3))
        if not pts or d is None:
            return None
        pm = _mul(m, _axis2(ents, _arg(a, 1)))
        dirv = ig._vec(ents, _arg(a, 2), (0.0, 0.0, 1.0))
        return _prism(pts, pm, d, dirv)
    if t in ("IFCFACETEDBREP", "IFCFACETEDBREPWITHVOIDS"):
        tris = ig._brep_tris(ents, _arg(a, 0))
    elif t in ("IFCTRIANGULATEDFACESET", "IFCPOLYGONALFACESET"):
        tris = ig._faceset_tris(ents, t, a)
    elif t in ("IFCSHELLBASEDSURFACEMODEL", "IFCFACEBASEDSURFACEMODEL"):
        tris = []
        for s in (_arg(a, 0) or []):
            got = ig._brep_tris(ents, s)
            if got is None:
                return None
            tris.extend(got)
    elif t == "IFCSWEPTDISKSOLID":
        pts = ig.curve_points(ents, _arg(a, 0))
        return _tube(pts, _f(_arg(a, 1)) or 0.0, m) if pts else None
    elif t in ("IFCBOOLEANCLIPPINGRESULT", "IFCBOOLEANRESULT"):
        first = _item_tris(ents, _arg(a, 1), m, depth + 1)
        if first is not None and isinstance(_arg(a, 0), tuple) and \
                _arg(a, 0)[1] == "UNION":
            first = first + (_item_tris(ents, _arg(a, 2), m, depth + 1) or [])
        return first
    elif t == "IFCBOUNDINGBOX":
        c = ig._point(ents, _arg(a, 0)) or (0.0, 0.0, 0.0)
        dx, dy, dz = (_f(_arg(a, i)) or 0.0 for i in (1, 2, 3))
        return _prism([(c[0], c[1]), (c[0] + dx, c[1]), (c[0] + dx, c[1] + dy),
                       (c[0], c[1] + dy)], _mul(m, _from_axes(
                           (0.0, 0.0, c[2] if len(c) > 2 else 0.0),
                           (1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))), dz,
                      (0.0, 0.0, 1.0))
    else:
        return None
    if tris is None:
        return None
    return [tuple(_apply(m, p) for p in tri) for tri in tris]


def _rep_tris(ents, rep_ref, m, depth=0):
    rep = ents.get(_ref(rep_ref))
    if not rep or depth > 4:
        return None
    out, ok = [], False
    for it in (_arg(rep[1], 3) or []):
        ie = ents.get(_ref(it))
        if not ie:
            continue
        if ie[0] == "IFCMAPPEDITEM":
            src = ents.get(_ref(_arg(ie[1], 0)))
            if not src:
                continue
            mm = _mul(_mul(m, _operator(ents, _arg(ie[1], 1))),
                      _axis2(ents, _arg(src[1], 0)))
            got = _rep_tris(ents, _arg(src[1], 1), mm, depth + 1)
        else:
            got = _item_tris(ents, it, m)
        if got:
            out.extend(got)
            ok = True
    return out if ok else None


# ------------------------------------------------------------------ models

class Model:
    """A model's elements placed in the building: .elements = [{id, guid,
    name, category, type, storey, tris, box}], .ft (feet per unit),
    .skipped [names not read], .pairs_ok (host/filling pairs)."""

    def __init__(self, path, text=None, label=None):
        text = text if text is not None else im.load(path)
        ents = im.parse(text)
        self.path, self.label = path, label or path
        self.ft = float(im._units(ents)[1])
        types, storeys = im._types(ents), im._storeys(ents)
        memo = {}
        self.elements, self.skipped = [], []
        # door/window <-> opening <-> wall: never a clash with each other
        hosts = {}
        for _i, (t, a) in ents.items():
            if t == "IFCRELVOIDSELEMENT" and len(a) >= 6:
                hosts.setdefault(_ref(a[5]), set()).add(_ref(a[4]))
        self.related = set()
        for _i, (t, a) in ents.items():
            if t == "IFCRELFILLSELEMENT" and len(a) >= 6:
                filler, opening = _ref(a[5]), _ref(a[4])
                for h in hosts.get(opening, ()):
                    self.related.add(frozenset((filler, h)))
            if t in ("IFCRELAGGREGATES", "IFCRELNESTS") and len(a) >= 6:
                whole = _ref(a[4])
                for p in (a[5] if isinstance(a[5], list) else []):
                    self.related.add(frozenset((whole, _ref(p))))
        for eid in sorted(ents):
            t, a = ents[eid]
            if t not in im.CLASSES or t == "IFCSPACE":
                continue
            cat = im.CLASSES[t][0]
            m = placement(ents, _arg(a, 5), memo=memo)
            reps = ig._reps(ents, eid)
            body = reps.get("body") or next(
                (r for k, r in reps.items()
                 if k not in ("axis", "box", "footprint", "annotation")),
                None)
            tris = _rep_tris(ents, body, m) if body is not None else None
            if not tris and "box" in reps:
                tris = _rep_tris(ents, reps["box"], m)
            name = ig._arg(a, 2) if isinstance(ig._arg(a, 2), str) else ""
            el = {"id": eid, "guid": a[0] if a and isinstance(a[0], str)
                  else "", "name": name, "category": cat,
                  "type": types.get(eid) or "", "storey": storeys.get(eid, "")}
            if not tris:
                if body is not None or reps:
                    self.skipped.append(name or cat)
                continue
            xs = [p[0] for tri in tris for p in tri]
            ys = [p[1] for tri in tris for p in tri]
            zs = [p[2] for tri in tris for p in tri]
            el["tris"] = tris
            el["box"] = (min(xs), min(ys), min(zs), max(xs), max(ys),
                         max(zs))
            self.elements.append(el)

    def categories(self):
        seen = []
        for e in self.elements:
            if e["category"] not in seen:
                seen.append(e["category"])
        return seen


def load(path, text=None, label=None):
    return Model(path, text, label)


# --------------------------------------------------------------- geometry

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _tri_overlap(t1, t2, eps=1e-9):
    """True when two triangles meet (the separating axis test: face normals
    and edge cross products)."""
    e1 = [_sub(t1[1], t1[0]), _sub(t1[2], t1[1]), _sub(t1[0], t1[2])]
    e2 = [_sub(t2[1], t2[0]), _sub(t2[2], t2[1]), _sub(t2[0], t2[2])]
    axes = [ig._cross(e1[0], e1[1]), ig._cross(e2[0], e2[1])]
    for a in e1:
        for b in e2:
            axes.append(ig._cross(a, b))
    for ax in axes:
        ln = math.sqrt(_dot(ax, ax))
        if ln < 1e-12:
            continue
        ax = (ax[0] / ln, ax[1] / ln, ax[2] / ln)
        p1 = [_dot(ax, p) for p in t1]
        p2 = [_dot(ax, p) for p in t2]
        if min(max(p1), max(p2)) - max(min(p1), min(p2)) < -eps:
            return False
    return True


def _tbox(t):
    return (min(p[0] for p in t), min(p[1] for p in t), min(p[2] for p in t),
            max(p[0] for p in t), max(p[1] for p in t), max(p[2] for p in t))


def _boxes_meet(a, b, pad=0.0):
    return all(a[i] - pad <= b[i + 3] and b[i] - pad <= a[i + 3]
               for i in range(3))


def _inside(p, tris):
    """Point inside a closed mesh: a ray along a slightly skewed x crosses
    its faces an odd number of times."""
    d = (1.0, 1e-4, 2e-4)
    n = 0
    for a, b, c in tris:
        e1, e2 = _sub(b, a), _sub(c, a)
        h = ig._cross(d, e2)
        det = _dot(e1, h)
        if abs(det) < 1e-14:
            continue
        s = _sub(p, a)
        u = _dot(s, h) / det
        if u < 0 or u > 1:
            continue
        q = ig._cross(s, e1)
        v = _dot(d, q) / det
        if v < 0 or u + v > 1:
            continue
        if _dot(e2, q) / det > 1e-9:
            n += 1
    return n % 2 == 1


def _gap(a, b):
    """The distance between two boxes (0 when they meet)."""
    d = [max(0.0, a[i] - b[i + 3], b[i] - a[i + 3]) for i in range(3)]
    return math.sqrt(sum(x * x for x in d))


def hard(ea, eb, eps):
    """Do two placed elements cut into each other? (meeting point or
    None)."""
    box = tuple(max(ea["box"][i], eb["box"][i]) for i in range(3)) + \
        tuple(min(ea["box"][i + 3], eb["box"][i + 3]) for i in range(3))
    # shapes that only touch (a beam on a column, a wall on a slab) share
    # a face: their common box is flat - not a clash, nor one cut in by
    # less than the tolerance
    if min(box[i + 3] - box[i] for i in range(3)) <= eps:
        return None
    ta = [t for t in ea["tris"] if _boxes_meet(_tbox(t), box, eps)]
    tb = [t for t in eb["tris"] if _boxes_meet(_tbox(t), box, eps)]
    tbb = [(t, _tbox(t)) for t in tb]
    for t1 in ta:
        b1 = _tbox(t1)
        for t2, b2 in tbb:
            if _boxes_meet(b1, b2) and _tri_overlap(t1, t2):
                return tuple((box[i] + box[i + 3]) / 2 for i in range(3))
    # wholly inside the other (no faces cross)
    for inner, outer in ((ea, eb), (eb, ea)):
        b = inner["box"]
        if all(outer["box"][i] <= b[i] and b[i + 3] <= outer["box"][i + 3]
               for i in range(3)):
            p = inner["tris"][0][0]
            if _inside(p, outer["tris"]):
                return tuple((b[i] + b[i + 3]) / 2 for i in range(3))
    return None


def run(ma, mb, cats_a=None, cats_b=None, tolerance_ft=0.0,
        clearance_ft=0.0, limit=5000):
    """Clashes between model A's elements (of cats_a) and model B's (of
    cats_b). Each: {"kind": "hard" | "clearance", "a", "b" (element
    dicts without their triangles), "point" (ft), "distance" (ft, 0 for
    hard), "storey"}. mb may be ma (one model checked against itself)."""
    same = mb is ma
    k = 1.0 / ma.ft if ma.ft else 1.0          # ft -> model a units
    kb = mb.ft / ma.ft if ma.ft else 1.0       # model b units -> model a
    eps = max(tolerance_ft * k, 1e-6 / (ma.ft or 1))
    clear = clearance_ft * k
    A = [e for e in ma.elements if not cats_a or e["category"] in cats_a]
    B = [e for e in mb.elements if not cats_b or e["category"] in cats_b]
    if kb != 1.0:
        B = [dict(e, box=tuple(c * kb for c in e["box"]),
                  tris=[tuple(tuple(c * kb for c in p) for p in t)
                        for t in e["tris"]]) for e in B]
    pad = max(clear, 0.0)
    # sweep along x
    ev = sorted([(e["box"][0] - pad, 0, i) for i, e in enumerate(A)] +
                [(e["box"][0] - pad, 1, i) for i, e in enumerate(B)])
    active = ([], [])
    out, seen = [], set()
    for x, side, i in ev:
        e = (A, B)[side][i]
        for lst in active:
            lst[:] = [j for j in lst
                      if (A, B)[lst is active[1]][j]["box"][3] + pad >= x]
        for j in active[1 - side]:
            o = (A, B)[1 - side][j]
            ea, eb = (e, o) if side == 0 else (o, e)
            if same:
                if ea["id"] == eb["id"]:
                    continue
                key = frozenset((ea["id"], eb["id"]))
                if key in seen or key in ma.related:
                    continue
                seen.add(key)
            elif frozenset((ea["id"], eb["id"])) in ma.related:
                continue
            if not _boxes_meet(ea["box"], eb["box"], pad):
                continue
            pt = hard(ea, eb, eps) if _boxes_meet(ea["box"], eb["box"]) \
                else None
            if pt is not None:
                kind, dist = "hard", 0.0
            elif clear > 0 and _gap(ea["box"], eb["box"]) <= clear:
                kind, dist = "clearance", _gap(ea["box"], eb["box"])
                bx = ea["box"]
                pt = tuple((bx[n] + bx[n + 3] + eb["box"][n] +
                            eb["box"][n + 3]) / 4 for n in range(3))
            else:
                continue
            strip = {kk: v for kk, v in ea.items() if kk != "tris"}
            stripb = {kk: v for kk, v in eb.items() if kk != "tris"}
            out.append({"kind": kind, "a": strip, "b": stripb,
                        "point": tuple(c * ma.ft for c in pt),
                        "distance": dist * ma.ft,
                        "storey": ea["storey"] or eb["storey"]})
            if len(out) >= limit:
                return out
        active[side].append(i)
    return out


def summary(hits):
    """Counts by category pair: [(cat a, cat b, hard, clearance)]."""
    by = {}
    for h in hits:
        k = (h["a"]["category"], h["b"]["category"])
        c = by.setdefault(k, [0, 0])
        c[0 if h["kind"] == "hard" else 1] += 1
    return [(a, b, n[0], n[1]) for (a, b), n in sorted(by.items())]


def label(e):
    return " - ".join(x for x in (e["category"], e["type"] or e["name"]) if x)


def to_csv(hits, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["#", "Kind", "Storey", "Element A", "A name", "A IFC GUID",
                    "Element B", "B name", "B IFC GUID", "X (ft)", "Y (ft)",
                    "Z (ft)", "Gap (in)"])
        for n, h in enumerate(hits, 1):
            w.writerow([n, h["kind"], h["storey"], label(h["a"]),
                        h["a"]["name"], h["a"]["guid"], label(h["b"]),
                        h["b"]["name"], h["b"]["guid"]] +
                       [f"{_c2(c):.2f}" for c in h["point"]] +
                       [f"{h['distance'] * 12:.1f}"])
    return path


def _x(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def to_bcf(hits, path, project="", author="QuantiSheet"):
    """A BCF 2.1 file (.bcfzip): one topic per clash, its two elements
    selected by IFC GUID and a camera looking at the spot (metres, as BCF
    wants). Opened by Model Cloud and other BCF-reading
    coordination programs."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    m = 0.3048
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bcf.version", '<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<Version VersionId="2.1"><DetailedVersion>2.1'
                   '</DetailedVersion></Version>\n')
        pid = str(uuid.uuid4())
        z.writestr("project.bcfp", '<?xml version="1.0" encoding="UTF-8"?>\n'
                   f'<ProjectExtension><Project ProjectId="{pid}"><Name>'
                   f'{_x(project or "Clashes")}</Name></Project>'
                   '<ExtensionSchema></ExtensionSchema></ProjectExtension>\n')
        for n, h in enumerate(hits, 1):
            tid, vid = str(uuid.uuid4()), str(uuid.uuid4())
            title = (f"Clash {n}: {label(h['a'])} / {label(h['b'])}")[:250]
            desc = (f"{'Hard clash' if h['kind'] == 'hard' else 'Clearance'}"
                    f" between {h['a']['name'] or label(h['a'])} and "
                    f"{h['b']['name'] or label(h['b'])}"
                    + (f" on {h['storey']}" if h["storey"] else "") + ".")
            z.writestr(f"{tid}/markup.bcf",
                       '<?xml version="1.0" encoding="UTF-8"?>\n<Markup>'
                       f'<Topic Guid="{tid}" TopicType="Clash" '
                       'TopicStatus="Open">'
                       f'<Title>{_x(title)}</Title>'
                       f'<CreationDate>{now}</CreationDate>'
                       f'<CreationAuthor>{_x(author)}</CreationAuthor>'
                       f'<Description>{_x(desc)}</Description></Topic>'
                       f'<Viewpoints Guid="{vid}"><Viewpoint>viewpoint.bcfv'
                       '</Viewpoint></Viewpoints></Markup>\n')
            px, py, pz = (c * m for c in h["point"])
            comps = "".join(
                f'<Component IfcGuid="{_x(e["guid"])}" />'
                for e in (h["a"], h["b"]) if e.get("guid"))
            z.writestr(f"{tid}/viewpoint.bcfv",
                       '<?xml version="1.0" encoding="UTF-8"?>\n'
                       f'<VisualizationInfo Guid="{vid}"><Components>'
                       f'<Selection>{comps}</Selection>'
                       '<Visibility DefaultVisibility="true" /></Components>'
                       '<PerspectiveCamera><CameraViewPoint>'
                       f'<X>{px + 4:.3f}</X><Y>{py - 4:.3f}</Y>'
                       f'<Z>{pz + 3:.3f}</Z></CameraViewPoint>'
                       '<CameraDirection><X>-0.625</X><Y>0.625</Y>'
                       '<Z>-0.469</Z></CameraDirection><CameraUpVector>'
                       '<X>0</X><Y>0</Y><Z>1</Z></CameraUpVector>'
                       '<FieldOfView>60</FieldOfView></PerspectiveCamera>'
                       '</VisualizationInfo>\n')
    return path


def plain(hits):
    """JSON-safe rows for the web page."""
    return [{"n": n, "kind": h["kind"], "storey": h["storey"],
             "a": label(h["a"]), "a_name": h["a"]["name"],
             "b": label(h["b"]), "b_name": h["b"]["name"],
             "point": [_c2(c) for c in h["point"]],
             "gap_in": round(h["distance"] * 12, 1)}
            for n, h in enumerate(hits, 1)]


def report_text(hits):
    buf = io.StringIO()
    for a, b, nh, nc in summary(hits):
        buf.write(f"{a} / {b}: {nh} hard" + (f", {nc} clearance" if nc
                                             else "") + "\n")
    return buf.getvalue()
