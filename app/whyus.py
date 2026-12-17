"""Why Us (Dec 11): the part of a proposal that isn't the price - what
makes this company the one to hire. Written once, reused on every
proposal:

    intro            a paragraph about the company
    certifications   one per line (licenses, MBE / WBE, safety, factory
                     certifications)
    awards           one per line
    quotes           what customers said: [{"text", "who"}]
    projects         work like this job: [{"id", "name", "description",
                     "photo"}] - the photo is a file kept in the settings
                     folder (whyus/), shrunk to a size that prints well

and, per job (in the proposal's own details): "why_us" - a few lines for
this client, from what they said mattered in the meeting (Bid Board >
Client Meeting) - and "show_whyus" (on unless switched off).

The profile is the setting "whyus"; the photos are files so the settings
file stays small. Pure Python and PyMuPDF, no Qt: the same code draws the
page on Windows, Mac, Linux and in the web build.
"""
import logging
import os
import re
import uuid

import fitz

from . import settings

log = logging.getLogger(__name__)

KEY = "whyus"
PHOTO_DIR = "whyus"
MAX_PHOTO = 1400             # longest side kept, pixels
MAX_QUOTES, MAX_PROJECTS = 12, 12
PHOTO_W, PHOTO_H = 150, 104  # a project photo on the page, points
TEXT = ("intro", "certifications", "awards")


def photo_dir():
    return os.path.join(settings.DIR, PHOTO_DIR)


def photo_path(name):
    """The stored photo file for a project's "photo", or "" when it has
    none (or the file is gone)."""
    name = os.path.basename(str(name or ""))
    if not name:
        return ""
    p = os.path.join(photo_dir(), name)
    return p if os.path.isfile(p) else ""


def _t(v, most=4000):
    return str(v or "").replace("\r\n", "\n").strip()[:most]


def clean(p):
    """A profile with known fields and fixed types."""
    p = p if isinstance(p, dict) else {}
    out = {k: _t(p.get(k)) for k in TEXT}
    out["quotes"] = []
    for q in (p.get("quotes") or [])[:MAX_QUOTES]:
        if isinstance(q, dict) and _t(q.get("text")):
            out["quotes"].append({"text": _t(q.get("text"), 1200),
                                  "who": _t(q.get("who"), 200)})
    out["projects"] = []
    for x in (p.get("projects") or [])[:MAX_PROJECTS]:
        if not isinstance(x, dict):
            continue
        name, desc = _t(x.get("name"), 200), _t(x.get("description"), 1200)
        photo = os.path.basename(str(x.get("photo") or ""))
        if not (name or desc or photo):
            continue
        pid = re.sub(r"[^a-z0-9]", "", str(x.get("id") or "").lower())[:16]
        out["projects"].append({"id": pid or uuid.uuid4().hex[:10],
                                "name": name, "description": desc,
                                "photo": photo})
    return out


def profile():
    return clean(settings.get(KEY) or {})


def save_profile(p):
    """Keep the profile; photos no project uses any more are removed."""
    p = clean(p)
    settings.set(KEY, p)
    used = {x["photo"] for x in p["projects"] if x["photo"]}
    try:
        for name in os.listdir(photo_dir()):
            if name not in used:
                os.remove(os.path.join(photo_dir(), name))
    except OSError:
        pass
    return p


def has_content(p=None):
    p = profile() if p is None else p
    return bool(any(p.get(k) for k in TEXT) or p.get("quotes") or
                p.get("projects"))


def store_photo(source):
    """Keep a photo (a file path or the image's bytes) in the settings
    folder, shrunk to MAX_PHOTO on its longest side; returns the stored
    file's name for a project's "photo". ValueError when it isn't a
    picture."""
    try:
        pix = fitz.Pixmap(source) if isinstance(source, str) else \
            fitz.Pixmap(bytes(source))
        if pix.alpha or pix.colorspace is None or pix.colorspace.n != 3:
            pix = fitz.Pixmap(fitz.csRGB, pix, 0) if pix.colorspace \
                is not None and not pix.alpha else _flatten(pix)
        while max(pix.width, pix.height) > MAX_PHOTO:
            if max(pix.width, pix.height) >= 2 * MAX_PHOTO:
                pix.shrink(1)                 # halves, in place
            else:
                k = MAX_PHOTO / max(pix.width, pix.height)
                pix = fitz.Pixmap(pix, max(1, int(pix.width * k)),
                                  max(1, int(pix.height * k)), None)
        data = pix.tobytes("jpeg", jpg_quality=85)
    except Exception as e:                                # noqa: BLE001
        raise ValueError("That file isn't a picture QuantiSheet can read "
                         "(use a JPG or PNG).") from e
    os.makedirs(photo_dir(), exist_ok=True)
    name = uuid.uuid4().hex[:12] + ".jpg"
    with open(os.path.join(photo_dir(), name), "wb") as f:
        f.write(data)
    return name


def _flatten(pix):
    """A picture with transparency on white, as RGB."""
    if pix.colorspace is None or pix.colorspace.n != 3:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    if not pix.alpha:
        return pix
    flat = fitz.Pixmap(fitz.csRGB, pix.irect, False)
    flat.clear_with(255)
    page_doc = fitz.open()
    try:
        pg = page_doc.new_page(width=pix.width, height=pix.height)
        pg.insert_image(pg.rect, pixmap=pix)
        return pg.get_pixmap(alpha=False)
    finally:
        page_doc.close()


def wanted(data, prof=None):
    """Does this proposal get the section? On unless the job switched it
    off - and only when there is something to say."""
    if not (data or {}).get("show_whyus", True):
        return False
    return has_content(prof) or bool(_t((data or {}).get("why_us")))


def _lines(text):
    return [ln.strip() for ln in str(text or "").split("\n") if ln.strip()]


def draw(w, data, comp=None, prof=None):
    """Draw the section with the proposal's writer (proposal._Writer);
    returns True when anything was drawn."""
    from . import proposal as P
    prof = profile() if prof is None else clean(prof)
    if not wanted(data, prof):
        return False
    name = _t((comp or {}).get("name"), 80)
    w.heading(f"Why {name}" if name else "Why Us")
    mine = _t((data or {}).get("why_us"))
    if mine:
        w.para(mine, 10)
        w.y += 3
    if prof["intro"]:
        w.para(prof["intro"], 10)
        w.y += 3

    def sub(title):
        w.need(34)
        w.y += 15
        w.text(P.LEFT, w.y, title, 10, "hebo")
        w.y += 3

    def bullets(items):
        for it in items:
            lines = P._wrap(it, P.RIGHT - P.LEFT - 16, 10)
            w.need(13 * len(lines))
            w.page.draw_circle((P.LEFT + 4, w.y + 9.5), 1.6, color=P.INK,
                               fill=P.INK)
            for part in lines:
                w.y += 13
                w.text(P.LEFT + 14, w.y - 2.5, part, 10)
            w.y += 1
    for title, key in (("Certifications and licenses", "certifications"),
                       ("Awards", "awards")):
        items = _lines(prof[key])
        if items:
            sub(title)
            bullets(items)
    if prof["quotes"]:
        sub("What our customers say")
        for q in prof["quotes"]:
            lines = P._wrap('"' + q["text"].strip('"“” ') + '"',
                            P.RIGHT - P.LEFT - 24, 10, "heit")
            h = 13 * len(lines) + (12 if q["who"] else 0) + 8
            w.need(h)
            top = w.y + 4
            for part in lines:
                w.y += 13
                w.text(P.LEFT + 14, w.y - 2.5, part, 10, "heit")
            if q["who"]:
                w.y += 12
                w.text(P.LEFT + 14, w.y - 2.5, "- " + q["who"], 8.5,
                       color=P.GREY)
            w.page.draw_line((P.LEFT + 4, top), (P.LEFT + 4, w.y + 1),
                             color=P.NAVY, width=1.6)
            w.y += 8
    if prof["projects"]:
        sub("Work like this")
        w.y += 4
        for x in prof["projects"]:
            _project(w, P, x)
    return True


def _project(w, P, x):
    """One past project: its photo on the left, the name and description
    beside it (or the words across the page when it has no photo)."""
    path = photo_path(x["photo"])
    tx = P.LEFT + (PHOTO_W + 14 if path else 0)
    lines = P._wrap(x["description"], P.RIGHT - tx, 9.5) \
        if x["description"] else []
    text_h = (15 if x["name"] else 0) + 12.5 * len(lines)
    h = max(text_h, PHOTO_H if path else 0) + 12
    w.need(h)
    top = w.y
    if path:
        try:
            pix = fitz.Pixmap(path)
            iw, ih = max(1, pix.width), max(1, pix.height)
            pix = None
            k = min(PHOTO_W / iw, PHOTO_H / ih)
            r = fitz.Rect(P.LEFT, top, P.LEFT + iw * k, top + ih * k)
            w.page.insert_image(r, filename=path, keep_proportion=True)
        except Exception:                                 # noqa: BLE001
            log.warning("project photo left off: %s", path, exc_info=True)
    y = top
    if x["name"]:
        y += 11
        w.text(tx, y, x["name"], 10.5, "hebo")
        y += 4
    for part in lines:
        y += 12.5
        w.text(tx, y - 2.5, part, 9.5)
    w.y = top + h
