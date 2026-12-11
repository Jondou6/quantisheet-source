"""Straighten Scanned Pages (Document menu, Dec 10): a sheet fed through
the scanner a little crooked is turned level, so its lines run straight
for measuring, snapping and OCR. Check Scan Quality (scan_check.py) only
said a page was tilted; this fixes it.

    find(doc, pages=None)        -> rows, one per page looked at
    straighten(doc, pages=None)  -> {"done": [...], "skipped": [...]}

How a page is turned: everything drawn on the page (the scanned picture
and any text OCR put under it) is rotated about the middle of the page by
the measured tilt, in the page's own drawing commands. The picture itself
is not touched, so nothing is re-compressed and no sharpness is lost, and
the page keeps its size, so a scale already set stays right. When ink
near an edge would be turned off the page, the page is made that much
larger instead of cutting it off.

The tilt is measured by ocr_quality (to a tenth of a degree, within 12
degrees of level). After turning, the page is measured again; if it did
not come out straighter it is put back as it was and listed as skipped.

Left alone, and listed with the reason:
  - a page that is not a scan (its own text and line work are level);
  - a page tilted less than MIN_TILT;
  - a page with markups or measurements on it (they would no longer sit
    on the drawing: straighten before marking up);
  - a page tilted 12 degrees or more (past what can be measured).

No Qt here: the web version runs the same code.
"""
import math

import fitz

from . import ocr_quality, scan_check

MIN_TILT = 0.3              # degrees; under this a page is level enough
LIMIT = 200                 # pages per run
_KEEP = ("Link",)           # annotations that may stay on a turned page


def _markups(page):
    """How many markups, measurements or form fields sit on the page."""
    n = 0
    for a in page.annots() or ():
        if a.type[1] not in _KEEP:
            n += 1
    return n + sum(1 for _w in page.widgets() or ())


def _ready():
    """ocr_quality looks for OpenCV when it is first imported. On the web
    OpenCV is loaded later, the first time a tool needs it: look again."""
    if ocr_quality.cv2 is None or ocr_quality.np is None:
        try:
            import cv2
            import numpy
        except ImportError:
            return
        ocr_quality.cv2, ocr_quality.np = cv2, numpy


def _skew(page):
    """The page's tilt in degrees (positive: its lines run up toward the
    right), or None when it is blank or too dark to measure. ocr_quality's
    measure, on the page's grey picture as it is (no Pillow needed: the
    web version has none)."""
    ocr_quality._need_opencv()
    gray = scan_check._gray(page)
    fraction = ocr_quality._ink_fraction(gray)
    if fraction < ocr_quality.INK_TOO_LOW or fraction > ocr_quality.INK_TOO_HIGH:
        return None
    return ocr_quality._skew_of(gray)


def _row(page):
    """What Straighten would do with this page."""
    row = {"page": page.number + 1, "scan": False, "skew": None,
           "can": False, "reason": ""}
    if scan_check._scan_image(page) is None:
        row["reason"] = "not a scanned page"
        return row
    row["scan"] = True
    try:
        skew = _skew(page)
    except (ocr_quality.ScanError, ValueError) as e:
        row["reason"] = str(e)
        return row
    row["skew"] = skew
    if skew is None:
        row["reason"] = "blank or too dark to measure"
    elif abs(skew) < MIN_TILT:
        row["reason"] = "already level"
    elif abs(skew) >= ocr_quality.MAX_SKEW_DEGREES:
        row["reason"] = ("tilted 12 degrees or more, past what can be "
                         "measured: scan it again")
    elif _markups(page):
        row["reason"] = ("has markups or measurements on it, which would "
                         "no longer sit on the drawing")
    else:
        row["can"] = True
    return row


def find(doc, pages=None, limit=LIMIT):
    """One row per page (0-based numbers in, default all, at most `limit`):
    {"page" (from 1), "scan", "skew", "can", "reason"}."""
    _ready()
    pages = list(range(doc.page_count) if pages is None else pages)
    return [_row(doc[i]) for i in pages[:limit]]


def _box(doc, page):
    """The page's visible box in PDF's own axes (y up): (x0, y0, x1, y1)."""
    for key in ("CropBox", "MediaBox"):
        kind, value = doc.xref_get_key(page.xref, key)
        if kind == "array":
            try:
                nums = [float(t) for t in value.strip("[] ").split()]
            except ValueError:
                continue
            if len(nums) == 4:
                return (min(nums[0], nums[2]), min(nums[1], nums[3]),
                        max(nums[0], nums[2]), max(nums[1], nums[3]))
    mb = page.mediabox
    return (mb.x0, mb.y0, mb.x1, mb.y1)


def _matrix(box, degrees):
    """The PDF matrix that turns the page's drawing `degrees`
    counter-clockwise (as seen on screen) about the middle of `box`."""
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
    return (c, s, -s, c, cx - c * cx + s * cy, cy - s * cx - c * cy)


def _turn(doc, page, degrees):
    m = _matrix(_box(doc, page), degrees)
    if not page.is_wrapped:
        page.wrap_contents()
    head = ("q %.8f %.8f %.8f %.8f %.4f %.4f cm\n" % m).encode()
    fitz.TOOLS._insert_contents(page, head, False)
    fitz.TOOLS._insert_contents(page, b"\nQ\n", True)


def _grow(doc, page, degrees):
    """Make the page larger when turning it would push ink off an edge.
    Returns True when it grew. Measured on the page as it is now (before
    turning): where each bit of ink will land."""
    import numpy as np
    gray = scan_check._gray(page)
    ys, xs = np.nonzero(gray < 160)
    if not len(xs):
        return False
    h, w = gray.shape
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    # screen coordinates (y down): a counter-clockwise turn on screen
    dx, dy = xs - w / 2.0, ys - h / 2.0
    nx = c * dx + s * dy + w / 2.0
    ny = -s * dx + c * dy + h / 2.0
    k = 72.0 / scan_check.RENDER_DPI
    over = (max(0.0, -float(nx.min())), max(0.0, -float(ny.min())),
            max(0.0, float(nx.max()) - (w - 1)),
            max(0.0, float(ny.max()) - (h - 1)))
    if max(over) < 1.0:                      # under a pixel: nothing lost
        return False
    # the same room is added on both sides, so the middle of the page (and
    # with it the turn) stays where it is
    gx = (max(over[0], over[2]) + 1.0) * k
    gy = (max(over[1], over[3]) + 1.0) * k
    if page.rotation in (90, 270):
        gx, gy = gy, gx
    b = _box(doc, page)
    grown = "[%.3f %.3f %.3f %.3f]" % (b[0] - gx, b[1] - gy, b[2] + gx, b[3] + gy)
    doc.xref_set_key(page.xref, "MediaBox", grown)
    if doc.xref_get_key(page.xref, "CropBox")[0] != "null":
        doc.xref_set_key(page.xref, "CropBox", grown)
    return True


def straighten(doc, pages=None, limit=LIMIT):
    """Turn every tilted scanned page level. Returns
    {"done": [{"page", "before", "after", "grew"}],
     "skipped": [{"page", "reason"}]} with pages numbered from 1. Pages
    that are not scans are not listed."""
    done, skipped = [], []
    for row in find(doc, pages, limit):
        if not row["scan"]:
            continue
        if not row["can"]:
            skipped.append({"page": row["page"], "reason": row["reason"]})
            continue
        page = doc[row["page"] - 1]
        before = row["skew"]
        number = row["page"] - 1
        keep = _snapshot(doc, page)
        grew = _grow(doc, page, -before)
        page = None                      # let go, so the page is read anew
        page = doc[number]
        _turn(doc, page, -before)
        page = None
        page = doc[number]
        try:
            after = _skew(page)
        except (ocr_quality.ScanError, ValueError):
            after = None
        if after is None or abs(after) > max(0.2, abs(before) / 2.0):
            _restore(doc, page, keep)
            page = None
            skipped.append({"page": row["page"], "reason":
                            "could not be straightened (it measured "
                            f"{before:+.1f} degrees before and "
                            + ("could not be measured" if after is None
                               else f"{after:+.1f}") + " after), left as "
                            "it was"})
            continue
        done.append({"page": row["page"], "before": before, "after": after,
                     "grew": grew})
    return {"done": done, "skipped": skipped}


def _snapshot(doc, page):
    """What _restore needs to put a page back exactly (turning only adds
    drawing commands before and after the page's own; those stay)."""
    return {k: doc.xref_get_key(page.xref, k)
            for k in ("Contents", "MediaBox", "CropBox")}


def _restore(doc, page, keep):
    for name, (kind, value) in keep.items():
        doc.xref_set_key(page.xref, name, "null" if kind == "null" else value)


def summary(res):
    """Lines for the person: what was straightened and what was left."""
    out = []
    if res["done"]:
        out.append(f"Straightened {len(res['done'])} scanned page(s):")
        for d in res["done"]:
            line = (f"  Page {d['page']}: was tilted {abs(d['before']):.1f} "
                    f"degrees, now {abs(d['after']):.1f}")
            if d["grew"]:
                line += " (page made a little larger so nothing was cut off)"
            out.append(line + ".")
    else:
        out.append("No scanned page needed straightening.")
    tilted = [s for s in res["skipped"] if s["reason"] != "already level"]
    if tilted:
        out.append("Left as they were:")
        out += [f"  Page {s['page']}: {s['reason']}." for s in tilted]
    return out
