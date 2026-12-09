"""Stitch Sheets at Match Lines (plan item 12): civil and linear jobs.

A road, pipeline or site plan is cut across several sheets at match
lines ("MATCH LINE STA 15+00 - SEE SHEET C-3"). This finds the match
lines, pairs the sheets that share one, and makes ONE long page with the
sheets joined at those lines, so a run can be measured from end to end
without stopping at each sheet and without counting the overlap twice.

    lines = match_lines(page)        the match lines on one sheet
    edges = pairs(doc)               which sheets join, and where
    runs = chains(edges)             [[page, page, ...], ...] in order
    out, info = stitch(doc, runs[0], edges)   a new one-page PDF

How two sheets are lined up:
* the match line's own drawn line on each sheet (dashes are joined) is
  laid on the other's, turned if the two sheets face different ways;
* each sheet keeps the side of the line its drawing is on;
* along the line, the linework that crosses it on both sheets (edge of
  pavement, pipe, right-of-way) is slid until it meets. When fewer than
  two lines can be matched, the middles of the two match lines are used
  and the join is reported as "check".
* a sheet with a different scale is resized to the first sheet's.

The source PDF is only read. Takeoff already on the sheets is not
copied to the strip (measure on the strip, or on the sheets, not both).
"""
import logging
import math
import re

import fitz

log = logging.getLogger(__name__)

MATCH = re.compile(r"MATCH\s*-?\s*LINE", re.I)
STA = re.compile(r"STA(?:TION)?\.?\s*:?\s*(\d{1,4})\s*\+\s*(\d{2}(?:\.\d+)?)",
                 re.I)
SEE = re.compile(r"SEE\s+(?:SHEET|SHT|DWG|DRAWING)\.?\s*(?:NO\.?|#)?\s*"
                 r"([A-Z]{0,3}\s?-?\s?\d{1,4}(?:\.\d{1,2})?[A-Z]?)", re.I)
LETTER = re.compile(r"MATCH\s*-?\s*LINE\s*[\"'“]?([A-Z](?:\s*-\s*[A-Z])?)"
                    r"[\"'”]?(?:\s|$|-)", re.I)
MAX_SIDE = 14400.0              # the longest page a PDF may have (200 in)
PARALLEL = math.sin(math.radians(6))
SQUARE = math.sin(math.radians(3))


class StitchError(ValueError):
    """Shown to the person as it is."""


# ---- small geometry ---------------------------------------------------------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _len(a):
    return math.hypot(a[0], a[1])


class Place:
    """Where a sheet goes: p' = s * R(angle) * p + t, with the turn that
    show_pdf_page(rotate=angle) makes (x' = x cos + y sin,
    y' = -x sin + y cos)."""

    def __init__(self, s=1.0, deg=0.0, t=(0.0, 0.0)):
        self.s, self.deg, self.t = float(s), float(deg), (float(t[0]),
                                                           float(t[1]))

    def _rot(self, p):
        a = math.radians(self.deg)
        c, s = math.cos(a), math.sin(a)
        return (p[0] * c + p[1] * s, -p[0] * s + p[1] * c)

    def __call__(self, p):
        x, y = self._rot(p)
        return (self.s * x + self.t[0], self.s * y + self.t[1])

    def then(self, outer):
        """This placement, then `outer` (outer(self(p)))."""
        o = outer(self((0.0, 0.0)))
        return Place(self.s * outer.s, self.deg + outer.deg, o)

    def moved(self, d):
        return Place(self.s, self.deg, (self.t[0] + d[0], self.t[1] + d[1]))


# ---- 1. the match lines on a sheet ----------------------------------------------

def _segments(page):
    """Every straight piece of linework on the page: [((x, y), (x, y))]."""
    out = []
    try:
        paths = page.get_drawings()
    except Exception:                                     # noqa: BLE001
        log.debug("no linework read", exc_info=True)
        return out
    for path in paths:
        for it in path.get("items") or ():
            if it[0] == "l":
                a, b = it[1], it[2]
            elif it[0] == "c":                  # a curve: its chord
                a, b = it[1], it[4]
            else:
                continue
            out.append(((a.x, a.y), (b.x, b.y)))
    return out


def _text_lines(page):
    out = []
    try:
        blocks = page.get_text("dict").get("blocks") or []
    except Exception:                                     # noqa: BLE001
        log.debug("no text read", exc_info=True)
        return out
    for b in blocks:
        for ln in b.get("lines") or ():
            text = "".join(s.get("text") or "" for s in ln.get("spans") or ())
            if not text.strip():
                continue
            r = ln["bbox"]
            d = ln.get("dir") or (1.0, 0.0)
            size = max((s.get("size") or 0 for s in ln.get("spans") or ()),
                       default=8) or 8
            out.append({"text": text.strip(), "bbox": r, "dir": d,
                        "c": ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2),
                        "size": size})
    return out


def _drawn_line(segs, c, u, size, page_rect):
    """The drawn line a label sits on: (p0, p1) or None. Dashes on one
    line are joined."""
    reach = max(40.0, 4.0 * size)
    n = (-u[1], u[0])
    by = {}
    for a, b in segs:
        v = _sub(b, a)
        ln = _len(v)
        if ln < 2.0 or abs(_cross(v, u)) > PARALLEL * ln:
            continue
        off = _dot(_sub(a, c), n)
        if abs(off) > reach:
            continue
        k = round(off / 2.0)
        ta, tb = _dot(_sub(a, c), u), _dot(_sub(b, c), u)
        e = by.setdefault(k, [0.0, min(ta, tb), max(ta, tb), 0.0, 0])
        e[0] += ln
        e[1] = min(e[1], ta, tb)
        e[2] = max(e[2], ta, tb)
        e[3] += off
        e[4] += 1
    need = 0.2 * min(page_rect.width, page_rect.height)
    best = None
    for k, (cov, t0, t1, offs, cnt) in by.items():
        ext = t1 - t0
        if ext < need or cov < 0.3 * ext:
            continue
        off = offs / cnt
        score = (cov, -abs(off))
        if best is None or score > best[0]:
            best = (score, t0, t1, off)
    if best is None:
        return None
    _sc, t0, t1, off = best
    base = (c[0] + n[0] * off, c[1] + n[1] * off)
    return ((base[0] + u[0] * t0, base[1] + u[1] * t0),
            (base[0] + u[0] * t1, base[1] + u[1] * t1))


def _station(text):
    m = STA.search(text)
    if not m:
        return ""
    return f"{int(m.group(1))}+{m.group(2)}"


def _see(text):
    m = SEE.search(text)
    return re.sub(r"\s", "", m.group(1)).upper() if m else ""


def match_lines(page, segs=None):
    """The match lines on a sheet: [{"station" ("15+00" or ""), "see"
    (sheet it continues on, or ""), "letter" ("A" or ""), "p0", "p1" (the
    line), "drawn" (False when no line was found and the label's own
    position is used), "label" (the text)}]. One row per line."""
    lines = _text_lines(page)
    segs = _segments(page) if segs is None else segs
    rect = page.rect
    found = []
    for ln in lines:
        if not MATCH.search(ln["text"]):
            continue
        u = ln["dir"]
        k = _len(u) or 1.0
        u = (u[0] / k, u[1] / k)
        near = max(120.0, 6.0 * ln["size"])
        parts = [ln["text"]]
        for other in lines:
            if other is ln:
                continue
            ou = other["dir"]
            if abs(_cross(u, ou)) > 0.2:
                continue
            if _len(_sub(other["c"], ln["c"])) <= near:
                parts.append(other["text"])
        text = "  ".join(parts)
        seg = _drawn_line(segs, ln["c"], u, ln["size"], rect)
        drawn = seg is not None
        if seg is None:                 # the label's own place, page wide
            half = 0.4 * max(rect.width, rect.height)
            seg = ((ln["c"][0] - u[0] * half, ln["c"][1] - u[1] * half),
                   (ln["c"][0] + u[0] * half, ln["c"][1] + u[1] * half))
        m = LETTER.search(ln["text"])
        letter = re.sub(r"\s", "", m.group(1)).upper() if m else ""
        if letter in ("STA", "S", "SEE"):
            letter = ""
        found.append({"station": _station(ln["text"]) or _station(text),
                      "see": _see(ln["text"]) or _see(text),
                      "letter": letter, "p0": seg[0], "p1": seg[1],
                      "drawn": drawn, "label": ln["text"]})
    out = []                            # the same line labelled twice
    for f in found:
        mid = ((f["p0"][0] + f["p1"][0]) / 2, (f["p0"][1] + f["p1"][1]) / 2)
        u = _sub(f["p1"], f["p0"])
        ln = _len(u) or 1.0
        same = None
        for o in out:
            ou = _sub(o["p1"], o["p0"])
            if abs(_cross(u, ou)) > 0.1 * ln * (_len(ou) or 1.0):
                continue
            if abs(_cross(_sub(mid, o["p0"]), ou)) / (_len(ou) or 1.0) < 6:
                same = o
                break
        if same is None:
            out.append(f)
            continue
        for key in ("station", "see", "letter"):
            same[key] = same[key] or f[key]
        if f["drawn"] and not same["drawn"]:
            same.update(p0=f["p0"], p1=f["p1"], drawn=True)
    return out


# ---- 2. which sheets join --------------------------------------------------------

def _sheet_numbers(doc):
    try:
        from . import overlay
        return {i: re.sub(r"\s", "", str(overlay.sheet_number(doc[i]) or ""))
                .upper() for i in range(doc.page_count)}
    except Exception:                                     # noqa: BLE001
        log.debug("sheet numbers", exc_info=True)
        return {}


def pairs(doc, pages=None, lines=None):
    """The joins: [{"a", "b" (page indexes, a < b), "la", "lb" (their
    match lines), "at" (what they share, for the list: "STA 15+00")}]."""
    pages = list(range(doc.page_count)) if pages is None else list(pages)
    if lines is None:
        lines = {i: match_lines(doc[i]) for i in pages}
    numbers = _sheet_numbers(doc)
    by = {}
    for i in pages:
        for ln in lines.get(i) or ():
            key = ("sta", ln["station"]) if ln["station"] else \
                (("let", ln["letter"]) if ln["letter"] else None)
            if key is not None:
                by.setdefault(key, []).append((i, ln))
    out, used = [], set()

    def add(i, li, j, lj, at):
        if i == j or (min(i, j), max(i, j)) in used:
            return
        used.add((min(i, j), max(i, j)))
        if i > j:
            i, li, j, lj = j, lj, i, li
        out.append({"a": i, "b": j, "la": li, "lb": lj, "at": at})

    for (kind, val), rows in sorted(by.items(), key=lambda kv: str(kv[0])):
        at = f"STA {val}" if kind == "sta" else f"match line {val}"
        seen, uniq = set(), []
        for i, ln in rows:              # one line per sheet per station
            if i not in seen:
                seen.add(i)
                uniq.append((i, ln))
        left = list(uniq)
        for i, ln in uniq:              # a "see sheet" note decides first
            if ln["see"] and (i, ln) in left:
                j = next(((j, lj) for j, lj in left if j != i and
                          numbers.get(j) == ln["see"]), None)
                if j is not None:
                    add(i, ln, j[0], j[1], at)
                    left.remove((i, ln))
                    left.remove(j)
        left.sort(key=lambda r: r[0])
        for k in range(0, len(left) - 1, 2):
            add(left[k][0], left[k][1], left[k + 1][0], left[k + 1][1], at)
    for i in pages:                     # no station: two "see sheet" notes
        for ln in lines.get(i) or ():
            if ln["station"] or ln["letter"] or not ln["see"]:
                continue
            for j in pages:
                if j == i or numbers.get(j) != ln["see"]:
                    continue
                back = next((lj for lj in lines.get(j) or ()
                             if not lj["station"] and not lj["letter"] and
                             lj["see"] and lj["see"] == numbers.get(i)), None)
                if back is not None:
                    add(i, ln, j, back, f"sheets {numbers.get(i)} and "
                                        f"{numbers.get(j)}")
    out.sort(key=lambda e: (e["a"], e["b"]))
    return out


def chains(edges):
    """Runs of sheets joined end to end: [[page, page, ...]], each from
    its lowest-numbered end."""
    nb = {}
    for e in edges:
        nb.setdefault(e["a"], []).append(e["b"])
        nb.setdefault(e["b"], []).append(e["a"])
    seen, out = set(), []
    starts = sorted(nb, key=lambda p: (len(nb[p]) != 1, p))
    for s in starts:
        if s in seen:
            continue
        run, cur = [s], s
        seen.add(s)
        while True:
            nxt = next((n for n in sorted(nb[cur]) if n not in seen), None)
            if nxt is None:
                break
            run.append(nxt)
            seen.add(nxt)
            cur = nxt
        if len(run) > 1:
            if run[0] > run[-1]:
                run.reverse()
            out.append(run)
    out.sort()
    return out


# ---- 3. lining two sheets up -------------------------------------------------------

def _crossings(segs, line):
    """Where linework crosses a match line: [(distance along the line
    from its middle, side the linework comes from: +1 / -1 / 0 both)]."""
    p0, p1 = line
    u = _sub(p1, p0)
    ln = _len(u)
    if ln < 1:
        return []
    u = (u[0] / ln, u[1] / ln)
    n = (-u[1], u[0])
    mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
    out = []
    for a, b in segs:
        da, db = _dot(_sub(a, mid), n), _dot(_sub(b, mid), n)
        if abs(da) < 0.75 and abs(db) < 0.75:
            continue                    # the match line itself
        if (da > 0.75 and db > 0.75) or (da < -0.75 and db < -0.75):
            continue                    # doesn't reach the line
        k = da / (da - db) if da != db else 0.0
        x = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        t = _dot(_sub(x, mid), u)
        if abs(t) <= ln / 2 + 2:
            out.append(t)
    out.sort()
    merged = []
    for t in out:
        if not merged or t - merged[-1] > 1.0:
            merged.append(t)
    return merged


def _slide(ta, tb, limit):
    """How far to slide B along the line so its crossings meet A's:
    (distance, how many met). (0, 0) when fewer than two meet."""
    if len(ta) < 2 or len(tb) < 2:
        return 0.0, 0
    ta, tb = ta[:400], tb[:400]
    votes = {}
    for x in ta:
        for y in tb:
            d = x - y
            if abs(d) <= limit:
                votes.setdefault(round(d), []).append(d)
    if not votes:
        return 0.0, 0
    best_k, best_n = None, 0
    for k in votes:
        n = len(votes[k]) + len(votes.get(k - 1, ())) + \
            len(votes.get(k + 1, ()))
        if n > best_n or (n == best_n and best_k is not None and
                          abs(k) < abs(best_k)):
            best_k, best_n = k, n
    near = votes[best_k] + votes.get(best_k - 1, []) + \
        votes.get(best_k + 1, [])
    d = sorted(near)[len(near) // 2]
    met = sum(1 for x in ta if any(abs(x - (y + d)) <= 1.5 for y in tb))
    if met < 2:
        return 0.0, 0
    return d, met


def join(la, lb, center_a, center_b, segs_a=None, segs_b=None, scale=1.0):
    """Where sheet B goes in sheet A's coordinates so the two match lines
    lie on each other: (Place, how many crossing lines met)."""
    a0, a1 = la["p0"], la["p1"]
    b0, b1 = lb["p0"], lb["p1"]
    ua, ub = _sub(a1, a0), _sub(b1, b0)
    if _len(ua) < 1 or _len(ub) < 1:
        raise StitchError("A match line has no length.")
    fa = math.degrees(math.atan2(ua[1], ua[0]))
    fb = math.degrees(math.atan2(ub[1], ub[0]))
    mid_a = ((a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2)
    mid_b = ((b0[0] + b1[0]) / 2, (b0[1] + b1[1]) / 2)
    side_a = _cross(ua, _sub(center_a, mid_a))
    best = None
    for extra in (0.0, 180.0):
        deg = fb - fa + extra
        deg = (deg + 180.0) % 360.0 - 180.0
        if abs(deg) < 0.05:
            deg = 0.0
        p = Place(scale, deg)
        m = p(mid_b)
        p = p.moved(_sub(mid_a, m))
        side_b = _cross(ua, _sub(p(center_b), mid_a))
        good = side_a * side_b < 0       # B's drawing on the far side
        if best is None or (good and not best[0]):
            best = (good, p)
    place = best[1]
    met = 0
    if segs_a is not None and segs_b is not None:
        ta = _crossings(segs_a, (a0, a1))
        lna = _len(ua)
        u = (ua[0] / lna, ua[1] / lna)
        tb = []
        for t in _crossings(segs_b, (b0, b1)):
            k = _len(ub)
            x = (mid_b[0] + ub[0] / k * t, mid_b[1] + ub[1] / k * t)
            tb.append(_dot(_sub(place(x), mid_a), u))
        tb.sort()
        d, met = _slide(ta, tb, max(lna, _len(ub) * scale))
        if met:
            place = place.moved((u[0] * d, u[1] * d))
    return place, met


# ---- 4. the strip ------------------------------------------------------------------

def _keep(rect, line, center):
    """The part of a sheet on its own side of a match line. Only a line
    square to the sheet can cut it; a skewed one leaves the sheet whole."""
    p0, p1 = line["p0"], line["p1"]
    u = _sub(p1, p0)
    ln = _len(u) or 1.0
    r = fitz.Rect(rect)
    if abs(u[0]) <= SQUARE * ln:                # up and down
        x = (p0[0] + p1[0]) / 2
        if not r.x0 < x < r.x1:
            return r
        if center[0] < x:
            r.x1 = x
        else:
            r.x0 = x
    elif abs(u[1]) <= SQUARE * ln:              # left to right
        y = (p0[1] + p1[1]) / 2
        if not r.y0 < y < r.y1:
            return r
        if center[1] < y:
            r.y1 = y
        else:
            r.y0 = y
    return r


def _corners(r):
    return [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]


def _edge(edges, a, b):
    for e in edges:
        if e["a"] == a and e["b"] == b:
            return e["la"], e["lb"], e["at"]
        if e["a"] == b and e["b"] == a:
            return e["lb"], e["la"], e["at"]
    raise StitchError(f"Sheets {a + 1} and {b + 1} don't share a match line.")


def stitch(doc, chain, edges=None, scales=None):
    """One page with the sheets of `chain` (page indexes, in order) joined
    at their match lines. Returns (new document, info):
    info = {"pages", "joins": [{"a", "b", "at", "met", "check"}], "scale"
    (the strip's {"ppu", "unit"} or None), "resized" (pages resized to
    the first sheet's scale), "left_out" (sheets that would make the page
    too long), "size" (w, h in points)}. The source is only read."""
    chain = list(chain)
    if len(chain) < 2:
        raise StitchError("Pick at least two sheets that share a match line.")
    src = fitz.open("pdf", doc.tobytes()) if any(
        doc[i].rotation for i in chain) else doc
    try:
        return _stitch(src, chain, edges, scales, doc)
    finally:
        if src is not doc:
            src.close()


def _stitch(src, chain, edges, scales, orig):
    for i in chain:
        if src[i].rotation:
            src[i].remove_rotation()
    if edges is None:
        edges = pairs(src, chain)
    if scales is None:
        try:
            from . import annotate
            scales = annotate.read_scales(orig)
        except Exception:                                 # noqa: BLE001
            scales = {}
    segs = {i: _segments(src[i]) for i in chain}
    rects = {i: fitz.Rect(src[i].rect) for i in chain}
    centers = {i: ((rects[i].x0 + rects[i].x1) / 2,
                   (rects[i].y0 + rects[i].y1) / 2) for i in chain}
    place = {chain[0]: Place()}
    clip = {i: fitz.Rect(rects[i]) for i in chain}
    joins, resized = [], []
    base = scales.get(chain[0])
    for a, b in zip(chain, chain[1:]):
        la, lb, at = _edge(edges, a, b)
        s = 1.0
        sa, sb = scales.get(a), scales.get(b)
        if sa and sb and sa.get("unit") == sb.get("unit") and \
                abs(sa["ppu"] - sb["ppu"]) > 1e-6 * sa["ppu"]:
            s = sa["ppu"] / sb["ppu"]
        rel, met = join(la, lb, centers[a], centers[b], segs[a], segs[b], s)
        place[b] = rel.then(place[a])
        if abs(place[b].s - 1.0) > 1e-6:
            resized.append(b)
        clip[a] = _keep(clip[a], la, centers[a]) & clip[a]
        clip[b] = _keep(clip[b], lb, centers[b]) & clip[b]
        joins.append({"a": a, "b": b, "at": at, "met": met,
                      "check": met < 2 or not (la["drawn"] and lb["drawn"])})
    used, box = [], None
    for i in chain:                     # stop before the page gets too long
        pts = [place[i](p) for p in _corners(clip[i])]
        r = fitz.Rect(min(p[0] for p in pts), min(p[1] for p in pts),
                      max(p[0] for p in pts), max(p[1] for p in pts))
        grown = r if box is None else box | r
        if grown.width > MAX_SIDE or grown.height > MAX_SIDE:
            break
        box = grown
        used.append((i, r))
    if len(used) < 2:
        raise StitchError("These sheets joined would be longer than a PDF "
                          "page can be (200 inches).")
    left_out = chain[len(used):]
    joins = [j for j in joins if j["b"] not in left_out]
    out = fitz.open()
    page = out.new_page(width=box.width, height=box.height)
    for i, r in used:
        target = fitz.Rect(r.x0 - box.x0, r.y0 - box.y0,
                           r.x1 - box.x0, r.y1 - box.y0)
        page.show_pdf_page(target, src, i, clip=clip[i],
                           rotate=place[i].deg, keep_proportion=False)
    scale = None
    if base and base.get("ppu", 0) > 0:
        scale = {"ppu": float(base["ppu"]), "unit": base.get("unit", "ft")}
        try:
            from . import annotate
            annotate._set_scale(out, 0, dict(scale))
        except Exception:                                 # noqa: BLE001
            log.warning("strip scale not set", exc_info=True)
            scale = None
    info = {"pages": [i for i, _r in used], "joins": joins, "scale": scale,
            "resized": [i for i in resized if i not in left_out],
            "left_out": left_out, "size": (box.width, box.height),
            "origin": (box.x0, box.y0),
            "places": {i: place[i] for i, _r in used}}
    return out, info


def summary(info):
    """What happened, in a sentence or two, for the person."""
    n = len(info["pages"])
    bits = [f"{n} sheets joined into one page "
            f"{info['size'][0] / 72:.0f} x {info['size'][1] / 72:.0f} in."]
    check = [j for j in info["joins"] if j["check"]]
    if check:
        bits.append("Check the join at " + ", ".join(
            f"{j['at']} (sheets {j['a'] + 1} and {j['b'] + 1})"
            for j in check) + ": the sheets were lined up by the middle "
            "of the match line because fewer than two lines crossing it "
            "could be matched.")
    if info["scale"]:
        bits.append("The first sheet's scale is set on the strip. Measure "
                    "a known distance to confirm it before you take off.")
    else:
        bits.append("No scale was set on the first sheet, so set the "
                    "scale on the strip before you measure.")
    if info["resized"]:
        bits.append("Resized to the first sheet's scale: sheet " + ", ".join(
            str(i + 1) for i in info["resized"]) + ".")
    if info["left_out"]:
        bits.append("Left out because the page would be longer than 200 "
                    "inches: sheet " + ", ".join(
                        str(i + 1) for i in info["left_out"]) +
                    ". Stitch those as a second strip.")
    bits.append("Takeoff already on the sheets is not copied to the strip.")
    return " ".join(bits)
