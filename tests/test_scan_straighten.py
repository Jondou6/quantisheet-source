"""Straighten Scanned Pages (Dec 10: other PDF programs straighten scans; Check
Scan Quality only said a page was tilted). Every scan here is made up: a
drawn sheet of notes turned a known angle and put on a page as a picture,
the way a scanner would."""
import json
import math
import os
import sys

import fitz
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("cv2")

from app import ocr_quality, scan_check, scan_straighten  # noqa: E402


def _sheet(tilt, size=(792, 612), corner_ink=False):
    """A picture of a made-up sheet whose lines are tilted `tilt` degrees
    (positive: they run up toward the right)."""
    src = fitz.open()
    p = src.new_page(width=size[0], height=size[1])
    for i in range(12):
        p.insert_text((70, 80 + i * 40),
                      f"MADE-UP NOTE {i + 1}: PROVIDE 5/8 TYPE X GYP BD AT "
                      "CORRIDOR WALLS", fontsize=11)
    p.draw_rect(fitz.Rect(60, 40, size[0] - 60, size[1] - 40), width=1.5)
    a = math.radians(tilt)
    c, s = math.cos(a), math.sin(a)
    cx, cy = size[0] / 2, size[1] / 2
    p.wrap_contents()
    fitz.TOOLS._insert_contents(
        p, ("q %f %f %f %f %f %f cm\n" % (
            c, s, -s, c, cx - c * cx + s * cy, cy - s * cx - c * cy)).encode(),
        False)
    fitz.TOOLS._insert_contents(p, b"\nQ\n", True)
    if corner_ink:              # scanner shadow in two corners of the scan
        p.draw_rect(fitz.Rect(0, 0, 30, 30), fill=(0, 0, 0))
        p.draw_rect(fitz.Rect(size[0] - 30, size[1] - 30, *size), fill=(0, 0, 0))
    return p.get_pixmap(dpi=150, colorspace=fitz.csGRAY)


def _scans(tilts, rotate=0, **kw):
    d = fitz.open()
    for t in tilts:
        page = d.new_page(width=792, height=612)
        page.insert_image(page.rect, pixmap=_sheet(t, **kw))
        if rotate:
            page.set_rotation(rotate)
    return d


def _skew(page):
    return ocr_quality.estimate_skew_degrees(scan_check._gray(page))


def test_tilted_scans_come_out_level_and_keep_their_size():
    d = _scans((2.4, -1.3, 0.0))
    rows = scan_straighten.find(d)
    assert [r["skew"] for r in rows] == [2.4, -1.3, 0.0]
    assert [r["can"] for r in rows] == [True, True, False]
    sizes = [tuple(p.rect) for p in d]
    res = scan_straighten.straighten(d)
    assert [x["page"] for x in res["done"]] == [1, 2]
    assert all(abs(x["after"]) <= 0.2 and not x["grew"] for x in res["done"])
    assert res["skipped"] == [{"page": 3, "reason": "already level"}]
    assert [tuple(p.rect) for p in d] == sizes
    # the saved file reads back level too
    back = fitz.open(stream=d.tobytes(), filetype="pdf")
    assert all(abs(_skew(p)) <= 0.2 for p in back)
    # and a second run finds nothing left to do
    assert scan_straighten.straighten(back)["done"] == []


@pytest.mark.parametrize("rotate", [90, 180, 270])
def test_pages_shown_turned_are_straightened_the_right_way(rotate):
    d = _scans((2.0, -1.5), rotate=rotate)
    before = [_skew(p) for p in d]
    assert all(abs(b) >= 1.4 for b in before)
    res = scan_straighten.straighten(d)
    assert len(res["done"]) == 2
    assert all(abs(_skew(p)) <= 0.2 for p in d)


def test_the_picture_is_not_remade():
    """The scan's own picture is the same object, byte for byte: only the
    page's drawing commands changed."""
    d = _scans((2.4,))
    xref = d[0].get_images()[0][0]
    before = d.xref_stream_raw(xref)
    scan_straighten.straighten(d)
    assert d[0].get_images()[0][0] == xref
    assert d.xref_stream_raw(xref) == before


def test_ink_at_the_corners_is_kept_by_growing_the_page():
    d = _scans((2.4,), corner_ink=True)
    w, h = d[0].rect.width, d[0].rect.height
    res = scan_straighten.straighten(d)
    assert res["done"][0]["grew"] is True
    assert d[0].rect.width >= w and d[0].rect.height > h
    assert d[0].rect.height - h < 60          # a little larger, no more
    # both corner squares are still wholly on the page
    pix = d[0].get_pixmap(dpi=72, colorspace=fitz.csGRAY)
    dark = sum(1 for v in pix.samples if v < 80)
    assert dark >= 2 * 30 * 30 * 0.9
    assert any("made a little larger" in line
               for line in scan_straighten.summary(res))


def test_a_page_with_markups_or_its_own_text_is_left_alone():
    d = _scans((2.4, 2.4))
    d[0].add_line_annot((100, 100), (300, 100))
    plain = d.new_page(width=792, height=612)
    plain.insert_text((72, 72), "A page with its own text, not a scan")
    raw = [d.xref_get_key(p.xref, "Contents") for p in d]
    res = scan_straighten.straighten(d)
    assert [x["page"] for x in res["done"]] == [2]
    assert res["skipped"][0]["page"] == 1
    assert "markups" in res["skipped"][0]["reason"]
    assert d.xref_get_key(d[0].xref, "Contents") == raw[0]
    assert d.xref_get_key(d[2].xref, "Contents") == raw[2]
    assert abs(_skew(d[0])) > 2 and abs(_skew(d[1])) <= 0.2
    lines = scan_straighten.summary(res)
    assert lines[0] == "Straightened 1 scanned page(s):"
    assert any(line.startswith("  Page 1: has markups") for line in lines)


def test_a_page_that_does_not_come_out_straighter_is_put_back(monkeypatch):
    d = _scans((2.4,))
    keys = {k: d.xref_get_key(d[0].xref, k)
            for k in ("Contents", "MediaBox", "CropBox")}
    # turn it the wrong way on purpose
    real = scan_straighten._turn
    monkeypatch.setattr(scan_straighten, "_turn",
                        lambda doc, page, deg: real(doc, page, -deg))
    res = scan_straighten.straighten(d)
    assert res["done"] == []
    assert "left as it was" in res["skipped"][0]["reason"]
    assert {k: d.xref_get_key(d[0].xref, k) for k in keys} == keys
    assert _skew(d[0]) == 2.4


def test_only_the_pages_asked_for():
    d = _scans((2.4, 2.4))
    res = scan_straighten.straighten(d, pages=[1])
    assert [x["page"] for x in res["done"]] == [2]
    assert abs(_skew(d[0])) > 2


def test_the_web_version_runs_the_same_code(tmp_path):
    from app import webapi, webapi_pdf  # noqa: F401
    src, out = str(tmp_path / "in.pdf"), str(tmp_path / "out.pdf")
    _scans((2.4, 0.0)).save(src)
    got = json.loads(webapi.call("pages_straighten",
                                 json.dumps({"path": src, "out": out})))
    assert got["ok"] and got["count"] == 1, got
    assert got["lines"][0] == "Straightened 1 scanned page(s):"
    assert abs(_skew(fitz.open(out)[0])) <= 0.2
    # nothing to do: no file is written and the page is not reloaded
    out2 = str(tmp_path / "out2.pdf")
    got = json.loads(webapi.call("pages_straighten",
                                 json.dumps({"path": out, "out": out2})))
    assert got["ok"] and got["count"] == 0 and not os.path.exists(out2)
    js = open(os.path.join(os.path.dirname(__file__), "..", "web_app",
                           "web-pdf.js"), encoding="utf-8").read()
    assert '"pages_straighten"' in js and "Straighten Scanned Pages" in js


# ---- the desktop ---------------------------------------------------------------

from test_gui import win, qapp  # noqa: F401,E402


def _menu_texts(menu):
    out = []
    for a in menu.actions():
        out.append(a.text())
        if a.menu():
            out += _menu_texts(a.menu())
    return out


def test_the_menu_command_straightens_and_undo_puts_it_back(win, tmp_path):
    assert "Straighten Scanned Pages…" in _menu_texts(win.menuBar())
    path = str(tmp_path / "Made-up tilted scan.pdf")
    _scans((2.4, 0.0)).save(path)
    win.open_path(path)
    v = win._view
    res = win.straighten_scans(all_pages=True, show=False)
    assert [x["page"] for x in res["done"]] == [1]
    assert abs(_skew(v.doc[0])) <= 0.2
    win.undo()
    assert abs(_skew(win._view.doc[0])) > 2


def test_check_scan_quality_offers_the_fix(win, tmp_path):
    path = str(tmp_path / "Made-up tilted scan 2.pdf")
    _scans((2.4,)).save(path)
    win.open_path(path)
    called = []
    win.straighten_scans = lambda *a, **k: called.append(1)
    dlg = win.scan_quality(show=False, languages=ocr_quality.LanguagePacks(("eng",), True))
    assert dlg.fix is not None and "Straighten" in dlg.fix.text()
    dlg.fix.click()
    assert called == [1]
