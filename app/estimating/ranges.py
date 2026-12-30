"""Low, expected and high totals (gap 19, Dec 29).

One total says nothing about how sure it is. Each line gets a range from
how sure its number is (linesource.py): a measured, confirmed line moves a
little, an assumed one more, an allowance more again. The expected total
is the estimate as it stands; low and high add up each line's own range.

    spread(row, pct=None) -> (low %, high %)   the line's own if set
    totals(doc, rows=None, pct=None) -> {"low", "expected", "high",
        "rows": [{key, desc, total, low, high, low_pct, high_pct}],
        "open": n unpriced lines (not in any total)}

The percentages by status and source are a setting ("estimate_ranges")
any estimator can change; a line can carry its own (Line Sources window).
Money is Decimal cents; nothing here changes the estimate.
"""
from decimal import Decimal

from .. import dmoney
from . import linesource as LS

S_KEY = "estimate_ranges"
# (low %, high %) - by source first for allowances and quotes, then by
# status. A quote holds its price; an allowance is a guess by nature.
DEFAULTS = {
    "confirmed": (3.0, 5.0),
    "assumed": (10.0, 15.0),
    "open": (15.0, 25.0),
    "quote": (0.0, 3.0),
    "allowance": (10.0, 30.0),
}
LABELS = {"confirmed": "Confirmed (measured or priced)",
          "assumed": "Assumed", "open": "Open",
          "quote": "From a quote", "allowance": "Allowance"}
Z = Decimal("0.00")


def defaults():
    """The percentages in use: the setting over the built-in ones."""
    out = dict(DEFAULTS)
    try:
        from .. import settings
        saved = settings.get(S_KEY) or {}
    except Exception:                                     # noqa: BLE001
        saved = {}
    if isinstance(saved, dict):
        for k, v in saved.items():
            if k in out and isinstance(v, (list, tuple)) and len(v) == 2:
                try:
                    lo, hi = float(v[0]), float(v[1])
                except (TypeError, ValueError):
                    continue
                if 0 <= lo <= 100 and 0 <= hi <= 500:
                    out[k] = (lo, hi)
    return out


def save_defaults(pct):
    from .. import settings
    clean = {}
    for k, v in (pct or {}).items():
        if k in DEFAULTS:
            clean[k] = [max(0.0, min(100.0, float(v[0]))),
                        max(0.0, min(500.0, float(v[1])))]
    settings.set(S_KEY, clean)
    return clean


def spread(row, pct=None):
    """(low %, high %) for one linesource row."""
    pct = pct or defaults()
    if row.get("basis") == "allowance":
        lo, hi = pct["allowance"]
    elif row.get("basis") == "quote" and row.get("status") != "open":
        lo, hi = pct["quote"]
    else:
        lo, hi = pct[row.get("status") or "assumed"]
    if row.get("low_pct") is not None:
        lo = float(row["low_pct"])
    if row.get("high_pct") is not None:
        hi = float(row["high_pct"])
    return lo, hi


def _pct(v):
    return dmoney.D(round(float(v), 4)) / 100


def totals(doc, rows=None, pct=None):
    rows = LS.rows(doc) if rows is None else rows
    pct = pct or defaults()
    out_rows = []
    low = exp = high = Z
    open_n = 0
    for r in rows:
        if not r["total"]:
            open_n += 1
            continue
        lo, hi = spread(r, pct)
        t = r["total"]
        a = dmoney.cents(t * (1 - _pct(lo)))
        b = dmoney.cents(t * (1 + _pct(hi)))
        low += a
        exp += t
        high += b
        out_rows.append({"key": r["key"], "desc": r["desc"], "total": t,
                         "low": a, "high": b, "low_pct": lo,
                         "high_pct": hi, "status": r["status"],
                         "basis": r["basis"]})
    return {"low": low, "expected": exp, "high": high, "rows": out_rows,
            "open": open_n}


def text(t):
    """'Low $91,200.00 · Expected $100,000.00 · High $112,400.00'"""
    s = (f"Low {dmoney.fmt(t['low'])} · Expected {dmoney.fmt(t['expected'])}"
         f" · High {dmoney.fmt(t['high'])}")
    if t["open"]:
        s += (f" ({t['open']} unpriced line{'s' if t['open'] != 1 else ''}"
              " not in any total)")
    return s
