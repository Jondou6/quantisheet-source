"""Bill review (gap 20, Dec 29): two things a quantity surveyor checks in
a bill before it goes out, that Estimate Error Check doesn't.

1. Measuring aids that slipped into the bill. A perimeter drawn to check a
   room, a girth taken to work out a wall, a "test" line - drawn as
   takeoff, they land in the quantities. Found by name ("check", "girth",
   "temp", "ref", "test", "scratch", "aid", "verify", "do not use") and by
   takeoff with no item name at all (a quick "Length" or "Area" nobody
   named). Leave Out of Totals keeps the markup on the sheet and takes it
   out of every quantity, estimate and export (annotate.totals_items reads
   the list); Put Back undoes it.
2. Short item names. "GWB", "ACT-1", "CMU 8" or "Base" tells the client
   and the next estimator little. Each short name gets a fuller
   description from the trade's abbreviations, the cost code's division
   and what was measured ("Gypsum wallboard - Finishes, measured as
   area"). Use It writes it: an added line's description changes; a
   takeoff group keeps its name on the drawings and the bill (Export My
   Estimate) shows the fuller one.

    review(doc) -> {"aids", "left_out", "short", "dupes": [...]}
    duplicates(doc) -> the same scope under two names (chief's 2nd pass)
    leave_out(doc, name, type, unit, on=True)
    use_description(doc, finding, text=None)
"""
import json
import logging
import re
from decimal import Decimal

from .. import csi, dmoney, embfiles
from ..dmoney import c2 as _c2

log = logging.getLogger(__name__)

AIDS_FILE = "quantisheet_measuring_aids.json"
MAX_AIDS = 500

AID_WORDS = re.compile(
    r"\b(check|checking|chk|girth|perimeter check|temp|tmp|test|testing|"
    r"scratch|aid|ref|reference|verify|verification|trial|dummy|ignore|"
    r"do not use|do not count|not for bill|dnu|construction line|"
    r"guide ?line|helper)\b", re.I)
DEFAULT_NAMES = {"length", "area", "count", "volume", "distance",
                 "perimeter", "measurement", "polyline", "line", "ai"}

ABBR = {
    "gwb": "gypsum wallboard", "gyp": "gypsum", "gyp bd": "gypsum board",
    "act": "acoustical ceiling tile", "cmu": "concrete masonry units",
    "vct": "vinyl composition tile", "lvt": "luxury vinyl tile",
    "ssv": "solid surface", "cpt": "carpet", "cpt tile": "carpet tile",
    "rb": "rubber base", "vb": "vinyl base", "ct": "ceramic tile",
    "pt": "paint", "ptd": "painted", "wc": "wall covering",
    "frp": "fiberglass reinforced panels", "epx": "epoxy",
    "conc": "concrete", "sog": "slab on grade", "ftg": "footing",
    "ftgs": "footings", "fdn": "foundation", "reinf": "reinforcing",
    "rebar": "reinforcing steel", "wwf": "welded wire fabric",
    "rcp": "reinforced concrete pipe", "hdpe": "HDPE pipe",
    "pvc": "PVC pipe", "di": "ductile iron pipe", "dip": "ductile iron "
    "pipe", "cip": "cast iron pipe", "cpvc": "CPVC pipe",
    "san": "sanitary", "stm": "storm", "wtr": "water", "dom": "domestic",
    "hw": "hot water", "cw": "cold water", "vtr": "vent through roof",
    "co": "cleanout", "fd": "floor drain", "rd": "roof drain",
    "wt": "wall type", "ext": "exterior", "int": "interior",
    "hm": "hollow metal", "hmf": "hollow metal frame", "sc": "solid core",
    "wd": "wood", "alum": "aluminum", "sf": "storefront", "glz": "glazing",
    "insul": "insulation", "batt": "batt insulation",
    "eifs": "exterior insulation and finish system",
    "tpo": "TPO roof membrane", "epdm": "EPDM roof membrane",
    "mtl": "metal", "stl": "steel", "galv": "galvanized",
    "bm": "beam", "col": "column", "jst": "joist", "dk": "deck",
    "abc": "aggregate base course", "agg": "aggregate", "asph": "asphalt",
    "ac": "asphalt concrete", "hma": "hot mix asphalt",
    "c&g": "curb and gutter", "swk": "sidewalk", "sw": "sidewalk",
    "emt": "EMT conduit", "rgs": "rigid galvanized steel conduit",
    "mc": "MC cable", "recp": "receptacle", "sw.": "switch",
    "lt": "light fixture", "fixt": "fixture", "pnl": "panel",
    "xfmr": "transformer", "disc": "disconnect",
    "fa": "fire alarm", "spk": "sprinkler", "spr": "sprinkler",
    "vav": "VAV box", "rtu": "rooftop unit", "ahu": "air handling unit",
    "ef": "exhaust fan", "fcu": "fan coil unit", "dmpr": "damper",
    "sa": "supply air", "ra": "return air", "ea": "exhaust air",
    "dwg": "drawing", "typ": "typical", "demo": "demolition",
    "rem": "remove", "r&r": "remove and replace", "ff": "finish floor",
    "acp": "acoustical panel", "clg": "ceiling", "flr": "floor",
    "bd": "board", "pnl.": "panel", "ptn": "partition",
}
KIND_WORD = {"length": "measured as length", "area": "measured as area",
             "count": "counted", "volume": "measured as volume",
             "roof": "measured as sloped roof area",
             "ai": "worked out from notes and schedules",
             "set": "from the generated set"}
SHORT_WORDS = 2
SHORT_CHARS = 14


# ---- the list of aids -----------------------------------------------------

def aids(doc):
    """[(name, type, unit)] taken out of totals as measuring aids."""
    try:
        if doc is None or AIDS_FILE not in doc.embfile_names():
            return []
        data = json.loads(doc.embfile_get(AIDS_FILE).decode("utf-8"))
        out = []
        for x in (data.get("aids") if isinstance(data, dict) else []) or []:
            if isinstance(x, list) and len(x) == 3:
                out.append(tuple(str(v)[:200] for v in x))
        return out[:MAX_AIDS]
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the measuring aids", exc_info=True)
        return []


def leave_out(doc, name, mtype, unit, on=True):
    """Take a takeoff group out of every total (on) or put it back."""
    have = aids(doc)
    k = (str(name), str(mtype), str(unit))
    if on and k not in have:
        have.append(k)
    elif not on and k in have:
        have.remove(k)
    embfiles.put(doc, AIDS_FILE, json.dumps(
        {"version": 1, "aids": [list(x) for x in have]}).encode("utf-8"),
        "QuantiSheet measuring aids (left out of totals)")
    return have


def is_aid(it, aid_set):
    """For annotate.totals_items: is this item in a group left out?"""
    name = it.get("group") or str(it.get("type") or "").title()
    return (name, str(it.get("type") or ""), str(it.get("unit") or "")) \
        in aid_set


# ---- finding them ---------------------------------------------------------

def _groups(doc):
    from .. import estimate
    try:
        return estimate.lines(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("takeoff groups unavailable", exc_info=True)
        return []


def suggest(desc, code="", mtype=""):
    """A fuller description for a short name, or '' when it has nothing
    to add."""
    raw = " ".join(str(desc or "").split())
    if not raw:
        return ""
    words = re.split(r"(\s+|[-/,()])", raw)
    out = []
    changed = False
    for w in words:
        low = w.lower().strip(".")
        if low in ABBR:
            exp = ABBR[low]
            out.append(exp[:1].upper() + exp[1:] if not out else exp)
            changed = True
        else:
            out.append(w)
    text = "".join(out).strip()
    # a type mark ("WT-A", "A", "2A") on its own: say what it is
    if re.fullmatch(r"(?:type\s*)?[A-Z]?\d{0,2}[A-Z]?", raw, re.I) and \
            mtype in ("length", "area"):
        text = f"Type {raw}"
        changed = True
    bits = [text]
    c = csi.parse_code(code or "")
    if c and c[:2] in csi.DIVISIONS:
        t = csi.DIVISIONS[c[:2]]
        if t.lower() not in text.lower():
            bits.append(t[:1].upper() + t[1:])
            changed = True
    if mtype in KIND_WORD:
        bits.append(KIND_WORD[mtype])
        changed = True
    if not changed:
        return ""
    s = " - ".join(bits[:2]) + (f", {bits[2]}" if len(bits) > 2 else "")
    return s[:300] if s.lower() != raw.lower() else ""


def _is_short(desc):
    d = " ".join(str(desc or "").split())
    if not d:
        return True
    toks = d.split()
    return len(toks) <= SHORT_WORDS or len(d) <= SHORT_CHARS or \
        any(t.lower().strip(".") in ABBR for t in toks)


def review(doc):
    from .. import estimate_lines
    from . import linesource as LS
    out = {"aids": [], "left_out": [], "short": [], "dupes": []}
    if doc is None:
        return out
    out["dupes"] = duplicates(doc)
    left = aids(doc)
    out["left_out"] = [{"name": n, "type": t, "unit": u} for n, t, u in left]
    recs = LS.read(doc)["lines"]
    for g in _groups(doc):
        name, t, u = g["name"], g["type"], g["unit"]
        why = ""
        m = AID_WORDS.search(name)
        if m:
            why = f'its name says "{m.group(0)}"'
        elif name.strip().lower() in DEFAULT_NAMES and t in (
                "length", "area", "volume"):
            why = "nobody named it (a quick measurement?)"
        if why:
            out["aids"].append({
                "name": name, "type": t, "unit": u,
                "qty": g.get("adjusted", g.get("quantity")),
                "total": g.get("total", 0.0), "count": g.get("count", 0),
                "pages": g.get("pages", ""), "why": why,
                "text": (f"{name} ({_c2(g.get('quantity', 0)):,.2f} {u}, "
                         f"{g.get('count', 0)} markup"
                         f"{'s' if g.get('count', 0) != 1 else ''}, "
                         f"p. {g.get('pages', '')}): {why}.")})
            continue
        key = LS.group_key(name, t, u)
        if recs.get(key, {}).get("full_desc") or not _is_short(name):
            continue
        s = suggest(name, g.get("code", ""), t)
        if s:
            out["short"].append({"kind": "takeoff", "key": key,
                                 "desc": name, "suggest": s})
    for ln in estimate_lines.read(doc):
        if not _is_short(ln["desc"]):
            continue
        mt = ""
        if ln.get("link"):
            mt = ln["link"].get("type", "")
        s = suggest(ln["desc"], ln.get("code", ""), mt)
        if s:
            out["short"].append({"kind": "added",
                                 "key": LS.line_key(ln["id"]),
                                 "line_id": ln["id"], "desc": ln["desc"],
                                 "suggest": s})
    return out


# ---- the same scope under another name (chief's second pass, Dec 29) -----
#
# Error Check catches a line typed twice. This catches the same work under
# two names: "Master closet allowance" and "Allowance - mstr closet
# shelving" at the same $11,088; "Base trim" and "Baseboard / casing".

SYN = {"mstr": "master", "mbr": "master", "clst": "closet", "clos": "closet",
       "wic": "closet", "bsmt": "basement", "bath": "bathroom",
       "ba": "bathroom", "kit": "kitchen", "casing": "trim",
       "molding": "trim", "moulding": "trim", "baseboard": "trim",
       "gwb": "drywall", "gyp": "drywall", "sheetrock": "drywall",
       "gypsum": "drywall", "conc": "concrete", "flr": "floor",
       "flooring": "floor", "clg": "ceiling", "ext": "exterior",
       "int": "interior", "elec": "electrical", "plumb": "plumbing",
       "ptg": "paint", "painting": "paint", "cab": "cabinet",
       "cabinetry": "cabinet", "ctop": "countertop", "counter": "countertop",
       "demo": "demolition", "insul": "insulation"}
DUP_SKIP = {"allowance", "allow", "and", "the", "for", "with", "install",
            "installation", "labor", "material", "materials", "supply",
            "furnish", "provide", "new", "misc", "work", "per", "all",
            "each", "item", "line", "level", "room", "area", "type", "of"}


def _dup_words(desc):
    out = set()
    for w in re.findall(r"[a-z][a-z0-9]+", str(desc or "").lower()):
        w = SYN.get(w, w)
        for end in ("ings", "ing", "es", "s"):
            if w.endswith(end) and len(w) - len(end) >= 4:
                w = w[:-len(end)]
                break
        w = SYN.get(w, w)
        if w not in DUP_SKIP and len(w) > 2:
            out.add(w)
    return out


def duplicates(doc):
    """[{a, b, why, amount_a, amount_b, keys}] - pairs of priced lines that
    look like the same scope under different names."""
    from .. import estimate_export
    try:
        rows = [r for r in estimate_export.collect(doc) if r["total"]]
    except Exception:                                     # noqa: BLE001
        return []
    words = [_dup_words(r["desc"]) for r in rows]
    out = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if " ".join(a["desc"].lower().split()) == \
                    " ".join(b["desc"].lower().split()):
                continue                       # Error Check's own case
            wa, wb = words[i], words[j]
            shared = wa & wb
            if not shared:
                continue
            why = ""
            ta, tb = a["total"], b["total"]
            if abs(ta - tb) <= max(ta, tb) * Decimal("0.005"):
                why = f"same amount ({dmoney.fmt(ta)}) and both say " \
                      f"\"{', '.join(sorted(shared))}\""
            elif len(shared) >= 2 and len(shared) / len(wa | wb) >= 0.5:
                why = "the same words: " + ", ".join(sorted(shared))
            elif len(shared) >= 2 and (wa <= wb or wb <= wa):
                why = "one name is inside the other"
            if why:
                out.append({"a": a["desc"], "b": b["desc"], "why": why,
                            "amount_a": ta, "amount_b": tb,
                            "keys": [a["key"], b["key"]],
                            "text": f"{a['desc']} ({dmoney.fmt(ta)}) and "
                                    f"{b['desc']} ({dmoney.fmt(tb)}): "
                                    f"{why} - the same scope twice?"})
    return out


def use_description(doc, finding, text=None):
    """Write the fuller description (the suggestion, or `text`)."""
    from .. import estimate_lines
    from . import linesource as LS
    text = " ".join(str(text if text is not None else
                        finding["suggest"]).split())[:300]
    if not text:
        return ""
    if finding["kind"] == "added":
        estimate_lines.update(doc, finding["line_id"], desc=text)
    else:
        LS.set_fields(doc, finding["key"], full_desc=text)
    return text


# ---- rates, missing items and "ask about this bill" (Dec 30) ---------------
#
# What HERON's bill review does that ours didn't: it checks the rates and
# the items missing, and takes a question about the bill. Like the rest of
# Bill Review these are suggestions only - nothing in the estimate changes
# until a person picks a change.

RATE_RULES = ("outlier", "unit_cost_far", "no_cost", "crew_rate",
              "bid_plug")


def rates(doc):
    """[{item, why, rule, severity, text}] - unit rates worth a second
    look: far from your own history, far off the job's other lines in the
    same unit, a quantity with no rate, a production rate far from the
    library (Estimate Error Check's rate rules, read here as suggestions)."""
    from . import checks
    try:
        found = checks.run(doc, off=())
    except Exception:                                     # noqa: BLE001
        log.warning("rate checks failed", exc_info=True)
        return []
    out = []
    for f in found:
        if f["rule"] not in RATE_RULES:
            continue
        out.append({"item": f["item"], "why": f["message"], "rule": f["rule"],
                    "severity": f["severity"],
                    "label": checks.RULES.get(f["rule"], f["rule"]),
                    "text": f"{f['item']}: {f['message']}"})
    return out + similar_rates(doc)


RATE_FAR = Decimal(3)        # like lines this many times apart


def similar_rates(doc):
    """Lines of the same kind of work in the same unit whose rates are
    RATE_FAR or more times apart ("Gypsum board walls" at $1.50/sf and
    "Gypsum board ceilings" at $200/sf): a typo or a wrong unit?"""
    from .. import estimate_export
    try:
        rows = [r for r in estimate_export.collect(doc)
                if r["unit_cost"] > 0 and r["unit"]]
    except Exception:                                     # noqa: BLE001
        return []
    words = [_dup_words(r["desc"]) for r in rows]
    out, seen = [], set()
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if a["unit"].lower() != b["unit"].lower() or \
                    not (words[i] & words[j]):
                continue
            hi, lo = (a, b) if a["unit_cost"] >= b["unit_cost"] else (b, a)
            if hi["unit_cost"] < lo["unit_cost"] * RATE_FAR:
                continue
            if hi["desc"] in seen:
                continue
            seen.add(hi["desc"])
            x = _c2(hi["unit_cost"] / lo["unit_cost"])
            why = (f"{dmoney.fmt(hi['unit_cost'])} per {hi['unit']}, but "
                   f"{lo['desc']} is {dmoney.fmt(lo['unit_cost'])} per "
                   f"{lo['unit']} ({x:,.1f}x) - a typo or a wrong unit?")
            out.append({"item": hi["desc"], "why": why, "rule": "similar",
                        "severity": "warning",
                        "label": "Rate far from a like line",
                        "text": f"{hi['desc']}: {why}"})
    return out


def missing(doc):
    """[{item, why, where, text}] - items the drawings name or a counted
    item needs that have no line (Scope Sweep's findings not yet decided),
    as suggestions. Reads every sheet's words, so it's run on request."""
    from . import scopesweep
    try:
        res = scopesweep.sweep(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("missing items not checked", exc_info=True)
        return []
    out = []
    for m in res["missing"]:
        if m["decision"]:
            continue
        out.append({"item": m["item"], "where": m["sheets"],
                    "why": "on the drawings, no estimate line" +
                           (f" ({m['qty']:g} {m['unit'].upper()} stated)"
                            if m["qty"] else ""),
                    "text": m["text"]})
    for n in res["needs"]:
        if n["decision"]:
            continue
        out.append({"item": f"{n['need'][:1].upper() + n['need'][1:]} for "
                            f"{n['have']}", "where": "",
                    "why": "counted items usually need it", "text": n["text"]})
    for z in res["zero"]:
        out.append({"item": z["item"], "where": "", "why": "in the bill at $0",
                    "text": z["text"]})
    return out


ASK_STOP = set("""a an and are as at be by can do does for from has have how
i in into is it its may of on or our that the their there these this to was
we what when where which who will with would you your any all about please
tell me give show list find much many bill estimate line lines item items
total cost costs price priced""".split())


def _ask_words(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", str(text).lower()):
        w = SYN.get(w, w)
        if w in ASK_STOP or len(w) < 2:
            continue
        out.add(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


def ask(doc, question):
    """Answer a question about the bill from the bill itself (no AI,
    nothing leaves the device): {"answer", "lines": [{desc, qty, unit,
    unit_cost, total, share}]}. Understands "biggest", "allowances",
    "not priced", "labor hours", "division 09" / "finishes", and otherwise
    finds the lines whose words match and adds them up."""
    from .. import estimate_export
    from . import linesource as LS
    q = " ".join(str(question or "").split())
    if not q:
        return {"answer": "Type a question about the bill, such as \"how "
                          "much drywall\", \"biggest lines\", \"what's not "
                          "priced\" or \"division 09\".", "lines": []}
    low = q.lower()
    rws = LS.rows(doc)
    total = sum((r["total"] for r in rws), Decimal(0))

    def pick(rs, head):
        rs = list(rs)
        amt = sum((r["total"] for r in rs), Decimal(0))
        lines = [{"desc": r["full_desc"] or r["desc"], "qty": r["qty"],
                  "unit": r["unit"], "total": r["total"],
                  "share": r.get("share", Decimal(0))} for r in rs]
        if not rs:
            return {"answer": head + " None in this bill.", "lines": []}
        qty = {}
        for r in rs:
            if r["qty"] and r["unit"]:
                qty[r["unit"]] = qty.get(r["unit"], Decimal(0)) + r["qty"]
        qtxt = "; ".join(f"{v.normalize():,f} {u}" for u, v in qty.items()
                         if len(qty) <= 3)
        pct = (amt / total * 100).quantize(Decimal("0.1")) if total else 0
        return {"answer": f"{head} {len(rs)} line(s), {dmoney.fmt(amt)} "
                          f"({pct}% of {dmoney.fmt(total)})"
                          + (f"; {qtxt}" if qtxt else "") + ".",
                "lines": lines}
    if re.search(r"\b(biggest|largest|most expensive|top|drives?)\b", low):
        return pick(LS.biggest(rws, 5), "The biggest lines:")
    if re.search(r"\b(not priced|unpriced|no price|missing price|open)\b",
                 low):
        return pick([r for r in rws if not r["total"]],
                    "Lines with no price:")
    if re.search(r"\ballowances?\b", low):
        return pick([r for r in rws if r["basis"] == "allowance"],
                    "Allowances:")
    if re.search(r"\b(assum|unsure|not sure|confirm)", low):
        return pick([r for r in rws if r["status"] != "confirmed"],
                    "Lines not confirmed yet:")
    if re.search(r"\blabou?r hours?\b|\bhours\b", low):
        from . import laborhours
        lh = laborhours.rows(doc)
        h = laborhours.total(lh)
        return {"answer": f"{_c2(h):,.2f} labor hour(s) on {len(lh)} "
                          "line(s) (Estimate > Labor Hours shows how each "
                          "was worked out).", "lines": []}
    m = re.search(r"\bdiv(?:ision)?\.?\s*(\d{1,2})\b", low)
    div = m.group(1).zfill(2) if m else next(
        (k for k, v in csi.DIVISIONS.items() if v.lower() in low), None)
    if div:
        coded = {r["key"]: r for r in estimate_export.collect(doc)}
        sel = [r for r in rws if (coded.get(r["key"]) or {}).get(
            "division") == div or str(r.get("code") or "")[:2] == div]
        return pick(sel, f"Division {div} "
                         f"({csi.DIVISIONS.get(div, '').title()}):")
    words = _ask_words(q)
    if not words:
        return {"answer": f"The bill totals {dmoney.fmt(total)} on "
                          f"{len(rws)} line(s).", "lines": []}
    if words <= {"sum", "grand", "bid", "everything", "whole", "job"}:
        return {"answer": f"The bill totals {dmoney.fmt(total)} on "
                          f"{len(rws)} line(s).", "lines": []}
    hits = []
    for r in rws:
        w = _dup_words(f"{r['full_desc']} {r['desc']}") | _ask_words(
            f"{r['full_desc']} {r['desc']} {r.get('code') or ''}")
        n = len(words & w)
        if n:
            hits.append((n, r))
    if not hits:
        return {"answer": "No line in the bill mentions "
                          + ", ".join(sorted(words)) + ". If it should be "
                          "there, Scope Sweep checks the drawings for it.",
                "lines": []}
    best = max(n for n, _r in hits)
    return pick([r for n, r in hits if n == best],
                "Lines about " + ", ".join(sorted(words)) + ":")
