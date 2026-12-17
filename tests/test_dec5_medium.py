"""Dec 5 stress test, medium (and two low) findings: a truncated set
stopping the panels, a long count name widening the window past the
screen, landscape sheets printed on portrait paper, Go / No-Go
recommending "Go" on 1 of 7 answers and taking "-5" plan holders, "<b>"
in a bid name shown bold, a blank Export progress box, and Review
Takeoff's low-confidence guesses on a sheet that isn't a floor plan."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, settings                            # noqa: E402
from app import bidboard as B                                 # noqa: E402
from test_gui import win, qapp, ANSWERS                       # noqa: E402,F401


# ---- 4: a truncated set ----------------------------------------------------------

class _Truncated(fitz.Document):
    """A set whose second page MuPDF can't find (a download cut short)."""

    def load_page(self, n=0):
        if n == 1:
            raise RuntimeError("format error: cannot find page 1")
        return super().load_page(n)


def test_unreadable_page_is_left_out_not_fatal(tmp_path):
    p = str(tmp_path / "cut.pdf")
    d = fitz.open()
    for _ in range(3):
        d.new_page()
    d.save(p)
    d.close()
    d = _Truncated(p)
    assert [n for n, _pg in annotate.pages_of(d)] == [0, 2]
    assert annotate._takeoff_items(d) == []              # never raises


# ---- 5: a very long count name ---------------------------------------------------

def test_long_count_name_does_not_widen_the_window(qapp, win):
    win.show()
    qapp.processEvents()
    v = win._view
    v.count_group = "Doors"
    win.set_tool("count", ask=False)
    win.layouts.fill_strip("count", v)
    qapp.processEvents()
    normal = win.minimumSizeHint().width()
    v.count_group = "Door hardware " + "x" * 210
    win.layouts.fill_strip("count", v)
    qapp.processEvents()
    # cut short: the 224-character name would add well over 1,500 px.
    # Fonts differ (Windows measured +312, Linux less), so only a
    # window that really grows with the name fails (chief, Dec 15)
    assert win.minimumSizeHint().width() < normal + 500
    from PySide6.QtWidgets import QLabel
    hints = [w for w in win.findChildren(QLabel)
             if w.objectName() == "StripHint" and "Counting" in w.text()]
    assert hints and "…" in hints[-1].text()
    assert hints[-1].toolTip() == v.count_group          # the whole name


def test_count_name_is_text_not_markup(qapp, win):
    v = win._view
    v.count_group = "<i>Doors</i>"
    win.layouts.fill_strip("count", v)
    from PySide6.QtWidgets import QLabel
    hint = [w for w in win.findChildren(QLabel)
            if w.objectName() == "StripHint" and "Counting" in w.text()][-1]
    assert "&lt;i&gt;" in hint.text()


# ---- 6: landscape sheets on landscape paper --------------------------------------

def test_paper_turns_with_the_sheet(qapp):
    from PySide6.QtGui import QPageLayout
    from PySide6.QtPrintSupport import QPrinter
    from app.mw_exchange import _turn_paper
    d = fitz.open()
    d.new_page(width=1224, height=792)                   # 17 x 11
    d.new_page(width=612, height=792)
    d.new_page(width=792, height=1224).set_rotation(270)  # seen wide
    wide, tall, turned = d[0], d[1], d[2]
    pr = QPrinter(QPrinter.HighResolution)
    pr.setOutputFormat(QPrinter.PdfFormat)
    _turn_paper(pr, wide)
    assert pr.pageLayout().orientation() == QPageLayout.Landscape
    _turn_paper(pr, tall)
    assert pr.pageLayout().orientation() == QPageLayout.Portrait
    _turn_paper(pr, turned)
    assert pr.pageLayout().orientation() == QPageLayout.Landscape


def test_print_fills_landscape_paper(qapp, win, tmp_path):
    """Prints a wide sheet through the painting path (Qt's PDF output
    standing in for a printer) and checks the page came out landscape."""
    from PySide6.QtPrintSupport import QPrinter
    d = fitz.open()
    d.new_page(width=1224, height=792)
    d.new_page(width=612, height=792)
    win._view.doc = d
    out = str(tmp_path / "printed.pdf")
    pr = QPrinter(QPrinter.HighResolution)
    pr.setOutputFormat(QPrinter.PdfFormat)
    pr.setResolution(72)
    # print_to sends a PDF printer with a file name to a vector copy; this
    # one hides its file name so the pages go through the painter
    pr.setOutputFileName(out)
    orig = pr.outputFileName
    pr.outputFileName = lambda: ""                       # not "to file"
    try:
        assert win.print_to(pr, [0, 1])
    finally:
        pr.outputFileName = orig
    got = fitz.open(out)
    assert got.page_count == 2
    assert got[0].rect.width > got[0].rect.height       # landscape
    assert got[1].rect.width < got[1].rect.height       # portrait


# ---- 7 / 20: Go / No-Go ----------------------------------------------------------

@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def test_one_answer_of_seven_gives_no_recommendation(cfg):
    sc = B.go_score({"scope": "Yes"})
    assert sc["score"] == 100.0 and sc["recommendation"] == ""
    assert B.go_score({"scope": "Yes", "relationship": "Yes",
                       "location": "Yes"})["recommendation"] == "Go"


def test_negative_plan_holders_are_not_a_count(cfg):
    assert B._count("-5") == "" and B._count("- 5") == ""
    assert B._count("12 bidders") == "12"
    o = B.clean({"project": "x", "plan_holders": "-5"})
    assert o["plan_holders"] == ""
    assert B.competition_answer(o) == ""


def test_go_window_says_answer_more_and_shows_names_as_text(cfg, qapp, win):
    from PySide6.QtWidgets import QLabel
    from app.bidboard_ui import GoDialog
    o = B.save(B.clean({"project": "<b>Lift</b> Station", "gc": "A&B"}))
    dlg = GoDialog(o, win, items=[o])
    dlg.box["scope"].setCurrentText("Yes")
    assert "too few for a recommendation" in dlg.score.text()
    assert "Recommendation" not in dlg.score.text()
    head = dlg.findChildren(QLabel)[0].text()
    assert "&lt;b&gt;Lift&lt;/b&gt;" in head and "A&amp;B" in head


# ---- 8: the Export box is painted before the work --------------------------------

def test_background_box_shows_before_the_work(qapp, win, monkeypatch):
    from app import bg
    seen = {}
    monkeypatch.setattr(bg, "run", lambda job, ok, failed, parent: seen.update(
        job=job))
    dlg = win._in_background("Export", "Exporting.", lambda d: 1,
                             lambda r: None)
    assert dlg.isVisible() and "job" in seen
    dlg.close()


# ---- 10: Review Takeoff on a sheet that isn't a floor plan -----------------------

def test_low_confidence_note():
    from app.autotakeoff_review import low_confidence_note
    guesses = [{"conf": 0.45} for _ in range(26)]
    note = low_confidence_note(guesses)
    assert "26 of 26" in note and "may not be a floor plan" in note
    good = [{"conf": 0.9} for _ in range(10)] + [{"conf": 0.4}]
    assert low_confidence_note(good) == ""
    assert low_confidence_note([{"conf": 0.1}]) == ""     # too few to say


# ---- low findings -----------------------------------------------------------------

def test_count_bar_shows_what_this_count_has(qapp, win):
    """13: "Count: 0 ea" right after placing 3."""
    v = win._view
    win.set_tool("count", ask=False)
    v.count_group = "Doors"
    v.measure_bar = win.measure_bar
    v.apply_marks([(0, "add_count", {"pt": [100 + 30 * i, 100], "n": i + 1,
                                     "measure": {"type": "count",
                                                 "value": 1, "unit": "ea",
                                                 "group": "Doors"}})
                   for i in range(3)])
    v._render()
    v.update_measure_bar()
    assert win.measure_bar.readout.text().startswith("Count: 3 ea")


def test_empty_file_is_not_offered_a_repair(tmp_path):
    """19: a 0-byte PDF said "damaged - repair?"."""
    from app import openerrors as oe
    p = tmp_path / "empty.pdf"
    p.write_bytes(b"")
    try:
        fitz.open(str(p))
    except Exception as ex:                               # noqa: BLE001
        assert oe.classify(ex, str(p)) == "empty"
    head, step = oe.message("empty", str(p))
    assert "empty" in head and "nothing in this one to repair" in step


def test_windows_11_is_named(qapp):
    """21: crash reports said Windows 10 on Windows 11."""
    from app.diagnostics import windows_11_name
    assert windows_11_name("Windows 10 Pro", "22631") == "Windows 11 Pro"
    assert windows_11_name("Windows 10 Pro", "19045") == "Windows 10 Pro"
    assert windows_11_name("Windows Server 2022", "20348") == \
        "Windows Server 2022"
    assert windows_11_name("Windows 10 Pro", "") == "Windows 10 Pro"


def test_export_starts_in_the_last_export_folder(qapp, win, tmp_path,
                                                 monkeypatch):
    """22: the export dialog started somewhere else every time."""
    from PySide6.QtWidgets import QFileDialog
    seen = []
    out = tmp_path / "exports"
    out.mkdir()

    def save(parent, title, start, filt):
        seen.append(start)
        return str(out / "q.csv"), ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    win.quantities.set_doc(win._view.doc)
    win.quantities._export_dialog()
    assert os.path.dirname(seen[0]) == os.path.dirname(win._view.doc.name)
    win.quantities._export_dialog()
    assert os.path.dirname(seen[1]) == str(out)


def test_labor_rate_label_says_parts_without_a_crew(qapp, win):
    """17: "Labor rate $55/hr" when crews price at their own rate."""
    from PySide6.QtWidgets import QLabel
    texts = [w.text() for w in win.assemblies.findChildren(QLabel)]
    assert any("parts without a crew" in t for t in texts)
