"""Sub quote gaps against our takeoff (Dec 1, Jon: "Drop in sub quotes and
it flags scope gaps against your takeoff, like 'electrical quote excludes
fire alarm'"). Shown in the Leveling Board, under the board.

The board (levelboard.py) already turns a quote's exclusions into red
cells - but only for the rows on that trade's scope sheet, and only when
the exclusion's wording is close to the row's. An electrical quote that
says "Fire alarm system by others" names none of the board's rows, and
the fire alarm devices may sit in another division of our takeoff. This
reads every quote on the board against the WHOLE takeoff:

* an exclusion is matched to our takeoff items by what it is about, not
  only its wording: a short list of scope families ("fire alarm" takes in
  smoke detectors, horn/strobes, pull stations, the FACP...; "low
  voltage" data and telecom...), each with its CSI division, plus the
  board's own word match;
* every row of the board that a quote neither prices nor excludes is a
  gap too - "doesn't mention";
* each gap carries our quantity and, when the estimate prices it, what
  it costs us (quantity x our unit cost) - the money left out of the
  number if the gap isn't plugged;
* an exclusion that matches nothing we took off is still listed (as
  "nothing in the takeoff"), so it is seen.

No AI; every finding quotes the bidder's own words.

    gaps(doc, package) -> [finding]
    text(finding) -> "Sparky Electric excludes fire alarm - your takeoff
                      has Smoke Detector 14 EA, Horn/Strobe 9 EA"
"""
import re
from decimal import Decimal

from . import bidday, levelboard as LB

EXCLUDED, NOT_QUOTED, NOT_IN_TAKEOFF = "excluded", "not quoted", \
    "nothing in the takeoff"

# family: (CSI divisions, words that mean it). A takeoff item is in a
# family when its name has one of the words; an exclusion is about a
# family when it has the family's name or one of its words.
FAMILIES = {
    "fire alarm": (("28",), (
        "fire alarm", "smoke detector", "smoke det", "heat detector",
        "duct detector", "horn strobe", "horn/strobe", "strobe", "horn",
        "pull station", "manual station", "facp", "fire alarm panel",
        "annunciator", "notification appliance", "nac panel",
        "fire alarm control panel", "alarm control panel",
        "monitor module", "control module", "speaker strobe")),
    "security": (("28",), (
        "security", "access control", "card reader", "cctv", "camera",
        "intrusion", "door contact", "motion detector")),
    "low voltage": (("27",), (
        "low voltage", "data", "telecom", "telephone", "voice", "cat6",
        "cat 6", "cat5", "fiber", "communications", "av ", "audio visual",
        "structured cabling", "wap", "wireless access")),
    "lighting fixtures": (("26",), (
        "light fixture", "lighting fixture", "luminaire", "fixture type",
        "troffer", "downlight", "exit sign", "emergency light")),
    "lighting controls": (("26",), (
        "lighting control", "occupancy sensor", "vacancy sensor",
        "dimmer", "daylight sensor")),
    "temporary power": (("01", "26"), (
        "temporary power", "temp power", "temporary lighting",
        "temporary electric")),
    "generator": (("26", "48"), ("generator", "transfer switch", "ats")),
    "trenching": (("31", "26", "33"), (
        "trench", "excavation", "backfill", "trenching")),
    "concrete pads": (("03",), (
        "housekeeping pad", "equipment pad", "concrete pad")),
    "core drilling": (("03",), ("core drill", "core drilling", "coring")),
    "firestopping": (("07",), ("firestop", "fire stop", "fire caulk",
                               "penetration seal")),
    "patching and painting": (("09",), ("patch", "painting", "paint")),
    "demolition": (("02",), ("demolition", "demo", "removal")),
    "fire sprinkler": (("21",), ("sprinkler", "fire protection",
                                 "standpipe", "fire pump")),
    "plumbing fixtures": (("22",), (
        "plumbing fixture", "water closet", "lavatory", "urinal", "sink",
        "mop sink", "drinking fountain", "water heater")),
    "gas piping": (("22", "23"), ("gas pipe", "gas piping", "natural gas",
                                  "gas line")),
    "insulation": (("22", "23"), ("insulation", "insulate", "pipe wrap",
                                  "duct wrap", "pipe insulation",
                                  "duct insulation")),
    "building insulation": (("07",), ("batt insulation", "rigid insulation",
                                      "building insulation",
                                      "spray foam")),
    "controls": (("23", "25"), ("controls", "bas", "bms", "ddc",
                                "thermostat", "temperature control")),
    "test and balance": (("23",), ("test and balance", "testing and balancing",
                                   "balancing")),
    "ductwork": (("23",), ("ductwork", "supply duct", "return duct",
                           "exhaust duct", "round duct", "spiral duct",
                           "rectangular duct", "diffuser", "grille",
                           "register")),
    "roof penetrations": (("07",), ("roof penetration", "roof curb",
                                    "flashing", "pipe boot")),
    "permits": (("01",), ("permit", "permits", "plan review fee")),
    "bonds": (("01",), ("bonds", "performance bond", "payment bond")),
    "dumpsters and cleanup": (("01",), ("dumpster", "clean up", "cleanup",
                                        "debris", "disposal", "haul off")),
    "hardware": (("08",), ("hardware", "door hardware", "closer",
                           "lockset", "hinge")),
    "glazing": (("08",), ("glass", "glazing", "storefront", "window")),
}
# words that alone say nothing about scope
_SKIP = {"by others", "others", "other", "by", "owner", "gc", "general contractor",
         "excluded", "exclude", "excludes", "not included", "no", "all",
         "any", "the", "and", "or", "of", "for", "to", "in", "work",
         "system", "systems"}


def _one(w):
    """A word without its plural ending: stations -> station."""
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us")):
        return w[:-1]
    return w


def _norm(t):
    """Lower case, words only (a slash splits words), each word singular:
    'Horn/Strobes & Pull Stations' -> ' horn strobe and pull station '."""
    t = str(t or "").lower().replace("&", " and ")
    return " " + " ".join(_one(w) for w in
                          re.sub(r"[^a-z0-9 ]", " ", t).split()) + " "


def _has(text, word):
    return _norm(word) in text


def families_of(text, specific=False):
    """The scope families a piece of text is about. With `specific`, a
    family found only through words that sit inside another family's
    longer phrase is left out: "Batt Insulation" is building insulation,
    not also the plumber's pipe insulation (Chief's B4, Dec 1)."""
    t = _norm(text)
    best = {}
    for fam, (_div, words) in FAMILIES.items():
        hits = [w for w in (fam,) + tuple(words) if _has(t, w)]
        if hits:
            best[fam] = max(hits, key=len)
    if specific:
        def inside(a, b):
            a, b = " " + _norm(a).strip() + " ", " " + _norm(b).strip() + " "
            return a != b and a in b
        best = {f: w for f, w in best.items()
                if not any(inside(w, o) for g, o in best.items() if g != f)}
    return [f for f in FAMILIES if f in best]


def _item_families(item):
    return set(families_of(item["name"], specific=True))


def takeoff_items(doc):
    """Our takeoff as [{name, qty, unit, code, division, unit_cost}]."""
    from .. import csi, estimate
    out = []
    for g in estimate.lines(doc):
        q = float(g.get("quantity") or 0)
        if not q:
            continue
        code = csi.parse_code(g.get("code") or "") or ""
        try:
            uc = Decimal(str(g.get("unit_cost") or 0))
        except Exception:                                 # noqa: BLE001
            uc = Decimal(0)
        out.append({"name": g["name"], "qty": q, "unit": g.get("unit", ""),
                    "code": code, "division": code[:2], "unit_cost": uc})
    return out


def matches(exclusion, items):
    """The takeoff items an exclusion takes out: same scope family (by
    name), or a close match of the words. [(item, why)]."""
    fams = families_of(exclusion)
    got, seen = [], set()
    for it in items:
        why = ""
        common = set(fams) & _item_families(it)
        # a coded item of another trade isn't what this exclusion means
        # (a plumber's "insulation" is not the batts in division 07)
        common = {f for f in common if not it["division"] or
                  it["division"] in FAMILIES[f][0]}
        if common:
            why = sorted(common)[0]
        elif LB.similar(_strip(exclusion), it["name"]) >= LB.MATCH:
            why = "same words"
        if why and it["name"] not in seen:
            seen.add(it["name"])
            got.append((it, why))
    return got


def _strip(exclusion):
    """'Fire alarm system by others.' -> 'fire alarm'."""
    words = [w for w in _norm(exclusion).split() if w not in _SKIP]
    return " ".join(words)


_TAIL = re.compile(r"\s*\b(by others|by owner|by the owner|by gc|by the "
                   r"general contractor|not included|is excluded|are "
                   r"excluded|excluded)\b.*$", re.I)


def _about(exclusion):
    """'Fire alarm system by others.' -> 'fire alarm system'."""
    t = " ".join(str(exclusion or "").split()).strip(" .;:,")
    t = _TAIL.sub("", t).strip(" .;:,-")
    return (t or str(exclusion or "")).lower()


def plain(exclusion):
    """An exclusion as a proposal would list it: the sub's words without
    "by others" and the like. 'Fire alarm by GC.' -> 'Fire alarm'."""
    t = " ".join(str(exclusion or "").split()).strip(" .;:,")
    t = _TAIL.sub("", t).strip(" .;:,-") or t
    return t[:1].upper() + t[1:]


def _cost(items):
    total, priced = Decimal("0.00"), 0
    for it in items:
        if it["unit_cost"]:
            total += (it["unit_cost"] * Decimal(str(it["qty"]))).quantize(
                Decimal("0.01"))
            priced += 1
    return (total if priced else None), priced == len(items)


def _covered(bidder, fam_or_words):
    """True when the quote's inclusions say it does that after all."""
    for inc in bidder.get("inclusions") or []:
        if fam_or_words and (set(families_of(inc)) & set(fam_or_words)):
            return True
    return False


def gaps(doc, package, items=None):
    """Every quote on the board read against our whole takeoff:
    [{bidder, kind, words, about, items: [{name, qty, unit, code}],
    cost (Decimal or None), cost_all, row}] - excluded first (biggest
    cost first), then not quoted, then exclusions we took nothing off
    for."""
    sheet = bidday.load(doc, package)
    if sheet is None:
        raise bidday.BidDayError(f"No package named {package!r}.")
    items = takeoff_items(doc) if items is None else items
    out = []
    rows = {s["id"]: s for s in sheet["scope"]}
    for b in sheet["bidders"]:
        named = set()
        for ex in b.get("exclusions") or []:
            hit = matches(ex, items)
            fams = families_of(ex)
            if _covered(b, fams):
                continue
            if not hit:
                out.append({"bidder": b["name"], "kind": NOT_IN_TAKEOFF,
                            "words": ex, "about": ", ".join(fams) or
                            _about(ex), "items": [], "cost": None,
                            "cost_all": True, "row": None})
                continue
            its = [h[0] for h in hit]
            named |= {i["name"] for i in its}
            cost, cost_all = _cost(its)
            out.append({"bidder": b["name"], "kind": EXCLUDED, "words": ex,
                        "about": hit[0][1] if hit[0][1] != "same words"
                        else _about(ex),
                        "items": [_short(i) for i in its], "cost": cost,
                        "cost_all": cost_all, "row": None})
        # the board's rows the quote neither prices nor excludes
        for rid, s in rows.items():
            if rid in (b.get("prices") or {}) or \
                    rid in (b.get("excluded") or []):
                continue
            if not s.get("group") or s["desc"] in named:
                continue
            it = next((i for i in items if i["name"] == s["desc"]), None)
            if it is None:
                continue
            cost, cost_all = _cost([it])
            out.append({"bidder": b["name"], "kind": NOT_QUOTED,
                        "words": "", "about": s["desc"],
                        "items": [_short(it)], "cost": cost,
                        "cost_all": cost_all, "row": rid})
    order = {EXCLUDED: 0, NOT_QUOTED: 1, NOT_IN_TAKEOFF: 2}
    out.sort(key=lambda f: (order[f["kind"]], -(f["cost"] or 0),
                            f["bidder"], f["about"]))
    return out


def _short(i):
    return {"name": i["name"], "qty": i["qty"], "unit": i["unit"],
            "code": i["code"]}


def _q(v):
    return f"{v:,.1f}".rstrip("0").rstrip(".")


def _list(items, most=4):
    bits = [f"{i['name']} {_q(i['qty'])} {str(i['unit']).upper()}"
            for i in items[:most]]
    if len(items) > most:
        bits.append(f"{len(items) - most} more")
    return ", ".join(bits)


def money(d):
    return f"${d:,.0f}" if d is not None else ""


def text(f):
    """One finding as a sentence."""
    if f["kind"] == EXCLUDED:
        s = (f"{f['bidder']} excludes {f['about']} - your takeoff has "
             f"{_list(f['items'])}")
    elif f["kind"] == NOT_QUOTED:
        i = f["items"][0]
        s = (f"{f['bidder']}'s quote doesn't mention {i['name']} "
             f"({_q(i['qty'])} {str(i['unit']).upper()})")
    else:
        return (f"{f['bidder']} excludes {f['about']} - nothing in your "
                f"takeoff for it (\"{f['words']}\")")
    if f["cost"] is not None:
        s += f"; about {money(f['cost'])} at our cost" + (
            "" if f["cost_all"] else " (part not priced)")
    if f["words"]:
        s += f" (\"{f['words']}\")"
    return s


def summary(found):
    ex = sum(1 for f in found if f["kind"] == EXCLUDED)
    nq = sum(1 for f in found if f["kind"] == NOT_QUOTED)
    if not ex and not nq:
        return "No gaps against your takeoff in the quotes on this board."
    money_out = sum((f["cost"] for f in found
                     if f["cost"] is not None and f["kind"] != NOT_IN_TAKEOFF),
                    Decimal("0.00"))
    return (f"{ex} exclusion{'s' if ex != 1 else ''} and {nq} item"
            f"{'s' if nq != 1 else ''} not quoted against your takeoff"
            + (f" - about {money(money_out)} at our cost" if money_out
               else "") + ".")
