"""Dec 5 (Roger's timing on a 1,000-sheet set): Ctrl+wheel zooms
and never turns the sheet, the zoom box takes typing (600 no longer picks
the Count tool), thumbnails are drawn only when on screen, sheets drawn in
bands by several drawing processes, and Find spread over them with every
hit listed by sheet."""
import math
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz                                                    # noqa: E402
import pytest                                                  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt         # noqa: E402
from PySide6.QtGui import QKeyEvent, QWheelEvent               # noqa: E402
from PySide6.QtWidgets import QApplication                     # noqa: E402

from app import render_proc, render_worker                     # noqa: E402
from app.zoombox import parse_percent                          # noqa: E402

from test_gui import win, qapp                                 # noqa: E402,F401


def _wheel(dy, mods):
    return QWheelEvent(QPointF(100, 100), QPointF(100, 100), QPoint(0, 0),
                       QPoint(0, dy), Qt.NoButton, mods, Qt.NoScrollPhase,
                       False)


def _single(win):
    """One page at a time (View > Screen Space > Continuous Scrolling
    off): the wheel turns the sheet at its top and bottom, as before
    Dec 16."""
    win.screen_space.cont_action.setChecked(False)
    return win


def _wait(qapp, cond, secs=30):
    end = time.time() + secs
    while not cond() and time.time() < end:
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


# ---- Ctrl + wheel --------------------------------------------------------------

def test_ctrl_wheel_at_the_top_of_a_sheet_zooms(win):
    v = win._view
    win._go_page(1)
    win._tab.to_page_top()                             # top of the sheet
    before = v.zoom
    QApplication.sendEvent(win._scroll.viewport(), _wheel(120,
                                                          Qt.ControlModifier))
    assert v.page == 1
    assert v.zoom == pytest.approx(before * 1.15)


def test_wheel_right_after_a_zoom_never_turns_the_sheet(win):
    """The tail of a Ctrl+wheel burst that comes without Ctrl (free-spin
    mice, Ctrl let go a moment early) used to go to the previous sheet."""
    _single(win)
    v = win._view
    win._go_page(1)
    QApplication.sendEvent(v, _wheel(120, Qt.ControlModifier))
    win._scroll.verticalScrollBar().setValue(0)
    QApplication.sendEvent(win._scroll.viewport(), _wheel(120,
                                                          Qt.NoModifier))
    assert v.page == 1
    # later, a plain wheel at the top still turns back a sheet
    win._wheel_zoom_t = 0.0
    win._scroll.verticalScrollBar().setValue(0)
    QApplication.sendEvent(win._scroll.viewport(), _wheel(120,
                                                          Qt.NoModifier))
    assert v.page == 0


# ---- the zoom box ---------------------------------------------------------------

@pytest.mark.parametrize("text, pct", [
    ("600", 600), ("600%", 600), (" 75 % ", 75), ("6x", 600),
    ("1.5x", 150), ("5", 20), ("9000", 800), ("abc", None), ("", None),
    ("0", None),
])
def test_parse_percent(text, pct):
    assert parse_percent(text) == pct


def _type(widget, text):
    for ch in text:
        key = Qt.Key_0 + int(ch) if ch.isdigit() else 0
        for t in (QEvent.ShortcutOverride, QEvent.KeyPress,
                  QEvent.KeyRelease):
            ev = QKeyEvent(t, key, Qt.NoModifier, ch)
            QApplication.sendEvent(widget, ev)


@pytest.mark.parametrize("box", ["page_nav", "status"])
def test_typing_600_in_the_zoom_box_zooms(win, box, monkeypatch):
    v = win._view
    z = win.page_nav.zoom_lbl if box == "page_nav" else win.chip_zoom
    picked = []
    monkeypatch.setattr(win, "_number_key", lambda n: picked.append(n))
    tool = v.tool
    z.setFocus()
    z.selectAll()
    _type(z, "600")
    assert z.text() == "600"
    for t in (QEvent.KeyPress, QEvent.KeyRelease):
        QApplication.sendEvent(z, QKeyEvent(t, Qt.Key_Return,
                                            Qt.NoModifier, "\r"))
    assert v.zoom == pytest.approx(6.0)
    assert v.tool == tool and not picked        # no Count tool, no tool 6
    assert z.text() == "600%"


def test_the_box_takes_plain_keys_before_shortcuts(win):
    z = win.chip_zoom
    ev = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_C, Qt.NoModifier, "c")
    QApplication.sendEvent(z, ev)
    assert ev.isAccepted()                      # C is text here, not Count


def test_digit_keys_pick_no_tool_while_a_text_box_has_the_focus(win):
    win.chip_zoom.setFocus()
    QApplication.processEvents()
    if QApplication.focusWidget() is win.chip_zoom:
        assert win._number_key(6) is None


# ---- thumbnails ---------------------------------------------------------------

def test_thumbnails_only_for_sheets_on_screen(qapp):
    from app.panels import ThumbList
    d = fitz.open()
    for i in range(120):
        d.new_page().insert_text((72, 72), f"S-{i}")
    t = ThumbList()
    t.resize(200, 500)
    t.show()
    t.set_doc(d)
    qapp.processEvents()
    for _ in range(400):
        t._render_some()
    assert not t._timer.isActive()              # settled: nothing to do
    left = len(t._pending)
    assert 0 < left < 120 and left > 80         # the rest wait
    t.scrollToItem(t.item(100))
    qapp.processEvents()
    for _ in range(400):
        t._render_some()
    assert 100 not in t._pending


# ---- sheets drawn in bands ------------------------------------------------------

def _sheet(path, n=6):
    d = fitz.open()
    for i in range(n):
        pg = d.new_page(width=1800, height=1200)
        sh = pg.new_shape()
        for k in range(0, 1800, 9):
            sh.draw_line((k, 0), (1800 - k, 1200))
        sh.finish(color=(0, 0, 0), width=0.6)
        sh.commit()
        pg.insert_text((1500, 1150), f"A-{101 + i}", fontsize=28)
        pg.insert_text((1500, 1100), f"FLOOR PLAN LEVEL {i + 1}",
                       fontsize=11)
        if i in (1, 4):
            pg.insert_text((200, 300), "VERIFY INVERT AT MH-3", fontsize=11)
    d.save(path)
    d.close()


def test_bands_join_into_the_whole_sheet(tmp_path):
    p = str(tmp_path / "s.pdf")
    _sheet(p, 1)
    d = fitz.open(p)
    pg = d[0]
    z = 0.731
    dl = pg.get_displaylist(annots=False)
    whole = dl.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False)
    x0, y0, x1, y1 = tuple(pg.rect)
    top, bot = math.floor(y0 * z), math.ceil(y1 * z)
    cuts = [top + (bot - top) * k // 3 for k in range(3)] + [bot]
    parts = []
    for k in range(3):
        b = dl.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False,
                          clip=fitz.Rect(x0, cuts[k] / z, x1,
                                         cuts[k + 1] / z))
        parts.append(("img", k, (), b.x, b.y, b.width, b.height, b.stride,
                      bytes(b.samples)))
    j = render_worker._join(9, parts)
    assert j[3:7] == (whole.x, whole.y, whole.width, whole.height)
    a, b = whole.samples, j[8]
    off = sum(1 for i in range(0, len(a), 997) if abs(a[i] - b[i]) > 40)
    assert off == 0


@pytest.fixture
def pool(monkeypatch):
    monkeypatch.setattr(render_worker, "ENABLED", True)
    monkeypatch.setenv("QUANTISHEET_DRAW_POOL", "3")
    render_worker._worker = None
    render_worker._helpers.clear()
    yield render_worker.pool()
    render_worker.stop_pool()
    render_worker._helpers.clear()
    if render_worker._worker is not None:
        render_worker._worker.stop()
    render_worker._worker = None


def test_a_sheet_drawn_by_three_processes(qapp, pool, tmp_path):
    assert len(pool) == 3
    p = str(tmp_path / "s.pdf")
    _sheet(p, 2)
    d = fitz.open(p)
    sig = render_worker.page_sig(d, 1)
    got = []
    rid = render_worker.render_split(p, 1, 0.9, tuple(d[1].rect), True, sig,
                                     got.append)
    assert rid is not None
    assert _wait(qapp, lambda: got)
    m = got[0]
    assert m[0] == "img" and m[1] == rid and tuple(m[2]) == sig
    w, h = m[5], m[6]
    assert abs(w - 1800 * 0.9) <= 2 and abs(h - 1200 * 0.9) <= 2
    assert len(m[8]) == m[7] * h
    # forgetting a split request forgets every band (no reply comes)
    late = []
    rid = render_worker.render_split(p, 0, 0.5, tuple(d[0].rect), True,
                                     render_worker.page_sig(d, 0),
                                     late.append)
    render_worker._worker.forget_many([rid])
    _wait(qapp, lambda: late, 1.5)
    assert not late


def test_find_across_the_processes_lists_every_hit_by_sheet(qapp, pool,
                                                            tmp_path):
    from app.panels import SearchBar
    p = str(tmp_path / "s.pdf")
    _sheet(p, 40)
    d = fitz.open(p)
    bar = SearchBar()
    shown = []
    bar.show_hit.connect(lambda pg, r, hits: shown.append(pg))
    bar.open_bar(d, path=p)
    bar.edit.setText("MH-3")
    bar.step(1)
    assert bar._proc is not None                 # in the processes
    assert _wait(qapp, lambda: not bar.searching())
    assert [pg for pg, _ in bar.hits] == [1, 4]
    assert shown[0] == 1                         # the first in the set
    rows = [bar.results.item(i).text() for i in range(bar.results.count())]
    from app import sheets
    lab = sheets.label_for(d[1])
    assert lab.startswith("A-102")
    assert rows[0].startswith(f"{lab}  (p. 2)")
    assert "VERIFY INVERT AT MH-3" in rows[0]
    # clicking a row goes to that hit
    bar._picked(bar.results.item(1))
    assert shown[-1] == 4 and bar.count.text() == "2 of 2"
    # a word that's nowhere: answered from the sheets' kept text
    bar.edit.setText("NOT ANYWHERE")
    bar.step(1)
    assert _wait(qapp, lambda: not bar.searching())
    assert bar.count.text() == "No matches" and bar.results.count() == 0


def test_unsaved_sheet_changes_are_searched_in_the_window(qapp, pool,
                                                          tmp_path):
    from app.panels import SearchBar
    p = str(tmp_path / "s.pdf")
    _sheet(p, 40)
    d = fitz.open(p)
    d[30].insert_text((100, 100), "ADDED MH-3 NOT SAVED", fontsize=12)
    bar = SearchBar()
    bar.open_bar(d, path=p)
    bar.edit.setText("MH-3")
    bar.step(1)
    assert _wait(qapp, lambda: not bar.searching())
    assert sorted({pg for pg, _ in bar.hits}) == [1, 4, 30]


def test_search_pages_case_and_kept_text(tmp_path):
    p = str(tmp_path / "s.pdf")
    _sheet(p, 6)
    d = fitz.open(p)
    texts = {}
    hits, labels, stale = render_proc.search_pages(
        d, range(6), "mh-3", False, None, texts, (p, 1))
    assert [h[0] for h in hits] == [1, 4] and not stale
    from app import sheets
    assert labels[1] == sheets.label_for(d[1]) and labels[1]
    hits, _, _ = render_proc.search_pages(d, range(6), "mh-3", True, None,
                                          texts, (p, 1))
    assert hits == []
    hits, _, _ = render_proc.search_pages(d, range(6), "MH-3", True, None,
                                          texts, (p, 1))
    assert [h[0] for h in hits] == [1, 4]
    assert all(texts[(p, 1, i)]["text"] is not None for i in range(6))


# ---- plain wheel unchanged (Roger's re-check, Dec 5) ------------------------------

def test_plain_wheel_still_scrolls_and_turns_sheets_as_before(win):
    _single(win)
    v = win._view
    win._wheel_zoom_t = 0.0
    v.set_zoom(3.0)
    QApplication.processEvents()
    win._go_page(0)
    bar = win._scroll.verticalScrollBar()
    assert bar.maximum() > 0
    zoom = v.zoom
    # mid-sheet: the filter leaves it to the scroll area (no page turn)
    bar.setValue(bar.maximum() // 2)
    ev = _wheel(-120, Qt.NoModifier)
    assert win.eventFilter(win._scroll.viewport(), ev) is False
    assert v.page == 0 and v.zoom == zoom
    # at the bottom: the next sheet, at its top
    bar.setValue(bar.maximum())
    QApplication.sendEvent(win._scroll.viewport(), _wheel(-120,
                                                          Qt.NoModifier))
    assert v.page == 1 and v.zoom == zoom
    # the viewer passes a plain wheel on, as before
    ev = _wheel(-120, Qt.NoModifier)
    v.wheelEvent(ev)
    assert not ev.isAccepted()


# ---- the work after a jump (Roger's re-check, Dec 5) ------------------------------

def test_a_drawn_sheet_is_its_own_thumbnail(qapp):
    from PySide6.QtGui import QPixmap
    from app.panels import ThumbList, page_drawn
    d = fitz.open()
    for i in range(30):
        d.new_page()
    t = ThumbList()
    t.set_doc(d)
    assert 7 in t._pending
    big = QPixmap(1200, 900)
    big.fill(Qt.red)
    page_drawn(d, 7, big)
    assert 7 not in t._pending
    page_drawn(fitz.open(), 8, big)             # another document: no
    assert 8 in t._pending


def test_thumbnails_come_from_the_drawing_process(qapp, pool, tmp_path):
    from app.panels import ThumbList
    p = str(tmp_path / "s.pdf")
    _sheet(p, 12)
    d = fitz.open(p)
    t = ThumbList()
    t.resize(200, 500)
    t.show()
    t.set_doc(d)
    qapp.processEvents()
    import app.panels as panels
    drawn_here = []
    real = panels.page_pixmap
    panels.page_pixmap = lambda pg, w: drawn_here.append(pg.number) or \
        real(pg, w)
    try:
        assert _wait(qapp, lambda: 0 not in t._pending and not t._flying)
    finally:
        panels.page_pixmap = real
    assert drawn_here == []
    img = t.item(0).icon().pixmap(120, 168).toImage()
    assert not img.isNull()


def test_right_after_a_jump_only_the_next_sheet_is_drawn_ahead(win,
                                                             monkeypatch):
    v = win._view
    asked = []
    monkeypatch.setattr(v, "_drawer", lambda: None)
    real = v._pf_store
    monkeypatch.setattr(v, "_pf_store", lambda k, val: (asked.append(k[1]),
                                                         real(k, val)))
    v._prefetched.clear()
    v.go_to(1)
    v._prefetched.clear()
    asked.clear()
    v._prefetch()
    v._prefetch()
    assert asked == [2]                      # forward only, for now
    v._jump = (1, 0.0)                       # stopped a while ago
    v._prefetch()
    assert 0 in asked
