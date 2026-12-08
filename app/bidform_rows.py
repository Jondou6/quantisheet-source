"""The rows of a bid form that a ruled-table reading misses (Dec 8, Chief's
8-form test), for bidform_fill.py:

* text_lines(): a form whose rows have no ruled lines between them (EJCDC
  C-410 style: column rules, or none, and "$ ______" blanks) - the rows
  come from the item numbers in the first column, the price cells from
  the "$ ____" blanks or the column under "Unit Price" / "Bid Price", the
  total from the "Total ... $ ____" line, and alternates from the table
  after it.
* money_cols(): which columns of a ruled table take amounts - the
  headings say so when the page has words; else the columns left blank on
  every row. A lump-sum form has one (Cost), not two.
* kind(): what a row under the items is - subtotal, a markup (a % of the
  amount above it), a total, an alternate.

No AI; nothing leaves the computer.
"""
import re

ITEM = re.compile(r"^[A-Za-z]{0,3}\d{1,3}(?:[-.]\d{1,3})?[A-Za-z]?[.)]?$")
PRICE = re.compile(r"unit\s*(price|cost|rate)|price\s*per|\bu\.?\s*p\.?$", re.I)
AMOUNT = re.compile(r"bid\s*price|extend|amount|total|\bcost\b|\bsum\b|"
                    r"price", re.I)
NOT_MONEY = re.compile(r"\b(unit|units|uom|qty|quant|item|desc|no\.?)\b", re.I)
BLANK = re.compile(r"^\$?_{3,}$|^\$$")
HEAD_WORDS = {"item": re.compile(r"^item", re.I),
              "desc": re.compile(r"^desc", re.I),
              "unit": re.compile(r"^units?$|^uom$", re.I),
              "qty": re.compile(r"^(quantity|qty|quant\.?|estimated)$", re.I),
              "money": re.compile(r"^(price|amount|cost|total|bid)$", re.I)}

_SUB = re.compile(r"\bsub[\s-]*total\b", re.I)
_TOT = re.compile(r"\btotal\b|\bsum\b|grand|base\s+bid\b", re.I)
_ALT = re.compile(r"\balt(ernate)?s?\b|\badd(itive)?\s+alt|\bdeduct", re.I)
_MARKUP = re.compile(r"\d\s*%|percent|mobiliz|contingenc|overhead|profit|"
                     r"markup|mark-up|\bbond|insurance|allowance", re.I)
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def kind(label):
    """("subtotal" | "total" | "markup" | "alt" | "other", pct or None)."""
    t = " ".join(str(label or "").split())
    m = _PCT.search(t)
    pct = m.group(1) if m else None
    if pct and not re.search(r"grand", t, re.I):
        return "markup", pct            # Mobilization (3.5% of Subtotal)
    if _SUB.search(t):
        return "subtotal", None
    if _TOT.search(t):
        return "total", None
    if _MARKUP.search(t):
        return "markup", pct
    if _ALT.search(t):
        return "alt", None
    return "other", pct


def is_summary(label):
    return kind(label)[0] != "other"


# ---- the page's words, in lines ------------------------------------------------------

def _lines(page):
    """Words grouped into lines by height: [{"y0", "y1", "words": [...]}],
    top to bottom; each word (x0, y0, x1, y1, text)."""
    words = [(w[0], w[1], w[2], w[3], w[4]) for w in
             page.get_text("words") or []]
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    out = []
    for w in words:
        cy = (w[1] + w[3]) / 2
        if out and abs(cy - out[-1]["cy"]) <= 2.5:
            ln = out[-1]
            ln["words"].append(w)
            ln["y0"], ln["y1"] = min(ln["y0"], w[1]), max(ln["y1"], w[3])
        else:
            out.append({"cy": cy, "y0": w[1], "y1": w[3], "words": [w]})
    for ln in out:
        ln["words"].sort(key=lambda w: w[0])
        ln["text"] = " ".join(w[4] for w in ln["words"])
    return out


_TITLE = re.compile(r"^alternate\b|\bitem\s+(no\.?\s*)?\d", re.I)


def _heading_candidates(ln):
    """The line's words that can be column headings: not a title's
    ("Alternate Bid Item 1:" beside the headings - its "Bid" and "Item"
    aren't columns)."""
    runs = []
    for w in ln["words"]:
        if runs and w[0] - runs[-1][-1][2] < 8:
            runs[-1].append(w)
        else:
            runs.append([w])
    return [w for r in runs if not _TITLE.search(" ".join(x[4] for x in r))
            for w in r]


def _headers(lines):
    """Header lines of price tables: (index of its last line, {kind: [x0,
    x1]}) - item / desc / unit / qty / money words, a heading's second
    line (Bid Unit / Price) taken with it."""
    out = []
    i = 0
    while i < len(lines):
        group = [lines[i]]
        if i + 1 < len(lines) and lines[i + 1]["y0"] - lines[i]["y1"] < 6:
            group.append(lines[i + 1])
        found = {}
        for ln in group:
            for w in _heading_candidates(ln):
                for k, rx in HEAD_WORDS.items():
                    if rx.search(w[4].strip(":.")):
                        found.setdefault(k, []).append(w)
        k = i + len(group)
        nxt = lines[k]["words"][0][4] if k < len(lines) else ""
        # an alternates table headed "Units / Quantity / Unit Price /
        # Total Price" with no Item column heading, its rows starting
        # "A1-1" (a real EJCDC addendum, Dec 8)
        if "money" in found and len(found) >= 3 and (
                "item" in found or ITEM.fullmatch(nxt) or any(
                    ITEM.fullmatch(lines[j]["words"][0][4])
                    for j in range(k, min(k + 4, len(lines)))
                    if lines[j]["y0"] - group[-1]["y1"] < 70)):
            out.append((i + len(group) - 1, found))
            i += len(group)
        else:
            i += 1
    return out


def _columns(found, right, cols=None):
    """Column x ranges [(x0, x1, heading)] from the header words, or the
    ruled dividers (cols) when the table has them."""
    words = sorted((w for ws in found.values() for w in ws),
                   key=lambda w: w[0])
    if cols and len(cols) >= 4:
        spans = list(zip(cols, cols[1:]))
    else:
        groups = []
        for w in words:
            if groups and w[0] - groups[-1][-1][2] < 8:
                groups[-1].append(w)
            else:
                groups.append([w])
        starts = [min(w[0] for w in g) for g in groups]
        spans = [(s - 4 if k else s - 8,
                  (starts[k + 1] - 4) if k + 1 < len(starts) else right)
                 for k, s in enumerate(starts)]
    out = []
    for x0, x1 in spans:
        head = " ".join(w[4] for w in sorted(words, key=lambda w: (
            round(w[1]), w[0])) if x0 - 1 <= (w[0] + w[2]) / 2 <= x1 + 1)
        out.append((x0, x1, head))
    return out


def money_from_heads(spans):
    """(price column index or None, amount column index) from headings."""
    ext = price = None
    for k, (_a, _b, h) in enumerate(spans):
        if PRICE.search(h):
            price = k
        elif AMOUNT.search(h) and not NOT_MONEY.fullmatch(h.strip()):
            ext = k
    if ext is None and price is not None:
        return None, price          # one money column, called "price"
    if price is not None and price >= ext:
        price = None
    return price, ext


def money_cols(page, cols, rows, head, ink):
    """(price column or None, amount column) of a ruled table: from the
    headings when the page has words, else the trailing columns left blank
    on most rows (ink(rect) -> share of ink)."""
    n = len(cols) - 1
    hy0, hy1 = head if head else (rows[0][0] - 36, rows[0][0])
    words = [w for w in page.get_text("words") or []
             if hy0 - 1 <= (w[1] + w[3]) / 2 <= hy1 + 1]
    if words:
        spans = []
        for k in range(n):
            h = " ".join(w[4] for w in sorted(words, key=lambda w: (
                round(w[1]), w[0]))
                if cols[k] <= (w[0] + w[2]) / 2 <= cols[k + 1])
            spans.append((cols[k], cols[k + 1], h))
        price, ext = money_from_heads(spans)
        if ext is not None and ext == n - 1:
            if price is None and ext >= 1 and _blank(cols, rows, ext - 1, ink) \
                    and not NOT_MONEY.search(spans[ext - 1][2]) \
                    and spans[ext - 1][2].strip() == "":
                price = ext - 1
            return price, ext
    blank = 0
    for k in range(n - 1, -1, -1):
        if _blank(cols, rows, k, ink):
            blank += 1
        else:
            break
    if blank == 1:
        return None, n - 1
    return n - 2, n - 1


def _blank(cols, rows, k, ink):
    empty = sum(1 for y0, y1 in rows if ink((cols[k], y0, cols[k + 1], y1))
                < 0.012)
    return empty >= max(1, 0.6 * len(rows))


# ---- a form whose rows have no ruled lines ------------------------------------------

UNIT = re.compile(r"^(L\.?S\.?|EA\.?|EACH|L\.?F\.?|S\.?Y\.?|S\.?F\.?|C\.?Y\.?|"
                  r"C\.?F\.?|TONS?|GAL\.?|ACR?E?S?|HRS?|MOS?|DAYS?|LBS?|V\.?F\.?|"
                  r"MH|LUMP|SUM|ALLOW\.?|LNFT|SQFT|SQYD|CUYD|M\.?G\.?|LOT|SET)$",
                  re.I)
_NUM = re.compile(r"^\$?\(?[\d,]+(\.\d+)?\)?%?$")
_ARTICLE = re.compile(r"^(ARTICLE|Article|SECTION|Section)\s+\d|^ARTICLE\b")


def _row_ok(ln, spans, money):
    """A price row, not a numbered paragraph ("4.01 Bidder shall ..."):
    past the description, only quantities, units, "$" and blanks - and at
    least one of them."""
    if len(spans) < 3:
        return True
    edge = spans[2][0]
    other = proof = 0
    for w in ln["words"][1:]:
        cx = (w[0] + w[2]) / 2
        if cx < edge:
            continue
        t = w[4]
        if _NUM.fullmatch(t) or UNIT.fullmatch(t) or BLANK.fullmatch(t) or \
                "_" in t or t in ("-", "$"):
            proof += 1
        else:
            other += 1
    return other < 2 and proof >= 1


def text_lines(page, cols=None, carry=None):
    """The price rows of a form read from its words: {"lines": [...],
    "total": {...} or None, "after": [...], "carry": ...} in
    bidform_fill's line shape, or None when the page has no price table.
    carry: the last page's table, when it ran on to this page without its
    headings again (Chief, Dec 8: items 23-31 on the next page)."""
    import fitz
    lines = _lines(page)
    if len(lines) < 2:
        return None
    heads = _headers(lines)
    right = page.rect.width - 36
    tables = []
    for n, (hi, found) in enumerate(heads):
        if "item" in found:
            spans = _columns(found, right, cols)
        else:
            # no Item / Description headings: the code column is as wide
            # as the first row's code, the description runs to the first
            # heading
            spans = _columns(found, right)
            w0 = next((ln["words"][0] for ln in lines[hi + 1:hi + 5]
                       if ITEM.fullmatch(ln["words"][0][4])),
                      lines[min(hi + 1, len(lines) - 1)]["words"][0])
            # a heading's last line under the two read ("Unit" / "Price"
            # on three staggered lines - a real addendum's alternates,
            # whose unit prices were left off)
            more = [w for ln in lines[hi + 1:hi + 3]
                    if ln["y0"] - lines[hi]["y1"] < 12 and
                    not ITEM.fullmatch(ln["words"][0][4])
                    for w in ln["words"] if w[0] >= spans[0][0] - 2 and
                    re.fullmatch(r"(?i)price|cost|amount|rate", w[4])]
            spans = [(a, b, (h + " " + " ".join(
                w[4] for w in more if a - 1 <= (w[0] + w[2]) / 2 <= b + 1)
            ).strip()) for a, b, h in spans]
            spans = [(w0[0] - 4, w0[2] + 3, "Item"),
                     (w0[2] + 3, spans[0][0], "Description")] + spans
        stop = heads[n + 1][0] - 1 if n + 1 < len(heads) else len(lines)
        tables.append((hi, spans, stop))
    if carry and (not heads or heads[0][0] > 0):
        first = heads[0][0] - 1 if heads else len(lines)
        tables.insert(0, (-1, carry, first))
    if not tables:
        return None
    items, total, after = [], None, []
    last_spans, open_ = None, False
    for n, (hi, spans, stop) in enumerate(tables):
        price_k, ext_k = money_from_heads(spans)
        if ext_k is None or len(spans) < 3:
            continue
        item_x1 = spans[0][1]
        body = lines[hi + 1:stop]
        for k, ln in enumerate(body):
            if _ARTICLE.match(ln["text"]):
                body = body[:k]          # the next article: the table ended
                break
        starts = []
        for k, ln in enumerate(body):
            w0 = ln["words"][0]
            if w0[0] < item_x1 and ITEM.fullmatch(w0[4]) and \
                    len(ln["words"]) >= 2 and _row_ok(ln, spans, ext_k):
                starts.append(k)
            elif (starts or (total is None and items)) and \
                    _TOT.search(ln["text"]) and \
                    not ITEM.fullmatch(w0[4]):
                starts.append(k)          # the total line ends the rows
                break
        def top(k):
            # a description that wraps above and below its item number
            # (the number centred on the row): the row starts at its first
            # line (a real addendum's alternates)
            ln = body[k]
            return min([b["y0"] for b in body[max(0, k - 2):k]
                        if b["y1"] > ln["y0"] + 1] + [ln["y0"]])
        rows = []
        for a, k in enumerate(starts):
            ln = body[k]
            nxt = top(starts[a + 1]) if a + 1 < len(starts) else (
                ln["y1"] + 14)
            rows.append((ln, nxt, k, top(k)))
        for ln, nxt, k, y_top in rows:
            w0 = ln["words"][0]
            if not ITEM.fullmatch(w0[4]):
                rect = _cell(ln, spans[ext_k], page)
                t = {"page": page.number, "rect": rect, "label": ln["text"]}
                if total is None and not after:
                    total = t
                else:
                    after.append(dict(t, kind="summary"))
                continue
            block = [b for b in body if y_top - 1 <= b["cy"] < nxt - 1]
            row = fitz.Rect(spans[0][0], y_top - 3, spans[-1][1],
                            max(b["y1"] for b in block) + 3)
            desc = " ".join(w[4] for b in block for w in b["words"]
                            if spans[0][1] <= (w[0] + w[2]) / 2 <
                            (spans[2][0] if len(spans) > 2 else right))
            line = {"page": page.number, "rect_row": row,
                    "rect_ext": _cell(ln, spans[ext_k], page, block),
                    "rect_price": (_cell(ln, spans[price_k], page, block)
                                   if price_k is not None else None),
                    "rect_desc": fitz.Rect(spans[1][0], row.y0, spans[1][1],
                                           row.y1),
                    "rect_item": fitz.Rect(spans[0][0], row.y0, spans[0][1],
                                           row.y1),
                    "code": w0[4].rstrip(".)"), "desc": desc}
            if total is None:
                items.append(line)
            else:
                after.append(dict(line, kind="item"))
        # a "Total ... $ ____" line under the table, outside its columns
        if total is None and items:
            last = items[-1]["rect_row"].y1
            for ln in lines[hi + 1:stop]:
                if ln["y0"] >= last - 1 and _TOT.search(ln["text"]) and \
                        ln["y0"] - last < 160:
                    total = {"page": page.number, "label": ln["text"],
                             "rect": _cell(ln, spans[ext_k], page)}
                    break
        last_spans = spans
        # the table runs on to the next page: its last row is an item (no
        # total line after it) near the foot of the page - the items, or an
        # alternates table under the total (a real addendum: A1-1 on
        # one page, A1-2 and its total on the next)
        open_ = bool(starts) and \
            ITEM.fullmatch(body[starts[-1]]["words"][0][4]) is not None and \
            not (total and total["page"] == page.number and
                 total["rect"].y0 > body[starts[-1]]["y0"]) and \
            body[starts[-1]]["y1"] > page.rect.height * 0.7
    if not items and not after:
        return None
    return {"lines": items, "total": total, "after": after,
            "carry": last_spans if open_ else None}


def _cell(ln, span, page, block=None):
    """Where an amount goes on this row in the column span: over the
    "____" blank when there is one (after its "$"), else the column at the
    row's first line."""
    import fitz
    x0, x1, _h = span
    for b in (block or [ln]):
        blanks = [w for w in b["words"]
                  if x0 - 6 <= w[0] <= x1 and BLANK.fullmatch(w[4])]
        unders = [w for w in blanks if "_" in w[4]]
        if unders:
            u0 = min(w[0] for w in unders)
            u1 = max(w[2] for w in unders)
            if unders[0][4].startswith("$"):
                u0 += (unders[0][2] - unders[0][0]) / len(unders[0][4])
            return fitz.Rect(u0, b["y0"] - 5, max(u1, u0 + 40), b["y1"] - 1)
    # no blank drawn: the column, at the row's first line (the "$" left out)
    dollar = [w for w in ln["words"] if x0 - 6 <= w[0] <= x1 and w[4] == "$"]
    a = dollar[0][2] + 1 if dollar else x0 + 2
    # not over the next column's "$" when the headings sit right of their
    # columns (a real addendum's alternates: Unit Price box over the Total
    # Price "$")
    nxt = [w[0] for w in ln["words"] if w[4].startswith("$") and
           a + 4 < w[0] < x1]
    b = min(nxt) - 3 if nxt else x1 - 2
    return fitz.Rect(a, ln["y0"] - 2, max(b, a + 30), ln["y1"] + 3)


_PARA = re.compile(r"^([A-Z]\.|\d+\.\d{2})$")


def rows_under(page, total, x0, x1, limit=260):
    """The rows under the total line that are not ruled like the items:
    a label at the left and a "$" box in the amount column (Mobilization,
    Contingency, Base Bid Total, an alternate, Total Including Bid
    Alternate - Chief's real WWTP form, Dec 8). [{"page", "label",
    "rect", "kind": "summary"}], top to bottom; stops at the next
    paragraph or article."""
    out = []
    top = total["rect"].y1
    for ln in _lines(page):
        if ln["cy"] <= top + 1:
            continue
        if ln["y0"] - top > limit or _ARTICLE.match(ln["text"]) or \
                _PARA.match(ln["words"][0][4]):
            break
        slot = [w for w in ln["words"] if x0 - 6 <= (w[0] + w[2]) / 2 <= x1
                and BLANK.fullmatch(w[4])]
        if not slot:
            continue
        label = " ".join(w[4] for w in ln["words"] if w[2] < x0 - 6 and
                         not _NUM.fullmatch(w[4]) and
                         not UNIT.fullmatch(w[4]) and w[4] != "$")
        if len(re.sub(r"[^A-Za-z]", "", label)) < 3:
            continue
        out.append({"page": page.number, "label": label, "kind": "summary",
                    "rect": _cell(ln, (x0, x1, ""), page)})
    return out
