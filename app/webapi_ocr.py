"""Make Searchable (OCR) for QuantiSheet on the web, iPad and iPhone (Dec 8,
the Acrobat gap plan, item 5).

The words are read on the device by Tesseract (tesseract.js 7, Apache-2.0,
bundled with the web build - nothing is fetched from anywhere else and
nothing is uploaded); this module does the PDF side with the desktop's own
OCR code (app/acrobat.py): which pages need reading (page_has_text), the
300 / 200 dpi choice (ocr_dpi), the 2000-pixel tiles (TILE_PX,
TILE_OVERLAP), the confidence and noise filter (OCR_MIN_CONF, _plausible),
the words the text layer already has (_new_words) and the printed lines
(ocr_lines). web-ocr.js draws nothing itself: it reads the tiles drawn
here and hands the words back.

Honest by design:
- a page that has real text is never read and never changed; on a scan
  with a few typed words (a stamp), only words the page doesn't already
  have are added (_new_words);
- the words are written as invisible text (render mode 3) over the page,
  so the page looks exactly the same - checked below by drawing each page
  before and after;
- every page read by OCR is marked, twice: /QSOCR in the page's own
  dictionary (when, how many words, the average confidence) and its
  words inside a /QSOCR marked-content block, which the viewer reads to
  say "text read by OCR" on that page;
- a page where nothing readable was found is left as it was and reported
  as not read - never as done.

    ocr_begin  {path}          open the PDF; what each page is (text,
                               scan, mixed, photo, blank, ocr)
    ocr_tiles  {page}          draw a page's tiles to /job/ocr/*.png
    ocr_add    {page, tsv}     the words Tesseract found in each tile ->
                               invisible text on the page
    ocr_finish {out}           save to `out` and check it
    ocr_cancel {}              forget the open PDF
"""
import datetime
import os

import fitz

from . import acrobat, safeio

TILE_DIR = "/job/ocr"
MARK = "QSOCR"                       # page key and marked-content tag
ENGINE = "Tesseract 5 (tesseract.js 7.0.0), English"

# a scan with a few typed words on it (a RECEIVED stamp, a typed page
# number): fewer words than this, over a picture covering most of the page
MIXED_WORDS = 60
MIXED_COVER = 0.6

# fewer words than this, at an average confidence under FEW_CONF: junk
FEW_WORDS = 20
FEW_CONF = 80

_job = {}


def _close():
    doc = _job.get("doc")
    if doc is not None:
        try:
            doc.close()
        except Exception:                                  # noqa: BLE001
            pass
    _job.clear()


# ---- what each page is ----------------------------------------------------

_MID = bytes(1 if 60 < v < 200 else 0 for v in range(256))
_INK = bytes(1 if v < 200 else 0 for v in range(256))


def _look(page):
    """(photo, blank) from a small grey drawing of the page - the desktop's
    is_photo test (lots of mid-grey) without numpy, which the web engine
    loads only for the sheet comparer."""
    try:
        pix = page.get_pixmap(dpi=40, colorspace=fitz.csGRAY, alpha=False,
                              annots=False)
        s = bytes(pix.samples)
    except Exception:                                      # noqa: BLE001
        return False, False
    if not s:
        return False, True
    mid = s.translate(_MID).count(1) / len(s)
    ink = s.translate(_INK).count(1) / len(s)
    return mid > 0.45, ink < 0.002


def _cover(page):
    """How much of the page its pictures cover (0..1, overlaps counted
    once only roughly: capped at 1)."""
    area = abs(page.rect) or 1
    got = 0.0
    try:
        for info in page.get_image_info():
            r = fitz.Rect(info["bbox"]) & page.rect
            if not r.is_empty:
                got += abs(r)
    except Exception:                                      # noqa: BLE001
        return 0.0
    return min(1.0, got / area)


def is_marked(doc, page):
    try:
        return doc.xref_get_key(page.xref, MARK)[0] != "null"
    except Exception:                                      # noqa: BLE001
        return False


def page_kind(doc, page):
    """text   real text: never read, never changed
       ocr    read by OCR already (QuantiSheet's mark)
       mixed  a scan with a few typed words: only new words are added
       scan   no text: read it
       photo  a photo or rendering: OCR would only add junk
       blank  nothing on it to read"""
    if is_marked(doc, page):
        return "ocr"
    if acrobat.page_has_text(page):
        try:
            words = len(page.get_text("words"))
        except Exception:                                  # noqa: BLE001
            words = MIXED_WORDS
        if words < MIXED_WORDS and _cover(page) >= MIXED_COVER:
            return "mixed"
        return "text"
    photo, blank = _look(page)
    if blank:
        return "blank"
    if photo:
        return "photo"
    return "scan"


def ocr_begin(path):
    _close()
    doc = fitz.open(path)
    if doc.needs_pass or safeio.is_encrypted(doc):
        doc.close()
        raise ValueError("This PDF is protected. Use Password & Split > "
                         "Remove Security first, then make it searchable.")
    kinds = [page_kind(doc, p) for p in doc]
    _job.update(doc=doc, path=path, kinds=kinds, tiles={}, done={})
    counts = {}
    for k in kinds:
        counts[k] = counts.get(k, 0) + 1
    return {"pages": len(doc), "kinds": kinds, "counts": counts,
            "engine": ENGINE}


# ---- tiles ----------------------------------------------------------------

def _doc():
    doc = _job.get("doc")
    if doc is None:
        raise ValueError("No PDF is open for OCR - start again.")
    return doc


def ocr_tiles(page):
    """Draw page `page` (as it is shown, rotation and all) in tiles, the
    desktop's sizes (acrobat._draw_tiles), as PNG files for Tesseract."""
    doc = _doc()
    pg = doc[int(page)]
    dpi = acrobat.ocr_dpi(pg)
    zoom = dpi / 72.0
    tile = acrobat.TILE_PX / zoom
    ov = acrobat.TILE_OVERLAP / zoom
    R = pg.rect
    m = fitz.Matrix(zoom, zoom)
    os.makedirs(TILE_DIR, exist_ok=True)
    for name in os.listdir(TILE_DIR):
        try:
            os.remove(os.path.join(TILE_DIR, name))
        except OSError:
            pass
    try:
        dl = pg.get_displaylist(annots=False)

        def draw(clip):
            return dl.get_pixmap(matrix=m, clip=clip, colorspace=fitz.csGRAY,
                                 alpha=False)
    except Exception:                                      # noqa: BLE001
        def draw(clip):
            return pg.get_pixmap(matrix=m, clip=clip, colorspace=fitz.csGRAY,
                                 alpha=False, annots=False)
    tiles, files = [], []
    y, k = R.y0, 0
    while y < R.y1 - 1:
        x = R.x0
        while x < R.x1 - 1:
            core = fitz.Rect(x, y, min(x + tile, R.x1), min(y + tile, R.y1))
            clip = fitz.Rect(core.x0 - ov, core.y0 - ov, core.x1 + ov,
                             core.y1 + ov) & R
            pix = draw(clip)
            f = f"{TILE_DIR}/p{int(page)}_{k}.png"
            pix.save(f)
            files.append({"file": f, "w": pix.width, "h": pix.height})
            tiles.append((tuple(clip), tuple(core)))
            del pix
            k += 1
            x += tile
        y += tile
    _job["tiles"][int(page)] = {"tiles": tiles, "zoom": zoom}
    return {"page": int(page), "dpi": dpi, "tiles": files}


def tsv_words(text):
    """[(x0, y0, x1, y1, text, conf)] from Tesseract's TSV (the columns
    the desktop reads in acrobat._tess_tile)."""
    words = []
    for line in (text or "").splitlines()[1:]:
        cols = line.split("\t")
        if len(cols) < 12 or not cols[11].strip():
            continue
        try:
            left, top, w, h = (int(c) for c in cols[6:10])
            conf = float(cols[10])
        except ValueError:
            continue
        words.append((left, top, left + w, top + h, cols[11].strip(), conf))
    return words


def _reading_order(lines):
    """Printed lines top to bottom, left to right along a row, so the text
    reads in order when copied or extracted (ocr_lines gives them left to
    right across the whole page)."""
    rows = []
    for r, t in sorted(lines, key=lambda x: x[0].y1):
        if rows and abs(r.y1 - rows[-1][0]) <= 0.5 * max(r.height, 1):
            rows[-1][1].append((r, t))
        else:
            rows.append([r.y1, [(r, t)]])
    return [x for _y, row in rows for x in sorted(row, key=lambda x: x[0].x0)]


def _junk(words, confs):
    """True for what OCR makes of scribbles, a photo or a poor scan: a few
    words at low confidence, or mostly one- and two-letter fragments at
    middling confidence. Nothing is written for such a page."""
    if not words:
        return False
    mean = sum(confs) / len(confs)
    if len(words) < FEW_WORDS and mean < FEW_CONF:
        return True
    real = sum(1 for _r, t in words
               if sum(ch.isalnum() for ch in t) >= 3)
    return mean < 85 and real / len(words) < 0.4


def _write(page, words):
    """Write [(Rect as shown, text)] as invisible text, a printed line at a
    time (acrobat.ocr_lines), sized to cover each line as acrobat.add_words
    does - but placed in the page's own coordinates, turned with the page,
    so a sheet with /Rotate 90 gets its words where they are shown and
    reading along their line. Returns how many lines were written."""
    rot = page.rotation
    der = page.derotation_matrix
    font = fitz.Font("helv")
    shape = page.new_shape()
    n = 0
    for r, text in _reading_order(acrobat.ocr_lines(words)):
        text = "".join(ch if ord(ch) < 256 else "?" for ch in text)
        if not text.strip() or r.height <= 0:
            continue
        size = r.height * 0.85
        width = font.text_length(text, fontsize=size)
        if width > 0:
            size = max(r.height * 0.5, min(r.height * 1.2,
                                           size * r.width / width))
        pt = fitz.Point(r.x0, r.y1 - r.height * 0.2) * der
        try:
            shape.insert_text(pt, text, fontsize=size, fontname="helv",
                              render_mode=3, rotate=rot)
            n += 1
        except Exception:                                  # noqa: BLE001
            continue
    if not n:
        return 0
    doc = page.parent
    old = set(page.get_contents())
    shape.commit(overlay=True)
    # the words go inside a /QSOCR marked-content block, so a reader (the
    # web viewer) can tell OCR text from the page's own
    for x in page.get_contents():
        if x in old:
            continue
        data = doc.xref_stream(x) or b""
        if b"3 Tr" in data:
            doc.update_stream(x, b"/" + MARK.encode() + b" BMC\n" + data +
                              b"\nEMC\n")
    return n


def ocr_add(page, tsv):
    """The words Tesseract found in each tile of `page` (its TSV, in tile
    order) onto the page. Returns what was kept and why the rest wasn't."""
    doc = _doc()
    i = int(page)
    job = _job["tiles"].pop(i, None)
    if job is None:
        raise ValueError(f"Page {i + 1} wasn't drawn for OCR - start again.")
    if len(tsv or []) != len(job["tiles"]):
        raise ValueError(f"Page {i + 1}: {len(tsv or [])} tile readings for "
                         f"{len(job['tiles'])} tiles - nothing was added.")
    zoom = job["zoom"]
    found, low, noise, confs = [], 0, 0, []
    for (clip, core), text in zip(job["tiles"], tsv):
        clip, core = fitz.Rect(clip), fitz.Rect(core)
        for x0, y0, x1, y1, word, conf in tsv_words(text):
            r = fitz.Rect(clip.x0 + x0 / zoom, clip.y0 + y0 / zoom,
                          clip.x0 + x1 / zoom, clip.y0 + y1 / zoom)
            c = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
            if not core.contains(c):              # the overlap: keep once
                continue
            if conf < acrobat.OCR_MIN_CONF:
                low += 1
                continue
            if not acrobat._plausible(word):
                noise += 1
                continue
            found.append((r, word))
            confs.append(conf)
    pg = doc[i]
    # words the page already has (a typed stamp on a scan) are not added
    # again: compared where the page keeps its own words (unrotated)
    der = pg.derotation_matrix
    # (each word's place in `found` goes through in place of its text)
    unrot = [(fitz.Rect(r * der).normalize(), k)
             for k, (r, _t) in enumerate(found)]
    keep = sorted(k for _r, k in acrobat._new_words(pg, unrot))
    kept = [found[k] for k in keep]
    kconf = [confs[k] for k in keep]
    # a few words read with low confidence are what OCR makes of
    # scribbles, a photo or a bad scan: not written, said plainly
    if _junk(kept, kconf):
        _job["done"][i] = {"words": 0, "unsure": len(kept), "low": low,
                           "noise": noise}
        return {"page": i, "words": 0, "lines": 0, "unsure": len(kept),
                "low": low, "noise": noise,
                "already": len(found) - len(kept)}
    lines = _write(pg, kept) if kept else 0
    if not lines:
        _job["done"][i] = {"words": 0, "low": low, "noise": noise,
                           "had": len(found) - len(kept)}
        return {"page": i, "words": 0, "lines": 0, "low": low,
                "noise": noise, "already": len(found) - len(kept)}
    mean = round(sum(kconf) / len(kconf)) if kconf else 0
    when = datetime.datetime.now().strftime("D:%Y%m%d%H%M%S")
    doc.xref_set_key(pg.xref, MARK,
                     f"<</Engine({ENGINE})/Date({when})/Words {len(kept)}"
                     f"/Conf {mean}>>")
    _job["done"][i] = {"words": len(kept), "lines": lines, "conf": mean,
                       "low": low, "noise": noise}
    return {"page": i, "words": len(kept), "lines": lines, "conf": mean,
            "low": low, "noise": noise, "already": len(found) - len(kept)}


# ---- save and check -------------------------------------------------------

def _same_look(a, b):
    """The two pages draw the same (the OCR text is invisible)."""
    m = fitz.Matrix(0.5, 0.5)
    pa = a.get_pixmap(matrix=m, colorspace=fitz.csGRAY, alpha=False)
    pb = b.get_pixmap(matrix=m, colorspace=fitz.csGRAY, alpha=False)
    return (pa.width, pa.height, pa.samples) == (pb.width, pb.height,
                                                 pb.samples)


def check(src, out, done, kinds):
    """What's wrong with `out` (an empty list: nothing). Every page that
    wasn't read says exactly what it said before; every page read by OCR
    draws the same as before, has its words, and is marked."""
    bad = []
    if len(out) != len(src):
        return [f"it has {len(out)} pages, not {len(src)}"]
    for i in range(len(src)):
        a, b = src[i], out[i]
        if i not in done or not done[i].get("words"):
            if a.read_contents() != b.read_contents():
                bad.append(f"page {i + 1} changed though it wasn't read")
            if kinds[i] == "scan" and is_marked(out, b):
                bad.append(f"page {i + 1} is marked as read but wasn't")
            continue
        if not _same_look(a, b):
            bad.append(f"page {i + 1} looks different")
        if not is_marked(out, b):
            bad.append(f"page {i + 1} isn't marked as read by OCR")
        got = len(b.get_text("words")) - len(a.get_text("words"))
        if got < max(1, done[i]["words"] // 2):
            bad.append(f"page {i + 1} has {got} new words, not "
                       f"{done[i]['words']}")
        if (b"/" + MARK.encode() + b" BMC") not in b.read_contents():
            bad.append(f"page {i + 1}'s OCR words aren't marked")
    return bad


def ocr_finish(out):
    doc = _doc()
    done = dict(_job.get("done") or {})
    kinds = list(_job["kinds"])
    if not any(d.get("words") for d in done.values()):
        _close()
        return {"saved": False, "done": {str(k): v for k, v in done.items()},
                "bad": []}
    doc.save(out, garbage=1, deflate=True)
    src = fitz.open(_job["path"])
    got = fitz.open(out)
    try:
        bad = check(src, got, done, kinds)
    finally:
        src.close()
        got.close()
        _close()
    if bad:
        try:
            os.remove(out)
        except OSError:
            pass
        raise ValueError("The searchable copy didn't pass its check, so it "
                         "wasn't kept: " + "; ".join(bad[:6]))
    return {"saved": True, "out": out,
            "done": {str(k): v for k, v in done.items()}, "bad": []}


def ocr_cancel():
    _close()
    return {}


CALLS = {"ocr_begin": ocr_begin, "ocr_tiles": ocr_tiles, "ocr_add": ocr_add,
         "ocr_finish": ocr_finish, "ocr_cancel": ocr_cancel}
