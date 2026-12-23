"""Import Markups (PDF or XFDF) and Export Markups (XFDF) on phones,
tablets and the web (Dec 23): PDF Tools > Pages runs the desktop's
annotate.import_ops and xfdf.py through webapi_pdf. Browser run:
tools/web_test/xfdf_run.js with the files made here
(python3 tests/test_web_markups_xfdf_dec23.py DIR)."""
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import webapi  # noqa: E402


def made_up(folder):
    """plain.pdf (two blank made-up sheets) and marked.pdf, the same with a
    rectangle on page 1 and a note on page 2."""
    plain, marked = os.path.join(folder, "plain.pdf"), os.path.join(folder, "marked.pdf")
    d = fitz.open()
    for i in range(2):
        d.new_page().insert_text((72, 300), f"Made-up sheet {i + 1}")
    d.save(plain)
    c = fitz.open(plain)
    c[0].add_rect_annot(fitz.Rect(50, 50, 150, 120)).update()
    c[1].add_freetext_annot(fitz.Rect(200, 50, 400, 90), "MADE UP NOTE").update()
    c.save(marked)
    return plain, marked


def _kinds(path):
    return [[a.type[1] for a in pg.annots()] for pg in fitz.open(path)]


def test_round_trip(tmp_path):
    plain, marked = made_up(str(tmp_path))
    x = str(tmp_path / "m.xfdf")
    assert webapi.CALLS["markups_export"](marked, x)["count"] == 2
    assert "<xfdf" in open(x, encoding="utf-8").read()
    for other, name in ((marked, "marked.pdf"), (x, "m.xfdf")):
        out = str(tmp_path / ("o-" + name + ".pdf"))
        r = webapi.CALLS["markups_import"](plain, out, other, name)
        assert r["count"] == 2 and _kinds(out) == [["Square"], ["FreeText"]]


def test_nothing_to_import(tmp_path):
    plain, _m = made_up(str(tmp_path))
    r = webapi.CALLS["markups_import"](plain, str(tmp_path / "o.pdf"), plain, "plain.pdf")
    assert r["unchanged"] and r["count"] == 0


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("markups_import"' in js and 'call("markups_export"' in js
    assert "app.xfdf" in open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()


if __name__ == "__main__":
    made_up(sys.argv[1])
