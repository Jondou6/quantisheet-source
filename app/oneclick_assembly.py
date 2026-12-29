"""One-click assemblies (Dec 28): price any measured area, length or count
with a trade assembly in one step.

Pick a measurement (or a whole takeoff item), pick an assembly, see its
material and labor lines priced - waste and rounding included, from the
job's cost book or the assembly's built-in US prices, with the job's
location factor - and Apply. Applying puts the measurement under the
assembly's name, so the Estimate shows the priced assembly row in place
of the raw, unpriced takeoff line (no second $0 row). One undo step.

    169 sq ft room + "Drywall - 1/2\" Board (by Area)"
    -> 6 boards (10% waste), 1 lb screws, 1 bucket of mud, 1 roll of
       tape, hanging and finishing labor

Measurements still in Check Takeoff (AI or automatic counts not accepted
yet) are left out until a person accepts them, as in every other total.

Same code on Windows, Mac and Linux; the web build has its own copy of
the preview in browser_extension/takeoff.js (web-assembly.js).
"""
import copy

from . import annotate, assemblies, quanticore_link
from .dmoney import c2

AREA_DEFAULT = "Drywall - 1/2\" Board (by Area)"
DEFAULTS = {"area": AREA_DEFAULT,
            "length": "Interior Wall - 2x4 @ 16\" O.C.",
            "count": "Door - Hollow Metal Frame & Wood Door"}


def _all(doc):
    job = assemblies.read_job(doc)
    lib = dict(assemblies.library())
    lib.update(job.get("assemblies") or {})
    return lib


def choices(doc, mtype):
    """Assemblies a `mtype` measurement can use, by trade then name."""
    out = [a for a in _all(doc).values()
           if a.get("measure") in (mtype, None, "")]
    return sorted(out, key=lambda a: (a.get("trade", ""), a["name"]))


# names of places, not of work: "Room 101" says nothing about the trade
_PLACE = {"room", "rooms", "area", "areas", "space", "office", "unit",
          "level", "floor", "zone", "item", "new", "the", "and", "with",
          "suite", "bldg", "building", "corridor", "hall", "wing", "east",
          "west", "north", "south", "typ", "typical", "guest", "count",
          "length", "measurement"}


def _words(s):
    return {w for w in "".join(c.lower() if c.isalnum() else " "
                               for c in str(s)).split()
            if len(w) > 2 and not w.isdigit() and w not in _PLACE}


def best(doc, mtype, group=""):
    """The assembly name to offer first for a measurement: the one whose
    name shares the most words with the item's name, else the trade
    default for its kind."""
    opts = choices(doc, mtype)
    if not opts:
        return None
    names = [a["name"] for a in opts]
    if group in names:
        return group
    want = _words(group)
    d = DEFAULTS.get(mtype)

    def score(a):
        return len(want & _words(a["name"] + " " + a.get("trade", "")))
    top = max((score(a) for a in opts), default=0)
    if d in names and score(next(a for a in opts if a["name"] == d)) == top:
        return d                    # the trade default wins a tie
    if top:
        return next(a["name"] for a in opts if score(a) == top)
    return names[0]


def measured(doc, refs):
    """The measurements (assemblies.measurements rows) for [(page, ref)]."""
    want = {assemblies.ref_key(p, r) for p, r in refs}
    return [m for m in assemblies.measurements(doc)
            if assemblies.ref_key(m["page"], m["ref"]) in want]


def preview(doc, refs, name, props=None):
    """What applying assembly `name` to [(page, ref)] would price:
    {"name", "lines": [{name, unit, qty, cost, material, labor_hours,
    labor_cost, total}], "material", "labor_cost", "total", "quantity",
    "unit", "zero": [line names with no price], "location": text,
    "framing": text, "pending": measurements left out (in Check Takeoff),
    "errors": [...]}. `props` (e.g. {"Waste": 12}) is tried without
    saving."""
    keys = {assemblies.ref_key(p, r): name for p, r in refs}
    pending = 0
    for it in annotate.takeoff_items(doc):
        if it.get("pending") and \
                assemblies.ref_key(it["page"], it["ref"]) in keys:
            pending += 1
    saved = None
    if props:
        job = assemblies.read_job(doc)
        saved = copy.deepcopy(job)
        a = copy.deepcopy(_all(doc).get(name) or {})
        if a:
            a.setdefault("props", {}).update(props)
            job["assemblies"][name] = a
            assemblies.write_job(doc, job)
    try:
        rows, totals, errors = assemblies.rollup(
            doc, refs=[r for _p, r in refs], added=False, assign=keys)
    finally:
        if saved is not None:
            assemblies.write_job(doc, saved)
    row = next((r for r in rows if r["name"] == name), None)
    lines = []
    if row:
        for q in row["parts"]:
            lines.append({k: q.get(k) for k in (
                "name", "unit", "qty", "cost", "material", "labor_hours",
                "labor_cost", "total")})
    out = {"name": name, "lines": lines,
           "material": row["material"] if row else 0.0,
           "labor_cost": row["labor_cost"] if row else 0.0,
           "labor_hours": row["labor_hours"] if row else 0.0,
           "total": row["total"] if row else 0.0,
           "quantity": row["quantity"] if row else 0.0,
           "unit": row["unit"] if row else "",
           "zero": [q["name"] for q in lines if not q["total"]],
           "pending": pending, "errors": errors,
           "costbook": totals.get("costbook") or "built-in US prices",
           "location": "", "framing": ""}
    out["location"] = _location(doc, out)
    if row and row.get("measure") == "length":
        try:
            out["framing"] = quanticore_link.framing_note(
                _all(doc).get(name) or {}, row["quantity"])
        except Exception:                                 # noqa: BLE001
            out["framing"] = ""
    return out


def _location(doc, p):
    try:
        from . import costbook
        region = costbook.job_region(doc)
        if not region:
            return "National average (set the job's ZIP for its location " \
                   "factor)"
        adj = costbook.location_adjustment(p["material"], p["labor_cost"],
                                           0, region)
        if not adj or not adj.get("found"):
            return f"National average ({region} isn't in Location Factors)"
        return (f"{adj['region']} {adj['percent_text']}: "
                f"${c2(float(adj['grand_total'])):,.2f} with the location "
                "factor")
    except Exception:                                     # noqa: BLE001
        return ""


def marks(refs, name):
    """The set_annot marks that put [(page, ref)] under `name`."""
    return [(p, "set_annot", {**r, "group": name}) for p, r in refs]


def keep_props(doc, name, props):
    """Save edited properties (Waste...) into the job's copy of `name`."""
    if not props:
        return
    a = copy.deepcopy(_all(doc).get(name) or {})
    if not a:
        return
    a.setdefault("props", {}).update(props)
    assemblies.set_job_assembly(doc, a)


def summary(p):
    """One line for the status bar after applying."""
    n = len(p["lines"])
    return (f"{p['name']}: {n} line{'s' * (n != 1)}, "
            f"${c2(p['total']):,.2f} (material ${c2(p['material']):,.2f}, labor "
            f"${c2(p['labor_cost']):,.2f}) - now in the Estimate")
