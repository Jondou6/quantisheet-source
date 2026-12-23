"""Header & Footer, Page Numbers, Bates Numbering and Watermark on phones,
tablets and the web (Dec 23): PDF Tools > Pages runs the desktop's
pdfcore.header_footer and page_ops through webapi_pdf. Browser run:
tools/web_test/pagemarks_run.js with the file made here
(python3 tests/test_web_page_marks_dec23.py OUT.pdf)."""
import os
import sys

import fitz
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import webapi  # noqa: E402


def made_up(path, pages=3):
    d = fitz.open()
    for i in range(pages):
        d.new_page().insert_text((72, 300), f"Made-up sheet {i + 1}")
    d.save(path)
    return path


def _text(path):
    return [pg.get_text() for pg in fitz.open(path)]


def test_header_footer_and_page_numbers(tmp_path):
    job, out = made_up(str(tmp_path / "j.pdf")), str(tmp_path / "o.pdf")
    r = webapi.CALLS["header_footer"](job, out, {"bottom_center": "Page {page} of {pages}",
                                                 "top_left": "{file}", "nowhere": "x"},
                                      start=1, file="Made Up Set.pdf")
    assert r["count"] == 3
    t = _text(out)
    assert "Page 2 of 3" in t[1] and "Made Up Set.pdf" in t[0] and "job" not in t[0]
    with pytest.raises(ValueError):
        webapi.CALLS["header_footer"](job, out, {"top_left": "  "})


def test_bates(tmp_path):
    out = str(tmp_path / "o.pdf")
    r = webapi.CALLS["bates"](made_up(str(tmp_path / "j.pdf")), out, "ABC", 7)
    assert (r["count"], r["first"], r["last"]) == (3, "ABC000007", "ABC000009")
    assert "ABC000008" in _text(out)[1]


def test_watermark(tmp_path):
    out = str(tmp_path / "o.pdf")
    webapi.CALLS["watermark"](made_up(str(tmp_path / "j.pdf")), out, "NOT FOR CONSTRUCTION", 30)
    assert all("NOT FOR CONSTRUCTION" in t for t in _text(out))
    with pytest.raises(ValueError):
        webapi.CALLS["watermark"](out, out + "2", " ")


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    for c in ('write("header_footer"', 'write("bates"', 'write("watermark"'):
        assert c in js


if __name__ == "__main__":
    made_up(sys.argv[1])
