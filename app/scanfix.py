"""Enhance Scans (Dec 12): straighten a
crooked scan (deskew), take off the specks (despeckle) and make a grey
or yellowed background white, page by page, on the device.

A scanned page is a picture of the paper: it is drawn again (at the
scan's own resolution, 150 to 300 dpi) with the fixes, and the page's
picture is replaced by the new one. Markups on the page stay. Text a
scan was made searchable with (OCR) belongs to the old picture's
places, so it is taken off a page that was straightened; run Make
Searchable again after. Pages that aren't scans (text and line work)
are left alone.

    is_scan(page) -> bool
    enhance(doc, pages=None, deskew=True, despeckle=True, whiten=True,
            black_white=False) -> [{page, angle, ...}]
"""
import logging

import fitz
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)
MIN_ANGLE = 0.15                 # degrees: less than this isn't turned
MAX_ANGLE = 12.0                 # more than this is a page on its side


def is_scan(page):
    """A page that is mostly one picture and has little drawn text of its
    own other than an OCR layer (invisible text)."""
    try:
        imgs = page.get_image_info()
    except Exception:                                     # noqa: BLE001
        return False
    area = abs(page.rect)
    big = [i for i in imgs if abs(fitz.Rect(i["bbox"]) & page.rect) >
           0.6 * area]
    if not big:
        return False
    if page.get_drawings():
        return len(page.get_drawings()) < 20
    return True


def _dpi(page):
    best = 0
    for i in page.get_image_info():
        r = fitz.Rect(i["bbox"])
        if r.width > 0:
            best = max(best, i.get("width", 0) / r.width * 72)
    return int(min(300, max(150, best or 200)))


def _np():
    try:
        import cv2
        import numpy as np
    except Exception:                                     # noqa: BLE001
        raise ValueError("Enhance Scans needs the picture tools (numpy "
                         "and OpenCV), which aren't in this copy.")
    return cv2, np


def skew_angle(gray):
    """Degrees the text lines lean (positive: clockwise), 0 when it can't
    tell. Projection profile: the angle at which the rows of ink are
    sharpest."""
    cv2, np = _np()
    h, w = gray.shape
    k = 1000.0 / max(h, w)
    small = cv2.resize(gray, (max(1, int(w * k)), max(1, int(h * k))),
                       interpolation=cv2.INTER_AREA) if k < 1 else gray
    ink = (small < 160).astype(np.float32)
    if ink.mean() < 0.002 or ink.mean() > 0.5:
        return 0.0
    hh, ww = ink.shape
    c = (ww / 2, hh / 2)

    def score(a):
        m = cv2.getRotationMatrix2D(c, a, 1.0)
        r = cv2.warpAffine(ink, m, (ww, hh), flags=cv2.INTER_NEAREST)
        rows = r.sum(axis=1)
        return float(np.var(rows))
    best, bs = 0.0, score(0.0)
    for a in np.arange(-MAX_ANGLE, MAX_ANGLE + 0.01, 0.5):
        s = score(float(a))
        if s > bs:
            best, bs = float(a), s
    for a in np.arange(best - 0.5, best + 0.51, 0.05):
        s = score(float(a))
        if s > bs:
            best, bs = float(a), s
    return _c2(best)


def fix_image(gray, deskew=True, despeckle=True, whiten=True,
              black_white=False):
    """(fixed picture, angle turned)."""
    cv2, np = _np()
    out = gray
    angle = 0.0
    if deskew:
        angle = skew_angle(out)
        if abs(angle) >= MIN_ANGLE:
            h, w = out.shape
            m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
            out = cv2.warpAffine(out, m, (w, h), flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_CONSTANT,
                                 borderValue=255)
        else:
            angle = 0.0
    if whiten:
        # the paper's own shade (a wide blur of the page) divided out, so
        # a grey or yellow sheet - or a shadow at the fold - goes white
        bg = cv2.medianBlur(cv2.resize(out, None, fx=0.25, fy=0.25,
                                       interpolation=cv2.INTER_AREA), 21)
        bg = cv2.resize(bg, (out.shape[1], out.shape[0]),
                        interpolation=cv2.INTER_LINEAR)
        norm = cv2.divide(out, np.maximum(bg, 1), scale=255)
        out = np.where(norm > 225, 255, norm).astype(np.uint8)
    if black_white:
        out = cv2.adaptiveThreshold(out, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                    cv2.THRESH_BINARY, 31, 15)
    if despeckle:
        # lone dots of a few pixels go; letters and lines stay
        inv = (out < 128).astype(np.uint8)
        n, lab, stats, _c = cv2.connectedComponentsWithStats(inv, 8)
        tiny = np.zeros(n, bool)
        tiny[1:] = stats[1:, cv2.CC_STAT_AREA] <= 3
        out = out.copy()
        out[tiny[lab]] = 255
    return out, angle


def enhance(doc, pages=None, deskew=True, despeckle=True, whiten=True,
            black_white=False, progress=None):
    """Fix the scanned pages among `pages` (all when None). Returns one
    {page, angle, skipped?} per page looked at."""
    cv2, np = _np()
    report = []
    todo = list(range(doc.page_count)) if pages is None else list(pages)
    for k, pno in enumerate(todo):
        page = doc[pno]
        if progress:
            progress(k, len(todo))
        if not is_scan(page):
            report.append({"page": pno, "skipped": "not a scan"})
            continue
        dpi = _dpi(page)
        # the page as the paper is, without markups, upright
        rot = page.rotation
        page.set_rotation(0)
        try:
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY,
                                  annots=False)
        finally:
            page.set_rotation(rot)
        gray = np.frombuffer(pix.samples, np.uint8).reshape(
            pix.height, pix.stride)[:, :pix.width].copy()
        fixed, angle = fix_image(gray, deskew, despeckle, whiten,
                                 black_white)
        ok, png = cv2.imencode(".png", fixed)
        if not ok:
            report.append({"page": pno, "skipped": "couldn't draw it"})
            continue
        had_text = bool(page.get_text("text").strip())
        rect = page.rect if not rot else fitz.Rect(
            0, 0, page.mediabox.width, page.mediabox.height)
        # take the old picture (and, if it was turned, its OCR text) off;
        # markups are annotations and stay
        page.add_redact_annot(page.mediabox)
        page.apply_redactions(
            images=getattr(fitz, "PDF_REDACT_IMAGE_REMOVE", 1),
            graphics=getattr(fitz, "PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED",
                             2),
            text=0 if angle or not had_text else 1)
        page.insert_image(page.mediabox if rot else rect,
                          stream=png.tobytes(), keep_proportion=False)
        report.append({"page": pno, "angle": angle,
                       "ocr_removed": bool(angle and had_text)})
    return report
