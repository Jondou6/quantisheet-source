"""A made-up three-page PDF of words for read_run.js:

    python3 tools/web_test/read_made_up.py WORK

writes WORK/Made-up Words.pdf: notes on page 1, nothing on page 2, one
sentence on page 3."""
import os
import sys

import fitz


def make(work):
    os.makedirs(work, exist_ok=True)
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "GENERAL NOTES:", fontsize=14)
    p.insert_text((72, 130), "Verify all dimensions in the field.",
                  fontsize=11)
    p.insert_text((72, 150), "Patch and repair existing finishes to match",
                  fontsize=11)
    p.insert_text((72, 166), "adjacent surfaces", fontsize=11)
    d.new_page()
    d.new_page().insert_text((72, 100), "Second sheet of words here.",
                             fontsize=12)
    out = os.path.join(work, "Made-up Words.pdf")
    d.save(out)
    return out


if __name__ == "__main__":
    print(make(sys.argv[1] if len(sys.argv) > 1 else "."))
