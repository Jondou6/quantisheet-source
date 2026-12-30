"""A made-up plan-and-profile sheet for Check Pipe Crossings (Dec 29):
tests/test_crossings_dec29.py and xings_run.js.

    python3 tools/web_test/xings_made_up.py WORK

writes WORK/Made-up Profile.pdf: an 8" sewer at 0.40% from MH-1 (STA
0+50, INV OUT 98.50) to MH-2 (STA 4+50, INV IN 96.90), crossed by a 12"
water main that clashes (STA 2+00), a 4" gas line well clear (3+00) and
an 8" storm drain 1.11 ft under it (3+80)."""
import os
import sys

import fitz

# the made-up profile: 1" of paper = 100 ft along, 2 ft of elevation every
# 20 points up the page; elevation 110 at y = 100
X0, Y0 = 100.0, 100.0          # station 0+00 at x 100, elevation 110 at y 100
PT_PER_FT_X = 1.0              # 100 pt per 100 ft
PT_PER_FT_Y = 10.0             # 20 pt per 2 ft


def x_of(sta):
    return X0 + sta * PT_PER_FT_X


def y_of(el):
    return Y0 + (110 - el) * PT_PER_FT_Y


def _text(page, pt, s, scan=False, size=7):
    page.insert_text(pt, s, fontsize=size, render_mode=3 if scan else 0)


def profile(path, scan_numbers=(), circles=True, rim_text=True):
    doc = fitz.open()
    page = doc.new_page(width=792, height=612)
    # elevation axis both sides: 110 down to 90
    for k in range(11):
        el = 110 - 2 * k
        for x in (60, 640):
            _text(page, (x, y_of(el) + 2.5), str(el))
    # station row under it
    for k in range(6):
        _text(page, (x_of(k * 100) - 8, y_of(90) + 18), f"{k}+00")
    sh = page.new_shape()
    sh.draw_rect(fitz.Rect(x_of(0), y_of(110), x_of(500), y_of(90)))
    # the sewer: 98.50 at STA 0+50 down 0.40% to 96.90 at 4+50
    sh.draw_line(fitz.Point(x_of(50), y_of(98.5)),
                 fitz.Point(x_of(450), y_of(96.9)))
    sh.finish(color=(0, 0, 0), width=0.8)
    sh.commit()
    _text(page, (x_of(150), y_of(99.6)), '8" PVC SDR-35 SAN @ 0.40%')
    _text(page, (x_of(50), y_of(108)), "MH-1 STA 0+50.00")
    _text(page, (x_of(50), y_of(108) + 9), "RIM=108.20")
    _text(page, (x_of(50), y_of(108) + 18), "INV OUT=98.50",
          scan="mh1" in scan_numbers)
    _text(page, (x_of(450) - 60, y_of(108)), "MH-2 STA 4+50.00")
    _text(page, (x_of(450) - 60, y_of(108) + 9),
          "INV IN=96.98" if "mh2" in scan_numbers else "INV IN=96.90",
          scan="mh2" in scan_numbers)
    # crossings, each drawn as its pipe section
    xs = [(200, 99.10 - 0.5, '12" W.M.', "TOP EL=99.10", "wm"),
          (300, 101.20 + 4 / 24, '4" GAS', "BOT=101.20", "gas"),
          (380, 95.40 + 4 / 12, '8" STM CROSSING', "INV=95.40", "stm")]
    for sta, centre, what, lev, key in xs:
        if circles:
            page.draw_circle(fitz.Point(x_of(sta), y_of(centre)), 4,
                             color=(0, 0, 0), width=0.6)
        _text(page, (x_of(sta) - 20, y_of(centre) - 24), f"EX. {what}")
        if key == "wm" and "wm_blur" in scan_numbers:
            lev = "TOP EL=99.70"      # 1 read as 7
        _text(page, (x_of(sta) - 20, y_of(centre) - 15), lev,
              scan=key in scan_numbers or (key == "wm" and
                                           "wm_blur" in scan_numbers))
    doc.save(path)
    return path


if __name__ == "__main__":
    work = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(work, exist_ok=True)
    print(profile(os.path.join(work, "Made-up Profile.pdf")))
