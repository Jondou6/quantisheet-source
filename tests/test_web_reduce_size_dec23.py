"""Reduce File Size on phones, tablets and the web (Dec 23): PDF Tools >
Pages runs the desktop's pdfcore.reduce_size through
webapi_pdf.reduce_size and saves the smaller copy. Browser run:
tools/web_test/reduce_run.js with the file made here
(python3 tests/test_web_reduce_size_dec23.py OUT.pdf)."""
import os
import sys

import fitz
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import webapi  # noqa: E402

np = pytest.importorskip("numpy")


def made_up(path):
    """Two pages, each a 300 dpi grey picture and lines of made-up text,
    saved without compression: plenty to take off."""
    d = fitz.open()
    for i in range(2):
        p = d.new_page(width=612, height=792)
        img = (np.random.default_rng(i).random((1650, 1275)) * 20 + 220).astype(np.uint8)
        pix = fitz.Pixmap(fitz.csGRAY, 1275, 1650, img.tobytes(), False)
        p.insert_image(p.rect, pixmap=pix)
        for k in range(200):
            p.insert_text((40, 40 + k * 3), f"made up line {k}", fontsize=3)
    d.save(path, deflate=False)
    return path


def test_smaller_copy(tmp_path):
    job, out = made_up(str(tmp_path / "big.pdf")), str(tmp_path / "s.pdf")
    r = webapi.CALLS["reduce_size"](job, out, 100)
    assert r["after"] < r["before"] / 2 and os.path.getsize(out) == r["after"]
    assert len(fitz.open(out)) == 2 and "made up line 5" in fitz.open(out)[0].get_text()
    assert os.path.getsize(job) == r["before"]          # the job isn't changed


def test_already_small(tmp_path):
    d = fitz.open()
    d.new_page()
    d.save(str(tmp_path / "t.pdf"), garbage=4, deflate=True)
    r = webapi.CALLS["reduce_size"](str(tmp_path / "t.pdf"), str(tmp_path / "o.pdf"))
    assert "Already as small" in r["not_smaller"] and not os.path.exists(str(tmp_path / "o.pdf"))


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("reduce_size"' in js


if __name__ == "__main__":
    made_up(sys.argv[1])
