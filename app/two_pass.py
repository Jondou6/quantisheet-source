"""Two independent passes, then the disagreements (gap 14, Dec 29 2026).

In the December videos the most useful thing an AI takeoff handed over
was not the quantities but the list of places two passes disagreed
(85 lines agreed, 17 to check); that list doubles as the RFI list.

Pass A is the AI Takeoff run. Pass B works each quantity out a second
way, from different evidence, wherever QuantiSheet has one:

- rooms: traced again from a picture of the sheet (the scanned-plan
  method: the rendered page, text blanked) instead of from the vector
  linework, and matched to pass A's rooms by place;
- tagged items: the tags counted on the plans against the schedule's own
  QTY column;
- interior walls, floor area and ceilings: the run's cross-checks (wall
  length against half the rooms' perimeters, rooms against the gross
  area, ceilings against the floor) - already two ways;
- civil pipe: the traced line against the stations along it.

    picture_copy(doc, pages) -> fitz document   the sheets as pictures,
                                with their words kept (invisible text)
    second_pass(doc, rows, progress=None, sheet_time_limit=None) -> res_b
    compare(res_a, res_b=None, tol=TOL) -> {"agree": n, "differ": [d],
                                            "checked": n}
        d = {kind, sheet, page, item, a, a_from, b, b_from, unit, off,
             question}
    to_review(res, diffs) -> n   each disagreement into the Review Queue
    rfi_findings(diffs) -> [finding]  in Find RFIs' own format
    write_xlsx(path, result) -> path

Nothing here imports Qt.
"""
import re

from .dmoney import c2 as _c2

TOL = 0.05                 # 5%: two passes within this agree
ROOM_MATCH = 0.5           # outlines overlapping this much are one room
COUNT_TOL = 0              # counts must agree exactly

_QTY_RE = re.compile(r"(\d+)\s+tag\(s\) on the plans, schedule QTY (\d+)")


# ------------------------------------------------------------- pass B
def picture_copy(doc, pages, dpi=150):
    """A copy of `doc` where each page in `pages` is a picture of itself
    with its words laid over invisibly (as a scan with OCR is), so the
    rooms engine traces it from the picture. Other pages are blank."""
    import fitz
    out = fitz.open()
    want = set(pages)
    for pno in range(doc.page_count):
        src = doc[pno]
        page = out.new_page(width=src.rect.width, height=src.rect.height)
        if pno not in want:
            continue
        pix = src.get_pixmap(dpi=dpi, annots=False, alpha=False)
        page.insert_image(page.rect, pixmap=pix)
        m = src.rotation_matrix
        for w in src.get_text("words"):
            r = (fitz.Rect(w[:4]) * m).normalize()
            h = max(2.0, r.height * 0.8)
            try:
                page.insert_text((r.x0, r.y1 - r.height * 0.15), w[4],
                                 fontsize=h, render_mode=3)
            except Exception:                            # noqa: BLE001
                continue
    return out


def second_pass(doc, rows, progress=None, sheet_time_limit=None):
    """Pass B: the sheets pass A traced rooms on, traced again from their
    pictures; and the legend symbols counted again from their vector
    shapes and tags alone (when pass A also matched pictures). Returns an
    AI Takeoff result; res["device_pass"] says how the symbols were
    counted again (or why they weren't)."""
    from . import aitakeoff as ait
    out = {"marks": [], "review": [], "problems": [], "unfinished": [],
           "sheets": {}}
    room_rows = [r for r in rows if "rooms" in (r.get("engines") or ())
                 and r.get("scale")]
    if room_rows:
        work = picture_copy(doc, [r["page"] for r in room_rows])
        try:
            rows_b = [dict(r, engines=["rooms"]) for r in room_rows]
            out = ait.run(work, rows_b, progress, engines=["rooms"],
                          sheet_time_limit=sheet_time_limit)
        finally:
            work.close()
    dev_rows = [r for r in rows if "devices" in (r.get("engines") or ())]
    if not dev_rows:
        out["device_pass"] = None
    elif not ait.picture_count_on():
        # the setting keeps pictures out: no second way to count them
        out["device_pass"] = ("symbols not counted a second way (picture "
                              "matching is off, so pass A used the only "
                              "way)")
    else:
        was = ait.picture_count_on
        ait.picture_count_on = lambda: False
        try:
            rows_d = [dict(r, engines=["devices"]
                           if r in dev_rows else []) for r in rows]
            got = ait.run(doc, rows_d, progress, engines=["devices"])
        finally:
            ait.picture_count_on = was
        for p, sh in (got.get("sheets") or {}).items():
            if sh.get("devices"):
                out.setdefault("sheets", {}).setdefault(p, {})[
                    "devices"] = dict(sh["devices"])
        out["device_pass"] = "vector shapes and tags only"
    return out


# ------------------------------------------------------------ compare
def _rooms(res):
    from . import takeoff_ask as ta
    out = []
    for m in res.get("marks") or ():
        p, kind, pl = m
        meas = pl.get("measure") if isinstance(pl, dict) else None
        if kind != "add_polygon" or not isinstance(meas, dict) or \
                ta._engine(meas) != "rooms":
            continue
        try:
            from shapely.geometry import Polygon
            g = Polygon([(float(x), float(y)) for x, y in pl["pts"]])
            if not g.is_valid:
                g = g.buffer(0)
        except Exception:                                # noqa: BLE001
            continue
        traced = meas.get("value")
        lab = str(pl.get("label") or "")
        mt = re.search(r"traced ([\d,]+)", lab)
        if mt:                     # pass A took the tag's area; use the trace
            traced = float(mt.group(1).replace(",", ""))
        out.append({"page": p, "name": str(meas.get("group") or "Room"),
                    "quote": lab,
                    "value": float(traced or 0),
                    "unit": meas.get("unit") or "sq ft", "geom": g,
                    "used": False})
    return out


def _sheet_of(res, p):
    for key in ("quantities", "review"):
        for x in res.get(key) or ():
            if x.get("page") == p and x.get("sheet"):
                return x["sheet"]
    return f"page {p + 1}" if isinstance(p, int) else "set"


def _off(a, b):
    if not a and not b:
        return 0.0
    base = max(abs(a), abs(b))
    return (b - a) / base if base else 0.0


def _question(item, sheet, a, a_from, b, b_from, unit):
    return (f"{item} on {sheet}: {a:,.0f} {unit} by {a_from}, {b:,.0f} "
            f"{unit} by {b_from}. Which is right?")


def compare(res_a, res_b=None, tol=TOL, sheets=None):
    """Pass A against pass B and the run's own two-way checks."""
    sheets = sheets or {}
    differ, agree = [], 0

    def sheet(p):
        return sheets.get(p) or _sheet_of(res_a, p)

    def add(kind, p, item, a, a_from, b, b_from, unit, question=None,
            quote=""):
        off = _off(a, b) if a is not None and b is not None else None
        differ.append({"kind": kind, "page": p, "sheet": sheet(p),
                       "quote": f"{sheet(p)}: \"{quote}\"" if quote else "",
                       "item": item, "a": a, "a_from": a_from, "b": b,
                       "b_from": b_from, "unit": unit,
                       "off": None if off is None else round(off, 3),
                       "question": question or _question(
                           item, sheet(p), a or 0, a_from, b or 0, b_from,
                           unit)})
    # rooms: vector trace against the picture trace
    try:
        import shapely  # noqa: F401
        can_match = True
    except ImportError:             # outlines can't be matched here
        can_match = False
    if res_b is not None and can_match:
        ra, rb = _rooms(res_a), _rooms(res_b)
        for x in ra:
            best, ov = None, 0.0
            for y in rb:
                if y["used"] or y["page"] != x["page"]:
                    continue
                try:
                    inter = x["geom"].intersection(y["geom"]).area
                except Exception:                        # noqa: BLE001
                    continue
                small = min(x["geom"].area, y["geom"].area) or 1.0
                if inter / small > ov:
                    best, ov = y, inter / small
            if best is None or ov < ROOM_MATCH:
                add("room", x["page"], x["name"], x["value"],
                    "the linework", None, "the picture", x["unit"],
                    f"{x['name']} on {sheet(x['page'])}: traced at "
                    f"{x['value']:,.0f} {x['unit']} from the linework; the "
                    "second pass (from the picture) found no room there. "
                    "Is it a room, and is its outline right?",
                    quote=x["quote"])
                continue
            best["used"] = True
            if abs(_off(x["value"], best["value"])) <= tol:
                agree += 1
            else:
                add("room", x["page"], x["name"], x["value"],
                    "the linework", best["value"], "the picture",
                    x["unit"], quote=x["quote"])
        for y in rb:
            if not y["used"]:
                add("room", y["page"], y["name"], None, "the linework",
                    y["value"], "the picture", y["unit"],
                    f"{y['name']} on {sheet(y['page'])}: the second pass "
                    f"(from the picture) found {y['value']:,.0f} "
                    f"{y['unit']} the first pass didn't take off. Is it "
                    "missing?", quote=y["quote"])
    # legend symbols: pre-counted a second way, then reconciled
    single = 0
    if res_b is not None and res_b.get("device_pass") and \
            res_b["device_pass"].startswith("vector"):
        def dev_tot(res):
            t = {}
            for _p, sh in (res.get("sheets") or {}).items():
                for name, n in (sh.get("devices") or {}).items():
                    t[name] = t.get(name, 0) + n
            return t
        ta_, tb_ = dev_tot(res_a), dev_tot(res_b)
        one_way = 0
        for name in sorted(set(ta_) | set(tb_)):
            a, b = ta_.get(name, 0), tb_.get(name, 0)
            if not a or not b:
                # only one way can count this symbol: no second count to
                # set against it (said once, below)
                one_way += 1
                continue
            if a == b:
                agree += 1
                continue
            add("symbol", None, name, a, "the legend symbol (shapes and "
                "pictures)", b, res_b["device_pass"], "ea",
                f"{name}: {a} counted by matching the legend symbol, {b} "
                "from its vector shapes and tags alone. Check the ones "
                "only one way found.", quote=f"legend: {name}")
        single = one_way
    # tagged items: tags on the plans against the schedule's QTY column
    sres = res_a.get("schedules") or {}
    for ln in sres.get("lines") or ():
        mq = _QTY_RE.search(str(ln.get("basis") or ""))
        if not mq:
            continue
        a, b = int(mq.group(1)), int(mq.group(2))
        if abs(a - b) <= COUNT_TOL:
            agree += 1
            continue
        add("count", ln.get("page"), ln.get("name") or ln.get("key"), a,
            "tags on the plans", b, "the schedule's QTY column", "ea",
            quote=str(ln.get("basis") or ""))
    # the run's own cross-checks (walls, floor area, ceilings)
    for c in res_a.get("checks") or ():
        if c.get("ok"):
            agree += 1
            continue
        add("check", None, c.get("name"), c.get("a"), c.get("a_from"),
            c.get("b"), c.get("b_from"), c.get("unit") or "")
    # civil pipe: trace against stations
    for q in res_a.get("quantities") or ():
        if q.get("engine") != "civil" or q.get("status") != "check":
            continue
        mt = re.search(r"came to ([\d,]+) LF", str(q.get("basis") or ""))
        if not mt:
            continue
        a = float(mt.group(1).replace(",", ""))
        add("pipe", q.get("page"), q.get("name"), a, "the traced line",
            float(q.get("qty") or 0), "the stations", "LF",
            quote=str(q.get("basis") or ""))
    return {"agree": agree, "differ": differ,
            "checked": agree + len(differ), "one_way": single}


def to_review(res, diffs):
    """Each disagreement as a CHECK item in the Review Queue (left out of
    every total until a person decides). Returns how many were added.
    Only adds: a check pass never changes, moves or blanks a line, least
    of all one a person accepted (the self-check in the Dec videos
    changed six right rows and blanked two)."""
    have = {(x.get("name"), x.get("page")) for x in res.get("review") or ()
            if x.get("engine") == "second pass"}
    n = 0
    for d in diffs:
        name = f"Second pass: {d['item']}"
        if (name, d["page"]) in have:
            continue
        res.setdefault("review", []).append({
            "sheet": d["sheet"], "page": d["page"], "name": name,
            "qty": d["a"] if d["a"] is not None else d["b"],
            "unit": d["unit"], "engine": "second pass",
            "confidence": 0.5,
            "why": d["question"] + (f" (from {d['quote']})" if d["quote"]
                                    else "")
            + (f"; possible cost ${d['cost']:,.0f}" if d.get("cost")
               else "")})
        n += 1
    return n


def rfi_findings(diffs):
    """The disagreements in Find RFIs & Questions' format."""
    return [{"question": d["question"],
             "reason": "Two takeoff passes disagree"
                       + (f" by {abs(d['off']):.0%}" if d["off"] is not None
                          else ""),
             "reference": d["sheet"], "quote": d.get("quote", ""),
             "page": d["page"], "doc": "plans", "source": "check"}
            for d in diffs]


def summary_lines(result):
    if result is None:
        return []
    d = result["differ"]
    out = [f"Second pass: {result['agree']} agree, {len(d)} to check."]
    if result.get("one_way"):
        out.append(f"  ({result['one_way']} legend symbol(s) could be "
                   "counted only one way, so they have no second count.)")
    priced = [x for x in d if x.get("cost")]
    if priced:
        out.append(f"  ({len(priced)} with a possible cost in your "
                   "estimate, largest first)")
    d = sorted(d, key=lambda x: -(x.get("cost") or 0))
    out += [f"  ? {x['question']}" + (
        f" (possible cost ${x['cost']:,.0f})" if x.get("cost") else "")
        for x in d[:40]]
    if len(d) > 40:
        out.append(f"  ? and {len(d) - 40} more (Save the list)")
    return out


def write_xlsx(path, result):
    """The disagreement list as a workbook: one row per question, ready to
    send as RFIs."""
    from . import pdfcore
    rows = [["#", "Sheet", "Item", "First pass", "How", "Second pass",
             "How", "Unit", "Difference", "Question", "On the sheet",
             "Possible cost"]]
    for i, d in enumerate(result["differ"], 1):
        rows.append([i, d["sheet"], d["item"],
                     "" if d["a"] is None else _c2(d["a"]), d["a_from"],
                     "" if d["b"] is None else _c2(d["b"]), d["b_from"],
                     d["unit"],
                     "" if d["off"] is None else f"{d['off']:+.0%}",
                     d["question"], d.get("quote", ""),
                     _c2(d["cost"]) if d.get("cost") else ""])
    rows.append([])
    rows.append(["", f"{result['agree']} agree, {len(result['differ'])} to "
                 "check"])
    pdfcore.write_xlsx(path, [("Two-pass check", rows)])
    return path
