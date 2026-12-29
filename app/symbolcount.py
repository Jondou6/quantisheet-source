"""Smart Symbol Count (Dec 28, chief's takeoff brief, Jon: "YES").

Box one symbol; every copy is found on this sheet or across the set,
turned to any angle and mirrored (left- and right-hand doors), on vector
and scanned sheets alike (the sheet is matched as a picture, so a scan
counts the same as a CAD export). Nothing is counted until the person has
looked:

- one search, at the loosest setting; the Exact <-> Loose slider then only
  shows more or fewer of the copies already found (instant, no new search);
- the search can be kept to a box or a polygon drawn on the sheet (one
  wing, one unit);
- any copy can be clicked off before counting (`excluded`);
- copies already counted under the same name are left out, so counting
  again from the tray never doubles a count.

The matching itself is autocount.find (the patent design rules there are
unchanged: whole-symbol scoring, no piece-by-piece pass, no colour or size
pre-filter; the search area is applied to the finished hits, after the
match). The desktop's review bar (symbolcount_ui.py) and the web's Count
Symbol (web-count.js through webapi_count.py) both use this module, so
the two count the same copies.

The tray of saved symbols is the Count Library (count_library.py): the
same file the office already shares, so a symbol saved on one PC is in
every estimator's tray.
"""
import logging

import fitz

from .dmoney import c2
from . import annotate, autocount

log = logging.getLogger(__name__)

# the slider: 0 = Exact, 100 = Loose
EXACT, LOOSE = 0, 100
DEFAULT_TOLERANCE = 50
SCORE_EXACT = 0.97          # what a copy must score to show at Exact
SCORE_LOOSE = 0.80          # ... and at Loose
SEARCH_FLOOR = 0.72         # the one search casts this wide a net
METHOD = "symbol count (reviewed)"

# how widely the search turns the sample: every 15 degrees, mirrored too.
# The desktop also tries 90% and 110% sizes; the browser (a phone's
# processor) one size, which is a third of the work.
DESKTOP = {"step": 15, "sizes": autocount.SIZES}
WEB = {"step": 15, "sizes": (1.0,)}


def min_score(tolerance):
    """The score a copy needs to be shown at `tolerance` (0-100)."""
    t = max(EXACT, min(LOOSE, float(tolerance))) / LOOSE
    return round(SCORE_EXACT - (SCORE_EXACT - SCORE_LOOSE) * t, 3)


def label(tolerance):
    t = float(tolerance)
    return "Exact" if t <= 15 else "Loose" if t >= 85 else "Balanced"


# ---- search area ----------------------------------------------------------

def _inside(pt, poly):
    x, y = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            if x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
                inside = not inside
    return inside


def area_poly(area):
    """[[x, y], ...] of a search area {"page", "box": [x0, y0, x1, y1]} or
    {"page", "poly": [[x, y], ...]} (page coordinates, as hits are)."""
    if not area:
        return None
    if area.get("poly") and len(area["poly"]) >= 3:
        return [[float(x), float(y)] for x, y in area["poly"]]
    if area.get("box"):
        x0, y0, x1, y1 = (float(v) for v in area["box"])
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    return None


def in_area(hit, area):
    """The copy's centre is inside the search area (any copy when there
    is none; only copies on the area's sheet when there is one)."""
    poly = area_poly(area)
    if poly is None:
        return True
    if int(area.get("page", hit["page"])) != hit["page"]:
        return False
    r = fitz.Rect(hit["rect"])
    return _inside(((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2), poly)


# ---- already counted ------------------------------------------------------

def _counted_spots(doc, group):
    out = {}
    if not group:
        return out
    for it in annotate.takeoff_items(doc):
        if it["type"] == "count" and it.get("group") == group:
            r = it.get("rect")
            if r and len(r) == 4:
                out.setdefault(it["page"], []).append(
                    ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
    return out


def _already(hit, spots):
    r = fitz.Rect(hit["rect"])
    reach = max(r.width, r.height)
    for x, y in spots.get(hit["page"], ()):
        # a count mark sits at the copy's top-left corner (count_marks)
        if r.x0 - reach <= x <= r.x1 + reach and \
                r.y0 - reach <= y <= r.y1 + reach:
            return True
    return False


# ---- the search -------------------------------------------------------------

def search(doc, template_bytes, pages=None, area=None, group=None,
           reach=None, cache=None):
    """Every copy of the sample, best first: [{i, page, rect, score}].
    `pages`: a set of page numbers, or None for every page (with an area,
    only the area's page is searched). `reach`: DESKTOP or WEB. Copies
    already counted as `group` are left out."""
    reach = reach or DESKTOP
    if area_poly(area) is not None:
        pages = {int(area["page"])}
    step = int(reach.get("step") or 15)
    old = autocount.ANGLE_STEP
    try:
        autocount.ANGLE_STEP = step
        hits = autocount.find(doc, template_bytes, pages=pages,
                              threshold=SEARCH_FLOOR, any_angle=True,
                              sizes=tuple(reach.get("sizes") or (1.0,)),
                              mirrors=True, cache=cache)
    finally:
        autocount.ANGLE_STEP = old
    hits = [h for h in hits if in_area(h, area)]
    spots = _counted_spots(doc, group)
    if spots:
        hits = [h for h in hits if not _already(h, spots)]
    hits.sort(key=lambda h: (-h["score"], h["page"], h["rect"][1],
                             h["rect"][0]))
    out = []
    for i, h in enumerate(hits):
        out.append({"i": i, "page": h["page"],
                    "rect": [c2(float(v)) for v in h["rect"]],
                    "score": round(float(h["score"]), 3)})
    return out


def shown(hits, tolerance=DEFAULT_TOLERANCE, excluded=()):
    """The copies the slider shows: [(hit, on)], `on` False for the ones
    clicked off."""
    lo = min_score(tolerance)
    ex = {int(i) for i in excluded or ()}
    return [(h, h["i"] not in ex) for h in hits if h["score"] >= lo]


def kept(hits, tolerance=DEFAULT_TOLERANCE, excluded=()):
    return [h for h, on in shown(hits, tolerance, excluded) if on]


def summary(hits, tolerance=DEFAULT_TOLERANCE, excluded=()):
    """'7 found on 2 sheets (1 clicked off)'."""
    s = shown(hits, tolerance, excluded)
    on = [h for h, k in s if k]
    off = len(s) - len(on)
    sheets = len({h["page"] for h in on})
    txt = f"{len(on)} found" + (f" on {sheets} sheets" if sheets > 1 else "")
    if off:
        txt += f" ({off} clicked off)"
    return txt


def hit_at(hits, page, pt, tolerance=DEFAULT_TOLERANCE):
    """The shown copy under `pt` (page coordinates) on `page`, or None:
    what a click on the sheet toggles."""
    lo = min_score(tolerance)
    best = None
    for h in hits:
        if h["page"] != page or h["score"] < lo:
            continue
        r = fitz.Rect(h["rect"])
        pad = max(3.0, 0.25 * max(r.width, r.height))
        if r.x0 - pad <= pt[0] <= r.x1 + pad and \
                r.y0 - pad <= pt[1] <= r.y1 + pad:
            d = abs((r.x0 + r.x1) / 2 - pt[0]) + abs((r.y0 + r.y1) / 2 -
                                                     pt[1])
            if best is None or d < best[0]:
                best = (d, h)
    return best[1] if best else None


def marks(hits, group, doc=None, color=(1, 0, 0)):
    """Count marks for the kept copies (the desktop's own: they go through
    Check Takeoff and into the estimate like any count)."""
    picked = []
    for h in hits:
        h = dict(h, method=METHOD)
        picked.append(h)
    picked.sort(key=lambda h: (h["page"], h["rect"][1], h["rect"][0]))
    return autocount.count_marks(picked, group=group, doc=doc, color=color)


def apply(doc, hits, group, color=(1, 0, 0), sample=None):
    """Put the kept copies into `doc` as counts named `group` (and keep the
    sample for Show Uncounted Copies). Returns the number added."""
    group = " ".join(str(group or "").split())[:80]
    if not group:
        raise ValueError("Give the count a name (for example Door).")
    if not hits:
        raise ValueError("No copies are left to count.")
    for p, kind, payload in marks(hits, group, doc, color):
        annotate.apply_op(doc, annotate.new_op(kind, p, **payload))
    if sample:
        try:
            from . import uncounted
            uncounted.save_sample(doc, group, sample)
        except Exception:                                 # noqa: BLE001
            log.warning("count sample not kept", exc_info=True)
    return len(hits)


# ---- the tray (the Count Library) -------------------------------------------

TRAY_MIN = 6                # the tray always has room for at least six


def tray():
    """The saved symbols, newest first: [{name, png, color}]."""
    from . import count_library
    ents = sorted(count_library.entries(), key=lambda e: e["name"].lower())
    ents.sort(key=lambda e: e.get("added") or "", reverse=True)
    return [{"name": e["name"], "png": e["png"], "color": e.get("color")}
            for e in ents]


def save_to_tray(name, png, color=None):
    from . import count_library
    return count_library.add(name, png, color)
