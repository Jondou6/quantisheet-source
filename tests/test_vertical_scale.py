"""Separate Vertical Scale (Dec 10): a profile sheet drawn 10 points to
the foot along and 50 points to the foot up (five times bigger). Made-up
shapes."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, measure_tools, pdfmeasure, takeoff  # noqa: E402
from test_gui import ANSWERS, win, qapp  # noqa: E402,F401
from test_scope_nov2 import P, _items, _scaled, _select_tag  # noqa: E402

SC = {"ppu": 10.0, "unit": "ft", "ppu_y": 50.0, "y_axis": "y"}


def test_real_pts():
    pts = [P(0, 0), P(100, 0), P(100, 250)]
    got = takeoff.real_pts(pts, SC)
    assert [(q.x, q.y) for q in got] == [(0, 0), (100, 0), (100, 50)]
    assert takeoff.path_length(got) / SC["ppu"] == pytest.approx(10 + 5)
    # one scale: the same list back
    one = {"ppu": 10.0, "unit": "ft"}
    assert takeoff.real_pts(pts, one) is pts
    assert takeoff.real_pts(pts, dict(one, ppu_y=10.0)) is pts
    assert takeoff.real_pts(pts, None) is pts
    assert takeoff.two_scales(SC) and not takeoff.two_scales(one)
    # tuples stay tuples; a page on its side stretches the other axis
    side = dict(SC, y_axis="x")
    assert takeoff.real_pts([(250, 100)], side) == [(50, 100)]


def test_area_uses_both_scales():
    sq = [P(0, 0), P(100, 0), P(100, 250), P(0, 250)]   # 10 ft x 5 ft
    area = takeoff.polygon_area(takeoff.real_pts(sq, SC)) / SC["ppu"] ** 2
    assert area == pytest.approx(50)


def test_it_is_kept_in_the_pdf_and_read_back(tmp_path):
    d = fitz.open()
    d.new_page()
    d.new_page()
    assert annotate.apply_op(d, annotate.new_op(
        "set_scale", 0, ppu=10, unit="ft", ppu_y=50, y_axis="y"))
    assert annotate.apply_op(d, annotate.new_op("set_scale", 1, ppu=10,
                                                unit="ft"))
    p = str(tmp_path / "a.pdf")
    d.save(p)
    d = fitz.open(p)
    sc = annotate.read_scales(d)
    assert sc[0]["ppu_y"] == 50 and sc[0]["y_axis"] == "y"
    assert "ppu_y" not in sc[1]
    assert annotate.scale_at(d, 0, [(5, 5)])["ppu_y"] == 50
    # the standard PDF copy other programs read carries both
    vp = d.xref_get_key(d[0].xref, "VP")[1]
    assert "/Y[" in vp and "/CYX 1" in vp and "vertical" in vp
    assert "/Y[" not in d.xref_get_key(d[1].xref, "VP")[1]
    # setting an ordinary scale again takes it off
    assert annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=10,
                                                unit="ft"))
    assert "ppu_y" not in annotate.read_scales(d)[0]


def test_bad_values_are_one_scale():
    d = fitz.open()
    d.new_page()
    for bad in (0, -5, "x", 10):
        annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=10,
                                             unit="ft", ppu_y=bad))
        assert "ppu_y" not in annotate.read_scales(d)[0]


def test_measure_text():
    assert "/Y[" not in pdfmeasure._measure(10, "ft")
    m = pdfmeasure._measure(10, "ft", 50, "y")
    assert "/X[" in m and "/C 0.1/" in m.split("/Y[")[0] and \
        "/C 0.02/" in m.split("/Y[")[1]
    side = pdfmeasure._measure(10, "ft", 50, "x")
    assert "/C 0.02/" in side.split("/Y[")[0]


def test_measuring_by_hand_with_it(win):
    from app import vscale_ui
    v = _scaled(win)                                    # 10 points a foot
    assert vscale_ui.apply(v, 50.0) >= 1
    sc = v.scale()
    assert sc["ppu_y"] == 50 and sc["y_axis"] in ("x", "y")
    if sc["y_axis"] != "y":
        pytest.skip("the test plan is shown on its side")
    v.style["subject"] = "Pipe"
    assert v.commit_points("measure_polylength",
                           [P(100, 100), P(300, 100), P(300, 350)])
    it = _items(v, group="Pipe")[0]
    assert it["value"] == pytest.approx(20 + 5)          # 200 pt, 250 pt
    v.style["subject"] = "Trench"
    assert v.commit_points("measure_area", [P(100, 400), P(300, 400),
                                            P(300, 650), P(100, 650)])
    assert _items(v, group="Trench")[0]["value"] == pytest.approx(20 * 5)
    # converting and copying keep using both scales
    _select_tag(v, _items(v, group="Trench")[0]["tag"])
    assert measure_tools.convert(v, "length", keep=True) == 1
    vals = sorted(round(i["value"], 2) for i in _items(v, group="Trench"))
    assert vals == [50, 100]                             # 20+5+20+5
    # one Undo each; taking it off again
    assert vscale_ui.apply(v, 0) >= 1
    assert "ppu_y" not in v.scale()
    v.style["subject"] = "Flat"
    assert v.commit_points("measure_polylength", [P(100, 100), P(100, 350)])
    assert _items(v, group="Flat")[0]["value"] == pytest.approx(25)


def test_moving_a_corner_works_it_out_again(win):
    from app import vscale_ui
    v = _scaled(win)
    v.style["subject"] = "Old"
    assert v.commit_points("measure_polylength", [P(100, 100), P(100, 350)])
    it = _items(v, group="Old")[0]
    assert it["value"] == pytest.approx(25)              # one scale: 250 pt
    assert vscale_ui.drawn_before(v.doc, v.page) == 1
    assert vscale_ui.apply(v, 50.0) >= 1
    if v.scale()["y_axis"] != "y":
        pytest.skip("the test plan is shown on its side")
    assert _items(v, group="Old")[0]["value"] == pytest.approx(25)  # kept
    assert v.apply_marks([(v.page, "set_vertices", {
        "target": it["tag"], "pts": [[100, 100], [100, 400]]})])
    assert _items(v, group="Old")[0]["value"] == pytest.approx(6)   # 300/50


def test_the_window(win):
    from app import vscale_ui
    v = win._view
    assert vscale_ui.open_dialog(win, show=False) is None    # no scale yet
    _scaled(win)
    dlg = vscale_ui.open_dialog(win, show=False)
    assert dlg is not None and not dlg.remove_btn.isEnabled()
    dlg.times.setValue(5)
    dlg.accept()
    assert v.scale()["ppu_y"] == pytest.approx(50)
    assert vscale_ui.describe(v.scale()) == " · vertical 5x"
    dlg = vscale_ui.open_dialog(win, show=False)
    assert dlg.times.value() == pytest.approx(5) and dlg.remove_btn.isEnabled()
    # an engineering scale picked for the vertical: 1" = 4' is 18 pt a foot
    i = dlg.preset.findText("1\" = 10'")
    dlg.preset.setCurrentIndex(i)
    assert dlg.times.value() == pytest.approx(0.72)
    dlg.remove()
    assert "ppu_y" not in v.scale()
    win.undo()
    assert v.scale()["ppu_y"] == pytest.approx(50)


def test_the_web_version_keeps_it_and_measures_with_it(tmp_path):
    """A job set up on a computer, measured on in the web version, comes
    back with the vertical scale still on the page."""
    import json
    import shutil
    import subprocess
    from app import webmarks
    data = webmarks.clean({"v": 1, "scales": [
        {"page": 0, "ppu": 10, "unit": "ft", "name": "", "all": False,
         "ppu_y": 50, "y_axis": "y"},
        {"page": 1, "ppu": 10, "unit": "ft", "name": "", "all": False,
         "ppu_y": "junk"}], "marks": []})
    assert data["scales"][0]["ppu_y"] == 50
    assert "ppu_y" not in data["scales"][1]
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    root = os.path.join(os.path.dirname(__file__), "..")
    js = ("const t=require(process.argv[1]);"
          "const sc={ppu:10,unit:'ft',ppu_y:50,y_axis:'y'};"
          "const run=[[100,100],[300,100],[300,350]];"
          "console.log(JSON.stringify([t.pathLength(t.realPts(run,sc))/10,"
          "t.realPts(run,{ppu:10,unit:'ft'})===run,"
          "t.realPts([[250,100]],{ppu:10,ppu_y:50,y_axis:'x'})]))")
    r = subprocess.run(["node", "-e", js, os.path.join(
        root, "browser_extension", "takeoff.js")], capture_output=True,
        text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [25, True, [[50, 100]]]
