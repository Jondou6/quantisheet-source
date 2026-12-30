"""Takeoff marks made in the browser add-on's viewer (Nov 27, option B of
"view and mark up in the browser").

The add-on's viewer lets someone set a scale and click out lengths, areas
and counts on a PDF. It does NOT write quantities into the PDF. It sends
where the clicks were (and the scale that was set) beside the PDF, and
QuantiSheet works the quantities out here, with the same code its own
takeoff tools use. So there is one place a quantity comes from.

    <saved file>.pdf            the PDF (app/browserhost.py)
    <saved file>.pdf.qsweb.json the marks, removed once they are in

The file is JSON written by the browser, so nothing in it is trusted:
every number is checked, pages must exist, and the amounts are capped.

    {"v": 1,
     "scales": [{"page": 0, "ppu": 18.0, "unit": "ft", "name": "1/4\\" = 1'-0\\"",
                 "all": false}],
     "marks":  [{"page": 0, "type": "length", "pts": [[x, y], ...],
                 "group": "Walls"},
                {"page": 0, "type": "area", "pts": [...], "group": ""},
                {"page": 0, "type": "count", "pts": [[x, y]], "group": "Doors"}]}

A length may carry "height" (and "height_unit"): it comes in as wall area,
as the Wall Area tool makes it; an area may carry "depth" ("depth_unit"):
it comes in as volume (Dec 22); a length may carry "rise" ("rise_unit"),
a vertical rise or drop added to it. "" as the unit is the sheet's own. An area
may carry "pitch" (rise in 12): it comes in as a roof facet.

Points are in the PDF's own coordinates (as the browser viewer reports
them); `ppu` is PDF points per unit.
"""
import json
import logging
import math
import os

from . import annotate, takeoff

log = logging.getLogger(__name__)

SUFFIX = ".qsweb.json"
# A job saved by QuantiSheet on the web carries the same marks inside the
# PDF (web_app/web-jobs.js, Dec 1); taken in on open, like the sidecar.
EMBEDDED = "quantisheet_webmarks.json"
METHOD = "browser viewer"
MAX_BYTES = 4 * 1024 * 1024
MAX_MARKS = 5000
MAX_POINTS = 2000
UNITS = tuple(takeoff.UNITS)
COLORS = {"length": [0.85, 0.1, 0.1], "area": [0.1, 0.45, 0.85],
          "count": [0.9, 0.5, 0.0]}
# A named item keeps one colour, the same one the browser showed it in
# (browser_extension/takeoff.js PALETTE; tests compare the two lists).
PALETTE = [[0.85, 0.1, 0.1], [0.1, 0.45, 0.85], [0.1, 0.6, 0.3],
           [0.9, 0.5, 0.0], [0.55, 0.25, 0.75], [0.0, 0.6, 0.65],
           [0.8, 0.2, 0.55], [0.45, 0.35, 0.15]]


def color_for(kind, group):
    """The colour of a measurement: by its name, else by its kind."""
    if not group:
        return list(COLORS[kind])
    return list(PALETTE[sum(ord(c) for c in group) % len(PALETTE)])


def sidecar(path):
    return path + SUFFIX


def clean(data):
    """The marks file as plain, checked values (or None when it isn't
    one). Bad entries are dropped, never repaired."""
    if not isinstance(data, dict) or data.get("v") != 1:
        return None
    out = {"v": 1, "scales": [], "marks": []}
    for s in (data.get("scales") or [])[:2000]:
        if not isinstance(s, dict):
            continue
        page, ppu = s.get("page"), _num(s.get("ppu"))
        unit = s.get("unit")
        if not _is_page(page) or ppu is None or not 1e-4 < ppu < 1e6 \
                or unit not in UNITS:
            continue
        out["scales"].append({"page": page, "ppu": ppu, "unit": unit,
                              "name": _text(s.get("name"), 40),
                              "all": s.get("all") is True})
        # a separate vertical scale set on a computer (Dec 10) comes back
        # with the page's scale, so a web session doesn't take it off
        py = _num(s.get("ppu_y"))
        if py is not None and 1e-4 < py < 1e6 and \
                abs(py - ppu) > 1e-9 * ppu:
            out["scales"][-1]["ppu_y"] = py
            out["scales"][-1]["y_axis"] = "x" if s.get("y_axis") == "x" \
                else "y"
    # Typical Sheet (Dec 22): pages whose takeoff counts N times
    pm = []
    for t in (data.get("page_mult") or [])[:100000]:
        if isinstance(t, dict) and _is_page(t.get("page")):
            n = _num(t.get("n"))
            if n is not None and 0 < n <= 9999 and n != 1:
                pm.append({"page": t["page"], "n": n})
    if pm:
        out["page_mult"] = pm
    # the job's measurement standard (gap 31): NRM2, CESMM, POMI
    std = data.get("standard")
    if isinstance(std, str) and std in ("nrm2", "cesmm", "pomi", "none"):
        out["standard"] = std
    # Takeoff Areas (Dec 23): named boxes, two corners in the browser's
    # PDF coordinates
    areas = []
    for a in (data.get("areas") or [])[:2000]:
        if not isinstance(a, dict) or not _is_page(a.get("page")):
            continue
        pts = _points(a.get("pts"))
        name = _text(a.get("name"), 60).strip()
        if pts is None or len(pts) < 2 or not name:
            continue
        areas.append({"page": a["page"], "name": name, "pts": pts[:2]})
    if areas:
        out["areas"] = areas
    # detail regions (Dec 28): a box drawn at another scale -> a viewport
    regions = []
    for r in (data.get("regions") or [])[:2000]:
        if not isinstance(r, dict) or not _is_page(r.get("page")):
            continue
        pts = _points(r.get("pts"))
        sc = r.get("sc") if isinstance(r.get("sc"), dict) else {}
        ppu = _num(sc.get("ppu"))
        if pts is None or len(pts) < 2 or ppu is None or \
                not 1e-4 < ppu < 1e6 or sc.get("unit") not in UNITS:
            continue
        regions.append({"page": r["page"], "pts": pts[:2],
                        "name": _text(r.get("name"), 40).strip() or "Detail",
                        "ppu": ppu, "unit": sc["unit"],
                        "label": _text(sc.get("name"), 40)})
    if regions:
        out["regions"] = regions
    for m in (data.get("marks") or [])[:MAX_MARKS]:
        if not isinstance(m, dict) or \
                m.get("type") not in ("length", "area", "count", "cutout",
                                      "angle", "radius", "diameter"):
            continue
        pts = _points(m.get("pts"))
        need = {"length": 2, "area": 3, "count": 1, "cutout": 3,
                "angle": 3, "radius": 2, "diameter": 2}[m["type"]]
        if not _is_page(m.get("page")) or pts is None or len(pts) < need:
            continue
        if m["type"] == "count":
            pts = pts[:1]
        if m["type"] == "angle":        # Angle (Dec 23): end, corner, end
            pts = pts[:3]
        if m["type"] in ("radius", "diameter"):     # one line (Dec 23)
            pts = pts[:2]
        mark = {"page": m["page"], "type": m["type"],
                "pts": pts, "group": _text(m.get("group"), 60)}
        own = m.get("sc")               # the scale it was taken at (Dec 16)
        if isinstance(own, dict) and m["type"] != "count":
            ppu, unit = _num(own.get("ppu")), own.get("unit")
            if ppu is not None and 1e-4 < ppu < 1e6 and unit in UNITS:
                mark["sc"] = {"ppu": ppu, "unit": unit}
                py = _num(own.get("ppu_y"))
                if py is not None and 1e-4 < py < 1e6 and \
                        abs(py - ppu) > 1e-9 * ppu:
                    mark["sc"]["ppu_y"] = py
                    mark["sc"]["y_axis"] = "x" if own.get("y_axis") == "x" \
                        else "y"
        # a run's wall height / an area's depth as typed (Dec 22): a
        # number and its unit ("" = the sheet's own)
        for key, kind in (("height", "length"), ("depth", "area"),
                          ("rise", "length")):
            v = _num(m.get(key))
            if m["type"] == kind and v is not None and 0 < v < 1e5:
                u = m.get(key + "_unit")
                mark[key] = v
                mark[key + "_unit"] = u if u in UNITS else ""
        # a wall run's openings, in its square unit (Dec 22)
        ov = _num(m.get("openings"))
        if m["type"] == "length" and mark.get("height") and ov is not None \
                and 0 < ov < 1e6:
            mark["openings"] = ov
            u = m.get("openings_unit")
            mark["openings_unit"] = u if u in UNITS else ""
        # a roof facet's pitch, rise in 12 (Dec 22)
        pv = _num(m.get("pitch"))
        if m["type"] == "area" and pv is not None and 0 < pv <= 12:
            mark["pitch"] = pv
            mark.pop("depth", None)
            mark.pop("depth_unit", None)
        c = m.get("color")              # a Tool Chest tool's (Dec 11)
        if isinstance(c, list) and len(c) == 3 and all(
                _num(x) is not None and 0 <= x <= 1 for x in c):
            mark["color"] = [float(x) for x in c]
        # Slip Sheet put a revised drawing under it (Dec 22): "Check -
        # drawing revised" until it is re-measured
        if m.get("revised") is True:
            mark["revised"] = True
        # a typical count (Dec 23): this measurement stands for N units
        mv = _num(m.get("mult"))
        if mv is not None and 0 < mv <= 1e6 and mv != 1 and \
                m["type"] in ("length", "area", "count"):
            mark["mult"] = mv
        out["marks"].append(mark)
    return out


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) and abs(v) < 1e7 else None


def _is_page(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 100000


def _text(v, most):
    if not isinstance(v, str):
        return ""
    return "".join(c for c in v if c.isprintable()).strip()[:most]


def _points(v):
    if not isinstance(v, list) or not 0 < len(v) <= MAX_POINTS:
        return None
    out = []
    for p in v:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            return None
        x, y = _num(p[0]), _num(p[1])
        if x is None or y is None:
            return None
        out.append((x, y))
    return out


def build(doc, data):
    """(marks, skipped): the (page, kind, payload) marks QuantiSheet's
    viewer applies, in order - scales first - and how many of the
    browser's marks were left out (no such page, no scale there)."""
    import fitz
    from . import measure_extra
    data = clean(data)
    if data is None:
        return [], 0
    marks, skipped = [], 0
    n_pages = doc.page_count
    scales = {}                         # page -> {"ppu", "unit"}
    for s in data["scales"]:
        if s["page"] >= n_pages:
            continue
        payload = {"ppu": s["ppu"], "unit": s["unit"]}
        if s["name"]:
            payload["name"] = s["name"]
        if s.get("ppu_y"):
            payload["ppu_y"], payload["y_axis"] = s["ppu_y"], s["y_axis"]
        pages = list(range(n_pages)) if s["all"] else [s["page"]]
        if s["all"]:
            payload["pages"] = pages
        marks.append((s["page"], "set_scale", payload))
        for p in pages:
            scales[p] = {k: s[k] for k in ("ppu", "unit", "ppu_y", "y_axis")
                         if s.get(k)}
    for r in data.get("regions") or []:
        if r["page"] >= n_pages:
            continue
        mat = doc[r["page"]].transformation_matrix
        p0, p1 = (fitz.Point(x, y) * mat for x, y in r["pts"])
        rect = fitz.Rect(p0, p1).normalize()
        if rect.width >= 2 and rect.height >= 2:
            marks.append((r["page"], "set_scale", {"viewport": {
                "name": r["name"], "rect": list(rect), "ppu": r["ppu"],
                "unit": r["unit"], "label": r["label"] or
                takeoff.scale_text(r["ppu"], r["unit"])}}))
    counts = {}                         # (page, group) -> how many so far

    def flagging(seq):
        # a measurement marked revised: its op says so (take_web sets the
        # desktop's "Check - drawing revised" status on what it makes)
        for m in seq:
            start = len(marks)
            yield m
            if m.get("revised") and len(marks) > start:
                marks[-1][2]["_revised"] = True

    for m in flagging(data["marks"]):
        if m["type"] == "cutout":       # after the areas are in: cutouts()
            continue
        pno = m["page"]
        if pno >= n_pages:
            skipped += 1
            continue
        page = doc[pno]
        # the browser's PDF coordinates -> the page coordinates marks use
        mat = page.transformation_matrix
        ppts = [fitz.Point(x, y) * mat for x, y in m["pts"]]
        group = m["group"]
        if m["type"] == "count":
            key = (pno, group)
            if key not in counts:
                counts[key] = sum(
                    1 for it in annotate.takeoff_items(doc)
                    if it["type"] == "count" and it["page"] == pno
                    and it["group"] == group)
            counts[key] += 1
            marks.append((pno, "add_count", {
                "pt": [ppts[0].x, ppts[0].y], "n": counts[key],
                "color": m.get("color") or color_for("count", group),
                "measure": {"type": "count", "value": 1, "unit": "ea",
                            "group": group, "method": METHOD},
                **({"multiplier": m["mult"]} if m.get("mult") else {})}))
            continue
        if m["type"] == "angle":
            # Angle (Dec 23): as the desktop's Takeoff > Angle, needs no scale
            deg = takeoff.angle(ppts[:3])
            if not 0.5 < deg < 179.5:       # three points on one line
                skipped += 1
                continue
            label = f"{deg:.1f}\u00b0"
            marks.append((pno, "add_polyline", {
                "pts": [[q.x, q.y] for q in ppts[:3]],
                "color": m.get("color") or color_for("length", group),
                "label": f"{group}: {label}" if group else label,
                "measure": {"type": "angle", "value": round(deg, 3),
                            "unit": "deg", "group": group,
                            "method": METHOD}}))
            continue
        # the scale set in the browser for this page, else the one the
        # drawing already carries; none -> not measured (never guessed)
        # its own scale (a web measurement keeps the one it was taken
        # at, Dec 16), else the page's set in the browser, else the one
        # the drawing already carries
        sc = m.get("sc") or scales.get(pno) or annotate.scale_at(
            doc, pno, [(q.x, q.y) for q in ppts])
        if not sc or not sc.get("ppu"):
            skipped += 1
            continue
        mtype, extra = m["type"], {}
        if mtype in ("radius", "diameter"):
            # Radius / Diameter (Dec 23): as the desktop's, a circle markup
            # carrying the one length
            pa, pb = ppts[0], ppts[1]
            d = abs(pb - pa)
            value = takeoff.path_length(
                takeoff.real_pts([pa, pb], sc)) / sc["ppu"]
            if not value > 0:
                skipped += 1
                continue
            if mtype == "radius":
                c, r = pa, d
                label = "R " + takeoff.fmt(value, sc["unit"])
            else:
                c, r = fitz.Point((pa.x + pb.x) / 2, (pa.y + pb.y) / 2), d / 2
                label = "\u2300 " + takeoff.fmt(value, sc["unit"])
            marks.append((pno, "add_ellipse", {
                "rect": [c.x - r, c.y - r, c.x + r, c.y + r],
                "color": m.get("color") or color_for("length", group),
                "label": f"{group}: {label}" if group else label,
                "measure": {"type": mtype, "value": round(value, 4),
                            "unit": sc["unit"], "group": group,
                            "method": METHOD}}))
            continue
        if m["type"] == "length":
            value = takeoff.path_length(
                takeoff.real_pts(ppts, sc)) / sc["ppu"]
            kind = "add_line" if len(ppts) == 2 else "add_polyline"
            # with a wall height (Dec 22): wall area, as the Wall Area tool
            h = _in_unit(m.get("height"), m.get("height_unit"), sc["unit"])
            r = _in_unit(m.get("rise"), m.get("rise_unit"), sc["unit"])
            if r:           # a run's rise or drop (Dec 22)
                extra["rise"] = round(r, 4)
            if h:
                extra["height"] = round(h, 4)
                kind = "add_polyline"
                o = m.get("openings")
                if o:
                    ou = m.get("openings_unit") or sc["unit"]
                    f = takeoff.convert(1.0, ou, sc["unit"]) \
                        if ou != sc["unit"] else 1.0
                    extra["openings"] = round(o * f * f, 4)
            if extra:
                mtype, value = measure_extra.run_value(value, extra)
        else:
            value = takeoff.polygon_area(
                takeoff.real_pts(ppts, sc)) / sc["ppu"] ** 2
            kind = "add_polygon"
            # with a depth (Dec 22): volume, as the Volume tool
            d = _in_unit(m.get("depth"), m.get("depth_unit"), sc["unit"])
            if d:
                mtype, value = "volume", value * d
        if not value > 0:
            skipped += 1
            continue
        value, unit_text = measure_extra.to_units(mtype, value,
                                                  sc["unit"], {})
        label = measure_extra.label_text(mtype, value, unit_text, group,
                                         extra, takeoff.fmt)
        payload = {"pts": [[q.x, q.y] for q in ppts],
                   "color": m.get("color") or color_for(
                       "area" if mtype == "volume" else m["type"], group),
                   "label": label,
                   "measure": {"type": mtype, "value": round(value, 4),
                               "unit": unit_text, "group": group,
                               "method": METHOD}}
        if extra:
            payload["extra"] = extra
        if m.get("pitch"):
            # a roof facet: the plan area is kept and the roof's pitch
            # turns it into the sloped area (app/roof.py), as on a computer
            payload["roof"] = {"type": "facet", "pitch": f"{m['pitch']:g}"}
        if kind == "add_polygon":
            payload["fill"] = m.get("color") or color_for("area", group)
        if m.get("mult"):
            payload["multiplier"] = m["mult"]       # a typical count, Dec 23
        marks.append((pno, kind, payload))
    from . import takeoffareas
    for a in data.get("areas") or []:
        if a["page"] >= n_pages:
            continue
        mat = doc[a["page"]].transformation_matrix
        p0, p1 = (fitz.Point(x, y) * mat for x, y in a["pts"])
        r = fitz.Rect(p0, p1).normalize()
        if r.width >= 2 and r.height >= 2:
            marks.append(takeoffareas.mark(a["page"], r, a["name"]))
    return marks, skipped


def _in_unit(v, u, unit):
    """A height or depth (value, its unit or "") in the sheet's unit, or 0."""
    if not v:
        return 0
    if not u or u == unit:
        return v
    try:
        return takeoff.convert(v, u, unit)
    except Exception:                                     # noqa: BLE001
        return 0


def _point_in(pt, verts):
    hit = False
    n = len(verts)
    for i in range(n):
        a, b = verts[i], verts[(i + 1) % n]
        if (a.y > pt.y) != (b.y > pt.y) and \
                pt.x < (b.x - a.x) * (pt.y - a.y) / (b.y - a.y) + a.x:
            hit = not hit
    return hit


def _area_at(page, pt):
    """The smallest area measurement on `page` containing `pt`:
    (annotation, group, unit) or None (as the Cutout tool finds it)."""
    import fitz
    best = None
    for a in annotate.iter_annots(page):
        subj = (a.info or {}).get("subject", "")
        if not subj.startswith(annotate.TAKEOFF + ":area:") or \
                a.type[0] != fitz.PDF_ANNOT_POLYGON:
            continue
        verts = [fitz.Point(v) for v in (a.vertices or [])]
        if len(verts) < 3 or not _point_in(pt, verts):
            continue
        size = takeoff.polygon_area(verts)
        if best is None or size < best[0]:
            parts = subj.split(":", 5) + [""] * 6
            best = (size, a, parts[4], parts[3])
    return best[1:] if best else None


def cutouts(doc, data):
    """(marks, skipped) for the browser's cut-outs. Call it once the
    areas are in the document: a cut-out is taken off the area it was
    drawn in, the way QuantiSheet's own Cutout tool does it. One drawn
    outside every area, or where there is no scale, is left out."""
    import fitz
    from .dmoney import c2 as _c2
    data = clean(data)
    if data is None:
        return [], 0
    marks, skipped = [], 0
    own = {}
    for s in data["scales"]:
        for p in (range(doc.page_count) if s["all"] else [s["page"]]):
            own[p] = {k: s[k] for k in ("ppu", "unit", "ppu_y", "y_axis")
                      if s.get(k)}
    for m in data["marks"]:
        if m["type"] != "cutout":
            continue
        pno = m["page"]
        if pno >= doc.page_count:
            skipped += 1
            continue
        page = doc[pno]
        mat = page.transformation_matrix
        ppts = [fitz.Point(x, y) * mat for x, y in m["pts"]]
        sc = m.get("sc") or own.get(pno) or annotate.scale_at(
            doc, pno, [(q.x, q.y) for q in ppts])
        cx = sum(q.x for q in ppts) / len(ppts)
        cy = sum(q.y for q in ppts) / len(ppts)
        hit = _area_at(page, fitz.Point(cx, cy)) if sc else None
        tag = annotate.tag_of(hit[0]) if hit else None
        value = takeoff.polygon_area(
            takeoff.real_pts(ppts, sc)) / sc["ppu"] ** 2 if sc else 0
        if not tag or not value > 0:
            skipped += 1
            continue
        parent, group, unit = hit
        color = list(parent.colors.get("stroke") or COLORS["area"])
        marks.append((pno, "add_polygon", {
            "pts": [[q.x, q.y] for q in ppts], "color": color,
            "fill": [1, 1, 1], "dashes": True, "width": 1.2,
            "label": f"Cutout -{_c2(value):,.2f} {unit}",
            "measure": {"type": annotate.CUTOUT, "value": round(value, 4),
                        "unit": unit, "group": group, "parent": tag,
                        "method": METHOD}}))
    return marks, skipped


def page_mults(doc, data):
    """Set the typical sheets the browser's takeoff carries on `doc`'s
    pages (annotate.set_page_multiplier); returns how many were set."""
    from . import annotate
    data = clean(data) if data is not None and "v" in data else data
    n = 0
    for t in (data or {}).get("page_mult") or []:
        if t["page"] < doc.page_count:
            annotate.set_page_multiplier(doc, t["page"], t["n"])
            n += 1
    std = (data or {}).get("standard")
    if std:                 # the measurement standard rides along (gap 31)
        from . import measure_standards
        if measure_standards.get(doc) != std:
            measure_standards.set(doc, std)
            n += 1
    return n


def read(path):
    """The marks waiting beside `path`, or None."""
    side = sidecar(path)
    try:
        if not os.path.isfile(side) or os.path.getsize(side) > MAX_BYTES:
            return None
        with open(side, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        log.warning("browser marks beside %s unreadable", path)
        return None


def read_embedded(doc):
    """The web version's marks carried inside the PDF, or None."""
    try:
        if EMBEDDED not in doc.embfile_names():
            return None
        raw = doc.embfile_get(EMBEDDED)
        if len(raw) > MAX_BYTES:
            return {}
        return json.loads(raw.decode("utf-8"))
    except Exception:                                     # noqa: BLE001
        log.warning("web takeoff inside the PDF unreadable")
        return {}


def take(view, path):
    """Put the browser's marks beside `path` - or, for a job saved by the
    web version, inside the PDF - into the open document `view`, as one
    step Undo takes back, and remove the marks (the file beside it, or the
    attachment: saving the job then keeps them as measurements). Returns
    (measurements added, left out) or None when there were none."""
    data = read(path) if path else None
    side = sidecar(path) if path else None
    inside = False
    if data is None:
        if side and os.path.isfile(side):   # unreadable or too big: not kept
            _remove(side)
        data = read_embedded(view.doc)
        if data is None:
            return None
        inside = True
        if not data:                        # unreadable: dropped
            _drop_embedded(view.doc)
            return None
    marks, skipped = build(view.doc, data)
    added = 0
    hint, view.method_hint = view.method_hint, None
    try:
        if marks:
            view.apply_marks(marks)
            added = sum(1 for _p, k, _pl in marks if k != "set_scale")
        # cut-outs go in second: each is taken off an area now in place
        more, left = cutouts(view.doc, data)
        skipped += left
        if more:
            view.apply_marks(more)
            added += len(more)
    finally:
        view.method_hint = hint
    if page_mults(view.doc, data):
        try:
            view.update()
        except Exception:                                 # noqa: BLE001
            pass
    if inside:
        _drop_embedded(view.doc)
    else:
        _remove(side)
    return added, skipped


def _drop_embedded(doc):
    try:
        from . import embfiles
        embfiles.delete(doc, EMBEDDED)
    except Exception:                                     # noqa: BLE001
        log.debug("web marks attachment not removed", exc_info=True)


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        log.debug("marks file not removed", exc_info=True)


def write(path, data):
    """Keep the browser's marks beside the saved PDF (browserhost)."""
    data = clean(data)
    if data is None or not (data["scales"] or data["marks"]):
        return False
    raw = json.dumps(data).encode("utf-8")
    if len(raw) > MAX_BYTES:
        return False
    with open(sidecar(path), "wb") as f:
        f.write(raw)
    return True
