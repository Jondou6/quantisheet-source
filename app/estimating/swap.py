"""Swap a Product (gap 33, Dec 29): value engineering without remeasuring.
Pick a priced line of the estimate, pick another product for it - from
your cost books, a supplier price list file, or typed - and see what the
bid does before you change anything: the quantity stays as measured, the
unit cost changes, and the difference is shown for the line and the bid.
Swap applies it; the Swaps list keeps every swap with its cost change and
Undo puts the old product back.

What changes:
  * an added estimate line (estimate_lines.py): its description, its
    material $/unit (and, if you say so, labor, equipment and sub from a
    cost book item), its cost code when the new product has one, and its
    source ("Swapped from ...");
  * a takeoff group priced in the Estimate panel (estimate.py): its unit
    cost and the price source ("Swapped to <product> (was ...)"). The
    takeoff keeps its name on the drawings, so nothing is remeasured;
  * an assembly is not swapped here: change the part in the Assembly
    Editor.

A price in another unit of the same kind (per sq yd for a line in sq ft)
is converted; a different kind of unit (per each for a line in sq ft) is
refused with the reason. Kept in the PDF: quantisheet_swaps.json. No Qt.
"""
import datetime
import json
import logging
import re
import uuid
from decimal import Decimal, InvalidOperation

from .. import dmoney, embfiles
from . import _io

log = logging.getLogger(__name__)

FILE = "quantisheet_swaps.json"
PARTS = ("mat", "lab", "eqp", "sub")
MAX_SWAPS = 2000


class SwapError(ValueError):
    pass


def _d(v, what="Unit cost"):
    try:
        d = Decimal(str(v).replace(",", "").replace("$", "").strip() or "0")
    except (InvalidOperation, ValueError):
        raise SwapError(f"{what}: type a number, such as 1.25") from None
    if not d.is_finite() or d < 0 or d > Decimal("1e9"):
        raise SwapError(f"{what} must be 0 or more")
    return d


def _up(v):
    return Decimal(v).quantize(Decimal("0.0001"))


# ---- the lines that can be swapped -----------------------------------------

def lines(doc):
    """[{id, kind, desc, unit, qty, unit_cost, parts {mat, lab, eqp, sub}
    ($/unit), total, code, group}] - added lines and priced takeoff."""
    from .. import estimate, estimate_lines as EL
    out = []
    for p in EL.priced(doc):
        if not p["unit_cost"]:
            continue
        out.append({"id": p["id"], "kind": "line", "desc": p["desc"],
                    "unit": p["unit_label"], "qty": p["quantity"],
                    "unit_cost": p["unit_cost"],
                    "parts": dict(p["unit_price"]), "total": p["total"],
                    "code": p["code"], "group": None,
                    "linked": bool(p.get("linked"))})
    for g in estimate.lines(doc):
        if not g.get("unit_cost"):
            continue
        uc = _up(dmoney.D(g["unit_cost"]))
        part = EL.TYPE_PART.get(g.get("cost_type") or "", "mat")
        out.append({"id": "takeoff:" + estimate.key_of(g["name"], g["type"],
                                                         g["unit"]),
                    "kind": "takeoff", "desc": g["name"], "unit": g["unit"],
                    "qty": dmoney.D(round(g["adjusted"], 4)),
                    "unit_cost": uc,
                    "parts": {k: (uc if k == part else Decimal(0))
                              for k in PARTS},
                    "total": dmoney.cents(dmoney.D(g["total"])),
                    "code": g.get("code") or "",
                    "group": (g["name"], g["type"], g["unit"]),
                    "source": g.get("price_source") or "", "linked": True})
    return out


def find_line(doc, line_id):
    got = next((x for x in lines(doc) if x["id"] == line_id), None)
    if got is None:
        raise SwapError("That line is no longer priced in the estimate.")
    return got


# ---- products to swap to ---------------------------------------------------

def product(desc, unit, mat, lab=None, eqp=None, sub=None, code="",
            source="typed"):
    """A replacement product: its $/unit by part (None = keep the line's)."""
    desc = " ".join(str(desc or "").split())[:300]
    if not desc:
        raise SwapError("Type the new product's name")
    return {"desc": desc, "unit": str(unit or "").strip()[:12],
            "mat": _d(mat, "Material $/unit"),
            "lab": None if lab in (None, "") else _d(lab, "Labor $/unit"),
            "eqp": None if eqp in (None, "") else _d(eqp,
                                                     "Equipment $/unit"),
            "sub": None if sub in (None, "") else _d(sub, "Sub $/unit"),
            "code": str(code or "")[:40], "source": str(source or "")[:120]}


def _words(text):
    return [w for w in re.findall(r"[a-z0-9/.]+", str(text or "").lower())
            if len(w) > 1]


def search_books(text, limit=40):
    """Cost book items whose description or code has every word typed:
    [{desc, unit, mat, lab, eqp, sub, code, source}] - lab is the item's
    labor $/unit at its crew rate (None when it has none)."""
    from .. import costbook
    words = _words(text)
    if not words:
        return []
    out = []
    try:
        names = list(costbook.list_books())
    except Exception:                                     # noqa: BLE001
        log.debug("no cost books here", exc_info=True)
        return []
    for name in names:
        try:
            book = costbook.find(name)
        except Exception:                                 # noqa: BLE001
            continue
        if book is None:
            continue
        for code, it in book.items.items():
            hay = f"{code} {it.get('desc', '')}".lower()
            if not all(w in hay for w in words):
                continue
            try:
                u = costbook.unit_cost(book, it, code=code)
            except Exception:                             # noqa: BLE001
                continue
            out.append({"desc": it.get("desc") or code,
                        "unit": it.get("unit") or "", "code": code,
                        "mat": _up(u["material"]),
                        "lab": _up(u["labor"]) if u["labor_rate"] is not
                        None else None,
                        "eqp": _up(u["equipment"]), "sub": _up(u["sub"]),
                        "source": f"cost book {book.name}"})
            if len(out) >= limit:
                return out
    return out


def search_pricelist(pl, text, limit=40):
    """Items of a supplier price list (supplier_prices.load) matching every
    word typed, as products (the price is material)."""
    words = _words(text)
    out = []
    for it in pl.get("items") or []:
        hay = f"{it.get('sku', '')} {it.get('desc', '')}".lower()
        if words and not all(w in hay for w in words):
            continue
        try:
            price = _d(it.get("price"))
        except SwapError:
            continue
        out.append({"desc": it.get("desc") or str(it.get("sku")),
                    "unit": it.get("unit") or "", "code": "",
                    "mat": _up(price), "lab": None, "eqp": None, "sub": None,
                    "source": f"{pl.get('supplier') or 'price list'}"
                              f"{' #' + str(it['sku']) if it.get('sku') else ''}"})
        if len(out) >= limit:
            break
    return out


# ---- what it would do --------------------------------------------------------

def _per_line_unit(price, from_unit, to_unit):
    """$ per from_unit as $ per to_unit; SwapError for a different kind."""
    a, b = str(from_unit or "").strip(), str(to_unit or "").strip()
    if not a or not b or _io.norm(a) == _io.norm(b):
        return price
    from .. import estimate_lines as EL, units
    try:
        f = EL.convert(Decimal(1), b, a)       # one line unit in theirs
    except (units.UnitError, ValueError, OverflowError):
        raise SwapError(f"The new product is priced per {a!r}; this line "
                        f"is in {b!r}. Pick one priced per {b!r}, or type "
                        "its price per " + b + ".") from None
    return price * f


def preview(line, prod, take_labor=False):
    """{old_unit, new_unit, new_parts, qty, old_total, new_total, change}:
    the quantity as measured, the parts the product gives (material; with
    take_labor, its labor, equipment and sub too) and the rest kept."""
    new_parts = dict(line["parts"])
    conv = {k: (None if prod.get(k) is None else
                _up(_per_line_unit(prod[k], prod.get("unit"), line["unit"])))
            for k in PARTS}
    if line["kind"] == "takeoff":
        # one unit cost: the product's material, plus the rest if asked
        total = conv["mat"] + (sum((conv[k] or Decimal(0)) for k in
                                   ("lab", "eqp", "sub"))
                               if take_labor else Decimal(0))
        part = next((k for k in PARTS if line["parts"][k]), "mat")
        new_parts = {k: (total if k == part else Decimal(0)) for k in PARTS}
    else:
        new_parts["mat"] = conv["mat"]
        if take_labor:
            for k in ("lab", "eqp", "sub"):
                if conv[k] is not None:
                    new_parts[k] = conv[k]
    qty = Decimal(line["qty"])
    if line.get("linked"):             # measured: priced as shown (rounding)
        from .. import rounding
        qty = rounding.money_qty(qty)
    old_total = sum((dmoney.cents(qty * Decimal(line["parts"][k]))
                     for k in PARTS), Decimal("0.00"))
    new_total = sum((dmoney.cents(qty * new_parts[k]) for k in PARTS),
                    Decimal("0.00"))
    return {"old_unit": sum(Decimal(v) for v in line["parts"].values()),
            "new_unit": sum(new_parts.values(), Decimal(0)),
            "new_parts": new_parts, "qty": qty, "old_total": old_total,
            "new_total": new_total, "change": new_total - old_total}


def per_unit(v):
    """$ a unit: cents, or 4 places when it has parts of a cent."""
    v = Decimal(v)
    if v == v.quantize(Decimal("0.01")):
        return dmoney.fmt(v)
    return f"${v.quantize(Decimal('0.0001')):,}"


def describe(line, prev):
    ch = prev["change"]
    sign = "+" if ch > 0 else "-" if ch < 0 else ""
    return (f"{line['desc']}: {per_unit(prev['old_unit'])} -> "
            f"{per_unit(prev['new_unit'])} per {line['unit'] or 'unit'} x "
            f"{prev['qty'].normalize():f} = {dmoney.fmt(prev['old_total'])} "
            f"-> {dmoney.fmt(prev['new_total'])} ({sign}"
            f"{dmoney.fmt(abs(ch))})")


# ---- the log -----------------------------------------------------------------

def read(doc):
    try:
        if doc is not None and FILE in embfiles.names(doc):
            d = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
            if isinstance(d, dict) and isinstance(d.get("swaps"), list):
                return [s for s in d["swaps"] if isinstance(s, dict)]
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the swaps", exc_info=True)
    return []


def _write(doc, swaps):
    embfiles.put(doc, FILE, json.dumps({"version": 1,
                                        "swaps": swaps[-MAX_SWAPS:]},
                                       indent=1).encode("utf-8"),
                 "QuantiSheet product swaps")


def _strs(parts):
    return {k: str(Decimal(v)) for k, v in parts.items()}


def apply(doc, line_id, prod, take_labor=False, note=""):
    """Swap the product on the line; returns the swap record."""
    from .. import estimate, estimate_lines as EL
    line = find_line(doc, line_id)
    prev = preview(line, prod, take_labor)
    rec = {"id": uuid.uuid4().hex[:10], "line": line_id,
           "kind": line["kind"], "when": datetime.date.today().isoformat(),
           "item": line["desc"], "unit": line["unit"],
           "qty": str(prev["qty"]),
           "old": {"desc": line["desc"], "code": line["code"],
                   "parts": _strs(line["parts"]),
                   "source": line.get("source", "")},
           "new": {"desc": prod["desc"], "code": prod.get("code") or "",
                   "parts": _strs(prev["new_parts"]),
                   "source": prod.get("source") or ""},
           "change": str(prev["change"]), "note": str(note or "")[:300],
           "undone": False}
    if line["kind"] == "line":
        fields = {k: prev["new_parts"][k] for k in PARTS}
        fields["desc"] = prod["desc"]
        if prod.get("code"):
            fields["code"] = prod["code"]
        fields["source"] = f"Swapped from {line['desc']}"[:120]
        try:
            EL.update(doc, line_id, **fields)
        except EL.LineError as e:
            raise SwapError(str(e)) from None
    else:
        name, mtype, unit = line["group"]
        src = (f"Swapped to {prod['desc']} (was "
               f"{per_unit(prev['old_unit'])})")
        values = {"unit_cost": float(prev["new_unit"]), "price_source": src}
        if prod.get("code"):
            values["code"] = prod["code"]
        estimate.set_price(doc, name, mtype, unit, **values)
        rec["new"]["desc"] = prod["desc"]
        rec["new"]["source"] = src
    swaps = read(doc)
    swaps.append(rec)
    _write(doc, swaps)
    return rec


def undo(doc, swap_id):
    """Put the old product back, if the line is still as the swap left it."""
    from .. import estimate, estimate_lines as EL
    swaps = read(doc)
    rec = next((s for s in swaps if s.get("id") == swap_id), None)
    if rec is None or rec.get("undone"):
        raise SwapError("That swap is already undone.")
    later = [s for s in swaps[swaps.index(rec) + 1:]
             if s.get("line") == rec["line"] and not s.get("undone")]
    if later:
        raise SwapError("This line was swapped again after this; undo the "
                        "later swap first.")
    try:
        line = find_line(doc, rec["line"])
    except SwapError:
        raise SwapError("That line is no longer priced in the estimate.") \
            from None
    now = {k: Decimal(v) for k, v in line["parts"].items()}
    want = {k: Decimal(v) for k, v in rec["new"]["parts"].items()}
    if any(abs(now[k] - want[k]) > Decimal("0.0001") for k in PARTS):
        raise SwapError("The line's price changed after the swap; change it "
                        "back by hand.")
    old = {k: Decimal(v) for k, v in rec["old"]["parts"].items()}
    if rec["kind"] == "line":
        fields = dict(old, desc=rec["old"]["desc"],
                      code=rec["old"]["code"],
                      source=rec["old"].get("source", ""))
        EL.update(doc, rec["line"], **fields)
    else:
        name, mtype, unit = line["group"]
        estimate.set_price(doc, name, mtype, unit,
                           unit_cost=float(sum(old.values(), Decimal(0))),
                           price_source=rec["old"].get("source") or "",
                           code=rec["old"].get("code") or "")
    rec["undone"] = True
    rec["undone_on"] = datetime.date.today().isoformat()
    _write(doc, swaps)
    return rec


def total_change(swaps):
    return sum((Decimal(s.get("change") or 0) for s in swaps
                if not s.get("undone")), Decimal("0.00"))
