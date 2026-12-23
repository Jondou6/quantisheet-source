"""Check Scan Quality on phones, tablets and the web (Dec 22): PDF Tools >
Text & Scans runs the desktop's scan_check through webapi_pdf.scan_quality,
with Straighten Tilted Pages. Browser run: tools/web_test/scanq_run.js with
the file made here (python3 tests/test_web_scan_quality_dec22.py OUT.pdf)."""
import os
import sys

import fitz
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import webapi  # noqa: E402

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")


def _scan(dpi, angle):
    w, h = int(8.5 * dpi), int(11 * dpi)
    img = np.full((h, w), 255, np.uint8)
    for y in range(int(dpi), h - int(dpi), max(4, int(dpi / 6))):
        cv2.putText(img, "MADE UP NOTES LINE 123", (int(dpi), y),
                    cv2.FONT_HERSHEY_SIMPLEX, dpi / 150, 0, max(1, int(dpi / 150)))
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
    img = cv2.warpAffine(img, m, (w, h), borderValue=255)
    return cv2.imencode(".png", img)[1].tobytes()


def made_up(path):
    """A sharp straight scan, a coarse tilted one, and a typed page."""
    d = fitz.open()
    for dpi, ang in ((300, 0), (100, 4)):
        p = d.new_page(width=612, height=792)
        p.insert_image(p.rect, stream=_scan(dpi, ang))
    d.new_page().insert_text((72, 72), "typed page")
    d.save(path)
    return path


def test_scan_quality(tmp_path):
    r = webapi.CALLS["scan_quality"](made_up(str(tmp_path / "scans.pdf")))
    assert r["scans"] == 2 and r["poor"] == 1 and r["tilted"] == [1]
    good, bad = r["rows"]
    assert good["dpi"] == 300 and not good["reasons"]
    assert bad["dpi"] == 100 and abs(bad["skew"]) > 3
    assert any("100 DPI" in x for x in bad["reasons"]) and any("tilted" in x for x in bad["reasons"])
    assert "1 of 2 scanned page(s) may read badly" in r["summary"][0]


def test_array_needs_no_pillow(monkeypatch):
    """The web build has no Pillow: a page picture already in numpy is read
    without it (it said "Pillow isn't installed" on every scan before)."""
    from app import ocr_quality
    monkeypatch.setattr(ocr_quality, "Image", None)
    gray, dpi = ocr_quality._load(np.full((40, 30), 200, np.uint8))
    assert gray.shape == (40, 30) and dpi is None


def test_web_page_wiring():
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js"), encoding="utf-8").read()
    assert 'call("scan_quality"' in js and "Straighten Tilted Pages" in js


if __name__ == "__main__":
    made_up(sys.argv[1])
