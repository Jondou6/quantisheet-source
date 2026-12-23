"""Replace Pages on phones, tablets and the web (Dec 23): PDF Tools > Pages
runs the desktop's pdfcore2.replace_pages through webapi_pdf.pages_replace;
takeoff measured in the browser on a replaced sheet is flagged revised.
Browser run: tools/web_test/replace_run.js with the files made here
(python3 tests/test_web_replace_pages_dec23.py DIR). Not real drawings."""
import json
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import annotate, webapi, webmarks  # noqa: E402


def made_up(folder):
    """set.pdf (three sheets, A-2 at 10 pt/ft, a web count on A-2 and one
    on A-1) and addendum.pdf (a cover and a revised A-2)."""
    s, a = os.path.join(folder, "set.pdf"), os.path.join(folder, "addendum.pdf")
    d = fitz.open()
    for i in range(3):
        d.new_page().insert_text((72, 300), f"Old sheet A-{i + 1}")
    annotate._set_scale(d, 1, {"ppu": 10.0, "unit": "ft"})
    d.embfile_add(webmarks.EMBEDDED, json.dumps({"marks": [
        {"page": 1, "type": "count", "group": "Outlets", "pts": [[100, 100]]},
        {"page": 0, "type": "count", "group": "Outlets", "pts": [[100, 100]]}]}).encode())
    d.save(s)
    e = fitz.open()
    e.new_page().insert_text((72, 300), "Addendum 1 cover")
    e.new_page().insert_text((72, 300), "Revised sheet A-2")
    e.save(a)
    return s, a


def test_replace(tmp_path):
    s, a = made_up(str(tmp_path))
    out = str(tmp_path / "o.pdf")
    r = webapi.CALLS["pages_replace"](s, out, a, 1, 1, 1)
    assert r["count"] == 1 and r["flagged"] == 1
    o = fitz.open(out)
    assert [p.get_text().strip() for p in o] == ["Old sheet A-1", "Revised sheet A-2", "Old sheet A-3"]
    assert annotate.read_scales(o)[1]["ppu"] == 10.0            # keeps its scale
    marks = webmarks.read_embedded(o)["marks"]
    assert marks[0].get("revised") is True and "revised" not in marks[1]


def test_bad_page(tmp_path):
    import pytest
    s, a = made_up(str(tmp_path))
    with pytest.raises(ValueError):
        webapi.CALLS["pages_replace"](s, str(tmp_path / "o.pdf"), a, 7, 1, 0)


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'write("pages_replace"' in js


if __name__ == "__main__":
    made_up(sys.argv[1])
