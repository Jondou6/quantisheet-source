"""Copy Snippet, Paste Snippet at True Scale and Door Symbol for QuantiSheet
on the web (Dec 29, gap 22): app/snippet.py and app/doorsym.py, the
desktop's own, through Pyodide. Boxes, taps and drags come from PDF Tools
(web-pdf.js) in the PDF's own units (from the bottom left).

The scale is read from the job as the browser sees it (scales set on the
web are kept inside the PDF and turned into the desktop's by take_web); the
snippet or door is written into the job as it is."""
import fitz

from . import webapi


def _pt(doc, pno, xy):
    q = fitz.Point(float(xy[0]), float(xy[1])) * doc[pno].transformation_matrix
    return (q.x, q.y)


def _page(doc, page):
    pno = int(page)
    if not 0 <= pno < doc.page_count:
        raise ValueError("That page isn't in this PDF.")
    return pno


def snippet_copy(path, page, pdf_rect):
    """Keep the boxed area as the snippet to paste. -> {w_in, h_in, scale
    (True when the sheet has one)}"""
    from . import snippet
    doc = webapi._open(path)
    try:
        pno = _page(doc, page)
        r = (fitz.Rect(pdf_rect) * doc[pno].transformation_matrix).normalize()
        s = snippet.copy(doc, pno, r, name=f"page {pno + 1}")
        return {"w_in": round(s["w"] / 72, 1), "h_in": round(s["h"] / 72, 1),
                "scale": bool(s.get("ppu")), "page": pno}
    finally:
        doc.close()


def snippet_paste(path, out, page, at):
    """Paste the last snippet centred on `at` (PDF units) at this sheet's
    scale. -> the saved job plus "note"."""
    from . import annotate, snippet
    snip = snippet.last()
    if not snip:
        raise ValueError("No snippet yet: tap Copy Snippet and box an area "
                         "first.")
    seen = webapi._open(path)
    try:
        pno = _page(seen, page)
        op, note = snippet.paste_op(snip, seen, pno, _pt(seen, pno, at))
    finally:
        seen.close()
    doc = webapi._raw(path)
    try:
        if not annotate.apply_op(doc, annotate.new_op(op[1], op[0], **op[2])):
            raise ValueError("The snippet couldn't be pasted there.")
        got = webapi._save(doc, out)
        got["note"] = note
        return got
    finally:
        doc.close()


def door_place(path, out, page, a, b, width="", double=False, hinge="a",
               side=1, angle=90):
    """A door symbol across the opening dragged from `a` to `b` (PDF
    units). `width` like 3'-0" or 900 mm; blank = the drag's length."""
    from . import annotate, doorsym
    seen = webapi._open(path)
    try:
        pno = _page(seen, page)
        pa, pb = _pt(seen, pno, a), _pt(seen, pno, b)
        wft = doorsym.parse_width(width) if str(width or "").strip() else None
        if str(width or "").strip() and wft is None:
            raise ValueError("Type a width like 3'-0\", 36\" or 900 mm.")
        op, note = doorsym.op(seen, pno, pa, pb, wft, bool(double),
                              "b" if hinge == "b" else "a",
                              -1 if int(side or 1) < 0 else 1,
                              float(angle or 90))
    finally:
        seen.close()
    doc = webapi._raw(path)
    try:
        annotate.apply_op(doc, annotate.new_op(op[1], op[0], **op[2]))
        got = webapi._save(doc, out)
        got["note"] = note or op[2]["subject"] + " drawn."
        return got
    finally:
        doc.close()


CALLS = {"snippet_copy": snippet_copy, "snippet_paste": snippet_paste,
         "door_place": door_place}
