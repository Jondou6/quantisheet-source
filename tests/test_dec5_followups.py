"""Dec 5 stress test follow-ups: digits typed on the drawing, Ctrl+W,
the bottom panels, a clean copy of the same drawings, a double-click that
arrives as two presses, and one Esc to leave Length or Count."""
import os

import fitz

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt                          # noqa: E402
from PySide6.QtTest import QTest                               # noqa: E402

from app import quickaccess as QA                              # noqa: E402
from test_gui import win, qapp, ANSWERS                        # noqa: E402,F401


# ---- 11: typing a number on the drawing ------------------------------------------

def test_typed_number_puts_the_tool_back_and_fills_the_page_box(qapp, win):
    v = win._view
    v.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    tools = QA.chest_tools(win)
    assert tools
    win.set_tool("measure_length", ask=False)
    assert QA.number_key(win, 7, now=100.0) in (None, tools[6] if
                                                 len(tools) > 6 else None)
    assert QA.number_key(win, 5, now=100.3) == "typed"
    assert QA.number_key(win, 0, now=100.5) == "typed"
    assert v.tool == "measure_length"              # as it was
    assert win.page_nav.page_box.text() == "750"


def test_one_digit_still_picks_a_tool(qapp, win):
    win._view.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    tools = QA.chest_tools(win)
    win._digit_seq = None
    got = QA.number_key(win, 1, now=200.0)
    assert got is tools[0] and win._view.tool == tools[0]["tool"]
    # a second digit later than a second is a new key, not a number
    got2 = QA.number_key(win, 1, now=202.0)
    assert got2 is tools[0]


def test_zero_alone_does_nothing(qapp, win):
    win._digit_seq = None
    tool = win._view.tool
    assert QA.number_key(win, 0, now=300.0) == ""
    assert win._view.tool == tool


# ---- 15: Ctrl+W ------------------------------------------------------------------

def test_ctrl_w_closes_a_tab(qapp, win):
    from PySide6.QtGui import QKeySequence
    acts = [a for a in win.findChildren(type(win.menuBar().actions()[0]))
            if a.text() == "Close Tab"]
    assert acts
    keys = [k.toString() for k in acts[0].shortcuts()]
    assert "Ctrl+W" in keys and "Ctrl+F4" in keys
    assert QKeySequence("Ctrl+E") not in acts[0].shortcuts()


# ---- 16: bottom panels -----------------------------------------------------------

def test_bottom_panel_opens_usable_and_stays_docked(qapp, win):
    from PySide6.QtWidgets import QDockWidget
    from app import dockfit
    win.resize(1400, 900)
    win.show()
    qapp.processEvents()
    d = win.qty_dock
    assert not d.features() & QDockWidget.DockWidgetFloatable
    d.show()
    d.raise_()
    for _ in range(5):
        qapp.processEvents()
        QTest.qWait(20)
    dockfit.fit(win, d)
    qapp.processEvents()
    assert d.height() >= 0.8 * dockfit.want_height(win) or \
        win.height() < 600


# ---- 18: a clean copy of the same drawings ---------------------------------------

def test_clean_copy_is_asked_differently(tmp_path, monkeypatch):
    from app import jobdata, jobsafe, settings, annotate
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))

    def sheet(path):
        d = fitz.open()
        d.new_page(width=1224, height=792).insert_text(
            (72, 72), "Example Clinic - FLOOR PLAN A-101", fontsize=18)
        d.save(path)
        d.close()
        return path
    a = sheet(str(tmp_path / "A-101.pdf"))
    d = fitz.open(a)
    jobdata.restore(d, {"quantisheet_scale.json": b'{"0": {"ppu": 1}}'},
                    overwrite=True)
    annotate.apply_op(d, annotate.new_op("add_rect", 0,
                                         rect=[100, 100, 200, 160]))
    d.saveIncr()
    assert jobsafe.keep_copy(d, a)
    d.close()
    clean = sheet(str(tmp_path / "A-101 new estimate.pdf"))
    dc = fitz.open(clean)
    rec = jobsafe.lost_data(dc, clean)
    assert rec["clean_copy"] is True
    text = jobsafe.offer_text(rec)
    assert "clean copy" in text and "No keeps this copy clean" in text
    dc.close()
    # the same job's file with its markups but the data stripped: asked
    # as before
    da = fitz.open(a)
    jobdata.strip(da)
    moved = str(tmp_path / "A-101 from email.pdf")
    da.save(moved)
    da.close()
    dm = fitz.open(moved)
    rec = jobsafe.lost_data(dm, moved)
    assert rec["clean_copy"] is False
    assert "Put the data back" in jobsafe.offer_text(rec)
    dm.close()


# ---- 9: a double-click that comes as two presses ---------------------------------

def test_two_quick_presses_finish_an_area(qapp, win):
    win.show()
    v = win._view
    v.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    win.set_tool("measure_area", ask=False)
    n0 = sum(len(list(p.annots())) for p in v.doc)
    for x, y in ((100, 100), (300, 100), (300, 300)):
        QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        QTest.qWait(450)
    # the double-click arrives as two plain presses (no double-click event)
    QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(100, 300))
    QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(101, 300))
    qapp.processEvents()
    assert not v._pts
    assert sum(len(list(p.annots())) for p in v.doc) > n0


def test_slow_clicks_keep_adding_corners(qapp, win):
    win.show()
    v = win._view
    v.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    win.set_tool("measure_area", ask=False)
    for x, y in ((100, 100), (300, 100), (300, 300), (100, 300)):
        QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        QTest.qWait(450)
    assert len(v._pts) == 4


# ---- 14: one Esc leaves Length or Count ------------------------------------------

def test_one_esc_leaves_count_with_the_highlight_on(qapp, win):
    v = win._view
    win.set_tool("count", ask=False)
    v.uncounted = {"page": v.page, "group": "Doors", "hits": []}
    v.setFocus()
    QTest.keyClick(v, Qt.Key_Escape)
    assert v.tool is None and v.uncounted is None


def test_one_esc_after_typing_a_length(qapp, win):
    win.show()
    v = win._view
    v.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    win.set_tool("measure_length", ask=False)
    v.measure_bar = win.measure_bar
    QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(100, 100))
    v._mouse = v._sp(QPoint(200, 100).toPointF()) if hasattr(
        QPoint(200, 100), "toPointF") else v._mouse
    win.measure_bar.entry.setFocus()
    win.measure_bar.entry.setText("12")
    QTest.keyClick(win.measure_bar.entry, Qt.Key_Return)
    qapp.processEvents()
    # the keys are back on the drawing: one Esc leaves the tool
    QTest.keyClick(qapp.focusWidget() or v, Qt.Key_Escape)
    assert v.tool is None


def test_esc_in_the_empty_bar_leaves_the_tool(qapp, win):
    v = win._view
    win.set_tool("measure_length", ask=False)
    win.measure_bar.entry.setFocus()
    QTest.keyClick(win.measure_bar.entry, Qt.Key_Escape)
    assert v.tool is None
