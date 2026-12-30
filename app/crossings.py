"""Pipe crossings on plan-and-profile sheets (Dec 29, gap 16 of "Takeoff
Boost vs QuantiSheet auto takeoff"; Michael Vu's civil video): the level
of every pipe crossing read off a 2D profile, the clearance worked out,
and a blurred digit given both ways (17.06 or 17.08) instead of a guess.

On a profile view (a column of evenly stepped elevations down its side):

* the elevation scale (the axis numbers: elevation from a height on the
  page) and the station scale (the 0+00, 1+00 ... row under it);
* the main pipe's inverts at each structure ("MH-2 STA 4+50.00 / INV
  IN=96.90 / INV OUT=96.80"), its size and slope from its label ('8" PVC
  SDR-35 @ 0.40%'), and the invert between structures by straight
  interpolation;
* each crossing callout ('EX. 12" W.M. TOP EL=99.10', '4" GAS BOT=101.2',
  '8" STM CROSSING INV=95.40'): its station (written, or from where it
  sits) and its level (written, or read from the small circle drawn for
  it on the elevation scale);
* the vertical clearance between the two pipes (nominal sizes; walls not
  counted), with "clash" below 0 and "too close" under the separation
  asked for (18 inches by default: the usual water / sewer rule).

Blurred digits: numbers read from a scan (the invisible OCR text Make
Searchable writes) can have a digit read wrong - 0, 6 and 8, 3 and 8, 5
and 6, 1 and 7 look alike when blurred. Each such number is tried every
way it could read; what the drawing says otherwise picks one (a crossing
level against where it is drawn on the elevation scale, an invert
against the pipe's slope). When the drawing can't tell, both readings
are kept, the clearance is worked out for each, and the line says
"17.06 or 17.08 - check the sheet".

    check(doc, pages=None, min_clear_ft=1.5) -> [crossing]
    marks(results) -> clouds on the clashes and close calls
    readings("96.98") -> ["96.98", "96.90", "96.96", ...]

Pure PyMuPDF and arithmetic, on its own: the desktop and the web build
(Pyodide) run the same code, and none of the takeoff engines
(civiltakeoff and the rest stay off the public web files) ships with it.
"""
import math
import re

import fitz

from .dmoney import c2 as _c2

MIN_CLEAR_FT = 1.5
CONFUSED = {"0": "86", "8": "0635", "6": "85", "5": "6", "3": "8",
            "1": "7", "7": "1"}

_NUM = re.compile(r"\d{1,4}\.\d{1,3}")
_ELEV_WORD = re.compile(
    r"\b(?P<kw>TOP(?:\s+OF\s+PIPE)?|T\.?O\.?P\.?|BOT(?:TOM)?(?:\s+OF\s+PIPE)?|"
    r"B\.?O\.?P\.?|INV(?:ERT)?|I\.?E\.?|C\.?L\.?|CL|ELEV?\.?|EL)"
    r"\.?\s*(?:EL(?:EV)?\.?)?\s*[=:@]?\s*(?P<el>\d{1,4}\.\d{1,3})", re.I)
_CROSS = re.compile(r"\b(CROSS(?:ING)?|X-?ING)\b", re.I)
_UTIL = re.compile(
    r"\b(W\.?M\.?|WATER(?:\s+MAIN)?|WTR|GAS|G\.?M\.?|STM|STORM|S\.?D\.?|"
    r"SAN(?:ITARY)?|S\.?S\.?|SEWER|F\.?M\.?|FORCE\s+MAIN|ELEC(?:TRIC)?|"
    r"U\.?G\.?E\.?|TEL(?:EPHONE)?|F\.?O\.?|FIBER|CATV|COMM|DUCT|CULVERT|"
    r"RCP|DIP|PVC|HDPE|CMP|W)\b", re.I)
_TAG = re.compile(r"\b(S?S?MH|SMH|MH|CB|CO|INLET|JB|STR(?:UCTURE)?)\s*"
                  r"(?:No\.?|#)?\s*-?\s*\d", re.I)
_SIZE = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*(?:[\"\u201d\u2033]|''|"
                   r"-?IN\b|-?INCH)", re.I)


# ---- reading the sheet ---------------------------------------------------

_ELEV_NUM = re.compile(r"^\d{2,4}(?:\.0{1,2})?$")
_INV = re.compile(
    r"\b(?:INVERT|INV|I\.?\s?E)(?![A-Z])\.?"
    r"(?P<mid>(?:[^=:\d]|\d{1,2}\s*[\"\u201d]){0,30}?)"
    r"\s*[=:]?\s*(?P<el>\d{1,4}\.\d{1,3})", re.I)
_IO = re.compile(r"\b(IN|OUT)\b", re.I)
_SLOPE = re.compile(r"(?:@|S\s*=)\s*(\d*\.\d+|\d+)\s*%", re.I)
_MAT = re.compile(r"\b(PVC|C-?900|DIP|D\.I\.P\.|DI|RCP|R\.C\.P\.|HDPE|VCP|"
                  r"CMP|ADS|STEEL|CONC)\b", re.I)
_SYSTEMS = (("sanitary", r"SAN(?:ITARY)?|S\.?S\.?|SEWER"),
            ("force main", r"F\.?M\.?|FORCE\s+MAIN"),
            ("storm", r"STM|STORM|S\.?D\.?|CULVERT"),
            ("water", r"W\.?M\.?|WATER(?:\s+MAIN)?|WTR"),
            ("gas", r"GAS|G\.?M\.?"),
            ("electric", r"ELEC(?:TRIC)?|U\.?G\.?E\.?|DUCT"),
            ("telecom", r"TEL(?:EPHONE)?|F\.?O\.?|FIBER|CATV|COMM"))
_SHORT = {"sanitary": "SAN", "force main": "FM", "storm": "STM",
          "water": "WM", "gas": "GAS", "electric": "ELEC",
          "telecom": "TEL"}


def fmt_station(v):
    return f"{int(v // 100)}+{v % 100:02.0f}"


def lines(page):
    """[(text, rect)]: one printed line each."""
    out = []
    try:
        d = page.get_text("dict")
    except Exception:                                     # noqa: BLE001
        return out
    for b in d.get("blocks", []):
        for ln in b.get("lines", []):
            t = " ".join(sp.get("text", "") for sp in ln.get("spans", []))
            t = re.sub(r"\s+", " ", t).strip()
            if t:
                out.append((t, fitz.Rect(ln["bbox"])))
    return out


def pipe_label(text):
    """{"size", "system", "slope", "name"} for a pipe label ('8" PVC
    SDR-35 SAN @ 0.40%', 'EX. 12" W.M.'), or None."""
    t = text.translate({0x201D: '"', 0x2033: '"'})
    sz = _SIZE.search(t)
    if not sz:
        return None
    rest = t[sz.end():]
    system = ""
    for name, rx in _SYSTEMS:
        if re.search(r"\b(?:" + rx + r")(?![A-Z])", rest, re.I):
            system = name
            break
    mat = _MAT.search(rest)
    if not system and not mat:
        return None
    size = float(sz.group(1))
    if not 1.5 <= size <= 96:
        return None
    sl = _SLOPE.search(rest)
    m = mat.group(1).upper().replace(".", "") if mat else ""
    name = " ".join(x for x in (f"{size:g}\"", m, _SHORT.get(system, ""))
                    if x)
    return {"size": size, "system": system, "name": name,
            "slope": float(sl.group(1)) if sl else None}


def profile_zones(page):
    """Rects of profile views: a column of 5 or more evenly spaced
    elevation numbers going down the page, across to the matching column
    on the far side (or to the page's edge)."""
    cols = {}
    for w in page.get_text("words"):
        if _ELEV_NUM.match(w[4]):
            cols.setdefault(round((w[0] + w[2]) / 2 / 6), []).append(w)
    axes = []
    for ws in cols.values():
        if len(ws) < 5:
            continue
        ws.sort(key=lambda w: w[1])
        vals = [float(w[4]) for w in ws]
        ys = [(w[1] + w[3]) / 2 for w in ws]
        dv = [vals[i] - vals[i + 1] for i in range(len(vals) - 1)]
        dy = [ys[i + 1] - ys[i] for i in range(len(ys) - 1)]
        if min(dv) <= 0 or max(dv) - min(dv) > 1e-6 or \
                max(dy) - min(dy) > max(2.0, 0.08 * dy[0]):
            continue
        axes.append(fitz.Rect(min(w[0] for w in ws), ys[0] - dy[0] / 2,
                              max(w[2] for w in ws), ys[-1] + dy[0] / 2))
    axes.sort(key=lambda r: r.x0)
    zones, used = [], set()
    for i, a in enumerate(axes):
        if i in used:
            continue
        used.add(i)
        far = next((j for j in range(i + 1, len(axes)) if j not in used and
                    abs(axes[j].y0 - a.y0) < 12 and
                    abs(axes[j].y1 - a.y1) < 12), None)
        if far is not None:
            used.add(far)
            zones.append(fitz.Rect(a.x0, a.y0, axes[far].x1, a.y1))
        else:
            zones.append(fitz.Rect(a.x0, a.y0, page.rect.width, a.y1))
    return zones


# ---- numbers that may be read wrong ------------------------------------

def readings(text):
    """Every way a number from a scan could read with one blurred digit:
    the number as read first, then each one-digit swap among look-alikes
    (0/6/8, 3/8, 5/6, 1/7). The decimal point stays where it is."""
    out = [text]
    for i, ch in enumerate(text):
        for alt in CONFUSED.get(ch, ""):
            t = text[:i] + alt + text[i + 1:]
            if t not in out:
                out.append(t)
    return out


def _scan_boxes(page):
    """Rects of text a scan's OCR put on the page (drawn invisibly, render
    mode 3): numbers there may be blurred."""
    out = []
    try:
        for sp in page.get_texttrace():
            if sp.get("type") == 3:
                out.append(fitz.Rect(sp["bbox"]))
    except Exception:                                     # noqa: BLE001
        pass
    return out


def _unsure(rect, boxes):
    return any(fitz.Rect(rect).intersects(b) for b in boxes)


# ---- the scales of a profile view ---------------------------------------

def _fit(pairs):
    """Least squares v = a*u + b for [(u, v)]; None with fewer than 2."""
    if len(pairs) < 2:
        return None
    n = len(pairs)
    su = sum(u for u, _ in pairs)
    sv = sum(v for _, v in pairs)
    suu = sum(u * u for u, _ in pairs)
    suv = sum(u * v for u, v in pairs)
    den = n * suu - su * su
    if abs(den) < 1e-9:
        return None
    a = (n * suv - su * sv) / den
    return a, (sv - a * su) / n


def elevation_scale(page, zone):
    """(a, b): elevation = a * y + b on this profile, from its axis."""
    words = page.get_text("words")
    cols = {}
    for w in words:
        if not _ELEV_NUM.match(w[4]):
            continue
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if not (zone.x0 - 30 <= cx <= zone.x1 + 30 and
                zone.y0 - 10 <= cy <= zone.y1 + 10):
            continue
        cols.setdefault(round(cx / 6), []).append((cy, float(w[4])))
    best = max(cols.values(), key=len, default=[])
    if len(best) < 3:
        return None
    return _fit(best)


_STA_AXIS = re.compile(r"^(\d{1,3})\+(\d{2}(?:\.\d{1,2})?)$")


def station_scale(page, zone):
    """(c, d): station (ft) = c * x + d, from the station row along the
    profile's bottom (or top)."""
    rows = {}
    for w in page.get_text("words"):
        m = _STA_AXIS.match(w[4])
        if not m:
            continue
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if not (zone.x0 - 40 <= cx <= zone.x1 + 40 and
                zone.y0 - 40 <= cy <= zone.y1 + 40):
            continue
        rows.setdefault(round(cy / 5), []).append(
            (cx, int(m.group(1)) * 100 + float(m.group(2))))
    best = max(rows.values(), key=len, default=[])
    if len(best) < 2:
        return None
    fit = _fit(best)
    return fit if fit and fit[0] > 0 else None


# ---- what is written in the profile -------------------------------------

def _blocks(lines, zone):
    """Callouts: the profile's lines grouped into stacks (a line and the
    lines just under it, in the same column)."""
    inside = [(t, r) for t, r in lines
              if fitz.Rect(zone.x0 - 20, zone.y0 - 60, zone.x1 + 20,
                           zone.y1 + 20).contains(fitz.Rect(r).tl)]
    inside.sort(key=lambda x: (x[1].y0, x[1].x0))
    used = [False] * len(inside)
    out = []
    for i, (t, r) in enumerate(inside):
        if used[i]:
            continue
        used[i] = True
        stack, last = [(t, r)], r
        for j in range(i + 1, len(inside)):
            t2, r2 = inside[j]
            if used[j]:
                continue
            if -3 <= r2.y0 - last.y1 <= max(4.0, last.height) and \
                    abs(r2.x0 - r.x0) <= 12:
                stack.append((t2, r2))
                used[j] = True
                last = r2
        box = fitz.Rect(stack[0][1])
        for _t, rr in stack[1:]:
            box |= rr
        out.append({"lines": stack, "text": " ".join(s for s, _ in stack),
                    "rect": box})
    return out


def _station_in(text):
    m = re.search(r"\bSTA\.?\s*(\d{1,3})\+(\d{2}(?:\.\d{1,2})?)", text, re.I)
    return int(m.group(1)) * 100 + float(m.group(2)) if m else None


def _num_rect(block, value_text):
    for t, r in block["lines"]:
        if value_text in t:
            return r
    return block["rect"]


def _circles(page, zone):
    """Small round things drawn in the profile (a crossing pipe is drawn
    as its section): [(centre, diameter in points)]."""
    out = []
    try:
        drawings = page.get_drawings()
    except Exception:                                     # noqa: BLE001
        return out
    for d in drawings:
        its = d.get("items") or []
        r = fitz.Rect(d.get("rect") or (0, 0, 0, 0))
        if not zone.contains(r.tl) or r.width < 2 or r.width > 60:
            continue
        if abs(r.width - r.height) > 0.25 * r.width:
            continue
        if sum(1 for x in its if x[0] == "c") >= 3:
            out.append((fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2),
                        r.width))
    return out


def _main_pipe(blocks):
    """The profile's own pipe: size (in) and slope (%) from its label."""
    size = slope = None
    name = ""
    for b in blocks:
        if _CROSS.search(b["text"]):
            continue
        lab = pipe_label(b["text"])
        if lab and lab.get("slope") is not None:
            return lab["size"], lab["slope"], lab["name"]
        if lab and size is None:
            size, name = lab["size"], lab["name"]
    return size, slope, name


def _structures(blocks, sta_of_x, boxes):
    """[{"station", "inverts": [{"io", "text", "unsure", "rect"}], "tag"}]
    from the callouts that carry a station and an invert."""
    out = []
    for b in blocks:
        t = b["text"]
        if _CROSS.search(t):
            continue
        invs = list(_INV.finditer(t))
        if not invs:
            continue
        sta = _station_in(t)
        if sta is None and sta_of_x is not None:
            sta = sta_of_x((b["rect"].x0 + b["rect"].x1) / 2)
        if sta is None:
            continue
        tag = _TAG.search(t)
        rec = {"station": sta, "tag": tag.group(0) if tag else "",
               "inverts": []}
        for m in invs:
            v = m.group("el")
            r = _num_rect(b, v)
            rec["inverts"].append({
                "io": (_IO.search(m.group("mid") or "") or
                       re.match("$", "")).group(0).upper(),
                "text": v, "unsure": _unsure(r, boxes), "rect": r})
        out.append(rec)
    out.sort(key=lambda s: s["station"])
    return out


# ---- the main pipe's invert, with blurred digits sorted out -------------

def _pick_inverts(structs, slope):
    """For each run between structures, the invert leaving the upper one
    and arriving at the lower one, each reading tried when a digit may be
    blurred; the reading that fits the labelled slope wins. Returns
    ([(station, invert)], notes)."""
    pts, notes = [], []
    for a, b in zip(structs, structs[1:]):
        length = b["station"] - a["station"]
        if length <= 0:
            continue
        outs = [i for i in a["inverts"] if i["io"] == "OUT"] or a["inverts"]
        ins = [i for i in b["inverts"] if i["io"] == "IN"] or b["inverts"]
        best = None
        for ia in outs:
            for ib in ins:
                ra = readings(ia["text"]) if ia["unsure"] else [ia["text"]]
                rb = readings(ib["text"]) if ib["unsure"] else [ib["text"]]
                for k, va in enumerate(ra):
                    for m, vb in enumerate(rb):
                        fa, fb = float(va), float(vb)
                        got = (fa - fb) / length * 100
                        miss = abs(got - slope) if slope is not None else \
                            (0 if fa >= fb else 99)
                        cost = (round(miss, 3), k + m)
                        if best is None or cost < best[0]:
                            best = (cost, ia, va, ib, vb)
        if best is None:
            continue
        (_miss, _swaps), ia, va, ib, vb = best
        for inv, v, s in ((ia, va, a), (ib, vb, b)):
            if inv["unsure"] and v != inv["text"]:
                notes.append(f"{s['tag'] or fmt_station(s['station'])}: "
                             f"invert read as {inv['text']}, taken as {v} "
                             f"(fits the {slope:g}% slope)"
                             if slope is not None else
                             f"invert read as {inv['text']} or {v}")
        if not pts or abs(pts[-1][0] - a["station"]) > 1e-6:
            pts.append((a["station"], float(va)))
        else:
            pts[-1] = (a["station"], float(va))
        pts.append((b["station"], float(vb)))
    return pts, notes


def invert_at(pts, sta):
    """The main pipe's invert at a station: straight between the two
    structures either side; None outside them."""
    for (s0, e0), (s1, e1) in zip(pts, pts[1:]):
        if s0 - 1e-6 <= sta <= s1 + 1e-6 and s1 > s0:
            return e0 + (e1 - e0) * (sta - s0) / (s1 - s0)
    return None


# ---- the crossings --------------------------------------------------------

def _kind(kw):
    k = kw.upper().replace(".", "").replace(" ", "")
    if k.startswith(("TOP", "TOP")):
        return "top"
    if k.startswith(("BOT", "BOP", "INV", "IE")):
        return "bottom"
    return "centre"


def _utility(text):
    lab = pipe_label(text)
    if lab:
        return lab["name"], lab["size"], lab["system"]
    m = _UTIL.search(text)
    sz = _SIZE.search(text)
    return ((m.group(0).upper() if m else "Crossing"),
            float(sz.group(1)) if sz else None, "")


def _status(clear, need):
    if clear is None:
        return "no level"
    if clear < 0:
        return "clash"
    if clear < need - 1e-6:
        return "too close"
    return "ok"


_WORST = {"clash": 0, "too close": 1, "ok": 2, "no level": 3}


def page_crossings(page, min_clear_ft=MIN_CLEAR_FT, sheet=""):
    """The crossings on one sheet's profile views: [{"page", "sheet",
    "station", "utility", "size_in", "level" (as written or read),
    "readings" (more than one when a digit is blurred), "kind" (top /
    bottom / centre), "main_invert", "main_crown", "above", "clearance"
    (ft, the worst reading), "status", "note", "rect"}]."""
    out = []
    zones = []
    for z in sorted(profile_zones(page), key=lambda z: -z.width):
        # an axis on both sides can come back as its own zone too
        if not any((z & k).get_area() > 0.6 * z.get_area() for k in zones):
            zones.append(z)
    if not zones:
        return out
    page_lines = lines(page)
    boxes = _scan_boxes(page)
    for zone in zones:
        el = elevation_scale(page, zone)
        st = station_scale(page, zone)
        sta_of_x = (lambda x, st=st: st[0] * x + st[1]) if st else None
        el_of_y = (lambda y, el=el: el[0] * y + el[1]) if el else None
        blocks = _blocks(page_lines, zone)
        size, slope, main_name = _main_pipe(blocks)
        structs = _structures(blocks, sta_of_x, boxes)
        pts, notes = _pick_inverts(structs, slope)
        circles = _circles(page, zone)
        main_ft = (size or 0) / 12.0
        for b in blocks:
            t = b["text"]
            if _TAG.search(t) and not _CROSS.search(t):
                continue
            m = _ELEV_WORD.search(t)
            if not (_CROSS.search(t) or (m and _UTIL.search(t))):
                continue
            if b in [] or (pipe_label(t) or {}).get("name") == \
                    main_name and not _CROSS.search(t) and not m:
                continue
            name, sz, system = _utility(t)
            sz_ft = (sz or 0) / 12.0
            # where it is drawn: the nearest small circle to the callout
            near = None
            cb = b["rect"]
            cc = fitz.Point((cb.x0 + cb.x1) / 2, (cb.y0 + cb.y1) / 2)
            for c, dia in circles:
                d = math.hypot(c.x - cc.x, c.y - cc.y)
                if d < 160 and (near is None or d < near[2]):
                    near = (c, dia, d)
            sta = _station_in(t)
            if sta is None and sta_of_x is not None:
                sta = sta_of_x(near[0].x if near else cc.x)
            drawn = el_of_y(near[0].y) if near and el_of_y else None
            kind = _kind(m.group("kw")) if m else "centre"
            text = m.group("el") if m else None
            unsure = bool(text) and _unsure(_num_rect(b, text), boxes)
            vals = []
            if text:
                cands = readings(text) if unsure else [text]
                if unsure and drawn is not None:
                    # the drawing's own scale says which reading it is
                    tol = max(0.35, abs(el[0]) * 4)
                    centre_of = {"top": lambda v: v - sz_ft / 2,
                                 "bottom": lambda v: v + sz_ft / 2,
                                 "centre": lambda v: v}[kind]
                    fit = [c for c in cands
                           if abs(centre_of(float(c)) - drawn) <= tol]
                    cands = fit or cands[:1]
                elif unsure:
                    cands = cands[:2] if len(cands) > 1 else cands
                vals = cands
            elif drawn is not None:
                kind = "centre"
                vals = [f"{_c2(drawn):.2f}"]
            inv = invert_at(pts, sta) if sta is not None else None
            rec = {"page": page.number, "sheet": sheet, "station": sta,
                   "station_text": fmt_station(sta) if sta is not None
                   else "", "utility": name, "system": system,
                   "size_in": sz, "kind": kind, "level": text or
                   (vals[0] if vals else None), "readings": vals,
                   "main": main_name, "main_invert": inv,
                   "main_crown": inv + main_ft if inv is not None else None,
                   "rect": list(b["rect"] | (fitz.Rect(near[0], near[0]) +
                                             (-near[1], -near[1], near[1],
                                              near[1]) if near else b["rect"])),
                   "from_drawing": not text and drawn is not None}
            worst = None
            for v in vals:
                lv = float(v)
                bottom = {"top": lv - sz_ft, "bottom": lv,
                          "centre": lv - sz_ft / 2}[kind]
                top = bottom + sz_ft
                if inv is None:
                    continue
                crown = inv + main_ft
                above = (bottom + top) / 2 >= (inv + crown) / 2
                clear = bottom - crown if above else inv - top
                if worst is None or clear < worst[0]:
                    worst = (clear, above)
            rec["clearance"] = _c2(worst[0]) if worst else None
            rec["above"] = worst[1] if worst else None
            rec["status"] = _status(rec["clearance"], min_clear_ft)
            rec["note"] = _note(rec, unsure, min_clear_ft)
            out.append(rec)
        for n in notes:
            out.append({"page": page.number, "sheet": sheet, "station": None,
                        "station_text": "", "utility": main_name or "Main",
                        "status": "note", "note": n, "readings": [],
                        "rect": list(zone), "clearance": None})
    out.sort(key=lambda r: (r["station"] is None, r["station"] or 0))
    return out


def _note(r, unsure, need):
    bits = []
    if len(r["readings"]) > 1:
        bits.append(" or ".join(r["readings"]) + " (a digit is blurred: "
                    "check the sheet)")
    elif unsure and r["readings"] and r["readings"][0] != r["level"]:
        bits.append(f"read as {r['level']}, taken as {r['readings'][0]} "
                    "(where it is drawn)")
    if r.get("from_drawing"):
        bits.append("level read from where it is drawn")
    if r["main_invert"] is None:
        bits.append("no invert of the main pipe here")
    elif r["clearance"] is not None:
        where = "above" if r["above"] else "below"
        bits.append(f"{_c2(r['clearance']):.2f} ft clear, {where} the main "
                    f"(needs {need:g} ft)")
    return "; ".join(bits)


def check(doc, pages=None, min_clear_ft=MIN_CLEAR_FT, progress=None):
    """page_crossings() for every plan-and-profile sheet (or `pages`)."""
    out = []
    pages = range(doc.page_count) if pages is None else pages
    for k, p in enumerate(pages):
        if progress and progress(k, len(pages)):
            break
        page = doc[p]
        try:
            from .overlay import sheet_number
            sheet = sheet_number(page)
        except Exception:                                 # noqa: BLE001
            sheet = ""
        out += page_crossings(page, min_clear_ft, sheet or f"Page {p + 1}")
    return out


def summary(results):
    cs = [r for r in results if r["status"] != "note"]
    n = {s: sum(1 for r in cs if r["status"] == s) for s in _WORST}
    blurred = sum(1 for r in cs if len(r.get("readings") or []) > 1)
    return (f"{len(cs)} crossing(s): {n['clash']} clash, {n['too close']} "
            f"too close, {n['ok']} clear" +
            (f", {n['no level']} with no level" if n["no level"] else "") +
            (f"; {blurred} with a blurred digit, both readings checked"
             if blurred else "") + ".")


def marks(results, statuses=("clash", "too close")):
    """Clouds on the crossings that clash or are too close (and on numbers
    whose digit is blurred), each with its note."""
    out = []
    for r in results:
        blurred = len(r.get("readings") or []) > 1
        if r["status"] not in statuses and not blurred:
            continue
        rect = fitz.Rect(r["rect"]) + (-6, -6, 6, 6)
        color = [0.86, 0.1, 0.1] if r["status"] == "clash" else \
            [0.93, 0.5, 0.0]
        out.append((r["page"], "add_cloud", {
            "rect": list(rect), "color": color,
            "subject": "Pipe crossing",
            "note": f"{r['status'].upper()}: {r['utility']} at STA "
                    f"{r['station_text']} - {r['note']}"}))
    return out


def rows(results):
    """Rows for a spreadsheet."""
    head = ["Sheet", "Station", "Crossing", "Level", "Main invert",
            "Main crown", "Clearance (ft)", "Status", "Note"]
    body = []
    for r in results:
        body.append([r["sheet"], r["station_text"], r["utility"],
                     " or ".join(r.get("readings") or []) or "",
                     "" if r.get("main_invert") is None else
                     f"{_c2(r['main_invert']):.2f}",
                     "" if r.get("main_crown") is None else
                     f"{_c2(r['main_crown']):.2f}",
                     "" if r.get("clearance") is None else
                     f"{_c2(r['clearance']):.2f}", r["status"], r["note"]])
    return [head] + body
