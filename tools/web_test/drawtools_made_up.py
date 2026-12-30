"""A made-up two-sheet set for the small drawing tools (Dec 29, gap 22):
sheet 1 a detail at 1/4" = 1' with a 4 ft x 2 ft box labelled DETAIL A,
sheet 2 a plan at 1/8" = 1'. Nothing from a real job.

    python3 tools/web_test/drawtools_made_up.py WORK
"""
import os
import sys

import fitz

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from app import annotate  # noqa: E402


def job(path):
    d = fitz.open()
    for _ in range(2):
        d.new_page(width=1296, height=864)
    d[0].draw_rect(fitz.Rect(100, 100, 172, 136))
    d[0].insert_text((105, 120), "DETAIL A", fontsize=10)
    d[1].insert_text((60, 60), "FLOOR PLAN", fontsize=14)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=18.0,
                                         unit="ft"))
    annotate.apply_op(d, annotate.new_op("set_scale", 1, ppu=9.0, unit="ft"))
    d.save(path)
    return path


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    print(job(os.path.join(out, "Made-up Detail and Plan.pdf")))
