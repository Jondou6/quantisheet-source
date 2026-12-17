"""The Parts Library: parts you build assemblies from.

A part is one line of an assembly - a name, a unit, a quantity formula,
a unit cost, labor hours per unit and, if you like, a cost code and crew.
The library holds every part of the built-in assemblies and the trade
packs, plus parts you save yourself (~/.quantisheet/parts.json), so a new
assembly is put together by adding parts rather than typing each one.

A library part remembers the properties its formula uses and their
values in the assembly it came from ("needs"), so adding it to another
assembly brings those properties along when that assembly doesn't have
them yet (a drywall sheet part brings Sheet Width, Sheet Length, Waste).
"""
import ast
import copy
import json
import logging
import os

from . import settings

log = logging.getLogger(__name__)

PATH = os.path.join(settings.DIR, "parts.json")
MEASURE_NAMES = ("length", "area", "perimeter", "count", "volume",
                 "segments", "cutouts", "gross_area")
_PART_KEYS = ("name", "unit", "qty", "cost", "labor", "code", "crew")


def formula_names(formula):
    """The names a formula uses, lower case (no function names)."""
    text = str(formula or "").strip().lstrip("=")
    try:
        tree = ast.parse(text, mode="eval")
    except (SyntaxError, ValueError, RecursionError):
        return set()
    calls = {n.func.id for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    return {n.id.lower() for n in ast.walk(tree)
            if isinstance(n, ast.Name) and n.id not in calls}


def from_assembly(assembly, part):
    """A library entry for `part` of `assembly`: the part plus the
    properties (with the assembly's values) its formula needs."""
    from .assemblies import var_name
    props = {var_name(k): (k, v)
             for k, v in (assembly.get("props") or {}).items()}
    used = formula_names(part.get("qty"))
    needs = {props[u][0]: props[u][1] for u in sorted(used) if u in props}
    out = {k: copy.deepcopy(part[k]) for k in _PART_KEYS if k in part}
    out["needs"] = needs
    out["measure"] = assembly.get("measure", "")
    out["trade"] = assembly.get("trade", "")
    out["from"] = assembly.get("name", "")
    return out


def _built_in():
    from . import assemblies, trade_packs
    items = list(assemblies.BUILT_IN)
    for pack in trade_packs.PACKS.values():
        items.extend(pack)
    out = {}
    for a in items:
        for p in a.get("parts") or []:
            if p.get("name") and p["name"] not in out:
                out[p["name"]] = from_assembly(a, p)
    return out


def user_parts():
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        log.warning("parts library unreadable", exc_info=True)
        return []
    return [p for p in data if isinstance(p, dict) and p.get("name")]


def parts():
    """{name: part} - the built-in parts, then yours (which win)."""
    out = _built_in()
    for p in user_parts():
        p = dict(p)
        p["mine"] = True
        out[p["name"]] = p
    return out


def save(part):
    """Add or replace one of your parts."""
    mine = [p for p in user_parts() if p.get("name") != part.get("name")]
    keep = {k: v for k, v in part.items() if k != "mine"}
    mine.append(keep)
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(mine, f, indent=1)
    os.replace(tmp, PATH)


def remove(name):
    mine = [p for p in user_parts() if p.get("name") != name]
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(mine, f, indent=1)


def search(text, measure=None):
    """Library parts whose name, trade or unit has every word of `text`:
    those with the words in their name first, then those made for
    `measure` (length/area/count)."""
    words = str(text or "").lower().split()
    hits = []
    for name, p in parts().items():
        hay = " ".join(str(p.get(k, "")) for k in
                       ("name", "trade", "unit", "from", "code")).lower()
        if all(w in hay for w in words):
            hits.append(p)
    def rank(p):
        named = all(w in p["name"].lower() for w in words)
        return (0 if named else 1,
                0 if measure and p.get("measure") == measure else 1,
                p.get("trade", ""), p["name"].lower())
    hits.sort(key=rank)
    return hits


def add_to(assembly_props, part):
    """The part as an assembly line, and the properties to add to the
    assembly (those it needs that `assembly_props` doesn't have)."""
    from .assemblies import var_name
    have = {var_name(k) for k in (assembly_props or {})}
    new_props = {k: v for k, v in (part.get("needs") or {}).items()
                 if var_name(k) not in have}
    line = {k: copy.deepcopy(part[k]) for k in _PART_KEYS if k in part}
    line["fv"] = 2
    return line, new_props
