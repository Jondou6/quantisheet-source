"""Stitch Sheets at Match Lines (plan item 12) on a made-up road: three
sheets cut at STA 8+00 and STA 16+00, the second shifted on its sheet and
the third turned a quarter turn. Not a real drawing."""
import math

import fitz
import pytest

from app import stitch

W, H = 1000.0, 600.0


def _road(x):
    return 300.0 + 40.0 * math.sin(x / 260.0)


def _sheet(doc, x_from, x_to, cuts, number, see, dy=0.0, turned=False,
           line_len=(60.0, 540.0)):
    """One sheet showing the road from x_from to x_to. `cuts` are the
    match line stations (world x). Returns the world -> page function."""
    def at(wx, wy):
        x, y = wx - x_from + 50.0, wy + dy
        return (y, W - x) if turned else (x, y)

    page = doc.new_page(width=H if turned else W, height=W if turned else H)
    sh = page.new_shape()
    for off in (-22.0, 0.0, 22.0, 61.0):        # pavement edges and a pipe
        pts = [at(x, _road(x) + off) for x in range(int(x_from) - 40,
                                                    int(x_to) + 41, 20)]
        for a, b in zip(pts, pts[1:]):
            sh.draw_line(fitz.Point(a), fitz.Point(b))
    for cut, to in zip(cuts, see):
        a, b = at(cut, line_len[0] - dy), at(cut, line_len[1] - dy)
        sh.draw_line(fitz.Point(a), fitz.Point(b))
        sta = f"{int(cut) // 100}+{int(cut) % 100:02d}"
        tx = at(cut + 6, 200.0 - dy)
        page.insert_text(fitz.Point(tx), f"MATCH LINE STA {sta} - SEE SHEET "
                         f"{to}", fontsize=8, rotate=0 if turned else 90)
    sh.finish(width=0.7)
    sh.commit()
    page.insert_text(fitz.Point(at(x_to - 120, 560.0 - dy)), number,
                     fontsize=14, rotate=90 if turned else 0)
    return at


@pytest.fixture
def road():
    doc = fitz.open()
    marks = {"MARKA": 100.0, "MARKB": 1200.0, "MARKC": 2300.0}
    spec = [(0.0, 900.0, [800.0], "C-1", ["C-2"], 0.0, False, (60.0, 540.0)),
            (700.0, 1700.0, [800.0, 1600.0], "C-2", ["C-1", "C-3"], 37.0,
             False, (120.0, 470.0)),
            (1500.0, 2400.0, [1600.0], "C-3", ["C-2"], -15.0, True,
             (90.0, 520.0))]
    for x0, x1, cuts, num, see, dy, turned, ll in spec:
        at = _sheet(doc, x0, x1, cuts, num, see, dy, turned, ll)
        for name, wx in marks.items():
            if x0 + 60 < wx < x1 - 60:
                doc[-1].insert_text(fitz.Point(at(wx, _road(wx))), name,
                                    fontsize=6,
                                    rotate=90 if turned else 0)
    return doc


def _where(page, word):
    for x0, y0, x1, y1, w, *_ in page.get_text("words"):
        if w == word:
            return ((x0 + x1) / 2, (y0 + y1) / 2)
    raise AssertionError(f"{word} not on the strip")


def test_match_lines_are_read_with_station_and_next_sheet(road):
    one = stitch.match_lines(road[0])
    assert [(m["station"], m["see"], m["drawn"]) for m in one] == \
        [("8+00", "C-2", True)]
    two = sorted(stitch.match_lines(road[1]), key=lambda m: m["station"])
    assert [(m["station"], m["see"]) for m in two] == \
        [("16+00", "C-3"), ("8+00", "C-1")]
    x = (two[1]["p0"][0] + two[1]["p1"][0]) / 2
    assert abs(x - 150.0) < 1.0                   # where the line is drawn
    assert abs(abs(two[1]["p1"][1] - two[1]["p0"][1]) - 350.0) < 1.0


def test_sheets_pair_by_station_and_chain_in_order(road):
    edges = stitch.pairs(road)
    assert [(e["a"], e["b"], e["at"]) for e in edges] == \
        [(0, 1, "STA 8+00"), (1, 2, "STA 16+00")]
    assert stitch.chains(edges) == [[0, 1, 2]]


def test_the_strip_measures_true_end_to_end(road):
    out, info = stitch.stitch(road, [0, 1, 2])
    assert out.page_count == 1 and info["pages"] == [0, 1, 2]
    assert not info["left_out"] and not info["resized"]
    assert all(j["met"] >= 3 and not j["check"] for j in info["joins"])
    page = out[0]
    a, b, c = (_where(page, n) for n in ("MARKA", "MARKB", "MARKC"))
    # the three marks are 1,100 apart along the road on the real ground;
    # the third sheet's text is turned, so allow a few points for that
    assert math.hypot(b[0] - a[0], b[1] - a[1]) == pytest.approx(
        math.hypot(1100, _road(1200) - _road(100)), abs=3)
    assert math.hypot(c[0] - a[0], c[1] - a[1]) == pytest.approx(
        math.hypot(2200, _road(2300) - _road(100)), abs=6)
    # each mark is there once: the overlap past a match line is cut off
    words = [w[4] for w in page.get_text("words")]
    assert words.count("MARKA") == words.count("MARKB") == 1
    assert words.count("MARKC") == 1
    assert page.rect.width == pytest.approx(2400, abs=120)
    assert road.page_count == 3                      # the set is untouched


def test_scale_carries_over_and_a_different_scale_is_resized(road):
    scales = {0: {"ppu": 2.0, "unit": "ft"}, 1: {"ppu": 2.0, "unit": "ft"},
              2: {"ppu": 4.0, "unit": "ft"}}
    out, info = stitch.stitch(road, [0, 1, 2], scales=scales)
    assert info["scale"] == {"ppu": 2.0, "unit": "ft"}
    assert info["resized"] == [2]
    from app import annotate
    assert annotate.read_scales(out)[0]["ppu"] == 2.0
    assert "Resized" in stitch.summary(info)


def test_a_label_with_no_drawn_line_is_flagged_to_check():
    doc = fitz.open()
    for num, see in (("C-1", "C-2"), ("C-2", "C-1")):
        p = doc.new_page(width=W, height=H)
        p.insert_text(fitz.Point(500, 300), f"MATCH LINE STA 3+50 - SEE "
                      f"SHEET {see}", fontsize=8, rotate=90)
        p.insert_text(fitz.Point(900, 560), num, fontsize=14)
    edges = stitch.pairs(doc)
    assert len(edges) == 1 and not edges[0]["la"]["drawn"]
    out, info = stitch.stitch(doc, [0, 1], edges)
    assert info["joins"][0]["check"]
    assert "Check the join at STA 3+50" in stitch.summary(info)
    assert "set the scale" in stitch.summary(info)


def test_no_match_lines_and_too_few_sheets():
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Example plan, nothing to join")
    assert stitch.match_lines(doc[0]) == []
    assert stitch.pairs(doc) == [] and stitch.chains([]) == []
    with pytest.raises(stitch.StitchError):
        stitch.stitch(doc, [0])


def test_a_strip_longer_than_a_pdf_page_leaves_sheets_out(road, monkeypatch):
    monkeypatch.setattr(stitch, "MAX_SIDE", 2000.0)
    out, info = stitch.stitch(road, [0, 1, 2])
    assert info["pages"] == [0, 1] and info["left_out"] == [2]
    assert "second strip" in stitch.summary(info)


def test_a_rotated_sheet_is_read_the_way_it_looks(road):
    road[1].set_rotation(90)
    before = road[1].rotation
    out, info = stitch.stitch(road, [0, 1, 2])
    a, b = _where(out[0], "MARKA"), _where(out[0], "MARKB")
    assert math.hypot(b[0] - a[0], b[1] - a[1]) == pytest.approx(
        math.hypot(1100, _road(1200) - _road(100)), abs=6)
    assert road[1].rotation == before == 90          # the set is untouched


def test_the_window_finds_the_run_and_saves_a_strip(road, tmp_path,
                                                    monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    _app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: 0))
    from app.stitch_ui import StitchDialog
    src = str(tmp_path / "Example road.pdf")
    road.save(src)
    d = StitchDialog(None, road, src)
    assert d.runs == [[0, 1, 2]] and d.list.count() == 1
    assert "STA 8+00" in d.list.item(0).text()
    assert d.default_file().endswith("Example road - stitched pages 1-3.pdf")
    assert d.make(src, show=False) is None        # never over the set
    file, info = d.make(str(tmp_path / "strip.pdf"), show=False)
    assert fitz.open(file).page_count == 1 and info["pages"] == [0, 1, 2]
    empty = fitz.open()
    empty.new_page()
    d2 = StitchDialog(None, empty)
    assert not d2.go.isEnabled() and "No sheets" in d2.note.text()
