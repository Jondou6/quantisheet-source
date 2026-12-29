"""Count Symbol on the web (web-count.js, Dec 12): the desktop's Count
Symbol (app/autocount.py) run in the browser through Pyodide.

The user drags a box around one symbol on the page showing; every copy on
that page (or on every page), turned 90/180/270 degrees too, is found
with the desktop's own matcher, shown for a check, and the ones kept go
into the job as the desktop's own count marks - so the takeoff panel, the
estimate and QuantiSheet on a computer all count them the same way.

numpy and opencv are loaded by the page first (QSPy.ensure).
"""
import base64

from .dmoney import c2
from . import webapi

_last = {"hits": [], "tpl": b"", "page": 0}


def _engine():
    """autocount with numpy and opencv, which the page loaded after the
    module may first have been imported without them."""
    from . import autocount
    if autocount.cv2 is None or autocount.np is None:
        import cv2
        import numpy as np
        autocount.cv2, autocount.np = cv2, np
    return autocount


def _thumb(doc, h):
    import fitz
    r = fitz.Rect(h["rect"])
    r = fitz.Rect(r.x0 - r.width / 2, r.y0 - r.height / 2,
                  r.x1 + r.width / 2, r.y1 + r.height / 2) & \
        doc[h["page"]].rect
    pix = doc[h["page"]].get_pixmap(matrix=fitz.Matrix(2, 2), clip=r,
                                    alpha=False)
    return base64.b64encode(pix.tobytes("png")).decode("ascii")


def _to_fitz(doc, pno, area):
    """A search area from the page (PDF.js units, from the bottom left) in
    the page's own coordinates, as hits are."""
    if not area:
        return None
    import fitz
    tm = doc[pno].transformation_matrix
    if area.get("poly"):
        pts = [fitz.Point(float(x), float(y)) * tm for x, y in area["poly"]]
        if len(pts) < 3:
            raise ValueError("Tap at least three points around where to "
                             "look.")
        return {"page": pno, "poly": [[p.x, p.y] for p in pts]}
    if area.get("box"):
        r = (fitz.Rect([float(v) for v in area["box"]]) * tm).normalize()
        return {"page": pno, "box": list(r)}
    return None


def count_find(path, page, rect=None, all_pages=False, threshold=0.8,
               area=None, group="", sample=""):
    """Copies of the symbol in `rect` (the PDF's own units, as PDF.js
    gives them) on `page`, or on every page; or of a `sample` picture from
    the tray (base64 PNG). Turned to any angle and mirrored
    (symbolcount.py, Dec 28). `area` ({"box"} or {"poly"}, PDF.js units on
    `page`) keeps the search to part of the sheet; copies already counted
    as `group` are left out. Hits are kept for count_add; returns them
    best first with a small picture and their box on the page (PDF.js
    units) for the outlines, and the Exact/Loose scores for the slider."""
    import fitz
    from . import settings, symbolcount
    if not settings.get("picture_count", True):
        raise ValueError("Counting by picture is turned off (setting "
                         "'picture_count'). Count by tag or label instead.")
    ac = _engine()
    doc = webapi._open(path)
    try:
        pno = int(page)
        if not 0 <= pno < doc.page_count:
            raise ValueError("That page isn't in this PDF.")
        if sample:
            tpl = base64.b64decode(sample)
        else:
            r = (fitz.Rect(rect) * doc[pno].transformation_matrix
                 ).normalize()
            if r.width < 3 or r.height < 3:
                raise ValueError("Drag a box around one whole symbol.")
            if r.width > 0.5 * doc[pno].rect.width or \
                    r.height > 0.5 * doc[pno].rect.height:
                raise ValueError("That box is too big for one symbol. Drag "
                                 "a box just around one symbol.")
            tpl = ac.symbol_template(doc[pno], r)
        where = _to_fitz(doc, pno, area)
        pages = None if all_pages else {pno}
        hits = symbolcount.search(doc, tpl, pages=pages, area=where,
                                  group=" ".join(str(group or "").split())
                                  or None, reach=symbolcount.WEB)
        _last.update(hits=hits, tpl=tpl, page=pno)
        out = []
        for h in hits:
            inv = ~doc[h["page"]].transformation_matrix
            b = (fitz.Rect(h["rect"]) * inv).normalize()
            out.append({"i": h["i"], "page": h["page"],
                        "score": h["score"],
                        "band": "high" if h["score"] >= ac.HIGH
                        else "review",
                        "box": [c2(v) for v in b],
                        "thumb": _thumb(doc, h) if h["i"] < 300 else ""})
        return {"hits": out, "pages": len({h["page"] for h in hits}),
                "sample": base64.b64encode(tpl).decode("ascii"),
                "exact": symbolcount.SCORE_EXACT,
                "loose": symbolcount.SCORE_LOOSE,
                "tolerance": symbolcount.DEFAULT_TOLERANCE}
    finally:
        doc.close()


def count_add(path, out, group, keep=None):
    """The kept hits of the last count_find into the job as count marks
    named `group`. The sample picture is kept in the PDF, as on the
    desktop, so Show Uncounted Copies can use it there."""
    from . import annotate, autocount
    group = " ".join(str(group or "").split())[:80]
    if not group:
        raise ValueError("Give the count a name (for example Duplex "
                         "Outlet).")
    hits = _last["hits"]
    pick = [hits[int(i)] for i in (keep if keep is not None else
                                   range(len(hits)))
            if 0 <= int(i) < len(hits)]
    if not pick:
        raise ValueError("No copies are ticked to count.")
    doc = webapi._raw(path)
    try:
        from . import symbolcount
        marks = symbolcount.marks(pick, group, doc)
        for p, kind, payload in marks:
            annotate.apply_op(doc, annotate.new_op(kind, p, **payload))
        try:
            from . import uncounted
            uncounted.save_sample(doc, group, _last["tpl"])
        except Exception:                                 # noqa: BLE001
            pass
        got = webapi._save(doc, out)
    finally:
        doc.close()
    return dict(got, added=len(pick), group=group)


CALLS = {"count_find": count_find, "count_add": count_add}
