"""Find and Replace Text, Enhance Scans and Read Aloud (Dec 12, the
Dec 12). Made-up pages only."""
import os
import sys

import fitz
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import findreplace as fr, scanfix  # noqa: E402

try:
    from test_gui import win, qapp, ANSWERS  # noqa: F401,E402
except Exception:                                         # noqa: BLE001
    pass


def _text_doc():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Project: Riverbend Library, Riverbend, OH",
                  fontsize=12, fontname="helv")
    p.insert_text((72, 130), "Bid date December 18, 2026 at 2:00 PM",
                  fontsize=11, fontname="tiro", color=(0.8, 0, 0))
    p.insert_text((72, 160), "Riverbender Supply (not the town)",
                  fontsize=10, fontname="helv")
    p.draw_line((72, 140), (400, 140))
    d.new_page().insert_text((72, 100), "Owner: City of Riverbend",
                             fontsize=12)
    return d


def test_find_counts_case_and_whole_words():
    d = _text_doc()
    assert len(fr.find(d, "riverbend")) == 4
    assert len(fr.find(d, "riverbend", case=True)) == 0
    assert len(fr.find(d, "Riverbend", whole=True)) == 3
    h = fr.find(d, "December 18")[0]
    assert h["page"] == 0 and h["id"] == "0:0"
    with pytest.raises(ValueError):
        fr.find(d, "   ")


def test_replace_keeps_size_colour_and_line_work():
    d = _text_doc()
    assert fr.replace(d, "Riverbend", "Oakridge", whole=True) == 3
    assert d[0].get_text(sort=True).split("\n")[0] == \
        "Project: Oakridge Library, Oakridge, OH"
    assert "Riverbender Supply" in d[0].get_text()          # not whole
    assert "City of Oakridge" in d[1].get_text()
    assert len(d[0].get_drawings()) == 1                   # line kept
    assert fr.replace(d, "December 18", "January 8") == 1
    span = [s for b in d[0].get_text("dict")["blocks"]
            for li in b["lines"] for s in li["spans"]
            if "January" in s["text"]][0]
    assert span["size"] == pytest.approx(11, abs=0.01)
    assert span["color"] == 0xcc0000
    assert span["origin"][0] == pytest.approx(72, abs=0.5)


def test_replace_only_the_ticked_ones_and_a_long_word_shrinks():
    d = _text_doc()
    hits = fr.find(d, "Riverbend", whole=True)
    assert fr.replace(d, "Riverbend", "X", whole=True,
                      only=[hits[0]["id"]]) == 1
    assert d[0].get_text(sort=True).split("\n")[0] == \
        "Project: X Library, Riverbend, OH"
    long_ = "Very Much Longer Name Than Before"
    fr.replace(d, "Owner: City of Riverbend", "Owner: " + long_)
    s = [s for b in d[1].get_text("dict")["blocks"] for li in b["lines"]
         for s in li["spans"]][0]
    assert s["text"].startswith("Owner: Very") and s["size"] < 12


def _scan(angle=3.0, rot=0):
    import cv2
    img = np.full((1100, 850), 200, np.uint8)
    for i in range(20):
        cv2.putText(img, f"LINE {i} THE QUICK BROWN FOX 0123",
                    (60, 80 + i * 48), cv2.FONT_HERSHEY_SIMPLEX, 1.0, 20, 2)
    m = cv2.getRotationMatrix2D((425, 550), -angle, 1.0)
    img = cv2.warpAffine(img, m, (850, 1100), borderValue=200)
    rng = np.random.default_rng(1)
    for _ in range(300):
        img[rng.integers(0, 1100), rng.integers(0, 850)] = 0
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.insert_image(p.rect, stream=cv2.imencode(".png", img)[1].tobytes())
    p.add_rect_annot(fitz.Rect(50, 50, 100, 100))
    p.set_rotation(rot)
    d.new_page().insert_text((72, 72), "A typed page, not a scan")
    return d


def test_skew_found_and_fixed():
    d = _scan(3.0)
    pix = d[0].get_pixmap(dpi=100, colorspace=fitz.csGRAY, annots=False)
    g = np.frombuffer(pix.samples, np.uint8).reshape(
        pix.height, pix.stride)[:, :pix.width]
    assert abs(abs(scanfix.skew_angle(g)) - 3.0) < 0.3
    rep = scanfix.enhance(d)
    assert abs(abs(rep[0]["angle"]) - 3.0) < 0.3
    assert rep[1] == {"page": 1, "skipped": "not a scan"}
    assert len(list(d[0].annots())) == 1                   # markup kept
    pix = d[0].get_pixmap(dpi=100, colorspace=fitz.csGRAY, annots=False)
    g = np.frombuffer(pix.samples, np.uint8).reshape(
        pix.height, pix.stride)[:, :pix.width]
    assert np.median(g) == 255                             # white paper
    assert abs(scanfix.skew_angle(g)) < 0.3                # straight now
    assert "typed page" in d[1].get_text()


def test_a_turned_page_stays_turned():
    d = _scan(2.0, rot=90)
    before = d[0].get_pixmap(dpi=40)
    scanfix.enhance(d, [0])
    after = d[0].get_pixmap(dpi=40)
    assert (before.width, before.height) == (after.width, after.height)
    assert d[0].rotation == 90


def test_the_menus_and_dialogs(win, tmp_path):
    path = tmp_path / "job.pdf"
    _text_doc().save(path)
    assert win.open_path(str(path))
    dlg = win.find_replace_text(show=False)
    dlg.find.setText("Riverbend")
    dlg.whole.setChecked(True)
    assert len(dlg.search()) == 3
    dlg.list.item(2).setCheckState(dlg.list.item(2).checkState().__class__(0))
    dlg.repl.setText("Oakridge")
    assert dlg.replace(only_ticked=True) == 2
    v = win._view
    assert "City of Riverbend" not in v.doc[0].get_text()
    assert len(dlg.hits) == 1
    win.undo()
    assert v.doc[0].get_text().count("Riverbend") == 3
    assert win.read_aloud_text(0).startswith("Project: Riverbend Library")


def test_enhance_scans_from_the_window(win, tmp_path):
    path = tmp_path / "scan.pdf"
    _scan(3.0).save(path)
    assert win.open_path(str(path))
    got = win.enhance_scans({"deskew": True, "despeckle": True,
                             "whiten": True, "black_white": False},
                            all_pages=True)
    assert len(got) == 1 and abs(abs(got[0]["angle"]) - 3) < 0.3
    assert win._view.dirty
