"""Your own stamps (Dec 7: custom stamps, easy to make).

Three kinds, kept in a stamp library in the per-user folder
(settings.DIR/stamps), so they are there for every job - on the web too,
where that folder lives in the browser's own storage:

    picture   a PNG or JPEG: company logo, a seal image, a scanned
              signature. White can be made see-through.
    text      words in a box, with blanks filled in when the stamp is
              placed: {date} {time} {name} {company} {page} {job}
              ("RECEIVED {date} by {name}"), and two that count up by
              themselves each time the stamp is placed (Dec 10): {number}
              (1, 2, 3; {number:3} gives 001) and {letter} (A, B ... Z,
              AA). The stamp keeps where it has got to ("next"), and
              set_next() starts it somewhere else.
    area      a box cut from a drawing (Snapshot > Make a Stamp)

A stamp is placed as a real PDF stamp (a /Stamp annotation with the
picture as its look), through the normal markup op so it can be undone,
moved and shared like any markup. No Qt here.
"""
import base64
import datetime
import json
import logging
import os
import re
import uuid

import fitz

from . import settings

log = logging.getLogger(__name__)

MAX_PICTURE = 2_000_000           # bytes, after conversion to PNG
MAX_SIDE = 1600                   # pixels: bigger pictures are shrunk
BLANKS = (("{date}", "today's date"), ("{time}", "the time"),
          ("{name}", "your name"), ("{company}", "your company"),
          ("{page}", "the page number"), ("{job}", "the job name"),
          ("{number}", "a number that counts up"),
          ("{letter}", "a letter that counts up"))
_COUNTER = re.compile(r"\{(number(?::\d)?|letter)\}", re.I)
MAX_NEXT = 999_999
COLORS = {"Red": "#C0201B", "Blue": "#1E4FB0", "Green": "#1E7A3C",
          "Black": "#202020", "Orange": "#C2570C", "Purple": "#6B3FA0"}
# ready-made text stamps for construction, offered on first use
STARTERS = [
    ("Received", "RECEIVED\n{date}  {time}\n{name}", "Red"),
    ("Reviewed", "REVIEWED\n{date}\n{name}", "Blue"),
    ("Approved as Noted", "APPROVED AS NOTED\n{date}\n{name}", "Green"),
    ("Revise and Resubmit", "REVISE AND RESUBMIT\n{date}\n{name}", "Red"),
    ("For Construction", "ISSUED FOR CONSTRUCTION\n{date}", "Green"),
    ("Not for Construction", "NOT FOR CONSTRUCTION", "Red"),
    ("Void", "VOID", "Red"),
    ("Field Verified", "FIELD VERIFIED\n{date}  {name}", "Blue"),
]


class StampError(ValueError):
    """Said plainly to the person."""


def folder():
    return os.path.join(settings.DIR, "stamps")


def _index_path():
    return os.path.join(folder(), "stamps.json")


def _load():
    try:
        with open(_index_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [s for s in data if isinstance(s, dict) and s.get("id")]
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        log.warning("stamp library unreadable; starting again", exc_info=True)
    return []


def _save(items):
    os.makedirs(folder(), exist_ok=True)
    tmp = _index_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=1)
    os.replace(tmp, _index_path())


def library():
    """[{id, name, kind, text?, color?, file?}] - the starters the first
    time, then whatever the person keeps."""
    items = _load()
    if items is None:
        items = [{"id": uuid.uuid4().hex[:12], "name": n, "kind": "text",
                  "text": t, "color": COLORS[c]} for n, t, c in STARTERS]
        try:
            _save(items)
        except OSError:
            log.debug("couldn't save the starter stamps", exc_info=True)
    return items


def find(stamp_id):
    for s in library():
        if s["id"] == stamp_id:
            return s
    raise StampError("That stamp isn't in the library any more.")


def _name(name, items, skip=None):
    n = re.sub(r"\s+", " ", str(name or "")).strip()[:60]
    if not n:
        raise StampError("Give the stamp a name.")
    if any(s["name"].lower() == n.lower() and s["id"] != skip for s in items):
        raise StampError(f"There's already a stamp called \"{n}\".")
    return n


def _color(c):
    c = COLORS.get(c, c) if isinstance(c, str) else "#C0201B"
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", c or ""):
        raise StampError("Pick a colour for the stamp.")
    return c.upper()


def add_text(name, text, color="Red"):
    items = library()
    t = str(text or "").strip()
    if not t:
        raise StampError("Type the words for the stamp.")
    if len(t) > 300:
        raise StampError("Keep a stamp under 300 letters.")
    s = {"id": uuid.uuid4().hex[:12], "name": _name(name, items),
         "kind": "text", "text": t, "color": _color(color)}
    items.append(s)
    _save(items)
    return s


def _png(data, see_through_white=False):
    """Any picture fitz can read, as PNG bytes no bigger than MAX_SIDE."""
    try:
        pix = fitz.Pixmap(data)
    except Exception as e:                              # noqa: BLE001
        raise StampError("That file isn't a picture QuantiSheet can "
                         "read (use PNG or JPEG).") from e
    if pix.colorspace and pix.colorspace.n not in (1, 3):
        pix = fitz.Pixmap(fitz.csRGB, pix)
    while max(pix.width, pix.height) > MAX_SIDE:
        pix.shrink(1)
    if see_through_white:
        pix = _clear_white(pix)
    out = pix.tobytes("png")
    if len(out) > MAX_PICTURE:
        raise StampError("That picture is too big for a stamp; use one "
                         "under 2 MB.")
    return out


def _clear_white(pix, cutoff=235):
    """White and near-white made see-through (a logo or signature on
    white paper sits on the drawing without a white box)."""
    if pix.alpha:
        base = fitz.Pixmap(pix, 0)
    else:
        base = pix
    if base.colorspace is None or base.colorspace.n != 3:
        base = fitz.Pixmap(fitz.csRGB, base)
    s = base.samples
    n = base.n
    alpha = bytearray(base.width * base.height)
    for i in range(base.width * base.height):
        j = i * n
        if s[j] >= cutoff and s[j + 1] >= cutoff and s[j + 2] >= cutoff:
            alpha[i] = 0
        else:
            alpha[i] = 255
    out = fitz.Pixmap(base, 1)
    out.set_alpha(bytes(alpha))
    return out


def add_picture(name, data, see_through_white=True):
    items = library()
    n = _name(name, items)
    png = _png(data, see_through_white)
    sid = uuid.uuid4().hex[:12]
    os.makedirs(folder(), exist_ok=True)
    fname = sid + ".png"
    with open(os.path.join(folder(), fname), "wb") as f:
        f.write(png)
    s = {"id": sid, "name": n, "kind": "picture", "file": fname}
    items.append(s)
    _save(items)
    return s


def add_area(name, doc, pno, rect, see_through_white=True, dpi=200):
    """A stamp cut from a page: everything inside `rect` (page
    coordinates) as a picture."""
    r = fitz.Rect(rect) & doc[pno].rect
    if r.is_empty or r.width < 4 or r.height < 4:
        raise StampError("Drag a bigger box.")
    pix = doc[pno].get_pixmap(clip=r, dpi=dpi, alpha=False, annots=True)
    return add_picture(name, pix.tobytes("png"), see_through_white)


def rename(stamp_id, name):
    items = library()
    for s in items:
        if s["id"] == stamp_id:
            s["name"] = _name(name, items, skip=stamp_id)
            _save(items)
            return s
    raise StampError("That stamp isn't in the library any more.")


def change_text(stamp_id, text=None, color=None):
    items = library()
    for s in items:
        if s["id"] == stamp_id and s["kind"] == "text":
            if text is not None:
                t = str(text).strip()
                if not t:
                    raise StampError("Type the words for the stamp.")
                s["text"] = t[:300]
            if color is not None:
                s["color"] = _color(color)
            _save(items)
            return s
    raise StampError("Only word stamps can be changed this way.")


def counts(stamp):
    """True for a word stamp with {number} or {letter} in it."""
    return bool(stamp) and stamp.get("kind") == "text" and \
        bool(_COUNTER.search(stamp.get("text") or ""))


def next_number(stamp):
    """The number the stamp will show the next time it is placed."""
    try:
        n = int(stamp.get("next", 1))
    except (TypeError, ValueError):
        n = 1
    return max(1, min(MAX_NEXT, n))


def set_next(stamp_id, n):
    """Start a counting stamp at `n` (a number, or a letter such as "D")."""
    if isinstance(n, str) and re.fullmatch(r"[A-Za-z]{1,2}", n.strip()):
        n = number_of(n.strip())
    try:
        n = int(str(n).strip())
    except (TypeError, ValueError):
        raise StampError("Type a number, or a letter such as D.") from None
    if not 1 <= n <= MAX_NEXT:
        raise StampError(f"Pick a number from 1 to {MAX_NEXT:,}.")
    items = library()
    for s in items:
        if s["id"] == stamp_id:
            if not counts(s):
                raise StampError("This stamp has no {number} or {letter} "
                                 "in its words, so it does not count.")
            s["next"] = n
            _save(items)
            return s
    raise StampError("That stamp isn't in the library any more.")


def _advance(stamp_id):
    """A counting stamp was placed: the next one shows one more."""
    items = library()
    for s in items:
        if s["id"] == stamp_id and counts(s):
            s["next"] = min(MAX_NEXT, next_number(s) + 1)
            try:
                _save(items)
            except OSError:
                log.warning("couldn't save the stamp's count", exc_info=True)
            return s["next"]
    return None


def letters(n):
    """1 -> A, 26 -> Z, 27 -> AA (as spreadsheet columns count)."""
    n, out = max(1, int(n)), ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def number_of(text):
    """A -> 1, Z -> 26, AA -> 27."""
    n = 0
    for ch in str(text).upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def remove(stamp_id):
    items = library()
    keep = [s for s in items if s["id"] != stamp_id]
    gone = [s for s in items if s["id"] == stamp_id]
    for s in gone:
        if s.get("file"):
            try:
                os.remove(os.path.join(folder(), os.path.basename(s["file"])))
            except OSError:
                pass
    _save(keep)
    return bool(gone)


def move(stamp_id, delta):
    """Up (-1) or down (+1) in the list: favourites first."""
    items = library()
    i = next((k for k, s in enumerate(items) if s["id"] == stamp_id), None)
    if i is None:
        return items
    j = max(0, min(len(items) - 1, i + delta))
    items.insert(j, items.pop(i))
    _save(items)
    return items


# ---- filling in and drawing -----------------------------------------------------

def fill(text, name=None, when=None, page=None, job=None, company=None,
         number=1):
    """The words with every blank filled in. `number` is what a counting
    stamp has got to."""
    when = when or datetime.datetime.now()
    vals = {"{date}": when.strftime("%b %d, %Y").replace(" 0", " "),
            "{time}": when.strftime("%I:%M %p").lstrip("0"),
            "{name}": name if name is not None else settings.author(),
            "{company}": company if company is not None else _company(),
            "{page}": str(page) if page is not None else "",
            "{job}": job or ""}
    out = str(text or "")

    def count(m):
        what = m.group(1).lower()
        if what == "letter":
            return letters(number)
        pad = int(what[7:]) if ":" in what else 0
        return str(max(1, int(number))).zfill(pad)
    out = _COUNTER.sub(count, out)
    for k, v in vals.items():
        out = re.sub(re.escape(k), lambda _m, v=v: str(v or ""), out,
                     flags=re.I)
    return out


def _company():
    c = settings.get("company") or {}       # Company details (proposal.py)
    return str(c.get("name", "") or "") if isinstance(c, dict) else ""


def _rgb(hexcolor):
    h = hexcolor.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def text_png(text, color="#C0201B", zoom=4):
    """A word stamp drawn as a picture: bold words in a rounded double
    box, the way a rubber stamp looks. Returns (png bytes, width, height
    in points)."""
    lines = [ln.strip() for ln in str(text).splitlines()] or [""]
    big = 18
    small = 10
    sizes = [big] + [small] * (len(lines) - 1)
    font = fitz.Font("hebo")
    widths = [font.text_length(ln, fontsize=sz) for ln, sz in zip(lines, sizes)]
    w = max(60.0, max(widths) + 24)
    h = sum(sz * 1.25 for sz in sizes) + 16
    tmp = fitz.open()
    pg = tmp.new_page(width=w, height=h)
    rgb = _rgb(color)
    sh = pg.new_shape()
    sh.draw_rect(fitz.Rect(1.5, 1.5, w - 1.5, h - 1.5), radius=0.12)
    sh.finish(color=rgb, width=2.4)
    sh.draw_rect(fitz.Rect(5, 5, w - 5, h - 5), radius=0.1)
    sh.finish(color=rgb, width=0.8)
    sh.commit()
    y = 8
    for ln, sz, lw in zip(lines, sizes, widths):
        y += sz * 1.02
        pg.insert_text(((w - lw) / 2, y), ln, fontname="hebo", fontsize=sz,
                       color=rgb)
        y += sz * 0.23
    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=True)
    return pix.tobytes("png"), w, h


def picture(stamp, **blanks):
    """(png bytes, natural width, height in points) for a library stamp,
    blanks filled in."""
    if stamp.get("kind") == "text":
        blanks.setdefault("number", next_number(stamp))
        return text_png(fill(stamp.get("text", ""), **blanks),
                        stamp.get("color") or "#C0201B")
    path = os.path.join(folder(), os.path.basename(stamp.get("file") or ""))
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise StampError("The picture for this stamp is missing.") from e
    pix = fitz.Pixmap(data)
    # pictures come in at about 150 dpi: a 300 px logo is 2 inches
    scale = 72 / 150
    w, h = pix.width * scale, pix.height * scale
    if w > 216:                       # no wider than 3 inches to start
        h, w = h * 216 / w, 216
    return data, w, h


def fit_rect(rect, w, h, rotation=0):
    """Where the stamp goes: in the box dragged (keeping its shape), or,
    for a click (a tiny box), at its natural size centred on the click.
    On a page shown turned 90 or 270 degrees the box is in the PDF's own
    (unturned) coordinates, so the stamp's width and height swap."""
    if int(rotation or 0) % 180:
        w, h = h, w
    r = fitz.Rect(rect).normalize()
    if r.width < 8 or r.height < 8:
        c = (r.tl + r.br) / 2
        return fitz.Rect(c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2)
    s = min(r.width / w, r.height / h)
    c = (r.tl + r.br) / 2
    return fitz.Rect(c.x - w * s / 2, c.y - h * s / 2,
                     c.x + w * s / 2, c.y + h * s / 2)


def payload(stamp, rect, rotation=0, **blanks):
    """The markup op payload that places `stamp` in `rect`: a standard
    stamp ({"standard": n, "name": ...}) or one from the library."""
    if "standard" in stamp:
        return {"rect": list(fitz.Rect(rect).normalize()),
                "stamp": int(stamp["standard"]), "subject": stamp["name"]}
    counting = counts(stamp)
    if counting:
        # the library's own copy says where the count has got to (the one
        # passed in may be an older copy, kept for "keep using this stamp")
        try:
            stamp = find(stamp["id"])
        except StampError:
            pass
    png, w, h = picture(stamp, **blanks)
    r = fit_rect(rect, w, h, rotation)
    if counting:
        _advance(stamp["id"])
    return {"rect": list(r), "image": base64.b64encode(png).decode("ascii"),
            "subject": stamp["name"][:100]}


def place(doc, pno, rect, stamp, author=None, **blanks):
    """Put a stamp on a page (the web version and tests; the desktop goes
    through the page view so it can be undone). Returns True."""
    from . import annotate
    blanks.setdefault("page", pno + 1)
    if author is not None:
        blanks.setdefault("name", author)
    p = payload(stamp, rect, rotation=doc[pno].rotation, **blanks)
    if author:
        p["author"] = author
    return annotate.apply_op(doc, annotate.new_op("add_stamp", pno, **p))


def standard():
    """The 14 standard stamps as library-like entries."""
    from .acrobat import STAMPS
    return [{"id": f"std-{n}", "name": name, "kind": "standard",
             "standard": n} for name, n in STAMPS]


def preview_png(stamp, height=48):
    """A small picture of a stamp for a list."""
    if stamp.get("kind") == "standard":
        png, _w, _h = text_png(stamp["name"].upper(), "#C0201B", zoom=2)
        return png
    png, _w, _h = picture(stamp, name=settings.author())
    return png
