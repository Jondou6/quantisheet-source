"""A made-up tilted scan for tools/web_test/straighten_run.js (Straighten
Scanned Pages on the web).

    python tools/web_test/straighten_made_up.py OUT_DIR

writes OUT_DIR/Made-up Tilted Scans.pdf, 3 pages: a sheet of notes scanned
2.4 degrees crooked, one scanned level, and one tilted the other way 1.6
degrees. Needs PyMuPDF only.
"""
import math
import os
import sys

import fitz

SIZE = (792, 612)


def sheet(tilt):
    src = fitz.open()
    p = src.new_page(width=SIZE[0], height=SIZE[1])
    for i in range(12):
        p.insert_text((70, 80 + i * 40),
                      f"MADE-UP NOTE {i + 1}: PROVIDE 5/8 TYPE X GYP BD AT "
                      "CORRIDOR WALLS", fontsize=11)
    p.draw_rect(fitz.Rect(60, 40, SIZE[0] - 60, SIZE[1] - 40), width=1.5)
    a = math.radians(tilt)
    c, s = math.cos(a), math.sin(a)
    cx, cy = SIZE[0] / 2, SIZE[1] / 2
    p.wrap_contents()
    fitz.TOOLS._insert_contents(
        p, ("q %f %f %f %f %f %f cm\n" % (
            c, s, -s, c, cx - c * cx + s * cy, cy - s * cx - c * cy)).encode(),
        False)
    fitz.TOOLS._insert_contents(p, b"\nQ\n", True)
    return p.get_pixmap(dpi=150, colorspace=fitz.csGRAY)


def main(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    d = fitz.open()
    for tilt in (2.4, 0.0, -1.6):
        page = d.new_page(width=SIZE[0], height=SIZE[1])
        page.insert_image(page.rect, pixmap=sheet(tilt))
    path = os.path.join(out_dir, "Made-up Tilted Scans.pdf")
    d.save(path, deflate=True)
    print(path)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
