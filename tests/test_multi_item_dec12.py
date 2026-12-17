"""Multi-Item Takeoff (Dec 12): one traced shape, taken off as several items at once."""
import os
import sys

import fitz
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import annotate, multi_item  # noqa: E402

try:
    from test_gui import win, qapp  # noqa: F401,E402
except Exception:                                         # noqa: BLE001
    pass


def test_typed_items_and_plan():
    got = multi_item.parse_typed("Carpet\nBase: length\n\nSlab : volume\n"
                                 "Edge: LF", "area")
    assert got == [("Carpet", "area"), ("Base", "length"),
                   ("Slab", "volume"), ("Edge", "length")]
    with pytest.raises(ValueError):
        multi_item.parse_typed("Carpet: bags")
    styles = [multi_item.style_for_name(n, k) for n, k in got]
    take, skipped = multi_item.plan("area", styles)
    assert [(s["subject"], k, c) for s, k, c in take] == [
        ("Carpet", "area", False), ("Base", "length", True),
        ("Slab", "volume", False), ("Edge", "length", True)]
    assert all("_mtype" not in s for s, _k, _c in take)
    take, skipped = multi_item.plan("length", styles)
    assert [s["subject"] for s, _k, _c in take] == ["Base", "Edge"]
    assert skipped == ["Carpet", "Slab"]
    # the same colour the web gives a name
    from app import webmarks
    assert multi_item.PALETTE == webmarks.PALETTE
    assert multi_item.color_for("Carpet") == webmarks.PALETTE[
        sum(map(ord, "Carpet")) % len(webmarks.PALETTE)]


def test_chest_tools_take_part():
    items = multi_item.chest_items()
    kinds = {t["name"]: k for _g, t, k in items}
    assert kinds["Flooring"] == "area" and kinds["Interior Wall"] == \
        "length"
    assert "Doors" not in kinds                      # counts don't
    st = multi_item.style_for_tool(
        [t for _g, t, _k in items if t["name"] == "Flooring"][0])
    assert st["_mtype"] == "area" and st["subject"]


def test_one_outline_three_items_one_undo(win):
    v = win._view
    assert v.calibrate(100.0, real=10, unit="ft", all_pages=True)
    styles = [multi_item.style_for_name("Carpet", "area"),
              multi_item.style_for_name("Ceiling", "area"),
              multi_item.style_for_name("Base", "length"),
              dict(multi_item.style_for_name("Slab", "volume"),
                   depth="6\"")]
    assert win.multi_item_takeoff(styles=styles, drawn="area")
    assert v.tool == "measure_area" and len(v.multi_styles) == 4
    before = len(annotate.takeoff_items(v.doc))
    sq = [fitz.Point(300, 450), fitz.Point(400, 450), fitz.Point(400, 550),
          fitz.Point(300, 550)]
    assert v.commit_points("measure_area", sq) == 4
    items = {i["group"]: i for i in annotate.takeoff_items(v.doc)}
    assert len(annotate.takeoff_items(v.doc)) == before + 4
    a = items["Carpet"]["value"]
    assert a > 0 and items["Ceiling"]["value"] == pytest.approx(a)
    assert items["Carpet"]["type"] == "area"
    side = a ** 0.5
    assert items["Base"]["type"] == "length"
    assert items["Base"]["value"] == pytest.approx(4 * side, rel=1e-3)
    assert items["Slab"]["type"] == "volume"
    assert items["Slab"]["value"] == pytest.approx(a * 0.5, rel=1e-3)
    v.history_undo() if hasattr(v, "history_undo") else win.undo()
    assert len(annotate.takeoff_items(v.doc)) == before
    # another tool ends it
    win.set_tool("measure_length", ask=False)
    assert v.multi_styles is None


def test_a_run_takes_only_length_items(win):
    v = win._view
    assert v.calibrate(100.0, real=10, unit="ft", all_pages=True)
    styles = [multi_item.style_for_name("Wire", "length"),
              multi_item.style_for_name("Conduit", "length"),
              multi_item.style_for_name("Carpet", "area")]
    assert win.multi_item_takeoff(styles=styles, drawn="length")
    assert v.tool == "measure_polylength"
    pts = [fitz.Point(50, 450), fitz.Point(250, 450), fitz.Point(250, 350)]
    assert v.commit_points("measure_polylength", pts) == 2
    groups = [i["group"] for i in annotate.takeoff_items(v.doc)]
    assert "Wire" in groups and "Conduit" in groups
    assert "Carpet" not in groups


def test_the_dialog(win):
    dlg = win.multi_item_takeoff(show=False)
    assert dlg.list.count() >= 4
    dlg.typed.setPlainText("Carpet")
    with pytest.raises(ValueError):
        dlg.picked()                          # one item isn't several
    dlg.typed.setPlainText("Carpet: area\nBase: length")
    styles, names, text = dlg.picked()
    assert [s["subject"] for s in styles] == ["Carpet", "Base"]
    dlg.draw.setCurrentIndex(1)               # a run: Base only
    with pytest.raises(ValueError):
        dlg.picked()


def test_the_web_takes_several_items_from_one_shape():
    """The web (and the browser add-on) takeoff column: "Also as" names,
    and the closed perimeter of an area for a length item - the same
    rules as the desktop, carried to QuantiSheet as ordinary marks."""
    import json
    import subprocess
    ext = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "browser_extension", "takeoff.js")
    js = """
const t = require(process.argv[1]);
console.log(JSON.stringify([
  t.alsoItems('area', 'Ceiling, Base: length ; Pad: SF,,  '),
  t.alsoItems('length', 'Wire\\nConduit: LF')]));
"""
    r = subprocess.run(["node", "-e", js, ext], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    area, run = json.loads(r.stdout)
    assert area == [{"group": "Ceiling", "type": "area"},
                    {"group": "Base", "type": "length"},
                    {"group": "Pad", "type": "area"}]
    assert run == [{"group": "Wire", "type": "length"},
                   {"group": "Conduit", "type": "length"}]
