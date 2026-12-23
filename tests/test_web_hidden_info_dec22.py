"""Remove Hidden Information on phones, tablets and the web (Dec 22):
PDF Tools > Pages runs the desktop's pdfcore2.sanitize and verify_clean
through webapi_pdf.sanitize. Browser run: tools/web_test/hidden_run.js."""
import os

import fitz

from app import webapi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _made_up(tmp_path):
    d = fitz.open()
    for name in ("A1.1", "A2.1"):
        d.new_page(width=1728, height=1152).insert_text((72, 100), name, fontsize=28)
    d.set_metadata({"author": "Pat Madeup", "title": "Made-up job"})
    d.embfile_add("notes.txt", b"made up")
    d[0].insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(72, 80, 200, 110),
                      "uri": "https://example.com"})
    p = str(tmp_path / "in.pdf")
    d.save(p)
    return p


def test_sanitize_cleans_and_checks(tmp_path):
    src = _made_up(tmp_path)
    out = str(tmp_path / "out.pdf")
    r = webapi.CALLS["sanitize"](src, out)
    assert r["out"] == out and not r["bad"] and not r["proof_bad"] and r["failed"] == []
    items = [row[1] for row in r["rows"]]
    assert any("Attached files" in i for i in items)
    assert any("Document properties" in i for i in items)
    assert all(row[0] == "PASS" for row in r["rows"])
    o = fitz.open(out)
    assert not o.metadata.get("author") and not o.metadata.get("title")
    assert o.embfile_count() == 0 and not o[0].get_links()
    assert len(o) == 2 and "A1.1" in o[0].get_text()


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert "Remove Hidden Information" in js and 'write("sanitize"' in js
    assert "Redaction proof" in js
