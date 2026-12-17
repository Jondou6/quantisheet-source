"""Fill an owner's bid form PDF from a completed spreadsheet (Dec 7, Roger).

The estimator prices the bid in Excel (a copy of the owner's bid schedule:
item, description, quantity, unit, unit price, extended amount, total).
This puts those amounts on the owner's own form pages - a typed PDF or a
scan - and makes the form do its own math:

* read_sheet(): the items and the total from the workbook, wherever the
  header row is (Item / Description / Quantity / Unit / Unit Price /
  Extended Amount); formulas Excel never saved are worked out here.
* find_lines(): the form's table rows, found from the ruled lines on the
  page itself, so a scanned form with no text works too. The two right-
  hand columns are the unit price and the extended amount; the row under
  the last item is the total.
* match(): spreadsheet rows to form rows - in order when the counts agree,
  checked against the descriptions the form's text shows; by description
  when they don't (the AI picked in Review > AI Connection can help there
  if it's set up and ticked; never needed).
* fill(): the amounts go into the form's own boxes when it has them, else
  into new boxes drawn in the blank cells. Every extended amount is a PDF
  calculation (quantity x unit price) and the total adds them up, so a
  price changed in the PDF re-totals it. Amounts already printed on the
  form (an owner's allowance) are left alone and counted in the total.
* check(): the saved PDF read back - each line's quantity x unit price
  against the spreadsheet's extended amount, and the total against the sum
  - so nothing goes out with a math error.
* form_pages() / extract(): the bid form pages of a spec book, saved as a
  file of their own.

Everything runs on this computer (desktop and the web version's Pyodide);
nothing is sent anywhere.
"""
import csv
import difflib
import json
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZOOM = 2.0                      # page drawn at 144 dpi to find the ruled lines
INK = 185                       # grey level counted as ink (0 black, 255 white)


class FillError(Exception):
    """Something the user can fix; the message says what."""


class Note(str):
    """A note that is only for information - the spreadsheet's rows were
    in another order and were put on the right lines. Shown, but the math
    check still passes when every line adds up (Chief, Dec 7: a harmless
    reorder asked "Save anyway?" with no red lines)."""


# ---- the spreadsheet ------------------------------------------------------------------

_HEADS = {
    "item": re.compile(r"^(item|bid\s*item|line)\s*(no\.?|number|#)?$|"
                       r"^(no\.?|#)$", re.I),
    "desc": re.compile(r"desc|work\s*item|item\s+of\s+work", re.I),
    "qty": re.compile(r"quant|qty|est\w*\s+q", re.I),
    "unit": re.compile(r"^(unit|units|u/?m|uom|unit\s+of\s+measure)$", re.I),
    "price": re.compile(r"unit\s*(price|cost|rate)|^price$|^rate$", re.I),
    "ext": re.compile(r"extended|ext\.|^amount|total\s*(price|amount|cost)?$|"
                      r"^item\s+total|^bid\s*(price|amount)|^(lump\s*sum\s*)?"
                      r"cost\b|^lump\s*sum", re.I),
}
_CODE = re.compile(r"[A-Za-z]{0,4}[-.]?\d{1,4}(?:[-.]\d{1,3})?[A-Za-z]?\.?|"
                   r"[A-Za-z]{1,3}\.?")
_TOTAL = re.compile(r"\b(sub[\s-]*)?total\b|\bsum\b|base\s+bid", re.I)


def num(v):
    """A cell's number as a Decimal, or None: 1200, "1,200", "$1,200.00",
    "(50.00)" all read."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, float):
        # the binary float Excel saves: a SUM of cents comes back as
        # 8724717.129999999 (Chief, Dec 8, real Excel 16) - the float's
        # noise is dropped (6 places keeps 4-decimal unit prices whole)
        v = round(v, 6)
    if isinstance(v, (int, float, Decimal)):
        try:
            return Decimal(str(v))
        except InvalidOperation:
            return None
    s = str(v).strip()
    neg = s.startswith("(") and s.endswith(")")
    s = re.sub(r"[\s$,()]", "", s)
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    d = Decimal(s)
    return -d if neg else d


def _txt(v):
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _rows_from_file(path):
    """[(sheet_name, rows, formula_rows)] - rows of values (Excel's saved
    results) and the same rows as typed (formulas)."""
    low = path.lower()
    if low.endswith((".csv", ".txt")):
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = [list(r) for r in csv.reader(f)]
        return [("CSV", rows, rows)]
    if low.endswith(".xls"):
        raise FillError("That's an old-style .xls workbook. Open it in Excel "
                        "and Save As .xlsx, then try again.")
    from openpyxl import load_workbook
    try:
        vals = load_workbook(path, data_only=True, read_only=False)
        forms = load_workbook(path, data_only=False, read_only=False)
    except Exception as e:                                # noqa: BLE001
        raise FillError(f"Couldn't open that workbook ({e.__class__.__name__})."
                        " Is it an Excel .xlsx file?") from None
    out = []
    for ws in vals.worksheets:
        if ws.sheet_state != "visible":
            continue
        fs = forms[ws.title]
        rows = [[c.value for c in r] for r in ws.iter_rows()]
        frows = [[c.value for c in r] for r in fs.iter_rows()]
        out.append((ws.title, rows, frows))
    return out


def _header(rows):
    """(row index, {key: column}) of the bid schedule's header row."""
    best = None
    for i, r in enumerate(rows[:80]):
        cols = {}
        for j, v in enumerate(r):
            t = _txt(v)
            if not t or len(t) > 60:
                continue
            for k, rx in _HEADS.items():
                if k in cols:
                    continue
                if k == "ext" and rx.search(t) and not _HEADS["price"].search(t):
                    cols[k] = j
                elif k == "price" and rx.search(t):
                    cols[k] = j
                elif k not in ("ext", "price") and rx.search(t):
                    cols[k] = j
                    break
        if "ext" in cols and cols["ext"] == cols.get("price"):
            del cols["price"]
        # a lump-sum sheet has one amount column (Cost) - Chief, Dec 8
        if "ext" in cols and ("desc" in cols or "qty" in cols):
            score = len(cols) + (1 if "price" in cols else 0)
            if best is None or score > best[2]:
                best = (i, cols, score)
    if best is None:
        raise FillError("Couldn't find the bid schedule in that spreadsheet: "
                        "it needs a header row with Unit Price and Extended "
                        "Amount (or Total, or Cost) columns.")
    return best[0], best[1]


def read_sheet(path):
    """{"sheet", "items": [{"row", "no", "desc", "qty", "unit", "price",
    "ext"}], "total", "total_label", "notes": [...]} - amounts as Decimal
    (None when blank). A formula Excel never saved a result for is worked
    out (qty x price)."""
    found = None
    for name, rows, frows in _rows_from_file(path):
        try:
            h, cols = _header(rows)
        except FillError:
            continue
        found = (name, rows, frows, h, cols)
        break
    if found is None:
        raise FillError("Couldn't find the bid schedule in that spreadsheet: "
                        "it needs a header row with Unit Price and Extended "
                        "Amount (or Total, or Cost) columns.")
    name, rows, frows, h, cols = found
    get = lambda r, k: r[cols[k]] if k in cols and cols[k] < len(r) else None
    items, total, total_label, notes, blank = [], None, "", [], 0
    after, alt_head = [], False
    from . import bidform_rows as R
    for i in range(h + 1, len(rows)):
        r = rows[i]
        fr = frows[i] if i < len(frows) else r
        texts = [_txt(v) for v in r]
        if not any(texts):
            blank += 1
            if items and blank >= 6:
                break
            continue
        blank = 0
        no, desc = _txt(get(r, "item")), _txt(get(r, "desc"))
        if no and not _CODE.fullmatch(no):
            # not an item number (Chief, Dec 8: '1" Pump Suction' in the
            # Item column of a sheet with no numbers was sorted as item 1)
            no, desc = "", desc or no
        qty, price, ext = num(get(r, "qty")), num(get(r, "price")), \
            num(get(r, "ext"))
        if ext is None and isinstance(get(fr, "ext"), str) and \
                str(get(fr, "ext")).startswith("="):
            ext = None if qty is None or price is None else \
                (qty * price).quantize(CENT, ROUND_HALF_UP)
        label = " ".join(t for t in texts if t)
        # a lump sum: 1 x its cost - not the "Total Bid Amount" row under a
        # Cost-only sheet's items (a real Cost-only sheet,
        # Dec 8: it was read as a tenth item and called left off)
        if "price" not in cols and ext is not None and (
                qty is None or qty == 1) and not (
                qty is None and items and _TOTAL.search(label)
                and not _clean_code(no)):
            price = ext
        typed = isinstance(get(fr, "ext"), str) and \
            str(get(fr, "ext")).startswith("=")
        if total_label:
            # Chief, Dec 8: rows under the total (mobilization %, base
            # total, contingency, alternates, grand total) are read too
            if len(after) > 40:
                break
            if price is not None and (no or desc) and (
                    qty is not None or not R.is_summary(desc or label)):
                after.append({"row": i + 1, "kind": "item", "no": no,
                              "desc": desc, "label": desc or no,
                              "qty": qty if qty is not None else Decimal(1),
                              "unit": _txt(get(r, "unit")), "price": price,
                              "ext": ext, "alt": alt_head})
                continue
            amt = ext
            if amt is None and not typed:
                nums = [num(v) for v in r if num(v) is not None]
                amt = nums[-1] if nums else None
            if amt is None and not typed:
                alt_head = alt_head or bool(R._ALT.search(label))
                continue                        # a heading or a note
            # the label without amounts or the unit ("ls" on an
            # alternate's row)
            words = " ".join(t for v, t in zip(r, texts)
                             if t and num(v) is None and
                             not R.UNIT.fullmatch(t.strip())) or label
            k, pct = R.kind(words)
            after.append({"row": i + 1, "kind": k, "pct": pct,
                          "label": words[:120], "amount": amt})
            continue
        if (qty is None and price is None) and _TOTAL.search(label):
            if ext is None:                    # a total typed elsewhere
                nums = [num(v) for v in r if num(v) is not None]
                ext = nums[-1] if nums else None
                if ext is None and isinstance(get(fr, "ext"), str):
                    ext = sum((x["ext"] or Decimal(0)) for x in items)
            if items and ext is not None:
                total, total_label = ext, label[:120]
                blank = 0
            continue
        if not (desc or no) or (qty is None and price is None and ext is None):
            continue                            # a heading row
        items.append({"row": i + 1, "no": no, "desc": desc,
                      "qty": qty if qty is not None else Decimal(1),
                      "unit": _txt(get(r, "unit")), "price": price,
                      "ext": ext})
    if not items:
        raise FillError("The spreadsheet's bid schedule has no priced lines.")
    missing = [x["no"] or x["desc"] for x in items if x["price"] is None and
               x["ext"] is None]
    if missing:
        notes.append(f"{len(missing)} line(s) have no price: "
                     + ", ".join(missing[:8]))
    return {"sheet": name, "items": items, "total": total,
            "total_label": total_label, "notes": notes, "after": after}


# ---- the form's table, from the page's ruled lines ----------------------------------

def _gray(page, zoom=ZOOM):
    import fitz
    import numpy as np
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                          colorspace=fitz.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(
        pix.height, pix.stride)[:, :pix.width]


def _merge(vals, gap):
    groups = []
    for v in vals:
        if groups and v - groups[-1][-1] <= gap:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [sum(g) / len(g) for g in groups]


def _hlines(dark, zoom):
    """y (points) of long horizontal rules: a row of ink over half the page
    width (a slight scan tilt is bridged by looking 1 pixel up and down)."""
    import numpy as np
    d = dark[:-2] | dark[1:-1] | dark[2:]
    w = d.shape[1]
    # longest run per row is costly; the ink share of the row is enough for
    # ruled tables, with words on a line never filling half the width
    frac = d.sum(axis=1) / float(w)
    ys = [float(y + 1) / zoom for y in np.nonzero(frac > 0.42)[0]]
    return _merge(ys, 1.6)


def _dividers(dark, zoom, y0, y1):
    """x (points) of the vertical rules crossing the band y0..y1."""
    import numpy as np
    a, b = int(y0 * zoom) + 3, int(y1 * zoom) - 3
    if b - a < 6:
        return []
    band = dark[a:b]
    band = band[:, :-2] | band[:, 1:-1] | band[:, 2:]
    frac = band.sum(axis=0) / float(b - a)
    xs = [float(x + 1) / zoom for x in np.nonzero(frac > 0.85)[0]]
    return _merge(xs, 2.0)


def _near(xs, x, tol=4.0):
    return any(abs(v - x) <= tol for v in xs)


def page_table(page):
    """The ruled table on one page: {"cols": [x...], "rows": [(y0, y1)],
    "total": (y0, y1) or None, "head": (y0, y1) or None} - item rows only,
    in order. None when the page has no ruled table."""
    g = _gray(page)
    dark = g < INK
    hs = _hlines(dark, ZOOM)
    bands = [(a, b) for a, b in zip(hs, hs[1:]) if b - a >= 9]
    if len(bands) < 2:
        return None
    divs = [_dividers(dark, ZOOM, a, b) for a, b in bands]
    # the table's columns: the commonest set of 4+ dividers
    sig = {}
    for d in divs:
        if len(d) >= 5:
            key = tuple(round(x / 3) for x in d)
            sig.setdefault(key, []).append(d)
    if not sig:
        return None
    cols = max(sig.values(), key=len)[0]
    inner = cols[1:-1]

    def full(d):
        return sum(_near(d, x) for x in cols) >= max(4, round(len(cols) * .8))

    cand = [i for i, d in enumerate(divs) if full(d)]
    if len(cand) < 2:
        return None
    heights = sorted(bands[i][1] - bands[i][0] for i in cand)
    med = heights[len(heights) // 2]
    # a row whose description wraps is taller: up to 3.2x (Chief, Dec 8:
    # 1.6x dropped them and split the table)
    # (a real EJCDC form, Dec 8: a 4-line description is
    # 3.9x a one-line row - a row as tall as six lines of text stays in)
    rows = [i for i in cand if bands[i][1] - bands[i][0] <= max(med * 3.2,
                                                                 80.0)]
    head = None
    # the column headings: the first full row, when taller than the rest or
    # when its money cells have words in them and the next row's don't
    if rows:
        f = rows[0]
        x0, x1 = cols[-3], cols[-1]
        if bands[f][1] - bands[f][0] > med * 1.3 or _heading_row(
                page, cols, bands[f]) or (
                len(rows) > 1 and _ink(dark, (x0, bands[f][0], x1, bands[f][1]))
                > 0.03 > _ink(dark, (x0, bands[rows[1]][0], x1,
                                     bands[rows[1]][1]))):
            head = bands[f]
            rows = rows[1:]
    # keep the run of rows that touch each other (one table)
    run, best = [], []
    for i in rows:
        if run and abs(bands[i][0] - bands[run[-1]][1]) > 2.5:
            best = max(best, run, key=len)
            run = []
        run.append(i)
    rows = max(best, run, key=len)
    if not rows:
        return None
    total, tail = None, []
    nxt = rows[-1] + 1
    # the rows under the items: a label cell and an amount cell each
    # (total; subtotal, mobilization, contingency, alternates...)
    while nxt < len(bands) and _near(divs[nxt], cols[-2]) and \
            not _near(divs[nxt], inner[0]) and \
            abs(bands[nxt][0] - bands[nxt - 1][1]) <= 2.5:
        tail.append(bands[nxt])
        nxt += 1
    if tail:
        total = tail[0]
    return {"cols": cols, "rows": [bands[i] for i in rows], "total": total,
            "head": head, "tail": tail[1:]}


def _heading_row(page, cols, band):
    """The row's words are column headings (Item / Description / Unit
    Price / Amount ...) and its first cell holds no item number."""
    from . import bidform_rows as R
    y0, y1 = band
    words = [w[4].strip(":.,") for w in page.get_text("words") or []
             if y0 - 1 <= (w[1] + w[3]) / 2 <= y1 + 1]
    if not words or any(re.search(r"\d", w) for w in words):
        return False
    found = {k for w in words for k, rx in R.HEAD_WORDS.items()
             if rx.search(w)}
    return "money" in found and len(found) >= 3


def _ink(dark, rect, zoom=ZOOM, pad=3.0):
    """Share of the cell (inside its rules) that is ink."""
    x0, y0, x1, y1 = rect
    a, b = int((y0 + pad) * zoom), int((y1 - pad) * zoom)
    c, d = int((x0 + pad) * zoom), int((x1 - pad) * zoom)
    if b <= a or d <= c:
        return 0.0
    return float(dark[a:b, c:d].mean())


def find_lines(doc, pages=None):
    """The form's item rows over its pages, in order: {"pages": [...],
    "lines": [{"page", "rect_price" (None on a one-amount form),
    "rect_ext", "rect_row", ...}], "total": {"page", "rect", "label"} or
    None, "after": [rows under the total: subtotals, markups, totals,
    alternates]}. pages: 0-based; default every page with a price table of
    3+ rows."""
    want = list(pages) if pages is not None else range(doc.page_count)
    lines, total, after, used = [], None, [], []
    carry, prev = None, None
    for p in want:
        got = page_lines(doc[p], carry if prev == p - 1 else None)
        carry, prev = (got or {}).get("carry"), p
        if not got or (pages is None and len(got["lines"]) < 3 and not (
                used and used[-1] == p - 1 and got["lines"])):
            continue
        used.append(p)
        if total is None:
            lines += got["lines"]
            if got["total"]:
                total = got["total"]
                after += got["after"]
        else:
            after += [dict(ln, kind="item") for ln in got["lines"]]
            if got["total"]:
                after.append(dict(got["total"], kind="summary"))
            after += got["after"]
    return {"pages": used, "lines": lines, "total": total, "after": after}


def page_lines(page, carry=None):
    """One page's price rows: the ruled table's, or the rows read from the
    words when that finds more (rows with no ruled lines between them);
    the amount columns from the headings or the blank cells; the rows
    under the items split off by what they say. None when no table."""
    import fitz
    from . import bidform_rows as R
    t = page_table(page)
    out = None
    if t:
        c = t["cols"]
        dark = _gray(page) < INK
        pk, ek = R.money_cols(page, c, t["rows"], t["head"],
                              lambda r: _ink(dark, r))
        out = {"lines": [], "total": None, "after": [], "cols": c}

        def row(y0, y1):
            return {"page": page.number,
                    "rect_row": fitz.Rect(c[0], y0, c[-1], y1),
                    "rect_price": (fitz.Rect(c[pk], y0, c[pk + 1], y1)
                                   if pk is not None else None),
                    "rect_ext": fitz.Rect(c[ek], y0, c[ek + 1], y1),
                    "rect_desc": _widest(c, y0, y1),
                    "rect_item": fitz.Rect(c[0], y0, c[1], y1)}

        def summ(y0, y1):
            r = fitz.Rect(c[0], y0, c[ek], y1)
            return {"page": page.number, "label": page.get_textbox(r) or "",
                    "rect": fitz.Rect(c[ek], y0, c[ek + 1], y1)}
        rows = [row(*b) for b in t["rows"]]
        # rows ruled like items that say Subtotal / Total and have no item
        # number (a sheet printed from Excel): the rows under the items
        # Only a Subtotal / Total row with no item number of its own: a
        # priced line that says "Allowance" or "Total" in its description
        # (a real form's printed owner allowance) stays a line (Chief,
        # Dec 8 regression)
        cut = len(rows)
        for k, ln in enumerate(rows):
            words = " ".join((page.get_textbox(ln["rect_row"]) or "").split())
            code = (page.get_textbox(ln["rect_item"]) or "").split()
            if k and words and R.kind(words)[0] in ("subtotal", "total") \
                    and not any(R.ITEM.fullmatch(c) for c in code) \
                    and not re.search(r"\d", " ".join(code)):
                cut = k
                break
        tail = [summ(r["rect_row"].y0, r["rect_row"].y1) for r in rows[cut:]]
        tail += [summ(*b) for b in ([t["total"]] if t["total"] else [])
                 + t.get("tail", [])]
        out["lines"] = rows[:cut]
        if tail:
            out["total"] = tail[0]
            out["after"] = [dict(x, kind="summary") for x in tail[1:]]
        elif out["lines"]:
            out["total"] = _total_line(page, out["lines"],
                                       out["lines"][0]["rect_ext"])
    words = page.get_text("words") or []
    if len(words) > 20:
        tx = R.text_lines(page, t["cols"] if t else None, carry)
        if tx and (out is None or len(tx["lines"]) > len(out["lines"])):
            out = tx
        elif tx and out and len(tx["lines"]) == len(out["lines"]):
            # the ruled rows, and what the words show under them: the
            # total line and an alternates table of its own
            if out["total"] is None and tx["total"]:
                out["total"] = tx["total"]
            if not out["after"] and tx["after"]:
                out["after"] = tx["after"]
            out["carry"] = tx.get("carry")
    if out and out["lines"] and out["total"] and not out["after"] and \
            out["total"]["page"] == page.number and not out.get("carry"):
        ext = out["lines"][-1]["rect_ext"]
        tr = out["total"]["rect"]
        out["after"] = R.rows_under(page, out["total"], min(ext.x0, tr.x0),
                                    max(ext.x1, tr.x1))
    return out


def _total_line(page, lines, col):
    """A "Total ... $" line under the table, outside its ruled rows."""
    import fitz
    from . import bidform_rows as R
    last = max(ln["rect_row"].y1 for ln in lines)
    for ln in R._lines(page):
        if last - 1 <= ln["y0"] <= last + 120 and R._TOT.search(ln["text"]):
            rect = R._cell(ln, (col.x0, col.x1, ""), page)
            return {"page": page.number, "label": ln["text"],
                    "rect": fitz.Rect(col.x0, rect.y0, col.x1, rect.y1)
                    if rect.width < 30 else rect}
    return None


def _widest(cols, y0, y1):
    import fitz
    i = max(range(len(cols) - 1), key=lambda k: cols[k + 1] - cols[k])
    return fitz.Rect(cols[i], y0, cols[i + 1], y1)


# ---- which spreadsheet row goes on which form row ------------------------------------

def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _row_text(doc, ln):
    return doc[ln["page"]].get_textbox(ln["rect_desc"]) or ""


def _likeness(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def match(doc, form, sheet, ai=None):
    """[(item, line)] plus notes. In order when the counts agree; else by
    each row's description text; ai(prompt) -> text (the local AI) is asked
    only when that leaves rows unplaced."""
    items, lines = sheet["items"], form["lines"]
    notes, pairs = [], []
    texts = [_row_text(doc, ln) for ln in lines]
    codes = [_item_text(doc, ln) for ln in lines]
    readable = sum(1 for t in texts if len(_norm(t)) >= 4)
    if len(items) == len(lines):
        # Chief, Dec 7: rows swapped in the spreadsheet went on the wrong
        # lines. Item numbers and descriptions the form shows win over the
        # spreadsheet's row order; where the form can't be read (a scan
        # with no text), the spreadsheet's item numbers set the order.
        order = _natural(items, notes)
        return _anchor(order, lines, texts, codes, notes), notes
    need = min(len(items), len(lines))
    if readable >= need * 0.6:
        taken = set()
        for it in items:
            best, score = None, 0.55
            for j, t in enumerate(texts):
                if j in taken:
                    continue
                s = _likeness(it["desc"], t)
                if s > score:
                    best, score = j, s
            if best is not None:
                taken.add(best)
                pairs.append((it, lines[best]))
        if len(pairs) >= need:
            return _ordered(pairs, items, lines, notes), notes
    if ai is not None and texts and readable:
        try:
            got = _ai_match(ai, items, texts)
            if got and len(got) >= need:
                notes.append(f"{ai_words()[0]} matched the spreadsheet "
                             "lines to the form's - check them.")
                return _ordered([(items[i], lines[j]) for i, j in got], items,
                                lines, notes), notes
        except Exception as e:                            # noqa: BLE001
            notes.append(f"{ai_words()[0]} couldn't help: {e}")
    raise FillError(
        f"The form has {len(lines)} price lines but the spreadsheet has "
        f"{len(items)}, and QuantiSheet couldn't tell which is which. Pick "
        "the bid form's pages only, or make the spreadsheet list the same "
        "lines as the form.")


def _ordered(pairs, items, lines, notes):
    """Pairs in the form's order; what was left over said in notes."""
    placed = {id(it) for it, _ in pairs}
    left = [it for it in items if id(it) not in placed]
    if left:
        notes.append("Not on the form (left off): " + ", ".join(
            (it["no"] or it["desc"])[:40] for it in left[:8]))
    used = {id(ln) for _, ln in pairs}
    blank = sum(1 for ln in lines if id(ln) not in used)
    if blank:
        notes.append(f"{blank} line(s) on the form had no match in the "
                     "spreadsheet and were left blank.")
    order = {id(ln): k for k, ln in enumerate(lines)}
    return sorted(pairs, key=lambda p: order[id(p[1])])


def _item_text(doc, ln):
    r = ln.get("rect_item")
    return doc[ln["page"]].get_textbox(r) if r is not None else ""


def _key(no):
    """An item number to compare: "A-01", "a 01", "A01" and "A-1" alike."""
    parts = re.findall(r"[a-z]+|\d+", str(no or "").lower())
    return tuple(int(p) if p.isdigit() else p for p in parts)


def _natural(items, notes):
    """The spreadsheet's lines in item-number order (A-02 before A-03,
    2 before 10) when every line has its own number; said in notes when
    that isn't the order they're in."""
    keys = [_key(it["no"]) for it in items]
    if not all(keys) or len(set(keys)) != len(keys) or not all(
            _CODE.fullmatch(it["no"]) for it in items):
        return list(items)
    try:
        order = sorted(items, key=lambda it: [(0, k) if isinstance(k, int)
                                              else (1, k)
                                              for k in _key(it["no"])])
    except TypeError:
        return list(items)
    if order != list(items):
        moved = [it["no"] for it, o in zip(items, order) if it is not o]
        notes.append(Note(
            "The spreadsheet's lines aren't in item-number order ("
            + ", ".join(moved[:6]) + "); they were put on the form in "
            "item-number order - check those lines."))
    return order


def _clean_code(text):
    """The item number read in a line's first cell, only when it reads
    cleanly (A-07, 12, 3B) - a scan's text layer can garble it."""
    tok = (str(text or "").split() or [""])[0]
    if re.fullmatch(r"[A-Za-z]{0,3}[-.]?\d{1,3}[A-Za-z]?", tok):
        return _key(tok)
    return None


def _anchor(items, lines, texts, codes, notes):
    """Pairs, one item per form line: a description on the form's line
    that clearly matches one item first, then an item number read cleanly
    in its first cell, then the rest in order. Lines placed against the spreadsheet's order, and
    lines whose words don't match their item, are said in notes."""
    n = len(lines)
    assign, used = [None] * n, set()
    index = {}
    for i, it in enumerate(items):
        if it["no"]:
            index.setdefault(_key(it["no"]), i)
    for j, t in enumerate(texts):
        if assign[j] is not None or len(_norm(t)) < 4:
            continue
        scores = sorted(((_likeness(items[i]["desc"], t), i) for i in
                         range(n) if i not in used), reverse=True)
        if scores and scores[0][0] >= 0.6 and (
                len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.15):
            assign[j] = scores[0][1]
            used.add(scores[0][1])
    for j, c in enumerate(codes):
        if assign[j] is not None:
            continue
        k = _clean_code(c)
        i = index.get(k) if k else None
        if i is not None and i not in used:
            assign[j] = i
            used.add(i)
    rest = iter(i for i in range(n) if i not in used)
    for j in range(n):
        if assign[j] is None:
            assign[j] = next(rest)
    moved = [items[assign[j]]["no"] or items[assign[j]]["desc"][:30]
             for j in range(n) if assign[j] != j]
    if moved:
        notes.append(Note("Matched by what the form's lines say, not the "
                          "spreadsheet's row order: " + ", ".join(moved[:8])
                          + " - check those lines."))
    odd = []
    for j, t in enumerate(texts):
        it = items[assign[j]]
        nt = _norm(t)
        if len(nt) >= 8 and _likeness(it["desc"], t) < 0.35 and \
                _clean_code(codes[j]) != _key(it["no"]):
            odd.append(f"{it['no'] or it['desc'][:30]} (form reads "
                       f"\"{' '.join(t.split())[:40]}\")")
    if odd:
        notes.append("These lines' words on the form don't match the "
                     "spreadsheet: " + "; ".join(odd[:6]) + ".")
    return [(items[assign[j]], lines[j]) for j in range(n)]


def _heading_words(text):
    """Column headings (Item / Description / Unit Price / Total), no
    numbers."""
    from . import bidform_rows as R
    words = [w.strip(":.,()") for w in str(text or "").split()]
    if not words or any(re.search(r"\d", w) for w in words):
        return False
    found = {k for w in words for k, rx in R.HEAD_WORDS.items()
             if rx.search(w)}
    return "money" in found and len(found) >= 2 and len(words) <= 8


def _ai_match(ai, items, texts):
    """Ask the local AI to pair rows by description; [(item i, line j)]."""
    a = "\n".join(f"S{i}: {it['no']} {it['desc']}" for i, it in
                  enumerate(items))
    b = "\n".join(f"F{j}: {' '.join(t.split())[:90]}" for j, t in
                  enumerate(texts))
    prompt = ("These are lines of a construction bid. S lines come from the "
              "estimator's spreadsheet, F lines are the same items read off "
              "the owner's bid form (the reading may have errors). Pair each "
              "S line with the F line for the same item. Answer JSON only: "
              '{"pairs": [["S0", "F0"], ...]}, leaving out any S line with no '
              "F line.\n\n" + a + "\n\n" + b)
    raw = ai(prompt)
    data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
    out, si, fj = [], set(), set()
    for s, f in data.get("pairs", []):
        i, j = int(str(s).lstrip("Ss")), int(str(f).lstrip("Ff"))
        if 0 <= i < len(items) and 0 <= j < len(texts) and i not in si \
                and j not in fj:
            si.add(i)
            fj.add(j)
            out.append((i, j))
    return out or None


def ai_words():
    """(name, privacy sentence) for the AI that's picked - the shared
    wording from Review > AI Connection (app/ai/review.privacy_note) when
    this build has it, else the same sentences for Local AI or Cloud AI."""
    try:
        from .ai import review
        name, note = getattr(review, "short_name", None), \
            getattr(review, "privacy_note", None)
        if name and note:
            return name(), note()
        from .ai import cloud
        if cloud.enabled():
            return "Cloud AI", ("The text it reads goes to Cloud AI over the "
                              "internet (Review > AI Connection; pick Local "
                              "AI to keep it on this PC).")
    except Exception:                                     # noqa: BLE001
        pass
    return "Local AI", "Nothing leaves this PC."


def local_ai():
    """The picked AI's ask(prompt) (Local AI unless Review > AI Connection
    says otherwise), else None."""
    try:
        from .ai import review
        return lambda p: review._localrt(p, json_mode=True)
    except Exception:                                     # noqa: BLE001
        return None


# ---- filling the form ----------------------------------------------------------------

def money(v, dp=2):
    """"$1,234.00"; dp decimals (a unit price can have more than 2)."""
    if v is None:
        return ""
    q = Decimal(1).scaleb(-dp)
    return f"${Decimal(v).quantize(q, ROUND_HALF_UP):,.{dp}f}"


def _dp(v):
    """Decimals a unit price needs: 2, or up to 6 when it has them (Chief,
    Dec 8: $10.0575 was printed as $10.06 and the line didn't add up)."""
    if v is None:
        return 2
    e = -Decimal(v).normalize().as_tuple().exponent
    return max(2, min(6, e))


def _plain(v, dp=2):
    return f"{Decimal(v).quantize(Decimal(1).scaleb(-dp), ROUND_HALF_UP):f}"


def _fmt(dp):
    return f'AFNumber_Format({dp}, 0, 0, 0, "$", true);'


def _key_js(dp):
    return f'AFNumber_Keystroke({dp}, 0, 0, 0, "$", true);'


FMT = _fmt(2)
KEY = _key_js(2)
# rounding to the cent the way the check does (half up): a product such as
# 82 x 10.0575 = 824.715 is 824.71499999... in the PDF's arithmetic
ROUND_JS = "function qsr(x) { return Math.round(x * 100 + (x < 0 ? -1e-7 : 1e-7)) / 100; }"


def _widget_in(page, rect):
    """The form's own text box in this cell, if it has one."""
    import fitz
    for w in page.widgets() or []:
        if w.field_type != fitz.PDF_WIDGET_TYPE_TEXT:
            continue
        c = fitz.Point((w.rect.x0 + w.rect.x1) / 2, (w.rect.y0 + w.rect.y1) / 2)
        if rect.contains(c) and w.rect.width < rect.width * 1.6:
            return w
    return None


def _js(name):
    return name.replace("\\", "\\\\").replace('"', '\\"')


def _size(cells):
    """One font size for every amount on the form: the largest (up to 9 pt)
    at which each amount fits its cell."""
    size = 9.0
    for rect, value, *dp in cells:
        text = money(value, dp[0] if dp else 2) or "$0.00"
        size = min(size, (rect.height - 4) * 0.62,
                   (rect.width - 6) / (len(text) * 0.56))
    return max(5.0, round(size * 2) / 2)


def _placeholder(t):
    """What Excel prints in an empty money cell: "$ -", "-", "$0.00"."""
    t = (t or "").strip()
    return bool(t) and bool(re.fullmatch(r"\$?\s*(-+|—|–|0+(\.0+)?|\$)\s*"
                                         r"(-|\$)?", t))


def _marks(dark, rect, zoom=ZOOM, pad=3.0):
    """A scan's cell has real marks in it: enough ink, spread over more
    than a speck or a broken letter's width."""
    import numpy as np
    x0, y0, x1, y1 = rect
    a, b = int((y0 + pad) * zoom), int((y1 - pad) * zoom)
    c, d = int((x0 + pad) * zoom), int((x1 - pad) * zoom)
    if b <= a or d <= c:
        return False
    cell = dark[a:b, c:d]
    if cell.mean() <= 0.02:
        return False
    cols = np.nonzero(cell.any(axis=0))[0]
    return cols.size and (cols[-1] - cols[0]) >= 0.15 * (d - c)


def _set(doc, page, rect, name, value, calc=None, readonly=False, size=9,
         dp=2, cover=False):
    """Put value in the cell: in the form's own box, else a new one. The
    box shows "$1,234.00"; its value stays a plain number so the PDF's
    math reads it. Returns the field's name."""
    import fitz
    w = _widget_in(page, rect)
    if w is None:
        w = fitz.Widget()
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = fitz.Rect(rect.x0 + 2, rect.y0 + 2, rect.x1 - 2, rect.y1 - 2)
        w.border_width = 0
        new = True
    else:
        new = False
    if cover and new:
        w.fill_color = (1, 1, 1)        # over Excel's "$ -" in a blank form
    w.text_fontsize = size
    w.text_font = "Helv"
    w.text_color = (0, 0, 0)
    w.field_value = money(value, dp)
    w.script_format = _fmt(dp)
    w.script_stroke = _key_js(dp)
    w.script_calc = (ROUND_JS + " " + calc) if calc else None
    if readonly:
        w.field_flags |= fitz.PDF_FIELD_IS_READ_ONLY
    if new:
        w = page.add_widget(w)
    else:
        w.update()
    # right-aligned, like money on a bid form; the value a plain number
    doc.xref_set_key(w.xref, "Q", "2")
    w = _widget_in(page, rect) or w
    w.field_value = money(value, dp)
    w.update()
    doc.xref_set_key(w.xref, "V", fitz.get_pdf_str(_plain(value, dp))
                     if value is not None else "()")
    return w.field_name


def _num_js(field):
    return f'AFMakeNumber(this.getField("{_js(field)}").value)'


def _sum_js(fields, const=Decimal(0)):
    names = ", ".join(f'"{_js(n)}"' for n in fields)
    return (f"var s = {_plain(const)}; var n = [{names}];"
            " for (var i = 0; i < n.length; i++) {"
            " s += AFMakeNumber(this.getField(n[i]).value) || 0; }"
            " event.value = qsr(s);")


def _line_amount(it):
    if it["price"] is None:
        return it["ext"]
    return (it["qty"] * it["price"]).quantize(CENT, ROUND_HALF_UP)


def after_plan(sheet, base):
    """The rows under the total, worked out the way the spreadsheet does:
    [{"src", "value", "calc", "problem"}]. calc: ("sum", [indexes],
    "base" first), ("pct", index or "base", pct), ("item",) or None
    (typed). A total takes the rows since the last total that make the
    spreadsheet's amount (markups only, or alternates too)."""
    out, last, since = [], ("base", base), []
    for k, r in enumerate(sheet.get("after") or []):
        e = {"src": r, "value": None, "calc": None, "problem": None,
             "k": k}
        if r["kind"] == "item":
            e["value"] = _line_amount(r)
            e["calc"] = ("item",)
            since.append(("alt", k, e["value"]))
        elif r["kind"] == "markup" and r.get("pct") is not None:
            e["value"] = (last[1] * Decimal(r["pct"]) / 100).quantize(
                CENT, ROUND_HALF_UP)
            e["calc"] = ("pct", last[0], r["pct"])
            since.append(("markup", k, e["value"]))
        elif r["kind"] in ("subtotal", "total"):
            a = last[1] + sum(v for t, _k, v in since if t == "markup")
            b = a + sum(v for t, _k, v in since if t != "markup")
            amt = r.get("amount")
            wide = bool(re.search(r"alt|grand|\+", r["label"], re.I))
            if amt is not None and amt == b and b != a:
                pick = "all"
            elif amt is not None and amt == a:
                pick = "markups"
            else:
                pick = "all" if wide else "markups"
                if amt is not None:
                    e["problem"] = (f"{r['label'][:50]}: the spreadsheet says "
                                    f"{money(amt)}, the rows above it make "
                                    f"{money(b if wide else a)}")
            e["value"] = b if pick == "all" else a
            e["calc"] = ("sum", [last[0]] + [kk for t, kk, _v in since
                                             if pick == "all" or
                                             t == "markup"])
            last, since = (k, e["value"]), []
        else:                         # an amount typed in the spreadsheet
            e["value"] = r.get("amount")
            kind = "markup" if r["kind"] == "markup" else "alt"
            if e["value"] is not None:
                since.append((kind, k, e["value"]))
        if r["kind"] == "markup" and r.get("pct") is not None and \
                r.get("amount") is not None and r["amount"] != e["value"]:
            e["problem"] = (f"{r['label'][:50]}: the spreadsheet says "
                            f"{money(r['amount'])}, {r['pct']}% makes "
                            f"{money(e['value'])}")
        if r["kind"] == "item" and r.get("ext") is not None and \
                r["ext"] != e["value"]:
            e["problem"] = (f"{r.get('no') or r['label'][:30]}: spreadsheet "
                            f"says {money(r['ext'])}, {r['qty']:,} x "
                            f"{money(r['price'], _dp(r['price']))} = "
                            f"{money(e['value'])}")
        out.append(e)
    return out


def fill(doc, sheet, pairs, form, out_path=None, after=None):
    """Write the amounts on the form (in doc, saved to out_path if given).
    Returns the plan: [{"item", "page", "price_field", "ext_field",
    "printed", "over_text", "rects"}], the total's field and the rows
    under it (after: [(plan entry, form row)])."""
    import fitz
    plan, ext_fields, printed_sum = [], [], Decimal(0)
    darks = {}
    cells = []
    for it, ln in pairs:
        amt = _line_amount(it)
        if amt is not None:
            cells.append((ln["rect_ext"], amt))
            if ln.get("rect_price") is not None and it["price"] is not None:
                cells.append((ln["rect_price"], it["price"], _dp(it["price"])))
    if form.get("total"):
        tot0 = sum((_line_amount(it) or Decimal(0)) for it, _ in pairs)
        cells.append((form["total"]["rect"], tot0))
    for e, fr in after or []:
        if e["value"] is not None:
            cells.append((fr.get("rect_ext") or fr["rect"], e["value"]))
    size = _size(cells) if cells else 9

    def dark_of(p):
        if p not in darks:
            darks[p] = _gray(doc[p]) < INK
        return darks[p]
    for p in sorted({ln["page"] for _i, ln in pairs} |
                    {fr["page"] for _e, fr in after or []} |
                    ({form["total"]["page"]} if form.get("total") else set())):
        dark_of(p)                       # before any box is drawn

    texty = {}

    def words_on(p):
        if p not in texty:
            texty[p] = len(doc[p].get_text("words") or []) > 20
        return texty[p]

    def cell_text(page_no, rect):
        r = fitz.Rect(rect.x0 + 1.5, rect.y0 + 1.5, rect.x1 - 1.5,
                      rect.y1 - 1.5)
        return " ".join((doc[page_no].get_textbox(r) or "").split())

    def over(page_no, rect):
        """The cell has printed words or marks in it (a box on top would
        cover them - Chief, Dec 8: prices printed over "LS"). An empty
        amount Excel prints ("$ -", 0.00) is covered, not a clash; on a
        scan, a speck or a broken letter isn't either."""
        if _widget_in(doc[page_no], rect) is not None:
            return False
        if words_on(page_no):
            t = cell_text(page_no, rect)
            return bool(re.search(r"[A-Za-z0-9]", t)) and not _placeholder(t)
        return _marks(dark_of(page_no), rect)

    def printed_amount(page_no, rect):
        """An amount already printed in the cell (an owner's allowance)."""
        if words_on(page_no):
            t = cell_text(page_no, rect)
            v = num(re.sub(r"[^\d.,()$-]", "", t)) if t else None
            return v is not None and v != 0
        return _ink(dark_of(page_no), tuple(rect)) > 0.02

    for k, (it, ln) in enumerate(pairs, 1):
        page = doc[ln["page"]]
        price = it["price"]
        ext = _line_amount(it)
        rp = ln.get("rect_price")
        has_box = (rp is not None and _widget_in(page, rp)) or \
            _widget_in(page, ln["rect_ext"])
        printed = not has_box and printed_amount(ln["page"], ln["rect_ext"]) \
            and (rp is None or printed_amount(ln["page"], rp))
        row = {"item": it, "page": ln["page"], "printed": printed,
               "price_field": None, "ext_field": None, "over_text": [],
               "rects": {}}
        if printed:
            printed_sum += ext or Decimal(0)
        else:
            tag = re.sub(r"[^A-Za-z0-9]+", "_", it["no"] or str(k))
            if rp is not None and price is not None:
                if over(ln["page"], rp):
                    row["over_text"].append("unit price")
                pf = _set(doc, page, rp, f"qs_price_{tag}", price, size=size,
                          dp=_dp(price), cover=True)
                calc = (f"var q = {it['qty']:f}; var p = {_num_js(pf)};"
                        " event.value = qsr(q * p);")
                row["price_field"] = pf
                row["rects"][pf] = (ln["page"], rp)
            else:
                calc = None              # one amount column: typed
            if over(ln["page"], ln["rect_ext"]):
                row["over_text"].append("amount")
            ef = _set(doc, page, ln["rect_ext"], f"qs_ext_{tag}", ext,
                      calc=calc, readonly=calc is not None, size=size,
                      cover=True)
            row["ext_field"] = ef
            row["rects"][ef] = (ln["page"], ln["rect_ext"])
            ext_fields.append(ef)
        plan.append(row)
    total_field = None
    tot = sum((_line_amount(r["item"]) or Decimal(0)) for r in plan)
    if form.get("total"):
        t = form["total"]
        total_field = _set(doc, doc[t["page"]], t["rect"], "qs_total", tot,
                           calc=_sum_js(ext_fields, printed_sum),
                           readonly=True, size=size)
    done = []
    names = {"base": total_field}
    for n, (e, fr) in enumerate(after or []):
        r, page = e["src"], doc[fr["page"]]
        entry = {"entry": e, "page": fr["page"], "field": None,
                 "price_field": None, "over_text": [], "rects": {}}
        if e["value"] is None:
            done.append(entry)
            continue
        c = e["calc"]
        rect = fr.get("rect_ext") or fr["rect"]
        if c and c[0] == "item" and fr.get("rect_price") is not None:
            tag = re.sub(r"[^A-Za-z0-9]+", "_", r.get("no") or str(n))
            if over(fr["page"], fr["rect_price"]):
                entry["over_text"].append("unit price")
            pf = _set(doc, page, fr["rect_price"], f"qs_alt_price_{tag}",
                      r["price"], size=size, dp=_dp(r["price"]))
            entry["price_field"] = pf
            entry["rects"][pf] = (fr["page"], fr["rect_price"])
            js = (f"var q = {r['qty']:f}; var p = {_num_js(pf)};"
                  " event.value = qsr(q * p);")
        elif c and c[0] == "pct" and names.get(c[1]):
            js = (f"var b = {_num_js(names[c[1]])} || 0;"
                  f" event.value = qsr(b * {c[2]} / 100);")
        elif c and c[0] == "sum" and all(names.get(x) for x in c[1]):
            js = _sum_js([names[x] for x in c[1]])
        else:
            js = None
        if over(fr["page"], rect):
            entry["over_text"].append("amount")
        f = _set(doc, page, rect, f"qs_after_{n + 1}", e["value"], calc=js,
                 readonly=js is not None, size=size)
        names[e.get("k", ("form", n))] = f
        entry["field"] = f
        entry["rects"][f] = (fr["page"], rect)
        done.append(entry)
    _register_fields(doc)
    try:
        doc.need_appearances(False)     # keep the "$1,234.00" drawn here
    except Exception:                                     # noqa: BLE001
        pass
    if out_path:
        doc.save(out_path, garbage=3, deflate=True)
    return {"lines": plan, "total_field": total_field, "total": tot,
            "after": done}


# ---- the math check, read back from the saved PDF ------------------------------------

def check(path_or_doc, sheet, plan):
    """Every line on the saved form: quantity x the unit price in the PDF
    against the spreadsheet's extended amount and the amount in the PDF;
    the PDF's total against the sum of its lines and the spreadsheet's
    total; the rows under it worked out again; each box in its column and
    clear of printed words. {"ok", "lines": [...], "after": [...],
    "total_pdf", "total_sum", "total_sheet", "problems": [...]}."""
    import fitz
    doc = fitz.open(path_or_doc) if isinstance(path_or_doc, str) else \
        path_or_doc
    vals, where = {}, {}
    for p in range(doc.page_count):
        for w in doc[p].widgets() or []:
            raw = doc.xref_get_key(w.xref, "V")
            v = raw[1] if raw and raw[0] == "string" else w.field_value
            vals[w.field_name] = num(v)
            where.setdefault(w.field_name, []).append((p, fitz.Rect(w.rect)))
    out, problems, total_sum = [], [], Decimal(0)

    def placed(rects, who):
        """Each box on its own page, inside the column cell it was meant
        for (Chief, Dec 8: the check didn't look at which column)."""
        bad = []
        for name, (pg, rect) in rects.items():
            got = where.get(name) or []
            ok = any(p == pg and rect.contains(fitz.Point(
                (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)) for p, r in got)
            if not ok:
                bad.append(name)
        if bad:
            return [f"{who}: a box isn't in its column ({', '.join(bad)})"]
        return []
    for r in plan["lines"]:
        it = r["item"]
        who = it["no"] or it["desc"][:30]
        one = r["price_field"] is None and not r["printed"]
        if r["printed"]:
            price, ext_pdf = it["price"], it["ext"]
        elif one:
            price, ext_pdf = it["price"], vals.get(r["ext_field"])
        else:
            price, ext_pdf = vals.get(r["price_field"]), vals.get(r["ext_field"])
        calc = _line_amount(dict(it, price=price))
        ok = True
        msg = []
        if price is None and not r["printed"] and not one:
            ok = False
            msg.append("no unit price")
        if one and ext_pdf is None:
            ok = False
            msg.append("no amount")
        if calc is not None and ext_pdf is not None and calc != ext_pdf:
            ok = False
            msg.append(f"PDF shows {money(ext_pdf)}, " + (
                f"{it['qty']:,} x {money(price, _dp(price))} = "
                if price is not None else "spreadsheet ") + money(calc))
        if price is not None and calc is not None and it["ext"] is not None \
                and calc != it["ext"]:
            ok = False
            msg.append(f"spreadsheet says {money(it['ext'])}, {it['qty']:,} x "
                       f"{money(price, _dp(price))} = {money(calc)}")
        if price is not None and it["price"] is not None and \
                price != it["price"] and not one:
            ok = False
            msg.append(f"unit price on the PDF {money(price, _dp(price))}, "
                       f"spreadsheet {money(it['price'], _dp(it['price']))}")
        for what in r.get("over_text") or []:
            ok = False
            msg.append(f"the {what} box sits over words printed on the form "
                       "- check the column")
        bad = placed(r.get("rects") or {}, who)
        if bad:
            ok = False
            msg.append("a box isn't in its column")
        if not ok:
            problems.append(f"{who}: " + "; ".join(msg))
        total_sum += calc if calc is not None else (ext_pdf or Decimal(0))
        out.append({"no": it["no"], "desc": it["desc"], "qty": it["qty"],
                    "unit": it["unit"], "price": price, "ext_pdf": ext_pdf,
                    "ext_calc": calc, "ext_sheet": it["ext"],
                    "page": r["page"] + 1, "printed": r["printed"], "ok": ok,
                    "note": "; ".join(msg) or ("already printed on the form"
                                               if r["printed"] else "")})
    total_pdf = vals.get(plan["total_field"]) if plan.get("total_field") \
        else None
    if plan.get("total_field") is None:
        problems.append("The form has no total box QuantiSheet could find; "
                        f"the lines add up to {money(total_sum)}.")
    elif total_pdf != total_sum:
        problems.append(f"Total on the PDF {money(total_pdf)}, the lines add "
                        f"up to {money(total_sum)}.")
    if sheet.get("total") is not None and sheet["total"] != total_sum:
        problems.append(f"The spreadsheet's total {money(sheet['total'])} "
                        f"doesn't match its lines, which add up to "
                        f"{money(total_sum)}.")
    rows = []
    for a in plan.get("after") or []:
        e, r = a["entry"], a["entry"]["src"]
        who = r.get("no") or r["label"][:50]
        pdf = vals.get(a["field"]) if a["field"] else None
        msg = []
        if e["value"] is None:
            msg.append("no amount in the spreadsheet")
        elif pdf != e["value"]:
            msg.append(f"PDF shows {money(pdf)}, should be "
                       f"{money(e['value'])}")
        if e["problem"]:
            msg.append(e["problem"].split(": ", 1)[-1])
        if a["price_field"] and vals.get(a["price_field"]) != r.get("price"):
            msg.append("unit price on the PDF "
                       f"{money(vals.get(a['price_field']), _dp(r['price']))}")
        for what in a.get("over_text") or []:
            msg.append(f"the {what} box sits over words printed on the form")
        if placed(a.get("rects") or {}, who):
            msg.append("a box isn't in its column")
        if msg:
            problems.append(f"{who}: " + "; ".join(msg))
        rows.append({"label": r.get("label") or "", "no": r.get("no") or "",
                     "kind": r["kind"], "page": a["page"] + 1,
                     "amount_pdf": pdf, "amount_calc": e["value"],
                     "amount_sheet": r.get("amount", r.get("ext")),
                     "ok": not msg, "note": "; ".join(msg)})
    if isinstance(path_or_doc, str):
        doc.close()
    return {"ok": not problems, "lines": out, "total_pdf": total_pdf,
            "total_sum": total_sum, "total_sheet": sheet.get("total"),
            "after": rows, "problems": problems}


# ---- the whole job -------------------------------------------------------------------

def _clear_own(doc):
    """Take off the boxes an earlier fill put on (qs_...), so filling a
    filled form again reads it as it was blank: their amounts aren't
    taken for words printed on the form, nor do they split its cells."""
    for page in doc:
        for w in list(page.widgets() or []):
            if (w.field_name or "").startswith("qs_"):
                page.delete_widget(w)


def run(pdf_path, sheet_path, out_path, pages=None, ai=None, only_form=False):
    """Spreadsheet -> filled bid form PDF -> math check. pages: 0-based
    form pages (default: found). only_form: save just the form's pages.
    Returns {"sheet", "form", "fill", "check", "out"}."""
    import fitz
    sheet = read_sheet(sheet_path)
    doc = fitz.open(pdf_path)
    if doc.needs_pass:
        raise FillError("That PDF is password-protected. Open it with the "
                        "password and save a copy first.")
    _clear_own(doc)
    if pages is None:
        pages = guess_form_pages(doc, len(sheet["items"]))
    form = find_lines(doc, pages)
    if not form["lines"]:
        raise FillError("Couldn't find the bid form's price table on "
                        + ("those pages." if pages else "any page.")
                        + " Pick the pages the bid schedule is on.")
    _split_extra(doc, form, sheet)
    early = _inline_alts(form, sheet)
    pairs, notes = match(doc, form, sheet, ai=ai)
    notes = early + notes
    base = sum((_line_amount(it) or Decimal(0)) for it, _ln in pairs)
    rows = after_plan(sheet, base)
    after = _match_after(form, rows, notes)
    after = _alt_totals(form, after)
    notes += _total_row_words(form) + _wrong_rows(doc, pairs, sheet)
    plan = fill(doc, sheet, pairs, form, after=after)
    if only_form:
        keep = sorted(set(form["pages"]))
        part = _copy_pages(doc, keep)
        remap = {p: i for i, p in enumerate(keep)}
        for r in plan["lines"] + plan["after"]:
            r["page"] = remap[r["page"]]
            r["rects"] = {k: (remap[pg], rc) for k, (pg, rc) in
                          r.get("rects", {}).items()}
        doc.close()
        doc = part
    doc.save(out_path, garbage=3, deflate=True)
    doc.close()
    result = check(out_path, sheet, plan)
    result["notes"] = [str(n) for n in notes if isinstance(n, Note)]
    result["problems"] = [str(n) for n in notes if not isinstance(n, Note)] \
        + result["problems"]
    result["ok"] = not result["problems"]
    return {"sheet": sheet, "form": {"pages": form["pages"],
                                     "lines": len(form["lines"]),
                                     "total": bool(form["total"])},
            "fill": plan, "check": result, "out": out_path}


def _inline_alts(form, sheet):
    """Alternates listed with the items in the spreadsheet (A1-1, A1-2,
    A2-1 after item 31, one total of everything) when the form has them
    in their own rows under the total: they go on those rows, and the
    form's Total is the base bid (a real EJCDC addendum,
    Dec 8). Returns notes."""
    codes = {_key(f["code"]) for f in form.get("after") or []
             if f.get("kind") == "item" and f.get("code")}
    mine = {_key(ln["code"]) for ln in form["lines"] if ln.get("code")}
    alts = [it for it in sheet["items"] if it["no"] and
            _key(it["no"]) in codes and _key(it["no"]) not in mine]
    if not alts or len(sheet["items"]) - len(alts) != len(form["lines"]):
        return []
    ids = {id(it) for it in alts}
    sheet["items"] = [it for it in sheet["items"] if id(it) not in ids]
    sheet["after"] = [dict(it, kind="item", label=it["desc"] or it["no"],
                           alt=True) for it in alts] + \
        list(sheet.get("after") or [])
    out = []
    tot = sheet.get("total")
    if tot is not None:
        base = sum((_line_amount(it) or Decimal(0)) for it in sheet["items"])
        extra = sum((_line_amount(it) or Decimal(0)) for it in alts)
        if tot == base + extra:
            sheet["total"] = base
            out.append(Note(
                f"The spreadsheet's total {money(tot)} includes the "
                f"alternates ({', '.join(it['no'] for it in alts[:6])}). "
                f"The form's Total is the base bid, {money(base)}; each "
                "alternate went on its own line under it."))
    return out


def _alt_totals(form, after):
    """A form's "Total of Alternate Bid Item 1" rows the spreadsheet has
    no row for: the alternate lines placed above it since the last such
    row, added up (worked out in the PDF too)."""
    fr = list(form.get("after") or [])
    if not after or not fr:
        return after
    from . import bidform_rows as R
    by_row = {id(f): e for e, f in after}
    out, since = [], []
    for n, f in enumerate(fr):
        e = by_row.get(id(f))
        if e is not None:
            out.append((e, f))
            if e["calc"] == ("item",) and e["value"] is not None:
                since.append(e)
            elif f.get("kind") == "summary":
                since = []
            continue
        label = " ".join((f.get("label") or "").split())
        if f.get("kind") == "summary" and since and R._ALT.search(label) \
                and R.kind(label)[0] in ("total", "subtotal"):
            value = sum(x["value"] for x in since)
            src = {"label": label.split("$")[0].strip(" :"), "no": "",
                   "kind": "alt", "amount": None}
            e = {"src": src, "value": value, "problem": None,
                 "calc": ("sum", [x["k"] for x in since]),
                 "k": ("alt_total", n)}
            out.append((e, f))
            since = []
    return out


def _wrong_rows(doc, pairs, sheet):
    """Lines that went on a row they can't belong on, however they were
    matched (Chief, Dec 8, WWTP: an amount on the column headings row and
    every line below it one row off, a short description taking a longer one's row):
    the row is the column headings, or its words are exactly another
    line's description. Returns problems."""
    descs = {}
    for it in sheet["items"]:
        if _norm(it["desc"]):
            descs.setdefault(_norm(it["desc"]), it)
    bad = []
    for it, ln in pairs:
        page = doc[ln["page"]]
        who = it["no"] or it["desc"][:30]
        row = page.get_textbox(ln["rect_row"]) or ""
        if _heading_words(row):
            bad.append(f"{who} (on the column headings row)")
            continue
        t = _norm(_row_text(doc, ln))
        code = _clean_code(_item_text(doc, ln))
        other = descs.get(t)
        if t and other is not None and other is not it and \
                t != _norm(it["desc"]) and not (code and it["no"] and
                                               code == _key(it["no"])):
            bad.append(f"{who} (the form's row reads "
                       f"\"{' '.join(_row_text(doc, ln).split())[:40]}\", "
                       f"which is {other['no'] or 'another line'})")
    if not bad:
        return []
    return ["These lines went on the wrong row of the form: "
            + "; ".join(bad[:6]) + "."]


def _total_row_words(form):
    """The row the total goes on reads like a total (Chief, Dec 8: an
    amount on a row of the wrong kind must not pass the check)."""
    from . import bidform_rows as R
    t = form.get("total")
    label = " ".join(((t or {}).get("label") or "").split())
    if not t or len(re.sub(r"[^A-Za-z]", "", label)) < 4:
        return []
    if R.kind(label)[0] in ("total", "subtotal") or \
            re.search(r"\bbid\b|\bsum\b|amount|price", label, re.I):
        return []
    return [f"The total box is on a row that reads \"{label[:40]}\", not a "
            "total - check the form's total row."]


def _split_extra(doc, form, sheet):
    """A scanned form whose subtotal row is ruled like the items: the form
    has more item rows than the spreadsheet has items, the extra ones at
    the end with no item number - they're the rows under the items."""
    lines, items = form["lines"], sheet["items"]
    k = len(lines) - len(items)
    if k <= 0 or k > 1 + len(sheet.get("after") or []):
        return
    tail = lines[-k:]
    if any(_clean_code(_item_text(doc, ln)) for ln in tail):
        return
    seq = [{"page": ln["page"], "label": _row_text(doc, ln),
            "rect": ln["rect_ext"], "kind": "summary"} for ln in tail]
    if form.get("total"):
        seq.append(dict(form["total"], kind="summary"))
    seq += form.get("after") or []
    form["lines"] = lines[:-k]
    form["total"], form["after"] = seq[0], seq[1:]


def _match_after(form, rows, notes):
    """[(after_plan entry, form row)]: the spreadsheet's rows under the
    total to the form's, by what they say when the form has words, else
    in order."""
    from . import bidform_rows as R
    fr = list(form.get("after") or [])
    if not rows and not fr:
        return []
    same = [] if fr else [e for e in rows if e["calc"] == ("sum", ["base"])
                          or e["src"]["kind"] == "other"]
    if same:
        # Chief, Dec 8: "Total Bid Amount" under "Total" (the same amount)
        # was called left off and failed a correct fill
        notes.append(Note("Not put on the form, nothing to put: " + ", ".join(
            e["src"]["label"][:40] for e in same[:6])
            + " (the same as the total, or a note)."))
        rows = [e for e in rows if e not in same]
    if not rows and not fr:
        return []
    if not fr:
        say = [e["src"].get("no") or e["src"]["label"][:40] for e in rows]
        notes.append("The spreadsheet has rows under the total the form has "
                     "no place for (left off): " + ", ".join(say[:8]))
        return []
    if not rows:
        notes.append(Note(f"{len(fr)} line(s) under the total on the form "
                          "(alternates or the like) had nothing in the "
                          "spreadsheet and were left blank."))
        return []

    def label(f):
        return " ".join((f.get("label") or f.get("desc") or "").split())

    def score(e, f):
        r = e["src"]
        if r.get("no") and f.get("code") and _key(r["no"]) == _key(f["code"]):
            return 1.0
        return _likeness(r.get("desc") or r["label"], label(f))
    readable = sum(1 for f in fr if len(_norm(label(f))) >= 6)
    pairs = []
    if len(fr) == len(rows) and readable < len(fr) * 0.6:
        pairs = list(zip(rows, fr))
    elif readable >= len(fr) * 0.6:
        used = set()
        for e in rows:
            best = max(((score(e, f), j) for j, f in enumerate(fr)
                        if j not in used), default=(0, None))
            if best[1] is not None and best[0] >= 0.45:
                used.add(best[1])
                pairs.append((e, fr[best[1]]))
    else:
        pairs = list(zip(rows, fr))
        notes.append(f"The form has {len(fr)} line(s) under the total and the "
                     f"spreadsheet {len(rows)}; they were put on in order - "
                     "check them.")
    got = {id(e) for e, _f in pairs}
    left = [e["src"].get("no") or e["src"]["label"][:40] for e in rows
            if id(e) not in got]
    if left:
        notes.append("Not on the form (left off): " + ", ".join(left[:8]))
    for e, f in pairs:
        fk = R.kind(label(f))[0] if label(f) else None
        ek = e["src"]["kind"]
        if fk and fk not in ("other",) and ek not in ("item", "other") and \
                {fk, ek} - {"subtotal", "total"} and fk != ek:
            notes.append(f"{e['src']['label'][:40]} went on the form's "
                         f"\"{label(f)[:40]}\" line - check it.")
    order = {id(f): k for k, f in enumerate(fr)}
    return sorted(pairs, key=lambda p: order[id(p[1])])


def _price_words(page):
    """A quick look at the words: a price table's headings on the page."""
    t = (page.get_text("text") or "").lower()
    return "price" in t and ("item" in t or "description" in t)


def _ruled(page, zoom=0.75):
    """Quick look (a small picture of the page): four or more long ruled
    lines, so a 600-page spec book isn't drawn full size page by page."""
    return len(_hlines(_gray(page, zoom) < INK, zoom)) >= 4


def guess_form_pages(doc, n_items=None):
    """The pages of the bid schedule: the run of consecutive pages with a
    ruled price table whose rows add up closest to the spreadsheet's line
    count."""
    found = []
    for p in range(doc.page_count):
        # a ruled table, or a price table read from the words (no rules)
        if not _ruled(doc[p]) and not _price_words(doc[p]):
            continue
        t = page_lines(doc[p])
        if t and len(t["lines"]) >= 3:
            found.append((p, len(t["lines"]) + (1 if t["total"] else 0)))
    if not found:
        return None
    runs, cur = [], [found[0]]
    for f in found[1:]:
        if f[0] == cur[-1][0] + 1:
            cur.append(f)
        else:
            runs.append(cur)
            cur = [f]
    runs.append(cur)
    # a page with only the total row and a short tail still counts
    if n_items:
        best = min(runs, key=lambda r: abs(sum(c for _, c in r) - n_items - 1))
    else:
        best = max(runs, key=lambda r: sum(c for _, c in r))
    pages = [p for p, _ in best]
    # the last page of a schedule can have just a few rows (under 3) - take
    # the next page too when it has a table that runs on
    # (and the page after that while a table runs on: an alternates table
    # with A1-2 and its total on the next page)
    carry = None
    for p in pages:
        carry = (page_lines(doc[p], carry) or {}).get("carry")
    for k in range(3):
        nxt = pages[-1] + 1
        if nxt >= doc.page_count or (k and not carry):
            break
        t = page_lines(doc[nxt], carry)
        if not t or not (t["lines"] or t.get("after")):
            break
        pages.append(nxt)
        carry = t.get("carry")
    return pages


_ALT_TOTAL = re.compile(r"\btotal\s+(of|for)\s+(the\s+)?(add(itive)?\s+|"
                        r"deduct(ive)?\s+)?(bid\s+)?alt", re.I)


def final_total(c):
    """The bottom line: the last total under the total (base bid with
    markups, grand total) when the form has one, else the total - never
    an alternate's own total ("Total of Alternate Bid Item 2": Chief,
    Dec 8, the notice showed it as the bid total)."""
    for a in reversed(c.get("after") or []):
        if a["kind"] in ("total", "subtotal") and a["amount_pdf"] is not None \
                and not _ALT_TOTAL.search(a.get("label") or ""):
            return a["amount_pdf"]
    return c["total_pdf"] if c["total_pdf"] is not None else c["total_sum"]


def final_words(c):
    """What final_total() is, in words: "base bid" when the form has
    alternates under it and no grand total took them in, else "total"."""
    t = final_total(c)
    alts = any(a["kind"] in ("alt", "item") for a in c.get("after") or [])
    base = c["total_pdf"] if c["total_pdf"] is not None else c["total_sum"]
    return "base bid" if alts and t == base else "total"


def base_words(c):
    """The form's Total line, named for the screen: "Base bid" when
    alternates sit under it, so it isn't read as the whole bid."""
    kinds = {a["kind"] for a in c.get("after") or []}
    return "Base bid" if kinds & {"alt", "item"} and "markup" not in kinds \
        else "Total"


def summary(res):
    """Plain words for the screen: what was filled and the math check."""
    c = res["check"]
    filled = sum(1 for x in c["lines"] if not x["printed"])
    printed = len(c["lines"]) - filled
    pages = ", ".join(str(p + 1) for p in res["form"]["pages"])
    s = (f"Filled {filled} line(s) on page(s) {pages}"
         + (f"; {printed} already printed on the form" if printed else "")
         + f". {base_words(c)} "
         f"{money(c['total_pdf'] if c['total_pdf'] is not None else c['total_sum'])}.")
    if c["ok"]:
        s += (" Math checked: every line's quantity x unit price matches, "
              "and the total is the sum of the lines"
              + (" and matches the spreadsheet." if c["total_sheet"]
                 is not None else "."))
    else:
        s += " Check these before sending:\n- " + "\n- ".join(c["problems"])
    rows = [a for a in c.get("after") or [] if a["amount_pdf"] is not None]
    if rows:
        s += f"\nUnder the {base_words(c).lower()}: " + "; ".join(
            f"{a['label'][:50]} {money(a['amount_pdf'])}" for a in rows) + "."
    if c.get("notes"):
        s += "\nGood to know:\n- " + "\n- ".join(c["notes"])
    return s


# ---- the bid form pages of a spec book, as a file of their own -----------------------

_FORM_HEAD = re.compile(r"\b(bid\s+form|proposal\s+form|form\s+of\s+(?:bid|"
                        r"proposal)|bid\s+schedule|bid\s+summary|schedule\s+"
                        r"of\s+(?:bid\s+)?(?:items|prices)|unit\s+price\s+"
                        r"schedule|bid\s+proposal)\b", re.I)


def form_pages(doc, n_items=None, ai=None):
    """0-based pages of the bid form in a spec book: the pages whose top
    says Bid Form / Bid Schedule / Bid Summary..., plus the ruled price
    table pages; the local AI (ai) is asked only when neither finds any.
    Returns (pages, how)."""
    heads = []
    for i in range(doc.page_count):
        top = "\n".join(doc[i].get_text("text").splitlines()[:15])
        if _FORM_HEAD.search(top):
            heads.append(i)
    table = guess_form_pages(doc, n_items) or []
    pages = sorted(set(heads) | set(table))
    if pages:
        return pages, ("headings and price table" if heads and table else
                       "page headings" if heads else "price table")
    if ai is not None:
        lines = []
        for i in range(doc.page_count):
            t = " ".join(doc[i].get_text("text").split())[:160]
            if t:
                lines.append(f"P{i + 1}: {t}")
        if lines:
            try:
                raw = ai("Which pages of this construction spec book are the "
                         "bid form (bid form, proposal form, bid schedule, "
                         "unit price schedule)? Each line is a page's first "
                         'words. Answer JSON only: {"pages": [page numbers]}.'
                         "\n\n" + "\n".join(lines)[:20000])
                got = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
                pages = sorted({int(p) - 1 for p in got.get("pages", [])
                                if 1 <= int(p) <= doc.page_count})
                if pages:
                    return pages, "local AI"
            except Exception:                             # noqa: BLE001
                pass
    return [], ""


def extract(pdf_path, pages, out_path):
    """Save the given pages (0-based) as their own PDF - fields kept."""
    import fitz
    if not pages:
        raise FillError("Pick the bid form's pages first.")
    doc = fitz.open(pdf_path)
    bad = [p + 1 for p in pages if not 0 <= p < doc.page_count]
    if bad:
        raise FillError(f"The PDF has no page {bad[0]}.")
    part = _copy_pages(doc, sorted(set(pages)))
    doc.close()
    part.save(out_path, garbage=3, deflate=True)
    part.close()
    return out_path


def _top_fields(doc):
    """Each box's field (its top parent), page by page, once."""
    fields, seen = [], set()
    for page in doc:
        for w in page.widgets() or []:
            top = w.xref
            for _ in range(20):
                par = doc.xref_get_key(top, "Parent")
                if par[0] != "xref":
                    break
                top = int(par[1].split()[0])
            if top not in seen:
                seen.add(top)
                fields.append(top)
    return fields


def _register_fields(doc):
    """Every box in the form's field list: a PDF reader runs the math only
    for fields it lists (a real scan's list was empty)."""
    cat = doc.pdf_catalog()
    kind, val = doc.xref_get_key(cat, "AcroForm/Fields")
    have = []
    if kind == "array":
        nums = val.strip("[] ").split()
        have = [int(n) for n, r in zip(nums[::3], nums[2::3]) if r == "R"]
    want = have + [x for x in _top_fields(doc) if x not in set(have)]
    if want != have:
        doc.xref_set_key(cat, "AcroForm/Fields",
                         "[" + " ".join(f"{x} 0 R" for x in want) + "]")


def _copy_pages(doc, pages):
    """A new PDF of these pages with their form boxes, values and
    calculations kept. (PyMuPDF keeps the form's field list only for the
    first insert_pdf into a new file, and select() drops it: Chief found
    page 14's boxes lost, Dec 7. So the pages are selected from a copy and
    the field list and calculation order rebuilt from the boxes kept.)"""
    import fitz
    out = fitz.open("pdf", doc.tobytes())
    cat = out.pdf_catalog()
    old = {k: out.xref_get_key(cat, "AcroForm/" + k) for k in
           ("DA", "DR", "CO")}
    out.select(list(pages))
    fields = _top_fields(out)
    if not fields:
        return out
    keep = set(fields)
    for page in out:                       # boxes' own xrefs count for CO
        for w in page.widgets() or []:
            keep.add(w.xref)
    co = []
    if old["CO"][0] == "array":
        nums = old["CO"][1].strip("[] ").split()
        co = [int(n) for n, r in zip(nums[::3], nums[2::3])
              if r == "R" and int(n) in keep]
    parts = ["/Fields [" + " ".join(f"{x} 0 R" for x in fields) + "]"]
    if co:
        parts.append("/CO [" + " ".join(f"{x} 0 R" for x in co) + "]")
    if old["DA"][0] == "string":
        parts.append("/DA " + fitz.get_pdf_str(old["DA"][1]))
    if old["DR"][0] in ("dict", "xref"):
        parts.append("/DR " + old["DR"][1])
    acro = out.get_new_xref()
    out.update_object(acro, "<<" + " ".join(parts) + ">>")
    out.xref_set_key(cat, "AcroForm", f"{acro} 0 R")
    return out


def parse_pages(text, count):
    """ "13-14, 16" -> [12, 13, 15] (0-based)."""
    out = []
    for part in re.split(r"[,\s]+", str(text or "").strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise FillError(f"'{part}' isn't a page or a range like 13-14.")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if a > b:
            raise FillError(f"'{part}' runs backwards - did you mean "
                            f"{b}-{a}?")
        if a < 1 or b > count:
            raise FillError(f"The PDF has pages 1 to {count}.")
        out += range(a - 1, b)
    return sorted(set(out))
