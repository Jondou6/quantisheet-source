"""Two made-up issues of a three-sheet set for compare_run.js and
tests/test_web_compare.py:

    python3 tools/web_test/compare_made_up.py WORK

writes WORK/Made-up Set - Issue 1.pdf and WORK/Made-up Set - Issue 2.pdf.
Issue 2: A-101 gains a room and loses a door, A-102 is the same, A-103 is
new, and the whole plot of A-101 sits 9 points to the right (a plotter
shift, to be lined up)."""
import os
import random
import sys

import fitz


def sheet(doc, number, shift=0, extra=False, drop=False):
    page = doc.new_page(width=792, height=612)
    rnd = random.Random(number)
    sh = page.new_shape()
    sh.draw_rect(fitz.Rect(30 + shift, 30, 760 + shift, 580))
    for _k in range(26):                      # walls
        x, y = rnd.randint(60, 600), rnd.randint(60, 480)
        w, h = rnd.randint(40, 140), rnd.randint(30, 110)
        sh.draw_rect(fitz.Rect(x + shift, y, x + w + shift, y + h))
    if not drop:
        sh.draw_circle(fitz.Point(640 + shift, 120), 22)      # the door
    if extra:
        sh.draw_rect(fitz.Rect(520 + shift, 380, 700 + shift, 520))
        sh.draw_line(fitz.Point(520 + shift, 380), fitz.Point(700 + shift, 520))
    sh.finish(color=(0, 0, 0), width=1.2)
    sh.commit()
    for k in range(14):
        page.insert_text((70 + rnd.randint(0, 500) + shift,
                          70 + rnd.randint(0, 440)),
                         f"ROOM {100 + k}", fontsize=8)
    page.insert_text((640 + shift, 560), number, fontsize=16)
    page.insert_text((560 + shift, 540), "FLOOR PLAN", fontsize=9)
    return page


def make(work):
    os.makedirs(work, exist_ok=True)
    a = fitz.open()
    sheet(a, "A-101")
    sheet(a, "A-102")
    pa = os.path.join(work, "Made-up Set - Issue 1.pdf")
    a.save(pa)
    b = fitz.open()
    sheet(b, "A-101", shift=9, extra=True, drop=True)
    sheet(b, "A-102")
    sheet(b, "A-103")
    pb = os.path.join(work, "Made-up Set - Issue 2.pdf")
    b.save(pb)
    # the addendum's change list names A-101 only: A-103 (a new sheet) is
    # missing from it (Dec 29, Changes List)
    c = fitz.open()
    c.new_page().insert_text((72, 72), "ADDENDUM 2 - Revised sheets: A-101",
                             fontsize=11)
    c.save(os.path.join(work, "Addendum 2 - change list.pdf"))
    return pa, pb


if __name__ == "__main__":
    for p in make(sys.argv[1] if len(sys.argv) > 1 else "."):
        print(p)
