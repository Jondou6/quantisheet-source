"""View > Drawing Color (Dec 23, Jon: "build whatever you think is next"):
the drawing shown in Full Color, Grey or Faded Grey so takeoff and markup
colours stand out on a colourful set (colour-coded MEP sheets, renderings,
aerial photos) - as other takeoff programs do (grayscale drawings, a plan view).
Only the screen's picture of the drawing changes: markups keep their
colours, and the PDF, exports and the automatic tools see the real thing.
The web build has the same choice (web_app/web-tone.js). Made-up files."""
import json
import os

import fitz
import pytest

from app import render_opts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _pdf(path):
    d = fitz.open()
    pg = d.new_page(width=300, height=200)
    pg.draw_rect(fitz.Rect(10, 10, 140, 190), color=(1, 0, 0), fill=(1, 0, 0))
    pg.draw_line((150, 100), (290, 100), color=(0, 0, 0), width=6)
    a = pg.add_rect_annot(fitz.Rect(200, 20, 280, 80))
    a.set_colors(stroke=(0, 0, 1), fill=(0, 0, 1))
    a.update()
    d.save(path)
    return path


@pytest.fixture(autouse=True)
def _back_to_color():
    yield
    render_opts.set_tone("color")


def test_toned_copies_and_greys():
    p = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 2, 1), False)
    p.set_pixel(0, 0, (255, 0, 0))
    p.set_pixel(1, 0, (0, 0, 0))
    render_opts.set_tone("color")
    assert render_opts.toned(p).pixel(0, 0) == (255, 0, 0)
    render_opts.set_tone("grey")
    g = render_opts.toned(p)
    r, gg, b = g.pixel(0, 0)
    assert r == gg == b and r < 200 and g.pixel(1, 0) == (0, 0, 0)
    render_opts.set_tone("faded")
    f = render_opts.toned(p)
    assert f.pixel(1, 0) == (0x8C, 0x8C, 0x8C)       # black lines show grey
    assert f.pixel(0, 0)[0] > r                       # lighter than grey
    assert p.pixel(0, 0) == (255, 0, 0)               # the original is kept
    render_opts.set_tone("purple")
    assert render_opts.STATE["tone"] == "color"


@pytest.fixture
def win(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    qapp = QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1200, 900)
    yield w
    if w._view is not None:
        w._view.dirty = False
    w.close()
    w.deleteLater()
    qapp.processEvents()


def test_view_menu_greys_the_drawing_not_the_markups(win, tmp_path):
    from app import settings
    path = _pdf(str(tmp_path / "colour plan.pdf"))
    win.open_path(path)
    v = win._view
    pg = v.doc[0]
    assert set(win.tone_actions) == {"color", "grey", "faded"}
    assert win.tone_actions["color"].isChecked()
    shot = lambda: v._page_pixmap(pg, 1.0, False)          # noqa: E731
    red, blue = (60, 100), (240, 50)
    assert shot().pixel(*red)[:3] == (255, 0, 0)
    win.tone_actions["grey"].trigger()
    assert settings.get("drawing_tone") == "grey" and render_opts.STATE["tone"] == "grey"
    px = shot()
    r, g, b = px.pixel(*red)[:3]
    assert r == g == b                                    # the drawing is grey
    br, bg, bb = px.pixel(*blue)[:3]
    assert bb > 200 and br < 60 and bg < 60               # the markup keeps its blue
    win.set_drawing_tone("faded")
    assert win.tone_actions["faded"].isChecked()
    f = shot()
    assert f.pixel(225, 100)[0] >= 0x80                   # the black line is faded
    assert f.pixel(*blue)[2] > 200
    # the PDF itself, and every other render, is unchanged
    assert pg.get_pixmap(annots=False).pixel(*red)[:3] == (255, 0, 0)
    win.set_drawing_tone("color")
    assert shot().pixel(*red)[:3] == (255, 0, 0)


def test_web_build_has_the_same_choice():
    src = open(os.path.join(ROOT, "tools", "build_web_app.py"), encoding="utf-8").read()
    assert '"web-tone.js"' in src
    js = open(os.path.join(ROOT, "web_app", "web-tone.js"), encoding="utf-8").read()
    assert "qsTone" in js and "grayscale(1)" in js and ".canvasWrapper canvas" in js


@pytest.mark.parametrize("lang", ["es", "fr"])
def test_names_in_spanish_and_french(lang):
    d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
    for en in ("Drawing Color", "Full Color", "Grey", "Faded Grey"):
        assert en in d["phrases"] or en in d["strings"], en
