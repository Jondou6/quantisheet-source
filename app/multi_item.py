"""Multi-Item Takeoff (Dec 12): trace a shape once and it is taken off as several items at
the same time - a room's outline as Carpet (area), Ceiling (area) and Base
(its perimeter, as a length) - each a measurement of its own with its own
name, colour and Tool Chest settings, in one undo step.

The pick (Takeoff > Multi-Item Takeoff...) is a list of items; each item
is a viewer style (toolchest.style_of) with "_mtype": "area", "length" or
"volume". An area drawn gives area and volume items its outline and length
items its perimeter (the outline closed); a length drawn gives only length
items (area items need a closed outline, so they're left out and said so).
"""
from . import toolchest

KINDS = {"measure_length": "length", "measure_polylength": "length",
         "measure_area": "area", "measure_volume": "volume"}
# a named item keeps one colour, the same one the web gives it
PALETTE = [[0.85, 0.1, 0.1], [0.1, 0.45, 0.85], [0.1, 0.6, 0.3],
           [0.9, 0.5, 0.0], [0.55, 0.25, 0.75], [0.0, 0.6, 0.65],
           [0.8, 0.2, 0.55], [0.45, 0.35, 0.15]]
WORDS = {"area": "area", "sf": "area", "length": "length", "lf": "length",
         "perimeter": "length", "volume": "volume", "cy": "volume"}


def color_for(name):
    return list(PALETTE[sum(ord(c) for c in name) % len(PALETTE)])


def chest_items(chest=None):
    """The Tool Chest tools that can take part: [(set, tool, mtype)]."""
    chest = toolchest.load() if chest is None else chest
    out = []
    for group, tools in chest.items():
        if not isinstance(tools, list):
            continue
        for t in tools:
            k = KINDS.get((t or {}).get("tool"))
            if k:
                out.append((group, t, k))
    return out


def style_for_tool(tool):
    st = toolchest.style_of(tool)
    st.setdefault("subject", tool.get("subject") or tool.get("name"))
    if not st.get("color"):
        st["color"] = color_for(st["subject"])
    st["_mtype"] = KINDS[tool["tool"]]
    return st


def parse_typed(text, drawn="area"):
    """Items typed one per line: "Carpet" (measured as what is drawn),
    "Base: length", "Slab: volume". [(name, mtype)]; a line that names an
    unknown kind raises ValueError."""
    out = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        name, sep, kind = line.rpartition(":")
        if not sep:
            name, kind = line, drawn
        name, kind = name.strip()[:60], kind.strip().lower()
        if kind not in WORDS:
            raise ValueError(f"\"{line}\": after the colon write area, "
                             "length or volume")
        if name:
            out.append((name, WORDS[kind]))
    return out


def style_for_name(name, mtype):
    return {"subject": name, "color": color_for(name), "_mtype": mtype}


def plan(drawn, styles):
    """Which items a shape drawn as `drawn` ("area" or "length") gives:
    [(style without _mtype, mtype, close)] and the names left out.
    close: measure the outline closed (a perimeter)."""
    take, skipped = [], []
    for st in styles:
        k = st.get("_mtype", drawn)
        clean = {key: v for key, v in st.items() if key != "_mtype"}
        if drawn == "area":
            take.append((clean, k, k == "length"))
        elif k == "length":
            take.append((clean, k, False))
        else:
            skipped.append(clean.get("subject") or "?")
    return take, skipped
