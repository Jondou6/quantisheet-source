"""Tool Chest on the web build (web-tools.js, Dec 10)."""
import json
import os
import re
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools", "web_test"))

from app import toolchest, webapi_pdf  # noqa: E402
import tools_made_up  # noqa: E402


def _js():
    with open(os.path.join(ROOT, "web_app", "web-tools.js"),
              encoding="utf-8") as f:
        return f.read()


def test_the_built_in_set_is_the_desktops():
    js = _js()
    block = js[js.index("const DEFAULT"):js.index("let box")]
    got = re.findall(r'\{ name: "([^"]+)", tool: "([^"]+)", color: '
                     r'\[([^\]]+)\], subject: "([^"]+)" \}', block)
    want = [(t["name"], t["tool"], t["color"], t["subject"])
            for t in toolchest.DEFAULT["Takeoff"]]
    assert [(n, t, [float(x) for x in c.split(",")], s)
            for n, t, c, s in got] == want


def test_the_file_format_is_the_desktops(tmp_path):
    js = _js()
    assert f'const FORMAT = "{toolchest.FORMAT}"' in js
    assert '"My Tools.qstools"' in js and toolchest.FILE_EXT == ".qstools"
    # a file shaped as the page writes one opens on a computer
    p = tmp_path / "My Tools.qstools"
    p.write_text(json.dumps({"format": toolchest.FORMAT, "version": 1,
                             "sets": {"My Tools": [
                                 {"name": "EMT 3/4",
                                  "tool": "measure_polylength",
                                  "subject": "EMT 3/4"}]}}))
    got = toolchest.read_sets(str(p), known={"measure_polylength"})
    assert got["sets"]["My Tools"][0]["subject"] == "EMT 3/4"


def test_the_kinds_the_page_maps_are_real_tools():
    js = _js()
    kinds = dict(re.findall(r"(\w+): \"(length|area|count)\"",
                            js[js.index("const KIND ="):
                               js.index("const KIND_TOOL")]))
    assert kinds == {"measure_length": "length",
                     "measure_polylength": "length",
                     "measure_area": "area", "count": "count",
                     # wall area and volume take a height / depth (Dec 22)
                     "measure_wall": "length", "measure_volume": "area"}


def test_a_bluebeam_set_is_read_for_the_page(tmp_path):
    _qs, bt = tools_made_up.make(str(tmp_path))
    got = webapi_pdf.toolset_read(bt)
    tools = {t["name"]: t["tool"] for t in got["sets"]["Estimating Tools"]}
    assert tools["Carpet Tile"] == "measure_area"
    assert tools["Duplex Outlet"] == "count"
    assert tools["Wall Type A"] == "measure_polylength"
    json.dumps(got)
    with pytest.raises(ValueError):
        bad = tmp_path / "x.btx"
        bad.write_text("not a tool set")
        webapi_pdf.toolset_read(str(bad))


def test_it_is_in_the_web_build():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_web_app as tool
    assert "web-tools.js" in tool.SCRIPTS
    mods = tool.web_modules()
    assert "app.toolchest" in mods and "app.btx" in mods
    with open(os.path.join(ROOT, "web_app", "web-qs.js"),
              encoding="utf-8") as f:
        assert "qsWebChest" in f.read()


def test_export_to_excel_on_the_web(tmp_path):
    """PDF Tools > Pages > Export to Excel (Dec 11): the desktop's own
    export through the one web entry, and the button that calls it."""
    import zipfile
    import fitz
    from app import webapi
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    for i in range(8):
        p.insert_text((40, 100 + 14 * i), str(700 + i), fontsize=9)
        p.insert_text((120, 100 + 14 * i), f"Made-up Vendor {i}", fontsize=9)
        p.insert_text((400, 100 + 14 * i), f"{1000 + i}.50", fontsize=9)
    src, out = str(tmp_path / "a.pdf"), str(tmp_path / "a.xlsx")
    d.save(src)
    got = json.loads(webapi.call("export_excel", json.dumps(
        {"path": src, "out": out})))
    assert got["ok"] and got["sheets"] == 1 and got["scanned"] == []
    assert not got["empty"] and got["note"] == ""
    with zipfile.ZipFile(out) as z:
        xml = z.read("xl/worksheets/sheet1.xml").decode()
    assert '<c r="A1"><v>700</v></c>' in xml
    assert ">Made-up Vendor 0</t>" in xml and "<v>1000.50</v>" in xml
    with open(os.path.join(ROOT, "web_app", "web-pdf.js"),
              encoding="utf-8") as f:
        js = f.read()
    assert 'call("export_excel"' in js and 'a: "excel"' in js


def test_the_review_set_is_the_desktops_and_draws_markups():
    """Dec 22: the desktop's Review set is here too, and its cloud, note,
    arrow and box tools open the editing tools with the tool's colour,
    width and subject. A highlight or pen tool picks PDF.js's own Highlight
    or Draw in the tool's colour and thickness."""
    js = _js()
    block = js[js.index('"Review": ['):js.index("let box")]
    got = re.findall(r'\{ name: "([^"]+)", tool: "([^"]+)", color: \[([^\]]+)\], '
                     r'width: ([\d.]+), subject: "([^"]+)" \}', block)
    want = [(t["name"], t["tool"], t["color"], t["subject"])
            for t in toolchest.DEFAULT["Review"]]
    assert [(n, t, [float(x) for x in c.split(",")], s)
            for n, t, c, _w, s in got] == want
    mark = dict(re.findall(r'(\w+): "(\w+)"', js[js.index("const MARK ="):js.index("const MARK_WORD")]))
    assert mark == {"add_cloud": "cloud", "add_note": "note", "arrow": "arrow", "add_line": "line",
                    "add_rect": "rect", "add_ellipse": "ellipse", "add_ink": "pen",
                    "add_highlight": "highlight", "add_polygon": "polygon", "add_polyline": "polyline"}
    edit = open(os.path.join(ROOT, "web_app", "web-edit.js"), encoding="utf-8").read()
    assert "QSEdit.useTool = (kind, t) =>" in edit and "Subj: PDFLib.PDFString.of(" in edit
    assert "const PDFJS_MODE = { pen: 15, highlight: 9 };" in edit
    # the browser add-on's chest knows the same tools
    take = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    web = dict(re.findall(r'(\w+): "(\w+)"', take[take.index("const WEB_MARK ="):take.index("function markKind")]))
    assert web == mark


def test_polygon_and_polyline_are_markups():
    """Dec 22: the editing tools draw a polygon and a polyline (a tap at
    each corner), saved as PDF Polygon and PolyLine markups with their
    corners, and both are among the phone's and iPad's shapes."""
    edit = open(os.path.join(ROOT, "web_app", "web-edit.js"), encoding="utf-8").read()
    assert 'polygon: "Polygon", polyline: "PolyLine" };' in edit
    assert "fields.Vertices = [].concat(...s.pts);" in edit
    assert '["polygon", "⬠",' in edit and '["polyline", "⌇",' in edit
    for f in ("web-phone.js", "web-tablet.js"):
        js = open(os.path.join(ROOT, "web_app", f), encoding="utf-8").read()
        assert '"arrow", "polygon", "polyline", "cloud"' in js, f


def test_leaving_draw_keeps_the_drawing():
    """Dec 22: PDF.js 4.10 switched Draw off before finishing the open
    drawing (it threw, and the drawing was lost; a save while drawing left
    it out). The drawing is finished first, on a mode change and before
    every save."""
    edit = open(os.path.join(ROOT, "web_app", "web-edit.js"), encoding="utf-8").read()
    fin = edit[edit.index("function guardDrawing()"):edit.index("QSEdit.finishDrawing =")]
    assert "x.mode !== d.get.call(this)) finishDrawing()" in fin
    assert "proto.saveDocument = function (...a) { finishDrawing();" in fin
    assert "guardDrawing();" in edit[edit.index("function start()"):]
    state = edit[edit.index("async function docState("):]
    assert state.index("finishDrawing();") < state.index("annotationStorage.size > 0")
