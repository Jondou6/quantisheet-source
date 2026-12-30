"""Find common symbols with no legend and no sample (gap 40, Dec 30 2026).

Count Symbol needs a boxed sample and Count Legend Symbols needs a
legend. Plenty of sets have neither for the everyday symbols: a duplex
receptacle, a switch, a smoke detector, a ceiling diffuser. A CAD set
draws every copy of a symbol from the same block, so the copies are the
same small group of strokes, again and again. This finds those groups
with no sample, and names the common ones from their shape:

    find(page, per_ft=None) -> [{name, known, why, conf, n, rects, sample,
                                 shape}]
        groups of the same small drawing found MIN_COPIES or more times
        on the plan (outside the title block, schedules, legends and
        notes; one per spot; copies with a count mark on them left out),
        the named ones first. `name` is the common
        symbol it looks like ("Duplex receptacle", "Switch", "Ceiling
        diffuser"...) when its shape or the letters in it say so, else
        "Symbol A", "Symbol B"... known False. rects are page
        (unrotated) rectangles.
    review_marks(pno, groups, doc) -> count marks, every one in review
        (out of the totals until a person accepts it), each group under
        "<name> (no legend)".

It runs on the computer with no internet and no trained model: the
matching is "drawn the same way", the naming is a short list of shape
rules (SHAPES) and the letters printed in the symbol (LETTERS). A name
is a suggestion - that is why every count goes to review.

Nothing here imports Qt.
"""
import math
import re

MIN_COPIES = 3
MAX_COPIES = 600            # more than this: a hatch or a pattern
MIN_PT = 3.0                # smaller: a dot, an arrowhead
MAX_PT = 36.0               # bigger with no scale: not a device symbol
MAX_FT = 4.5                # with a scale: about a 2x4 fixture at most
REVIEW_TAG = " (no legend)"

# letters printed inside a symbol -> what it usually is
LETTERS = {
    "S": "Switch", "S2": "Switch (2-pole)", "S3": "Switch (3-way)",
    "S4": "Switch (4-way)", "SD": "Smoke detector", "SM": "Motor switch",
    "SOS": "Occupancy sensor switch", "OS": "Occupancy sensor",
    "D": "Dimmer switch", "T": "Thermostat", "J": "Junction box",
    "SMK": "Smoke detector", "SD/CO": "Smoke / CO detector",
    "CO": "CO detector (or cleanout)", "HD": "Heat detector",
    "F": "Fire alarm strobe", "FS": "Fire alarm strobe",
    "H": "Fire alarm horn", "HS": "Fire alarm horn / strobe",
    "P": "Pull station", "PS": "Pull station",
    "TV": "TV outlet", "WP": "Weatherproof receptacle",
    "GFI": "GFCI receptacle", "GFCI": "GFCI receptacle",
    "USB": "USB receptacle", "FD": "Floor drain", "HB": "Hose bibb",
    "CR": "Card reader", "C": "Camera", "M": "Motor", "EM": "Emergency light",
    "X": "Exit sign", "EX": "Exit sign", "V": "Volume damper",
    "SP": "Speaker", "TS": "Temperature sensor",
}


def _uf(n):
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    return find, union


def _small_paths(paths, lim):
    out = []
    for p in paths:
        r = p.get("rect")
        if r is None:
            continue
        w, h = r.width, r.height
        if max(w, h) > lim or max(w, h) < 0.4:
            continue
        if p.get("fill") is not None and p.get("color") is None and \
                max(p["fill"][:3]) > 0.85:
            continue                     # a white mask
        out.append(p)
    return out


def _cluster(paths, grow=0.6, cell=12.0):
    """Paths that touch (bounding boxes within `grow`) joined."""
    find, union = _uf(len(paths))
    grid = {}
    for i, p in enumerate(paths):
        r = p["rect"]
        for gx in range(int((r.x0 - grow) // cell), int((r.x1 + grow)
                                                       // cell) + 1):
            for gy in range(int((r.y0 - grow) // cell),
                            int((r.y1 + grow) // cell) + 1):
                grid.setdefault((gx, gy), []).append(i)
    for ids in grid.values():
        if len(ids) > 300:
            continue                 # a hatch or a dense pattern
        for a in range(len(ids)):
            ra = paths[ids[a]]["rect"]
            for b in range(a + 1, len(ids)):
                rb = paths[ids[b]]["rect"]
                if ra.x0 - grow <= rb.x1 and rb.x0 - grow <= ra.x1 and \
                        ra.y0 - grow <= rb.y1 and rb.y0 - grow <= ra.y1:
                    union(ids[a], ids[b])
    groups = {}
    for i in range(len(paths)):
        groups.setdefault(find(i), []).append(paths[i])
    return list(groups.values())


def _dirs(lines):
    out = []
    for a, b in lines:
        L = math.dist((a.x, a.y), (b.x, b.y))
        if L > 0:
            out.append((math.degrees(math.atan2(b.y - a.y, b.x - a.x))
                        % 180.0, L))
    return out


def _features(ps, rect):
    """Shape counts of one cluster: curves, lines, rects, filled, and the
    line directions (for parallel / crossing)."""
    c = ln = re_ = 0
    filled = False
    lines = []
    cpts = []
    seen = []
    for p in ps:
        f = p.get("fill")
        if f is not None and max(f[:3]) < 0.4:
            filled = True
        for it in p.get("items", ()):
            k = it[0]
            if k == "c":
                c += 1
                cpts += [it[1], it[-1]] + list(it[2:-1])
            elif k == "l":
                a, b = it[1], it[2]
                ka = (round(a.x, 1), round(a.y, 1))
                kb = (round(b.x, 1), round(b.y, 1))
                if ka == kb or any({ka, kb} == {q, r} for q, r in seen):
                    continue             # a stroke drawn twice, a dot
                seen.append((ka, kb))
                ln += 1
                lines.append((a, b))
            elif k in ("re", "qu"):
                re_ += 1
    cw = ch = 0.0
    if cpts:
        xs = [q.x for q in cpts]
        ys = [q.y for q in cpts]
        cw, ch = max(xs) - min(xs), max(ys) - min(ys)
    return {"c": c, "l": ln, "re": re_, "fill": filled, "lines": lines,
            "w": rect.width, "h": rect.height, "cw": cw, "ch": ch}


def _size_bin(v):
    return int(round(math.log(max(v, 0.5)) / math.log(1.1)))


def _key(ft, text):
    w, h = ft["w"], ft["h"]
    lo, hi = sorted((w, h))
    asp = round(lo / hi, 1) if hi else 0
    return (min(ft["c"], 24), min(ft["l"], 24), ft["re"], ft["fill"],
            asp, _size_bin(hi), text)


def _parallel(ds, tol=8.0):
    return len(ds) >= 2 and all(
        min(abs(d - ds[0][0]), 180 - abs(d - ds[0][0])) <= tol
        for d, _L in ds)


def _crossing(ds, tol=10.0):
    if len(ds) != 2:
        return False
    a, b = ds[0][0], ds[1][0]
    d = min(abs(a - b), 180 - abs(a - b))
    return abs(d - 90) <= tol


def name_of(ft, text):
    """(name, why) for a cluster's shape, or (None, why)."""
    t = re.sub(r"[^A-Z0-9/]", "", (text or "").upper())
    if t in LETTERS:
        return LETTERS[t], f"the letters \"{t}\" printed in it"
    lo, hi = sorted((ft["w"], ft["h"]))
    square = hi and lo / hi >= 0.85
    ds = _dirs(ft["lines"])
    clo, chi = sorted((ft.get("cw", 0.0), ft.get("ch", 0.0)))
    round_ = ft["c"] >= 4 and chi > 0 and clo / chi >= 0.85
    if round_ and not t:
        short = [d for d in ds if d[1] <= 1.3 * chi]
        if ft["l"] == 0:
            if ft["fill"]:
                return "Sprinkler head", "a small filled circle"
            return "Round fixture (light or sprinkler)", "a plain circle"
        if len(ds) == 2 and _parallel(ds) and len(short) == 2:
            return "Duplex receptacle", \
                "a circle with two short parallel lines"
        if len(ds) == 4 and _parallel(ds):
            return "Quadplex receptacle", \
                "a circle with four short parallel lines"
        if len(ds) == 1:
            return "Single receptacle", "a circle with one short line"
        if _crossing(ds):
            return "Round fixture with a cross (light or sprinkler)", \
                "a circle with a cross through it"
    if ft["c"] == 0 and not t:
        boxy = ft["re"] >= 1 or ft["l"] >= 4
        diag = [d for d in ds if 30 <= d[0] <= 60 or 120 <= d[0] <= 150]
        if square and boxy and len(diag) >= 2:
            return "Ceiling diffuser (supply)", \
                "a square with both diagonals"
        if square and boxy and len(diag) == 1:
            return "Return / exhaust grille", "a square with one diagonal"
        if not square and boxy and len(diag) >= 2 and lo / hi <= 0.6:
            return "Light fixture (troffer)", \
                "a long box with diagonals"
        if ft["l"] == 3 and ft["re"] == 0:
            return ("Data / telephone outlet" + (" (filled)" if ft["fill"]
                                                 else ""),
                    "a triangle")
    return None, "drawn the same way each time"


def _letters(words, rect):
    """Short words printed inside the cluster."""
    got = []
    for w in words:
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if rect.x0 - 1 <= cx <= rect.x1 + 1 and \
                rect.y0 - 1 <= cy <= rect.y1 + 1 and len(w[4]) <= 5:
            got.append((w[0], w[4]))
    return "".join(t for _x, t in sorted(got))


def _texty(boxes):
    """Indexes of clusters that sit in a row of others the same height a
    letter apart - vector text (a CAD font drawn as lines), not
    symbols."""
    out = set()
    cell = 20.0
    grid = {}
    for i, r in enumerate(boxes):
        grid.setdefault((int(r.x0 // cell), int(r.y0 // cell)), []).append(i)
    for i, r in enumerate(boxes):
        h = r.height or 1
        gx, gy = int(r.x0 // cell), int(r.y0 // cell)
        near = 0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    if j == i:
                        continue
                    q = boxes[j]
                    if abs(q.height - h) > 0.25 * h:
                        continue
                    if abs((q.y0 + q.y1) / 2 - (r.y0 + r.y1) / 2) > 0.2 * h:
                        continue
                    gap = max(q.x0 - r.x1, r.x0 - q.x1)
                    if gap < 0.6 * h:
                        near += 1
        if near >= 1 and h < 12:
            out.add(i)
    return out


def find(page, per_ft=None):
    import fitz
    try:
        paths = page.get_drawings()
    except Exception:                                     # noqa: BLE001
        return []
    lim = MAX_PT
    if per_ft:
        lim = max(12.0, min(90.0, MAX_FT * per_ft))
    # markups (count marks, tags, notes) are not part of the drawing; a
    # room's outline is big and holds the symbols, so only small ones
    try:
        marks = [fitz.Rect(a.rect) + (-1, -1, 1, 1) for a in page.annots()]
    except Exception:                                     # noqa: BLE001
        marks = []

    small_marks = [m for m in marks if max(m.width, m.height) <= 40]

    def marked(r):
        return any(m.contains(r) for m in small_marks)
    small = [p for p in _small_paths(paths, lim) if not marked(p["rect"])]
    if not small:
        return []
    clusters = _cluster(small)
    try:
        words = page.get_text("words")
    except Exception:                                     # noqa: BLE001
        words = []
    # words and drawings are both in page (unrotated) coordinates
    words = [w for w in words if not marked(fitz.Rect(w[:4]))]
    boxes, feats = [], []
    for ps in clusters:
        r = fitz.Rect(ps[0]["rect"])
        for p in ps[1:]:
            r |= p["rect"]
        if max(r.width, r.height) < MIN_PT or \
                max(r.width, r.height) > lim * 1.1 or len(ps) > 40:
            boxes.append(None)
            feats.append(None)
            continue
        boxes.append(r)
        feats.append(_features(ps, r))
    real = [i for i, b in enumerate(boxes) if b is not None]
    texty = _texty([boxes[i] for i in real])
    by = {}
    for k, i in enumerate(real):
        if k in texty:
            continue
        ft = feats[i]
        if ft["c"] + ft["l"] + ft["re"] < 2 and not ft["fill"]:
            continue                     # one stroke: a tick, a leader
        text = _letters(words, boxes[i])
        if text and re.search(r"\d{2,}", text):
            text = "#"                   # numbered tags: one kind
        by.setdefault(_key(ft, text), []).append((boxes[i], ft, text))
    out = []
    for key, mem in by.items():
        if not MIN_COPIES <= len(mem) <= MAX_COPIES:
            continue
        if key[-1] == "#":
            continue                     # door / room / keynote tags
        # a copy with a count mark on it is counted already
        rects = [m[0] for m in mem
                 if not any(c.intersects(m[0] + (-2, -2, 2, 2))
                            for c in small_marks)]
        try:
            from . import autocount
            rects = autocount._in_plan_area(page, rects)
        except Exception:                                 # noqa: BLE001
            pass
        if len(rects) < MIN_COPIES:
            continue
        ft, text = mem[0][1], mem[0][2]
        name, why = name_of(ft, text)
        out.append({"name": name, "known": name is not None, "why": why,
                    "n": len(rects), "rects": [tuple(r) for r in rects],
                    "sample": tuple(rects[0]), "text": text,
                    "shape": {k: ft[k] for k in ("c", "l", "re", "fill")},
                    "conf": 0.6 if name and text else
                    0.55 if name else 0.4})
    out.sort(key=lambda g: (not g["known"], -g["n"]))
    letter = 0
    seen = {}
    for g in out:
        if g["name"] is None:
            g["name"] = "Symbol " + chr(ord("A") + letter % 26) + (
                str(letter // 26 + 1) if letter >= 26 else "")
            letter += 1
        # two groups with the same name (a receptacle drawn at two sizes)
        n = seen.get(g["name"], 0)
        seen[g["name"]] = n + 1
        if n:
            g["name"] = f"{g['name']} ({n + 1})"
        g["why"] = (f"drawn the same way {g['n']} times on the plan; "
                    + (f"looks like a {g['name'].split(' (')[0].lower()} "
                       f"({g['why']})" if g["known"] else
                       "not one of the common symbols QuantiSheet knows "
                       "- name it")
                    + " - no legend or sample; check")
    return out


def review_marks(pno, groups, doc, color=(0.85, 0.35, 0.0)):
    """Count marks for the groups, all in review."""
    from . import annotate, autocount
    out = []
    for g in groups:
        hits = [{"page": pno, "rect": list(r), "score": g["conf"],
                 "method": "AI takeoff: symbols with no legend"
                           + annotate.REVIEW_SUFFIX} for r in g["rects"]]
        ms = autocount.count_marks(hits, g["name"] + REVIEW_TAG, doc, color)
        for _p, _k, payload in ms:
            payload["badge"] = True
            payload["dashes"] = [3, 2]
        out += ms
    return out
