"""Does PyMuPDF's select() drop a PDF's embedded files? (Nov 30: the
cause of lost takeoff data on a several-page reorder.) Made-up PDF only.
python tools/diag_select_files.py"""
import sys

import fitz


def main():
    d = fitz.open()
    for _ in range(4):
        d.new_page()
    d.embfile_add("quantisheet_scale.json", b"{}")
    d.embfile_add("notes.txt", b"x")
    print("before select:", sorted(d.embfile_names()))
    d.select([1, 0, 2, 3])
    print("after select, raw PyMuPDF:", sorted(d.embfile_names()))
    from os.path import dirname, abspath
    sys.path.insert(0, dirname(dirname(abspath(__file__))))
    from app import pagetools
    e = fitz.open()
    for _ in range(4):
        e.new_page()
    e.embfile_add("quantisheet_scale.json", b"{}")
    e.embfile_add("notes.txt", b"x")
    pagetools.reorder(e, [1, 0, 2, 3])
    print("after QuantiSheet's reorder:", sorted(e.embfile_names()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
