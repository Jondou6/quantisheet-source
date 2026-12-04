"""A callout drawn in the plan and again up the profile is one structure,
also when the profile copy's station can't be read (Nov 23, civil set).
Made-up text and positions only."""
import os
import sys

import fitz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import civiltakeoff as ct  # noqa: E402

R = fitz.Rect


def _item(text, rect):
    return {"id": "MH x", "kind": "manhole", "unnumbered": True,
            "rect": rect, "center": ((rect.x0 + rect.x1) / 2,
                                     (rect.y0 + rect.y1) / 2), "text": text}


LS = [("STA 1+65", R(100, 100, 160, 110)),
      ("1-AIR RELEASE", R(100, 112, 170, 122)),
      ("VALVE & MANHOLE", R(100, 124, 180, 134)),
      ("1-AIR RELEASE", R(500, 600, 510, 670)),        # up the profile
      ("VALVE & MANHOLE", R(512, 600, 522, 680)),
      ("PROFILE", R(800, 900, 860, 912))]


def test_profile_copy_without_station_is_dropped():
    plan = _item("VALVE & MANHOLE", R(100, 124, 180, 134))
    prof = _item("VALVE & MANHOLE", R(512, 600, 522, 680))
    out = ct._one_per_station([plan, prof], LS)
    assert out == [plan] and plan["station"] == 165.0


def test_two_different_manholes_stay():
    ls = LS[:3] + [("STA 3+10", R(400, 100, 460, 110)),
                   ("SANITARY", R(400, 112, 460, 122)),
                   ("MANHOLE", R(400, 124, 460, 134)),
                   ("PROFILE", R(800, 900, 860, 912))]
    a = _item("VALVE & MANHOLE", R(100, 124, 180, 134))
    b = _item("MANHOLE", R(400, 124, 460, 134))
    assert len(ct._one_per_station([a, b], ls)) == 2


def test_no_profile_on_the_sheet_keeps_both():
    plan = _item("VALVE & MANHOLE", R(100, 124, 180, 134))
    prof = _item("VALVE & MANHOLE", R(512, 600, 522, 680))
    out = ct._one_per_station([plan, prof], LS[:-1])
    assert len(out) == 2


def test_scale_read_again_close_up():
    from app import autoscale as asc
    words = [(500, 700, 530, 708, "SCALE:", 0, 0, 0),
             (495, 740, 540, 748, "GRAPHIC", 0, 0, 1),
             (545, 740, 575, 748, "SCALE", 0, 0, 2)]
    seen = []

    def ocr(page, clip, dpi=None):
        seen.append(clip)
        return "SITE PLAN\nSCALE: 1\" = 5'\n0' 5' 10'\nGRAPHIC SCALE"
    got = asc.zoom_scale(None, words, ocr=ocr)
    assert got[0] == "1\" = 5'" and abs(got[1] - 72.0 / 5) < 1e-9
    assert len(seen) == 1                    # one close look
    assert asc.zoom_scale(None, words[:1], ocr=ocr) is None   # no bar
    assert asc.zoom_scale(None, words, ocr=lambda p, c, d=0: "NOTES") is None
    # the "= 5'" lost: not taken for 1" = 10'
    assert asc.zoom_scale(None, words, ocr=lambda p, c, d=0:
                          "SITE PLAN | SCALE: 1\" | 10' | GRAPHIC SCALE") \
        is None
    assert asc.zoom_scale(None, [(0, 0, 9, 9, "WALL", 0, 0, 0)],
                          ocr=ocr) is None


def test_close_up_reads_as_one_block_first(monkeypatch):
    # Nov 23 (C01.20): the sparse-text reading lost "= 5'", the block
    # reading kept it - so the block reading goes first
    from app import autoscale as asc
    words = [(495, 740, 540, 748, "GRAPHIC", 0, 0, 1)]
    calls = []

    def fake(page, clip, dpi=asc.ZOOM_DPI, psm=11):
        calls.append((dpi, psm))
        return ("SCALE: 1\" = 5' | 0' 5) 10' | GRAPHIC SCALE" if psm == 6
                else "SCALE: 1\" | 0 | 5 | 10 | GRAPHIC SCALE")
    monkeypatch.setattr(asc, "_ocr_clip_text", fake)
    got = asc.zoom_scale(None, words)
    assert got[0] == "1\" = 5'" and calls == [(asc.ZOOM_DPI, 6)]


def test_close_up_architectural_scale_read_twice():
    from app import autoscale as asc
    words = [(495, 740, 540, 748, "GRAPHIC", 0, 0, 1),
             (495, 1340, 540, 1348, "GRAPHIC", 0, 0, 1)]
    one = "TOP PLAN\nSCALE: 1/2\u201d = 1\u2019-0\u201d\n0 2 4\nGRAPHIC SCALE"
    got = asc.zoom_scale(None, words, ocr=lambda p, c, d=0: one)
    assert got[0] == "1/2\" = 1'-0\"" and abs(got[1] - 36.0) < 1e-9
    # read once only: not enough
    reads = iter([one] + ["GRAPHIC SCALE"] * 9)
    assert asc.zoom_scale(None, words, ocr=lambda p, c, d=0:
                          next(reads)) is None
    # once, and its inches again with the rest lost (D01.20): enough
    part = "PIPING PLAN\nSCALE: 1/2\u201d =\n0 2 4\nGRAPHIC SCALE"
    reads = iter([one] + [part] * 9)
    assert asc.zoom_scale(None, words, ocr=lambda p, c, d=0:
                          next(reads))[0] == "1/2\" = 1'-0\""
    reads = iter([one] + [part.replace("1/2", "1/4")] * 9)
    assert asc.zoom_scale(None, words, ocr=lambda p, c, d=0:
                          next(reads)) is None
    # two views, two different scales: no one scale for the sheet
    two = iter([one, one.replace("1/2", "1/4")] * 5)
    assert asc.zoom_scale(None, words, ocr=lambda p, c, d=0:
                          next(two)) is None


def test_tesseract_page_mode_is_passed(monkeypatch):
    import subprocess
    from app import acrobat
    seen = {}

    class R:
        returncode, stdout, stderr = 0, b"h\n", b""

    def run(cmd, **kw):
        seen["cmd"] = cmd
        return R()
    monkeypatch.setattr(subprocess, "run", run)
    acrobat._tess_tile("tess", "x.png", "eng", None, psm=6)
    assert seen["cmd"][seen["cmd"].index("--psm") + 1] == "6"
    acrobat._tess_tile("tess", "x.png", "eng", None)
    assert seen["cmd"][seen["cmd"].index("--psm") + 1] == "11"


def test_civil_scale_of_five_feet():
    from app import autoscale as asc
    assert asc.civil_scale("SCALE: 1\" = 5'")[0] == "1\" = 5'"
    assert asc.civil_scale("SCALE: 1/2\" = 1'-0\"") is None


def test_repeated_same_note_is_not_dimension_evidence():
    """Nov 24 (a test set's A-201): four 1'-0" notes beside one long line
    each said 377 pt/ft against a written 1/4" = 1'-0" - one repeated note,
    not measured dimensions, so no 'check' from them."""
    import fitz
    from app import autoscale
    d = fitz.open()
    pg = d.new_page(width=1728, height=1152)
    pg.insert_text((1350, 1080), "A-201  ELEVATIONS", fontsize=14)
    pg.insert_text((1350, 1110), 'SCALE: 1/4" = 1\'-0"', fontsize=14)
    for y in (200, 400, 600, 800):
        pg.draw_line((100, y), (477, y), width=0.5)
        pg.insert_text((270, y - 4), "1'-0\"", fontsize=9)
    r = autoscale.detect(d)[0]
    assert r["ppu"] == 18.0 and r["dims"]["ppu"] is None
    assert r["status"] == "ok"
    # different lengths that agree are still evidence
    r2 = autoscale.dimension_scale(_two_dims_page())
    assert r2["ppu"] and abs(r2["ppu"] - 18.0) < 0.5


def _two_dims_page():
    import fitz
    d = fitz.open()
    pg = d.new_page(width=1728, height=1152)
    for i, ft in enumerate((24, 12, 30)):
        y = 200 + i * 150
        pg.draw_line((100, y), (100 + ft * 18.0, y), width=0.5)
        pg.insert_text((100 + ft * 9 - 15, y - 4), f"{ft}'-0\"", fontsize=9)
    return pg


def test_scale_note_feet_are_not_dimensions():
    """Nov 24 (a test set's A-401): the 1'-0" of each view's SCALE: 1/2" =
    1'-0" note was read as a dimension string."""
    import fitz
    from app import autoscale
    d = fitz.open()
    pg = d.new_page(width=1728, height=1152)
    pg.insert_text((1350, 1080), "A-401  DETAILS", fontsize=14)
    for i, y in enumerate((200, 450, 700, 950)):
        pg.draw_line((100, y + 20), (600, y + 20), width=0.5)
        pg.insert_text((100, y), f"DETAIL {i + 1}   SCALE: 1/2\" = 1'-0\"",
                       fontsize=9)
    for i, ft in enumerate((2, 3, 4)):
        y = 250 + i * 150
        pg.draw_line((900, y), (900 + ft * 36.0, y), width=0.5)
        pg.insert_text((900 + ft * 18 - 12, y - 4), f"{ft}'-0\"", fontsize=9)
    words = pg.get_text("words")
    feet = sorted(f for f, _x, _y in autoscale._dimension_words(words))
    assert feet == [2.0, 3.0, 4.0]
    r = autoscale.detect(d)[0]
    assert r["ppu"] == 36.0 and r["dims"]["agree"] is not False
    assert r["status"] == "ok"


def test_scale_none_details_are_not_to_scale():
    """Nov 25: a detail sheet whose every view says SCALE: NONE is not to
    scale - say so, instead of 'set it by hand'."""
    import fitz
    from app import autoscale
    assert autoscale.scale_none(
        "SHEET SCALE: AS SHOWN\nSCALE: NONE\nVALVE BOX\nSCALE:NONE") == 2
    assert autoscale.scale_none("SCALE: NONE\nSCALE:\n") == 0   # one unread
    assert autoscale.scale_none("SCALE: NONE\nGRAPHIC SCALE") == 0
    assert autoscale.scale_none("NO NOTES HERE") == 0
    assert autoscale.scale_none(
        "Do not scale this document. SCALE: NONE DETAIL") == 1
    assert autoscale.scale_none("SCALE:\nNONE\nNOT TO\nSCALE") == 1
    d = fitz.open()
    p = d.new_page(width=2448, height=1584)
    p.insert_text((300, 2200 / 2), "SHEET SCALE: AS SHOWN", fontsize=8)
    for i, y in enumerate((400, 800, 1200)):
        p.insert_text((200 + 300 * i, y), "SCALE: NONE", fontsize=9)
        p.insert_text((200 + 300 * i, y - 14), f"DETAIL {i + 1}", fontsize=9)
    r = autoscale.detect(d, use_ocr=False)[0]
    assert r["status"] == "none" and r["ppu"] is None
    assert "3 details" in r["note"] and "SCALE: NONE" in r["note"]
    assert "by hand" not in r["note"]


def test_close_up_misread_foot_mark_still_reads(monkeypatch):
    """Nov 25 (a section sheet): SCALE: 1/2" = 17-0" is 1/2" = 1'-0" with
    the foot mark misread; with its inches read again it is enough, alone
    it is not."""
    from app import autoscale as asc
    words = [(495, 740, 540, 748, "GRAPHIC", 0, 0, 1)]
    near = "SECTION C)\nSCALE: 1/2” = 17-0”\n0 2 4\nGRAPHIC SCALE"
    part = "SECTION\nSCALE: 1/2” =\n0 2 4\nGRAPHIC SCALE"
    reads = iter([near, part])
    got = asc.zoom_scale(None, words, ocr=lambda p, c, d=0: next(reads))
    assert got[0] == "1/2\" = 1'-0\"" and abs(got[1] - 36.0) < 1e-9
    reads = iter([near] + ["GRAPHIC SCALE"] * 9)
    assert asc.zoom_scale(None, words, ocr=lambda p, c, d=0:
                          next(reads)) is None
    assert asc.scale_none("SCALE: N RIP_ DETAIL SCALE: NONE") == 2
    assert asc.scale_none("SCALE: NTS") == 1
    assert asc.scale_none("SCALE: NORTH ARROW") == 0


def test_no_scale_details_and_as_shown_sheets():
    """Dec 4: details titled NO SCALE are not to scale; a sheet whose title
    block says AS SHOWN with no scaled view (legend, notes, one-line
    diagram) says so, instead of plain 'set it by hand'."""
    import fitz
    from app import autoscale as asc
    assert asc.scale_none("TRIMMER ASSEMBLY NO SCALE 10d NAILS\n"
                          "COLUMN ASSEMBLY NO SCALE BEAM") == 2
    assert asc.scale_none("NO SCALE: 1/4\" = 1'-0\"") == 0
    assert asc.scale_none("PIANO SCALE") == 0
    assert asc.scale_none("SHEET SCALE: AS INDICATED\nNO SCALE") == 1
    d = fitz.open()
    p = d.new_page(width=2448, height=1584)
    for i in range(2):
        p.insert_text((300 + 500 * i, 600), "COLUMN ASSEMBLY", fontsize=10)
        p.insert_text((300 + 500 * i, 615), "NO SCALE", fontsize=9)
    r = asc.detect(d, use_ocr=False)[0]
    assert r["status"] == "none" and r["why"] == "nts"
    assert "2 details" in r["note"] and "NO SCALE" in r["note"]
    d = fitz.open()
    p = d.new_page(width=2448, height=1584)
    p.insert_text((2000, 1500), "SHEET SCALE: AS SHOWN", fontsize=8)
    p.insert_text((300, 300), "ELECTRICAL LEGEND", fontsize=14)
    r = asc.detect(d, use_ocr=False)[0]
    assert r["status"] == "none" and r["why"] == "as_shown"
    assert "AS SHOWN" in r["note"] and "Calibrate only if" in r["note"]
    d = fitz.open()
    p = d.new_page(width=2448, height=1584)
    p.insert_text((300, 300), "FLOOR PLAN", fontsize=14)
    r = asc.detect(d, use_ocr=False)[0]
    assert r["status"] == "none" and not r.get("why")
    assert "set it by hand" in r["note"]
