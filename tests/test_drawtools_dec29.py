"""Small drawing tools (Dec 29, gap 22): a vector snippet pasted at the
target sheet's scale, and parametric door symbols. The same Python runs on
a PC and, through Pyodide, on the web."""
import math
import os
import sys

import pytest

fitz = pytest.importorskip("fitz")
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))
from app import annotate, doorsym, snippet  # noqa: E402

try:
    from test_gui import ANSWERS, qapp, win  # noqa: E402,F401
except Exception:                                         # noqa: BLE001
    pass


def _job(path, rot=0):
    """Page 1 a detail at 1/4" = 1' (18 pt a foot), page 2 a plan at
    1/8" = 1' (9 pt a foot), page 3 with no scale."""
    d = fitz.open()
    for _ in range(3):
        d.new_page(width=1296, height=864)
    a = d[0]
    a.draw_rect(fitz.Rect(100, 100, 172, 136))          # 4 ft x 2 ft
    a.insert_text((105, 120), "DETAIL A", fontsize=10)
    d[1].set_rotation(rot)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=18.0,
                                         unit="ft"))
    annotate.apply_op(d, annotate.new_op("set_scale", 1, ppu=9.0, unit="ft"))
    d.save(path)
    return path


def _upright(page):
    ln = page.get_text("dict")["blocks"][0]["lines"][0]
    m = page.rotation_matrix
    v = fitz.Point(ln["dir"]) * fitz.Matrix(m.a, m.b, m.c, m.d, 0, 0)
    return ln["spans"][0]["text"], (round(v.x, 3), round(v.y, 3))


def _box(page):
    return [d["rect"] for d in page.get_drawings()
            if d["rect"].width > 5 and d["rect"].height > 5][0]


@pytest.mark.parametrize("rot", [0, 90, 270])
def test_snippet_lands_at_the_target_scale(tmp_path, rot):
    d = fitz.open(_job(str(tmp_path / "j.pdf"), rot))
    s = snippet.copy(d, 0, (90, 90, 180, 140))
    assert s["ppu"] == 18.0
    op, note = snippet.paste_op(s, d, 1, (600, 400))
    assert "true scale" in note and "50%" in note
    assert annotate.apply_op(d, annotate.new_op(op[1], op[0], **op[2]))
    text, way = _upright(d[1])
    assert text == "DETAIL A" and way == (1.0, 0.0)     # reads the right way
    r = _box(d[1])
    long, short = max(r.width, r.height), min(r.width, r.height)
    assert long == pytest.approx(36, abs=0.6)           # 4 ft at 9 pt/ft
    assert short == pytest.approx(18, abs=0.6)
    # vector, not a picture
    assert not d[1].get_images()


def test_snippet_without_a_scale_says_so(tmp_path):
    d = fitz.open(_job(str(tmp_path / "j.pdf")))
    s = snippet.copy(d, 0, (90, 90, 180, 140))
    op, note = snippet.paste_op(s, d, 2, None)
    assert "no scale" in note and op[2]["factor"] == 1.0
    with pytest.raises(ValueError):
        snippet.paste_op(s, d, 1, (5000, 5000))
    with pytest.raises(ValueError):
        snippet.copy(d, 0, (10, 10, 11, 11))


def test_metric_to_imperial():
    s = {"ppu": 10.0, "unit": "m", "w": 100, "h": 50, "data": "",
         "rotation": 0}
    d = fitz.open()
    d.new_page()
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=6.0, unit="ft"))
    f, _ = snippet.factor(s, d, 0, (10, 10))
    assert f == pytest.approx(6.0 * 3.28084 / 10.0)


def test_door_widths_and_parts():
    assert doorsym.parse_width("3'-0\"") == 3.0
    assert doorsym.parse_width("36\"") == 3.0
    assert doorsym.parse_width("3' 6\"") == 3.5
    assert doorsym.parse_width("900 mm") == pytest.approx(2.9528, abs=1e-3)
    assert doorsym.parse_width("wide") is None
    leaf, arc = doorsym.strokes((0, 0), (36, 0))
    assert leaf[1] == pytest.approx([0, -36], abs=1e-6)   # open to the left
    assert arc[0] == pytest.approx([36, 0]) and \
        arc[-1] == pytest.approx([0, -36], abs=1e-6)
    leaf, _ = doorsym.strokes((0, 0), (36, 0), hinge="b", side=-1)
    assert leaf[0] == [36, 0] and leaf[1] == pytest.approx([36, 36], abs=1e-6)
    pair = doorsym.strokes((0, 0), (72, 0), double=True)
    assert len(pair) == 4
    assert math.hypot(*pair[0][1]) == pytest.approx(36)
    st = doorsym.strokes((0, 0), (36, 0), angle=45)
    assert st[0][1] == pytest.approx([36 * math.cos(math.pi / 4),
                                      -36 * math.sin(math.pi / 4)])


def test_door_at_the_sheet_scale(tmp_path):
    d = fitz.open(_job(str(tmp_path / "j.pdf")))
    # a 40 pt drag on a 9 pt/ft sheet, but the door is typed 3'-0"
    op, note = doorsym.op(d, 1, (100, 100), (140, 100), 3.0)
    assert not note
    assert op[2]["subject"].startswith("Door 3'-0\" single")
    tip = op[2]["strokes"][0][1]
    assert math.hypot(tip[0] - 100, tip[1] - 100) == pytest.approx(27)
    assert annotate.apply_op(d, annotate.new_op(op[1], op[0], **op[2]))
    pg = d[1]
    a = next(iter(pg.annots()))
    assert a.info["subject"].startswith("Door 3'-0\"")
    # no scale: the drag's length, and the note says so
    op, note = doorsym.op(d, 2, (100, 100), (140, 100), 3.0)
    assert "no scale" in note
    tip = op[2]["strokes"][0][1]
    assert math.hypot(tip[0] - 100, tip[1] - 100) == pytest.approx(40)


def test_web_calls(tmp_path):
    """iPhone, iPad, Android and the website: the same calls, with boxes and
    drags in the PDF's own units (from the bottom left)."""
    from app import webapi
    p = _job(str(tmp_path / "j.pdf"))
    h = 864
    got = webapi.CALLS["snippet_copy"](p, 0, [90, h - 140, 180, h - 90])
    assert got["scale"] and got["w_in"] == 1.2
    out = str(tmp_path / "o.pdf")
    r = webapi.CALLS["snippet_paste"](p, out, 1, [600, h - 400])
    assert "true scale" in r["note"]
    o = fitz.open(out)
    assert "DETAIL A" in o[1].get_text()
    assert _box(o[1]).width == pytest.approx(36, abs=0.6)
    out2 = str(tmp_path / "o2.pdf")
    r = webapi.CALLS["door_place"](out, out2, 1, [100, h - 100],
                                   [140, h - 100], width="36\"",
                                   double=True)
    assert r["note"].startswith("Door 3'-0\" pair")
    o2 = fitz.open(out2)
    pg = o2[1]
    assert [a.type[1] for a in pg.annots()] == ["Ink"]
    with pytest.raises(ValueError):
        webapi.CALLS["door_place"](out, out2, 1, [0, 0], [10, 0],
                                   width="wide")


def test_web_build_ships_it():
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read()
    for m in ("app.webapi_draw", "app.snippet", "app.doorsym"):
        assert m in mods.split()
    js = open(os.path.join(ROOT, "web_app", "web-pdf.js")).read()
    for c in ('"snippet_copy"', '"snippet_paste"', '"door_place"'):
        assert c in js


def test_the_desktop_window(win, tmp_path):
    """Edit > Copy Snippet / Paste Snippet at True Scale and Markup > Door
    Symbol on a PC (Windows, Mac, Linux)."""
    from app import drawtools_ui
    win.open_path(_job(str(tmp_path / "j.pdf")))
    for name in ("Copy Snippet (Vector, Keeps Scale)",
                 "Paste Snippet at True Scale",
                 "Door Symbol (Drag Across the Opening)"):
        assert win.command(name) is not None, name
    v = win._view
    v.go_to(0)
    rect = annotate.from_page(v.pg, fitz.Rect(90, 90, 180, 140))
    assert drawtools_ui.copy_area(v, rect) == 1
    snip = drawtools_ui.clipboard_snippet()
    assert snip and snip["ppu"] == 18.0
    v.go_to(1)
    assert drawtools_ui.paste_at(v, fitz.Point(600, 400)) == 1
    assert "DETAIL A" in v.doc[1].get_text()
    assert drawtools_ui.place_door(
        v, fitz.Point(100, 100), fitz.Point(140, 100),
        {"width": "3'-0\"", "double": False, "hinge": "a", "side": 1,
         "angle": 90}) == 1
    assert any(a.info["subject"].startswith("Door 3'-0\"")
               for a in v.doc[1].annots())
    win.undo()
    win.undo()
