"""The Properties panel is never cut off (Dec 29, Jon via chief: "this was
never fixed", "the scroll").

With Tool: Select the panel showed only its labels (Color, Fill, Line
width ...) - the values were cut off on the right, and scrolling didn't
bring them back. The panel sat in a scroll area, but its fields had wide
minimums, and the splitter could squeeze the panel down to 68 px.

Now: the panel fits its width at any width the splitter allows (values go
under their labels when it's narrow), it scrolls only up and down with its
scroll bar on its right edge, and it can't be squeezed below
MainWindow.PROPS_MIN_W. Checked at narrow and default window widths, and
at 100%, 125% and 150% scaling (QT_SCALE_FACTOR, in a fresh process)."""
import json
import os
import subprocess
import sys
import textwrap

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_gui import win, qapp                                # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _settle(qapp, n=8):
    import time
    for _ in range(n):           # long enough for the 160 ms slide-in
        qapp.processEvents()
        time.sleep(0.03)


def measure(win, qapp, win_w, dock_w):
    """Where each value control is, against the panel's visible area."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtWidgets import QFormLayout, QWidget
    win.show()
    win.screen_space.props.pin_action.setChecked(True)
    win.resize(win_w, 680)
    _settle(qapp)
    dock = win.props_dock
    # Qt ignores a size below the minimum, so the narrowest asked is the
    # narrowest the splitter allows
    win.resizeDocks([dock], [max(dock_w, dock.minimumWidth())],
                    Qt.Horizontal)
    _settle(qapp)
    p = win.properties
    sc = dock.widget()
    vp = sc.viewport()
    out = {"dock_w": QWidget.width(dock), "dock_min": dock.minimumWidth(), "vp_w": vp.width(),
           "panel_w": QWidget.width(p),
           "hbar": sc.horizontalScrollBar().isVisible(),
           "hbar_max": sc.horizontalScrollBar().maximum(),
           "wrapped": p._form.rowWrapPolicy() != QFormLayout.DontWrapRows,
           "cut": []}
    vbar = sc.verticalScrollBar()
    if vbar.isVisible():
        x = vbar.mapTo(sc, QPoint(0, 0)).x()
        out["vbar_right"] = x >= vp.mapTo(sc, QPoint(0, 0)).x() + \
            vp.width() - 1
    for name in ("color", "fill", "line_width", "opacity", "line_style",
                 "hatch", "layer", "subject", "status", "comment"):
        w = getattr(p, name)
        right = w.mapTo(p, QPoint(QWidget.width(w), 0)).x()
        if right > vp.width() or QWidget.width(w) < 30:
            out["cut"].append(name)
    return out


@pytest.mark.parametrize("win_w,dock_w", [
    (1200, 260),      # default
    (1280, 230),      # 1920 x 1080 at 150%
    (1093, 200),      # 1366 x 768 at 125%
    (900, 120),       # dragged as narrow as it goes
    (900, 60),
])
def test_values_show_at_every_width(win, qapp, win_w, dock_w):
    m = measure(win, qapp, win_w, dock_w)
    assert m["dock_w"] >= win.PROPS_MIN_W, m
    assert m["dock_min"] >= win.PROPS_MIN_W, m
    assert not m["hbar"] and m["hbar_max"] == 0, m
    assert m["panel_w"] <= m["vp_w"], m
    assert m["cut"] == [], m
    assert m.get("vbar_right", True), m


def test_default_width_keeps_labels_beside_values(win, qapp):
    m = measure(win, qapp, 1200, 260)
    assert not m["wrapped"], m


def test_narrow_puts_values_under_labels(win, qapp):
    m = measure(win, qapp, 900, 60)
    assert m["wrapped"], m


def test_a_selected_markup_fits_too(win, qapp):
    import fitz
    v = win._view
    assert v.commit_rect("add_rect", fitz.Rect(400, 500, 480, 560)) == 1
    v.select(next(iter(v.pg.annots())))
    win.properties.refresh()
    assert win.properties.title.text().startswith("<b>Selected")
    m = measure(win, qapp, 900, 120)
    assert m["cut"] == [], m


def test_panel_methods_not_shadowed(win):
    """width() and font() are the panel's own again (fields named
    width/font hid them, so anything asking the panel's width failed)."""
    from PySide6.QtWidgets import QWidget
    p = win.properties
    assert p.width() == QWidget.width(p)
    assert p.font() == QWidget.font(p)


SCRIPT = textwrap.dedent("""
    import json, os, sys, tempfile
    sys.path.insert(0, %(root)r)
    sys.path.insert(0, os.path.join(%(root)r, "tests"))
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    from app import settings, toolchest
    d = tempfile.mkdtemp()
    settings.DIR = d; settings.PATH = d + "/s.json"; settings._cache = None
    toolchest.PATH = d + "/tc.json"
    import make_sample
    from app.main_window import MainWindow
    from test_props_panel_fits import measure
    p = d + "/plan.pdf"; make_sample.make(p)
    w = MainWindow(); w.resize(1200, 680); w.show(); w.open_path(p)
    res = [measure(w, app, ww, dw) for ww, dw in
           ((1280, 260), (1093, 200), (900, 60))]
    res = [dict(r, min_w=w.PROPS_MIN_W) for r in res]
    print("RESULT" + json.dumps(res))
    w._view.dirty = False
    os._exit(0)
""")


@pytest.mark.parametrize("scale", ["1.25", "1.5"])
def test_fits_with_display_scaling(scale, tmp_path):
    env = dict(os.environ, QT_SCALE_FACTOR=scale, QT_QPA_PLATFORM="offscreen",
               QUANTISHEET_SMOKE="1")
    script = tmp_path / "scaled.py"
    script.write_text(SCRIPT % {"root": ROOT})
    r = subprocess.run([sys.executable, str(script)], env=env, cwd=ROOT,
                       capture_output=True, text=True, timeout=180)
    line = [x for x in r.stdout.splitlines() if x.startswith("RESULT")]
    assert line, r.stdout[-2000:] + r.stderr[-2000:]
    for m in json.loads(line[0][6:]):
        assert m["dock_w"] >= m["min_w"], m
        assert not m["hbar"] and m["hbar_max"] == 0, m
        assert m["panel_w"] <= m["vp_w"], m
        assert m["cut"] == [], m
        assert m.get("vbar_right", True), m
