"""Level subs' emailed PDF proposals, with plug numbers from past bids
(v21).

What's already there: leveling.py / level_core.py level bids line by line
(omissions, carries, buy-ins, plugs at this job's median), and bidtab.py
reads bid *tables* and keeps a library of past bid prices. A sub's
free-form quote PDF ("8 in PVC ... 1,200 LF $45.00 $54,000.00 ...
Exclusions: permits") couldn't be read, and plugs never used past bids.

* parse(pdf): bidder, line items (qty, unit, unit price, amount), lump-sum
  lines, total, alternates, exclusions, inclusions, plus a check that the
  lines add up to the total.
* to_bids(proposals): the {bidder: rows} shape leveling.run takes.
* suggest_plugs(leveling result, library): for every item a bidder left
  out, a plug from the past-bid library (bidtab.analyze, escalated median,
  same unit, closest description), else this job's median, with the source
  named. as_plugs() turns them into leveling plugs.
* exclusions_matrix(proposals): who excludes what, side by side.

Scanned quotes and photos are read with OCR (ocr.py) when Tesseract is
installed. The parser is pattern-based, no AI. Low-confidence lines are
left out, never guessed (see "check"). Nov 11: every value read keeps
where it came from in the file (page and rectangle), see parse().

Dec 21 (62 real quotes read no prices): the rows of a table are put back
together from where the words are, totals are read in the wordings subs
use, a quote with a total and no line items is one lump-sum line, and
drawings, spec sheets and surcharge letters are told apart from quotes. The
reading rules are in proposal_rows.py. Anything not certain is said in
"check", and goes with the bidder into the leveling and its Excel file.
"""
import difflib
import os
import re
import statistics

import fitz
from . import proposal_rows as R
from .dmoney import c2 as _c2

UNITS = r"LF|EA|CY|SY|SF|LS|TON|TONS|HR|HRS|GAL|AC|VF|VLF|DAY|DAYS|MO|WK|LB|CF"
# the one line of a quote that gives a total and no line items: the same
# words for every bidder, so lump sums line up with each other
LUMP_DESC = "Lump sum (whole quote)"
_MONEY = r"\$?\s?([\d,]+(?:\.\d{1,2})?)"
_ITEM = re.compile(rf"^(?:(\d{{1,3}})[.)]?\s+)?(.+?)\s+([\d,]+(?:\.\d+)?)\s+"
                   rf"({UNITS})\.?\s+{_MONEY}\s+{_MONEY}$", re.I)
_LUMP = re.compile(rf"^(?:(\d{{1,3}})[.)]?\s+)?(.+?)\s+(?:lump\s*sum|l\.?s\.?)"
                   rf"\s+{_MONEY}$", re.I)
_HEAD = re.compile(r"^\W{0,3}(exclusions?|excludes|excluded|not included|"
                   r"inclusions?|includes|qualifications?|clarifications?|"
                   r"notes?)\b\s*:?\s*(.*)$", re.I)
_BULLET = re.compile(r"^(?:[-•*▪‣○●·◦]+\s*|\(?\d{1,2}[.)]\s+|"
                     r"\(?[a-z][.)]\s+)", re.I)


def _f(v):
    return float(str(v).replace(",", "").replace("$", "").strip())


def _norm_desc(d):
    d = re.sub(r"(\d+)\s*(?:inch|in\.?)(?=\s|$)", r'\1"', d, flags=re.I)
    d = re.sub(r"\s{2,}", " ", d).strip(" .-:")
    return d


def _split_list(s):
    parts = re.split(r",|;|\band\b(?![^()]*\))", s)
    return [p.strip(" .-•*") for p in parts if p.strip(" .-•*")]


IMAGE_EXT = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif")
MIN_TEXT = 30            # fewer letters than this on a page: it's a scan


def _open(path):
    """A PDF, or a picture of a quote (a phone photo, a scan) as a PDF."""
    if path.lower().endswith(IMAGE_EXT):
        img = fitz.open(path)
        pdf = fitz.open("pdf", img.convert_to_pdf())
        img.close()
        return pdf
    return fitz.open(path)


def _clean(ln):
    return re.sub(r"\s+", " ", ln.replace("\u2013", "-")).strip()


def _line(cells, page):
    """One row of the page from its cells (proposal_rows.visual_rows)."""
    out = []
    for c in cells:
        t = _clean(" ".join(w for w, _r in c["words"]))
        if t:
            out.append(dict(c, text=t))
    words = [w for c in out for w in c["words"]]
    return {"text": _clean(" ".join(c["text"] for c in out)), "page": page,
            "words": words, "cells": out}


def _typed(text, page=0):
    """A line known by its text only (typed, or OCR without boxes)."""
    return {"text": text, "page": page, "words": [],
            "cells": [{"text": text, "words": []}]}


def located_lines(path, ocr=True, info=None, rows=True, pictures=False):
    """The quote's rows of text as a person sees them, each with where it
    is on the page: [{"text", "page", "words": [(word, (x0, y0, x1,
    y1))], "cells"}]. A table's columns are put back on one row, whatever
    order the PDF has them in; "cells" are the parts of the row with a
    wide gap between them. A scanned page (or a picture) is read with OCR
    when Tesseract is installed; `info` gets "ocr": "used", "unavailable"
    or "", and "big_page": the first page is a drawing sheet's size. A
    line OCR gave as text only has no words (so no place on the page).
    `pictures`: also read the words in a page's pictures."""
    out, used, missing = [], False, False
    with _open(path) as d:
        for n, page in enumerate(d):
            if n == 0 and info is not None:
                info["big_page"] = page.rect.width * page.rect.height > \
                    17.5 * 11.5 * 72 * 72
            text = page.get_text("text")
            words = None
            if ocr and len(re.sub(r"\s", "", text)) < MIN_TEXT:
                try:
                    from . import ocr as _ocr
                    try:
                        got = _ocr.ocr_page_lines(page)
                    except Exception:                     # noqa: BLE001
                        got = []
                    if got:
                        used = True
                        words = [w for ln in got for w in ln["words"]]
                        if not words:
                            text = "\n".join(ln["text"] for ln in got)
                            words = None
                    else:
                        text = _ocr.ocr_page(page)
                        used = True
                except Exception:                         # noqa: BLE001
                    missing = True
                if words is None:
                    for ln in text.splitlines():
                        ln = _clean(ln)
                        if ln:
                            out.append(_typed(ln, n))
                    continue
            if words is None:
                words = [(w, (x0, y0, x1, y1)) for x0, y0, x1, y1, w, _b,
                         _l, _no in page.get_text("words")]
                words = _apart(_single(page, words))
                words += _fields(page, words)
                more = _in_pictures(page, words) if pictures else []
                if more:
                    words, used = words + more, True
            for cells in R.visual_rows(words, page.rotation_matrix
                                       if page.rotation else None):
                ln = _line(cells, n)
                if ln["text"]:
                    out.append(ln)
    if info is not None:
        info["ocr"] = "used" if used else "unavailable" if missing else ""
    return out


def _fields(page, words):
    """What is typed in a fillable form's fields, when the page's text
    doesn't have it: [(text, box)]."""
    out = []
    for w in page.widgets() or []:
        v = str(w.field_value or "").strip()
        r = w.rect
        if w.field_type != fitz.PDF_WIDGET_TYPE_TEXT or not v or \
                "\n" in v or len(v) > 80:
            continue
        if any(b[0] < r.x1 and b[2] > r.x0 and b[1] < r.y1 and
               b[3] > r.y0 and _alnum(t) and _alnum(t) in _alnum(v)
               for t, b in words):
            continue
        # one box a word, as tall as a line of text
        y, h = (r.y0 + r.y1) / 2, min(r.height, 12) / 2
        x, step = r.x0, min(r.width / max(len(v), 1), 6)
        for t in v.split():
            out.append((t, (x, y - h, x + step * len(t), y + h)))
            x += step * (len(t) + 1)
    return out


def _single(page, words):
    """The page's words with bold that is made by printing the letters
    twice, a hair apart, read once. MuPDF gives the overlapping pieces as
    words of their own ("AL ALTERNA TERNATE TE")."""
    if len(words) > 5000:
        return words                           # a drawing, not a quote
    chars, seen, twice, n = [], {}, [], 0
    for b in page.get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            if abs(ln["dir"][1]) > 0.01:
                continue                       # turned text stays as it is
            for sp in ln["spans"]:
                n += 2                         # (a new piece of text)
                for ch in sp["chars"]:
                    c, r = ch["c"], ch["bbox"]
                    n += 1
                    c = " " if c.isspace() else c
                    near = 0.25 * max(r[2] - r[0], 1.0)
                    kx, ky = int(r[0] // 2), int(r[1] // 2)
                    # the second of "ll" is the next letter, not the same
                    if any(n - m > 1 and abs(q[0] - r[0]) <= near and
                           abs(q[1] - r[1]) <= 0.12 * (r[3] - r[1])
                           for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                           for q, m in seen.get((c, kx + dx, ky + dy), ())):
                        if c != " ":
                            twice.append(r)
                        continue
                    seen.setdefault((c, kx, ky), []).append((r, n))
                    chars.append((c, r))
    if len(twice) < 4:
        return words
    bands = []                                 # rows with doubled letters
    for r in sorted(twice, key=lambda r: r[1]):
        if bands and r[1] <= bands[-1][1] - 0.5 * (r[3] - r[1]):
            bands[-1] = (bands[-1][0], max(bands[-1][1], r[3]))
        else:
            bands.append((r[1], r[3]))

    def band(r):
        y = (r[1] + r[3]) / 2
        return next((i for i, (a, b) in enumerate(bands) if a <= y <= b),
                    None)
    rows, again = {}, {}
    for c, r in chars:
        if band(r) is not None:
            rows.setdefault(band(r), []).append((c, r))
    for r in twice:
        again[band(r)] = again.get(band(r), 0) + 1
    # bold printed twice doubles a good part of its row
    rows = {k: row for k, row in rows.items() if again.get(k, 0) >=
            max(4, 0.3 * sum(c != " " for c, _r in row))}
    out = [(w, r) for w, r in words if band(r) not in rows]
    for row in rows.values():
        last = None
        for c, r in sorted(row, key=lambda x: x[1][0]):
            if c == " ":
                last = None
            elif last and r[0] - last[1][2] <= 0.12 * (r[3] - r[1]):
                last[0] += c
                last[1] = (last[1][0], min(last[1][1], r[1]),
                           max(last[1][2], r[2]), max(last[1][3], r[3]))
            else:
                last = [c, tuple(r)]
                out.append(last)
    return [(w, tuple(r)) for w, r in out]


def _apart(words):
    """Without the pieces of a word that lie on the word itself ("TOTAL"
    with "AL" over its end): what is left of bold printed twice."""
    if len(words) > 5000:
        return words
    rows, out = {}, []
    for k, (w, r) in enumerate(words):
        rows.setdefault(int(r[1] // 4), []).append((k, w, r))
    for k, (w, r) in enumerate(words):
        wide = max(r[2] - r[0], 0.1)
        if not any(
                j != k and w in v and (len(v) > len(w) or j < k) and
                abs(b[1] - r[1]) <= 0.15 * (r[3] - r[1]) and
                min(b[2], r[2]) - max(b[0], r[0]) >= 0.8 * wide
                for q in (-1, 0, 1)
                for j, v, b in rows.get(int(r[1] // 4) + q, ())):
            out.append((w, r))
    return out


def _in_pictures(page, words):
    """Words that are part of a picture on the page (a form scanned in,
    with its blanks typed as text), read with OCR: those the page's own
    text doesn't have. [] when Tesseract isn't installed."""
    area = max(page.rect.width * page.rect.height, 1)
    if not any(fitz.Rect(x["bbox"]).get_area() >= 0.15 * area
               for x in page.get_image_info()):
        return []
    try:
        from . import ocr as _ocr
        got = [w for ln in _ocr.ocr_page_lines(page) for w in ln["words"]]
    except Exception:                                     # noqa: BLE001
        return []
    out = []
    for w, r in got:
        x, y = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        if not any(b[0] - 1 <= x <= b[2] + 1 and b[1] - 1 <= y <= b[3] + 1
                   for _t, b in words):
            out.append((w, r))
    return out


def text_lines(path, ocr=True, info=None):
    """The quote's lines of text (see located_lines)."""
    return [ln["text"] for ln in located_lines(path, ocr, info)]


def _union(rects):
    return [min(r[0] for r in rects), min(r[1] for r in rects),
            max(r[2] for r in rects), max(r[3] for r in rects)]


def _alnum(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _src(ln, part=None, last_number=False):
    """Where a value is: {"page", "rect"} for the whole line, for the
    words of `part` in it, or for the last number on it. None when the
    line has no place on the page (typed lines, OCR text without boxes)."""
    if not ln or not ln.get("words"):
        return None
    words = ln["words"]
    pick = None
    if last_number:
        for w, r in reversed(words):
            if re.search(r"\d", w):
                pick = [r]
                break
    elif part:
        want = [_alnum(t) for t in str(part).split()]
        want = [t for t in want if t]
        have = [_alnum(w) for w, _r in words]
        n = len(want)
        for i in range(len(have) - n + 1 if n else 0):
            if have[i:i + n] == want:
                pick = [r for _w, r in words[i:i + n]]
                break
        if pick is None and n:             # the words, wherever they are
            hits = [r for (w, r), h in zip(words, have) if h and h in want]
            pick = hits or None
    return {"page": ln["page"],
            "rect": [round(v, 3) for v in _union(
                pick or [r for _w, r in words])]}


class _Lists:
    """The exclusions and inclusions being read: which list a line belongs
    to, also when two lists stand side by side on the page."""

    def __init__(self, p):
        self.p, self.cols = p, []

    def open(self):
        return any(c["kind"] for c in self.cols)

    def close(self):
        self.cols = []

    def head(self, cell, kind, rest, L):
        x = cell.get("x0", 0.0)
        beside = [c for c in self.cols if abs(c["x"] - x) > 100 and
                  c["page"] == L["page"] and
                  abs(c["head_y"] - cell.get("y0", 0.0)) <= 30]
        col = {"x": x, "kind": kind, "page": L["page"], "first": True,
               "head_y": cell.get("y0", 0.0), "y": cell.get("y1"),
               "bullets": False, "plain": not rest, "last": None}
        self.cols = beside + [col]
        if kind and rest:
            for part in _split_list(rest):
                self.add(col, part, _src(L, part))

    def add(self, col, text, src):
        if not text or R.noise(text):
            return
        p, kind = self.p, col["kind"]
        p[kind].append(text)
        p["sources"][kind].append(src)
        col["last"] = len(p[kind]) - 1

    def take(self, cell, L, whole=False):
        """One line under a list's heading. False when it isn't part of
        the list."""
        if not self.cols:
            return False
        x = cell.get("x0", 0.0)
        left = [c for c in self.cols if c["x"] <= x + 15]
        col = max(left, key=lambda c: c["x"]) if left else self.cols[-1]
        t, kind = cell["text"], col["kind"]
        gap = 0.0
        if col["y"] is not None and cell.get("y0") is not None and \
                L["page"] == col["page"]:
            gap = (cell["y0"] - col["y"]) / max(cell["y1"] - cell["y0"], 1)
        elif L["page"] != col["page"]:
            gap = 9.0
        if kind is None:
            return False
        src = _src(L) if whole else _src(
            {"page": L["page"], "words": cell["words"]})
        m = _BULLET.match(t)
        if m and R.noise(t):
            return True
        if m:
            col.update(bullets=True, first=False, y=cell.get("y1"),
                       page=L["page"])
            self.add(col, t[m.end():].strip(), src)
            return True
        if R.noise(t):
            return "$" not in t
        last = col["last"]
        if last is not None and gap <= 0.9 and (
                t[:1].islower() or re.search(
                    r"(?:,|\band|\bor|\bfor|\bof|\bthe)$",
                    self.p[kind][last])) and "$" not in t:
            self.p[kind][last] += " " + t             # the line wrapped
            col["y"] = cell.get("y1")
            return True
        if R.ends_list(t) or "$" in t:
            return False
        if col["plain"] and not col["bullets"] and len(t) <= 110 and \
                gap <= (1.6 if col["first"] else 0.9):
            col.update(first=False, y=cell.get("y1"), page=L["page"])
            self.add(col, t, src)
            return True
        return False


def _amount_below(loc, i, at, used):
    """The amount of a total whose label ends row `i`: on one of the next
    rows, under the label or alone on its line. (value, row) or None."""
    L = loc[i]
    cell, pos = L["cells"][-1], 0
    for c in L["cells"]:
        if at < pos + len(c["text"]) + 1:
            cell = c
            break
        pos += len(c["text"]) + 1
    # a table's headings one under the other
    if any(R.is_header(x["text"]) and len(
            x["text"].split()) <= 3 for x in loc[max(0, i - 4):i]):
        return None
    for j in range(i + 1, min(i + 4, len(loc))):
        N = loc[j]
        if N["page"] != L["page"] or j in used:
            return None
        whole = R.amount_only(N["text"])
        if whole:
            return whole, j
        if whole == 0.0:                              # only the "$"
            continue
        # Dec 23 (a real quote): "Total", then "Notes:", then the amount
        if re.fullmatch(r"[A-Za-z][A-Za-z ]{0,19}:", N["text"].strip()):
            continue
        if cell.get("x0") is None:
            return None
        under = [c for c in N["cells"] if c["x0"] < cell["x1"] + 5 and
                 c["x1"] > cell["x0"] - 5]
        got = [v for v in (R.amount_only(c["text"]) for c in under) if v]
        if len(got) == 1 and len(under) == 1:
            return got[0], j
        if under:
            return None
    return None


def _span(L):
    """(top, bottom, left, right) of a row's words, or None."""
    rs = [fitz.Rect(r) for _w, r in L.get("words") or [] if r]
    if not rs:
        return None
    return (min(r.y0 for r in rs), max(r.y1 for r in rs),
            min(r.x0 for r in rs), max(r.x1 for r in rs))


def _amount_level_before(loc, i, used):
    """The amount alone on the row before a total's label that is really
    on the label's line: its box overlaps the label's line by at least
    40% and sits to the right of it. (value, row) or None."""
    if not i or (i - 1) in used or loc[i - 1]["page"] != loc[i]["page"]:
        return None
    v = R.amount_only(loc[i - 1]["text"])
    a, b = _span(loc[i - 1]), _span(loc[i])
    if not v or a is None or b is None:
        return None
    over = min(a[1], b[1]) - max(a[0], b[0])
    if over < 0.4 * min(a[1] - a[0], b[1] - b[0]) or a[2] < b[3]:
        return None
    return v, i - 1


def _amount_beside(loc, i, used):
    """A form's price printed over its blank, a little above or below the
    label's own line ("Set Price $ ______ for ..."). (value, row) or
    None."""
    L = loc[i]
    ws = L["words"]
    if not ws or "$" not in L["text"]:
        return None
    at = next((r for w, r in ws if w.strip("_ ") == "$" or
               re.fullmatch(r"\$_+", w)), None)
    if at is None:
        return None
    h = max(at[3] - at[1], 1)
    for j in (i - 1, i + 1):
        if not 0 <= j < len(loc) or j in used or \
                loc[j]["page"] != L["page"] or not loc[j]["words"]:
            continue
        near = sorted((r[0], r[2], w) for w, r in loc[j]["words"] if
                      abs((r[1] + r[3]) / 2 - (at[1] + at[3]) / 2) <= 1.2 * h
                      and at[2] - 3 <= r[0] <= at[2] + 110)
        text, end = "", None
        for x0, x1, w in near:             # digits the file keeps apart
            text += w if end is None or x0 - end <= 0.25 * h else " " + w
            end = x1
        v = R.amount_only(text.split(" ")[0]) if text else None
        if v:
            return v, j
    return None


def _form_amount(loc, i):
    """The one amount in dollars and cents near a form's "Set Price $",
    when its place over the blank can't be told: (value, row) or None."""
    got = {}
    for j in range(max(0, i - 2), min(len(loc), i + 3)):
        L = loc[j]
        if L["page"] != loc[i]["page"] or R.is_cap(L["text"], said=False):
            continue
        for v in re.findall(r"(?<![\d,.])\d[\d,]*\.\d\d(?![\d%])",
                            R.tidy(L["text"])):
            v = float(v.replace(",", ""))
            if v >= 100:
                got.setdefault(v, j)
    return next(iter(got.items())) if len(got) == 1 else None


def _is_cap(loc, i, tot, t):
    near = [loc[k]["text"] if 0 <= k < len(loc) and
            loc[k]["page"] == loc[i]["page"] else "" for k in (i - 1, i + 1)]
    return R.is_cap(t, near[0], near[1], bool(tot.get("said")))


def _choose_total(totals, sums):
    """The quote's total from every total written on it: (the one, why it
    is a guess or ""). A base bid comes before a grand total, that before
    a bare "Total". Two alike that differ are never guessed between: the
    total is left blank and the reason names them, unless the lines add up
    to one, or the last is the sum of the others."""
    if not totals:
        return None, ""
    subs = [t["value"] for t in totals if t["rank"] == R.SUBTOTAL]
    totals = [t for t in totals if t["rank"] != R.SUBTOTAL] or totals
    top = max(t["rank"] for t in totals)
    if top == R.SUBTOTAL and len(subs) > 1:
        return None, (f"It gives {len(subs)} subtotals and no total for the "
                      "whole quote (they add up to "
                      f"{_money_s(sum(subs))}) - check what the bid is.")
    best = [t for t in totals if t["rank"] == top]
    adds = [t for t in best if any(abs(t["value"] - s) <= 1.0
                                   for s in sums if s)]
    n = [t["value"] for t in best]
    # (one section's lines can add up to that section's own total)
    if adds and adds[-1]["value"] >= max(n) - 1:
        return adds[-1], ""
    vals = sorted({float(_c2(v)) for v in n})
    if len(vals) > 1:
        # the last being the sum of the others is the total of the sections
        if len(n) > 2 and abs(n[-1] - sum(n[:-1])) <= 1.0:
            return best[-1], ""
        said = " and ".join(_money_s(v) for v in vals[:6])
        return None, (f"It gives {said} as totals, so the total was left "
                      "blank - check which one is the bid" + (
                          f" (all {len(n)} add up to {_money_s(sum(n))})"
                          if top == R.TOTAL else "") + ".")
    pick, why = best[-1], []
    if pick["guess"]:
        why.append(f"{_money_s(pick['value'])} is a best guess: "
                   f"{pick['guess']}. Check it against the quote.")
    other = sorted({float(_c2(t["value"])) for t in totals
                    if t["rank"] >= R.TOTAL and
                    t["value"] > pick["value"] + 1})
    if other:
        why.append("It also states " + ", ".join(map(_money_s, other[:4])) +
                   f" - check that {_money_s(pick['value'])} is the bid.")
    return pick, " ".join(why)


def _money_s(v):
    return f"${_c2(v):,.2f}"


file_name_bidder = R.file_name_bidder


def priced_lines(p):
    """The lines to level: the quote's own, or - when it gives a total and
    no line items (Dec 21) - one lump-sum line at that total."""
    if p.get("lines"):
        return list(p["lines"])
    if p.get("total") is not None and p.get("kind", "quote") == "quote":
        S = p.get("sources") or {}
        return [{"item_no": "", "desc": LUMP_DESC, "qty": 1.0, "unit": "LS",
                 "price": p["total"], "amount": p["total"],
                 "src": S.get("total"), "src_amount": S.get("total"),
                 "lump": True}]
    return []


def parse(path, lines=None, customers=()):
    """Read a quote. Every value read from the file says where it came
    from: lines carry "src" (the line) and "src_amount" (the amount on
    it); "sources" has "bidder", "total", and lists alongside
    "exclusions", "inclusions", "alternates" and "unread" - each
    {"page", "rect"} in PDF points, or None when there is no place to
    point at (`lines` typed in, OCR that gave text only).

    "total_doubt": why the total needs a look, or why it was left blank
    ("" when it is clear). Two amounts that could both be the bid are
    never guessed between. "lump_sum": the quote gives a total and no line
    items, so it levels as one line (priced_lines). "total_split": when it was
    left blank, what the totals add up to. "unit_prices": a quote
    of rates with no total, which can't be leveled as a bid. "kind":
    "quote", or what else the file is ("drawing", "spec sheet",
    "surcharge letter", "supporting document") with "kind_why". A deduct
    alternate is a negative amount."""
    p = _parse(path, lines, customers)
    if lines is None and p["total"] is None and not p["lines"] and \
            not p["total_doubt"] and not p["ocr"]:
        # nothing to level: the labels may be in a picture of a form
        q = _parse(path, None, customers, pictures=True)
        if q["ocr"] == "used" and q["total"] is not None:
            q["total_doubt"] = q["total_doubt"] or (
                f"{_money_s(q['total'])} is a best guess: its label is in a "
                "picture on the page. Check it against the quote.")
            q["check"] = "Read from a scan (OCR) - check the numbers. " + \
                check(q)
            return q
    return p


def _parse(path, lines=None, customers=(), pictures=False):
    """See parse; `pictures`: read the words in pictures too."""
    info = {"ocr": "", "big_page": False}
    if lines is not None:
        loc = [_typed(ln) for ln in lines]
    else:
        loc = located_lines(path, info=info, pictures=pictures)
    p = {"file": os.path.basename(path), "path": os.path.abspath(path),
         "bidder": "", "lines": [],
         "total": None, "alternates": [], "exclusions": [], "inclusions": [],
         "unread": [], "total_doubt": "", "kind": R.QUOTE, "kind_why": "",
         "lump_sum": False, "total_split": 0.0, "unit_prices": [],
         "bidder_from": "",
         "bidder_note": "", "bidder_sure": False,
         "sources": {"bidder": None, "total": None, "exclusions": [],
                     "inclusions": [], "alternates": [], "unread": []}}
    S = p["sources"]
    who = R.bidder(loc, path, customers)
    p["addressed"] = who["addressed"]
    p["bidder_sure"], p["bidder_note"] = who["sure"], who["note"]
    if who["name"]:
        p["bidder"], p["bidder_from"] = who["name"], who["how"]
        S["bidder"] = _src(loc[who["row"]], who["name"])
    else:
        p["bidder"] = who.get("file_name") or R.file_name_bidder(path)
        p["bidder_from"] = "file name"
        p["bidder_note"] = p["bidder_note"] or \
            "The bidder's name is from the file's name."
    lists, in_alts, used = _Lists(p), False, set()
    prev = None                    # the row above, when it is only words
    totals, singles = [], []       # singles: a description and one amount

    def unread(L, t):
        p["unread"].append(t)
        S["unread"].append(_src(L))

    def alternate(a, L):
        p["alternates"].append(a)
        S["alternates"].append(_src(L))

    for i, L in enumerate(loc):
        if i in used:
            continue
        t = re.sub(r"\b(\d+)\s*(?:inch|in\.)(?=\s)", r'\1"',
                   L["text"].strip(), flags=re.I)
        tt = R.tidy(t)
        money = "$" in tt
        above, prev = prev, t if not re.search(r"\d", t) and \
            len(t) <= 80 and not R.is_header(t) else None
        # ---- a bullet of a list that is open
        if lists.open() and not money and len(L["cells"]) == 1 and \
                _BULLET.match(t) and not R.item(t) and \
                lists.take(L["cells"][0], L, whole=True):
            continue
        # ---- alternates
        if R.ALT_HEAD.match(tt):
            in_alts = True
            lists.close()
            continue
        it = R.item(t)
        named = re.match(r"^\W*(?:(?:add\w*|deduct\w*|bid|voluntary)\s+)?"
                         r"(?:alt\b|alternat|option)|^\W*item\s+[A-Z]-?\d",
                         tt, re.I)
        a = None if it and not named and not in_alts else \
            R.alternate_on(tt, in_alts)
        starts, pos = [0], 0
        for c in L["cells"][1:]:
            k = tt.find(R.tidy(c["text"])[:12], pos + 1)
            if k > 0:
                starts.append(k)
                pos = k
        tot = None if named else R.total_on(tt, starts)
        if in_alts and tot and (tot["rank"] >= R.STRONG):
            in_alts = False
        elif in_alts and tot and tot["value"] and not named:
            unread(L, t)                 # the alternates' own total
            continue
        if a is not None and not (tot and tot["value"] and not named):
            if a["amount"] is None:
                for j in range(i + 1, min(i + 4, len(loc))):
                    nt = R.tidy(loc[j]["text"])
                    v = R.amount_only(nt)
                    if v:
                        a["amount"] = -v if re.search(
                            r"\bdeduct|\bcredit", tt, re.I) else v
                        used.add(j)
                        break
                    m = re.match(r"[^$]*\$[\d,]+(?:\.\d\d)?", nt)
                    if m and named and R.alternate_on(nt) is None and \
                            R.total_on(nt) is None and not R._RATE.search(
                                nt[:m.end() + 12]):
                        a["amount"] = R.amounts(m.group(0))[-1][2]
                        a["desc"] += " " + m.group(0)[
                            :m.group(0).index("$")].strip()
                        used.add(j)
                        break
                    if v != 0.0 and (R.alternate_on(nt) or R.total_on(nt) or
                                     R.amounts(nt) or _HEAD.match(nt)):
                        break
            if a["amount"] is not None:
                lists.close()
                alternate(a, L)
                continue
        # ---- totals
        if tot and tot["value"] is None:
            beside = _amount_beside(loc, i, used)
            if not beside and (tot.get("blank") or
                               re.match(r"set\b", tot["label"], re.I)):
                beside = _form_amount(loc, i)
            got = beside or (None if tot.get("blank") else
                             _amount_below(loc, i, tot["at"], used))
            side = None if got or tot.get("blank") else \
                _amount_level_before(loc, i, used)
            if side:
                # Dec 23 (a real quote): the amount on the label's line, but
                # its box starts higher, so it was read as the row before
                got = side
                if p["unread"] and p["unread"][-1] == loc[i - 1]["text"]:
                    p["unread"].pop()
                    S["unread"].pop()
                singles = [x for x in singles if x["row"] != i - 1]
            up = R.amount_only(loc[i - 1]["text"]) if i and not got and \
                re.search(r"\b(?:dollars|sum)\b", tt, re.I) else None
            if up and up >= 100 and loc[i - 1]["page"] == L["page"]:
                # the amount typed a line above "...the sum of ... Dollars $"
                got = up, i - 1
                if p["unread"] and p["unread"][-1] == loc[i - 1]["text"]:
                    p["unread"].pop()
                    S["unread"].pop()
                singles = [x for x in singles if x["row"] != i - 1]
            if got:
                used.update(range(min(i + 1, got[1]), got[1] + 1))
                tot = dict(
                    tot, value=got[0], guess=f"it is typed over the blank "
                    f'after "{tot["label"]}"' if beside else "" if
                    tot["rank"] >= R.STRONG else "its amount is on a "
                    f'separate line from "{tot["label"]}"')
                totals.append(dict(tot, row=i, src=_src(
                    loc[got[1]], last_number=True)))
                lists.close()
                continue
            tot = None
        if tot:
            if _is_cap(loc, i, tot, tt):
                unread(L, t)
                continue
            totals.append(dict(tot, row=i, src=_src(L, last_number=True)))
            lists.close()
            continue
        # ---- unit prices
        rate = None if it or lists.open() else R.unit_price(
            tt, any(R.UNIT_HEAD.search(x["text"]) and not re.search(
                r"\b(?:qty|quantity|total|amount|ext\w*)\b", x["text"], re.I)
                for x in loc[max(0, i - 12):i]))
        if rate:
            sure = rate.pop("named")
            p["unit_prices"].append(dict(rate, src=_src(L)))
            if sure:
                unread(L, t)
                continue
        # ---- exclusions and inclusions
        heads = [(c, _HEAD.match(c["text"])) for c in L["cells"]]
        if any(h for _c, h in heads) and not it and (
                heads[0][1] or not money):
            in_alts = False
            if len(L["cells"]) == 1 or sum(bool(h) for _c, h in heads) == 1 \
                    and heads[0][1]:
                heads = [({**L["cells"][0], "text": t}, _HEAD.match(t))]
            for c, h in heads:
                if not h:
                    lists.take(c, L)
                    continue
                kind = h.group(1).lower()
                kind = "exclusions" if kind.startswith(("excl", "not")) \
                    else "inclusions" if kind.startswith("incl") else None
                rest = re.sub(r"^(?:and|&|/)\s*(?:qualifications?|"
                              r"clarifications?|exceptions?|assumptions?|"
                              r"notes?)\b\s*:?", "", h.group(2),
                              flags=re.I).strip()
                if rest.endswith(":") and len(rest.split()) <= 7:
                    rest = ""
                lists.head(c, kind, rest, L)
            continue
        # ---- priced rows
        m = _ITEM.match(t)
        if it is None and m:
            qty, price, amt = _f(m.group(3)), _f(m.group(5)), _f(m.group(6))
            if qty and abs(qty * price - amt) <= max(1.0, 0.01 * amt):
                it = {"item_no": m.group(1) or "", "desc": m.group(2),
                      "qty": qty, "unit": m.group(4).upper(),
                      "price": price, "amount": amt}
            else:
                unread(L, t)
                lists.close()
                continue
        if it is None and above:
            it = R.item(f"{above} {t}")            # only the numbers are here
        elif it is not None and above and (
                re.search(r"(?:[,&-]|\band|\bof|\bwith|\bfor|\bto)$", above)
                or it["desc"][:1].islower()):
            it["desc"] = f"{above.rstrip(' -')} {it['desc']}"
        if it is not None:
            p["lines"].append(dict(
                it, desc=_norm_desc(it["desc"]), src=_src(L),
                src_amount=_src(L, last_number=True)))
            lists.close()
            continue
        m = _LUMP.match(tt)
        if m and not R._NOT_ITEM.search(m.group(2)):
            amt = _f(m.group(3))
            p["lines"].append({"item_no": m.group(1) or "",
                               "desc": _norm_desc(re.sub(
                                   r"\s+1$", "", m.group(2))), "qty": 1.0,
                               "unit": "LS", "price": amt, "amount": amt,
                               "src": _src(L),
                               "src_amount": _src(L, last_number=True)})
            lists.close()
            continue
        if lists.open():
            if len(lists.cols) > 1:
                got = [lists.take(c, L) for c in L["cells"]]
                if any(got):
                    continue
            elif lists.take({**L["cells"][0], "text": t,
                             "words": L["words"]}, L, whole=True):
                continue
            if R.ends_list(t):
                lists.close()
        one = R.one_price(tt)
        if one is None and money and R.amount_only(tt):
            one = ("", R.amount_only(tt))              # a price on its own
        if one and not lists.open():
            singles.append({"desc": _norm_desc(one[0]), "amount": one[1],
                            "row": i, "L": L, "text": t})
        if money and not lists.open():
            unread(L, t)                               # money we didn't read
    _finish(p, loc, info, totals, singles)
    p["ocr"] = info["ocr"]
    p["check"] = check(p)
    if info["ocr"] == "used":
        p["check"] = ("Read from a scan (OCR) - check the numbers. " +
                      p["check"]).strip()
    elif info["ocr"] == "unavailable" and not p["lines"]:
        p["check"] = ("This quote is a scan and OCR (Tesseract) isn't "
                      "installed, so it couldn't be read. " +
                      p["check"]).strip()
    return p


def _finish(p, loc, info, totals, singles):
    """The total, the lines it proves, and what the file is."""
    S = p["sources"]
    read = sum(r["amount"] for r in p["lines"])
    ends = [t["row"] for t in totals]
    alone, singles = singles, [x for x in singles if x["desc"]]
    before = [x for x in singles if ends and x["row"] < max(ends)]
    sets = [x for x in (singles, before) if x]
    sums = [read] + [read + sum(x["amount"] for x in s) for s in sets]
    pick, why = _choose_total(totals, sums)
    priced = any(any(x[3] for x in R.amounts(R.tidy(ln["text"])))
                 for ln in loc)
    if not p["lines"] and (pick is None or pick["rank"] <= R.WEAK):
        p["kind"], p["kind_why"] = R.document_kind(
            [ln["text"] for ln in loc], info["big_page"], bool(
                priced or p["unit_prices"] or p["alternates"]))
        if not loc:
            p["kind"], p["kind_why"] = R.QUOTE, ""      # a scan, unread
        if p["kind"] != R.QUOTE:
            return
    if pick is None and not p["lines"] and not why and \
            not p["unit_prices"] and not p["alternates"]:
        # one price on the whole quote, not a rate or an allowance
        vals = {x["amount"] for x in alone}
        if len(vals) == 1 and len(p["unread"]) == len(alone) and \
                min(vals) >= 500:
            x = alone[-1]
            pick = {"value": x["amount"], "rank": R.WEAK,
                    "src": _src(x["L"], last_number=True)}
            why = f"{_money_s(x['amount'])} is a best guess: no total is " \
                "labeled; this is the only price in the quote. Check it " \
                "against the quote."
            sets = []
            p["unread"], S["unread"] = [], []
    p["total_doubt"] = why
    if pick is None:
        if totals:                     # what the totals left open add up to
            top = max(t["rank"] for t in totals)
            p["total_split"] = float(_c2(sum(
                t["value"] for t in totals if t["rank"] == top)))
        if not p["lines"] and not why:
            if p["unit_prices"]:
                p["total_doubt"] = (
                    f"It gives only unit prices ({len(p['unit_prices'])}) "
                    "and no total, so there is no bid to level until they are put "
                    "against quantities.")
            elif len(p["alternates"]) > 1:
                p["total_doubt"] = "It gives " + " and ".join(
                    f"option {a['no'] or n} at {_money_s(a['amount'])}"
                    for n, a in enumerate(p["alternates"][:6], 1)) + \
                    " and no base bid - choose the one to level."
        return
    p["total"], S["total"] = float(_c2(pick["value"])), pick["src"]
    # a row with only a description and an amount is taken when all of
    # them add up to the quote's own total
    for some in sets:
        if abs(read + sum(x["amount"] for x in some) - p["total"]) > 1.0:
            continue
        rows = [(x["row"], {"item_no": "", "desc": x["desc"], "qty": 1.0,
                            "unit": "LS", "price": x["amount"],
                            "amount": x["amount"], "src": _src(x["L"]),
                            "src_amount": _src(x["L"], last_number=True)})
                for x in some]
        p["lines"] += [r for _i, r in rows]
        done = [x["text"] for x in some]
        keep = []
        for k, t in enumerate(p["unread"]):
            if t in done:
                done.remove(t)
            else:
                keep.append(k)
        p["unread"] = [p["unread"][k] for k in keep]
        S["unread"] = [S["unread"][k] for k in keep]
        break
    p["lump_sum"] = not p["lines"]


def source_of(p, kind, key):
    """Where a value of the parsed quote `p` is, as {"file", "page",
    "rect"} for the viewer, or None. kind: "line" (key: index or
    description), "amount" (same), "exclusion" / "inclusion" (the
    wording), "total", "bidder"."""
    S = p.get("sources") or {}
    src = None
    if kind in ("line", "amount"):
        rows = p.get("lines") or []
        r = rows[key] if isinstance(key, int) and 0 <= key < len(rows) \
            else next((x for x in rows if x.get("desc") == key), None)
        src = r and r.get("src_amount" if kind == "amount" else "src")
    elif kind in ("exclusion", "inclusion", "clarification"):
        names = p.get(kind + "s") or []
        want = str(key).strip().lower()
        i = next((i for i, t in enumerate(names)
                  if t.strip().lower() == want), None)
        lst = S.get(kind + "s") or []
        src = lst[i] if i is not None and i < len(lst) else None
    elif kind in ("total", "bidder"):
        src = S.get(kind)
    if not src or not p.get("path"):
        return None
    return {"file": p["path"], "page": src["page"], "rect": list(src["rect"])}


def _balance(p):
    """The stated total less the lines read, when they differ (else 0)."""
    if p.get("total") is None or not p.get("lines"):
        return 0.0
    d = _c2(p["total"]) - _c2(sum(r["amount"] for r in p["lines"]))
    return float(d) if abs(d) > 1 else 0.0


def _balance(p):
    """The stated total less the lines read, when they differ (else 0)."""
    if p.get("total") is None or not p.get("lines"):
        return 0.0
    d = _c2(p["total"]) - _c2(sum(r["amount"] for r in p["lines"]))
    return float(d) if abs(d) > 1 else 0.0


def check(p):
    if p.get("kind", R.QUOTE) != R.QUOTE:
        return (f"This looks like a {p['kind']}, not a quote - left out of "
                "the leveling.")
    msgs = []
    s = _c2(sum(r["amount"] for r in p["lines"]))
    if _balance(p):
        msgs.append(f"Lines add up to ${_c2(s):,.2f}; the total says "
                    f"${_c2(p['total']):,.2f} - they differ.")
    if p.get("total_doubt"):
        msgs.append(p["total_doubt"])
    if p.get("unread"):
        msgs.append(f"{len(p['unread'])} line(s) with prices weren't read - "
                    "check them by hand.")
    if p.get("bidder_note"):
        msgs.append(p["bidder_note"])
    return " ".join(msgs)


def distinct_bidders(proposals):
    """Give each quote its own bidder name (Dec 21). Two files read as the
    same company - usually the customer's name taken for the letterhead,
    or two quotes from one sub - would otherwise be leveled as one bidder
    with both quotes' lines. Those take the file's name instead (or the
    name with " (2)" when that is taken too). Returns notes."""
    notes, seen = [], {}
    for p in proposals:
        seen.setdefault(p["bidder"], []).append(p)
    used = {b for b, ps in seen.items() if len(ps) == 1}
    for name, ps in seen.items():
        if len(ps) < 2:
            continue
        for p in ps:
            new = R.file_name_bidder(p.get("file") or p.get("path") or name)
            if p.get("bidder_sure"):       # it is them: two of their quotes
                stem = os.path.splitext(p.get("file") or "")[0]
                new = f"{name} ({stem})" if stem else name
            k, base = 2, new
            while new in used:
                new = f"{base} ({k})"
                k += 1
            used.add(new)
            if new != p["bidder"]:
                if p.get("bidder_sure"):
                    notes.append(f"{p.get('file')}: one of two quotes from "
                                 f"{name} (a revision, or another scope) - "
                                 "check which to level.")
                    p["bidder"] = new
                    continue
                notes.append(f"{p.get('file')}: read as {p['bidder']!r} like "
                             f"another file, so it is named {new!r} - check "
                             "the bidder's name.")
                p["bidder"], p["bidder_from"] = new, "file name"
    return notes


def to_bids(proposals, notes=None):
    """{bidder: rows} for leveling.run. A quote with a total and no line
    items levels as one lump-sum line (priced_lines). When any quote is
    lump sum only, every quote is leveled on its total (Dec 21): an
    itemized quote set against a lump sum would show every one of its
    items as left out of the lump sum, and the medians added for them
    would count the work twice. A bid is
    always the quote's own total: what the lines read don't account for is
    a row of its own. `notes` (a list) gets why."""
    # two files never add up as one bid
    if len({p["bidder"] for p in proposals}) < len(proposals):
        got = distinct_bidders(proposals)
        if notes is not None:
            notes += got
    lump = [p for p in proposals if not p.get("lines") and priced_lines(p)]
    on_totals = bool(lump) and len(lump) < len(proposals)
    if on_totals and notes is not None:
        notes.append(
            "Leveled on totals: " + ", ".join(p["bidder"] for p in lump) +
            (" quote" if len(lump) > 1 else " quotes") + " a lump sum with "
            "no line items, so each quote is compared on its total.")
    bids = {}
    for p in proposals:
        rows = bids.setdefault(p["bidder"], [])
        lines = priced_lines(p)
        if on_totals and p.get("lines"):
            tot = p["total"] if p.get("total") is not None else \
                _c2(sum(r["amount"] for r in p["lines"]))
            lines = [{"desc": LUMP_DESC, "unit": "LS", "qty": 1.0,
                      "price": tot, "amount": tot}]
        for r in lines:
            note = "read by AI - check" if r.get("ai") else ""
            if r.get("lump") or r["desc"] == LUMP_DESC:
                note = "lump sum: the quote's total" + (
                    " - check the total" if p.get("total_doubt") else "")
            rows.append({"desc": r["desc"], "unit": r["unit"],
                         "qty": r["qty"], "price": _unit(r),
                         "item_no": "", "bidder": p["bidder"],
                         "check": p.get("check") or "", "note": note})
        d = 0.0 if on_totals else _balance(p)
        if d:
            rows.append({"desc": f"{p['bidder']}: in the total, not read as "
                         "a line" if d > 0 else f"{p['bidder']}: lines read "
                         "over the stated total", "unit": "LS", "qty": 1.0,
                         "price": d, "item_no": "", "bidder": p["bidder"],
                         "check": p.get("check") or "", "note": ""})
    if not on_totals:
        _in_the_balance(proposals, bids)
    return bids


def _unit(r):
    """A line's unit price such that quantity x price is the amount the
    quote prints (a quote rounds its unit prices)."""
    q, a = r.get("qty"), r.get("amount")
    if q and a is not None and abs(q * r["price"] - a) > 0.004:
        return a / q
    return r["price"]


def _in_the_balance(proposals, bids):
    """An item other bidders list and this quote's lines don't have may be
    in the part of its total that wasn't read: when it would fit there it
    is "included", not an omission to add on top. Unless the quote
    excludes it."""
    from .exclusions import stems
    own = {b: [r for r in rows if not r["note"]] for b, rows in bids.items()}
    for p in proposals:
        room = _balance(p)
        if room <= 0:
            continue
        who = p["bidder"]
        have = {(r["desc"], r["unit"]) for r in bids[who]}
        out = [set(stems(e)) for e in p.get("exclusions") or []]
        for other, rows in own.items():
            for r in rows if other != who else ():
                k = (r["desc"], r["unit"])
                if k in have or not 0 < r["price"] * r["qty"] <= room or \
                        any(x and x <= set(stems(r["desc"])) for x in out):
                    continue
                have.add(k)
                bids[who].append(dict(r, bidder=who, price=0.0, check="",
                                      note="included"))


def readable(p):
    """Can this parsed file be leveled? (ok, why not)"""
    if p.get("kind", "quote") != "quote":
        return False, (f"looks like a {p['kind']}, not a quote - left out "
                       "of the leveling")
    if p.get("total_split"):
        # the lines read are the whole bid only when they make every total
        if abs(sum(r["amount"] for r in p.get("lines") or []) -
               p["total_split"]) > 1:
            return False, p["total_doubt"]
    if priced_lines(p):
        return True, ""
    if p.get("total_doubt"):
        return False, p["total_doubt"]
    return False, "no prices or total found - Read a Proposal with AI can " \
        "try it"


def _closest(desc, unit, library, cutoff=0.6):
    cands = [i for i in library or [] if str(i.get("unit", "")).upper() ==
             str(unit).upper()]
    names = [c["desc"].lower() for c in cands]
    hit = difflib.get_close_matches(desc.lower(), names, 1, cutoff)
    return cands[names.index(hit[0])] if hit else None


def suggest_plugs(res, library=None):
    """[{bidder, item, unit, qty, unit_price, amount, source}] for each item
    a bidder left out. `library`: bidtab.analyze() items (pass [] to skip;
    None reads the price database)."""
    if library is None:
        try:
            from . import bidtab
            library = bidtab.analyze()
        except Exception:
            library = []
    out = []
    for bidder, items in res["analysis"]["omissions"].items():
        for it in items:
            qty = float(getattr(it, "qty", 1) or 1)
            lib = _closest(it.desc, it.unit, library)
            if lib and lib.get("esc_median"):
                up = float(lib["esc_median"])
                src = (f"past bids: {lib.get('bids', '?')} bids on "
                       f"{lib.get('projects', '?')} projects "
                       f"('{lib['desc']}', escalated median)")
            elif getattr(it, "prices", None):
                up = float(it.median)
                src = f"this job's median ({len(it.prices)} bids)"
            else:
                continue
            out.append({"bidder": bidder, "item": it.desc, "unit": it.unit,
                        "qty": qty, "unit_price": _c2(up),
                        "amount": _c2(up * qty), "source": src})
    return out


def as_plugs(suggestions):
    return [{"bidder": s["bidder"], "item": s["item"], "kind": "Plug",
             "amount": s["amount"], "note": s["source"]}
            for s in suggestions]


def _ex_key(text):
    for w in re.findall(r"[a-z]+", text.lower()):
        if len(w) >= 4 and w not in ("with", "from", "work", "fees", "cost",
                                     "costs", "all", "any"):
            return w
    return text.lower().strip()


def exclusions_matrix(proposals):
    """{exclusion key: {bidder: excluded?}}."""
    keys = {}
    for p in proposals:
        for e in p["exclusions"]:
            keys.setdefault(_ex_key(e), set()).add(p["bidder"])
    return {k: {p["bidder"]: p["bidder"] in who for p in proposals}
            for k, who in sorted(keys.items())}
