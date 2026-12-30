"""Measuring rules AI Takeoff follows, where the person can see them
(gap 15, Dec 29 2026).

Estimators lose 6 to 12% on one line when two people measure from
different places (the edge or the centre of a manhole, a footing's
centreline or its edge). The engines already follow fixed rules; until
now they were only in the code. This module lists them, lets the person
change the ones that have a switch, and writes the rule on every line
AI Takeoff makes, so it shows beside the quantity.

    RULES                       every rule: id, title, engines, choices
    current(rule_id) -> value   the choice in force (settings)
    text(rule_id) -> str        the rule in words, as it stands now
    set_choice(rule_id, value)  change a rule that has a switch
    for_line(engine, group="", unit="") -> rule id or None
    stamp(res) -> n             writes "rule" on the run's marks,
                                quantities and review items
    in_force() -> [(title, text)]   the list for the summary
    write_linesources(doc, res) -> n   the rule on each estimate group
                                (estimating/linesource.py, when present)

A rule with choices maps onto a setting the engine reads (rooms tag
area, paint height, pipe drops); one without choices says what the
engine always does. No rule here changes a number by itself: changing a
switch takes effect on the next run, as the engines read the settings.

Nothing here imports Qt, so the web build can use it.
"""
import re

# (id, title, engines, setting, choices [(value, words)], default,
#  fixed words when there is no choice)
RULES = [
    {"id": "room_area", "title": "Room areas",
     "engines": ("rooms",), "setting": "rooms_use_tag_area",
     "choices": [(True, "traced to the inside faces of the walls; the area "
                        "printed in the room tag when the trace is more "
                        "than 5% off"),
                 (False, "traced to the inside faces of the walls, always "
                         "(the room tag's area is not used)")],
     "default": True},
    {"id": "wall_length", "title": "Wall lengths",
     "engines": ("walls",), "fixed":
     "on the wall's centreline, run on to where it meets the next wall's "
     "centreline; one line per wall type"},
    {"id": "exterior_wall", "title": "Exterior wall",
     "engines": ("walls", "envelope"), "fixed":
     "on its outer face; the gross floor area is the area inside that "
     "face; wall area with openings deducted where the openings are known"},
    {"id": "paint_height", "title": "Paint and wall finish height",
     "engines": ("finishes",), "setting": "paint_to_structure",
     "choices": [(True, "to the structure when the partitions run to the "
                        "deck (from the level marks), otherwise to the "
                        "ceiling"),
                 (False, "to the ceiling height, always")],
     "default": True},
    {"id": "finishes", "title": "Floor, base and ceiling finishes",
     "engines": ("finishes",), "fixed":
     "floor and ceiling from each room's area; base along the room's "
     "perimeter less its door openings"},
    {"id": "duct", "title": "Ductwork",
     "engines": ("ducts",), "fixed":
     "along the duct's centreline through its fittings, by size tag"},
    {"id": "pipe_drop", "title": "Pipe drops to fixtures",
     "engines": ("pipe drops",), "setting": "pipe_drop_ft",
     "choices": [(0.0, "no drop added"), (5.0, "5 ft per drop"),
                 (7.0, "7 ft per drop"), (9.0, "9 ft per drop")],
     "default": 7.0},
    {"id": "pipe_run", "title": "Pipe runs",
     "engines": ("pipes", "pipe runs"), "fixed":
     "along the drawn line as traced, between the ends it is drawn to"},
    {"id": "civil_pipe", "title": "Civil pipe",
     "engines": ("civil",), "fixed":
     "along the drawn line into each structure (centre of the manhole or "
     "inlet, as drawn); the stations on plan and profile sheets when the "
     "trace is more than 10% off them"},
    {"id": "structures", "title": "Manholes and structures",
     "engines": ("civil",), "unit": "ea", "fixed":
     "one per structure id across the set; a callout on the plan and up "
     "the profile at the same station counted once"},
    {"id": "tags", "title": "Tagged items (doors, fixtures, equipment)",
     "engines": ("schedules", "devices"), "fixed":
     "one per tag position on its plan; a key on two plans of the same "
     "floor counted once, from the plan that shows the most"},
    {"id": "steel", "title": "Structural steel",
     "engines": ("steel",), "fixed":
     "columns counted; beams along their member line, weight from the "
     "length when it is known"},
    {"id": "footings", "title": "Footing concrete",
     "engines": ("footings",), "fixed":
     "count x length x width x depth from the footing schedule, to the "
     "footing's edges (no waste added)"},
]
_BY_ID = {r["id"]: r for r in RULES}


def _settings():
    from . import settings
    return settings


def current(rule_id):
    """The choice in force for a rule with choices (None for a fixed
    one)."""
    r = _BY_ID[rule_id]
    if not r.get("choices"):
        return None
    v = _settings().get(r["setting"], r["default"])
    if isinstance(r["default"], bool):
        return bool(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return r["default"]


def text(rule_id):
    """The rule in words, as it stands now."""
    r = _BY_ID[rule_id]
    if not r.get("choices"):
        return r["fixed"]
    v = current(rule_id)
    for val, words in r["choices"]:
        if val == v:
            return words
    if r["id"] == "pipe_drop":
        return f"{v:g} ft per drop"
    return r["choices"][0][1]


def set_choice(rule_id, value):
    """Change a rule that has a switch; returns the words now in force.
    A pipe drop may be any length from 0 to 20 ft."""
    r = _BY_ID[rule_id]
    if not r.get("choices"):
        raise ValueError(f"{r['title']} has no choice to change.")
    if isinstance(r["default"], bool):
        value = bool(value)
    else:
        value = float(value)
        if not 0 <= value <= 20:
            raise ValueError("A pipe drop is 0 to 20 ft.")
    _settings().set(r["setting"], value)
    return text(rule_id)


def short(rule_id):
    """'Room areas: traced to ...' - the rule as it goes on a line."""
    return f"{_BY_ID[rule_id]['title']}: {text(rule_id)}"


_AREA = ("sf", "sq ft", "sy", "m2")


def for_line(engine, group="", unit=""):
    """The rule a line of `engine` was measured by (None when no rule
    covers it)."""
    e = str(engine or "").lower()
    g = str(group or "")
    u = str(unit or "").lower()
    if e == "walls" and re.search(r"exterior|gross floor", g, re.I):
        return "exterior_wall"
    if e == "envelope":
        return "exterior_wall"
    if e == "civil":
        return "structures" if u in ("ea", "each") else "civil_pipe"
    if e == "pipe drops" or (e == "pipes" and
                             re.search(r"\bdrops\b", g, re.I)):
        return "pipe_drop"
    if e == "finishes" and re.search(r"wall|paint", g, re.I):
        return "paint_height"
    for r in RULES:
        if e in r["engines"]:
            if r.get("unit") and r["unit"] != u:
                continue
            return r["id"]
    return None


def _engine_of_mark(meas):
    m = str(meas.get("method") or "")
    m = m.replace(" (review)", "")
    if m.startswith("AI takeoff: "):
        return m[len("AI takeoff: "):].strip()
    return ""


def _std_extra(std, rid, group, unit):
    """What the job's measurement standard adds to a line's rule."""
    if not std or std == "none":
        return ""
    from . import measure_standards as ms
    if std == "cesmm" and rid == "civil_pipe":
        return ("; CESMM3 class I M5: measure pipes entering a chamber to "
                "its inside face - check")
    note = ms.line_note(std, group, unit)
    return f"; {note}" if note else ""


def stamp(res, doc=None):
    """Write the rule in force on every mark, quantity line and review
    item of an AI Takeoff result that a rule covers. Returns how many
    were stamped. A line that already says its rule keeps it. With the
    job (`doc`), its measurement standard's rule for the line is added
    (gap 31)."""
    std = "none"
    if doc is not None:
        try:
            from . import measure_standards as ms
            std = ms.get(doc)
        except Exception:                                # noqa: BLE001
            std = "none"
    res["standard"] = std
    n = 0
    for _p, _k, pl in res.get("marks") or ():
        meas = pl.get("measure") if isinstance(pl, dict) else None
        if not isinstance(meas, dict) or meas.get("rule"):
            continue
        rid = for_line(_engine_of_mark(meas), meas.get("group"),
                       meas.get("unit"))
        if rid:
            meas["rule"] = short(rid) + _std_extra(
                std, rid, meas.get("group"), meas.get("unit"))
            n += 1
    for key in ("quantities", "review"):
        for x in res.get(key) or ():
            if not isinstance(x, dict) or x.get("rule"):
                continue
            rid = for_line(x.get("engine"), x.get("name"), x.get("unit"))
            if rid:
                x["rule"] = short(rid) + _std_extra(
                    std, rid, x.get("name"), x.get("unit"))
                n += 1
    res["rules"] = in_force(res)
    return n


def in_force(res=None):
    """[(title, words)] - every rule, or only those the run used."""
    used = None
    if res is not None:
        used = set()
        for _p, _k, pl in res.get("marks") or ():
            meas = pl.get("measure") if isinstance(pl, dict) else None
            if isinstance(meas, dict) and meas.get("rule"):
                used.add(meas["rule"].split(":", 1)[0])
        for key in ("quantities", "review"):
            for x in res.get(key) or ():
                if isinstance(x, dict) and x.get("rule"):
                    used.add(x["rule"].split(":", 1)[0])
    return [(r["title"], text(r["id"])) for r in RULES
            if used is None or r["title"] in used]


def summary_lines(res):
    """The 'Measured by these rules' block of the AI Takeoff summary."""
    rows = in_force(res)
    out = []
    std = (res or {}).get("standard") or "none"
    if std != "none":
        from . import measure_standards as ms
        out.append(f"Measurement standard: {ms.name(std)}"
                   + (" (partial - see Takeoff > Measuring Rules)"
                      if ms.is_partial(std) else ""))
    if not rows:
        return out
    return out + ["Measured by these rules (Takeoff > Measuring Rules):"] + [
        f"  - {t}: {w}" for t, w in rows]


def write_linesources(doc, res):
    """The rule on each estimate group the run made, in the per-line
    source record (estimating/linesource.py, from the 'where every number
    comes from' work). Does nothing when that module isn't there.
    Returns how many groups were written."""
    try:
        from .estimating import linesource
    except ImportError:
        return 0
    seen = set()
    n = 0
    for _p, kind, pl in res.get("marks") or ():
        meas = pl.get("measure") if isinstance(pl, dict) else None
        if not isinstance(meas, dict) or not meas.get("rule"):
            continue
        name = str(meas.get("group") or "")
        mtype = str(meas.get("type") or "")
        unit = str(meas.get("unit") or "")
        k = (name, mtype, unit)
        if k in seen or not name:
            continue
        seen.add(k)
        try:
            linesource.set_fields(doc, linesource.group_key(name, mtype, unit),
                                  rule=meas["rule"], by="ai")
            n += 1
        except Exception:                                # noqa: BLE001
            return n
    return n
