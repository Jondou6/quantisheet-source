"""A made-up job for gaps 28 to 30 on the web (Dec 29): a spec page with
three alternates, a floor plan with an ADD ALTERNATE #3 box, a site plan
that is Deduct Alternate 2's, light fixtures counted on both, receptacles
with WP / GFCI / J letters, a beam schedule, and (Dec 30, gap 37) a bid
form price table on its last page.

    python3 tools/web_test/parts_made_up.py WORK
"""
import os
import sys

import fitz

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)

from app import annotate, autocount, estimate  # noqa: E402


def _apply(doc, marks):
    for p, k, pl in marks:
        annotate.apply_op(doc, annotate.new_op(k, p, **pl), fresh=True)


def make(path):
    doc = fitz.open()
    spec = doc.new_page()
    spec.insert_textbox(fitz.Rect(50, 50, 550, 400),
                        "SECTION 01 23 00 ALTERNATES. Alternate No. 1 - Add "
                        "standing seam metal roof in lieu of shingles. "
                        "Deduct Alternate No. 2: Omit the site lighting at "
                        "the north lot. ADD ALTERNATE NO. 3 - CANOPY AT "
                        "ENTRY.", fontsize=10)
    plan = doc.new_page(width=1224, height=792)
    plan.draw_rect(fitz.Rect(600, 300, 900, 500))
    plan.insert_text((620, 320), "ADD ALTERNATE #3 - CANOPY", fontsize=8)
    plan.insert_text((900, 760), "FLOOR PLAN", fontsize=14)
    recs = []
    for i, (inner, beside) in enumerate([(None, None), (None, "WP/GFCI"),
                                         ("J", None), (None, "GFCI")]):
        x, y = 100 + i * 80, 600
        plan.draw_circle((x + 6, y + 6), 6)
        plan.draw_line((x, y + 6), (x + 12, y + 6))
        if inner:
            plan.insert_text((x + 3.5, y + 9), inner, fontsize=6)
        if beside:
            plan.insert_text((x + 14, y + 10), beside, fontsize=6)
        recs.append({"page": 1, "rect": [x, y, x + 12, y + 12]})
    plan.insert_text((100, 700), "B1 230x450 2-16 TOP 3-16 BOT 8 @ 100 C/C "
                     "UPTO 1000 FROM FACE, REST @ 150 C/C", fontsize=7)
    site = doc.new_page(width=1224, height=792)
    site.insert_text((600, 760), "DEDUCT ALTERNATE NO. 2 - SITE LIGHTING "
                     "PLAN", fontsize=14)
    h = [{"page": 1, "rect": [650 + i * 30, 400, 660 + i * 30, 410]}
         for i in range(3)]
    h += [{"page": 1, "rect": [100 + i * 30, 100, 110 + i * 30, 110]}
          for i in range(2)]
    _apply(doc, autocount.count_marks(h, "Light fixture", doc))
    h = [{"page": 2, "rect": [100 + i * 30, 100, 110 + i * 30, 110]}
         for i in range(4)]
    _apply(doc, autocount.count_marks(h, "Light fixture", doc))
    _apply(doc, autocount.count_marks(recs, "DUPLEX RECEPTACLE", doc))
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from test_bidlines_dec30 import bid_form_page
    bid_form_page(doc)
    estimate.write_prices(doc, {estimate.key_of("Light fixture", "count",
                                                "ea"): {"unit_cost": 100}})
    doc.save(path)
    return path


if __name__ == "__main__":
    work = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(work, exist_ok=True)
    print(make(os.path.join(work, "Made-up Alternates.pdf")))
