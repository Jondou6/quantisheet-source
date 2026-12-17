"""Bid Prep (Dec 8, Roger): open the spec book (project manual) and get
the things an estimator hunts for on bid day in one place, each with
the pages it is on so a click opens the page:

    1. the bid forms           (00 41 00 Bid Form, 00 43 xx supplements,
                                00 45 xx affidavits / certifications)
    2. insurance requirements  (00 73 16, the insurance article of the
                                General / Supplementary Conditions)
    3. liquidated damages      (the amount per day, wherever stated)
    4. builder's risk          (who carries it, the deductible)
    5. allowances              (01 21 00)
    6. alternates              (01 23 00, the bid form's alternates)
    7. the table of contents made clickable: "03 30 00 Cast-in-Place
       Concrete" in the contents jumps to that section (real PDF links,
       so other PDF readers follow them too)
    8. unit prices             (01 22 00)

No AI and no guessing: every line is words found on a page, shown with
the page. What wasn't found is said plainly, and so are the pages that
couldn't be read (scans with no text), because "not found" on a scanned
page only means "not read". Addenda in the same file are named on the
hits found inside them, since an addendum can change any of these.

No Qt here: the desktop window (bidprep_ui.py) and the web, iPad and
iPhone version (webapi.py through web-bid.js) share it.

    read(doc, progress=None) -> report   (see read_pages)
    toc_links(doc, report=None) -> {"added", "pages", "entries",
                                    "unlinked"}
    remove_toc_links(doc, report=None) -> count
    text(report) -> plain text (copy / email)
    packet_pdf(doc, report, path, project="") -> path
"""
import re

from . import cite, specs, watchlist
from .dmoney import c2 as _c2

ITEMS = (("bid_forms", "Bid forms"),
         ("insurance", "Insurance requirements"),
         ("ld", "Liquidated damages"),
         ("builders_risk", "Builder's risk"),
         ("allowances", "Allowances"),
         ("alternates", "Alternates"),
         ("unit_prices", "Unit prices"))
LABEL = dict(ITEMS)
FOUND, MENTIONED, NOT_FOUND = "found", "mentioned", "not found"
NOT_READ = "not read"          # the pages weren't read: never "not found"
NO_TEXT_CHARS = 25                 # a page with less text than this is a
                                   # scan (or blank) - not read
MAX_MENTIONS = 60
PACKET_WATCH_PAGES = 12            # a watch list entry's pages carried in
                                   # the packet (it can be on dozens)

_MONEY = r"\$\s?\d[\d,]*(?:\.\d{1,2})?"

# ---- what each item's own place looks like ------------------------------
# Matched on the heading's words only, never on a standard MasterFormat
# number: in a real book 01 21 00 is "Preconstruction Conference" as
# often as "Allowances" (Dec 8 testing).
_SEC_TITLE = {
    "bid_forms": re.compile(
        r"\b(?:bid|proposal|tender)\s+(?:form|schedule|sheet)s?\b|"
        r"\bform\s+of\s+(?:bid|proposal|tender)\b|\bbid\s+summary\b|"
        r"\bbidder['’]?s?\s+proposal\b|\bbid\s+proposal\b|\bschedule\s+of\s+"
        r"(?:bid\s+)?(?:items|prices)\b|\bunit\s+price\s+schedule\b|"
        r"\bbid\s+breakdown\b|^\s*proposal\s*$", re.I),
    "insurance": re.compile(r"\binsurance\b", re.I),
    "builders_risk": re.compile(r"builder['’]?s['’]?\s*risk", re.I),
    "allowances": re.compile(r"\ballowances?\b", re.I),
    "alternates": re.compile(r"\balternates?\b|\balternate\s+bids?\b", re.I),
    "unit_prices": re.compile(r"\bunit\s+prices?\b|\bunit\s+price\s+work\b|"
                              r"\bmeasurement\s+and\s+(?:basis\s+(?:for|of)"
                              r"\s+)?payment\b|\bbasis\s+(?:for|of)\s+"
                              r"payment\b", re.I),
}
# forms that go in with the bid but are not the bid form itself
_WITH_BID = re.compile(
    r"\bbid\s+(?:bond|security|guarant\w+)\b|\bnon[\s-]*collusi\w*|"
    r"\bbidder['’]?s?\s+(?:qualification|statement|certification|"
    r"questionnaire|declaration|checklist)\w*|\bqualifications?\s+"
    r"statement\b|\b(?:list|listing)\s+of\s+(?:proposed\s+)?"
    r"subcontractors\b|\bsubcontractor\s+list\b|\bdebarment\b|"
    r"\bdrug[\s-]*free\b|\be[\s-]*verify\b|\biran\b|\bbuy\s+american\b|"
    r"\bnon[\s-]*segregated\b|\bstatement\s+of\s+(?:the\s+)?(?:bidder['’]?s?\s+)?"
    r"qualifications?\b|\blobbying\b|"
    # the bid form's supplements (MasterSpec 00 43 xx): "Allowance Form",
    # "Alternates Form", "Unit Prices Form", "Bid Form Supplement"
    r"^\s*(?:allowances?|alternates?|unit\s+prices?)\s+forms?\s*$|"
    r"\bbid\s+form\s+supplements?\b|\bbid\s+submittal\s+checklist\b",
    re.I)
# forms used after the bid: their questions and blanks ("Is proposed change
# an alternate bid?" on a Change Order form) are not the bid's terms
_AFTER = re.compile(
    r"\b(?:contract\s+)?change\s+order\b(?!s)|\bwork\s+change\s+directive\b|"
    r"\bfield\s+order\b|\brequest\s+for\s+information\b|\bnotice\s+of\s+"
    r"(?:intent\s+to\s+)?award\b|\bnotice\s+to\s+proceed\b|\bapplication\s+"
    r"for\s+payment\b|\bpayment\s+application\b|\bcertificate\s+of\s+"
    r"substantial\s+completion\b|\bnotice\s+of\s+acceptability\b|"
    r"\bcontractor['’]?s?\s+affidavit\b|\brelease\s+of\s+liens?\b|\blien\s+"
    r"waiver\b", re.I)
# never a bid form, whatever else the title says: what the bidder reads,
# and forms used after award (testing: Instructions to Bidders, Notice of
# Award, Contractor's Affidavit)
_NOT_BIDFORM = re.compile(
    r"instructions?|advertisement|invitation|notice|information\s+(?:for|"
    r"to)\s+bidders|contractor['’]?s?\s+affidavit|affidavit\s+of\s+"
    r"(?:payment|release|debts)|substantial\s+completion|final\s+"
    r"completion|payment|change\s+order|work\s+change|field\s+order|"
    r"agreement|performance\s+bond|payment\s+bond|lien|release|warrant|"
    r"submittal|general\s+conditions|supplementary|supplemental|"
    r"request\s+for\s+proposal|proposal\s+request|insurance|"
    r"acceptability|contents|index", re.I)
# a heading on a page (a numbered article, a capitals line): where an
# item's words are the subject - "13.02 Allowances", "35. Stated
# Allowances", "ARTICLE 13-COST OF THE WORK; ALLOWANCES; UNIT PRICE WORK",
# "4.05 Liquidated Damages", "1.4 SCHEDULE OF ALTERNATES"
_HEAD_WORDS = {
    "insurance": re.compile(r"\binsurance\b", re.I),
    "ld": re.compile(r"\bliquidated\s+damages?\b", re.I),
    "builders_risk": re.compile(r"builder['’]?s['’]?\s*risk|\bproperty\s+"
                                r"insurance\b", re.I),
    "allowances": re.compile(r"\ballowances?\b", re.I),
    "alternates": re.compile(r"\balternates?\b|\balternate\s+bids?\b", re.I),
    "unit_prices": re.compile(r"\bunit\s+prices?\b|\bunit\s+price\s+work\b|"
                              r"\bmeasurement\s+and\s+payment\b", re.I),
}
_NO_PAY = re.compile(r"\bno\s+(?:(?:separate|direct|additional|specific|"
                     r"measurement)\s+(?:(?:or|and|nor)\s+)?)+payment|\bnot\s+(?:be\s+)?"
                     r"(?:measured|paid)\s+(?:or\s+paid\s+)?(?:for\s+)?"
                     r"separately|\bnot\s+(?:be\s+)?paid\s+for\s+(?:directly|"
                     r"separately)|\bincidental\s+to\b|\bnot\s+used\b|"
                     r"\bnot\s+applicable\b|\bsubsidiary\s+to\b", re.I)
_MP = re.compile(r"\bmeasurement\s+and\s+|\bbasis\s+(?:for|of)\s+payment",
                 re.I)
_NUM_HEAD = re.compile(r"^\s*(?:ARTICLE\s+\d+[\s.:—–-]*|\d{1,3}(?:\.\d{1,3})*"
                       r"\.?\s+|[A-Z]\.\s+|PART\s+\d\s*[-–—]\s*)", re.I)
MAX_HEADINGS = 15
# a bid form page's own heading (bidform_xl.HEAD, and the civil "Bid
# Summary" sheet - Metropolitan, Dec 4)
_FORM_HEAD = re.compile(r"\bbid\s+summary\b|\bbid\s+proposal\b|\bproposal\s+"
                        r"to\b|\bbidder['’]?s?\s+proposal\b", re.I)

# ---- words anywhere in the book ----------------------------------------
_MENTION = {
    "bid_forms": re.compile(r"\b(?:bid|proposal)\s+form\b|\bform\s+of\s+"
                            r"(?:bid|proposal)\b", re.I),
    "insurance": re.compile(r"\binsurance\s+(?:requirements|coverage|"
                            r"limits?)\b|\bcommercial\s+general\s+"
                            r"liability\b|\bcertificates?\s+of\s+"
                            r"insurance\b|\bumbrella\b|\bworkers['’]?\s+"
                            r"compensation\b|\badditional\s+insured\b",
                            re.I),
    "ld": re.compile(r"\bliquidated\s+damages?\b", re.I),
    "builders_risk": re.compile(r"builder['’]?s['’]?\s*risk|\binstallation\s+"
                                r"floater\b|\bproperty\s+insurance\b", re.I),
    "allowances": re.compile(r"\ballowances\b|\b(?:cash|contingency|"
                             r"lump[\s-]*sum|quantity|owner['’]?s?|stated|"
                             r"specified)\s+allowances?\b|"
                             r"\ballowances?\s+(?:no\.?|number|#|item)\s*\w|"
                             r"\ballowance\b[^.]{0,80}?" + _MONEY + "|" +
                             _MONEY + r"[^.]{0,40}?\ballowance\b", re.I),
    # "alternates" as a noun (not "an alternate method"): the plural, an
    # add / deduct / bid alternate, a lettered or numbered one
    "alternates": re.compile(r"\balternates\b|\b(?:add(?:itive)?|"
                             r"deduct(?:ive)?|bid|each|optional|selected|"
                             r"accepted)\s+alternates?\b|\balternate\s+"
                             r"(?:no\.?|number|#|item|bid|price)s?\b|"
                             r"\balternate\s+(?-i:[A-Z]|\d{1,2})\b|\balternate(?=\s*,\s*"
                             r"(?:and\s+)?(?:adjustment|unit|allowance|bid))",
                             re.I),
    "unit_prices": re.compile(r"\bunit\s+prices?\b", re.I),
}

# ---- the values read off the pages ------------------------------------
_PER_DAY = re.compile(r"(" + _MONEY + r"(?:\s*\([^)]{0,60}\))?)\)?\s*(?:per|for"
                      r"\s+each(?:\s+and\s+every)?|each|a|every)\s+((?:(?:"
                      r"calendar|working|consecutive|business)\s+)*(?:day|"
                      r"week))", re.I)
LD_WINDOW = 900                    # how far after "liquidated damages" an
                                   # amount per day is read as one
# the federal overtime clause's per-worker penalty is not the project's
# liquidated damages (bidterms.py, Nov 21); nor is an early-finish bonus
_LD_NOT = re.compile(r"laborer|mechanic|overtime|Contract\s+Work\s+Hours",
                     re.I)
_LD_BONUS = re.compile(r"\bbonus\b|\bincentive\b|\bearly\s+completion\b",
                       re.I)
_LD_WHAT = re.compile(r"(substantial\s+completion|final\s+completion|"
                      r"ready\s+for\s+final\s+payment|final\s+payment|"
                      r"milestone\s*\w*)", re.I)
_INS_LIMIT = re.compile(r"(" + _MONEY + r"(?:\s*(?:million|M)\b)?)\s*((?:per|"
                        r"each)\s+(?:occurrence|claim|accident|person|"
                        r"employee)|(?:general\s+|products\s*[-/]?\s*"
                        r"completed\s+operations\s+)?aggregate)|\b("
                        r"general\s+aggregate|"
                        r"each\s+(?:occurrence|accident|person|employee|claim)|"
                        r"policy\s+limit(?=\s*[:–-]?\s*\$)|any\s+one\s+(?:accident|occurrence|"
                        r"person|claim)(?:\s+or\s+loss)?|aggregate)"
                        r"[^$.]{0,40}?(" + _MONEY +
                        r"(?:\s*(?:million|M)\b)?)", re.I)
_INS_COVER = re.compile(
    r"\b((?:business\s+|comprehensive\s+)?auto(?:mobile)?(?:\s+liability)?|"
    r"workers['’]?\s+compensation|employer['’]?s['’]?\s+liability|owner['’]?s['’]?\s+"
    r"(?:and\s+contractor['’]?s['’]?\s+)?protective(?:\s+liability)?|"
    r"railroad\s+protective(?:\s+liability)?|professional\s+liability|"
    r"pollution(?:\s+liability)?|umbrella(?:\s+liability)?|excess\s+liability|"
    r"(?:commercial\s+)?general\s+liability|combined\s+single\s+limit)\b"
    r"[^$.;]{0,80}?(" + _MONEY + r"(?:\s*(?:million|M)\b)?)", re.I)
# the coverage an amount is under, the nearest named before it
_COVER_NAME = re.compile(
    r"\b(?:(?:business\s+|comprehensive\s+)?auto(?:mobile)?\s+liability|"
    r"workers['’]?\s+compensation|employer['’]?s['’]?\s+liability|"
    r"owner['’]?s['’]?\s+(?:and\s+contractor['’]?s['’]?\s+)?protective(?:\s+"
    r"liability)?|railroad\s+protective(?:\s+liability)?|professional\s+"
    r"liability|pollution\s+liability|(?:umbrella|excess)(?:\s+or\s+"
    r"(?:umbrella|excess))?\s+liability|(?:commercial\s+)?general\s+"
    r"liability)\b", re.I)
_SUB_LIMIT = re.compile(r"\beach\b|\bper\b|\bany\s+one\b|aggregate|disease|"
                        r"policy\s+limit|bodily|property\s+damage", re.I)
_INS_WORD = re.compile(r"\binsurance\b|\bliability\b|\bcoverage\b", re.I)
_BR_STRONG = re.compile(r"builder['’]?s['’]?\s*risk", re.I)
_BR_WHO = re.compile(r"\b(owner|contractor)\s+(?:shall|will|must)\s+"
                     r"(?:purchase|provide|procure|obtain|maintain|carry|"
                     r"furnish)[^.]{0,200}?builder['’]?s['’]?\s*risk", re.I)
_DEDUCT = re.compile(r"deductible[^.]{0,80}?(" + _MONEY + r")", re.I)
_NUMBERED = {
    "alternates": re.compile(
        r"\b(?:(add(?:itive)?|deduct(?:ive)?|bid)\s+)?alternate\s+(?:(?:no\.?"
        r"\s*|number\s+|#\s*|item\s+)([A-Z]?\d{1,2}[A-Z]?|[A-Z])|"
        r"((?-i:[A-Z])|[A-Z]?\d{1,2}[A-Z]?))\b(?![,.]\d)"
        r"\s*(?:\([^)]{0,30}\))?\s*(?:[-–—:.]\s*(.{4,160}?)(?=\s+(?:add(?:"
        r"itive)?\s+|deduct(?:ive)?\s+|bid\s+)?alternates?\s+(?:no\.?\s*|"
        r"number|#|(?-i:[A-Z])\b)|(?<=[a-z\)])\.\s|$)|(\[?add\]?\s*\[?\s*"
        r"(?:or\s*)?deduct\]?\s*\$|\$))", re.I),
    "unit_prices": re.compile(
        r"\bunit\s+price\s+(?:item\s+)?(?:no\.?\s*|number\s+|#\s*)(\d{1,3}"
        r"[A-Z]?)\b\s*[-–—:.]\s*(.{4,160}?)(?=\s+unit\s+price\s+(?:item\s+)?"
        r"(?:no\.?|number|#)|(?<=[a-z\)])\.\s|$)", re.I),
    "allowances": re.compile(
        r"\ballowances?\s+(?:no\.?\s*|number\s+|#\s*|item\s+)(\d{1,3}[A-Z]?)"
        r"\b\s*[-–—:.]\s*(.{4,200}?)(?=\s+allowances?\s+(?:no\.?|number|#|"
        r"item)|(?<=[a-z\)\d])\.\s|$)", re.I),
}
# "the lowest base bid plus any selected alternates" - the award
_ALT_AWARD = re.compile(r"\blow(?:est)?\s+(?:responsible\s+)?(?:total\s+)?base\s+"
                        r"bid\s+(?:plus|"
                        r"and|with|together\s+with)\s+(?:any|the|all|such)?\s*"
                        r"(?:selected|accepted|additive|deductive|chosen)?\s*"
                        r"alternates?(?:\s+(?:selected|accepted|chosen))?\b",
                        re.I)
_ALLOW_AMT = re.compile(r"\b(?:include|carry|provide|allow)\w*\b[^.]{0,120}?"
                        r"(" + _MONEY + r")[^.]{0,120}?\ballowance\b|"
                        r"\ballowance\b[^.]{0,160}?(" + _MONEY + r")",
                        re.I)
_ADDENDUM = re.compile(r"^\s*ADDENDUM\s*(?:NO\.?|NUMBER|#)?\s*(\d{1,2}|[A-Z]"
                       r"{1,4})\b", re.I)
_TOC_WORDS = re.compile(r"\b(?:table\s+of\s+contents|contents|index\s+of\s+"
                        r"(?:specifications|sections|documents))\b", re.I)


def _flat(t):
    return " ".join(str(t or "").split())


def _snip(text, m, pad=80):
    a, b = max(0, m.start() - pad), min(len(text), m.end() + pad)
    # whole words at the ends
    if a:
        sp = text.find(" ", a)
        a = sp + 1 if 0 <= sp < m.start() else a
    if b < len(text):
        sp = text.rfind(" ", m.end(), b)
        b = sp if sp > m.end() else b
    return ("..." if a else "") + text[a:b].strip() + \
        ("..." if b < len(text) else "")


def _digits(number):
    """'03 30 00' / '033000' / '03300' (1995) / '03 30 00.13' -> the
    6 (or 8) digit key the table of contents and the sections share."""
    d = re.sub(r"\D", "", str(number or ""))
    if len(d) == 5:
        d = d + "0"                      # 03300 -> 033000 (specs.py)
    return d


def _runs(pages):
    """[1, 2, 3, 7] -> [(1, 3), (7, 7)]"""
    out = []
    for p in sorted(set(pages)):
        if out and p == out[-1][1] + 1:
            out[-1] = (out[-1][0], p)
        else:
            out.append((p, p))
    return out


def page_range(a, b):
    """Pages for people: 'page 5' / 'pages 5-9' (0-based in)."""
    return f"page {a + 1}" if a == b else f"pages {a + 1}-{b + 1}"


# ---- reading the pages --------------------------------------------------
def _rows(page):
    """The page's lines as rows across the page (a contents page prints
    the number, the title and the page in separate columns): [{"y": top
    as a fraction of the height, "text", "rect": (x0, y0, x1, y1)}],
    top to bottom."""
    h = page.rect.height or 1
    lines = []
    for b in page.get_text("dict").get("blocks", []):
        for ln in b.get("lines", []):
            t = "".join(s.get("text", "") for s in ln.get("spans", []))
            if t.strip():
                lines.append((tuple(ln["bbox"]), t.strip()))
    lines.sort(key=lambda x: ((x[0][1] + x[0][3]) / 2, x[0][0]))
    rows = []
    for bb, t in lines:
        cy, hh = (bb[1] + bb[3]) / 2, max(1.0, bb[3] - bb[1])
        for r in rows[-3:]:
            rb = r["rect"]
            if abs((rb[1] + rb[3]) / 2 - cy) <= 0.45 * max(hh, rb[3] - rb[1]):
                r["parts"].append((bb, t))
                r["rect"] = (min(rb[0], bb[0]), min(rb[1], bb[1]),
                             max(rb[2], bb[2]), max(rb[3], bb[3]))
                break
        else:
            rows.append({"rect": bb, "parts": [(bb, t)]})
    out = []
    for r in rows:
        parts = sorted(r["parts"], key=lambda p: p[0][0])
        out.append({"y": r["rect"][1] / h, "rect": r["rect"],
                    "text": " ".join(t for _b, t in parts),
                    "first": parts[0][1]})
    out.sort(key=lambda r: (r["y"], r["rect"][0]))
    return out


def _spec_lines(page):
    """specs.find_sections' own page lines (kept separate from the rows:
    the section reader was tuned on them)."""
    return specs._page_lines(page)


def read(doc, progress=None, watch=None):
    """Read the open spec book. `progress(i, n)` may return False to
    stop. See read_pages for the report. A PDF locked with an owner
    password only (Word's "restrict editing" - seen on a real manual)
    is read: no password is needed to read it. One that needs a password
    to open says so as an error, never as "not found"."""
    texts, lines, rows, pics = [], [], [], []
    try:
        if getattr(doc, "needs_pass", False):
            doc.authenticate("")
    except Exception:                                     # noqa: BLE001
        pass
    n = doc.page_count
    if getattr(doc, "needs_pass", False) or (getattr(doc, "is_encrypted",
                                                     False) and not n):
        rep = read_pages([], [], [], [], expected=max(n, 1), watch=watch)
        rep["error"] = ("This PDF is locked with a password, so QuantiSheet "
                        "couldn't read it. Nothing below was checked. Open "
                        "it with its password and save an unlocked copy, "
                        "then run Bid Prep on that.")
        return rep
    for i in range(n):
        if progress and progress(i, n) is False:
            break
        try:
            pg = doc[i]
            texts.append(pg.get_text("text") or "")
            lines.append(_spec_lines(pg))
            rows.append(_rows(pg))
            pics.append(bool(pg.get_images(full=False)))
        except Exception:                                 # noqa: BLE001
            texts.append("")
            lines.append([])
            rows.append([])
            pics.append(True)                # couldn't read it: say so
    rep = read_pages(texts, lines, rows, pics, expected=n, watch=watch)
    add_boxes(doc, rep)
    rep["book"] = cite.fingerprint(doc)
    return rep


def add_boxes(doc, report):
    """Each cited line's boxes on its page (the sentence's words found
    on the page), so a click highlights it. Each page's words are read
    once, and only the pages something was cited on."""
    pages = {}
    for it in report.get("items", []):
        for rec in it["values"] + it["mentions"]:
            p = rec.get("page")
            if p is None or not rec.get("sentence") or \
                    not (0 <= p < doc.page_count):
                continue
            if p not in pages:
                pages[p] = cite.Words(doc[p])
            rec["rects"] = pages[p].locate(rec["sentence"])
    return report


def read_pages(texts, lines, rows=None, pictures=None, expected=None,
               watch=None, facts=True):
    """The report, from each page's text, specs-style lines [(y, text)]
    and rows (for the table of contents; None leaves it out):

    {"pages": n, "no_text": [page, ...], "sections": [...],
     "docs": [{"title", "start", "end"}], "addenda": [...],
     "toc": {"pages": [...], "entries": [{page, rect, number, title,
             target, how}], "unlinked": [...]},
     "error": "" or why nothing (or not everything) was read,
     "items": [{"key", "label", "status", "summary",
                "sections": [{"number", "title", "start", "end",
                              "where", "how"}],
                "values": [{"text", "page", "where", "quote"}],
                "mentions": [{"page", "where", "quote"}]}]}

    `pictures`: whether each page has an image - a page with next to no
    text and a picture is a scan that wasn't read; one with neither is
    just blank (None counts every near-empty page as a scan).
    `expected`: the PDF's page count; fewer pages read is an error.
    Pages are 0-based."""
    n = len(texts)
    flat = [_flat(t) for t in texts]
    no_text = [i for i, t in enumerate(flat) if len(t) < NO_TEXT_CHARS and
               (pictures is None or i >= len(pictures) or pictures[i])]
    try:
        sections = specs.sections_in(lines, n) if n else []
    except Exception:                                     # noqa: BLE001
        sections = []
    docs = _docs(lines, sections, n)
    parts = _parts(sections, docs)
    # the section list says where each section really ends too: the cut
    # back "00 69 00" is pp93 only, not pp92-201 (chief, Textile Court)
    cut = {(pt["number"], pt["start"]): pt["end"] for pt in parts
           if pt["how"] == "section"}
    sections = [dict(s, end=cut.get((s["number"], s["start"]), s["end"]))
                for s in sections]
    part_of = {}
    for pt in parts:
        for p in range(pt["start"], min(pt["end"], n - 1) + 1):
            part_of.setdefault(p, pt)
    toc = _toc(rows, sections, flat, docs, lines) if rows is not None else \
        {"pages": [], "entries": [], "unlinked": []}
    toc_pages = set(toc["pages"])
    scans = _scan_runs(no_text, toc)
    after = set()
    for p in range(n):
        pt = part_of.get(p)
        if pt and _AFTER.search(pt["title"] or ""):
            after.add(p)
        elif p < len(lines) and _page_title(lines[p], _AFTER) and not (
                pt and pt["end"] - pt["start"] > 12 and
                re.search(r"conditions", pt["title"] or "", re.I)):
            after.add(p)              # a form's own title, not an article
                                      # heading inside the conditions
    addenda = _addenda(lines)
    add_of = {}
    for a in addenda:
        for p in range(a["start"], a["end"] + 1):
            add_of[p] = a["label"]

    bare = _without_running(flat, lines)

    def part_at(p):
        """The part a cited line is in (the shortest: the most exact)."""
        return part_of.get(p)

    def where(p):
        pt = part_of.get(p)
        w = pt["name"] if pt else ""
        if p in add_of:
            w = (add_of[p] + (" - " + w if w else "")).strip()
        if p in toc_pages:
            w = "Table of contents"
        return w

    items = []
    for key, label in ITEMS:
        it = {"key": key, "label": label, "sections": [], "values": [],
              "mentions": []}
        own = set()
        for pt in _own_parts(key, parts):
            if set(range(pt["start"], pt["end"] + 1)) <= toc_pages or \
                    pt["start"] in after:
                continue
            if key == "unit_prices" and _MP.search(pt["title"] or "") and \
                    not re.search(r"unit\s+price", " ".join(
                        flat[pt["start"]:pt["end"] + 1]), re.I):
                continue              # pays nothing by the unit
            it["sections"].append({"number": pt["number"],
                                   "title": pt["title"],
                                   "start": pt["start"], "end": pt["end"],
                                   "how": pt.get("how", "")})
            own.update(range(pt["start"], pt["end"] + 1))
        if key == "bid_forms":
            _bid_form_pages(it, lines, flat, own, toc_pages | after,
                            part_of)
            _with_bid(it, parts, toc_pages, lines, after)
        if key == "insurance":
            _conditions_article(it, lines, sections, own)
        for s in it["sections"]:
            own.update(range(s["start"], s["end"] + 1))
        heads = _headings(key, lines, own, toc_pages | after, part_of, flat)
        it["sections"].extend(heads)
        near = set(own)
        for h in heads:
            near.update((h["start"], h["start"] + 1))
        _values(it, key, flat, near, toc_pages | after, where)
        rx = _MENTION[key]
        valued = {v["page"] for v in it["values"]}
        valued.update(h["start"] for h in heads)
        for p, t in enumerate(flat):
            if p in own or p in toc_pages or p in valued or p in after:
                continue
            m = rx.search(t)
            if m:
                it["mentions"].append({"page": p, "where": where(p),
                                       "quote": _snip(t, m),
                                       "at": [m.start(), m.end()]})
        it["mentions_total"] = len(it["mentions"])
        it["mentions"] = it["mentions"][:MAX_MENTIONS]
        for s in it["sections"]:
            w = add_of.get(s["start"], "")
            if s.get("how") == "heading" and not w:
                w = where(s["start"])
            s["where"] = s.get("where") or w
        for rec in it["values"] + it["mentions"]:
            a, b = rec.get("at") or (0, 0)
            cite.cite(rec, bare[rec["page"]], a, b, part_at)
        _status(it, n, no_text)
        it["headline"] = _headline(it)
        it["advice"] = _advice(it, parts, no_text)
        items.append(it)
    watch_items = watchlist.run(watch or (), bare, part_at, where,
                                toc_pages, no_text, n)
    items.extend(watch_items)
    rep = {"pages": n, "no_text": no_text, "sections": sections,
           "docs": [{"title": d["title"], "start": d["start"],
                     "end": d["end"]} for d in docs],
           "addenda": addenda, "toc": toc, "items": items,
           "warning": _scan_warning(n, no_text, scans), "error": "",
           "scans": scans,
           "where": [where(p) for p in range(n)],
           "parts": [{"number": pt.get("number", ""),
                      "title": pt.get("title", ""),
                      "name": pt.get("name", ""), "start": pt["start"],
                      "end": pt["end"], "how": pt.get("how", "")}
                     for pt in parts]}
    exp = n if expected is None else expected
    if n == 0 or n < exp:
        rep["error"] = (
            f"QuantiSheet read {n} of {exp} page(s) of this PDF. Nothing "
            "below can be trusted as \"not found\": the pages weren't read."
            if n else "QuantiSheet couldn't read any page of this PDF. "
            "Nothing below was checked - this is not \"not found\".")
    if rep["error"]:
        for it in items:
            if it["status"] == NOT_FOUND:
                it["status"] = NOT_READ
                it["summary"] = ("NOT READ: the pages weren't read, so this "
                                 "wasn't checked.")
                it["advice"] = []
    if facts:
        # the twelve bid facts (bidfacts.py), read from these same pages:
        # the window, the web, the packet and Ask the Project all show them
        from . import bidfacts
        rep["facts"] = bidfacts.facts(texts, rep)
    return rep


def _scan_runs(no_text, toc):
    """The scanned pages as runs, each named from the contents page when
    it can be: [{"start", "end", "name", "number"}]. A section the
    contents lists between the last one found before the run and the
    first one found after it is what was scanned ("02 10 00 Geotechnical
    Report" bound in as pictures): it is given the run as its page, so
    the contents no longer calls it "not in this file"."""
    out = []
    ent = toc.get("entries") or []
    for a, b in _runs(no_text):
        run = {"start": a, "end": b, "name": "", "number": ""}
        lo = [i for i, e in enumerate(ent)
              if e.get("target") is not None and e["target"] < a]
        hi = [i for i, e in enumerate(ent)
              if e.get("target") is not None and e["target"] > b]
        i0 = max(lo, key=lambda i: ent[i]["target"]) if lo else -1
        i1 = min(hi, key=lambda i: ent[i]["target"]) if hi else len(ent)
        if lo and hi and i0 < i1:      # found sections on both sides
            gone = [e for e in ent[i0 + 1:i1] if e.get("target") is None]
            if gone and len(gone) <= max(3, b - a + 1):
                for e in gone:
                    e["scan"] = [a, b]
                if len(gone) == 1:
                    gone[0]["target"], gone[0]["how"] = a, "scanned"
                first = gone[0]
                run["number"] = first.get("number") or ""
                run["name"] = (f"{first.get('number') or ''} " + " ".join(
                    w if w.isupper() and len(w) < 4 else w.capitalize()
                    for w in (first.get("title") or "").split())).strip()
                if len(gone) > 1:
                    run["name"] += f" and {len(gone) - 1} more"
        out.append(run)
    if any(r["name"] for r in out):
        toc["unlinked"] = [e for e in ent if e.get("target") is None]
    return out


def _scan_warning(n, no_text, scans=()):
    if not no_text:
        return ""
    named = {(r["start"], r["end"]): r["name"] for r in scans if r["name"]}
    if named and len(no_text) < n:
        runs = "; ".join(
            page_range(a, b) + (": " + named[(a, b)] if (a, b) in named
                                else "")
            for a, b in _runs(no_text)[:8])
        more = "..." if len(_runs(no_text)) > 8 else ""
        return (f"{len(no_text)} of {n} pages have no text QuantiSheet can "
                f"read (scanned: {runs}{more}). Anything on those pages is "
                "not found below. Make them searchable (OCR, Document > "
                "Make Searchable on Windows) and run Bid Prep again, or "
                "read them yourself.")
    if len(no_text) >= n:
        return ("None of this PDF's pages has text QuantiSheet can read: it "
                "is a scan. Nothing below was read. Make it searchable "
                "(OCR, Document > Make Searchable on Windows) and run Bid "
                "Prep again.")
    runs = ", ".join(page_range(a, b) for a, b in _runs(no_text)[:8])
    more = "..." if len(_runs(no_text)) > 8 else ""
    return (f"{len(no_text)} of {n} pages have no text QuantiSheet can read "
            f"(scanned: {runs}{more}). Anything on those pages is not found "
            "below. Make them searchable (OCR, Document > Make Searchable "
            "on Windows) and run Bid Prep again, or read them yourself.")


# ---- the parts of the book: sections and documents ----------------------
_HEAD_JUNK = re.compile(r"^(?:EJCDC|AIA|ConsensusDocs|DBIA)\S*\s+(?:Document"
                        r"\s+)?[A-Z]?-?\d+[\w.-]*\s*[,:–—-]?\s*", re.I)


_FOOT_JUNK = re.compile(r"copyright|all\s+rights\s+reserved|^\s*(?:page\s*)?#"
                        r"(?:\s*(?:of|/)\s*#)?\s*$|^\W*$", re.I)


def _norm_key(t):
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", t.strip().lower()))


def _header_key(ln):
    """A page's running title: its footer line (the EJCDC front end prints
    "EJCDC C-410, Bid Form for Construction Contract." at the foot of
    every page) or else its first line near the top, numbers taken out
    (page 3 of 8, the date) so the pages of one document match."""
    for y, t in reversed(ln[-6:]):
        if y < 0.85:
            break
    foot = [(y, t) for y, t in ln[-6:] if y >= 0.85]
    for y, t in foot:
        k = _norm_key(t)
        if _FOOT_JUNK.search(k) or len(re.sub(r"[^a-z]", "", k)) < 6:
            continue
        return k, t.strip()
    for y, t in ln[:3]:
        if y > 0.12:
            break
        k = _norm_key(t)
        if len(re.sub(r"[^a-z]", "", k)) >= 4:
            return k, t.strip()
    return None, ""


def _running_keys(ln, where=None):
    """Every line that could be a running header or footer, normalized
    (left out of the headings). `where`: "top" or "foot" only."""
    out = set()
    for y, t in ln:
        if (y <= 0.12 and where != "foot") or (y >= 0.85 and where != "top"):
            out.add(_norm_key(t))
    return out


_PAGE_NO = re.compile(r"^(?:page\s*)?#(?:\s*(?:of|/)\s*#)?$|"
                      r"^(?:section\s+)?#(?:[ .]#){1,3}\s*[-–—]\s*#$|"
                      r"^#\s*[-–—]\s*#$")


def _without_running(flat, lines):
    """Each page's flat text with its running headers and footers (a top
    or foot line the next or last page prints too, numbers aside, and the
    page numbers: "Page 7 of 15", "00 72 00 - 7") blanked out - the same
    length, so the places found in the text still point at the same
    words, with cite.WALL where each was: a cited sentence stops there
    and never carries "Page 7 of 15 ARTICLE 6..." (chief, Textile Court,
    Dec 15)."""
    out = []
    for p, t in enumerate(flat):
        ln = lines[p] if p < len(lines) else []
        # a header repeats at the top, a footer at the foot: words at
        # this page's foot that the next page prints at its top are a
        # table carried over, not a running line ("Commercial General
        # Liability", Textile Court p180/181, chief Dec 15)
        # - and a running line is on two other pages of the five around
        # this one (one other page is a table's heading carried over)
        from collections import Counter
        c_top, c_foot = Counter(), Counter()
        for q in (p - 2, p - 1, p + 1, p + 2):
            if 0 <= q < len(lines):
                c_top.update(_running_keys(lines[q], "top"))
                c_foot.update(_running_keys(lines[q], "foot"))
        keys_top = {k for k, v in c_top.items() if v >= 2}
        keys_foot = {k for k, v in c_foot.items() if v >= 2}
        spans = []
        for y, raw in ln:
            if 0.12 < y < 0.85:
                continue
            k = _norm_key(raw)
            top = y <= 0.12
            if not (k in (keys_top if top else keys_foot) or
                    _PAGE_NO.match(k)):
                continue
            f = " ".join(str(raw).split())
            i = t.find(f) if y <= 0.12 else t.rfind(f)
            if f and i >= 0:
                spans.append((i, i + len(f)))
        if spans:
            c = list(t)
            for i, j in spans:
                c[i] = cite.WALL
                for k in range(i + 1, j):
                    c[k] = " "
            t = "".join(c)
        out.append(t)
    return out


def _doc_title(raw):
    t = _HEAD_JUNK.sub("", raw).strip(" .,;:-–—")
    t = re.sub(r"\s*\((?:page|pg\.?)\s*\d.*$", "", t, flags=re.I)
    return t[:120]


def _cands(ln):
    """{normalized: as printed} of the lines that could be a running
    title: near the top or the foot, not the copyright or page number."""
    out = {}
    for y, t in ln:
        if 0.12 < y < 0.85:
            continue
        k = _norm_key(t)
        if _FOOT_JUNK.search(k) or len(re.sub(r"[^a-z]", "", k)) < 6:
            continue
        out.setdefault(k, t.strip())
    return out


def _form_feet(ln):
    """The normalized footer lines that name a standard form ("EJCDC®
    C-410, Bid Form for Construction Contract.")."""
    return {k for k, t in _cands(ln).items()
            if _HEAD_JUNK.match(t.strip()) and
            len(re.sub(r"[^A-Za-z]", "", _HEAD_JUNK.sub("", t.strip()))) >= 6
            and any(y >= 0.85 and t.strip() == tt.strip() for y, tt in ln)}


def _docs(lines, sections, n):
    """Documents with a running title (the EJCDC / AIA front end: "EJCDC
    C-410, Bid Form for Construction Contract." at the foot of every page
    of the Bid Form): two or more pages in a row sharing a top or foot
    line. A line on every page of the book (the project's name) isn't a
    document: one holding three or more section starts, or most of the
    book, is left out."""
    starts = {s["start"] for s in sections}
    out, cur = [], None
    for p, ln in enumerate(lines):
        c = _cands(ln)
        foot = _form_feet(ln)
        if cur is not None:
            both = set(cur["keys"]) & set(c)
            # a new form's own footer ("EJCDC C-451, Qualifications
            # Statement-Schedule B") starts a new document, even when a
            # field label ("Name of Organization") repeats at the top
            if foot and cur["feet"] and not (foot & cur["feet"]):
                both = set()
            if both:
                cur["keys"] = {k: cur["keys"][k] for k in both}
                cur["feet"] &= foot or cur["feet"]
                cur["end"] = p
                continue
        cur = {"keys": c, "feet": set(foot), "start": p, "end": p} if c \
            else None
        if cur:
            out.append(cur)
    docs = []
    for d in out:
        size = d["end"] - d["start"] + 1
        # one page is a document only when it prints a form's footer
        if (size < 2 and not d["feet"]) or size > max(60, 0.4 * n):
            continue
        if sum(1 for s in starts if d["start"] < s <= d["end"]) >= 3:
            continue
        # the form's footer, else the most title-like of the shared
        # lines: the longest
        feet = [d["keys"][k] for k in d["feet"] if k in d["keys"]]
        raw = max(feet or d["keys"].values(), key=lambda t: len(
            re.sub(r"[^A-Za-z]", "", t)))
        title = _doc_title(raw)
        if len(re.sub(r"[^A-Za-z]", "", title)) < 4 or re.match(
                r"^(?:part\s+\d|section\b|document\s+\d|end\s+of\b|"
                r"division\b)", title, re.I):
            continue
        docs.append({"title": title, "start": d["start"], "end": d["end"]})
    return docs


def _parts(sections, docs):
    """Sections and documents as one list, each {"number", "title",
    "name", "start", "end", "how"}. A section that runs over documents
    of its own (its end wasn't printed and the front end has no SECTION
    headings: one real book's "00 69 00 Contractor's Affidavit" ran 110 pages
    over the General and Supplementary Conditions) is cut back to where
    the first of them starts."""
    out = []
    for s in sections:
        end = s["end"]
        # (a "document" titled with the section's own name is the
        # section's running title on its later pages, not another
        # document: "CONTRACT CONSIDERATIONS" pp206-207, chief Dec 15)
        own = re.sub(r"[^a-z]", "", (s.get("title") or "").lower())
        inner = [d for d in docs if s["start"] < d["start"] <= end and
                 not (own and own in
                      re.sub(r"[^a-z]", "", d["title"].lower()))]
        # only a section whose end wasn't printed: one that prints "END
        # OF SECTION" keeps its pages, a form bound inside it or not
        # ("01 01 90 Contract Considerations" pp205-207, chief, Dec 15)
        if len(inner) >= 1 and not s.get("ended") and not any(d["start"] <= s["start"] <= d["end"]
                                       for d in docs):
            end = min(d["start"] for d in inner) - 1
        out.append({"number": s["number"], "title": s["title"],
                    "name": f"{s['number']} {s['title']}".strip(),
                    "start": s["start"], "end": max(end, s["start"]),
                    "how": "section"})
    for d in docs:
        out.append({"number": "", "title": d["title"], "name": d["title"],
                    "start": d["start"], "end": d["end"], "how": "document"})
    # a page in both: the shorter (the more exact) part names it
    out.sort(key=lambda x: (x["end"] - x["start"], x["start"]))
    return out


def _own_parts(key, parts):
    rx = _SEC_TITLE.get(key)
    if rx is None:
        return []
    got = []
    for pt in sorted(parts, key=lambda x: x["start"]):
        title = pt["title"] or ""
        if not rx.search(title):
            continue
        if key == "bid_forms" and _NOT_BIDFORM.search(title):
            continue
        if key == "insurance" and _BR_STRONG.search(title) and \
                "insurance" not in title.lower():
            continue
        # the same pages twice (a section and its document): once
        if any(g["start"] == pt["start"] and g["end"] == pt["end"]
               for g in got):
            continue
        got.append(pt)
    # a section and its document starting together, the section running
    # on over pages that aren't the item (the debarment certifications
    # after the bid form): the document's end is the item's end
    got = [dict(g) for g in got]
    drop = set()
    for g in got:
        if g["how"] != "section":
            continue
        for a in got:
            if a["how"] == "document" and \
                    g["start"] <= a["start"] <= g["start"] + 1 and \
                    a["end"] < g["end"]:
                drop.add(id(g))
                a["start"] = min(a["start"], g["start"])
    return [g for g in got if id(g) not in drop]


def _with_bid(it, parts, toc_pages, lines=(), after=()):
    """The other forms that go in with the bid (bid bond, qualifications,
    non-collusion, certifications), each its own line, after the bid
    form itself: a section or document so titled, or a page whose own
    title at the top says so (a form bound inside the bid form's
    section: "CERTIFICATION OF NONSEGREGATED FACILITIES")."""
    seen = {(s["start"], s["end"]) for s in it["sections"]}
    got = []
    for pt in sorted(parts, key=lambda x: x["start"]):
        title = pt["title"] or ""
        if not _WITH_BID.search(title) or _NOT_BIDFORM.search(title):
            continue
        if (pt["start"], pt["end"]) in seen or pt["start"] in after or \
                set(range(pt["start"], pt["end"] + 1)) <= toc_pages:
            continue
        seen.add((pt["start"], pt["end"]))
        got.append({"number": pt["number"], "title": pt["title"],
                    "start": pt["start"], "end": pt["end"]})
    covered = {p for g in got for p in range(g["start"], g["end"] + 1)}
    n, p = len(lines), 0
    while p < n:
        t = None if p in covered or p in toc_pages or p in after else \
            _page_title(lines[p], _WITH_BID)
        if not t or _NOT_BIDFORM.search(t):
            p += 1
            continue
        end = p
        while end + 1 < n and end - p < 8 and end + 1 not in covered and \
                end + 1 not in toc_pages and end + 1 not in after:
            nt = _page_title(lines[end + 1], None)
            if nt and _norm_key(nt) != _norm_key(t):
                break
            end += 1
        got.append({"number": "", "title": " ".join(t.split()),
                    "start": p, "end": end})
        p = end + 1
    for g in sorted(got, key=lambda x: x["start"]):
        last = it["sections"][-1] if it["sections"] else None
        if last and last.get("how") == "with bid" and \
                last["end"] + 1 >= g["start"] and \
                _key_words(last["title"])[:2] == _key_words(g["title"])[:2]:
            last["end"] = max(last["end"], g["end"])
            continue
        it["sections"].append(dict(g, how="with bid",
                                   where="goes in with the bid"))


def _page_title(ln, rx, most=4):
    """The page's own title near its top - a capitals line, or a short
    line among the first three - matching `rx` (None: any title)."""
    k = 0
    for y, t in ln:
        if y > 0.25 or k >= most:
            break
        if y <= 0.04:
            continue
        k += 1
        t = t.strip()
        if not t or len(t) > 90 or _NUM_HEAD.match(t) or _FILLER.search(t):
            continue
        if not (_caps(t) or (k <= 3 and len(t) <= 60)):
            continue
        if len(re.sub(r"[^A-Za-z]", "", t)) < 6:
            continue
        if rx is None:
            if _caps(t) and len(t.split()) >= 2:
                return t
            continue
        m = rx.search(t)
        if m and (rx is not _AFTER or len([w for w in _words(
                t[:m.start()] + " " + t[m.end():]) if not w.isdigit() and
                w not in ("form", "no", "section", "document", "of",
                          "the")]) <= 2):
            return t                  # a form's title: little else on
                                      # the line
    return None


def _is_heading(t):
    t = t.strip()
    if not t or len(t) > 110:
        return False
    body = _NUM_HEAD.sub("", t)
    letters = [c for c in body if c.isalpha()]
    if len(letters) < 4:
        return False
    caps = sum(c.isupper() for c in letters) >= 0.8 * len(letters)
    numbered = bool(_NUM_HEAD.match(t)) and len(body.split()) <= 10 and \
        not body.rstrip().endswith((",", ";")) and \
        (body[:1].isupper())
    if numbered and body.rstrip().endswith(".") and len(body.split()) > 6:
        return False                       # a sentence, not a heading
    if numbered and not caps:
        big = [w for w in re.findall(r"[A-Za-z][\w'’-]*", body) if len(w) > 3]
        if big and sum(w[0].isupper() for w in big) < 0.6 * len(big):
            return False                   # "3. Alternate control techniques
                                           # other than..." / "2. Unit prices."
    return caps or numbered


# a heading run into its paragraph: "35. STATED ALLOWANCES. The Contractor
# shall..." / "11. ALTERNATE BIDS: Bids will..."
_RUN_IN = re.compile(r"^\s*((?:ARTICLE\s+)?(?:SC-?\s*)?\d{1,3}(?:\.\d{1,3})*\.?|"
                     r"[A-Z]\.|\(?[a-z0-9]\))\s+((?-i:[A-Z][A-Z0-9'’&/,;()\s-]"
                     r"{2,80}?))\s*[.:—–]")
# a label and its value: "Cash Allowances: 11.8", "c. Builder's Risk or All
# Risk Insurance: Full Contract Value"
_LABEL = re.compile(r"^\s*(?:(?:\d{1,3}(?:\.\d{1,3})+|[a-z]\.|\(?[a-z0-9]\))"
                    r"\s+)?((?:(?:[A-Z][\w'’-]*|or|and|of|the|for|&)\s+){0,7}"
                    r"[A-Z][\w'’-]*)\s*:")
# items whose own place can be such a label line (not insurance: its
# labels are the limits, read as values)
_LABEL_KEYS = ("allowances", "builders_risk", "alternates")
# where an insurance heading is not the Contract's requirement: what the
# bidders read and the forms they fill
_INS_NOT_HERE = re.compile(r"instructions|advertisement|invitation|"
                           r"qualification|bid\s+form|bidder", re.I)


def _head_of(t, key):
    """The heading this line is for the item (its own words), or None:
    a heading line, a heading run into its paragraph, or a label."""
    rx = _HEAD_WORDS[key]
    if re.search(r":\s*(?:#|No\.?|_+|\$\s*_*|\[\s*\])?\s*$", t) and \
            re.search(r"\(s\)|#|_{3,}|\$\s*$", t):
        return None                       # a form's blank ("ALTERNATE(S)
                                          # ACCEPTED: #"), not a heading
    if key in ("alternates", "allowances") and re.fullmatch(
            r"\s*(?:(?:add(?:itive)?|deduct(?:ive)?|bid|cash|stated|owner['’]?s)"
            r"\s+)?(?:alternates?|allowances?)(?:\s+(?:bid|price))?(?:\s+"
            r"(?:items?|prices|schedule|list))?\s*:?\s*", t, re.I) and \
            t.strip()[:1].isupper():
        return " ".join(t.split()).rstrip(":")   # "Additive Alternate Bid
                                                 # Items" over the form's lines
    g = re.match(r"^\s*(\d{1,3}(?:\.\d{1,3})*\.?|[A-Z]\.)\s+((?:[A-Z][\w'’-]*"
                 r"(?:\s(?:of|and|or|for|the|to)\b)?\s?){1,6}?)\s{3,}\S", t)
    if g and rx.search(g.group(2)):
        return f"{g.group(1)} {g.group(2).strip()}"
    t = " ".join(t.split())
    m = _RUN_IN.match(t)
    if m and rx.search(m.group(2)) and len(m.group(2).split()) <= 10 and \
            len(t) > m.end() + 3:
        return f"{m.group(1)} {m.group(2).strip()}"
    if _is_heading(t):
        h = t
        # "C. Property Insurance for ...: Promptly after" - the words
        # before the colon are the heading
        c = re.search(r"[:]\s+\S+\s+\S+", h)
        if c and _NUM_HEAD.match(h):
            h = h[:c.start()]
        w = rx.search(h)
        # "4. Note Construction Change Directive numbers, alternate
        # numbers, Change Order": the item's word in lower case inside a
        # list of things is a sentence, not the item's heading
        if w and not (w.group(0)[:1].islower() and "," in h and
                      not h.isupper()):
            return h
    m = _RUN_IN.match(t)
    if m and rx.search(m.group(2)) and len(m.group(2).split()) <= 10:
        return f"{m.group(1)} {m.group(2).strip()}"
    if key == "builders_risk" and len(t) <= 60 and re.match(
            r"^\s*(?:[a-z0-9]\.|\(?[a-z0-9]\))?\s*Builder['’]?s['’]?\s+Risk\b", t) \
            and not re.search(r"\b(?:shall|will|must|is|are|may)\b|[,;]$",
                              t):
        return t                          # a line of its own in a table:
                                          # "Builder's Risk all-risk"
    if key in _LABEL_KEYS:
        m = _LABEL.match(t)
        if m and rx.search(m.group(1)) and not _FILLER.search(
                t[m.end():]) and (key != "builders_risk" or
                                  _BR_STRONG.search(m.group(1)) or
                                  re.fullmatch(r"property\s+insurance",
                                               m.group(1), re.I)):
            rest = t[m.end():].strip()
            if len(rest.split()) > 6 or re.match(
                    r"(?:provide|include|submit|coordinate|comply|refer|"
                    r"see|furnish|show|list|identify|indicate)\b", rest,
                    re.I):
                return None           # "Allowances: Provide a separate
                                      # line item in the schedule of
                                      # values for each allowance" is an
                                      # instruction: a mention
            return t[:m.end()].strip() + (" " + rest if rest else "")
    return None


def _listy(ln):
    """A page that is mostly short numbered titles ("1. Definitions" ...
    "41. Liquidated Damages"): the conditions' own list of articles."""
    body = [t for y, t in ln if 0.08 < y < 0.88 and t.strip()]
    short = [t for t in body if (re.match(r"^\s*\d{1,3}\.?\s+[A-Z]", t) and
                                 len(t.split()) <= 8 and
                                 not t.rstrip().endswith((",", ";"))) or
             re.fullmatch(r"\s*\d{1,3}\.\s*", t)]
    titled = any(re.fullmatch(r"\s*(?:table\s+of\s+)?contents\s*", t, re.I)
                 for t in body)
    return len(short) >= 8 and (len(short) >= 0.5 * len(body) or titled)


def _headings(key, lines, own, toc_pages, part_of=None, flat=None):
    rx = _HEAD_WORDS.get(key)
    if rx is None:
        return []
    part_of = part_of or {}
    out = []
    for p, ln in enumerate(lines):
        if p in own or p in toc_pages:
            continue
        pt = part_of.get(p)
        if key == "insurance" and pt and _INS_NOT_HERE.search(
                pt["title"] or ""):
            continue
        if _listy(ln):
            continue                      # a list of article titles
        best = None
        for i, (y, t) in enumerate(ln):
            if y <= 0.08 or y >= 0.88:
                continue                  # a running header / footer
            if re.fullmatch(r"\s*\d{1,3}(?:\.\d{1,3})*\.?\s*", t) and \
                    i + 1 < len(ln):
                t = t.strip() + " " + ln[i + 1][1]   # "6.04" / "Builder's
                                                     # Risk and Other..."
            elif i + 1 < len(ln) and abs(ln[i + 1][0] - y) < 0.01 and \
                    re.fullmatch(r"\s*\d{1,3}(?:\.\d{1,3})*\.?\s*",
                                 ln[i + 1][1]):
                t = ln[i + 1][1].strip() + " " + t   # the number read
                                                     # after its heading
            if not rx.search(t) or _FILLER.search(t) or \
                    _POINTER.search(t):
                continue
            h = _head_of(t, key)
            if not h:
                continue
            if key == "insurance" and (_BR_STRONG.search(h) or re.search(
                    r"property\s+insurance|(?:evidence|certificates?|proof)"
                    r"\s+of\s+insurance|insurance\s+proceeds", h, re.I)):
                continue                  # builder's risk's own heading,
                                          # or a heading only naming it
            if key == "unit_prices" and _MP.search(h):
                after = " ".join(tt for _y, tt in ln[i:i + 12])
                if flat and p < len(flat):
                    at = flat[p].find(" ".join(t.split()[:4]))
                    if at >= 0:
                        after += " " + flat[p][at:at + 700]
                if _NO_PAY.search(after) or not re.search(
                        r"unit\s+price|\bper\s+(?:linear|lineal|cubic|"
                        r"square|each|ton)|\bbid\s+item|\bpay\s+item",
                        after, re.I):
                    continue              # "no separate payment will be
                                          # made" - not a unit price
            if key == "alternates" and re.search(r"substitut", h, re.I):
                continue                  # "substitutions or alternates"
            if key == "builders_risk" and re.search(r"proceeds", h, re.I):
                continue
            if key == "builders_risk" and not _BR_STRONG.search(h):
                # "Property Insurance:" counts when builder's risk is what
                # it goes on to require
                at = flat[p].find(" ".join(t.split()[:3])) if flat and \
                    p < len(flat) else -1
                if at < 0 or not _BR_STRONG.search(flat[p][at:at + 700]):
                    continue
                best = best or h
                continue
            best = h
            break
        if best:
            out.append({"number": "", "title": best,
                        "start": p, "end": p, "how": "heading"})
        if len(out) >= MAX_HEADINGS:
            break
    return out


_FILLER = re.compile(r"^\s*(?:see|refer|as\s+specified|per)\b", re.I)
# "1. Division 01 Section "Product Allowances"." / "A. Section 01 21 00
# Allowances for ..." under Related Requirements: a pointer to the
# item's place, not the place (Dec 11, Jon's library book)
_POINTER = re.compile(r"^\s*(?:(?:\d{1,3}(?:\.\d{1,3})*\.?|[A-Za-z]\.)\s+)?"
                      r"(?:Division\s+\d{1,2}\s+Section\b|Divisions?\s+"
                      r"\d{1,2}\b[^.]{0,30}\bSections?\b|Section\s+\d{2,6}"
                      r"(?:\s?\d{2}){0,2}\b|Sections?\s+[\"\u201c])", re.I)


def _bid_form_pages(it, lines, flat, own, toc_pages, part_of):
    """A bid form the section and document readers didn't list (no
    SECTION heading - a proposal form at the back of an invitation): a
    page whose top says BID FORM / PROPOSAL FORM / FORM OF PROPOSAL / BID
    SCHEDULE / BID SUMMARY, with blanks to fill. Not a page of the
    instructions, an advertisement or a notice that only talks about the
    form."""
    from . import bidform_xl
    loose = []
    for p, ln in enumerate(lines):
        if p in own or p in toc_pages:
            continue
        pt = part_of.get(p)
        if pt and (_NOT_BIDFORM.search(pt["title"] or "") or
                   _WITH_BID.search(pt["title"] or "")):
            continue
        run = _running_keys(ln)
        top = []
        for y, t in ln[:8]:
            if y > 0.3:
                break
            if _norm_key(t) not in run or y > 0.12:
                top.append(t)
        top = " ".join(top)
        if not top or not (bidform_xl.HEAD.search(top) or
                           _FORM_HEAD.search(top)):
            continue
        if _NOT_BIDFORM.search(top):
            continue
        if not re.search(r"_{4,}|\$\s*_{0,}\s*$|\bsignature\b|\bbidder\b|"
                         r"\bsubmitted\s+by\b|\bunit\s+price\b|\bamount\b",
                         flat[p], re.I | re.M):
            continue
        loose.append(p)
    for a, b in _runs(loose):
        it["sections"].append({"number": "", "title": "Page heading says "
                               "bid / proposal form", "start": a, "end": b,
                               "how": "page heading"})


def _conditions_article(it, lines, sections, own):
    """The insurance article inside the General / Supplementary
    Conditions (specrisk.review_items, Nov 4) as its own entry."""
    from . import specrisk
    pages = ["\n".join(t for _y, t in ln) for ln in lines]
    try:
        rv = specrisk.review_items(pages, sections)
    except Exception:                                     # noqa: BLE001
        return
    for r in rv:
        if r.get("kind") != "insurance" or r.get("missing"):
            continue
        pg = r["pages"]
        if set(pg) <= own or len(pg) > 15:
            continue
        it["sections"].append({"number": "", "title": "Insurance article - "
                               + (r.get("where") or "conditions"),
                               "start": pg[0], "end": pg[-1],
                               "how": "article"})


def _ld_text(t):
    """Numbered lists don't end the sentence: "...(but not as a
    penalty): 1. Substantial Completion: Contractor shall pay Owner $200
    for each day"."""
    return re.sub(r"(?<=[\s:(])(\d{1,2}|[A-Za-z])\.(?=\s)", r"\1)", t)


def _values(it, key, flat, own, toc_pages, where):
    vals, seen = it["values"], set()

    def put(text, p, m, src=None):
        k = (text.lower(), where(p))
        if k in seen:
            return
        seen.add(k)
        vals.append({"text": text, "page": p, "where": where(p),
                     "quote": _snip(src if src is not None else flat[p], m),
                     "at": [m.start(), m.end()]})

    if key == "ld":
        for p, t in enumerate(flat):
            if p in toc_pages or not _MENTION["ld"].search(t):
                continue
            tt = _ld_text(t)
            for lm in _MENTION["ld"].finditer(tt):
                for m in _PER_DAY.finditer(tt, lm.start(),
                                           min(len(tt), lm.end() +
                                               LD_WINDOW)):
                    if m.start() - lm.end() > LD_WINDOW:
                        break
                    ctx = tt[max(0, m.start() - 160):m.end() + 120]
                    if _LD_NOT.search(ctx) or _LD_BONUS.search(
                            tt[max(0, m.start() - 160):m.start()]):
                        continue
                    amt = " ".join(m.group(1).split()).replace("$ ", "$")
                    per = " ".join(m.group(2).lower().split())
                    what = None
                    back = max(0, m.start() - 160)
                    stop = tt.rfind(". ", back, m.start())
                    for w in _LD_WHAT.finditer(tt, stop + 1 if stop >= 0
                                               else back, m.start()):
                        what = w
                    lab = f" ({_ld_label(what.group(1))})" if what else ""
                    put(f"{amt} per {per}{lab}", p, m, tt)
            # an amount before the words: "$500 per day as liquidated damages"
            for m in _PER_DAY.finditer(tt):
                after = tt[m.end():m.end() + 200]
                if _MENTION["ld"].search(after) and not _LD_NOT.search(
                        tt[max(0, m.start() - 160):m.end() + 200]):
                    amt = " ".join(m.group(1).split()).replace("$ ", "$")
                    per = " ".join(m.group(2).lower().split())
                    if not any(v["text"].startswith(f"{amt} per {per}") and
                               v["page"] == p for v in vals):
                        put(f"{amt} per {per}", p, m, tt)
    elif key == "insurance":
        for p, t in enumerate(flat):
            if p in toc_pages or not (p in own or _INS_WORD.search(t) or (
                    p and _INS_WORD.search(flat[p - 1][-600:]))):
                continue              # (a limits table run over the page)
            spans = []
            for m in _INS_LIMIT.finditer(t):
                if re.search(r"deductible", t[max(0, m.start() - 90):
                                              m.end()], re.I):
                    continue              # builder's risk deductible
                if m.group(1):
                    v = f"{m.group(1)} {m.group(2).lower()}"
                else:
                    v = f"{m.group(3).strip().capitalize()} {m.group(4)}"
                spans.append((m.start(), m.end()))
                v = " ".join(v.split()).replace("$ ", "$")
                prev = flat[p - 1][-1500:] + " " if p else ""
                cov = _cover_before(prev + t, len(prev) + (
                    m.start(1) if m.group(1) else m.start(4)))
                put(f"{cov}: {v}" if cov else v, p, m)
                if len(vals) >= 40:
                    return
            # a coverage named with its amount: "Automobile Liability ...
            # $1,000,000", "Workers' Compensation ... $500,000", "Owner's
            # Protective Liability ... $2,000,000"
            for m in _INS_COVER.finditer(t):
                a, b = m.span(2)
                if any(a < e and b > s0 for s0, e in spans) or re.search(
                        r"deductible", t[max(0, a - 90):b], re.I):
                    continue
                if _SUB_LIMIT.search(t[m.end(1):a]):
                    continue              # "Automobile Liability: Bodily
                                          # Injury Each Person $500,000" -
                                          # a sub-limit, not the coverage's
                spans.append((a, b))
                cov = " ".join(m.group(1).split())
                put(f"{cov[:1].upper()}{cov[1:]} "
                    f"{' '.join(m.group(2).split()).replace('$ ', '$')}", p, m)
                if len(vals) >= 40:
                    return
    elif key == "builders_risk":
        for p, t in enumerate(flat):
            if p in toc_pages:
                continue
            for m in _BR_WHO.finditer(t):
                put(f"{m.group(1).capitalize()} provides builder's risk", p,
                    m)
            if _BR_STRONG.search(t):
                for m in _DEDUCT.finditer(t):
                    put(f"Deductible {m.group(1).replace(' ', '')}", p, m)
    if key == "alternates":
        for p, t in enumerate(flat):
            if p in toc_pages:
                continue
            for m in _ALT_AWARD.finditer(t):
                put("How alternates count in the award: " +
                    " ".join(m.group(0).split()), p, m)
                break
    if key in _NUMBERED:
        rx = _NUMBERED[key]
        pages = sorted(own) + [p for p in range(len(flat)) if p not in own]
        got = {}
        name = {"alternates": "Alternate", "unit_prices": "Unit Price",
                "allowances": "Allowance"}[key]
        for p in pages:
            if p in toc_pages or p >= len(flat):
                continue
            for m in rx.finditer(flat[p]):
                if key == "alternates":
                    kind, no = m.group(1), m.group(2) or m.group(3)
                    desc, blank = m.group(4), m.group(5)
                else:
                    kind, no, desc, blank = None, m.group(1), m.group(2), \
                        None
                no = no.upper()
                gk = (no, where(p))   # each place lists its own: the
                                      # bid form's wording, an addendum's
                if gk in got:
                    continue
                lead = f"{kind.capitalize()} " if kind and \
                    kind.lower() != "bid" else ""
                if desc:
                    desc = desc.strip(" .;:-")
                    if len(re.sub(r"[^A-Za-z]", "", desc)) < 4:
                        continue
                    text = f"{lead}{name} {no}: {desc}"
                elif blank:
                    text = f"{lead}{name} {no}: a price line on the form"
                else:
                    continue
                got[gk] = True
                put(text, p, m)
        if key == "allowances":
            for p in sorted(own):
                if p >= len(flat):
                    continue
                for m in _ALLOW_AMT.finditer(flat[p]):
                    amt = (m.group(1) or m.group(2)).replace(" ", "")
                    # already in a numbered allowance's own line ("Allowance
                    # 1: ... Include the sum of $1,500 for ...")
                    if any(v["page"] == p and amt in v["text"].replace(
                            "$ ", "$") for v in vals):
                        continue
                    put(f"Allowance amount {amt}", p, m)
    vals.sort(key=lambda v: v["page"])


_INS_ITEM = re.compile(r"(?:^|\s)(?:[A-Za-z]|\d{1,2})[.)]\s+([A-Z][\w'’&/ -]{3,80}?"
                       r")(?:\s+Insurance)?\s*:")


def _cover_before(t, pos):
    """The coverage an amount is under: the lettered item it sits in
    ("b. Comprehensive Automobile Liability Insurance: ... Any One
    Accident or Loss $1,000,000.00", up to 1500 characters back), or the
    coverage named nearest before it (within 300), or ""."""
    item = None
    for m in _INS_ITEM.finditer(t, max(0, pos - 1500), pos):
        if _COVER_NAME.search(m.group(1)):
            item = m
        elif re.search(r"insurance|liability|coverage", m.group(0), re.I):
            item = None               # another coverage we can't name
    near = None
    for m in _COVER_NAME.finditer(t, max(0, pos - 300), pos):
        near = m
    pick = None
    if item and near and near.start() >= item.end():
        nw = set(_words(near.group(0)))
        pick = item.group(1) if nw <= set(_words(item.group(1))) else \
            near.group(0)
    elif item:
        pick = item.group(1)
    elif near:
        pick = near.group(0)
    if not pick:
        return ""
    c = " ".join(pick.split())
    return c[:1].upper() + c[1:]


def _ld_label(w):
    w = " ".join(w.lower().split())
    if w.startswith("substantial"):
        return "Substantial Completion"
    if "final" in w:
        return "final completion"
    return w.capitalize()


def _status(it, n, no_text):
    secs, vals, ments = it["sections"], it["values"], it["mentions"]
    scans = (f" {len(no_text)} scanned page(s) weren't read."
             if no_text else "")
    if secs or vals:
        it["status"] = FOUND
        bits = []
        if secs:
            bits.append(f"{len(secs)} place(s) of its own")
        if vals:
            bits.append(f"{len(vals)} item(s) read off the pages")
        if it.get("mentions_total"):
            bits.append(f"mentioned on {it['mentions_total']} other page(s)")
        it["summary"] = "Found: " + ", ".join(bits) + "."
        if it["key"] == "ld" and not vals:
            it["summary"] += " No amount per day read - check the pages."
        return
    if ments:
        it["status"] = MENTIONED
        it["summary"] = (f"No section of its own; mentioned on "
                         f"{it['mentions_total']} page(s). Read those pages."
                         + scans)
        return
    it["status"] = NOT_FOUND
    it["summary"] = ("NOT FOUND in the pages QuantiSheet could read." +
                     scans + " Check the bid documents or ask before bid "
                     "day.")


# ---- the answer in a line, and what to do when there isn't one -----------
_ANY_MONEY = re.compile(_MONEY)
_NUM_OF = re.compile(r"^(?:(?:Add|Deduct)\s+)?(?:Allowance|Alternate|Unit "
                     r"Price)\s+(\w+):")


def _money(t):
    try:
        return float(re.sub(r"[^\d.]", "", t).rstrip("."))
    except ValueError:
        return None


def _fmt(x):
    return f"${_c2(x):,.2f}" if x != int(x) else f"${int(x):,}"


def _headline(it):
    """The item's answer in a line, from what was read ("" when nothing
    short can be said): "$1,500.00 per calendar day", "3 allowances,
    $14,000 in total", "Owner provides builder's risk; deductible
    $10,000". Only words and sums of what is listed under the item."""
    key, vals, secs = it["key"], it["values"], it["sections"]
    if key == "bid_forms":
        main = [s for s in secs if s.get("how") != "with bid"]
        more = len(secs) - len(main)
        bits = []
        if main:
            bits.append("Bid form on " + ", ".join(
                page_range(s["start"], s["end"]) for s in main[:3]) +
                ("..." if len(main) > 3 else ""))
        if more:
            bits.append(f"{more} {'more ' if main else ''}form(s) that go in "
                        "with the bid")
        return "; ".join(bits)
    if key == "ld":
        seen = []
        for v in vals:
            # an addendum's amount says so: it replaces the book's
            t = v["text"] + (f" ({v['where'].split(' - ')[0]})"
                             if (v.get("where") or "").startswith("Addendum")
                             else "")
            if t not in seen:
                seen.append(t)
        return "; ".join(seen[:3]) + (" ..." if len(seen) > 3 else "")
    if key == "builders_risk":
        seen = []
        for v in vals:
            t = v["text"][:1].lower() + v["text"][1:] if seen else v["text"]
            if t.lower() not in [x.lower() for x in seen]:
                seen.append(t)
        return "; ".join(seen[:3])
    if key == "insurance":
        return f"{len(vals)} limit(s) read off the pages" if vals else ""
    # the numbered ones: each number once, however many places list it
    nums, amounts = [], {}
    for v in vals:
        m = _NUM_OF.match(v["text"])
        if not m:
            continue
        no = m.group(1).upper()
        if no not in nums:
            nums.append(no)
        if key == "allowances" and no not in amounts:
            a = _ANY_MONEY.search(v["text"])
            if a and _money(a.group(0)) is not None:
                amounts[no] = _money(a.group(0))
    word = {"allowances": "allowance", "alternates": "alternate",
            "unit_prices": "unit price"}[key]
    if nums:
        h = f"{len(nums)} {word}{'s' if len(nums) != 1 else ''}"
        if key == "allowances" and len(amounts) == len(nums):
            h += f", {_fmt(sum(amounts.values()))} in total"
        return h
    if key == "allowances":
        loose = []
        for v in vals:
            if v["text"].startswith("Allowance amount "):
                a = v["text"][len("Allowance amount "):]
                if a not in loose:
                    loose.append(a)
        if loose:
            return "Amounts stated: " + ", ".join(loose[:4]) + \
                (" ..." if len(loose) > 4 else "")
    return ""


# where the pages send the reader: "liquidated damages as stated in the
# Agreement", "insurance as required by the Supplementary Conditions"
_POINTS_TO = re.compile(
    r"\b(?:as\s+)?(?:stated|set\s+forth|specified|provided|indicated|"
    r"described|required|stipulated|defined|established)\s+(?:in|by|"
    r"under)\s+(?:the\s+)?((?:Supplementary|Supplemental|General|Special)"
    r"\s+Conditions|Agreement|Instructions\s+to\s+Bidders|Contract(?!\s+"
    r"Documents)|Bid\s+Form|Invitation\s+to\s+Bid)\b", re.I)
_USUALLY = {
    "bid_forms": "The bid form is sometimes its own file from the owner: "
                 "check the bid documents.",
    "insurance": "Usually in the Supplementary Conditions or a section "
                 "named Insurance Requirements (00 73 16).",
    "ld": "Usually in the Agreement or the Supplementary Conditions.",
    "builders_risk": "Usually in the insurance article of the General "
                     "Conditions or in the Supplementary Conditions.",
    "allowances": "Not every job has them: check the bid form and "
                  "Division 01.",
    "alternates": "Not every job has them: check the bid form and "
                  "Division 01.",
    "unit_prices": "Not every job has them: check the bid form and "
                   "Division 01.",
}


def _advice(it, parts, no_text):
    """What to do next when the item has no answer, as [{"text", "page"
    (or None)}]: where the pages themselves point ("as stated in the
    Agreement" - and whether that document is in the file), the scanned
    pages that might hold it, and where the item usually is. Nothing for
    an item with an answer."""
    key, out = it["key"], []
    answered = bool(it["values"]) if key in ("ld", "builders_risk") else \
        bool(it["sections"] or it["values"])
    if answered:
        return out
    seen = set()
    for m in it["mentions"]:
        g = _POINTS_TO.search(m["quote"])
        if not g:
            continue
        name = " ".join(g.group(1).split()).title().replace(" To ", " to ")
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        rx = re.compile(r"\b" + r"\s+".join(map(re.escape, name.split())) +
                        r"\b", re.I)
        there = next((pt for pt in sorted(parts, key=lambda x: x["start"])
                      if rx.search(pt["title"] or "") and not re.search(
                          r"\bform\b|supplement", pt["title"] or "", re.I)
                      or (name == "Bid Form" and rx.search(
                          pt["title"] or ""))), None)
        if there:
            out.append({"text": f"Page {m['page'] + 1} says it is in the "
                        f"{name}: {page_range(there['start'], there['end'])}"
                        " of this file.", "page": there["start"]})
        else:
            out.append({"text": f"Page {m['page'] + 1} says it is in the "
                        f"{name}, which wasn't found in the pages read"
                        + (" (it may be one of the scanned pages)."
                           if no_text else ": ask for it."),
                        "page": m["page"]})
    if not it["sections"] and not it["values"] and not seen:
        out.append({"text": _USUALLY[key], "page": None})
    return out


def _addenda(lines):
    """Addenda bound into the same file: from a page whose top says
    ADDENDUM NO. 2 to the page before the next one (or the next section's
    start - good enough to name a hit; the hit's own page is what counts)."""
    starts = []
    for p, ln in enumerate(lines):
        for y, t in ln[:6]:
            if y > 0.3:
                break
            m = _ADDENDUM.match(t)
            if m and len(t) < 60:
                lab = f"Addendum {m.group(1)}"
                if not starts or starts[-1][1] != lab:
                    starts.append((p, lab))
                break
    out = []
    for k, (p, lab) in enumerate(starts):
        end = starts[k + 1][0] - 1 if k + 1 < len(starts) else len(lines) - 1
        out.append({"label": lab, "start": p, "end": max(p, end)})
    return out


# ---- 7. the table of contents --------------------------------------------
_TOC_NUM = re.compile(r"^\s*(?:SECTION|DOCUMENT|SEC\.?)?\s*(?:(\d{2})\s?(\d{2})"
                      r"\s?(\d{2})(?:\.(\d{2}))?|(\d{2})\s?(\d{3}))(?![\d.,/])"
                      r"\s*[-–—:.]?\s*(.*)$", re.I)


def _toc_row(text):
    """(digits, title) when a row of a contents page starts with a
    section number and has a title, else None."""
    m = _TOC_NUM.match(text)
    if not m:
        return None
    if m.group(1):
        d = m.group(1) + m.group(2) + m.group(3) + (m.group(4) or "")
    else:
        d = _digits(m.group(5) + m.group(6))
    title = m.group(7).strip()
    title = re.sub(r"[\s.·…_]{3,}\s*[\dA-Z-]*\s*$", "", title)  # leaders
    title = re.sub(r"\s+\d{1,4}\s*$", "", title).strip(" .-–—")
    if len(re.sub(r"[^A-Za-z]", "", title)) < 3:
        return None
    return d, title


_LEADERS = re.compile(r"(?:\.\s?){5,}|_{5,}|…{2,}")
_COVER = re.compile(r"(?:project\s+manual\s+)?(?:cover(?:\s+(?:page|sheet))?|"
                    r"title\s+(?:page|sheet))", re.I)
_STOP = {"the", "of", "and", "for", "to", "a", "an", "in", "on", "with",
         "construction", "contract", "document", "documents", "form"}
_PAGE_END = re.compile(r"(?:[\s.·…_]{2,}|\s)\s*(?:page\s*)?[\dA-Z]{0,3}[-–]?"
                       r"\d{1,4}\s*$", re.I)


def _words(t):
    return [w for w in re.findall(r"[a-z0-9]+", (t or "").lower())]


def _key_words(t):
    return [w for w in _words(t) if w not in _STOP and not w.isdigit()]


def _toc_title_row(text):
    """A contents line without a section number ("Advertisement for Bids
    ....... 5", "Cover", "Bid Form"): its title, or None for a division
    heading, the contents' own heading or a column head."""
    t = _PAGE_END.sub("", text).strip(" .·…_-–—:")
    t = re.sub(r"^(?:SECTION|DOCUMENT)\s+", "", t, flags=re.I)
    if len(re.sub(r"[^A-Za-z]", "", t)) < 4 or len(t) > 100:
        return None
    if re.match(r"^(?:division|part|volume|page|section|table\s+of\s+"
                r"contents$|project\s+manual$)", t, re.I):
        return None
    if re.search(r"\d{2}\s?\d{2}\s?\d{2}", t):
        return None
    return t


def _titled(title):
    """A contents line that can be looked for by its title: two words or
    more, not a drawing list's group label ("General", "Electrical") or
    "END OF SECTION"."""
    return len(_words(title)) >= 2 and not re.match(
        r"^\s*end\s+of\b", title, re.I)


def _caps(t):
    letters = [c for c in t if c.isalpha()]
    return len(letters) >= 4 and sum(c.isupper() for c in letters) >= \
        0.8 * len(letters)


def _title_targets(lines, docs, toc_pages, anywhere=False):
    """[(key words, page)] of every document's first page and every
    capitals heading near a page's top (anywhere on the page, for a
    document's own contents), in book order: where a contents line's
    title can be found."""
    out = [(_key_words(d["title"]), d["start"]) for d in docs]
    for p, ln in enumerate(lines):
        if p in toc_pages:
            continue
        first = 0
        for y, t in ln:
            if y > 0.3 and not anywhere:
                break
            if anywhere and (y <= 0.08 or y >= 0.88):
                continue
            if _caps(t) and len(t) <= 100:
                out.append((_key_words(t), p))
            elif not anywhere and first < 2 and y > 0.06 and len(t) <= 60 \
                    and len(re.sub(r"[^A-Za-z]", "", t)) >= 4:
                # a form's title in upper and lower case, its first lines
                # ("Advertisement for Bids", "Contract Change Order")
                out.append((_key_words(t), p))
            if y > 0.06:
                first += 1
        # a heading too long for one line: "ARTICLE 5-SITE; ... HAZARDOUS
        # ENVIRONMENTAL" / "CONDITIONS"
        for (y, t), (y2, t2) in zip(ln, ln[1:]):
            if anywhere and (y <= 0.08 or y2 >= 0.88):
                continue
            if not anywhere and y2 > 0.3:
                break
            if _caps(t) and _caps(t2) and len(t) > 40 and len(t2) <= 60 and \
                    0 < y2 - y < 0.04:
                out.append((_key_words(t + " " + t2), p))
    out.sort(key=lambda x: x[1])
    return out


def _find_title(title, targets, not_page, lo=0, hi=10 ** 9):
    """The first page from `lo` to `hi` whose document title or top
    heading is this title (every word of it, and not much more): checked,
    never guessed. A contents page inside a document (the General
    Conditions' own contents) only points inside that document: "Article
    6 - Bonds and Insurance" is in the Instructions to Bidders too."""
    want = [w[:7] for w in _key_words(title)]   # 7 letters: a typo at the
    if not want:                                # end ("Hazardoud") matches
        return None
    for kw, p in targets:
        if p == not_page or not kw or not lo <= p <= hi:
            continue
        kw = [w[:7] for w in kw]
        if kw == want or (set(want) <= set(kw) and len(kw) <= len(want) + 3
                          and kw[:len(want)] == want):
            return p
    return None


def _join_number_rows(rs):
    """A contents line printed as the number on one line and the title on
    the next ("00020" / "Advertisement for Bids"): one row."""
    out, i = [], 0
    while i < len(rs):
        r = rs[i]
        nxt = rs[i + 1] if i + 1 < len(rs) else None
        if nxt and re.fullmatch(r"\s*(?:\d{2}\s?\d{2}\s?\d{2}(?:\.\d{2})?|"
                                r"\d{5})\s*", r["text"]) and \
                nxt["y"] - r["y"] < 0.03 and not _TOC_NUM.match(nxt["text"]) \
                and len(re.sub(r"[^A-Za-z]", "", nxt["text"])) >= 3:
            a, b = r["rect"], nxt["rect"]
            out.append(dict(r, text=r["text"].strip() + " " + nxt["text"],
                            rect=(min(a[0], b[0]), min(a[1], b[1]),
                                  max(a[2], b[2]), max(a[3], b[3]))))
            i += 2
            continue
        out.append(r)
        i += 1
    return out


def _toc(rows, sections, flat, docs=(), lines=None):
    """Contents pages: five or more rows that start with a section number
    and a title, making up a good part of the page (a section listing its
    related sections in its body is not a contents page); or a page
    headed CONTENTS whose rows end in page numbers. Each row links to its
    section's first page (by number, then by the footer "04 20 00 - 1"),
    and a row naming a front-end document ("Advertisement for Bids",
    "00 00 30 Contents") to the page that document starts on - only when
    its title is found there."""
    start_of = {}
    for s in sections:
        start_of.setdefault(_digits(s["number"]), s["start"])
    footer = {}                     # digits -> first page whose footer
                                    # names the section's page 1
    pages, found = [], []
    for p, rs in enumerate(rows or []):
        rs = _join_number_rows(rs)
        hits = []
        for r in rs:
            got = _toc_row(r["text"])
            if got:
                hits.append((r, got))
        texty = [r for r in rs if len(re.sub(r"[^A-Za-z]", "", r["text"]))
                 >= 3]
        top = " ".join(r["text"] for r in rs[:8])
        paged = [r for r in rs if _PAGE_END.search(r["text"]) and
                 _toc_title_row(r["text"])]
        if len({d for _r, (d, _t) in hits}) >= 5:
            if len(hits) < 0.35 * max(1, len(texty)) and \
                    not _TOC_WORDS.search(top):
                continue
        elif not (_TOC_WORDS.search(top) and len(paged) >= 5):
            # the contents' next page: no heading of its own, but the same
            # leader-dot rows ("Article 9-Owner's Responsibilities .....")
            dotted = [r for r in texty if _LEADERS.search(r["text"]) or
                      _PAGE_END.search(r["text"])]
            blanks = [r for r in texty if re.search(r"_{4,}|\$\s*$", r["text"])]
            if not (pages and pages[-1] == p - 1 and len(dotted) >= 5 and
                    len(dotted) >= 0.5 * len(texty) and
                    len(blanks) < 3):    # a bid form's price blanks are
                continue                 # not a contents page
        pages.append(p)
        found.append((p, rs, hits))
    tp = set(pages)
    # a line printed on two or more contents pages near the top or the
    # foot is the running header / footer (its page number taken out)
    seen = {}
    for p, rs, _h in found:
        for r in rs:
            if r["y"] <= 0.12 or r["y"] >= 0.8:
                k = re.sub(r"#", "", _norm_key(r["text"])).strip()
                seen.setdefault(k, set()).add(p)
    running = {_norm_key(r["text"]) for p, rs, _h in found for r in rs
               if len(seen.get(re.sub(r"#", "", _norm_key(r["text"]))
                               .strip(), ())) >= 2}
    targets = _title_targets(lines or [], docs, tp) if lines else []
    inner = _title_targets(lines or [], docs, tp, True) if lines else []
    first_toc = pages[0] if pages else None
    entries = []
    for p, rs, hits in found:
        numbered = {id(r) for r, _g in hits}
        first_row = min([r["y"] for r, _g in hits] or
                        [r["y"] for r in rs if _PAGE_END.search(r["text"]) and
                         _toc_title_row(r["text"]) and r["y"] > 0.08] or
                        [0.0])
        for r in rs:
            if id(r) in numbered:
                d, title = next(g for rr, g in hits if rr is r)
                target, how = start_of.get(d), "section"
                if target is None:
                    if not footer:
                        footer.update(_footers(flat))
                    target, how = footer.get(d), "footer"
                if target is not None and (target == p or target in tp):
                    target = None
                num = f"{d[:2]} {d[2:4]} {d[4:6]}" + (f".{d[6:]}" if d[6:]
                                                      else "")
                if target is None and _COVER.fullmatch(title.strip()) and \
                        p > 0 and 0 not in tp:
                    target, how = 0, "cover"   # "00001 Cover Page": the
                                               # book's first page
            else:
                title = _toc_title_row(r["text"])
                if title and (r["y"] >= 0.88 or _norm_key(r["text"]) in
                              running):
                    continue          # the page's footer ("CONSULTANTS,
                                      # INC. 2"), not a contents line
                if title and _COVER.fullmatch(title.strip()) and p > 0 and \
                        0 not in tp:
                    entries.append({"page": p, "rect": list(r["rect"]),
                                    "number": "", "title": title,
                                    "target": 0, "how": "cover"})
                    continue
                if not title or (r["y"] < 0.12 and _TOC_WORDS.search(title)
                                 and p == first_toc and
                                 not _PAGE_END.search(r["text"])):
                    continue          # the page's own heading
                num, target, how = "", None, ""
            if target is None and _TOC_WORDS.fullmatch(
                    title.strip().lower()) is not None or (
                    target is None and re.fullmatch(r"(?:table\s+of\s+)?"
                                                    r"contents",
                                                    title.strip(), re.I)):
                target, how = first_toc, "contents"
            elif target is None and targets and _titled(title):
                inside = [d for d in docs if d["start"] <= p <= d["end"] and
                          sum(1 for q in range(d["start"], d["end"] + 1)
                              if q not in tp) >= 2]
                lo, hi = (inside[0]["start"], inside[0]["end"]) if inside \
                    else (p + 1, 10 ** 9)
                target = _find_title(title, inner if inside else targets,
                                     p, lo, hi)
                how = "title" if target is not None else ""
                # the title block above the first contents line (the
                # project's name) links only to its own document's start
                if not num and r["y"] < first_row - 0.005 and not (
                        inside and target == inside[0]["start"]):
                    target = None
            if not num and target is None:
                continue              # a title line we can't place: not
                                      # listed (it names no section)
            entries.append({"page": p, "rect": list(r["rect"]),
                            "number": num, "title": title,
                            "target": target, "how": how if target is not
                            None else ""})
    return {"pages": pages, "entries": entries,
            "unlinked": [e for e in entries if e["target"] is None]}


_FOOT5 = re.compile(r"(?<![\d-])(\d{5})\s*[-–—]\s*1\b(?![\d.,]|\s*[-–—]\s*\d)")
_FOOT = re.compile(r"\b(\d{2})\s?(\d{2})\s?(\d{2})(?:\.(\d{2}))?\s*[-–—]\s*"
                   r"1\b(?!\s*[-–—\d])")


def _footers(flat):
    """'033000 - 1' / '03 30 00 - 1' / '00020-1' (a section's page 1 in
    its footer): where a section starts when its heading didn't come out
    as text."""
    out = {}
    for p, t in enumerate(flat):
        for m in _FOOT.finditer(t):
            d = m.group(1) + m.group(2) + m.group(3) + (m.group(4) or "")
            out.setdefault(d, p)
        for m in _FOOT5.finditer(t):
            out.setdefault(_digits(m.group(1)), p)
    return out


def _is_ours(link, rects):
    import fitz
    if link.get("kind") != fitz.LINK_GOTO:
        return False
    r = fitz.Rect(link["from"])
    return any(r.intersects(fitz.Rect(x)) and
               (r & fitz.Rect(x)).get_area() >= 0.5 * r.get_area()
               for x in rects)


def remove_toc_links(doc, report=None):
    """Take out the page links on the contents rows (ours, or older ones
    sitting on the same rows). Returns how many."""
    report = report or read(doc)
    by_page = {}
    for e in report["toc"]["entries"]:
        by_page.setdefault(e["page"], []).append(e["rect"])
    n = 0
    for p, rects in by_page.items():
        page = doc[p]
        for ln in page.get_links():
            if _is_ours(ln, rects):
                page.delete_link(ln)
                n += 1
    return n


def toc_links(doc, report=None):
    """Make every contents row that names a section found in this file a
    link to the section's first page. Running it again replaces the
    links it made. Returns {"added", "pages", "entries", "unlinked"}."""
    import fitz
    report = report or read(doc)
    toc = report["toc"]
    remove_toc_links(doc, report)
    added = 0
    for e in toc["entries"]:
        if e["target"] is None:
            continue
        doc[e["page"]].insert_link({"kind": fitz.LINK_GOTO,
                                    "from": fitz.Rect(e["rect"]),
                                    "page": int(e["target"]),
                                    "to": fitz.Point(0, 0)})
        added += 1
    return {"added": added, "pages": list(toc["pages"]),
            "entries": len(toc["entries"]),
            "unlinked": [{"page": e["page"], "number": e["number"],
                          "title": e["title"]} for e in toc["unlinked"]]}


# ---- out --------------------------------------------------------------------
def lines(report):
    """[(level, text, page or None)] - the report as rows, shared by the
    text, the packet's cover and the windows."""
    out = []
    if report.get("warning"):
        out.append((0, "WARNING: " + report["warning"], None))
    for a in report.get("addenda", []):
        out.append((0, f"{a['label']} is in this file "
                       f"({page_range(a['start'], a['end'])}) - it can change "
                       "anything below.", a["start"]))
    for it in report["items"]:
        out.append((1, f"{it['label']}: {it['summary']}", None))
        if it.get("headline"):
            out.append((2, it["headline"], None))
        for s in it["sections"]:
            name = " ".join(x for x in (s["number"], s["title"]) if x)
            if s.get("where"):
                name += f" ({s['where']})"
            out.append((2, f"{name} - {page_range(s['start'], s['end'])}",
                        s["start"]))
        for v in it["values"]:
            if v.get("sentence") is not None:
                out.append((2, f"{v['text']} - {cite.label(v)}", v["page"]))
                out.append((3, f"\"{v['sentence']}\"", v["page"]))
                continue
            w = f" ({v['where']})" if v.get("where") else ""
            out.append((2, f"{v['text']} - page {v['page'] + 1}{w}",
                        v["page"]))
        if it["mentions"]:
            pgs = ", ".join(str(m["page"] + 1) for m in it["mentions"][:25])
            more = (f" and {it['mentions_total'] - 25} more"
                    if it["mentions_total"] > 25 else "")
            out.append((2, f"Also mentioned on page(s) {pgs}{more}", None))
        for a in it.get("advice") or []:
            out.append((2, "Next: " + a["text"], a["page"]))
    t = report.get("toc") or {}
    if t.get("pages"):
        ok = len(t["entries"]) - len(t["unlinked"])
        out.append((1, f"Table of contents: {len(t['entries'])} section(s) "
                       f"listed on {page_range(t['pages'][0], t['pages'][-1])}"
                       f", {ok} can be made clickable", t["pages"][0]))
        if t["unlinked"]:
            out.append((2, "Not found in this file (no link): " + ", ".join(
                f"{e['number']} {e['title']}" for e in t["unlinked"][:20]) +
                ("..." if len(t["unlinked"]) > 20 else ""), None))
    else:
        out.append((1, "Table of contents: no contents page listing section "
                       "numbers was found.", None))
    return out


def text(report, project=""):
    head = "BID PREP" + (f" - {project}" if project else "")
    body = []
    for lvl, t, _p in lines(report):
        body.append(("    " * max(0, lvl - 1)) + ("- " if lvl == 2 else
                                                     "  " if lvl == 3 else "")
                    + t)
    return "\n".join([head, "Pages are the spec book's own page numbers "
                      "(PDF pages). Check every item in the book.", ""] + body)


# the packet's cover: Helvetica holds Latin-1 only, so the book's curly
# quotes and dashes are written plain (they printed as dots, Dec 11)
_PLAIN = {"‘": "'", "’": "'", "‚": "'", "“": '"',
          "”": '"', "„": '"', "–": "-", "—": "-",
          "‒": "-", "‐": "-", "‑": "-", "…": "...",
          "•": "-", " ": " ", "′": "'", "″": '"',
          "·": "-", "ﬁ": "fi", "ﬂ": "fl"}
_INK = (0.09, 0.10, 0.12)
_MUTED = (0.38, 0.40, 0.45)
_RULE = (0.86, 0.88, 0.90)
_GREEN = (0.055, 0.416, 0.376)                 # the app's green
_TONE = {FOUND: ((0.07, 0.50, 0.33), (0.90, 0.96, 0.92), "FOUND"),
         MENTIONED: ((0.69, 0.42, 0.02), (0.99, 0.95, 0.84),
                     "ONLY MENTIONED"),
         NOT_FOUND: ((0.76, 0.16, 0.12), (0.99, 0.91, 0.90), "NOT FOUND"),
         NOT_READ: ((0.76, 0.16, 0.12), (0.99, 0.91, 0.90), "NOT READ")}


def _latin(t):
    t = "".join(_PLAIN.get(c, c) for c in str(t or ""))
    return "".join(c if ord(c) < 256 else "?" for c in t)


def packet_pages(report, n_pages):
    """The spec book pages the packet carries after its cover, by item:
    [(item, [(first, last), ...])] - each item's own sections and the
    pages its values were read on; for an item with neither, the pages
    that mention it (the first 12), so the estimator still has them."""
    out = []
    for it in report["items"]:
        spans = [(s["start"], s["end"]) for s in it["sections"]]
        vals = it["values"][:PACKET_WATCH_PAGES] if it.get("watch") else \
            it["values"]
        spans += [(v["page"], v["page"]) for v in vals]
        if not spans:
            spans = [(m["page"], m["page"]) for m in it["mentions"][:12]]
        pages = sorted({p for a, b in spans for p in range(a, b + 1)
                        if 0 <= p < n_pages})
        if pages:
            out.append((it, _runs(pages)))
    return out


def packet_pdf(doc, report, path, project="", today=None):
    """Bid Prep packet: a cover page a client can be handed - the
    project, what was found / only mentioned / not found, then each item
    with its answer and its pages - followed by the pages themselves
    copied whole, bookmarked by item. A page number on the cover is a
    link to that page in the packet. Returns path."""
    import datetime
    import fitz
    W, H, L, R = 612, 792, 48, 564
    TOP, BOTTOM = 54, 742
    width = lambda t, size, font="helv": fitz.get_text_length(  # noqa: E731
        t, fontname=font, fontsize=size)
    ops, y, pg = [[]], [TOP], [0]

    def wrap(t, size, font, w):
        rows, cur = [], ""
        for word in _latin(t).split():
            while width(word, size, font) > w:         # one long word
                k = len(word)
                while k > 1 and width(word[:k], size, font) > w:
                    k -= 1
                if cur:
                    rows.append(cur)
                    cur = ""
                rows.append(word[:k])
                word = word[k:]
            if cur and width(cur + " " + word, size, font) > w:
                rows.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        if cur or not rows:
            rows.append(cur)
        return rows

    def need(h):
        if y[0] + h > BOTTOM:
            ops.append([])
            pg[0] += 1
            y[0] = TOP

    def text(x, t, size=9, font="helv", color=_INK, yy=None):
        ops[pg[0]].append(("text", x, y[0] if yy is None else yy, _latin(t),
                           size, font, color))

    def para(t, size=9, font="helv", color=_INK, x=L, w=None, lead=None,
             keep=1):
        rows = wrap(t, size, font, (R - x) if w is None else w)
        lead = lead or size * 1.38
        need(lead * min(len(rows), max(keep, 1)))
        for r in rows:
            need(lead)
            y[0] += lead
            text(x, r, size, font, color, y[0] - lead * 0.28)
        return len(rows)

    def rule(color=_RULE, w=0.6):
        ops[pg[0]].append(("line", L, y[0], R, y[0], color, w))

    def row(t, ref=None, target=None, sub="", font="helv", color=_INK):
        """One line under an item: the words, wrapped with a hanging
        indent, and its page at the right (a link when it is in the
        packet)."""
        refw = width(_latin(ref), 8.5, "hebo") + 14 if ref else 0
        rows = wrap(t, 9, font, R - (L + 12) - refw)
        subs = wrap(sub, 8, "helv", R - (L + 12) - refw) if sub else []
        need(12.4 * len(rows[:2]) + 10.6 * len(subs[:1]) + 5)
        y0 = y[0]
        for i, r in enumerate(rows):
            need(12.4)
            y[0] += 12.4
            text(L + 12, r, 9, font, color, y[0] - 3.4)
            if i == 0 and ref:
                rw = width(_latin(ref), 8.5, "hebo")
                text(R - rw, ref, 8.5, "hebo", _GREEN if target is not None
                     else _MUTED, y[0] - 3.4)
                if target is not None:
                    ops[pg[0]].append(("link", R - rw - 3, y[0] - 12.4,
                                       R + 2, y[0], target))
        for r in subs[:3]:
            need(10.6)
            y[0] += 10.6
            text(L + 12, r, 8, "helv", _MUTED, y[0] - 3)
        y[0] += 3
        ops[pg[0]].append(("line", L + 12, y[0], R, y[0], (0.93, 0.94, 0.95),
                           0.4))
        y[0] += 2
        return y0

    # ---- the pages that follow, and where each lands -------------------
    carried = packet_pages(report, doc.page_count)
    order = []
    for _it, runs in carried:
        for a, b in runs:
            order.extend(range(a, b + 1))
    first_at = {}
    for i, p in enumerate(order):
        first_at.setdefault(p, i)
    tgt = lambda p: first_at.get(p)                    # noqa: E731

    # ---- the heading ---------------------------------------------------
    counts = {k: 0 for k in _TONE}
    for it in report["items"]:
        counts[it["status"]] += 1
    text(L, "BID PREP SUMMARY", 8.5, "hebo", _GREEN, TOP + 2)
    day = (today or datetime.date.today())
    stamp = f"{day.strftime('%B')} {day.day}, {day.year}"
    text(R - width(stamp, 8.5), stamp, 8.5, "helv", _MUTED, TOP + 2)
    y[0] = TOP + 12
    para(project or "Spec book", 19, "hebo", lead=24)
    y[0] += 2
    para(f"{report['pages']} page(s) read. Page numbers are the spec book's "
         "own PDF pages; the pages listed follow this summary, bookmarked. "
         "Every line is words found on a page: check it in the book.", 8.5,
         "helv", _MUTED, lead=11.6)
    y[0] += 10
    # found / only mentioned / not found, as three tiles
    tiles = [(FOUND, "Found"), (MENTIONED, "Only mentioned"),
             (NOT_READ if counts[NOT_READ] else NOT_FOUND,
              "Not read" if counts[NOT_READ] else "Not found")]
    tw = (R - L - 16) / 3
    for i, (k, lab) in enumerate(tiles):
        x = L + i * (tw + 8)
        ink, soft, _w = _TONE[k]
        if not counts[k]:                 # nothing of this kind: quiet
            ink, soft = _MUTED, (0.955, 0.96, 0.965)
        ops[0].append(("box", x, y[0], x + tw, y[0] + 40, soft, None))
        ops[0].append(("text", x + 12, y[0] + 26, str(counts[k]), 18,
                       "hebo", ink))
        ops[0].append(("text", x + 12 + width(str(counts[k]), 18, "hebo")
                       + 8, y[0] + 25, lab, 9.5, "helv", _INK))
    y[0] += 52

    def panel(title, body, tone):
        ink, soft, _w = _TONE[tone]
        rows = wrap(body, 8.5, "helv", R - L - 26) if body else []
        trows = wrap(title, 9.5, "hebo", R - L - 26)
        h = 12 + 13 * len(trows) + 11.6 * len(rows) + 6
        need(h)
        ops[pg[0]].append(("box", L, y[0], R, y[0] + h, soft, None))
        ops[pg[0]].append(("box", L, y[0], L + 3.5, y[0] + h, ink, None))
        yy = y[0] + 8
        for r in trows:
            yy += 13
            text(L + 14, r, 9.5, "hebo", ink, yy - 3)
        for r in rows:
            yy += 11.6
            text(L + 14, r, 8.5, "helv", _INK, yy - 3)
        y[0] += h + 8

    for msg, tone in ((report.get("error"), NOT_FOUND),
                      (report.get("warning"), MENTIONED)):
        if msg:
            head, _dot, rest = msg.partition(". ")
            panel(head + ("." if rest else ""), rest, tone)
    for a in report.get("addenda", []):
        panel(f"{a['label']} is in this file "
              f"({page_range(a['start'], a['end'])})",
              "An addendum can change anything below; lines read inside it "
              "say so.", MENTIONED)
    y[0] += 4

    # ---- the items -------------------------------------------------------
    def item_head(label, status, headline, note):
        ink, soft, word = _TONE[status]
        need(64)
        rule(_RULE, 0.8)
        y[0] += 20
        text(L, label, 12, "hebo", _INK, y[0] - 4)
        pw = width(word, 7, "hebo") + 14
        ops[pg[0]].append(("pill", R - pw, y[0] - 14.5, R, y[0] - 1.5, soft))
        text(R - pw + 7, word, 7, "hebo", ink, y[0] - 5.6)
        y[0] += 2
        if headline:
            para(headline, 10, "hebo", ink if status != FOUND else _GREEN,
                 w=R - L, lead=13.5)
        if note:
            para(note, 8.5, "helv", _MUTED, lead=11.6)
        y[0] += 3

    for it in report["items"]:
        note = it["summary"]
        if it["status"] == FOUND and note.startswith("Found: "):
            note = note[7:8].upper() + note[8:]
        item_head(it["label"], it["status"], it.get("headline") or "", note)
        for s in it["sections"]:
            name = " ".join(x for x in (s["number"], s["title"]) if x)
            row(name, page_range(s["start"], s["end"]), tgt(s["start"]),
                s.get("where") or "")
        shown = it["values"][:PACKET_WATCH_PAGES] if it.get("watch") \
            else it["values"]
        for v in shown:
            row(v["text"], f"page {v['page'] + 1}", tgt(v["page"]),
                cite.label(dict(v, page=None)) or v.get("where") or "")
        if len(shown) < len(it["values"]):
            row(f"and {len(it['values']) - len(shown)} more (listed in the "
                "Bid Prep window)", color=_MUTED)
        if it["mentions"]:
            shown = it["mentions"][:25]
            pgs = ", ".join(str(m["page"] + 1) for m in shown)
            more = (f" and {it['mentions_total'] - 25} more"
                    if it["mentions_total"] > 25 else "")
            lone = not it["sections"] and not it["values"]
            if lone and len(shown) <= 6:
                for m in shown:               # the words themselves: all
                    row(f"\"{m['quote']}\"",  # the estimator has to go on
                        f"page {m['page'] + 1}", tgt(m["page"]),
                        m.get("where") or "", color=_INK)
            else:
                row(("Mentioned on page" if lone else "Also mentioned on "
                     "page") + ("s " if len(shown) > 1 else " ") + pgs + more,
                    color=_MUTED)
        for a in it.get("advice") or []:
            row("Next step: " + a["text"], font="heit", color=_MUTED)
        y[0] += 8

    t = report.get("toc") or {}
    if t.get("pages"):
        ok = len(t["entries"]) - len(t["unlinked"])
        item_head("Table of contents", FOUND,
                  f"{len(t['entries'])} section(s) listed on "
                  f"{page_range(t['pages'][0], t['pages'][-1])}",
                  f"{ok} of them are in this file and can be made clickable "
                  "in QuantiSheet." + (
                      f" {len(t['unlinked'])} listed section(s) are not in "
                      "this file - another volume, or a scanned heading:"
                      if t["unlinked"] else ""))
        for e in t["unlinked"][:12]:
            row(f"{e['number']} {e['title']}".strip(), "not in this file")
        if len(t["unlinked"]) > 12:
            row(f"and {len(t['unlinked']) - 12} more (listed in the Bid "
                "Prep window)", color=_MUTED)
    else:
        item_head("Table of contents", MENTIONED, "",
                  "No contents page listing section numbers was found.")

    # ---- draw it ---------------------------------------------------------
    out = fitz.open()
    n_cover = len(ops)
    foot = _latin("Bid Prep" + (f" - {project}" if project else ""))
    while width(foot, 7.5) > 380:
        foot = foot[:-4].rstrip() + "..."
    links = []
    for i, page_ops in enumerate(ops):
        page = out.new_page(width=W, height=H)
        sh = page.new_shape()
        for op in page_ops:
            if op[0] == "box":
                sh.draw_rect(fitz.Rect(*op[1:5]))
                sh.finish(fill=op[5], color=op[6], width=0.5 if op[6] else 0)
            elif op[0] == "pill":
                r = fitz.Rect(*op[1:5])
                sh.draw_rect(r, radius=0.5)
                sh.finish(fill=op[5], color=None, width=0)
            elif op[0] == "line":
                sh.draw_line((op[1], op[2]), (op[3], op[4]))
                sh.finish(color=op[5], width=op[6])
        sh.draw_line((L, H - 40), (R, H - 40))
        sh.finish(color=_RULE, width=0.6)
        sh.commit()
        for op in page_ops:
            if op[0] == "text":
                page.insert_text((op[1], op[2]), op[3], fontsize=op[4],
                                 fontname=op[5], color=op[6])
            elif op[0] == "link":
                links.append((i, op[1:5], op[5]))
        page.insert_text((L, H - 28), foot, fontsize=7.5, fontname="helv",
                         color=_MUTED)
        num = f"Summary page {i + 1} of {n_cover}"
        page.insert_text((R - width(num, 7.5), H - 28), num, fontsize=7.5,
                         fontname="helv", color=_MUTED)
    toc = [[1, "Bid Prep summary", 1]]
    for it, runs in carried:
        toc.append([1, it["label"], out.page_count + 1])
        for a, b in runs:
            toc.append([2, f"Spec book {page_range(a, b)}",
                        out.page_count + 1])
            base = out.page_count
            out.insert_pdf(doc, from_page=a, to_page=b, annots=False)
            # the cited sentences highlighted on the copies, so the
            # packet itself shows where each line came from
            for v in it["values"]:
                if a <= v["page"] <= b and v.get("rects"):
                    try:
                        cite.mark(out, base + v["page"] - a, v["rects"],
                                  f"{it['label']}: {v['text']}")
                    except Exception:                     # noqa: BLE001
                        pass
    for i, rect, at in links:
        if n_cover + at < out.page_count:
            out[i].insert_link({"kind": fitz.LINK_GOTO,
                                "from": fitz.Rect(*rect),
                                "page": n_cover + at,
                                "to": fitz.Point(0, 0)})
    out.set_toc(toc)
    out.set_metadata({"title": _latin("Bid Prep" + (
        f" - {project}" if project else "")), "creator": "QuantiSheet"})
    out.save(path, garbage=3, deflate=True)
    out.close()
    return path


def plain(report):
    """JSON-safe copy for the web (no sections' extra keys needed)."""
    r = dict(report)
    r["sections"] = [{"number": s["number"], "title": s["title"],
                      "start": s["start"], "end": s["end"]}
                     for s in report["sections"]]
    r["rows"] = [list(x) for x in lines(report)]
    return r
