"""Where every estimate number came from, and how sure it is (gap 11,
Dec 29, the auto takeoff comparison).

Every priced line of the estimate (estimate_export.collect: assemblies,
priced takeoff groups, added lines) and every measured-but-unpriced
takeoff group gets:

  basis       where its QUANTITY came from: "measured" (drawn on the
              sheets), "note" (worked out from notes and schedules: AI
              Takeoff's worked-out quantities), "quote" (a sub or supplier
              quote), "allowance" (an allowance, plug or placeholder) or
              "typed" (typed on the line, not measured);
  status      "confirmed", "assumed" or "open";
  rule        the measuring rule it follows ("walls on centreline",
              "rooms to inside wall faces") - written by AI Takeoff
              (thread "Make AI takeoff ask and double-check"), or typed;
  ref         the sheet or spec page it came from;
  assumption  the sentence that goes on the assumptions list;
  by          "ai" or "user" (who set the rule / record);
  low_pct, high_pct   this line's own range (ranges.py), when set;
  full_desc   a fuller description for the bill (billreview.py).

What a person sets is kept in the job PDF (embedded file
quantisheet_line_sources.json), so it travels with the drawings; the rest
is worked out from the line each time, so a new line is never blank.

Keys are the ones estimate_export.collect gives its lines:
group_key(name, type, unit) -> "takeoff:<name>|<type>|<unit>",
line_key(id) -> "added:<id>", assembly_key(name) -> "assembly:<name>".

    rows(doc) -> [row]           every line with its money and its source
    summary(doc, rows) -> {...}  counts, dollars by status, allowance share
    assumptions(doc, rows) -> [text]   the list that goes out with the price
    set_fields(doc, key, **fields)     what AI Takeoff and the window call

Pure Python, no Qt.
"""
import json
import logging
from decimal import Decimal

from ..dmoney import c2 as _c2
from .. import dmoney, embfiles

log = logging.getLogger(__name__)

FILE = "quantisheet_line_sources.json"
VERSION = 1
BASES = ("measured", "note", "quote", "allowance", "typed")
BASIS_LABEL = {"measured": "Measured", "note": "From notes",
               "quote": "Quote", "allowance": "Allowance",
               "typed": "Typed quantity"}
STATUSES = ("confirmed", "assumed", "open")
STATUS_LABEL = {"confirmed": "Confirmed", "assumed": "Assumed",
                "open": "Open"}
TEXT_FIELDS = {"rule": 160, "ref": 80, "assumption": 400, "by": 10,
               "full_desc": 300}
MAX_RECORDS = 6000
MAX_GENERAL = 200
MAX_HELD = 500
Z = Decimal("0.00")


# ---- keys -----------------------------------------------------------------

def group_key(name, mtype, unit):
    return f"takeoff:{name}|{mtype}|{unit}"


def line_key(line_id):
    return f"added:{line_id}"


def assembly_key(name):
    return f"assembly:{name}"


# ---- storage --------------------------------------------------------------

def _clean_rec(rec):
    if not isinstance(rec, dict):
        return {}
    out = {}
    b = str(rec.get("basis") or "").strip().lower()
    if b in BASES:
        out["basis"] = b
    s = str(rec.get("status") or "").strip().lower()
    if s in STATUSES:
        out["status"] = s
    for k, n in TEXT_FIELDS.items():
        v = " ".join(str(rec.get(k) or "").split())[:n]
        if v:
            out[k] = v
    for k in ("low_pct", "high_pct"):
        v = rec.get(k)
        if v in (None, "") or isinstance(v, bool):
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if 0 <= f <= 500:
            out[k] = round(f, 3)
    if rec.get("aid") is True:
        out["aid"] = True
    return out


def read(doc):
    """{"lines": {key: record}, "general": [text]} (cleaned)."""
    blank = {"lines": {}, "general": [], "held": []}
    try:
        if doc is None or FILE not in embfiles.names(doc):
            return blank
        data = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the line sources", exc_info=True)
        return blank
    if not isinstance(data, dict):
        return blank
    lines = {}
    raw = data.get("lines")
    if isinstance(raw, dict):
        for k, v in list(raw.items())[:MAX_RECORDS]:
            rec = _clean_rec(v)
            if rec and isinstance(k, str):
                lines[k[:400]] = rec
    gen = [" ".join(str(x).split())[:400] for x in data.get("general") or []
           if isinstance(x, str) and x.strip()][:MAX_GENERAL]
    held = [h for h in (_clean_held(x) for x in data.get("held") or [])
            if h][:MAX_HELD]
    return {"lines": lines, "general": gen, "held": held}


def write(doc, store):
    data = {"version": VERSION,
            "lines": {k: _clean_rec(v) for k, v in
                      (store.get("lines") or {}).items() if _clean_rec(v)},
            "general": list(store.get("general") or [])[:MAX_GENERAL],
            "held": [h for h in (_clean_held(x) for x in
                                 store.get("held") or []) if h][:MAX_HELD]}
    embfiles.put(doc, FILE, json.dumps(data).encode("utf-8"),
                 "QuantiSheet estimate line sources")


def get(doc, key):
    return dict(read(doc)["lines"].get(key) or {})


def set_fields(doc, key, **fields):
    """Set fields of one line's record ("" or None clears a field).
    AI Takeoff calls set_fields(doc, group_key(...), rule="...", by="ai").
    Returns the record."""
    store = read(doc)
    rec = dict(store["lines"].get(key) or {})
    for k, v in fields.items():
        if k not in ("basis", "status", "low_pct", "high_pct", "aid") and \
                k not in TEXT_FIELDS:
            raise ValueError(f"unknown field {k!r}")
        if v is None or v == "" or v is False:
            rec.pop(k, None)
        else:
            rec[k] = v
    rec = _clean_rec(rec)
    if rec:
        store["lines"][key] = rec
    else:
        store["lines"].pop(key, None)
    write(doc, store)
    return rec


def set_general(doc, texts):
    """The job's own assumptions, not tied to a line (one per item)."""
    store = read(doc)
    store["general"] = [" ".join(str(t).split())[:400] for t in texts
                        if str(t).strip()][:MAX_GENERAL]
    write(doc, store)
    return store["general"]


# ---- held lines (chief's second pass, Dec 29) ----------------------------
#
# A held line is priced for reference but kept out of the bid total until
# the estimator decides ("retained but excluded from the total"). Holding
# takes it out of every total the same way: an added line moves out of the
# estimate's lines file into this list, whole; a takeoff group's unit cost
# moves here and the group is left at $0 (and off the unpriced list).
# Put Back restores it as it was.

def _clean_held(h):
    if not isinstance(h, dict):
        return None
    kind = h.get("kind")
    out = {"key": str(h.get("key") or "")[:400],
           "reason": " ".join(str(h.get("reason") or "").split())[:300],
           "desc": " ".join(str(h.get("desc") or "").split())[:300]}
    if not out["key"]:
        return None
    if kind == "added" and isinstance(h.get("line"), dict):
        out.update(kind="added", line=dict(h["line"]))
    elif kind == "takeoff" and all(isinstance(h.get(k), str) for k in
                                   ("name", "type", "unit")):
        try:
            uc = float(h.get("unit_cost") or 0)
        except (TypeError, ValueError):
            return None
        out.update(kind="takeoff", name=h["name"][:200], type=h["type"][:40],
                   unit=h["unit"][:20], unit_cost=uc,
                   cost_type=str(h.get("cost_type") or "")[:20])
    else:
        return None
    return out


def hold(doc, key, reason=""):
    """Keep a line out of the bid total, priced for reference. Assemblies
    can't be held (they price from their takeoff): ValueError."""
    from .. import estimate, estimate_lines as EL
    store = read(doc)
    if any(h["key"] == key for h in store["held"]):
        return store["held"]
    if key.startswith("added:"):
        ln = EL.get(doc, key[len("added:"):])
        if ln is None:
            raise ValueError("That line is no longer in the estimate.")
        EL.delete(doc, [ln["id"]])
        store = read(doc)
        store["held"].append({"key": key, "kind": "added", "line": ln,
                              "desc": ln["desc"], "reason": reason})
    elif key.startswith("takeoff:"):
        g = next((g for g in estimate.lines(doc)
                  if group_key(g["name"], g["type"], g["unit"]) == key), None)
        if g is None or not g.get("unit_cost"):
            raise ValueError("Only a priced line can be held.")
        store["held"].append({"key": key, "kind": "takeoff",
                              "name": g["name"], "type": g["type"],
                              "unit": g["unit"], "unit_cost": g["unit_cost"],
                              "cost_type": g.get("cost_type", ""),
                              "desc": g["name"], "reason": reason})
        estimate.set_price(doc, g["name"], g["type"], g["unit"], unit_cost=0)
    else:
        raise ValueError("An assembly line can't be held; hold the takeoff "
                         "it prices or change the assembly.")
    write(doc, store)
    return store["held"]


def put_back(doc, key):
    """A held line back into the estimate, as it was."""
    from .. import estimate, estimate_lines as EL
    store = read(doc)
    h = next((h for h in store["held"] if h["key"] == key), None)
    if h is None:
        return False
    store["held"] = [x for x in store["held"] if x["key"] != key]
    write(doc, store)
    if h["kind"] == "added":
        EL.add(doc, [h["line"]])
    else:
        estimate.set_price(doc, h["name"], h["type"], h["unit"],
                           unit_cost=h["unit_cost"])
    return True


def set_held_reason(doc, key, reason):
    store = read(doc)
    for h in store["held"]:
        if h["key"] == key:
            h["reason"] = reason
    write(doc, store)


def held(doc):
    """[{key, kind, desc, reason, qty, unit, amount (Decimal)}] - what each
    held line would add to the bid today."""
    from .. import estimate, estimate_lines as EL
    out = []
    store = read(doc) if doc is not None else {"held": []}
    groups = None
    for h in store["held"]:
        row = {"key": h["key"], "kind": h["kind"], "desc": h["desc"],
               "reason": h["reason"], "qty": Decimal(0), "unit": "",
               "amount": Z}
        try:
            if h["kind"] == "added":
                p = EL.priced(doc, lines=[EL.clean(h["line"])])[0]
                row.update(qty=p["quantity"], unit=p["unit_label"],
                           amount=p["total"])
            else:
                if groups is None:
                    groups = {group_key(g["name"], g["type"], g["unit"]): g
                              for g in estimate.lines(doc)}
                g = groups.get(h["key"])
                q = dmoney.D(round(g["adjusted"], 4)) if g else Decimal(0)
                row.update(qty=q, unit=h["unit"], amount=dmoney.cents(
                    q * dmoney.D(h["unit_cost"])))
        except Exception:                                 # noqa: BLE001
            log.warning("held line %r not priced", h["key"], exc_info=True)
        out.append(row)
    return out


def held_keys(doc):
    return {h["key"] for h in read(doc)["held"]} if doc is not None \
        else set()


# ---- working a line out ---------------------------------------------------

def _rules_on_markups(doc):
    """{group (name, type, unit): (rule, origin)} from the markups: AI
    Takeoff writes the measuring rule on each mark it draws ("rule" on the
    measurement's extra settings) - read when the line has no record."""
    from .. import annotate
    out = {}
    try:
        items = annotate.totals_items(doc)
    except Exception:                                     # noqa: BLE001
        return out
    for it in items:
        name = it.get("group") or str(it.get("type") or "").title()
        k = (name, str(it.get("type") or ""), str(it.get("unit") or ""))
        ex = it.get("extra") if isinstance(it.get("extra"), dict) else {}
        rule = str(it.get("rule") or ex.get("rule") or "").strip()
        o = out.setdefault(k, ["", set(), set()])
        if rule and not o[0]:
            o[0] = " ".join(rule.split())[:TEXT_FIELDS["rule"]]
        o[1].add(str(it.get("origin") or "manual"))
        try:
            o[2].add(int(it.get("page")) + 1)
        except (TypeError, ValueError):
            pass
    return out


def _sheet_names(doc):
    """{page index: its page label ("A-101")} - labels only, no reading
    of the sheets (that is slow on a big set)."""
    out = {}
    try:
        for i in range(doc.page_count):
            lab = doc[i].get_label()
            if lab:
                out[i] = lab
    except Exception:                                     # noqa: BLE001
        pass
    return out


def _pages_ref(pages, names):
    if not pages:
        return ""
    bits = [names.get(p - 1) or f"p. {p}" for p in sorted(pages)[:4]]
    more = len(pages) - 4
    return ", ".join(bits) + (f" +{more}" if more > 0 else "")


def _auto_basis(src, line, extra):
    """The basis a line has when nobody set one."""
    if src == "added":
        p = extra or {}
        desc = str(p.get("desc") or "").lower()
        note = str(p.get("note") or "").upper()
        source = str(p.get("source") or "").lower()
        if p.get("cost_type") == "Allowance" or desc.startswith(
                "allowance") or "placeholder" in desc or \
                "quick $/sf" in desc or note.startswith(("PLUG", "MISSING")) \
                or " plug" in f" {desc}":
            return "allowance"
        if "quote" in source or "award" in source or "bid day" in source \
                or "leveled" in source:
            return "quote"
        if p.get("link"):
            return "measured"
        return "typed"
    if src == "takeoff":
        if extra and extra.get("type") == "ai":
            return "note"
        return "measured"
    return "measured"                                    # assembly


def _auto_status(basis, total, problem, origins):
    if problem or not total:
        return "open"
    if basis in ("allowance", "typed", "note"):
        return "assumed"
    if origins and origins <= {"ai-accepted"}:
        return "confirmed"
    return "confirmed"


def _money(v):
    return dmoney.cents(v or 0)


def _auto_assumption(row):
    d, q, u = row["desc"], row["qty"], row["unit"]
    qt = f"{dmoney.D(q).normalize():,f}" if q else "0"
    if "." in qt:
        qt = qt.rstrip("0").rstrip(".")
    b, s = row["basis"], row["status"]
    if not row["total"]:
        return f"{d}: {qt} {u} measured, not priced yet.".replace("  ", " ")
    if b == "allowance":
        return f"Allowance of {dmoney.fmt(row['total'])} carried for {d}."
    if b == "typed":
        return (f"{d}: {qt} {u} as typed, not measured from the "
                "drawings.").replace("  ", " ")
    if b == "note":
        ref = f" ({row['ref']})" if row.get("ref") else ""
        return (f"{d}: {qt} {u} worked out from the drawing notes and "
                f"schedules{ref}.").replace("  ", " ")
    if b == "quote":
        return f"{d}: carried at the quote's price."
    if s == "assumed":
        return f"{d}: {qt} {u}, to be confirmed.".replace("  ", " ")
    return ""


def rows(doc):
    """Every line of the estimate with its source:
    [{key, kind ("takeoff" | "added" | "assembly"), desc, code, qty,
    unit, total (Decimal), basis, status, auto_basis, auto_status, rule,
    ref, assumption, by, low_pct, high_pct, full_desc, price_source,
    set (what a person set: {field: value})}] - priced lines first, in
    the estimate's order, then the measured-but-unpriced groups."""
    from .. import estimate, estimate_export, estimate_lines
    if doc is None:
        return []
    store = read(doc)
    recs = store["lines"]
    held_now = {h["key"] for h in store["held"]}
    try:
        groups = {group_key(g["name"], g["type"], g["unit"]): g
                  for g in estimate.lines(doc)}
    except Exception:                                     # noqa: BLE001
        log.warning("takeoff groups left out", exc_info=True)
        groups = {}
    try:
        added = {line_key(p["id"]): p for p in estimate_lines.priced(doc)}
    except Exception:                                     # noqa: BLE001
        added = {}
    marks = _rules_on_markups(doc)
    names = _sheet_names(doc)
    try:
        lines = estimate_export.collect(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("estimate unavailable", exc_info=True)
        lines = []
    out = []
    seen = set()

    def one(key, kind, desc, code, qty, unit, total, price_source="",
            problem="", extra=None, gkey=None):
        rec = recs.get(key) or {}
        m = marks.get(gkey) if gkey else None
        origins = m[1] if m else set()
        basis = _auto_basis(kind, None, extra)
        status = _auto_status(basis, total, problem, origins)
        ref = ""
        if m:
            ref = _pages_ref(m[2], names)
        if not ref and kind == "takeoff" and extra and extra.get("pages"):
            ref = f"p. {extra['pages']}"
        r = {"key": key, "kind": kind, "desc": desc or code or "Line",
             "code": code or "", "qty": dmoney.D(qty or 0),
             "unit": unit or "", "total": _money(total),
             "auto_basis": basis, "auto_status": status,
             "basis": rec.get("basis") or basis,
             "status": rec.get("status") or status,
             "rule": rec.get("rule") or (m[0] if m else ""),
             "ref": rec.get("ref") or ref,
             "by": rec.get("by") or ("ai" if origins and origins & {
                 "ai-accepted", "ai-edited"} else ""),
             "low_pct": rec.get("low_pct"), "high_pct": rec.get("high_pct"),
             "full_desc": rec.get("full_desc", ""),
             "price_source": price_source, "problem": problem,
             "set": dict(rec)}
        if r["status"] == "confirmed" and not r["total"]:
            r["status"] = "open"           # nothing priced can't be sure
        r["assumption"] = rec.get("assumption") or (
            _auto_assumption(r) if r["status"] != "confirmed" else "")
        out.append(r)
        seen.add(key)

    for ln in lines:
        k = ln.get("key") or ""
        if k.startswith("takeoff:"):
            g = groups.get(k)
            gk = (g["name"], g["type"], g["unit"]) if g else None
            one(k, "takeoff", ln["desc"], ln["code"], ln["qty"], ln["unit"],
                ln["total"], ln.get("price_source", ""), extra=g, gkey=gk)
        elif k.startswith("added:"):
            p = added.get(k) or {}
            one(k, "added", ln["desc"], ln["code"], ln["qty"], ln["unit"],
                ln["total"], ln.get("price_source", ""),
                problem=p.get("problem", ""), extra=p)
        else:
            one(k, "assembly", ln["desc"], ln["code"], ln["qty"],
                ln["unit"], ln["total"], ln.get("price_source", ""))
    # measured but not priced: open, $0, still on the list (an open line
    # is the first thing an estimator wants to see)
    try:
        unp = estimate_export.unpriced(doc)
    except Exception:                                     # noqa: BLE001
        unp = []
    unp_names = {u["desc"] for u in unp}
    for k, g in groups.items():
        if k in seen or g["name"] not in unp_names:
            continue
        if recs.get(k, {}).get("aid") or k in held_now:
            continue
        one(k, "takeoff", g["name"], g.get("code", ""),
            round(g.get("adjusted", g.get("quantity")) or 0, 4), g["unit"],
            0, extra=g, gkey=(g["name"], g["type"], g["unit"]))
    # added lines with a quantity but no price
    for k, p in added.items():
        if k in seen or not p["quantity"]:
            continue
        one(k, "added", p["desc"], p["code"], p["quantity"],
            p["unit_label"], 0, problem=p.get("problem", ""), extra=p)
    # each line's share of the total (chief's second pass: the line that
    # drives the bid gets checked first)
    total = sum((r["total"] for r in out), Z)
    for r in out:
        r["share"] = (r["total"] / total * 100).quantize(Decimal("0.1")) \
            if total else Decimal("0.0")
    return out


def biggest(rws, n=3):
    """The lines that drive the bid, largest first."""
    return sorted((r for r in rws if r["total"]), key=lambda r: r["total"],
                  reverse=True)[:n]


def biggest_text(rws):
    top = biggest(rws, 1)
    if not top:
        return ""
    r = top[0]
    return (f"Biggest line: {r['full_desc'] or r['desc']}, {r['share']}% of "
            f"the total - check it first.")


def summary(doc, rws=None):
    """{"count": {status: n}, "amount": {status: Decimal}, "by_basis":
    {basis: Decimal}, "total", "allowance", "allowance_share" (0..100,
    1 place), "assumed_share", "open_count"}."""
    rws = rows(doc) if rws is None else rws
    cnt = {s: 0 for s in STATUSES}
    amt = {s: Z for s in STATUSES}
    by_basis = {b: Z for b in BASES}
    total = Z
    for r in rws:
        cnt[r["status"]] += 1
        amt[r["status"]] += r["total"]
        by_basis[r["basis"]] += r["total"]
        total += r["total"]

    def share(v):
        if not total:
            return Decimal("0.0")
        return (v / total * 100).quantize(Decimal("0.1"))
    return {"count": cnt, "amount": amt, "by_basis": by_basis,
            "total": total, "allowance": by_basis["allowance"],
            "allowance_share": share(by_basis["allowance"]),
            "assumed_share": share(amt["assumed"]),
            "open_count": cnt["open"]}


def share_text(s):
    """'Allowances are 18.2% of the bid ($42,100.00 of $231,400.00).'"""
    if not s["total"]:
        return "Nothing is priced yet."
    if not s["allowance"]:
        return "No allowances: every priced line is measured, quoted or " \
               "typed."
    return (f"Allowances are {s['allowance_share']}% of the bid "
            f"({dmoney.fmt(s['allowance'])} of {dmoney.fmt(s['total'])}).")


def assumptions(doc, rws=None):
    """The assumptions that go out with the price: the job's own, then
    one per line that is assumed or open (its own wording, or worked
    out), then the allowance share."""
    rws = rows(doc) if rws is None else rws
    out = list(read(doc)["general"]) if doc is not None else []
    for r in rws:
        if r["status"] == "confirmed" and not r["set"].get("assumption"):
            continue
        a = r["assumption"]
        if a and a not in out:
            out.append(a)
    s = summary(doc, rws)
    if s["allowance"]:
        out.append(share_text(s))
    if doc is not None:
        try:                      # accessories answered "excluded"
            from . import scopesweep
            out += [a for a in scopesweep.excluded_notes(doc)
                    if a not in out]
        except Exception:                                 # noqa: BLE001
            log.warning("scope sweep notes left out", exc_info=True)
    for h in held(doc) if doc is not None else []:
        out.append(f"Not in the price: {h['desc']} ({dmoney.fmt(h['amount'])})"
                   + (f" - {h['reason']}" if h["reason"] else "") + ".")
    return out


def not_included(doc, rws=None):
    """What the total leaves out, and why (the video notes, Dec 30: "not
    included, so the total isn't misleading"): [{item, amount (Decimal or
    None), why, kind}] - held lines, measured or typed lines with no price
    yet, AI takeoff still waiting for review, measuring aids left out,
    work a person marked by others, and accessories excluded."""
    if doc is None:
        return []
    out = []
    for h in held(doc):
        out.append({"item": h["desc"], "amount": h["amount"], "kind": "held",
                    "why": h["reason"] or "held out of the total"})
    rws = rows(doc) if rws is None else rws
    for r in rws:
        if not r["total"]:
            out.append({"item": r["full_desc"] or r["desc"], "amount": None,
                        "kind": "unpriced", "why": "no price yet"})
    try:
        from .. import annotate
        pend = {}
        for it in annotate.takeoff_items(doc):
            if it.get("pending"):
                n = str(it.get("group") or "") or \
                    str(it.get("type") or "").title()
                pend[n] = pend.get(n, 0) + 1
        for n, c in sorted(pend.items()):
            out.append({"item": n, "amount": None, "kind": "ai review",
                        "why": f"AI takeoff waiting for review ({c} "
                               f"markup{'s' if c != 1 else ''}), not in "
                               "any total until accepted"})
    except Exception:                                     # noqa: BLE001
        log.warning("AI review items left out", exc_info=True)
    try:
        from . import billreview
        for name, _t, unit in billreview.aids(doc):
            out.append({"item": name, "amount": None, "kind": "aid",
                        "why": "measuring aid, left out of totals"})
    except Exception:                                     # noqa: BLE001
        log.warning("measuring aids left out", exc_info=True)
    try:
        from . import scopesweep
        dec, why = scopesweep.decisions(doc), scopesweep.reasons(doc)
        for k, v in sorted(dec.items()):
            if k.startswith("missing:") and v == "not ours":
                out.append({"item": k[len("missing:"):], "amount": None,
                            "kind": "not ours",
                            "why": "on the drawings, not ours (Scope "
                                   "Sweep)"})
            elif k.startswith("needs:") and v == "excluded":
                _n, item, need = (k.split(":", 2) + ["", ""])[:3]
                out.append({"item": f"{need[:1].upper() + need[1:]} for "
                                    f"{item}", "amount": None,
                            "kind": "excluded",
                            "why": why.get(k) or "excluded"})
    except Exception:                                     # noqa: BLE001
        log.warning("scope sweep decisions left out", exc_info=True)
    return out


def not_included_text(items):
    """One line for beside a total ("" when nothing is left out)."""
    if not items:
        return ""
    amt = sum((x["amount"] for x in items if x["amount"]), Z)
    kinds = {}
    for x in items:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    words = {"held": "held", "unpriced": "not priced",
             "ai review": "AI items to review", "aid": "measuring aids",
             "not ours": "not ours", "excluded": "excluded"}
    bits = ", ".join(f"{n} {words.get(k, k)}" for k, n in kinds.items())
    return (f"Not included: {len(items)} item(s) ({bits})"
            + (f", {dmoney.fmt(amt)} held out" if amt else "") + ".")


def export_csv(doc, path, rws=None):
    import csv
    rws = rows(doc) if rws is None else rws
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Item", "Code", "Qty", "Unit", "Amount", "Source",
                    "Status", "Measuring rule", "From", "Assumption"])
        for r in rws:
            w.writerow([r["full_desc"] or r["desc"], r["code"],
                        f"{r['qty']}", r["unit"], f"{_c2(r['total']):.2f}",
                        BASIS_LABEL[r["basis"]], STATUS_LABEL[r["status"]],
                        r["rule"], r["ref"], r["assumption"]])
        w.writerow([])
        w.writerow(["Assumptions"])
        for a in assumptions(doc, rws):
            w.writerow([a])
    return path
