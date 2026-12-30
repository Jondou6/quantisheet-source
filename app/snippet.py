"""Vector snippets pasted at true scale (gap 22, Dec 29).

Copy an area of one drawing as vector (lines and text stay sharp, nothing
is turned into a picture) and paste it on another sheet at that sheet's
scale: a 10 ft detail drawn at 1/4" = 1' lands 10 ft long on a 1/8" = 1'
plan. With no scale on either sheet it is pasted at paper size and the
note says so.

A snippet is a small dict: {"data": base64 one-page PDF, "w", "h" (points),
"ppu", "unit" (the source's scale, or None), "rotation", "name"}. Pasting
is an "add_snippet" op (annotate), so it goes through undo, the op log and
live sessions like any other page change.
"""
from __future__ import annotations

import base64

import fitz

from . import annotate

MIME = "application/x-quantisheet-snippet"
FT_PER = {"ft": 1.0, "in": 1 / 12.0, "yd": 3.0, "m": 3.28084,
          "cm": 0.0328084, "mm": 0.00328084}
_LAST = {}          # the last snippet copied in this run (the web keeps one)


def _ft(unit):
    return FT_PER.get(str(unit or "ft").strip().lower())


def copy(doc, pno, rect, name=""):
    """The area `rect` (op coordinates: the unrotated page) of page `pno`
    as a snippet, markups included. Kept as the last snippet too."""
    pno = int(pno)
    page = doc[pno]
    r = fitz.Rect(rect).normalize() & page.cropbox
    if r.is_empty or r.width < 2 or r.height < 2:
        raise ValueError("Drag a box around what to copy.")
    rot = page.rotation
    tmp = fitz.open()
    tmp.insert_pdf(doc, from_page=pno, to_page=pno)
    try:
        tmp.bake()                    # markups become part of the drawing
    except Exception:                                     # noqa: BLE001
        pass
    tmp[0].set_rotation(0)
    out = fitz.open()
    np_ = out.new_page(width=r.width, height=r.height)
    np_.show_pdf_page(np_.rect, tmp, 0, clip=r)
    data = out.tobytes(garbage=3, deflate=True)
    sc = annotate.scale_at(doc, pno, [(r.x0, r.y0), (r.x1, r.y1)]) or {}
    snip = {"data": base64.b64encode(data).decode("ascii"),
            "w": r.width, "h": r.height, "rotation": rot,
            "ppu": sc.get("ppu"), "unit": sc.get("unit") if sc else None,
            "name": name or f"page {pno + 1}"}
    _LAST.clear()
    _LAST.update(snip)
    return snip


def last():
    return dict(_LAST) if _LAST else None


def factor(snip, doc, pno, at):
    """(size factor, note) for pasting `snip` at point `at` of page `pno`."""
    src_ppu, src_u = snip.get("ppu"), snip.get("unit")
    sc = annotate.scale_at(doc, pno, [tuple(at)]) or {}
    dst_ppu, dst_u = sc.get("ppu"), sc.get("unit")
    if src_ppu and dst_ppu and _ft(src_u) and _ft(dst_u):
        f = float(dst_ppu) * _ft(src_u) / (float(src_ppu) * _ft(dst_u))
        return f, (f"Pasted at true scale ({f * 100:.0f}% of the copied "
                   "size).")
    if src_ppu and not dst_ppu:
        return 1.0, ("This sheet has no scale, so the snippet is pasted at "
                     "paper size. Set the scale, undo and paste again.")
    if dst_ppu and not src_ppu:
        return 1.0, ("The copied sheet had no scale, so the snippet is "
                     "pasted at paper size.")
    return 1.0, "Neither sheet has a scale, so it is pasted at paper size."


def paste_op(snip, doc, pno, at=None):
    """(op tuple, note) that pastes `snip` centred on `at` (op coordinates;
    the middle of the page when None)."""
    page = doc[int(pno)]
    if at is None:
        c = ((page.rect.tl + page.rect.br) / 2) * page.derotation_matrix
        at = (c.x, c.y)
    f, note = factor(snip, doc, pno, at)
    turn = (page.rotation - int(snip.get("rotation") or 0)) % 360
    w, h = float(snip["w"]) * f, float(snip["h"]) * f
    if turn in (90, 270):
        w, h = h, w
    x, y = float(at[0]), float(at[1])
    r = fitz.Rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    if not (r & page.cropbox) or (r & page.cropbox).is_empty:
        raise ValueError("That spot is off the page.")
    return (int(pno), "add_snippet",
            {"rect": [r.x0, r.y0, r.x1, r.y1], "data": snip["data"],
             "turn": turn, "factor": f}), note


def draw(page, rect, p):
    """annotate's add_snippet: show the snippet's page in `rect`."""
    data = base64.b64decode(p.get("data", ""))
    src = fitz.open("pdf", data)
    page.show_pdf_page(fitz.Rect(rect), src, 0, keep_proportion=False,
                       rotate=int(p.get("turn") or 0))
    return True


def to_mime(snip):
    import json
    return json.dumps(snip).encode("utf-8")


def from_mime(raw):
    import json
    try:
        got = json.loads(bytes(raw).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return got if isinstance(got, dict) and got.get("data") else None
