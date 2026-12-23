"""Ask the Project (Nov 23, Jon: features like our competitors', built
ourselves). A question in plain words is answered from the job's own
papers: the open PDF (specs or drawings) and the Project Center records -
RFIs, submittals, daily logs, meetings and issues. The best-matching
passages are found here by word matching (no AI needed); when the AI on
this PC (the local AI runtime) is running it writes a short answer from those passages
only, citing them by number. Nothing leaves the PC.

    chunks = sources(doc, store)          -> [{"ref", "where", "text"}]
    hits = search(question, chunks, k)    -> best chunks, best first
    out = answer(question, chunks, ask)   -> {"answer", "hits", "ai",
                                              "direct"}

The first thing shown is a direct answer read out of the passages
(direct()): the figure with its sentence quoted and where it is, "left
blank for the bidder to fill in" when the form has a blank for it, or
"not stated" - for the common bid-day questions, however they are asked
(TOPICS). It needs no AI.
"""
import math
import re
from collections import Counter

CHUNK = 700                 # characters per passage
AI_CHARS = 6000             # passages sent to the local AI
STOP = set("""a an and are as at be by can do does for from has have how i
in into is it its may must of on or our shall should that the their there
these this to was we what when where which who will with would you your
any all about please tell me give show list find much many""".split())

RECORDS = (("rfi", "RFI", ("subject", "question", "suggestion", "answer",
                           "spec", "drawing", "location", "status")),
           ("submittal", "Submittal", ("title", "spec", "type", "status",
                                       "description")),
           ("daily", "Daily log", ("date", "work", "safety",
                                   "inspections_note")),
           ("meeting", "Meeting", ("title", "date", "notes", "minutes",
                                   "items")),
           ("issue", "Issue", ("title", "description", "status",
                               "resolution")))


def _words(text):
    out = []
    for w in re.findall(r"[a-z0-9][a-z0-9'\-./]*", (text or "").lower()):
        w = w.strip("'.-/")
        if not w or w in STOP:
            continue
        for suf in ("ings", "ing", "ies", "es", "ed", "s"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[:-len(suf)] + ("y" if suf == "ies" else "")
                break
        out.append(w)
    return out


# Words estimators and spec books use for the same thing: a question in
# one wording finds the passage in the other (at a lower weight than the
# word itself).
_SYNONYMS = (
    "warranty guarantee guaranty", "retainage retention retained withheld",
    "duration timeframe", "substitution substitute equivalent",
    "insurance liability coverage", "payment pay requisition invoice",
    "wage wages prevailing davis-bacon", "demolition demo removal",
    "cleanup cleaning clean", "inspection testing test",
    "closeout punch", "superintendent supervisor foreman",
    "submittal submission", "schedule timeline", "deadline due",
    "permit license", "hours workday", "addendum addenda",
    "parking staging laydown", "safety osha", "bond surety",
    "subcontractor subcontract", "tax taxes exempt")


def _syn_table():
    table = {}
    for group in _SYNONYMS:
        ws = {w for g in group.split() for w in _words(g)}
        for w in ws:
            table.setdefault(w, set()).update(ws - {w})
    return table


def _strip_running(texts):
    """The page texts without their running headers and footers: a line
    among a page's first or last three that repeats (page numbers aside)
    on a quarter of the pages is furniture, and it would otherwise match
    every question that shares a word with the project's name."""
    n = len(texts)
    if n < 4:
        return list(texts)

    def norm(line):
        return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line).strip().lower())

    edges, count = [], Counter()
    for t in texts:
        lines = [x for x in (t or "").splitlines() if x.strip()]
        idx = set(range(min(3, len(lines)))) | set(
            range(max(0, len(lines) - 3), len(lines)))
        keys = {i: norm(lines[i]) for i in idx}
        edges.append((lines, keys))
        count.update(set(keys.values()))
    need = max(4, n // 4)
    out = []
    for lines, keys in edges:
        drop = {i for i, k in keys.items()
                if count[k] >= need and len(k) > 2}
        # never empty a page: a page that is only its header keeps it
        if len(drop) == len(lines):
            drop = set()
        out.append("\n".join(x for i, x in enumerate(lines)
                             if i not in drop))
    return out


def _split(text, size=CHUNK):
    text = re.sub(r"\s+", " ", text or "").strip()
    # a fill-in line is a blank however long it is drawn
    text = re.sub(r"_{13,}", "_" * 12, text)
    text = re.sub(r"(?:\. ?){8,}", " ... ", text)
    if len(text) <= size:
        return [text] if text else []
    parts, cur = [], ""
    for s in re.split(r"(?<=[.;:])\s+", text):
        if len(cur) + len(s) > size and cur:
            parts.append(cur.strip())
            cur = ""
        cur += s + " "
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _flat(v):
    if isinstance(v, list):
        return " ".join(_flat(x) for x in v)
    if isinstance(v, dict):
        return " ".join(_flat(x) for x in v.values())
    return "" if v is None else str(v)


def sources(doc=None, store=None, doc_name=""):
    """Passages to search: each page of the open PDF in pieces, and each
    Project Center record."""
    chunks = []
    if doc is not None:
        texts = []
        for p in range(doc.page_count):
            try:
                texts.append(doc[p].get_text() or "")
            except Exception:                             # noqa: BLE001
                texts.append("")
        for p, t in enumerate(_strip_running(texts)):
            for piece in _split(t):
                chunks.append({"ref": ("page", p),
                               "where": f"{doc_name or 'PDF'} p. {p + 1}",
                               "text": piece})
    if store is not None:
        for coll, label, keys in RECORDS:
            try:
                recs = store.list(coll)
            except Exception:                             # noqa: BLE001
                continue
            for r in recs:
                no = r.get("_no") or r.get("number") or r.get("_n") or ""
                body = " ".join(f"{k}: {_flat(r.get(k))}" for k in keys
                                if _flat(r.get(k)).strip())
                for piece in _split(body, CHUNK * 2):
                    chunks.append({"ref": (coll, r.get("_id") or r.get("id")),
                                   "where": f"{label} {no}".strip(),
                                   "text": piece})
    for c in chunks:
        c["_w"] = Counter(_words(c["text"]))
    return chunks


# ---- a whole job folder ----------------------------------------------------

FOLDER_TYPES = (".pdf", ".txt", ".md")
MAX_FILES = 3000
MAX_FILE_MB = 400


def _cache_path(folder):
    import hashlib
    import os
    from . import settings
    key = hashlib.sha1(os.path.abspath(folder).lower().encode(
        "utf-8")).hexdigest()[:16]
    return os.path.join(settings.DIR, "ask_cache", key + ".json")


def _file_pages(path):
    """The text of each page of a PDF (one "page" for a text file)."""
    if path.lower().endswith(".pdf"):
        import fitz
        out = []
        d = fitz.open(path)
        try:
            if d.needs_pass:
                return None
            for p in range(d.page_count):
                try:
                    out.append(d[p].get_text() or "")
                except Exception:                         # noqa: BLE001
                    out.append("")
        finally:
            d.close()
        return _strip_running(out)
    with open(path, encoding="utf-8", errors="replace") as f:
        return [f.read(2_000_000)]


def folder_files(folder):
    """The files of the folder (and its sub-folders) that can be read,
    sorted, as paths relative to it."""
    import os
    out = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "~")))
        for n in sorted(names):
            if n.lower().endswith(FOLDER_TYPES) and not n.startswith("~"):
                out.append(os.path.relpath(os.path.join(root, n), folder))
            if len(out) >= MAX_FILES:
                return out
    return out


def folder_sources(folder, progress=None, cancelled=None, use_cache=True):
    """(chunks, report) for every PDF and text file under `folder`. Text
    is read once and remembered on this computer (by file date and size),
    so asking again is quick and only changed files are read again.
    report = {"files", "pages", "skipped": [(name, why)], "no_text": n}.
    Nothing is uploaded anywhere."""
    import json
    import os
    cache = {}
    cpath = _cache_path(folder)
    if use_cache:
        try:
            with open(cpath, encoding="utf-8") as f:
                cache = json.load(f)
        except (OSError, ValueError):
            cache = {}
    files = folder_files(folder)
    chunks, fresh = [], {}
    report = {"files": 0, "pages": 0, "skipped": [], "no_text": 0}
    for i, rel in enumerate(files):
        if cancelled and cancelled():
            break
        if progress:
            progress(i, len(files), rel)
        path = os.path.join(folder, rel)
        try:
            st = os.stat(path)
        except OSError as e:
            report["skipped"].append((rel, str(e)))
            continue
        if st.st_size > MAX_FILE_MB * 1024 * 1024:
            report["skipped"].append((rel, f"over {MAX_FILE_MB} MB"))
            continue
        stamp = [int(st.st_mtime), st.st_size]
        hit = cache.get(rel)
        if isinstance(hit, dict) and hit.get("stamp") == stamp:
            pages = hit.get("pages")
        else:
            try:
                pages = _file_pages(path)
            except Exception as e:                        # noqa: BLE001
                report["skipped"].append((rel, f"couldn't be read ({e})"))
                continue
            if pages is None:
                report["skipped"].append((rel, "has a password"))
                continue
        fresh[rel] = {"stamp": stamp, "pages": pages}
        report["files"] += 1
        report["pages"] += len(pages)
        if not any((t or "").strip() for t in pages):
            report["no_text"] += 1       # a scan: nothing to search
        for p, t in enumerate(pages):
            where = rel.replace(os.sep, "/")
            if path.lower().endswith(".pdf"):
                where += f" p. {p + 1}"
            for piece in _split(t):
                chunks.append({"ref": ("file", path, p), "where": where,
                               "text": piece,
                               "_w": Counter(_words(piece))})
    if use_cache and not (cancelled and cancelled()):
        try:
            os.makedirs(os.path.dirname(cpath), exist_ok=True)
            tmp = cpath + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(fresh, f)
            os.replace(tmp, cpath)
        except OSError:
            pass
    return chunks, report


def folder_report_text(report):
    t = (f"{report['files']} file(s), {report['pages']} page(s) read from "
         "the folder.")
    if report["no_text"]:
        t += (f" {report['no_text']} have no text to search (scans): run "
              "OCR on them first.")
    if report["skipped"]:
        t += (f" {len(report['skipped'])} skipped: "
              + "; ".join(f"{n} ({why})" for n, why in
                          report["skipped"][:5])
              + ("; ..." if len(report["skipped"]) > 5 else "") + ".")
    return t


# ---- what is being asked (bid-day questions, in a builder's words) ---------
# "contract duration", "days to completion" and "how long do we have to
# build it" are one question, and the spec book words it a fourth way
# ("TIME OF COMPLETION ... within 240 calendar days"). Each topic knows
# how the question is asked, how the documents word it, and what the
# figure looks like, so the answer is read out of the page with no AI
# (Dec 11, Jon: asked the contract duration several ways and got six
# walls of text).

_NW = (r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
       r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
       r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|"
       r"thousand)")
_NUM = (rf"(?:(?:{_NW}[\s-]+(?:and\s+)?)+\(\s*\d[\d,]*\s*\)|(?<![\d.,])\[?\d[\d,]*\]?"
        rf"|(?:{_NW}[\s-]+)*{_NW})")
_BLANK = r"_{3,}"
_FILL = r"(?:\s*\([^)]{0,40}\))?"            # "(Bidder to insert)"
_PCT = (rf"(?:(?:{_NW}[\s-]+)+(?:percent|per\s?cent)\s*\(\s*\d+(?:\.\d+)?\s*%"
        rf"\s*\)|\d+(?:\.\d+)?\s*(?:%|percent|per\s?cent)"
        rf"|(?:{_NW}[\s-]+)+(?:percent|per\s?cent))")
_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|"
          r"July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
          r"Nov(?:ember)?|Dec(?:ember)?)\.?")
_DATE = (rf"(?:(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s+)?{_MONTH}"
         r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}|\d{1,2}/\d{1,2}/\d{2,4})"
         r"(?:,?\s*(?:at\s+)?\d{1,2}(?::\d{2})?\s*[ap]\.?\s?m\.?)?")
_DAYS = (r"(?:consecutive\s+)?(?:calendar\s+|working\s+|business\s+|work\s+)?"
         r"(?:days|weeks|months)")
_MONEY = r"\$\s?\d[\d,]*(?:\.\d\d)?"
_PER_DAY = (r"\)?\s*(?:dollars\s*)?(?:\([^)]{0,30}\)\s*)?(?:per|for\s+each|each"
            r"|a)\s+(?:and\s+every\s+)?(?:consecutive\s+)?(?:calendar\s+|"
            r"working\s+)?day")

TOPICS = (
    {"key": "time", "label": "Contract time",
     "ask": r"contract\s+(?:time|duration|period|length)|\bduration\b|"
            r"time\s+(?:of|for|to)\s+(?:complet|build|construct|perform|"
            r"finish)|complet\w+\s+(?:time|date|deadline|period)|"
            r"days?\s+(?:to|for|of|until|till)\s+(?:complet|finish|build)|"
            r"(?:how\s+(?:long|many\s+days|much\s+time)|when)\b.*\b(?:build|"
            r"finish|complet|construct|done|work|job|project)|"
            r"substantial\w*\s+complet|final\s+completion|"
            r"(?:calendar|working)\s+days|construction\s+(?:time|period|"
            r"duration)|period\s+of\s+performance|project\s+(?:duration|"
            r"length|deadline)|deadline",
     "find": r"time\s+of\s+completion|time\s+for\s+completion|contract\s+"
             r"time|contract\s+period|substantial\w*\s+complet\w+|final\s+"
             r"completion|completion\s+(?:date|time)|complete\s+the\s+work|"
             r"completion\s+of\s+the\s+work|period\s+of\s+performance|"
             r"date\s+of\s+commencement",
     "anchor": r"complet\w*|contract\s+time|contract\s+period|contract\s+"
               r"duration|period\s+of\s+performance|time\s+of\s+performance",
     "avoid": r"notice\s+of\s+award|receipt\s+of\s+bids?|opening\s+of\s+bids"
              r"|bid\s+opening|(?<!final )payment|invoice|warrant\w*|correct\w*|"
              r"submit\w*|alternate|deduct|adjust\w*|claim|withdraw\w*|"
              r"bid\s+(?:security|guarant\w+|bond)|punch\s?list|"
              r"terminat\w*|retain\w*|prior\s+to|notif\w+|"
              r"execut\w+|inspect\w*|extension|extend\w*",
     "value": (rf"(?P<v>{_NUM}\s+{_DAYS})",
               rf"(?:on\s+or\s+before|no\s+later\s+than|not\s+later\s+than|"
               rf"by)\s+(?P<v>{_DATE})"),
     "blank": (rf"(?P<v>{_BLANK}{_FILL}\s*{_DAYS})",
               rf"(?:calendar\s+|working\s+)days[^.;_]{{0,60}}?(?P<v>{_BLANK})"),
     # "begin work within 10 days ... and complete it within 120"
     "not_after": r"(?:begin|commenc\w+|start|mobiliz\w+)\b[^.;]{0,30}$",
     "unit": "the number of days"},
    {"key": "ld", "label": "Liquidated damages",
     "ask": r"liquidated|\blds?\b|damages?\s+(?:per|a|each)\s+day|"
            r"(?:penalt\w+|fine|charge)\s+(?:per|a|each|for)\s+(?:day|late|"
            r"delay|finishing)|late\s+(?:penalt\w+|fee)|per\s+day\s+"
            r"(?:penalt\w+|damages?)",
     "find": r"liquidated\s+damages",
     "anchor": r"liquidated\s+damages|\bdamages\b",
     "avoid": r"",
     "value": (rf"(?P<v>{_MONEY}{_PER_DAY})",),
     "blank": (rf"(?P<v>\$\s*{_BLANK}{_PER_DAY})",),
     "unit": "the amount per day", "reach": 400},
    {"key": "bidbond", "label": "Bid security",
     "ask": r"bid\s+(?:bond|security|guarant\w+|deposit|surety)",
     "find": r"bid\s+(?:bond|security|guarant\w+|deposit)",
     "anchor": r"bid\s+(?:bond|security|guarant\w+|deposit)|base\s+bid|"
               r"certified\s+check|surety",
     "avoid": r"retain\w*|performance\s+bond|payment\s+bond",
     "value": (rf"(?P<v>{_PCT})",),
     "blank": (rf"(?P<v>{_BLANK}\s*(?:%|percent))",),
     "unit": "the percentage", "reach": 400},
    {"key": "bonds", "label": "Performance and payment bonds",
     "ask": r"performance\s+(?:and\s+payment\s+)?bonds?|payment\s+bonds?|"
            r"\bp\s?&\s?p\s+bonds?",
     "find": r"performance\s+bond|payment\s+bond|performance\s+and\s+"
             r"payment\s+bonds?",
     "anchor": r"performance\s+(?:and\s+payment\s+)?bonds?|payment\s+bonds?",
     "avoid": r"bid\s+(?:bond|security|guarant\w+)|retain\w*",
     # "each in an amount at least equal to the Contract Price" (EJCDC
     # 6.01) is the answer in words, with no percent sign
     "value": (rf"(?P<v>{_PCT})",
               r"(?P<v>(?:at\s+least\s+)?equal\s+to\s+(?:one\s+hundred\s+"
               r"percent\s+(?:\(100%\)\s+)?of\s+)?(?:the\s+)?(?:full\s+)?"
               r"contract\s+(?:price|sum|amount))",
               r"(?P<v>(?:the\s+)?(?:full|total)\s+(?:amount\s+of\s+the\s+)?"
               r"contract\s+(?:price|sum|amount))"),
     "blank": (), "unit": "the percentage"},
    {"key": "retainage", "label": "Retainage",
     "ask": r"retain\w*|retention|held\s+back|hold\s?back|withh\w+",
     "find": r"retainage|retention|retained",
     "anchor": r"retain\w*|retention|withh\w+",
     "avoid": r"bid\s+(?:bond|security|guarant\w+)",
     "value": (rf"(?P<v>{_PCT})",),
     "blank": (rf"(?P<v>{_BLANK}\s*(?:%|percent))",),
     "unit": "the percentage"},
    {"key": "warranty", "label": "Warranty",
     "ask": r"warrant\w*|guarantee\s+period",
     "find": r"warrant\w+",
     "anchor": r"warrant\w*|guarant\w+",
     "avoid": r"",
     "value": (rf"(?P<v>{_NUM}[\s-]+(?:years?|months?))",),
     "blank": (), "unit": "how long"},
    {"key": "prebid", "label": "Pre-bid meeting",
     "ask": r"pre-?\s?bid|pre-?\s?proposal|site\s+visit|walk-?\s?through",
     "find": r"pre-?\s?bid\s+(?:meeting|conference)|site\s+visit|"
             r"pre-?\s?proposal\s+(?:meeting|conference)",
     "anchor": r"pre-?\s?bid|pre-?\s?proposal|site\s+visit|conference",
     "avoid": r"",
     "value": (rf"(?P<v>{_DATE})",),
     "blank": (), "unit": "the date"},
    {"key": "biddue", "label": "Bids due",
     "ask": r"bids?\s+(?:are\s+|is\s+)?(?:due|open\w*|received)|bid\s+(?:date|"
            r"day|opening|deadline|time)|(?:when|where|what\s+time)\b.*\b"
            r"bids?\b|due\s+date",
     "find": r"bids?\s+(?:will\s+|shall\s+|must\s+)?(?:be\s+)?(?:received|"
             r"opened|due)|sealed\s+(?:bids|proposals)|bid\s+opening|"
             r"receipt\s+of\s+bids|invitation\s+(?:to|for)\s+bids?|"
             r"advertisement\s+for\s+bids",
     "anchor": r"bids?\b|proposals?\b",
     "avoid": r"pre-?\s?bid|conference|site\s+visit|question|addend\w+|"
              r"dated|complet\w+",
     "value": (rf"(?P<v>{_DATE})",),
     "blank": (), "unit": "the date"},
)
for _t in TOPICS:
    for _k in ("ask", "find", "anchor", "avoid"):
        _t["_" + _k] = re.compile(_t[_k] or r"(?!x)x", re.I)
    _t["_value"] = [re.compile(v, re.I) for v in _t["value"]]
    _t["_blank"] = [re.compile(v, re.I) for v in _t["blank"]]


def topic(question):
    """The bid-day topic the question is about, or None."""
    for t in TOPICS:
        if t["_ask"].search(question or ""):
            return t
    return None


def _sentences(text):
    """(start, end) of each sentence of a passage. A list letter or a
    paragraph number ("A.", "1.5", "No.") doesn't end one, so a heading
    stays with the sentence under it."""
    spans, start = [], 0
    for m in re.finditer(r"(?<=[.;?!])\s+(?=[A-Z0-9(\[$_\"'])", text):
        if re.search(r"(?:^|[\s(])(?:[A-Za-z]|\d{1,3}(?:\.\d{1,3})*|No|Nos|"
                     r"Mr|Ms|Mrs|Dr|St|Inc|Co|Ltd|Art|Sec|Div|approx|min|"
                     r"max|a\.m|p\.m)\.$", text[:m.start()]):
            continue
        if m.start() > start:
            spans.append((start, m.start()))
        start = m.end()
    if len(text) > start:
        spans.append((start, len(text)))
    return spans


def _near(rx, text, at, end):
    """How far (characters) the nearest match of rx is from [at, end)."""
    best = None
    for m in rx.finditer(text):
        d = 0 if m.start() < end and m.end() > at else \
            (at - m.end() if m.end() <= at else m.start() - end)
        if best is None or d < best:
            best = d
    return best


def _word_marks(text, q, t=None):
    """[(start, end)] of the question's words (and the topic's own
    wording) in the text, merged, to show them highlighted."""
    spans = []
    for w in set(q):
        if len(w) < 3 and not w.isdigit():
            continue
        for m in re.finditer(r"(?<![A-Za-z0-9])" + re.escape(w) +
                             r"(?:e?s|ed|ing|ings|ion|ions|y|ies)?"
                             r"(?![A-Za-z0-9])", text, re.I):
            spans.append((m.start(), m.end()))
    if t is not None:
        spans += [(m.start(), m.end()) for m in t["_find"].finditer(text)]
    spans.sort()
    out = []
    for a, b in spans:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


def _clip(text, a, b, marks=(), size=340, focus=None):
    """The sentence text[a:b] to show; when it is longer than `size`,
    the part of it around `focus` (a span), cut at words:
    (piece, marks moved to it)."""
    lo, hi = a, b
    if b - a > size:
        f0, f1 = focus or (a, a)
        lo = max(a, min(f0 - (size - (f1 - f0)) * 2 // 3, b - size))
        hi = min(b, lo + size)
        if lo > a:
            lo = text.find(" ", lo, max(lo, f0)) + 1 or lo
        if hi < b:
            cut = text.rfind(" ", max(f1, lo), hi)
            hi = cut if cut > f1 else hi
    raw = text[lo:hi]
    lead = len(raw) - len(raw.lstrip())
    piece = ("… " if lo > a else "") + raw.strip() + (" …" if hi < b else "")
    add = (2 if lo > a else 0) - lo - lead
    moved = [(max(s, lo + lead) + add, min(e, hi) + add) for s, e in marks
             if e > lo + lead and s < hi]
    return piece, moved


def search(question, chunks, k=6):
    """The passages that best match the question, best first: BM25 word
    scoring, a bonus for the question's words appearing together, and -
    when the question is a known bid-day topic - a bonus for passages
    that word it the way spec books do ("TIME OF COMPLETION", "Contract
    Time") or carry its figure. Passages far weaker than the best are
    left out instead of padding the list."""
    q = _words(question)
    t = topic(question)
    if (not q and t is None) or not chunks:
        return []
    n = len(chunks)
    avg = sum(sum(c["_w"].values()) for c in chunks) / n or 1
    # the question's words, and the other words for them at 0.6
    weight = {w: 1.0 for w in q}
    syn = _syn_table()
    for w in set(q):
        for o in syn.get(w, ()):
            weight.setdefault(o, 0.6)
    df = Counter()
    for c in chunks:
        for w in weight:
            if w in c["_w"]:
                df[w] += 1
    scored = []
    for c in chunks:
        tf, ln, s = c["_w"], sum(c["_w"].values()) or 1, 0.0
        for w, wt in weight.items():
            if w not in tf:
                continue
            idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
            s += wt * idf * tf[w] * 2.2 / (
                tf[w] + 1.2 * (0.25 + 0.75 * ln / avg))
        text = c["text"]
        cands = []
        if t is not None:
            found = list(t["_find"].finditer(text))
            if found:
                s += 3.0 + min(2, len(found) - 1) * 0.5
                # a heading in capitals: the article about it
                if any(text[m.start():m.end()].isupper() for m in found):
                    s += 2.0
            cands = _candidates(t, text)
            if cands:
                s += 6.0 if cands[0]["kind"] == "value" else 3.0
        if s <= 0:
            continue
        low = text.lower()
        for a, b in zip(q, q[1:]):
            if re.search(re.escape(a) + r"\w*\W+(?:\w+\W+){0,2}" +
                         re.escape(b), low):
                s += 1.0
        scored.append((s, c, cands))
    scored.sort(key=lambda x: -x[0])
    if scored:
        floor = scored[0][0] * 0.4
        scored = [x for x in scored if x[0] >= floor]
    out = []
    for s, c, cands in scored[:k]:
        h = dict(c, score=round(s, 3))
        marks = _word_marks(c["text"], list(weight), t)
        focus = None
        if cands:
            (a, b), focus = cands[0]["sent"], cands[0]["span"]
        elif marks:
            a, b = _best_sentence(c["text"], marks)
            focus = next((m for m in marks if m[0] >= a and m[1] <= b),
                         None)
        else:
            a, b = 0, len(c["text"])
        h["quote"], h["marks"] = _clip(c["text"], a, b, marks, focus=focus)
        h["_cands"] = cands
        out.append(h)
    return out


def _best_sentence(text, marks, size=340):
    """The sentence holding the most different marked words, with the
    sentences after it while they add more of them (a heading, then the
    line under it that answers)."""
    sents = _sentences(text)

    def words(a, b):
        return {text[s:e].lower() for s, e in marks if s >= a and e <= b}
    best, at = -1, 0
    for i, (a, b) in enumerate(sents):
        n = len(words(a, b))
        if n > best:
            best, at = n, i
    if not sents:
        return 0, len(text)
    a, b = sents[at]
    have = words(a, b)
    for a2, b2 in sents[at + 1:]:
        more = words(a2, b2) - have
        if not more or b2 - a > size:
            break
        b, have = b2, have | more
    return a, b


def _candidates(t, text):
    """The places in a passage that state the topic's figure (kind
    "value") or leave a blank for it (kind "blank"), best first. A figure
    counts only when the topic's own words are close by and nothing
    nearer says it is about something else (10 days after the Notice of
    Award is not the contract time)."""
    out = []
    reach = t.get("reach", 220)
    for a, b in _sentences(text):
        sent = text[a:b]
        for kind, rxs in (("value", t["_value"]), ("blank", t["_blank"])):
            for rx in rxs:
                for m in rx.finditer(sent):
                    s, e = m.span("v")
                    if kind == "value" and "_" in m.group("v"):
                        continue
                    da = _near(t["_anchor"], sent, s, e)
                    if da is None or da > reach:
                        continue
                    dv = _near(t["_avoid"], sent, s, e)
                    if dv is not None and dv < 90 and dv <= da:
                        continue
                    if t.get("not_after") and re.search(
                            t["not_after"], sent[:s], re.I):
                        continue
                    what, close = "", 1 - da / (reach + 1)
                    if t["key"] == "time":
                        what, close = _time_what(sent, s, e, close)
                        if what is None:
                            continue
                    out.append({"kind": kind, "sent": (a, b),
                                "span": (a + s, a + e), "what": what,
                                "value": " ".join(m.group("v").split()),
                                "close": close})
    out.sort(key=lambda c: (c["kind"] != "value", -c["close"]))
    # the same spot found twice (a date inside a longer match)
    seen, keep = [], []
    for c in out:
        if any(c["span"][0] < e and c["span"][1] > s for s, e in seen):
            continue
        seen.append(c["span"])
        keep.append(c)
    return keep


_AFTER_SC = re.compile(r"\s*(?:after|from|of|following)\s+(?:the\s+)?(?:date\s+"
                       r"of\s+)?substantial\s+completion", re.I)
_MILESTONE = re.compile(r"substantial\w*\s+complet\w+|final\s+completion|"
                        r"final\s+payment", re.I)


def _time_what(sent, s, e, close):
    """What a number of days is for: substantial or final completion (the
    milestone named last before it). Days counted from substantial
    completion are the extra for final completion, not the contract
    time, so they rank under it."""
    if _AFTER_SC.match(sent, e):
        if not re.search(r"final\s+(?:completion|payment)|fully\s+complet",
                         sent[:s], re.I):
            return None, close      # closeout papers due 30 days after it
        return "final completion, counted from substantial completion", \
            close - 1.5
    last = None
    for m in _MILESTONE.finditer(sent, 0, s):
        last = m
    if last is None:
        m = _MILESTONE.search(sent, e, min(len(sent), e + 80))
        last = m
    if last is None:
        return "", close
    w = last.group(0).lower()
    return ("substantial completion" if w.startswith("substantial")
            else "final completion"), close


def _tidy_value(v):
    v = re.sub(r"[\[\]]", "", v)
    # "three hundred sixty-five (365)" and "five percent (5%)": the figure
    v = re.sub(rf"(?:{_NW}[\s-]+(?:and\s+)?)+\(\s*(\d[\d,]*)\s*\)", r"\1", v,
               flags=re.I)
    v = re.sub(rf"(?:{_NW}[\s-]+)+(?:percent|per\s?cent)\s*\(\s*(\d+(?:\.\d+)?"
               r"\s*%)\s*\)", r"\1", v, flags=re.I)
    v = re.sub(r"^\$\s+", "$", v)
    v = re.sub(r"\)\s*(?=per|for each|each|a\b)", " ", v)
    v = re.sub(r"\s*\([^)]*\)\s*(?=per|for each|each)", " ", v) \
        if v.startswith("$") else v
    return " ".join(v.split()).strip(" ,.;:")


def direct(question, hits, chunks=None):
    """A short answer read straight out of the passages, with no AI:

    {"kind": "value"   the documents state it: "headline" is the figure
             "blank"   the documents leave a blank to be filled in
             "missing" a known bid-day question, but nothing states it
             "closest" not a known question: the best-matching sentence,
     "label", "headline", "detail", "quote", "marks", "value_mark",
     "where", "ref", "more": [the same, for other places that state it]}

    or None when nothing matched at all. Every answer is words found on
    a page, quoted with where they are."""
    if not hits:
        return None
    t = topic(question)
    q = _words(question)
    if t is None:
        h = hits[0]
        return {"kind": "closest", "label": "", "headline": "",
                "detail": "Closest match - read it to check it answers "
                          "your question.",
                "quote": h["quote"], "marks": h["marks"],
                "value_mark": None, "where": h["where"], "ref": h["ref"],
                "more": []}
    top = hits[0]["score"] or 1
    found = []
    for rank, h in enumerate(hits):
        for c in h.get("_cands") or []:
            marks = _word_marks(h["text"], q, t)
            quote, moved = _clip(h["text"], c["sent"][0], c["sent"][1],
                                 marks, size=420, focus=c["span"])
            vm = (_clip(h["text"], c["sent"][0], c["sent"][1], [c["span"]],
                        size=420, focus=c["span"])[1] or [None])[0]
            bonus = 0.0
            if c["what"] and re.search(c["what"].split(",")[0], question
                                       or "", re.I):
                bonus = 0.8                 # asked for this milestone
            found.append({
                "kind": c["kind"], "value": _tidy_value(c["value"]),
                "what": c["what"],
                "quote": quote,
                "marks": moved,
                "value_mark": vm, "where": h["where"], "ref": h["ref"],
                "_s": (4 if c["kind"] == "value" else 2) + c["close"]
                + 1.5 * h["score"] / top - 0.01 * rank + bonus})
    if not found:
        return {"kind": "missing", "label": t["label"],
                "headline": "not stated in what was searched",
                "detail": f"No sentence gives {t['unit']}. The closest "
                          "passages are below; it may be in a part of the "
                          "documents that isn't in this search (the "
                          "agreement, the supplementary conditions or an "
                          "addendum).",
                "quote": "", "marks": [], "value_mark": None,
                "where": "", "ref": None, "more": []}
    found.sort(key=lambda f: -f["_s"])
    best = found[0]
    more, seen = [], {(best["kind"], best["value"].lower())}
    for f in found[1:]:
        key = (f["kind"], f["value"].lower())
        if key in seen or (f["kind"] == "blank" and best["kind"] == "blank"
                           and f["where"] == best["where"]):
            continue
        seen.add(key)
        more.append(f)
    out = dict(best, label=t["label"], more=more[:3])
    if best["kind"] == "value":
        out["headline"] = best["value"] + (
            f" to {best['what']}" if best["what"] and "," not in
            best["what"] else "")
        others = [m for m in more if m["kind"] == "value"]
        out["detail"] = (
            "More than one figure was found - read each; they may be for "
            "different things, or an addendum may change one." if others
            else "")
    else:
        who = "the bidder" if re.search(
            r"bidder|undersigned|proposer|offeror", best["quote"], re.I) \
            else "whoever fills in the form"
        out["headline"] = f"left blank for {who} to fill in"
        out["detail"] = (
            f"The documents searched don't give {t['unit']}. "
            f"{best['where']} has a blank for it, to be written in by "
            f"{who}.")
    for f in [out] + out["more"]:
        f.pop("_s", None)
    return out


_FACT_KIND = {"answered": "value", "blank_for_bidder": "blank",
              "needs_check": "check", "not_in_book": "missing"}


def from_facts(question, facts, chunks=()):
    """The direct answer from the book's bid facts (bidfacts.py) when the
    question is about one - the same answer Bid Prep shows, with its
    badge, quote and page - or None. Two facts asked together ("alternates
    or allowances?") come as the answer and its "more"."""
    from . import bidfacts
    if not facts:
        return None
    keys = [k for k in bidfacts.for_questions(question) if k in facts]
    if not keys:
        return None
    where_of = {}
    for c in chunks or ():
        if c["ref"][0] == "page":
            where_of.setdefault(c["ref"][1], c["where"])

    def where(p):
        return "" if p is None else where_of.get(p, f"PDF p. {p + 1}")

    def mark(quote, value, blank=False):
        if blank and quote:
            b = re.search(r"(?:_{3,}|\[[^\]]{0,40}\])(?:\s*\([^)]{0,40}\))?"
                          r"(?:\s*(?:consecutive\s+)?(?:calendar\s+|working"
                          r"\s+)?days)?", quote)
            return (b.start(), b.end()) if b else None
        m = re.search(r"\$?\d[\d,]*(?:\.\d+)?", value or "")
        if not m or not quote:
            return None
        at = quote.find(m.group(0))
        if at < 0:
            at = quote.find(m.group(0).lstrip("$"))
            if at < 0:
                return None
            return (at, at + len(m.group(0).lstrip("$")))
        return (at, at + len(m.group(0)))

    def one(f, lead=False):
        kind = _FACT_KIND[f["status"]]
        return {"kind": kind, "status": f["status"], "fact": f["key"],
                "badge": bidfacts.BADGE[f["status"]],
                "value": f["answer"] if lead else
                f"{f['label']}: {f['answer']}",
                "what": "", "quote": f["quote"], "marks": [],
                "value_mark": mark(f["quote"], f["value"],
                                   f["status"] == "blank_for_bidder"),
                "where": where(f["page"]),
                "ref": ("page", f["page"]) if f["page"] is not None
                else None}
    f = facts[keys[0]]
    out = one(f, True)
    out.update(label=f["label"], headline=f["answer"].rstrip("."),
               detail=f["where"], changed=f.get("changed"))
    more = [one(facts[k]) for k in keys[1:]]
    seen = {f["page"]}
    for s in f["sources"][1:]:
        # the other places that state it
        if s["page"] in seen or len(more) >= 4:
            continue
        seen.add(s["page"])
        more.append({"kind": "also", "status": f["status"],
                     "fact": f["key"], "badge": "",
                     "value": s.get("value") or "also on this page",
                     "what": "", "quote": s["quote"], "marks": [],
                     "value_mark": mark(s["quote"], s.get("value")),
                     "where": where(s["page"]), "ref": ("page", s["page"])})
    out["more"] = more
    return out


def direct_text(d):
    """The direct answer as one plain line, to say, copy or put in a
    report; "" when there is none."""
    if not d:
        return ""
    if d.get("fact"):
        t = f"{d['label']}: {d['headline']}"
        t += f" ({d['where']})." if d["where"] else "."
        if d["kind"] in ("missing", "check") and d["detail"]:
            t += " " + d["detail"]
        for m in d["more"]:
            if m["kind"] != "also":
                t += f" {m['value']}" + (f" ({m['where']})."
                                         if m["where"] else "")
        return " ".join(t.replace("..", ".").split())
    if d["kind"] == "closest":
        return f"Closest match, from {d['where']}: {d['quote']}"
    t = f"{d['label']}: {d['headline']}"
    if d["kind"] == "value":
        t += f" ({d['where']})."
        for m in d["more"]:
            if m["kind"] == "value":
                t += (f" Also {m['value']}"
                      + (f" ({m['what']})" if m.get("what") else "")
                      + f", {m['where']}.")
        return t
    return t + ". " + d["detail"]


def plain(res, scope=None):
    """An answer as plain data (for the web version and for files): the
    passages without their word counts."""
    def hit(h):
        return {"where": h["where"], "quote": h["quote"],
                "marks": [list(m) for m in h["marks"]],
                "text": h["text"], "score": h["score"],
                "page": h["ref"][1] if h["ref"][0] == "page" else None}

    def one(d):
        return {"kind": d["kind"], "value": d.get("value", ""),
                "badge": d.get("badge", ""), "status": d.get("status", ""),
                "fact": d.get("fact", ""),
                "what": d.get("what", ""), "quote": d["quote"],
                "marks": [list(m) for m in d["marks"]],
                "value_mark": list(d["value_mark"]) if d["value_mark"]
                else None, "where": d["where"],
                "page": d["ref"][1] if d["ref"] and d["ref"][0] == "page"
                else None}
    d = res.get("direct")
    out = {"answer": res.get("answer") or "", "ai": bool(res.get("ai")),
           "error": res.get("error") or "",
           "hits": [hit(h) for h in res.get("hits") or []],
           "direct": None, "text": direct_text(d),
           "searched": scope or {"text": "", "warn": ""}}
    if d:
        out["direct"] = dict(one(d), label=d["label"],
                             headline=d["headline"], detail=d["detail"],
                             more=[one(m) for m in d["more"]])
    return out


def searched(chunks, page_count=None, doc_name="", folder_report=None,
             folders=True):
    """What the search read, in words, so nobody takes an answer from
    part of the documents for one from all of them:
    {"text", "warn": a caution or ""}. folders=False where there is no
    job folder to add (the web version)."""
    pages = {c["ref"][1] for c in chunks if c["ref"][0] == "page"}
    recs = sum(1 for c in chunks if c["ref"][0] not in ("page", "file"))
    parts, warn = [], []
    if page_count:
        parts.append(f"{doc_name or 'the open PDF'} "
                     f"({page_count} page{'s' if page_count != 1 else ''})")
        blank = page_count - len(pages)
        if blank > 0 and blank >= max(2, page_count // 10):
            warn.append(
                f"{blank} of its {page_count} pages have no text that can "
                "be searched (scanned pages) - use Make Searchable (OCR) "
                "first.")
        if re.search(r"\bbid\s*prep\b", doc_name or "", re.I):
            warn.append(
                "This file is a Bid Prep packet: only the pages Bid Prep "
                "pulled out, not the whole spec book. Open the full book "
                + ("(or add the job's folder) " if folders else "")
                + "to search all of it.")
    if folder_report:
        parts.append(f"{folder_report.get('files', 0)} file(s) in the job "
                     f"folder ({folder_report.get('pages', 0)} pages)")
    if recs:
        parts.append("this job's records")
    return {"text": "Searched " + (", ".join(parts) or "nothing yet") + ".",
            "warn": " ".join(warn)}


def prompt(question, hits):
    src, n = [], 0
    for i, h in enumerate(hits, 1):
        t = f"[{i}] ({h['where']}) {h['text']}"
        if n + len(t) > AI_CHARS:
            break
        src.append(t)
        n += len(t)
    return ("You answer questions about a construction project using ONLY "
            "the numbered sources below (from the project's specifications, "
            "drawings and records). Answer in 1 to 4 sentences and cite the "
            "sources you used like [1] or [2]. If the sources don't answer "
            "the question, say: Not found in the project documents. Do not "
            "guess and do not add numbers that are not in the sources.\n\n"
            "SOURCES:\n" + "\n".join(src) + f"\n\nQUESTION: {question}\n"
            "ANSWER:")


NOT_FOUND = "Not found in these documents."


def relevant(question, hits):
    """The passages that are about the question: a known bid-day topic's
    own passages, or ones holding at least half of the question's words
    (two of them when it has two or more). Six passages that share one
    common word with the question are not an answer."""
    q = set(_words(question))
    if not q:
        return hits
    need = 1 if len(q) == 1 else max(2, math.ceil(len(q) / 2))
    syn = _syn_table()
    out = []
    for h in hits:
        have = set(h.get("_w") or ())
        got = sum(1 for w in q if w in have or syn.get(w, set()) & have)
        if h.get("_cands") or got >= need:
            out.append(h)
    return out


def answer(question, chunks, ask=None, use_ai=True, k=6, facts=None):
    """{"answer": the AI's text or "", "hits": passages, "ai": bool,
    "error", "direct": the answer}. `facts`: the open book's bid facts
    ({key: fact} from bidfacts / Bid Prep); a question about one is
    answered from it (the same answer Bid Prep shows), else from the
    passages (direct()). Nothing relevant: "Not found in these
    documents", never a list of passages that only share a word."""
    hits = search(question, chunks, k)
    fact = from_facts(question, facts, chunks) if facts else None
    if fact is None:
        hits = relevant(question, hits)
    out = {"answer": "", "hits": hits, "ai": False, "error": "",
           "direct": fact or direct(question, hits)}
    if not hits:
        if fact is None:
            out["answer"] = NOT_FOUND
        return out
    if not use_ai:
        return out
    if ask is None:
        from .ai import review

        def ask(pr):
            return review.stream(pr, num_ctx=4096, num_predict=220)
    try:
        text = ask(prompt(question, hits)) or ""
    except Exception as e:                                # noqa: BLE001
        out["error"] = str(e)
        return out
    return finish(out, text, hits, fact)


def finish(out, text, hits, fact=None):
    """The AI's text checked before it is shown (also for the web build's
    AI summary, Dec 22, whose text comes back from the phone): citations
    to sources that weren't given dropped, and any number that isn't in
    the sources drops the whole text."""
    text = re.sub(r"\s+", " ", text or "").strip()
    # a citation to a source that wasn't given is dropped, not trusted
    text = re.sub(r"\[(\d+)\]", lambda m: m.group(0)
                  if 1 <= int(m.group(1)) <= len(hits) else "", text)
    # a model that answered with sources sometimes adds "Not found..." at
    # the end as well - keep the answer, drop the contradiction
    if re.search(r"\[\d+\]", text):
        text = re.sub(r"\s*Not found in the project documents\.?\s*$", "",
                      text).strip()
    # the AI may put it in other words, never in other numbers: a
    # figure that isn't in what it was given (for a bid fact, in the
    # fact's own quotes) drops its whole text
    if fact is not None:
        given = " ".join([fact["headline"], fact["quote"]] + [
            m["quote"] + " " + m["value"] for m in fact["more"]])
    else:
        given = " ".join(h["text"] for h in hits)
    have = set(re.findall(r"\d+(?:\.\d+)?", given.replace(",", "")))
    said = re.findall(r"\d+(?:\.\d+)?", re.sub(r"\[\d+\]", "", text)
                      .replace(",", ""))
    if any(n not in have for n in said):
        out["error"] = ("The AI's summary gave a number that isn't in the "
                        "sources, so it was left out.")
        return out
    out.update(answer=text, ai=True)
    return out
