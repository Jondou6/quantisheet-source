"""A made-up floor plan for the add-on's store screenshots
(tools/addon_test/store_shots.js). Everything on it is invented.

    python tools/addon_test/make_store_plan.py OUT.pdf
"""
import sys

import fitz

W, H = 1224, 792          # 17 x 11 in, landscape
FT = 18                   # 1/4" = 1'-0": one foot is 18 points


def make(out):
    doc = fitz.open()
    pg = doc.new_page(width=W, height=H)
    ink = (0.12, 0.14, 0.15)
    thin = (0.45, 0.48, 0.5)
    # sheet border and title block
    pg.draw_rect(fitz.Rect(24, 24, W - 24, H - 24), color=ink, width=1.5)
    tb = fitz.Rect(W - 250, H - 150, W - 24, H - 24)
    pg.draw_rect(tb, color=ink, width=1)
    pg.insert_text((tb.x0 + 12, tb.y0 + 26), "MADE-UP CLINIC, PHASE 2",
                   fontsize=12, fontname="hebo", color=ink)
    pg.insert_text((tb.x0 + 12, tb.y0 + 48), "A-101  FIRST FLOOR PLAN",
                   fontsize=11, color=ink)
    pg.insert_text((tb.x0 + 12, tb.y0 + 70), 'SCALE: 1/4" = 1\'-0"',
                   fontsize=10, color=ink)
    pg.insert_text((tb.x0 + 12, tb.y0 + 92), "SAMPLE DRAWING FOR ILLUSTRATION",
                   fontsize=8, color=thin)
    # outside walls: 52 ft x 32 ft
    x0, y0 = 90, 90
    ow, oh = 52 * FT, 32 * FT
    for d in (0, 8):
        pg.draw_rect(fitz.Rect(x0 + d, y0 + d, x0 + ow - d, y0 + oh - d),
                     color=ink, width=2)
    # inside walls
    def wall(a, b):
        pg.draw_line(a, b, color=ink, width=3)
    wall((x0 + 20 * FT, y0 + 8), (x0 + 20 * FT, y0 + oh - 8))
    wall((x0 + 36 * FT, y0 + 8), (x0 + 36 * FT, y0 + 14 * FT))
    wall((x0 + 20 * FT, y0 + 14 * FT), (x0 + ow - 8, y0 + 14 * FT))
    wall((x0 + 8, y0 + 18 * FT), (x0 + 20 * FT, y0 + 18 * FT))
    # doors: a leaf and a swing
    for cx, cy in ((x0 + 20 * FT, y0 + 24 * FT), (x0 + 28 * FT, y0 + 14 * FT),
                   (x0 + 44 * FT, y0 + 14 * FT), (x0 + 10 * FT, y0 + 18 * FT)):
        pg.draw_rect(fitz.Rect(cx - 3, cy - 3, cx + 3, cy + 3),
                     color=(1, 1, 1), fill=(1, 1, 1))
        pg.draw_line((cx, cy), (cx + 3 * FT, cy), color=ink, width=1)
        pg.draw_circle((cx, cy), 3 * FT, color=thin, width=0.4)
    # room names
    for (rx, ry, name) in ((x0 + 6 * FT, y0 + 9 * FT, "WAITING 101"),
                           (x0 + 6 * FT, y0 + 25 * FT, "OFFICE 102"),
                           (x0 + 25 * FT, y0 + 7 * FT, "EXAM 103"),
                           (x0 + 41 * FT, y0 + 7 * FT, "EXAM 104"),
                           (x0 + 32 * FT, y0 + 24 * FT, "STAFF 105")):
        pg.insert_text((rx, ry), name, fontsize=10, fontname="hebo",
                       color=ink)
    # an overall dimension
    dy = y0 + oh + 30
    pg.draw_line((x0, dy), (x0 + ow, dy), color=thin, width=0.6)
    for x in (x0, x0 + ow):
        pg.draw_line((x, dy - 6), (x, dy + 6), color=thin, width=0.6)
    pg.insert_text((x0 + ow / 2 - 14, dy - 5), "52'-0\"", fontsize=9,
                   color=ink)
    # grid bubbles
    for i, x in enumerate((x0, x0 + 20 * FT, x0 + 36 * FT, x0 + ow)):
        pg.draw_circle((x, y0 - 34), 11, color=ink, width=0.8)
        pg.insert_text((x - 3.5, y0 - 30), str(i + 1), fontsize=10,
                       color=ink)
    doc.set_metadata({"title": "A-101 First Floor Plan (made-up)"})
    doc.save(out)


if __name__ == "__main__":
    make(sys.argv[1])
