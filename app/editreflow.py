"""Room for a paragraph that gets longer (Edit Text, Dec 8).

When an in-place edit (app/textedit.py -> annotate._replace_html) makes a
paragraph one or more lines longer, the lines under it move down so the
new last line doesn't land on the next paragraph (chief's lien waiver
test, 1.1.59: "bond surety, if any, the Owner and" was drawn on top of
"any others against whom a claim is asserted..."; worse, a second edit
then took away the line that had landed there).

plan() works out what has to move and whether it can, without changing
the page. The rule:

* Only text under the paragraph, in its column (it overlaps the
  paragraph's left-right span), is pushed. A gap up to about one line is
  kept as it was; a bigger gap (white space before a signature block,
  say) takes up the push, so nothing below it moves.
* It can't be pushed - and plan() says why - when a line would go off
  the bottom of the page, land on other text, leave a box or table cell
  it sits in, or come away from a line, picture or form field it is
  touching (a signature line, an underline, a field's label), or the
  page is a scan (its words are part of the picture). The edit then isn't made at all: the editor stays open with a warning, so a
  lost or overlapped line is never shown as a clean edit.

apply() takes the moving lines off the page and writes them back lower,
word by word at their old positions, in their own font when it is
embedded with the letters they use (else the nearest standard font), so
they stay real, searchable text. Pure: fitz only, no Qt.
"""
import fitz

BOTTOM_MARGIN = 18.0            # pt kept clear at the foot of the page


def _rect(bb):
    return fitz.Rect(bb)


def _mid(r):
    """The middle half of a line's box: tall boxes of neighbouring lines
    overlap a little in most PDFs without the letters touching."""
    r = fitz.Rect(r)
    h = r.height
    return fitz.Rect(r.x0, r.y0 + 0.25 * h, r.x1, r.y1 - 0.25 * h)


def _hits(a, b):
    i = fitz.Rect(a) & fitz.Rect(b)
    return not i.is_empty and i.width > 0.5 and i.height > 0.3


def _fat(r, d):
    r = fitz.Rect(r)
    return fitz.Rect(r.x0 - d, r.y0 - d, r.x1 + d, r.y1 + d)


def _inside(outer, inner, tol=0.75):
    return _fat(outer, tol).contains(fitz.Rect(inner))


def page_lines(page):
    """Every line of text on the page: {rect, text, spans, flat}. flat is
    False for turned or slanted lines (they are never moved)."""
    out = []
    try:
        d = page.get_text("rawdict")
    except Exception:                                     # noqa: BLE001
        return out
    for b in d.get("blocks", []):
        for ln in b.get("lines", []):
            spans = ln.get("spans", [])
            text = "".join(c.get("c", "") for s in spans
                           for c in s.get("chars", []))
            if not text.strip():
                continue
            dx, dy = ln.get("dir", (1, 0))
            # see-through text (a scan's hidden words) is never redrawn
            seen = all(s.get("alpha", 255) >= 255 for s in spans)
            out.append({"rect": _rect(ln["bbox"]), "text": text,
                        "spans": spans,
                        "flat": abs(dy) < 1e-3 and dx > 0 and seen})
    return out


def _graphics(page):
    """Boxes of lines, shapes, pictures and form fields on the page (a
    full-page background or scan is left out)."""
    area = abs(page.rect.width * page.rect.height) or 1.0
    out = []
    try:
        for dr in page.get_drawings():
            out.append(fitz.Rect(dr["rect"]))
    except Exception:                                     # noqa: BLE001
        pass
    try:
        for i in page.get_image_info():
            out.append(fitz.Rect(i["bbox"]))
    except Exception:                                     # noqa: BLE001
        pass
    try:
        for w in page.widgets() or []:
            out.append(fitz.Rect(w.rect))
    except Exception:                                     # noqa: BLE001
        pass
    keep = []
    for r in out:
        r.normalize()
        if r.is_infinite or abs(r.width * r.height) > 0.9 * area:
            continue
        if r.width < 0.5 or r.height < 0.5:          # a thin rule
            r = _fat(r, 0.5)
        keep.append(r)
    return keep


def _scanned(page):
    area = abs(page.rect.width * page.rect.height) or 1.0
    try:
        return any(abs(fitz.Rect(i["bbox"]).get_area()) > 0.6 * area
                   for i in page.get_image_info())
    except Exception:                                     # noqa: BLE001
        return False


def _graphics_problem(graphics, orig, new, touch=1.5):
    """Why text at `orig` can't go to `new`, or None. A box around both
    (a page frame) is fine; anything else touching either is not."""
    for g in graphics:
        co, cn = _inside(g, orig), _inside(g, new)
        if co and cn:
            continue
        if co != cn:
            return "box"
        if g.intersects(_fat(orig, touch)) or g.intersects(_fat(new, touch)):
            return "graphic"
    return None


def _band_problem(graphics, old, new):
    """The paragraph itself grows from `old` to `new`: does the added
    strip run into a line, shape, picture or field, or out of its box?"""
    band = fitz.Rect(new.x0, old.y1 + 1.5, new.x1, new.y1)
    if band.is_empty:
        return None
    for g in graphics:
        co, cn = _inside(g, old), _inside(g, new)
        if co and cn:
            continue
        if co != cn:
            return "box"
        if g.intersects(band):
            return "graphic"
    return None


def _own(line, box, clear):
    """Is this line part of the paragraph being edited?"""
    c = line["rect"].tl + (line["rect"].br - line["rect"].tl) * 0.5
    if clear:
        return any(_fat(q, 0.75).contains(c) for q in clear)
    return box.contains(c)


def plan(page, box, ink_bottom, size, clear=None, lines=None,
         graphics=None):
    """What has to move when the edited paragraph in `box` now ends at
    `ink_bottom` (page coordinates). Returns {"ok", "reason", "grow",
    "moves": [(line, dy)]}. reason is "page_end", "text", "box",
    "graphic" or "scan" when it can't be done (see the module notes)."""
    box = fitz.Rect(box)
    clear = [fitz.Rect(q) for q in (clear or [])]
    old_bottom = box.y1
    grow = ink_bottom - old_bottom
    res = {"ok": True, "reason": None, "grow": max(0.0, grow), "moves": []}
    if grow <= max(0.5, 0.2 * size):
        return res                              # still fits its own box
    limit = page.rect.y1 - BOTTOM_MARGIN
    if ink_bottom > limit:
        res.update(ok=False, reason="page_end")
        return res
    if _scanned(page):
        # the words below are part of the picture: they can't move
        res.update(ok=False, reason="scan")
        return res
    lines = page_lines(page) if lines is None else lines
    others = [ln for ln in lines if not _own(ln, box, clear)]

    def in_column(r):
        return min(r.x1, box.x1) - max(r.x0, box.x0) > 1.0

    below = sorted((ln for ln in others if in_column(ln["rect"]) and
                    (ln["rect"].y0 + ln["rect"].y1) / 2 > old_bottom),
                   key=lambda ln: (ln["rect"].y0, ln["rect"].x0))
    # rows: lines side by side (their middles overlap) move together
    rows = []
    for ln in below:
        m = _mid(ln["rect"])
        if rows and m.y0 < rows[-1]["mid"].y1:
            rows[-1]["lines"].append(ln)
            rows[-1]["rect"] |= ln["rect"]
            rows[-1]["mid"] |= m
        else:
            rows.append({"lines": [ln], "rect": fitz.Rect(ln["rect"]),
                         "mid": m})
    keep_gap = max(2.0, size)
    prev_old, prev_new = old_bottom, ink_bottom
    moving = []
    for row in rows:
        r = row["rect"]
        gap = r.y0 - prev_old
        new_top = max(r.y0, prev_new + min(gap, keep_gap))
        dy = new_top - r.y0
        if dy <= 0.05:
            break                               # the push is used up
        moving.append((row, dy))
        prev_old = max(prev_old, r.y1)
        prev_new = max(prev_new, r.y1 + dy)
    graphics = _graphics(page) if graphics is None else graphics
    new_para = fitz.Rect(box.x0, box.y0, box.x1, ink_bottom)
    why = _band_problem(graphics, box, new_para)
    if why:
        res.update(ok=False, reason=why)
        return res
    moved = {id(ln) for row, _dy in moving for ln in row["lines"]}
    still = [ln for ln in others if id(ln) not in moved]
    para_mid = _mid(fitz.Rect(box.x0, old_bottom, box.x1, ink_bottom))
    for ln in still:                  # the new last line(s) land on text
        if _hits(para_mid, _mid(ln["rect"])) and \
                not _hits(_mid(box), _mid(ln["rect"])):
            res.update(ok=False, reason="text")
            return res
    for row, dy in moving:
        for ln in row["lines"]:
            r = ln["rect"]
            nr = r + (0, dy, 0, dy)
            if not ln["flat"]:
                res.update(ok=False, reason="graphic")
                return res
            if nr.y1 > limit:
                res.update(ok=False, reason="page_end")
                return res
            for o in still:
                if _hits(_mid(nr), _mid(o["rect"])) and \
                        not _hits(_mid(r), _mid(o["rect"])):
                    res.update(ok=False, reason="text")
                    return res
            why = _graphics_problem(graphics, r, nr)
            if why:
                res.update(ok=False, reason=why)
                return res
            res["moves"].append((ln, dy))
    return res


def clear_rects(moves):
    """What to take off the page for the lines that move."""
    out = []
    for ln, _dy in moves:
        a = ln["rect"]
        h = a.height
        out.append([a.x0 - 0.5, a.y0 + 0.25 * h, a.x1 + 0.5,
                    a.y1 - 0.25 * h])
    return out


def fonts_for(doc, page, moves, embedded, base14):
    """(font name, flags) -> fitz.Font for the moving lines, looked up
    while the page still has them. embedded/base14 are annotate's
    _embedded_font and _base14."""
    want = {}
    for ln, _dy in moves:
        for s in ln["spans"]:
            key = (s.get("font", ""), s.get("flags", 0))
            want.setdefault(key, set()).update(
                c.get("c", "") for c in s.get("chars", []))
    out = {}
    for (name, flags), chars in want.items():
        font = None
        buf = embedded(doc, page, name, "".join(chars))
        if buf:
            try:
                font = fitz.Font(fontbuffer=buf)
            except Exception:                             # noqa: BLE001
                font = None
        if font is None:
            font = fitz.Font(base14(name, bool(flags & 16), bool(flags & 2)))
        out[(name, flags)] = font
    return out


def apply(page, moves, fonts):
    """Write the moving lines back, lower (their old copies must already
    be off the page - clear_rects)."""
    writers = {}
    for ln, dy in moves:
        for s in ln["spans"]:
            font = fonts[(s.get("font", ""), s.get("flags", 0))]
            size = s.get("size", 10)
            c = s.get("color", 0)
            rgb = (((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255,
                   (c & 255) / 255)
            word, at = "", None
            for ch in s.get("chars", []) + [{"c": " "}]:
                t = ch.get("c", "")
                if t.isspace() or not t:
                    if word:
                        tw = writers.get(rgb)
                        if tw is None:
                            tw = writers[rgb] = fitz.TextWriter(page.rect)
                        tw.append((at[0], at[1] + dy), word + " ",
                                  font=font, fontsize=size)
                    word, at = "", None
                    continue
                if not word:
                    at = ch["origin"]
                word += t
    for rgb, tw in writers.items():
        tw.write_text(page, color=rgb)
