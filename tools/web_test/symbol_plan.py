"""A made-up two-sheet plan for Smart Symbol Count (Dec 28): a lopsided
"door" symbol (a leaf, a quarter swing and a hinge dot) drawn the way a
plan shows doors: turned, at an angle, and mirrored (left- and right-hand),
on two sheets, plus look-alikes that are not the symbol (a plain square, a
circle). Generic and anonymous: no real project, firm or address.

    python3 tools/web_test/symbol_plan.py PLANS      -> PLANS/doors.pdf

DOORS lists where each real copy is (sheet, x, y, angle, mirrored), so a
test can check that every one is found and nothing else.
"""
import math
import os
import sys

import fitz

# (page, x, y, degrees, mirrored)
DOORS = [
    (0, 120, 120, 0, False),     # the one the person boxes
    (0, 320, 140, 90, False),
    (0, 520, 160, 180, False),
    (0, 160, 400, 0, True),      # mirrored: the other hand
    (0, 420, 420, 270, True),
    (0, 640, 420, 30, False),    # at an angle (a wing off the grid)
    (1, 150, 200, 0, False),
    (1, 400, 220, 90, True),
    (1, 600, 380, 45, False),
]
DECOYS = [(0, 300, 300, "square"), (0, 560, 520, "circle"),
          (1, 250, 450, "square")]
SIZE = 18                        # the leaf, in points


def _door(pg, x, y, deg, mirrored):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)

    def P(u, v):
        if mirrored:
            u = -u
        return fitz.Point(x + u * ca - v * sa, y + u * sa + v * ca)

    s = SIZE
    sh = pg.new_shape()
    sh.draw_polyline([P(0, 0), P(0, -s), P(2.5, -s), P(2.5, 0)])  # leaf
    pts = [P(s * math.sin(t), -s * math.cos(t))
           for t in [i * math.pi / 2 / 12 for i in range(13)]]
    sh.draw_polyline(pts)                                          # swing
    sh.draw_line(P(0, 0), P(s, 0))                                 # sill
    sh.finish(color=(0, 0, 0), width=1)
    sh.draw_circle(P(s * 0.75, -s * 0.2), 1.6)                     # tag dot
    sh.finish(color=(0, 0, 0), fill=(0, 0, 0), width=0.5)
    sh.commit()


def make(path):
    doc = fitz.open()
    for n in range(2):
        pg = doc.new_page(width=792, height=612)
        pg.insert_text((50, 585), f"SAMPLE PLAN - LEVEL {n + 1}", fontsize=12)
        pg.insert_text((50, 600), "SCALE: 1/4\" = 1'-0\"", fontsize=9)
    for p, x, y, d, m in DOORS:
        _door(doc[p], x, y, d, m)
    for p, x, y, kind in DECOYS:
        pg = doc[p]
        if kind == "square":
            pg.draw_rect(fitz.Rect(x - 9, y - 9, x + 9, y + 9),
                         color=(0, 0, 0), width=1)
        else:
            pg.draw_circle((x, y), 9, color=(0, 0, 0), width=1)
    doc.save(path)
    return path


# the boxed sample (page 0), in page coordinates
SAMPLE = fitz.Rect(120 - 4, 120 - SIZE - 4, 120 + SIZE + 4, 120 + 4)

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "plans"
    os.makedirs(out, exist_ok=True)
    print(make(os.path.join(out, "doors.pdf")))
