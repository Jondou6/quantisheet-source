"""Stitch Sheets at Match Lines on phones, tablets and the web (Dec 23):
PDF Tools > Pages finds the runs of sheets that share match lines
(webapi_pdf.stitch_find) and makes the joined strip as a new PDF
(stitch_make), as the desktop's Takeoff > Stitch Sheets does. Browser run:
tools/web_test/stitch_run.js with the file made here
(python3 tests/test_web_stitch_dec23.py OUT.pdf). Not a real drawing."""
import os
import sys

import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from app import annotate, webapi  # noqa: E402
from test_stitch import _road, _sheet  # noqa: E402,F401


def made_up(path, scale=True):
    """The made-up road of test_stitch: three sheets cut at STA 8+00 and
    16+00, the third turned a quarter turn; 10 points to the foot."""
    doc = fitz.open()
    spec = [(0.0, 900.0, [800.0], "C-1", ["C-2"], 0.0, False, (60.0, 540.0)),
            (700.0, 1700.0, [800.0, 1600.0], "C-2", ["C-1", "C-3"], 37.0,
             False, (120.0, 470.0)),
            (1500.0, 2400.0, [1600.0], "C-3", ["C-2"], -15.0, True,
             (90.0, 520.0))]
    for x0, x1, cuts, num, see, dy, turned, ll in spec:
        _sheet(doc, x0, x1, cuts, num, see, dy, turned, ll)
    if scale:
        annotate._set_scale(doc, 0, {"ppu": 10.0, "unit": "ft"})
    doc.save(path)
    return path


def test_find_and_make(tmp_path):
    job = made_up(str(tmp_path / "road.pdf"))
    runs = webapi.CALLS["stitch_find"](job)["runs"]
    assert [r["pages"] for r in runs] == [[0, 1, 2]]
    assert "8+00" in runs[0]["label"] and "16+00" in runs[0]["label"]
    out = str(tmp_path / "strip.pdf")
    r = webapi.CALLS["stitch_make"](job, out, [0, 1, 2])
    assert r["pages"] == [0, 1, 2] and r["scale"]["ppu"] == 10.0
    assert "3 sheets joined into one page" in r["lines"][0]
    strip = fitz.open(out)
    assert len(strip) == 1 and strip[0].rect.width > 2000
    assert annotate.read_scales(strip)[0]["ppu"] == 10.0
    assert len(fitz.open(job)) == 3            # the job isn't changed


def test_no_match_lines(tmp_path):
    d = fitz.open()
    d.new_page().insert_text((72, 72), "no match lines here")
    d.save(str(tmp_path / "plain.pdf"))
    assert webapi.CALLS["stitch_find"](str(tmp_path / "plain.pdf"))["runs"] == []


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("stitch_find"' in js and 'call("stitch_make"' in js
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt"), encoding="utf-8").read().split()
    assert "app.stitch" in mods


if __name__ == "__main__":
    made_up(sys.argv[1])
