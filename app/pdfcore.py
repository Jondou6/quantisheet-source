"""Everyday PDF document tools (no Qt here, so easy to test):
OCR to a searchable PDF, export to Word / Excel / text / images, combine
files, password protection, headers & footers, search-and-redact patterns,
form field detection, flattening and file-size reduction."""
from . import safeio
import datetime
import io
import os
import re
import zipfile
from xml.sax.saxutils import escape

import fitz

from . import annotate, ocr as ocr_mod, ocr_engine


# ---- OCR ---------------------------------------------------------------------

def tessdata_dir():
    """Tesseract's language folder, or None if Tesseract isn't installed."""
    if os.getenv("TESSDATA_PREFIX"):
        return os.environ["TESSDATA_PREFIX"]
    exe = ocr_engine.program()
    if not exe:
        # Dec 11: the reader built into the program, with its own data
        return ocr_engine.builtin_tessdata() \
            if ocr_engine.builtin_available() else None
    for cand in (os.path.join(os.path.dirname(exe), "tessdata"),
                 os.path.join(os.path.dirname(os.path.dirname(exe)), "share",
                              "tessdata"),
                 "/usr/share/tesseract-ocr/5/tessdata",
                 "/usr/share/tesseract-ocr/4.00/tessdata",
                 "/opt/homebrew/share/tessdata", "/usr/local/share/tessdata"):
        if os.path.isdir(cand):
            return cand
    try:
        return fitz.get_tessdata()
    except Exception:
        return None


def page_has_text(page, min_chars=10):
    """True if the page has a real text layer. A page that uses no fonts
    can't have one, and finding that out only reads its resource list; the
    text itself is read only for pages that do use fonts and are light.
    Reading every word of a big vector sheet took ~25 ms a page - 8 s
    on a 309-sheet plant set, with the window frozen (Jon, Oct 19)."""
    try:
        if not page.get_fonts(full=False):
            return False
    except Exception:                                  # noqa: BLE001
        pass
    # fonts in use: a drawing or a typed page. Only a page with a tiny
    # content stream (a scan with a stamp, say) is worth reading.
    size = 0
    try:
        doc = page.parent
        for x in page.get_contents():      # stored bytes, not decompressed
            size += len(doc.xref_stream_raw(x) or b"")
    except Exception:                                  # noqa: BLE001
        size = 0
    if size > 20_000:
        return True
    return len(page.get_text().strip()) >= min_chars


# a drawing whose words are drawn as outlines (no text behind them) still
# has its title block typed: little text over a lot of linework (Nov 19,
# a 31-sheet civil set: ~330 words, 5,000-28,000 drawn items a sheet)
SPARSE_WORDS = 450
SPARSE_DRAWINGS = 3000


def sparse_text(page):
    """True for a vector sheet with little real text over a lot of
    linework - its callouts and scales are likely drawn as outlines, so
    OCR can add what the text layer is missing."""
    try:
        if len(page.get_text("words")) >= SPARSE_WORDS:
            return False
        n = len(page.get_cdrawings()) if hasattr(page, "get_cdrawings") \
            else len(page.get_drawings())
        return n >= SPARSE_DRAWINGS
    except Exception:                                  # noqa: BLE001
        return False


def pages_needing_ocr(doc, sparse=False):
    """Pages with no real text layer (scans); with `sparse`, also vector
    sheets whose words are drawn as outlines (sparse_text)."""
    out = []
    for i, p in enumerate(doc):
        if not page_has_text(p) or (sparse and sparse_text(p)):
            out.append(i)
    return out


def _new_words(page, words):
    """The OCR words the text layer doesn't already have (a word whose
    middle falls in a typed word's box is dropped). The typed words are
    put in a grid first (Nov 25: checking every OCR word against every
    typed word was 45 % of the OCR time on a civil set)."""
    try:
        have = [(w[0] - 1, w[1] - 1, w[2] + 1, w[3] + 1)
                for w in page.get_text("words")]
    except Exception:                                  # noqa: BLE001
        have = []
    if not have:
        return list(words)
    cell = _GRID
    grid = {}
    for b in have:
        for gx in range(int(b[0] // cell), int(b[2] // cell) + 1):
            for gy in range(int(b[1] // cell), int(b[3] // cell) + 1):
                grid.setdefault((gx, gy), []).append(b)
    out = []
    for r, text in words:
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        near = grid.get((int(cx // cell), int(cy // cell)), ())
        if not any(b[0] <= cx < b[2] and b[1] <= cy < b[3] for b in near):
            out.append((r, text))
    return out


_GRID = 36.0               # points: half an inch


OCR_MIN_CONF = 60          # Tesseract word confidence (0-100) to keep
TILE_PX = 2000             # tiles this many pixels square, so a 36x24 sheet
TILE_OVERLAP = 60          # never needs one ~1 GB image


def ocr_dpi(page):
    """300 dpi up to 11x17; 200 dpi for bigger sheets (text on a 24x36
    sheet is big enough, and it's half the pixels)."""
    w, h = page.rect.width / 72, page.rect.height / 72
    return 300 if max(w, h) <= 17.5 else 200


def is_photo(page):
    """A photo or rendering (lots of mid-grey), which OCR only turns into
    junk text - not a scanned drawing or document (mostly paper and ink)."""
    try:
        import numpy as np
        pix = page.get_pixmap(dpi=40, colorspace=fitz.csGRAY, alpha=False,
                              annots=False)
        g = np.frombuffer(pix.samples, dtype=np.uint8)
        if g.size == 0:
            return False
        mid = np.count_nonzero((g > 60) & (g < 200)) / g.size
        return mid > 0.45
    except Exception:
        return False


def _tess_tile(exe, png, language, tessdata, psm=11, dpi=None):
    """[(x0, y0, x1, y1, text, conf)] in the tile's pixels. psm 11 finds
    scattered text (a drawing); 6 reads one block (a small close-up).
    `dpi` is the picture's resolution for a .pgm, which has none of its
    own (the same reading as the .png it replaced, Nov 25)."""
    import subprocess
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    if tessdata:
        env["TESSDATA_PREFIX"] = tessdata
    extra = ["--dpi", str(int(dpi))] if dpi else []
    out = subprocess.run([exe, png, "stdout", "-l", language,
                          "--psm", str(psm)] + extra + ["tsv"],
                         capture_output=True, timeout=600, env=env,
                         creationflags=getattr(subprocess,
                                               "CREATE_NO_WINDOW", 0))
    if out.returncode != 0:
        raise RuntimeError("tesseract failed: " +
                           out.stderr.decode("utf-8", "ignore")[:300])
    words = []
    for line in out.stdout.decode("utf-8", "ignore").splitlines()[1:]:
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


def _plausible(text):
    """Drop OCR noise: a word needs mostly letters/digits."""
    t = text.strip()
    if not t:
        return False
    good = sum(ch.isalnum() for ch in t)
    if len(t) == 1:
        return t.isalnum()
    return good / len(t) >= 0.6


def _draw_tiles(page, ex, tmpdir, tag, dpi=None, language="eng"):
    """Draw `page` (as it is shown) in tiles and hand each to tesseract on
    the pool `ex` as soon as it is drawn, so drawing and reading overlap.
    Returns the job for _read_tiles. Nov 25: the tiles come from one
    display list (the page is read once, not once per tile) and are saved
    as .pgm (no compression; the same reading as .png)."""
    eng = ocr_engine.engine()
    if not eng:
        raise ocr_mod.OCRUnavailable(NO_OCR)
    exe = ocr_engine.program() if eng == "tesseract" else None
    tess = tessdata_dir()
    dpi = dpi or ocr_dpi(page)
    zoom = dpi / 72.0
    tile = TILE_PX / zoom                       # tile size in page points
    ov = TILE_OVERLAP / zoom
    R = page.rect
    m = fitz.Matrix(zoom, zoom)
    try:
        dl = page.get_displaylist(annots=False)

        def draw(clip):
            return dl.get_pixmap(matrix=m, clip=clip,
                                 colorspace=fitz.csGRAY, alpha=False)
    except Exception:                                  # noqa: BLE001
        def draw(clip):
            return page.get_pixmap(matrix=m, clip=clip,
                                   colorspace=fitz.csGRAY, alpha=False,
                                   annots=False)
    tiles = []
    y = R.y0
    k = 0
    while y < R.y1 - 1:
        x = R.x0
        while x < R.x1 - 1:
            core = fitz.Rect(x, y, min(x + tile, R.x1), min(y + tile, R.y1))
            clip = fitz.Rect(core.x0 - ov, core.y0 - ov, core.x1 + ov,
                             core.y1 + ov) & R
            pix = draw(clip)
            res = pix.xres
            img = os.path.join(tmpdir, f"{tag}_{k}.pgm")
            pix.save(img)
            del pix
            tiles.append((ex.submit(ocr_engine.read_tile, eng, exe, img,
                                    language, tess, 11, res), clip, core,
                          img))
            k += 1
            x += tile
        y += tile
    return {"tiles": tiles, "zoom": zoom}


def _read_tiles(job, min_conf=None):
    """The words of a _draw_tiles job: [(Rect in page points, text)]."""
    min_conf = OCR_MIN_CONF if min_conf is None else min_conf
    zoom = job["zoom"]
    out = []
    try:
        for fut, clip, core, _img in job["tiles"]:
            for x0, y0, x1, y1, text, conf in fut.result():
                if conf < min_conf or not _plausible(text):
                    continue
                r = fitz.Rect(clip.x0 + x0 / zoom, clip.y0 + y0 / zoom,
                              clip.x0 + x1 / zoom, clip.y0 + y1 / zoom)
                c = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
                if core.contains(c):            # overlap: keep once
                    out.append((r, text))
    finally:
        for fut, _c, _k, img in job["tiles"]:
            fut.cancel()
        for fut, _c, _k, img in job["tiles"]:
            if not fut.cancelled():
                try:
                    fut.exception()               # wait before removing
                except Exception:                 # noqa: BLE001
                    pass
            try:
                os.remove(img)
            except OSError:
                pass
    return out


def ocr_workers():
    """Tesseract processes at once: every core but one, at most 8 (Nov 25:
    it was 4 on an 8-core PC; each process uses one core)."""
    return ocr_engine.workers()


NO_OCR = ("OCR isn't available: this copy of QuantiSheet is missing its "
          "built-in OCR data (app/data/tessdata), and Tesseract is not "
          "installed. Reinstall QuantiSheet to put it back.")


def ocr_page_words(page, dpi=None, language="eng", workers=None,
                   min_conf=OCR_MIN_CONF):
    """Words on a page as it is shown, OCR'd in tiles on several cores:
    [(Rect in page points, text)] with confidence >= min_conf."""
    import shutil
    import tempfile
    if not ocr_engine.engine():
        raise ocr_mod.OCRUnavailable(NO_OCR)
    # the tiles are drawn inside the try, so a failure part-way through
    # never leaves pictures and the folder behind in TEMP (outside review
    # via Chief, Nov 7 - M9)
    tmpdir = tempfile.mkdtemp(prefix="pdfs_ocr_")
    try:
        with ocr_engine.pool(workers or ocr_workers()) as ex:
            return _read_tiles(_draw_tiles(page, ex, tmpdir, "p", dpi,
                                           language), min_conf)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def ocr_pages_words(doc, pages, dpi=None, language="eng",
                    min_conf=OCR_MIN_CONF):
    """{page number: ocr_page_words(...)} for several sheets, on one pool,
    the next sheet drawn while the last is read (Nov 25: Auto Scale read
    a civil set's sheets one at a time, cores idle at each sheet's end)."""
    import shutil
    import tempfile
    if not ocr_engine.engine():
        raise ocr_mod.OCRUnavailable(NO_OCR)
    out, pending = {}, []
    tmpdir = tempfile.mkdtemp(prefix="pdfs_ocr_")
    try:
        with ocr_engine.pool(ocr_workers()) as ex:
            try:
                for i in pages:
                    pending.append((i, _draw_tiles(doc[i], ex, tmpdir,
                                                   f"{i}", dpi, language)))
                    while len(pending) > 1:
                        j, job = pending.pop(0)
                        out[j] = _read_tiles(job, min_conf)
                while pending:
                    j, job = pending.pop(0)
                    out[j] = _read_tiles(job, min_conf)
            finally:
                for _j, job in pending:
                    for t in job["tiles"]:
                        t[0].cancel()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return out


def make_searchable(doc, pages=None, dpi=None, language="eng", progress=None,
                    skipped=None, vertical=None, min_conf=None):
    """Give scanned pages an invisible text layer so they can be searched,
    selected and copied. Returns the number of pages processed.

    The page itself is left as it is - its markups, measurements, form
    fields and links stay exactly where they were - and the recognised
    words are written over it as invisible text. Sheets are read in tiles
    on several cores (a 36x24 sheet needs ~100 MB, not ~1 GB); words below
    confidence 60 and non-words are dropped; photo pages are skipped (OCR
    turns them into junk) and listed in `skipped` if given. `min_conf`:
    another confidence floor (Batch Compliance keeps every plausible word,
    so a faint number isn't dropped before it can be redacted)."""
    if not ocr_engine.engine():
        raise ocr_mod.OCRUnavailable(NO_OCR)
    pages = pages_needing_ocr(doc) if pages is None else list(pages)
    import shutil
    import tempfile
    done = 0
    pending = []
    tmpdir = tempfile.mkdtemp(prefix="pdfs_ocr_")

    def finish(i, side, flat, turned):
        nonlocal done
        page = doc[i]
        add_words(page, _new_words(page, _read_tiles(flat, min_conf)))
        if side:
            rot = page.rotation
            try:
                page.set_rotation((rot + 90) % 360)
                more = [(r, t) for r, t in _read_tiles(turned, min_conf)
                        if _WORDISH.search(t)]
                add_words(page, _new_words(page, more))
            finally:
                page.set_rotation(rot)
        done += 1
    # Nov 25: one pool for the whole set, and the next sheet (or the
    # quarter-turn reading) is drawn while tesseract still reads the last
    # one, so no core waits at the end of each sheet
    try:
        with ocr_engine.pool(ocr_workers()) as ex:
            try:
                for n, i in enumerate(pages):
                    if progress and progress(n, len(pages)) is False:
                        break
                    page = doc[i]
                    if is_photo(page):
                        if skipped is not None:
                            skipped.append(i)
                        continue
                    # Nov 19: the sheet is read as it is shown, rotation
                    # and all (it was turned back to 0 first, so a sheet
                    # rotated 270 was read sideways - fragments and junk);
                    # the words go back where they are shown, and on a
                    # sheet that has some text only what's new
                    side = sparse_text(page) if vertical is None else vertical
                    flat = _draw_tiles(page, ex, tmpdir, f"{i}a", dpi,
                                       language)
                    turned = None
                    if side:
                        # a civil sheet's profile callouts run up the page
                        # (STA 15+41 NEW MANHOLE): read the sheet a quarter
                        # turn round too, and write those words the same
                        # way, so they read along their own line (Nov 19)
                        rot = page.rotation
                        try:
                            page.set_rotation((rot + 90) % 360)
                            turned = _draw_tiles(page, ex, tmpdir, f"{i}b",
                                                 dpi, language)
                        finally:
                            page.set_rotation(rot)
                    pending.append((i, side, flat, turned))
                    while len(pending) > 1:
                        finish(*pending.pop(0))
                while pending:
                    finish(*pending.pop(0))
            finally:
                for _i, _s, flat, turned in pending:  # after a failure
                    for job in (flat, turned):
                        for t in (job or {}).get("tiles", []):
                            t[0].cancel()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return done


_WORDISH = re.compile(r"[A-Za-z0-9][A-Za-z0-9+.,'\"-]")


def _line_groups(words, gap=1.6):
    """[(Rect, text)] words -> printed lines [(Rect, [(Rect, text)])],
    each line's words left to right (see ocr_lines)."""
    ws = sorted(((fitz.Rect(r), t) for r, t in words
                 if t.strip() and fitz.Rect(r).height > 0),
                key=lambda w: (w[0].x0, w[0].y1))
    lines = []                  # [rect, [(rect, text)], height]
    for r, t in ws:
        h = r.height
        best = None
        for ln in lines:
            lr, _ws, lh = ln
            if abs(lr.y1 - r.y1) > 0.35 * max(h, lh) or \
                    not 0.6 <= h / lh <= 1.6:
                continue
            g = r.x0 - lr.x1
            if -0.3 * h <= g <= gap * max(h, lh):
                if best is None or g < best[0]:
                    best = (g, ln)
        if best is None:
            lines.append([fitz.Rect(r), [(r, t)], h])
        else:
            ln = best[1]
            ln[0] |= r
            ln[1].append((r, t))
    return [(lr, lw) for lr, lw, _h in lines]


def ocr_lines(words, gap=1.6):
    """[(Rect, text)] words -> the same as printed lines: words of about
    the same height on one baseline, closer than `gap` x their height,
    joined left to right with spaces (Nov 19: a civil label "1,541 LF 6"
    RJ PVC FORCE MAIN" must read as one line, not six)."""
    return [(lr, " ".join(t for _r, t in lw))
            for lr, lw in _line_groups(words, gap)]


def _reading_order(lines):
    """Printed lines top to bottom, left to right along a row, so the text
    reads in order when copied or extracted."""
    rows = []
    for item in sorted(lines, key=lambda x: x[0].y1):
        r = item[0]
        if rows and abs(r.y1 - rows[-1][0]) <= 0.5 * max(r.height, 1):
            rows[-1][1].append(item)
        else:
            rows.append([r.y1, [item]])
    return [x for _y, row in rows for x in sorted(row, key=lambda x: x[0].x0)]


def text_layer_shape(page, words):
    """A Shape with [(Rect as shown, text)] written as invisible text
    (render mode 3), or (None, 0). Returns (shape, lines written).

    Dec 11 (a "font-matched" OCR layer): every word is placed on
    its own box - one font size for the printed line, from the line's
    height, and each word stretched or narrowed to its own width - so a
    selection, a highlight or a Find hit covers the word on the scan
    exactly, from the first word of a line to the last. (Before, a whole
    line was one run of Helvetica scaled to the line's width, so the
    words drifted off their pictures along a long line.) The words go in
    the page's own coordinates, turned with the page, so a rotated sheet
    gets them where they are shown, reading along their line."""
    rot = page.rotation
    der = page.derotation_matrix
    font = fitz.Font("helv")
    shape = page.new_shape()
    n = 0
    for _lr, lw in _reading_order(_line_groups(words)):
        hs = sorted(r.height for r, _t in lw)
        h = hs[len(hs) // 2]                  # the line's usual height
        size = max(1.0, h * 0.95)
        wrote = False
        for r, text in lw:
            text = "".join(ch if ord(ch) < 256 else "?" for ch in text)
            if not text.strip() or r.height <= 0 or r.width <= 0:
                continue
            natural = font.text_length(text, fontsize=size)
            sx = max(0.25, min(4.0, r.width / natural)) if natural else 1.0
            base = fitz.Point(r.x0, r.y1 - h * 0.2)
            pt = base * der
            try:
                shape.insert_text(pt, text, fontsize=size, fontname="helv",
                                  render_mode=3, rotate=rot,
                                  morph=(pt, _stretch(sx, rot)))
                wrote = True
            except Exception:                              # noqa: BLE001
                continue
        n += wrote
    return (shape, n) if n else (None, 0)


def _stretch(sx, rot):
    """A matrix that stretches text by sx along its own line on a page
    turned by `rot` (in unturned coordinates the line runs across for 0
    and 180, up and down for 90 and 270)."""
    if rot % 180 == 0:
        return fitz.Matrix(sx, 0, 0, 1, 0, 0)
    return fitz.Matrix(1, 0, 0, sx, 0, 0)


def add_words(page, words):
    """Write [(Rect, text)] onto `page` as invisible text, each word on
    its own box (text_layer_shape). Returns how many lines were written."""
    shape, n = text_layer_shape(page, words)
    if shape is not None:
        shape.commit(overlay=True)
    return n


def add_text_layer(page, ocr_page):
    """Write the words of `ocr_page` (an OCR'd image of `page`, unrotated)
    onto `page` as invisible text, each sized to cover its word."""
    words = ocr_page.get_text("words")
    if not words:
        return 0
    sx = page.rect.width / ocr_page.rect.width
    sy = page.rect.height / ocr_page.rect.height
    font = fitz.Font("helv")
    tw = fitz.TextWriter(page.rect)
    n = 0
    for x0, y0, x1, y1, text, *_ in words:
        r = fitz.Rect(x0 * sx, y0 * sy, x1 * sx, y1 * sy)
        text = "".join(ch if ord(ch) < 256 else "?" for ch in text)
        if not text.strip() or r.height <= 0:
            continue
        size = r.height * 0.85
        width = font.text_length(text, fontsize=size)
        if width > 0:
            # match the word's width so selections and highlights line up
            size = max(r.height * 0.5, min(r.height * 1.2,
                                           size * r.width / width))
        try:
            tw.append((r.x0, r.y1 - r.height * 0.2), text, font=font,
                      fontsize=size)
            n += 1
        except Exception:
            continue
    if n:
        tw.write_text(page, render_mode=3)
    return n


# ---- export ------------------------------------------------------------------

def export_text(doc, path):
    with open(path, "w", encoding="utf-8") as f:
        for i, page in enumerate(doc):
            f.write(f"--- Page {i + 1} ---\n")
            f.write(page.get_text())
            f.write("\n")
    return path


def export_images(doc, folder, fmt="png", dpi=150, pages=None):
    os.makedirs(folder, exist_ok=True)
    base = os.path.splitext(os.path.basename(doc.name or "document"))[0]
    out = []
    for i in (range(doc.page_count) if pages is None else pages):
        pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
        p = os.path.join(folder, f"{base}_page{i + 1:03d}.{fmt}")
        if fmt in ("jpg", "jpeg"):
            pix.save(p, jpg_quality=90)
        else:
            pix.save(p)
        out.append(p)
    return out


def _docx_run(text, size=None, bold=False):
    props = ""
    if bold or size:
        props = "<w:rPr>" + ("<w:b/>" if bold else "") + \
            (f'<w:sz w:val="{int(size * 2)}"/>' if size else "") + "</w:rPr>"
    return (f'<w:r>{props}<w:t xml:space="preserve">{escape(text)}</w:t>'
            "</w:r>")


TABLE_MAX_AREA = 17 * 11 * 72 * 72 * 1.05     # up to tabloid (11 x 17 in)


def export_word(doc, path):
    """Word (.docx) that keeps the page's layout: columns as real Word
    columns, pictures, fonts, page size (docx_export). Tables found on
    the page become Word tables, except on full-size drawing sheets,
    where table detection crawls on CAD linework (minutes per set)."""
    from . import docx_export

    def tables(page):
        if page.rect.width * page.rect.height > TABLE_MAX_AREA:
            return []
        # a one-row "table" is mostly a shaded bar (a striped list):
        # its text reads better as text
        return [(bbox, _docx_table(rows)) for bbox, rows in
                _table_boxes(page) if len(rows) >= 2 and
                max(len(r) for r in rows) >= 2]
    return docx_export.export(doc, path, tables=tables)


def _docx_table(rows):
    out = ['<w:tbl><w:tblPr><w:tblBorders>' +
           "".join(f'<w:{s} w:val="single" w:sz="4"/>' for s in
                   ("top", "left", "bottom", "right", "insideH", "insideV")) +
           "</w:tblBorders></w:tblPr>"]
    for row in rows:
        out.append("<w:tr>")
        for cell in row:
            out.append("<w:tc><w:p>" + _docx_run(str(cell or "")) +
                       "</w:p></w:tc>")
        out.append("</w:tr>")
    out.append("</w:tbl><w:p/>")
    return "".join(out)


def _has_rules(page, need=3):
    """Cheap check for a ruled grid. find_tables() finds tables from
    vector lines, so a page without lines both across and down has none to
    find. Text underlines and a single border are not enough. Skipping
    those pages makes exporting long text documents (spec books) many
    times faster."""
    def xy(p):
        return (p[0], p[1]) if isinstance(p, (tuple, list)) else (p.x, p.y)
    try:
        h = v = 0
        for d in page.get_cdrawings():
            for it in d.get("items", ()):
                op = it[0]
                if op == "l":
                    (x0, y0), (x1, y1) = xy(it[1]), xy(it[2])
                    if abs(y1 - y0) < 1 and abs(x1 - x0) > 5:
                        h += 1
                    elif abs(x1 - x0) < 1 and abs(y1 - y0) > 5:
                        v += 1
                elif op in ("re", "qu"):
                    h += 2
                    v += 2
                if h > need and v > need:
                    return True
        return False
    except Exception:
        return True


def _tables(page):
    return [rows for _bbox, rows in _table_boxes(page)]


def _table_boxes(page):
    """The ruled tables on the page as [(bbox, rows)]."""
    if not _has_rules(page):
        return []
    try:
        found = page.find_tables()
    except Exception:
        return []
    out = []
    for t in found.tables:
        rows = [[("" if c is None else str(c).replace("\n", " ")) for c in r]
                for r in t.extract()]
        if rows and any(any(c for c in r) for r in rows):
            out.append((tuple(t.bbox), rows))
    return out


def _col(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# characters XML can't hold: one of them in a cell and Excel says the
# workbook is damaged (a PDF's text can carry them)
_XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
# 1,234.50  $1,234.50  .00  -12  (1,234.50): a number as a report prints it
_NUM = re.compile(r"-?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)?(?:\.[0-9]+)?")
_PAREN = re.compile(r"\(\$?[0-9,]*\.[0-9]{2}\)")


def _number(v):
    """(number as Excel wants it, style) for a cell that is a number,
    else None. Style 1 is money (two decimals, thousands commas)."""
    t = v
    neg = False
    if _PAREN.fullmatch(t):            # (1,234.50): an accounting minus
        t, neg = t[1:-1], True
    elif t.endswith("-") and "." in t:     # 1,234.50-
        t, neg = t[:-1], True
    if t.startswith("-$"):
        t = "-" + t[2:]
    elif t.startswith("$"):
        t = t[1:]
    if not t or not t.isascii() or not _NUM.fullmatch(t) or \
            not any(ch.isdigit() for ch in t):
        return None
    num = t.replace(",", "")
    # 00101, 081113: codes, not numbers - the leading zeros stay
    # (outside review via Chief, Nov 7 - M8)
    if re.match(r"^-?0\d", num):
        return None
    if len(num.replace("-", "").replace(".", "")) > 15:
        return None                    # Excel keeps 15 digits: stay text
    money = bool(re.search(r"\.\d\d$", num))
    if num.startswith("."):
        num = "0" + num
    elif num.startswith("-."):
        num = "-0" + num[1:]
    if neg:
        num = num[1:] if num.startswith("-") else "-" + num
    return num, (1 if money else 0)


_DATE = re.compile(r"(\d{1,2})([-/])(\d{1,2})\2(\d{4})")


def _date(v):
    """(Excel day number, style) for 12-11-2026 or 12/11/2026 (month
    first, a four-digit year), else None."""
    m = _DATE.fullmatch(v)
    if not m:
        return None
    try:
        day = datetime.date(int(m.group(4)), int(m.group(1)),
                            int(m.group(3)))
    except ValueError:
        return None
    n = (day - datetime.date(1899, 12, 30)).days
    if n < 61:                     # before March 1900 Excel counts wrong
        return None
    return str(n), (2 if m.group(2) == "-" else 3)


def _xlsx_sheet(rows, dates=False):
    body = []
    wide = {}
    for r, row in enumerate(rows, 1):
        body.append(f'<row r="{r}">')
        for c, value in enumerate(row):
            ref = f"{_col(c)}{r}"
            v = _XML_BAD.sub("", str("" if value is None else value)).strip()
            if len(v) > 32767:     # Excel's cell limit (L5)
                v = v[:32700] + " … (cut: Excel holds 32,767 characters)"
            num = _number(v) or (dates and _date(v)) or None
            if num:
                st = f' s="{num[1]}"' if num[1] else ""
                body.append(f'<c r="{ref}"{st}><v>{num[0]}</v></c>')
            elif v:
                body.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space='
                            f'"preserve">{escape(v)}</t></is></c>')
            if v and r <= 2000:
                wide[c] = max(wide.get(c, 0), len(v))
        body.append("</row>")
    xml = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<worksheet xmlns="http://schemas.openxmlformats.org/'
           'spreadsheetml/2006/main">']
    if wide:                       # columns wide enough to read
        xml.append("<cols>")
        for c in sorted(wide)[:16384]:
            w = min(60, max(9, wide[c] + 2))
            xml.append(f'<col min="{c + 1}" max="{c + 1}" width="{w}" '
                       'customWidth="1"/>')
        xml.append("</cols>")
    xml.append("<sheetData>")
    xml.extend(body)
    xml.append("</sheetData></worksheet>")
    return "".join(xml)


_STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<styleSheet xmlns="http://schemas.openxmlformats.org/'
           'spreadsheetml/2006/main"><numFmts count="2"><numFmt '
           'numFmtId="164" formatCode="mm\\-dd\\-yyyy"/><numFmt numFmtId="165" '
           'formatCode="mm/dd/yyyy"/></numFmts><fonts count="1"><font><sz val="11"/>'
           '<name val="Calibri"/></font></fonts><fills count="2"><fill>'
           '<patternFill patternType="none"/></fill><fill><patternFill '
           'patternType="gray125"/></fill></fills><borders count="1">'
           '<border><left/><right/><top/><bottom/><diagonal/></border>'
           '</borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" '
           'fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="4">'
           '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
           '<xf numFmtId="4" fontId="0" fillId="0" borderId="0" xfId="0" '
           'applyNumberFormat="1"/>'
           '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" '
           'applyNumberFormat="1"/>'
           '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" '
           'applyNumberFormat="1"/></cellXfs><cellStyles count="1">'
           '<cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
           '</styleSheet>')


def write_xlsx(path, sheets, dates=False):
    """sheets: [(name, rows)] -> a basic .xlsx Excel can open. With
    `dates`, 12-11-2026 and 12/11/2026 become real Excel dates."""
    sheets = sheets or [("Sheet1", [["(no data)"]])]
    names = []
    for name, _ in sheets:
        n = re.sub(r"[\[\]:*?/\\]", "", name)[:31] or "Sheet"
        while n in names:
            n = n[:28] + f"_{len(names)}"
        names.append(n)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http:'
                   '//schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.'
                   'openxmlformats-package.relationships+xml"/><Default '
                   'Extension="xml" ContentType="application/xml"/><Override '
                   'PartName="/xl/workbook.xml" ContentType="application/vnd.'
                   'openxmlformats-officedocument.spreadsheetml.sheet.main+xml'
                   '"/><Override PartName="/xl/styles.xml" ContentType="'
                   'application/vnd.openxmlformats-officedocument.'
                   'spreadsheetml.styles+xml"/>' + "".join(
                       f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
                       'ContentType="application/vnd.openxmlformats-'
                       'officedocument.spreadsheetml.worksheet+xml"/>'
                       for i in range(len(sheets))) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships '
                   'xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Type="http://'
                   'schemas.openxmlformats.org/officeDocument/2006/'
                   'relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="'
                   'http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/'
                   '2006/relationships"><sheets>' + "".join(
                       f'<sheet name="{escape(n)}" sheetId="{i + 1}" '
                       f'r:id="rId{i + 1}"/>' for i, n in enumerate(names)) +
                   "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships '
                   'xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships">' + "".join(
                       f'<Relationship Id="rId{i + 1}" Type="http://schemas.'
                       'openxmlformats.org/officeDocument/2006/relationships/'
                       f'worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                       for i in range(len(sheets))) +
                   f'<Relationship Id="rId{len(sheets) + 1}" Type="http://'
                   'schemas.openxmlformats.org/officeDocument/2006/'
                   'relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        z.writestr("xl/styles.xml", _STYLES)
        for i, (_, rows) in enumerate(sheets):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", _xlsx_sheet(rows, dates))
    return path


# ---- a page's text in its rows and columns (Dec 11) -------------------------
# A report printed to PDF (a check register, a job cost report, a price
# list) has no ruled lines, so find_tables() finds nothing and every word
# used to land on its own row in one column (a customer's check register,
# Dec 11). Here the words are put back in rows by where they sit down the
# page, and in columns by the white gaps that run down the page.

_BINS = 2                  # histogram bins per point across the page


def _page_rows(page):
    """[[(x0, x1, text), ...], ...]: the page's rows top to bottom, each a
    list of runs left to right. Words closer than a wide gap are one run
    (a cell's words), a wide gap starts the next run."""
    try:
        words = page.get_text("words")
    except Exception:                                  # noqa: BLE001
        return []
    words = [w for w in words if str(w[4]).strip()]
    if not words:
        return []
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines = []                 # [center, height, [words]]
    for w in words:
        yc, h = (w[1] + w[3]) / 2, max(1.0, w[3] - w[1])
        for ln in reversed(lines[-6:]):
            if abs(yc - ln[0]) <= 0.45 * min(h, ln[1]):
                ln[2].append(w)
                break
        else:
            lines.append([yc, h, [w]])
    rows = []
    for _, _, ws in lines:
        ws.sort(key=lambda w: w[0])
        runs = []
        for w in ws:
            h = max(1.0, w[3] - w[1])
            if runs and w[0] - runs[-1][1] <= 0.6 * h:
                runs[-1][1] = max(runs[-1][1], w[2])
                runs[-1][2] += " " + w[4]
            else:
                runs.append([w[0], w[2], w[4]])
        rows.append([tuple(r) for r in runs])
    return rows


def _gaps(hist):
    """The white gaps between covered stretches of `hist`, as (start, end)
    bins; the margins left and right are not gaps."""
    out, start, seen = [], None, False
    for i, n in enumerate(hist):
        if n:
            if start is not None and seen and i - start >= _BINS:
                out.append((start, i))
            start, seen = None, True
        elif start is None:
            start = i
    return out


def _page_hist(rows, width):
    """How many table rows cover each bin across the page. A table row is
    one with two or more runs; a run that reaches across a gap nearly
    every other row keeps clear (a title, a long note) is left out."""
    n = int(width * _BINS) + 2
    table = [r for r in rows if len(r) > 1]
    hist = [0] * n

    def span(run):
        a = max(0, min(n - 1, int(run[0] * _BINS)))
        b = max(a + 1, min(n, int(run[1] * _BINS + 0.999)))
        return a, b
    for r in table:
        for run in r:
            a, b = span(run)
            for i in range(a, b):
                hist[i] += 1
    few = max(1, len(table) // 10) if len(table) >= 4 else 0
    if few:
        low = _gaps([0 if v <= few else v for v in hist])
        for r in table:
            for run in r:
                a, b = span(run)
                if any(a < g0 and b > g1 for g0, g1 in low):
                    for i in range(a, b):
                        hist[i] -= 1
    return hist


def _lay_out(rows, seps):
    """The rows as lists of cells: a run goes in the column it sits in (by
    its middle; one that reaches over a gap, by its left edge)."""
    out = []
    for r in rows:
        cells = {}
        for x0, x1, text in r:
            mid = (x0 + x1) / 2
            crosses = any(x0 < s < x1 for s in seps)
            at = x0 + 0.5 if crosses else mid
            c = sum(1 for s in seps if s <= at)
            cells[c] = (cells[c] + " " + text) if c in cells else text
        out.append([cells.get(c, "") for c in range(max(cells) + 1)]
                   if cells else [])
    return out


def text_grid(doc, pages=None):
    """[(page index, [cells])]: the text of the pages laid out in rows and
    columns. Pages that follow each other with the same columns share
    them, so a report's pages line up in one sheet."""
    out = []
    group = []                 # [(page index, rows)] sharing columns
    hist, ngaps, width = None, 0, None

    def flush():
        if not group:
            return
        seps = [(a + b) / 2 / _BINS for a, b in _gaps(hist)]
        for pno, rows in group:
            for cells in _lay_out(rows, seps):
                if cells:
                    out.append((pno, cells))
        group.clear()

    for pno in (range(doc.page_count) if pages is None else pages):
        page = doc[pno]
        rows = _page_rows(page)
        if not rows:
            continue
        w = page.rect.width
        h = _page_hist(rows, w)
        own = len(_gaps(h))
        if group and width == w:
            both = [a + b for a, b in zip(hist, h)]
            n = len(_gaps(both))
            if n >= max(ngaps, own):
                hist, ngaps = both, n
                group.append((pno, rows))
                continue
        flush()
        hist, ngaps, width = h, own, w
        group.append((pno, rows))
    flush()
    return out


def scan_note(scanned, total=0):
    """What to tell the person when pages had no text to export."""
    n = len(scanned)
    if total and n >= total:
        what = "This PDF is a scan (pictures of the pages)" if total > 1 \
            else "This page is a scan (a picture of the page)"
        what += ", so there was no text to put in Excel."
    else:
        pages = ", ".join(str(p) for p in scanned[:12]) + \
            (" and more" if n > 12 else "")
        what = (f"Page {pages} is a scan" if n == 1 else
                f"{n} pages are scans ({pages})") + \
            " with no text, so nothing from " + \
            ("it" if n == 1 else "them") + " is in the workbook."
    return what + ("\n\nUse Document > Make Searchable (OCR) to read the "
                   "scan, then export to Excel again.")


class _Count(int):
    """The number of sheets written, with `scanned`: the pages (from 1)
    that are scans with no text to export."""
    scanned = ()


def export_excel(doc, path):
    """Excel (.xlsx): every ruled table found in the PDF on its own sheet,
    and the text of every other page on a Text sheet, in the rows and
    columns it has on the page. The count returned carries `.scanned`,
    the pages that are pictures with no text (OCR them first)."""
    sheets = []
    rest, scanned = [], []
    for pno, page in enumerate(doc):
        found = _tables(page)
        for n, rows in enumerate(found, 1):
            sheets.append((f"Page {pno + 1} Table {n}", rows))
        if not found:
            if page.get_text().strip():
                rest.append(pno)
            elif page.get_images():
                scanned.append(pno + 1)
    grid = text_grid(doc, rest)
    if grid or not sheets:
        if any(len(cells) > 1 for _, cells in grid):
            # in columns: the sheet is the page, as it reads on paper
            rows = [cells for _, cells in grid]
        else:
            rows = [["Page", "Text"]] + [[pno + 1] + cells
                                         for pno, cells in grid]
        if not grid and scanned:
            rows.append(["", scan_note(scanned, len(doc)).replace(
                "\n\n", " ")])
        sheets.append(("Text", rows))
    write_xlsx(path, sheets, dates=True)
    n = _Count(len(sheets))
    n.scanned = tuple(scanned)
    return n


# ---- combine ------------------------------------------------------------------

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff")


def combine(paths, bookmarks=True):
    """A new document made of the given PDFs and images, in order, with a
    bookmark for each file. On any failure the half-made document is
    closed too (outside review, Nov 7)."""
    out = fitz.open()
    try:
        return _combine_into(out, paths, bookmarks)
    except BaseException:
        out.close()
        raise


def _combine_into(out, paths, bookmarks):
    toc = []
    for path in paths:
        start = out.page_count
        if path.lower().endswith(IMAGE_EXT):
            img = fitz.open(path)
            rect = img[0].rect
            img.close()
            page = out.new_page(width=rect.width, height=rect.height)
            page.insert_image(page.rect, filename=path)
        else:
            src = fitz.open(path)
            try:                   # closed even when a step fails (H6)
                if src.needs_pass:
                    raise ValueError(f"{os.path.basename(path)} is "
                                     "password-protected.")
                out.insert_pdf(src)
                from . import jobdata         # scales, prices, assemblies
                jobdata.copy_job(src, out, {k: start + k
                                            for k in range(src.page_count)})
            finally:
                src.close()
        if bookmarks and out.page_count > start:
            toc.append([1, os.path.splitext(os.path.basename(path))[0],
                        start + 1])
    if bookmarks and toc:
        out.set_toc(toc)
    return out


# ---- security -----------------------------------------------------------------

def save_protected(doc, path, open_password="", owner_password="",
                   allow_print=True, allow_copy=True, allow_edit=True):
    """Save an AES-256 encrypted copy. `open_password` is needed to open
    it; `owner_password` controls the permissions."""
    if not open_password and not owner_password:
        raise ValueError("Enter at least one password.")
    def P(name, bit):
        return getattr(fitz, "PDF_PERM_" + name, 1 << bit)

    perm = P("ACCESSIBILITY", 9)
    if allow_print:
        perm |= P("PRINT", 2) | P("PRINT_HQ", 11)
    if allow_copy:
        perm |= P("COPY", 4)
    if allow_edit:
        perm |= P("MODIFY", 3) | P("ANNOTATE", 5) | P("FORM", 8) | \
            P("ASSEMBLE", 10)
    safeio.atomic_save(doc, path, garbage=1, deflate=True,
             encryption=fitz.PDF_ENCRYPT_AES_256,
             user_pw=open_password or None,
             owner_pw=owner_password or open_password, permissions=perm)
    return path


def save_unprotected(doc, path):
    safeio.atomic_save(doc, path, garbage=1, deflate=True, encryption=fitz.PDF_ENCRYPT_NONE)
    return path


# ---- headers, footers, page numbers ---------------------------------------------

POSITIONS = ("top_left", "top_center", "top_right",
             "bottom_left", "bottom_center", "bottom_right")


def _expand(text, n, total, start, filename):
    return (text.replace("{page}", str(n + start))
                .replace("{pages}", str(total + start - 1))
                .replace("{date}", datetime.date.today().isoformat())
                .replace("{file}", filename))


def header_footer(doc, texts, size=9, margin=24, color=(0, 0, 0),
                  pages=None, start=1):
    """Stamp text in page corners/centres.

    texts: {position: template}, positions as in POSITIONS. Templates may use
    {page}, {pages}, {date}, {file}. Text is drawn upright on rotated pages.
    """
    filename = os.path.basename(doc.name or "")
    pages = list(range(doc.page_count)) if pages is None else list(pages)
    total = len(pages)
    for n, i in enumerate(pages):
        page = doc[i]
        r = page.rect                                # as displayed
        for pos, tmpl in texts.items():
            if not tmpl or pos not in POSITIONS:
                continue
            text = _expand(tmpl, n, total, start, filename)
            w = fitz.get_text_length(text, fontsize=size)
            vert, horiz = pos.split("_")
            y = margin + size if vert == "top" else r.height - margin
            x = {"left": margin, "center": (r.width - w) / 2,
                 "right": r.width - margin - w}[horiz]
            pt = fitz.Point(x, y) * page.derotation_matrix
            page.insert_text(pt, text, fontsize=size, color=color,
                             rotate=page.rotation)
    return total


# ---- search & redact -------------------------------------------------------------

PATTERNS = {
    "Phone numbers": r"\(?\b\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b",
    "Email addresses": r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b",
    "SSNs": r"\b\d{3}-\d{2}-\d{4}\b",
    "Credit card numbers": r"\b(?:\d[ -]?){13,16}\b",
    "Dates": r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
}


def luhn_ok(text):
    """The card-number check digit (Luhn): 4111 1111 1111 1111 passes,
    12 34 56 78 90 12 34 doesn't (outside review via Chief, Nov 7 - M10)."""
    digits = [int(c) for c in str(text) if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def find_for_redaction(doc, text=None, pattern=None, whole_word=False,
                       case=False):
    """[(page, op rect)] for every match of plain text or a regex. The
    card-number pattern keeps only numbers that pass the check digit."""
    from . import rules
    hits = []
    if pattern is None and text:
        pattern = re.escape(text)
        if whole_word:
            pattern = rf"\b{pattern}\b"
    if not pattern:
        return hits
    flags = 0 if case else re.IGNORECASE
    rx = re.compile(pattern, flags)
    keep = luhn_ok if pattern == PATTERNS["Credit card numbers"] else None
    for pno, page in enumerate(doc):
        # search_regex's rects are already the page's unrotated (op)
        # coordinates, like the text they come from: turning them again
        # put the boxes beside the words on a rotated page, and the proof
        # (which checks the boxes) still passed (Dec 8)
        for r in rules.search_regex(page, rx, keep):
            hits.append((pno, fitz.Rect(r)))
    return hits


# ---- forms ---------------------------------------------------------------------

def detect_fields(doc, pages=None, max_lines=400):
    """Guess form fields: runs of underscores and drawn blank lines become
    text fields; empty box characters become checkboxes. Returns marks
    (page, "add_field", payload) for apply_marks().

    Text is read once per page (it used to be read again for every line:
    minutes on a drawing), and pages with more than `max_lines` drawn lines
    are drawings, not forms - their walls aren't blanks to fill in."""
    marks, used = [], {w.field_name for p in doc for w in p.widgets()}

    def text_in(words, r):
        return " ".join(w[4] for w in words if fitz.Rect(w[:4]).intersects(r))

    def name_for(words, rect, fallback):
        left = fitz.Rect(max(0, rect.x0 - 220), rect.y0 - 4, rect.x0 - 1,
                         rect.y1 + 2)
        label = re.sub(r"[^\w ]", "", " ".join(
            w[4] for w in words if fitz.Rect(w[:4]).intersects(left)
            and w[2] <= rect.x0 + 1)).strip()
        label = " ".join(label.split()[-4:]) or fallback
        n, base = 1, label
        while label in used:
            n += 1
            label = f"{base} {n}"
        used.add(label)
        return label

    for pno, page in enumerate(doc):
        if pages is not None and pno not in pages:
            continue
        taken = [w.rect for w in page.widgets()]

        def free(r):
            return not any(r.intersects(t) for t in taken)

        words = page.get_text("words")
        found = []
        for x0, y0, x1, y1, word, *_ in words:
            if re.fullmatch(r"_{3,}", word):
                found.append(("text", fitz.Rect(x0, y1 - 14, x1, y1 + 1)))
            elif word in ("☐", "□", "▢", "❑"):
                found.append(("checkbox", fitz.Rect(x0, y0, x1, y1)))
        lines = []
        drawings = page.get_drawings()
        n_items = sum(len(d.get("items", [])) for d in drawings)
        if n_items <= max_lines:
            for d in drawings:
                if (d.get("width") or 1) > 2:
                    continue
                for item in d.get("items", []):
                    if item[0] != "l":
                        continue
                    a, b = item[1], item[2]
                    if abs(a.y - b.y) < 0.5 and abs(b.x - a.x) > 60:
                        lines.append((a, b))
        for a, b in lines:
            x0, x1 = sorted((a.x, b.x))
            r = fitz.Rect(x0, a.y - 14, x1, a.y - 0.5)
            if not text_in(words, r).strip():
                found.append(("text", r))
        for ftype, r in found:
            pr = annotate.to_page(page, r)
            if not free(pr):
                continue
            taken.append(pr)
            name = name_for(words, r, f"Field {len(marks) + 1}")
            marks.append((pno, "add_field",
                          {"rect": list(pr), "ftype": ftype, "name": name}))
    return marks


# ---- misc ------------------------------------------------------------------------

def flatten(doc, annots=True, fields=True):
    """Burn markups and/or form fields into the page so they can't change."""
    doc.bake(annots=annots, widgets=fields)


class NotSmaller(Exception):
    """Reduce File Size made nothing smaller: no file was written."""

    def __init__(self, before, after):
        self.before, self.after = before, after
        if after > before:
            how = (f"it would have grown from {before / 1024:,.0f} KB to "
                   f"{after / 1024:,.0f} KB")
        else:
            how = (f"it would only have gone from {before / 1024:,.0f} KB "
                   f"to {after / 1024:,.0f} KB")
        super().__init__("Already as small as it gets; no file written. "
                         f"({how}.)")


# a reduced copy is kept only when it is at least this much smaller
MIN_GAIN = 0.02


def baseline_size(doc, path=None, edited=False):
    """What a reduced copy has to beat: the file on disk, or (unsaved
    changes, or no file) the size a normal save would write."""
    path = path or getattr(doc, "name", "") or ""
    if path and not edited and os.path.isfile(path):
        return os.path.getsize(path)
    return len(doc.tobytes(garbage=1, deflate=True))


def reduce_size(doc, path, image_dpi=150, original=None, min_gain=MIN_GAIN,
                in_place=False, password=None):
    """Save a smaller copy: downsample big images, compress, clean up.

    The copy is written to a temporary file first and kept only when it
    is smaller than `original` bytes (by `min_gain`); otherwise the
    temporary file is deleted, nothing is written at `path` and NotSmaller
    is raised. `original` None: the size of the file `doc` was opened from
    (no check for a document that has no file). Returns the new size.

    The result always goes to `path`. `in_place` says where the work is
    done: True - in `doc` itself (its images are downsampled), for a
    caller that hands over a throwaway copy, as the main window does;
    False (the default) - in a temporary copy, so `doc` is never changed.
    A password-protected document's copy keeps its passwords and
    permissions and is unlocked with `password` when it has an open
    password. When that copy can't be made or unlocked, nothing is
    written and safeio.UnprotectedCopyError says why - the document is
    never saved in place (Chief's round 4, Nov 7; review, Nov 9 - F1).
    In the app, nothing passes `password` today: a file with an open
    password can't be opened in a batch without it, and the main window
    reduces its own throwaway copy. A protected file whose copy can't be
    made is therefore left out of a batch (it used to come out compressed
    but with its images untouched)."""
    if original is None:
        name = getattr(doc, "name", "") or ""
        if name and os.path.isfile(name) and not doc.is_dirty:
            original = os.path.getsize(name)
    if in_place:
        return _reduce(doc, path, image_dpi, original, min_gain)
    import tempfile
    caller = doc
    work = None
    copy = None
    try:
        # through a temp file, not an in-memory copy: a 687-page book
        # held twice in memory was rough on a small laptop (N4)
        fd, work = tempfile.mkstemp(suffix=".pdf", prefix="qs-reduce-")
        os.close(fd)
        # a failure to write the copy (disk full, no permission) is
        # reported as itself; only reopening the protected copy is
        # translated (review, Nov 9 - N8)
        if safeio.is_encrypted(caller):
            caller.save(work, garbage=0, encryption=safeio._keep())
        else:
            caller.save(work, garbage=0)
        try:
            copy = fitz.open(work)
        except (RuntimeError, ValueError) as e:
            if not safeio.is_encrypted(caller):
                raise
            raise safeio.UnprotectedCopyError(
                "This password-protected PDF couldn't be copied to reduce "
                f"it ({e}), so nothing was written and the original is "
                "unchanged.") from e
        if copy.needs_pass and not (password and
                                    copy.authenticate(password)):
            raise safeio.UnprotectedCopyError(
                "This PDF has an open password, so it can't be reduced "
                "without it. Nothing was written and the original is "
                "unchanged.")
        return _reduce(copy, path, image_dpi, original, min_gain)
    finally:
        if copy is not None:
            copy.close()
        if work is not None:
            try:
                os.remove(work)
            except OSError:
                import logging
                logging.getLogger(__name__).warning(
                    "could not remove the temp file %s", work)


def _reduce(doc, path, image_dpi, original, min_gain):
    try:
        doc.rewrite_images(dpi_threshold=image_dpi + 50, dpi_target=image_dpi,
                           quality=80, lossy=True, lossless=True, bitonal=True,
                           color=True, gray=True)
    except Exception:
        pass                                  # older PyMuPDF: just compress
    # Merging duplicate objects (garbage 3/4) and rewriting every content
    # stream (clean) are slow on big files: minutes for a 687-page book.
    # Only do them for smaller documents, where they are quick.
    big = doc.xref_length() > 20000 or doc.page_count > 300
    opts = dict(garbage=2 if big else 4, deflate=True, deflate_images=True,
                deflate_fonts=True, clean=not big, use_objstms=1)
    # a password-protected document's copy keeps its encryption, both
    # passwords and permissions (PDF_ENCRYPT_KEEP; checked after saving).
    # safeio.UnprotectedCopyError when it can't: nothing is written.
    if original is None:
        safeio.atomic_save_keeping_encryption(doc, path, **opts)
        return os.path.getsize(path)
    tmp = os.fspath(path) + f".{os.getpid()}.reduce-tmp"
    try:
        safeio.save_keeping_encryption(doc, tmp, **opts)
        after = os.path.getsize(tmp)
        if after > original * (1 - min_gain):
            raise NotSmaller(original, after)
        try:
            os.replace(tmp, path)
        except PermissionError as e:
            raise safeio.FileInUseError(
                f"{os.path.basename(path)} is open (in QuantiSheet or "
                "another program), so it can't be replaced. Save under a "
                "different name, or close it first.") from e
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return after


def crop(doc, pages, rect):
    """Crop pages to `rect` (op coordinates of the first page)."""
    for i in pages:
        page = doc[i]
        r = fitz.Rect(rect) & page.mediabox
        if not r.is_empty:
            page.set_cropbox(r)


STAMPS = [("Approved", 0), ("Not Approved", 9), ("Draft", 13), ("Final", 6),
          ("For Comment", 7), ("Confidential", 2), ("As Is", 1),
          ("Expired", 5), ("Experimental", 4), ("Departmental", 3),
          ("For Public Release", 8), ("Not For Public Release", 10),
          ("Sold", 11), ("Top Secret", 12)]
