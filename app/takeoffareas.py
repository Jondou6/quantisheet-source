"""Takeoff Areas (Dec 23): named boxes drawn on the plans - Building A,
Level 2, Phase 1, Alternate 1 - so every quantity can be split by area
without taking it off twice.

A Takeoff Area is an ordinary rectangle markup (blue, dashed, with its name
on it; it saves with the PDF, moves and deletes like any markup), marked
with PSArea = its name. The same name can be drawn on many sheets: "Level 2"
on the architectural, plumbing and electrical plans adds up as one area.

Each measurement goes in the area its middle is in - an area's centroid, a
run's halfway point, a count's spot - so it is counted once, never cut at
an area's edge. Where two areas overlap, the smaller one wins (a room box
inside a floor box). A measurement in no area is "Not in an area".

The web build (browser_extension/takeoff.js) draws the same boxes; what
it sends carries them as "areas" and webmarks.py turns them into these
markups.
"""
import csv
import io

import fitz

from . import annotate

KEY = "PSArea"
COLOR = (0.11, 0.35, 0.85)
NONE = "Not in an area"


def mark(page, rect, name):
    """The op (page, "add_rect", payload) for a Takeoff Area box."""
    name = clean_name(name)
    if not name:
        raise ValueError("A Takeoff Area needs a name.")
    r = fitz.Rect(rect).normalize()
    return (page, "add_rect", {"rect": list(r), "takeoff_area": name,
                               "color": list(COLOR), "dashes": [8, 4],
                               "width": 1.5,
                               "note": f"Takeoff Area: {name}"})


def clean_name(name):
    return " ".join(str(name or "").split())[:60]


def name_of(doc, annot):
    """The Takeoff Area name of a markup, else None."""
    try:
        t, v = doc.xref_get_key(annot.xref, KEY)
    except Exception:                                     # noqa: BLE001
        return None
    if t != "string" or not v:
        return None
    return v


def on_page(doc, pno):
    """[(name, Rect, ref)] for the Takeoff Areas on page `pno`."""
    try:
        pg = doc[pno]
    except (IndexError, ValueError):
        return []
    out = []
    for a in annotate.iter_annots(pg):
        n = name_of(doc, a)
        if n:
            out.append((n, fitz.Rect(a.rect), annotate.ref(a)))
    return out


def names(doc):
    """Every Takeoff Area name in the document, in the order first drawn."""
    seen = []
    for pno in range(doc.page_count):
        for n, _r, _ref in on_page(doc, pno):
            if n not in seen:
                seen.append(n)
    return seen


def _centroid(pts):
    a = cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    if abs(a) < 1e-9:
        return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n)
    return (cx / (3 * a), cy / (3 * a))


def _halfway(pts):
    segs = [((pts[i], pts[i + 1]),
             ((pts[i + 1][0] - pts[i][0]) ** 2 +
              (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5)
            for i in range(len(pts) - 1)]
    total = sum(s for _p, s in segs)
    if total <= 0:
        return pts[0]
    left = total / 2
    for (a, b), s in segs:
        if s >= left and s > 0:
            k = left / s
            return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        left -= s
    return pts[-1]


def spot(kind, pts, rect):
    """Where a measurement sits, in page points (unrotated)."""
    pts = [(float(p[0]), float(p[1])) for p in pts or []]
    if kind == "area" and len(pts) >= 3:
        return _centroid(pts)
    if kind == "length" and len(pts) >= 2:
        return _halfway(pts)
    r = fitz.Rect(rect)
    return ((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)


def area_at(areas, pt):
    """The name of the smallest area containing `pt`, else NONE."""
    best = None
    p = fitz.Point(pt)
    for n, r, _ref in areas:
        if r.contains(p) and (best is None or
                              abs(r) < abs(best[1])):
            best = (n, r)
    return best[0] if best else NONE


def _verts(page, ref):
    try:
        for a in annotate.find_annots(page, ref):
            v = [tuple(p) for p in (a.vertices or [])
                 if isinstance(p, (list, tuple)) and len(p) == 2]
            if v:
                return v
    except Exception:                                     # noqa: BLE001
        pass
    return []


def assign(doc, items=None):
    """[(item, area name)] for every measurement that counts in totals."""
    items = annotate.totals_items(doc) if items is None else items
    per_page, out = {}, []
    for it in items:
        pno = it["page"]
        if pno not in per_page:
            per_page[pno] = on_page(doc, pno)
        areas = per_page[pno]
        if not areas:
            out.append((it, NONE))
            continue
        pts = _verts(doc[pno], it["ref"]) if it["type"] != "count" else []
        out.append((it, area_at(areas, spot(it["type"], pts, it["rect"]))))
    return out


def breakdown(doc, items=None):
    """Rows {item, type, unit, area, value, n} - one per item per area -
    and the area names in order (NONE last when used)."""
    rows, order = {}, names(doc)
    for it, area in assign(doc, items):
        name = it["group"] or it["type"].title()
        unit = it["unit"] or ("ea" if it["type"] == "count" else "")
        key = (name, it["type"], unit, area)
        r = rows.setdefault(key, {"item": name, "type": it["type"],
                                  "unit": unit, "area": area,
                                  "value": 0.0, "n": 0})
        r["value"] += float(it["value"])
        r["n"] += 1
    used = {r["area"] for r in rows.values()}
    cols = [n for n in order if n in used] + ([NONE] if NONE in used else [])
    return sorted(rows.values(), key=lambda r: (r["item"].lower(), r["type"],
                                                r["unit"],
                                                cols.index(r["area"]))), cols


def table(doc, items=None):
    """(columns, rows): one row per item - name, unit, a quantity under
    each area, total - for the window and the spreadsheet."""
    rows, cols = breakdown(doc, items)
    out = {}
    for r in rows:
        k = (r["item"], r["type"], r["unit"])
        line = out.setdefault(k, {"item": r["item"], "type": r["type"],
                                  "unit": r["unit"], "by": {},
                                  "total": 0.0})
        line["by"][r["area"]] = line["by"].get(r["area"], 0.0) + r["value"]
        line["total"] += r["value"]
    return cols, list(out.values())


def _q(v, kind):
    from .dmoney import c2
    return round(v) if kind == "count" else float(c2(v))


def to_csv(doc, items=None):
    cols, lines = table(doc, items)
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow(["Item", "Unit"] + cols + ["Total"])
    for ln in lines:
        w.writerow([ln["item"], ln["unit"]] +
                   [_q(ln["by"][c], ln["type"]) if c in ln["by"] else ""
                    for c in cols] + [_q(ln["total"], ln["type"])])
    return f.getvalue()


def to_xlsx(doc, path, items=None, title="Quantities by Takeoff Area"):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    cols, lines = table(doc, items)
    wb = Workbook()
    ws = wb.active
    ws.title = "By Takeoff Area"
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    ws.append(["Item", "Unit"] + cols + ["Total"])
    for c in ws[3]:
        c.font = Font(bold=True)
    for ln in lines:
        ws.append([ln["item"], ln["unit"]] +
                  [_q(ln["by"][c], ln["type"]) if c in ln["by"] else None
                   for c in cols] + [_q(ln["total"], ln["type"])])
    ws.column_dimensions["A"].width = 34
    for i in range(len(cols) + 2):
        ws.column_dimensions[chr(66 + i) if i < 25 else "Z"].width = 14
    ws.freeze_panes = "C4"
    wb.save(path)
    return path
