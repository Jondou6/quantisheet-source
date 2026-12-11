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
                     "measure_area": "area", "count": "count"}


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
