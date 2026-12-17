"""Bid day for the civil estimate (Civil tab > Bid Day and Quote Compare).

What a heavy civil estimator does in the last hours before a DOT or
municipal unit-price bid goes in, on the crew estimate in heavy.py:

* unbalance(job, lib): move money between pay items without changing the
  bid total - raise items you expect to overrun (or that are paid early),
  lower the ones you expect to underrun - inside guardrails: no item
  below its direct cost (or the floor you set), no item more than N%
  above or below its balanced price, and a flag on any item more than N%
  off the engineer's estimate (the test a DOT uses for a "materially
  unbalanced" bid). The bid-day plug (a last cut or add, in dollars)
  goes in here too, spread over the items you didn't touch.
* suggest(job, lib): the quantity bet - adjustments for the items where
  your quantity differs from the owner's by more than the flag.
* what_if(job, lib, ...): the bid at a range of markups, with labor,
  equipment, material, sub and production changed, against a
  competitor's number when you have one.
* compare_vendors(job): every material and sub quote side by side by
  vendor, with the missing scope plugged so totals compare like for like
  (the best single vendor and the best mix), and expired quotes flagged.
* read_quotes(path) / add_quotes(job, rows): quotes from a spreadsheet.
* ebid_rows / export_ebid: the final unit prices by line for a state
  e-bid (the e-bid portal, AASHTOWare Project Bids): line, item, description,
  unit, quantity, unit price, amount - a CSV or Excel file the bidding
  program's "import from file" maps by column, and a typing list when it
  doesn't. The proposal file itself (.ebs / .ebsx) is a closed format
  signed with the bidder's Digital ID, so it isn't written here.
* export_estimate / import_estimate: the crew estimate as bid items,
  activities and resources for a civil estimating program (CivilBid /
  Civil Estimating style workbook), and back. Column names follow that program's
  Excel import by header; the layout is not an civil estimating vendor specification.

Everything is kept in the job (quantisheet_heavy.json) under "bidday".
Money is Decimal (dmoney.py)."""
import csv
import datetime as _dt
from decimal import ROUND_FLOOR, Decimal

from . import heavy
from .dmoney import D, cents
from .dmoney import c2 as _c2

HUNDRED = Decimal(100)
ZERO = Decimal(0)
GUARD = {"floor_pct": "100", "max_up_pct": "50", "max_down_pct": "50",
         "ee_pct": "25"}


def state(job):
    """job["bidday"], made when missing."""
    b = job.setdefault("bidday", {})
    b.setdefault("items", {})
    g = b.setdefault("guard", {})
    for k, v in GUARD.items():
        g.setdefault(k, v)
    b.setdefault("plug", "0")
    b.setdefault("competitor", "")
    return b


def active(job):
    """True when bid day changes any price (an adjustment, a locked price
    or a plug)."""
    b = job.get("bidday") or {}
    if D(b.get("plug")):
        return True
    return any(D(v.get("adjust_pct")) or str(v.get("lock") or "").strip()
               for v in (b.get("items") or {}).values())


def _expected_qty(p, qc, it):
    """The quantity you expect to be paid for: typed on Bid Day, else your
    takeoff's, else the owner's."""
    if str(it.get("expect_qty") or "").strip():
        return D(it["expect_qty"])
    q = qc.get(p["no"], {})
    if q.get("your_qty") is not None:
        return D(q["your_qty"])
    return D(p.get("owner_qty"))


def _limits(row, g):
    """(low, high) unit price the guardrails allow."""
    bal, cost = row["balanced"], row["unit_cost"]
    lo = max(cents(cost * D(g.get("floor_pct")) / HUNDRED),
             cents(bal * (1 - D(g.get("max_down_pct")) / HUNDRED)), ZERO)
    hi = cents(bal * (1 + D(g.get("max_up_pct")) / HUNDRED))
    return lo, max(hi, lo)


def unbalance(job, lib):
    """Final pay item prices. {"items": [{no, desc, unit, owner_qty,
    expect_qty, unit_cost, balanced, unit_price, amount, change_pct,
    ee_price, ee_diff_pct, flags}], "balanced_bid", "target", "bid",
    "left_over", "revenue_balanced", "revenue", "gain", "notes"}."""
    b = state(job)
    g = b["guard"]
    s = heavy.spread(job, lib)
    qc = {q["no"]: q for q in heavy.quantity_check(job)}
    pays = {p["no"]: p for p in job["pay_items"]}
    rows = []
    for i in s["items"]:
        p = pays.get(i["no"], {})
        it = b["items"].get(i["no"]) or {}
        rows.append({"no": i["no"], "desc": i["desc"], "unit": i["unit"],
                     "owner_qty": i["owner_qty"],
                     "expect_qty": _expected_qty(p, qc, it),
                     "unit_cost": i["unit_cost"],
                     "balanced": i["unit_price"],
                     "ee_price": D(p.get("ee_price")) if
                     str(p.get("ee_price") or "").strip() else None,
                     "adjust_pct": D(it.get("adjust_pct")),
                     "lock": D(it["lock"]) if str(it.get("lock") or
                                                  "").strip() else None,
                     "line": p.get("line", ""),
                     "flags": []})
    balanced_bid = sum((cents(r["balanced"] * r["owner_qty"]) for r in rows),
                       ZERO)
    target = balanced_bid + cents(D(b.get("plug")))
    notes = []
    fixed, free = [], []
    for r in rows:
        lo, hi = _limits(r, g)
        r["lo"], r["hi"] = lo, hi
        if r["lock"] is not None:
            r["unit_price"] = cents(r["lock"])
            fixed.append(r)
        elif r["adjust_pct"]:
            want = cents(r["balanced"] * (1 + r["adjust_pct"] / HUNDRED))
            r["unit_price"] = min(max(want, lo), hi)
            if r["unit_price"] != want:
                r["flags"].append("held by the guardrail")
            fixed.append(r)
        else:
            r["unit_price"] = r["balanced"]
            if r["owner_qty"]:
                free.append(r)
    for r in fixed:
        if r["lock"] is not None and not r["lo"] <= r["unit_price"] <= \
                r["hi"]:
            r["flags"].append("locked outside the guardrails")

    def amount(rr):
        return sum((cents(r["unit_price"] * r["owner_qty"]) for r in rr),
                   ZERO)
    # the free items take up the difference, in proportion to their
    # balanced amount, each inside its guardrails
    movable = list(free)
    for _ in range(12):
        diff = target - amount(rows)
        if not diff or not movable:
            break
        base = sum((r["balanced"] * r["owner_qty"] for r in movable), ZERO)
        if not base:
            break
        nxt = []
        for r in movable:
            share = diff * r["balanced"] * r["owner_qty"] / base
            want = cents(r["unit_price"] + share / r["owner_qty"])
            got = min(max(want, r["lo"]), r["hi"])
            r["unit_price"] = got
            if got == want:
                nxt.append(r)
        if len(nxt) == len(movable):
            break
        movable = nxt
    # the cents rounding left: on the free item that takes it most exactly
    # (a lump sum item takes it to the cent)
    diff = target - amount(rows)
    if diff and free:
        best = None
        for r in free:
            p = cents(r["unit_price"] + diff / r["owner_qty"])
            if not r["lo"] <= p <= r["hi"]:
                continue
            miss = abs(diff - (cents(p * r["owner_qty"]) -
                               cents(r["unit_price"] * r["owner_qty"])))
            if best is None or miss < best[0]:
                best = (miss, r, p)
        if best is not None:
            best[1]["unit_price"] = best[2]
    bid = amount(rows)
    left = target - bid
    if left and abs(left) >= Decimal("1"):
        notes.append(f"The guardrails can't hold the total: the bid is "
                     f"{'over' if left < 0 else 'under'} the target by "
                     f"${_c2(abs(left)):,.2f}. Loosen a guardrail or change "
                     "fewer items.")
    ee_pct = D(g.get("ee_pct"))
    rev_b = rev = ZERO
    for r in rows:
        r["amount"] = cents(r["unit_price"] * r["owner_qty"])
        r["change_pct"] = ((r["unit_price"] - r["balanced"]) / r["balanced"]
                           * HUNDRED).quantize(Decimal("0.1")) \
            if r["balanced"] else ZERO
        if r["unit_price"] < r["unit_cost"]:
            r["flags"].append("below direct cost")
        r["ee_diff_pct"] = None
        if r["ee_price"]:
            r["ee_diff_pct"] = ((r["unit_price"] - r["ee_price"]) /
                                r["ee_price"] * HUNDRED).quantize(
                                    Decimal("0.1"))
            if ee_pct and abs(r["ee_diff_pct"]) > ee_pct:
                r["flags"].append(
                    f"{'above' if r['ee_diff_pct'] > 0 else 'below'} the "
                    f"engineer's estimate by more than {ee_pct:g}% (a DOT "
                    "may call it unbalanced)")
        if r["unit_price"] < 0:
            r["flags"].append("negative price")
        rev_b += cents(r["balanced"] * r["expect_qty"])
        rev += cents(r["unit_price"] * r["expect_qty"])
        for k in ("lo", "hi", "lock", "adjust_pct"):
            r.pop(k, None)
    if s["unassigned"]:
        notes.append(f"{len(s['unassigned'])} activit(ies) worth "
                     f"${_c2(s['unassigned_cost']):,.2f} aren't on a pay item, "
                     "so they aren't in these prices.")
    return {"items": rows, "balanced_bid": balanced_bid, "target": target,
            "bid": bid, "left_over": left, "revenue_balanced": rev_b,
            "revenue": rev, "gain": rev - rev_b, "notes": notes}


def set_item(job, no, **values):
    """Bid-day values for one pay item: adjust_pct, lock (a unit price, ""
    to unlock), expect_qty."""
    it = state(job)["items"].setdefault(str(no), {})
    for k, v in values.items():
        if k not in ("adjust_pct", "lock", "expect_qty"):
            raise heavy.HeavyError(f"no bid-day value {k!r}")
        it[k] = "" if v is None or str(v).strip() == "" else str(D(v))
    return it


def reset(job):
    """Back to balanced prices (guardrails kept)."""
    b = state(job)
    b["items"] = {}
    b["plug"] = "0"


def suggest(job, lib, step_pct=10, flag_pct=None):
    """The quantity bet: +step% on items your quantity overruns the
    owner's by more than the flag, -step% where it underruns. Sets them
    and returns {no: pct}."""
    flag = D(flag_pct) if flag_pct is not None else heavy.QTY_FLAG_PCT
    b = state(job)
    out = {}
    for q in heavy.quantity_check(job, flag):
        if not q["flag"]:
            continue
        it = b["items"].get(q["no"]) or {}
        if str(it.get("lock") or "").strip():
            continue
        pct = D(step_pct) if q["diff_pct"] > 0 else -D(step_pct)
        set_item(job, q["no"], adjust_pct=pct)
        out[q["no"]] = pct
    return out


# ================================================================ what-if
def what_if(job, lib, markups=None, labor_pct=0, equipment_pct=0,
            material_pct=0, sub_pct=0, production_pct=0, indirect_pct=0,
            competitor=None):
    """The bid at each markup with costs changed by a percent (production
    +10% = crews 10% faster, so labor and equipment hours drop). Rows:
    [{"markup_pct", "direct", "indirect", "markup", "bond", "bid",
    "margin_pct", "vs_competitor"}] plus "break_even" (markup 0) and
    "base" (the estimate as it is, for checking)."""
    st = job.get("settings") or {}
    if markups is None:
        m0 = D(st.get("markup_pct"))
        markups = [max(m0 + d, ZERO) for d in (-6, -4, -2, 0, 2, 4, 6)]
    t = heavy.totals(job, lib)
    lab = eq = mat = sub = ZERO
    for _a, c in t["activities"]:
        lab += c["labor"]
        eq += c["equipment"]
        mat += c["material"]
        sub += c["sub"]
    hours = Decimal(1) / (1 + D(production_pct) / HUNDRED) \
        if D(production_pct) > -100 else Decimal(1)
    direct = cents(lab * hours * (1 + D(labor_pct) / HUNDRED) +
                   eq * hours * (1 + D(equipment_pct) / HUNDRED) +
                   mat * (1 + D(material_pct) / HUNDRED) +
                   sub * (1 + D(sub_pct) / HUNDRED))
    indirect = cents(t["indirect"] * (1 + D(indirect_pct) / HUNDRED))
    comp = D(competitor) if str(competitor or "").strip() else None
    bond_pct = D(st.get("bond_pct"))

    def row(m):
        m = D(m)
        mk = cents((direct + indirect) * m / HUNDRED)
        bond = cents((direct + indirect + mk) * bond_pct / HUNDRED)
        bid = direct + indirect + mk + bond
        return {"markup_pct": m, "direct": direct, "indirect": indirect,
                "markup": mk, "bond": bond, "bid": bid,
                "margin_pct": (mk / bid * HUNDRED).quantize(Decimal("0.1"))
                if bid else ZERO,
                "vs_competitor": None if comp is None else comp - bid}
    out = {"rows": [row(m) for m in markups], "break_even": row(0),
           "base": t["total"]}
    if comp is not None:
        # the highest markup that still comes in under the competitor
        cost = direct + indirect
        if cost:
            # bid = cost * (1 + m) * (1 + bond)
            room = comp / (1 + bond_pct / HUNDRED) / cost - 1
            out["max_markup_to_win"] = (room * HUNDRED).quantize(
                Decimal("0.1"), rounding=ROUND_FLOOR)
    return out


# ================================================================ quotes
def _expired(q, today=None):
    v = str(q.get("valid_until") or "")[:10]
    if not v:
        return False
    today = today or _dt.date.today().isoformat()
    return v < today


def _own_price(a, kind):
    """The activity's own typed price for the scope (materials or sub),
    used to plug a vendor who didn't quote it."""
    qty = D(a.get("qty"))
    if kind == "sub":
        return cents(D(a.get("sub")))
    return cents(sum((qty * D(m.get("qty_per", 1)) * D(m.get("cost"))
                      for m in a.get("materials") or []), ZERO))


def compare_vendors(job, today=None):
    """Quotes side by side. {"vendors": [names], "rows": [{"activity",
    "id", "kind", "pay_item", "cells": {vendor: {"amount", "plug",
    "low", "expired", "use"}}, "low", "spread"}], "totals": {vendor:
    {"quoted", "plugged", "items", "expired"}}, "best_vendor": {kind:
    name}, "best_mix": {kind: amount}, "in_use": {kind: amount}}.

    A vendor who didn't quote a scope is plugged with the activity's own
    typed price, or the highest quote received when there is none, so a
    vendor who left scope out doesn't look cheapest."""
    vendors = []
    rows = []
    for a in job["activities"]:
        for kind in ("material", "sub"):
            qs = [q for q in a.get("quotes") or [] if q.get("kind") == kind]
            if not qs:
                continue
            cells = {}
            for q in qs:
                v = (q.get("vendor") or "").strip() or "(no name)"
                if v not in vendors:
                    vendors.append(v)
                amt = heavy.quote_amount(q, a.get("qty"))
                old = cells.get(v)
                if old is None or amt < old["amount"]:
                    cells[v] = {"amount": amt, "plug": False,
                                "expired": _expired(q, today),
                                "use": bool(q.get("use")), "id": q["id"]}
            low = min(c["amount"] for c in cells.values())
            for c in cells.values():
                c["low"] = c["amount"] == low
            rows.append({"activity": a.get("name", ""), "id": a.get("id"),
                         "kind": kind, "pay_item": a.get("pay_item", ""),
                         "cells": cells, "low": low,
                         "spread": max(c["amount"] for c in cells.values())
                         - low,
                         "plug_price": _own_price(a, kind) or
                         max(c["amount"] for c in cells.values())})
    totals = {}
    for v in vendors:
        e = totals.setdefault(v, {"quoted": ZERO, "plugged": ZERO,
                                  "items": 0, "expired": 0, "kinds": set()})
        for r in rows:
            c = r["cells"].get(v)
            if c:
                e["quoted"] += c["amount"]
                e["items"] += 1
                e["expired"] += c["expired"]
                e["kinds"].add(r["kind"])
    for r in rows:
        for v in vendors:
            if v not in r["cells"] and r["kind"] in totals[v]["kinds"]:
                r["cells"][v] = {"amount": r["plug_price"], "plug": True,
                                 "low": False, "expired": False,
                                 "use": False, "id": None}
    best_vendor, best_mix, in_use, expired_in_use = {}, {}, {}, {}
    for kind in ("material", "sub"):
        kr = [r for r in rows if r["kind"] == kind]
        if not kr:
            continue
        best_mix[kind] = sum((r["low"] for r in kr), ZERO)
        in_use[kind] = sum((next((c["amount"] for c in r["cells"].values()
                                  if c["use"] and not c["plug"]), ZERO)
                            for r in kr), ZERO)
        by_v = {}
        for v in vendors:
            if kind not in totals[v]["kinds"]:
                continue
            by_v[v] = sum((r["cells"][v]["amount"] for r in kr
                           if v in r["cells"]), ZERO)
            totals[v].setdefault("plugged_by_kind", {})[kind] = by_v[v]
        if by_v:
            # a vendor whose quote has run out can't be held to it: the
            # best single vendor is one with current quotes, when any
            fresh = {v: t for v, t in by_v.items()
                     if not totals[v]["expired"]} or by_v
            best_vendor[kind] = min(fresh, key=lambda v: fresh[v])
        expired_in_use[kind] = sum(
            1 for r in kr for c in r["cells"].values()
            if c["use"] and c["expired"] and not c["plug"])
    for v, e in totals.items():
        e["plugged"] = sum(e.get("plugged_by_kind", {}).values(), ZERO)
        e["kinds"] = sorted(e["kinds"])
    return {"vendors": vendors, "rows": rows, "totals": totals,
            "best_vendor": best_vendor, "best_mix": best_mix,
            "in_use": in_use, "expired_in_use": expired_in_use}


def use_vendor(job, vendor, kind=None):
    """Use this vendor's quote on every activity it quoted (of `kind`, or
    both). Returns how many activities changed."""
    n = 0
    for a in job["activities"]:
        for q in a.get("quotes") or []:
            if (q.get("vendor") or "").strip() == vendor and \
                    (kind is None or q.get("kind") == kind) and \
                    not q.get("use"):
                heavy.use_quote(a, q["id"])
                n += 1
    return n


def export_comparison(job, path, today=None):
    c = compare_vendors(job, today)
    vs = c["vendors"]
    rows = [["Activity", "Pay item", "Kind"] + vs + ["Low", "Spread"]]
    for r in c["rows"]:
        line = [r["activity"], r["pay_item"], r["kind"]]
        for v in vs:
            cell = r["cells"].get(v)
            if cell is None:
                line.append("")
            else:
                tag = " (plug)" if cell["plug"] else \
                    " (expired)" if cell["expired"] else ""
                line.append(f"{_c2(cell['amount']):.2f}{tag}" if tag else
                            float(cell["amount"]))
        line += [float(r["low"]), float(r["spread"])]
        rows.append(line)
    rows.append([])
    rows.append(["Total with plugs", "", ""] +
                [float(c["totals"][v]["plugged"]) for v in vs])
    rows.append(["Scopes quoted", "", ""] +
                [c["totals"][v]["items"] for v in vs])
    return heavy.export_rows(path, "Quote Compare", rows)


def _header_map(head, names):
    h = [str(x or "").strip().lower() for x in head]
    out = {}
    for key, alts in names.items():
        for test in (lambda a, b: a == b, lambda a, b: a.startswith(b),
                     lambda a, b: b in a):
            if key in out:
                break
            for alt in alts:
                hit = [i for i, x in enumerate(h) if x and test(x, alt)
                       and i not in out.values()]
                if hit:
                    out[key] = hit[0]
                    break
    return out


def _table(path):
    if str(path).lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        return {ws.title: [[("" if c is None else str(c)) for c in r]
                           for r in ws.iter_rows(values_only=True)]
                for ws in wb.worksheets}
    from .textio import open_csv
    with open_csv(path) as f:
        return {"Sheet1": list(csv.reader(f))}


QUOTE_COLS = {"vendor": ("vendor", "supplier", "subcontractor", "company"),
              "activity": ("activity", "description", "scope", "item"),
              "pay_item": ("pay item", "bid item", "item no"),
              "price": ("price", "unit price", "amount", "quote"),
              "per": ("per", "basis", "uom"),
              "kind": ("kind", "type"),
              "valid_until": ("valid until", "expires", "good through",
                              "valid")}


def read_quotes(path):
    """Quotes from a spreadsheet: vendor, activity (or pay item), price,
    and optionally per (unit / LS), kind (material / sub), valid until."""
    for rows in _table(path).values():
        for hi, head in enumerate(rows[:15]):
            m = _header_map(head, QUOTE_COLS)
            if "vendor" in m and "price" in m and ("activity" in m or
                                                   "pay_item" in m):
                out = []
                for r in rows[hi + 1:]:
                    def g(k):
                        i = m.get(k)
                        return str(r[i]).strip() if i is not None and \
                            i < len(r) else ""
                    if not g("vendor") or not g("price"):
                        continue
                    out.append({k: g(k) for k in QUOTE_COLS})
                return out
    raise heavy.HeavyError("No vendor, price and activity (or pay item) "
                           "columns found.")


def add_quotes(job, rows):
    """Add quotes read by read_quotes to the activities they name (by
    activity name or cost code, else the first activity on the pay
    item). Returns {"added": n, "missed": [rows]}."""
    added, missed = 0, []
    for r in rows:
        key = (r.get("activity") or "").strip().lower()
        a = next((x for x in job["activities"] if key and (
            (x.get("name") or "").strip().lower() == key or
            (x.get("code") or "").strip().lower() == key)), None)
        if a is None and r.get("pay_item"):
            a = next((x for x in job["activities"]
                      if str(x.get("pay_item") or "") == r["pay_item"]),
                     None)
        if a is None:
            missed.append(r)
            continue
        kind = "sub" if (r.get("kind") or "").lower().startswith("s") \
            else "material"
        per = "LS" if (r.get("per") or "").strip().upper() in (
            "LS", "LUMP", "LUMP SUM") else "unit"
        heavy.add_quote(a, r["vendor"], D(r["price"]), kind, per,
                        valid_until=r.get("valid_until", ""))
        added += 1
    return {"added": added, "missed": missed}


# ================================================================ e-bid
def ebid_rows(job, lib):
    """[[line, item, description, unit, quantity, unit price, amount]]
    with the final (bid-day) prices, in the owner's order."""
    u = unbalance(job, lib)
    out = []
    for n, r in enumerate(u["items"], 1):
        out.append([r.get("line") or f"{n * 10:04d}", r["no"], r["desc"],
                    r["unit"], r["owner_qty"], r["unit_price"],
                    r["amount"]])
    return out, u


def export_ebid(job, lib, path):
    """The price file for a state e-bid. CSV or Excel. Returns {"path",
    "bid", "lines", "problems"}: problems are lines with no quantity or
    no price, and a total that doesn't add up."""
    rows, u = ebid_rows(job, lib)
    problems = []
    for r in rows:
        if not r[4]:
            problems.append(f"line {r[0]} (item {r[1]}) has no quantity")
        elif not r[5]:
            problems.append(f"line {r[0]} (item {r[1]}) has no unit price")
    total = sum((r[6] for r in rows), ZERO)
    if total != u["bid"]:
        problems.append("the lines don't add up to the bid")
    out = [["Line", "Item", "Description", "Unit", "Quantity", "Unit Price",
            "Amount"]]
    for r in rows:
        out.append([r[0], r[1], r[2], r[3], float(r[4]),
                    float(r[5]), float(r[6])])
    out += [[], ["", "", "Total bid", "", "", "", float(total)]]
    heavy.export_rows(path, "Bid Items", out)
    return {"path": path, "bid": total, "lines": len(rows),
            "problems": problems}


# ================================================================ CivilBid
def export_estimate(job, lib, path):
    """The crew estimate for a civil estimating program (.xlsx): sheets
    Biditems (the owner's items at the bid-day prices), Activities (each
    activity under its bid item, with crew, production, hours and cost by
    type) and Resources (labor and equipment hours and cost)."""
    u = unbalance(job, lib)
    bid = [["Biditem", "Description", "Quantity", "Units", "Unit Price",
            "Total", "Direct Cost"]]
    for r in u["items"]:
        bid.append([r["no"], r["desc"], float(r["owner_qty"]), r["unit"],
                    float(r["unit_price"]), float(r["amount"]),
                    float(cents(r["unit_cost"] * r["owner_qty"]))])
    acts = [["Biditem", "Activity", "Description", "Quantity", "Units",
             "Crew", "Production", "Prod Type", "Crew Hours", "Labor",
             "Equipment", "Material", "Subcontract", "Total"]]
    t = heavy.totals(job, lib)
    for n, (a, c) in enumerate(t["activities"], 1):
        acts.append([a.get("pay_item") or "", a.get("code") or f"{n:04d}",
                     a.get("name", ""), float(D(a.get("qty"))),
                     a.get("unit", ""), a.get("crew", ""),
                     float(D(a.get("rate"))),
                     "UNITS/" + ("DAY" if a.get("per") == "day" else "HR"),
                     float(c["hours"]), float(c["labor"]),
                     float(c["equipment"]), float(c["material"]),
                     float(c["sub"]), float(c["total"])])
    res = heavy.resources(job, lib)
    rs = [["Type", "Code", "Description", "Hours", "Cost"]]
    for kind, key in (("Labor", "labor"), ("Equipment", "equipment")):
        for code, e in res[key].items():
            rs.append([kind, code, e["desc"], float(e["hours"]),
                       float(e["cost"])])
    ind = [["Indirect", "Rate", "Per", "Total"]]
    for it in job.get("indirects") or []:
        ind.append([it.get("desc", ""), float(D(it.get("rate"))),
                    it.get("per", "LS"),
                    float(heavy.indirect_cost(it, job))])
    if str(path).lower().endswith(".csv"):
        return heavy.export_rows(path, "Activities", acts)
    import os
    import tempfile
    from . import pdfcore, safeio
    fd, tmp = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    pdfcore.write_xlsx(tmp, [("Biditems", bid), ("Activities", acts),
                             ("Resources", rs), ("Indirects", ind)])
    with open(tmp, "rb") as f:
        safeio.atomic_write(path, f.read())
    os.remove(tmp)
    return path


BID_COLS = {"no": ("biditem", "bid item", "item no", "item number", "item",
                   "pay item"),
            "desc": ("description", "desc"),
            "qty": ("quantity", "qty", "client qty", "bid qty"),
            "unit": ("units", "unit", "uom"),
            "activity": ("activity", "activity code", "code"),
            "crew": ("crew",),
            "rate": ("production", "prod rate", "rate"),
            "per": ("prod type", "production type"),
            "ee_price": ("engineer", "ee unit", "engineer's estimate")}


def import_estimate(path, job=None):
    """Bid items and activities from a civil estimating program's export
    (.xlsx or .csv). A sheet with an Activity column gives activities
    under their bid items; one without gives the pay items. Existing pay
    items are replaced when the file has some; activities are added.
    Returns {"pay_items": n, "activities": n}."""
    job = job if job is not None else heavy.blank()
    tables = _table(path)
    pays, acts = [], []
    for rows in tables.values():
        for hi, head in enumerate(rows[:15]):
            m = _header_map(head, BID_COLS)
            if "desc" not in m or "qty" not in m:
                continue
            is_act = "activity" in m and m.get("activity") != m.get("no")
            for r in rows[hi + 1:]:
                def g(k):
                    i = m.get(k)
                    return str(r[i]).strip() if i is not None and \
                        i < len(r) else ""
                if not g("desc"):
                    continue
                if is_act:
                    per = "day" if "DAY" in g("per").upper() else "hour"
                    acts.append({"name": g("desc"), "code": g("activity"),
                                 "pay_item": g("no"), "qty": g("qty"),
                                 "unit": g("unit"), "crew": g("crew"),
                                 "rate": g("rate"), "per": per})
                elif g("no") or g("qty"):
                    pays.append({"no": g("no") or str(len(pays) + 1),
                                 "desc": g("desc"), "unit": g("unit"),
                                 "owner_qty": str(D(g("qty"))),
                                 "weight": "1",
                                 **({"ee_price": str(D(g("ee_price")))}
                                    if g("ee_price") else {})})
            break
    if not pays and not acts:
        raise heavy.HeavyError("No bid items or activities found (a "
                               "Description and a Quantity column).")
    if pays:
        job["pay_items"] = pays
    for a in acts:
        heavy.add_activity(job, a["name"], qty=D(a["qty"]), unit=a["unit"],
                           crew=a["crew"], rate=D(a["rate"]), per=a["per"],
                           code=a["code"], pay_item=a["pay_item"])
    return {"pay_items": len(pays), "activities": len(acts), "job": job}

