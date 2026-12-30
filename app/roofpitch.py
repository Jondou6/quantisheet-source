"""Read the roof pitch from the plan (gap 39, Dec 30 2026).

A roof plan writes each plane's pitch on it: "4/12", "6:12", "1/4" / 12",
"6 IN 12", usually with a slope arrow. Roof Plan Takeoff used to make
the person type each pitch; this reads it instead:

    pitch_in(page, pts) -> (rise, why)
        the pitch label inside a drawn facet (pts in page, unrotated
        coordinates, like the markup's vertices). Several different
        labels inside: the one nearest the middle, and why says so. None
        inside: (None, why).
    read(doc, pno, items, overwrite=False) -> [(item, roof data, why)]
        roof data for each roof area on the page that has no pitch (or
        every one with overwrite): its own roof dict with "pitch" filled
        in, "facet" (or "lowslope" under 2:12) when it had no roof type
        yet. Then the slope lines tagged on the page (rake, step
        flashing, hips and valleys) take the pitch of the facets they
        run along: one for a rake, both sides ("6,8") for a hip or
        valley.

Nothing here imports Qt. The quantities themselves (slope factor,
squares, the roof's assembly) come from roof.py as before: a pitch read
here is the same as one typed.
"""
import math

from . import roof

LOW_SLOPE = 2.0          # under 2:12 is a low-slope roof


def _labels(page):
    """[(rise, (x, y))] in page (unrotated) coordinates."""
    from . import tradetakeoff as tt
    # the page's text is read in page (unrotated) coordinates, like the
    # markups' vertices
    return [(float(v), (float(c[0]), float(c[1])))
            for v, c in tt.pitch_labels(page)
            if v is not None and 0 <= v <= roof.MAX_PITCH]


def _inside(pt, poly):
    from . import tradetakeoff as tt
    return tt._inside(pt, poly)


def _mid(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def _fmt(v):
    return f"{v:g}"


def pitch_in(page, pts, labels=None):
    if not pts or len(pts) < 3:
        return None, "not an area"
    labels = _labels(page) if labels is None else labels
    ins = [(v, c) for v, c in labels if _inside(c, pts)]
    if not ins:
        return None, "no pitch label inside it"
    vals = sorted({v for v, _c in ins})
    if len(vals) == 1:
        return vals[0], f"{_fmt(vals[0])}/12 written inside it"
    m = _mid(pts)
    v, _c = min(ins, key=lambda vc: math.dist(vc[1], m))
    return v, (f"{len(vals)} pitches written inside it ("
               + ", ".join(_fmt(x) + "/12" for x in vals)
               + f"); the one nearest the middle, {_fmt(v)}/12, is used - "
               "split the facet if it has more than one plane")


def _vertices(page, item):
    from . import annotate
    found = annotate.find_annots(page, item["ref"]) if item.get("ref") \
        else None
    if not found:
        return None
    return [(float(p[0]), float(p[1])) for p in (found[0].vertices or [])]


def _seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 <= 0:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def _edge_dist(p, poly):
    return min(_seg_dist(p, a, b) for a, b in zip(poly, poly[1:] + poly[:1]))


def read(doc, pno, items, overwrite=False):
    page = doc[pno]
    labels = _labels(page)
    out = []
    facets = []                       # (pts, rise) for the slope lines
    for it in items:
        if it.get("page") != pno or it.get("type") != "area":
            continue
        r = dict(it.get("roof") or {})
        if r and r.get("type") not in roof.AREA_TYPES:
            continue
        pts = _vertices(page, it)
        if not pts:
            continue
        had = roof.parse_pitch(roof._first(r.get("pitch"))) \
            if r.get("pitch") else None
        if had is not None and not overwrite:
            facets.append((pts, had))
            continue
        v, why = pitch_in(page, pts, labels)
        if v is None:
            out.append((it, None, why))
            continue
        if not r:
            r = {"type": "lowslope" if v < LOW_SLOPE else "facet",
                 "sheet": "plan"}
        r["pitch"] = _fmt(v)
        facets.append((pts, v))
        out.append((it, r, why))
    if not facets:
        return out
    # slope lines: the facets each one runs along
    for it in items:
        if it.get("page") != pno or it.get("type") != "length":
            continue
        r = dict(it.get("roof") or {})
        t = r.get("type")
        if t not in roof.LINE_TYPES or roof.run_of(r) == "level":
            continue
        if r.get("pitch") and not overwrite:
            continue
        pts = _vertices(page, it)
        if not pts or len(pts) < 2:
            continue
        L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        tol = max(2.0, 0.03 * L)
        probes = [pts[0], pts[-1], ((pts[0][0] + pts[-1][0]) / 2,
                                    (pts[0][1] + pts[-1][1]) / 2)]
        near = []
        for fp, v in facets:
            if all(_edge_dist(q, fp) <= tol for q in probes):
                near.append(v)
        if not near:
            out.append((it, None, "no facet with a pitch along it"))
            continue
        if roof.run_of(r) == "hipvalley":
            two = sorted(set(near))[:2] if len(set(near)) > 1 else \
                [near[0], near[0]]
            r["pitch"] = ",".join(_fmt(x) for x in two)
            why = "the facets on both sides: " + " and ".join(
                _fmt(x) + "/12" for x in two)
        else:
            r["pitch"] = _fmt(max(near))
            why = f"the facet it runs along, {_fmt(max(near))}/12"
        out.append((it, r, why))
    return out


def marks(pno, found):
    """set_annot marks for the readings that found a pitch."""
    return [(pno, "set_annot", {**it["ref"], "roof": dict(r)})
            for it, r, _w in found if r and it.get("ref")]


def report(found):
    ok = [x for x in found if x[1]]
    miss = [x for x in found if not x[1]]
    by = {}
    for _it, r, _w in ok:
        by.setdefault(r["pitch"], 0)
        by[r["pitch"]] += 1
    parts = [f"{n} at {p.replace(',', '/12 & ')}/12" for p, n in
             sorted(by.items())]
    s = (f"Pitch read for {len(ok)} roof item(s)"
         + (": " + ", ".join(parts) if parts else "") + ".") if ok else \
        "No pitch read."
    if miss:
        s += (f" {len(miss)} without one ({miss[0][2]}): type the pitch "
              "for those.")
    return s
