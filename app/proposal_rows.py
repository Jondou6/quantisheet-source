"""Rows, totals and names of a sub's quote (Dec 21): the reading rules
proposal_level.parse() is made of.

A test on 62 real quotes read no prices: the columns of a table come out
of a PDF as separate lines, many quotes are one lump sum, and totals,
bidder names and alternates are worded many ways. This module has:

* visual_rows(): the words of a page put back into the rows a person sees,
  by where they are on the page, each row split into its cells;
* item(): a priced row, trusted only when quantity x unit price is the
  amount;
* total_on(): a total in the wordings subs use, with how sure it is;
* alternate_on(), bidder(), document_kind(), noise(): alternates, the
  company that sent the quote, drawings / spec sheets / letters that are
  not quotes, and page furniture that isn't an exclusion.

A wrong price is worse than a missing one: what can't be confirmed is left
unread or marked as a guess for a person to check.

Pure Python, no Qt, no AI.
"""
import os
import re

# ---- numbers -------------------------------------------------------------------

UNITS = (r"LF|LNFT|EA|EACH|CY|SY|SF|SQFT|SQ|LS|LOT|TON|TONS|TN|HR|HRS|"
         r"HOUR|HOURS|GAL|AC|ACRE|VF|VLF|DAY|DAYS|MO|MONTH|WK|WEEK|LB|LBS|"
         r"CF|BF|FT|SET|SETS|PR|PC|PCS|ROLL|BOX|BAG|MH|UNIT|UNITS")
_SAME_UNIT = {"EACH": "EA", "SQFT": "SF", "LNFT": "LF", "PCS": "PC",
              "HOUR": "HR", "HOURS": "HR", "ACRE": "AC", "MONTH": "MO",
              "WEEK": "WK", "LBS": "LB", "SETS": "SET", "UNIT": "EA",
              "UNITS": "EA"}
_UNIT = re.compile(rf"^(?:{UNITS})\.?$", re.I)
# a number as money: $ in front, or thousands commas, or cents
_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
_MONEY = re.compile(rf"(?<![\w.,])(?P<neg>-\s?)?(?P<open>\()?(?P<neg2>-)?"
                    rf"(?P<cur>\$)?(?P<num>{_NUM})(?P<close>\))?"
                    rf"(?![\w,]*\d)(?!\.\d)(?!\s?(?:%|\"|'))")
_ONLY = re.compile(rf"^\(?\$?\s*\(?\s*{_NUM}\s*\)?(?:\s*USD)?$", re.I)


def tidy(t):
    """Dot leaders out, "$ 1,200" and "$ (1,200)" closed up."""
    t = re.sub(r"(?:\s*(?:\.|…|_|·)){3,}\s*", "  ", t)
    t = re.sub(r"…", " ", t)
    t = re.sub(r"\$\s*\(\s*([\d,.]+)\s*\)", r"($\1)", t)
    t = re.sub(r"\(\s*\$\s*([\d,.]+)\s*\)", r"($\1)", t)
    t = re.sub(r"\$\s+(?=\d)", "$", t)
    return re.sub(r"\s+", " ", t).strip()


def amounts(t):
    """[(start, end, value, has $, looks like money)] in a tidied line.
    A number in parentheses or with a minus is negative (a credit)."""
    out = []
    for m in _MONEY.finditer(t):
        s = m.group("num")
        v = float(s.replace(",", ""))
        if m.group("neg") or m.group("neg2") or \
                (m.group("open") and m.group("close")):
            v = -v
        cur = bool(m.group("cur"))
        out.append((m.start(), m.end(), v, cur,
                    cur or "," in s or bool(re.search(r"\.\d\d$", s))))
    return out


# ---- the rows a person sees ----------------------------------------------------

_MARKER = re.compile(r"^(?:[-•*▪‣○●·◦]|\(?\w{1,2}[.)])$")


def _undouble(items):
    """Bold made by printing each letter twice reads "WWoooodd  $$44..":
    one letter of each pair, in a row that has such a word."""
    def twice(w):
        return len(w) % 2 == 0 and w[::2] == w[1::2]
    if not any(len(w) >= 6 and w.isalpha() and twice(w)
               for w, _r, _v in items):
        return items
    return [(w[::2] if twice(w) else w, r, v) for w, r, v in items]


def visual_rows(words, matrix=None):
    """[[(cell words)], ...]: the page's words put into rows by height on
    the page, each row split into cells where there is a wide gap.
    `words`: [(text, (x0, y0, x1, y1))]; `matrix` turns them the way the
    page is shown (a rotated page). A cell is {"words", "x0", "x1", "y0",
    "y1"} with the words' own boxes kept as they came."""
    import fitz
    if matrix is not None:
        # the way that has the words of a line going left to right (a page
        # can be turned to set its text level, or have level text turned)
        def level(mx):
            n, last = 0, None
            for _w, r in words:
                v = fitz.Rect(r) * mx if mx is not None else fitz.Rect(r)
                v.normalize()
                if last is not None and v.x0 >= last.x1 - 1 and \
                        abs(v.y0 - last.y0) < v.height / 2:
                    n += 1
                last = v
            return n
        if level(None) >= level(matrix):
            matrix = None
    seen = []
    for w, r in words:
        v = fitz.Rect(r)
        if matrix is not None:
            v = v * matrix
            v.normalize()
        if str(w).strip():
            seen.append((w, r, v))
    seen.sort(key=lambda s: ((s[2].y0 + s[2].y1) / 2, s[2].x0))
    rows = []
    for s in seen:
        yc, h = (s[2].y0 + s[2].y1) / 2, max(s[2].height, 1.0)
        row = rows[-1] if rows else None
        if row is not None and \
                abs(yc - row["yc"]) <= 0.4 * min(h, row["h"]):
            row["items"].append(s)
        else:
            rows.append({"yc": yc, "h": h, "items": [s]})
    out = []
    for row in rows:
        cells = []
        for w, r, v in sorted(_undouble(row["items"]),
                              key=lambda s: s[2].x0):
            c = cells[-1] if cells else None
            near = c is not None and v.x0 - c["x1"] <= \
                1.2 * max(v.height, 1.0)
            if near or (c is not None and len(c["words"]) == 1 and
                        _MARKER.match(c["words"][0][0])):
                c["words"].append((w, r))
                c["x1"] = max(c["x1"], v.x1)
                c["y0"], c["y1"] = min(c["y0"], v.y0), max(c["y1"], v.y1)
            else:
                cells.append({"words": [(w, r)], "x0": v.x0, "x1": v.x1,
                              "y0": v.y0, "y1": v.y1})
        out.append(cells)
    return out


# ---- priced rows ---------------------------------------------------------------

def unit_name(u):
    u = u.upper().rstrip(".")
    return _SAME_UNIT.get(u, u)


def _close(qty, price, amt):
    # a unit price is rounded to the cent, so the product can be off by
    # half a cent a unit
    return abs(qty * price - amt) <= max(0.02, 0.0051 * abs(qty) + 0.01)


def item(t):
    """A row with a quantity, a unit price and an amount, in whatever
    order the sub's table has them: {"item_no", "desc", "qty", "unit",
    "price", "amount"}, or None unless quantity x unit price is the
    amount."""
    t = re.sub(r"(?<=\d)\s*(?:/|per\s)\s*(?:" + UNITS + r")\b\.?", "",
               tidy(t), flags=re.I)
    t = re.sub(r"\b(?:sq|lin?)\.?\s?ft\b\.?", lambda m: "SF" if
               m.group(0)[0] in "sS" else "LF", t, flags=re.I)
    t = re.sub(r"\s+(?:[TXYN*])$", "", t)           # a tax mark at the end
    t = re.sub(r"\$\s?-\s?$", "", t)
    toks = t.split()
    val = {}
    for i, w in enumerate(toks):
        a = amounts(w.strip(";:"))
        if len(a) == 1 and a[0][1] - a[0][0] == len(w.strip(";:")):
            val[i] = a[0]
        elif re.fullmatch(r"\d+\.\d{3,4}", w):
            val[i] = (0, len(w), float(w), False, False)
        elif re.fullmatch(r"\$\d+\.\d{3,4}", w):
            val[i] = (0, len(w), float(w[1:]), True, True)
    if len(val) < 3 or max(val) != len(toks) - 1:
        return None
    nums = sorted(val)
    a_i, p_i = nums[-1], nums[-2]
    if not val[a_i][4]:
        return None
    amt, price = val[a_i][2], val[p_i][2]
    # a price and its amount stand together (a unit or "@" between them)
    if any(not _UNIT.match(w) and w not in ("@", "=", "at")
           for w in toks[p_i + 1:a_i]):
        return None
    cands = [i for i in nums[:-2] if not val[i][3] and val[i][2] > 0]

    def rank(i):
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        prv = toks[i - 1] if i else ""
        return (0 if _UNIT.match(nxt) else 1 if i == p_i - 1 else
                2 if _UNIT.match(prv) else 3 if i == nums[0] == 0 else 4)
    for i in sorted(cands, key=rank):
        k = rank(i)
        if k == 4 or not _close(val[i][2], price, amt):
            continue
        used, unit = {i, p_i, a_i}, ""
        for j in (i + 1, i - 1, p_i + 1):
            if 0 <= j < len(toks) and j not in used and \
                    _UNIT.match(toks[j]):
                unit = unit_name(toks[j])
                used.add(j)
                break
        no = ""
        if 0 not in used and re.fullmatch(r"\d{1,3}[.)]?", toks[0]) and \
                i != 0 and not re.match(
                    r"(?:in|inch|ft|gal|ton|tons|amp|kva|mil|ga|hp|kw|oz)\b",
                    toks[1], re.I):
            no = toks[0].rstrip(".)")
            used.add(0)
        desc = " ".join(w for j, w in enumerate(toks) if j not in used and
                        w not in ("@", "=") and not (
                            w == "at" and j >= i))
        if len(re.findall(r"[A-Za-z]", desc)) < 2:
            continue
        return {"item_no": no, "desc": desc.strip(" .,-:*|"),
                "qty": val[i][2], "unit": unit or "EA", "price": price,
                "amount": amt}
    return None


_RATE = re.compile(r"(?:^|\s|/)(?:per|an?|each)\s+(?:hour|hr|day|week|month|"
                   r"man|trip|foot|yard|ton|" + UNITS + r")\b|/\s?(?:" +
                   UNITS + r")\b|\bper\b|\beach\b|\bhourly\b", re.I)
_NOT_ITEM = re.compile(r"\b(?:sub-?\s?total|total|balance|deposit|retain\w*|"
                       r"down\s?payment|payment|insur\w+|liabilit\w+|limit|"
                       r"up to|minimum|exceed\w*|exclud\w*|not included|"
                       r"if|option\w*|alternate\w*|add|deduct|not|allowance|"
                       r"deductible)\b", re.I)


def one_price(t):
    """A row that is a description and one amount at its end (no quantity
    to check it with): (desc, amount), else None. Used only when all of
    them add up to the quote's own total."""
    t = tidy(t)
    a = amounts(t)
    if len(a) != 1 or not a[0][4] or a[0][1] < len(t):
        return None
    desc = t[:a[0][0]].strip(" .-:*|=")
    if len(re.findall(r"[A-Za-z]", desc)) < 3 or _NOT_ITEM.search(desc) \
            or _RATE.search(desc):
        return None
    desc = re.sub(r"\s+(?:1\s+)?(?:LS|lump sum|LOT)$", "", desc, flags=re.I)
    return desc, a[0][2]


# ---- totals --------------------------------------------------------------------

BASE, STRONG, TOTAL, WEAK, SUBTOTAL = 4, 3, 2, 1, 0
_Q = (r"(?:net|lump\s?sum|base|bid|contract|quote|quoted|quotation|proposal|"
      r"proposed|project|job|price|pricing|amount|cost|sum|due|investment|"
      r"installed|turnkey|package|order|estimate|value|set|fixed)")
_LABELS = [
    (BASE, re.compile(rf"(?:total\s+)?(?:lump\s?sum\s+)?base\s+(?:bid|"
                      rf"proposal|price|quote|contract)\b(?:\s+{_Q}\b|"
                      rf"\s+total\b)*", re.I)),
    (SUBTOTAL, re.compile(r"sub\s?-?\s?total\b", re.I)),
    (STRONG, re.compile(rf"(?:(?:grand|combined|overall|complete)\s+"
                        rf"total\b(?:\s+{_Q}\b)*|"
                        rf"(?:total\s+)?amount\s+due\b|total\s+net\b|"
                        rf"net\s+(?:total|price)\b|"
                        rf"(?:client|customer|order|estimate)\s+total\b|"
                        rf"total(?:\s+{_Q}\b)+|{_Q}(?:\s+{_Q}\b)*\s+total\b|"
                        rf"(?:lump\s?sum|set|fixed|bid|contract|quote|"
                        rf"quoted|proposal|project|job)\s+(?:price|amount|sum|cost|"
                        rf"total|bid)\b)", re.I)),
    (TOTAL, re.compile(r"total\b", re.I)),
    (WEAK, re.compile(r"(?:(?:net|sell|selling)\s+)?(?:price|pricing|cost|"
                      r"amount|investment|lump\s?sum)\b", re.I))]
_LEAD = re.compile(r"^(?:[\W_]*|\W*\d{1,2}[.)]\s*)(?:(?:our|your|the|this)"
                   r"\s+)?", re.I)
# "... for the sum of $X", "a base bid of $X" anywhere in a sentence
_SAID = re.compile(r"\b(?:(?P<base>(?:total\s+)?base\s+(?:bid|price)(?:\s+"
                   r"(?:price|amount))?)|(?P<sum>(?:total\s+|lump\s+|net\s+)*"
                   r"sum|total\s+(?:price|cost|amount)|lump\s+sum\s+price|"
                   r"set\s+price|in\s+the\s+amount)|"
                   r"(?P<price>price))\s+(?:of|is)\b", re.I)
_OFFER = re.compile(r"\b(?:propose|proposal|bid|quote|furnish|provide|"
                    r"perform|complete|labor|material|work|job|project|"
                    r"install\w*|for\s+(?:the|a)\s+(?:total\s+|lump\s+)*sum|"
                    r"dollars|hereby|submit|total\s+sum)\b", re.I)
# limits written into the terms and conditions, never the price
_CAP = re.compile(r"\b(?:liabilit\w*|liable|(?<!guaranteed )maximum|aggregate|"
                  r"(?:not|never)\s+(?:to\s+)?exceed\w*|per\s+occurrence|"
                  r"coverage|damages|indemni\w*|penalt\w*)\b", re.I)
_CAP_WORDS = re.compile(r"\b(?:insur\w+|covered|claims?|policy|warrant\w+|"
                        r"up\s+to|in\s+excess|limit(?:ed|s)?)\b", re.I)
_WE_BID = re.compile(r"\b(?:we|hereby)\s+(?:\w+\s+)?(?:propose|submit|offer|"
                     r"quote|bid)\b|\bbase\s+bid\b|\blump\s?sum\b|"
                     r"\bfor\s+the\s+(?:\w+\s+)?sum\b", re.I)


def is_cap(t, before="", after="", said=True):
    """Is the amount in this line a limit in the terms (a liability cap,
    insurance, a warranty's maximum) and not the price? A sentence
    (`said`) is read with the lines around it, since it wraps."""
    if _CAP.search(t):
        return True
    if not said or _WE_BID.search(f"{before} {t}"):
        return False
    if after[:1].isupper():
        after = ""                         # a sentence of its own
    return bool(_CAP.search(f"{before} {after}") or
                _CAP_WORDS.search(f"{before} {t}"))


_PER_PLANS = re.compile(r"\bper\s+(?:the\s+)?(?:attached\s+)?(?:plan|"
                        r"drawing|spec|scope|contract|bid|addend|document)"
                        r"\w*|\bexclud\w+\s+(?:sales\s+)?tax\w*|\b(?:plus|"
                        r"before|without)\s+(?:applicable\s+)?(?:sales\s+)?"
                        r"tax\w*|\b(?:(?:all|labou?r|materials?|equipment|"
                        r"tools|supervision|taxes|freight)\b[\s,&]*(?:and\b"
                        r"\s*)?){2,}", re.I)
_BLOCK = re.compile(
    r"\b(?:not|exclud\w*|add|adds|deduct\w*|alternates?|alt|options?|"
    r"optional|per|each|every|deposit|down|fees?|bond\w*|permits?|minimum|"
    r"maximum|allowance|up to|over|under|exceed\w*|excess|hour\w*|hours|"
    r"rate|if|retain\w*|paid|payments?|balance|liabilit\w*|insur\w*|"
    r"coverage|weight|qty|quantity|savings|discount|credits?|freight|"
    r"shipping|unit|labor|material|materials|equipment|page|pages|sheets?|"
    r"increase|surcharge)\b", re.I)
_TAX_ONLY = re.compile(r"^\W*(?:sales\s+|use\s+)?tax\b", re.I)
_AFTER_BAD = re.compile(r"^\s*(?:/|per\b|each\b|ea\b|allowance|deposit|"
                        r"credit|an?\s+hour|%|for\s+alt|(?:" + UNITS +
                        r")\b)", re.I)
_FILLER = re.compile(r"\b(?:usd|us|dollars?|with|w/|including|includes|incl|"
                     r"tax|taxes|sales|applicable|all|the|of|for|is|in|"
                     r"amount|cost|work|above|installed|complete|job|"
                     r"proposal|project|bid|price|quote)\b", re.I)
_HEADER = re.compile(r"\b(?:description|qty|quantity|rate|item|part|hours|"
                     r"units?|u/?m|uom|each|ext(?:ended|ension)?|sku)\b",
                     re.I)


def is_header(t):
    """A table's heading row: "Item  Description  Qty  Unit  Total"."""
    return not re.search(r"\d", t) and len(t) < 120 and \
        len({m.lower() for m in _HEADER.findall(t)}) >= 1 and \
        len(re.findall(r"[A-Za-z]+", t)) <= 14


def _pick(rest, label_rank):
    """The amount a label is followed by: (value, several, between) or
    None."""
    a = [x for x in amounts(rest) if x[4] or
         (abs(x[2]) >= 10000 and x[2] == int(x[2]) and label_rank >= TOTAL)]
    cur = [x for x in a if x[3]]
    a = cur or a
    if not a:
        return None
    first = a[0]
    between = _PER_PLANS.sub(" ", rest[:first[0]])
    if _TAX_ONLY.search(between) or _BLOCK.search(between) or \
            _AFTER_BAD.search(rest[first[1]:]):
        return None
    if not first[3]:
        # no $: the number has to end the line, and be one
        if re.search(r"\w", rest[a[-1][1]:]) or \
                re.search(r"[A-Za-z]", _FILLER.sub(" ", between)):
            return None
    # "Total  $10,000.00  $600.00  $10,600.00": the last column
    run = [first]
    for x in a[1:]:
        if re.search(r"[A-Za-z]", rest[run[-1][1]:x[0]]):
            break
        run.append(x)
    vals = {abs(x[2]) for x in run}
    return abs(run[-1][2]), len(vals) > 1, between


_CLAUSE = re.compile(r"[,;.]\s+(?=(?:grand\s+|bid\s+)?total\b)", re.I)
# "Total Price for above 1.0 SITE Items" is one section's total
_SECTION = re.compile(r"\b(?:above|items?|sections?|phase|part|divisions?|"
                      r"area|building|bldg)\b", re.I)


def total_on(t, starts=(0,)):
    """A total written on this line: {"rank", "value", "label", "guess":
    why or ""}; {"rank", "value": None, "label", "at"} when the label ends
    the line and its amount may be on the next one; or None. `starts`:
    where each cell of the row begins in `t` (a tidied line)."""
    waiting = None
    # "Sales tax will be added later, Total Price $21,340.60"
    starts = list(starts) + [m.end() for m in _CLAUSE.finditer(t)] + [
        m.start() for m in re.finditer(r"\bset\s+price\b", t, re.I)
        if m.start() and re.match(r"[^$]{0,40}\$|\W*\d", t[m.end():])]
    for s in starts:
        part = t[s:]
        off = _LEAD.match(part).end()
        body = part[off:]
        for rank, rx in _LABELS:
            m = rx.match(body)
            if not m:
                continue
            rest = body[m.end():]
            label = m.group(0)
            # Dec 23 (a real earthwork quote): "Base Total" closes the stone
            # base section; it's a subtotal, not the bid ("Base Bid" is BASE)
            if rank == STRONG and re.fullmatch(r"base\s+total", label.strip(),
                                               re.I):
                rank = SUBTOTAL
            if not re.search(r"\d", rest):
                if rank != SUBTOTAL and (re.match(
                        r"[\s:.]*(?:\$\s*(?:_|[a-z])|\$?\s*_{3,})", rest) or
                        re.match(r"set\b", label, re.I) and
                        re.match(r"[\s:.]*for\b", rest, re.I)):
                    # a form's blank: the price may be typed over it
                    waiting = waiting or {
                        "rank": rank, "value": None, "label": label,
                        "at": s, "blank": True}
                elif not re.search(r"[A-Za-z]", rest.replace("USD", "")) or \
                        re.fullmatch(r"\W*(?:sum\s+)?of\W*", rest, re.I):
                    if waiting is None and not is_header(t):
                        waiting = {"rank": rank, "value": None,
                                   "label": label, "at": s}
                break
            got = _pick(rest, rank)
            if got is None:
                if rank == STRONG and (re.match(r"\s*\$\s*[a-z]", rest) or
                                       re.match(r"set\b", label, re.I)):
                    waiting = waiting or {
                        "rank": rank, "value": None, "label": label,
                        "at": s, "blank": True}
                break
            value, several, between = got
            extra = re.sub(r"[\W_]+", " ", _FILLER.sub(" ", between)).strip()
            if rank == WEAK and re.sub(r"[\W_]", "", between) and not \
                    re.search(r"above|this\s+(?:work|proposal)|complete|\bis\b"
                              r"|\bof\b", between, re.I):
                break
            guess = ""
            if rank == STRONG and _SECTION.search(between):
                rank = TOTAL
            elif rank == TOTAL and extra:
                rank, guess = WEAK, f'it is labeled "{label} {extra}"'
            elif rank == WEAK and extra:
                guess = f'it is labeled "{label} {extra}"'
            elif rank == SUBTOTAL:
                guess = "only a subtotal was found"
            if several:
                guess = guess or "there is more than one amount on its line"
            if not value:
                break
            return {"rank": rank, "value": value, "label": label,
                    "guess": guess}
    m = re.match(r"^(?P<s>[A-Za-z][\w &/,()-]{2,50}?)\s+(?P<l>price|total)\s*"
                 r"[:.]+\s*(?P<a>\$\s*[\d,]+(?:\.\d\d)?)\s*$", t, re.I)
    if m and not _BLOCK.search(m.group("s")) and \
            not re.search(r"\bunit\b", m.group("s"), re.I):
        v = amounts(m.group("a"))
        if v and v[0][2] > 0:             # "HVAC Price: $28,450.00"
            return {"rank": WEAK if m.group("l").lower() == "price" else
                    TOTAL, "value": v[0][2], "label": m.group("l"),
                    "guess": f'it is labeled "{m.group("s")} '
                    f'{m.group("l")}"'}
    for m in _SAID.finditer(t):
        before = t[max(0, m.start() - 45):m.start()]
        if _BLOCK.search(_PER_PLANS.sub(" ", before)):
            continue
        rank = BASE if m.group("base") else STRONG if m.group("sum") else \
            WEAK
        rest = t[m.end():]
        if not re.search(r"\d", rest):
            if waiting is None and (not re.search(r"[A-Za-z]", rest) or
                                    re.search(r"\b(?:dollars|hundred|"
                                              r"thousand|million)\b", rest,
                                              re.I)):
                waiting = {"rank": rank, "value": None, "at": m.start(),
                           "label": m.group(0)}
            continue
        got = _pick(rest, STRONG)
        if got and got[0] and ("$" in rest or rank > WEAK):
            return {"rank": rank, "value": got[0], "label": m.group(0),
                    "said": True, "guess": 'it is labeled only "price"'
                    if rank == WEAK else "it is named in a sentence"
                    if not _OFFER.search(t) else ""}
    return waiting


UNIT_HEAD = re.compile(r"\b(?:unit\s+(?:price|cost|rate)s?|price\s+per|"
                       r"rate\s+(?:sheet|schedule))\b", re.I)
_UNIT_PRICE = re.compile(rf"^(?P<d>.*?[A-Za-z]{{3}}.*?)[\s:.*-]*(?:\(?unit\s+"
                         rf"(?:price|cost|rate)\)?[\s:=-]*)?\$(?P<p>[\d,]+"
                         rf"(?:\.\d+)?)\s*(?:(?:per|/|an?)\s*)?(?P<u>{UNITS}|"
                         rf"yards?|cubic\s+yards?|loads?|foot|feet|square\s+"
                         rf"f(?:oo|ee)t|gallons?)?\b(?P<r>.*)$", re.I)


def unit_price(t, under_heading=False):
    """A rate ("Binder mix (Unit Price): $1,310.00 per ton", or a plain
    priced row under a "Unit Price" heading): {"desc", "unit", "price"},
    or None. A rate is never a bid."""
    m = _UNIT_PRICE.match(t)
    if not m or len(amounts(t)) != 1:
        return None
    named = bool(re.search(r"\bunit\s+(?:price|cost|rate)\b", t, re.I)) or (
        m.group("u") and re.search(r"\$[\d,.]+\s*(?:/|per\b|an?\b)", t, re.I))
    if not named and not (under_heading and not m.group("r").strip()):
        return None
    if _NOT_ITEM.search(m.group("d")):
        return None
    desc = re.sub(r"\s*\(?unit\s+(?:price|cost|rate)\)?", "", m.group("d"),
                  flags=re.I)
    return {"named": bool(named), "desc": desc.strip(" .-:*("),
            "unit": unit_name(m.group("u") or ""),
            "price": float(m.group("p").replace(",", ""))}


def amount_only(t):
    """The value of a line that is nothing but an amount ("$45,000.00",
    "($ 45,000)", "Forty-five thousand dollars ($45,000.00)"), else None;
    0.0 for a line with only the "$"."""
    t = tidy(t)
    if re.fullmatch(r"\(?\$\)?", t):
        return 0.0
    if _ONLY.match(t):
        a = amounts(t)
        if len(a) == 1 and (a[0][4] or abs(a[0][2]) >= 10000):
            return abs(a[0][2])
        return None
    a = amounts(t)
    if a and a[0][0] == 0 and a[0][3] and len(a) == 1 and \
            not _AFTER_BAD.search(t[a[0][1]:]) and \
            not _BLOCK.search(_PER_PLANS.sub(" ", t[a[0][1]:])):
        return abs(a[0][2])                 # "$45,000.00 plus sales tax"
    if re.search(r"\bdollars\b", t, re.I) and not _BLOCK.search(t):
        a = [x for x in amounts(t) if x[3]]
        if len(a) == 1:
            return abs(a[0][2])
    return None


# ---- alternates ----------------------------------------------------------------

_ID = r"(?:#|no\.?|number)?\s*(?P<no>[A-Z]?-?\d{1,3}[A-Z]?|[A-Z])\b"
_ALT = re.compile(rf"^\W*(?:(?:add(?:itive)?|deduct(?:ive)?|bid|voluntary)\s+)?"
                  rf"alt(?:ernates?|ernative)?\b\.?\s*(?:bid\b\s*)?(?:\(?(?:add|"
                  rf"deduct)\)?\b\s*(?=[#:\d-]|no\b|[A-Z]\b))?(?:{_ID})?"
                  rf"\s*[:.)–-]*\s*(?P<rest>.*)$", re.I)
_OPT = re.compile(rf"^\W*option(?:al)?\b\s*(?:{_ID})?\s*[:.)–-]*\s*"
                  rf"(?P<rest>.*)$", re.I)
_ITEM_ID = re.compile(r"^\W*item\s+(?P<no>[A-Z]-?\d{1,2})\b\s*[:.)–-]*\s*"
                      r"(?P<rest>.*)$", re.I)
_ADD = re.compile(r"^\W*(?P<rest>(?:add|deduct)\b(?!\s*(?:itional|endum)).*)$",
                  re.I)
_ADD_FOR = re.compile(r"\b(?P<rest>(?:add|deduct)\s+(?:an?\s+)?(?:additional"
                      r"\s+)?\$\d.*)$", re.I)
ALT_HEAD = re.compile(r"^\W*(?:(?:bid|add|price|optional)\s+)?(?:alternates?|"
                      r"options)(?:\s+(?:pricing|prices?|bids?|adds?|"
                      r"items))?\s*:?\W*$", re.I)


def alternate_on(t, in_section=False):
    """An alternate on this (tidied) line: {"no", "desc", "amount"} with
    amount None when it isn't on the line; None when it is no alternate.
    A deduct is a negative amount."""
    m = _ALT.match(t) or _OPT.match(t) or _ITEM_ID.match(t)
    mid = False
    named = bool(m)
    if m and re.match(r"^\W*options\b", t, re.I) and not amounts(t):
        return None                        # "Options - add as required"
    if m is None:
        m = _ADD.match(t) or _ADD_FOR.search(t)
        if m and re.search(r"\w", t[:m.start("rest")]):
            # "OS&Y (for NRS add $219.00)  $1,234.00": a price list's note
            # (it says no "for what" after the amount)
            up = t[:m.start("rest")]
            what = re.search(r"\$[\d,.]+\)?\s+(?:for|to)\s+(?:\w\S*\s+)?\w{3}",
                             m.group("rest"), re.I)
            if what is None and (
                    t.count("(") != t.count(")") or
                    up.count("(") > up.count(")") or
                    len(re.findall(r"[A-Za-z]", up)) < 6 or
                    sum(x[3] for x in amounts(t)) > 1):
                return None
            mid = True
        elif m and t.count("(") != t.count(")"):
            return None                    # the end of such a note
        if m is None and in_section:
            m = re.match(r"^\W*(?:(?P<no>[A-Z]?\d{1,2})[.):]?\s+)?"
                         r"(?P<rest>.*[A-Za-z]{3}.*)$", t)
    if m is None:
        return None
    rest = m.group("rest").strip()
    a = [x for x in amounts(rest) if x[4]]
    a = [x for x in a if x[3]] or a
    no = (m.groupdict().get("no") or "")
    if not a:
        return {"no": no, "desc": rest.strip(" .-:"), "amount": None} \
            if named and (no or len(rest) < 90) else None
    x = a[0] if mid else a[-1]
    v = abs(x[2])
    if re.search(r"\b(?:deduct\w*|credit|less)\b", t, re.I) or \
            "-$" in t.replace(" ", ""):
        v = -v
    desc = (rest[:x[0]].rstrip(" .-:(") + " " +
            rest[x[1]:].lstrip(" .-:)")).strip()
    desc = re.sub(r"^(?:add|deduct)\s+(?:for|to)\s+", "", desc, flags=re.I)
    if re.fullmatch(r"(?:add|deduct)?\W*", desc, re.I) and m.start("rest"):
        # "For a five-year warranty please add $1,200.00"
        desc = re.sub(r"\s+please\s*$", "", t[:m.start("rest")],
                      flags=re.I).strip(" .-:;,")
    # the same amount again, and a quantity column
    desc = re.sub(r"\s*\$[\d,]+(?:\.\d\d)?(?:\s+\d{1,3})?\s*$|"
                  r"(?<=[A-Za-z)])\s+1$", "", desc)
    if desc.count(")") > desc.count("("):
        desc = desc.rstrip(") .")
    if not named and re.fullmatch(r"(?:add|deduct)?\W*", desc, re.I):
        return None
    return {"no": no, "desc": desc.rstrip(" .") or rest, "amount": v}


# ---- exclusions: what isn't one ------------------------------------------------

_NOISE = re.compile(r"\bcontinued\b|\bnext page\b|^\W*page\s+\d+|"
                    r"\b(?:nicet|osha|certified|days\s+of\s+invoice)\b|"
                    r"^\W*\d+\s+of\s+\d+\W*$|^\W*(?:phone|fax|tel|e-?mail|"
                    r"www\.|printed|quote\s*(?:#|no)|date)\b|https?://|"
                    r"\S+@\S+\.\w+", re.I)
_CATALOG = re.compile(r"\b(?:[A-Z]{1,5}-?\d{3,}[-A-Z0-9/]*|\d{5,}[-A-Z0-9]*)"
                      r"\b")
_PLAIN_END = re.compile(
    r"^\W*(?:terms|payment|accept\w*|warrant\w*|signature|signed|submitted|"
    r"sincerely|respectfully|regards|thank|pric(?:e|ing)|proposal|scope|"
    r"schedule|alternates?|options?|(?:general\s+)?conditions|by\s*:|"
    r"authoriz\w*|we\s+(?:propose|look|appreciate)|total|base bid|sales|"
    r"quot\w+|valid|this\s+(?:quot|propos|price)\w*|if you|please|name\s*:|"
    r"title\s*:|date\b)", re.I)


def noise(t):
    """Page furniture or a product catalog line, not an exclusion."""
    if len(re.findall(r"[A-Za-z]", t)) < 3 or _NOISE.search(t):
        return True
    if any(x[3] for x in amounts(tidy(t))) and \
            re.search(r"[\d)]\s*(?:/?\s?(?:" + UNITS + r"))?\W*$", t, re.I):
        return True                                   # ends in a price
    if _CATALOG.search(t) and not re.search(r"\b(?:astm|section|spec\w*|"
                                            r"division|sheet|nfpa|ansi)\b",
                                            t, re.I):
        return True
    return bool(re.match(rf"^\W*\d+\s+(?:{UNITS})\b", t, re.I))


def ends_list(t):
    """A line that starts something else after a list of exclusions."""
    return bool(_PLAIN_END.match(t)) or \
        bool(re.match(r"^[A-Z][A-Z &/]{4,40}:?$", t)) or \
        bool(re.match(r"^[A-Z][\w &/]{2,40}:$", t))


# ---- who sent it ---------------------------------------------------------------

_LEGAL = re.compile(r"(?:\b(?:inc|incorporated|llc|l\.l\.c|corp|corporation|"
                    r"co|company|companies|ltd|limited|lp|llp|pllc|p\.?c|"
                    r"bros|brothers|enterprises|group|partners)|(?:&|\band)"
                    r"\s+sons?)\b\.?(?=\s*(?:$|[,(]|dba\b|of\b|inc\b|llc\b|"
                    r"corp\b))", re.I)
_TRADE = re.compile(
    r"\b(?:contract(?:ors?|ing)|construction|constructors|builders?|"
    r"plumbing|electric(?:al)?|mechanical|roofing|drywall|paint(?:ing|ers)|"
    r"concrete|masonry|excavat(?:ing|ion|ors)|paving|asphalt|steel|iron|"
    r"fabricat(?:ors|ion|ing)|glass|glazing|flooring|floors|tile|carpet|"
    r"interiors|acoustics|acoustical|insulation|hvac|air|heating|cooling|"
    r"refrigeration|fire|sprinklers?|protection|alarm|security|controls|"
    r"systems|solutions|services|supply|industries|utilities|pipe|piping|"
    r"pipeline|landscap(?:e|ing)|irrigation|fence|fencing|doors?|hardware|"
    r"millwork|cabinets?|casework|carpentry|demolition|environmental|"
    r"elevators?|signs?|signage|waterproofing|restoration|welding|"
    r"surveying|associates|technologies|equipment|crane|scaffold\w*)\b",
    re.I)
_GENERIC = set("""commercial residential division scope new work installation
project school building bid proposal quote quotation estimate package the and
of for general base phase system systems service services budget pricing
revised rev revision final signed copy sub subcontract subcontractor
subcontractors trade price fixtures fixture finishes schedule plan plans
section""".split())
_NOT_NAME = re.compile(
    r"^\W*(?:valid|item|sub\s?-?total|total|bid|base|grand|phone|ph|tel|"
    r"telephone|fax|cell|mobile|office|e-?mail|web|contact|client|customer|"
    r"cust|attn|attention|to|bill|ship|sold|project|job|date|dated|quot\w*|"
    r"proposal|estimat\w*|page|sales\w*|rep|prepared|submitted|submittal|"
    r"location|address|re|ref|subject|terms|description|qty|quantity|unit|"
    r"price|pricing|amount|due|expir\w*|invoice|po|p\.o|order|licen[cs]e\w*|"
    r"lic|owner|architect|engineer|gc|general\s+contractor|contractor|"
    r"scope|exclu\w*|inclu\w*|note\w*|clarif\w*|qualif\w*|alternat\w*|"
    r"add|deduct|dear|we|thank|please|payment|accept\w*|signature|by|name|"
    r"title|from|company|section|division|addend\w*|spec\w*|drawing\w*|"
    r"sheet|continued|revision|rev|time|furnish|install|provide|supply|"
    r"labor|material\w*|lump|january|february|march|april|may|june|july|"
    r"august|september|october|november|december|mon|tue|wed|thu|fri|sat|"
    r"sun|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)
_TOWARD = re.compile(
    r"^\W*(?:proposal\s+(?=submitted|prepared|presented))?"
    r"(?:(?:bill|sold|ship|submitted|proposal|quot\w+|presented|"
    r"addressed)\s+(?:to|for)|prepared\s+for|to|attn|attention|client|"
    r"customer|cust|general\s+contractor|contractor|gc|owner|architect|"
    r"engineer|accepted\s+by|project|job|re|regarding|subject|location|"
    r"site)\b(?:\s+(?:name|info\w*|address|"
    r"contact|company|location))?\s*(?P<c>[:#])?\s*(?P<v>.*)$", re.I)
_JOB = re.compile(r"^\W*(?:re|regarding|subject|project|job|location|site)\b",
                  re.I)
_FROM = re.compile(r"^\W*(?:from|submitted\s+by|bidder|sub-?contractor|"
                   r"vendor|proposal\s+from|quot\w+\s+(?:by|from)|company|"
                   r"(?:bidder|vendor|company|sub-?contractor)(?:'s)?\s+name)"
                   r"\s*:\s*(?P<v>.*)$", re.I)
_PROSE = re.compile(r"\b(?:we|our|your|you|please|is|are|will|shall|hereby|"
                    r"per|for|with|this|that|by|all|as|not|any|to|from|"
                    r"include\w*|exclude\w*|furnish|install|provide)\b", re.I)
# lines that hold a company's words and aren't its name
_NEVER_NAME = re.compile(
    r"^an?\s|\b(?:confidential\w*|proprietary|copyright|all\s+rights|"
    r"reserved|property\s+of|division\s+of|subsidiary|member\s+of|"
    r"distributor|authorized|terms\s+(?:and|&)|conditions|start|demo|"
    r"(?:city|county|town|state|village|board)\s+of|department|dept|"
    r"authority|agency|commission|administration|district|corps\s+of|"
    r"air\s+force|army|navy|veterans|public\s+(?:schools|works))\b|"
    r"\u00a9|\bno\s+[a-z]|[a-z]{4,}\.\s+[a-z]{3,}|%|\btax\b", re.I)
_TITLE = re.compile(
    r"\b(?:proposal|quot(?:e|ation)|estimate|bid|upgrades?|renovations?|"
    r"project|additions?|replacements?|remodel\w*|scope|package|phase|"
    r"new|existing|school|hospital|clinic|station|center|building|warranty|"
    r"library|office|facility|tower|apartments?|residence|plaza|complex|"
    r"airport|terminal|courthouse|gym\w*|hall|university|college|academy|"
    r"elementary|campus|headquarters|barracks|hangar|restaurant|hotel|"
    r"garage|warehouse|tenant|build-?out|"
    r"schedule|notes?|work|installation|systems?\s+(?:and|&)|"
    r"improvements?|repairs?)\b", re.I)
_BARE_DATE = re.compile(r"^\W*(?:date\s*:?\s*)?(?:\d{1,2}[-/.]\d{1,2}[-/.]"
                        r"\d{2,4}|(?:[A-Z][a-z]{2,8}day,?\s+)?[A-Z][a-z]{2,8}"
                        r"\.?\s+\d{1,2},?\s+\d{4})\W*$")
# "12 Drop ..." or "Twelve (12) Drop ...": a count of items ("Four Seasons
# Roofing" too, so one whose number is in the file's name, or in the
# largest type at the top, is kept)
_COUNT = re.compile(
    r"(?:\d+|(?:(?:twen|thir|for|fif|six|seven|eigh|nine)ty[\s-]*)?"
    r"(?:one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve|"
    r"(?:thir|four|fif|six|seven|eigh|nine)teen|"
    r"(?:twen|thir|for|fif|six|seven|eigh|nine)ty)\s*(?:\(\d+\)\s*)?"
    r"(?<=[\s)])", re.I)
_ADDRESS = re.compile(r"^\W*(?:p\.?\s?o\.?\s+box\b|\d+\s+\w+.*\b(?:st|street|"
                      r"ave|avenue|rd|road|blvd|dr|drive|ln|lane|hwy|"
                      r"highway|way|ct|court|pkwy|parkway|suite|ste|unit|"
                      r"cir|circle|pl|place|loop|trail)\b)|\b[A-Z]{2}\.?\s+"
                      r"\d{5}(?:-\d{4})?\b", re.I)
_MAIL = {"gmail", "yahoo", "hotmail", "outlook", "aol", "comcast", "icloud",
         "protonmail", "att", "msn", "live", "verizon", "bellsouth", "me"}


def _key(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _tokens(s):
    return {w for w in re.findall(r"[a-z0-9]{3,}", str(s).lower())
            if w not in _GENERIC and not w.isdigit() and
            not _LEGAL.fullmatch(w)}


_SCOPE = re.compile(r"\b(?:alarm|lighting|power|site|low\s+voltage|"
                    r"underground|rough|finish(?:es)?|interior|exterior|"
                    r"lump|sum|base|scope|only|labor|materials?|partitions?|"
                    r"lockers?|accessories)\b", re.I)
# what a quote is for, after the company in a file's name
_SCOPE_END = re.compile(
    r"\s+(?:toilet|partitions?|wood|lockers?|accessories|extinguishers?|"
    r"scope|package|materials?|only|labor|alternates?|and|&|for|lump\s+sum)$",
    re.I)


def file_name_bidder(path):
    """The bidder as the file's name has it: the name without its ending,
    dates and words like "quote"."""
    stem = os.path.splitext(os.path.basename(path))[0]
    s = re.sub(r"[_+]+", " - " if " " in stem else " ", stem)
    s = re.sub(r"(?<=\d)(?=(?:proposal|quote|bid|estimate))", " ", s,
               flags=re.I)
    s = re.sub(r"\b\d{1,4}[-./]\d{1,2}[-./]\d{1,4}\b|\b20\d{6}\b", " ", s)
    s = re.sub(r"(?:#|\bno\.?\s*)\s*\d+|\b[A-Z]{0,3}-?\d{3,}[\w-]*",
               " ", s, flags=re.I)
    s = re.sub(r"\b(?:quote|quotation|proposal|bid|estimate|"
               r"rev(?:ised|ision)?\.?\s?\d*)\b|\(\d+\)|#?\b\d{4,}"
               r"\b", " \0 ", s, flags=re.I)
    # "Final Touch Painting" is a company; "Acme final signed" isn't
    s = re.sub(r"(?<=[A-Za-z0-9)] )\s*\b(?:final|signed|copy|pricing)\b|"
               r"^\W*(?:final|signed|copy|pricing)\s+(?=\0)", " ", s,
               flags=re.I).replace("\0", " ")
    m = re.search(r"\b(?:inc|incorporated|llc|corp|corporation|ltd|llp)\b\.?",
                  s, re.I)
    if m and _tokens(s[:m.start()]):
        s = s[:m.end()]                    # what follows is the scope
    # "Elm Street - Acme Concrete": the piece that is a company
    parts = [x.strip(" .,-#") for x in re.split(r"(?:^|\s)-+(?=\s|$)", s)]
    parts = [x for x in parts if len(re.findall(r"[A-Za-z]", x)) >= 3]
    named = [x for x in parts if
             any(not _TRADE.fullmatch(w) for w in _tokens(x))]
    parts = [x for x in named if _LEGAL.search(x)][:1] or \
        [x for x in named if _TRADE.search(x) and not _TITLE.search(x) and
         not _SCOPE.search(x)][:1] or \
        [x for x in named if not _SCOPE.search(x)] or named or parts
    s = re.sub(r"\s+", " ", " ".join(parts)).strip(" .,-#")
    while len(s.split()) > 2 and _SCOPE_END.search(s):
        s = _SCOPE_END.sub("", s)
    return s if len(re.findall(r"[A-Za-z]", s)) >= 3 else stem


def names_nobody(path):
    """Is the file named only for what it is ("2026-12-16_Quote")?"""
    return not _tokens(re.sub(r"\d+", " ", file_name_bidder(path)))


def _name_text(t):
    """A cell as a company name would be, or "" when it can't be one."""
    t = re.split(r"\s+[|•·]\s+", t.strip())[0].strip(" ,;:-*•|")
    t = re.sub(r"\s*[-–]?\s*\b(?:proposal|quotation|quote|estimate)$", "", t,
               flags=re.I).strip(" ,-")
    if not 3 <= len(t) <= 60 or len(t.split()) > 8 or \
            len(re.findall(r"[A-Za-z]", t)) < 3 or "@" in t or "$" in t or \
            sum(w[0].islower() for w in re.findall(r"[A-Za-z]{4,}", t)) or \
            re.search(r"www\.|https?:|\.com\b|\d{4,}|\d{3}[-.)]\s?\d{3}", t,
                      re.I) or _ADDRESS.search(t) or _PROSE.search(t):
        return ""
    return t


def _is_company(t):
    return bool(_LEGAL.search(t) or _TRADE.search(t))


def _first_word(loc, i, c, n):
    """A letterhead's first word set on a line of its own, often larger
    ("BAYLINE" over "AWNINGS AND SIGNS, INC"), or ""."""
    if c.get("y1") is None or not _LEGAL.search(n):
        return ""
    for j in range(i - 1, max(-1, i - 3), -1):
        if j > 3 or loc[j]["page"] != loc[i]["page"]:
            continue
        for a in loc[j]["cells"]:
            t = _name_text(a["text"])
            if a.get("y1") is None or \
                    not re.fullmatch(r"[A-Z][\w'&-]{3,}", t) \
                    or _is_company(t) or _NOT_NAME.match(t) or \
                    _TITLE.search(t) or _NEVER_NAME.search(t):
                continue
            h, ha = c["y1"] - c["y0"], a["y1"] - a["y0"]
            side = abs(a["x0"] - c["x0"]) <= 2 * ha or \
                abs(a["x0"] + a["x1"] - c["x0"] - c["x1"]) <= 4 * ha
            if side and ha >= 0.88 * h and c["y0"] - a["y1"] <= ha:
                return t
    return ""


def _two_line(loc, i, c, big, says=lambda t: False):
    """The line above when a letterhead is set on two lines of one size
    ("GULF COAST" over "MECHANICAL, INC."), or "". `says`: whether the
    web address or the file's name has a word; then its size and place
    don't matter."""
    if not i or c.get("y1") is None or \
            loc[i - 1]["page"] != loc[i]["page"]:
        return ""
    h = c["y1"] - c["y0"]
    for a in loc[i - 1]["cells"]:
        t = _name_text(a["text"])
        if a.get("y1") is None or not t or _LEGAL.search(t) or \
                _NOT_NAME.match(t) or _TITLE.search(t) or \
                _NEVER_NAME.search(t):
            continue
        if i <= 5 and len(t.split()) <= 2 and len(_key(t)) > 3 and \
                says(t) and \
                c["y0"] - a["y1"] <= 1.5 * h:
            return t
        if not big:
            continue
        side = abs(a["x0"] - c["x0"]) <= h or \
            abs(a["x0"] + a["x1"] - c["x0"] - c["x1"]) <= 2 * h
        if side and abs(a["y1"] - a["y0"] - h) <= 0.12 * h and \
                c["y0"] - a["y1"] <= 0.8 * h and \
                not _TRADE.search(t) and len(t.split()) <= 4:
            return t
    return ""


def bidder(loc, path, customers=()):
    """Who sent the quote: {"name", "row", "how": "letterhead" / "from",
    "sure": True when the web / email address or the file's name agrees,
    "largest type" when it is set as a letterhead, else False, "note": what
    to check, "addressed": [who it was sent to]}. Labels, dates, addresses,
    titles, taglines, footers and the customer's name are skipped. "name"
    is "" when nothing on the page is good enough: the file's name is the
    better guess then. `customers`: names known to be someone else's (the
    contractor or the project on the other quotes of the folder)."""
    domains, site, site_row = set(), None, None
    for at, ln in enumerate(loc):
        for d in re.findall(r"(?:@|www\.|https?://)([a-z0-9-]+)\.[a-z]{2,}",
                            ln["text"].lower()):
            if d not in _MAIL and len(d) >= 4:
                domains.add(d.replace("-", ""))
                if site is None:
                    site, site_row = d, at
    ftok = _tokens(file_name_bidder(path))
    stem = _tokens(os.path.splitext(os.path.basename(path))[0])
    opening = {_key(w) for w in file_name_bidder(path).split()}

    def says(t):
        k = _key(t)
        return len(k) >= 3 and (any(d.startswith(k) for d in domains) or
                                bool(_tokens(t) & stem))
    addressed, found = [], []
    priced = False
    below = []                         # columns under a "Bill To:" label
    page0 = [ln for ln in loc if ln["page"] == loc[0]["page"]] if loc else []
    heights = sorted(c["y1"] - c["y0"] for ln in page0
                     for c in ln["cells"] if c.get("y1"))
    mid = heights[len(heights) // 2] if heights else 0.0
    tall = max([h for ln in page0[:8] for h in
                [c["y1"] - c["y0"] for c in ln["cells"] if c.get("y1")]],
               default=0.0)

    def lead(c):
        """Is this in the page's largest type, clearly over the text's?"""
        h = c["y1"] - c["y0"] if c.get("y1") else 0.0
        return bool(mid) and h >= 1.3 * mid and h >= 0.95 * tall

    for i, ln in enumerate(loc):
        if ln["page"] > loc[0]["page"] + 1 and found:
            break
        skip_next = False
        now = []
        for c in ln["cells"]:
            t = c["text"].strip()
            geo = c.get("y1") is not None
            m = _FROM.match(t)
            if m:
                n = _name_text(m.group("v"))
                if n and (_is_company(n) or _tokens(n) & ftok or any(
                        _key(n) in d or d in _key(n) for d in domains)):
                    found.append((20, -i, n, i, "from"))
                continue               # else it is a person
            m = _TOWARD.match(t)
            if m and (m.group("c") or not m.group("v") or
                      re.match(r"^\W*(?:to|attn|customer|client|prepared|"
                               r"submitted|presented)\b", t, re.I)) and not (
                          _LEGAL.search(t) and not m.group("c")):
                v = m.group("v").strip()
                if v:
                    if _name_text(v):
                        addressed.append(_name_text(v))
                else:
                    skip_next = True
                    now.append({"x0": c.get("x0", 0) - 6, "x1": c.get(
                        "x1", 0) + 60, "y": c.get("y1", 0), "n": 0,
                        "page": ln["page"], "geo": geo, "i": i,
                        "co": bool(_JOB.match(t))})
                if v and re.match(r"^\W*(?:to|attn|customer|client|bill|"
                                  r"sold|submitted|prepared|re|project|"
                                  r"job)\b", t, re.I):
                    now.append({"x0": c.get("x0", 0) - 6, "x1": c.get(
                        "x1", 0) + 60, "y": c.get("y1", 0), "n": 0,
                        "page": ln["page"], "geo": geo, "i": i,
                        "co": bool(_LEGAL.search(v) or _JOB.match(t))})
                continue
            if skip_next:              # the value beside a bare label
                skip_next = False
                if _name_text(t):
                    addressed.append(_name_text(t))
                continue
            under = False
            for b in below:
                if b["co"] and _LEGAL.search(t):
                    continue           # the customer was named already
                if b["page"] != ln["page"]:
                    continue
                if b["geo"] and geo:
                    h = max(c["y1"] - c["y0"], 1)
                    if b["x0"] <= c["x0"] <= b["x1"] and b["n"] < 4 and \
                            c["y0"] - b["y"] <= 1.3 * h:
                        under = True
                        b["y"], b["n"] = c["y1"], b["n"] + 1
                        b["co"] = b["co"] or _is_company(t)
                elif i - b["i"] <= 1:
                    under = True
            if under:
                if _name_text(t):
                    addressed.append(_name_text(t))
                continue
            legal = bool(_LEGAL.search(t))
            if _NOT_NAME.match(t) and not (legal and ":" not in t):
                continue
            n = _name_text(t)
            if not n or _NEVER_NAME.search(t) or \
                    not legal and _COUNT.match(n) and not (
                        _key(n.split()[0]) in opening or
                        i <= 5 and lead(c)) or \
                    (i > 5 or not lead(c)) and (
                        "," in n and not legal or
                        any(x[4] for x in amounts(tidy(ln["text"])))):
                continue                       # an item, or a row of one
            if not legal and _key(n) != _key(t) and re.search(
                    r"\b(?:proposal|quotation|quote|estimate)\W*$", t, re.I):
                continue                       # "Door Hardware Quote"
            big = geo and mid and c["y1"] - c["y0"] >= 1.25 * mid
            up = _first_word(loc, i, c, n) or _two_line(
                loc, i, c, big or i <= 3 and (
                    t.isupper() or len(t.split()) <= 2), says)
            if up:
                n = f"{up} {n}"
            own = _tokens(n) - {w for w in _tokens(n) if _TRADE.fullmatch(w)}
            if _TITLE.search(n) and not legal:
                continue
            k = _key(_LEGAL.sub("", n)) or _key(n)
            known = any(len(k) >= 4 and (k in d or d in k) for d in domains)
            filed = bool(_tokens(n) & ftok and own)
            top = ln["page"] == loc[0]["page"] and i <= 2
            # words of a trade alone are as often a title or an item
            if not legal and not known and not (
                    top or filed and _TRADE.search(n) and not priced):
                continue
            sc = 5 * (legal and bool(own)) + \
                3 * bool(_TRADE.search(n) and own) + 5 * known + 4 * filed
            if ln["page"] == loc[0]["page"] and i < 8:
                sc += 3 + (i == 0) if top else 1
            if big:
                sc += 2
            if i <= 5 and lead(c):
                sc += 4                        # the largest type on the page
            if not known and not filed:
                attn = False
                for x in loc[i + 1:i + 5]:
                    if x["page"] != ln["page"] or _LEGAL.search(x["text"]):
                        break
                    attn = attn or bool(re.match(
                        r"^\W*att(?:n|ention)\b", x["text"], re.I))
                if i and (attn or _BARE_DATE.match(loc[i - 1]["text"])):
                    sc -= 4                # a letter's address block
                if priced:
                    sc -= 5                # among the items and the terms
            if sc >= 5:
                found.append((sc, -i, n, i, "letterhead", known or filed or
                              (i <= 5 and lead(c) and "largest type"),
                              known))
        priced = priced or "$" in ln["text"] or (
            is_header(ln["text"]) and len(ln["cells"]) >= 3)
        below = [b for b in below if ln["page"] == b["page"]] + now
    # "BAYLINE" alone, when the next line completes it
    found = [f for f in found if not any(
        g is not f and g[3] > f[3] and len(_key(g[2])) > len(_key(f[2])) and
        _key(g[2]).startswith(_key(f[2])) for g in found)]
    addressed += customers
    bad = {_key(_LEGAL.sub("", a)) for a in addressed}
    bad = {b for b in bad if len(b) >= 6} | {_key(a) for a in addressed}

    def theirs(f):                     # the customer's or the project's
        k = _key(f[2])
        return k in bad or f[4] != "from" and not f[6] and any(
            len(b) >= 6 and (b in k or k in b) for b in bad)
    best = next((f for f in sorted(found, key=lambda f: (-f[0], -f[1]))
                 if not theirs(f)), None)
    out = {"name": "", "row": None, "how": "file name", "sure": False,
           "note": "", "addressed": addressed[:len(addressed) -
                                              len(customers)]}
    if best is None:
        # the file may be named after the project
        name, theirs_too = file_name_bidder(path), set()
        for a in addressed:
            theirs_too |= {w for w in _tokens(a) if not _TRADE.fullmatch(w)}
        left = [w for w in name.split() if not _tokens(w) & theirs_too]
        if _tokens(name) & theirs_too and _tokens(" ".join(left)):
            out["file_name"] = " ".join(left).strip(" .,-&")
            out["note"] = "Check the bidder's name: no company name was " \
                "found, and the file looks named for the project."
        elif names_nobody(path) or _tokens(name) <= theirs_too:
            out["note"] = "Check the bidder's name: no company name was " \
                "found on the quote or in the file's name."
        if out["note"] and len(domains) == 1:
            out.update(name=site, row=site_row, how="web address",
                       note="Check the bidder's name: only a web or email "
                       "address was found.")
        return out
    known = best[4] == "from" or best[6]
    fname = file_name_bidder(path)
    if _is_company(fname) and len(ftok) >= 2 and not known and \
            not _tokens(best[2]) & stem and not any(
                ftok <= _tokens(a) for a in addressed):
        # the file is named after a different company
        out["note"] = (f"Check the bidder's name: the file is named "
                       f"\"{fname}\" and the quote shows \"{best[2]}\".")
        if best[0] < 10:
            return out
    out.update(name=best[2], row=best[3], how=best[4],
               sure=best[4] == "from" or best[5])
    return out


# ---- is it a quote at all ------------------------------------------------------

QUOTE, DRAWING, SPEC, LETTER, UNREAD = (
    "quote", "drawing", "spec sheet", "surcharge letter",
    "supporting document")
_DRAWING = re.compile(r"\b(?:drawn by|checked by|sheet (?:no|number|title)|"
                      r"scale\s*:|north arrow|issued for|key\s?plan|"
                      r"elevation|floor plan|detail)\b", re.I)
_SPEC = re.compile(r"\b(?:data ?sheet|technical data|product data|"
                   r"specifications?|submittal|astm|ul listed|"
                   r"model (?:no|number)|features|dimensions|"
                   r"material safety|safety data|parts list|step \d|"
                   r"(?:installation|assembly) (?:instructions|manual|guide)|"
                   r"(?:owner'?s|operation\w*) manual|"
                   r"warranty certificate|cut ?sheet)\b", re.I)
_SURCHARGE = re.compile(r"\b(?:surcharge|tariffs?|price increase|"
                        r"increase in pric\w+|pricing (?:update|notice)|"
                        r"price (?:adjustment|escalation|change))\b", re.I)
_QUOTING = re.compile(r"\b(?:proposal|quot(?:e|ation)|bid|estimate|we propose|"
                      r"exclusions?)\b", re.I)


def document_kind(texts, big_page=False, priced=False):
    """(kind, why): what this file is when no total was read. `priced`: it
    has some price on it. A file with a stated total is always a quote."""
    head = " ".join(texts[:25])
    text = " ".join(texts[:400])
    if _SURCHARGE.search(head) and re.search(
            r"\b(?:effective|dear|customers?|notice)\b", text, re.I):
        return LETTER, "it reads like a surcharge or price increase letter"
    hits = {m.lower() for m in _DRAWING.findall(text)}
    if (big_page and (hits or not priced)) or len(hits) >= 3 and not priced:
        return DRAWING, "it looks like a drawing"
    if not priced:
        hits = {m.lower() for m in _SPEC.findall(text)}
        if len(hits) >= 2 and not _QUOTING.search(head):
            return SPEC, "it looks like a product or spec sheet"
        if texts and not _QUOTING.search(text):
            return UNREAD, "it has no prices and doesn't read like a quote"
    elif len({m.lower() for m in _SPEC.findall(text)}) >= 3 and \
            not _QUOTING.search(text):
        return SPEC, "it looks like a product or spec sheet"
    return QUOTE, ""
