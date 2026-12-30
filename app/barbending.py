"""Bar Bending Schedule (Dec 29, gap 30 of the auto takeoff comparison):
each member's bars as bar marks with their shape, cut length, number and
weight, a lap schedule, and links (stirrups, ties) counted zone by zone.

The Rebar tab of Trade Takeoff gives pounds and 20 ft sticks per footing
or slab. A rebar detailer and a fabricator need more: every bar mark with
its shape code and cut length, how many laps each size needs and how long
they are, and the links counted zone by zone - closer near the supports
(a beam's end zones, a column's top and bottom) than in the middle.

Members are typed, read from the reinforcement written on the drawings
("B1 230x450 2-16 TOP 3-16 BOT 8 @ 100 C/C UPTO 1000 FROM FACE, REST @ 150",
"C1 12x12 4 #6 #3 TIES @ 4\" FOR 18\" EACH END, REST @ 8\""), or picked
from the takeoff (a length measured on the plan is a beam's length).

Two ways of working out lengths, picked by the bar sizes:

* US (bars #3 to #11, inches): ACI 315 out-to-out leg lengths plus the
  standard hook extensions (90 deg: 12 db; 180 deg: 4 db, 2.5" at least;
  a tie's 135 deg hook: 6 db, 3" at least). 20 ft stock, laps 40 db.
* Metric (6 to 40 mm bars, mm): the usual site practice (IS 2502 / SP 34):
  legs less a bend deduction (45 deg: 1 d, 90 deg: 2 d, 135 deg: 3 d),
  a hook 9 d, a link hook 10 d. 12 m stock, laps 50 d. Weight d^2 / 162
  kg per m.

Every rule is a setting on the schedule, written beside each bar mark as
its basis, so a checker sees how each length was got. No Qt here
(barbending_ui.py is the window; the web build calls it through
app/webapi_parts.py). Nothing is sent anywhere.
"""
import json
import logging
import math
import re

from . import embfiles
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)
FILE = "quantisheet_bbs.json"

# ------------------------------------------------------------- bars
# US bars: (diameter in, lb per ft)
US_BARS = {3: (0.375, 0.376), 4: (0.500, 0.668), 5: (0.625, 1.043),
           6: (0.750, 1.502), 7: (0.875, 2.044), 8: (1.000, 2.670),
           9: (1.128, 3.400), 10: (1.270, 4.303), 11: (1.410, 5.313),
           14: (1.693, 7.650), 18: (2.257, 13.600)}
METRIC_BARS = (6, 8, 10, 12, 16, 20, 25, 28, 32, 36, 40)

RULES = {
    "us": {"cover": 1.5, "cover_footing": 3.0, "cover_slab": 0.75, "hook90_db": 12.0,
           "hook180_db": 4.0, "hook180_min": 2.5, "tie_hook_db": 6.0,
           "tie_hook_min": 3.0, "lap_db": 40.0, "stock": 240.0,
           "first_link": 2.0, "bend45": 0.0, "bend90": 0.0,
           "bend135": 0.0, "hook_d": 0.0, "link_hook_d": 0.0},
    "metric": {"cover": 25.0, "cover_footing": 50.0, "cover_slab": 20.0, "hook90_db": 12.0,
               "hook180_db": 9.0, "hook180_min": 0.0, "tie_hook_db": 10.0,
               "tie_hook_min": 0.0, "lap_db": 50.0, "stock": 12000.0,
               "first_link": 50.0, "bend45": 1.0, "bend90": 2.0,
               "bend135": 3.0, "hook_d": 9.0, "link_hook_d": 10.0},
}

# shape codes (BS 8666 numbering, the one both ACI detailers and site BBS
# sheets recognise): name, legs, bends (degrees)
SHAPES = {
    "00": ("Straight", ("A",), ()),
    "11": ("L-bar (one 90 deg bend)", ("A", "B"), (90,)),
    "21": ("U-bar (two 90 deg bends)", ("A", "B", "C"), (90, 90)),
    "41": ("Cranked bar", ("A", "H"), (45, 45, 45, 45)),
    "51": ("Closed link / tie", ("A", "B"), (90, 90, 90, 135, 135)),
    "99": ("Straight, hooked both ends", ("A",), (180, 180)),
}


def system_of(size):
    """'us' for a #-size (3..18), 'metric' for a mm size."""
    s = str(size).strip().lstrip("#").upper().rstrip("M")
    try:
        n = int(float(s))
    except ValueError:
        return "metric"
    if str(size).strip().startswith("#") or n in US_BARS and n < 6:
        return "us"
    return "metric" if n in METRIC_BARS else "us"


def dia(system, size):
    """Bar diameter in the system's length unit (in or mm)."""
    if system == "us":
        return US_BARS[int(size)][0]
    return float(size)


def weight_per(system, size):
    """lb per ft (US) or kg per m (metric)."""
    if system == "us":
        return US_BARS[int(size)][1]
    return float(size) ** 2 / 162.0


def size_ok(system, size):
    try:
        return int(size) in US_BARS if system == "us" else \
            int(size) in METRIC_BARS
    except (TypeError, ValueError):
        return False


def size_name(system, size):
    return f"#{int(size)}" if system == "us" else f"{int(size)} mm"


def unit_names(system):
    """(length unit of the schedule, long unit, weight unit)."""
    return ("in", "ft", "lb") if system == "us" else ("mm", "m", "kg")


def long_len(system, v):
    """A length in the base unit as ft (US) or m (metric)."""
    return v / 12.0 if system == "us" else v / 1000.0


def rules(system, over=None):
    r = dict(RULES[system])
    for k, v in (over or {}).items():
        if k in r:
            try:
                r[k] = float(v)
            except (TypeError, ValueError):
                pass
    return r


# ------------------------------------------------------------- shapes
def cut_length(system, code, size, legs, rule=None):
    """(cut length, basis) of one bar of shape `code` with leg lengths
    `legs` {A, B, ...} in the base unit (out-to-out)."""
    r = rule or rules(system)
    d = dia(system, size)
    name, need, bends = SHAPES[code]
    L = [float(legs.get(k) or 0) for k in need]
    if any(v <= 0 for v in L):
        raise ValueError(f"shape {code} needs {', '.join(need)}")
    u = unit_names(system)[0]
    if code == "41":
        # a crank at 45 deg each end: the slope adds 0.42 H each time
        tot = L[0] + 2 * 0.42 * L[1]
        basis = f"A {L[0]:g} + 2 x 0.42 x H {L[1]:g}"
    elif code == "51":
        hook = max(r["tie_hook_db"] * d, r["tie_hook_min"]) \
            if system == "us" else r["link_hook_d"] * d
        tot = 2 * (L[0] + L[1]) + 2 * hook
        basis = f"2 x ({L[0]:g} + {L[1]:g}) + 2 hooks of {hook:g}"
    elif code == "99":
        hook = max(r["hook180_db"] * d, r["hook180_min"]) \
            if system == "us" else r["hook_d"] * d
        tot = L[0] + 2 * hook
        basis = f"A {L[0]:g} + 2 hooks of {hook:g}"
    else:
        tot = sum(L)
        basis = " + ".join(f"{k} {v:g}" for k, v in zip(need, L))
    ded = sum(r.get(f"bend{a}", 0.0) for a in bends if a != 180) * d
    if ded:
        tot -= ded
        basis += f" - bends {ded:g}"
    return round(tot, 1), f"{basis} = {tot:,.1f} {u}"


def laps_for(system, size, length, rule=None):
    """(laps, lap length, cut length with laps) for a bar run longer than
    stock: each lap adds a lap length."""
    r = rule or rules(system)
    lap = r["lap_db"] * dia(system, size)
    stock = r["stock"]
    if length <= stock or stock <= lap:
        return 0, round(lap, 1), length
    n = math.ceil((length - stock) / (stock - lap))
    return n, round(lap, 1), length + n * lap


# ------------------------------------------------------------- links by zone
def link_zones(length, zones, rest, first):
    """Links along a member `length` long (clear span or height, base
    unit): `zones` [(zone length, spacing)] laid from BOTH ends inwards,
    the middle at `rest`. The first link sits `first` from each face.
    [{"zone", "from", "to", "spacing", "links"}] - every link counted
    once: the middle's links fall between the end zones' last links."""
    if length <= 0:
        return []
    half = length / 2
    if 2 * first >= length:
        return [{"zone": "whole member", "from": 0, "to": round(length, 1),
                 "spacing": 0, "links": 1}]
    zs = [(float(zl), float(sp)) for zl, sp in zones or []
          if zl and sp and zl > 0 and sp > 0]
    if not zs:
        sp = float(rest or 0)
        n = (int(math.ceil((length - 2 * first) / sp - 1e-6)) + 1
             if sp > 0 else 2)
        return [{"zone": "whole member", "from": 0, "to": round(length, 1),
                 "spacing": sp, "links": n}]
    out, pos, start = [], [], 0.0
    for i, (zl, sp) in enumerate(zs):
        end = min(start + zl, half)
        n = 0
        if not pos and first <= end + 1e-6:
            pos.append(first)
            n = 1
        while pos and pos[-1] + sp <= end + 1e-6:
            pos.append(pos[-1] + sp)
            n += 1
        out.append({"zone": f"end zone {i + 1} (each end)",
                    "from": round(start, 1), "to": round(end, 1),
                    "spacing": sp, "links": 2 * n})
        start = end
        if end >= half - 1e-6:
            break
    a = pos[-1] if pos else first
    b = length - a
    if b - a > 1e-6:
        if rest and float(rest) > 0:
            n = max(0, int(math.ceil((b - a) / float(rest) - 1e-6)) - 1)
            out.append({"zone": "middle", "from": round(start, 1),
                        "to": round(length - start, 1),
                        "spacing": float(rest), "links": n})
        else:
            out[-1]["note"] = "no spacing given for the middle"
    elif pos:
        out[-1]["links"] -= 1           # the centre link, once
    return out


# ------------------------------------------------------------- reading notation
_IN_FT = re.compile(r"(\d+(?:\.\d+)?)\s*'\s*-?\s*(\d+(?:\.\d+)?)?\s*\"?")
_NUM_U = re.compile(r"(\d+(?:\.\d+)?)\s*(mm|m|cm|\"|''|in|'|ft)?", re.I)


def to_base(system, text, member=None):
    """A length as written ("1000", "1.0 m", "24\"", "2'-0\"", "L/4", "2d")
    in the base unit (in or mm). `member` {"length", "depth"} for L/n and
    nd. None when it can't be read."""
    t = str(text or "").strip().upper().replace("’", "'").replace("”", '"')
    if not t:
        return None
    m = re.fullmatch(r"L\s*/\s*(\d+(?:\.\d+)?)", t)
    if m:
        L = (member or {}).get("length")
        return L / float(m.group(1)) if L else None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[DH]", t)
    if m:
        D = (member or {}).get("depth")
        return float(m.group(1)) * D if D else None
    m = _IN_FT.fullmatch(t)
    if m and "'" in t:
        ft = float(m.group(1))
        inch = float(m.group(2) or 0)
        v = ft * 12 + inch
        return v if system == "us" else v * 25.4
    m = _NUM_U.fullmatch(t)
    if not m:
        return None
    v, u = float(m.group(1)), (m.group(2) or "").lower()
    if system == "us":
        return {"ft": v * 12, "'": v * 12, "m": v / 0.0254,
                "mm": v / 25.4, "cm": v / 2.54}.get(u, v)
    return {"m": v * 1000, "cm": v * 10, '"': v * 25.4, "''": v * 25.4,
            "in": v * 25.4, "ft": v * 304.8, "'": v * 304.8}.get(u, v)


_US_BAR = re.compile(r"\(?\b(\d{1,3})\)?\s*[-xX]?\s*#\s*(\d{1,2})\b")
_MET_BAR = re.compile(
    r"\b(\d{1,3})\s*(?:NOS?\.?\s*|-\s*|X\s*)?(?:[TYRHF#]|DIA\.?\s*)?\s*"
    r"(\d{1,2})\s*(?:MM)?\s*(?:Φ|Ø|ø|DIA\b|TOR\b|TMT\b|HYSD\b)?", re.I)
_WHERE = re.compile(r"\b(TOP|BOT(?:TOM)?|B\.?|T\.?|SIDE|EXTRA|MAIN|"
                    r"CONT(?:INUOUS)?|E\.?W\.?|EACH\s+WAY|BOTH\s+WAYS?)\b",
                    re.I)


def parse_bars(text, system=None):
    """Main bars written on a drawing: [{"n", "size", "where"}].
    "2-16 TOP, 3-16 BOT", "(4) #6", "3 #5 BOT", "4-T16", "2Y12 EXTRA".
    Link notation (anything after an @) is left for parse_links()."""
    t = " ".join(str(text or "").replace("Ø", "Φ").replace("ø", "Φ")
                 .split())
    out = []
    # the links are left out: the text from the first link notation on
    lk = _link_head(t)
    if lk:
        t = t[:lk.start()]
    parts = re.split(r"[,;]|\bAND\b|\+", t, flags=re.I)
    for p in parts:
        p = re.sub(r"\b(TIES?|STIRRUPS?|LINKS?|RINGS?)\b.*", "", p,
                   flags=re.I)
        p_ = re.sub(r"\b\d+(?:\.\d+)?\s*[xX×]\s*\d+(?:\.\d+)?\b", " ", p)
        if system in (None, "us"):
            for m in _US_BAR.finditer(p_):
                n, s = int(m.group(1)), int(m.group(2))
                if s in US_BARS:
                    w = _WHERE.search(p_[m.end():m.end() + 14])
                    out.append({"n": n, "size": s, "system": "us",
                                "where": _where(w)})
        if system in (None, "metric") and not _US_BAR.search(p_):
            for m in _MET_BAR.finditer(p_):
                n, s = int(m.group(1)), int(m.group(2))
                if s in METRIC_BARS and 0 < n <= 60:
                    w = _WHERE.search(p_[m.end():m.end() + 14])
                    out.append({"n": n, "size": s, "system": "metric",
                                "where": _where(w)})
    return out


def _where(m):
    if not m:
        return "main"
    w = m.group(1).upper().replace(".", "")
    if w in ("TOP", "T"):
        return "top"
    if w.startswith("BOT") or w == "B":
        return "bottom"
    if w.startswith("CONT") or w in ("MAIN",):
        return "main"
    if w in ("EW", "EACH WAY") or w.startswith("BOTH"):
        return "each way"
    return w.lower()


_LINK_AT = re.compile(
    r"(?:(\d)\s*-?\s*L(?:EGGED)?\s*-?\s*)?(?:#\s*(\d{1,2})|(?:\b[TYR]\s*|\b)(\d{1,2})"
    r"\s*(?:MM)?\s*(?:Φ|DIA\.?)?)\s*(?:TIES?|STIRRUPS?|LINKS?|RINGS?)?\s*"
    r"@\s*([\d.]+\s*(?:MM|\"|'')?)", re.I)
_LINK_DASH = re.compile(r"(?:(\d)\s*-?\s*L\s*-?\s*)?()[TYR]\s*(\d{1,2})\s*-\s*"
                        r"(\d{2,3})\b", re.I)


def _link_head(t):
    """The first link notation in `t` whose bar size is a real one."""
    best = None
    for rx in (_LINK_AT, _LINK_DASH):
        for m in rx.finditer(t):
            if m.group(2):
                ok = size_ok("us", m.group(2))
            else:
                ok = size_ok("metric", m.group(3)) or \
                    size_ok("us", m.group(3))
            if ok:
                if best is None or m.start() < best.start():
                    best = m
                break
    return best


_AT = re.compile(r"@\s*([\d.]+\s*(?:MM|\"|'')?)", re.I)
_ZONE_LEN = re.compile(
    r"(?:FOR|UP\s*TO|UPTO|OVER|IN)\s+(?:A\s+(?:LENGTH|DISTANCE)\s+OF\s+)?"
    r"(L\s*/\s*\d+|\d+(?:\.\d+)?\s*[DH]\b|\d+'\s*-?\s*\d*\"?|[\d.]+\s*"
    r"(?:MM|M\b|CM|\"|''|IN|FT|')?)", re.I)
_REST = re.compile(r"\b(REST|MIDDLE|MID|REMAINING|REMAINDER|ELSEWHERE|"
                   r"CENTRE|CENTER|BALANCE)\b", re.I)


def parse_links(text, member=None, system=None):
    """Links written on a drawing, by zone: {"size", "system", "legs",
    "zones": [(length, spacing)], "rest": spacing} in base units, or None.

    "8Φ @ 100 C/C UPTO 1000 FROM FACE, REST @ 150 C/C"
    "2L-8 @ 100 FOR L/4 EACH END, @ 150 IN MIDDLE"
    "#3 TIES @ 4\" FOR 24\" EACH END, REST @ 8\""
    "T8-150"  (one spacing all along)"""
    t = " ".join(str(text or "").replace("Ø", "Φ").replace("ø", "Φ")
                 .split())
    m = _link_head(t)
    if not m:
        return None
    legs = int(m.group(1) or 2)
    if m.group(2):
        size, sysm = int(m.group(2)), "us"
    else:
        size = int(m.group(3))
        sysm = system or ("metric" if size in METRIC_BARS and size >= 6
                          else "us")
    if not size_ok(sysm, size):
        return None
    tail = t[m.start():]
    # each "@ spacing" with what follows it, up to the next @
    ats = list(_AT.finditer(tail))
    if not ats:
        ats = [m]                         # "T8-150"
    zones, rest = [], None
    for i, a in enumerate(ats):
        sp = to_base(sysm, a.group(1) if a is not m else m.group(4))
        seg = tail[a.end():ats[i + 1].start() if i + 1 < len(ats) else None]
        before = tail[(ats[i - 1].end() if i else 0):a.start()]
        zl = _ZONE_LEN.search(seg)
        if _REST.search(before[-24:]) or _REST.search(seg[:30]) and \
                not zl:
            rest = sp
        elif zl:
            v = to_base(sysm, zl.group(1), member)
            if v is None and member is None:
                v = zl.group(1).replace(" ", "")      # resolved per member
            zones.append((v, sp))
        elif rest is None and not zones:
            rest = sp
        else:
            rest = sp
    return {"size": size, "system": sysm, "legs": legs, "zones": zones,
            "rest": rest}


_MARK = re.compile(r"^\s*((?:G|P|R|T|L|S|C|F|W|PB|GB|RB|TB|FB|PC|SC|CF|ST|"
                   r"WF|B)\s*[-.]?\s*\d{1,3}[A-Z]?)\b", re.I)
_DIMS = re.compile(r"\b(\d{2,4}(?:\.\d+)?)\s*(?:MM)?\s*[xX×]\s*(\d{2,4}"
                   r"(?:\.\d+)?)\s*(?:MM)?\b")
_US_DIMS = re.compile(r"\b(\d{1,2})\s*\"?\s*[xX×]\s*(\d{1,2})\s*\"?")


def kind_of_mark(mark):
    m = re.sub(r"[^A-Z]", "", str(mark).upper())
    if m in ("C", "SC", "PC", "ST"):
        return "column"
    if m in ("F", "CF", "WF", "FB"):
        return "footing"
    if m in ("S",):
        return "slab"
    if m in ("W",):
        return "wall"
    return "beam"


def read_rows(lines):
    """Members from schedule rows read off a sheet: each row a line of
    text starting with a mark (B1, GB-2, C1, F3) with its size and
    reinforcement. [member] with the bars and links parsed; lengths are
    left for the takeoff or the person."""
    out, seen = [], set()
    for ln in lines:
        t = " ".join(str(ln or "").split())
        m = _MARK.match(t)
        if not m:
            continue
        mark = re.sub(r"\s+", "", m.group(1)).upper()
        rest = t[m.end():]
        bars = parse_bars(rest)
        links = parse_links(rest)
        lk = _link_head(" ".join(rest.split()))
        rest1 = " ".join(rest.split())
        bars_text = _DIMS.sub(" ", rest1[:lk.start()] if lk else rest1)
        bars_text = " ".join(_US_DIMS.sub(" ", bars_text).split())
        if not bars and not links:
            continue
        sysm = (bars[0]["system"] if bars else links["system"])
        b = h = None
        d = _DIMS.search(rest)
        if d and sysm == "metric":
            b, h = float(d.group(1)), float(d.group(2))
        else:
            d = _US_DIMS.search(rest) or _DIMS.search(rest)
            if d:
                b, h = float(d.group(1)), float(d.group(2))
        if mark in seen:
            continue
        seen.add(mark)
        length = None
        if kind_of_mark(mark) == "footing":
            # a pad's plan size: L x W (feet on a US schedule)
            if sysm == "us" and b and h and max(b, h) <= 20:
                b, h = b * 12, h * 12
            length, b, h = b, h, None
        mem = {"mark": mark, "kind": kind_of_mark(mark), "system": sysm,
               "count": 1, "length": length, "width": b, "depth": h,
               "bars": [{"n": x["n"], "size": x["size"],
                         "where": x["where"], "ends": "straight"}
                        for x in bars if x["system"] == sysm],
               "links": links, "source": t[:200],
               "bars_text": bars_text[:120],
               "links_text": rest1[lk.start():][:160] if lk else ""}
        out.append(mem)
    return out


def page_rows(page):
    """A sheet's text as rows: words on one line across a table's cells
    (schedule rows), top to bottom."""
    words = page.get_text("words")
    rows = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        cy, h = (w[1] + w[3]) / 2, max(1.0, w[3] - w[1])
        if rows and abs(rows[-1][0] - cy) <= h * 0.45:
            rows[-1][1].append(w)
        else:
            rows.append([cy, [w]])
    return [" ".join(x[4] for x in sorted(r[1], key=lambda w: w[0]))
            for r in rows]


def read_doc(doc, pages=None):
    """Members written on the drawings (beam, column, footing schedules
    and notes): [member] with "page"."""
    out, seen = [], set()
    for pno in range(doc.page_count):
        if pages is not None and pno not in pages:
            continue
        try:
            rs = read_rows(page_rows(doc[pno]))
        except Exception:                                 # noqa: BLE001
            log.warning("page %d not read for rebar", pno + 1,
                        exc_info=True)
            continue
        for m in rs:
            if m["mark"] in seen:
                continue
            seen.add(m["mark"])
            m["page"] = pno
            out.append(m)
    return out


# ------------------------------------------------------------- members to bars
KINDS = ("beam", "column", "slab", "footing", "wall")
ENDS = ("straight", "hook", "hook180", "bent", "crank", "lap")


def from_texts(m):
    """A member as typed in the window - mark, kind, count, lengths as
    written ("16'-6\"", "5.2 m", "4500") and the reinforcement as written
    on the drawing - as the member member_marks() takes. Unreadable
    numbers are left None (and reported by member_marks)."""
    out = dict(m)
    bt, lt = str(m.get("bars_text") or ""), str(m.get("links_text") or "")
    bars = parse_bars(bt)
    sysm = m.get("system") or (bars[0]["system"] if bars else None)
    links = parse_links(lt, system=sysm) if lt.strip() else None
    sysm = sysm or (links["system"] if links else "us")
    out["system"] = sysm
    kind = out.get("kind") or "beam"
    for k in ("length", "width", "depth", "cover"):
        v = m.get(k)
        if isinstance(v, str):
            t = v.strip()
            v = to_base(sysm, t) if t else None
            # a bare number: a member's length in ft (US) or m when small
            # (5.2), mm when large (5200); a section in inches or mm; a
            # pad footing's plan size in ft (US)
            if v is not None and re.fullmatch(r"[\d.]+", t):
                big = k == "length" or (kind in ("footing", "slab") and
                                        k == "width")
                if sysm == "us" and big and v <= 200:
                    v *= 12
                elif sysm == "metric" and v < 30:
                    v *= 1000
        out[k] = v
    ends = m.get("ends") or "straight"
    sp = m.get("spacing")
    if isinstance(sp, str):
        sp = to_base(sysm, sp) if sp.strip() else None
    out["bars"] = [{"n": b["n"], "size": b["size"], "where": b["where"],
                    "ends": ends, "spacing": sp}
                   for b in bars if b["system"] == sysm]
    # "#4 @ 12\" E.W." on a slab: a mesh at that spacing
    if not out["bars"] and links and out.get("kind") in ("slab",
                                                         "footing"):
        out["bars"] = [{"n": 1, "size": links["size"],
                        "where": "each way" if re.search(
                            r"E\.?\s*W\.?|EACH\s+WAY|BOTH\s+WAYS?", lt,
                            re.I) else "main",
                        "ends": ends, "spacing": links["rest"]}]
        links = None
    out["links"] = links
    try:
        out["count"] = max(1, int(float(m.get("count") or 1)))
    except (TypeError, ValueError):
        out["count"] = 1
    return out


def _zones_of(links, member):
    zs = []
    for zl, sp in links.get("zones") or []:
        if isinstance(zl, str):
            zl = to_base(links.get("system") or "us", zl, member)
        if zl and sp:
            zs.append((float(zl), float(sp)))
    return zs


def member_marks(m, rule=None):
    """The bar marks of one member: ([bar], [link zone rows], [problems]).
    Lengths in the base unit of the member's system."""
    sysm = m.get("system") or "us"
    r = rule or rules(sysm)
    kind = m.get("kind") or "beam"
    n_mem = max(1, int(m.get("count") or 1))
    L = float(m.get("length") or 0)
    b = float(m.get("width") or 0)
    h = float(m.get("depth") or 0)
    cov = float(m.get("cover") if m.get("cover") not in (None, "") else
                r["cover_footing"] if kind == "footing" else
                r["cover_slab"] if kind == "slab" else r["cover"])
    bars, zones, probs = [], [], []
    mark = m.get("mark") or "M"
    if L <= 0:
        probs.append(f"{mark}: no length - measure it or type it")
        return bars, zones, probs
    k = 0
    for bar in m.get("bars") or []:
        s, n = bar.get("size"), int(bar.get("n") or 0)
        if not size_ok(sysm, s) or n <= 0:
            continue
        k += 1
        d = dia(sysm, s)
        ends = bar.get("ends") or "straight"
        where = bar.get("where") or "main"
        if kind in ("slab", "footing") and where == "each way" and \
                not bar.get("spacing"):
            # "(7) #5 EW" on a pad: that many bars each way
            for label, run in (("long way", L), ("short way", b or L)):
                bars.append(_bar(sysm, r, f"{mark}-{k}{label[0]}", mark,
                                 f"bars {label}", s, n, n_mem,
                                 run - 2 * cov, ends, h - 2 * cov))
            continue
        if kind in ("slab", "footing") and bar.get("spacing"):
            # a mesh: bars at a spacing across the other way
            sp = float(bar["spacing"])
            dirs = [("along", L, b)] if where != "each way" else \
                [("long way", L, b), ("short way", b, L)]
            for label, run, across in dirs:
                if across <= 0:
                    probs.append(f"{mark}: no width for the mesh")
                    continue
                cnt = int(math.floor((across - 2 * cov) / sp + 1e-6)) + 1
                bars.append(_bar(sysm, r, f"{mark}-{k}{label[0]}", mark,
                                 f"{where} mesh, {label}", s, cnt, n_mem,
                                 run - 2 * cov, ends, h - 2 * cov))
            continue
        run = L - 2 * cov
        if kind == "column":
            # a column's bars run the lift and lap onto the next one
            run = L + r["lap_db"] * d if ends == "lap" else L - cov
        bars.append(_bar(sysm, r, f"{mark}-{k}", mark, f"{where} bars", s,
                         n, n_mem, run, ends, h - 2 * cov))
    lk = m.get("links")
    if lk and size_ok(sysm, lk.get("size")):
        zs = _zones_of(lk, m)
        rows = link_zones(L, zs, lk.get("rest"), r["first_link"])
        each = sum(z["links"] for z in rows)
        legs = int(lk.get("legs") or 2)
        sets = max(1, legs // 2)
        if b > 0 and h > 0:
            a_, b_ = b - 2 * cov, h - 2 * cov
            try:
                cl, basis = cut_length(sysm, "51", lk["size"],
                                       {"A": a_, "B": b_}, r)
                bars.append(_row(sysm, f"{mark}-L", mark,
                                 f"links ({legs} legs)", "51", lk["size"],
                                 each * sets, n_mem, cl, basis, 0, 0))
            except ValueError as e:
                probs.append(f"{mark}: links {e}")
        else:
            probs.append(f"{mark}: no section size for the links")
        for z in rows:
            zones.append(dict(z, member=mark, members=n_mem,
                              total=z["links"] * sets * n_mem,
                              size=lk["size"]))
    return bars, zones, probs


def _bar(sysm, r, mark, member, desc, size, n, n_mem, run, ends, leg):
    d = dia(sysm, size)
    if ends == "hook":
        code = "21"
        hk = r["hook90_db"] * d
        legs = {"A": hk, "B": run, "C": hk}
    elif ends == "hook180":
        code, legs = "99", {"A": run}
    elif ends == "bent" and leg > 0:
        code, legs = "21", {"A": leg, "B": run, "C": leg}
    elif ends == "crank" and leg > 0:
        code, legs = "41", {"A": run, "H": leg}
    else:
        code, legs = "00", {"A": run}
    cl, basis = cut_length(sysm, code, size, legs, r)
    n_laps, lap, with_laps = laps_for(sysm, size, cl, r)
    if n_laps:
        basis += f"; {n_laps} lap(s) of {lap:g}"
    return _row(sysm, mark, member, desc, code, size, n, n_mem, with_laps,
                basis, n_laps, lap)


def _row(sysm, mark, member, desc, code, size, n, n_mem, cl, basis, laps,
         lap):
    total_n = n * n_mem
    total_len = cl * total_n
    lng = long_len(sysm, total_len)
    return {"mark": mark, "member": member, "desc": desc, "shape": code,
            "shape_name": SHAPES[code][0], "size": int(size),
            "size_name": size_name(sysm, size), "system": sysm,
            "each": n, "members": n_mem, "number": total_n,
            "cut": round(cl, 1), "total_len": _c2(lng),
            "weight": round(lng * weight_per(sysm, size), 1),
            "laps": laps * total_n, "lap_len": lap, "basis": basis}


def schedule(members, over=None):
    """The whole schedule: {"system", "bars": [bar mark], "zones": [link
    zone rows], "laps": [lap schedule rows], "sizes": [totals by size],
    "problems": [], "total_weight", "units"}. Members of one system only
    (the first member's); the others are listed as problems."""
    if not members:
        return {"system": "us", "bars": [], "zones": [], "laps": [],
                "sizes": [], "problems": [], "total_weight": 0.0,
                "units": unit_names("us")}
    sysm = members[0].get("system") or "us"
    r = rules(sysm, over)
    bars, zones, probs = [], [], []
    for m in members:
        if (m.get("system") or "us") != sysm:
            probs.append(f"{m.get('mark')}: {m.get('system')} bars in a "
                         f"{sysm} schedule - left out")
            continue
        b, z, p = member_marks(m, r)
        bars += b
        zones += z
        probs += p
    sizes, laps = {}, {}
    for x in bars:
        s = sizes.setdefault(x["size"], {"size": x["size"],
                                         "size_name": x["size_name"],
                                         "number": 0, "total_len": 0.0,
                                         "weight": 0.0})
        s["number"] += x["number"]
        s["total_len"] = _c2(s["total_len"] + x["total_len"])
        s["weight"] = round(s["weight"] + x["weight"], 1)
        lp = laps.setdefault(x["size"], {
            "size": x["size"], "size_name": x["size_name"],
            "lap_len": round(r["lap_db"] * dia(sysm, x["size"]), 1),
            "lap_db": r["lap_db"], "laps": 0, "extra": 0.0})
        lp["laps"] += x["laps"]
        lp["extra"] = _c2(lp["extra"] + long_len(
            sysm, x["laps"] * lp["lap_len"]))
    stock = r["stock"]
    for s in sizes.values():
        s["stock_pieces"] = int(math.ceil(
            s["total_len"] / long_len(sysm, stock) - 1e-9))
    return {"system": sysm, "bars": bars, "zones": zones,
            "laps": [laps[k] for k in sorted(laps)],
            "sizes": [sizes[k] for k in sorted(sizes)], "problems": probs,
            "total_weight": round(sum(s["weight"] for s in sizes.values()),
                                  1),
            "units": unit_names(sysm), "rules": r}


# ------------------------------------------------------------- takeoff
def from_takeoff(doc, members):
    """Fill each member's length and count from the takeoff: a length
    group or a count group named by its mark ("B1", "Beam B1", "B1 -
    grade beam"). A length group gives the total length (count stays 1
    unless counted too). Returns the members updated (copies)."""
    from . import annotate
    items = annotate.totals_items(doc)
    by_len, by_cnt = {}, {}
    for it in items:
        g = str(it.get("group") or "").upper()
        for tok in re.findall(r"[A-Z]{1,2}\s*-?\s*\d{1,3}[A-Z]?", g):
            k = re.sub(r"[\s-]", "", tok)
            if it["type"] == "length":
                by_len.setdefault(k, []).append(it)
            elif it["type"] == "count":
                by_cnt.setdefault(k, []).append(it)
    out = []
    for m in members:
        m = dict(m)
        k = re.sub(r"[\s.-]", "", str(m.get("mark") or "").upper())
        sysm = m.get("system") or "us"
        if not m.get("length") and k in by_len:
            runs = by_len[k]
            ft = sum(float(x["value"]) for x in runs
                     if str(x.get("unit")).lower() in ("ft", "'", "lf"))
            mm = sum(float(x["value"]) for x in runs
                     if str(x.get("unit")).lower() in ("m",))
            if sysm == "us":
                tot = ft * 12 + mm / 0.0254
            else:
                tot = mm * 1000 + ft * 304.8
            if tot > 0:
                # several runs: one member of the total length, counted
                # as the number of runs (each run its own beam)
                m["length"] = round(tot / len(runs), 1)
                m["count"] = len(runs)
                m["from_takeoff"] = f"{len(runs)} run(s) measured"
        if k in by_cnt and m.get("kind") in ("column", "footing"):
            m["count"] = int(sum(float(x["value"]) for x in by_cnt[k]))
            m["from_takeoff"] = f"{m['count']} counted"
        out.append(m)
    return out


# ------------------------------------------------------------- saving
def read(doc):
    try:
        if FILE in embfiles.names(doc):
            d = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
            if isinstance(d, dict):
                return {"members": list(d.get("members") or [])[:500],
                        "rules": dict(d.get("rules") or {})}
    except Exception:                                     # noqa: BLE001
        log.warning("bar bending schedule not read", exc_info=True)
    return {"members": [], "rules": {}}


def write(doc, data):
    clean = {"members": list(data.get("members") or [])[:500],
             "rules": dict(data.get("rules") or {})}
    embfiles.put(doc, FILE, json.dumps(clean).encode("utf-8"),
                 "QuantiSheet bar bending schedule")


def estimate_lines(sched):
    """Estimate lines for the schedule's weight, one per bar size."""
    from . import estimate_lines as EL
    sysm = sched["system"]
    wu = unit_names(sysm)[2]
    out = []
    for s in sched["sizes"]:
        out.append(EL.new_line(
            desc=f"Reinforcing steel {s['size_name']} (bar bending "
                 f"schedule)", qty=s["weight"], unit=wu, code="03 21 00",
            cost_type="Material"))
    return out


def sheets(sched):
    """[(sheet name, rows)] for a workbook: the schedule, laps, links by
    zone and totals."""
    sysm = sched["system"]
    u, lu, wu = sched["units"]
    bars = [["Bar mark", "Member", "Description", "Shape code", "Shape",
             "Size", "No. each", "Members", "Total no.", f"Cut length "
             f"({u})", f"Total length ({lu})", f"Weight ({wu})",
             "Laps", "How the length was worked out"]]
    for b in sched["bars"]:
        bars.append([b["mark"], b["member"], b["desc"], b["shape"],
                     b["shape_name"], b["size_name"], b["each"],
                     b["members"], b["number"], b["cut"], b["total_len"],
                     b["weight"], b["laps"], b["basis"]])
    laps = [["Size", f"Lap length ({u})", "Lap (bar diameters)",
             "Laps", f"Extra length ({lu})"]]
    for lp in sched["laps"]:
        laps.append([lp["size_name"], lp["lap_len"], lp["lap_db"],
                     lp["laps"], lp["extra"]])
    zones = [["Member", "Zone", f"From ({u})", f"To ({u})",
              f"Spacing ({u})", "Links per member", "Members",
              "Total links"]]
    for z in sched["zones"]:
        zones.append([z["member"], z["zone"], z["from"], z["to"],
                      z["spacing"], z["links"], z["members"], z["total"]])
    tot = [["Size", "Bars", f"Length ({lu})", f"Weight ({wu})",
            f"Stock lengths ({long_len(sysm, sched['rules']['stock']):g} "
            f"{lu})"]]
    for s in sched["sizes"]:
        tot.append([s["size_name"], s["number"], s["total_len"],
                    s["weight"], s["stock_pieces"]])
    tot.append(["Total", "", "", sched["total_weight"], ""])
    return [("Bar Bending Schedule", bars), ("Lap Schedule", laps),
            ("Links by Zone", zones), ("Totals by Size", tot)]
