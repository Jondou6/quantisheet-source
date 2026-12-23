"""Batch Compliance & Redaction: a whole folder of PDFs, redacted and proven.

Feature #6, phase 1 (chief's brief, Jon's yes on Dec 22). For every PDF in a
folder, in name order:

1. find every match of the rules - keywords, regular expressions and the
   built-in patterns (SSNs, card numbers, phone numbers, email addresses,
   dates; pdfcore.PATTERNS, the same search as Document > Search & Redact);
2. redact them with the desktop's own redaction (text, line art and image
   pixels under each box are removed, and form fields and markups over it
   go too - app/redaction.py, app/webredact.py);
3. optionally remove hidden information (pdfcore2.sanitize);
4. optionally add Bates numbers, continuous across the whole batch, and a
   retention stamp ("Retain until 2033-12-31") on every page;
5. write the file in full (no older revision kept inside it) and read it
   back to prove it:
   * proof(): box by box, no text, line art, image pixels or form field is
     left inside any box (redaction.proof);
   * leak_check(): the words that were under the boxes are not anywhere in
     the file - page text, markups, fields, properties, XMP, embedded files,
     every object and stream (webredact.leaks);
   * the rules are searched again and find nothing;
   * Remove Hidden Information's own checks all pass (when it was asked for);
   * every page carries its Bates number (when asked for);
   * no page is a scanned picture with no text to search (unless allowed:
     a picture's words can't be read, so they can't be proven gone).

A file that passes every check is "proven" and goes in the output folder.
One that doesn't is "not proven" and never goes there (fail closed, chief's
brief): it is kept in a folder beside it, "<output> - NOT PROVEN (do not
send)", with the reasons in the report. A locked (encrypted) or unreadable
file is "failed" and nothing is written for it. Any file not proven makes
the command exit 2.

A rules file (--profile rules.json, load_profile) holds the same settings:
keywords, regexes, patterns, fixed page boxes, Bates prefix / digits /
start, a retention or confidentiality stamp (its words and where it goes),
sanitize, and an optional digital signature (desktop only: the signing
code isn't in the web version).

Every run writes manifest.json (SHA-256 of every source and output file, the
rules, the counts and each check) and compliance_manifest.pdf (the same, for
people). The words being redacted are never written into either: keywords
and custom regular expressions are listed by their SHA-256 only, and leak
results name the place, not the word.

Everything runs on this computer (PyMuPDF only). Nothing is sent anywhere,
so the same module runs in the browser too (Pyodide).
"""
import datetime
import hashlib
import html
import json
import os
import re

import fitz

from . import pii_detect
from . import pdfcore, redaction, webredact

TOOL = "QuantiSheet Batch Compliance & Redaction"
NOT_PROVEN_DIR = "NOT PROVEN (do not send)"   # beside the output folder
POSITIONS = ("bottom-left", "bottom-center", "bottom-right", "top-left",
             "top-center", "top-right")
MANIFEST_JSON = "manifest.json"
MANIFEST_PDF = "compliance_manifest.pdf"

PROVEN, NOT_PROVEN, FAILED = "proven", "not proven", "failed"

# the built-in patterns, their short names and the presets (pii_detect)
ALIASES = pii_detect.ALIASES
PRESETS = pii_detect.PRESETS

_MARGIN = 40
_FONT = 9
_HITS_PER_FILE = 20000
OCR_MIN_CONF = 10        # keep faint words: a dropped number can't be found


def pattern_name(name):
    """'ssn' / 'SSNs' -> 'SSNs' (pii_detect.PATTERNS); ValueError if unknown."""
    return pii_detect.pattern_name(name)


def _sha(data):
    return hashlib.sha256(data if isinstance(data, bytes)
                          else str(data).encode("utf-8")).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---- the rules ----------------------------------------------------------------

class Rules:
    """What to redact. `keywords`: words or phrases; `regexes`: regular
    expressions; `patterns`: built-in pattern names (pii_detect.PATTERNS
    or ALIASES); `preset`: one of PRESETS, whose patterns are added.
    Keywords match whole words unless whole_word is False. `keep_partial`
    (court filing, FRCP 5.2): SSNs, taxpayer IDs, account and card numbers
    keep their last 4 digits, dates of birth their year."""

    def __init__(self, keywords=(), regexes=(), patterns=(), case=False,
                 whole_word=True, preset=None, keep_partial=None):
        self.keywords = [k.strip() for k in keywords if k and k.strip()]
        self.regexes = [r for r in regexes if r and r.strip()]
        self.preset = None
        pats = list(patterns)
        partial = False
        if preset:
            self.preset, spec = pii_detect.preset(preset)
            pats = list(spec["patterns"]) + pats
            partial = spec["keep_partial"]
        self.patterns = []
        for p in pats:
            n = pattern_name(p)
            if n not in self.patterns:
                self.patterns.append(n)
        self.keep_partial = bool(partial if keep_partial is None
                                 else keep_partial)
        self.case = bool(case)
        self.whole_word = bool(whole_word)
        for r in self.regexes:
            try:
                re.compile(r)
            except re.error as e:
                raise ValueError(f"the regular expression {r!r} isn't "
                                 f"valid: {e}") from e
        self._finder = None

    def empty(self):
        return not (self.keywords or self.regexes or self.patterns)

    def finder(self):
        if self._finder is None:
            self._finder = pii_detect.Finder(
                self.patterns, self.keywords, self.regexes, case=self.case,
                whole_word=self.whole_word, keep_partial=self.keep_partial)
        return self._finder

    def describe(self):
        """For the manifest: what was searched for, without the words."""
        return {
            "preset": self.preset,
            "keywords": [{"label": f"keyword {i}", "sha256": _sha(k)}
                         for i, k in enumerate(self.keywords, 1)],
            "regular_expressions": [
                {"label": f"regular expression {i}", "sha256": _sha(r)}
                for i, r in enumerate(self.regexes, 1)],
            "patterns": list(self.patterns),
            "keep_last4_and_year": self.keep_partial,
            "case_sensitive": self.case,
            "whole_words": self.whole_word}


class Options:
    """bates_prefix None: no Bates numbers. retain_until: a date (or
    'YYYY-MM-DD'); retain_years: years from today. stamp_text: the
    retention / confidentiality stamp's words ({retain_until}, {date} and
    {operator} are filled in); without it, a retention date gives
    "Retain until <date>". stamp_position: one of POSITIONS. boxes: fixed
    areas redacted on every file, [{"page": 1-based or "all", "rect":
    [x0, y0, x1, y1]}] in points as the page is seen, from its top left.
    sign: None, or {"cert", "key", "name", "reason"} (cert and key
    optional: QuantiSheet's own self-signed key). allow_scans: accept pages
    that are only pictures."""

    def __init__(self, bates_prefix=None, bates_start=1, bates_digits=6,
                 retain_until=None, retain_years=None,
                 retention_label="Retain until", sanitize=False,
                 strip_job=False, allow_scans=False, ocr=False, recursive=False,
                 fill=redaction.FILL, stamp_text=None,
                 stamp_position="bottom-left", boxes=(), sign=None,
                 operator=None):
        self.bates_prefix = bates_prefix if bates_prefix else None
        self.bates_start = int(bates_start)
        self.bates_digits = int(bates_digits)
        if self.bates_start < 0:
            raise ValueError("the first Bates number can't be negative")
        if not 1 <= self.bates_digits <= 12:
            raise ValueError("Bates digits must be 1 to 12")
        self.retain_until = _retention_date(retain_until, retain_years)
        self.retention_label = (retention_label or "Retain until").strip()
        self.stamp_text = (stamp_text or "").strip() or None
        self.stamp_position = (stamp_position or "bottom-left").strip().lower()
        if self.stamp_position not in POSITIONS:
            raise ValueError(f"stamp position {stamp_position!r}: use one of "
                             + ", ".join(POSITIONS))
        self.boxes = _boxes(boxes)
        self.sign = _sign(sign)
        self.operator = (operator or "").strip() or _operator()
        self.sanitize = bool(sanitize)
        self.strip_job = bool(strip_job)
        self.allow_scans = bool(allow_scans)
        self.ocr = bool(ocr)
        self.recursive = bool(recursive)
        self.fill = tuple(fill)

    def retention_text(self):
        date = self.retain_until.isoformat() if self.retain_until else ""
        if self.stamp_text:
            t = self.stamp_text.replace("{retain_until}", date)
            t = t.replace("{date}", datetime.date.today().isoformat())
            return " ".join(t.replace("{operator}", self.operator).split())
        if not self.retain_until:
            return ""
        return f"{self.retention_label} {date}"

    def describe(self):
        return {"bates_prefix": self.bates_prefix,
                "bates_start": self.bates_start if self.bates_prefix else None,
                "bates_digits": self.bates_digits if self.bates_prefix else None,
                "retain_until": (self.retain_until.isoformat()
                                 if self.retain_until else None),
                "retention_stamp": self.retention_text() or None,
                "stamp_position": (self.stamp_position
                                   if self.retention_text() else None),
                "fixed_boxes": len(self.boxes),
                "remove_hidden_information": self.sanitize,
                "remove_job_data": self.sanitize and self.strip_job,
                "scanned_pages_allowed": self.allow_scans,
                "scanned_pages_read_by_ocr": self.ocr,
                "digital_signature": (
                    {"certificate": (os.path.basename(self.sign["cert"])
                                     if self.sign.get("cert") else
                                     "QuantiSheet's own self-signed key"),
                     "name": self.sign.get("name"),
                     "reason": self.sign.get("reason")}
                    if self.sign else None),
                "operator": self.operator,
                "subfolders": self.recursive}


def _operator():
    import getpass
    try:
        return getpass.getuser() or "unknown"
    except Exception:                                     # noqa: BLE001
        return "unknown"


def _boxes(boxes):
    out = []
    for b in boxes or ():
        try:
            page = b.get("page", "all")
            rect = fitz.Rect([float(v) for v in b["rect"]]).normalize()
        except (AttributeError, KeyError, TypeError, ValueError) as e:
            raise ValueError(f"fixed box {b!r}: give \"page\" (a number or "
                             "\"all\") and \"rect\" [x0, y0, x1, y1]") from e
        if page != "all":
            try:
                page = int(page)
            except (TypeError, ValueError) as e:
                raise ValueError(f"fixed box page {page!r}: a page number "
                                 "or \"all\"") from e
            if page < 1:
                raise ValueError("fixed box pages start at 1")
        if rect.is_empty or rect.width < 1 or rect.height < 1:
            raise ValueError(f"fixed box {list(rect)} is empty")
        out.append({"page": page, "rect": rect})
    return out


def _sign(sign):
    if not sign:
        return None
    if sign is True:
        sign = {}
    if not isinstance(sign, dict):
        raise ValueError("sign: give {\"cert\": ..., \"key\": ...} or true")
    cert, key = sign.get("cert"), sign.get("key")
    if bool(cert) != bool(key):
        raise ValueError("sign: the certificate and its key go together")
    for f in (cert, key):
        if f and not os.path.isfile(f):
            raise ValueError(f"sign: {f} not found")
    return {"cert": cert, "key": key,
            "name": sign.get("name") or "QuantiSheet User",
            "reason": sign.get("reason") or "Redacted and proven"}


def load_profile(path, **override):
    """(Rules, Options) from a rules file (JSON):

    {"preset": "court-filing", "keep_last4_and_year": true,
     "keywords": [...], "regexes": [...], "patterns": ["ssn", ...],
     "case": false, "whole_word": true, "ocr": false,
     "boxes": [{"page": 1, "rect": [x0, y0, x1, y1]}],
     "bates": {"prefix": "ACME", "digits": 6, "start": 1},
     "stamp": {"text": "CONFIDENTIAL - retain until {retain_until}",
               "position": "bottom-left", "retain_years": 7},
     "sanitize": true, "strip_job": false, "allow_scans": false,
     "sign": {"cert": "me.pem", "key": "me.key"}, "operator": "J. Smith"}

    `override`: Rules / Options arguments given on the command line, which
    win (None leaves the file's value)."""
    with open(path, encoding="utf-8-sig") as f:
        try:
            p = json.load(f)
        except ValueError as e:
            raise ValueError(f"{path} isn't valid JSON: {e}") from e
    if not isinstance(p, dict):
        raise ValueError(f"{path}: the rules file must be a JSON object")
    known = {"keywords", "regexes", "patterns", "case", "whole_word",
             "preset", "keep_last4_and_year", "ocr",
             "boxes", "bates", "stamp", "sanitize", "strip_job",
             "allow_scans", "sign", "operator", "recursive"}
    extra = sorted(set(p) - known)
    if extra:
        raise ValueError(f"{path}: unknown setting(s) {', '.join(extra)}")
    bates = p.get("bates") or {}
    stamp = p.get("stamp") or {}
    if isinstance(stamp, str):
        stamp = {"text": stamp}
    r = dict(keywords=p.get("keywords") or [], regexes=p.get("regexes") or [],
             patterns=p.get("patterns") or [], case=p.get("case", False),
             whole_word=p.get("whole_word", True), preset=p.get("preset"),
             keep_partial=p.get("keep_last4_and_year"))
    o = dict(bates_prefix=bates.get("prefix"),
             bates_start=bates.get("start", 1),
             bates_digits=bates.get("digits", 6),
             retain_until=stamp.get("retain_until"),
             retain_years=stamp.get("retain_years"),
             stamp_text=stamp.get("text"),
             stamp_position=stamp.get("position", "bottom-left"),
             boxes=p.get("boxes") or [], sanitize=p.get("sanitize", False),
             strip_job=p.get("strip_job", False),
             allow_scans=p.get("allow_scans", False),
             ocr=p.get("ocr", False), sign=p.get("sign"), operator=p.get("operator"),
             recursive=p.get("recursive", False))
    for k, v in override.items():
        if v is None:
            continue
        if k in ("preset", "keep_partial"):
            r[k] = v
        elif k in r:
            r[k] = list(r[k]) + list(v) if isinstance(v, list) else v
        else:
            o[k] = v
    return Rules(**r), Options(**o)


def _retention_date(until, years, today=None):
    if until:
        if isinstance(until, datetime.date):
            return until
        try:
            return datetime.date.fromisoformat(str(until).strip())
        except ValueError as e:
            raise ValueError(f"retention date {until!r}: use YYYY-MM-DD") from e
    if years:
        y = int(years)
        if y < 0:
            raise ValueError("retention years can't be negative")
        t = today or datetime.date.today()
        try:
            return t.replace(year=t.year + y)
        except ValueError:                     # 29 February
            return t.replace(year=t.year + y, day=28)
    return None


# ---- one file -------------------------------------------------------------------

def find_hits(doc, rules, boxes=(), ocr_pages=()):
    """{page: [op rect]} and {label: count} for every match of the rules,
    and the fixed boxes (Options.boxes) on the pages they name."""
    by_page, counts = {}, {}
    n = 0
    for b in boxes:
        pages = range(doc.page_count) if b["page"] == "all" else (
            [b["page"] - 1] if b["page"] <= doc.page_count else [])
        for pno in pages:
            page = doc[pno]
            # as the page is seen -> the page's own (unrotated) coordinates
            r = (fitz.Rect(b["rect"]) * page.derotation_matrix).normalize()
            r &= (page.rect * page.derotation_matrix).normalize()
            if not r.is_empty:
                by_page.setdefault(pno, []).append(r)
                n += 1
    if boxes:
        counts["fixed boxes"] = n
    for label in _labels(rules):
        counts[label] = 0
    if rules.empty():
        return by_page, counts
    finder = rules.finder()
    total = 0
    # a hair bigger than the letters, so their edges go too; court filing
    # keeps the last 4 digits right beside the box, so only up and down
    pad = (0, 0.5) if rules.keep_partial else (0.5, 0.5)
    for pno, page in enumerate(doc):
        grow = pno in ocr_pages and not rules.keep_partial
        hits, pt = finder.page_hits(page, pad=pad, rows=grow)
        rm, dm = page.rotation_matrix, page.derotation_matrix
        letters = [r for (c, _r, _l), r in zip(pt.chars, pt.disp)
                   if r is not None and c.strip()] if grow else []
        for h in hits:
            counts[h.label] = counts.get(h.label, 0) + 1
            for r in h.rects:
                if grow:
                    # OCR can read a value short of its ink ("...example.c"
                    # with "om" showing, or the middle of spaced digits):
                    # the box grows over ink OCR didn't read as anything
                    # first over the letter spacing of its own word, then
                    # over wider gaps where OCR read nothing else
                    d = pii_detect.ink_grow(page, (r * rm).normalize())
                    stops = [c for c in letters if not c.intersects(d)]
                    r = (pii_detect.ink_grow(page, d, gap=0.6 * d.height,
                                             stops=stops) * dm).normalize()
                by_page.setdefault(pno, []).append(fitz.Rect(r))
            total += 1
            if total > _HITS_PER_FILE:
                raise ValueError(f"more than {_HITS_PER_FILE} matches in one "
                                 "file - the rules are too broad")
    return by_page, counts


def _labels(rules):
    return ([f"keyword {i}" for i in range(1, len(rules.keywords) + 1)] +
            [f"regular expression {i}"
             for i in range(1, len(rules.regexes) + 1)] + list(rules.patterns))


class _WholePage:
    """The page made as big as everything on it for a moment, so text
    outside its crop box (or outside the paper) can be found and removed;
    the boxes are put back after. `visible`: the page as it is seen, in
    the enlarged page's coordinates."""
    BIG = 14400

    def __init__(self, page):
        self.page = page

    def __enter__(self):
        p = self.page
        self.mb, self.cb = fitz.Rect(p.mediabox), fitz.Rect(p.cropbox)
        m0 = p.transformation_matrix
        w, h = p.cropbox.width, p.cropbox.height
        p.set_mediabox(fitz.Rect(-self.BIG, -self.BIG, self.BIG, self.BIG))
        self.visible = fitz.Rect(0, 0, w, h) * ~m0 * p.transformation_matrix
        return self

    def __exit__(self, *exc):
        self.page.set_mediabox(self.mb)
        self.page.set_cropbox(self.cb)
        return False


def _off_page_text(page):
    """True when the page holds text outside what is seen."""
    try:
        shown = len(page.get_text("text").split())
        with _WholePage(page) as wp:
            return len(wp.page.get_text("text").split()) > shown
    except Exception:                                     # noqa: BLE001
        return False


def redact_off_page(doc, rules, fill):
    """Matches of the rules in text that is on a page but not seen
    (outside its crop box or outside the paper) are removed too.
    Returns (words removed, {label: count})."""
    words, counts = set(), {}
    if rules.empty():
        return words, counts
    finder = rules.finder()
    for page in doc:
        if not _off_page_text(page):
            continue
        with _WholePage(page) as wp:
            vis = wp.visible

            def hidden(r):
                return not vis.contains(fitz.Point((r.x0 + r.x1) / 2,
                                                   (r.y0 + r.y1) / 2))
            hits, _ = finder.page_hits(page, keep=hidden, pad=(0.5, 0.5))
            rects = [fitz.Rect(r) for h in hits for r in h.rects]
            if not rects:
                continue
            for h in hits:
                counts[h.label] = counts.get(h.label, 0) + 1
            for r in rects:
                words |= webredact._words_in(page, r)
                page.add_redact_annot(r, fill=False, cross_out=False)
            page.apply_redactions(
                images=redaction._const("PDF_REDACT_IMAGE_NONE", 0),
                graphics=redaction._const("PDF_REDACT_LINE_ART_NONE", 0),
                text=redaction._const("PDF_REDACT_TEXT_REMOVE", 0))
    return words, counts


def _off_page_left(doc, rules):
    left = 0
    finder = rules.finder()
    for page in doc:
        if not _off_page_text(page):
            continue
        with _WholePage(page) as wp:
            vis = wp.visible
            hits, _ = finder.page_hits(page, keep=lambda r: not vis.contains(
                fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)))
            left += len(hits)
    return left


# ---- the places other than the page's own text ---------------------------------

_MARK = "[redacted]"


def scrub_extras(doc, rules):
    """Matches of the rules in markups (notes, comments), form fields,
    links, bookmarks, page labels, the document properties, XMP and
    attached files are removed: a markup, field, link or attachment with a
    match is deleted, a bookmark title or property has the match replaced
    by "[redacted]", page labels with a match are taken off, XMP with a
    match is removed. Returns (words removed, {place: count})."""
    words, done = set(), {}
    if rules.empty():
        return words, done
    f = rules.finder()

    def hit(text):
        found = f.text_hits(text)
        for _, t in found:
            words.update(webredact._split(t))
            words.add(t.strip())
        return bool(found)

    def count(place):
        done[place] = done.get(place, 0) + 1
    for page in doc:
        for _ in range(redaction.MAX_PER_PAGE):
            gone = False
            for a in page.annots() or []:
                info = a.info or {}
                text = " ".join(str(info.get(k) or "") for k in (
                    "content", "subject", "title", "name"))
                try:
                    text += " " + (a.get_text() or "")
                except Exception:                         # noqa: BLE001
                    pass
                if hit(text):
                    page.delete_annot(a)
                    count("markups and notes")
                    gone = True
                    break
            if not gone:
                break
        for w in list(page.widgets() or []):
            text = " ".join(str(x or "") for x in (
                w.field_value, w.field_label, getattr(w, "choice_values", "")
                or ""))
            if hit(text):
                page.delete_widget(w)
                count("form fields")
        for ln in list(page.get_links()):
            if hit(ln.get("uri") or "") or hit(ln.get("file") or ""):
                page.delete_link(ln)
                count("links")
    try:
        toc = doc.get_toc(simple=False)
    except Exception:                                     # noqa: BLE001
        toc = []
    if toc:
        changed = False
        for item in toc:
            new, k = f.redact_text(item[1], _MARK)
            if k:
                hit(item[1])
                item[1] = new
                changed = True
                count("bookmarks")
        if changed:
            doc.set_toc(toc)
    try:
        labels = doc.get_page_labels()
    except Exception:                                     # noqa: BLE001
        labels = []
    if labels and any(hit(str(lab.get("prefix") or "")) for lab in labels) \
            or any(hit(doc[i].get_label() or "")
                   for i in range(min(doc.page_count, 2000)) if labels):
        doc.set_page_labels([])
        count("page labels")
    meta = dict(doc.metadata or {})
    new_meta, changed = {}, False
    for k, v in meta.items():
        if k in ("format", "encryption") or not v:
            continue
        nv, n = f.redact_text(v, _MARK)
        if n:
            hit(v)
            changed = True
            count("document properties")
        new_meta[k] = nv
    if changed:
        doc.set_metadata(new_meta)
    try:
        xmp = doc.get_xml_metadata() or ""
    except Exception:                                     # noqa: BLE001
        xmp = ""
    if xmp and hit(xmp):
        doc.del_xml_metadata()
        count("XMP metadata")
    xfa = _xfa_text(doc)
    if xfa and hit(xfa):
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/XFA", "null")
        count("XFA form data")
    for name in list(doc.embfile_names()):
        try:
            info = doc.embfile_info(name)
            text = " ".join(str(info.get(k) or "") for k in (
                "filename", "ufilename", "desc", "description"))
            data = doc.embfile_get(name)
        except Exception:                                 # noqa: BLE001
            continue
        body = data.decode("utf-8", "ignore")
        if data[:5] == b"%PDF-":
            try:
                inner = fitz.open("pdf", data)
                body = " ".join(pg.get_text() for pg in inner)
                body += " " + " ".join(str(v) for v in
                                       (inner.metadata or {}).values())
            except Exception:                             # noqa: BLE001
                pass
        if hit(name) or hit(text) or hit(body):
            doc.embfile_del(name)
            count("attached files")
    # attached files listed some other way (a catalog's or page's /AF
    # array, not the EmbeddedFiles list): any embedded file stream with a
    # match is emptied, however it is reached
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_get_key(x, "Type")[1] != "/EmbeddedFile":
                continue
            data = doc.xref_stream(x) or b""
        except Exception:                                 # noqa: BLE001
            continue
        body = data.decode("utf-8", "ignore")
        if data[:5] == b"%PDF-":
            try:
                inner = fitz.open("pdf", data)
                body = " ".join(pg.get_text() for pg in inner)
            except Exception:                             # noqa: BLE001
                pass
        if hit(body):
            doc.update_stream(x, b"")
            count("attached files")
    return words, done


def _xfa_text(doc):
    """The XML of an XFA form (its filled-in data), as text."""
    try:
        cat = doc.pdf_catalog()
        kind, val = doc.xref_get_key(cat, "AcroForm/XFA")
    except Exception:                                     # noqa: BLE001
        return ""
    if kind in ("null", "") or not val:
        return ""
    xrefs = [int(x) for x in re.findall(r"(\d+) 0 R", val)]
    out = []
    for x in xrefs:
        try:
            out.append(doc.xref_stream(x).decode("utf-8", "ignore"))
        except Exception:                                 # noqa: BLE001
            pass
    return re.sub(r"<[^>]+>", " ", " ".join(out))


def extras_left(doc, rules):
    """The places other than page text where a match is still found."""
    f = rules.finder()
    left = {}

    def check(place, text):
        if f.text_hits(text):
            left[place] = left.get(place, 0) + 1
    for i, page in enumerate(doc):
        for a in page.annots() or []:
            check("markups", " ".join(str(v) for v in (a.info or {}).values()))
        for w in page.widgets() or []:
            check("form fields", str(w.field_value or ""))
        for ln in page.get_links():
            check("links", ln.get("uri") or "")
    for item in doc.get_toc(simple=False) or []:
        check("bookmarks", item[1])
    try:
        if doc.get_page_labels():
            for i in range(min(doc.page_count, 2000)):
                check("page labels", doc[i].get_label() or "")
    except Exception:                                     # noqa: BLE001
        pass
    check("document properties",
          " ".join(str(v) for v in (doc.metadata or {}).values()))
    check("XMP metadata", doc.get_xml_metadata() or "")
    check("XFA form data", _xfa_text(doc))
    for name in doc.embfile_names():
        check("attached files", name)
        try:
            check("attached files",
                  doc.embfile_get(name).decode("utf-8", "ignore"))
        except Exception:                                 # noqa: BLE001
            pass
    return left


def scanned_pages(doc):
    """Pages that are pictures with no text to search (0-based)."""
    out = []
    for pno, page in enumerate(doc):
        try:
            if page.get_images() and not page.get_text("text").strip():
                out.append(pno)
        except Exception:                                 # noqa: BLE001
            out.append(pno)
    return out


def _stamp(page, text, position, lift=0):
    """Small text near an edge, as the page is seen (rotated pages too)."""
    from .page_ops import _insert_visual
    r = page.rect
    w = fitz.get_text_length(text, fontsize=_FONT)
    where, side = position.split("-")
    x = {"left": _MARGIN, "center": (r.width - w) / 2,
         "right": r.width - _MARGIN - w}[side]
    y = (r.height - _MARGIN / 2 if where == "bottom" else
         _MARGIN / 2 + _FONT) - lift
    _insert_visual(page, fitz.Point(x, y), text, fontsize=_FONT)


def show_layers(doc):
    """Hidden layers (optional content) could keep words out of the search
    and still in the file, so before searching every layer is made
    visible: the layer list goes, and MuPDF then draws (and searches) all
    content. Returns how many layers there were."""
    try:
        n = len(doc.get_ocgs() or {})
    except Exception:                                     # noqa: BLE001
        n = 0
    if not n:
        return 0
    try:                        # what MuPDF draws (and searches) now
        for c in doc.layer_ui_configs() or []:
            doc.set_layer_ui_config(c["number"], 0)      # 0: on
    except Exception:                                     # noqa: BLE001
        pass
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, "OCProperties", "null")    # and in the saved file
    return n


def _rescan(saved, rules, stamps):
    """Matches of the rules still in the written file: {label: count}.
    A match that is only part of the page's own Bates or retention stamp
    is not counted."""
    left = {}
    if rules.empty():
        return left
    finder = rules.finder()
    for pno, page in enumerate(saved):
        hits, _ = finder.page_hits(page)
        for h in hits:
            txt = " ".join(h.text.split())
            if txt and any(txt in s for s in stamps.get(pno, ())):
                continue
            left[h.label] = left.get(h.label, 0) + 1
    n = _off_page_left(saved, rules)
    if n:
        left["text outside the page"] = n
    for place, k in extras_left(saved, rules).items():
        left[place] = left.get(place, 0) + k
    return left


class FileResult:
    def __init__(self, src, rel):
        self.extras = {}                # {place: matches removed there}
        self.off_page = 0               # matches removed outside the page
        self.ocr_pages = []             # scanned pages read by OCR (0-based)
        self.src = src
        self.rel = rel                  # path inside the source folder
        self.out = None
        self.status = FAILED
        self.reasons = []
        self.pages = 0
        self.boxes = 0
        self.hits = {}
        self.markups_removed = 0
        self.bates_first = self.bates_last = None
        self.src_sha256 = None
        self.out_sha256 = None
        self.checks = []                # [{"check", "status", "detail"}]
        self.scanned = []
        self.elsewhere = 0              # redacted words also shown elsewhere
        self.quarantine = None          # where a file not proven was kept
        self.layers = 0
        self.stamp = None               # the retention stamp put on it
        self.signed = False
        self.when = None                # UTC, when it was done
        self.operator = None

    def check(self, short, name, ok, detail=""):
        """One line of the proof. `short` names it in the reasons a file
        isn't proven ("leak check: still found in ...")."""
        self.checks.append({"check": name, "status": "PASS" if ok else "FAIL",
                            "detail": detail, "short": short})
        if not ok:
            self.reasons.append(f"{short}: {detail}" if detail else
                                f"{short} failed")

    def result_of(self, short):
        """PASS / FAIL of one kind of check, or None if it didn't run."""
        for c in self.checks:
            if c.get("short") == short:
                return c["status"]
        return None

    def to_dict(self, root, quarantine=None):
        q = None
        if self.quarantine and quarantine:
            q = NOT_PROVEN_DIR + "/" + os.path.relpath(
                self.quarantine, quarantine).replace(os.sep, "/")
        return {"source": self.rel,
                "source_sha256": self.src_sha256,
                "output": (os.path.relpath(self.out, root).replace(os.sep, "/")
                           if self.out else None),
                "output_sha256": self.out_sha256,
                "not_proven_copy": q,
                "not_proven_copy_sha256": (self.out_sha256 if q else None),
                "status": self.status,
                "processed_utc": self.when,
                "operator": self.operator,
                "pages": self.pages,
                "redactions": self.boxes,
                "proof": self.result_of("proof"),
                "leak_check": self.result_of("leak check"),
                "matches": self.hits,
                "markups_removed": self.markups_removed,
                "removed_outside_page_text": dict(self.extras),
                "removed_outside_the_visible_page": self.off_page,
                "pages_read_by_ocr": [p + 1 for p in self.ocr_pages],
                "layers_made_visible": self.layers,
                "bates_first": self.bates_first,
                "bates_last": self.bates_last,
                "retention_stamp": self.stamp,
                "digitally_signed": self.signed,
                "scanned_pages": [p + 1 for p in self.scanned],
                "redacted_words_also_showing_elsewhere": self.elsewhere,
                "checks": [{k: v for k, v in c.items() if k != "short"}
                           for c in self.checks],
                "reasons": self.reasons}


def _utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")


def process_file(src, rel, out_root, rules, opts, bates_next,
                 quarantine=None):
    """Redact, clean, stamp, write and prove one PDF. A proven file goes
    in `out_root`; any other never does: it is kept in `quarantine` (the
    folder beside it). Returns (FileResult, next Bates number)."""
    from . import pdfcore2
    quarantine = quarantine or quarantine_dir(out_root)
    res = FileResult(src, rel)
    res.operator = opts.operator
    first = bates_next          # a file that fails gives its numbers back
    try:
        res.src_sha256 = sha256_file(src)
        doc = fitz.open(src)
    except Exception as e:                                # noqa: BLE001
        res.reasons.append(f"can't be opened as a PDF ({e})")
        res.when = _utc()
        return res, bates_next
    try:
        if doc.needs_pass or doc.is_encrypted:
            res.reasons.append("the PDF is locked (encrypted); ask for an "
                               "unlocked copy. Nothing was written for it")
            return res, bates_next
        if not doc.is_pdf:
            res.reasons.append("not a PDF")
            return res, bates_next
        res.pages = doc.page_count
        if opts.sanitize:
            res.layers = show_layers(doc)
        res.scanned = scanned_pages(doc)
        if res.scanned and opts.ocr:
            res.ocr_pages = _ocr(doc, res.scanned)
            res.scanned = scanned_pages(doc)
        words, res.extras = scrub_extras(doc, rules)
        off_words, off = redact_off_page(doc, rules, opts.fill)
        words |= off_words
        res.off_page = sum(off.values())
        by_page, res.hits = find_hits(doc, rules, opts.boxes,
                                       set(res.ocr_pages or ()))
        if res.ocr_pages and not rules.empty():
            n = nb = 0
            finder = rules.finder()
            for pno in res.ocr_pages:
                for _label, r in finder.column_areas(doc[pno]):
                    by_page.setdefault(pno, []).append(r)
                    n += 1
                for _label, r in finder.boxed_areas(doc[pno]):
                    by_page.setdefault(pno, []).append(r)
                    nb += 1
            if n:
                res.hits["table columns read by OCR"] = n
            if nb:
                res.hits["numbers in boxes read by OCR"] = nb
        for k, v in off.items():
            res.hits[k] = res.hits.get(k, 0) + v
        areas = []
        for pno in sorted(by_page):
            page = doc[pno]
            rects = by_page[pno]
            for r in rects:
                words |= webredact._words_in(page, r)
            words |= webredact._hidden_words(page, rects)
            res.markups_removed += webredact._redact_page(doc, page, rects,
                                                          opts.fill)
            areas += [(pno, r) for r in rects]
        res.boxes = len(areas)
        stamps = {}
        label_text = opts.retention_text()
        lift = _FONT + 3 if (opts.bates_prefix and
                             opts.stamp_position == "bottom-right") else 0
        if opts.bates_prefix:
            res.bates_first = _bates(opts, bates_next)
        for pno in range(doc.page_count):
            page = doc[pno]
            if opts.bates_prefix:
                label = _bates(opts, bates_next)
                _stamp(page, label, "bottom-right")
                stamps.setdefault(pno, []).append(label)
                res.bates_last = label
                bates_next += 1
            if label_text:
                _stamp(page, label_text, opts.stamp_position, lift)
                stamps.setdefault(pno, []).append(label_text)
        res.stamp = label_text or None
        failed_steps = []
        if opts.sanitize:
            failed_steps = pdfcore2.sanitize(doc, keep_job=not opts.strip_job)
        # unlike Redact on one page, a redacted word still in the title or
        # subject is a leak here (a batch is for sending): Remove Hidden
        # Information clears the properties
        props = set()
        name = os.path.basename(src)
        sub = os.path.dirname(rel)
        # written and proven outside the output folder: only a proven file
        # is moved in (fail closed)
        stage = os.path.join(quarantine, sub)
        os.makedirs(stage, exist_ok=True)
        tmp = os.path.join(stage, f".~{name}.part")
        from . import safeio
        doc.save(tmp, garbage=max(3, safeio.gc_level(doc)), deflate=True,
                 incremental=False)
    except Exception as e:                                # noqa: BLE001
        res.reasons.append(f"couldn't be processed ({e})")
        res.bates_first = res.bates_last = None
        res.stamp = None
        res.when = _utc()
        return res, first
    finally:
        doc.close()

    if opts.sign:
        try:
            tmp = _sign_file(tmp, opts.sign)
            res.signed = True
        except Exception as e:                            # noqa: BLE001
            res.check("signature", "The digital signature was added", False,
                      f"signing failed ({e})")
    try:
        _prove(res, tmp, areas, words, props, rules, opts, stamps,
               failed_steps)
    except Exception as e:                                # noqa: BLE001
        res.check("proof", "Proof", False, f"the check itself failed ({e})")
    res.status = PROVEN if not res.reasons else NOT_PROVEN
    if res.status == PROVEN:
        dest_dir = os.path.join(out_root, sub)
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, name)
        os.replace(tmp, dest)
        res.out = dest
    else:
        dest = os.path.join(stage, name)
        os.replace(tmp, dest)
        res.quarantine = dest
    res.out_sha256 = sha256_file(dest)
    res.when = _utc()
    return res, bates_next


def _ocr(doc, pages):
    """Read scanned pages (OCR) so their words can be found and redacted.
    Desktop only (the web version has no OCR engine)."""
    try:
        pdfcore.make_searchable(doc, pages, min_conf=OCR_MIN_CONF)
    except Exception as e:                                # noqa: BLE001
        raise ValueError(f"the scanned pages couldn't be read (OCR): {e}") \
            from e
    return list(pages)


def _ocr_readback(saved, pages, rules):
    """Each page read by OCR is drawn as it now looks (black boxes and
    all), read again from the picture alone, and searched: anything the
    rules find there is still showing. [(page number, label)]."""
    found = []
    finder = rules.finder()
    for pno in pages:
        pg = saved[pno]
        pix = pg.get_pixmap(dpi=300, colorspace=fitz.csGRAY, annots=True)
        tmp = fitz.open()
        p2 = tmp.new_page(width=pg.rect.width, height=pg.rect.height)
        p2.insert_image(p2.rect, pixmap=pix)
        try:
            pdfcore.make_searchable(tmp, [0], min_conf=OCR_MIN_CONF)
            hits, _ = finder.page_hits(tmp[0], rows=True)
            # digits still showing beside or under a label such as "Social
            # Security Number", though OCR can't read them as a whole number
            # (not when the last 4 digits and the year are kept on purpose)
            left = [] if rules.keep_partial else finder.label_leftovers(tmp[0])
        finally:
            tmp.close()
        found += [(pno + 1, h.label) for h in hits]
        found += [(pno + 1, f"digits beside a label for {lab.lower()}")
                  for lab in left]
    return found


def _sign_file(path, sign):
    """Sign `path` (desktop only: app/sign isn't in the web version), with
    no timestamp server, so nothing goes on the network. Returns the
    signed file's path."""
    from .sign import signer
    out = path[:-5] + ".signed.part" if path.endswith(".part") else \
        path + ".signed"
    signer.sign_pdf(path, out, reason=sign["reason"],
                    signer_name=sign["name"], key_path=sign.get("key"),
                    cert_path=sign.get("cert"), tsa_url="")
    os.remove(path)
    return out


def quarantine_dir(out_dir):
    """The folder beside the output folder for files that aren't proven."""
    out_dir = os.path.abspath(out_dir).rstrip("/\\")
    return f"{out_dir} - {NOT_PROVEN_DIR}"


def _bates(opts, n):
    return f"{opts.bates_prefix}{n:0{opts.bates_digits}d}"


def _prove(res, path, areas, words, props, rules, opts, stamps,
           failed_steps):
    """Read the written file back and check it (see the module notes)."""
    from . import pdfcore2
    saved = fitz.open(path)
    try:
        results = redaction.proof(saved, areas, copy=False)
        bad = redaction.failures(results)
        detail = "; ".join(r.describe() for r in bad[:5])
        if len(results) != len(areas):
            detail = (detail + "; " if detail else "") + \
                "not every box could be checked"
        res.check("proof", f"proof(): {len(areas)} redacted area(s) hold no text, "
                  "line art, image pixels or form fields",
                  not bad and len(results) == len(areas), detail)
        # a redacted word that still shows outside the boxes in another form
        # ("Jane" redacted, "jane@example.com" kept) can't be told apart from
        # a hidden copy, so it is counted and reported, not called a leak;
        # the rules searched again (below) prove no match is left showing
        tokens = set()
        for pg in saved:
            tokens |= {t.lower() for t in re.split(r"[^0-9A-Za-z]+",
                                                   pg.get_text("text")) if t}
        visible = set(redaction.visible_words(saved)) | set(props)
        visible |= {w for w in words if w.lower() in tokens or all(
            t.lower() in tokens for t in re.split(r"[^0-9A-Za-z]+", w) if t)}
        res.elsewhere = len(set(words) & visible)
        left = _rescan(saved, rules, stamps)
        res.check("search again", "The rules searched again find nothing", not left,
                  ", ".join(f"{k}: {v} left" for k, v in sorted(left.items())))
        if opts.sanitize:
            rows = pdfcore2.verify_clean(saved, hidden_text=True)
            bad_rows = [f"{i}" + (f" ({d})" if d else "")
                        for st, i, d in rows if st != "PASS"]
            bad_rows += [f"step could not run: {k}" for k in failed_steps]
            res.check("hidden information", "Remove Hidden Information: every check passes",
                      not bad_rows, "; ".join(bad_rows[:5]))
        if opts.bates_prefix:
            missing = []
            for pno, labels in stamps.items():
                txt = saved[pno].get_text("text")
                for lab in labels:
                    if lab.startswith(opts.bates_prefix) and lab not in txt:
                        missing.append(pno + 1)
            res.check("Bates numbers", "Every page carries its Bates number", not missing,
                      "missing on page(s) " + ", ".join(map(str, missing[:10]))
                      if missing else "")
        if res.stamp:
            missing = [pno + 1 for pno in range(saved.page_count)
                       if " ".join(res.stamp.split()) not in
                       " ".join(saved[pno].get_text("text").split())]
            res.check("retention stamp", "Every page carries the retention "
                      "stamp", not missing, "missing on page(s) " +
                      ", ".join(map(str, missing[:10])) if missing else "")
        if res.ocr_pages and not rules.empty():
            seen = _ocr_readback(saved, res.ocr_pages, rules)
            res.check("OCR read-back", "Pages read by OCR, read again as "
                      "pictures after redaction, show no match",
                      not seen, ", ".join(
                          f"page {p}: {k}" for p, k in seen[:10]))
        if res.scanned and not opts.allow_scans:
            res.check("scanned pages", "Every page has text to search", False,
                      "page(s) " + ", ".join(str(p + 1) for p in res.scanned[:10])
                      + " are scanned pictures with no text; their words can't "
                      "be read, so they can't be proven gone. Run Make "
                      "Searchable (OCR) first, or allow scanned pages")
    finally:
        saved.close()
    leaked = webredact.leaks(path, words, visible)
    detail = ""
    if leaked:
        detail = "still found in " + ", ".join(sorted(leaked))
        if not opts.sanitize and ({"document properties", "XMP metadata"}
                                  & set(leaked)):
            detail += (" (turn on Remove hidden information to clear the "
                       "document properties)")
    res.check("leak check", "leak_check(): the redacted words are nowhere "
              "in the file", not leaked, detail)
    if res.signed:
        from .sign import verify
        sigs = [r for r in verify.verify_document(path, online=False)
                if "field" in r]
        ok = bool(sigs) and all(r.get("intact", r.get("valid")) for r in sigs)
        res.check("signature", "The digital signature is intact", ok,
                  "" if ok else "the signature doesn't check out")


# ---- the batch ------------------------------------------------------------------

def list_pdfs(folder, recursive=False, skip=None):
    """The PDFs in `folder`, in name order (natural: 2 before 10).
    `skip`: folders whose files are left out (the output folder and the
    one beside it)."""
    folder = os.path.abspath(folder)
    if isinstance(skip, str):
        skip = [skip]
    skip = {os.path.abspath(p) for p in (skip or ())}

    def natural(s):
        return [int(t) if t.isdigit() else t.lower()
                for t in re.split(r"(\d+)", s)]
    out = []
    if recursive:
        for root, dirs, files in os.walk(folder):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".")
                              and os.path.abspath(
                                  os.path.join(root, d)) not in skip),
                             key=natural)
            for f in sorted(files, key=natural):
                if f.lower().endswith(".pdf") and not f.startswith("."):
                    out.append(os.path.join(root, f))
    else:
        for f in sorted(os.listdir(folder), key=natural):
            p = os.path.join(folder, f)
            if f.lower().endswith(".pdf") and not f.startswith(".") \
                    and os.path.isfile(p):
                out.append(p)
    return out


class BatchReport:
    def __init__(self, src_dir, out_dir, rules, opts):
        self.src_dir = src_dir
        self.out_dir = out_dir
        # the folders as the report names them (the web version shows the
        # person's words, not the browser's own paths)
        self.src_label = src_dir
        self.out_label = out_dir
        self.rules = rules
        self.opts = opts
        self.files = []
        self.quarantine = quarantine_dir(out_dir)
        self.started = _utc()
        self.finished = None
        self.cancelled = False
        self.manifest_json = None
        self.manifest_pdf = None
        self.manifest_pdf_sha256 = None

    def count(self, status):
        return sum(1 for f in self.files if f.status == status)

    @property
    def all_proven(self):
        return bool(self.files) and not self.cancelled and \
            all(f.status == PROVEN for f in self.files)

    def exit_code(self):
        """0: every file proven; 2: any file not proven, failed, or the
        run was stopped."""
        return 0 if self.all_proven or (not self.files and
                                        not self.cancelled) else 2

    def to_dict(self):
        from . import __version__
        return {
            "tool": TOOL, "version": __version__,
            "started_utc": self.started,
            "finished_utc": self.finished,
            "operator": self.opts.operator,
            "source_folder": self.src_label,
            "output_folder": self.out_label,
            "not_proven_folder": (f"beside the output folder: "
                                  f"\"{os.path.basename(self.quarantine)}\""
                                  if self.count(NOT_PROVEN) else None),
            "rules": self.rules.describe(),
            "options": self.opts.describe(),
            "summary": {"files": len(self.files),
                        "proven": self.count(PROVEN),
                        "not_proven": self.count(NOT_PROVEN),
                        "failed": self.count(FAILED),
                        "stopped_early": self.cancelled,
                        "redactions": sum(f.boxes for f in self.files),
                        "pages": sum(f.pages for f in self.files),
                        "all_proven": self.all_proven},
            "compliance_manifest_pdf": MANIFEST_PDF,
            "compliance_manifest_pdf_sha256": self.manifest_pdf_sha256,
            "files": [f.to_dict(self.out_dir, self.quarantine)
                      for f in self.files]}


def inputs(src, out_dir, recursive=False):
    """[(path, name in the report)] for a folder, a PDF, or a list of
    folders and PDFs (--in). The output folder and the one beside it are
    never read from."""
    items = [src] if isinstance(src, (str, os.PathLike)) else list(src)
    if not items:
        raise ValueError("give a folder of PDFs, or PDFs")
    out_dir = os.path.abspath(out_dir)
    skip = [out_dir, quarantine_dir(out_dir)]
    got, seen = [], set()
    for item in items:
        p = os.path.abspath(item)
        if os.path.isdir(p):
            if p in skip:
                raise ValueError("the output folder must be a different "
                                 "folder from the one with the PDFs, so no "
                                 "original is replaced")
            if os.path.commonpath([out_dir, p]) == out_dir:
                raise ValueError("the output folder can't hold the source "
                                 "folder")
            pairs = [(f, os.path.relpath(f, p))
                     for f in list_pdfs(p, recursive, skip=skip)]
        elif os.path.isfile(p):
            if os.path.dirname(p) in skip:
                raise ValueError(f"{p} is in the output folder")
            pairs = [(p, os.path.basename(p))]
        else:
            raise ValueError(f"{item} not found")
        for f, rel in pairs:
            if f in seen:
                continue
            seen.add(f)
            base, n = rel, 2
            while rel.lower() in {r.lower() for _f, r in got}:
                stem, ext = os.path.splitext(base)
                rel, n = f"{stem} ({n}){ext}", n + 1
            got.append((f, rel))
    return got


def run(src, out_dir, rules, opts=None, progress=None, cancel=None,
        files=None):
    """Process every PDF in `src` (a folder, a PDF, or a list of folders
    and PDFs) into `out_dir` and write the manifests. progress(i, n, name)
    before each file; cancel() -> True stops after the current file.
    `files`: [path] already listed from the folder `src`. Returns a
    BatchReport."""
    opts = opts or Options()
    if rules.empty() and not opts.boxes:
        raise ValueError("nothing to redact: give at least one keyword, "
                         "regular expression, pattern or fixed box")
    out_dir = os.path.abspath(out_dir)
    if files is not None:
        root = os.path.abspath(src)
        items = [(os.path.abspath(f), os.path.relpath(f, root))
                 for f in files]
        label = root
    else:
        items = inputs(src, out_dir, opts.recursive)
        label = (os.path.abspath(src) if isinstance(src, (str, os.PathLike))
                 else "; ".join(os.path.abspath(x) for x in src))
    if opts.bates_prefix:
        _bates_fit(items, opts)
    os.makedirs(out_dir, exist_ok=True)
    rep = BatchReport(label, out_dir, rules, opts)
    n = opts.bates_start
    for i, (path, rel) in enumerate(items):
        if cancel and cancel():
            rep.cancelled = True
            break
        if progress:
            progress(i, len(items), rel)
        fr, n = process_file(path, rel, out_dir, rules, opts, n,
                             rep.quarantine)
        rep.files.append(fr)
    if progress:
        progress(len(items), len(items), "")
    rep.finished = _utc()
    _tidy(rep.quarantine)
    write_manifests(rep)
    return rep


def _bates_fit(items, opts):
    """Refuse a batch whose Bates numbers would outgrow their digits
    (ABC99 then ABC100 breaks the order the numbers are meant to keep)."""
    pages = 0
    for path, _ in items:
        try:
            with fitz.open(path) as d:
                pages += d.page_count
        except Exception:                                 # noqa: BLE001
            continue
    last = opts.bates_start + pages - 1
    if pages and last >= 10 ** opts.bates_digits:
        raise ValueError(
            f"the Bates numbers would run from {_bates(opts, opts.bates_start)}"
            f" to {opts.bates_prefix}{last} for {pages} pages, more than "
            f"{opts.bates_digits} digits hold; use more digits or a lower "
            "first number. Nothing was done")


def _tidy(folder):
    """Remove the not-proven folder's empty folders (all of it when every
    file was proven)."""
    if not os.path.isdir(folder):
        return
    for root, _dirs, _files in sorted(os.walk(folder), reverse=True):
        try:
            os.rmdir(root)
        except OSError:
            pass


def write_manifests(rep):
    """manifest.json and compliance_manifest.pdf in the output folder
    (written again by the web version, which names the folders as the
    person knows them)."""
    folder = rep.out_dir
    pdf_path = os.path.join(folder, MANIFEST_PDF)
    write_manifest_pdf(rep, pdf_path)
    rep.manifest_pdf = pdf_path
    rep.manifest_pdf_sha256 = sha256_file(pdf_path)
    js = os.path.join(folder, MANIFEST_JSON)
    tmp = js + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rep.to_dict(), f, indent=2)
    os.replace(tmp, js)
    rep.manifest_json = js
    return js, pdf_path


# ---- the report PDF -------------------------------------------------------------

_CSS = """
body { font-family: sans-serif; font-size: 9pt; color: #1b1f24; }
h1 { font-size: 16pt; margin: 0 0 4pt 0; }
h2 { font-size: 11pt; margin: 12pt 0 4pt 0; }
p { margin: 2pt 0; }
table { border-collapse: collapse; width: 100%; }
th { background-color: #e8ecf1; text-align: left; }
th, td { border: 1px solid #b8c0cc; padding: 2pt 3pt; font-size: 8pt;
         vertical-align: top; }
.ok { color: #126b2f; font-weight: bold; }
.bad { color: #b3261e; font-weight: bold; }
.mono { font-family: monospace; font-size: 7pt; }
.small { font-size: 7.5pt; color: #4a5361; }
"""


def _e(v):
    return html.escape("" if v is None else str(v))


def manifest_html(rep):
    d = rep.to_dict()
    s = d["summary"]
    verdict = ("<span class='ok'>Every file is proven.</span>"
               if rep.all_proven else
               "<span class='bad'>Not every file is proven. Only the files "
               "in the output folder are proven; the others were kept in "
               "the folder beside it, &quot;" +
               _e(os.path.basename(rep.quarantine)) +
               "&quot;. Do not send those.</span>")
    if not rep.files and not rep.cancelled:
        verdict = "<span class='bad'>No PDFs were found.</span>"
    if rep.cancelled:
        verdict += " <span class='bad'>The run was stopped before the end.</span>"
    o = d["options"]
    r = d["rules"]
    what = []
    if r["patterns"]:
        what.append("patterns: " + _e(", ".join(r["patterns"])))
    if r["keywords"]:
        what.append(f"{len(r['keywords'])} keyword(s)")
    if r["regular_expressions"]:
        what.append(f"{len(r['regular_expressions'])} regular expression(s)")
    out = [f"<h1>Compliance manifest</h1>",
           f"<p class='small'>{_e(TOOL)} {_e(d['version'])} - "
           f"started {_e(d['started_utc'])}, finished "
           f"{_e(d['finished_utc'])} (UTC), by {_e(d['operator'])}</p>",
           f"<p>{verdict}</p>",
           f"<p><b>{s['files']}</b> file(s): <b>{s['proven']}</b> proven, "
           f"<b>{s['not_proven']}</b> not proven, <b>{s['failed']}</b> failed. "
           f"{s['redactions']} redaction(s) on {s['pages']} page(s).</p>",
           "<h2>Settings</h2><table>",
           f"<tr><th>Source folder</th><td>{_e(d['source_folder'])}</td></tr>",
           f"<tr><th>Output folder</th><td>{_e(d['output_folder'])}</td></tr>",
           f"<tr><th>Redacted</th><td>{'; '.join(what)}"
           f"{' (case-sensitive)' if r['case_sensitive'] else ''}</td></tr>",
           "<tr><th>Bates numbers</th><td>" +
           (_e(f"{o['bates_prefix']} from {o['bates_start']}, "
               f"{o['bates_digits']} digits") if o["bates_prefix"] else "none")
           + "</td></tr>",
           "<tr><th>Retention stamp</th><td>" +
           (_e(f"{o['retention_stamp']} ({o['stamp_position']})")
            if o["retention_stamp"] else "none") + "</td></tr>",
           "<tr><th>Fixed boxes</th><td>" + str(o["fixed_boxes"] or "none")
           + "</td></tr>",
           "<tr><th>Digital signature</th><td>" +
           (_e(o["digital_signature"]["certificate"])
            if o["digital_signature"] else "none") + "</td></tr>",
           "<tr><th>Hidden information</th><td>" +
           ("removed" + (" (job data too)" if o["remove_job_data"] else "")
            if o["remove_hidden_information"] else "left as it was") +
           "</td></tr></table>",
           "<p class='small'>The keywords and custom regular expressions "
           "themselves are not written here (manifest.json lists each by its "
           "SHA-256), so this report doesn't repeat what was redacted.</p>",
           "<h2>Files</h2><table><tr><th>File</th><th>Result</th>"
           "<th>Redactions</th><th>proof()</th><th>leak_check()</th>"
           "<th>Bates</th></tr>"]
    for f in d["files"]:
        cls = "ok" if f["status"] == PROVEN else "bad"
        bates = (f"{f['bates_first']} - {f['bates_last']}"
                 if f["bates_first"] else "")
        out.append(
            f"<tr><td>{_e(f['source'])}</td>"
            f"<td class='{cls}'>{_e(f['status'])}</td>"
            f"<td>{f['redactions']}</td>"
            f"<td>{_e(f['proof'] or '-')}</td>"
            f"<td>{_e(f['leak_check'] or '-')}</td>"
            f"<td>{_e(bates)}</td></tr>")
    out.append("</table>")
    for f in d["files"]:
        out.append(f"<h2>{_e(f['source'])}</h2>")
        where = f["output"] or (f"kept apart, not proven: "
                                f"{f['not_proven_copy']}"
                                if f["not_proven_copy"] else "none written")
        out.append(f"<p class='small'>Source SHA-256 "
                   f"<span class='mono'>{_e(f['source_sha256'])}</span><br/>"
                   f"Output SHA-256 <span class='mono'>"
                   f"{_e(f['output_sha256'] or '-')}</span><br/>"
                   f"Output: {_e(where)}<br/>Done {_e(f['processed_utc'])} "
                   f"UTC by {_e(f['operator'])}; {f['pages']} page(s)"
                   + (f"; retention stamp: {_e(f['retention_stamp'])}"
                      if f["retention_stamp"] else "")
                   + ("; digitally signed" if f["digitally_signed"] else "")
                   + "</p>")
        if f["matches"]:
            out.append("<p>Matches: " + _e(", ".join(
                f"{k} {v}" for k, v in f["matches"].items())) + "</p>")
        if f["checks"]:
            out.append("<table><tr><th>Check</th><th>Result</th>"
                       "<th>Detail</th></tr>")
            for c in f["checks"]:
                cls = "ok" if c["status"] == "PASS" else "bad"
                out.append(f"<tr><td>{_e(c['check'])}</td>"
                           f"<td class='{cls}'>{_e(c['status'])}</td>"
                           f"<td>{_e(c['detail'])}</td></tr>")
            out.append("</table>")
        elif f["reasons"]:
            out.append("<p class='bad'>" + _e("; ".join(f["reasons"])) + "</p>")
    return "".join(out)


def write_manifest_pdf(rep, path):
    """compliance_manifest.pdf, letter size, made with PyMuPDF's Story."""
    story = fitz.Story(html=manifest_html(rep), user_css=_CSS)
    mediabox = fitz.paper_rect("letter")
    where = mediabox + (36, 36, -36, -48)
    tmp = path + ".part"
    writer = fitz.DocumentWriter(tmp)
    more = 1
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    # on Windows the writer keeps the .part file open until it is freed,
    # and the os.remove() below would then quietly fail
    del writer
    doc = fitz.open(tmp)
    try:
        n = doc.page_count
        for i, page in enumerate(doc):
            page.insert_text((36, page.rect.height - 24),
                             f"Compliance manifest - page {i + 1} of {n}",
                             fontsize=7, color=(0.35, 0.35, 0.35))
        doc.set_metadata({"title": "Compliance manifest",
                          "creator": TOOL, "producer": TOOL})
        doc.save(path, garbage=3, deflate=True)
    finally:
        doc.close()
        try:
            os.remove(tmp)
        except OSError:
            pass
    return path


def summary_lines(rep):
    """Plain lines for the command line and the dialog."""
    lines = []
    for f in rep.files:
        tag = {PROVEN: "PROVEN    ", NOT_PROVEN: "NOT PROVEN",
               FAILED: "FAILED    "}[f.status]
        extra = f" ({f.boxes} redaction(s))" if f.status != FAILED else ""
        lines.append(f"{tag}  {f.rel}{extra}")
        for why in f.reasons[:4]:
            lines.append(f"            - {why}")
    lines.append(f"{len(rep.files)} file(s): {rep.count(PROVEN)} proven, "
                 f"{rep.count(NOT_PROVEN)} not proven, {rep.count(FAILED)} "
                 "failed" + (" (stopped early)" if rep.cancelled else ""))
    if rep.manifest_json:
        lines.append(f"manifest: {rep.manifest_json}")
        lines.append(f"report:   {rep.manifest_pdf}")
    if rep.count(NOT_PROVEN):
        lines.append(f"not proven (do not send): {rep.quarantine}")
    return lines
