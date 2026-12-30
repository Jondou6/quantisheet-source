"""Pricing, tax and setup checks for the Estimate Error Check (Dec 29,
gaps 23, 24, 25 and 34 from the second pass over the AI takeoff videos).

The mistakes that wipe out the profit on a whole bid and are cheap to catch:

  price_unit      a price per hundred (C) or per thousand (M) read as each
                  or per foot: a line whose text says "per C", "/M", CLF,
                  MLF, CWT... but whose unit is ea / lf; a line in such a
                  unit with a quantity that looks like each or feet; a
                  line per "M" following a run in feet (QuantiSheet reads
                  M as metres, so 1,000 ft becomes 304.8)
  wire_runs       wire priced at the run length, not run length x the
                  number of conductors (3#12 on 100 ft of conduit is
                  300 ft of wire)
  supplier_qty    a bid-day quote priced a quantity the takeoff no longer
                  has (the supplier priced 19 disconnects, the takeoff
                  has 18)
  tax_twice       sales tax in the markups and again as a line, two tax
                  lines, or tax added on a price that already includes it
  tax_on_labor    tax lines that come to far more of the material than any
                  sales tax, but a normal rate of every cost: tax charged
                  on labor and fee as well
  burden_twice    a labor burden / fringe / workers' comp line on top of
                  labor rates that are already burdened
  costbook_region the job's cost book priced for another region than the
                  job's own location, or lines from another cost book
  asm_laps        an assembly that counts bar laps twice (a lap part and a
                  lap allowance in the bar's own formula)
  asm_edge_form   a concrete assembly with no formwork (a slab with no
                  edge form)

Tax and burden rules differ by state, city and contract, so those findings
are questions for the estimator to check, never certain errors. Every
finding is a warning and carries "question": True. Nothing is changed.
"""
import logging
import re
from decimal import Decimal

from ..dmoney import c2 as _c2

log = logging.getLogger(__name__)

RULES = {
    "price_unit": "Price per hundred or thousand read as each?",
    "wire_runs": "Wire priced at run length, not per conductor?",
    "supplier_qty": "Quote priced a different quantity than the takeoff",
    "tax_twice": "Sales tax counted twice?",
    "tax_on_labor": "Sales tax charged on labor or fee?",
    "burden_twice": "Labor burden counted twice?",
    "costbook_region": "Cost book from another region or book",
    "asm_laps": "Assembly counts bar laps twice?",
    "asm_edge_form": "Concrete assembly with no edge form",
}
SEVERITY = {r: "warning" for r in RULES}
TAX_ASK = (" Tax rules differ by state, city and contract: check, don't "
           "assume it's wrong.")
HOW_TO = {
    "price_unit": "Suppliers often price per hundred (C, CLF, CWT) or per "
                  "thousand (M, MLF, MBF). Typed as a price per each or per "
                  "foot it is 100 or 1,000 times off. Make the unit match "
                  "the price, or divide the price. QuantiSheet reads the "
                  "unit M as metres, so per thousand use ea or lf and "
                  "divide the price by 1,000.",
    "wire_runs": "Wire is bought per conductor: a run of 100 ft with "
                 "3#12 is 300 ft of wire. A wire line linked to a run at "
                 "its length covers a third of it. Add a quantity formula "
                 "(qty * 3) or a multiplier for the conductors.",
    "supplier_qty": "A bid-day quote was priced on the quantity in its "
                    "scope list, and the takeoff now measures something "
                    "else (or the supplier used their own count). Level "
                    "the quote to the takeoff quantity, or ask the supplier "
                    "to requote.",
    "tax_twice": "Sales tax is in Create Proposal's markups and also typed "
                 "as an estimate line, there are two tax lines, or a price "
                 "that already includes tax gets tax again. Keep one. Tax "
                 "rules differ by place and contract, so this is a question "
                 "to check.",
    "tax_on_labor": "The tax lines come to far more of the material than any "
                    "sales tax, but a normal rate of all costs - as if tax "
                    "were charged on labor and fee too. In most places sales "
                    "tax is on material only; some states tax labor or "
                    "the whole contract. Check your state and the contract.",
    "burden_twice": "A labor burden, fringe, payroll tax or workers' comp "
                    "line is in the estimate, and the labor rates in "
                    "QuantiSheet (cost books, Labor Rates & Crews, civil "
                    "crews) are already burdened $/hr. Check it isn't "
                    "counted twice.",
    "costbook_region": "The job's cost book is priced for a different "
                       "region than the job's location (Job ZIP or the "
                       "region picked in Job Info), or a line came from "
                       "another cost book than the job's. Pick the right "
                       "region in Cost Books, or reprice the lines.",
    "asm_laps": "An assembly adds lap length twice: a separate Lap part and "
                "a lap allowance in the bar's own formula, or the same lap "
                "twice in one formula. Keep one.",
    "asm_edge_form": "A concrete assembly in use has concrete but no "
                     "formwork part (a slab with no edge form). Add the "
                     "form, or switch this rule off if it is earth-formed "
                     "or poured against something.",
}

# ---- words ------------------------------------------------------------------

_HUNDRED = {"c", "clf", "csf", "cwt", "per c", "/c", "c lf", "c ea",
            "per 100", "100", "hundred"}
_THOUSAND = {"mlf", "msf", "mbf", "mbm", "per m", "/m", "per 1000",
             "per 1,000", "1000", "1,000", "thousand", "m ea", "m lf"}
_PER_TEXT = re.compile(
    r"(?:\bper\s+|\$\s*[\d.,]*\s*/\s*)(c|m|cwt|clf|mlf|csf|msf|mbf|100|"
    r"1,?000|hundred|thousand)\b"
    r"|\b(clf|mlf|cwt|mbf|csf|msf)\b"
    r"|\d\s*/\s*(C|M)\b(?!\s*\d)", re.I)
_EACHLIKE = {"ea", "each", "pc", "pcs", "lf", "ft", "feet", "sf", "sq ft",
             "lb", "lbs", "l.f.", "s.f.", "'", "unit", "box"}
_WIRE = re.compile(r"\b(wire|wiring|thhn|thwn|xhhw|use-?2|conductors?|awg|"
                   r"kcmil|mcm)\b", re.I)
_NOT_WIRE = re.compile(r"\b(mc|nm|romex|ac|ser|seu|uf|cable|cord|fiber|"
                       r"cat\s?\d\w*|coax|ground rod|mesh|tie|rebar|"
                       r"fence|rope|lath|wireway|wire ?mold)\b", re.I)
_CONDUCTORS = (
    re.compile(r"\((\d{1,2})\)\s*#?\s?\d"),            # (3) #12
    re.compile(r"\b(\d{1,2})\s*(?:-|x|\*)?\s*#\s?\d"),  # 3#12, 3-#12
    re.compile(r"\b(\d{1,2})\s*(?:-\s*)?(?:conductors?|wires?|"
               r"cond\.?)\b", re.I),                    # 3 conductors
)
_TAX = re.compile(r"\b((sales|use|state|county|city|local)\s+tax(es)?|"
                  r"tax(es)?|vat|gst|hst|pst)\b", re.I)
_NOT_TAX = re.compile(r"\b(payroll|fica|tax[- ]?exempt|exempt|non-?taxable|"
                      r"taxable|tax credit|property tax|income tax|"
                      r"excl(\.|udes|uding)?\s+(sales\s+)?tax|no\s+tax|"
                      r"incl(\.|udes|uding)?\s+(sales\s+)?tax|tax\s+incl\w*|"
                      r"with\s+tax|w/\s*tax)\b", re.I)
_INCL_TAX = re.compile(r"\b(incl(\.|udes|uding)?|with|w/)\s*(sales\s+)?"
                       r"tax\b|\btax\s*incl\w*|\btax[- ]in\b|"
                       r"\btax[- ]paid\b", re.I)
_BURDEN = re.compile(r"\b(labou?r\s+burden|payroll\s+burden|burden|"
                     r"fringes?(\s+benefits?)?|workers'?\s*comp\w*|"
                     r"payroll\s+tax(es)?|fica|futa|suta)\b", re.I)
_LAP = re.compile(r"\blaps?\b|\bsplices?\b|lap_?len\w*|lap_?length", re.I)
_LAP_TOKEN = re.compile(r"[a-z_]*lap[a-z_]*", re.I)
_BAR = re.compile(r"\b(rebar|bars?|dowels?|starters?|reinforc\w*|stirrups?|"
                  r"ties?|hoops?)\b|#\s?\d{1,2}\b", re.I)
_CONCRETE = re.compile(r"\b(concrete|ready.?mix|redi.?mix|pour)\b", re.I)
_CONCRETE_UNITS = {"cy", "yd3", "cu yd", "cuyd", "m3", "cu m", "cum",
                   "cubic yard", "cubic yards"}
_FORM = re.compile(r"\b(forms?|formwork|forming|bulkheads?|screeds?|"
                   r"edge\s*forms?|side\s*forms?)\b", re.I)
_EDGE = re.compile(r"\b(edge|perimeter|bulkheads?|side\s*forms?|screeds?|"
                   r"curb\s*forms?|slab\s*forms?)\b", re.I)
_SLAB = re.compile(r"\b(slab|sog|s\.o\.g\.|paving|pavement|sidewalk|walk|"
                   r"driveway|pad|apron|mat)\b", re.I)
_NO_FORM_NEEDED = re.compile(
    r"\b(earth[- ]?formed|neat|trench[- ]?poured|against\s+earth|"
    r"pier|caisson|drilled|topping|fill|grout|on\s+(metal\s+)?deck|"
    r"slip[- ]?form\w*|shotcrete|gunite|lean|flowable|cdf|mud\s*mat)\b",
    re.I)


def _f(rule, item, message, **extra):
    return dict({"severity": SEVERITY[rule], "rule": rule,
                 "item": str(item), "message": message, "question": True},
                **extra)


def _norm(u):
    return " ".join(str(u or "").lower().replace(".", "").split())


def _g(x):
    return f"{_c2(x):,.2f}".rstrip("0").rstrip(".")


def _money(x):
    return f"${_c2(x):,.2f}"


def _text(*parts):
    return " ".join(str(p or "") for p in parts)


def per_word(unit):
    """100 / 1000 for a unit that means per hundred / per thousand (M is
    read as metres by QuantiSheet, so it isn't one), else None."""
    u = _norm(unit)
    if u in _HUNDRED:
        return 100
    if u in _THOUSAND:
        return 1000
    return None


def conductors(text):
    """The number of conductors written in a wire description (3#12,
    (4) #10, 3 conductors), or None."""
    for rx in _CONDUCTORS:
        m = rx.search(str(text or ""))
        if m:
            n = int(m.group(1))
            if 2 <= n <= 20:
                return n
    return None


def is_wire(text):
    t = str(text or "")
    return bool(_WIRE.search(t)) and not _NOT_WIRE.search(t)


def is_tax(text):
    t = str(text or "")
    return bool(_TAX.search(t)) and not _NOT_TAX.search(t)


# ---- reading the job (each part may be missing) -------------------------

def _lines(doc):
    from .. import estimate_lines as EL
    try:
        return EL.priced(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("estimate lines unreadable", exc_info=True)
        return []


def _groups(doc):
    from .. import estimate
    try:
        return estimate.lines(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("takeoff groups unreadable", exc_info=True)
        return []


def _name(r):
    return r.get("desc") or r.get("code") or "(line)"


# ---- gap 23: price units ------------------------------------------------

def _is_length(unit):
    from .. import units
    try:
        _f2, dims = units.parse_unit(unit)
    except Exception:                                     # noqa: BLE001
        return False
    return dims == (("L", 1),)


def _imperial_length(unit):
    return _norm(unit) in ("ft", "lf", "feet", "foot", "'", "lin ft",
                           "linear feet", "in", "inch", "yd")


def price_unit(rows, groups):
    out = []
    for r in rows:
        if not r["unit_cost"]:
            continue
        name, unit = _name(r), r["unit_label"]
        words = _text(r.get("desc"), r.get("note"), r.get("source"))
        per = per_word(unit)
        link = r.get("link") or {}
        if _norm(unit) == "m" and link and not link.get("formula") and \
                _imperial_length(link.get("unit")):
            out.append(_f(
                "price_unit", name,
                f"Priced per M and following {link.get('name')!r}, measured "
                f"in {link.get('unit')}: QuantiSheet reads M as metres, so "
                f"{_g(r['quantity'])} M is charged. If the price is per "
                "thousand feet, use unit lf and divide the price by 1,000"))
            continue
        if per:
            q = float(r["quantity"] or 0)
            if q >= per:
                out.append(_f(
                    "price_unit", name,
                    f"Priced per {unit} (per {per:,}) with a quantity of "
                    f"{_g(q)} - that looks like each or feet, not "
                    f"{'hundreds' if per == 100 else 'thousands'}. "
                    f"{_g(q)} each is {_g(q / per)} {unit}; at "
                    f"{_money(r['unit_cost'])} per {unit} the line is "
                    f"{_money(r['total'])}, likely {per:,}x too high"))
            continue
        m = _PER_TEXT.search(words)
        if m and _norm(unit) in _EACHLIKE | {""}:
            said = next(g for g in m.groups() if g)
            out.append(_f(
                "price_unit", name,
                f"Says {m.group(0).strip()!r} but is priced "
                f"{_money(r['unit_cost'])} per {unit or 'unit'}: if that is "
                f"a price per {'thousand' if said.lower() in ('m', 'mlf', 'msf', 'mbf', '1000', '1,000', 'thousand') else 'hundred'}, "
                "the line is 100 or 1,000 times too high - divide the price "
                "or change the unit"))
    for g in groups:
        if not g.get("unit_cost"):
            continue
        m = _PER_TEXT.search(_text(g["name"], g.get("price_source")))
        if m:
            out.append(_f(
                "price_unit", g["name"],
                f"Says {m.group(0).strip()!r} but is priced "
                f"{_money(g['unit_cost'])} per {g['unit']} from the takeoff "
                "- check the price is per each / foot, not per hundred or "
                "thousand"))
    return out


def _link_factor(link):
    """How many times the run length a linked line's quantity is (its
    formula at qty = 1), or None when the formula can't say."""
    if not link.get("formula"):
        return 1.0
    from .. import assemblies
    try:
        return float(assemblies.evaluate(link["formula"],
                                         {"qty": 1.0, "count": 0.0}))
    except Exception:                                     # noqa: BLE001
        return None


def wire_runs(rows, groups):
    out = []
    for r in rows:
        link = r.get("link") or {}
        text = _text(r.get("desc"), r.get("note"))
        if not link or not is_wire(text) or not _is_length(link.get("unit")):
            continue
        k = _link_factor(link)
        if k is None:
            continue
        n = conductors(text)
        name = _name(r)
        if n and k < n * 0.95:
            out.append(_f(
                "wire_runs", name,
                f"Says {n} conductors but follows {link.get('name')!r} at "
                f"{_g(k)}x its run length: {_g(r['quantity'])} "
                f"{r['unit_label']} priced, about {_g(float(r['quantity']) * n / max(k, 1e-9))} "
                f"needed (the wire is about 1/{n} of it). Add a quantity "
                f"formula qty * {n}"))
        elif not n and k < 1.05:
            out.append(_f(
                "wire_runs", name,
                f"Wire priced at the run length of {link.get('name')!r} "
                f"({_g(r['quantity'])} {r['unit_label']}). If the run "
                "carries more than one conductor (a circuit has 2 to 4), "
                "multiply by them: quantity formula qty * 3"))
    for g in groups:
        if not g.get("unit_cost") or not is_wire(g["name"]) or \
                not _is_length(g["unit"]):
            continue
        n = conductors(g["name"])
        k = float(g.get("multiplier") or 1)
        if n and k < n * 0.95:
            out.append(_f(
                "wire_runs", g["name"],
                f"Says {n} conductors but the run is priced at {_g(k)}x "
                f"its length: set the group's multiplier to {n} in the "
                "Estimate panel"))
    return out


def supplier_qty(doc, groups):
    from . import bidday
    try:
        sheets = bidday._all(doc)
    except Exception:                                     # noqa: BLE001
        return []
    by = {(g["name"], g["type"], g["unit"]): g for g in groups}
    by_name = {}
    for g in groups:
        by_name.setdefault((g["name"].strip().lower(), _norm(g["unit"])),
                           []).append(g)
    out = []
    for sh in sheets:
        quoted = [b.get("name", "") for b in sh.get("bidders") or []
                  if (b.get("prices") or {})]
        for s in sh.get("scope") or []:
            try:
                q = Decimal(str(s.get("qty") or "").replace(",", "").strip())
            except Exception:                             # noqa: BLE001
                continue
            ref = s.get("group") or {}
            g = by.get((ref.get("name"), ref.get("type"), ref.get("unit"))) \
                if ref else None
            if g is None and not ref:
                cands = by_name.get((str(s.get("desc", "")).strip().lower(),
                                     _norm(s.get("unit"))), [])
                g = cands[0] if len(cands) == 1 else None
            if g is None:
                continue
            have = Decimal(str(round(float(g.get("quantity") or 0), 4)))
            if abs(have - q) <= max(Decimal("0.01"), abs(have) / 200):
                continue
            who = ", ".join(quoted[:3]) or "The quote"
            out.append(_f(
                "supplier_qty", s.get("desc") or g["name"],
                f"Bid-day package {sh.get('package', '')!r}: {who} priced "
                f"{_g(q)} {s.get('unit', '')}; the takeoff now has "
                f"{_g(have)} {g['unit']}. Level the quote to the takeoff "
                "quantity or ask for a requote",
                package=sh.get("package", ""), quoted=_c2(q),
                takeoff=_c2(have)))
    return out


# ---- gap 24: tax and burden ---------------------------------------------

def _rates(doc):
    from .. import estimate_layouts
    try:
        return estimate_layouts.job_markups(doc) or {}
    except Exception:                                     # noqa: BLE001
        return {}


def _tax_rate(doc):
    from .. import estimate_layouts
    try:
        return estimate_layouts._rate(_rates(doc).get("tax"))
    except Exception:                                     # noqa: BLE001
        return Decimal(0)


def _types(doc):
    """(direct cost, {cost type: Decimal}) of the whole estimate, before
    markups."""
    from .. import estimate_layouts
    try:
        b = estimate_layouts.base(doc, rates={}, location=False)
        return b["direct"], b["types"]
    except Exception:                                     # noqa: BLE001
        log.warning("estimate totals unreadable", exc_info=True)
        return None, {}


def tax_checks(doc, rows, groups):
    from .. import estimate_lines as EL
    out = []
    tax_rows = [r for r in rows if r["total"] and
                is_tax(_text(r.get("desc"), r.get("code")))]
    tax_groups = [g for g in groups if g.get("total") and is_tax(g["name"])]
    rate = _tax_rate(doc)
    names = [_name(r) for r in tax_rows] + [g["name"] for g in tax_groups]
    lines_total = sum((r["total"] for r in tax_rows), Decimal(0)) + sum(
        (Decimal(str(g["total"])) for g in tax_groups), Decimal(0))
    if rate and names:
        out.append(_f(
            "tax_twice", names[0],
            f"Sales tax is in Create Proposal's markups ({rate.normalize():f}"
            f"% on material) and also typed as "
            f"{'a line' if len(names) == 1 else f'{len(names)} lines'} "
            f"({', '.join(repr(n) for n in names[:3])}, "
            f"{_money(lines_total)}). Keep one." + TAX_ASK))
    elif len(names) > 1:
        out.append(_f(
            "tax_twice", names[0],
            f"{len(names)} tax lines ({', '.join(repr(n) for n in names[:4])}"
            f", {_money(lines_total)}): check they are different taxes "
            "(state and local), not the same tax twice." + TAX_ASK))
    if rate or names:
        for r in rows:
            if r in tax_rows or not r["total"]:
                continue
            words = _text(r.get("desc"), r.get("note"), r.get("source"))
            if _INCL_TAX.search(words) and r["ext"]["mat"]:
                out.append(_f(
                    "tax_twice", _name(r),
                    "The price says it includes tax, and the estimate adds "
                    "sales tax on material too - this line's material "
                    f"({_money(r['ext']['mat'])}) is taxed twice. Take tax "
                    "out of the price or mark the line exempt." + TAX_ASK))
    if lines_total > 0:
        direct, types = _types(doc)
        if direct is not None:
            own = EL.by_type(tax_rows) if tax_rows else {}
            mat = types.get("Material", Decimal(0)) - own.get(
                "Material", Decimal(0))
            lab = types.get("Labor", Decimal(0)) - own.get("Labor",
                                                           Decimal(0))
            rest = direct - lines_total
            on_all = lines_total / rest if rest > 0 else Decimal(0)
            on_mat = lines_total / mat if mat > 0 else None
            if lab > 0 and Decimal("0.01") <= on_all <= Decimal("0.13") and \
                    (on_mat is None or on_mat > Decimal("0.13")):
                out.append(_f(
                    "tax_on_labor", names[0],
                    f"The tax lines come to {_money(lines_total)}: "
                    + (f"{on_mat * 100:.1f}% of the material "
                       f"({_money(mat)})" if on_mat is not None else
                       "with no material in the estimate")
                    + f", but {on_all * 100:.1f}% of all costs "
                    f"({_money(rest)}, labor {_money(lab)} included) - it "
                    "looks charged on labor and fee as well. In most places "
                    "sales tax is on material only." + TAX_ASK))
    return out


def burden_twice(rows, groups):
    out = []
    labor_rows = [r for r in rows if r["ext"]["lab"] and
                  not _BURDEN.search(_text(r.get("desc")))]
    if not labor_rows:
        return out
    for r in rows:
        if not r["total"] or not _BURDEN.search(_text(r.get("desc"),
                                                      r.get("code"))):
            continue
        lab = sum((x["ext"]["lab"] for x in labor_rows), Decimal(0))
        pct = (r["total"] / lab * 100) if lab else None
        out.append(_f(
            "burden_twice", _name(r),
            f"Adds {_money(r['total'])} of labor burden"
            + (f" ({pct:.0f}% of the {_money(lab)} labor)" if pct else "")
            + " on top of labor priced at QuantiSheet's labor rates, which "
            "are already burdened $/hr (cost books, Labor Rates & Crews). "
            "Check it isn't counted twice." + TAX_ASK.replace(
                "Tax rules", "Burden and tax rules")))
    for g in groups:
        if g.get("total") and _BURDEN.search(g["name"]):
            out.append(_f(
                "burden_twice", g["name"],
                "A labor burden takeoff group is priced, and the labor "
                "rates are already burdened $/hr - check it isn't counted "
                "twice."))
    return out


# ---- gap 25: cost book region -------------------------------------------

def costbook_region(doc, rows):
    from .. import assemblies, costbook, jobinfo
    out = []
    try:
        job = assemblies.read_job(doc)
        book, breg, _as_of = assemblies.job_costbook(job)
    except Exception:                                     # noqa: BLE001
        log.warning("job cost book unreadable", exc_info=True)
        return out
    if book is None:
        return out
    try:
        where, how = jobinfo.region_source(doc)
    except Exception:                                     # noqa: BLE001
        where, how = None, ""
    used = book.resolve_region(breg) if breg else book.region
    used = used or breg or book.region
    if where and how in ("picked", "zip"):
        want = book.resolve_region(where)
        said = "the region picked in Job Info" if how == "picked" else \
            "the Job ZIP"
        name = getattr(book, "name", "") or "the cost book"
        if want and want.lower() != str(used).lower():
            out.append(_f(
                "costbook_region", name,
                f"The job is in {where} ({said}) but {name} is priced for "
                f"{used}. Pick {want} in Cost Books so prices and labor "
                "rates are the job's own"))
        elif not want and str(used).lower() != "national":
            out.append(_f(
                "costbook_region", name,
                f"The job is in {where} ({said}) but {name} has no prices "
                f"for it and is priced for {used}. Use the national prices "
                "with a location factor, or a book for the job's region"))
    if (job.get("costbook") or {}):
        try:
            books = {b.lower() for b in costbook.list_books()}
        except Exception:                                 # noqa: BLE001
            books = set()
        mine = (getattr(book, "name", "") or "").lower()
        other = {}
        for r in rows:
            src = str(r.get("source") or "").strip()
            if src and src.lower() in books and src.lower() != mine:
                other.setdefault(src, []).append(_name(r))
        for src, names in sorted(other.items()):
            out.append(_f(
                "costbook_region", names[0],
                f"{len(names)} line(s) priced from cost book {src!r} "
                f"({', '.join(repr(n) for n in names[:3])}); the job uses "
                f"{book.name!r}. Check they were meant to come from "
                "another book"))
    return out


# ---- gap 34: assembly setup ---------------------------------------------

def _in_use(doc, groups):
    """[(group name, assembly)] for every takeoff group an assembly
    prices."""
    from .. import assemblies
    try:
        job, lib = assemblies.read_job(doc), assemblies.library()
    except Exception:                                     # noqa: BLE001
        return []
    out, seen = [], set()
    for g in groups:
        try:
            a = assemblies.find(doc, g["name"], job, lib)
        except Exception:                                 # noqa: BLE001
            a = None
        if not isinstance(a, dict) or g["name"] in seen:
            continue
        seen.add(g["name"])
        out.append((g["name"], a))
    return out


def assembly_setup(doc, groups):
    out = []
    for gname, a in _in_use(doc, groups):
        parts = [p for p in a.get("parts") or [] if isinstance(p, dict)]
        aname = a.get("name") or gname
        label = gname if gname == aname else f"{gname} ({aname})"
        out += _laps(label, a, parts)
        out += _edge_form(label, a, parts)
    return out


def _laps(label, a, parts):
    lap_parts = [p for p in parts if _LAP.search(str(p.get("name") or ""))]
    lap_props = {k for k in (a.get("props") or {}) if "lap" in str(k).lower()}
    out = []
    for p in parts:
        if p in lap_parts or not _BAR.search(str(p.get("name") or "")):
            continue
        formula = str(p.get("qty") or "")
        toks = [t for t in _LAP_TOKEN.findall(formula)]
        if lap_parts and toks:
            out.append(_f(
                "asm_laps", label,
                f"Part {p.get('name')!r} adds laps in its own formula "
                f"({formula}) and the assembly also has "
                f"{', '.join(repr(x.get('name')) for x in lap_parts[:2])}: "
                "the laps are counted twice. Keep one"))
        elif len(toks) >= 2 and len({t.lower() for t in toks}) == 1 and \
                (toks[0] in lap_props or lap_props):
            out.append(_f(
                "asm_laps", label,
                f"Part {p.get('name')!r} uses {toks[0]} twice in its "
                f"formula ({formula}) - check the lap isn't added twice"))
    if len(lap_parts) > 1:
        names = [str(x.get("name")) for x in lap_parts]
        if len({_norm(n) for n in names}) < len(names) or not any(
                _BAR.search(n) for n in names):
            out.append(_f(
                "asm_laps", label,
                f"{len(lap_parts)} lap parts ({', '.join(map(repr, names[:3]))})"
                " - check they are for different bars, not the same laps "
                "twice"))
    return out


def _edge_form(label, a, parts):
    has_concrete = any(
        _CONCRETE.search(str(p.get("name") or "")) and
        _norm(p.get("unit")) in _CONCRETE_UNITS for p in parts)
    if not has_concrete:
        return []
    about = _text(a.get("name"), a.get("notes"), a.get("desc"),
                  " ".join(str(k) for k in (a.get("props") or {})))
    if _NO_FORM_NEEDED.search(about):
        return []
    forms = [p for p in parts if _FORM.search(str(p.get("name") or ""))]
    slab = bool(_SLAB.search(str(a.get("name") or "")))
    if slab and not any(_EDGE.search(str(p.get("name") or ""))
                        for p in parts):
        return [_f("asm_edge_form", label,
                   "A slab assembly with concrete but no edge form "
                   "(nothing named edge, perimeter, bulkhead or screed). "
                   "Add an Edge Form part (Perimeter, lf), or switch this "
                   "rule off if the slab is poured against something")]
    if not slab and not forms:
        return [_f("asm_edge_form", label,
                   "A concrete assembly with no formwork part. Add the "
                   "forms (2 sides of a footing, both faces of a wall), or "
                   "switch this rule off if it is earth-formed")]
    return []


# ---- all of it ------------------------------------------------------------

def run(doc, off=()):
    if doc is None:
        return []
    off = set(off or ())
    rows, groups = _lines(doc), _groups(doc)
    out = []
    steps = (("price_unit", lambda: price_unit(rows, groups)),
             ("wire_runs", lambda: wire_runs(rows, groups)),
             ("supplier_qty", lambda: supplier_qty(doc, groups)),
             (("tax_twice", "tax_on_labor"),
              lambda: tax_checks(doc, rows, groups)),
             ("burden_twice", lambda: burden_twice(rows, groups)),
             ("costbook_region", lambda: costbook_region(doc, rows)),
             (("asm_laps", "asm_edge_form"),
              lambda: assembly_setup(doc, groups)))
    for rules, fn in steps:
        rules = (rules,) if isinstance(rules, str) else rules
        if set(rules) <= off:
            continue
        try:
            out += fn()
        except Exception:                                 # noqa: BLE001
            log.warning("%s not checked", "/".join(rules), exc_info=True)
    return out
