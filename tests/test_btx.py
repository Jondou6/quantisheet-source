"""Bluebeam Tool Chest sets (.btx) open into the Tool Chest (plan item
18.1, Dec 6). The samples are written here the way Bluebeam writes them:
each tool's PDF dictionary as hex text of zlib-packed bytes."""
import os
import zlib

import pytest

from app import btx, startfiles, toolchest
from app.viewer import TOOLS

KNOWN = set(TOOLS)


def _pack(text, enc="latin-1"):
    return zlib.compress(text.encode(enc)).hex().upper()


def _item(type_name, raw, packed=True, extra=""):
    body = _pack(raw) if packed else raw.replace("&", "&amp;").replace(
        "<", "&lt;").replace(">", "&gt;")
    return (f'<ToolChestItem Version="1"><Resource />{extra}'
            f"<Type>Bluebeam.PDF.Annotations.{type_name}</Type>"
            "<X>0</X><Y>0</Y><Index>0</Index><Mode>properties</Mode>"
            f"<Raw>{body}</Raw></ToolChestItem>")


def _file(tmp_path, title, items, name="Estimating.btx", packed=True):
    t = _pack(title) if packed else title
    xml = ('<?xml version="1.0" encoding="utf-8"?>\n'
           f'<BluebeamRevuToolSet Version="1"><Title>{t}</Title>'
           + "".join(items) + "</BluebeamRevuToolSet>")
    p = tmp_path / name
    p.write_text(xml, encoding="utf-8")
    return str(p)


AREA = ("<</Type/Annot/Subtype/Polygon/IT/PolygonDimension"
        "/Subj(Carpet Tile)/C[0 0.5 1]/IC[0 0.5 1]/CA 0.4"
        "/BS<</W 2/S/S>>/Measure<</Type/Measure/Subtype/RL"
        "/X[<</U(ft)/C 1/D 100>>]>>/BSIColumnData[(Flooring)()(CPT-1)]>>")
COUNT = ("<</Type/Annot/Subtype/Circle/IT/PolygonCount"
         "/Subj(Duplex Outlet)/C[1 0 0]/BSIColumnData[(Electrical)]>>")
LENGTH = ("<</Type/Annot/Subtype/PolyLine/IT/PolyLineDimension"
          "/Subj(Wall Type A)/C[0.2 0.2 0.2]/BS<</W 3>>"
          "/Measure<</X[<</U(ft' in\")>>]>>>>")
CLOUD = "<</Type/Annot/Subtype/Polygon/IT/PolygonCloud/Subj(Rev 2)/C[1 0 0]>>"
ARROW = ("<</Type/Annot/Subtype/Line/LE[/None/OpenArrow]"
         "/Subj(Callout Arrow)/C[0 0 1]>>")


def test_reads_bluebeam_measurements_and_markups(tmp_path):
    path = _file(tmp_path, "Estimating Tools", [
        _item("AnnotationMeasureArea", AREA),
        _item("AnnotationMeasureCount", COUNT),
        _item("AnnotationMeasurePerimeter", LENGTH),
        _item("AnnotationPolygon", CLOUD),          # cloud by its intent
        _item("AnnotationLine", ARROW),             # a line with an arrow
    ])
    got = btx.read(path, KNOWN)
    tools = got["sets"]["Estimating Tools"]
    by = {t["name"]: t for t in tools}
    area = by["Carpet Tile"]
    assert area["tool"] == "measure_area"
    assert area["color"] == [0, 0.5, 1] and area["fill"] == [0, 0.5, 1]
    assert area["opacity"] == 0.4 and area["width"] == 2
    assert area["unit"] == "ft"
    assert area["fields"] == {"Column 1": "Flooring", "Column 3": "CPT-1"}
    assert by["Duplex Outlet"]["tool"] == "count"
    assert by["Wall Type A"]["tool"] == "measure_polylength"
    assert by["Wall Type A"]["unit"] == "ft" and by["Wall Type A"]["width"] == 3
    assert by["Rev 2"]["tool"] == "add_cloud"
    assert by["Callout Arrow"]["tool"] == "arrow"
    assert got["skipped"] == 0


def test_plain_raw_title_from_file_name_and_unicode(tmp_path):
    # older files: plain dictionary text; a subject in UTF-16 (byte-order
    # mark + octal escapes, the way PDF writes it); an empty title
    subj = "\\376\\377\\000C\\000a\\000f\\000\\351"        # "Café"
    raw = f"<</Subtype/Square/Subj({subj})/C[0.5]/BS<</W 1>>>>"
    path = _file(tmp_path, "", [_item("AnnotationSquare", raw, packed=False)],
                 name="Site Review.btx", packed=False)
    got = btx.read(path, KNOWN)
    (name, tools), = got["sets"].items()
    assert name == "Site Review"
    assert tools[0] == {"name": "Café", "tool": "add_rect", "subject": "Café",
                        "color": [0.5, 0.5, 0.5], "width": 1.0}


def test_unknown_tools_left_out_and_names_kept_apart(tmp_path):
    raw = "<</Subtype/Polygon/IT/PolygonDimension/Subj(Slab)>>"
    path = _file(tmp_path, "Mixed", [
        _item("AnnotationMeasureArea", raw),
        _item("AnnotationMeasureArea", raw),
        _item("AnnotationSketchToScale3D", "<</Subtype/Sound>>"),
    ])
    got = btx.read(path, KNOWN)
    names = [t["name"] for t in got["sets"]["Mixed"]]
    assert names == ["Slab", "Slab (2)"]
    assert got["skipped"] == 1
    # a tool this program hasn't got is left out, not guessed
    with pytest.raises(btx.BtxError):
        btx.read(path, {"count"})
    with pytest.raises(btx.BtxError):
        btx.read(_file(tmp_path, "None", [
            _item("AnnotationSketchToScale3D", "<</Subtype/Sound>>")],
            name="none.btx"), KNOWN)


def test_default_subject_gives_way_to_label(tmp_path):
    raw = "<</Subtype/Polygon/IT/PolygonDimension/Subj(Area Measurement)>>"
    path = _file(tmp_path, "T", [
        _item("AnnotationMeasureArea", raw, extra="<Name>Roofing</Name>"),
        _item("AnnotationMeasureArea", raw)])
    names = [t["name"] for t in btx.read(path, KNOWN)["sets"]["T"]]
    assert names == ["Roofing", "Area Measurement"]


def test_hostile_and_wrong_files_refused(tmp_path):
    bomb = tmp_path / "bomb.btx"
    bomb.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>'
                    "<BluebeamRevuToolSet>&a;</BluebeamRevuToolSet>")
    with pytest.raises(btx.BtxError):
        btx.read(str(bomb), KNOWN)
    other = tmp_path / "other.btx"
    other.write_text("<Profile><Thing/></Profile>")
    with pytest.raises(btx.BtxError):
        btx.read(str(other), KNOWN)
    junk = tmp_path / "junk.btx"
    junk.write_bytes(b"\x00\x01not xml")
    with pytest.raises(btx.BtxError):
        btx.read(str(junk), KNOWN)
    # a packed part that unpacks past the cap is refused, not read
    huge = zlib.compress(b"(" + b"a" * (btx.MAX_RAW + 10) + b")").hex()
    with pytest.raises(btx.BtxError):
        btx.unpack(huge)


def test_tool_chest_reads_btx_like_its_own_files(tmp_path):
    path = _file(tmp_path, "Estimating Tools", [
        _item("AnnotationMeasureArea", AREA),
        _item("AnnotationSketchToScale3D", "<</Subtype/Sound>>")])
    data = toolchest.read_sets(path, known=KNOWN)
    assert data["from"] == "btx" and data["skipped"] == 1
    t = data["sets"]["Estimating Tools"][0]
    assert t == toolchest.clean_tool(t, KNOWN)      # only Tool Chest keys
    chest = {}
    import app.toolchest as tc
    saved = []
    old = tc.save
    tc.save = lambda c: saved.append(dict(c))
    try:
        assert toolchest.merge(chest, data["sets"]) == ["Estimating Tools"]
    finally:
        tc.save = old
    assert toolchest.style_of(chest["Estimating Tools"][0])["fields"] == {
        "Column 1": "Flooring", "Column 3": "CPT-1"}
    bad = tmp_path / "bad.btx"
    bad.write_text("nope")
    with pytest.raises(toolchest.ToolSetError):
        toolchest.read_sets(str(bad), known=KNOWN)


def test_btx_opens_from_the_command_line(tmp_path):
    path = _file(tmp_path, "T", [_item("AnnotationMeasureArea", AREA)])
    assert startfiles.openable(path)
    assert os.path.splitext(path)[1] in toolchest.OPEN_EXTS
