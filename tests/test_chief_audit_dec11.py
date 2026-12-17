"""chief's audit fixes (audit batches 2-7 against 1.1.64, Dec 11):
the annotation jump after the last tab closes, grey (existing) silt fence
priced as new, Reduced Size PDF with saving turned off, and the compare
temp folders left behind. Made-up drawings."""
import os
import sys
import tempfile

import fitz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from test_gui import win, qapp, ANSWERS  # noqa: F401,E402
except Exception:                                         # noqa: BLE001
    pass


# ---- silt fence: grey only = existing, not new ------------------------------
def _fence(monkeypatch, color):
    from app import aitakeoff as ait, sitelines
    monkeypatch.setattr(sitelines, "labelled", lambda page, pf, pat: {})
    monkeypatch.setattr(sitelines, "marker_chains", lambda page, pf: [
        {"drawn_ft": 400.0, "spacing_ft": 7.0, "markers": 60,
         "length_ft": 420.0, "chains": [1], "color": color}])
    doc = fitz.open()
    doc.new_page()
    rows = [{"kind": "plan", "title": "EROSION CONTROL PLAN", "page": 0,
             "scale": ("1\" = 20'", 3.6, "ft"), "number": "C-3"}]
    res = {"quantities": [], "review": []}
    return ait._silt_fence(doc, rows, res), res


def test_grey_only_silt_fence_is_existing_not_priced(monkeypatch):
    L, _res = _fence(monkeypatch, (0.5, 0.5, 0.5))
    assert L is None


def test_black_silt_fence_still_counted(monkeypatch):
    L, _res = _fence(monkeypatch, (0, 0, 0))
    assert L and abs(L - 420.0) < 0.01


# ---- the annotation jump with no tab open -----------------------------------
def test_go_annot_after_last_tab_closed(win, monkeypatch):
    # every tab closed; monkeypatch puts the class property back whatever
    # happens (Dec 12 audit)
    monkeypatch.setattr(type(win), "_view", property(lambda s: None))
    win._go_annot(0, "anything")                  # used to crash


def test_go_annot_page_past_the_end(win):
    page = win._view.page
    win._go_annot(win._view.doc.page_count + 5, "anything")
    assert win._view.page == page


# ---- Reduced Size PDF with an ended license ---------------------------------
def test_reduced_copy_refused_while_read_only(win, tmp_path, monkeypatch):
    from app import betalicense as B
    monkeypatch.setitem(B._READ_ONLY, "on", True)
    out = tmp_path / "small.pdf"
    assert win.save_as(str(out), kind="smallest", show=False) is False
    assert not out.exists()
    assert win._write_reduced(str(out), 96, show=False) is None
    assert not out.exists()


# ---- compare leaves no temp folder ------------------------------------------
def _ours():
    t = tempfile.gettempdir()
    return {n for n in os.listdir(t)
            if n.startswith(("quantisheet-compare-", "quantisheet-cmp-"))}


def test_text_compare_cleans_up(win, tmp_path):
    other = str(tmp_path / "other.pdf")
    d = fitz.open()
    d.new_page().insert_text((50, 50), "something else")
    d.save(other)
    before = _ours()
    n = win.tabs.count()
    win.compare_with(other)
    assert win.tabs.count() == n + 1
    assert "+ something else" in win._view.doc[0].get_text()
    assert _ours() == before


def test_visual_compare_cleans_up(win, tmp_path):
    other = str(tmp_path / "other.pdf")
    d = fitz.open()
    d.new_page().insert_text((50, 50), "something else")
    d.save(other)
    before = _ours()
    win.compare_visual(other)
    assert _ours() == before
