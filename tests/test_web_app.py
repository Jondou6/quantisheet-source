"""QuantiSheet on the web (Dec 1, Jon: a web version for phones and tablets,
to live on quantisheet.com). The page runs in a phone's browser; these
check the build and the page script without one (tools/web_test/run.js
plays it in a phone-sized browser)."""
import importlib.util
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool():
    spec = importlib.util.spec_from_file_location(
        "build_web_app", os.path.join(ROOT, "tools", "build_web_app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_the_build_swaps_in_the_web_scripts(tmp_path):
    tool = _tool()
    out = tool.build(str(tmp_path / "dist"))
    viewer = _read(out, "pdfjs", "web", "viewer.html")
    assert "web-qs.js" in viewer and "takeoff.js" in viewer
    # the add-on's own scripts (they talk to the add-on) are left out
    assert "viewer-qs.js" not in viewer and "core.js\"" not in viewer
    assert "<title>QuantiSheet</title>" in viewer
    for name in ("index.html", "takeoff.js", "web-qs.js", "version.json"):
        assert os.path.isfile(os.path.join(out, name)), name
    with open(os.path.join(out, "version.json"), encoding="utf-8") as f:
        assert json.load(f)["version"] == tool.version()
    # the shared takeoff column is the add-on's, unchanged
    assert _read(out, "takeoff.js") == _read("browser_extension", "takeoff.js")


def test_the_add_on_viewer_still_has_the_lines_the_build_replaces():
    assert _tool().OLD_LINES in _read("browser_extension", "pdfjs", "web",
                                      "viewer.html")


def test_the_web_page_sends_nothing_anywhere():
    js = _read("web_app", "web-qs.js")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
                 "chrome.runtime", "http://", "https://"):
        assert word not in js, word
    assert "Nothing is uploaded" in js
    # PDF.js is told not to open a sample file or run a PDF's scripts
    assert "defaultUrl" in js and "enableScripting" in js


def test_the_csv_holds_quantities_only_and_is_safe_in_a_spreadsheet():
    js = _read("web_app", "web-qs.js")
    assert re.search(r"function csvCell", js)
    # a cell starting = + - @ is made plain text (formula-safe)
    assert "=+\\-@" in js or "[=+\\-@" in js
    for word in ("price", "cost", "$"):
        assert word not in js.lower().split("csvtext")[1][:600], word


def test_finger_taps_reach_further_for_a_line_end():
    t = _read("browser_extension", "takeoff.js")
    assert 'e.pointerType === "touch" ? 20 : 9' in t
    assert "window.QS_WEB" in t and "window.QSTakeoff" in t


def test_the_pdf_can_be_edited_and_saved_on_any_screen():
    """Dec 1 (Jon): "at quantisheet.com/app we need to be able to edit the
    pdf" - PDF.js's own editing tools, shown on a phone with Edit, and
    Save PDF writes the edits into the downloaded PDF."""
    js = _read("web_app", "web-qs.js")
    assert 'o.set("annotationEditorMode", 0)' in js
    assert "qsWebEdit" in js and "qsWebSavePdf" in js
    assert "body.qsEditing #editorModeButtons{display:flex!important}" in js
    assert "app.downloadOrSave()" in js
    t = _read("browser_extension", "takeoff.js")
    assert '"switchannotationeditormode"' in t and "stop: () =>" in t
