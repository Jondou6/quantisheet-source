"""Leveling Board and Trade Scope Sheet Builder (Nov 3, Jon approved
Chief's list, #5 and #7).

Trade scope sheets (#7): for one trade (a CSI division), the checklist a
bid invitation goes out with - each takeoff item of that trade (with its
quantity) plus the "Section Includes" / Part 2-3 items of that trade's
spec sections. The same rows become the leveling board's scope.

Leveling Board (#5), on the bid-day package (bidday.py) - one place to:
  * drop in sub quote PDFs (proposal_level.parse): each quote line is
    matched to a scope row by its description; a close match is a price,
    a loose one is a price marked unclear, exclusions that name a row are
    gaps;
  * see every cell as green (confirmed), yellow (unclear) or red (a gap:
    excluded or not quoted);
  * plug each gap from our own takeoff: the row's quantity x our unit
    price for that item (estimate panel), else the row's typed plug;
  * put the leveled low number into the estimate (bidday.apply_quote);
  * turn the award into a client proposal (award_to_proposal, Dec 23).
"""
import difflib
import re
import os
from decimal import Decimal

from . import bidday
from ..dmoney import c2 as _c2

GREEN, YELLOW, RED = "confirmed", "unclear", "gap"
MATCH = 0.80                # description match this close: a price
LOOSE = 0.60                # this close: a price marked unclear
SPEC_ITEMS = 15             # spec lines per section on a scope sheet

_ARTICLE = re.compile(r"^\s*(\d\.\d{1,2})\s+(SECTION INCLUDES|SUMMARY|"
                      r"WORK INCLUDED|SCOPE)\b", re.I)
_PART = re.compile(r"^\s*PART\s+([1-3])\b", re.I)
_ITEM = re.compile(r"^\s*([A-Z]|\d{1,2})\.\s+(.{4,160})$")


def _norm(t):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", str(t or "").lower())
                    .split())


def similar(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 0.9
    return difflib.SequenceMatcher(None, a, b).ratio()


# ---- trade scope sheets (#7) ----------------------------------------------------

def trades(doc):
    """{division "09": [takeoff groups of that trade]} from the estimate
    panel's coded groups (uncoded groups under "")."""
    from .. import csi, estimate
    out = {}
    for g in estimate.lines(doc):
        code = csi.parse_code(g.get("code") or "")
        out.setdefault(code[:2] if code else "", []).append(g)
    return out


def spec_items(spec_doc, division, sections=None):
    """The work items listed in the spec sections of one division:
    [{"section", "title", "text"}] (the Section Includes / Summary
    articles first, then Part 2 product items), at most SPEC_ITEMS a
    section."""
    from .. import specs
    if spec_doc is None:
        return []
    secs = sections if sections is not None else specs.find_sections(
        spec_doc)
    out = []
    for s in secs:
        if s.get("division") != division:
            continue
        got, part, inc = [], None, False
        for pno in range(s["start"], min(s["end"], s["start"] + 6) + 1):
            for line in spec_doc[pno].get_text("text").splitlines():
                m = _PART.match(line)
                if m:
                    part = m.group(1)
                    inc = False
                    continue
                if _ARTICLE.match(line):
                    inc = True
                    continue
                if re.match(r"^\s*\d\.\d{1,2}\s+\S", line):
                    inc = False                    # the next article
                    continue
                m = _ITEM.match(line)
                if m and (inc or part == "2"):
                    t = " ".join(m.group(2).split()).rstrip(".")
                    if t and t not in got:
                        got.append(t)
                if len(got) >= SPEC_ITEMS:
                    break
            if len(got) >= SPEC_ITEMS:
                break
        out += [{"section": s["number"], "title": s["title"], "text": t}
                for t in got]
    return out


def scope_sheet(doc, division, spec_doc=None, sections=None):
    """One trade's scope checklist: [{"id", "desc", "unit", "qty",
    "group", "source"}] - takeoff items first, then spec items (no
    quantity) not already covered by a takeoff item."""
    from .. import csi
    rows = []
    for g in trades(doc).get(division, []):
        q = Decimal(str(round(float(g.get("quantity") or 0), 4)))
        rows.append({"desc": g["name"], "unit": g.get("unit", ""),
                     "qty": f"{q.normalize():f}",
                     "group": {"name": g["name"], "type": g.get("type", ""),
                               "unit": g.get("unit", "")},
                     "source": "takeoff"})
    for it in spec_items(spec_doc, division, sections):
        if any(similar(it["text"], r["desc"]) >= MATCH for r in rows):
            continue
        rows.append({"desc": it["text"], "unit": "ls", "qty": "",
                     "source": f"spec {it['section']}"})
    for i, r in enumerate(rows, 1):
        r["id"] = str(i)
    title = csi.DIVISIONS.get(division, "Unclassified") if division else \
        "Uncoded items"
    return {"division": division, "trade": title, "rows": rows}


def scope_csv(sheet, path):
    import csv
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([f"Scope - {sheet['trade']}"])
        w.writerow(["#", "Item", "Qty", "Unit", "From", "Included? (Y/N)",
                    "Price"])
        for r in sheet["rows"]:
            w.writerow([r["id"], r["desc"], r["qty"], r["unit"],
                        r["source"], "", ""])
    return path


def start_board(doc, sheet, package=None):
    """A bid-day package (the board) from a trade scope sheet."""
    package = package or sheet["trade"]
    scope = [{"id": r["id"], "desc": r["desc"], "unit": r["unit"] or "ls",
              "qty": r["qty"], "group": r.get("group")}
             for r in sheet["rows"]]
    have = bidday.load(doc, package)
    bidders = (have or {}).get("bidders") or []
    bidday.save(doc, bidday.new_sheet(package, scope, bidders))
    return package


# ---- our own price for a row ------------------------------------------------------

def our_prices(doc):
    """{group name: unit cost (Decimal)} from the estimate panel."""
    from .. import estimate
    out = {}
    for g in estimate.lines(doc):
        try:
            uc = Decimal(str(g.get("unit_cost") or 0))
        except Exception:                                 # noqa: BLE001
            uc = Decimal(0)
        if uc:
            out[g["name"]] = uc
    return out


def our_plug(row, prices):
    """Quantity x our unit price for a scope row (None = no price)."""
    g = row.get("group") or {}
    uc = prices.get(g.get("name") or row.get("desc"))
    try:
        q = Decimal(str(row.get("qty") or 0))
    except Exception:                                     # noqa: BLE001
        q = Decimal(0)
    if uc and q:
        return (uc * q).quantize(Decimal("0.01"))
    return None


# ---- the board ------------------------------------------------------------------

def board(doc, package):
    """{"package", "rows": [{"id", "desc", "unit", "qty", "plug",
    "cells": {bidder: {"status", "amount", "plugged"}}}], "bidders":
    [{"name", "quoted", "plugs", "gaps", "unclear", "total"}], "low"}."""
    sheet = bidday.load(doc, package)
    if sheet is None:
        raise bidday.BidDayError(f"No package named {package!r}.")
    prices = our_prices(doc)
    rows, tot = [], {}
    # Dec 16 (a buyer's test: the board showed $0.00 and NO PLUG for subs
    # whose quotes were read): a quote whose lines match no scope line is
    # a lump sum - its stated total (or its lines) is the bid, and the
    # scope lines are "in the lump sum", not gaps to plug; one that
    # matches some lines shows the rest as "Other quoted lines"
    # Dec 23: and one whose lines don't add up to its stated total has
    # the rest as a row of its own, so the board's total is the quote's
    lump, extra, rest = {}, {}, {}
    for b in sheet["bidders"]:
        is_lump, items = bidday.outside_scope(b)
        if is_lump:
            lump[b["name"]] = items[0]["amount"]
            continue
        o = [x["amount"] for x in items if x["id"] != bidday.STATED_ID]
        r = [x["amount"] for x in items if x["id"] == bidday.STATED_ID]
        if o:
            extra[b["name"]] = sum(o, Decimal("0.00"))
        if r:
            rest[b["name"]] = r[0]
    for b in sheet["bidders"]:
        tot[b["name"]] = {"name": b["name"], "quoted": Decimal("0.00"),
                          "plugs": Decimal("0.00"), "gaps": 0, "unclear": 0,
                          "unpluggable": 0, "valid_until":
                          b.get("valid_until", "")}
    for s in sheet["scope"]:
        plug = our_plug(s, prices)
        if plug is None and s.get("plug"):
            plug = Decimal(str(s["plug"])).quantize(Decimal("0.01"))
        cells = {}
        for b in sheet["bidders"]:
            t = tot[b["name"]]
            price = None if s["id"] in b.get("excluded", []) else \
                bidday._amount(b["prices"].get(s["id"]), b["name"])
            if price is None and b["name"] in lump and \
                    s["id"] not in b.get("excluded", []):
                cells[b["name"]] = {"status": YELLOW, "amount": None,
                                    "plugged": False, "lump": True}
                t["unclear"] += 1
                continue
            if price is None:
                cells[b["name"]] = {"status": RED, "amount": plug,
                                    "plugged": True}
                t["gaps"] += 1
                if plug is None:
                    t["unpluggable"] += 1
                else:
                    t["plugs"] += plug
                continue
            st = YELLOW if s["id"] in b.get("unclear", []) else GREEN
            if st == YELLOW:
                t["unclear"] += 1
            cells[b["name"]] = {"status": st, "amount": price,
                                "plugged": False}
            t["quoted"] += price
        rows.append({"id": s["id"], "desc": s["desc"], "unit": s["unit"],
                     "qty": s["qty"], "plug": plug, "cells": cells})
    for label, rid, by in (("Lump sum (the quote's total; its lines "
                            "didn't match the scope)", "__lump", lump),
                           ("Other quoted lines (not matched to a scope "
                            "line)", "__other", extra),
                           ("Rest of the quote's stated total (its lines "
                            "don't add up to it)", "__stated", rest)):
        if not by:
            continue
        cells = {}
        for b in sheet["bidders"]:
            if b["name"] in by:
                cells[b["name"]] = {"status": YELLOW, "amount": by[b["name"]],
                                    "plugged": False}
                tot[b["name"]]["quoted"] += by[b["name"]]
            else:
                cells[b["name"]] = {"status": GREEN, "amount": None,
                                    "plugged": False, "none": True}
        rows.append({"id": rid, "desc": label, "unit": "ls", "qty": "1",
                     "plug": None, "cells": cells, "extra": True})
    bidders = []
    for b in sheet["bidders"]:
        t = tot[b["name"]]
        t["total"] = t["quoted"] + t["plugs"]
        bidders.append(t)
    ok = [t for t in bidders if not t["unpluggable"]]
    low = min(ok, key=lambda t: t["total"])["name"] if ok else ""
    return {"package": package, "rows": rows, "bidders": bidders,
            "low": low}


def _own_name(bidders, name, path):
    """The bidder name for a quote: `name`, or - when a quote from another
    file already has it (Dec 23, a real job: one company's lockers and
    toilet accessories quotes) - "name (file name)", as leveling names
    them, so the second doesn't take the first one's place. The same file
    again keeps the name it came in under, and replaces itself."""
    def key(f):
        return os.path.normcase(os.path.abspath(str(f))) if f else ""
    for b in bidders:
        if path and key(b.get("file")) == key(path):
            return b["name"]
    files = {b["name"]: b.get("file") or "" for b in bidders}
    if name not in files or not path or not files[name]:
        return name                   # nothing to tell them apart by
    stem = os.path.splitext(os.path.basename(str(path)))[0] or "quote"
    alt, n = f"{name} ({stem})", 2
    while alt in files:
        alt, n = f"{name} ({stem} {n})", n + 1
    return alt


def import_quote(doc, package, path=None, parsed=None):
    """Add (or replace) a sub's quote from its PDF. Returns
    {"bidder", "matched", "unclear", "excluded", "unmatched"}."""
    from .. import proposal_level
    sheet = bidday.load(doc, package)
    if sheet is None:
        raise bidday.BidDayError(f"No package named {package!r}.")
    p = parsed or proposal_level.parse(path)
    prices, unclear, matched, unmatched = {}, [], [], []
    other = []                         # priced lines no scope line matched
    src_rows = {}                      # scope row id -> where its price is
    for ln in p.get("lines") or []:
        best, score = None, 0.0
        for s in sheet["scope"]:
            if s["id"] in prices:
                continue
            sc = similar(ln["desc"], s["desc"])
            if sc > score:
                best, score = s, sc
        if best is None or score < LOOSE:
            unmatched.append(ln["desc"])
            if ln.get("amount") is not None:
                other.append({"desc": ln["desc"],
                              "amount": f"{_c2(Decimal(str(ln['amount']))):.2f}"})
            continue
        prices[best["id"]] = f"{_c2(Decimal(str(ln['amount']))):.2f}"
        if ln.get("src_amount") or ln.get("src"):
            src_rows[best["id"]] = ln.get("src_amount") or ln["src"]
        # a line the AI read (accepted by a person) stays yellow: it is
        # priced, and still to be checked against the quote
        (matched if score >= MATCH and not ln.get("ai")
         else unclear).append(best["id"])
    excluded = []
    for ex in p.get("exclusions") or []:
        for s in sheet["scope"]:
            if s["id"] not in prices and similar(ex, s["desc"]) >= LOOSE \
                    and s["id"] not in excluded:
                excluded.append(s["id"])
    name = _own_name(sheet["bidders"], p.get("bidder") or "Bidder",
                     p.get("path") or "")
    bidders = [b for b in sheet["bidders"] if b["name"] != name]
    stated = p.get("total")
    bidders.append({"name": name, "kind": "sub", "prices": prices,
                    "other": other,
                    "alternates": list(p.get("alternates") or []),
                    "stated_total": f"{_c2(Decimal(str(stated))):.2f}"
                    if stated is not None else "",
                    "excluded": excluded, "unclear": unclear,
                    # Nov 11: where each value is in the quote file
                    "file": p.get("path") or "",
                    "src": src_rows,
                    "ex_src": list((p.get("sources") or {}).get(
                        "exclusions") or []),
                    "exclusions": list(p.get("exclusions") or []),
                    "inclusions": list(p.get("inclusions") or []),
                    "notes": "; ".join(filter(None, [
                        p.get("check", ""),
                        ("Exclusions: " + "; ".join(p["exclusions"]))
                        if p.get("exclusions") else ""]))[:500]})
    sheet["bidders"] = bidders
    bidday.save(doc, bidday.new_sheet(package, sheet["scope"], bidders))
    return {"bidder": name, "matched": matched, "unclear": unclear,
            "excluded": excluded, "unmatched": unmatched,
            "check": p.get("check", ""), "ocr": p.get("ocr", "")}


def _sheet(doc, package):
    sheet = bidday.load(doc, package)
    if sheet is None:
        raise bidday.BidDayError(f"No package named {package!r}.")
    return sheet


def set_status(doc, package, bidder, row_id, status, amount=None):
    """Change one cell by hand: confirmed, unclear or gap."""
    sheet = _sheet(doc, package)
    # the package or bidder may have been removed in another window
    # (Dec 12 audit C-5): a plain message, not StopIteration
    b = next((x for x in sheet["bidders"] if x.get("name") == bidder), None)
    if b is None:
        raise bidday.BidDayError(f"{bidder!r} isn't a bidder on "
                                 f"{package!r} any more.")
    b.setdefault("unclear", [])
    b.setdefault("excluded", [])
    b.setdefault("prices", {})
    for k in ("excluded", "unclear"):
        if row_id in b[k]:
            b[k].remove(row_id)
    if status == RED:
        b["excluded"].append(row_id)
        b["prices"].pop(row_id, None)
    else:
        if amount is not None:
            b["prices"][row_id] = str(amount)
        if status == YELLOW:
            b["unclear"].append(row_id)
    bidday.save(doc, bidday.new_sheet(package, sheet["scope"],
                                      sheet["bidders"]))


def use_low(doc, package, bidder=None):
    """Our plugs written on the gaps, then the leveled low (or `bidder`)
    goes into the estimate: its total there is its total on the board, a
    lump sum and lines that match no scope row included. Returns
    bidday.apply_quote's result."""
    b = board(doc, package)
    sheet = _sheet(doc, package)
    plugs = {r["id"]: r["plug"] for r in b["rows"] if r["plug"] is not None}
    for s in sheet["scope"]:
        if s["id"] in plugs:
            s["plug"] = f"{_c2(plugs[s['id']]):.2f}"
    bidday.save(doc, bidday.new_sheet(package, sheet["scope"],
                                      sheet["bidders"]))
    return bidday.apply_quote(doc, package, bidder or b["low"] or None,
                              median=False)


# ---- the award into a client proposal (Dec 23) ------------------------------------

def awarded(doc, package):
    """The package's chosen bidder: the one whose quote is in the estimate,
    else the leveled low ("" when there is neither)."""
    sheet = _sheet(doc, package)
    used = (sheet.get("applied") or {}).get("bidder", "")
    if used in [b["name"] for b in sheet["bidders"]]:
        return used
    return board(doc, package)["low"]


def _codes(doc, sheet):
    """{row id: CSI code} from the takeoff group behind each row; a row
    with none (and the package's lump sum) gets the division, when all the
    coded rows are of one."""
    from .. import csi, estimate
    known = {(g["name"], g.get("type", ""), g.get("unit", "")):
             csi.parse_code(g.get("code") or "") or ""
             for g in estimate.lines(doc)}
    out = {}
    for s in sheet["scope"]:
        g = s.get("group") or {}
        out[s["id"]] = known.get((g.get("name"), g.get("type", ""),
                                  g.get("unit", "")), "")
    divs = {c[:2] for c in out.values() if c}
    whole = f"{divs.pop()} 00 00" if len(divs) == 1 else ""
    return {k: v or whole for k, v in out.items()}, whole


def _linked(doc, names):
    """Which of these takeoff groups a linked estimate line prices too."""
    from .. import estimate_lines as EL
    linked = {(ln.get("link") or {}).get("name") for ln in EL.read(doc)}
    return [n for n in names if n in linked]


def _swap_lines(text, old, new, same):
    """`text` without the lines an earlier award put in, plus `new` ones
    not there yet. Returns (text, the lines added)."""
    keep = [ln for ln in str(text or "").splitlines()
            if ln.strip() and ln.strip() not in old]
    added = []
    for n in new:
        if not any(same(n, k) for k in keep + added):
            added.append(n)
    return "\n".join(keep + added), added


def award_to_proposal(doc, package, bidder=None, price_gaps=False,
                      found=None):
    """Generate Client Proposal from Leveled Award: the chosen sub's prices
    into the estimate, and the job's proposal details filled from the board.

    A gap (red cell) is never both priced and excluded: it is left out of
    the price and listed as an exclusion, or with `price_gaps` it is priced
    at our plug and not listed (a gap with no plug is still excluded).
    Exclusions in the sub's own words that touch nothing we took off are
    listed too; one that touches other takeoff is only reported, since
    another trade may be pricing it. The sub's name and cost never go in
    the proposal's wording.

    The award takes the place of our own prices for the board's takeoff
    groups (bidday.replaced_groups), so no work is in the total twice and
    an excluded gap isn't in it at all.

    Terms come from the bid documents' text (`found`, else bidterms.find on
    this PDF), alternates from the quote, unselected until ticked. Doing it
    again, or for another bidder, replaces what this package put in.

    Returns {"bidder", "total", "exclusions", "terms", "alternates",
    "notes": [things to check]}; the details are saved with the job."""
    from .. import bidterms, proposal
    from . import subgaps
    sheet = _sheet(doc, package)
    name = bidder or awarded(doc, package)
    who = next((b for b in sheet["bidders"] if b["name"] == name), None)
    if who is None:
        raise bidday.BidDayError(
            f"{name!r} isn't a bidder on {package!r}." if name else
            "There's no leveled low on this board. Pick the sub to use.")
    b = board(doc, package)
    scope = [r for r in b["rows"] if not r.get("extra")]
    notes, gaps, plugged = [], [], []
    for r in scope:
        c = r["cells"][name]
        if c["status"] == RED:
            (plugged if price_gaps and c["amount"] is not None
             else gaps).append(r)
    codes, whole = _codes(doc, sheet)
    if plugged:                      # as use_low does: our plugs, not the
        plugs = {r["id"]: r["plug"] for r in plugged}  # others' median
        for s in sheet["scope"]:
            if s["id"] in plugs:
                s["plug"] = f"{_c2(plugs[s['id']]):.2f}"
        bidday.save(doc, bidday.new_sheet(package, sheet["scope"],
                                          sheet["bidders"]))
    got = bidday.apply_quote(doc, package, name,
                             left_out=[r["id"] for r in gaps],
                             codes={**codes, "": whole}, median=False)
    groups = [s["group"] for s in sheet["scope"] if s.get("group")]
    bidday.set_extra(doc, package, "replaces", [
        [g["name"], g["type"], g["unit"]] for g in groups])

    data = proposal.read(doc)
    awards = dict(data.get("awards") or {})
    was = awards.get(package) or {}

    exact = [r["desc"] for r in gaps]
    loose = []
    red = {r["desc"] for r in gaps + plugged}
    for f in subgaps.gaps(doc, package):
        if f["bidder"] != name or not f["words"]:
            continue
        words = subgaps.plain(f["words"])
        if f["kind"] == subgaps.NOT_IN_TAKEOFF:
            if not any(similar(words, d) >= LOOSE for d in red):
                loose.append(words)
        elif {i["name"] for i in f["items"]} - red:
            notes.append(f"{name} excludes {f['about']}, and your takeoff "
                         f"has it. Check that it is priced or excluded.")
    text, ex1 = _swap_lines(data.get("exclusions"), was.get("exclusions", []),
                            exact, lambda x, y: _norm(x) == _norm(y))
    data["exclusions"], ex2 = _swap_lines(
        text, [], loose, lambda x, y: similar(x, y) >= MATCH)

    found = bidterms.find(doc) if found is None else found
    data["terms"], terms = _swap_lines(
        data.get("terms"), was.get("terms", []),
        bidterms.proposal_terms(found), lambda x, y: _norm(x) == _norm(y))
    hold = bidterms.hold_days(found)
    if hold and hold > proposal._num(data.get("valid_days"), 30):
        data["valid_days"] = hold
        notes.append(f"The bid documents hold bids for {hold} days, so the "
                     "proposal is now valid that long.")

    old = [a for a in data.get("alternates") or []
           if a.get("package") == package]
    ticked = {(a["desc"], a["cost"]) for a in old if a.get("on")}
    trade = csi_trade(whole)
    alts = []
    for a in who.get("alternates") or []:
        if not a.get("amount"):
            continue
        desc = " ".join(filter(None, [f"No. {a['no']}:" if a.get("no") else
                                      "", a.get("desc")]))
        cost = f"{_c2(Decimal(a['amount'])):.2f}"
        alts.append({"desc": desc, "cost": cost, "trade": trade,
                     "package": package, "bidder": name,
                     "on": (desc, cost) in ticked})
    data["alternates"] = [a for a in data.get("alternates") or []
                          if a.get("package") != package] + alts

    awards[package] = {"bidder": name, "exclusions": ex1 + ex2,
                       "terms": terms}
    data["awards"] = awards
    proposal.write(doc, data)

    if plugged:
        notes.insert(0, "Priced at your plug, not quoted by "
                     f"{name}: " + ", ".join(r["desc"] for r in plugged) +
                     ".")
    if gaps:
        notes.insert(0, "Left out of the price and listed as exclusions: " +
                     ", ".join(r["desc"] for r in gaps) + ".")
    unclear = [r["desc"] for r in scope
               if r["cells"][name]["status"] == YELLOW and
               not r["cells"][name].get("lump")]
    if unclear:
        notes.append("Priced but marked unclear on the board: " +
                     ", ".join(unclear) + ".")
    twice = _linked(doc, [g["name"] for g in groups])
    if terms:
        notes.append("Terms were read from this PDF by pattern. Check each "
                     "against its page.")
    if twice:
        notes.insert(0, "CHECK THE PRICE: linked estimate lines also price " +
                     ", ".join(twice) + ", so the proposal total counts "
                     "that work as well as this package.")
    if alts:
        notes.append(f"{len(alts)} alternate(s) came with the quote. Tick "
                     "the ones to offer on the Alternates tab.")
    return {"bidder": name, "total": got["total"],
            "exclusions": ex1 + ex2, "terms": terms, "alternates": alts,
            "notes": notes}


def csi_trade(code):
    """The trade name estimate lines with this code are priced under."""
    from .. import csi
    t = csi.DIVISIONS.get((code or "")[:2], "")
    return t[:1].upper() + t[1:] if t else "General"


def source_of(doc, package, bidder, row_id=None, exclusion=None):
    """Where a price (by scope row) or an exclusion (by its wording) is in
    that bidder's quote file: {"file", "page", "rect"} or None."""
    sheet = bidday.load(doc, package) or {}
    b = next((x for x in sheet.get("bidders") or []
              if x["name"] == bidder), None)
    if b is None or not b.get("file"):
        return None
    src = None
    if row_id is not None:
        src = (b.get("src") or {}).get(str(row_id))
    elif exclusion is not None:
        names = [t.strip().lower() for t in b.get("exclusions") or []]
        want = str(exclusion).strip().lower()
        lst = b.get("ex_src") or []
        if want in names and names.index(want) < len(lst):
            src = lst[names.index(want)]
    if not src:
        return None
    return {"file": b["file"], "page": src["page"], "rect": src["rect"]}
