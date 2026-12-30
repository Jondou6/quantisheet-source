"""Pipe crossings on plan-and-profile sheets (Dec 29, gap 16): the level of
each crossing read off the profile, the clearance to the main pipe, and a
blurred digit (from a scan's OCR text) given both ways or settled by the
drawing."""
import os
import sys

import pytest

fitz = pytest.importorskip("fitz")
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

sys.path.insert(0, os.path.dirname(__file__))
from app import crossings  # noqa: E402

try:
    from test_gui import ANSWERS, qapp, win  # noqa: E402,F401
except Exception:                                         # noqa: BLE001
    pass

sys.path.insert(0, os.path.join(ROOT, "tools", "web_test"))
from xings_made_up import profile  # noqa: E402


def test_levels_and_clearances(tmp_path):
    doc = fitz.open(profile(str(tmp_path / "p.pdf")))
    got = crossings.check(doc)
    cs = {r["utility"]: r for r in got if r["status"] != "note"}
    assert set(cs) == {'12" WM', '4" GAS', '8" STM'} or len(cs) == 3, cs
    wm = next(r for r in cs.values() if "12" in r["utility"])
    gas = next(r for r in cs.values() if "GAS" in r["utility"].upper())
    stm = next(r for r in cs.values() if "8" in r["utility"] and r is not wm)
    # 0.40% from 98.50 at 0+50: 97.90 at 2+00, 97.50 at 3+00, 97.18 at 3+80
    assert wm["station"] == pytest.approx(200, abs=3)
    assert wm["main_invert"] == pytest.approx(97.90, abs=0.02)
    # water main bottom 98.10, sewer crown 97.90 + 0.67 = 98.57: a clash
    assert wm["status"] == "clash" and wm["clearance"] == pytest.approx(
        -0.47, abs=0.03)
    assert gas["status"] == "ok" and gas["above"]
    assert gas["clearance"] == pytest.approx(101.20 - 98.17, abs=0.03)
    # storm below: top 96.07, sewer invert 97.18 -> 1.11 ft, under 1.5
    assert stm["status"] == "too close" and not stm["above"]
    assert stm["clearance"] == pytest.approx(1.11, abs=0.03)
    assert "clash" in crossings.summary(got)
    m = crossings.marks(got)
    assert len(m) == 2 and {x[2]["color"][1] for x in m} == {0.1, 0.5}
    rows = crossings.rows(got)
    assert rows[0][0] == "Sheet" and len(rows) == len(got) + 1


def test_separation_asked_for(tmp_path):
    doc = fitz.open(profile(str(tmp_path / "p.pdf")))
    got = crossings.check(doc, min_clear_ft=1.0)
    stm = [r for r in got if r["status"] != "note" and
           "8" in (r["utility"] or "") and "12" not in r["utility"]]
    assert stm and stm[0]["status"] == "ok"


def test_readings():
    r = crossings.readings("17.06")
    assert r[0] == "17.06" and "17.08" in r and "17.05" in r and \
        "71.06" not in r


def test_blurred_digit_the_drawing_settles(tmp_path):
    """The OCR read 99.70 where the sheet says 99.10; the pipe is drawn at
    99.10 on the elevation scale, so that reading is taken."""
    doc = fitz.open(profile(str(tmp_path / "p.pdf"),
                            scan_numbers=("wm_blur",)))
    wm = next(r for r in crossings.check(doc)
              if r["status"] != "note" and "12" in r["utility"])
    assert wm["readings"] == ["99.10"], wm
    assert "taken as 99.10" in wm["note"]
    assert wm["status"] == "clash"


def test_blurred_digit_kept_both_ways(tmp_path):
    """No circle drawn: nothing settles it, so both readings are kept and
    the clearance is the worse of the two."""
    doc = fitz.open(profile(str(tmp_path / "p.pdf"), scan_numbers=("gas",),
                            circles=False))
    gas = next(r for r in crossings.check(doc)
               if r["status"] != "note" and "GAS" in r["utility"].upper())
    assert len(gas["readings"]) == 2 and gas["readings"][0] == "101.20"
    assert " or " in gas["note"] and "check the sheet" in gas["note"]
    assert any(x[2]["subject"] == "Pipe crossing"
               for x in crossings.marks([gas]))


def test_blurred_invert_fits_the_slope(tmp_path):
    """MH-2's invert read 96.98 from the scan; 0.40% over 400 ft says
    96.90, so that is taken, and the crossings use it."""
    doc = fitz.open(profile(str(tmp_path / "p.pdf"), scan_numbers=("mh2",)))
    got = crossings.check(doc)
    notes = [r["note"] for r in got if r["status"] == "note"]
    assert any("read as 96.98, taken as 96.90" in n for n in notes), notes
    stm = next(r for r in got if r["status"] != "note" and
               "8" in r["utility"] and "12" not in r["utility"])
    assert stm["main_invert"] == pytest.approx(97.18, abs=0.02)


def test_web_call(tmp_path):
    from app import webapi
    p = profile(str(tmp_path / "p.pdf"))
    got = webapi.CALLS["pipe_crossings"](p)
    assert got["summary"].startswith("3 crossing(s): 1 clash, 1 too close")
    assert len(got["rows"]) == 3
    out = str(tmp_path / "marked.pdf")
    got = webapi.CALLS["pipe_crossings_mark"](p, out)
    assert got["marked"] == 2
    assert len(list(fitz.open(out)[0].annots())) == 2



def test_the_desktop_window(win, tmp_path):
    """Civil > Check Pipe Crossings on a PC (Windows, Mac, Linux)."""
    from app import crossings_ui
    win.open_path(profile(str(tmp_path / "p.pdf")))
    assert win.command("Check Pipe Crossings") is not None
    dlg = crossings_ui.open_for_window(win, show=False)
    got = dlg.run()
    assert dlg.table.rowCount() == len(got) == 3
    assert "1 clash" in dlg.head.text()
    assert dlg.b_mark.isEnabled()
    assert dlg.mark() == 2
    assert len(list(win._view.doc[0].annots())) == 2
    assert dlg.go(0) == 0
    assert dlg.export(str(tmp_path / "x.xlsx"))
    win.undo()
