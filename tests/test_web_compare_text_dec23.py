"""Compare Text With on phones, tablets and the web (Dec 23): PDF Tools >
Pages runs the desktop's versions.compare through webapi_pdf.compare_text:
removed and added lines page by page and the report PDF. Browser run:
tools/web_test/ctext_run.js with the files made here
(python3 tests/test_web_compare_text_dec23.py DIR). Not a real spec."""
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import webapi  # noqa: E402


def made_up(folder):
    """spec-rev0.pdf and spec-rev1.pdf: page 1's board line changed, page 2
    the same."""
    out = []
    for name, line in (("spec-rev0.pdf", "Use 5/8 in. Type X board"),
                       ("spec-rev1.pdf", "Use 1/2 in. moisture resistant board")):
        d = fitz.open()
        p = d.new_page()
        p.insert_text((72, 100), "Section 09 29 00 Gypsum Board (made up)")
        p.insert_text((72, 120), line)
        d.new_page().insert_text((72, 100), "Section 09 91 23 Painting (made up)")
        d.save(os.path.join(folder, name))
        out.append(os.path.join(folder, name))
    return out


def test_compare(tmp_path):
    a, b = made_up(str(tmp_path))
    rep = str(tmp_path / "r.pdf")
    r = webapi.CALLS["compare_text"](a, b, rep)
    assert (r["changed"], r["removed"], r["added"]) == (1, 1, 1)
    assert r["pages"] == [{"page": 1, "lines": [["-", "Use 5/8 in. Type X board"],
                                                 ["+", "Use 1/2 in. moisture resistant board"]]}]
    t = fitz.open(rep)[0].get_text()
    assert "- Use 5/8 in. Type X board" in t and "(no text changes)" in t


def test_same(tmp_path):
    a, _b = made_up(str(tmp_path))
    r = webapi.CALLS["compare_text"](a, a, str(tmp_path / "r.pdf"))
    assert r["total"] == 0 and r["pages"] == []


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("compare_text"' in js
    assert "app.versions" in open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()


if __name__ == "__main__":
    made_up(sys.argv[1])
