"""A made-up one-page plan for view3d_run.js:

    python3 tools/web_test/view3d_made_up.py WORK

writes WORK/Made-up Plan.pdf (a blank letter-size sheet with a title)."""
import os
import sys

import fitz


def main(work):
    os.makedirs(work, exist_ok=True)
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.insert_text((72, 60), "MADE-UP PLAN - A-101", fontsize=14)
    p.draw_rect(fitz.Rect(100, 100, 300, 300))
    out = os.path.join(work, "Made-up Plan.pdf")
    d.save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
