"""Try the Bid-Day Spec Checklist's reader on a spec book on this PC.

    python tools/diag_specgap.py "<spec book.pdf>" [job.pdf]

Prints counts and a few sample items only; nothing is written anywhere.
(Real spec books stay on the PC - never copy their text into the repo.)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv):
    import fitz
    from app import specgap
    argv = [a.strip("\"'") for a in argv]
    spec = fitz.open(argv[0])
    if len(argv) > 1 and argv[1].startswith("--dump"):
        secs = __import__("app.specs", fromlist=["x"]).find_sections(spec)
        for s in secs[int(argv[2]):int(argv[2]) + 2]:
            print("==", s["number"], s["title"], s["start"], s["end"])
            for pno in range(s["start"], min(s["end"], s["start"] + 2) + 1):
                for t, _r in specgap.page_lines(spec[pno])[:70]:
                    print("   |", t[:90])
        return 0
    items, secs = specgap.read_book(spec)
    print(f"sections {len(secs)}, required items {len(items)}")
    kinds = {}
    for it in items:
        kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
    print("by kind", kinds)
    per = {}
    for it in items:
        per[it["section"]] = per.get(it["section"], 0) + 1
    print("sections with no items:",
          sum(1 for s in secs if s["division"] not in ("00", "01")
              and s["number"] not in per))
    for it in items[:: max(1, len(items) // 25)][:25]:
        print(f"  {it['section']:>10} {it['kind']:<8} {it['text'][:70]}")
    if len(argv) > 1:
        job = fitz.open(argv[1])
        rep = specgap.checklist(job, items=items, secs=secs)
        print(specgap.summary(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
