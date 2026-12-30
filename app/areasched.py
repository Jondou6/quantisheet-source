"""Floor area against the architect's area schedule (gap 38, Dec 30 2026).

The architect usually states the building's area: an AREA SCHEDULE (or
AREA TABULATION, BUILDING AREA, GROSS FLOOR AREA...) table on the cover
or the code sheet, one row per floor and a total, or a single code
analysis line, "GROSS BUILDING AREA: 12,450 SF". The takeoff's own gross
floor area (AI Takeoff, inside the exterior walls' outer face on each
floor plan) and its rooms are checked against it, floor by floor and in
total - as an estimator does before trusting a takeoff.

    find(doc) -> [{page, title, rows: [{label, sf, level, kind, total}],
                   total_sf, unit}]
        rows: each floor (or wing) the schedule lists. kind "gross",
        "net" or "" from the row's or the table's words; total True on
        the total line. sf is in square feet (a metric schedule is
        converted, unit "m2" says so).
    compare(scheds, gross, net=None, tol=TOL)
        gross: {level: (sf, sheet)} from the takeoff ("" = one floor with
        no level in its title); net: total room floor area or None.
        -> [{name, ours, theirs, off, ok, ours_from, theirs_from, why}]
    lines(checks) -> [text]   for the AI Takeoff summary

Nothing here imports Qt.
"""
import re

TOL = 0.02          # 2 %: drawn outlines and stated areas usually agree
NET_LO, NET_HI = 0.78, 0.97      # rooms against a gross figure
SQM = 10.7639

_HEAD = re.compile(
    r"\b(?:(?:GROSS\s+|BUILDING\s+|FLOOR\s+|NET\s+)?AREA\s+(?:SCHEDULE|"
    r"TABULATION|TABLE|CALCULATIONS?|SUMMARY|ANALYSIS|BREAKDOWN)|"
    r"(?:GROSS\s+)?(?:BUILDING|FLOOR)\s+AREAS|SQUARE\s+FOOTAGE\s+"
    r"(?:SCHEDULE|SUMMARY|TABLE)?)\b", re.I)
_UNIT = r"(?:S\.?\s?F\.?|SQ\.?\s*F(?:EE)?T\.?|G\.?S\.?F\.?|N\.?S\.?F\.?|" \
        r"SQFT|M2|M²|SQ\.?\s*M\.?)"
_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_ROW_NUM = re.compile(_NUM + r"\s*(" + _UNIT + r")?(?![\d,'\"/])", re.I)
# a code-analysis line: "GROSS BUILDING AREA: 12,450 SF"
_ONE = re.compile(
    r"\b((?:TOTAL\s+)?(?:GROSS\s+)?(?:BUILDING|FLOOR)\s+AREA|"
    r"(?:TOTAL\s+)?GROSS\s+(?:FLOOR\s+)?AREA|TOTAL\s+AREA)\b"
    r"(?:\s*\((?:" + _UNIT + r")\))?\s*[:=\-]?\s*" + _NUM + r"\s*("
    + _UNIT + r")", re.I)
_TOTAL = re.compile(r"\bTOTAL\b", re.I)
_GROSS = re.compile(r"\bGROSS\b|\bG\.?S\.?F\b", re.I)
_NET = re.compile(r"\bNET\b|\bN\.?S\.?F\b|\bUSABLE\b|\bASSIGNABLE\b", re.I)
_NOT_AREA = re.compile(r"\b(OCCUPAN\w*|LOAD|FACTOR|PERSONS?|OCC\.?|"
                       r"ALLOWABLE|HEIGHT|STORIES|SPRINKLER\w*|"
                       r"CONSTRUCTION\s+TYPE|EXITS?|PLUMBING|FIXTURES?)\b",
                       re.I)
_METRIC = re.compile(r"\bM2\b|M²|\bSQ\.?\s*M\b", re.I)


def _num(s):
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def _rows(words, tol=2.5):
    """Words grouped into rows by their middle height, each row
    [(x0, x1, text)] left to right, with its y and x range."""
    rows = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        y = (w[1] + w[3]) / 2
        if rows and abs(rows[-1]["y"] - y) <= tol:
            rows[-1]["w"].append(w)
        else:
            rows.append({"y": y, "w": [w]})
    for r in rows:
        r["w"].sort(key=lambda w: w[0])
        r["text"] = " ".join(w[4] for w in r["w"])
        r["x0"] = min(w[0] for w in r["w"])
        r["x1"] = max(w[2] for w in r["w"])
    return rows


def _level(label):
    from . import schedules
    return schedules.level_of(label)


def _table(rows, head, page_unit_m):
    """The schedule rows under the heading row `head` (index): rows that
    overlap the heading's column band, until a gap or the next heading."""
    h = rows[head]
    x0 = h["x0"] - 60
    x1 = max(h["x1"] + 300, h["x0"] + 420)
    out = []
    kind_all = "net" if _NET.search(h["text"]) else \
        "gross" if _GROSS.search(h["text"]) else ""
    metric = bool(_METRIC.search(h["text"])) or page_unit_m
    last_y = h["y"]
    misses = 0
    step = 14.0
    for r in rows[head + 1:]:
        if r["x1"] < x0 or r["x0"] > x1:
            continue
        if r["y"] - last_y > 4 * step:
            break
        if _HEAD.search(r["text"]):
            break
        # only the words inside the band
        ws = [w for w in r["w"] if x0 <= w[0] <= x1]
        text = " ".join(w[4] for w in ws)
        if not kind_all:
            if re.search(r"\bGROSS\b", text, re.I) and \
                    not _ROW_NUM.search(text):
                kind_all = "gross"
        if _METRIC.search(text) and not _ROW_NUM.search(text):
            metric = True
        if _NOT_AREA.search(text):
            last_y = r["y"]
            continue
        nums = [(m, _num(m.group(1))) for m in _ROW_NUM.finditer(text)]
        nums = [(m, v) for m, v in nums if v is not None]
        # the area is the row's last number of 50 or more (a column of
        # room counts or floor numbers comes before it)
        big = [(m, v) for m, v in nums if v >= 50]
        if not big:
            misses += 1
            if out and misses > 2:
                break
            last_y = r["y"]
            continue
        misses = 0
        m, v = big[-1]
        label = text[:nums[0][0].start()].strip(" :.-=") or \
            text[:m.start()].strip(" :.-=")
        if not label or not re.search(r"[A-Za-z]", label):
            last_y = r["y"]
            continue
        unit = (m.group(2) or "")
        sf = v * SQM if (_METRIC.search(unit) or (metric and not unit)) \
            else v
        kind = "net" if _NET.search(text) else \
            "gross" if _GROSS.search(text) else kind_all
        out.append({"label": label, "sf": round(sf, 1),
                    "level": _level(label), "kind": kind,
                    "total": bool(_TOTAL.search(label))})
        last_y = r["y"]
    return out, metric


def find_page(page):
    """The area schedules on one page."""
    try:
        words = page.get_text("words")
    except Exception:                                     # noqa: BLE001
        return []
    if not words:
        return []
    rows = _rows(words)
    out = []
    used = set()
    for i, r in enumerate(rows):
        if not _HEAD.search(r["text"]):
            continue
        got, metric = _table(rows, i, False)
        got = [g for g in got if g["sf"] > 0]
        if not got:
            continue
        tot = [g for g in got if g["total"]]
        total = (max(tot, key=lambda g: (g["kind"] == "gross", g["sf"]))
                 ["sf"] if tot else None)
        out.append({"page": page.number, "title": r["text"][:60],
                    "rows": got, "total_sf": total,
                    "unit": "m2" if metric else "sf"})
        used.update(round(g["sf"]) for g in got)
    # single code-analysis lines not already inside a table
    text = page.get_text()
    for m in _ONE.finditer(text):
        v = _num(m.group(2))
        if v is None or v < 100:
            continue
        sf = v * SQM if _METRIC.search(m.group(3) or "") else v
        if round(sf) in used:
            continue
        lab = re.sub(r"\s+", " ", m.group(1)).upper()
        kind = "net" if _NET.search(lab) else "gross"
        out.append({"page": page.number, "title": lab, "rows": [
            {"label": lab, "sf": round(sf, 1), "level": "", "kind": kind,
             "total": True}], "total_sf": round(sf, 1),
            "unit": "m2" if _METRIC.search(m.group(3) or "") else "sf"})
        used.add(round(sf))
    return out


def find(doc, pages=None):
    out = []
    for p in (range(doc.page_count) if pages is None else pages):
        try:
            got = find_page(doc[p])
        except Exception:                                 # noqa: BLE001
            continue
        out += got
    return out


def _check(name, ours, theirs, ours_from, theirs_from, lo=None, hi=None,
           tol=TOL):
    if not ours or not theirs:
        return None
    ours, theirs = float(ours), float(theirs)
    off = (ours - theirs) / theirs
    ok = (lo <= ours / theirs <= hi) if lo is not None else abs(off) <= tol
    c = {"name": name, "ours": round(ours, 1), "theirs": round(theirs, 1),
         "off": round(off, 4), "ok": ok, "ours_from": ours_from,
         "theirs_from": theirs_from}
    c["why"] = "" if ok else (
        f"{name}: {ours:,.0f} SF from {ours_from}, {theirs:,.0f} SF in "
        f"{theirs_from} ({off:+.1%}) - a floor or wing missed or an "
        "outline that took in too much; check")
    return c


def _where(s):
    return f"the area schedule on page {s['page'] + 1}" \
        if not s.get("sheet") else f"the area schedule on {s['sheet']}"


def compare(scheds, gross, net=None, tol=TOL):
    """Checks of the takeoff's areas against the area schedules found."""
    out = []
    if not scheds:
        return out
    # the schedule with the most floor rows is the one to go by
    s = max(scheds, key=lambda s: (len([r for r in s["rows"]
                                        if not r["total"]]),
                                   s.get("total_sf") or 0))
    where = _where(s)
    floors = [r for r in s["rows"] if not r["total"] and
              r["kind"] != "net"]
    by_level = {}
    for r in floors:
        if r["level"]:
            by_level.setdefault(r["level"], []).append(r)
    done = set()
    for lv, rs in sorted(by_level.items()):
        if lv not in gross or len(rs) != 1:
            continue
        sf, sheet = gross[lv]
        c = _check(f"Floor area, {rs[0]['label'].title()}", sf, rs[0]["sf"],
                   f"the gross floor area on {sheet}", where, tol=tol)
        if c:
            out.append(c)
            done.add(lv)
    total = s.get("total_sf")
    if total is None and floors and len(floors) == len(s["rows"]):
        total = sum(r["sf"] for r in floors) or None
    ours = float(sum(v[0] for v in gross.values()))
    missing = [lv for lv in by_level if lv not in gross]
    one_floor = len(done) == 1 and set(gross) == done and \
        len(by_level) == 1
    if total and ours and not missing and not one_floor:
        sheets = ", ".join(sorted({v[1] for v in gross.values()}))
        c = _check("Building floor area (total)", ours, total,
                   f"the gross floor areas on {sheets}", where, tol=tol)
        if c:
            out.append(c)
    elif total and ours and missing:
        out.append({"name": "Building floor area (total)", "ours": round(
            ours, 1), "theirs": round(total, 1), "off": None, "ok": False,
            "ours_from": "the floors taken off", "theirs_from": where,
            "why": f"the area schedule lists level(s) "
                   f"{', '.join(sorted(missing))} that no floor plan in "
                   "the takeoff has a gross area for - those floors may "
                   "be missing from the takeoff"})
    nets = [r for r in s["rows"] if r["kind"] == "net"]
    net_total = next((r["sf"] for r in nets if r["total"]), None) or (
        sum(r["sf"] for r in nets) if nets else None)
    if net and net_total:
        c = _check("Room floor area (net)", net, net_total, "the rooms",
                   where + " (net)", lo=1 - 4 * tol, hi=1 + 4 * tol)
        if c:
            out.append(c)
    elif net and total and not ours:
        c = _check("Room floor area", net, total, "the rooms",
                   where + " (gross)", lo=NET_LO, hi=NET_HI)
        if c:
            if not c["ok"]:
                c["why"] = (f"Room floor area: {net:,.0f} SF from the "
                            f"rooms is {net / total:.0%} of the "
                            f"{total:,.0f} SF in {where} (rooms are "
                            "usually 78-97% of the gross) - check")
            out.append(c)
    return out


def lines(checks, scheds=None):
    if not checks:
        if scheds:
            return ["Area schedule: found, but the takeoff has no floor "
                    "area to check against it."]
        return []
    out = ["Area schedule check (the takeoff against the architect's "
           "stated areas):"]
    for c in checks:
        if c["off"] is None:
            out.append(f"   {c['name']}: {c['theirs']:,.0f} SF in the "
                       f"schedule - CHECK: {c['why']}")
            continue
        out.append(f"   {c['name']}: {c['ours']:,.0f} SF takeoff, "
                   f"{c['theirs']:,.0f} SF schedule ({c['off']:+.1%})"
                   + ("" if c["ok"] else " - CHECK"))
    return out
