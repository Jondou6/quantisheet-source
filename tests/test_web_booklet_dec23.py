"""Booklet / N-up on phones, tablets and the web (Dec 23): PDF Tools > Pages
runs the desktop's booklet.write through webapi_pdf.booklet. Browser run:
tools/web_test/booklet_run.js with the file made here
(python3 tests/test_web_booklet_dec23.py OUT.pdf)."""
import os
import sys

import fitz
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import webapi  # noqa: E402


def made_up(path):
    """Six letter pages, numbered, with a rectangle markup on page 1."""
    d = fitz.open()
    for i in range(6):
        d.new_page(width=612, height=792).insert_text((72, 300), f"Made-up page {i + 1}", fontsize=30)
    d[0].add_rect_annot(fitz.Rect(50, 50, 150, 120)).update()
    d.save(path)
    return path


def test_layouts(tmp_path):
    job = made_up(str(tmp_path / "j.pdf"))
    want = {"booklet": (2, 4, (1224, 792)), "2up": (3, 3, (792, 612)), "4up": (2, 2, (612, 792))}
    for mode, (sheets, sides, size) in want.items():
        out = str(tmp_path / f"{mode}.pdf")
        r = webapi.CALLS["booklet"](job, out, mode)
        o = fitz.open(out)
        assert (r["sheets"], r["sides"], len(o)) == (sheets, sides, sides)
        assert (round(o[0].rect.width), round(o[0].rect.height)) == size
    assert len(fitz.open(job)) == 6                     # the job isn't changed


def test_paper_and_refusals(tmp_path):
    job = made_up(str(tmp_path / "j.pdf"))
    out = str(tmp_path / "o.pdf")
    webapi.CALLS["booklet"](job, out, "2up", paper="tabloid")
    assert round(fitz.open(out)[0].rect.width) == 1224
    with pytest.raises(ValueError):
        webapi.CALLS["booklet"](job, out, "9up")
    with pytest.raises(ValueError):
        webapi.CALLS["booklet"](job, out, "2up", paper="b5")


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("booklet"' in js
    assert "app.booklet" in open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()


if __name__ == "__main__":
    made_up(sys.argv[1])
