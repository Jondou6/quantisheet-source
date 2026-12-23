"""Field pins: photos and voice notes on punch items, dropped on the plan
from a phone or a computer (Dec 12).

A punch item (app/qa.py, inside the job PDF) can carry:

* photos   - [{"sha", "name", "mime", "w", "h", "taken", "at", "by"}]
* voice    - [{"sha", "mime", "secs", "text", "at", "by"}] (voice notes;
             "text" is what was typed or dictated with it, if anything)
* model    - {"file", "guid", "name", "storey"}: the element of an IFC
             model the item was raised on (3D model takeoff), if any

The bytes of each photo and voice note live in the PDF as embedded files
named "qs_media_<sha256>" (app/embfiles.py), so the PDF carries the whole
punch list - on the desktop, on the web and inside the iPhone, iPad and
Android apps alike - and nothing is uploaded anywhere.

Photos are kept at up to PHOTO_SIDE pixels on the long side (a phone's
12-megapixel picture becomes about 400 KB) so a long punch list doesn't
make the drawing set unwieldy. Voice notes are kept as recorded (the
phone's own format: AAC in .m4a from an iPhone, Opus in .webm from
Android and Chrome; desktop recordings are .m4a) up to MAX_VOICE bytes.
"""
import base64
import datetime as _dt
import hashlib
import io
import logging
import re

from . import embfiles

log = logging.getLogger(__name__)

PREFIX = "qs_media_"
PHOTO_SIDE = 2400
PHOTO_QUALITY = 82
MAX_PHOTO_IN = 40 * 1024 * 1024
MAX_VOICE = 6 * 1024 * 1024          # about 6 minutes of phone speech
MAX_PHOTOS = 24                      # per item
MAX_VOICE_NOTES = 8
AUDIO_EXT = {"audio/mp4": ".m4a", "audio/webm": ".webm", "audio/ogg": ".ogg",
             "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/aac": ".aac"}


class FieldPinError(ValueError):
    pass


def _now():
    return _dt.datetime.now().isoformat(timespec="minutes")


def _who():
    try:
        from . import settings
        return settings.author() or ""
    except Exception:                                     # noqa: BLE001
        return ""


def _bytes(data):
    """Bytes from bytes, a base64 string or a data: URL (the web sends
    those)."""
    if isinstance(data, (bytes, bytearray, memoryview)):
        return bytes(data)
    if isinstance(data, str):
        s = data.split(",", 1)[1] if data.startswith("data:") else data
        try:
            return base64.b64decode(s, validate=False)
        except Exception:                                 # noqa: BLE001
            raise FieldPinError("That file couldn't be read.")
    if hasattr(data, "to_py"):                            # a Pyodide buffer
        return bytes(data.to_py())
    raise FieldPinError("That file couldn't be read.")


# ---- what a file is -----------------------------------------------------------

def image_mime(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftyphevc"):
        return "image/heic"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return ""


def audio_mime(data, hint=""):
    """The voice note's format from its first bytes (the browser's own
    label is only a hint: Safari says audio/mp4, Chrome audio/webm)."""
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm"
    if data[:4] == b"OggS":
        return "audio/ogg"
    if data[4:8] == b"ftyp":
        return "audio/mp4"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3",
                                          b"\xff\xf2"):
        return "audio/mpeg"
    if data[:2] in (b"\xff\xf1", b"\xff\xf9"):
        return "audio/aac"
    h = str(hint or "").split(";")[0].strip().lower()
    return h if h in AUDIO_EXT else ""


def photo_taken(data):
    """When the photo was taken (EXIF DateTimeOriginal), as
    "2026-12-12T09:41", or ""."""
    m = re.search(rb"(\d{4}):(\d\d):(\d\d)[ T](\d\d):(\d\d):\d\d",
                  data[:256 * 1024])
    if not m:
        return ""
    try:
        y, mo, d, h, mi = (int(x) for x in m.groups())
        return _dt.datetime(y, mo, d, h, mi).isoformat(timespec="minutes")
    except ValueError:
        return ""


def shrink_photo(data, side=PHOTO_SIDE, quality=PHOTO_QUALITY):
    """(jpeg or png bytes, mime, width, height): the photo turned upright
    (its EXIF orientation) and at most `side` pixels on the long side.
    Pillow where it is installed (the desktop), else PyMuPDF (the web,
    where the browser has already turned and shrunk it)."""
    mime = image_mime(data)
    if mime == "image/heic":
        raise FieldPinError("That photo is in Apple's HEIC format. On a "
                            "computer, save it as JPEG first (an iPhone "
                            "sends JPEG when you pick it here).")
    try:
        from PIL import Image, ImageOps
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)
        if max(im.size) > side:
            im.thumbnail((side, side), Image.LANCZOS)
        out = io.BytesIO()
        if im.mode in ("RGBA", "LA", "P") and mime == "image/png":
            im.save(out, "PNG", optimize=True)
            return out.getvalue(), "image/png", im.width, im.height
        im.convert("RGB").save(out, "JPEG", quality=quality,
                               optimize=True)
        return out.getvalue(), "image/jpeg", im.width, im.height
    except ImportError:
        pass
    except Exception as e:                                # noqa: BLE001
        raise FieldPinError(f"That picture couldn't be read ({e}).")
    import fitz
    try:
        pix = fitz.Pixmap(data)
    except Exception as e:                                # noqa: BLE001
        raise FieldPinError(f"That picture couldn't be read ({e}).")
    if pix.alpha or pix.n > 3:
        pix = fitz.Pixmap(fitz.csRGB, pix, 0)
    w, h = pix.width, pix.height
    if max(w, h) > side:
        k = side / float(max(w, h))
        pix = fitz.Pixmap(pix, max(1, int(w * k)), max(1, int(h * k)), None)
    elif mime == "image/jpeg":
        return data, mime, w, h               # already small: as taken
    return pix.tobytes("jpeg", jpg_quality=quality), "image/jpeg", \
        pix.width, pix.height


# ---- the bytes, inside the PDF ----------------------------------------------------

def put_media(doc, data, what="QuantiSheet field photo"):
    sha = hashlib.sha256(data).hexdigest()
    name = PREFIX + sha
    if name not in embfiles.names(doc):
        embfiles.put(doc, name, data, what)
    return sha


def get_media(doc, sha):
    if not re.fullmatch(r"[0-9a-f]{64}", str(sha or "")):
        raise FieldPinError("No such photo or voice note.")
    try:
        return bytes(embfiles.get(doc, PREFIX + sha))
    except Exception:                                     # noqa: BLE001
        raise FieldPinError("That photo or voice note isn't in this PDF.")


def media_names(doc):
    return [n for n in embfiles.names(doc) if n.startswith(PREFIX)]


def used_media(doc):
    """Every media sha a punch item, a 360 photo or a daily log (Dec 22)
    still points at."""
    from . import qa
    used = set()
    data = qa.read(doc)
    for p in data["punch"]:
        for x in (p.get("photos") or []) + (p.get("voice") or []):
            used.add(x.get("sha"))
        for r in p.get("replies") or []:
            for x in r.get("photos") or []:
                used.add(x.get("sha"))
    try:
        from . import sitewalk
        for s in sitewalk.shots(doc):
            used.add(s.get("sha"))
    except Exception:                                     # noqa: BLE001
        log.debug("360 photos not read", exc_info=True)
    try:
        from . import fielddaily
        used |= fielddaily.media_shas(doc)
    except Exception:                                     # noqa: BLE001
        log.debug("daily logs not read", exc_info=True)
    return used


def prune(doc):
    """Take out photos and voice notes nothing points at any more."""
    used = used_media(doc)
    n = 0
    for name in media_names(doc):
        if name[len(PREFIX):] not in used:
            try:
                embfiles.delete(doc, name)
                n += 1
            except Exception:                             # noqa: BLE001
                log.warning("could not remove %s", name, exc_info=True)
    return n


# ---- photos and voice notes on a punch item ------------------------------------------

def photo_ref(doc, data, name="", by=None):
    """Store one photo; its reference for an item."""
    data = _bytes(data)
    if not data:
        raise FieldPinError("That photo is empty.")
    if len(data) > MAX_PHOTO_IN:
        raise FieldPinError("That photo is too big (over 40 MB).")
    taken = photo_taken(data)
    small, mime, w, h = shrink_photo(data)
    sha = put_media(doc, small, "QuantiSheet field photo")
    return {"sha": sha, "name": str(name or "photo.jpg")[:120], "mime": mime,
            "w": w, "h": h, "taken": taken, "at": _now(),
            "by": by or _who()}


def voice_ref(doc, data, mime="", secs=0, text="", by=None):
    data = _bytes(data)
    if not data:
        raise FieldPinError("That voice note is empty.")
    if len(data) > MAX_VOICE:
        raise FieldPinError("That voice note is too long (keep it under "
                            "about five minutes).")
    m = audio_mime(data, mime)
    if not m:
        raise FieldPinError("That isn't a sound file QuantiSheet can keep "
                            "(m4a, webm, ogg, mp3 or wav).")
    sha = put_media(doc, data, "QuantiSheet voice note")
    try:
        secs = round(max(0.0, float(secs or 0)), 1)
    except (TypeError, ValueError):
        secs = 0
    return {"sha": sha, "mime": m, "secs": secs,
            "text": str(text or "")[:2000], "at": _now(), "by": by or _who()}


def _item(data, pid):
    from . import qa
    return qa._punch(data, pid)


def attach_photo(doc, pid, data, name="", by=None):
    from . import qa
    ref = photo_ref(doc, data, name, by)
    d = qa.read(doc)
    p = _item(d, pid)
    have = p.setdefault("photos", [])
    if len(have) >= MAX_PHOTOS:
        raise FieldPinError(f"{pid} already has {MAX_PHOTOS} photos.")
    if not any(x.get("sha") == ref["sha"] for x in have):
        have.append(ref)
        qa._hist(p, "photo added", by=by)
    qa.write(doc, d)
    qa._recolor(doc, p)
    return ref


def attach_voice(doc, pid, data, mime="", secs=0, text="", by=None):
    from . import qa
    ref = voice_ref(doc, data, mime, secs, text, by)
    d = qa.read(doc)
    p = _item(d, pid)
    have = p.setdefault("voice", [])
    if len(have) >= MAX_VOICE_NOTES:
        raise FieldPinError(f"{pid} already has {MAX_VOICE_NOTES} voice "
                            "notes.")
    if not any(x.get("sha") == ref["sha"] for x in have):
        have.append(ref)
        qa._hist(p, "voice note added", by=by)
    qa.write(doc, d)
    qa._recolor(doc, p)
    return ref


def remove_media(doc, pid, sha):
    """Take one photo or voice note off an item (its bytes go too when
    nothing else uses them)."""
    from . import qa
    d = qa.read(doc)
    p = _item(d, pid)
    n = 0
    for k in ("photos", "voice"):
        keep = [x for x in p.get(k) or [] if x.get("sha") != sha]
        n += len(p.get(k) or []) - len(keep)
        p[k] = keep
    if not n:
        return 0
    qa._hist(p, "photo or voice note removed")
    qa.write(doc, d)
    qa._recolor(doc, p)
    prune(doc)
    return n


def set_model(doc, pid, model):
    """Tie an item to an IFC model element: {"file", "guid", "name",
    "storey"} (or None to untie)."""
    from . import qa
    d = qa.read(doc)
    p = _item(d, pid)
    if model:
        m = {k: str(model.get(k) or "")[:200]
             for k in ("file", "guid", "name", "storey", "kind")}
        if not m["guid"]:
            raise FieldPinError("Pick an element of the model.")
        p["model"] = m
    else:
        p.pop("model", None)
    qa.write(doc, d)
    return p.get("model")


def badge(p):
    """" · 2 photos · 1 voice note" for a pin's text and lists."""
    bits = []
    n = len(p.get("photos") or [])
    if n:
        bits.append(f"{n} photo" + ("s" if n != 1 else ""))
    n = len(p.get("voice") or [])
    if n:
        bits.append(f"{n} voice note" + ("s" if n != 1 else ""))
    if p.get("model"):
        bits.append("model: " + (p["model"].get("name") or
                                 p["model"].get("guid")))
    return "".join(" · " + b for b in bits)


# ---- one call: pin, item, photos and voice (the web, scripts) -------------------------

def punch_here(doc, page, pt, fields, photos=(), voice=(), by=None):
    """New Punch Item Here without a viewer: the item, its pin at page
    point `pt` (unrotated), and its photos and voice notes. `photos`:
    [{"data", "name"}], `voice`: [{"data", "mime", "secs", "text"}].
    Returns the item."""
    from . import qa
    pno = int(page)
    if not 0 <= pno < doc.page_count:
        raise FieldPinError("No such page.")
    f = {k: v for k, v in (fields or {}).items()
         if k in ("description", "location", "trade", "assignee", "due",
                  "priority")}
    if not str(f.get("description") or "").strip():
        raise FieldPinError("Say what needs fixing.")
    # read every photo and voice note first: a bad one adds nothing
    prefs = [photo_ref(doc, x.get("data"), x.get("name"), by)
             for x in photos or []][:MAX_PHOTOS]
    vrefs = [voice_ref(doc, x.get("data"), x.get("mime"), x.get("secs"),
                       x.get("text"), by)
             for x in voice or []][:MAX_VOICE_NOTES]
    pid = qa.add_punch(doc, page=pno, source="field pin", by=by, **f)
    d = qa.read(doc)
    p = qa._punch(d, pid)
    p["photos"], p["voice"] = prefs, vrefs
    if prefs or vrefs:
        qa._hist(p, f"{len(prefs)} photo(s), {len(vrefs)} voice note(s)",
                 by=by)
    qa.write(doc, d)
    r = doc[pno].rect
    x = min(max(float(pt[0]), r.x0 + 2), r.x1 - 22)
    y = min(max(float(pt[1]), r.y0 + 2), r.y1 - 22)
    qa.pin(doc, pid, pno, (x, y))
    return qa.get_punch(doc, pid)


def item_out(doc, p, names=None):
    """A punch item as the web's list shows it (no bytes)."""
    from . import qa
    pg = p.get("page")
    return {"id": p["id"], "description": p.get("description", ""),
            "location": p.get("location", ""), "trade": p.get("trade", ""),
            "assignee": p.get("assignee", ""), "due": p.get("due", ""),
            "priority": p.get("priority", "normal"),
            "status": p["status"], "status_label":
                qa.STATUS_LABEL.get(p["status"], p["status"]),
            "page": pg, "sheet": (names or {}).get(pg, ""),
            "overdue": qa.is_overdue(p), "pinned": bool(p.get("ref")),
            "photos": [{k: x.get(k) for k in ("sha", "mime", "w", "h",
                                              "taken", "name")}
                       for x in p.get("photos") or []],
            "voice": [{k: x.get(k) for k in ("sha", "mime", "secs", "text")}
                      for x in p.get("voice") or []],
            "model": p.get("model"),
            "replies": [{k: r.get(k) for k in ("at", "who", "done", "note")}
                        for r in p.get("replies") or []]}
