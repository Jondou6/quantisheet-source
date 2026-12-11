"""Flooring layouts for an area takeoff (Dec 10, 2026: the competitor
review's "flooring layouts: seams, rolled goods, tile-by-tile splits").

Two layouts, worked out from the outline of one measured area (with its
cutouts taken off):

  * Roll goods (carpet, sheet vinyl): the room is covered in strips one
    roll wide. Each strip is as long as the room is under it, plus trim
    and, with a pattern, rounded up to the repeat. Gives the strips, the
    roll length to order, the seams and how much is waste.
  * Tile or plank: a grid of pieces with a joint, started from a corner
    or centred, straight or staggered. Gives whole pieces, cut pieces,
    the count to order with waste, and boxes.

It lays material out the simple way an estimator would for a bid: strips
side by side across the whole room, every cut piece counted as a piece.
It does not nest offcuts, fill a doorway from a remnant or follow a
manufacturer's seam rules; the installer's own layout governs.

Sizes are in the sheet's units (feet on a sheet scaled in feet). No Qt
and no fitz: plain numbers in, plain numbers out. Desktop only, like the
other takeoff tools.
"""
import math

EPS = 1e-9


class LayoutError(ValueError):
    pass


def area(poly):
    n = len(poly)
    return abs(sum(poly[i][0] * poly[(i + 1) % n][1] -
                   poly[(i + 1) % n][0] * poly[i][1] for i in range(n))) / 2


def _clip(poly, edge, keep_greater, axis):
    """One side of a box (Sutherland-Hodgman): keep the part of `poly`
    where coordinate `axis` is >= edge (keep_greater) or <= edge."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ia = a[axis] >= edge - EPS if keep_greater else a[axis] <= edge + EPS
        ib = b[axis] >= edge - EPS if keep_greater else b[axis] <= edge + EPS
        if ia:
            out.append(a)
        if ia != ib:
            t = (edge - a[axis]) / ((b[axis] - a[axis]) or EPS)
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def clip_box(poly, x0, y0, x1, y1):
    """The part of `poly` inside the box, as a polygon (its area is right
    for an outline with notches too)."""
    for edge, greater, axis in ((x0, True, 0), (x1, False, 0),
                                (y0, True, 1), (y1, False, 1)):
        if len(poly) < 3:
            return []
        poly = _clip(poly, edge, greater, axis)
    return poly if len(poly) >= 3 else []


def _turn(poly, deg):
    if not deg:
        return [tuple(p) for p in poly]
    a = math.radians(-deg)
    c, s = math.cos(a), math.sin(a)
    return [(p[0] * c - p[1] * s, p[0] * s + p[1] * c) for p in poly]


def _back(pts, deg):
    return _turn(pts, -deg) if deg else list(pts)


def _bounds(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _net(poly, holes):
    return max(0.0, area(poly) - sum(area(h) for h in holes or []))


def roll_goods(poly, roll_width, direction=0.0, trim=0.25, repeat=0.0,
               holes=()):
    """Strips of a roll across the area. `direction`: which way the
    strips run, in degrees from the sheet's left-to-right (0 along the
    sheet, 90 up it). `trim`: extra length on each strip for cutting in.
    `repeat`: a pattern repeat each strip's length is rounded up to.
    Returns {strips [{x0, x1, length, cut}], seams [{length, line}],
    roll_length, bought (area), net (area), waste (0..1), outline}."""
    if len(poly) < 3:
        raise LayoutError("Pick an area first.")
    if not roll_width or roll_width <= 0:
        raise LayoutError("The roll width has to be more than zero.")
    net = _net(poly, holes)
    if net <= 0:
        raise LayoutError("That area has no size.")
    # turned so strips run along y and stack across x
    turn = direction - 90.0
    p = _turn(poly, turn)
    x0, y0, x1, y1 = _bounds(p)
    n = max(1, math.ceil((x1 - x0 - 1e-6) / roll_width))
    if n > 2000:
        raise LayoutError("That roll is too narrow for this area.")
    strips, seams = [], []
    for i in range(n):
        a = x0 + i * roll_width
        b = min(a + roll_width, x1) if i == n - 1 else a + roll_width
        # just inside the strip, so a wall that runs along its edge
        # does not count as floor under it
        d = roll_width * 1e-6
        part = clip_box(p, a + d, y0 - 1, a + roll_width - d, y1 + 1)
        if not part or area(part) < 1e-9:
            continue
        ya, yb = min(q[1] for q in part), max(q[1] for q in part)
        cut = (yb - ya) + 2 * trim
        if repeat and repeat > 0:
            cut = math.ceil(cut / repeat - 1e-9) * repeat
        box = _back([(a, ya), (a + roll_width, ya), (a + roll_width, yb),
                     (a, yb)], turn)
        strips.append({"x0": a - x0, "x1": b - x0, "length": yb - ya,
                       "cut": cut, "box": box})
    # a seam is where two strips meet with floor on both sides: a wall
    # that happens to run along the line is not one
    w = roll_width * 1e-4
    for i in range(1, n):
        x = x0 + i * roll_width
        sides = []
        for a, b in ((x - 2 * w, x - w), (x + w, x + 2 * w)):
            sl = clip_box(p, a, y0 - 1, b, y1 + 1)
            sides.append((area(sl) / w if sl else 0.0, sl))
        length, sl = min(sides, key=lambda t: t[0])
        if length <= 1e-6:
            continue
        ya, yb = min(q[1] for q in sl), max(q[1] for q in sl)
        seams.append({"length": length,
                      "line": _back([(x, ya), (x, yb)], turn)})
    roll_length = sum(s["cut"] for s in strips)
    bought = roll_length * roll_width
    return {"kind": "roll", "strips": strips, "seams": seams,
            "roll_length": roll_length, "bought": bought, "net": net,
            "seam_length": sum(s["length"] for s in seams),
            "waste": max(0.0, 1 - net / bought) if bought else 0.0,
            "roll_width": roll_width, "direction": direction}


def tiles(poly, width, length, joint=0.0, start="corner", stagger=0.0,
          direction=0.0, holes=(), extra=0.10, per_box=0, cut_min=0.02):
    """A grid of pieces over the area. `width` x `length` is one piece,
    `joint` the gap between pieces. `start`: "corner" (a whole piece in
    the first corner) or "center" (the grid centred, so the cuts at both
    walls match). `stagger`: how far every other row is slid along,
    as a share of a piece's length (0.5 brick, 1/3 plank). `extra`: the
    waste allowance on the order. `per_box`: pieces in a box (0: none).
    Returns {whole, cut, slivers, pieces, order, boxes, net, piece_area,
    cells [{box, whole}]}. A cut smaller than `cut_min` of a piece is a
    sliver: counted apart, because one piece yields several."""
    if len(poly) < 3:
        raise LayoutError("Pick an area first.")
    if not width or not length or width <= 0 or length <= 0:
        raise LayoutError("The piece size has to be more than zero.")
    net = _net(poly, holes)
    if net <= 0:
        raise LayoutError("That area has no size.")
    p = _turn(poly, direction)
    hs = [_turn(h, direction) for h in holes or []]
    x0, y0, x1, y1 = _bounds(p)
    px, py = length + joint, width + joint       # pieces run along x
    if (x1 - x0) / px * (y1 - y0) / py > 250000:
        raise LayoutError("That piece is too small for this area (over "
                          "250,000 pieces).")
    if start == "center":
        ox = x0 - (px - ((x1 - x0) % px or px)) / 2
        oy = y0 - (py - ((y1 - y0) % py or py)) / 2
    else:
        ox, oy = x0, y0
    piece = width * length
    whole = cut = slivers = 0
    cells = []
    rows = math.ceil((y1 - oy) / py - 1e-9)
    for r in range(rows):
        ya = oy + r * py
        shift = (stagger * px) if (stagger and r % 2) else 0.0
        xs = ox - shift
        cols = math.ceil((x1 - xs) / px - 1e-9)
        for c in range(cols):
            xa = xs + c * px
            part = clip_box(p, xa, ya, xa + length, ya + width)
            if not part:
                continue
            got = area(part)
            for h in hs:
                hp = clip_box(h, xa, ya, xa + length, ya + width)
                if hp:
                    got -= area(hp)
            if got <= piece * 1e-4:
                continue
            is_whole = got >= piece * (1 - 1e-4)
            if is_whole:
                whole += 1
            elif got < piece * cut_min:
                slivers += 1
            else:
                cut += 1
            if len(cells) < 20000:
                cells.append({"whole": is_whole, "box": _back(
                    [(xa, ya), (xa + length, ya), (xa + length, ya + width),
                     (xa, ya + width)], direction)})
    pieces = whole + cut + (1 if slivers else 0)
    order = math.ceil(pieces * (1 + max(0.0, extra)) - 1e-9)
    boxes = math.ceil(order / per_box) if per_box and per_box > 0 else 0
    return {"kind": "tile", "whole": whole, "cut": cut, "slivers": slivers,
            "pieces": pieces, "order": order, "boxes": boxes, "net": net,
            "piece_area": piece, "cells": cells, "extra": extra,
            "per_box": per_box,
            "bought": (boxes * per_box if boxes else order) * piece}


def _n(v, places=1):
    s = f"{v:,.{places}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def summary(res, unit="ft", name=""):
    """The layout in words, to show and to copy."""
    sq = "sq " + unit
    out = [f"{name}: {_n(res['net'])} {sq} to cover"] if name else \
        [f"{_n(res['net'])} {sq} to cover"]
    if res["kind"] == "roll":
        n = len(res["strips"])
        out.append(f"{n} strip(s) from a {_n(res['roll_width'], 2)} {unit} "
                   f"roll: {_n(res['roll_length'])} {unit} of roll "
                   f"({_n(res['bought'])} {sq}"
                   + (f", {_n(res['bought'] / 9)} sq yd" if unit == "ft"
                      else "") + ")")
        out.append("Strip lengths with trim: " + ", ".join(
            _n(s["cut"], 2) for s in res["strips"]) + f" {unit}")
        out.append(f"{len(res['seams'])} seam(s), "
                   f"{_n(res['seam_length'])} {unit} in all")
        out.append(f"Waste: {round(res['waste'] * 100)}% of what is "
                   "bought")
    else:
        out.append(f"{res['whole']:,} whole and {res['cut']:,} cut pieces"
                   + (f", plus {res['slivers']:,} slivers from one more "
                      "piece" if res["slivers"] else ""))
        out.append(f"Order {res['order']:,} pieces with "
                   f"{round(res['extra'] * 100)}% extra"
                   + (f": {res['boxes']:,} boxes of {res['per_box']}"
                      if res["boxes"] else ""))
        cover = res["bought"]
        out.append(f"That is {_n(cover)} {sq} of material for "
                   f"{_n(res['net'])} {sq} of floor")
    out.append("A bid layout: strips side by side or every cut a piece. "
               "The installer's layout governs.")
    return out
