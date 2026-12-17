"""The made-up power plan for tools/web_test/count_run.js: five outlets
(a circle with a cross) and one box that is not an outlet.

    python3 tools/web_test/count_plan.py PLANS
"""
import os
import sys

import fitz


def make(path):
    doc = fitz.open()
    pg = doc.new_page(width=792, height=612)
    for x, y in [(100, 100), (300, 120), (500, 300), (650, 500), (200, 450)]:
        pg.draw_circle((x, y), 6, color=(0, 0, 0), width=1)
        pg.draw_line((x - 6, y), (x + 6, y), color=(0, 0, 0), width=1)
        pg.draw_line((x, y - 6), (x, y + 6), color=(0, 0, 0), width=1)
    pg.draw_rect(fitz.Rect(380, 380, 420, 400), color=(0, 0, 0))
    pg.insert_text((50, 580), "FIRST FLOOR POWER PLAN", fontsize=12)
    doc.save(path)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "plans"
    os.makedirs(out, exist_ok=True)
    make(os.path.join(out, "outlets.pdf"))
