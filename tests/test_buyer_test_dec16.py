"""Chief's buyer test of the web app (1.1.62-w8b, Dec 16): four bugs, each
checked here on the desktop's side and in the web files. The web side is
played in a browser by tools/web_test/buyer_run.js (desktop, iPad, iPhone).

1. F1 (help) and Ctrl+K (Command Search) did nothing on the web.
2. Erase didn't take a click on a measurement's label or just off its line.
3. A unit cost typed in the estimate went back to $0 when a labor line
   was added (the typed box was redrawn before it was saved).
4. Esc threw away the measurement being clicked out; now, as in other takeoff programs,
   Esc (or Enter) finishes it with the points so far, and Esc again puts
   the tool down."""
import json
import os
import re
import shutil
import subprocess

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt                          # noqa: E402
from PySide6.QtTest import QTest                               # noqa: E402

from test_gui import win, qapp, ANSWERS                        # noqa: E402,F401
from test_estimate_lines import area                           # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _node(script):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    got = subprocess.run([node, "-e", script], cwd=ROOT, capture_output=True,
                         text=True, timeout=60)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


# ---- 1. F1 and Ctrl+K ------------------------------------------------------

def test_the_desktop_has_f1_and_ctrl_k():
    menus = _read("app", "mw_menus.py")
    assert re.search(r'"Help Center && Tutorials…", "F1"', menus)
    assert re.search(r'"Command Search…", "Ctrl\+K"', menus)


def test_the_web_build_ships_the_keys():
    build = _read("tools", "build_web_app.py")
    assert '"web-keys.js"' in build.split("SCRIPTS = (", 1)[1].split(")", 1)[0]
    keys = _read("web_app", "web-keys.js")
    assert 'e.key === "F1"' in keys
    assert 'k === "k" && (e.ctrlKey || e.metaKey)' in keys
    assert "QSEstimate.moreTools" in keys


def test_command_search_finds_by_any_word():
    got = _node(r"""
      const { find } = require('./web_app/web-keys.js');
      const list = [
        { label: 'Concrete Calculator', where: 'Estimate > More tools > Calculators', also: '' },
        { label: 'Takeoff: Length', where: 'Takeoff', also: 'length' },
        { label: 'Features & How-To Guide', where: 'Help (F1)', also: 'help manual' },
        { label: 'Labor Rates & Crews', where: 'Estimate > More tools > Estimate', also: '' }];
      const names = (q) => find(list, q).map((c) => c.label);
      console.log(JSON.stringify({ conc: names('conc'), help: names('help'),
        crews: names('labor crews'), len: names('len'), none: names('zzz') }));
    """)
    assert got["conc"] == ["Concrete Calculator"]
    assert got["help"] == ["Features & How-To Guide"]
    assert got["crews"] == ["Labor Rates & Crews"]
    assert got["len"] == ["Takeoff: Length"]
    assert got["none"] == []


# ---- 2. Erase ----------------------------------------------------------------

def test_erase_finds_the_measurement_by_what_was_clicked():
    t = _read("browser_extension", "takeoff.js")
    assert 'el("g", { "data-mark": index })' in t
    assert 'closest("[data-mark]")' in t
    assert "REACH_MOUSE = 10, REACH_TOUCH = 18" in t
    # Erase, Copy As and the Tool Chest all find it the same way
    assert t.count("= clickedMark(e, page, pt);") == 3


# ---- 3. the unit cost ---------------------------------------------------------

def test_web_estimate_saves_a_typed_price_before_redrawing():
    e = _read("web_app", "web-estimate.js")
    assert "await savePending();" in e
    # a change asked while another saves waits; it isn't dropped
    assert "if (busy) return null;" not in e
    assert "queue.then(() => runNow(fn))" in e


def test_desktop_estimate_keeps_a_price_still_being_typed(qapp, win):
    win.show()
    v, e = win._view, win.estimate
    area(v.doc, "Test slab", 50, 20)
    e.refresh()
    r = next(i for i, (k, g) in enumerate(e.kinds)
             if k == "takeoff" and g["name"] == "Test slab")
    dock = e.parent()
    while dock is not None and not hasattr(dock, "setFloating"):
        dock = dock.parent()
    if dock is not None:
        dock.show()
        dock.raise_()
    win.activateWindow()
    QTest.qWaitForWindowActive(win, 2000)
    e.table.setFocus()
    e.table.setCurrentCell(r, e.C_UC)
    e.table.editItem(e.table.item(r, e.C_UC))
    qapp.processEvents()
    ed = qapp.focusWidget()
    assert ed is not None and e.table.isAncestorOf(ed)
    ed.selectAll()
    QTest.keyClicks(ed, "2.5")
    # a labor line added while the price box is still open
    e.add_line(desc="Test framing labor", qty=1, unit="ls", lab="500")
    qapp.processEvents()
    assert "$3,000.00" in e.total.text()           # 1,000 sf x 2.50 + 500


# ---- 4. Esc --------------------------------------------------------------------

def test_desktop_esc_finishes_an_area_then_leaves_the_tool(qapp, win):
    win.show()
    v = win._view
    v.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    before = len(list(v.pg.annots()))
    win.set_tool("measure_area", ask=False)
    for x, y in ((100, 100), (300, 100), (300, 300)):
        QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        QTest.qWait(450)
    v.setFocus()
    QTest.keyClick(v, Qt.Key_Escape)
    assert not v._pts
    assert len(list(v.pg.annots())) > before       # kept, not thrown away
    assert v.tool == "measure_area"
    QTest.keyClick(v, Qt.Key_Escape)                # Esc again: tool down
    assert v.tool is None


def test_desktop_esc_drops_too_few_points(qapp, win):
    v = win._view
    assert v.esc_finishes("measure_polylength", 2)
    assert not v.esc_finishes("measure_area", 2)
    assert not v.esc_finishes("measure_length", 1)
    assert not v.esc_finishes("set_scale", 5)


def test_web_esc_finishes_first():
    t = _read("browser_extension", "takeoff.js")
    assert 'if (e.key === "Escape") escape();' in t
    body = t.split("function escape() {", 1)[1].split("\n  }\n", 1)[0]
    assert body.index("finish();") < body.index("cancel();") < body.index("setTool(state.tool)")
