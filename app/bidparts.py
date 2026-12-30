"""Base Bid & Alternates (Dec 29, gap 28 of the auto takeoff comparison):
the takeoff split into the base bid and each alternate the bid form asks
for, priced, and carried to the proposal and the bid form.

Bid Prep reads the alternates and the bid form gets their prices, but the
takeoff wasn't tagged by alternate: an add alternate's work was in the
base bid's quantities, and its price was typed by hand. Here:

* The alternates come from the bid form or the spec (Alternate No. 1 -
  Add standing seam roof; Deduct Alternate 2: ...), read with Bid Prep's
  own wording rules, or typed.
* Each measurement goes in one part of the bid, the first of:
    a markup tagged to an alternate (Tag Selected Markups);
    a Takeoff Area named for the alternate ("Alternate 1", "Alt 1", "Add
      Alt #1" or its description) - the measurement's middle is in it;
    a takeoff item tagged to an alternate (all of it);
    a sheet tagged to an alternate (all of it - an alternate's own plan);
    else the base bid.
* Find Alternates on the Drawings reads the notes that mark alternate work
  on the plans ("ADD ALTERNATE #1", "BID ALT. 2 - CANOPY") and proposes a
  Takeoff Area round the cloud or box the note is in, or the whole sheet
  when the sheet itself is an alternate's.
* An add alternate's work is left out of the base bid's totals (estimate,
  proposal, exports) unless that is turned off; a deduct alternate's work
  stays in the base bid and its price is the deduction.
* Each alternate's cost is its quantities at the estimate's own prices
  (unit cost, waste, multiplier), and the client's price has the bid's
  markups (proposal.alternate_price). Send to Proposal puts them on the
  proposal's Alternates; the bid form's alternate blanks are filled from
  them.

Saved in the PDF (quantisheet_bidparts.json). No Qt (bidparts_ui.py; the
web build: app/webapi_parts.py). Nothing is sent anywhere.
"""
import json
import logging
import re

import fitz

from . import embfiles
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)
FILE = "quantisheet_bidparts.json"
BASE = "base"
BASE_NAME = "Base bid"

_ALT_NAME = re.compile(
    r"^\s*(?:(?:add(?:itive)?|deduct(?:ive)?|bid)\s+)?alt(?:ernate)?\.?\s*"
    r"(?:no\.?|number|#)?\s*([A-Z]?\d{1,2}[A-Z]?|[A-Z])\b", re.I)
# a note on a drawing that marks alternate work
_ALT_NOTE = re.compile(
    r"\b((?:add(?:itive)?|deduct(?:ive)?|bid)\s+)?alt(?:ernate)?\.?\s*"
    r"(?:no\.?|number|#)\s*([A-Z]?\d{1,2}[A-Z]?|[A-Z])\b|"
    r"\b((?:add(?:itive)?|deduct(?:ive)?|bid)\s+)alt(?:ernate)?\.?\s*"
    r"([A-Z]?\d{1,2}[A-Z]?|[A-Z])\b|"
    r"\balternate\s+(\d{1,2})\b", re.I)


# ------------------------------------------------------------- saved data
def read(doc):
    """{"alternates": [{"no", "kind", "desc"}], "sheets": {page: no},
    "items": {item name: no}, "marks": {mark key: no}, "keep_out"}."""
    d = {"alternates": [], "sheets": {}, "items": {}, "marks": {},
         "keep_out": True}
    try:
        if FILE in embfiles.names(doc):
            s = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
            if isinstance(s, dict):
                d["alternates"] = [clean_alt(a) for a in
                                   s.get("alternates") or []
                                   if isinstance(a, dict) and a.get("no")]
                for k in ("sheets", "items", "marks"):
                    v = s.get(k)
                    if isinstance(v, dict):
                        d[k] = {str(a): str(b) for a, b in v.items()}
                d["keep_out"] = bool(s.get("keep_out", True))
    except Exception:                                     # noqa: BLE001
        log.warning("base bid and alternates not read", exc_info=True)
    return d


def write(doc, data):
    nos = {a["no"] for a in data.get("alternates") or []}
    out = {"alternates": [clean_alt(a) for a in data.get("alternates")
                          or []],
           "keep_out": bool(data.get("keep_out", True))}
    for k in ("sheets", "items", "marks"):
        out[k] = {str(a): str(b) for a, b in (data.get(k) or {}).items()
                  if str(b) in nos}
    embfiles.put(doc, FILE, json.dumps(out).encode("utf-8"),
                 "QuantiSheet base bid and alternates")


def clean_alt(a):
    no = str(a.get("no") or "").strip().upper()[:6]
    kind = str(a.get("kind") or "").strip().lower()
    kind = "deduct" if kind.startswith("deduct") else \
        "add" if kind.startswith("add") else ""
    out = {"no": no, "kind": kind,
           "desc": " ".join(str(a.get("desc") or "").split())[:160]}
    if isinstance(a.get("page"), int):
        out["page"] = a["page"]                 # where it was read
    return out


def alt_name(a):
    lead = {"add": "Add ", "deduct": "Deduct "}.get(a.get("kind"), "")
    return f"{lead}Alternate {a['no']}"


def part_name(data, no):
    if no in (None, "", BASE):
        return BASE_NAME
    for a in data["alternates"]:
        if a["no"] == no:
            return alt_name(a)
    return f"Alternate {no}"


def is_deduct(data, no):
    return any(a["no"] == no and a["kind"] == "deduct"
               for a in data["alternates"])


# ------------------------------------------------------------- reading
def _flat(text):
    return " ".join(str(text or "").split())


def read_alternates(doc, pages=None):
    """The alternates a bid form or spec in `doc` lists: [{"no", "kind",
    "desc", "page"}], each number once (its fullest wording)."""
    from . import bidprep
    rx = bidprep._NUMBERED["alternates"]
    got = {}
    for pno in range(doc.page_count):
        if pages is not None and pno not in pages:
            continue
        try:
            t = _flat(doc[pno].get_text())
        except Exception:                                 # noqa: BLE001
            continue
        for m in rx.finditer(t):
            kind, no = m.group(1), m.group(2) or m.group(3)
            desc = (m.group(4) or "").strip(" .;:-")
            if not no:
                continue
            no = no.upper()
            if desc and len(re.sub(r"[^A-Za-z]", "", desc)) < 4:
                desc = ""
            if not desc and not m.group(5):
                continue
            if not kind:
                # "Alternate No. 1 - Add standing seam roof"
                k = re.match(r"(add|deduct|omit|delete)\b", desc, re.I)
                kind = k and ("add" if k.group(1).lower() == "add"
                              else "deduct") or ""
            a = clean_alt({"no": no, "kind": kind, "desc": desc})
            old = got.get(no)
            if old is None:
                a["page"] = pno
                got[no] = a
            else:
                # the first wording (the bid form, the spec) stays; a later
                # one only fills in what it left out
                old["kind"] = old["kind"] or a["kind"]
                old["desc"] = old["desc"] or a["desc"]
    def nat(n):
        return [int(x) if x.isdigit() else x for x in
                re.split(r"(\d+)", n)]
    return [got[k] for k in sorted(got, key=nat)]


def match_alt(name, alts):
    """The alternate a Takeoff Area's (or anything's) name is for: its
    number ("Alternate 1", "Alt. #1", "Add Alt 1") or its description."""
    t = _flat(name)
    if not t:
        return None
    m = _ALT_NAME.match(t)
    if m:
        no = m.group(1).upper()
        if any(a["no"] == no for a in alts):
            return no
    low = t.lower()
    for a in alts:
        if a["desc"] and (low == a["desc"].lower() or
                          len(low) >= 8 and low in a["desc"].lower()):
            return a["no"]
    return None


def mark_key(page, ref):
    if isinstance(ref, dict) and isinstance(ref.get("target"), str):
        return ref["target"]
    if isinstance(ref, dict) and ref.get("xref") is not None:
        return f"x{ref['xref']}@{page}"
    return None


# ------------------------------------------------------------- assigning
def assign(doc, items=None, data=None):
    """[(item, part no or BASE, how)] for every measurement that counts in
    totals (all parts)."""
    from . import annotate, takeoffareas
    data = data or read(doc)
    alts = data["alternates"]
    if items is None:
        items = annotate.totals_items(doc, all_parts=True)
    if not alts:
        return [(it, BASE, "") for it in items]
    area_alt = {n: match_alt(n, alts) for n in takeoffareas.names(doc)}
    area_alt = {n: v for n, v in area_alt.items() if v}
    per_page = {}
    out = []
    for it in items:
        pno = it["page"]
        k = mark_key(pno, it.get("ref"))
        if k and k in data["marks"]:
            out.append((it, data["marks"][k], "markup tagged"))
            continue
        if area_alt:
            if pno not in per_page:
                per_page[pno] = [a for a in takeoffareas.on_page(doc, pno)
                                 if a[0] in area_alt]
            areas = per_page[pno]
            if areas:
                pts = takeoffareas._verts(doc[pno], it["ref"]) \
                    if it["type"] != "count" else []
                n = takeoffareas.area_at(areas, takeoffareas.spot(
                    it["type"], pts, it["rect"]))
                if n != takeoffareas.NONE:
                    out.append((it, area_alt[n], f"in area {n}"))
                    continue
        g = it.get("group") or it["type"].title()
        if g in data["items"]:
            out.append((it, data["items"][g], "item tagged"))
            continue
        if str(pno) in data["sheets"]:
            out.append((it, data["sheets"][str(pno)], "sheet tagged"))
            continue
        out.append((it, BASE, ""))
    return out


def base_only(doc, items):
    """totals_items() as the base bid carries them: an add alternate's
    measurements left out (annotate.totals_items calls this when the
    job has alternates and keeps them out)."""
    data = read(doc)
    if not data["alternates"] or not data["keep_out"]:
        return items
    out = []
    for it, no, _how in assign(doc, items, data):
        if no == BASE or is_deduct(data, no):
            out.append(it)
    return out


# ------------------------------------------------------------- quantities
def table(doc, data=None):
    """(parts, lines): parts [(no, name)] base first; lines one per item
    {"item", "type", "unit", "by": {no: qty}} where "by"[BASE] is what
    the base bid carries (a deduct alternate's work included)."""
    data = data or read(doc)
    rows = {}
    for it, no, _how in assign(doc, None, data):
        name = it.get("group") or it["type"].title()
        unit = it.get("unit") or ("ea" if it["type"] == "count" else "")
        k = (name, it["type"], unit)
        ln = rows.setdefault(k, {"item": name, "type": it["type"],
                                 "unit": unit, "by": {}})
        v = float(it["value"])
        ln["by"][no] = ln["by"].get(no, 0.0) + v
        if no != BASE and is_deduct(data, no):
            ln["by"][BASE] = ln["by"].get(BASE, 0.0) + v
    parts = [(BASE, BASE_NAME)] + [(a["no"], alt_name(a))
                                   for a in data["alternates"]]
    return parts, sorted(rows.values(), key=lambda r: (r["item"].lower(),
                                                       r["type"]))


def costs(doc, data=None, lines=None):
    """{no: {"cost", "lines": [(item, qty, unit, cost)], "unpriced": [item]}}
    for each alternate: its quantities at the estimate's prices. A deduct
    alternate's cost is negative."""
    from . import estimate, dmoney, rounding
    data = data or read(doc)
    if lines is None:
        _parts, lines = table(doc, data)
    prices = estimate.read_prices(doc)
    out = {a["no"]: {"cost": 0.0, "lines": [], "unpriced": []}
           for a in data["alternates"]}
    for ln in lines:
        p = prices.get(estimate.key_of(ln["item"], ln["type"], ln["unit"]),
                       {})
        uc = estimate._num(p.get("unit_cost"), 0.0)
        waste = estimate._num(p.get("waste"), 0.0)
        mult = estimate._num(p.get("multiplier"), 1.0)
        for no, q in ln["by"].items():
            if no == BASE or no not in out:
                continue
            if not uc:
                out[no]["unpriced"].append(ln["item"])
                continue
            adj = rounding.qty(dmoney.D(q) * (1 + dmoney.D(waste) / 100) *
                               dmoney.D(mult))
            c = float(dmoney.cents(rounding.money_qty(adj) *
                                   dmoney.D(uc)))
            out[no]["lines"].append((ln["item"], q, ln["unit"], c))
            out[no]["cost"] += c
    for no, v in out.items():
        v["cost"] = _c2(-v["cost"] if is_deduct(data, no) else v["cost"]) + 0.0
    return out


def to_proposal(doc, data=None):
    """Put each alternate with its cost on the proposal's Alternates (a
    line it put there before is updated, the person's own lines kept).
    Returns the proposal's alternates."""
    from . import proposal
    data = data or read(doc)
    cs = costs(doc, data)
    p = proposal.read(doc)
    old = {a.get("bidpart"): a for a in p.get("alternates") or []
           if a.get("bidpart")}
    mine = []
    for a in data["alternates"]:
        prev = old.get(a["no"], {})
        mine.append({"desc": f"{alt_name(a)}: {a['desc']}" if a["desc"]
                     else alt_name(a),
                     "cost": cs[a["no"]]["cost"],
                     "trade": prev.get("trade") or "General",
                     "on": prev.get("on", True), "bidpart": a["no"]})
    keep = [a for a in p.get("alternates") or [] if not a.get("bidpart")]
    p["alternates"] = mine + keep
    proposal.write(doc, p)
    return p["alternates"]


def bid_form_amounts(doc, data=None):
    """{alternate number: the client's price} for the bid form's alternate
    blanks (numbered alternates only)."""
    from . import proposal
    data = data or read(doc)
    p = proposal.read(doc)
    cs = costs(doc, data)
    out = {}
    for a in data["alternates"]:
        c = cs[a["no"]]["cost"]
        if a["no"].isdigit() and c:
            # the form's "Deduct Alternate 2: $____" takes the amount
            out[int(a["no"])] = abs(float(proposal.alternate_price(p, c)))
    return out


# ------------------------------------------------------------- the drawings
def _lines(page):
    """[(text, Rect, size)] for each text line on the sheet."""
    out = []
    try:
        d = page.get_text("dict")
    except Exception:                                     # noqa: BLE001
        return out
    for b in d.get("blocks", []):
        for ln in b.get("lines", []):
            spans = ln.get("spans", [])
            t = "".join(s.get("text", "") for s in spans)
            if t.strip():
                out.append((_flat(t), fitz.Rect(ln["bbox"]),
                            max((s.get("size", 0) for s in spans),
                                default=0)))
    return out


def _enclosure(page, r, drawings=None):
    """The smallest drawn box or cloud round a note: bigger than the note,
    smaller than 60% of the sheet."""
    best = None
    pa = abs(page.rect)
    for d in drawings if drawings is not None else page.get_drawings():
        b = fitz.Rect(d.get("rect"))
        if b.contains(r) and abs(b) >= 6 * max(abs(r), 1) and \
                abs(b) <= 0.6 * pa and b.width > r.width + 20 and \
                b.height > r.height + 20:
            if best is None or abs(b) < abs(best):
                best = b
    return best


def find_on_drawings(doc, alts=None, skip=()):
    """Notes on the plans that mark alternate work: [{"page", "no",
    "text", "rect", "kind": "area" | "sheet" | "note", "box"}]. "area":
    a Takeoff Area round the box or cloud the note is in; "sheet": the
    sheet itself is the alternate's (its title says so); "note": only the
    note - draw the area by hand."""
    alts = alts if alts is not None else read(doc)["alternates"]
    nos = {a["no"] for a in alts}
    out = []
    for pno in range(doc.page_count):
        if pno in skip:
            continue
        page = doc[pno]
        lines = _lines(page)
        if not lines or len(lines) > 2500:
            continue
        # a spec or bid form page (long sentences) is not a drawing
        long_ = sum(1 for t, _r, _s in lines if len(t.split()) > 14)
        if long_ > 12:
            continue
        sizes = sorted(s for _t, _r, s in lines)
        big = sizes[int(len(sizes) * 0.9)] if sizes else 0
        drawings = None
        seen = set()
        for t, r, size in lines:
            if len(t.split()) > 14:
                continue
            for m in _ALT_NOTE.finditer(t):
                no = (m.group(2) or m.group(4) or m.group(5) or "").upper()
                kind = (m.group(1) or m.group(3) or "").strip()
                if not no or (nos and no not in nos):
                    continue
                if (no, pno) in seen:
                    continue
                hit = {"page": pno, "no": no, "text": t[:120],
                       "rect": list(r), "word": kind.lower()}
                if size > 0 and size >= big and re.search(
                        r"\bPLANS?\b|\bELEVATIONS?\b|\bDETAILS?\b|"
                        r"\bSHEET\b", t, re.I):
                    hit["kind"] = "sheet"
                    hit["box"] = list(page.rect)
                else:
                    if drawings is None:
                        try:
                            drawings = page.get_drawings()
                        except Exception:                 # noqa: BLE001
                            drawings = []
                    box = _enclosure(page, r, drawings)
                    hit["kind"] = "area" if box else "note"
                    hit["box"] = list(box) if box else list(r)
                seen.add((no, pno))
                out.append(hit)
    return out


def suggestion_marks(doc, hits, data=None):
    """(marks, sheets): the Takeoff Area marks for the "area" hits, and
    {page: no} for the "sheet" ones (saved with save_sheets)."""
    from . import takeoffareas
    data = data or read(doc)
    marks, sheets = [], {}
    for h in hits:
        name = part_name(data, h["no"])
        if h["kind"] == "area":
            marks.append(takeoffareas.mark(h["page"], h["box"], name))
        elif h["kind"] == "sheet":
            sheets[h["page"]] = h["no"]
    return marks, sheets


def save_tags(doc, sheets=None, items=None, marks=None):
    """Tag sheets {page: no}, items {name: no} or markups {key: no} (no
    None or BASE: back to the base bid)."""
    data = read(doc)
    for k, v in (("sheets", sheets), ("items", items), ("marks", marks)):
        for a, b in (v or {}).items():
            a = str(a)
            if b in (None, "", BASE):
                data[k].pop(a, None)
            else:
                data[k][a] = str(b)
    write(doc, data)
    return data


# ------------------------------------------------------------- export
def rows_for_export(doc, data=None):
    data = data or read(doc)
    parts, lines = table(doc, data)
    cs = costs(doc, data, lines)
    head = ["Item", "Unit"] + [n for _no, n in parts]
    rows = [head]
    for ln in lines:
        rows.append([ln["item"], ln["unit"]] +
                    [_q(ln["by"].get(no), ln["type"]) for no, _n in parts])
    rows.append([])
    rows.append(["Cost at the estimate's prices", ""] + [""] +
                [cs[no]["cost"] for no, _n in parts[1:]])
    for a in data["alternates"]:
        if a["desc"]:
            rows.append([alt_name(a), a["desc"]])
    return rows


def _q(v, kind):
    if v is None:
        return None
    return round(v) if kind == "count" else _c2(v)
