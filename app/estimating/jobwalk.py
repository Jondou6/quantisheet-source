"""Job-walk voice memo to a Good / Better / Best estimate (gap 21, Dec 29).

Walk the job, talk ("replace three windows in the back bedroom, about 400
square feet of deck, the water heater is 15 years old, gutters on the
front, 60 feet"), and the memo becomes a priced estimate with three
choices.

The memo is text: typed, pasted, a phone's own dictation (the keyboard's
microphone key on iPhone, iPad and Android, Win+H on Windows, Fn Fn on a
Mac), or the voice notes already in this job's Daily Reports. No audio
leaves the device and no AI is used: the words are read against a list of
job-walk items (windows, doors, deck, roof, siding, paint, flooring,
water heater, furnace...), each with its unit and what Good, Better and
Best mean for it ("vinyl / fiberglass / wood-clad").

Prices are YOURS - QuantiSheet ships none:
  * a service price book task that names the item: its Good, Better and
    Best tasks when the book has them, else its price is Good;
  * otherwise you type the Good price; Better and Best are Good times
    the tier factors (1.35 and 1.8 to start; a setting).

    parse(text) -> [item]       what the memo names, with quantities
    price(items, book=None) -> items with "good", "better", "best"
    totals(items) -> {"Good": Decimal, ...}
    make_quote(items, customer, site, ...) -> the service quote's id
    add_to_estimate(doc, items, tier) -> line ids
"""
import re
from decimal import Decimal

from .. import dmoney

TIERS = ("Good", "Better", "Best")
S_FACTORS = "jobwalk_tier_factors"
FACTORS = (Decimal("1"), Decimal("1.35"), Decimal("1.8"))

# name: (words that mean it, unit, (good, better, best) wording)
CATALOG = {
    "Windows": (("window", "windows"), "ea",
                ("vinyl, standard glass", "fiberglass, low-E glass",
                 "wood-clad, triple pane")),
    "Doors": (("door", "doors"), "ea",
              ("hollow-core", "solid-core", "premium solid wood")),
    "Entry door": (("entry door", "front door", "exterior door"), "ea",
                   ("steel", "fiberglass", "fiberglass with sidelites")),
    "Deck": (("deck", "decking"), "sf",
             ("pressure-treated", "composite", "premium composite with "
              "rail")),
    "Roof": (("roof", "shingles", "reroof", "re-roof"), "sf",
             ("3-tab shingles", "architectural shingles",
              "designer shingles or metal")),
    "Siding": (("siding",), "sf", ("vinyl", "fiber cement",
                                   "premium fiber cement, painted")),
    "Interior paint": (("paint", "repaint", "painting"), "sf",
                       ("one coat, standard paint", "two coats",
                        "two coats, premium paint and trim")),
    "Flooring": (("floor", "flooring", "carpet", "lvp", "vinyl plank",
                  "hardwood", "laminate"), "sf",
                 ("LVP", "engineered wood", "solid hardwood")),
    "Tile": (("tile", "backsplash", "shower surround"), "sf",
             ("ceramic", "porcelain", "natural stone")),
    "Drywall repair": (("drywall", "sheetrock", "patch"), "sf",
                       ("patch and match", "patch, texture and paint",
                        "replace and finish level 5")),
    "Water heater": (("water heater", "hot water heater"), "ea",
                     ("standard tank", "high-efficiency tank",
                      "tankless")),
    "Furnace / AC": (("furnace", "air conditioner", "ac unit", "a/c",
                      "hvac", "heat pump", "condenser"), "ea",
                     ("standard efficiency", "high efficiency",
                      "variable speed, smart thermostat")),
    "Toilet": (("toilet", "toilets"), "ea",
               ("standard", "comfort height", "premium dual flush")),
    "Faucet": (("faucet", "faucets"), "ea",
               ("standard", "mid-range", "premium")),
    "Vanity": (("vanity", "vanities"), "ea",
               ("stock vanity", "semi-custom", "custom with stone top")),
    "Cabinets": (("cabinet", "cabinets"), "lf",
                 ("stock", "semi-custom", "custom")),
    "Countertop": (("countertop", "countertops", "counter top"), "sf",
                   ("laminate", "quartz", "premium stone")),
    "Gutters": (("gutter", "gutters", "downspout"), "lf",
                ("5-inch aluminum", "6-inch seamless",
                 "6-inch seamless with guards")),
    "Fence": (("fence", "fencing"), "lf",
              ("wood", "vinyl", "aluminum or ornamental")),
    "Concrete flatwork": (("patio", "driveway", "sidewalk", "slab",
                           "concrete"), "sf",
                          ("broom finish", "colored", "stamped")),
    "Insulation": (("insulation", "insulate", "attic"), "sf",
                   ("batts", "blown-in", "spray foam")),
    "Light fixtures": (("light fixture", "light fixtures", "lights",
                        "fixture", "fixtures", "can lights"), "ea",
                       ("standard", "LED upgrade", "designer")),
    "Outlets / switches": (("outlet", "outlets", "receptacle", "switch",
                            "switches", "gfci"), "ea",
                           ("standard", "decorator", "smart")),
}

_NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
              "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
              "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
              "fourteen": 14, "fifteen": 15, "sixteen": 16,
              "seventeen": 17, "eighteen": 18, "nineteen": 19,
              "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
              "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
              "hundred": 100, "couple": 2, "few": 3, "dozen": 12,
              "pair": 2}
_NUM = r"(\d[\d,]*(?:\.\d+)?|" + "|".join(sorted(
    _NUM_WORDS, key=len, reverse=True)) + r")"
_UNITS = {"square feet": "sf", "square foot": "sf", "sq ft": "sf",
          "sqft": "sf", "sf": "sf", "squares": "sq", "square": "sq",
          "linear feet": "lf", "linear foot": "lf", "lineal feet": "lf",
          "lf": "lf", "feet": "lf", "foot": "lf", "ft": "lf",
          "square yards": "sy", "yards": "sy"}
_UNIT_RE = "|".join(sorted((re.escape(u) for u in _UNITS), key=len,
                           reverse=True))
_DIM = re.compile(_NUM + r"\s*(?:feet|foot|ft|')?\s*(?:by|x|×)\s*" + _NUM +
                  r"(?:\s*(?:feet|foot|ft|'))?", re.I)
_QTY_UNIT = re.compile(_NUM + r"\s*(?:" + _UNIT_RE + r")\b", re.I)


def _num(t):
    t = str(t).lower().replace(",", "")
    if t in _NUM_WORDS:
        return Decimal(_NUM_WORDS[t])
    try:
        return Decimal(t)
    except Exception:                                     # noqa: BLE001
        return None


def factors():
    try:
        from .. import settings
        v = settings.get(S_FACTORS)
        if isinstance(v, (list, tuple)) and len(v) == 3:
            f = tuple(dmoney.D(x) for x in v)
            if all(Decimal("0.1") <= x <= 20 for x in f):
                return f
    except Exception:                                     # noqa: BLE001
        pass
    return FACTORS


def save_factors(better, best):
    from .. import settings
    settings.set(S_FACTORS, ["1", str(better), str(best)])


def _clauses(text):
    t = " ".join(str(text or "").replace("\r", "\n").split("\n"))
    parts = re.split(r"[.;!?]+|\balso\b|\band then\b|\bnext\b|\bplus\b",
                     t, flags=re.I)
    return [" ".join(p.split()) for p in parts if p.strip()]


def _find(clause):
    """The catalog entry the clause names (the longest words first)."""
    low = " " + clause.lower() + " "
    best = None
    for name, (words, _unit, _tw) in CATALOG.items():
        for w in words:
            m = re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low)
            if m and (best is None or len(w) > best[1]):
                best = (name, len(w), m.start())
    return best


def _quantity(clause, unit, at):
    low = clause.lower()
    m = _DIM.search(low)
    if m and unit in ("sf", "sq"):
        a, b = _num(m.group(1)), _num(m.group(2))
        if a and b:
            q = a * b
            return (q / 100 if unit == "sq" else q), unit, \
                f"{m.group(1)} x {m.group(2)}"
    for m in _QTY_UNIT.finditer(low):
        q = _num(m.group(1))
        u = _UNITS.get(m.group(0)[len(m.group(1)):].strip().lower(), "")
        if q is None:
            continue
        if u == "sq" and unit == "sf":
            return q * 100, "sf", m.group(0)
        if u and (u == unit or unit in ("sf", "lf")):
            return q, u, m.group(0)
    # a count before the item: "three windows", "2 toilets"
    m = re.search(r"(?<![a-z0-9])" + _NUM + r"\s+(?:[a-z\-]+\s+){0,2}$",
                  low[:at])
    if m:
        q = _num(m.group(1))
        if q:
            return q, unit, m.group(0).strip()
    return None, unit, ""


def parse(text):
    """[{name, qty (Decimal or None), unit, said, tiers}] in memo order;
    the same item said twice is two items (two rooms)."""
    out = []
    for c in _clauses(text):
        hit = _find(c)
        if not hit:
            continue
        name, _n, at = hit
        words, unit, tw = CATALOG[name]
        q, u, said = _quantity(c, unit, max(0, at - 1))
        out.append({"name": name, "qty": q if q else Decimal(1),
                    "qty_said": bool(q), "unit": u or unit, "said": c,
                    "tiers": list(tw), "good": None, "better": None,
                    "best": None, "price_from": ""})
    return out


def _book_tasks(book, name):
    words = [w for w in CATALOG[name][0] if len(w) > 2]
    hits = []
    for t in (book or {}).get("tasks") or []:
        tn = str(t.get("name") or "").lower()
        if any(re.search(r"(?<![a-z])" + re.escape(w), tn) for w in words):
            hits.append(t)
    return hits


def price(items, book=None):
    """Fill each item's Good / Better / Best unit prices from the service
    price book (when one is given and names it); unpriced items keep None
    for the person to type. Better and Best follow Good by the factors
    unless the book has its own."""
    from ..service import pricebook
    f = factors()
    for it in items:
        if it.get("good") is None and book is not None:
            tasks = _book_tasks(book, it["name"])
            by_tier = {t.get("tier"): t for t in tasks}
            if any(k in by_tier for k in TIERS):
                for k in TIERS:
                    if k in by_tier:
                        it[k.lower()] = pricebook.price_of(by_tier[k])
                it["price_from"] = "Price book (tiers)"
            elif tasks:
                it["good"] = pricebook.price_of(tasks[0])
                it["price_from"] = f"Price book: {tasks[0]['name']}"
        if it.get("good") is not None:
            g = dmoney.D(it["good"])
            if it.get("better") is None:
                it["better"] = dmoney.cents(g * f[1]) if g else None
            if it.get("best") is None:
                it["best"] = dmoney.cents(g * f[2]) if g else None
    return items


def set_good(it, value):
    """A person typed the Good unit price: Better and Best follow."""
    f = factors()
    g = dmoney.cents(dmoney.D(value or 0))
    it["good"] = g
    it["better"] = dmoney.cents(g * f[1])
    it["best"] = dmoney.cents(g * f[2])
    it["price_from"] = it.get("price_from") or "Typed"
    return it


def line_total(it, tier):
    p = it.get(tier.lower())
    if p is None:
        return Decimal("0.00")
    return dmoney.cents(dmoney.D(it["qty"]) * dmoney.D(p))


def totals(items):
    return {t: sum((line_total(i, t) for i in items), Decimal("0.00"))
            for t in TIERS}


def unpriced(items):
    return [i for i in items if i.get("good") is None]


def _qty_text(q):
    s = f"{dmoney.D(q):,f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def describe(it, tier):
    w = it["tiers"][TIERS.index(tier)]
    return f"{it['name']} - {w} ({_qty_text(it['qty'])} {it['unit']})"


def make_quote(items, customer, site, title="Job walk options", notes="",
               store=None, path=None):
    """A service Good / Better / Best quote (service desk > Quotes) from
    the memo; returns its id. Raises gbb.QuoteRecordError."""
    from ..service import gbb
    store = gbb.load(path) if store is None else store
    choices = {}
    for t in TIERS:
        lines = []
        for it in items:
            if it.get(t.lower()) is None:
                continue
            lines.append({"task_id": "", "code": "",
                          "name": describe(it, t),
                          "price": dmoney.text(line_total(it, t)),
                          "cost": "0.00", "hours": "0.00",
                          "labor_cost": "0.00", "parts": []})
        if lines:
            choices[t] = lines
    qid = gbb.create_from_lines(store, customer, site, choices,
                                title=title, notes=notes)
    gbb.save(store, path)
    return qid


def add_to_estimate(doc, items, tier="Better"):
    """The chosen tier into this job's estimate as lines, each marked as
    from the job walk and assumed (the assumptions list says so)."""
    from .. import estimate_lines as EL
    from . import linesource as LS
    lines, keep = [], []
    for it in items:
        p = it.get(tier.lower())
        if p is None:
            continue
        lines.append(EL.new_line(desc=describe(it, tier), qty=it["qty"],
                                 unit=it["unit"], sub=p,
                                 source=f"Job walk memo ({tier})",
                                 note=it["said"][:500]))
        keep.append(it)
    ids = EL.add(doc, lines) if lines else []
    for it, lid in zip(keep, ids):
        LS.set_fields(doc, LS.line_key(lid), basis="typed",
                      status="assumed",
                      assumption=(f"{describe(it, tier)}: from the job walk "
                                  f"(\"{it['said'][:120]}\"), not measured."))
    return ids


def voice_texts(doc):
    """The transcribed voice notes already in this job (Daily Reports)."""
    out = []
    try:
        from .. import fielddaily
        for d in fielddaily.days(doc):
            for v in d.get("voice") or []:
                if v.get("text"):
                    out.append(str(v["text"]))
    except Exception:                                     # noqa: BLE001
        pass
    return out
