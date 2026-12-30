"""Symbol letters (Dec 29, gap 29 of the auto takeoff comparison): the
letters written in or beside a counted symbol split the count.

A legend count, Count Symbol or Count by Label finds every symbol that
looks like the legend's DUPLEX RECEPTACLE. On the plans the same circle
carries letters that change what it is:

* a modifier - WP (weatherproof), GFCI, WR, TR, IG, USB, a mounting
  height (+48") - makes it a different item to price: "DUPLEX RECEPTACLE
  - GFCI, weatherproof" is its own line;
* a device letter - J (junction box), S, S3, S4, SD ($, $3) for switches,
  T (thermostat), OS (occupancy sensor) - means it isn't a receptacle at
  all: a junction box drawn as a circle with a J is counted as a junction
  box, not folded into the receptacles.

The letters are read from the sheet's own words inside the symbol or just
beside it (closer than the symbol's own size), and from the legends and
abbreviation lists on the set ("WP WEATHERPROOF", "J JUNCTION BOX"), which
add to and override the built-in list. Circuit numbers and room names
are left alone.

    plan(doc, names=None) -> rows      what each count markup becomes
    marks(rows)                        the set_annot marks that do it
    split_hits(doc, name, hits)        the same, on hits not yet added

No Qt (symbol_mods_ui.py; the web build: app/webapi_parts.py). Nothing
is sent anywhere.
"""
import re

import fitz

# a letter that names another device: counted as that device instead
DEVICES = {
    "J": "Junction box", "JB": "Junction box", "JBOX": "Junction box",
    "S": "Switch", "S1": "Switch", "S2": "Switch, double pole",
    "S3": "Switch, three-way", "S4": "Switch, four-way",
    "SD": "Switch, dimmer", "SK": "Switch, key", "SM": "Switch, motor rated",
    "SP": "Switch, pilot light", "ST": "Switch, timer",
    "$": "Switch", "$2": "Switch, double pole", "$3": "Switch, three-way",
    "$4": "Switch, four-way", "$D": "Switch, dimmer",
    "OS": "Occupancy sensor", "VS": "Vacancy sensor",
    "T": "Thermostat", "TV": "TV outlet",
}
# a letter that makes it a different item of the same device
MODIFIERS = {
    "WP": "weatherproof", "GFCI": "GFCI", "GFI": "GFCI", "GF": "GFCI",
    "WR": "weather resistant", "TR": "tamper resistant",
    "IG": "isolated ground", "USB": "USB", "EM": "emergency",
    "DED": "dedicated", "UC": "under counter", "EX": "existing",
    "EXIST": "existing", "AFCI": "AFCI", "NL": "night light",
}
ORDER = ["GFCI", "AFCI", "weatherproof", "weather resistant",
         "tamper resistant", "isolated ground", "USB", "dedicated",
         "under counter", "emergency", "night light", "existing"]
_HEIGHT = re.compile(r"^\+?(\d{2})(?:\"|''|IN)$")
_FAMILY = (("Switch", re.compile(r"\bSWITCH|\bSW\b", re.I)),
           ("Junction box", re.compile(r"JUNCTION|J-?BOX", re.I)),
           ("Occupancy sensor", re.compile(r"OCCUPANCY|MOTION\s+SENSOR",
                                           re.I)),
           ("Thermostat", re.compile(r"THERMOSTAT|\bTSTAT", re.I)))
_DEVICE_WORDS = re.compile(r"JUNCTION|SWITCH|THERMOSTAT|SENSOR|DIMMER|"
                           r"TV\s+OUTLET|CATV", re.I)
_MOD_WORDS = {"WEATHERPROOF": "weatherproof", "WEATHER PROOF": "weatherproof",
              "GROUND FAULT": "GFCI", "TAMPER": "tamper resistant",
              "WEATHER RESIST": "weather resistant",
              "ISOLATED GROUND": "isolated ground", "USB": "USB",
              "ARC FAULT": "AFCI", "DEDICATED": "dedicated",
              "EMERGENCY": "emergency", "EXISTING": "existing"}
_LEGEND_PAGE = re.compile(r"\b(?:LEGEND|ABBREVIATIONS?|SYMBOLS?)\b", re.I)
_LEGEND_LINE = re.compile(r"^([A-Z$][A-Z0-9$]{0,4})\s*(?:[-=:–]\s*|\s+)"
                          r"([A-Z][A-Z0-9 ,/&().'\"-]{5,80})$")


def _norm(w):
    return str(w or "").strip(".,;:()[]{}\"'").upper()


def tokens(text):
    """The letters in one word: "WP/GFCI" -> ["WP", "GFCI"]."""
    t = _norm(text)
    if not t:
        return []
    if _HEIGHT.match(t):
        return [t]
    return [p for p in re.split(r"[/,+&]|(?<=[A-Z])-(?=[A-Z])", t) if p]


def vocab(doc, pages=None):
    """(devices, modifiers): the built-in lists with what the set's
    legends and abbreviation lists say ("WP WEATHERPROOF",
    "J = JUNCTION BOX") added."""
    dev, mod = dict(DEVICES), dict(MODIFIERS)
    for pno in range(doc.page_count):
        if pages is not None and pno not in pages:
            continue
        try:
            text = doc[pno].get_text()
        except Exception:                                 # noqa: BLE001
            continue
        if not _LEGEND_PAGE.search(text):
            continue
        for ln in text.splitlines():
            m = _LEGEND_LINE.match(" ".join(ln.split()).upper())
            if not m:
                continue
            tok, desc = m.group(1), m.group(2).strip()
            if tok.isdigit() or len(desc.split()) < 1:
                continue
            if tok in mod or tok in dev:
                continue                           # the usual meaning
            hit = next((v for k, v in _MOD_WORDS.items() if k in desc),
                       None)
            if hit and len(tok) >= 2:
                mod[tok] = hit
            elif _DEVICE_WORDS.search(desc) and len(tok) >= 2:
                dev[tok] = desc.title()[:40]
    return dev, mod


def family(name):
    for fam, rx in _FAMILY:
        if rx.search(name or ""):
            return fam
    return None


def _words(page):
    return [(fitz.Rect(w[:4]), w[4]) for w in page.get_text("words")]


def _shapes(page):
    """The small closed drawings on a sheet (symbol candidates): [Rect]."""
    out = []
    try:
        for d in page.get_drawings():
            r = fitz.Rect(d.get("rect"))
            if 3 <= r.width <= 40 and 3 <= r.height <= 40:
                out.append(r)
    except Exception:                                     # noqa: BLE001
        pass
    return out


def symbol_box(shapes, marker):
    """The symbol a count marker stands for. A count made by Count Symbol,
    a legend count or Count by Label sits at the symbol's top-left corner;
    one clicked by hand sits on it. The drawings there, joined (a circle
    and its two lines), else a 14 pt box round the marker."""
    m = fitz.Rect(marker)
    pt = fitz.Point((m.x0 + m.x1) / 2, (m.y0 + m.y1) / 2)
    best = None
    for r in shapes:
        if r.contains(pt):
            score = abs(r)
        elif abs(r.x0 - pt.x) <= 6 and -2 <= r.y0 - pt.y <= 8:
            score = abs(r) + 1e4                       # corner: second best
        else:
            continue
        if best is None or score < best[0]:
            best = (score, r)
    if best is None:
        return fitz.Rect(pt.x - 7, pt.y - 7, pt.x + 7, pt.y + 7)
    box = fitz.Rect(best[1])
    for r in shapes:                    # the rest of the same symbol
        if r.intersects(box) and abs(box | r) <= 4 * abs(best[1]) and \
                max((box | r).width, (box | r).height) <= 40:
            box |= r
    return box


def letters_at(words, rect):
    """The letters inside the symbol or just beside it: [(token, inside)].
    Beside = the word's box comes within half the symbol's size of it."""
    r = fitz.Rect(rect)
    size = max(r.width, r.height, 4.0)
    inner = r + (-0.15 * size, -0.15 * size, 0.15 * size, 0.15 * size)
    near = r + (-0.6 * size, -0.6 * size, 0.6 * size, 0.6 * size)
    out = []
    for wr, t in words:
        if wr.width > 4 * size or wr.height > 2 * size:
            continue                           # a note, not a letter
        c = fitz.Point((wr.x0 + wr.x1) / 2, (wr.y0 + wr.y1) / 2)
        if inner.contains(c):
            out += [(k, True) for k in tokens(t)]
        elif near.intersects(wr):
            out += [(k, False) for k in tokens(t)]
    return out


def classify(name, letters, dev=None, mod=None):
    """(new name, why) for a symbol counted as `name` with `letters` [(token,
    inside)] in or beside it; (None, "") when it stays."""
    dev = DEVICES if dev is None else dev
    mod = MODIFIERS if mod is None else mod
    fam = family(name)
    device, mods = None, []
    for tok, inside in letters:
        if tok in dev and device is None:
            # a device letter beside (not in) a switch or receptacle could
            # be the next symbol's: only a letter inside it, or one of
            # two or more characters beside it, counts
            if inside or len(tok) >= 2:
                device = (tok, dev[tok])
        elif tok in mod:
            if mod[tok] not in mods:
                mods.append(mod[tok])
        elif _HEIGHT.match(tok):
            h = f'at {_HEIGHT.match(tok).group(1)}"'
            if h not in mods:
                mods.append(h)
    base = str(name or "Count")
    why = []
    if device:
        tok, dname = device
        dfam = family(dname)
        if fam and dfam == fam:
            # the same family: the letter says which one ("S3" on a switch)
            if dname.lower() != base.lower() and "," in dname:
                base = dname
                why.append(f"{tok}: {dname.lower()}")
        else:
            base = dname
            why.append(f"{tok} in the symbol: a {dname.lower()}, not "
                       f"{name}")
    mods.sort(key=lambda m: ORDER.index(m) if m in ORDER else 99)
    if mods:
        why.append(", ".join(mods))
        base = f"{base} - {', '.join(mods)}"
    base = base[:60]
    if base == name:
        return None, ""
    return base, "; ".join(why)


def split_hits(doc, name, hits, voc=None):
    """{name: [hits]} - hits (page, rect) not yet added, split by the
    letters in or beside each. Each moved hit gets "why"."""
    dev, mod = voc or vocab(doc)
    cache, out = {}, {}
    for h in hits:
        p = h["page"]
        if p not in cache:
            cache[p] = _words(doc[p])
        new, why = classify(name, letters_at(cache[p], h["rect"]), dev,
                            mod)
        if new:
            h = dict(h, why=why)
        out.setdefault(new or name, []).append(h)
    return out


def plan(doc, names=None, voc=None):
    """What each count markup on the drawings becomes: [{"page", "ref",
    "old", "new", "why"}] for the ones whose letters change them. `names`
    (optional): only those count items."""
    from . import annotate
    dev, mod = voc or vocab(doc)
    cache, shapes, rows = {}, {}, []
    for it in annotate.takeoff_items(doc):
        if it["type"] != "count":
            continue
        name = it["group"] or "Count"
        if names is not None and name not in names:
            continue
        p = it["page"]
        if p not in cache:
            cache[p] = _words(doc[p])
            shapes[p] = _shapes(doc[p])
        box = symbol_box(shapes[p], it["rect"])
        new, why = classify(name, letters_at(cache[p], box), dev, mod)
        if new:
            rows.append({"page": p, "ref": it["ref"], "old": name,
                         "new": new, "why": why,
                         "value": it.get("value", 1)})
    return rows


def summary(rows):
    """[{"old", "new", "n", "why"}]: how many moved from each item to each
    new one."""
    by = {}
    for r in rows:
        k = (r["old"], r["new"])
        s = by.setdefault(k, {"old": r["old"], "new": r["new"], "n": 0,
                              "why": r["why"]})
        s["n"] += int(round(float(r.get("value") or 1)))
    return sorted(by.values(), key=lambda s: (s["old"], -s["n"]))


def marks(rows, only=None):
    """The set_annot marks that move each markup to its new item. `only`
    (optional): a set of (old, new) pairs to do."""
    return [(r["page"], "set_annot", dict(r["ref"], group=r["new"]))
            for r in rows if only is None or (r["old"], r["new"]) in only]


def split_found(doc, found):
    """Legend counts ([{"name", "hits", ...}], tradetakeoff.legend_counts)
    split by the letters at each symbol: the same list shape, a moved
    share as its own entry with "split_from". A device letter's entry
    joins an entry of that name already there."""
    voc = vocab(doc)
    out, by = [], {}
    for f in found:
        for name, hits in split_hits(doc, f["name"], f["hits"],
                                     voc).items():
            if name in by:
                by[name]["hits"] += hits
                continue
            e = dict(f, name=name, hits=list(hits))
            if name != f["name"]:
                e["split_from"] = f["name"]
            by[name] = e
            out.append(e)
    out.sort(key=lambda e: -len(e["hits"]))
    return out
