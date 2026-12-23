"""The "other copy" for daily_run.js's Merge Another Copy step (Dec 22):
the made-up plan with one punch item pinned on page 1 and one daily log,
as if the office had changed its own copy.

    python3 tools/web_test/merge_made_up.py PLAN.pdf OUT.pdf
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def main(plan, out):
    import fitz
    from app import fielddaily, fieldpins
    doc = fitz.open(plan)
    fieldpins.punch_here(doc, 0, (200, 200), {
        "description": "Office copy: patch drywall at door 12",
        "assignee": "Made-up Drywall"})
    fielddaily.save_day(doc, {"date": "2099-02-01", "work": "Office copy day",
                              "manpower": [{"company": "Made-up Framing",
                                            "workers": 5}]})
    doc.save(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
