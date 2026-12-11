"""3D Check View of the takeoff (made-up sheets)."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, view3d                              # noqa: E402
from test_gui import ANSWERS, qapp, win                       # noqa: E402,F401

SQ = [[100, 100], [300, 100], [300, 300], [100, 300]]


def M(t, pts, group="G", **kw):
    d = {"type": t, "pts": pts, "group": group, "color": [0.2, 0.4, 0.9],
         "value": 0, "unit": "sq ft", "ppu": 10, "ppu_y": 0, "y_axis": "y",
         "scale_unit": "ft", "height": 0, "pending": False}
    d.update(kw)
    return d


def test_solids_from_each_kind():
    ms = [M("area", SQ, "Slab"),
          M("volume", SQ, "Footing", value=20 * 20 * 2.0),
          M("length", [[100, 100], [300, 100], [300, 300]], "Wall",
            height=10),
          M("length", [[100, 300], [300, 300]], "Pipe"),
          M("count", [[150, 150], [250, 250]], "Drain"),
          M("cutout", [[150, 150], [200, 150], [200, 200]], "Slab")]
    model = view3d.build(ms, wall=9.0)
    kinds = [s["kind"] for s in model["solids"]]
    assert kinds == ["slab", "slab", "wall", "wall", "post", "post", "hole"]
    slab, footing, wall, pipe = model["solids"][:4]
    assert slab["pts"][1] == (30.0, 10.0) and slab["z1"] == view3d.SLAB
    assert footing["z1"] == pytest.approx(2.0)        # as deep as measured
    assert wall["z1"] == 10 and not wall["no_height"]
    assert pipe["z1"] == 9.0 and pipe["no_height"]
    assert model["size"] == pytest.approx(20.0) and model["unit"] == "ft"
    assert [r["group"] for r in model["legend"]] == ["Drain", "Footing",
                                                     "Pipe", "Slab", "Wall"]
    low = view3d.build(ms, walls=False)["solids"][3]
    assert low["z1"] == view3d.RIBBON


def test_separate_vertical_scale_and_metric():
    m = M("length", [[0, 0], [100, 100]], ppu=10, ppu_y=50)
    assert view3d.build([m])["solids"][0]["pts"][1] == (10.0, 2.0)
    met = M("count", [[0, 0]], scale_unit="m", ppu=20)
    post = view3d.build([met])["solids"][0]
    assert post["z1"] == pytest.approx(view3d.POST_H / 3.28084)


def test_faces_and_projection():
    sc = view3d.scene([M("area", SQ), M("length", [[100, 100], [300, 100]],
                                        height=8)])
    fs = sc["faces"]
    assert len(fs) == 1 + 4 + 1                    # top, 4 sides, 1 wall
    flat, box = view3d.project(fs, 0, 90)          # straight down: the plan
    top = [f for f in flat if f["top"]][0]
    xs = sorted({round(p[0], 6) for p in top["poly"]})
    assert xs[-1] - xs[0] == pytest.approx(20.0)
    assert box[2] - box[0] == pytest.approx(20.0)
    flat2, box2 = view3d.project(fs, 35, 35)
    assert len(flat2) == len(fs)
    assert [f["depth"] for f in flat2] == sorted(f["depth"] for f in flat2)
    assert box2[3] - box2[1] > 0
    assert view3d.project([], 10, 10) == ([], (0.0, 0.0, 1.0, 1.0))


def test_checks_find_the_usual_mistakes():
    shifted = [[p[0] + 100, p[1]] for p in SQ]
    ms = [M("area", SQ, "Carpet"), M("area", [list(p) for p in SQ],
                                     "Carpet"),
          M("area", shifted, "Carpet"),
          M("area", SQ, "Paint"),                       # another item: fine
          M("length", [[0, 0], [100, 0]], "Base"),
          M("length", [[100, 0], [0, 0]], "Trim"),
          M("length", [[0, 50], [100, 50]], "Wall", height=9),
          M("length", [[0, 90], [100, 90]], "Wall"),
          M("cutout", [[900, 900], [950, 900], [950, 950]], "Carpet")]
    got = view3d.checks(ms, no_scale=2)
    text = " | ".join(c["text"] for c in got)
    assert "\"Carpet\" looks measured twice" in text
    assert "overlap by about 50%" in text
    assert "Paint" not in text
    assert "\"Base\" and \"Trim\" run along the same line" in text
    assert "1 of the 2 \"Wall\" runs have no wall height" in text
    assert "A cutout is not inside any area" in text
    assert "2 measurement(s) sit where the sheet has no scale" in text
    assert got[0]["m"] == [0, 1]
    assert view3d.checks([M("area", SQ), M("length", [[0, 0], [9, 9]])]) == []


P = fitz.Point


def _sheet(win, tmp_path, name):
    d = fitz.open()
    d.new_page(width=612, height=792)
    path = str(tmp_path / name)
    d.save(path)
    win.open_path(path)
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)  # 10/ft
    return v


def test_from_a_pdf(win, tmp_path, monkeypatch):
    v = _sheet(win, tmp_path, "three-d-a.pdf")
    empty, none = view3d.from_doc(v.doc, 0)
    assert empty["faces"] == [] and none == [] and empty["checks"] == []
    v.style["subject"] = "Slab"
    assert v.commit_points("measure_area", [P(*p) for p in SQ])
    v.style["subject"] = "Pipe"
    assert v.commit_points("measure_polylength", [P(100, 100), P(300, 100)])
    v.style["subject"] = "Drywall"
    monkeypatch.setattr(v, "ask_wall",
                        lambda current=None: {"height": 9, "openings": 0})
    assert v.commit_points("measure_wall", [P(100, 300), P(300, 300)])
    sc, ms = view3d.from_doc(v.doc, 0)
    assert sc["count"] == 3
    by = {m["group"]: m for m in ms}
    assert by["Slab"]["type"] == "area" and by["Pipe"]["type"] == "length"
    assert by["Drywall"]["type"] == "length" and by["Drywall"]["height"] == 9
    assert by["Slab"]["ppu"] == pytest.approx(10) and sc["unit"] == "ft"
    assert sc["size"] == pytest.approx(20.0)
    assert [r["group"] for r in sc["legend"]] == ["Drywall", "Pipe", "Slab"]
    walls = [s for s in view3d.build(ms)["solids"] if s["kind"] == "wall"]
    assert sorted(w["z1"] for w in walls) == [9.0, 9.0]
    assert [w["no_height"] for w in walls].count(True) == 1


def test_dialog(win, tmp_path):
    from app import view3d_ui as ui
    v = _sheet(win, tmp_path, "three-d-b.pdf")
    v.style["subject"] = "Slab"
    for _ in range(2):                                   # measured twice
        assert v.commit_points("measure_area", [P(*p) for p in SQ])
    dlg = ui.open_dialog(win, show=False)
    assert dlg.scene["count"] == 2
    assert "measured twice" in dlg.list.item(0).text()
    dlg.list.setCurrentRow(0)
    assert dlg.canvas.mark == {0, 1}
    dlg.legend.setCurrentRow(0)
    assert dlg.canvas.mark == {0, 1}
    dlg.look(215, 35)
    dlg.canvas.turn(10, 100)
    assert dlg.canvas.yaw == 225 and dlg.canvas.pitch == 90
    dlg.canvas.resize(500, 400)
    pix = dlg.canvas.grab()
    assert dlg.canvas.drawn == len(dlg.scene["faces"]) == 10
    assert not pix.isNull()
    dlg.walls.setChecked(False)
    assert not dlg.height.isEnabled()
    dlg.close()


def test_web_marks_give_the_same_scene():
    from app import webapi
    data = {"v": 1, "scales": [{"page": 0, "all": True, "ppu": 10,
                                "unit": "ft", "name": ""},
                               {"page": 2, "all": False, "ppu": 20,
                                "unit": "m", "name": ""}],
            "marks": [{"page": 0, "type": "area", "group": "Slab",
                       "pts": SQ},
                      {"page": 0, "type": "area", "group": "Slab",
                       "pts": SQ},
                      {"page": 0, "type": "length", "group": "Wall",
                       "pts": [[100, 100], [300, 100]]},
                      {"page": 2, "type": "count", "group": "Drain",
                       "pts": [[10, 10]]},
                      {"page": 1, "type": "length", "group": "Other",
                       "pts": [[0, 0], [10, 0]]}]}
    sc = view3d.from_web(data, 0)
    assert sc["count"] == 3 and sc["size"] == pytest.approx(20.0)
    assert "measured twice" in sc["checks"][0]["text"]
    assert view3d.from_web(data, 2)["unit"] == "m"
    assert view3d.from_web(data, 5)["faces"] == []
    import json
    got = json.loads(webapi.call("view3d", json.dumps(
        {"data": data, "page": 0, "wall": 12, "walls": True})))
    assert got["ok"] and got["count"] == 3
    wall = [f for f in got["faces"] if f["kind"] == "wall"][0]
    assert wall["pts"][2][2] == 12
    bad = json.loads(webapi.call("view3d", json.dumps({"data": {"x": 1}})))
    assert not bad["ok"] and "not a QuantiSheet takeoff" in bad["error"]
