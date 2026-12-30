"""A possible cost on each open question (gap 8 extras, Dec 30 2026).

A question about a space, or a disagreement between the two passes, is
worth more attention when a lot of money rides on it ("33 questions, 28
with a possible cost"). This puts a dollar figure on each one where the
job's estimate already prices the item: the quantity in question times
the item's rate in the estimate (its assembly's total / quantity).

    rates(doc) -> {assembly name: (rate per unit, unit)}
    rate_for(doc, rates, group) -> (rate, unit) or None
    price_questions(doc, qs, rates=None) -> n priced   (q["cost"])
    price_differ(doc, differ, rates=None) -> n priced  (d["cost"])
    cost_text(cost) -> "possible cost $1,234" ("" for none)

An item the estimate doesn't price yet gets no figure: nothing is made
up. Nothing here imports Qt.
"""
import logging

log = logging.getLogger(__name__)


def rates(doc):
    """Each priced assembly's rate per unit in the job's estimate."""
    from . import assemblies
    try:
        rows, _tot, _err = assemblies.rollup(doc, added=False)
    except Exception:                                    # noqa: BLE001
        log.info("no estimate rates", exc_info=True)
        return {}
    out = {}
    for r in rows:
        try:
            q, t = float(r.get("quantity") or 0), float(r.get("total") or 0)
        except (TypeError, ValueError):
            continue
        if q > 0 and t > 0:
            out[r["name"]] = (t / q, r.get("unit") or "")
    return out


def rate_for(doc, rts, group):
    """(rate, unit) of the item `group` goes to, or None."""
    if not group or not rts:
        return None
    if group in rts:
        return rts[group]
    from . import assemblies
    try:
        a = assemblies.find(doc, group)
    except Exception:                                    # noqa: BLE001
        return None
    return rts.get(a["name"]) if a else None


def _num(v):
    try:
        return abs(float(v))
    except (TypeError, ValueError):
        return None


def price_questions(doc, qs, rts=None):
    """Put q["cost"] on each question whose item the estimate prices."""
    rts = rates(doc) if rts is None else rts
    n = 0
    for q in qs or ():
        r = rate_for(doc, rts, q.get("group"))
        v = _num(q.get("value"))
        if r and v:
            q["cost"] = r[0] * v
            n += 1
    return n


def price_differ(doc, differ, rts=None):
    """Put d["cost"] (the difference between the two passes, priced) on
    each disagreement whose item the estimate prices."""
    rts = rates(doc) if rts is None else rts
    n = 0
    for d in differ or ():
        r = rate_for(doc, rts, d.get("item"))
        a, b = _num(d.get("a")), _num(d.get("b"))
        if r and a is not None and b is not None and a != b:
            d["cost"] = r[0] * abs(a - b)
            n += 1
    return n


def cost_text(cost):
    if not cost:
        return ""
    return f"possible cost ${cost:,.0f}"
