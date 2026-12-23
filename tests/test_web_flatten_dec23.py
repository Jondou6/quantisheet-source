"""Flatten Markups & Fields on phones, tablets and the web (Dec 23): PDF
Tools > Pages runs the desktop's pdfcore.flatten through
webapi_pdf.flatten_info / flatten. Browser run: tools/web_test/flatten_run.js
with the file made here (python3 tests/test_web_flatten_dec23.py OUT.pdf)."""
import json
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import webapi  # noqa: E402


def made_up(path, webmarks=False):
    """A rectangle and a note, and a filled text field. Not a real form."""
    d = fitz.open()
    p = d.new_page()
    p.add_rect_annot(fitz.Rect(50, 50, 150, 120)).update()
    p.add_freetext_annot(fitz.Rect(200, 50, 400, 90), "MADE UP NOTE").update()
    w = fitz.Widget()
    w.field_name, w.field_type = "Name", fitz.PDF_WIDGET_TYPE_TEXT
    w.rect, w.field_value = fitz.Rect(50, 200, 250, 230), "Made Up Co"
    p.add_widget(w)
    if webmarks:
        d.embfile_add("quantisheet_webmarks.json", json.dumps(
            {"marks": [{"page": 0, "type": "count", "pts": [[10, 10]]}]}).encode())
    d.save(path)
    return path


def test_counts_and_flatten(tmp_path):
    job = made_up(str(tmp_path / "f.pdf"), webmarks=True)
    assert webapi.CALLS["flatten_info"](job) == {"markups": 2, "fields": 1, "takeoff": 0}
    out = str(tmp_path / "o.pdf")
    r = webapi.CALLS["flatten"](job, out)
    assert r["markups"] == 2 and r["fields"] == 1
    pg = fitz.open(out)[0]
    assert not list(pg.annots()) and not list(pg.widgets())
    assert "MADE UP NOTE" in pg.get_text() and "Made Up Co" in pg.get_text()
    # the web's own takeoff is kept apart and stays a takeoff
    assert "quantisheet_webmarks.json" in fitz.open(out).embfile_names()


def test_fields_only(tmp_path):
    out = str(tmp_path / "o.pdf")
    webapi.CALLS["flatten"](made_up(str(tmp_path / "f.pdf")), out, markups=False)
    pg = fitz.open(out)[0]
    assert len(list(pg.annots())) == 2 and not list(pg.widgets())


def test_nothing_to_flatten(tmp_path):
    d = fitz.open()
    d.new_page()
    d.save(str(tmp_path / "e.pdf"))
    assert webapi.CALLS["flatten"](str(tmp_path / "e.pdf"), str(tmp_path / "o.pdf"))["unchanged"]


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("flatten_info"' in js and 'call("flatten"' in js


if __name__ == "__main__":
    made_up(sys.argv[1])
