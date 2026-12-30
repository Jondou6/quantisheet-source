"""A made-up 4-sheet plan set for the web version's automatic takeoff
tests (tests/test_web_auto.py, tools/web_test/auto_run.js). Nothing in it
comes from a real job.

    python tools/web_test/auto_made_up.py OUT.pdf [--no-scale]

    sheet 1  A-101 FLOOR PLAN   OFFICE 300 SF and STORAGE 180 SF in 6"
                                walls, 1/4" scale written and three
                                dimension strings that agree with it, six
                                diffusers (a square with a cross), the tag
                                WC-1 three times
    sheet 2  A-102 WALL PLAN    a 20' x 12' room in 8" walls, a 5"
                                partition, one 3'-0" door
    sheet 3  P-101 PLUMBING     2" CW 48 ft, 1" HW 30 ft
    sheet 4  E-101 POWER PLAN   a legend; 5 duplex receptacles, 3 junction
                                boxes

With a scale on every sheet (1/4" = 1'-0") unless --no-scale.
"""
import os
import sys

import fitz

PPF = 18.0                    # 1/4" = 1'-0": 18 points per foot
DIFFUSERS = [(26, 3), (30, 3), (26, 12), (30, 12), (24, 13.5), (31, 13.5)]
WC = [(2, 13), (14, 2), (27, 9)]


def _title(page, number, title, scale=True):
    w, h = page.rect.width, page.rect.height
    page.insert_text((w - 330, h - 60), f"{number}  {title}", fontsize=14)
    if scale:
        page.insert_text((w - 330, h - 36), 'SCALE: 1/4" = 1\'-0"',
                         fontsize=12)


def _floor_plan(d):
    pg = d.new_page(width=1224, height=792)
    ox, oy = 90.0, 90.0

    def ft(x, y):
        return fitz.Point(ox + x * PPF, oy + y * PPF)

    def wall(x0, y0, x1, y1):
        pg.draw_rect(fitz.Rect(ft(x0, y0), ft(x1, y1)), color=(0, 0, 0),
                     fill=(0, 0, 0), width=0)
    wall(0, 0, 33.5, 0.5)
    wall(0, 15.5, 8, 16)
    wall(11, 15.5, 33.5, 16)
    wall(0, 0, 0.5, 16)
    wall(33, 0, 33.5, 16)
    wall(20.5, 0.5, 21, 6)
    wall(20.5, 9, 21, 15.5)
    pg.insert_text(ft(8, 6), "OFFICE\n300 SF", fontsize=8)
    pg.insert_text(ft(25, 6), "STORAGE\n180 SF", fontsize=8)
    # dimension strings beside their lines: they agree with the scale
    for i, feet in enumerate((33.5, 20, 12)):
        y = 18 + i * 1.6
        pg.draw_line(ft(0, y), ft(feet, y), color=(0, 0, 0), width=0.5)
        whole = int(feet)
        inches = int(round((feet - whole) * 12))
        pg.insert_text(ft(feet / 2 - 1, y - 0.25), f"{whole}'-{inches}\"",
                       fontsize=8)
    for x, y in DIFFUSERS:              # a square with a cross
        c = ft(x, y)
        s = 7
        k = [c + (-s, -s), c + (s, -s), c + (s, s), c + (-s, s)]
        pg.draw_polyline(k + [k[0]], width=1)
        pg.draw_line(k[0], k[2], width=1)
        pg.draw_line(k[1], k[3], width=1)
    for x, y in WC:
        pg.insert_text(ft(x, y), "WC-1", fontsize=7)
    _title(pg, "A-101", "FIRST FLOOR PLAN")


def _wall_plan(d):
    p = d.new_page(width=1224, height=792)
    sh = p.new_shape()
    ox, oy = 60, 60

    def L(x0, y0, x1, y1):
        sh.draw_line((ox + x0 * PPF, oy + y0 * PPF),
                     (ox + x1 * PPF, oy + y1 * PPF))
    t8 = 8 / 12
    L(0, 0, 20, 0), L(t8, t8, 20 - t8, t8)
    L(0, 12, 20, 12), L(t8, 12 - t8, 20 - t8, 12 - t8)
    L(0, 0, 0, 12), L(t8, t8, t8, 12 - t8)
    L(20, 0, 20, 12), L(20 - t8, t8, 20 - t8, 12 - t8)
    for dx in (0, .625 / 12, 4.25 / 12, 4.875 / 12):
        L(10 + dx, t8, 10 + dx, 12 - t8)
    sh.finish(color=(0, 0, 0), width=0.7)
    cx, cy, r = ox + 14 * PPF, oy + t8 * PPF, 3 * PPF
    sh.draw_line((cx, cy), (cx, cy + r))
    sh.draw_curve((cx + r, cy), (cx + r, cy + r), (cx, cy + r))
    sh.finish(color=(0, 0, 0), width=0.5)
    sh.commit()
    _title(p, "A-102", "WALL PLAN")


def _line(page, a, b, color=(0, 0, 0), width=1.0, dashes=None):
    sh = page.new_shape()
    sh.draw_line((60 + a[0] * PPF, 60 + a[1] * PPF),
                 (60 + b[0] * PPF, 60 + b[1] * PPF))
    sh.finish(color=color, width=width, dashes=dashes)
    sh.commit()


def _plumbing(d):
    p = d.new_page(width=1224, height=792)
    for a, b in (((0, 0), (50, 0)), ((0, 0), (0, 30)), ((0, 30), (50, 30))):
        _line(p, a, b, color=(0.6, 0.6, 0.6), width=0.4)
    _line(p, (2, 10), (42, 10), color=(0, 0, 1), width=1.5)
    _line(p, (20, 10), (20, 18), color=(0, 0, 1), width=1.5)
    p.insert_text((60 + 10 * PPF, 60 + 9.4 * PPF), '2" CW', fontsize=7)
    _line(p, (2, 14), (22, 14), color=(1, 0, 0), width=1.0, dashes="[4 2] 0")
    _line(p, (22, 14), (22, 24), color=(1, 0, 0), width=1.0,
          dashes="[4 2] 0")
    p.insert_text((60 + 6 * PPF, 60 + 13.4 * PPF), '1" HW', fontsize=7)
    _title(p, "P-101", "PLUMBING PLAN")


def _power(d):
    p = d.new_page(width=1224, height=792)
    p.insert_text((900, 80), "LEGEND", fontsize=10)
    lx = 900
    c = fitz.Point(lx + 10, 104)
    sh = p.new_shape()
    sh.draw_circle(c, 5)
    sh.draw_line(c + (-7, -2), c + (-5, -2))
    sh.draw_line(c + (-7, 2), c + (-5, 2))
    sh.draw_rect(fitz.Rect(lx + 5, 119, lx + 15, 129))
    sh.draw_line((lx + 5, 119), (lx + 15, 129))
    sh.draw_line((lx + 5, 129), (lx + 15, 119))
    sh.finish(color=(0, 0, 0), width=0.8)
    sh.commit()
    p.insert_text((lx + 30, 107), "DUPLEX RECEPTACLE", fontsize=7)
    p.insert_text((lx + 30, 127), "JUNCTION BOX", fontsize=7)
    for x, y in ((3, 3), (10, 5), (18, 3), (25, 9), (33, 4)):
        c = fitz.Point(60 + x * PPF, 60 + y * PPF)
        sh = p.new_shape()
        sh.draw_circle(c, 5)
        sh.draw_line(c + (-7, -2), c + (-5, -2))
        sh.draw_line(c + (-7, 2), c + (-5, 2))
        sh.finish(color=(0, 0, 0), width=0.8)
        sh.commit()
    for x, y in ((5, 15), (20, 18), (30, 15)):
        c = fitz.Point(60 + x * PPF, 60 + y * PPF)
        sh = p.new_shape()
        sh.draw_rect(fitz.Rect(c.x - 5, c.y - 5, c.x + 5, c.y + 5))
        sh.draw_line(c + (-5, -5), c + (5, 5))
        sh.draw_line(c + (-5, 5), c + (5, -5))
        sh.finish(color=(0, 0, 0), width=0.8)
        sh.commit()
    _title(p, "E-101", "POWER PLAN")


def made(path=None, scale=True):
    """The set as an open document (saved to `path` when given)."""
    d = fitz.open()
    _floor_plan(d)
    _wall_plan(d)
    _plumbing(d)
    _power(d)
    if scale:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))))
        from app import annotate
        for p in range(d.page_count):
            annotate.apply_op(d, annotate.new_op(
                "set_scale", p, ppu=PPF, unit="ft",
                name='1/4" = 1\'-0"'))
    if path:
        d.save(path)
    return d


if __name__ == "__main__":
    made(sys.argv[1], scale="--no-scale" not in sys.argv)
    print(sys.argv[1])
