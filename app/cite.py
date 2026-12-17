"""Cited source links (Dec 15, chief's request, Jon: "Do the bid prep").

Every line Bid Prep (and Find Bid Terms, the Spec Book Risk Scanner)
reads off a spec book says where it came from - the spec section, the
article heading above it, the page and the whole sentence - and carries
the sentence's boxes on the page, so a click opens the page with the
sentence highlighted. No Qt here: the desktop windows and the web build
(through webapi.py) share it.

    sentence(flat, a, b) -> (start, end)     the sentence around a match
    article(flat, a) -> "1.6 WARRANTY" or ""  the heading above it
    section_of(sections, page) -> section dict or None
    Words(page)                               the page's words, once
    words.locate(text) -> [[x0, y0, x1, y1]] one box per line, PDF points
                                             (unrotated page space)
    fingerprint(doc) -> str                  which book a result is for
    cite(rec, flat, page, words, sections)   fills a record in place
    mark(doc, page, rects, note) -> xref     "Mark it": a real highlight

The boxes are found from the sentence's words, not stored character
offsets, so a book that was re-saved or made searchable still finds its
passage; when the words aren't on the page any more, `rects` is empty
and the click opens the page only - never a wrong highlight.
"""
import hashlib
import re
from difflib import SequenceMatcher

SENTENCE_MAX = 360                      # characters: a long run-on clause
                                        # (a bid form's table) is cut
                                        # around the match
# a period that ends nothing: "No. 1", "Sec. 3", "Art. 4", "e.g."
_ABBR = {"no", "nos", "sec", "secs", "art", "para", "paras", "par", "inc",
         "co", "corp", "ltd", "st", "e.g", "i.e", "etc", "vs", "ft", "sq",
         "min", "max", "approx", "dept", "div", "fig", "ref", "mr", "mrs",
         "ms", "dr", "u.s", "jr", "sr", "ave", "blvd", "rd", "p", "pp",
         "vol", "ch", "subpara", "cl"}
WALL = "\u2029"         # a running header / footer taken out (bidprep:
                        # the page's text keeps its length, the sentence
                        # stops there)
_STOP = re.compile(r"[.!?](?=[\"”’)]?\s+[\"“(]?[A-Z0-9])|[.!?;](?=\s*$)|"
                   r"_{3,}\)?|"             # a form's blank ends its line
                   "\u2029|"                # a header / footer taken out
                   r"\bPage\s+\d+\s+of\s+\d+\b")   # a page footer
_HARD = re.compile("\u2029|_|Page", re.I)  # stops that aren't the
                                            # sentence's own end
# the section's own heading run into its first sentence on the page
_SEC_HEAD = re.compile(r"(?:SECTION|DOCUMENT)\s+\d{2}\s?\d{2}\s?\d{2}"
                       r"(?:\.\d+)?\s*[-–—:]?\s*[A-Z][A-Z0-9,&'’/()\- ]*?"
                       r"(?=\s+[A-Z][a-z]|\s+[A-Z]+:|\s*$)")
_UP_HEAD = re.compile(
    r"(?:(?<=\s)|^)((?:ARTICLE|SECTION|PART)\s+\d{1,2}(?:\.\d{1,2})?|"
    r"\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\s*[-–—:.]?\s*"
    r"([A-Z][A-Z0-9,&'’/()\- ]{2,70}?[A-Z)])(?=\s+(?:[A-Z]\.\s|[A-Z][a-z]|"
    r"\d\.\s)|\s*$)")
_TITLE_HEAD = re.compile(
    r"(?:(?<=\s)|^)(\d{1,2}\.\d{1,2})\s+((?:[A-Z][\w'’,&/-]*\s+){0,5}"
    r"[A-Z][\w'’&/-]*)(?=\s+[A-Z]\.\s)")


def _prose(t):
    """How many ordinary lower-case words: a sentence has several."""
    return sum(1 for w in re.findall(r"[A-Za-z]+", t)
               if w.islower() and len(w) > 1)


def flat(t):
    return " ".join(str(t or "").split())


def _ends_abbr(text, dot):
    """Whether the period at `dot` closes an abbreviation (or a one-letter
    list marker inside a sentence, "Paragraph A. above" is rare; "A." at
    a paragraph's start does end what came before)."""
    k = dot
    while k > 0 and (text[k - 1].isalnum() or text[k - 1] == "."):
        k -= 1
    w = text[k:dot].lower()
    return w in _ABBR


def sentence(text, a, b, most=SENTENCE_MAX):
    """The sentence (or numbered paragraph) that holds text[a:b], as
    (start, end) in `text` (flat: one space between words). A sentence
    longer than `most` is cut to `most` characters around the match, at
    whole words."""
    a, b = max(0, a), min(len(text), max(a, b))
    s = 0
    # (never an end position on the search: "$" would match there)
    for m in _STOP.finditer(text, max(0, a - 1200)):
        if m.end() > a:
            break
        if not _ends_abbr(text, m.start()):
            s = m.end()
    while s < len(text) and text[s] == " ":
        s += 1
    # a heading run into the sentence ("SECTION 00 72 00 - GENERAL
    # CONDITIONS", "ARTICLE 6 - BONDS AND INSURANCE"): left out
    s0 = s
    for _ in range(3):
        h = _SEC_HEAD.match(text, s) or _UP_HEAD.match(text, s)
        if not (h and h.end() <= a):
            break
        s = h.end()
        while s < len(text) and text[s] in " .:-–—":
            s += 1
    e = len(text)
    for m in _STOP.finditer(text, max(b - 1, s)):
        if m.start() > b + 1200:
            break
        if m.start() >= b - 1 and not _ends_abbr(text, m.start()):
            e = m.start() if _HARD.match(m.group()) else m.end()
            break
    # a heading that is the line's own subject ("6.03 COMMERCIAL GENERAL
    # LIABILITY General Aggregate $2,000,000"): kept, the rest alone
    # isn't a sentence (chief, Textile Court p180)
    if s != s0 and _prose(text[s:e]) < 3:
        s = s0
    # "...Wet Well Level c." - the next item's marker isn't this one's end
    if e - s > 4 and text[e - 1:e] == "." and text[e - 3:e - 2] == " " and \
            text[e - 2:e - 1].isalpha() and e < len(text):
        e -= 2
    while e > s and text[e - 1] == " ":
        e -= 1
    if e - s > most:
        room = max(0, most - (b - a))
        s2 = max(s, a - room // 2)
        e2 = min(e, s2 + max(most, b - a))
        s2 = max(s, min(s2, e2 - most))
        if s2 > s:
            sp = text.find(" ", s2)
            s2 = sp + 1 if 0 <= sp < a else s2
        if e2 < e:
            sp = text.rfind(" ", b, e2)
            e2 = sp if sp > b else e2
        s, e = s2, e2
    return s, e


def heading_at(text, pos):
    """Whether pos is inside a section's own heading ("SECTION 00 43 13 -
    BID SECURITY FORM"): a title, not something the book states."""
    for m in _SEC_HEAD.finditer(text, max(0, pos - 160)):
        if m.start() > pos:
            break
        if pos < m.end():
            return True
    return False


def quote(text, a, b, most=SENTENCE_MAX):
    """The sentence's words, with "..." where it was cut."""
    s, e = sentence(text, a, b, most)
    full_s, full_e = sentence(text, a, b, 10 ** 6)
    words = " ".join(text[s:e].replace(WALL, " ").split())
    return (("..." if s > full_s else "") + words +
            ("..." if e < full_e else ""))


def article(text, a):
    """The last article heading on the page before position a: "1.6
    WARRANTY", "4.05 Liquidated Damages", "ARTICLE 13 - COST OF THE
    WORK". "" when the page has none above it."""
    best = None
    for rx in (_UP_HEAD, _TITLE_HEAD):
        for m in rx.finditer(text):
            if m.end() > a:
                break
            if best is None or m.start() > best.start():
                best = m
    if best is None:
        return ""
    num, title = best.group(1), best.group(2).strip(" -")
    title = re.sub(r"\s+[A-Z]$", "", title)          # "WARRANTY A" (the
                                                     # next "A." taken)
    return f"{num} {title}".strip()


def section_of(sections, page):
    """The spec section (or front-end document) a page is in. `sections`
    is a list - the one that started last wins - or a function of the
    page (Bid Prep's own parts, where a section with no printed end is
    cut back where the next document starts: Textile Court's "00 69 00
    Contractor's Affidavit" ran on over 110 pages of the General and
    Supplementary Conditions, Dec 15)."""
    if callable(sections):
        return sections(page)
    best = None
    for s in sections or ():
        if s.get("start", 0) <= page <= s.get("end", -1):
            if best is None or s["start"] >= best["start"]:
                best = s
    return best


def _norm(w):
    return re.sub(r"[^\w$%]", "", w.lower())


class Words:
    """A page's words (PyMuPDF "words"), read once, for locating any
    number of sentences on it."""

    def __init__(self, page):
        try:
            ws = page.get_text("words")
        except Exception:                                 # noqa: BLE001
            ws = []
        self.words = [w for w in ws if _norm(w[4])]
        self.keys = [_norm(w[4]) for w in self.words]

    def locate(self, text):
        """The boxes of `text` on the page, one per printed line, in
        reading order: [[x0, y0, x1, y1]]. [] when it isn't there."""
        q = [_norm(w) for w in str(text or "").replace("...", " ").split()]
        q = [w for w in q if w]
        if not q or not self.keys:
            return []
        n = len(q)
        hit = None
        first = q[0]
        for i, k in enumerate(self.keys):         # the words, in order
            if k == first and self.keys[i:i + n] == q:
                hit = (i, i + n)
                break
        if hit is None:
            # a re-flowed or hyphenated page: the longest run of the
            # sentence's words that is on the page, if it's most of it
            sm = SequenceMatcher(None, self.keys, q, autojunk=False)
            blocks = [bl for bl in sm.get_matching_blocks() if bl.size]
            if not blocks:
                return []
            # neighbouring blocks close together are one passage
            runs, cur = [], [blocks[0]]
            for bl in blocks[1:]:
                last = cur[-1]
                if bl.a - (last.a + last.size) <= 3 and \
                        bl.b - (last.b + last.size) <= 3:
                    cur.append(bl)
                else:
                    runs.append(cur)
                    cur = [bl]
            runs.append(cur)
            best = max(runs, key=lambda r: sum(x.size for x in r))
            if sum(x.size for x in best) < max(3, 0.6 * n):
                return []
            hit = (best[0].a, best[-1].a + best[-1].size)
        return self._boxes(*hit)

    def _boxes(self, i, j):
        out, key = [], None
        for w in self.words[i:j]:
            k = (w[5], w[6])                      # block, line
            if out and k == key:
                r = out[-1]
                r[0], r[1] = min(r[0], w[0]), min(r[1], w[1])
                r[2], r[3] = max(r[2], w[2]), max(r[3], w[3])
            else:
                out.append([w[0], w[1], w[2], w[3]])
                key = k
        return [[round(x, 1) for x in r] for r in out]


def fingerprint(doc):
    """Which book a saved result belongs to: the page count and the
    words of the first and last pages (a re-save keeps it; another book
    doesn't share it)."""
    h = hashlib.sha1()
    n = getattr(doc, "page_count", 0) or 0
    h.update(str(n).encode())
    for i in sorted({0, 1, n // 2, n - 1}):
        if 0 <= i < n:
            try:
                h.update(flat(doc[i].get_text("text"))[:4000].encode(
                    "utf-8", "replace"))
            except Exception:                             # noqa: BLE001
                pass
    return h.hexdigest()[:20]


def cite(rec, text, a, b, sections=None, words=None):
    """Fill a found line's citation in place: rec["page"] is set already;
    text[a:b] is the match in the page's flat text. Adds "section" (the
    number and title), "article", "sentence" and "rects" (from `words`,
    a Words for the page; [] without it)."""
    p = rec["page"]
    s = section_of(sections, p)
    rec["section"] = " ".join(x for x in ((s or {}).get("number", ""),
                                          (s or {}).get("title", "")) if x)
    rec["article"] = article(text, a)
    rec["sentence"] = quote(text, a, b)
    rec["rects"] = words.locate(rec["sentence"]) if words is not None \
        else []
    return rec


def label(rec):
    """"Section 08 71 00 Door Hardware, 1.6 WARRANTY, page 212" - the
    citation in words, for lists, the packet and copied text."""
    bits = []
    if rec.get("section"):
        bits.append("Section " + rec["section"])
    elif rec.get("where"):
        bits.append(rec["where"])
    if rec.get("article") and rec["article"] not in (rec.get("section") or
                                                      ""):
        bits.append(rec["article"])
    if rec.get("page") is not None:
        bits.append(f"page {rec['page'] + 1}")
    return ", ".join(bits)


def show(win, doc, page, text):
    """Open `page` in the main window with `text` (a sentence or a quote
    with "..." ends) highlighted - the Find bar's own highlight - or just
    the page when the words aren't found on it. Returns the boxes."""
    rects = []
    try:
        if text and doc is not None and 0 <= page < doc.page_count:
            rects = Words(doc[page]).locate(text)
    except Exception:                                     # noqa: BLE001
        rects = []
    hit = getattr(win, "_show_hit", None)
    if rects and hit is not None:
        try:
            hit(page, rects[0], rects)
            return rects
        except Exception:                                 # noqa: BLE001
            pass
    go = getattr(win, "_go_page", None)
    if go is not None:
        go(page)
    return []


# ---- "Mark it": keep the highlight in the book ------------------------------
MARK_COLOR = (1.0, 0.86, 0.2)


def mark(doc, page, rects, note=""):
    """A real highlight annotation over the cited sentence, titled "Bid
    Prep" with the citation as its note. Returns the annotation's xref
    (None when there are no boxes)."""
    import fitz
    if not rects or not (0 <= page < doc.page_count):
        return None
    pg = doc[page]
    quads = [fitz.Rect(*r).quad for r in rects]
    an = pg.add_highlight_annot(quads=quads)
    an.set_colors(stroke=MARK_COLOR)
    an.set_info(title="Bid Prep", content=note or "")
    an.update()
    return an.xref
