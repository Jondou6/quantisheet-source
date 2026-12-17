"""Find and Replace Text (Dec 12):
change a word or phrase everywhere it is in the PDF's own text - a date,
a project name, a misspelt company - in one go, not one Edit Text at a
time.

Each line of text (a span: one font, one size) that has a match is
written again with the match replaced: the old letters are taken off the
page (pictures and line work under them stay) and the new line is set at
the same starting point, in the line's own font when the PDF carries all
of it, else a font with the same letter widths (fontmatch.py), else the
nearest standard one, at the same size and colour. A line that comes out
longer than it was is set a little smaller (to 85%) so it keeps to its
place. Scanned pages have no text to change: make them searchable first.

    find(doc, text, case=False, whole=False) -> [hit]
    replace(doc, text, new, case=False, whole=False, only=None) -> count
"""
import logging
import re

import fitz

log = logging.getLogger(__name__)
MAX_HITS = 5000


def _pattern(text, case=False, whole=False):
    text = str(text or "")
    if not text.strip():
        raise ValueError("Type the words to find.")
    pat = re.escape(text)
    if whole:
        pat = r"(?<!\w)" + pat + r"(?!\w)"
    return re.compile(pat, 0 if case else re.IGNORECASE)


def _spans(page):
    d = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE |
                      fitz.TEXT_MEDIABOX_CLIP)
    for b in d.get("blocks", []):
        for li, line in enumerate(b.get("lines", [])):
            if tuple(round(x, 3) for x in line.get("dir", (1, 0))) != (1, 0):
                continue            # turned text: left alone (said so)
            for s in line.get("spans", []):
                if s.get("text"):
                    yield s


def find(doc, text, case=False, whole=False, pages=None):
    """Every match: {page, rect (the match), span (the line's box), text
    (the line), start, end, id}. `id` (page:n) names one for `only`."""
    rx = _pattern(text, case, whole)
    out = []
    for pno in (range(doc.page_count) if pages is None else pages):
        page = doc[pno]
        n = 0
        for s in _spans(page):
            t = s["text"]
            for m in rx.finditer(t):
                chars = None
                bb = fitz.Rect(s["bbox"])
                # the match's own box, from the letters' widths
                try:
                    font = fitz.Font("helv")
                    w = font.text_length(t, fontsize=s["size"]) or 1
                    x0 = bb.x0 + bb.width * font.text_length(
                        t[:m.start()], fontsize=s["size"]) / w
                    x1 = bb.x0 + bb.width * font.text_length(
                        t[:m.end()], fontsize=s["size"]) / w
                    chars = fitz.Rect(x0, bb.y0, x1, bb.y1)
                except Exception:                         # noqa: BLE001
                    chars = bb
                out.append({"page": pno, "rect": list(chars),
                            "span": list(bb), "text": t,
                            "start": m.start(), "end": m.end(),
                            "id": f"{pno}:{n}"})
                n += 1
                if len(out) >= MAX_HITS:
                    return out
    return out


def _font_for(doc, page, span, text):
    """(fontname to insert as, buffer or file or None) for new `text` in
    the span's font."""
    from . import annotate
    name = span.get("font") or ""
    bold = bool(span.get("flags", 0) & 16) or "bold" in name.lower()
    italic = bool(span.get("flags", 0) & 2) or "italic" in name.lower() \
        or "oblique" in name.lower()
    buf = annotate._embedded_font(doc, page, name, text)
    if buf:
        return "PSRep" + str(abs(hash(name)) % 10000), {"fontbuffer": buf}
    try:
        from . import fontmatch
        path, _how = fontmatch.match(name, bold, italic, text)
        if path:
            return "PSRepM" + str(abs(hash(path)) % 10000), \
                {"fontfile": path}
    except Exception:                                     # noqa: BLE001
        log.debug("font match", exc_info=True)
    return annotate._base14(name, bold, italic), {}


def _color(span):
    c = int(span.get("color") or 0)
    return ((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255


def replace(doc, text, new, case=False, whole=False, only=None,
            pages=None):
    """Replace the matches (all, or those whose id is in `only`) and
    return how many were replaced."""
    rx = _pattern(text, case, whole)
    new = str(new or "")
    keep = set(only) if only is not None else None
    done = 0
    for pno in (range(doc.page_count) if pages is None else pages):
        page = doc[pno]
        jobs = []
        n = 0
        for s in _spans(page):
            t = s["text"]
            picked = []
            for m in rx.finditer(t):
                if keep is None or f"{pno}:{n}" in keep:
                    picked.append(m)
                n += 1
            if not picked:
                continue
            out, at = [], 0
            for m in picked:
                out.append(t[at:m.start()])
                out.append(new)
                at = m.end()
            out.append(t[at:])
            jobs.append((s, "".join(out)))
            done += len(picked)
        if not jobs:
            continue
        for s, _t in jobs:
            bb = fitz.Rect(s["bbox"])
            # a little inside the line, so the lines above and below and
            # the next span on the line keep their letters
            h = bb.height
            page.add_redact_annot(fitz.Rect(bb.x0 + 0.2, bb.y0 + h * 0.2,
                                            bb.x1 - 0.2, bb.y1 - h * 0.2))
        page.apply_redactions(
            images=getattr(fitz, "PDF_REDACT_IMAGE_NONE", 0),
            graphics=getattr(fitz, "PDF_REDACT_LINE_ART_NONE", 0))
        for s, t in jobs:
            if not t.strip():
                continue
            fname, kw = _font_for(doc, page, s, t)
            size = float(s.get("size") or 10)
            try:
                if kw:
                    page.insert_font(fontname=fname, **kw)
                    font = fitz.Font(**kw)
                else:
                    font = fitz.Font(fname)
                width = font.text_length(t, fontsize=size)
            except Exception:                             # noqa: BLE001
                fname, kw = "helv", {}
                width = fitz.get_text_length(t, fontsize=size)
            old = fitz.Rect(s["bbox"]).width
            if old > 0 and width > old * 1.02:
                size = max(size * 0.85, size * old / width)
            page.insert_text(fitz.Point(s["origin"]), t, fontsize=size,
                             fontname=fname, color=_color(s))
    return done
