"""Measurement standard presets - NRM2, CESMM, POMI (gap 31, Dec 30)."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, measure_standards as ms  # noqa: E402
from test_gui import win, qapp  # noqa: E402,F401


def _area_with_cutout(group, unit, cut_value, cut_pts=None):
    d = fitz.open()
    d.new_page(width=2592, height=1728)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=18, unit="ft"))
    area = annotate.new_op(
        "add_polygon", 0, pts=[[100, 100], [460, 100], [460, 280],
                               [100, 280]],
        label=f"{group}: 200.00 {unit}",
        measure={"type": "area", "value": 200, "unit": unit, "group": group})
    annotate.apply_op(d, area)
    annotate.apply_op(d, annotate.new_op(
        "add_polygon", 0, pts=cut_pts or [[200, 150], [290, 150],
                                          [290, 150 + cut_value * 18 / 5],
                                          [200, 150 + cut_value * 18 / 5]],
        dashes=True, fill=[1, 1, 1], label="Cutout",
        measure={"type": "cutout", "value": cut_value, "unit": unit,
                 "group": group, "parent": area["id"]}))
    return d


def test_default_is_none_and_saved_in_the_job():
    d = fitz.open()
    d.new_page()
    assert ms.get(d) == "none"
    ms.set(d, "nrm2")
    assert ms.get(d) == "nrm2"
    raw = d.tobytes()
    assert ms.get(fitz.open("pdf", raw)) == "nrm2"
    ms.set(d, "none")
    assert ms.get(d) == "none"
    with pytest.raises(ValueError):
        ms.set(d, "smm7")


def test_sections_from_the_line_name():
    assert ms.section_of("Brick veneer") == "masonry"
    assert ms.section_of('8" CMU wall') == "masonry"
    assert ms.section_of("Carpet tile") == "finishes"
    assert ms.section_of("Paint - walls") == "paint"
    assert ms.section_of("Slab edge formwork") == "formwork"
    assert ms.section_of("Roof membrane") == ""


def test_nrm2_thresholds():
    # masonry: 0.50 m2 or less stays in (5.38 sf)
    assert ms.keeps_void("nrm2", "Brick wall", "sq ft", 5.0)
    assert ms.keeps_void("nrm2", "Brick wall", "m2", 0.50)
    assert not ms.keeps_void("nrm2", "Brick wall", "m2", 0.51)
    # finishes: 1.00 m2 or less
    assert ms.keeps_void("nrm2", "Plaster", "m2", 1.0)
    assert not ms.keeps_void("nrm2", "Plaster", "m2", 1.2)
    # formwork: 5.00 m2 or less
    assert ms.keeps_void("nrm2", "Formwork to soffit", "m2", 4.9)
    # painting isn't built in: taken off as drawn; so is anything unnamed
    assert not ms.keeps_void("nrm2", "Paint", "m2", 0.1)
    assert not ms.keeps_void("nrm2", "Roof membrane", "m2", 0.1)
    assert ms.is_partial("nrm2")


def test_pomi_general_rule_and_edges():
    assert ms.keeps_void("pomi", "Roof membrane", "m2", 0.99)
    assert not ms.keeps_void("pomi", "Roof membrane", "m2", 1.00)  # < 1.00
    assert not ms.keeps_void("pomi", "Roof membrane", "m2", 0.5,
                             at_edge=True)
    assert ms.edge_void([(0, 0), (10, 0), (10, 10), (0, 10)],
                        [(9, 4), (11, 4), (11, 6), (9, 6)])
    assert not ms.edge_void([(0, 0), (10, 0), (10, 10), (0, 10)],
                            [(4, 4), (6, 4), (6, 6), (4, 6)])


def test_cesmm_and_none_take_every_cutout_off():
    assert not ms.keeps_void("cesmm", "Brick wall", "m2", 0.1)
    assert not ms.keeps_void("none", "Brick wall", "m2", 0.1)
    assert any("inside faces" in x for x in ms.describe("cesmm"))
    assert any("CESMM4" in x for x in ms.describe("cesmm"))


def test_totals_follow_the_jobs_standard():
    d = _area_with_cutout("Brick wall", "sq ft", 5.0)
    it = annotate.takeoff_items(d)[0]
    assert it["value"] == pytest.approx(195)          # no standard
    ms.set(d, "nrm2")
    it = annotate.takeoff_items(d)[0]
    assert it["value"] == pytest.approx(200)          # 5 sf < 0.50 m2
    assert it["voids_kept"] == 1 and it["cutouts"] == 0
    assert "NRM2 14" in it["standard_rule"]
    ms.set(d, "none")
    assert annotate.takeoff_items(d)[0]["value"] == pytest.approx(195)


def test_big_void_still_taken_off_under_a_standard():
    d = _area_with_cutout("Brick wall", "sq ft", 20.0)
    ms.set(d, "nrm2")
    it = annotate.takeoff_items(d)[0]
    assert it["value"] == pytest.approx(180)
    assert not it.get("voids_kept")


def test_pomi_edge_void_always_taken_off():
    d = _area_with_cutout("Roof membrane", "sq ft", 5.0,
                          [[440, 150], [470, 150], [470, 180], [440, 180]])
    ms.set(d, "pomi")
    it = annotate.takeoff_items(d)[0]
    assert it["value"] < 200


def test_envelope_openings_follow_the_standard():
    assert ms.opening_kept("nrm2", "masonry", 2, 2)        # 4 sf
    assert not ms.opening_kept("nrm2", "masonry", 3, 7)    # a door
    assert not ms.opening_kept("none", "masonry", 1, 1)



def test_rules_window_sets_the_jobs_standard(win, qapp):
    from app import takeoff_ask_ui
    v = win._view
    pts = [[100, 100], [460, 100], [460, 280], [100, 280]]
    annotate.apply_op(v.doc, annotate.new_op("set_scale", 0, ppu=18,
                                             unit="ft"))
    area = annotate.new_op("add_polygon", 0, pts=pts,
                           label="Plaster: 200.00 sq ft",
                           measure={"type": "area", "value": 200,
                                    "unit": "sq ft", "group": "Plaster"})
    annotate.apply_op(v.doc, area)
    annotate.apply_op(v.doc, annotate.new_op(
        "add_polygon", 0, pts=[[200, 150], [236, 150], [236, 186],
                               [200, 186]],
        measure={"type": "cutout", "value": 4, "unit": "sq ft",
                 "group": "Plaster", "parent": area["id"]}))
    dlg = takeoff_ask_ui.open_rules(win)
    assert dlg.std.currentData() == "none"
    dlg.std.setCurrentIndex(ms.ids().index("nrm2"))
    qapp.processEvents()
    assert ms.get(v.doc) == "nrm2" and v.dirty
    assert "NRM2 28" in dlg.std_text.text()
    assert "Partial" in dlg.std_text.text()
    it = [i for i in annotate.takeoff_items(v.doc)
          if i["group"] == "Plaster"][0]
    assert it["value"] == pytest.approx(200) and it["voids_kept"] == 1
    labels = [a.info["content"] for a in v.doc[0].annots()
              if v.doc.xref_get_key(a.xref, "PSLabel")[1] == "true"]
    assert any("1 small void left in" in t for t in labels)
    dlg.close()


def test_ai_lines_carry_the_standard():
    from app import measure_rules as mr
    d = fitz.open()
    d.new_page()
    ms.set(d, "cesmm")
    res = {"marks": [], "review": [],
           "quantities": [{"engine": "civil", "name": "12in RCP",
                           "unit": "LF"}]}
    mr.stamp(res, d)
    assert "inside face" in res["quantities"][0]["rule"]
    assert mr.summary_lines(res)[0].startswith(
        "Measurement standard: CESMM")


def test_web_rules_list_the_standards(tmp_path):
    from app import webapi_auto  # noqa: F401  (loads webapi_auto_ask)
    from app import webapi_auto_ask as wa
    p = tmp_path / "j.pdf"
    d = fitz.open()
    d.new_page()
    ms.set(d, "pomi")
    d.save(str(p))
    got = wa.auto_ai_rules(str(p))
    assert got["standard"] == "pomi"
    assert [s["id"] for s in got["standards"]] == ms.ids()
    assert wa.auto_ai_rules(None, standard="nrm2")["standard"] == "nrm2"


def test_web_marks_carry_the_standard():
    from app import webmarks
    d = fitz.open()
    d.new_page()
    data = {"v": 1, "scales": [], "marks": [], "standard": "nrm2"}
    assert webmarks.clean(data)["standard"] == "nrm2"
    assert "standard" not in webmarks.clean(dict(data, standard="x"))
    webmarks.page_mults(d, data)
    assert ms.get(d) == "nrm2"
