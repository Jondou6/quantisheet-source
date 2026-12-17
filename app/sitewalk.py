"""Site Walk: 360-degree photos pinned to the plan (Dec 12).

Take a 360 photo where you stand (any 360 camera that saves an
equirectangular JPEG - Insta360, Ricoh Theta, GoPro Max, a phone's
panorama mode set to 360 - or a plain photo), drop it on the plan at
that spot, and it is kept in the job PDF with the date it was taken.
Walk the job again next week and drop the new 360 on the same spot: the
spot keeps every walk, so you can step back through them and see the
work go in (and what got covered up).

Stored inside the PDF (nothing is uploaded):
* the photos as embedded files (fieldpins.put_media, "qs_media_<sha>"),
  kept at up to SIDE pixels wide (a 5.7K 360 camera's picture becomes
  about 1.5 MB);
* the list in "quantisheet_sitewalk.json": shots, each
  {"id": "V-001", "page", "pt": [x, y], "sha", "w", "h", "is360",
   "taken", "walk", "caption", "by", "at", "ref", "spot"};
* a blue pin on the plan for each spot (one pin per spot, however many
  walks), labelled "360 V-001 · 3 walks · Dec 12, 2026".

A spot is shots on the same page within SPOT_RADIUS points of each
other (about a third of an inch on paper): drop the next walk's photo on
the old pin and it joins that spot.
"""
import datetime as _dt
import json
import logging
import math
import re

from . import annotate, embfiles, fieldpins

log = logging.getLogger(__name__)

FILE = "quantisheet_sitewalk.json"
SIDE = 6144                  # 360 photos: long side kept (6K holds detail)
PLAIN_SIDE = 2400            # an ordinary photo on the walk
SPOT_RADIUS = 24.0
PIN_COLOR = (0.08, 0.42, 0.85)
PIN_SUBJECT = "360 Photo"
MAX_IN = 80 * 1024 * 1024


class SiteWalkError(ValueError):
    pass


def _now():
    return _dt.datetime.now().isoformat(timespec="minutes")


def _today():
    return _dt.date.today().isoformat()


def blank():
    return {"shots": [], "counter": 0}


def read(doc):
    data = blank()
    try:
        if FILE in embfiles.names(doc):
            saved = json.loads(bytes(embfiles.get(doc, FILE)).decode("utf-8"))
            if isinstance(saved, dict):
                data.update(saved)
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the site walk", exc_info=True)
    return data


def write(doc, data):
    embfiles.put(doc, FILE, json.dumps(data).encode("utf-8"),
                 "QuantiSheet site walk (360 photos)")


def shots(doc):
    return list(read(doc)["shots"])


# ---- is it a 360 photo? -----------------------------------------------------------

def is_360(data, w=None, h=None):
    """True for an equirectangular 360 photo: the camera's XMP says so
    (GPano ProjectionType), or the picture is twice as wide as it is
    tall and big enough to be one."""
    head = data[:512 * 1024]
    if re.search(rb"ProjectionType(?:>|=\")\s*equirectangular", head):
        return True
    if w is None or h is None:
        try:
            import fitz
            pix = fitz.Pixmap(data)
            w, h = pix.width, pix.height
        except Exception:                                 # noqa: BLE001
            return False
    return bool(h) and w >= 2000 and 1.95 <= w / float(h) <= 2.05


def _dims(data):
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except ImportError:
        pass
    except Exception:                                     # noqa: BLE001
        return None
    import fitz
    try:
        pix = fitz.Pixmap(data)
        return pix.width, pix.height
    except Exception:                                     # noqa: BLE001
        return None


# ---- spots -------------------------------------------------------------------

def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def spot_at(doc, page, pt, data=None):
    """The spot id of an earlier shot on `page` within SPOT_RADIUS of
    `pt`, or None."""
    data = data or read(doc)
    best, bd = None, SPOT_RADIUS
    for s in data["shots"]:
        if s.get("page") != page:
            continue
        d = _dist(s["pt"], pt)
        if d <= bd:
            best, bd = s.get("spot") or s["id"], d
    return best


def spots(doc, page=None):
    """[{"spot", "page", "pt", "shots": [... oldest first], "ref"}] in
    order of the spot's first shot."""
    out = {}
    for s in read(doc)["shots"]:
        if page is not None and s.get("page") != page:
            continue
        k = s.get("spot") or s["id"]
        sp = out.setdefault(k, {"spot": k, "page": s["page"],
                                "pt": s["pt"], "shots": [], "ref": None})
        sp["shots"].append(s)
        if s.get("ref"):
            sp["ref"] = s["ref"]
    for sp in out.values():
        sp["shots"].sort(key=lambda s: (when(s), s["id"]))
    return sorted(out.values(), key=lambda sp: sp["spot"])


def when(s):
    """The day a shot shows: when the camera took it, else its walk."""
    return s.get("taken") or s.get("walk") or s.get("at") or ""


def _fmt_day(iso):
    try:
        d = _dt.date.fromisoformat(str(iso)[:10])
        return d.strftime("%b %d, %Y").replace(" 0", " ")
    except ValueError:
        return str(iso or "")


def pin_text(sp):
    sh = sp["shots"]
    last = sh[-1] if sh else {}
    n = len(sh)
    cap = next((s.get("caption") for s in reversed(sh) if s.get("caption")),
               "")
    bits = [f"360 {sp['spot']}"]
    if cap:
        bits.append(cap)
    bits.append(f"{n} walk" + ("s" if n != 1 else ""))
    if last:
        bits.append("last " + _fmt_day(when(last)))
    return " · ".join(bits)


def pin_payload(sp, pt=None):
    p = pt or sp["pt"]
    return {"pt": [float(p[0]), float(p[1])], "text": pin_text(sp),
            "subject": f"{PIN_SUBJECT} {sp['spot']}",
            "color": list(PIN_COLOR)}


def is_pin(annot):
    subj = (annot.info or {}).get("subject") or ""
    return subj.startswith(PIN_SUBJECT + " ")


def spot_for_annot(doc, pno, annot):
    """The spot a 360 pin is, or None."""
    ref = annotate.ref(annot)
    subj = (annot.info or {}).get("subject") or ""
    want = subj[len(PIN_SUBJECT) + 1:].strip() if is_pin(annot) else None
    for sp in spots(doc, pno):
        if sp.get("ref") == ref or (want and sp["spot"] == want):
            return sp
    return None


def _relabel(doc, spot_id):
    for sp in spots(doc):
        if sp["spot"] != spot_id or not sp.get("ref"):
            continue
        try:
            annotate.apply_op(doc, annotate.new_op(
                "set_annot", sp["page"], **sp["ref"], note=pin_text(sp)))
        except Exception:                                 # noqa: BLE001
            log.warning("360 pin label not updated", exc_info=True)


# ---- adding -----------------------------------------------------------------

def prepare(data, name=""):
    """Read one photo for the walk: (stored bytes, info). Raises
    SiteWalkError for something that isn't a photo."""
    data = fieldpins._bytes(data)
    if not data:
        raise SiteWalkError("That photo is empty.")
    if len(data) > MAX_IN:
        raise SiteWalkError("That photo is too big (over 80 MB).")
    if fieldpins.image_mime(data) not in ("image/jpeg", "image/png",
                                          "image/heic", "image/webp"):
        raise SiteWalkError("That isn't a photo (JPEG or PNG).")
    dims = _dims(data)
    if not dims:
        raise SiteWalkError("That photo couldn't be read.")
    pano = is_360(data, *dims)
    taken = fieldpins.photo_taken(data)
    try:
        small, mime, w, h = fieldpins.shrink_photo(
            data, SIDE if pano else PLAIN_SIDE, 85)
    except fieldpins.FieldPinError as e:
        raise SiteWalkError(str(e))
    return small, {"w": w, "h": h, "is360": bool(pano), "mime": mime,
                   "taken": taken, "name": str(name or "")[:120]}


def add(doc, page, pt, data, name="", caption="", walk=None, by=None,
        pin=True, spot=None):
    """Put one photo on the walk at page point `pt` (unrotated) on page
    `page`. It joins the spot already there (within SPOT_RADIUS), else
    starts a new spot with its own pin (pin=False: the caller drops the
    pin, e.g. the desktop through its viewer for Undo, then calls
    set_ref). Returns the shot."""
    pno = int(page)
    if not 0 <= pno < doc.page_count:
        raise SiteWalkError("No such page.")
    r = doc[pno].rect
    x = min(max(float(pt[0]), r.x0 + 2), r.x1 - 22)
    y = min(max(float(pt[1]), r.y0 + 2), r.y1 - 22)
    small, info = prepare(data, name)
    sha = fieldpins.put_media(doc, small, "QuantiSheet 360 photo")
    d = read(doc)
    d["counter"] = int(d.get("counter") or 0) + 1
    sid = f"V-{d['counter']:03d}"
    at = spot or spot_at(doc, pno, (x, y), d)
    if at:
        # a spot whose photos were all removed (another window, or a stale
        # list) takes the clicked point instead (Dec 12 audit)
        first = next((s for s in d["shots"] if (s.get("spot") or s["id"])
                      == at), None)
        if first is None:
            at = None
        else:
            x, y = first["pt"]
    try:
        from . import settings
        who = by or settings.author() or ""
    except Exception:                                     # noqa: BLE001
        who = by or ""
    shot = dict(info, id=sid, page=pno, pt=[x, y], sha=sha,
                walk=str(walk or (info["taken"] or _today())[:10]),
                caption=str(caption or "")[:200], by=who, at=_now(),
                spot=at or sid, ref=None)
    d["shots"].append(shot)
    write(doc, d)
    if at:
        _relabel(doc, at)
    elif pin:
        sp = next(s for s in spots(doc, pno) if s["spot"] == sid)
        op = annotate.new_op("add_note", pno, **pin_payload(sp))
        annotate.apply_op(doc, op, fresh=True)
        set_ref(doc, sid, {"target": op["id"]})
    return get(doc, sid)


def set_ref(doc, spot_id, ref):
    d = read(doc)
    for s in d["shots"]:
        if (s.get("spot") or s["id"]) == spot_id:
            s["ref"] = dict(ref) if ref else None
    write(doc, d)


def get(doc, sid):
    for s in read(doc)["shots"]:
        if s["id"] == sid:
            return s
    raise KeyError(sid)


def photo(doc, sid):
    """The stored photo's bytes."""
    return fieldpins.get_media(doc, get(doc, sid)["sha"])


def update(doc, sid, caption=None, walk=None, taken=None):
    d = read(doc)
    s = next((s for s in d["shots"] if s["id"] == sid), None)
    if s is None:
        raise KeyError(sid)
    if caption is not None:
        s["caption"] = str(caption)[:200]
    if walk is not None:
        s["walk"] = str(walk)[:10]
    if taken is not None:
        s["taken"] = str(taken)[:16]
    write(doc, d)
    _relabel(doc, s.get("spot") or sid)
    return s


def remove(doc, sid):
    """Take one photo off the walk. The last photo of a spot takes its
    pin with it."""
    d = read(doc)
    s = next((s for s in d["shots"] if s["id"] == sid), None)
    if s is None:
        raise KeyError(sid)
    spot = s.get("spot") or sid
    d["shots"] = [x for x in d["shots"] if x["id"] != sid]
    left = [x for x in d["shots"] if (x.get("spot") or x["id"]) == spot]
    ref = s.get("ref")
    if left and spot == sid:                 # the spot keeps its old name
        for x in left:
            x["spot"] = spot
    write(doc, d)
    if left:
        _relabel(doc, spot)
    elif ref:
        try:
            annotate.apply_op(doc, annotate.new_op("delete_annot", s["page"],
                                                   **ref))
        except Exception:                                 # noqa: BLE001
            log.warning("360 pin not removed", exc_info=True)
    fieldpins.prune(doc)
    return True


def walks(doc):
    """{walk date: number of photos}, newest first."""
    out = {}
    for s in read(doc)["shots"]:
        out[s.get("walk") or ""] = out.get(s.get("walk") or "", 0) + 1
    return dict(sorted(out.items(), reverse=True))


def shot_out(s, names=None):
    """A shot as the web's viewer and lists take it (no bytes)."""
    return {k: s.get(k) for k in ("id", "page", "pt", "sha", "w", "h",
                                  "is360", "taken", "walk", "caption",
                                  "by", "spot")} | \
        {"sheet": (names or {}).get(s.get("page"), ""),
         "day": _fmt_day(when(s))}


def report_pdf(doc, path, project="", page_size=(792, 612)):
    """A Site Walk report: one page per spot with each walk's photo (as
    taken: a 360 photo shows flat, the whole way round), its date and
    caption, and where it is on the plan."""
    import fitz
    from .qa import _sheet_names
    names = _sheet_names(doc)
    out = fitz.open()
    W, H = page_size
    for sp in spots(doc):
        sheet = names.get(sp["page"]) or f"page {sp['page'] + 1}"
        for s in sp["shots"]:
            pg = out.new_page(width=W, height=H)
            pg.insert_text((36, 40), f"{project + ' - ' if project else ''}"
                           f"Site Walk {sp['spot']}", fontsize=14,
                           fontname="helv")
            pg.insert_text((36, 58), f"{sheet} · {_fmt_day(when(s))}"
                           f"{' · ' + s['caption'] if s.get('caption') else ''}"
                           f"{' · 360 photo' if s.get('is360') else ''}",
                           fontsize=10, fontname="helv",
                           color=(0.3, 0.3, 0.3))
            try:
                img = fieldpins.get_media(doc, s["sha"])
                w, h = float(s.get("w") or 2), float(s.get("h") or 1)
                avail = fitz.Rect(36, 70, W - 36, H - 150)
                k = min(avail.width / w, avail.height / h)
                r = fitz.Rect(avail.x0, avail.y0, avail.x0 + w * k,
                              avail.y0 + h * k)
                pg.insert_image(r, stream=img)
            except Exception:                             # noqa: BLE001
                log.warning("photo %s not in the report", s["id"],
                            exc_info=True)
            # where: the plan around the spot
            try:
                src = doc[sp["page"]]
                x, y = sp["pt"]
                pr = src.rect
                clip = fitz.Rect(x - 160, y - 60, x + 160, y + 60) & pr
                # pt is unrotated; the clip wants the page as displayed
                if src.rotation:
                    p0 = fitz.Point(x, y) * src.rotation_matrix
                    clip = fitz.Rect(p0.x - 160, p0.y - 60, p0.x + 160,
                                     p0.y + 60) & pr
                box = fitz.Rect(36, H - 140, 36 + 300, H - 28)
                pg.show_pdf_page(box, doc, sp["page"], clip=clip)
                pg.draw_rect(box, color=(0.6, 0.6, 0.6), width=0.5)
                c = fitz.Point(box.x0 + box.width / 2, box.y0 +
                               box.height / 2)
                pg.draw_circle(c, 5, color=PIN_COLOR, fill=PIN_COLOR)
            except Exception:                             # noqa: BLE001
                log.debug("plan clip not drawn", exc_info=True)
    if not out.page_count:
        raise SiteWalkError("There are no Site Walk photos in this PDF yet.")
    out.save(path, garbage=1, deflate=True)
    out.close()
    return path
