"""Redaction for QuantiSheet on the web (web, iPad and iPhone), Dec 8.

The web editor used to save a redacted page as a picture, so the rest of
that page could no longer be searched or copied. This runs the desktop's
own redaction (app/redaction.py) in the browser instead, through Pyodide:
only what is under a box is removed (text, line art and image pixels, and
any form field or markup over it), and the rest of the page stays text.

Nothing is reported as done unless it is proven. After the boxes are
applied the file is written in full (no older revision is kept inside it),
opened again from those bytes, and checked twice:

* redaction.proof(): box by box, no text, line art, image pixels or form
  field is left inside it;
* redaction.leak_check(): the words that were under the boxes are not
  anywhere in the file - page text, markups, form fields, metadata, every
  object and stream (unless the same word still shows outside the boxes,
  which is reported, not hidden).

Either check failing raises an error and the page saves nothing. A locked
(encrypted) PDF is refused the same way the editor refuses other edits.

Coordinates from and to the page are PDF user space (y up, the page's own
numbers, unrotated), the same as pdf-lib and the editor's shapes.
"""
import re

import fitz

from . import pdfcore, redaction
from .dmoney import c2 as _c2

# the pattern names, in the desktop's order (pdfcore.PATTERNS)
KINDS = ["Words or phrases"] + list(pdfcore.PATTERNS) + ["Regular expression"]
MAX_HITS = 5000
MIN_WORD = redaction.MIN_WORD


class Locked(ValueError):
    pass


def _locked(searching=False):
    if searching:
        return Locked("this PDF is locked (encrypted by its owner), so it "
                      "can't be redacted here. Ask for an unlocked copy.")
    return Locked("this PDF is locked (encrypted by its owner), so the "
                  "redaction can't be written into it. Nothing was saved. "
                  "Undo the redaction to save it as it is, or ask for an "
                  "unlocked copy.")


def _open(path, searching=False):
    doc = fitz.open(path)
    # a password to open it, or only an owner's lock (it opens, but writing
    # it here would drop the owner's protection): refused either way, as the
    # editor refuses its other edits on a locked PDF
    if doc.needs_pass or doc.is_encrypted or (doc.metadata or {}).get("encryption"):
        doc.close()
        raise _locked(searching)
    return doc


def to_op(page, rect):
    """PDF user space -> the page's unrotated MuPDF coordinates."""
    return (fitz.Rect(rect) * page.transformation_matrix).normalize()


def to_pdf(page, rect):
    """The page's unrotated MuPDF coordinates -> PDF user space."""
    return (fitz.Rect(rect) * ~page.transformation_matrix).normalize()


# ---- search ------------------------------------------------------------------

def patterns():
    return {"kinds": KINDS}


def find(path, kind="Words or phrases", text="", whole_word=False,
         case=False):
    """Every match, as the desktop's Search & Redact finds them
    (pdfcore.find_for_redaction: same patterns, same card-number check):
    {"hits": [{"page": 0-based, "rect": [x0, y0, x1, y1] PDF space}],
     "pages": how many pages have one, "more": True if cut at MAX_HITS}."""
    doc = _open(path, searching=True)
    try:
        if kind == "Words or phrases":
            q = dict(text=text or "", whole_word=bool(whole_word))
        elif kind in pdfcore.PATTERNS:
            q = dict(pattern=pdfcore.PATTERNS[kind])
        elif kind == "Regular expression":
            if not (text or "").strip():
                return {"hits": [], "pages": 0, "more": False}
            try:
                re.compile(text)
            except re.error as e:
                raise ValueError(f"That regular expression isn't valid: {e}")
            q = dict(pattern=text)
        else:
            raise ValueError(f"Unknown search: {kind}")
        hits, more = [], False
        for pno, r in pdfcore.find_for_redaction(doc, case=bool(case), **q):
            if len(hits) >= MAX_HITS:
                more = True
                break
            # a hair bigger than the letters, so their edges go too
            box = to_pdf(doc[pno], fitz.Rect(r) + (-0.5, -0.5, 0.5, 0.5))
            # page points, not money: 3 places (round(x, 2) is kept for
            # cents alone, which go through dmoney)
            hits.append({"page": pno, "rect": [round(v, 3) for v in box]})
        return {"hits": hits, "pages": len({h["page"] for h in hits}),
                "more": more}
    finally:
        doc.close()


# ---- applying ----------------------------------------------------------------

def _words_in(page, op_rect):
    """The words a box takes away (op coordinates; the middle of the word
    inside it), for the leak checks."""
    out = set()
    for w in page.get_text("words"):
        wr = fitz.Rect(w[:4])
        mid = fitz.Point((wr.x0 + wr.x1) / 2, (wr.y0 + wr.y1) / 2)
        if not op_rect.contains(mid):
            continue
        t = w[4].strip(".,;:()[]{}\"'")
        if len(t) >= MIN_WORD:
            out.add(t)
    return out


def _split(text):
    out = set()
    for t in str(text or "").split():
        t = t.strip(".,;:()[]{}\"'")
        if len(t) >= MIN_WORD:
            out.add(t)
    return out


def _hidden_words(page, rects):
    """Words of the form fields and markups over the boxes (they go with
    the box, so their words must not be left anywhere in the file)."""
    out = set()
    hit = lambda r: any((r & b).is_valid and not (r & b).is_empty for b in rects)  # noqa: E731
    try:
        for w in page.widgets() or []:
            if hit(fitz.Rect(w.rect)):
                out |= _split(w.field_value)
    except Exception:                                     # noqa: BLE001
        pass
    for a in page.annots() or []:
        if hit(fitz.Rect(a.rect)):
            out |= _split(" ".join(str(v) for k, v in (a.info or {}).items()
                                   if k in ("content", "subject", "title")))
    return out


def _annot_op_rect(page, annot):
    # text, markups and redaction boxes share PyMuPDF's unrotated page
    # coordinates (the page's own, before its /Rotate is applied)
    return fitz.Rect(annot.rect)


def _remove_markups(page, rects):
    """Markups (notes, drawings, highlights, links...) over a box are
    deleted: one would otherwise still show on top of the black box, or
    keep its words in the file. Returns how many."""
    gone = 0
    for _ in range(redaction.MAX_PER_PAGE):
        hit = None
        for a in page.annots() or []:
            if a.type[0] == fitz.PDF_ANNOT_REDACT:
                continue
            ar = _annot_op_rect(page, a)
            if any((ar & r).is_valid and not (ar & r).is_empty for r in rects):
                hit = a
                break
        if hit is None:
            break
        page.delete_annot(hit)
        gone += 1
    for ln in page.get_links() or []:
        lr = fitz.Rect(ln.get("from"))
        if any((lr & r).is_valid and not (lr & r).is_empty for r in rects):
            page.delete_link(ln)
            gone += 1
    return gone


def _redact_page(doc, page, rects, fill):
    """The desktop's redaction (redaction.redact) for all of a page's boxes
    at once: form fields under them deleted, then one pass removing text,
    line art touching them and image pixels, each box painted and
    recorded on the page."""
    pno = page.number
    earlier = [b for b in redaction.recorded(doc, pno)
               if any(b.intersects(r) for r in rects)]
    for r in rects:
        redaction.remove_fields(page, r)
    markups = _remove_markups(page, rects)
    for r in rects:
        page.add_redact_annot(r, fill=fill, cross_out=False)
    kw = dict(images=redaction._const("PDF_REDACT_IMAGE_PIXELS", 2),
              graphics=redaction._const("PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED", 2),
              text=redaction._const("PDF_REDACT_TEXT_REMOVE", 0))
    page.apply_redactions(**kw)
    if earlier:
        boxes = {redaction._key(d["rect"])
                 for d in redaction._black_boxes(page, None)}
        for b in earlier:
            if redaction._key(b) not in boxes:
                page.draw_rect(b, color=None, fill=fill, width=0,
                               overlay=True)
    for r in rects:
        redaction.remember(doc, pno, r)
    return markups


def _fill(value):
    try:
        c = tuple(float(x) for x in value)
        if len(c) == 3 and all(0 <= x <= 1 for x in c):
            return c
    except (TypeError, ValueError):
        pass
    return redaction.FILL


def apply(path, out, boxes):
    """Redact `boxes` ([{"page": 0-based, "rect": PDF space, "fill":
    [r, g, b] 0-1}]) in the PDF at `path`, write it in full to `out`, and
    prove it. Raises (nothing written) unless the proof passes."""
    doc = _open(path)
    try:
        by_page = {}
        for b in boxes or []:
            pno = int(b["page"])
            if not 0 <= pno < doc.page_count:
                raise ValueError(f"A redaction is on page {pno + 1}, which "
                                 "isn't in the PDF. Nothing was saved.")
            r = to_op(doc[pno], b["rect"])
            if r.is_empty or r.width < 0.5 or r.height < 0.5:
                continue
            by_page.setdefault(pno, []).append((r, _fill(b.get("fill"))))
        if not by_page:
            raise ValueError("No redaction box to apply. Nothing was saved.")
        words, areas, markups = set(), [], 0
        for pno in sorted(by_page):
            page = doc[pno]
            for r, _f in by_page[pno]:
                words |= _words_in(page, r)
            words |= _hidden_words(page, [r for r, _f in by_page[pno]])
            # one colour per pass (a page can mix colours)
            for fill in {f for _r, f in by_page[pno]}:
                rects = [r for r, f in by_page[pno] if f == fill]
                markups += _redact_page(doc, page, rects, fill)
                page = doc[pno]
            areas += [(pno, r) for r, _f in by_page[pno]]
        # Dec 16 (a buyer's test: a box on the practice drawing plus Find &
        # Redact wouldn't save): a redacted word that is also in the
        # document's own title or subject was "still in the file". Words
        # the properties held before are reported as showing elsewhere,
        # like words still printed outside the boxes, not a failed proof
        props = _props_words(doc, words)
        from . import safeio
        doc.save(out, garbage=max(1, safeio.gc_level(doc)), deflate=True,
                 incremental=False)
    finally:
        doc.close()
    return prove(out, areas, words, markups, props)


def _props_words(doc, words):
    """The `words` already in the document's properties or XMP."""
    rx = _rx(words)
    if rx is None:
        return set()
    low = {w.lower(): w for w in words}
    text = " ".join(str(v) for v in (doc.metadata or {}).values())
    try:
        text += " " + (doc.get_xml_metadata() or "")
    except Exception:                                     # noqa: BLE001
        pass
    return {low.get(m.group(1).lower(), m.group(1))
            for m in rx.finditer(text)}


# ---- the words, anywhere in the written file ---------------------------------
#
# redaction.leak_check (the desktop's, which warns after a save) looks for
# the words as bare substrings of every object, so a word such as "CODE"
# is "found" in /FlateDecode. Here a find stops the save, so the words are
# looked for where text can actually be: the pages' text, markups, form
# fields, document properties and XMP, embedded files, and every string in
# every object and stream (literal and hex, kerned pieces joined), each
# word matched whole.

_LIT = re.compile(rb"\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)", re.S)
_ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f",
        b"(": b"(", b")": b")", b"\\": b"\\"}


def _unescape(lit):
    out, i, n = bytearray(), 0, len(lit)
    while i < n:
        c = lit[i:i + 1]
        if c != b"\\":
            out += c
            i += 1
            continue
        nxt = lit[i + 1:i + 2]
        if nxt in _ESC:
            out += _ESC[nxt]
            i += 2
        elif nxt.isdigit():
            j = i + 1
            while j < min(n, i + 4) and lit[j:j + 1] in b"01234567":
                j += 1
            out.append(int(lit[i + 1:j], 8) & 0xFF)
            i = j
        else:
            i += 2
    return bytes(out)


def _decode(b):
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", "ignore")
    t = b.decode("latin-1")
    if len(b) % 2 == 0 and b[:1] == b"\x00":
        t += " " + b.decode("utf-16-be", "ignore")
    return t


def strings_in(raw):
    """The text of every PDF string in `raw` (literal and hex), each on its
    own and the pieces of one show joined (kerned words)."""
    raw = raw or b""
    parts = [_decode(_unescape(m.group(0)[1:-1])) for m in _LIT.finditer(raw)]
    for m in redaction._HEX.finditer(raw):
        h = re.sub(rb"\s", b"", m.group(1))
        try:
            parts.append(_decode(bytes.fromhex(
                (h + b"0" * (len(h) % 2)).decode("ascii"))))
        except ValueError:
            continue
    return "\n".join(parts) + "\n" + "".join(parts)


def _rx(words):
    alts = sorted({w for w in words if w}, key=len, reverse=True)
    if not alts:
        return None
    return re.compile(r"(?<![0-9A-Za-z])(" + "|".join(map(re.escape, alts)) +
                      r")(?![0-9A-Za-z])", re.I)


def leaks(path, words, visible=()):
    """{place: [words]} - where the redacted words (less the ones still
    showing outside the boxes) can still be found in the file at `path`."""
    want = {w for w in words if w} - set(visible or ())
    rx = _rx(want)
    if rx is None:
        return {}
    low = {w.lower(): w for w in want}
    found = {}

    def hit(place, text):
        for m in rx.finditer(text or ""):
            found.setdefault(place, set()).add(low.get(m.group(1).lower(),
                                                       m.group(1)))
    d = fitz.open(path)
    try:
        for i, pg in enumerate(d):
            hit(f"page {i + 1} text", pg.get_text())
            for a in pg.annots() or []:
                hit(f"page {i + 1} markups", " ".join(
                    str(v) for v in (a.info or {}).values()))
            for wdg in pg.widgets() or []:
                hit(f"page {i + 1} form fields", str(wdg.field_value or ""))
        for n in d.embfile_names():
            try:
                hit(f"embedded file {n}",
                    d.embfile_get(n).decode("utf-8", "ignore"))
            except Exception:                             # noqa: BLE001
                pass
        hit("document properties", " ".join(str(v) for v in
                                             (d.metadata or {}).values()))
        try:
            hit("XMP metadata", d.get_xml_metadata())
        except Exception:                                 # noqa: BLE001
            pass
        for x in range(1, d.xref_length()):
            try:
                src = d.xref_object(x, compressed=False)
                hit("other content in the file",
                    strings_in(src.encode("latin-1", "ignore")))
                if d.xref_is_stream(x):
                    raw = d.xref_stream(x) or b""
                    hit("other content in the file", strings_in(raw))
                    if "/Metadata" in src or "/EmbeddedFile" in src:
                        hit("other content in the file",
                            raw.decode("utf-8", "ignore"))
            except Exception:                             # noqa: BLE001
                continue
    finally:
        d.close()
    return {k: sorted(v) for k, v in found.items()}


def prove(out, areas, words, markups=0, props=()):
    """Read the written file back and prove the boxes are clean and the
    words gone; raise if not (the page then saves nothing)."""
    saved = fitz.open(out)
    try:
        results = redaction.proof(saved, areas, copy=False)
        visible = redaction.visible_words(saved)
        images = any(pg.get_images() for pg in saved)
    finally:
        saved.close()
    bad = redaction.failures(results)
    visible = set(visible) | set(props or ())
    left = leaks(out, words, visible)
    if bad or left or len(results) != len(areas):
        lines = [r.describe() for r in bad[:5]]
        if left:
            lines.append("the words under a box can still be found in the "
                         "file (" + ", ".join(sorted(left)) + ")")
        if len(results) != len(areas):
            lines.append("not every box could be checked")
        raise ValueError("The redaction couldn't be proven complete, so "
                         "nothing was saved: " + "; ".join(lines) + ".")
    status, item, _detail = redaction.summary(results)
    elsewhere = sorted(set(words) & visible)
    return {"out": out, "boxes": len(areas),
            "pages": len({p for p, _r in areas}), "proof": status,
            "proof_item": item, "markups_removed": markups,
            "elsewhere": elsewhere[:20], "elsewhere_count": len(elsewhere),
            "pictures": images,
            # for the page's second reader (PDF.js): the words that were
            # under the boxes, which it must not find on those pages
            "words": sorted(words)[:2000]}


# ---- Edit text: the old words out, not under a white box (Dec 16) -----------

def strip_text(path, out, boxes):
    """Take the text inside `boxes` ([{"page", "rect" PDF space}]) out of
    the page's content - only text: line art and pictures stay. For Edit
    text on the web, where the editor couldn't take a changed line's old
    words out itself (a buyer found them still in the file under a white
    box). Written in full to `out` and read back: -> {"out", "stripped":
    [index of each box now clear], "left": [index still holding text]}."""
    doc = _open(path)
    try:
        by_page = {}
        for i, b in enumerate(boxes or []):
            pno = int(b["page"])
            if not 0 <= pno < doc.page_count:
                continue
            r = to_op(doc[pno], b["rect"])
            if r.is_empty:
                continue
            by_page.setdefault(pno, []).append((i, r))
        for pno, items in by_page.items():
            page = doc[pno]
            for _i, r in items:
                page.add_redact_annot(r, fill=False, cross_out=False)
            page.apply_redactions(
                images=redaction._const("PDF_REDACT_IMAGE_NONE", 0),
                graphics=redaction._const("PDF_REDACT_LINE_ART_NONE", 0),
                text=redaction._const("PDF_REDACT_TEXT_REMOVE", 0))
        from . import safeio
        doc.save(out, garbage=max(1, safeio.gc_level(doc)), deflate=True,
                 incremental=False)
    finally:
        doc.close()
    saved = fitz.open(out)
    stripped, left = [], []
    try:
        for pno, items in by_page.items():
            page = saved[pno]
            words = page.get_text("words")
            for i, r in items:
                inner = fitz.Rect(r) + (1, 1, -1, -1)
                hit = any(inner.contains(fitz.Point((w[0] + w[2]) / 2,
                                                    (w[1] + w[3]) / 2))
                          for w in words)
                (left if hit else stripped).append(i)
    finally:
        saved.close()
    return {"out": out, "stripped": sorted(stripped), "left": sorted(left)}
