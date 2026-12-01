"""Revision Quantity Tracker (Dec 1, Jon): when a new plan set or addendum
comes in, line it up against the old sheets, find what changed, and show
each sheet's takeoff quantity difference and its dollar impact -

    A-201: +42 LF Wall Type A, -1 EA Door, +$3,180

What's already there: overlay.compare pairs and aligns the sheets and
finds the changed areas; addendum_summary says which sheets changed;
revisions.py logs the bid before and after a revision and carries the
takeoff across, flagged for re-measure. None of them says by how much a
sheet's quantities moved until somebody re-measures. This does:

* every sheet pair is compared (overlay.compare); a sheet with no change
  is listed as such and not measured again;
* a changed, new or removed sheet is measured on both sides. When both
  versions already carry their own measured takeoff (the newer one
  re-measured, nothing on it still flagged "Check - drawing revised"),
  those are compared ("measured"). Otherwise AI Takeoff takes off the
  old and the new version of that sheet the same way and those are
  compared ("AI Takeoff, both sets"), so the difference is like for
  like even before anyone re-measures;
* each quantity that moved is priced at the job's own rate for it (the
  estimate's cost per unit of that takeoff group: its plain unit cost,
  the cost lines linked to it, or the assembly of that name), with the
  job's overhead and profit, so the dollars are bid price. A quantity
  the estimate doesn't price says "not priced" - never a guess.

    track(old, new, rates=..., progress=...) -> report
    line(sheet_row) -> "A-201: +42 LF Wall, -1 EA Door, +$3,180"
    export_xlsx(report, path)

Pure Python apart from the measuring (overlay / AI Takeoff, PyMuPDF);
the arithmetic is in diff() and is tested on its own.
"""
import logging
from decimal import Decimal

from . import dmoney

log = logging.getLogger(__name__)

Z = Decimal("0")
UNITS = {"ft": "LF", "lf": "LF", "lin ft": "LF", "feet": "LF",
         "sq ft": "SF", "sf": "SF", "ft2": "SF", "ft²": "SF",
         "sq. ft.": "SF", "ea": "EA", "each": "EA", "count": "EA",
         "cy": "CY", "cu yd": "CY", "yd3": "CY", "sy": "SY", "sq yd": "SY",
         "lb": "LB", "lbs": "LB", "ton": "TON", "tons": "TON"}
NOISE = 1e-6


def unit_of(u):
    s = str(u or "").strip()
    return UNITS.get(s.lower(), s.upper() if len(s) <= 4 else s)


def key(name, unit):
    return (" ".join(str(name or "").split()).lower(), unit_of(unit))


# ---- quantities of one sheet ----------------------------------------------

def flat(t):
    """aitakeoff.totals() as {(name, unit): qty} - the taken-off
    quantities only (pending and existing work left out, as in every
    other total)."""
    out = {}

    def add(n, u, v):
        if isinstance(v, (int, float)) and v:
            k = (str(n), unit_of(u))
            out[k] = out.get(k, 0.0) + float(v)

    if t.get("rooms_sf"):
        add("Rooms", "SF", t["rooms_sf"])
    for n, v in (t.get("pipe") or {}).items():
        add(n, "LF", v)
    for n, v in (t.get("ducts") or {}).items():
        add(n, "LF", v)
    for key_ in ("structures", "devices", "steel", "schedules"):
        for n, v in (t.get(key_) or {}).items():
            add(n, "EA", v)
    for key_ in ("quantities", "finishes", "walls"):
        for (n, u), v in (t.get(key_) or {}).items():
            add(n, u, v)
    return out


def ai_sheet(doc, page, time_limit=None):
    """AI Takeoff of one page: ({(name, unit): qty}, why-not or "")."""
    from . import aitakeoff
    try:
        rows = [r for r in aitakeoff.plan_set(doc) if r["page"] == page]
    except Exception:                                     # noqa: BLE001
        log.warning("plan_set failed on page %s", page, exc_info=True)
        return {}, "the sheet could not be read"
    if not rows:
        return {}, "the sheet could not be read"
    if not rows[0].get("engines"):
        kind = rows[0].get("kind") or "sheet"
        return {}, f"not a sheet AI Takeoff measures ({kind})"
    try:
        res = aitakeoff.run(doc, rows, sheet_time_limit=time_limit)
    except Exception:                                     # noqa: BLE001
        log.warning("AI Takeoff failed on page %s", page, exc_info=True)
        return {}, "AI Takeoff could not measure it"
    why = ""
    if any(sh.get("scale_review") for sh in res["sheets"].values()):
        why = "scale to check - lengths and areas left out"
    return flat(aitakeoff.totals(res)), why


def measured_sheet(doc, page):
    """The measured takeoff on one page: {(group, unit): qty}."""
    from . import annotate
    out = {}
    for it in annotate.totals_items(doc):
        if it.get("page") != page:
            continue
        k = (it.get("group") or str(it.get("type") or "").title(),
             unit_of(it.get("unit")))
        out[k] = out.get(k, 0.0) + float(it.get("value") or 0)
    return out


def flagged_pages(doc):
    """Pages that still carry takeoff flagged "Check - drawing revised"."""
    pages = set()
    for pno, page in enumerate(doc):
        from . import annotate
        for a in annotate.iter_annots(page) or []:
            subj = (a.info or {}).get("subject", "")
            if subj.startswith(annotate.TAKEOFF + ":") and \
                    annotate.status_of(doc, a) == annotate.REVISED:
                pages.add(pno)
                break
    return pages


# ---- the job's rates -------------------------------------------------------

def markup_pct(doc):
    try:
        from . import proposal
        data = proposal.read(doc)
        oh = dmoney.D(data.get("overhead") or 0)
        pr = dmoney.D(data.get("profit") or 0)
        return ((1 + oh / 100) * (1 + pr / 100) - 1) * 100
    except Exception:                                     # noqa: BLE001
        return Z


def rates(doc):
    """{(name, unit): Decimal bid price per unit} from the job's estimate.
    A takeoff group's plain unit cost, plus every cost line linked to the
    group (its total over the group's quantity), plus an assembly of the
    same name; then overhead and profit."""
    from .estimating import costlink, items
    try:
        est = items.collect(doc)
    except Exception:                                     # noqa: BLE001
        log.warning("estimate unavailable", exc_info=True)
        return {}
    gq = {}
    try:
        for g in costlink.groups(doc):
            gq[(g["name"], g["type"], g["unit"])] = dmoney.D(g["quantity"])
    except Exception:                                     # noqa: BLE001
        pass
    per = {}

    def add(k, total, qty):
        qty = dmoney.D(qty)
        if qty and total:
            per[k] = per.get(k, Z) + dmoney.D(total) / qty

    for it in est["items"]:
        if it["kind"] == "takeoff" and it.get("group"):
            n, _t, u = it["group"]
            add(key(n, u), it["total"], it.get("net_qty") or it["qty"])
        elif it["kind"] == "line" and it.get("link"):
            ln = it["link"]
            g = (ln.get("name"), ln.get("type"), ln.get("unit"))
            add(key(g[0], g[2]), it["total"], gq.get(g) or 0)
        elif it["kind"] == "assembly":
            add(key(it["desc"], it["unit"]), it["total"], it["qty"])
    up = 1 + dmoney.D(markup_pct(doc)) / 100
    return {k: v * up for k, v in per.items()}


# ---- the difference --------------------------------------------------------

def diff(before, after, rate=None):
    """Rows for what moved between two {(name, unit): qty}: [{name, unit,
    before, after, change, rate (Decimal or None), dollars (Decimal or
    None)}], biggest dollars first, then biggest change. A name in a
    different case or spacing on the two sides is the same quantity."""
    rate = rate or {}
    merged = {}
    for side, q in (("before", before), ("after", after)):
        for (n, u), v in (q or {}).items():
            k = key(n, u)
            row = merged.setdefault(k, {"name": str(n), "unit": k[1],
                                        "before": 0.0, "after": 0.0})
            row[side] += float(v or 0)
    rows = []
    for k, r in merged.items():
        ch = r["after"] - r["before"]
        if abs(ch) <= NOISE * max(1.0, abs(r["before"])):
            continue
        rt = rate.get(k)
        r["change"] = ch
        r["rate"] = rt
        r["dollars"] = dmoney.cents(dmoney.D(ch) * rt) if rt is not None \
            else None
        rows.append(r)
    rows.sort(key=lambda r: (-(abs(r["dollars"]) if r["dollars"] is not None
                               else Z), -abs(r["change"]), r["name"]))
    return rows


def _qty(v, unit):
    a = abs(v)
    if unit == "EA" or abs(a - int(a + 0.5)) < 0.05 and a >= 10:
        s = f"{int(a + 0.5):,}"
    else:
        s = f"{a:,.1f}".rstrip("0").rstrip(".")
    return ("+" if v > 0 else "-") + s


def money(d):
    """+$3,180 / -$412 (whole dollars, half up)."""
    whole = dmoney.D(d).quantize(Decimal("1"), rounding="ROUND_HALF_UP")
    return ("+" if whole >= 0 else "-") + f"${abs(whole):,}"


def line(row):
    """One sheet as a sentence: "A-201: +42 LF Wall, -1 EA Door, +$3,180"."""
    name = row.get("sheet") or f"page {row.get('page', 0) + 1}"
    if row["status"] == "same":
        return f"{name}: no change"
    bits = [f"{_qty(r['change'], r['unit'])} {r['unit']} {r['name']}"
            for r in row["rows"]]
    if not bits:
        why = row.get("why") or "no quantity moved"
        if row.get("measured") is False:
            why = "not measured - " + why + " (not in the total)"
        head = {"new": "new sheet", "removed": "removed"}.get(row["status"])
        return f"{name}: " + (f"{head} - " if head else "") + why
    if row["dollars"] is not None:
        bits.append(money(row["dollars"]) +
                    ("" if row["priced_all"] else " (part not priced)"))
    else:
        bits.append("not priced")
    head = {"new": " (new sheet)", "removed": " (removed)"}.get(
        row["status"], "")
    return f"{name}{head}: " + ", ".join(bits)


def sheet_row(pair, before, after, rate, source, why=""):
    rows = diff(before, after, rate)
    priced = [r["dollars"] for r in rows if r["dollars"] is not None]
    return {"sheet": pair.get("sheet") or "", "old": pair.get("old"),
            "new": pair.get("new"), "status": pair["status"],
            "changed_pct": pair.get("changed_pct", 0.0), "source": source,
            "why": why, "rows": rows,
            "dollars": sum(priced, Z) if priced else None,
            "priced_all": len(priced) == len(rows)}


def status_of(r):
    if r.get("old") is None:
        return "new"
    if r.get("new") is None:
        return "removed"
    return "changed" if r.get("changes") else "same"


def track(old, new, rate=None, progress=None, compare=None,
          measure_ai=None, measure_own=None, time_limit=None):
    """Compare two sets sheet by sheet. `old` is the job (its estimate
    prices the change unless `rate` is given), `new` the newer set or
    addendum. Returns {"sheets": [sheet row], "dollars": Decimal,
    "unpriced": n quantities with no rate, "changed": n, "same": n,
    "stopped": bool}. `progress(step, steps, text)` may return True to
    stop."""
    if compare is None:
        from . import overlay
        compare = overlay.compare
    measure_ai = measure_ai or (lambda d, p: ai_sheet(d, p, time_limit))
    measure_own = measure_own or measured_sheet
    rate = rates(old) if rate is None else rate
    pairs = compare(old, new)
    todo = [p for p in pairs if status_of(p) != "same"]
    steps = max(1, len(todo))
    flagged = flagged_pages(new) if todo else set()
    out, stopped, k = [], False, 0
    for p in pairs:
        p = dict(p, status=status_of(p))
        if p["status"] == "same":
            out.append(sheet_row(p, {}, {}, rate, "no change"))
            continue
        if progress and progress(k, steps, p.get("sheet") or ""):
            stopped = True
            break
        k += 1
        i, j = p.get("old"), p.get("new")
        own_b = measure_own(old, i) if i is not None else {}
        own_a = measure_own(new, j) if j is not None else {}
        if (own_b or i is None) and (own_a or j is None) and \
                (j is None or j not in flagged) and (own_b or own_a):
            out.append(sheet_row(p, own_b, own_a, rate, "measured"))
            continue
        why = []
        b, wb = measure_ai(old, i) if i is not None else ({}, "")
        a, wa = measure_ai(new, j) if j is not None else ({}, "")
        for w in (wb, wa):
            if w and w not in why:
                why.append(w)
        if why:
            # one side (or both) couldn't be measured, or only in part:
            # a difference would be the whole of the other side - the
            # sheet is listed as not measured, never priced (Chief's B3)
            row = sheet_row(p, {}, {}, rate, "not measured", "; ".join(why))
            row["measured"] = False
            out.append(row)
            continue
        out.append(sheet_row(p, b, a, rate, "AI Takeoff, both sets"))
    priced = [s["dollars"] for s in out if s["dollars"] is not None]
    return {"sheets": out, "dollars": sum(priced, Z),
            "unpriced": sum(1 for s in out for r in s["rows"]
                            if r["dollars"] is None),
            "changed": sum(1 for s in out if s["status"] != "same"),
            "same": sum(1 for s in out if s["status"] == "same"),
            "stopped": stopped,
            "unmeasured": sum(1 for s in out if s.get("measured") is False)}


def summary(report):
    n = report["changed"]
    head = (f"{n} sheet{'s' if n != 1 else ''} changed, "
            f"{report['same']} unchanged. Bid price change: "
            f"{money(report['dollars'])}")
    u = report.get("unmeasured", 0)
    if u:
        head += (f" - INCOMPLETE: {u} of the {n} changed sheet"
                 f"{'s' if n != 1 else ''} could not be measured and "
                 f"{'are' if u != 1 else 'is'} not in this total")
    if report["unpriced"]:
        head += (f" ({report['unpriced']} quantit"
                 f"{'ies' if report['unpriced'] != 1 else 'y'} not priced "
                 "in the estimate)")
    if report.get("stopped"):
        head += " - stopped before the end"
    return head + "."


def export_xlsx(report, path):
    """Sheet, change, quantity before/after/change, unit, rate, dollars."""
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Revision quantities"
    ws.append([summary(report)])
    ws.append([])
    head = ["Sheet", "Change", "Measured by", "Quantity", "Unit", "Before",
            "After", "Change", "Rate", "Bid price change"]
    ws.append(head)
    for c in ws[3]:
        c.font = Font(bold=True)

    def safe(v):
        s = str(v)
        return "'" + s if s[:1] in "=+-@" else s

    for s in report["sheets"]:
        if s["status"] == "same":
            continue
        if not s["rows"]:
            ws.append([safe(s["sheet"]), s["status"], s["source"],
                       safe(s["why"] or "no quantity moved")])
            continue
        for r in s["rows"]:
            ws.append([safe(s["sheet"]), s["status"], s["source"],
                       safe(r["name"]), r["unit"], r["before"], r["after"],
                       r["change"],
                       float(r["rate"]) if r["rate"] is not None else
                       "not priced",
                       float(r["dollars"]) if r["dollars"] is not None else
                       ""])
    for col, w in zip("ABCDEFGHIJ", (12, 10, 20, 34, 6, 12, 12, 12, 12, 16)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=4):
        for c in row[5:8]:
            c.number_format = "#,##0.0"
        row[8].number_format = "$#,##0.00"
        row[9].number_format = "$#,##0;-$#,##0"
    wb.save(path)
    return path
