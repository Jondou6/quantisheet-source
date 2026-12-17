"""Aerial Site Takeoff (1.1.62, Dec 12, Jon: close the gap with the paid
aerial takeoff services): the site items a paving, sealcoating, striping,
landscape-maintenance or snow-removal contractor measures on an aerial
photo page, and the trade quantities that follow from them.

Pure Python (no Qt, no PyMuPDF at import), so the desktop's window and the
web version (through app/webapi.py, in the browser) work the same numbers.

How it fits the rest of QuantiSheet: a site item is a takeoff *group name*
("Asphalt paving", "Parking stripe", "Parking stall", ...). Measuring with
a site item's button starts the Area, Length or Count tool on that group,
like Take Off Into Assembly does, so nothing new is stored on a markup.
The trade quantities are estimate lines *linked* to those groups with a
formula of `qty` (estimate_lines' r36 link): they follow the takeoff when
a measurement is added, reshaped or deleted.

    ITEMS                      the site items (group, measure, colour)
    SCOPES / PARAMS            the trades and the numbers they use
    rows(groups, scopes, p)    the trade quantities for the groups measured
    estimate_lines(rows)       those rows as linked estimate lines
    summary_table(rows)        rows for the window, CSV and Excel

Find Turf & Pavement (aerial_find.py) draws AI suggestions on these same
groups; they count only once accepted in Check Takeoff, as every AI
measurement does.
"""
import math
from .dmoney import c2 as _c2

SQFT_PER_ACRE = 43560.0

# key, group name (what the takeoff calls it), measure, colour (0-1), CSI,
# what it is for (the button's tip)
ITEMS = [
    ("asphalt", "Asphalt paving", "area", (0.25, 0.25, 0.30), "32 12 16",
     "Parking lots and drives: paving, sealcoat, plowing"),
    ("concrete", "Concrete paving", "area", (0.62, 0.62, 0.58), "32 13 13",
     "Concrete drives, aprons and pads"),
    ("sidewalk", "Sidewalk", "area", (0.85, 0.75, 0.35), "32 13 13",
     "Walks: concrete, shoveling and ice melt"),
    ("gravel", "Gravel", "area", (0.6, 0.45, 0.3), "32 11 23",
     "Gravel lots and drives"),
    ("turf", "Turf", "area", (0.2, 0.7, 0.2), "32 92 00",
     "Lawn: mowing, fertilizing, seed or sod"),
    ("beds", "Landscape beds", "area", (0.55, 0.35, 0.15), "32 93 00",
     "Planting beds: mulch and weeding"),
    ("plow", "Snow plow area", "area", (0.3, 0.55, 0.95), "32 01 00",
     "An area plowed that isn't measured as paving"),
    ("curb", "Curb", "length", (0.9, 0.5, 0.1), "32 16 13",
     "Curb and gutter, by the foot"),
    ("stripe", "Parking stripe", "length", (1.0, 0.85, 0.0), "32 17 23",
     "Painted lines: trace each stall line, crosswalk and stop bar"),
    ("edging", "Bed edging", "length", (0.45, 0.3, 0.1), "32 94 13",
     "Edging along the beds"),
    ("fence", "Fence", "length", (0.4, 0.4, 0.4), "32 31 00",
     "Fence, by the foot"),
    ("stall", "Parking stall", "count", (1.0, 0.85, 0.0), "32 17 23",
     "Each parking space"),
    ("ada", "ADA stall", "count", (0.1, 0.35, 0.9), "32 17 23",
     "Each accessible space (symbol and sign)"),
    ("symbol", "Pavement arrow / symbol", "count", (1.0, 1.0, 1.0),
     "32 17 23", "Arrows, STOP, FIRE LANE and other painted symbols"),
    ("wheelstop", "Wheel stop", "count", (0.5, 0.5, 0.5), "32 17 13",
     "Each wheel stop"),
    ("tree", "Tree", "count", (0.0, 0.45, 0.0), "32 93 43",
     "Each tree to prune or protect"),
]
BY_KEY = {k: dict(key=k, name=n, measure=m, color=c, csi=s, tip=t)
          for k, n, m, c, s, t in ITEMS}
BY_NAME = {v["name"].lower(): v for v in BY_KEY.values()}
UNIT = {"area": "SF", "length": "LF", "count": "EA"}

# the numbers the quantities use; the window and the web let you change
# them (kept in settings as "site_takeoff")
PARAMS = {
    "asphalt_in": (2.0, "Asphalt thickness", "in", 0.5, 12),
    "asphalt_pcf": (145.0, "Asphalt weight", "lb/cu ft", 100, 170),
    "concrete_in": (6.0, "Concrete paving thickness", "in", 2, 24),
    "sidewalk_in": (4.0, "Sidewalk thickness", "in", 2, 12),
    "gravel_in": (4.0, "Gravel depth", "in", 1, 24),
    "seal_coats": (2.0, "Sealcoat coats", "coats", 1, 4),
    "seal_sf_gal": (60.0, "Sealer coverage", "SF/gal per coat", 20, 150),
    "crack_lf_ksf": (0.0, "Crack fill (0 = none)", "LF per 1,000 SF", 0, 100),
    "stripe_lf_gal": (320.0, "Paint coverage, 4 in line", "LF/gal", 100, 600),
    "mow_visits": (28.0, "Mowing visits a season", "visits", 1, 60),
    "fert_apps": (4.0, "Fertilizer applications", "a season", 0, 12),
    "mulch_in": (3.0, "Mulch depth", "in", 1, 6),
    "snow_events": (12.0, "Snow events a season", "events", 1, 100),
    "salt_lb_ksf": (4.0, "Salt per application, paving", "lb per 1,000 SF",
                    0, 20),
    "melt_lb_ksf": (5.0, "Ice melt per application, walks",
                    "lb per 1,000 SF", 0, 20),
}

SCOPES = [
    ("paving", "Paving and concrete"),
    ("sealcoat", "Sealcoating and crack fill"),
    ("striping", "Striping and markings"),
    ("landscape", "Landscape maintenance"),
    ("snow", "Snow and ice removal"),
]
SCOPE_NAME = dict(SCOPES)


def defaults():
    return {k: v[0] for k, v in PARAMS.items()}


def clean_params(p):
    """Every parameter, from `p` where it is a number in range, else its
    default (a value from settings or a web page is never trusted)."""
    out = defaults()
    for k, (d, _l, _u, lo, hi) in PARAMS.items():
        try:
            v = (p or {}).get(k)
            if isinstance(v, bool) or v is None or v == "":
                continue
            v = float(v)
        except (TypeError, ValueError, AttributeError):
            continue
        if math.isfinite(v) and lo <= v <= hi:
            out[k] = v
    return out


def _g(v):
    return f"{v:g}"


# (scope, item key, description, unit, formula of qty with {params})
# The formula is what goes on the linked estimate line, so the line
# follows the takeoff. ceil() is used where you buy whole units.
OUTPUTS = [
    ("paving", "asphalt", "Asphalt paving, {asphalt_in} in", "SY",
     "qty / 9"),
    ("paving", "asphalt", "Hot mix asphalt, {asphalt_in} in", "TON",
     "qty * {asphalt_in} / 12 * {asphalt_pcf} / 2000"),
    ("paving", "concrete", "Concrete paving, {concrete_in} in", "CY",
     "qty * {concrete_in} / 12 / 27"),
    ("paving", "sidewalk", "Concrete sidewalk, {sidewalk_in} in", "CY",
     "qty * {sidewalk_in} / 12 / 27"),
    ("paving", "gravel", "Gravel, {gravel_in} in", "CY",
     "qty * {gravel_in} / 12 / 27"),
    ("paving", "curb", "Curb and gutter", "LF", "qty"),
    ("sealcoat", "asphalt", "Sealcoat, {seal_coats} coats", "SF", "qty"),
    ("sealcoat", "asphalt", "Pavement sealer, {seal_coats} coats", "GAL",
     "ceil(qty * {seal_coats} / {seal_sf_gal})"),
    ("sealcoat", "asphalt", "Crack fill", "LF",
     "qty * {crack_lf_ksf} / 1000"),
    ("striping", "stripe", "Parking stripe, 4 in", "LF", "qty"),
    ("striping", "stripe", "Traffic paint", "GAL",
     "ceil(qty / {stripe_lf_gal})"),
    ("striping", "stall", "Parking stall layout", "EA", "qty"),
    ("striping", "ada", "ADA stall (symbol, stripes, sign)", "EA", "qty"),
    ("striping", "symbol", "Pavement arrow / symbol", "EA", "qty"),
    ("striping", "wheelstop", "Wheel stop", "EA", "qty"),
    ("landscape", "turf", "Mowing, per visit", "AC", "qty / 43560"),
    ("landscape", "turf", "Mowing, season ({mow_visits} visits)", "AC",
     "qty / 43560 * {mow_visits}"),
    ("landscape", "turf", "Fertilizer, season ({fert_apps} applications)",
     "MSF", "qty / 1000 * {fert_apps}"),
    ("landscape", "beds", "Mulch, {mulch_in} in", "CY",
     "qty * {mulch_in} / 12 / 27"),
    ("landscape", "beds", "Bed weeding", "SF", "qty"),
    ("landscape", "edging", "Bed edging", "LF", "qty"),
    ("landscape", "tree", "Tree care", "EA", "qty"),
    ("snow", "asphalt", "Snow plowing, per push (asphalt)", "AC",
     "qty / 43560"),
    ("snow", "concrete", "Snow plowing, per push (concrete)", "AC",
     "qty / 43560"),
    ("snow", "plow", "Snow plowing, per push (other areas)", "AC",
     "qty / 43560"),
    ("snow", "asphalt", "De-icing salt, season ({snow_events} events, "
     "asphalt)", "TON", "qty / 1000 * {salt_lb_ksf} / 2000 * {snow_events}"),
    ("snow", "concrete", "De-icing salt, season ({snow_events} events, "
     "concrete)", "TON", "qty / 1000 * {salt_lb_ksf} / 2000 * {snow_events}"),
    ("snow", "plow", "De-icing salt, season ({snow_events} events, other)",
     "TON", "qty / 1000 * {salt_lb_ksf} / 2000 * {snow_events}"),
    ("snow", "sidewalk", "Sidewalk clearing, per event", "SF", "qty"),
    ("snow", "sidewalk", "Ice melt, season ({snow_events} events)", "LB",
     "qty / 1000 * {melt_lb_ksf} * {snow_events}"),
]

SCOPE_CSI = {"sealcoat": "32 01 13", "striping": "32 17 23",
             "landscape": "32 01 90", "snow": "32 01 00"}


def _fill(text, p):
    return text.format(**{k: _g(v) for k, v in p.items()})


def evaluate(formula, qty):
    """The formula's value for a group quantity (the same evaluator the
    estimate line uses)."""
    from . import assemblies
    return float(assemblies.evaluate(formula, {"qty": float(qty),
                                               "count": 0.0}))


def _norm_unit(unit, measure):
    """The group's unit, in the words these formulas expect: SF, LF or EA,
    or None when it is in some other unit (metres, inches...)."""
    u = str(unit or "").strip().lower().replace(".", "")
    if measure == "count":
        return "EA"
    if measure == "area" and u in ("sq ft", "sf", "ft2", "ft²", "sqft",
                                   "square feet"):
        return "SF"
    if measure == "length" and u in ("ft", "lf", "feet", "foot"):
        return "LF"
    return None


def site_groups(groups):
    """The measured site groups: {item key: {name, type, unit, quantity,
    count}} from takeoff groups [{name, type, unit, quantity, count}]
    (estimate.lines or the web's groups). A site group measured in another
    unit is left out and listed in "problems"."""
    out, problems = {}, []
    for g in groups or ():
        it = BY_NAME.get(str(g.get("name") or "").strip().lower())
        if not it or g.get("type") != it["measure"]:
            continue
        if _norm_unit(g.get("unit"), it["measure"]) is None:
            problems.append(f"{it['name']} is measured in "
                            f"{g.get('unit')!r}: site quantities need feet "
                            "(an aerial photo page is in feet).")
            continue
        try:
            q = float(g.get("quantity") or 0)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(q) or q <= 0:
            continue
        have = out.get(it["key"])
        if have:                  # the same item in two units (sq ft / SF)
            have["quantity"] += q
            have["count"] = (have.get("count") or 0) + (g.get("count") or 0)
            continue
        out[it["key"]] = {"name": g.get("name"), "type": g.get("type"),
                          "unit": g.get("unit"), "quantity": q,
                          "count": g.get("count") or 0}
    return out, problems


def rows(groups, scopes=None, params=None):
    """The trade quantities: [{scope, scope_name, item, group, desc, qty,
    unit, formula, link, csi, measured, measured_unit}] for the site
    groups measured, the scopes ticked (all when None) and the params.
    A row whose quantity is 0 (crack fill set to none) is left out."""
    p = clean_params(params)
    want = None if scopes is None else set(scopes)
    have, _problems = site_groups(groups)
    out = []
    for scope, key, desc, unit, formula in OUTPUTS:
        if want is not None and scope not in want:
            continue
        g = have.get(key)
        if not g:
            continue
        f = _fill(formula, p)
        q = evaluate(f, g["quantity"])
        if not q:
            continue
        it = BY_KEY[key]
        out.append({"scope": scope, "scope_name": SCOPE_NAME[scope],
                    "item": key, "group": it["name"],
                    "desc": _fill(desc, p), "qty": q, "unit": unit,
                    "formula": f,
                    "link": {"name": g["name"], "type": g["type"],
                             "unit": g["unit"], "formula": f},
                    "csi": SCOPE_CSI.get(scope, it["csi"]),
                    "measured": g["quantity"],
                    "measured_unit": UNIT[it["measure"]]})
    return out


def problems(groups):
    return site_groups(groups)[1]


def acres(sf):
    return float(sf) / SQFT_PER_ACRE


HEADERS = ["Trade", "Item", "Quantity", "Unit", "From", "Measured", "CSI"]


def summary_table(rs):
    """[HEADERS values] for the window, CSV and Excel: numbers as floats."""
    return [[r["scope_name"], r["desc"], r["qty"], r["unit"], r["group"],
             f"{_c2(r['measured']):,.2f} {r['measured_unit']}", r["csi"]]
            for r in rs]


def measured_table(groups):
    """What was measured, per site item, with acres for an area:
    [[item, quantity, unit, acres or '']]."""
    have, _ = site_groups(groups)
    out = []
    for k, _n, m, *_rest in ITEMS:
        g = have.get(k)
        if g:
            q = g["quantity"]
            out.append([BY_KEY[k]["name"], q, UNIT[m],
                        acres(q) if m == "area" else ""])
    return out


def estimate_lines(rs, source="Aerial Site Takeoff"):
    """The rows as new estimate lines, each linked to its group with its
    formula (they follow the takeoff). Price them in the Estimate panel."""
    from . import estimate_lines as el
    from .dmoney import half_up
    return [el.new_line(desc=r["desc"], qty=half_up(r["qty"], 2),
                        unit=r["unit"], code=r["csi"], link=r["link"],
                        source=source,
                        note=f"{r['scope_name']}: {r['formula']} "
                             f"(qty = {r['group']})")
            for r in rs]


def add_to_estimate(doc, rs, source="Aerial Site Takeoff"):
    """Add the rows to the drawing's estimate. A line already there for the
    same group and description is updated (its formula), not added twice:
    adding again after changing a number keeps your prices. Returns
    (added ids, updated ids)."""
    from . import estimate_lines as el
    have = {}
    for ln in el.read(doc):
        if ln.get("source") == source and ln.get("link"):
            have[(ln["link"].get("name", "").lower(),
                  ln.get("desc", "").split(",")[0].lower(),
                  ln.get("unit"))] = ln
    new, updated = [], []
    for r, ln in zip(rs, estimate_lines(rs, source)):
        k = (r["link"]["name"].lower(), r["desc"].split(",")[0].lower(),
             r["unit"])
        old = have.get(k)
        if old is not None:
            el.update(doc, old["id"], desc=ln["desc"], link=ln["link"],
                      note=ln["note"])
            updated.append(old["id"])
        else:
            new.append(ln)
    ids = el.add(doc, new) if new else []
    return ids, updated


def export(path, rs, measured=None):
    """The trade quantities (and what was measured) to .xlsx or .csv."""
    table = [HEADERS] + summary_table(rs)
    if measured:
        table += [[], ["Measured", "", "", "", "", "", ""]]
        table += [[m[0], "", m[1], m[2], "",
                   (f"{m[3]:,.3f} acres" if m[3] != "" else ""), ""]
                  for m in measured]
    from . import safecell
    if path.lower().endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Site Takeoff"
        for row in table:
            safecell.append_row(ws, row)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, float):
                    c.number_format = "#,##0.00"
        wb.save(path)
    else:
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = safecell.writer(f, lineterminator="\r\n")
            for row in table:
                w.writerow([f"{_c2(v):.2f}" if isinstance(v, float) else v
                            for v in row])
    return path


def chest_item(key):
    """The Tool Chest-style tool that measures this site item (the main
    window's use_chest_tool starts it)."""
    it = BY_KEY[key]
    tool = {"area": "measure_area", "length": "measure_polylength",
            "count": "count"}[it["measure"]]
    c = list(it["color"])
    item = {"name": it["name"], "tool": tool, "subject": it["name"],
            "color": c, "width": 3 if it["measure"] != "area" else 1}
    if it["measure"] == "area":
        item.update(fill=c, opacity=0.35)
    return item
