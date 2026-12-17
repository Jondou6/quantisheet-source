"""Earthwork from traced grades (Dec 12).

Trace the grading plan's contours and spot elevations with the ordinary
takeoff tools - on a scan too, where the automatic Trade Takeoff can't
read the lines - and name each one by its surface and elevation:

    EG 812         an existing contour at 812 (a length / polyline)
    FG 814.5       a proposed (finished) contour at 814.5
    EG Spot 811.2  an existing spot elevation (a count)
    FG Spot 815    a proposed spot elevation
    Site Boundary  the area to work out (an area; "Limit of Work" and
                   "Limits of Grading" too). Without one: where both
                   surfaces are drawn.
    Pavement 10in  an area whose subgrade is that far under the finished
                   grade (a parking lot's section; "Subgrade", "Building
                   Pad", "Slab" too)

Existing / Proposed / Exist / Prop / OG / PG / Finish are understood as
well as EG / FG. The two surfaces are each worked out over a grid
(between the two nearest contours, weighted by distance) and compared
cell by cell:

    cut / fill (bank cubic yards), topsoil strip over the area, the fill
    needed once it shrinks as it's compacted, what's left to export or
    import, and the export's loose (swelled) yards for trucking.

The cut/fill map draws the grid on the sheet in shades of red (cut) and
blue (fill) as one group of markups that one Undo takes off.

Everything is a measurement of what was traced; the surfaces are only as
good as the contours behind them, so the report says how many were used.
"""
import math
import re

from . import annotate, takeoff
from .dmoney import c2 as _c2

CY = 27.0
_NUM = r"(-?\d{1,5}(?:\.\d+)?)"
_EX = r"(?:EG|EX|OG|EXIST(?:ING)?|EXISTING\s+GRADE|ORIGINAL)"
_PR = r"(?:FG|PG|PR|PROP(?:OSED)?|FIN(?:ISH(?:ED)?)?|DESIGN|PROPOSED\s+GRADE)"
_KIND = r"(?:\s*(?:GRADE|GR|CONTOUR|CONT|ELEV(?:ATION)?|EL)\b)?"
RE_EX = re.compile(r"^\s*" + _EX + _KIND + r"\s*(SPOT|SP|PT|POINT)?\b[\s:=@-]*"
                   + _NUM + r"\s*(?:'|FT)?\s*$", re.I)
RE_PR = re.compile(r"^\s*" + _PR + _KIND + r"\s*(SPOT|SP|PT|POINT)?\b[\s:=@-]*"
                   + _NUM + r"\s*(?:'|FT)?\s*$", re.I)
RE_BOUND = re.compile(r"^\s*(site\s+boundary|boundary|limits?\s+of\s+"
                      r"(?:work|grading|disturbance)|LOW|LOG|LOD)\b", re.I)
RE_SUB = re.compile(r"^\s*(pavement|paving|subgrade|building\s+pad|pad|"
                    r"slab|section)\b.*?(\d+(?:\.\d+)?)\s*(in|inch|inches|\"|"
                    r"ft|')\s*$", re.I)


class GradeError(ValueError):
    pass


def parse(name):
    """('existing'|'proposed', elevation, is_spot) for a grade name, or
    ('boundary', None, False), ('subgrade', depth_ft, False), or None."""
    s = str(name or "").strip()
    for which, rx in (("existing", RE_EX), ("proposed", RE_PR)):
        m = rx.match(s)
        if m:
            return which, float(m.group(2)), bool(m.group(1))
    if RE_BOUND.match(s):
        return "boundary", None, False
    m = RE_SUB.match(s)
    if m:
        d = float(m.group(2))
        return "subgrade", (d / 12.0 if m.group(3).lower() in
                            ("in", "inch", "inches", '"') else d), False
    return None


# ---- reading what was traced -------------------------------------------------

def _ft_per_pt(sc):
    return takeoff.FT_PER.get(sc.get("unit") or "ft", 1.0) / float(sc["ppu"])


def read(doc, pno):
    """What was traced on page `pno`, in feet from the page's top left:
    {existing: [[(x, y), ...], z], proposed, ex_spots: [(x, y, z)],
    pr_spots, boundary: [pts] | None, subgrade: [(pts, depth_ft, name)],
    ft_per_pt, unit, ignored: [names]}"""
    scales = annotate.read_scales(doc)
    vports = annotate.read_viewports(doc)
    page = doc.load_page(pno)
    out = {"existing": [], "proposed": [], "ex_spots": [], "pr_spots": [],
           "boundary": None, "subgrade": [], "ft_per_pt": None,
           "ignored": [], "page": pno}
    for a in annotate.iter_annots(page):
        subj = (a.info or {}).get("subject", "")
        if not subj.startswith(annotate.TAKEOFF + ":"):
            continue
        parts = (subj.split(":", 5) + [""] * 6)[:6]
        mtype, group = parts[1], parts[4]
        verts = [tuple(v) for v in (a.vertices or [])]
        if not verts:
            r = a.rect
            verts = [((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)]
        sc = annotate.scale_at(doc, pno, verts, scales, vports)
        if not sc:
            out["ignored"].append(group + " (no scale)")
            continue
        k = _ft_per_pt(sc)
        if out["ft_per_pt"] is None:
            out["ft_per_pt"] = k
        pts = [(x * k, y * k) for x, y in verts]
        got = parse(group)
        if got is None:
            continue
        what, z, spot = got
        if what in ("existing", "proposed"):
            if mtype == "count" or spot or len(pts) == 1:
                for x, y in pts:
                    out["ex_spots" if what == "existing" else
                        "pr_spots"].append((x, y, z))
            elif mtype in ("length", "area") and len(pts) >= 2:
                out[what].append([pts + ([pts[0]] if mtype == "area" else []),
                                  z])
        elif what == "boundary" and mtype == "area" and len(pts) >= 3:
            out["boundary"] = pts
        elif what == "subgrade" and mtype == "area" and len(pts) >= 3:
            out["subgrade"].append((pts, z, group))
    return out


def pages_with_grades(doc):
    """Pages with at least one EG / FG measurement."""
    got = []
    for pno, page in annotate.pages_of(doc):
        for a in annotate.iter_annots(page):
            subj = (a.info or {}).get("subject", "")
            if subj.startswith(annotate.TAKEOFF + ":"):
                g = (subj.split(":", 5) + [""] * 6)[4]
                p = parse(g)
                if p and p[0] in ("existing", "proposed"):
                    got.append(pno)
                    break
    return got


# ---- surfaces ----------------------------------------------------------------

def _samples(lines, spots, step):
    """Points along each contour about `step` apart, with its elevation:
    (xs, ys, zs, level index per point, levels)."""
    import numpy as np
    xs, ys, zs = [], [], []
    for pts, z in lines:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
            for i in range(n):
                t = i / n
                xs.append(x0 + (x1 - x0) * t)
                ys.append(y0 + (y1 - y0) * t)
                zs.append(z)
        xs.append(pts[-1][0])
        ys.append(pts[-1][1])
        zs.append(z)
    for x, y, z in spots:
        xs.append(x)
        ys.append(y)
        zs.append(z)
    return np.array(xs), np.array(ys), np.array(zs)


def surface(lines, spots, gx, gy, step):
    """Elevation at grid points (gx, gy) from contours and spots: between
    the two nearest distinct elevations, weighted by distance (a contour
    map read the way an estimator reads it by eye)."""
    import numpy as np
    xs, ys, zs = _samples(lines, spots, step)
    if not len(xs):
        return None
    levels = sorted(set(zs.tolist()))
    n = len(gx)
    best = np.full((n, 2), np.inf)
    bestz = np.zeros((n, 2))
    for z in levels:
        sel = zs == z
        lx, ly = xs[sel], ys[sel]
        d = np.full(n, np.inf)
        for i in range(0, n, 4000):
            dx = gx[i:i + 4000, None] - lx[None, :]
            dy = gy[i:i + 4000, None] - ly[None, :]
            d[i:i + 4000] = np.sqrt((dx * dx + dy * dy).min(axis=1))
        # keep the two nearest levels
        closer0 = d < best[:, 0]
        closer1 = ~closer0 & (d < best[:, 1])
        best[closer0, 1], bestz[closer0, 1] = best[closer0, 0], \
            bestz[closer0, 0]
        best[closer0, 0], bestz[closer0, 0] = d[closer0], z
        best[closer1, 1], bestz[closer1, 1] = d[closer1], z
    d0 = np.maximum(best[:, 0], 1e-6)
    d1 = best[:, 1]
    one = ~np.isfinite(d1)
    d1 = np.where(one, 1.0, np.maximum(d1, 1e-6))
    w0, w1 = 1.0 / d0, np.where(one, 0.0, 1.0 / d1)
    return (bestz[:, 0] * w0 + bestz[:, 1] * w1) / (w0 + w1)


def _inside(poly, gx, gy):
    """Even-odd point-in-polygon for many points at once."""
    import numpy as np
    inside = np.zeros(len(gx), bool)
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if y0 == y1:
            continue
        cross = ((y0 > gy) != (y1 > gy))
        xi = x0 + (gy - y0) * (x1 - x0) / (y1 - y0)
        inside ^= cross & (gx < xi)
    return inside


def _hull(pts):
    """Convex hull (monotone chain) of [(x, y)]."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def _area(poly):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1)
                   in zip(poly, poly[1:] + poly[:1]))) / 2.0


# ---- the earthwork -------------------------------------------------------------

def compute(traced, strip_in=0.0, shrink_pct=0.0, swell_pct=0.0,
            cell_ft=None):
    """Cut and fill between the traced surfaces. Returns a report dict;
    raises GradeError with what's missing."""
    import numpy as np
    ex_l, pr_l = traced["existing"], traced["proposed"]
    ex_s, pr_s = traced["ex_spots"], traced["pr_spots"]
    n_ex = len({z for _p, z in ex_l} | {z for *_q, z in ex_s})
    n_pr = len({z for _p, z in pr_l} | {z for *_q, z in pr_s})
    if n_ex < 2 and len(ex_s) < 3:
        raise GradeError("Trace at least two existing contours (named EG "
                         "and the elevation, e.g. EG 812) or three existing "
                         "spot elevations.")
    if n_pr < 1 or (n_pr < 2 and len(pr_s) < 3 and not pr_l):
        raise GradeError("Trace the proposed grades too (FG and the "
                         "elevation, e.g. FG 814.5).")
    if traced["boundary"]:
        area_poly = list(traced["boundary"])
    else:
        ex_pts = [q for p, _z in ex_l for q in p] + [(x, y) for x, y, _z
                                                    in ex_s]
        pr_pts = [q for p, _z in pr_l for q in p] + [(x, y) for x, y, _z
                                                    in pr_s]
        hx, hp = _hull(ex_pts), _hull(pr_pts)
        if len(hx) < 3 or len(hp) < 3:
            raise GradeError("Draw a Site Boundary area: the traced grades "
                             "don't cover an area by themselves.")
        area_poly = hx if _area(hx) < _area(hp) else hp
        other = hp if area_poly is hx else hx
        # where both are drawn: cells must be inside both hulls (below)
        traced = dict(traced, _other=other)
    total_sf = _area(area_poly)
    if total_sf <= 1:
        raise GradeError("The site boundary has no area.")
    cell = float(cell_ft or max(2.0, math.sqrt(total_sf / 8000.0)))
    xs = [p[0] for p in area_poly]
    ys = [p[1] for p in area_poly]
    gxs = np.arange(min(xs) + cell / 2, max(xs), cell)
    gys = np.arange(min(ys) + cell / 2, max(ys), cell)
    GX, GY = np.meshgrid(gxs, gys)
    gx, gy = GX.ravel(), GY.ravel()
    keep = _inside(area_poly, gx, gy)
    if traced.get("_other"):
        keep &= _inside(traced["_other"], gx, gy)
    if not keep.any():
        raise GradeError("No part of the site is inside the traced grades.")
    gx, gy = gx[keep], gy[keep]
    step = max(cell / 2.0, 0.5)
    ze = surface(ex_l, ex_s, gx, gy, step)
    zp = surface(pr_l, pr_s, gx, gy, step)
    strip_ft = max(0.0, float(strip_in or 0)) / 12.0
    sub = np.zeros(len(gx))
    sub_rows = []
    for pts, depth, name in traced["subgrade"]:
        inside = _inside(pts, gx, gy)
        sub = np.where(inside, np.maximum(sub, depth), sub)
        sub_rows.append({"name": name, "depth_in": _c2(depth * 12),
                         "area_sf": round(float(inside.sum()) * cell * cell)})
    top = ze - strip_ft
    bottom = zp - sub
    diff = top - bottom                      # + cut, - fill
    ca = cell * cell
    cut = float(np.clip(diff, 0, None).sum() * ca / CY)
    fill = float(np.clip(-diff, 0, None).sum() * ca / CY)
    area_sf = float(len(gx) * ca)
    strip_cy = area_sf * strip_ft / CY
    shrink = max(0.0, min(float(shrink_pct or 0), 60.0)) / 100.0
    swell = max(0.0, min(float(swell_pct or 0), 100.0)) / 100.0
    fill_bank = fill / (1.0 - shrink) if shrink < 1 else fill
    net = cut - fill_bank
    rep = {
        "area_sf": round(area_sf), "acres": round(area_sf / 43560.0, 3),
        "cell_ft": _c2(cell), "cells": int(len(gx)),
        "cut_cy": round(cut, 1), "fill_cy": round(fill, 1),
        "strip_in": _c2(strip_ft * 12), "strip_cy": round(strip_cy, 1),
        "shrink_pct": round(shrink * 100, 1),
        "swell_pct": round(swell * 100, 1),
        "fill_bank_cy": round(fill_bank, 1),
        "export_cy": round(max(net, 0.0), 1),
        "import_cy": round(max(-net, 0.0), 1),
        "export_loose_cy": round(max(net, 0.0) * (1 + swell), 1),
        "max_cut_ft": _c2(float(max(diff.max(), 0.0))),
        "max_fill_ft": _c2(float(max(-diff.min(), 0.0))),
        "existing_levels": n_ex, "proposed_levels": n_pr,
        "existing_spots": len(ex_s), "proposed_spots": len(pr_s),
        "subgrade": sub_rows, "boundary": bool(traced["boundary"]),
        "page": traced.get("page", 0),
        "_grid": {"x": gx, "y": gy, "d": diff, "cell": cell,
                  "ft_per_pt": traced.get("ft_per_pt")},
    }
    return rep


def summary_lines(rep):
    """The report as lines of text (the window and the copy)."""
    s = [f"Site: {rep['area_sf']:,} sf ({rep['acres']} acres), "
         f"{rep['cells']:,} cells of {rep['cell_ft']} ft"
         + ("" if rep["boundary"] else " (where both surfaces are drawn)"),
         f"Cut: {rep['cut_cy']:,.1f} cy    Fill: {rep['fill_cy']:,.1f} cy "
         "(bank)",
         f"Deepest cut {rep['max_cut_ft']} ft, deepest fill "
         f"{rep['max_fill_ft']} ft"]
    if rep["strip_in"]:
        s.append(f"Topsoil strip {rep['strip_in']} in: "
                 f"{rep['strip_cy']:,.1f} cy (taken off before cut and "
                 "fill)")
    for r in rep["subgrade"]:
        s.append(f"{r['name']}: subgrade {r['depth_in']} in under finished "
                 f"grade over {r['area_sf']:,} sf")
    if rep["shrink_pct"]:
        s.append(f"Fill with {rep['shrink_pct']}% shrinkage: "
                 f"{rep['fill_bank_cy']:,.1f} cy of cut needed")
    if rep["export_cy"]:
        s.append(f"Export: {rep['export_cy']:,.1f} cy bank"
                 + (f", {rep['export_loose_cy']:,.1f} cy loose at "
                    f"{rep['swell_pct']}% swell" if rep["swell_pct"]
                    else ""))
    elif rep["import_cy"]:
        s.append(f"Import: {rep['import_cy']:,.1f} cy")
    else:
        s.append("Balanced: no import or export")
    s.append(f"From {rep['existing_levels']} existing and "
             f"{rep['proposed_levels']} proposed elevations "
             f"({rep['existing_spots']} and {rep['proposed_spots']} spots)")
    return s


def estimate_lines(rep):
    """Lines for Estimate (estimate_lines.new_line kwargs)."""
    out = [dict(desc="Earthwork: cut (from traced grades)",
                qty=rep["cut_cy"], unit="cy", code="31 23 16"),
           dict(desc="Earthwork: fill (from traced grades)",
                qty=rep["fill_bank_cy"], unit="cy", code="31 23 23")]
    if rep["strip_cy"]:
        out.insert(0, dict(desc="Topsoil strip", qty=rep["strip_cy"],
                           unit="cy", code="31 14 13"))
    if rep["export_cy"]:
        out.append(dict(desc="Haul off excess (loose)",
                        qty=rep["export_loose_cy"] or rep["export_cy"],
                        unit="cy", code="31 23 23"))
    if rep["import_cy"]:
        out.append(dict(desc="Import fill", qty=rep["import_cy"], unit="cy",
                        code="31 23 23"))
    return [x for x in out if float(x["qty"]) > 0]


# ---- the cut / fill map ------------------------------------------------------

BINS = [(-1e9, -3.0, (0.05, 0.25, 0.75)), (-3.0, -1.0, (0.3, 0.55, 0.95)),
        (-1.0, -0.1, (0.7, 0.82, 1.0)), (0.1, 1.0, (1.0, 0.78, 0.72)),
        (1.0, 3.0, (0.95, 0.45, 0.35)), (3.0, 1e9, (0.75, 0.1, 0.1))]
MAP_SUBJECT = "Cut/Fill Map"
LEGEND = ("Fill over 3 ft", "Fill 1-3 ft", "Fill under 1 ft",
          "Cut under 1 ft", "Cut 1-3 ft", "Cut over 3 ft")


def map_ops(rep):
    """add_polygon payloads (page coordinates) for the cut/fill map: each
    row's run of cells in one shade becomes one box. Cells within 0.1 ft
    of grade are left clear."""
    g = rep["_grid"]
    k = g["ft_per_pt"]
    if not k:
        return []
    cell = g["cell"]
    rows = {}
    for x, y, cutd in zip(g["x"].tolist(), g["y"].tolist(),
                          g["d"].tolist()):
        # cutd > 0: cut (existing above proposed); < 0: fill
        b = None
        for i, (lo, hi, _c) in enumerate(BINS):
            if lo <= cutd < hi:
                b = i
                break
        if b is None:
            continue
        rows.setdefault(int(math.floor(y / cell)), []).append((x, b))
    ops = []
    for ry, cells in rows.items():
        cells.sort()
        run = None
        for x, b in cells:
            if run and run[2] == b and abs(x - run[1] - cell) < cell * 0.01:
                run[1] = x
                continue
            if run:
                ops.append((run, ry))
            run = [x, x, b]
        if run:
            ops.append((run, ry))
    out = []
    for (x0, x1, b), ry in ops:
        y = (ry + 0.5) * cell
        l, r = (x0 - cell / 2) / k, (x1 + cell / 2) / k
        t, btm = (y - cell / 2) / k, (y + cell / 2) / k
        col = list(BINS[b][2])
        out.append({"pts": [[l, t], [r, t], [r, btm], [l, btm]],
                    "color": col, "fill": col, "width": 0,
                    "subject": MAP_SUBJECT, "content": LEGEND[b]})
    return out
