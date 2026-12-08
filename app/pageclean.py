"""Page clean-up: the page tools a full PDF editor has that
QuantiSheet didn't - blank pages, white margins, duplicate pages, reverse
order - plus a word count. No Qt here; the web version shares it.

    blank_pages(doc)          pages with nothing on them (scanner
                              separator sheets, the back of one-sided scans)
    delete_pages(doc, pages)  takes them out (takeoff scales stay with
                              their pages, as with every page tool)
    content_box(page)         the box around everything printed
    crop_white(doc, pages)    trim white margins (a crop - nothing is
                              thrown away, Crop Pages can undo it)
    duplicates(doc)           groups of pages that are the same sheet
    reverse(doc)              last page first (a stack scanned upside down)
    word_count(doc)           words and characters, per page and in all
"""
import hashlib
import re

import fitz

from . import jobdata, pagetools

WHITE = 245                    # a pixel this light (0-255) counts as paper


def _ink_fraction(page, dpi=24):
    """Share of a small rendering that isn't paper-white (annotations
    included: a page with only a markup is not blank)."""
    pix = page.get_pixmap(dpi=dpi, alpha=False, colorspace=fitz.csGRAY,
                          annots=True)
    s = pix.samples
    if not s:
        return 0.0
    dark = sum(1 for b in s if b < WHITE)
    return dark / len(s)


def is_blank(page, tolerance=0.002):
    """Nothing on it but paper: no words, no markups, and (for scans)
    hardly a speck of ink. `tolerance` is the share of specks allowed -
    scanner dust on an empty sheet."""
    if page.get_text("text").strip():
        return False
    if page.first_annot is not None or page.first_widget is not None:
        return False
    return _ink_fraction(page) <= tolerance


def blank_pages(doc, tolerance=0.002):
    return [i for i in range(doc.page_count)
            if is_blank(doc[i], tolerance)]


def delete_pages(doc, pages):
    """Take pages out (never all of them)."""
    pages = sorted(set(p for p in pages if 0 <= p < doc.page_count))
    if not pages:
        return 0
    pagetools.delete(doc, pages)
    return len(pages)


def content_box(page, dpi=50):
    """The box around everything printed on the page (unrotated page
    coordinates), or None for a blank page. Read from a small rendering,
    so a scanned sheet works the same as a CAD export and a white box
    painted over the whole page doesn't count."""
    pix = page.get_pixmap(dpi=dpi, alpha=False, colorspace=fitz.csGRAY,
                          annots=True)
    w, h, s = pix.width, pix.height, pix.samples
    stride = pix.stride
    rows = [y for y in range(h)
            if min(s[y * stride:y * stride + w]) < WHITE]
    if not rows:
        return None
    y0, y1 = rows[0], rows[-1] + 1
    x0, x1 = w, 0
    for y in range(y0, y1):
        line = s[y * stride:y * stride + w]
        for x in range(0, x0):
            if line[x] < WHITE:
                x0 = x
                break
        for x in range(w - 1, x1 - 1, -1):
            if line[x] < WHITE:
                x1 = x + 1
                break
    scale = 72.0 / dpi
    # pixels are of the page as shown (rotated, starting at the crop
    # box): take the rotation off, then shift into crop-box coordinates
    shown = fitz.Rect(x0 * scale, y0 * scale, x1 * scale, y1 * scale)
    r = fitz.Rect(shown * page.derotation_matrix).normalize()
    tl = page.cropbox.tl
    r = fitz.Rect(r.x0 + tl.x, r.y0 + tl.y, r.x1 + tl.x, r.y1 + tl.y)
    return r


def crop_white(doc, pages=None, margin=9.0):
    """Crop each page to what's printed on it plus `margin` points (an
    eighth of an inch by default). Blank pages are left alone. Returns the
    pages cropped. A crop hides the margin; it doesn't delete anything."""
    done = []
    for pno in (pages if pages is not None else range(doc.page_count)):
        page = doc[pno]
        box = content_box(page)
        if box is None:
            continue
        r = (box + (-margin, -margin, margin, margin)) & page.mediabox
        if r.is_empty or r.width < 36 or r.height < 36:
            continue
        cur = page.cropbox
        # already trimmed (a small rendering can't place an edge closer
        # than a couple of points, so a second run must change nothing)
        if max(abs(r.x0 - cur.x0), abs(r.y0 - cur.y0), abs(r.x1 - cur.x1),
               abs(r.y1 - cur.y1)) < 4 or (cur.contains(box) and
                                           all(abs(a - b) <= margin + 4
                                               for a, b in zip(r, cur))):
            continue
        page.set_cropbox(r)
        done.append(pno)
    return done


def _fingerprint(page):
    """A page's words (spaces evened out), its size, and a small grey
    picture (bytes, quantized so tiny rendering differences don't
    matter)."""
    words = re.sub(r"\s+", " ", page.get_text("text")).strip()
    size = (round(page.rect.width / 4), round(page.rect.height / 4))
    if words:                       # words decide; no picture needed
        return words, size, None, b""
    pix = page.get_pixmap(dpi=36, alpha=False, colorspace=fitz.csGRAY)
    pic = bytes((b // 32) for b in pix.samples)
    return words, size, (pix.width, pix.height), pic


# two scans (no words) count as the same page when at most this share of
# their pixels differ (a re-save, a speck of dust); kept very small so
# sheets that differ only in a sheet number stay apart
PICTURE_TOLERANCE = 0.0002


def _alike(a, b):
    if a[2] != b[2]:
        return False
    diff = sum(1 for x, y in zip(a[3], b[3]) if abs(x - y) > 1)
    return diff <= PICTURE_TOLERANCE * len(a[3])


def duplicates(doc):
    """[[page, page, ...]] - each group the same sheet more than once,
    0-based, first copy first. Pages with words match on their words
    and page size, so a copy whose picture differs a little (a mark, a
    re-save) still matches; pages without words (scans) match on how
    they look, allowing small differences."""
    groups, by_words, pictures = [], {}, []
    for i in range(doc.page_count):
        f = _fingerprint(doc[i])
        words, size = f[0], f[1]
        if words:
            key = (hashlib.sha1(words.encode("utf-8")).hexdigest(), size)
            if key in by_words:
                groups[by_words[key]].append(i)
            else:
                by_words[key] = len(groups)
                groups.append([i])
            continue
        for g, first in pictures:           # no words (a scan): the look
            if first[1] == size and _alike(first, f):
                groups[g].append(i)
                break
        else:
            pictures.append((len(groups), f))
            groups.append([i])
    return [g for g in groups if len(g) > 1]


def reverse(doc):
    """Last page first. Takeoff scales stay with their pages."""
    n = doc.page_count
    if n < 2:
        return
    pagetools.reorder(doc, list(range(n - 1, -1, -1)))


def word_count(doc, pages=None):
    """{"words", "characters", "characters_no_spaces", "pages":
    [(page, words)], "no_text": [pages with no words (scans)]}"""
    total_w = total_c = total_ns = 0
    per, empty = [], []
    for pno in (pages if pages is not None else range(doc.page_count)):
        text = doc[pno].get_text("text")
        words = len(re.findall(r"\S+", text))
        chars = len(re.sub(r"\s+", " ", text).strip())
        total_w += words
        total_c += chars
        total_ns += len(re.sub(r"\s", "", text))
        per.append((pno, words))
        if not words:
            empty.append(pno)
    return {"words": total_w, "characters": total_c,
            "characters_no_spaces": total_ns, "pages": per,
            "no_text": empty}


__all__ = ["blank_pages", "delete_pages", "content_box", "crop_white",
           "duplicates", "reverse", "word_count", "is_blank", "jobdata"]
