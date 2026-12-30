"""Parametric door symbols (gap 22, Dec 29).

Drag across a door opening (jamb to jamb) and a plan door symbol is drawn
to size: the leaf, open at 90 degrees (or any angle), and its swing arc.
Single or double (a pair meeting in the middle), hinged at either jamb,
swinging to either side of the wall. With a sheet scale the width can be
typed (3'-0", 900 mm) and the opening's direction comes from the drag.

The symbol is one ink markup ("add_ink" op), so it moves, recolors, undoes
and syncs like any other markup. Its subject names it, such as
Door 3'-0" single (hinge left, swing up).
"""
from __future__ import annotations

import math
import re

from . import annotate

FT_PER = {"ft": 1.0, "in": 1 / 12.0, "yd": 3.0, "m": 3.28084,
          "cm": 0.0328084, "mm": 0.00328084}
ARC_STEP = 5                           # degrees between arc points


def parse_width(text):
    """Feet from 3'-0", 3', 36", 36 in, 3.5, 900 mm, 0.9 m. None if not."""
    t = str(text or "").strip().lower().replace("\u2019", "'") \
        .replace("\u201d", '"')
    if not t:
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(mm|cm|m)", t)
    if m:
        return float(m.group(1)) * FT_PER[m.group(2)]
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*(?:'|ft))?\s*-?\s*"
                     r"(?:(\d+(?:\.\d+)?)\s*(?:\"|in))?", t)
    if m and (m.group(1) or m.group(2)):
        return float(m.group(1) or 0) + float(m.group(2) or 0) / 12.0
    try:
        return float(t)
    except ValueError:
        return None


def ft_in(ft):
    """3'-0" style for a width in feet."""
    inches = int(round(ft * 12))
    return f"{inches // 12}'-{inches % 12}\""


def _leaf(h, u, n, w, angle):
    """Leaf line and swing arc for one leaf hinged at h, closing along u
    and opening toward n, `w` long, open `angle` degrees."""
    a = math.radians(angle)
    tip = (h[0] + w * (math.cos(a) * u[0] + math.sin(a) * n[0]),
           h[1] + w * (math.cos(a) * u[1] + math.sin(a) * n[1]))
    arc = []
    steps = max(2, int(angle // ARC_STEP) + 1)
    for k in range(steps + 1):
        t = math.radians(angle * k / steps)
        arc.append([h[0] + w * (math.cos(t) * u[0] + math.sin(t) * n[0]),
                    h[1] + w * (math.cos(t) * u[1] + math.sin(t) * n[1])])
    return [[h[0], h[1]], [tip[0], tip[1]]], arc


def strokes(a, b, width_pts=None, double=False, hinge="a", side=1,
            angle=90):
    """Ink strokes for a door in the opening from `a` to `b` (op
    coordinates). `width_pts` overrides the drag's length (measured from
    the hinge jamb, or centred for a pair). `side` is +1 or -1."""
    ax, ay = float(a[0]), float(a[1])
    bx, by = float(b[0]), float(b[1])
    L = math.hypot(bx - ax, by - ay)
    if L < 1e-6:
        raise ValueError("Drag across the door opening.")
    u = ((bx - ax) / L, (by - ay) / L)
    w = float(width_pts) if width_pts else L
    angle = max(15.0, min(180.0, float(angle or 90)))
    s = 1 if side >= 0 else -1
    n = (u[1] * s, -u[0] * s)         # left of the drag (y runs down)
    out = []
    if double:
        if width_pts:                        # centred on the drag
            mx, my = (ax + bx) / 2, (by + ay) / 2
            ax, ay = mx - u[0] * w / 2, my - u[1] * w / 2
            bx, by = mx + u[0] * w / 2, my + u[1] * w / 2
        for h, uu in (((ax, ay), u), ((bx, by), (-u[0], -u[1]))):
            out.extend(_leaf(h, uu, n, w / 2, angle))
        return out
    if hinge == "b":
        h, uu = (bx, by), (-u[0], -u[1])
    else:
        h, uu = (ax, ay), u
    out.extend(_leaf(h, uu, n, w, angle))
    return out


def width_pts(doc, pno, a, b, width_ft):
    """Points for `width_ft` at the scale where the door goes, or None
    when the sheet has no scale."""
    if not width_ft:
        return None
    sc = annotate.scale_at(doc, pno, [tuple(a), tuple(b)]) or {}
    ppu, unit = sc.get("ppu"), FT_PER.get(str(sc.get("unit") or "ft"))
    if not ppu or not unit:
        return None
    return float(width_ft) / unit * float(ppu)


def drag_width_ft(doc, pno, a, b):
    """The drag's length in feet at the sheet's scale, or None."""
    sc = annotate.scale_at(doc, pno, [tuple(a), tuple(b)]) or {}
    ppu, unit = sc.get("ppu"), FT_PER.get(str(sc.get("unit") or "ft"))
    if not ppu or not unit:
        return None
    return math.hypot(b[0] - a[0], b[1] - a[1]) / float(ppu) * unit


def subject(width_ft, double, hinge, side, angle):
    size = ft_in(width_ft) + " " if width_ft else ""
    kind = "pair" if double else "single"
    hand = "" if double else ("hinge start, " if hinge != "b"
                              else "hinge end, ")
    sw = "swing left of drag" if side >= 0 else "swing right of drag"
    ang = "" if round(angle) == 90 else f", open {round(angle)}\u00b0"
    return f"Door {size}{kind} ({hand}{sw}{ang})"


def op(doc, pno, a, b, width_ft=None, double=False, hinge="a", side=1,
       angle=90, color=(0, 0, 0), line=1.0):
    """(page, "add_ink", payload) for a door symbol, and a note for the
    status line."""
    wp = width_pts(doc, pno, a, b, width_ft)
    note = ""
    if width_ft and wp is None:
        note = ("This sheet has no scale, so the door is drawn the length "
                "of your drag.")
    shown = width_ft if wp else drag_width_ft(doc, pno, a, b)
    st = strokes(a, b, wp, double, hinge, side, angle)
    return (int(pno), "add_ink",
            {"strokes": st, "width": float(line), "color": list(color),
             "subject": subject(shown, double, hinge, side, angle)}), note
