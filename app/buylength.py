"""Buy lengths (gap 26, Dec 29): steel, pipe, conduit and rebar are bought
in stock lengths (20 ft sticks of EMT, 21 ft of pipe, 40 ft of angle) and
mesh in whole sheets. This works out what to order from the takeoff itself:

* Stock lengths - every measured run of the item is a cut. Runs longer
  than a stick are split at whole sticks (with a lap or coupling
  allowance at each joint), then the cuts are nested onto sticks, longest
  first, each into the stick it fits tightest (best-fit decreasing), with
  a saw kerf per cut. Several stock lengths ("20, 40") are each tried and
  the one that buys the least length is used. The result is the sticks to
  order, the cut plan stick by stick, the leftover, and which offcuts are
  long enough to keep (the "usable drop").
* Mesh sheets - welded wire mesh in whole sheets: each sheet covers its
  width and length less the lap on one side and one end, so the area is
  divided by (W - lap) x (L - lap), plus waste, rounded up.

The rules are kept with Buy Quantities' (buyqty.py, quantisheet_buy.json,
by item name) with "mode" "stock" or "mesh"; a mesh rule also keeps "per"
(the covered area of one sheet), so an older QuantiSheet still shows its
sheets. No Qt here.
"""
import math
from .dmoney import c2 as _c2

EPS = 1e-6
MAX_PIECES = 20000              # a takeoff bigger than this is not nested


class LengthError(ValueError):
    pass


def _num(v, what, lo=0.0, hi=1e7, allow_zero=True):
    try:
        x = float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        raise LengthError(f"{what}: type a number") from None
    if not math.isfinite(x) or x < lo or x > hi or (not allow_zero and
                                                     x <= 0):
        raise LengthError(f"{what} must be more than {lo:g}"
                          if not allow_zero else
                          f"{what} must be {lo:g} to {hi:g}")
    return x


def stocks_of(text):
    """'20, 40' -> [20.0, 40.0] (sorted, no repeats)."""
    if isinstance(text, (list, tuple)):
        parts = list(text)
    else:
        parts = [p for p in str(text or "").replace(";", ",")
                 .replace("/", ",").split(",") if p.strip()]
    out = sorted({_num(p, "Stock length", allow_zero=False) for p in parts})
    if not out:
        raise LengthError("Type the stock length (20 for 20 ft sticks)")
    if len(out) > 6:
        raise LengthError("At most 6 stock lengths")
    return out


def stock_rule(stock, lap=0, kerf=0, min_drop=0, unit="sticks", waste=0):
    """A checked stock-length rule (raises LengthError)."""
    st = stocks_of(stock)
    lap = _num(lap, "Lap at joints")
    kerf = _num(kerf, "Kerf")
    if lap >= st[0]:
        raise LengthError("The lap must be shorter than the stock length")
    if kerf >= st[0]:
        raise LengthError("The kerf must be shorter than the stock length")
    waste = _num(waste, "Waste %", hi=500)
    return {"mode": "stock", "stock": st, "lap": lap, "kerf": kerf,
            "min_drop": _num(min_drop, "Keep offcuts from"),
            "unit": str(unit or "sticks").strip()[:20] or "sticks",
            "waste": waste}


def mesh_rule(width, length, lap=0, unit="sheets", waste=0):
    """A checked mesh-sheet rule; 'per' is the area one sheet covers."""
    w = _num(width, "Sheet width", allow_zero=False)
    ln = _num(length, "Sheet length", allow_zero=False)
    lap = _num(lap, "Lap")
    if lap >= min(w, ln):
        raise LengthError("The lap must be less than the sheet's width")
    return {"mode": "mesh", "width": w, "length": ln, "lap": lap,
            "per": round((w - lap) * (ln - lap), 6),
            "unit": str(unit or "sheets").strip()[:20] or "sheets",
            "waste": _num(waste, "Waste %", hi=500)}


# ---- the cuts ---------------------------------------------------------------

def pieces_of(items, group):
    """The cut lengths of a length item: one per measured run, repeated
    for a run that stands for several (a multiplier of 3 is 3 cuts)."""
    out = []
    for it in items:
        if it.get("group") != group or it.get("type") != "length":
            continue
        m = it.get("multiplier") or 1
        one = it.get("unit_value", it.get("value") or 0)
        n = int(round(m))
        if n >= 1 and abs(m - n) < 1e-9:
            out.extend([float(one)] * n)
        else:                       # a fractional multiplier: one cut
            out.append(float(it.get("value") or 0))
    return [p for p in out if p > EPS]


def _split(piece, stock, lap):
    """A run longer than the stick: whole sticks plus the last cut."""
    whole = 0
    left = piece
    while left > stock + EPS:
        whole += 1
        left = left - stock + lap
    return whole, left


def nest(pieces, stock, lap=0.0, kerf=0.0):
    """Nest cuts on sticks of one length. Returns {stock, sticks (count),
    whole (sticks used whole for long runs), plan [[cuts]...], leftovers
    [per nested stick], bought, used}."""
    if len(pieces) > MAX_PIECES:
        raise LengthError(f"More than {MAX_PIECES:,} runs: too many to nest")
    whole_total, cuts = 0, []
    for p in pieces:
        w, last = _split(p, stock, lap)
        whole_total += w
        if last > EPS:
            cuts.append(last)
    cuts.sort(reverse=True)
    bins = []                   # [room left, [cuts]]
    for c in cuts:
        best, best_room = None, None
        for b in bins:
            need = c + (kerf if b[1] else 0)
            if need <= b[0] + EPS:
                room = b[0] - need
                if best is None or room < best_room:
                    best, best_room = b, room
        if best is None:
            bins.append([stock - c, [c]])
        else:
            best[0] -= c + kerf
            best[1].append(c)
    left = [max(0.0, b[0]) for b in bins]
    n = whole_total + len(bins)
    return {"stock": stock, "sticks": n, "whole": whole_total,
            "plan": [b[1] for b in bins], "leftovers": left,
            "bought": n * stock, "used": sum(pieces)}


def best_nest(pieces, rule):
    """The stock length of the rule that buys the least length (ties: the
    fewest sticks), with waste added as extra whole sticks."""
    best = None
    for s in rule["stock"]:
        r = nest(pieces, s, rule.get("lap") or 0, rule.get("kerf") or 0)
        if best is None or (r["bought"], r["sticks"]) < (best["bought"],
                                                         best["sticks"]):
            best = r
    if best is None:
        return None
    waste = float(rule.get("waste") or 0)
    best["extra"] = math.ceil(round(best["sticks"] * waste / 100, 6)) \
        if waste else 0
    best["buy"] = best["sticks"] + best["extra"]
    keep = float(rule.get("min_drop") or 0)
    best["drops"] = sorted((x for x in best["leftovers"]
                            if keep and x + EPS >= keep), reverse=True)
    best["leftover"] = sum(best["leftovers"])
    best["scrap"] = best["leftover"] - sum(best["drops"])
    return best


def mesh_sheets(area, rule):
    """Whole mesh sheets for an area: area x (1 + waste) / covered area."""
    per = (rule["width"] - rule["lap"]) * (rule["length"] - rule["lap"])
    t = area * (1 + float(rule.get("waste") or 0) / 100) / per
    return int(math.ceil(round(t, 4)))


def _ft(x):
    return f"{_c2(x):,.2f}".rstrip("0").rstrip(".")


def plan_text(group, unit, res):
    """The cut list as lines of text (the window's Cut Plan, the CSV)."""
    lines = [f"{group}: buy {res['buy']:,} x {_ft(res['stock'])} {unit}"
             f" (cuts {_ft(res['used'])} {unit}, leftover "
             f"{_ft(res['leftover'])} {unit})"]
    if res["whole"]:
        lines.append(f"  {res['whole']:,} used whole on runs longer than a "
                     "stick")
    for i, cuts in enumerate(res["plan"], 1):
        lines.append(f"  Stick {i}: " + " + ".join(_ft(c) for c in cuts) +
                     f"  (leftover {_ft(res['leftovers'][i - 1])})")
    if res["extra"]:
        lines.append(f"  + {res['extra']:,} for waste")
    if res["drops"]:
        lines.append("  Keep: " + ", ".join(_ft(d) for d in res["drops"]))
    return lines
