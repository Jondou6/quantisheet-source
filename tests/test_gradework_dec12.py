"""Earthwork From Traced Grades (Dec 12): EG / FG contours and spots traced with the takeoff tools,
cut and fill between them, strip, subgrade, shrink and swell, the
cut/fill map and the estimate lines."""
import fitz
import pytest

from app import annotate, gradework as gw, webmarks
from test_gui import qapp, win  # noqa: F401

PPU = 18.0 / 10          # 1" = 40' (72 pt per 40 ft): 1.8 pt per ft


def job(tmp_path, marks, extra=()):
    """A one-sheet job with the marks put in the way a job from the web
    (or the desktop's takeoff) has them."""
    doc = fitz.open()
    doc.new_page(width=1224, height=792)
    data = {"v": 1, "scales": [{"page": 0, "ppu": PPU, "unit": "ft",
                                "name": "1\" = 40'"}], "marks": list(marks)}
    built, skipped = webmarks.build(doc, data)
    assert not skipped
    for pno, kind, payload in built:
        annotate.apply_op(doc, annotate.new_op(kind, pno, **payload),
                          fresh=True)
    p = str(tmp_path / "site.pdf")
    doc.save(p)
    return fitz.open(p)


def ft(x, y):
    return [x * PPU + 50, y * PPU + 50]


def site(tmp_path, with_boundary=True, pad=False):
    marks = []
    # existing slopes 800 -> 804 over 200 ft; proposed flat at 802
    for x in range(0, 201, 50):
        marks.append({"page": 0, "type": "length",
                      "pts": [ft(x, 0), ft(x, 200)],
                      "group": f"EG {800 + x / 50:g}"})
    for y in (0, 200):
        marks.append({"page": 0, "type": "length",
                      "pts": [ft(0, y), ft(200, y)], "group": "FG 802"})
    if with_boundary:
        marks.append({"page": 0, "type": "area",
                      "pts": [ft(0, 0), ft(200, 0), ft(200, 200),
                              ft(0, 200)], "group": "Site Boundary"})
    if pad:
        marks.append({"page": 0, "type": "area",
                      "pts": [ft(0, 0), ft(100, 0), ft(100, 100),
                              ft(0, 100)], "group": "Pavement 10in"})
    marks.append({"page": 0, "type": "length", "pts": [ft(0, 0), ft(9, 9)],
                  "group": "Walls"})
    return job(tmp_path, marks)


def test_names():
    assert gw.parse("EG 812") == ("existing", 812.0, False)
    assert gw.parse("FG Spot 815'") == ("proposed", 815.0, True)
    assert gw.parse("Existing Grade 800.5") == ("existing", 800.5, False)
    assert gw.parse("Limit of Work")[0] == "boundary"
    assert gw.parse("Building Pad 18in") == ("subgrade", 1.5, False)
    assert gw.parse("Walls") is None and gw.parse("EG") is None


def test_balanced_site_matches_the_hand_sum(tmp_path):
    doc = site(tmp_path)
    t = gw.read(doc, 0)
    assert len(t["existing"]) == 5 and len(t["proposed"]) == 2
    assert t["boundary"] and gw.pages_with_grades(doc) == [0]
    rep = gw.compute(t, cell_ft=2)
    # wedge: 0.5 * 100 ft * 2 ft * 200 ft = 20,000 cf = 740.7 cy each way
    assert rep["cut_cy"] == pytest.approx(740.7, abs=8)
    assert rep["fill_cy"] == pytest.approx(740.7, abs=8)
    assert rep["area_sf"] == pytest.approx(40000, rel=0.01)
    assert not rep["export_cy"] and not rep["import_cy"]


def test_strip_subgrade_shrink_swell(tmp_path):
    rep = gw.compute(gw.read(site(tmp_path, pad=True), 0), strip_in=6,
                     shrink_pct=15, swell_pct=25, cell_ft=2)
    assert rep["strip_cy"] == pytest.approx(740.7, abs=8)
    assert rep["subgrade"][0]["name"] == "Pavement 10in"
    assert rep["fill_bank_cy"] == pytest.approx(rep["fill_cy"] / 0.85, 0.01)
    assert rep["import_cy"] > 0
    lines = gw.estimate_lines(rep)
    assert [ln["desc"] for ln in lines][0] == "Topsoil strip"
    assert any(ln["desc"] == "Import fill" for ln in lines)
    text = "\n".join(gw.summary_lines(rep))
    assert "Topsoil strip 6.0 in" in text and "Import" in text


def test_no_boundary_uses_where_both_are_drawn(tmp_path):
    rep = gw.compute(gw.read(site(tmp_path, with_boundary=False), 0),
                     cell_ft=2)
    assert rep["cut_cy"] > 600 and not rep["boundary"]


def test_missing_grades_say_what_to_trace(tmp_path):
    doc = job(tmp_path, [{"page": 0, "type": "length",
                          "pts": [ft(0, 0), ft(0, 100)], "group": "EG 800"}])
    with pytest.raises(gw.GradeError, match="two existing"):
        gw.compute(gw.read(doc, 0))


def test_map_ops_one_box_per_run(tmp_path):
    rep = gw.compute(gw.read(site(tmp_path), 0), cell_ft=2)
    ops = gw.map_ops(rep)
    assert 300 <= len(ops) <= 700           # rows x shades, not cells
    assert {o["content"] for o in ops} >= {"Cut 1-3 ft", "Fill 1-3 ft"}
    x0 = min(p[0] for o in ops for p in o["pts"])
    assert x0 == pytest.approx(50, abs=1)    # in page points, at the site


def test_dialog_on_the_desktop(win, tmp_path):   # noqa: F811
    w = win[0] if isinstance(win, tuple) else win
    doc = site(tmp_path, pad=True)
    p = str(tmp_path / "site2.pdf")
    doc.save(p)
    w.open_path(p)
    dlg = w.earthwork_grades(show=False)
    assert "Cut:" in dlg.text()
    before = len(list(w._view.doc[0].annots()))
    dlg.draw_map()
    after = len(list(w._view.doc[0].annots()))
    assert after - before > 100
    w.undo()
    assert len(list(w._view.doc[0].annots())) == before
    out = dlg.save_map(str(tmp_path / "map.pdf"))
    m = fitz.open(out)
    assert m.page_count == 2 and "Cut:" in m[1].get_text()
    ids = dlg.add_to_estimate()
    assert len(ids) >= 3
