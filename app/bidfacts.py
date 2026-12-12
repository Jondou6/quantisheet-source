"""Bid facts (Dec 11, Chief's fix list P0): the twelve things an
estimator needs from a spec book on bid day, each as ONE answer with its
page - read once, here, so Bid Prep, Ask the Project, the Question Sets
and the Bid Prep packet all say the same thing.

    contract_time  ld  bid_bond  bid_date  prebid  insurance  retainage
    builders_risk  allowances  alternates  unit_prices  bid_forms

Each fact:

    {"key", "label",
     "status":  "answered" | "blank_for_bidder" | "needs_check" |
                "not_in_book",
     "answer":  one plain sentence ("180 consecutive calendar days."),
     "value":   the bare value ("180 consecutive calendar days") or "",
     "page":    0-based page of the answer, or None,
     "section": where that page is ("00 52 13 Agreement"),
     "quote":   the words it was read from,
     "confidence": "high" | "low",
     "where":   where to look when it isn't here ("" otherwise),
     "changed": {"by": "Addendum 1", "was": "$1,500 per day"} or None,
     "sources": [{"page", "section", "quote", "value"}]}

No AI and no guessing. A number is given only when the words around it
say what it is; the traps that put a wrong number on the card are named
where they are stepped over (the bid security kept "as liquidated
damages", the wage clause's $10 a day, the days to sign the contract,
"90 percent ... the balance being retainage", the preconstruction
conference). When the words disagree, or only point somewhere else, the
fact says "needs your check" - never a pick.

Only the front end is read for these: everything before the first
Division 02+ technical section, plus any Agreement, Conditions,
Instructions or Advertisement wherever it is bound, without the
contents and drawing-list pages (the days in a concrete section are
curing days).

No Qt: the desktop and the web (Pyodide) share it.

    facts(texts, report=None) -> {"facts": {key: fact}, "order": [...],
                                  "front": [pages], "counts": {...}}
    for_question(question) -> key or None
"""
import re

KEYS = (("contract_time", "Contract time"),
        ("ld", "Liquidated damages"),
        ("bid_date", "Bids due"),
        ("prebid", "Pre-bid meeting"),
        ("bid_bond", "Bid security"),
        ("retainage", "Retainage"),
        ("insurance", "Insurance"),
        ("builders_risk", "Builder's risk"),
        ("allowances", "Allowances"),
        ("alternates", "Alternates"),
        ("unit_prices", "Unit prices"),
        ("bid_forms", "Bid forms"))
LABEL = dict(KEYS)
ANSWERED, BLANK, CHECK, MISSING = ("answered", "blank_for_bidder",
                                   "needs_check", "not_in_book")
BADGE = {ANSWERED: "Answered", BLANK: "You fill in",
         CHECK: "Needs your check", MISSING: "Not in this book"}
# where each is, when it isn't in the book
WHERE = {
    "contract_time": "Usually in the Agreement or on the bid form.",
    "ld": "Usually in the Agreement or the Supplementary Conditions. With "
          "AIA forms it is in the A101 or the owner's package.",
    "bid_date": "Look in the Invitation to Bid or the Advertisement for "
                "Bids.",
    "prebid": "Look in the Invitation to Bid or the Instructions to "
              "Bidders.",
    "bid_bond": "Look in the Instructions to Bidders or the Invitation to "
                "Bid.",
    "retainage": "Usually in the Agreement or the General Conditions "
                 "(payments).",
    "insurance": "Usually in the Supplementary Conditions. With AIA forms "
                 "it is in the A101 / A201 or the owner's package.",
    "builders_risk": "Usually in the insurance article of the General or "
                     "Supplementary Conditions.",
    "allowances": "Not every job has them: check the bid form and "
                  "Division 01.",
    "alternates": "Not every job has them: check the bid form and "
                  "Division 01.",
    "unit_prices": "Not every job has them: check the bid form.",
    "bid_forms": "The bid form is sometimes its own file from the owner.",
}

# ---- numbers, dates, blanks ----------------------------------------------------
_ONES = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
         "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
         "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}
_NW = "(?:" + "|".join(list(_ONES) + list(_TENS) + ["hundred", "thousand"]) \
    + ")"
_WORDS = rf"{_NW}(?:[\s-]+(?:and\s+)?{_NW})*"
# "one hundred eighty (180)" / "180" / "one hundred eighty" / "[180]"
_NUM = (rf"(?:{_WORDS}\s*\(\s*(?P<d1>\d[\d,]*)\s*\)|(?<![\d.,$/-])\[?"
        rf"(?P<d2>\d[\d,]*)\]?(?![\d,]*[.]\d|\s*%|/)|(?P<w>{_WORDS}))")
_DAY_KIND = (r"(?:consecutive\s+)?(?:calendar\s+|working\s+|business\s+|"
             r"work\s+)?days?")
# a blank the bidder fills: an underscore run, "(Bidder to insert)",
# "[Bidder inserts number]", "[number]" (an unedited template)
_BLANK = (r"(?:_{3,}(?:\s*\([^)]{0,40}\))?|\[\s*(?:bidder\s+(?:to\s+)?"
          r"inserts?[^\]]{0,30}|number(?:\s+of\s+days)?|insert[^\]]{0,30}|"
          r"\s*)\]|\(\s*bidder\s+to\s+insert[^)]{0,30}\))")
_MONTH = (r"(?:Jan(?:uary|\.)?|Feb(?:ruary|\.)?|Mar(?:ch|\.)?|Apr(?:il|\.)?|"
          r"May|June?|July?|Aug(?:ust|\.)?|Sep(?:t(?:ember)?|\.)?\.?|"
          r"Oct(?:ober|\.)?|Nov(?:ember|\.)?|Dec(?:ember|\.)?)")
_DATE = re.compile(
    rf"(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s+)?(?:(?:the\s+)?"
    rf"(?P<day1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:day\s+)?of\s+(?P<mon1>"
    rf"{_MONTH}),?\s+(?P<yr1>(?:19|20)\d\d)|(?P<mon2>{_MONTH})\s+(?P<day2>"
    rf"\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<yr2>(?:19|20)\d\d)|(?P<m3>\d{{1,2}})"
    rf"/(?P<d3>\d{{1,2}})/(?P<y3>(?:19|20)\d\d))", re.I)
_TIME = re.compile(r"(?<![\d:])(?P<h>\d{1,2})(?::(?P<m>\d\d))?\s*(?P<ap>"
                   r"[ap])\.?\s?m\b\.?|(?<![\d:])(?P<h2>12)(?::00)?\s*"
                   r"(?P<noon>noon)", re.I)
_PCT = re.compile(
    rf"(?:{_WORDS}\s+(?:percent|per\s?cent(?:um)?)\s*\(\s*(?P<p1>\d{{1,3}}"
    rf"(?:\.\d+)?)\s*%?\s*\)|{_WORDS}\s*\(\s*(?P<p2>\d{{1,3}}(?:\.\d+)?)\s*%?"
    rf"\s*\)\s*(?:percent|per\s?cent(?:um)?)|(?<![\d.,])(?P<p3>\d{{1,3}}"
    rf"(?:\.\d+)?)\s*(?:%|percent|per\s?cent(?:um)?)|(?P<pw>{_WORDS})\s+"
    rf"(?:percent|per\s?cent(?:um)?))", re.I)
_MONEY = r"\$\s?\d[\d,]*(?:\.\d{1,2})?"
_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")


def words_to_number(t):
    """'one hundred eighty' -> 180; None when it isn't a number."""
    total, cur, seen = 0, 0, False
    for w in re.findall(r"[a-z]+", str(t).lower()):
        if w == "and":
            continue
        if w in _ONES:
            cur += _ONES[w]
        elif w in _TENS:
            cur += _TENS[w]
        elif w == "hundred":
            cur = max(cur, 1) * 100
        elif w == "thousand":
            total += max(cur, 1) * 1000
            cur = 0
        else:
            return None
        seen = True
    return total + cur if seen else None


def _num(m):
    """The number a _NUM match holds."""
    g = m.groupdict()
    d = g.get("d1") or g.get("d2")
    if d:
        return int(d.replace(",", ""))
    return words_to_number(g.get("w") or "")


def _pct(m):
    g = m.groupdict()
    for k in ("p1", "p2", "p3"):
        if g.get(k):
            return float(g[k])
    n = words_to_number(g.get("pw") or "")
    return float(n) if n is not None else None


def _g(x):
    return f"{x:g}"


def _date_text(m):
    g = m.groupdict()
    if g.get("mon1"):
        mon, day, yr = g["mon1"], g["day1"], g["yr1"]
    elif g.get("mon2"):
        mon, day, yr = g["mon2"], g["day2"], g["yr2"]
    else:
        k = int(g["m3"])
        if not 1 <= k <= 12:
            return m.group(0)
        mon, day, yr = _MONTHS[k - 1], g["d3"], g["y3"]
    full = next((x for x in _MONTHS if x.lower().startswith(
        mon.lower().rstrip(".")[:3])), mon)
    return f"{full} {int(day)}, {yr}"


def _time_text(m):
    if m.group("noon"):
        return "12:00 noon"
    return f"{int(m.group('h'))}:{m.group('m') or '00'} " \
           f"{m.group('ap').upper()}M"


def _flat(t):
    return " ".join(str(t or "").split())


def _tidy(q):
    """A quote for people: the form's underscore runs cut to a short
    blank (never a line of 40 underscores), spaces single."""
    q = re.sub(r"_{4,}", "____", q)
    q = re.sub(r"(?:\.\s?){5,}", "... ", q)
    return " ".join(q.split())


_SENT_END = re.compile(
    r"(?<=[a-z\)\d\"'”])[.;](?=\s+[A-Z(\[\"“]|\s*$)|"
    r"(?<=[.;:\)_\d])(?=\s+\d{1,2}\.\d{1,2}\s+[A-Z])|"
    r"(?=\s+END\s+OF\s+(?:SECTION|DOCUMENT)\b)")


# where a quote may start: after a sentence, after a list marker ("A. ",
# "8.01 ", "1. "), or where a heading in capitals gives way to prose
_SENT_START = re.compile(
    r"(?P<dot>(?<=[a-z\)\d\"'”])[.;]\s+(?=[A-Z(\[\"“]))|"
    r"(?<=\s)(?:[A-Z]|\d{1,2})\.\s+(?=[A-Z\"“(])|"
    r"(?<=\s)\d{1,2}\.\d{1,2}\.?\s+(?=[A-Z])|"
    r"(?<=[A-Z]{3})\s+(?=[A-Z][a-z])|(?<=[A-Z]{3}:)\s+(?=[A-Z][a-z])")


def _sentence(t, a, b, most=320):
    """The sentence around t[a:b] (list markers "1." don't end one),
    clipped to `most` characters around the match."""
    lo = max(0, a - most)
    s, cut = lo, lo > 0                   # cut: it starts mid-sentence
    for m in _SENT_START.finditer(t, lo, a):
        if m.group("dot") and re.search(
                r"(?:^|\s)(?:\d{1,2}|[A-Za-z]|No|Art|Sec|St|Inc|Co|Mr|a\.m|"
                r"p\.m)$", t[lo:m.start()]):
            continue                      # "No. 3", "Art. 5": not an end
        s, cut = m.end(), False
    e = min(len(t), b + most)
    m = _SENT_END.search(t, b, e)          # (sees the letters before b)
    if m:
        e = m.end()
    if e - s > most:
        s2 = max(s, a - most // 2)
        if s2 > s:
            sp = t.find(" ", s2)
            s, cut = (sp + 1 if 0 <= sp < a else s2), True
        if e - s > most:
            e = s + most
            sp = t.rfind(" ", b, e)
            e = sp if sp > b else max(e, b)
    q = t[s:e].strip()
    return _tidy(("..." if cut and s > 0 else "") + q)


# ---- the front end ---------------------------------------------------------
_FRONT_DOC = re.compile(
    r"\bagreement\b|\bconditions\b|instructions?\s+to\s+bidders|"
    r"information\s+for\s+bidders|advertisement|invitation|notice\s+to\s+"
    r"(?:bidders|contractors)|\bbid\s+form\b|\bproposal\s+form\b|form\s+of\s+"
    r"(?:bid|proposal)|\bbid\s+(?:bond|security)\b|summary\s+of\s+work|"
    r"\ballowances?\b|\balternates?\b|unit\s+prices?|payment\s+procedures",
    re.I)
_CONTENTS = re.compile(r"\btable\s+of\s+contents\b|\bindex\s+of\s+(?:drawings"
                       r"|sheets|specifications)\b|\blist\s+of\s+drawings\b|"
                       r"\bdrawing\s+(?:index|list)\b|\bsheet\s+index\b",
                       re.I)


def _division(number):
    d = re.sub(r"\D", "", str(number or ""))
    if len(d) < 5:
        return None
    return int(d[:2])


def front_pages(texts, report):
    """The pages bid facts are read from (0-based, in order): before the
    first Division 02+ technical section, plus the Agreement, Conditions,
    Instructions, Advertisement and Division 01 bid sections wherever
    they are bound; without the contents and drawing-list pages. A file
    with no technical sections (a front end on its own) is all front."""
    n = len(texts)
    toc = set((report.get("toc") or {}).get("pages") or [])
    for p, t in enumerate(texts):
        head = _flat(t)[:260]
        if _CONTENTS.search(head) and len(re.findall(
                r"\b\d{2}\s?\d{2}\s?\d{2}\b|\b\d{5}\b|\.{4,}|\b[A-Z]-?\d{1,3}"
                r"(?:\.\d+)?\b", _flat(t))) >= 8:
            toc.add(p)
    parts = report.get("parts") or []
    tech = [pt["start"] for pt in parts if pt.get("how") == "section" and
            (_division(pt.get("number")) or 0) >= 2 and
            pt["start"] not in toc]
    first = min(tech) if tech else n
    front = set(range(first))
    for pt in parts:
        if _FRONT_DOC.search(pt.get("title") or "") and (
                pt.get("how") == "document" or
                (_division(pt.get("number")) or 9) <= 1):
            front.update(range(pt["start"], min(pt["end"], n - 1) + 1))
    for r in report.get("scans") or []:
        # a scanned run the contents names as a technical section (the
        # geotechnical report) is not front end, wherever it is bound
        if (_division(r.get("number")) or 0) >= 2:
            front.difference_update(range(r["start"], r["end"] + 1))
    return sorted(p for p in front if p not in toc and 0 <= p < n)


# ---- the engine ----------------------------------------------------------------
class _Book:
    def __init__(self, texts, report):
        self.n = len(texts)
        self.flat = [_flat(t) for t in texts]
        self.texts = [str(t or "") for t in texts]
        self.report = report
        self.where = report.get("where") or [""] * self.n
        self.front = front_pages(texts, report)
        self.no_text = set(report.get("no_text") or [])
        self.items = {i["key"]: i for i in report.get("items") or []}
        self.parts = report.get("parts") or []
        self.add_of = {}
        for a in report.get("addenda") or []:
            for p in range(a["start"], a["end"] + 1):
                self.add_of[p] = a["label"]

    def sec(self, p):
        return self.where[p] if p is not None and p < len(self.where) else ""

    def has_doc(self, name):
        rx = re.compile(r"\b" + r"\s+".join(map(re.escape, name.split())) +
                        r"\b", re.I)
        return next((pt for pt in sorted(self.parts,
                                         key=lambda x: x["start"])
                     if rx.search(pt.get("title") or "") and not re.search(
                         r"\bform\b|supplement", pt.get("title") or "",
                         re.I)), None)


def _fact(key, status, answer, value="", src=None, sources=(), where="",
          confidence=None, changed=None):
    src = src or (sources[0] if sources else None)
    return {"key": key, "label": LABEL[key], "status": status,
            "answer": answer, "value": value,
            "page": src["page"] if src else None,
            "section": src.get("section", "") if src else "",
            "quote": src.get("quote", "") if src else "",
            "confidence": confidence or ("high" if status in (
                ANSWERED, BLANK) else "low"),
            "where": where if status in (MISSING, CHECK) else "",
            "changed": changed, "sources": list(sources)}


def _src(book, p, t, a, b, value=""):
    return {"page": p, "section": book.sec(p),
            "quote": _sentence(t, a, b), "value": value}


def _missing(book, key, mentions=None, answer=None):
    """Not in the book - or, when the book only talks about it or points
    at a document that isn't here, "needs your check" with those pages."""
    it = book.items.get({"ld": "ld", "insurance": "insurance",
                         "builders_risk": "builders_risk"}.get(key, ""))
    srcs = list(mentions or [])
    if it and not srcs:
        srcs = [{"page": m["page"], "section": m.get("where") or
                 book.sec(m["page"]), "quote": _tidy(m["quote"]),
                 "value": ""} for m in it.get("mentions", [])[:4]]
    where = WHERE[key]
    scan = _front_scans(book)
    pointer = ""
    for s in srcs:
        g = _POINTS_TO.search(s["quote"])
        if g:
            name = " ".join(g.group(1).split()).title().replace(
                " To ", " to ")
            there = book.has_doc(name)
            pointer = (f"Page {s['page'] + 1} says it is in the {name}"
                       + (f", {_pages(there['start'], there['end'])} of "
                          "this file." if there else
                          ", which is not in this book."))
            break
    if scan:
        r = _runs_text(scan)
        where = (r[0].upper() + r[1:] + (" is" if len(scan) == 1 else " are")
                 + " scanned and weren't read: it may be there. " + where)
    if srcs:
        pgs = sorted({s["page"] + 1 for s in srcs})
        said = ("Mentioned on page" + ("s " if len(pgs) > 1 else " ") +
                ", ".join(map(str, pgs[:6])) + ", but " +
                _NOT_STATED[key] + " in this book.")
        return _fact(key, CHECK, answer or said, "", srcs[0], srcs,
                     (pointer + " " if pointer else "") + where)
    return _fact(key, MISSING, answer or "Not in this book.", "", None, (),
                 where)


_NOT_STATED = {
    "contract_time": "no number of days is stated",
    "ld": "no amount per day is stated",
    "bid_date": "no date is stated",
    "prebid": "no date is stated",
    "bid_bond": "no amount is stated",
    "retainage": "no percentage is stated",
    "insurance": "no limits are stated",
    "builders_risk": "who carries it is not stated",
    "allowances": "none is listed",
    "alternates": "none is listed",
    "unit_prices": "no schedule is listed",
    "bid_forms": "no form is bound in",
}
_POINTS_TO = re.compile(
    r"\b(?:as\s+)?(?:stated|set\s+forth|specified|provided|indicated|"
    r"described|required|stipulated|defined|established)\s+(?:in|by|"
    r"under)\s+(?:the\s+)?((?:Supplementary|Supplemental|General|Special)"
    r"\s+Conditions|Agreement|Instructions\s+to\s+Bidders|Contract(?!\s+"
    r"Documents)|Bid\s+Form|Invitation\s+to\s+Bid)\b", re.I)


def _pages(a, b):
    return f"page {a + 1}" if a == b else f"pages {a + 1}-{b + 1}"


def _runs(pages):
    out = []
    for p in sorted(set(pages)):
        if out and p == out[-1][1] + 1:
            out[-1] = (out[-1][0], p)
        else:
            out.append((p, p))
    return out


def _runs_text(pages, most=4):
    r = _runs(pages)
    return ", ".join(_pages(a, b) for a, b in r[:most]) + (
        "..." if len(r) > most else "")


def _front_scans(book):
    """Scanned pages that sit in the front end (a scanned geotechnical
    report at the back hides no bid fact)."""
    if not book.no_text:
        return []
    front = set(book.front)
    return sorted(p for p in book.no_text if p in front)


# ---- contract time ---------------------------------------------------------
_T_ANCHOR = re.compile(
    r"substantial(?:ly)?\s+complet\w+|final\s+completion|fully\s+complet\w+|"
    r"complet\w+\s+(?:of\s+)?(?:the\s+|all\s+)?(?:work|project)|complete\s+"
    r"(?:the\s+|all\s+)?(?:work|project|same|construction)|contract\s+times?"
    r"\b|time\s+(?:of|for)\s+completion|completion\s+time|ready\s+for\s+final"
    r"\s+payment|be\s+completed|to\s+complete|completed\s+(?:within|in)\b|"
    r"period\s+of\s+performance", re.I)
# days that are not the time to build it
_T_AVOID = re.compile(
    r"notice\s+of\s+(?:intent\s+to\s+)?award|execut\w+|\bsign\w*|"
    r"withdraw\w*|\bhold\b|\bheld\b|irrevocable|remain\s+(?:open|valid|"
    r"subject)|acceptance\s+of\s+(?:the\s+|this\s+)?bid|opening\s+of\s+bids|"
    r"bid\s+opening|receipt\s+of\s+bids|warrant\w*|guarant\w+|correct\w*|"
    r"\bpayment\s+(?:will|shall)|\bpaid\b|invoice|submit\w*|furnish\w*\s+"
    r"(?:the\s+)?bonds?|deliver\w*|notif\w+|written\s+notice|claim|"
    r"terminat\w*|suspen\w+|cur(?:e|ing)\b|punch\s?list|extension|"
    r"retain\w*|bid\s+(?:security|bond|guarant\w+)|commence\w*\s+(?:work\s+)?"
    r"within|start\w*\s+(?:work\s+)?within|begin\w*\s+(?:work\s+)?within|"
    r"prior\s+to|in\s+advance|before\s+the", re.I)
_T_VALUE = re.compile(rf"{_NUM}\s*\)?\s*(?P<kind>{_DAY_KIND})\b", re.I)
_T_BLANK = re.compile(rf"(?P<blank>{_BLANK})\s*(?P<kind>{_DAY_KIND})\b|"
                      rf"(?P<kind2>(?:calendar|working)\s+days)[^.;_\[]"
                      rf"{{0,50}}?(?P<blank2>{_BLANK})", re.I)
_T_SUB = re.compile(r"substantial(?:ly)?\s+complet\w+", re.I)
_T_FINAL = re.compile(r"final\s+completion|ready\s+for\s+final\s+payment|"
                      r"final\s+payment|completed\s+and\s+ready", re.I)
_T_FROM = re.compile(r"(?:after|from|following|of)\s+(?:the\s+)?(?:date\s+"
                     r"(?:of|stated\s+in|established\s+in)\s+(?:the\s+)?)?"
                     r"(?:written\s+)?(notice\s+to\s+proceed|date\s+of\s+"
                     r"commencement|commencement\s+of\s+(?:the\s+)?contract\s+"
                     r"times?|effective\s+date\s+of\s+the\s+(?:agreement|"
                     r"contract)|date\s+when\s+the\s+contract\s+times?\s+"
                     r"commence)", re.I)
_T_AFTER_SC = re.compile(r"(?:after|from|following|of)\s+(?:the\s+)?(?:date\s+"
                         r"of\s+)?substantial\s+completion", re.I)


def _clause(t, a, b, back=200, fwd=140):
    """t[a:b]'s own clause: back to the last sentence end, forward to the
    next (list markers and "No." aren't ends)."""
    lo = max(0, a - back)
    cut = lo
    for m in re.finditer(r"[.;]\s+(?=[A-Z(\[])", t[lo:a]):
        before = t[lo:lo + m.start()]
        if not re.search(r"(?:^|[\s(])(?:\d{1,2}|[A-Za-z]|No|Art)$", before):
            cut = lo + m.end()
    hi = min(len(t), b + fwd)
    m = re.search(r"[.;](?=\s+[A-Z(\[]|\s*$)", t[b:hi])
    return cut, (b + m.end() if m else hi)


_T_FORM = re.compile(r"\bbid\s+form\b|form\s+of\s+(?:bid|proposal)|"
                     r"\bproposal\b|\bagreement\b|\bbid\s+schedule\b", re.I)
_T_FORM_NOT = re.compile(r"general\s+conditions|supplement\w+\s+"
                         r"(?:general\s+)?conditions|instructions|"
                         r"information\s+for\s+bidders|special\s+"
                         r"(?:conditions|provisions)", re.I)
_T_CLAUSE = re.compile(
    r"substantial(?:ly)?\s+complet|contract\s+times?\b|time\s+(?:of|for)"
    r"\s+completion|(?:fully|entirely)\s+complete|complet\w+\s+(?:of\s+)?"
    r"(?:the\s+)?(?:entire\s+|whole\s+)?(?:work|project)\b|ready\s+for"
    r"\s+final\s+payment", re.I)


def _t_strong(book, p, clause, n):
    """Is this where a book states its contract time: the bid form or the
    Agreement, or a clause worded as the contract time, and a length a
    job can have (under 30 days is a notice period, not a contract)."""
    if n < 30:
        return False
    head = book.sec(p) + " " + book.flat[p][:200]
    if _T_FORM.search(head) and not _T_FORM_NOT.search(head):
        return True
    return bool(_T_CLAUSE.search(clause))


def contract_time(book):
    key = "contract_time"
    got, blanks = [], []          # (what, n, kind, src)
    for p in book.front:
        t = book.flat[p]
        if not _T_ANCHOR.search(t):
            continue
        for m in _T_VALUE.finditer(t):
            n = _num(m)
            if n is None or not 5 <= n <= 2500:
                continue
            a, b = _clause(t, m.start(), m.end())
            cl = t[a:b]
            if not _T_ANCHOR.search(cl):
                continue
            pre = t[a:m.start()]
            if _T_AVOID.search(pre[-110:]) and not _T_ANCHOR.search(
                    pre[-60:]):
                continue          # "within 10 days after Notice of Award"
            if _T_AVOID.search(t[m.end():m.end() + 45]) and not \
                    _T_ANCHOR.search(pre[-90:]):
                continue          # "60 days after the opening of bids"
            what = "substantial"
            subs = [x.end() for x in _T_SUB.finditer(pre)]
            fins = [x.end() for x in _T_FINAL.finditer(pre)]
            after = t[m.end():m.end() + 90]
            rel = _T_AFTER_SC.match(after.lstrip(" ,"))
            if rel:
                what = "after_sc"         # "30 days after Substantial
            elif fins and (not subs or max(fins) > max(subs)):   # Completion"
                what = "final"
            elif not subs and _T_FINAL.search(after[:60]) and not \
                    _T_SUB.search(after[:60]):
                what = "final"
            kind = " ".join(m.group("kind").lower().split())
            frm = _T_FROM.search(t, m.end(), min(len(t), m.end() + 160)) or \
                _T_FROM.search(pre[-160:])
            ntp = bool(frm and re.search(r"proceed", frm.group(1), re.I)) \
                or bool(re.match(r"\s*thereafter", t[m.end():]) and
                        re.search(r"notice\s+to\s+proceed", pre[-260:],
                                  re.I))
            got.append({"what": what, "n": n, "kind": kind, "from": ntp,
                        "strong": _t_strong(book, p, cl, n),
                        "src": _src(book, p, t, m.start(), m.end(),
                                    f"{n} {kind}")})
        for m in _T_BLANK.finditer(t):
            a, b = _clause(t, m.start(), m.end())
            if not _T_ANCHOR.search(t[a:b]) or _T_AVOID.search(
                    t[a:m.start()][-80:]):
                continue
            kind = " ".join((m.group("kind") or m.group("kind2")
                             ).lower().split())
            blanks.append({"kind": kind,
                           "strong": _t_strong(book, p, t[a:b], 999),
                           "src": _src(book, p, t, m.start(), m.end(), "")})
    # The bid form and the Agreement state the contract time. A day count
    # elsewhere that merely sits near the word "complete" ("5 days before
    # requesting inspection", "15 days after the scheduled date") is not
    # it: when a strong place speaks, only strong places are heard.
    if any(g["strong"] for g in got):
        got = [g for g in got if g["strong"]]
    elif any(b["strong"] for b in blanks):
        got = []
    elif got and all(g["n"] < 30 for g in got) and blanks:
        got = []
    if not got and blanks:
        blanks.sort(key=lambda b: not b["strong"])
        b = blanks[0]
        t = book.flat[b["src"]["page"]]
        ntp = " They run from the Notice to Proceed." if re.search(
            r"notice\s+to\s+proceed", b["src"]["quote"] + " " + t, re.I) \
            else ""
        form = "on the bid form" if re.search(
            r"\bbid|proposal|undersigned", b["src"]["section"] + " " +
            t[:200] + " " + b["src"]["quote"], re.I) else "in the blank"
        return _fact(key, BLANK, f"You fill in the {b['kind']} {form}."
                     + ntp, "", b["src"], [x["src"] for x in blanks[:4]])
    if not got:
        return _missing(book, key, _mentions(book, re.compile(
            r"contract\s+times?\b|time\s+(?:of|for)\s+completion|substantial"
            r"\s+completion\s+(?:date|within)", re.I)))
    by = {}
    for g in got:
        by.setdefault(g["what"], []).append(g)
    conflict = any(len({x["n"] for x in v}) > 1 for k, v in by.items()
                   if k != "after_sc")
    srcs = []
    for g in got:
        if g["src"] not in srcs:
            srcs.append(g["src"])
    if conflict:
        said = "; ".join(
            f"{x['n']} {x['kind']} (page {x['src']['page'] + 1})"
            for k in ("substantial", "final") for x in _first_each(
                by.get(k, [])))
        return _fact(key, CHECK, "The book gives more than one time: " +
                     said + ".", "", srcs[0], srcs[:6],
                     "Check which governs (the Agreement usually does).")
    sub = by.get("substantial", [None])[0]
    fin = by.get("final", [None])[0]
    rel = by.get("after_sc", [None])[0]
    frm = " from Notice to Proceed" if any(g["from"] for g in got) else ""
    if sub and (fin or rel):
        f = (f"{fin['n']} {fin['kind']} to final completion" if fin else
             f"final completion {rel['n']} {rel['kind']} after that")
        ans = (f"{sub['n']} {sub['kind']} to Substantial Completion, {f}"
               f"{frm}.")
        val = f"{sub['n']} {sub['kind']}"
    else:
        one = sub or fin or rel
        ans = f"{one['n']} {one['kind']}{frm}."
        if one is fin:
            ans = f"{one['n']} {one['kind']} to final completion{frm}."
        val = f"{one['n']} {one['kind']}"
    return _fact(key, ANSWERED, ans, val, (sub or fin or rel)["src"],
                 srcs[:6])


def _first_each(rows):
    seen, out = set(), []
    for r in rows:
        if r["n"] not in seen:
            seen.add(r["n"])
            out.append(r)
    return out


def _mentions(book, rx, most=4):
    out = []
    for p in book.front:
        m = rx.search(book.flat[p])
        if m:
            out.append(_src(book, p, book.flat[p], m.start(), m.end()))
            if len(out) >= most:
                break
    return out


# ---- liquidated damages -------------------------------------------------------
_LD = re.compile(r"liquidated\s+damages?", re.I)
_LD_AMT = re.compile(
    r"(?P<amt>" + _MONEY + r")\s*\)?\s*(?:dollars\s*)?(?:\([^)]{0,40}\)\s*)?"
    r"(?:per|for\s+each(?:\s+and\s+every)?|each|a|every)\s+(?P<per>(?:"
    r"(?:calendar|working|consecutive|business)\s+)*day)", re.I)
_LD_BLANK = re.compile(r"\$\s*_{3,}\s*(?:\([^)]{0,40}\)\s*)?(?:per|for\s+"
                       r"each|each)\s+(?:(?:calendar|working|consecutive)\s+)*"
                       r"day", re.I)
# the wage clauses' penalty per worker, and money that only is "as
# liquidated damages": the bid security kept when the bidder walks away
_LD_WAGE = re.compile(r"laborers?|mechanics?|overtime|Contract\s+Work\s+"
                      r"Hours|Davis[\s-]*Bacon|watchm[ae]n|apprentice|"
                      r"each\s+(?:individual|employee|worker)", re.I)
_LD_FORFEIT = re.compile(r"bid\s+(?:security|bond|guarant\w+|deposit)|"
                         r"forfeit\w*|certified\s+check|fail\w*\s+to\s+"
                         r"(?:execute|sign|enter)", re.I)
_LD_BONUS = re.compile(r"\bbonus\b|\bincentive\b|early\s+completion", re.I)
_LD_WHAT = re.compile(r"substantial(?:ly)?\s+complet\w+|final\s+completion|"
                      r"ready\s+for\s+final\s+payment|final\s+payment", re.I)


def _money(t):
    x = re.sub(r"[^\d.]", "", t).rstrip(".")
    try:
        v = float(x)
    except ValueError:
        return t.strip()
    from .dmoney import c2
    return f"${int(v):,}" if v == int(v) else f"${c2(v):,.2f}"


def liquidated_damages(book):
    key = "ld"
    got, blanks, ment = [], [], []
    pages = list(book.front) + [p for p in range(book.n)
                                if p in book.add_of and p not in book.front]
    for p in pages:
        t = re.sub(r"(?<=[\s:(])(\d{1,2}|[A-Za-z])\.(?=\s)", r"\1)",
                   book.flat[p])          # "1. Substantial Completion: ..."
        if not _LD.search(t):
            continue
        for lm in _LD.finditer(t):
            if len(ment) < 4 and not any(s["page"] == p for s in ment):
                ment.append(_src(book, p, book.flat[p], lm.start(),
                                 lm.end()))
        for m in _LD_AMT.finditer(t):
            near = [lm for lm in _LD.finditer(t)
                    if -260 <= lm.start() - m.start() <= 0 or
                    0 <= m.start() - lm.end() <= 900]
            if not near:
                continue
            ctx = t[max(0, m.start() - 220):m.end() + 140]
            if _LD_WAGE.search(ctx):
                continue          # $10 a day for each laborer: the wage act
            back = t[max(0, m.start() - 200):m.start()]
            if _LD_BONUS.search(back) or (_LD_FORFEIT.search(back) and
                                          not _LD_WHAT.search(back)):
                continue
            what = None
            stop = max(back.rfind(". "), back.rfind("; "))
            for w in _LD_WHAT.finditer(back, stop + 1 if stop >= 0 else 0):
                what = w.group(0)
            if what is None:
                w = _LD_WHAT.search(t, m.end(), m.end() + 110)
                what = w.group(0) if w and not re.search(
                    r"[.;]", t[m.end():w.start()]) else None
            lab = ""
            if what:
                lab = "final completion" if re.search("final", what, re.I) \
                    else "Substantial Completion"
            amt = _money(m.group("amt"))
            got.append({"amt": amt, "what": lab, "add": book.add_of.get(p),
                        "src": _src(book, p, book.flat[p], m.start(),
                                    m.end(), f"{amt} per day")})
        for m in _LD_BLANK.finditer(t):
            if any(abs(lm.start() - m.start()) < 600 for lm in
                   _LD.finditer(t)):
                blanks.append(_src(book, p, book.flat[p], m.start(),
                                   m.end()))
    if not got:
        if blanks:
            return _fact(key, CHECK, "The amount per day is left blank in "
                         "this book.", "", blanks[0], blanks[:4], WHERE[key])
        return _missing(book, key, ment)
    base = [g for g in got if not g["add"]]
    adds = [g for g in got if g["add"]]
    use = adds or base
    srcs = []
    for g in use + base:
        if g["src"] not in srcs:
            srcs.append(g["src"])
    amounts = []
    for g in use:
        k = (g["amt"], g["what"])
        if k not in amounts:
            amounts.append(k)
    changed = None
    if adds and base and {g["amt"] for g in adds} != {g["amt"]
                                                       for g in base}:
        changed = {"by": adds[0]["add"],
                   "was": "; ".join(dict.fromkeys(
                       f"{g['amt']} per day" for g in base))}
    labelled = [a for a in amounts if a[1]]
    plain = [a for a in amounts if not a[1]]
    distinct = {a[0] for a in amounts}
    if len(distinct) == 1:
        amt = amounts[0][0]
        ans = f"{amt} per day."
        val = f"{amt} per day"
    elif labelled and len({a[1] for a in labelled}) == len(labelled) and \
            all(a[0] in {x[0] for x in labelled} for a in plain):
        ans = "; ".join(f"{a} per day until {w}" for a, w in labelled) + "."
        val = f"{labelled[0][0]} per day"
    else:
        said = "; ".join(f"{g['amt']} per day (page {g['src']['page'] + 1})"
                         for g in _first_amt(use))
        return _fact(key, CHECK, "The book gives more than one amount: " +
                     said + ".", "", srcs[0], srcs[:6],
                     "Check which applies to this contract.")
    return _fact(key, ANSWERED, ans, val, use[0]["src"], srcs[:6],
                 changed=changed)


def _first_amt(rows):
    seen, out = set(), []
    for r in rows:
        if r["amt"] not in seen:
            seen.add(r["amt"])
            out.append(r)
    return out


# ---- bid security ---------------------------------------------------------
_BB = re.compile(r"bid\s+(?:bond|security|guarant[ye]\w*|deposit|surety)|"
                 r"proposal\s+(?:guarant[ye]\w*|bond)", re.I)
_BB_NOT = re.compile(r"performance|payment\s+bond|labor\s+and\s+material|"
                     r"retain\w*|completed|progress\s+payment|contract\s+"
                     r"(?:price|sum|amount)\s+(?:as|for)", re.I)
_BB_BASE = re.compile(r"of\s+(?:the\s+)?(?:amount\s+of\s+(?:the\s+)?)?((?:"
                      r"total\s+|maximum\s+|base\s+|gross\s+)?(?:amount\s+of"
                      r"\s+(?:the\s+)?)?(?:bid|proposal)(?:\s+(?:price|amount"
                      r"|sum))?|contract\s+(?:price|sum|amount)|bidder['’]?s"
                      r"\s+(?:maximum\s+)?bid(?:\s+price)?)", re.I)
_BB_NONE = re.compile(r"(?:no\s+bid\s+(?:bond|security)\s+(?:is\s+|will\s+be"
                      r"\s+)?required|bid\s+(?:bond|security)\s+(?:is\s+|will"
                      r"\s+)?not\s+(?:be\s+)?required)", re.I)


_BB_REVISE = re.compile(r"in\s+excess\s+of|increase[sd]?\b|revis\w+|"
                        r"adjust\w+|decrease[sd]?\b", re.I)


def _most(got):
    """The percentage said on at least two pages when every other one is
    said on a single page - else None (a real disagreement)."""
    pages = {}
    for g in got:
        if g.get("pct") is not None:
            pages.setdefault(g["pct"], set()).add(g["src"]["page"])
    rank = sorted(pages.items(), key=lambda kv: -len(kv[1]))
    if len(rank) > 1 and len(rank[0][1]) >= 2 and len(rank[1][1]) == 1:
        return rank[0][0]
    return None


def _first_pct(got):
    seen, out = set(), []
    for g in got:
        if g.get("pct") is not None and g["pct"] not in seen:
            seen.add(g["pct"])
            out.append(g)
    return out


def bid_bond(book):
    key = "bid_bond"
    got = []
    for p in book.front:
        t = book.flat[p]
        if not _BB.search(t):
            continue
        m0 = _BB_NONE.search(t)
        if m0:
            got.append({"pct": None, "none": True, "src": _src(
                book, p, t, m0.start(), m0.end(), "not required")})
            continue
        for bm in _BB.finditer(t):
            a, b = _clause(t, bm.start(), bm.end(), 240, 260)
            for m in _PCT.finditer(t, a, b):
                v = _pct(m)
                if v is None or not 0 < v <= 25:
                    continue
                between = t[min(bm.end(), m.end()):max(bm.start(),
                                                       m.start())]
                if _BB_NOT.search(between) or _BB_NOT.search(
                        t[m.end():m.end() + 50]):
                    continue
                if _BB_REVISE.search(t[max(a, m.start() - 120):
                                       m.end() + 60]):
                    continue      # "an increase in excess of two percent
                                  # (2%) ... must have the guaranty adjusted"
                base = _BB_BASE.search(t, m.end(), m.end() + 80)
                of = " ".join(base.group(1).lower().split()) if base else \
                    "bid"
                of = re.sub(r"bidder['’]?s\s+", "", of)
                of = re.sub(r"amount of (?:the )?", "", of)
                got.append({"pct": v, "of": of, "src": _src(
                    book, p, t, m.start(), m.end(), f"{_g(v)}%")})
    if not got:
        return _missing(book, key, _mentions(book, _BB))
    pcts = {g["pct"] for g in got if g.get("pct") is not None}
    srcs = []
    for g in got:
        if g["src"] not in srcs:
            srcs.append(g["src"])
    if len(pcts) > 1:
        top = _most(got)
        if top is not None:
            got = [g for g in got if g.get("pct") == top]
            pcts = {top}
    if len(pcts) > 1:
        said = "; ".join(f"{_g(g['pct'])}% (page {g['src']['page'] + 1})"
                         for g in _first_pct(got))
        return _fact(key, CHECK, "The book gives more than one amount: " +
                     said + ".", "", srcs[0], srcs[:6],
                     "Check the Instructions to Bidders.")
    if not pcts:
        return _fact(key, ANSWERED, "No bid security is required.",
                     "not required", got[0]["src"], srcs[:4])
    g = next(x for x in got if x.get("pct") is not None)
    of = g["of"] if g["of"].startswith(("bid", "base", "total", "maximum",
                                        "proposal", "gross", "contract")) \
        else "bid"
    return _fact(key, ANSWERED, f"{_g(g['pct'])}% of the {of}.",
                 f"{_g(g['pct'])}%", g["src"], srcs[:6])


# ---- when bids are due ------------------------------------------------------
_BD = re.compile(
    r"(?:sealed\s+)?(?:bids|proposals)\b[^.;]{0,90}?(?:will\s+be\s+|shall\s+be"
    r"\s+|must\s+be\s+|are\s+to\s+be\s+|are\s+)?(?:received|accepted|opened|"
    r"due|submitted|delivered)|receipt\s+of\s+(?:sealed\s+)?bids|bid\s+"
    r"opening|(?:receive|accept)\s+(?:sealed\s+)?bids|bids\s+are\s+due|"
    r"deadline\s+for\s+(?:receipt\s+of\s+|submission\s+of\s+)?bids", re.I)
_BD_NOT = re.compile(r"pre-?\s?bid|conference|site\s+visit|questions?|"
                     r"addend\w+|interpretation|request|inquir\w+|dated\b|"
                     r"substitut\w+|award\w*|\bwithdraw\w*|complet\w+|"
                     r"prior\s+to\s+the\s+(?:bid|date)|days?\s+(?:before|"
                     r"prior|after)", re.I)
_PLACE = re.compile(
    r"\b(?:at|in)\s+(?:the\s+)?(?:office(?:s)?\s+of\s+(?:the\s+)?)?(?P<pl>"
    r"(?:[A-Z][\w.'&-]*(?:\s+(?:of|the|and|for|&))?\s*,?\s*){1,9}?(?:Hall|"
    r"Office|Offices|Building|Center|Centre|Department|Chambers|Room|"
    r"Courthouse|Complex|Annex|Library|Authority|Commission|District)"
    r"(?:\s*,?\s*(?:(?:located\s+)?at\s+)?\d{1,6}\s+(?:[A-Z][\w.'-]*\s+){1,5}?"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Boulevard|Blvd|Highway|Hwy|"
    r"Way|Lane|Ln|Parkway|Pkwy|Circle|Court|Ct)\b\.?)?)|\bat\s+(?P<ad>\d{1,6}"
    r"\s+(?:[A-Z][\w.'-]*\s+){1,5}?(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|"
    r"Boulevard|Blvd|Highway|Hwy|Way|Lane|Ln|Parkway|Pkwy|Circle|Court|Ct)"
    r"\b\.?)")


def _date_time(t, a, b):
    """The first date in t[a:b] and the time of day nearest it (before
    or after: "until 2:00 PM on March 12, 2025" / "until November 12,
    2026 at 2:00 p.m.")."""
    d = _DATE.search(t, a, b)
    if not d:
        return None, None
    best = None
    for tm in _TIME.finditer(t, max(a, d.start() - 90), min(len(t),
                                                            d.end() + 70)):
        gap = d.start() - tm.end() if tm.end() <= d.start() else \
            tm.start() - d.end()
        if best is None or gap < best[0]:
            best = (gap, tm)
    return d, best[1] if best else None


def bid_date(book):
    key = "bid_date"
    got = []
    for p in book.front:
        t = book.flat[p]
        for m in _BD.finditer(t):
            a, b = _clause(t, m.start(), m.end(), 60, 330)
            if _BD_NOT.search(t[max(a, m.start() - 70):m.end()]):
                continue
            d, tm = _date_time(t, m.start(), b)
            if not d:
                continue
            if _BD_NOT.search(t[m.end():d.start()][-60:]):
                continue
            pl = None
            for x in _PLACE.finditer(t, max(a, m.start() - 10),
                                     min(len(t), b + 200)):
                pl = " ".join((x.group("pl") or x.group("ad")).split()
                              ).strip(" ,.")
                pl = re.sub(r",?\s+(?:located\s+)?at\s+(?=\d)", ", ", pl)
                break
            when = (f"{_time_text(tm)}, " if tm else "") + _date_text(d)
            got.append({"when": when, "date": _date_text(d),
                        "time": _time_text(tm) if tm else "", "place": pl,
                        "src": _src(book, p, t, m.start(), max(
                            d.end(), tm.end() if tm else 0), when)})
    if not got:
        return _missing(book, key)
    dates = list(dict.fromkeys(g["date"] for g in got))
    srcs = []
    for g in got:
        if g["src"] not in srcs:
            srcs.append(g["src"])
    if len(dates) > 1:
        said = "; ".join(f"{g['when']} (page {g['src']['page'] + 1})"
                         for g in _first_key(got, "date"))
        return _fact(key, CHECK, "The book gives more than one date: " +
                     said + ".", "", srcs[0], srcs[:6],
                     "Check the latest addendum.")
    g = next((x for x in got if x["time"] and x["place"]), None) or \
        next((x for x in got if x["time"]), got[0])
    place = g["place"] or next((x["place"] for x in got if x["place"]),
                               None)
    ans = g["when"] + (f", at {place}" if place else "") + "."
    return _fact(key, ANSWERED, ans, g["when"], g["src"], srcs[:6])


def _first_key(rows, k):
    seen, out = set(), []
    for r in rows:
        if r[k] not in seen:
            seen.add(r[k])
            out.append(r)
    return out


# ---- the pre-bid meeting ----------------------------------------------------
_PB = re.compile(r"pre-?\s?bid(?:ding)?\s+(?:conference|meeting|site\s+visit|"
                 r"walk-?\s?through)|pre-?\s?proposal\s+(?:conference|"
                 r"meeting)|mandatory\s+site\s+visit", re.I)
_PB_NONE = re.compile(r"(?:no\s+pre-?\s?bid\s+(?:conference|meeting)|pre-?\s?"
                      r"bid\s+(?:conference|meeting)\s+will\s+not\s+be\s+held"
                      r"|will\s+not\s+be\s+held)", re.I)
_PB_NON = re.compile(r"non-?\s?mandatory|not\s+(?:be\s+)?mandatory|optional|"
                     r"not\s+required|is\s+encouraged|are\s+encouraged|"
                     r"strongly\s+(?:encouraged|recommended)|voluntary",
                     re.I)
_PB_MAND = re.compile(r"mandatory|attendance\s+is\s+required|must\s+attend|"
                      r"required\s+to\s+attend|shall\s+attend", re.I)


def prebid(book):
    key = "prebid"
    got = []
    for p in book.front:
        t = book.flat[p]
        for m in _PB.finditer(t):
            a, b = _clause(t, m.start(), m.end(), 200, 330)
            cl = t[a:b]
            none = bool(_PB_NONE.search(cl))
            non = bool(_PB_NON.search(cl))
            mand = bool(_PB_MAND.search(_PB_NON.sub(" ", cl)))
            d, tm = _date_time(t, a, b)
            when = ""
            if d:
                when = (f"{_time_text(tm)}, " if tm else "") + _date_text(d)
            got.append({"none": none, "non": non, "mand": mand,
                        "when": when, "src": _src(
                            book, p, t, m.start(), m.end(), when)})
    if not got:
        return _fact(key, MISSING, "None stated in this book.", "", None,
                     (), WHERE[key])
    srcs = []
    for g in got:
        if g["src"] not in srcs:
            srcs.append(g["src"])
    none = any(g["none"] for g in got)
    mand = any(g["mand"] for g in got)
    non = any(g["non"] for g in got)
    whens = list(dict.fromkeys(g["when"] for g in got if g["when"]))
    if (none and (mand or whens)) or (mand and non) or len(whens) > 1:
        # an unedited template: "will not be held ... mandatory"
        bits = []
        if none:
            bits.append("it says one will not be held")
        if mand:
            bits.append("it says attendance is mandatory")
        if non:
            bits.append("it says attendance is not mandatory")
        if len(whens) > 1:
            bits.append("it gives more than one date (" + "; ".join(whens)
                        + ")")
        return _fact(key, CHECK, "The book contradicts itself: " +
                     ", and ".join(bits) + ".", "", srcs[0], srcs[:6],
                     "Ask the owner or the engineer before bid day.")
    if none:
        return _fact(key, ANSWERED, "None will be held.", "none",
                     got[0]["src"], srcs[:4])
    kind = "Mandatory" if mand else "Non-mandatory" if non else ""
    if not whens:
        if kind:
            return _fact(key, CHECK, f"{kind}, but no date is stated in "
                         "this book.", "", srcs[0], srcs[:4], WHERE[key])
        return _fact(key, CHECK, "A pre-bid meeting is mentioned, but no "
                     "date is stated in this book.", "", srcs[0], srcs[:4],
                     WHERE[key])
    g = next(x for x in got if x["when"])
    ans = (f"{kind}, " if kind else "") + g["when"] + "."
    return _fact(key, ANSWERED, ans, g["when"], g["src"], srcs[:6],
                 confidence="high" if kind else "low")


# ---- retainage --------------------------------------------------------------
_RT = re.compile(r"retainage|retention|\bretain(?:ed|s|ing)?\b|withh[eo]ld",
                 re.I)
_RT_NOT = re.compile(r"bid\s+(?:security|bond|guarant\w+)|records?|documents"
                     r"|for\s+a\s+period|years?|liquidated|taxes|counsel|"
                     r"services\s+of|attorney|engineer\s+(?:shall|will|may)"
                     r"\s+retain|subcontractors?\s+retained", re.I)
_RT_PAID = re.compile(r"(?:progress\s+)?payments?|of\s+(?:the\s+)?(?:value\s+"
                      r"of\s+)?(?:the\s+)?work\s+completed|balance|"
                      r"less\s+(?:the\s+)?(?:aggregate|such\s+amounts)", re.I)
_RT_HALF = re.compile(
    r"(?:fifty|50)\s*(?:\(\s*50\s*%?\s*\))?\s*(?:%|percent)[^.]{0,160}?(?:no"
    r"\s+(?:additional|further|more)\s+retainage|retainage[^.]{0,60}?(?:"
    r"reduc|discontinu|ceas|waiv|not\s+be\s+(?:withheld|retained))|no\s+"
    r"(?:further|additional)\s+(?:amounts?|sums?)[^.]{0,30}retain)", re.I)
_RT_UPTO = re.compile(r"up\s+to|not\s+(?:to\s+)?exceed(?:ing)?|not\s+more\s+"
                      r"than|a\s+maximum\s+of|may\s+retain|may\s+be\s+"
                      r"retained|may\s+withhold", re.I)


_RT_TAX = re.compile(r"\btax(?:es|payers?|ation|able)?\b|non-?\s?residents?|"
                     r"department\s+of\s+revenue|tax\s+commission|over\s+and"
                     r"\s+above\s+the\s+retain|income|payroll|\bwages?\b|"
                     r"internal\s+revenue", re.I)


def retainage(book):
    key = "retainage"
    got, notes = [], []
    for p in book.front:
        t = book.flat[p]
        if not _RT.search(t):
            continue
        if _RT_HALF.search(t) and "May stop after 50% complete." not in \
                notes:
            notes.append("May stop after 50% complete.")
        up = re.search(r"(?:upon|at|after|following)\s+substantial\s+"
                       r"completion[^.]{0,120}?(?:increase|total\s+payments)"
                       r"[^.]{0,50}?(\d{2,3})\s*(?:%|percent)", t, re.I)
        if up and 90 <= int(up.group(1)) <= 100:
            note = f"Payments rise to {up.group(1)}% at Substantial " \
                   "Completion."
            if note not in notes:
                notes.append(note)
        for rm in _RT.finditer(t):
            a, b = _clause(t, rm.start(), rm.end(), 230, 170)
            cl = t[a:b]
            if _RT_NOT.search(t[max(a, rm.start() - 60):rm.end() + 60]):
                continue
            for m in _PCT.finditer(t, a, b):
                v = _pct(m)
                if v is None or not 0 < v < 100:
                    continue
                gap = t[min(rm.end(), m.end()):max(rm.start(), m.start())]
                if len(gap) > 170:
                    continue
                if _RT_TAX.search(t[max(0, min(rm.start(), m.start()) - 260):
                                    max(rm.end(), m.end()) + 200]):
                    continue      # the state's 2% / 7% tax withholding on
                                  # nonresidents, "over and above the
                                  # retainage"
                tail = t[m.end():m.end() + 130]
                if v >= 50:
                    # "90 percent of Work completed (with the balance
                    # being retainage)" - what is PAID; the rest is kept
                    if re.search(r"balance\s+(?:being|is|as|will\s+be|to\s+"
                                 r"be|shall\s+be)\s+(?:the\s+)?retain", cl,
                                 re.I) and _RT_PAID.search(tail):
                        if re.search(r"(?:upon|at|after|following)\s+"
                                     r"substantial\s+completion[^.]{0,130}$",
                                     t[max(0, m.start() - 170):m.start()],
                                     re.I):
                            note = (f"Payments rise to {_g(v)}% at "
                                    "Substantial Completion.")
                            if note not in notes:
                                notes.append(note)
                            continue
                        v = 100 - v
                    else:
                        if re.search(r"(?:upon|at|after|following)\s+"
                                     r"substantial\s+completion[^.]{0,130}"
                                     r"(?:increase|total\s+payments)[^.]{0,40}$",
                                     t[max(0, m.start() - 190):m.start()],
                                     re.I):
                            note = (f"Payments rise to {_g(v)}% at "
                                    "Substantial Completion.")
                            if note not in notes:
                                notes.append(note)
                        continue          # never "90%" as the retainage
                elif re.search(r"complete|completion", t[m.end():
                                                         m.end() + 40],
                               re.I) and not re.search(
                        r"retain\w*\s*$|retainage\s+of\s*$",
                        t[max(a, m.start() - 30):m.start()], re.I):
                    continue              # "when the Work is 50 percent
                                          # complete"
                upto = bool(_RT_UPTO.search(t[max(a, m.start() - 60):
                                              m.start()]))
                got.append({"pct": v, "upto": upto, "src": _src(
                    book, p, t, m.start(), m.end(), f"{_g(v)}%")})
    if not got:
        return _missing(book, key, _mentions(book, re.compile(
            r"retainage|retention", re.I)))
    srcs = []
    for g in got:
        if g["src"] not in srcs:
            srcs.append(g["src"])
    pcts = list(dict.fromkeys(g["pct"] for g in got))
    if len(pcts) > 1:
        said = "; ".join(f"{_g(g['pct'])}% (page {g['src']['page'] + 1})"
                         for g in _first_key(got, "pct"))
        return _fact(key, CHECK, "The book gives more than one "
                     "percentage: " + said + ".", "", srcs[0], srcs[:6],
                     "Check the Agreement's payment article.")
    g = got[0]
    upto = all(x["upto"] for x in got)
    ans = ("Up to " if upto else "") + f"{_g(g['pct'])}%."
    if notes:
        ans += " " + " ".join(notes)
    return _fact(key, ANSWERED, ans, f"{_g(g['pct'])}%", g["src"], srcs[:6])


# ---- from Bid Prep's own reading -------------------------------------------
def _short_money(t):
    m = re.search(r"\$\s?([\d,]+(?:\.\d+)?)\s*(million|M\b)?", t)
    if not m:
        return ""
    v = float(m.group(1).replace(",", ""))
    if m.group(2):
        v *= 1e6
    if v >= 1e6:
        return f"${v / 1e6:g}M"
    if v >= 1000:
        return f"${v / 1000:g}k"
    return f"${v:g}"


_COVER = (("CGL", r"general\s+liability|\bCGL\b"),
          ("auto", r"auto"),
          ("excess", r"excess|umbrella"),
          ("EL", r"employer"),
          ("OCP", r"protective"),
          ("pollution", r"pollution"),
          ("professional", r"professional"),
          ("workers' comp", r"workers"))


def insurance(book):
    key = "insurance"
    it = book.items.get("insurance") or {}
    vals = it.get("values") or []
    by = {}
    for v in vals:
        t = v["text"]
        name = next((n for n, rx in _COVER if re.search(rx, t.split(":")[0]
                                                        if ":" in t else t,
                                                        re.I)), None)
        amt = _short_money(t)
        if not name or not amt:
            continue
        agg = bool(re.search(r"aggregate", t, re.I))
        slot = by.setdefault(name, {"occ": [], "agg": [], "v": v})
        (slot["agg"] if agg else slot["occ"]).append(amt)
    srcs = [{"page": v["page"], "section": v.get("where") or
             book.sec(v["page"]), "quote": _tidy(v["quote"]),
             "value": v["text"]} for v in vals[:8]]
    if by:
        bits = []
        for name, _rx in _COVER:
            s = by.get(name)
            if not s:
                continue
            occ = list(dict.fromkeys(s["occ"]))
            agg = list(dict.fromkeys(s["agg"]))
            if len(occ) > 1 or len(agg) > 1:
                # several sub-limits under one coverage: the largest pair
                occ, agg = occ[:1], agg[:1]
            amt = " / ".join(occ[:1] + agg[:1])
            bits.append(f"{name} {amt}")
        first = by[next(n for n, _r in _COVER if n in by)]["v"]
        src = {"page": first["page"], "section": first.get("where") or
               book.sec(first["page"]), "quote": _tidy(first["quote"]),
               "value": first["text"]}
        return _fact(key, ANSWERED, ", ".join(bits) + ".", ", ".join(bits),
                     src, srcs)
    secs = it.get("sections") or []
    for p in book.front:
        # "insurance as required by AIA Document A201": the limits are in
        # a form that isn't bound in
        t = book.flat[p]
        m = re.search(r"insurance[^.]{0,90}?(?:required\s+by|in\s+accordance"
                      r"\s+with|as\s+(?:set\s+forth|stated|specified)\s+in)"
                      r"\s+(?:the\s+)?((?:AIA\s+)?(?:Document\s+)?A\s?[12]0[1-9]"
                      r"|the\s+Agreement|Agreement)", t, re.I)
        if m:
            name = " ".join(m.group(1).split())
            name = re.sub(r"(?i)^(?:the\s+)?agreement$", "Agreement", name)
            there = book.has_doc("Agreement") if name == "Agreement" else \
                None
            src = _src(book, p, t, m.start(), m.end())
            return _fact(key, CHECK, f"Page {p + 1} says the insurance is "
                         f"as required by {name}"
                         + (", " + _pages(there["start"], there["end"]) +
                            " of this file, but no limits were read there."
                            if there else ", which is not in this book."),
                         "", src, [src], WHERE[key])
    if secs:
        s = secs[0]
        src = {"page": s["start"], "section": " ".join(
            x for x in (s.get("number"), s.get("title")) if x),
            "quote": "", "value": ""}
        return _fact(key, CHECK, "The requirements are on " +
                     _pages(s["start"], s["end"]) + ", but no limits were "
                     "read off them.", "", src, [src],
                     "Read those pages for the limits.")
    return _missing(book, key)


_BR = re.compile(r"builder['\u2019]?s['\u2019]?[\s-]+risk|\ball[\s-]+risk\b",
                 re.I)
_BR_WHO = re.compile(
    r"\b(owner|contractor)\s+(?:shall|will|must|is\s+(?:required\s+)?to)\s+"
    r"(?:purchase|provide|procure|carry|obtain|secure|maintain|take\s+out|"
    r"furnish|effect)[^.;]{0,90}?(?:property|builder['\u2019]?s['\u2019]?"
    r"[\s-]+risk|all[\s-]+risk|fire)\s+(?:and\s+\w+\s+)?insurance", re.I)
_BR_AMT = re.compile(
    r"builder['\u2019]?s['\u2019]?[\s-]+risk(?:\s+or\s+all[\s-]+risk)?\s+"
    r"insurance\s*:\s*((?:full|100\s*%|one\s+hundred)(?:[^.:;]{4,80}?"
    r"\bwork|[^.:;]{4,80}?(?:value|price|cost|sum)))\b", re.I)


def _br_who(book):
    """(who, source, amount) when the conditions say who buys the property
    insurance that is written as builder's risk: EJCDC's "CONTRACTOR
    shall purchase and maintain property insurance upon the Work ... This
    insurance shall ... be written on a Builder's Risk 'all-risk' form"
    names the party a paragraph before the words "builder's risk"."""
    who, amount = None, ""
    for p in book.front:
        t = book.flat[p]
        for m in _BR.finditer(t):
            near = None
            for w in _BR_WHO.finditer(t, max(0, m.start() - 1300),
                                      min(len(t), m.end() + 300)):
                if near is None or abs(w.start() - m.start()) < abs(
                        near.start() - m.start()):
                    near = w
            if near and who is None:
                who = (near.group(1).capitalize(), _src(
                    book, p, t, near.start(), near.end(),
                    near.group(1).capitalize()))
        a = _BR_AMT.search(t)
        if a and not amount:
            amount = " ".join(a.group(1).split())
            amount = amount[0].lower() + amount[1:]
    if who is None:
        return None
    return who[0], who[1], amount


def builders_risk(book):
    key = "builders_risk"
    it = book.items.get("builders_risk") or {}
    who, ded, srcs = [], "", []
    for v in it.get("values") or []:
        s = {"page": v["page"], "section": v.get("where") or
             book.sec(v["page"]), "quote": _tidy(v["quote"]),
             "value": v["text"]}
        srcs.append(s)
        m = re.match(r"(Owner|Contractor) provides", v["text"])
        if m and m.group(1) not in who:
            who.append(m.group(1))
        m = re.match(r"Deductible (\S+)", v["text"])
        if m and not ded:
            ded = m.group(1)
    if len(who) == 1:
        ans = f"The {who[0]} carries builder's risk."
        if ded:
            ans += f" Deductible {ded}."
        return _fact(key, ANSWERED, ans, who[0], srcs[0], srcs[:6])
    if len(who) > 1:
        return _fact(key, CHECK, "The book says the Owner in one place and "
                     "the Contractor in another.", "", srcs[0], srcs[:6],
                     "The Supplementary Conditions usually govern.")
    if not who:
        found = _br_who(book)
        if found:
            name, src, amount = found
            ans = f"The {name} carries builder's risk."
            if amount:
                ans += f" Amount: {amount}."
            if ded:
                ans += f" Deductible {ded}."
            return _fact(key, ANSWERED, ans, name, src, [src] + srcs[:5])
    secs = it.get("sections") or []
    if secs or srcs:
        s = srcs[0] if srcs else {"page": secs[0]["start"], "section":
                                  secs[0].get("where") or book.sec(
                                      secs[0]["start"]),
                                  "quote": secs[0]["title"], "value": ""}
        return _fact(key, CHECK, f"Page {s['page'] + 1} covers builder's "
                     "risk, but who carries it wasn't read.", "", s,
                     srcs[:6] or [s], "Read that page.")
    return _missing(book, key)


_NUM_OF = re.compile(r"^(?:(Add|Deduct)\w*\s+)?(?:Allowance|Alternate|Unit "
                     r"Price)\s+(\w+):\s*(.*)$")


def _numbered(it):
    """{number: {"kind", "text", "v"}} - each numbered one once, its
    longest wording."""
    out = {}
    for v in it.get("values") or []:
        m = _NUM_OF.match(v["text"])
        if not m:
            continue
        no = m.group(2).upper()
        cur = out.get(no)
        desc = re.split(r"\s+END\s+OF\s+(?:SECTION|DOCUMENT)\b", m.group(3))[
            0].strip(" .")
        if "price line on the form" in desc:
            desc = ""
        if cur is None:
            out[no] = {"kind": (m.group(1) or "").lower(), "text": desc,
                       "v": v}
        else:
            cur["kind"] = cur["kind"] or (m.group(1) or "").lower()
            if len(desc) > len(cur["text"]):
                cur["text"] = desc
    return out


def _trim(q):
    """A quote from Bid Prep's reading without the form's tail ("...
    Signature: ____ END OF SECTION") and, when it starts mid-way,
    from the heading it sits under."""
    q = _tidy(q)
    q = re.split(r"\s+(?:Signature\s*:|END\s+OF\s+(?:SECTION|DOCUMENT)\b|"
                 r"Respectfully\s+submitted)", q)[0]
    if q.startswith("..."):
        m = re.search(r"(?<=[.;:\)_] )\d{1,2}\.\d{1,2}\s+[A-Z]{3,}", q)
        if m and m.start() < len(q) * 0.6:
            q = q[m.start():]
    return q.strip()


def _vsrc(book, v):
    return {"page": v["page"], "section": v.get("where") or
            book.sec(v["page"]), "quote": _trim(v["quote"]),
            "value": v["text"]}


def allowances(book):
    key = "allowances"
    it = book.items.get("allowances") or {}
    nums = _numbered(it)
    if nums:
        amts = []
        for no, x in nums.items():
            m = re.search(_MONEY, x["v"]["text"])
            amts.append(m.group(0).replace(" ", "") if m else None)
        n = len(nums)
        ans = f"{n} allowance{'s' if n != 1 else ''}"
        if all(amts):
            from .bidprep import _fmt, _money as _val
            total = sum(_val(a) or 0 for a in amts)
            ans += f", {_fmt(total)} in total ({', '.join(amts)})"
        v0 = next(iter(nums.values()))["v"]
        return _fact(key, ANSWERED, ans + ".", ans, _vsrc(book, v0),
                     [_vsrc(book, x["v"]) for x in nums.values()][:12])
    loose = [v for v in it.get("values") or []
             if v["text"].startswith("Allowance amount ")]
    if loose:
        amts = list(dict.fromkeys(v["text"][17:] for v in loose))
        return _fact(key, CHECK, "Amounts are stated (" + ", ".join(
            amts[:5]) + "), but not as a numbered list.", "",
            _vsrc(book, loose[0]), [_vsrc(book, v) for v in loose[:8]],
            "Read the allowances section for what each covers.")
    # a "Cash Allowances" clause in the conditions lists nothing
    return _fact(key, MISSING, "None listed in this book.", "", None, (),
                 WHERE[key])


_ALT_HEAD = re.compile(r"(?P<kind>add(?:itive)?|deduct(?:ive)?)?\s*alternates?"
                       r"(?:\s+bid)?(?:\s+items?)?\s*:?", re.I)
_UNIT = r"(?:LS|EA|LF|SF|SY|CY|TON|TONS|GAL|VF|L\.S\.|EACH)"
_ALT_ROW = re.compile(
    r"(?:^|\s)(\d{1,2})\.\s+(?:\d{5}\s+)?(?:[\d,.]+\s+" + _UNIT + r"\s+)?"
    r"([A-Z][^$_]{2,70}?)\s+(?:" + _UNIT + r"\s*\d*\s*)?(?:_{3,}|\$\s*_{2,})")
# "DEDUCTIVE ALTERNATE NO. 1" / "Alternate No. 2: Solar array" on a line
# of its own: the bid form's (or Section 01 23 00's) heading for one.
# "...pertaining to Deductive\nAlternate No. 1 as specified" is a sentence
# that wrapped, not a heading: what follows the number starts in lower
# case.
_ALT_LINE = re.compile(
    r"^[ \t]*(?:(add|deduct)\w*[ \t]+)?alternate[ \t]+(?:bid[ \t]+)?"
    r"(?:(?:no\.?|number|#)[ \t]*)?(\d{1,2}|[A-H])\b[ \t]*[:.\-–]?[ \t]*"
    r"(.*)$", re.I | re.M)


def _alt_headings(book, pages):
    """{number: {"kind", "text", "v"}} from the headings."""
    out = {}
    for p in pages:
        raw = book.texts[p]
        for m in _ALT_LINE.finditer(raw):
            rest = m.group(3).strip()
            if rest and (rest[0].islower() or rest[0] in ",;)"):
                continue
            head = raw[m.start():m.end()]
            if not rest and not head.strip().isupper() and not re.search(
                    r"alternate\s+(?:no|number|#)", head, re.I):
                continue
            # the words under it: "(Required) 1. Remove the following..."
            tail = _flat(raw[m.end():m.end() + 700])
            body = rest if len(rest) > 12 else (rest + " " + tail).strip()
            body = re.sub(r"^(?:\((?:required|optional)\)\s*)?(?:1\.\s+)?",
                          "", body, flags=re.I)
            body = re.split(r"\s+(?:(?:ADD|DEDUCT)\w*\s+)?ALTERNATE\s+"
                            r"(?:NO\.?|NUMBER|#)\s*\w+|\s+(?i:deduct|add)"
                            r"\s+(?i:amount)|\s*\$\s*_{2,}|\s+_{3,}",
                            body)[0]
            body = re.sub(r"^(?:Remove|Add|Delete)\s+the\s+following\s+"
                          r"work:\s*", "", body)
            end = _SENT_END.search(body)
            desc = body[:end.start() + 1] if end and end.start() < 150 \
                else body[:150]
            if len(desc) < len(body):
                desc = desc[:desc.rfind(" ")] + " ..." if not end or \
                    end.start() >= 150 else desc
            desc = desc.strip(" .") if not desc.endswith("...") else desc
            if not desc and not m.group(1):
                continue
            no = m.group(2).upper()
            kind = (m.group(1) or "").lower()
            cur = out.get(no)
            if cur and len(cur["text"]) >= len(desc):
                cur["kind"] = cur["kind"] or kind
                continue
            out[no] = {"kind": kind or (cur or {}).get("kind", ""),
                       "text": desc, "v": {
                           "page": p, "where": book.sec(p),
                           "quote": _tidy(head.strip() + " " + tail[:260]),
                           "text": f"Alternate {no}: {desc}"}}
    return out


def alternates(book):
    key = "alternates"
    it = book.items.get("alternates") or {}
    nums = _numbered(it)
    pages = sorted(set(book.front) | {
        p for k in ("alternates", "bid_forms")
        for s in (book.items.get(k) or {}).get("sections") or []
        if s.get("how") != "with bid"
        for p in range(s["start"], min(s["end"], book.n - 1) + 1)})
    if not nums:
        nums = _alt_headings(book, pages)
    rows = {}
    if not nums:
        # the bid form's own list under "Additive Alternate Bid Items":
        # "1. 02500 Paving LS 1 $____" or "1. 1 LS Wetwell Lining ____"
        # ... "TOTAL OF ALTERNATES"
        for p in pages:
            t = book.flat[p]
            for h in re.finditer(r"(add(?:itive)?|deduct(?:ive)?)\s+"
                                 r"alternates?(?:\s+bid)?(?:\s+items?)?",
                                 t, re.I):
                end = re.search(r"total\s+of\s+(?:all\s+)?alternates|"
                                r"total\s+alternates|signature|"
                                r"respectfully", t[h.end():], re.I)
                seg = t[h.end():h.end() + (end.start() if end else 900)]
                for r in _ALT_ROW.finditer(seg):
                    rows.setdefault((p, r.group(1)), {
                        "kind": h.group(1).lower(), "text": " ".join(
                            r.group(2).split()),
                        "v": {"page": p, "where": book.sec(p),
                              "quote": _tidy(seg[max(0, r.start() - 10):
                                                 r.end() + 20]),
                              "text": f"Alternate {r.group(1)}: " +
                              " ".join(r.group(2).split())}})
        nums = {no: x for (_p, no), x in rows.items()}
    if not nums:
        return _fact(key, MISSING, "None listed in this book.", "", None,
                     (), WHERE[key])
    n = len(nums)
    kinds = {x["kind"][:3] for x in nums.values() if x["kind"]}
    kind = ""
    if len(kinds) == 1 and all(x["kind"] for x in nums.values()):
        kind = "additive " if "add" in kinds else "deductive "
    listed = "; ".join(
        (f"{no}: " if not no.isdigit() or n > 1 else "") + x["text"]
        for no, x in list(nums.items())[:6] if x["text"])
    ans = f"{n} {kind}alternate{'s' if n != 1 else ''}" + (
        f": {listed}" if listed and len(listed) < 220 else "") + "."
    v0 = next(iter(nums.values()))["v"]
    return _fact(key, ANSWERED, ans, f"{n} alternate{'s' if n != 1 else ''}",
                 _vsrc(book, v0), [_vsrc(book, x["v"])
                                   for x in nums.values()][:12])


_UP_ROW = re.compile(r"\b(?:LS|EA|LF|SF|SY|CY|TON|TONS|GAL|VF|L\.F\.|C\.Y\.|"
                     r"S\.Y\.|EACH)\b[^$]{0,25}\$\s*_{2,}", re.I)
_LUMP = re.compile(r"lump[\s-]+sum|stipulated\s+sum|single\s+(?:lump\s+)?"
                   r"(?:price|sum)|base\s+bid", re.I)


# "1. 239 LF 6-inch force main ____ ____ $____": item, quantity, unit
_UP_ROW2 = re.compile(r"(?:^|\s)\d{1,3}\.?\s+[\d,]+(?:\.\d+)?\s+" + _UNIT +
                      r"\s+\S", re.I)
_UP_UNIT = re.compile(r"\s" + _UNIT + r"\s", re.I)
_UP_HEAD = re.compile(
    r"unit\s+price\s+bids?\b|at\s+the\s+(?:indicated|following|stated)\s+"
    r"unit\s+prices|(?:estimated|est\.?|approx\w*)\s+quantit\w+[^.]{0,80}"
    r"unit\s+price|unit\s+price[^.]{0,60}(?:estimated|est\.?)\s+quantit|"
    r"bid\s+unit\s+price", re.I)


def unit_prices(book):
    """Yes only for a real unit-price bid schedule: numbered Unit Price
    items, a bid form titled or laid out by unit prices. The words "unit
    prices" in the conditions, or a "Unit Prices: none" line, are not."""
    key = "unit_prices"
    it = book.items.get("unit_prices") or {}
    bf = book.items.get("bid_forms") or {}
    nums = _numbered(it)
    forms = [s for s in bf.get("sections") or []
             if s.get("how") != "with bid"]
    if nums:
        n = len(nums)
        v0 = next(iter(nums.values()))["v"]
        return _fact(key, ANSWERED, f"Yes: {n} unit price"
                     f"{'s' if n != 1 else ''} listed.", f"{n} unit prices",
                     _vsrc(book, v0), [_vsrc(book, x["v"])
                                       for x in nums.values()][:12])
    for s in forms:
        rows, first, headed = 0, None, False
        # the schedule can run a few pages past where the form's section
        # was seen to end (Textile Court: form from p. 28, schedule 29-30)
        for p in range(s["start"], min(s["end"] + 4, book.n - 1) + 1):
            t = book.flat[p]
            k = len(_UP_ROW.findall(t)) + len(_UP_ROW2.findall(t))
            if _UP_HEAD.search(t):
                # "Unit Price Bids" over a table: its unit column counts
                k = max(k, len(_UP_UNIT.findall(t)) if len(
                    _UP_UNIT.findall(t)) >= 3 else k)
                headed = headed or k >= 1
            if k and first is None:
                first = p
            rows += k
        titled = bool(re.search(r"unit\s+price", s.get("title") or "", re.I))
        if rows >= 3 or ((titled or headed) and rows >= 1) or (
                titled and first is None and s["end"] > s["start"]):
            p = first if first is not None else s["start"]
            m = _UP_ROW.search(book.flat[p]) or _UP_ROW2.search(
                book.flat[p]) or _UP_HEAD.search(book.flat[p])
            src = _src(book, p, book.flat[p], m.start(), m.end()) if m else \
                {"page": p, "section": book.sec(p), "quote": s.get(
                    "title") or "", "value": ""}
            return _fact(key, ANSWERED, "Yes: the bid form is a unit-price "
                         "schedule (" + _pages(s["start"], s["end"]) + ").",
                         "unit-price bid form", src, [src])
    # a schedule on a front page no bid-form section was seen to cover
    for p in book.front:
        t = book.flat[p]
        k = len(_UP_ROW.findall(t)) + len(_UP_ROW2.findall(t))
        head = _UP_HEAD.search(t)
        if head and len(_UP_UNIT.findall(t)) >= 3:
            k = max(k, len(_UP_UNIT.findall(t)))
        if (head and k >= 3) or k >= 5:
            m = head or _UP_ROW.search(t) or _UP_ROW2.search(t)
            src = _src(book, p, t, m.start(), m.end())
            return _fact(key, ANSWERED, "Yes: the bid form has a unit-price "
                         f"schedule (page {p + 1}).", "unit-price bid form",
                         src, [src])
    none = None
    for p in book.front:
        m = re.search(r"unit\s+prices?\s*:\s*(?:none|not\s+(?:used|"
                      r"applicable|required)|n/?a)\b", book.flat[p], re.I)
        if m:
            none = _src(book, p, book.flat[p], m.start(), m.end())
            break
    if forms:
        s = forms[0]
        lump = any(_LUMP.search(book.flat[p]) for p in range(
            s["start"], min(s["end"], book.n - 1) + 1))
        lm = next((m for p in range(s["start"], min(s["end"], book.n - 1)
                                    + 1)
                   for m in [_LUMP.search(book.flat[p])] if m and
                   not setattr(book, "_lp", p)), None)
        src = none or (_src(book, book._lp, book.flat[book._lp], lm.start(),
                            lm.end()) if lm else
                       {"page": s["start"], "section": book.sec(s["start"]),
                        "quote": "", "value": ""})
        return _fact(key, ANSWERED, "None: " + ("it is a lump-sum bid."
                                                if lump else "the bid form "
                                                "has no unit-price "
                                                "schedule."),
                     "none", src, [src])
    if none:
        return _fact(key, ANSWERED, "None.", "none", none, [none])
    return _fact(key, MISSING, "None listed in this book.", "", None, (),
                 WHERE[key])


def bid_forms(book):
    key = "bid_forms"
    it = book.items.get("bid_forms") or {}
    secs = it.get("sections") or []
    main = [s for s in secs if s.get("how") != "with bid"]
    more = [s for s in secs if s.get("how") == "with bid"]
    if not secs:
        return _missing(book, key)

    def src(s):
        name = " ".join(x for x in (s.get("number"), s.get("title")) if x)
        if name.startswith("Page heading says"):
            name = "Bid form"
        return {"page": s["start"], "section": name,
                "quote": "", "value": _pages(s["start"], s["end"])}
    bits = []
    if main:
        bits.append("The bid form is on " + ", ".join(
            _pages(s["start"], s["end"]) for s in main[:3]))
    if more:
        bits.append(f"{len(more)} {'more ' if main else ''}form"
                    f"{'s' if len(more) != 1 else ''} go"
                    f"{'es' if len(more) == 1 else ''} in with the bid")
    return _fact(key, ANSWERED if main else CHECK, "; ".join(bits) + ".",
                 _pages(main[0]["start"], main[0]["end"]) if main else "",
                 src((main or more)[0]), [src(s) for s in secs[:12]],
                 "" if main else "No bid form itself was found: " +
                 WHERE[key])


READERS = {"contract_time": contract_time, "ld": liquidated_damages,
           "bid_bond": bid_bond, "bid_date": bid_date, "prebid": prebid,
           "retainage": retainage, "insurance": insurance,
           "builders_risk": builders_risk, "allowances": allowances,
           "alternates": alternates, "unit_prices": unit_prices,
           "bid_forms": bid_forms}


def facts(texts, report=None):
    """The twelve facts of the book whose pages' text is `texts`.
    `report`: Bid Prep's reading of the same pages (bidprep.read /
    read_pages); read here when not given."""
    if report is None:
        from . import bidprep
        report = bidprep.read_pages(list(texts), [_text_lines(t)
                                                  for t in texts],
                                    facts=False)
    book = _Book(texts, report)
    out = {}
    for key, _label in KEYS:
        try:
            out[key] = READERS[key](book)
        except Exception as e:                            # noqa: BLE001
            out[key] = _fact(key, CHECK, "This couldn't be read: check the "
                             "book.", "", None, (), WHERE[key])
            out[key]["error"] = str(e)
    if report.get("error"):
        # pages weren't read: nothing is "not in this book"
        for f in out.values():
            if f["status"] == MISSING:
                f["status"] = CHECK
                f["answer"] = "Not read: the pages couldn't be read."
                f["where"] = WHERE[f["key"]]
    counts = {s: 0 for s in BADGE}
    for f in out.values():
        counts[f["status"]] += 1
    res = {"facts": out, "order": [k for k, _l in KEYS],
           "front": book.front, "front_scans": _front_scans(book),
           "counts": counts}
    try:
        res["people"] = people(book)
    except Exception:                                     # noqa: BLE001
        res["people"] = {}
    res["summary"] = summary(res)
    res["cards"] = cards(res, report)
    return res


# ---- who the job is for (the heading) --------------------------------------
_WHO = re.compile(
    r"(?:^|\n)[ \t]*(?P<role>OWNER|ARCHITECT|ENGINEER|PROJECT(?:\s+(?:TITLE|"
    r"NAME))?)[ \t]*:[ \t]*(?P<name>[^\n]{3,80})", re.I)


def people(book):
    """{"project", "owner", "architect", "engineer"} - only from lines
    that label them ("Owner: City of Harlan") on the first front-end
    pages; a name that isn't labelled is not guessed."""
    out = {}
    raw = book.report.get("_texts") or []
    for p in book.front[:12]:
        if p >= len(raw):
            break
        for m in _WHO.finditer(raw[p]):
            role = m.group("role").lower().split()[0]
            name = " ".join(m.group("name").split()).strip(" .,;:_")
            if role in out or not re.search(r"[A-Za-z]{3}", name) or \
                    "___" in m.group("name") or len(name.split()) > 9 or \
                    re.match(r"(?:shall|will|may|is|the\s+(?:owner|"
                             r"contractor))\b", name, re.I):
                continue
            out[role] = name
    return out


def summary(res):
    """The book's bid facts as a short paragraph in plain words."""
    f = res["facts"]

    def ok(k):
        return f[k]["status"] == ANSWERED

    bits = []
    if ok("bid_date"):
        bits.append("Bids are due " + f["bid_date"]["answer"])
    if ok("prebid") and f["prebid"]["value"] not in ("", "none"):
        bits.append("Pre-bid meeting: " + f["prebid"]["answer"])
    if ok("contract_time"):
        bits.append("Contract time: " + f["contract_time"]["answer"])
    elif f["contract_time"]["status"] == BLANK:
        bits.append(f["contract_time"]["answer"])
    if ok("ld"):
        bits.append("Liquidated damages: " + f["ld"]["answer"])
    money = []
    if ok("bid_bond"):
        money.append("bid security " + f["bid_bond"]["answer"].rstrip(".")
                     [0].lower() + f["bid_bond"]["answer"].rstrip(".")[1:])
    if ok("retainage"):
        money.append("retainage " + f["retainage"]["value"])
    if money:
        m = " and ".join(money)
        bits.append(m[0].upper() + m[1:] + ".")
    lists = []
    for k, word in (("allowances", "allowance"), ("alternates", "alternate")):
        if ok(k):
            n = re.match(r"(\d+)", f[k]["answer"])
            if n:
                lists.append(f"{n.group(1)} {word}"
                             f"{'s' if n.group(1) != '1' else ''}")
    if lists:
        bits.append("The bid carries " + " and ".join(lists) + ".")
    c = res["counts"]
    tail = []
    if c[CHECK]:
        tail.append(f"{c[CHECK]} item{'s' if c[CHECK] != 1 else ''} "
                    f"need{'' if c[CHECK] != 1 else 's'} your check")
    if c[MISSING]:
        tail.append((f"{c[MISSING]} " if tail else f"{c[MISSING]} item"
                     f"{'s' if c[MISSING] != 1 else ''} ") +
                    f"{'are' if c[MISSING] != 1 else 'is'} not in this book")
    if tail:
        t = " and ".join(tail)
        bits.append(t[0].upper() + t[1:] + ".")
    return " ".join(bits)


_ITEM_OF = {"ld": "ld", "insurance": "insurance",
            "builders_risk": "builders_risk", "allowances": "allowances",
            "alternates": "alternates", "unit_prices": "unit_prices",
            "bid_forms": "bid_forms"}


def cards(res, report):
    """The facts as the cards every screen and the packet show, in
    order: {"key", "label", "status", "badge", "answer", "quote", "page",
    "section", "pages": the answer's pages (the chips), "where": where to
    look when it isn't answered, "changed", "rows": [{"text", "page"}] the
    list under the answer (each allowance, alternate, limit, form),
    "also": [{"page", "text"}] where else it is mentioned}."""
    items = {i["key"]: i for i in report.get("items") or []}
    out = []
    for key in res["order"]:
        f = res["facts"][key]
        it = items.get(_ITEM_OF.get(key, ""), {})
        pages = []
        for s in f["sources"]:
            if s["page"] not in pages:
                pages.append(s["page"])
        if f["page"] is not None and f["page"] in pages:
            pages.remove(f["page"])
            pages.insert(0, f["page"])
        rows = []
        if f["status"] == ANSWERED:
            if key in ("allowances", "alternates", "unit_prices"):
                seen = set()
                for s in f["sources"]:
                    m = _NUM_OF.match(s.get("value") or "")
                    if m and m.group(2).upper() not in seen:
                        seen.add(m.group(2).upper())
                        rows.append({"text": s["value"], "page": s["page"]})
                if len(rows) < 2:
                    rows = []
            elif key == "insurance":
                rows = [{"text": s["value"], "page": s["page"]}
                        for s in f["sources"] if s.get("value")]
            elif key == "bid_forms":
                rows = [{"text": (s["section"] or "Bid form") + " (" +
                         s["value"] + ")", "page": s["page"]}
                        for s in f["sources"]]
        also, seen = [], set(pages)
        for s in it.get("sections") or []:
            if s["start"] not in seen:
                seen.add(s["start"])
                also.append({"page": s["start"], "text": " ".join(
                    x for x in (s.get("number"), s.get("title")) if x)})
        for m in it.get("mentions") or []:
            if m["page"] not in seen:
                seen.add(m["page"])
                also.append({"page": m["page"],
                             "text": _tidy(m.get("quote") or "")})
        out.append({"key": key, "label": f["label"], "status": f["status"],
                    "badge": BADGE[f["status"]], "answer": f["answer"],
                    "quote": f["quote"], "page": f["page"],
                    "section": f["section"], "pages": pages[:8],
                    "where": f["where"], "changed": f.get("changed"),
                    "rows": rows[:12], "also": also[:40]})
    return out


def _text_lines(text):
    """[(y fraction, line)] from a page's plain text, for the readers
    that want lines (no positions are known: spread evenly)."""
    rows = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    n = max(len(rows), 1)
    return [(0.1 + 0.8 * i / n, ln) for i, ln in enumerate(rows)]


# ---- which fact a question is about --------------------------------------------
_ASK = (
    ("ld", r"liquidated|\blds?\b|damages?\s+(?:per|a|each)\s+day|(?:penalt"
           r"\w+|fine|charge|cost|fee)s?\s+(?:per|a|each|for|if)\s+(?:day|"
           r"late|delay|finish\w*|we)|late\s+(?:penalt\w+|fee|finish)|per\s+"
           r"day\s+(?:penalt\w+|damages?)|if\s+we(?:'re|\s+are|\s+finish)\s+"
           r"late|finish\w*\s+late|delay\s+damages"),
    ("prebid", r"pre-?\s?bid|pre-?\s?proposal|site\s+visit|walk-?\s?through|"
               r"job\s?walk"),
    ("bid_date", r"bids?\s+(?:are\s+|is\s+)?(?:due|open\w*|received)|bid\s+"
                 r"(?:date|day|opening|deadline|time)|(?:when|where|what\s+"
                 r"time)\b.*\bbids?\b|due\s+date|(?:when|where)\s+(?:do|is|"
                 r"are)\s+(?:we|i|it|they)\s+(?:turn|submit|due)|submit\w*\s+"
                 r"(?:the\s+|our\s+)?bid|turn\s+in\s+(?:the\s+|our\s+)?bid"),
    ("bid_bond", r"bid\s+(?:bond|security|guarant\w+|deposit|surety)|"
                 r"(?:bond|security)\s+(?:with|for)\s+(?:the\s+|our\s+)?bid"),
    ("retainage", r"retain\w*|retention|held\s+back|hold\s?back|withh\w+"),
    ("builders_risk", r"builder['’]?s['’]?\s*risk|course\s+of\s+construction"
                      r"\s+insurance|property\s+insurance"),
    ("insurance", r"insurance|liability\s+limits?|coverage|\bcgl\b|"
                  r"umbrella|additional\s+insured"),
    ("allowances", r"allowances?"),
    ("alternates", r"alternates?"),
    ("unit_prices", r"unit\s+prices?|unit\s+price\s+(?:bid|schedule)"),
    ("bid_forms", r"bid\s+forms?|proposal\s+forms?|forms?\s+(?:do|to|that|"
                  r"go|we)\b.*\b(?:bid|submit|turn)|what\s+(?:forms|goes)\b"
                  r".*\bbid"),
    ("contract_time", r"contract\s+(?:time|duration|period|length)|\bduration"
                      r"\b|time\s+(?:of|for|to)\s+(?:complet|build|construct|"
                      r"perform|finish)|complet\w+\s+(?:time|date|deadline|"
                      r"period)|days?\s+(?:to|for|of|until|till)\s+(?:complet"
                      r"|finish|build)|(?:how\s+(?:long|many\s+days|much\s+"
                      r"time)|when)\b.*\b(?:build|finish|complet|construct|"
                      r"done|work|job|project|have)|substantial\w*\s+complet|"
                      r"final\s+completion|(?:calendar|working)\s+days|"
                      r"construction\s+(?:time|period|duration)|period\s+of\s+"
                      r"performance|project\s+(?:duration|length|deadline)|"
                      r"deadline|schedule\s+(?:length|duration)"),
)
_ASK = tuple((k, re.compile(rx, re.I)) for k, rx in _ASK)


def for_question(question):
    """The fact a question is about ("How many days do we have to
    finish?" -> contract_time), or None."""
    q = " ".join(str(question or "").lower().split())
    for key, rx in _ASK:
        if rx.search(q):
            return key
    return None


_EXPLICIT_TIME = re.compile(r"contract\s+time|duration|days|complet|finish|"
                            r"how\s+long|deadline", re.I)


def for_questions(question):
    """Every fact a question asks for, in the order asked ("Are there
    alternates or allowances?" -> both). [] when it is about none."""
    q = " ".join(str(question or "").lower().split())
    got = []
    for key, rx in _ASK:
        m = rx.search(q)
        if m:
            got.append((m.start(), key))
    keys = [k for _a, k in sorted(got)]
    if "builders_risk" in keys and "insurance" in keys:
        keys.remove("insurance")
    if "prebid" in keys and "bid_date" in keys and not re.search(
            r"bids?\s+(?:are\s+)?due|bid\s+(?:date|opening)", q):
        keys.remove("bid_date")
    if "contract_time" in keys and len(keys) > 1 and not \
            _EXPLICIT_TIME.search(q):
        keys.remove("contract_time")      # "when ... bids ..." is the date
    return keys


def spoken(fact):
    """The fact as one sentence to read or say aloud."""
    lab = fact["label"]
    if fact["status"] == MISSING:
        return f"{lab}: not in this book. {fact['where']}".strip()
    page = f" Page {fact['page'] + 1}." if fact["page"] is not None else ""
    return f"{lab}: {fact['answer']}{page}"
