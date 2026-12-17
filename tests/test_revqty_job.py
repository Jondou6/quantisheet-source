"""Revision Quantity Tracker on a made-up priced job: the slab is redrawn
smaller on the newer set, and the window says by how much and what it
does to the bid."""
import os
from decimal import Decimal

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, assemblies, revisions, revqty     # noqa: E402
from test_gui import win, qapp                              # noqa: E402,F401
from test_assembly_jobs import _job, SLAB, WALL                 # noqa: E402


@pytest.fixture(autouse=True)
def _own_settings(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _newer(old):
    """The same sheet re-issued: the slab drawn 600 sf instead of 1000 and
    re-measured, and a line of new linework so the sheet shows changed."""
    new = fitz.open("pdf", old.tobytes())
    revisions.copy_job_data(old, new)
    page = new[0]
    for a in list(page.annots()):
        if SLAB in (a.info or {}).get("subject", ""):
            page.delete_annot(a)
    side = 18 * 600 ** 0.5
    annotate.apply_op(new, annotate.new_op(
        "add_polygon", 0, pts=[[800, 200], [800 + side, 200],
                               [800 + side, 200 + side], [800, 200 + side]],
        measure={"type": "area", "value": 600, "unit": "sq ft",
                 "group": SLAB}))
    page.draw_rect(fitz.Rect(800, 200, 800 + side, 200 + side), width=4)
    return new


def test_the_slab_change_is_measured_and_priced():
    old = _job()
    new = _newer(old)
    rate = revqty.rates(old)
    assert rate.get(revqty.key(SLAB, "sq ft")), rate
    rep = revqty.track(old, new, rate=rate,
                       measure_ai=lambda d, p: (_ for _ in ()).throw(
                           AssertionError("re-measured: no AI needed")))
    s = rep["sheets"][0]
    assert s["status"] == "changed" and s["source"] == "measured"
    assert [(r["name"], r["unit"], r["change"]) for r in s["rows"]] == \
        [(SLAB, "SF", pytest.approx(-400))]
    assert s["dollars"] < 0 and rep["dollars"] == s["dollars"]
    assert revqty.line(s).startswith(f"page 1: -400 SF {SLAB}, -$")
    # the wall did not move, so it is not listed
    assert WALL not in revqty.line(s)


def test_a_sheet_still_flagged_for_re_measure_is_taken_off_both_ways():
    old = _job()
    new = _newer(old)
    page = new[0]
    for a in page.annots():
        if WALL in (a.info or {}).get("subject", ""):
            new.xref_set_key(a.xref, "PSStatus",
                             fitz.get_pdf_str(annotate.REVISED))
            break
    called = []

    def ai(d, p):
        called.append(p)
        return ({(SLAB, "SF"): 1000.0 if d is old else 600.0}, "")

    rep = revqty.track(old, new, rate={}, measure_ai=ai)
    assert called == [0, 0]
    assert rep["sheets"][0]["source"] == "AI Takeoff, both sets"


def test_the_window(qapp, win, tmp_path):
    old = _job()
    po, pn = tmp_path / "job.pdf", tmp_path / "addendum 1.pdf"
    old.save(str(po))
    _newer(old).save(str(pn))
    win.open_path(str(po))
    dlg = win.revision_qty_tracker(other=str(pn), show=False)
    rep = dlg.run()
    assert rep and rep["changed"] == 1
    assert dlg.table.rowCount() == 1
    assert dlg.table.item(0, 2).text() == "measured"
    assert "-400 SF" in dlg.table.item(0, 3).text()
    assert dlg.table.item(0, 4).text().startswith("-$")
    assert dlg.detail.rowCount() == 1
    assert "Bid price change: -$" in dlg.text()
    out = dlg.export(str(tmp_path / "rq.xlsx"))
    assert os.path.getsize(out) > 2000
    dlg.unchanged.setChecked(True)
    assert dlg.table.rowCount() == 1
    dlg.done(0)
    assert win.command("Revision Quantity Tracker") is not None


def test_money_never_floats_through_the_report():
    rep = revqty.track(_job(), _newer(_job()), rate={
        revqty.key(SLAB, "SF"): Decimal("3.333")},
        measure_ai=lambda d, p: ({}, ""))
    assert isinstance(rep["dollars"], Decimal)
    assert rep["dollars"] == Decimal("-1333.20")
