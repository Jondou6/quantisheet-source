"""Fittings on the runs you drew (Takeoff > Count Fittings on Drawn Runs,
Dec 10: Countfire counts bends, tees, risers and drops as a pipe or
conduit run is drawn). AI Takeoff already counts elbows and tees on the
pipe it finds itself (fittings.py); this does the same for length
measurements a person drew by hand, whatever they are: conduit, pipe,
duct, gutter, handrail.

    count_runs(runs)       -> {"rows": [...], "spots": [...]}
    from_doc(doc, pages)   -> the same, for the length measurements in a PDF
    add_counts(doc, res)   -> the (page, kind, payload) count marks to add

A run is {"group": name, "page": n, "pts": [(x, y), ...], "per_ft":
points per foot there, "rise": feet of vertical run or 0}. Runs with the
same name on the same page are put on one network, the way fittings.py
does it: ends and corners closer than six inches are one point, and a run
that ends on the side of another makes a tee there. Then, at each point:

- two legs turning 20 to 67 degrees: a 45 bend; 67 to 120: a 90 bend;
  straighter than 20 degrees: nothing (a coupling is not counted);
- three legs: a tee; four: a cross;
- a run with a rise or drop set on it (the tool's Rise): one riser/drop;
- a free end is a device, a panel or a cap: listed as "ends", not a
  fitting.

A curve drawn as short pieces is simplified first, so a sweep is one bend.
What a plan can't show (offsets, kicks, a bend hidden under a symbol)
isn't counted, so the lines are offered for a person to check.

No Qt here. Desktop only: takeoff engines are not in the public web
files (Jon, Dec 10 2026), and the web build refuses this module.
"""
import math

from . import fittings

KINDS = ("90 bend", "45 bend", "tee", "cross", "riser/drop")
JOIN_FT = 0.5               # ends this close are one point
SIMPLIFY_FT = 0.12
MIN_FT = 0.25               # a piece shorter than this is not a leg
MAX_RUNS = 20000


def _network(runs, per_ft):
    """Nodes [(x, y, [unit vectors of the legs])] and how many free ends,
    for one group's runs on one page."""
    tol, eps = JOIN_FT * per_ft, SIMPLIFY_FT * per_ft
    segs = []
    for pts in runs:
        pts = fittings._join_bends(fittings._simplify(pts, eps),
                                   1.5 * per_ft)
        for a, b in zip(pts, pts[1:]):
            if math.hypot(b[0] - a[0], b[1] - a[1]) >= MIN_FT * per_ft:
                segs.append((a, b))
    # a run ending on the side of another splits it there (a tee)
    ends = [s[0] for s in segs] + [s[1] for s in segs]
    for _guard in range(4):
        new, changed = [], False
        for a, b in segs:
            cuts = sorted({t for p in ends
                           for t in [fittings._on_seg(p, a, b, tol)] if t})
            if not cuts:
                new.append((a, b))
                continue
            changed = True
            prev = a
            for t in cuts:
                q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                new.append((prev, q))
                prev = q
            new.append((prev, b))
        segs = new
        if not changed:
            break
    nodes = []
    for a, b in segs:
        for p, q in ((a, b), (b, a)):
            for nd in nodes:
                if math.hypot(nd[0] - p[0], nd[1] - p[1]) <= tol:
                    break
            else:
                nd = [p[0], p[1], []]
                nodes.append(nd)
            L = math.hypot(q[0] - p[0], q[1] - p[1]) or 1.0
            u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
            # the same run drawn twice into a point is one leg
            if not any(u[0] * v[0] + u[1] * v[1] >
                       math.cos(math.radians(8)) for v in nd[2]):
                nd[2].append(u)
    return nodes


def _kind(legs):
    if len(legs) == 2:
        cos = legs[0][0] * legs[1][0] + legs[0][1] * legs[1][1]
        dev = 180.0 - math.degrees(math.acos(max(-1.0, min(1.0, cos))))
        if 20 <= dev < 67:
            return "45 bend"
        if 67 <= dev <= 120:
            return "90 bend"
        return None
    if len(legs) == 3:
        return "tee"
    if len(legs) >= 4:
        return "cross"
    return "end"


def count_runs(runs):
    """{"rows": [{"group", "90 bend", "45 bend", "tee", "cross",
    "riser/drop", "ends", "runs", "total"}], "spots": [{"page", "group",
    "kind", "pt": [x, y]}]} - rows in the order the groups first appear,
    spots where each fitting is (the points' own coordinates)."""
    by = {}
    order = []
    for r in list(runs or ())[:MAX_RUNS]:
        pts = [(float(p[0]), float(p[1])) for p in (r.get("pts") or ())]
        per_ft = float(r.get("per_ft") or 0)
        if len(pts) < 2 or per_ft <= 0:
            continue
        g = str(r.get("group") or "").strip() or "(no name)"
        if g not in order:
            order.append(g)
        by.setdefault((g, int(r.get("page") or 0)), []).append(
            (pts, per_ft, float(r.get("rise") or 0)))
    rows = {g: dict({k: 0 for k in KINDS}, group=g, ends=0, runs=0)
            for g in order}
    spots = []
    for (g, page), items in by.items():
        row = rows[g]
        row["runs"] += len(items)
        per_ft = items[0][1]
        for x, y, legs in _network([it[0] for it in items], per_ft):
            kind = _kind(legs)
            if kind == "end":
                row["ends"] += 1
            elif kind:
                row[kind] += 1
                spots.append({"page": page, "group": g, "kind": kind,
                              "pt": [round(x, 3), round(y, 3)]})
        for pts, _pf, rise in items:
            if rise > 0:
                row["riser/drop"] += 1
                spots.append({"page": page, "group": g, "kind": "riser/drop",
                              "pt": [round(pts[-1][0], 3),
                                     round(pts[-1][1], 3)]})
    out = []
    for g in order:
        row = rows[g]
        row["total"] = sum(row[k] for k in KINDS)
        out.append(row)
    return {"rows": out, "spots": spots}


def name_of(group, kind):
    """The takeoff name a fitting count goes under: 'EMT 3/4" - 90 bend'."""
    return f"{group} - {kind}"


def lines(res):
    """Plain lines for the person (and Copy)."""
    out = []
    for r in res["rows"]:
        parts = [f"{r[k]} {k}{'s' if r[k] != 1 and k != 'riser/drop' else ''}"
                 if k != "riser/drop" else
                 f"{r[k]} riser{'s' if r[k] != 1 else ''}/drop{'s' if r[k] != 1 else ''}"
                 for k in KINDS if r[k]]
        out.append(f"{r['group']}: " + (", ".join(parts) if parts
                                        else "no fittings") +
                   f" ({r['runs']} run{'s' if r['runs'] != 1 else ''}, "
                   f"{r['ends']} end{'s' if r['ends'] != 1 else ''})")
    return out


# ---- the desktop's measurements ---------------------------------------------------

def _per_ft(sc):
    ppu = float(sc.get("ppu") or 0)
    return ppu * {"ft": 1.0, "in": 12.0, "m": 0.3048, "yd": 1 / 3.0,
                  "cm": 30.48, "mm": 304.8}.get(sc.get("unit"), 1.0)


def from_doc(doc, pages=None):
    """count_runs() over the length measurements drawn in `doc` (all pages,
    or the 0-based ones given). Fittings already added by add_counts are
    not runs, so asking twice gives the same answer. The result also has
    "unscaled": pages (from 1) whose runs were left out for want of a
    scale."""
    from . import annotate, measure_extra
    scales, vports = annotate.read_scales(doc), annotate.read_viewports(doc)
    want = None if pages is None else set(pages)
    runs, unscaled = [], set()
    for pno, page in annotate.pages_of(doc):
        if want is not None and pno not in want:
            continue
        for a in annotate.iter_annots(page):
            if not annotate.maybe_takeoff(doc, a):
                continue
            subj = (a.info or {}).get("subject", "")
            parts = subj.split(":", 5)
            if len(parts) < 5 or parts[0] != annotate.TAKEOFF or \
                    parts[1] != "length":
                continue
            verts = [tuple(v) for v in (a.vertices or [])]
            if len(verts) < 2:
                continue
            sc = annotate.scale_at(doc, pno, verts, scales, vports)
            if not sc or not sc.get("ppu"):
                unscaled.add(pno + 1)
                continue
            ex = measure_extra.read(doc, a) or {}
            rise = 0.0
            try:
                rise = float(ex.get("rise") or 0)
            except (TypeError, ValueError):
                pass
            runs.append({"group": parts[4], "page": pno, "pts": verts,
                         "per_ft": _per_ft(sc), "rise": rise})
    res = count_runs(runs)
    res["unscaled"] = sorted(unscaled)
    return res


def existing(doc):
    """{(page, takeoff name): how many counts are already there} - so
    adding the fittings twice doesn't double them."""
    from . import annotate
    have = {}
    for it in annotate.takeoff_items(doc):
        if it["type"] == "count":
            k = (it["page"], it["group"])
            have[k] = have.get(k, 0) + 1
    return have


def add_counts(doc, res, color=(0.75, 0.2, 0.75)):
    """The (page, kind, payload) marks that put each fitting on the
    drawing as a count named '<run> - <fitting>', so it totals, prices
    and exports like any count. A name that already has counts on that
    page is left alone (returned in `skipped`). -> (marks, skipped names)"""
    from . import annotate
    have = existing(doc)
    marks, skipped, n = [], [], {}
    for s in res["spots"]:
        name = name_of(s["group"], s["kind"])
        key = (s["page"], name)
        if have.get(key):
            if name not in skipped:
                skipped.append(name)
            continue
        n[key] = n.get(key, 0) + 1
        marks.append((s["page"], "add_count", {
            "pt": list(s["pt"]), "n": n[key], "color": list(color),
            "measure": {"type": "count", "value": 1, "unit": "ea",
                        "group": name, "method": "fittings on drawn runs"}}))
    del annotate
    return marks, skipped
