"""Count From a Typed List (Dec 10, 2026: the competitor review's
"takeoff from a typed description, or a typed list of things to count").

The estimator types what to count, one thing on a line:

    Water closets: WC, WC-#
    Exit signs = EXIT
    P-#
    floor drains

and every line is counted across the set in one pass, each under its own
item. A line is "item name: labels to look for" (commas between labels,
wildcards as in Count by Label); a line with only a label is counted
under that label; a line that is a plain name the list below knows
("floor drains") looks for the usual abbreviation (FD) and says so.

No AI: the labels are found as text on the sheets (label_search), so the
same list gives the same count every time. A request in free words that
needs judgement ("measure the kitchen countertops") is Review > Ask AI to
Make Changes. Desktop only, like the other counting tools.
"""
import re

from . import label_search

MAX_LINES = 200
# Plain names estimators type -> the abbreviations plans usually use.
# Only a starting guess: the result names the labels it looked for.
KNOWN = {
    "water closet": ["WC", "WC-#"], "toilet": ["WC", "WC-#"],
    "lavatory": ["LAV", "LAV-#"], "urinal": ["UR", "UR-#"],
    "floor drain": ["FD", "FD-#"], "roof drain": ["RD", "RD-#"],
    "floor sink": ["FS", "FS-#"], "cleanout": ["CO", "FCO", "WCO"],
    "hose bibb": ["HB"], "hose bib": ["HB"],
    "water heater": ["WH", "WH-#"], "mop sink": ["MS", "MS-#"],
    "drinking fountain": ["DF", "DF-#"],
    "electric water cooler": ["EWC", "EWC-#"],
    "exit sign": ["EXIT"],
    "fire extinguisher": ["FE", "FEC"],
    "fire extinguisher cabinet": ["FEC"],
    "smoke detector": ["SD"], "exhaust fan": ["EF", "EF-#"],
    "rooftop unit": ["RTU", "RTU-#"], "air handler": ["AHU", "AHU-#"],
    "air handling unit": ["AHU", "AHU-#"],
    "vav box": ["VAV", "VAV-#"], "fan coil": ["FCU", "FCU-#"],
    "unit heater": ["UH", "UH-#"], "panel": ["PANEL"],
    "catch basin": ["CB", "CB-#"], "manhole": ["MH", "MH-#"],
    "fire hydrant": ["FH"], "hydrant": ["FH"],
    "junction box": ["JB"], "thermostat": ["T-STAT", "TSTAT"],
}
_SPLIT = re.compile(r"\s*[:=]\s*")


def _plain(name):
    n = re.sub(r"[^a-z ]", "", name.lower()).strip()
    for end in ("es", "s"):
        if n not in KNOWN and n.endswith(end) and n[:-len(end)] in KNOWN:
            n = n[:-len(end)]
    return n


def parse(text):
    """[{name, labels [..], guessed}] from the typed list, and the lines
    it could not use."""
    out, bad, seen = [], [], set()
    for raw in (text or "").replace("\r", "").split("\n"):
        line = raw.strip().lstrip("-*•").strip()
        line = re.sub(r"^\d+[.)]\s+", "", line)
        if not line:
            continue
        guessed = False
        parts = _SPLIT.split(line, 1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            name = parts[0].strip()
            labels = [p.strip() for p in parts[1].split(",") if p.strip()]
        else:
            name = line.strip(" :=")
            known = KNOWN.get(_plain(name))
            if known:
                labels, guessed = list(known), True
            elif "," in name:
                labels = [p.strip() for p in name.split(",") if p.strip()]
                name = labels[0]
            else:
                labels = [name]
        labels = [la for la in labels if any(ch.isalnum() for ch in la)]
        if not labels or not name:
            bad.append(raw.strip())
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"name": name[:80], "labels": labels[:12],
                    "guessed": guessed})
        if len(out) >= MAX_LINES:
            break
    return out, bad


def find(doc, rows, pages=None, plan_area_only=True, use_ocr=True,
         progress=None):
    """Looks for every row's labels. Adds to each row: hits (on the plan,
    no place counted twice), left_out (in a title block, schedule, legend
    or notes), by_label {label: n}. Returns (rows, info)."""
    info = {}
    taken = set()                    # a place counts for one item only
    for i, row in enumerate(rows):
        if progress and progress(i, len(rows), row) is False:
            info["stopped"] = True
            break
        row["hits"], row["left_out"], row["by_label"] = [], 0, {}
        mine = set()
        for label in row["labels"]:
            n = 0
            for h in label_search.search(doc, label, pages=pages,
                                         plan_area_only=plan_area_only,
                                         use_ocr=use_ocr, info=info):
                key = (h["page"],) + tuple(round(v) for v in h["rect"])
                if key in mine:
                    continue
                mine.add(key)
                if not h["in_plan"]:
                    row["left_out"] += 1
                    continue
                if key in taken:
                    continue
                taken.add(key)
                h["method"] = "count from a typed list"
                row["hits"].append(h)
                n += 1
            row["by_label"][label] = n
    return rows, info


def marks(doc, rows):
    """Count marks for the rows that found something: one item a row."""
    groups = {r["name"]: r["hits"] for r in rows if r.get("hits")}
    return label_search.count_marks(groups, doc) if groups else []


def lines(rows):
    """The result in words, for the status line and a copy."""
    out = []
    for r in rows:
        n = len(r.get("hits") or [])
        said = f"{r['name']}: {n}"
        if r.get("guessed"):
            said += " (looked for " + ", ".join(r["labels"]) + ")"
        if r.get("left_out"):
            said += f", {r['left_out']} more in schedules or notes left out"
        out.append(said)
    return out
