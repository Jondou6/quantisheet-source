"""Translate a whole PDF into another language (Dec 10, the competitor
gap list, item 4: Foxit, Nitro and Acrobat translate a document;
QuantiSheet translated markup comments only).

The page stays the page: drawings, pictures, lines, tables, markups,
takeoff items, links and form fields are left where they are. Only the
words change. Each paragraph, heading, table cell or label is read with
its place, size, colour and weight, taken off the page, and its
translation is written back into the same place - at the same size when
it fits, into the empty room beside or below it when it is longer, and
smaller only when there is no room. Text that is only numbers,
dimensions or sheet numbers is left exactly as it is.

The words themselves are translated by whatever is handed in as
``translate``: on the desktop the AI the user already set up (the AI on
the PC, or their own connection - app/ai/review.py); on the web the page
does it (web_app/web-translate.js). This module never talks to anything:
it reads a PDF and writes a PDF, so it runs the same in the browser.

A scanned page with no text has nothing to translate and is counted, so
the screen can say "Make Searchable (OCR) first". A scanned page that
was made searchable has its words under the picture: there each piece
is covered with a white box and the translation is written on it.

    units(doc, pages)                 the pieces of text, with their place
    translate_units(units, fn, ...)   {id: translation}, in batches
    build(doc, units, done, ...)      write them into the document
    translate_file(src, out, ...)     all three, for a file
"""
import html
import re

import fitz

LANGUAGES = ("Spanish", "English", "French", "Portuguese", "German",
             "Chinese (Simplified)", "Vietnamese", "Korean", "Polish")
CODES = {"Spanish": "es", "English": "en", "French": "fr",
         "Portuguese": "pt", "German": "de", "Chinese (Simplified)": "zh",
         "Vietnamese": "vi", "Korean": "ko", "Polish": "pl"}
NOTICE = ("Machine translation into {language} by QuantiSheet. Check it "
          "against the original document, which governs.")
NOTICE_ID = "notice"
MARGIN = 18.0             # the page edge the text may grow up to
MAX_PATHS = 20000         # more line work than this: text never grows
SMALL = 0.7               # a piece written smaller than this is counted
BATCH_ITEMS = 20
BATCH_CHARS = 3500

_WORD = re.compile(r"[^\W\d_]{3,}")
_LEADER = re.compile(r"^(.*?\S)((?:\s*[.\u2026]){4,}\s*\S{0,10}|"
                     r"(?:\s*\u2026){2,}\s*\S{0,10})$", re.S)
_MARK = re.compile(
    r"^\s*((?:\(?[A-Za-z]\)|[A-Za-z]\.|\(?\d{1,3}\)|"
    r"\d{1,3}(?:\.\d{1,3}){0,3}\.?|[•▪■●○◦"
    r"·–—*-])\s+)")
_END = re.compile(r"[.:;!?]['\")”]?$")
_DIRS = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}


class Stopped(Exception):
    """The run was cancelled before anything was translated."""


def wants(text):
    """True when the text has words to translate: a run of three letters
    or more. Dimensions, sheet numbers, tags and amounts have none."""
    return bool(_WORD.search(text or ""))


def page_list(spec, count):
    """"1-3, 7" -> [0, 1, 2, 6] (in order, each once). Empty or None is
    every page. ValueError with words for the user when it can't be
    read."""
    if spec is None or not str(spec).strip():
        return list(range(count))
    if isinstance(spec, (list, tuple)):
        out = sorted({int(p) for p in spec})
        if not out or out[0] < 0 or out[-1] >= count:
            raise ValueError(f"The pages must be between 1 and {count}.")
        return out
    out = set()
    for part in str(spec).replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*(?:-|–|to)\s*(\d+)|(\d+)", part)
        if not m:
            raise ValueError(f"Can't read the pages \"{spec}\". Type them "
                             "like 1-5, 8.")
        a = int(m.group(1) or m.group(3))
        b = int(m.group(2) or m.group(3))
        if a > b:
            a, b = b, a
        if a < 1 or b > count:
            raise ValueError(f"The pages must be between 1 and {count}.")
        out.update(range(a - 1, b))
    if not out:
        raise ValueError(f"Can't read the pages \"{spec}\". Type them "
                         "like 1-5, 8.")
    return sorted(out)


# ---- reading the pieces --------------------------------------------------

def _line(ln, raw=False):
    xs = None
    if raw:                                   # rawdict: a box per letter
        xs = []
        for s in ln.get("spans", []):
            s["text"] = "".join(c.get("c", "") for c in s.get("chars", []))
            xs.extend(c["bbox"][2] for c in s.get("chars", []))
    spans = [s for s in ln.get("spans", []) if s.get("text", "").strip()]
    if not spans:
        return None
    text = "".join(s.get("text", "") for s in ln["spans"]).strip()
    d = ln.get("dir") or (1, 0)
    rot = _DIRS.get((round(d[0]), round(d[1]))) \
        if abs(abs(d[0]) + abs(d[1]) - 1) < 0.02 else None
    big = max(spans, key=lambda s: len(s.get("text", "")))
    n = sum(len(s.get("text", "")) for s in spans) or 1
    bold = sum(len(s["text"]) for s in spans if s.get("flags", 0) & 16)
    ital = sum(len(s["text"]) for s in spans if s.get("flags", 0) & 2)
    hidden = all(s.get("alpha", 255) == 0 for s in spans)
    rect = fitz.Rect(ln["bbox"])
    raw = "".join(s.get("text", "") for s in ln["spans"])
    lead = len(raw) - len(raw.lstrip())
    if lead and rot == 0:                     # the box starts at the letters
        rect.x0 = min(rect.x0 + lead * 0.278 * float(big.get("size", 10)),
                      rect.x0 + 0.5 * rect.width)
    if xs is not None:
        xs = xs[lead:lead + len(text)]
        if len(xs) != len(text):
            xs = None
    return {"text": text, "rect": rect, "rot": rot, "xs": xs,
            "chars": n, "nbold": bold, "nital": ital,
            "size": float(big.get("size", 10)),
            "color": int(big.get("color", 0)),
            "bold": bold * 2 > n, "italic": ital * 2 > n,
            "serif": bool(big.get("flags", 0) & 4),
            "mono": bool(big.get("flags", 0) & 8), "hidden": hidden}


def _starts_new(prev, cur, group, block_x1):
    """Does `cur` start a new piece, or carry the paragraph on?"""
    size = prev["size"]
    a, b = prev["rect"], cur["rect"]
    if b.y0 < a.y1 - 0.5 * a.height:          # beside it: a table row
        return True
    if b.y0 - a.y1 > 0.6 * size:              # a gap: a new paragraph
        return True                           # (or the rows of a list)
    if abs(cur["size"] - size) > 0.6:
        return True
    if min(a.x1, b.x1) - max(a.x0, b.x0) <= 0:
        return True
    if _LEADER.match(prev["text"]):
        return True
    widest = max([block_x1, b.x1] + [g["rect"].x1 for g in group])
    short = a.x1 < widest - 3 * size
    if _MARK.match(cur["text"]) and (
            short or _END.search(prev["text"]) or abs(a.x0 - b.x0) > 1.5):
        return True                           # "B. ..." after "A. ..."
    if _END.search(prev["text"]) and short:
        return True                           # a short line that ended
    if cur["bold"] != prev["bold"] and (short or _END.search(prev["text"])):
        return True                           # a heading over its text
    if cur["italic"] != prev["italic"] and short:
        return True
    # a line that wraps stops because the next word didn't fit. When the
    # next line's first word would have fitted, the break was meant: the
    # rows of a list or an address, not a paragraph
    word = cur["text"].split(" ", 1)[0]
    per = b.width / max(1, len(cur["text"]))
    left = min([a.x0, b.x0] + [g["rect"].x0 for g in group])
    room = widest - a.x1
    if room > per * (len(word) + 1) + 0.5 * size \
            and room > 0.25 * (widest - left):
        return True
    centred = abs((a.x0 + a.x1) - (b.x0 + b.x1)) < 4 and abs(a.x0 - b.x0) > 3
    if centred and (_END.search(prev["text"]) or not word[:1].islower()
                    or cur["italic"] != prev["italic"]
                    or cur["bold"] != prev["bold"]):
        return True                           # centred lines, each its own
    return False


def _join(lines):
    out = ""
    for ln in lines:
        t = ln["text"]
        if not out:
            out = t
        elif (out.endswith("-") and len(out) > 1 and out[-2].isalpha()
              and t[:1].islower()):
            out = out[:-1] + t                # a word broken at the line end
        else:
            out += " " + t
    return out


def _align(lines, page_w):
    if len(lines) == 1:
        r = lines[0]["rect"]
        mid = (r.x0 + r.x1) / 2
        if abs(mid - page_w / 2) < 0.008 * page_w and r.x0 > 0.2 * page_w:
            return "center"
        return "left"
    x0 = [ln["rect"].x0 for ln in lines]
    x1 = [ln["rect"].x1 for ln in lines]
    mid = [(a + b) / 2 for a, b in zip(x0, x1)]
    if max(x0) - min(x0) < 1.5:
        return "left"
    if max(mid) - min(mid) < (2.0 if len(lines) > 2 else 1.0) \
            and max(x0) - min(x0) > 3:
        return "center"
    if max(x1) - min(x1) < 1.5:
        return "right"
    return "left"


def _unit(pno, n, lines, page_w):
    first = lines[0]
    rect = fitz.Rect(first["rect"])
    for ln in lines[1:]:
        rect |= ln["rect"]
    text = _join(lines)
    head = ""
    rects = [fitz.Rect(ln["rect"]) for ln in lines]
    fixed = False
    m = _LEADER.match(lines[-1]["text"]) if first["rot"] == 0 else None
    if m:
        # a contents row: the dots and the page number stay on the page,
        # untouched; only the words before them are replaced
        r = rects[-1]
        xs = lines[-1].get("xs")
        if xs:
            r.x1 = max(r.x0 + 1, xs[len(m.group(1)) - 1])
        else:
            whole = fitz.get_text_length(lines[-1]["text"], "helv", 10) or 1
            part = fitz.get_text_length(m.group(1), "helv", 10)
            r.x1 = r.x0 + r.width * min(1.0, part / whole) - 2
        text = _join(lines[:-1] + [dict(lines[-1], text=m.group(1))])
        fixed = True
        rect = fitz.Rect(rects[0])
        for r in rects[1:]:
            rect |= r
    m = _MARK.match(text)
    if m and len(text) > m.end():            # "A. ", "1.02 ", a bullet
        head, text = m.group(1), text[m.end():]
    pitch, indent = 0.0, 0.0
    if len(lines) > 1:
        pitch = (lines[-1]["rect"].y0 - first["rect"].y0) / (len(lines) - 1)
        rest = [ln["rect"].x0 for ln in lines[1:]]
        if max(rest) - min(rest) < 1.5:      # a hanging or indented first line
            indent = first["rect"].x0 - min(rest)
            if abs(indent) < 2 or abs(indent) > 0.5 * rect.width:
                indent = 0.0
    return {"id": f"p{pno + 1}-{n}", "page": pno, "text": text.strip(),
            "head": head, "tail": "", "fixed": fixed,
            "indent": round(indent, 3),
            "height": round(first["rect"].height, 3),
            "rect": [round(v, 3) for v in rect],
            "lines": [[round(v, 3) for v in r] for r in rects],
            "size": round(first["size"], 3), "color": first["color"],
            "bold": sum(ln["nbold"] for ln in lines) * 2
            > sum(ln["chars"] for ln in lines),
            "italic": sum(ln["nital"] for ln in lines) * 2
            > sum(ln["chars"] for ln in lines),
            "serif": first["serif"], "mono": first["mono"],
            "rot": first["rot"], "hidden": first["hidden"],
            "pitch": round(pitch, 3), "align": _align(lines, page_w)}


def page_units(page):
    """(the pieces of text on the page, how many slanted lines were
    left). Rects are on the page as drawn (a turned page: before it was
    turned)."""
    pno = page.number
    out, slanted = [], 0
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    blocks = page.get_text("dict", flags=flags)["blocks"]
    raw = any(_LEADER.match("".join(s.get("text", "")
                                    for s in ln.get("spans", [])).strip())
              for b in blocks for ln in b.get("lines", []))
    if raw:                                   # a contents page: the place
        blocks = page.get_text("rawdict", flags=flags)["blocks"]  # of each letter
    page_w = page.rect.width
    group = []

    def flush():
        if group:
            out.append(_unit(pno, len(out), list(group), page_w))
            group.clear()
    # a paragraph can run over several of the reader's blocks (a hanging
    # first line is often its own block), so the lines are walked in one
    # go and _starts_new decides where each piece ends
    for b in blocks:
        if b.get("type") != 0:
            continue
        lines = [x for x in (_line(ln, raw) for ln in b.get("lines", []))
                 if x]
        block_x1 = b["bbox"][2]
        for ln in lines:
            if ln["rot"] is None:
                slanted += 1
                flush()
                continue
            if ln["rot"] != 0:                # turned text: line by line
                flush()
                out.append(_unit(pno, len(out), [ln], page_w))
                continue
            if group and _starts_new(group[-1], ln, group, block_x1):
                flush()
            group.append(ln)
    flush()
    return out, slanted


def units(doc, pages=None):
    """Every piece of text on the pages (default all), and what was
    found: {"units": [...], "info": {...}}. A unit's "send" is True when
    it has words to translate."""
    which = page_list(pages, doc.page_count)
    out, scanned, slanted, empty, unseen = [], [], 0, [], 0
    for pno in which:
        page = doc[pno]
        turned = page.rotation
        if turned:                # everything is measured on the page
            page.set_rotation(0)  # as it was drawn, before it was turned
        try:
            got, sl = page_units(page)
            slanted += sl
            for u in got:
                u["send"] = wants(u["text"])
            unseen += _mark_unseen(page, got)
        finally:
            if turned:
                page.set_rotation(turned)
        if not got:
            (scanned if page.get_images() else empty).append(pno + 1)
        out.extend(got)
    send = [u for u in out if u["send"]]
    info = {"pages": [p + 1 for p in which], "page_count": doc.page_count,
            "pieces": len(send), "kept": len(out) - len(send),
            "characters": sum(len(u["text"]) for u in send),
            "scanned_pages": scanned, "blank_pages": empty,
            "slanted": slanted, "unseen": unseen,
            "ocr_pages": sorted({u["page"] + 1 for u in send
                                 if u["hidden"]})}
    return {"units": out, "info": info}


def _mark_unseen(page, got):
    """Text the page doesn't show - under a white box, clipped away, or
    white on white - is not translated (written back, it would appear).
    The page is drawn small once and each piece's box is looked at: all
    one shade means nothing shows there. A searchable scan's hidden words
    do show (as the picture), and are kept. Returns how many were left."""
    want = [u for u in got if u["send"]]
    if not want:
        return 0
    try:
        zoom = 60 / 72
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                              colorspace=fitz.csGRAY, alpha=False,
                              annots=False)
    except Exception:                                     # noqa: BLE001
        return 0
    data, w, h, stride = pix.samples, pix.width, pix.height, pix.stride
    n = 0
    for u in want:
        seen = False
        for ln in u["lines"]:
            x0 = max(0, int(ln[0] * zoom))
            x1 = min(w, int(ln[2] * zoom) + 1)
            y0 = max(0, int(ln[1] * zoom))
            y1 = min(h, int(ln[3] * zoom) + 1)
            if x1 <= x0 or y1 <= y0:
                continue
            lo, hi = 255, 0
            for y in range(y0, y1):
                row = data[y * stride + x0:y * stride + x1]
                lo, hi = min(lo, min(row)), max(hi, max(row))
            if hi - lo >= 24:
                seen = True
                break
        if not seen:
            u["send"] = False
            u["unseen"] = True
            n += 1
    return n


# ---- translating ---------------------------------------------------------

def batches(texts, max_items=BATCH_ITEMS, max_chars=BATCH_CHARS):
    """Lists of indexes into `texts`, each small enough for one request."""
    out, cur, size = [], [], 0
    for i, t in enumerate(texts):
        if cur and (len(cur) >= max_items or size + len(t) > max_chars):
            out.append(cur)
            cur, size = [], 0
        cur.append(i)
        size += len(t)
    if cur:
        out.append(cur)
    return out


def ask_list(all_units, language=None, notice=True):
    """The texts to translate, each once (page headers and footers
    repeat), in page order; the notice line last."""
    order, seen = [], set()
    for u in all_units:
        if u.get("send") and u["text"] not in seen:
            seen.add(u["text"])
            order.append(u["text"])
    if notice and language:
        note = NOTICE.format(language=language)
        if note not in seen:
            order.append(note)
    return order


def collect(all_units, got, language=None, notice=True):
    """({id: translation}, how many came back unchanged) from {text:
    translation}."""
    done, same = {}, 0
    for u in all_units:
        if not u.get("send"):
            continue
        t = got.get(u["text"])
        if not isinstance(t, str) or not t.strip():
            continue
        if t.strip() == u["text"]:
            same += 1
            continue
        done[u["id"]] = t.strip()
    if notice and language:
        t = got.get(NOTICE.format(language=language))
        if isinstance(t, str) and t.strip():
            done[NOTICE_ID] = t.strip()
    return done, same


def translate_units(all_units, translate, language=None, progress=None,
                    cancelled=None, notice=True):
    """{"done": {id: translation}, "error": str or None, "stopped":
    bool, "unchanged": n, "asked": n}. `translate(list of texts)` returns
    the same number of texts. The same words are asked once (page headers
    and footers repeat). A failure or a Cancel after the first batch
    keeps what was done; before it, the failure is raised."""
    order = ask_list(all_units, language, notice)
    got = {}
    error, stopped = None, False
    parts = batches(order)
    for k, part in enumerate(parts):
        if cancelled and cancelled():
            stopped = True
            break
        if progress:
            progress(k, len(parts))
        try:
            reply = translate([order[i] for i in part])
        except Exception as e:                           # noqa: BLE001
            if cancelled and cancelled():
                stopped = True
                break
            if not got:
                raise
            error = str(e) or type(e).__name__
            break
        if not isinstance(reply, (list, tuple)) or len(reply) != len(part):
            raise ValueError("The translator sent back a different number "
                             "of texts than it was given.")
        for i, t in zip(part, reply):
            if isinstance(t, str) and t.strip():
                got[order[i]] = t.strip()
    if progress and not (error or stopped):
        progress(len(parts), len(parts))
    if stopped and not got:
        raise Stopped("Stopped before anything was translated.")
    done, same = collect(all_units, got, language, notice)
    return {"done": done, "error": error, "stopped": stopped,
            "unchanged": same, "asked": len(order)}


# ---- writing them back ---------------------------------------------------

def _obstacles(page):
    """Thin boxes for the page's line work and picture frames (as the
    page is seen), or None when there is too much to look through."""
    try:
        paths = page.get_cdrawings()
    except Exception:                                     # noqa: BLE001
        return None
    if len(paths) > MAX_PATHS:
        return None
    out = []

    def add(r):
        r = fitz.Rect(r)
        r.normalize()
        out.append(r)
    for p in paths:
        for it in p.get("items", []):
            kind = it[0]
            if kind == "l":
                add((it[1][0], it[1][1], it[2][0], it[2][1]))
            elif kind in ("re", "qu"):
                r = fitz.Rect(it[1]) if kind == "re" else \
                    fitz.Quad(it[1]).rect
                add((r.x0, r.y0, r.x1, r.y0))
                add((r.x0, r.y1, r.x1, r.y1))
                add((r.x0, r.y0, r.x0, r.y1))
                add((r.x1, r.y0, r.x1, r.y1))
            elif kind == "c":
                xs = [pt[0] for pt in it[1:5]]
                ys = [pt[1] for pt in it[1:5]]
                add((min(xs), min(ys), max(xs), max(ys)))
    try:
        for img in page.get_image_info():
            out.append(fitz.Rect(img["bbox"]))
    except Exception:                                     # noqa: BLE001
        pass
    return out


def _hits(r, boxes, own):
    """Does anything in `boxes` cross `r`? A box that holds the piece
    itself (a shaded cell, a page-sized picture) doesn't count."""
    for b in boxes:
        if b.x1 < r.x0 or b.x0 > r.x1 or b.y1 < r.y0 or b.y0 > r.y1:
            continue
        if b.x0 <= own.x0 and b.y0 <= own.y0 and b.x1 >= own.x1 \
                and b.y1 >= own.y1 and b.width > 1 and b.height > 1:
            continue
        return True
    return False


def _room(u, others, obstacles, page_rect):
    """The box the translation may use: the piece's own box, grown into
    the empty room to its right (one line) and below it."""
    own = fitz.Rect(u["rect"])
    if obstacles is None or u["rot"] or u.get("fixed"):
        return own
    r = fitz.Rect(own)
    limit_r = page_rect.x1 - MARGIN
    limit_l = page_rect.x0 + MARGIN
    limit_b = page_rect.y1 - MARGIN
    boxes = [o for o in others if o != own] + obstacles
    if len(u["lines"]) == 1:
        # to the right, up to the next thing on this row, and no further
        # than the column it sits in (the widest text above or below it)
        col = [o.x1 for o in others
               if o != own and o.x0 < own.x1 and o.x1 > own.x0]
        if col:
            limit_r = min(limit_r, max(own.x1, max(col)))
        x1 = limit_r
        band = fitz.Rect(own.x1 + 0.5, own.y0 + 1, limit_r, own.y1 - 1)
        for b in boxes:
            if b.x1 <= own.x1 + 0.5 or b.y1 < band.y0 or b.y0 > band.y1:
                continue
            if b.x0 <= own.x0 and b.x1 >= own.x1 and b.y0 <= own.y0 \
                    and b.y1 >= own.y1 and b.width > 1 and b.height > 1:
                continue
            x1 = min(x1, max(own.x1, b.x0 - 2))
        grow_r = max(0.0, x1 - own.x1)
        left = [o.x0 for o in others
                if o != own and o.x0 < own.x1 and o.x1 > own.x0]
        if (u["align"] == "left" and grow_r < 2 and col and left
                and own.x1 >= max(col) - 2
                and own.x0 > min(left) + 0.3 * (max(col) - min(left))):
            # it ends at the column's right edge and starts far from its
            # left: right-aligned (a footer's right half). It grows left
            u["align"] = "right"
            x0 = min(left)
            for b in boxes:
                if b.x0 >= own.x0 - 0.5 or b.y1 < own.y0 + 1 \
                        or b.y0 > own.y1 - 1:
                    continue
                if b.x0 <= own.x0 and b.x1 >= own.x1 and b.y0 <= own.y0 \
                        and b.y1 >= own.y1 and b.width > 1 \
                        and b.height > 1:
                    continue
                x0 = max(x0, min(own.x0, b.x1 + 2))
            r.x0 = min(own.x0, x0)
        elif u["align"] == "center":
            x0 = limit_l
            band = fitz.Rect(limit_l, own.y0 + 1, own.x0 - 0.5, own.y1 - 1)
            for b in boxes:
                if b.x0 >= own.x0 - 0.5 or b.y1 < band.y0 \
                        or b.y0 > band.y1:
                    continue
                if b.x0 <= own.x0 and b.x1 >= own.x1 and b.y0 <= own.y0 \
                        and b.y1 >= own.y1 and b.width > 1 \
                        and b.height > 1:
                    continue
                x0 = max(x0, min(own.x0, b.x1 + 2))
            g = min(grow_r, max(0.0, own.x0 - x0))
            r.x0, r.x1 = own.x0 - g, own.x1 + g
        else:
            r.x1 = own.x1 + grow_r
    # down, up to the next thing under it
    y1 = limit_b
    for b in boxes:
        if b.y1 <= own.y0 + 0.7 * own.height or b.x1 < r.x0 + 1 \
                or b.x0 > r.x1 - 1:
            continue
        if b.x0 <= own.x0 and b.x1 >= own.x1 and b.y0 <= own.y0 \
                and b.y1 >= own.y1 and b.width > 1 and b.height > 1:
            continue
        y1 = min(y1, max(own.y1, b.y0 - 1.5))
    r.y1 = max(own.y1, y1)
    return r


def _share(mine, rooms):
    """Two pieces that grew into the same gap share it: side by side,
    each gets half; anything else, both keep their own box."""
    for i in range(len(rooms)):
        for j in range(i):
            a, b = rooms[j], rooms[i]
            if a.is_empty or b.is_empty or not a.intersects(b):
                continue
            oa, ob = fitz.Rect(mine[j]["rect"]), fitz.Rect(mine[i]["rect"])
            if oa.x0 > ob.x0:
                a, b, oa, ob = b, a, ob, oa
            if oa.x1 <= ob.x0 and min(oa.y1, ob.y1) > max(oa.y0, ob.y0):
                mid = (oa.x1 + ob.x0) / 2
                a.x1 = max(oa.x1, min(a.x1, mid - 1))
                b.x0 = min(ob.x0, max(b.x0, mid + 1))
            if a.intersects(b):
                rooms[j] = fitz.Rect(mine[j]["rect"])
                rooms[i] = fitz.Rect(mine[i]["rect"])


def _css(u):
    fam = "monospace" if u["mono"] else "serif" if u["serif"] \
        else "sans-serif"
    c = u["color"]
    lh = 1.2
    if u["pitch"] and u["size"]:
        lh = min(1.6, max(1.0, u["pitch"] / u["size"]))
    elif u.get("height") and u["size"] and not u["rot"]:
        lh = min(1.6, max(1.0, u["height"] / u["size"]))
    ind = u.get("indent") or 0
    if ind < 0 and u["align"] == "left":
        pad = "padding-left:%.2fpt;text-indent:%.2fpt;" % (-ind, ind)
    elif ind > 0 and u["align"] == "left":
        pad = "text-indent:%.2fpt;" % ind
    else:
        pad = "padding:0;"
    return ("p{margin:0;%sfont-family:%s;font-size:%.2fpt;"
            "line-height:%.2f;color:#%06x;text-align:%s;%s%s}" % (
                pad, fam, u["size"], lh, c & 0xFFFFFF, u["align"],
                "font-weight:bold;" if u["bold"] else "",
                "font-style:italic;" if u["italic"] else ""))


def _write(page, u, text, room):
    """Write `text` for the piece: its own box at full size, then the
    room around it at full size, then the room with the text made
    smaller. Returns the scale used (1.0 = the original size)."""
    body = "<p>" + html.escape(text) + "</p>"
    css = _css(u)
    own = fitz.Rect(u["rect"])
    # a hair of slack: the same words in the same font must still fit
    own.x1 += 1.0
    own.y1 += max(1.0, 0.15 * u["size"])
    rotate = u["rot"] or 0
    tries = [(own, 1)] if room == fitz.Rect(u["rect"]) \
        else [(own, 1), (room | own, 1)]
    tries.append((room | own, 0))
    for rect, low in tries:
        try:
            spare, scale = page.insert_htmlbox(rect, body, css=css,
                                               scale_low=low, rotate=rotate)
        except Exception:                                 # noqa: BLE001
            continue
        if spare >= 0:
            return scale
    return 0.0


def build(doc, all_units, done, language=None, mark=True):
    """Write the translations ({id: text}) into `doc`. Returns what was
    done: {"written", "small", "failed", "pages", "covered_pages"}."""
    by_page = {}
    for u in all_units:
        by_page.setdefault(u["page"], []).append(u)
    written = small = failed = 0
    pages, covered = [], set()
    for pno in sorted(by_page):
        mine = [u for u in by_page[pno] if done.get(u["id"])]
        if not mine:
            continue
        page = doc[pno]
        turned = page.rotation
        if turned:
            page.set_rotation(0)
        try:
            w, sm, f, cov = _build_page(page, by_page[pno], mine, done)
        finally:
            if turned:
                page.set_rotation(turned)
        written, small, failed = written + w, small + sm, failed + f
        if cov:
            covered.add(pno + 1)
        pages.append(pno + 1)
        if mark and language:
            _notice(page, done.get(NOTICE_ID)
                    or NOTICE.format(language=language))
    return {"written": written, "small": small, "failed": failed,
            "pages": pages, "covered_pages": sorted(covered)}


def _build_page(page, everything, mine, done):
    """One page (not turned): (written, small, failed, covered?)."""
    written = small = failed = 0
    covered = False
    obstacles = _obstacles(page)
    others = [fitz.Rect(u["rect"]) for u in everything]
    rooms = [_room(u, others, obstacles, page.rect) for u in mine]
    _share(mine, rooms)
    # the old words come off: line by line, a little inside each line's
    # box so the lines above and below keep their letters
    for u in mine:
        for ln in u["lines"]:
            r = fitz.Rect(ln)
            h = r.height
            if u["rot"] in (90, 270):
                w = r.width
                box = fitz.Rect(r.x0 + 0.2 * w, r.y0 - 0.5,
                                r.x1 - 0.2 * w, r.y1 + 0.5)
            else:
                box = fitz.Rect(r.x0 - 0.5, r.y0 + 0.2 * h,
                                r.x1 + 0.5, r.y1 - 0.2 * h)
            page.add_redact_annot(box)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE,
                          graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                          text=fitz.PDF_REDACT_TEXT_REMOVE)
    for u in mine:
        if u["hidden"]:                  # a searchable scan: the
            covered = True               # picture's words are covered
            for ln in u["lines"]:
                r = fitz.Rect(ln)
                r = fitz.Rect(r.x0 - 1, r.y0 - 0.5, r.x1 + 1, r.y1 + 0.5)
                page.draw_rect(r, color=None, fill=(1, 1, 1), width=0)
    for u, room in zip(mine, rooms):
        text = u["head"] + done[u["id"]] + u["tail"]
        show = dict(u, color=0) if u["hidden"] else u
        scale = _write(page, show, text, room)
        if scale <= 0:
            failed += 1
            # never a hole in the page: the original words go back
            _write(page, show, u["head"] + u["text"] + u["tail"],
                   fitz.Rect(u["rect"]))
            continue
        written += 1
        if scale < SMALL:
            small += 1
    return written, small, failed, covered


def _notice(page, text):
    """A small grey line along the bottom of the page as it is seen."""
    r = page.rect
    derot = page.derotation_matrix
    box = fitz.Rect(r.x0 + MARGIN, r.y1 - 13, r.x1 - MARGIN, r.y1 - 3)
    css = ("p{margin:0;font-family:sans-serif;font-size:6pt;"
           "color:#555555}")
    try:
        page.insert_htmlbox(box * derot, "<p>" + html.escape(text) + "</p>",
                            css=css, scale_low=0,
                            rotate=page.rotation % 360)
    except Exception:                                     # noqa: BLE001
        pass


def save(doc, out):
    """Save the translated copy (only the letters used are kept of each
    font, so a Chinese or Korean copy stays small)."""
    try:
        doc.subset_fonts()
    except Exception:                                     # noqa: BLE001
        pass
    doc.save(out, garbage=3, deflate=True)


def summary(info, got, made, language):
    """What happened, in plain words for the screen: (text, warnings)."""
    n, pages = made["written"], len(made["pages"])
    text = (f"Translated {n} piece{'s' if n != 1 else ''} of text on "
            f"{pages} page{'s' if pages != 1 else ''} into {language}.")
    warn = []
    if got.get("stopped"):
        warn.append("It was stopped early: the pages after page "
                    f"{made['pages'][-1] if made['pages'] else 0} may still "
                    "be in the original language.")
    if got.get("error"):
        warn.append("The translator stopped part way (" + got["error"] +
                    "), so some text is still in the original language.")
    if got.get("unchanged"):
        k = got["unchanged"]
        warn.append(f"{k} piece{'s' if k != 1 else ''} came back unchanged "
                    "(already in that language, or the translator skipped "
                    "them).")
    if made["failed"]:
        k = made["failed"]
        warn.append(f"{k} piece{'s' if k != 1 else ''} couldn't be written "
                    "back and kept the original words.")
    if made["small"]:
        k = made["small"]
        warn.append(f"{k} piece{'s' if k != 1 else ''} had no room and "
                    "were written smaller.")
    if info["scanned_pages"]:
        warn.append("Scanned, with no text to translate (run Make "
                    "Searchable (OCR) first): page" +
                    ("s " if len(info["scanned_pages"]) > 1 else " ") +
                    _span(info["scanned_pages"]) + ".")
    if made["covered_pages"]:
        warn.append("Searchable scans, where the words were covered with "
                    "white boxes and rewritten: page" +
                    ("s " if len(made["covered_pages"]) > 1 else " ") +
                    _span(made["covered_pages"]) + ".")
    if info.get("unseen"):
        k = info["unseen"]
        warn.append(f"{k} piece{'s' if k != 1 else ''} of text the page "
                    "doesn't show (covered or clipped) were left alone.")
    if info["slanted"]:
        k = info["slanted"]
        warn.append(f"{k} slanted line{'s' if k != 1 else ''} of text "
                    "were left as they are.")
    return text, warn


def _span(nums):
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(f"{nums[i]}-{nums[j]}" if j > i else str(nums[i]))
        i = j + 1
    return ", ".join(out)


def translate_file(src, out, language, translate, pages=None, mark=True,
                   progress=None, cancelled=None):
    """Translate the PDF at `src` (a path or bytes) into a new file
    `out`. Returns {"info", "got", "made", "text", "warnings"}. Raises
    ValueError when there is nothing to translate."""
    doc = fitz.open(stream=src, filetype="pdf") \
        if isinstance(src, (bytes, bytearray)) else fitz.open(src)
    try:
        if doc.needs_pass:
            raise ValueError("This PDF needs a password. Open it and "
                             "remove the security first.")
        found = units(doc, pages)
        if not found["info"]["pieces"]:
            raise ValueError(nothing_message(found["info"]))
        got = translate_units(found["units"], translate, language,
                              progress, cancelled, notice=mark)
        if not [k for k in got["done"] if k != NOTICE_ID]:
            raise ValueError(
                "Nothing came back translated"
                + (": " + got["error"] if got["error"] else
                   " - the text may already be in " + language + "."))
        made = build(doc, found["units"], got["done"], language, mark)
        save(doc, out)
    finally:
        doc.close()
    text, warn = summary(found["info"], got, made, language)
    return {"info": found["info"], "got": {k: v for k, v in got.items()
                                           if k != "done"},
            "made": made, "text": text, "warnings": warn}


def nothing_message(info):
    if info["scanned_pages"]:
        return ("These pages are scans with no text to translate. Run "
                "Make Searchable (OCR) first, then translate.")
    return "There are no words to translate on these pages."
