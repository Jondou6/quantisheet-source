"""Nov 3: Leveling Board (#5) and Trade Scope Sheet Builder (#7). Made-up
data only."""
import os
from decimal import Decimal

import fitz
import pytest

from app import estimate_lines as EL
from app.estimating import bidday, levelboard as LB

GROUPS = [{"name": "Gypsum board walls", "unit": "sf", "type": "area",
           "quantity": 1000, "code": "09 21 16", "unit_cost": 2.5},
          {"name": "Acoustic ceiling", "unit": "sf", "type": "area",
           "quantity": 400, "code": "09 51 13", "unit_cost": 4.0},
          {"name": "Concrete slab", "unit": "sf", "type": "area",
           "quantity": 900, "code": "03 30 00", "unit_cost": 6.0}]


@pytest.fixture
def doc(monkeypatch):
    from app import estimate
    monkeypatch.setattr(estimate, "lines", lambda d, page=None: GROUPS)
    d = fitz.open()
    d.new_page()
    return d


def _spec():
    d = fitz.open()
    pg = d.new_page()
    y = 60
    for t in ("SECTION 09 21 16 - GYPSUM BOARD ASSEMBLIES", "PART 1 GENERAL",
              "1.1 SECTION INCLUDES", "A. Gypsum board walls",
              "B. Fire-rated shaft walls", "C. Sound attenuation blankets",
              "1.2 SUBMITTALS", "A. Product data", "PART 2 PRODUCTS",
              "A. Corner beads and trim", "END OF SECTION"):
        pg.insert_text((50, y), t, fontsize=9)
        y += 14
    return d


def test_scope_sheet_from_takeoff_and_specs(doc, tmp_path):
    assert set(LB.trades(doc)) == {"09", "03"}
    sheet = LB.scope_sheet(doc, "09", _spec())
    descs = [r["desc"] for r in sheet["rows"]]
    assert descs[:2] == ["Gypsum board walls", "Acoustic ceiling"]
    assert "Fire-rated shaft walls" in descs
    assert "Corner beads and trim" in descs
    assert "Product data" not in descs           # submittals aren't scope
    assert descs.count("Gypsum board walls") == 1
    p = LB.scope_csv(sheet, str(tmp_path / "s.csv"))
    assert "Fire-rated shaft walls" in open(p, encoding="utf-8").read()


def test_board_colors_plugs_and_low(doc):
    sheet = LB.scope_sheet(doc, "09")
    pkg = LB.start_board(doc, sheet)
    parsed_a = {"bidder": "Acme Drywall", "lines": [
        {"desc": "Gypsum board walls", "amount": 2400.0},
        {"desc": "Acoustical ceilings and grid", "amount": 1500.0}],
        "exclusions": []}
    parsed_b = {"bidder": "Bravo Interiors", "lines": [
        {"desc": "Gypsum board walls", "amount": 2200.0}],
        "exclusions": ["Acoustic ceiling"]}
    a = LB.import_quote(doc, pkg, parsed=parsed_a)
    assert a["matched"] == ["1"] and a["unclear"] == ["2"]
    b = LB.import_quote(doc, pkg, parsed=parsed_b)
    assert b["excluded"] == ["2"]
    d = LB.board(doc, pkg)
    row2 = d["rows"][1]
    assert row2["plug"] == Decimal("1600.00")            # 400 sf x $4.00
    assert row2["cells"]["Acme Drywall"]["status"] == LB.YELLOW
    assert row2["cells"]["Bravo Interiors"]["status"] == LB.RED
    tot = {t["name"]: t["total"] for t in d["bidders"]}
    assert tot["Bravo Interiors"] == Decimal("3800.00")  # 2200 + our 1600
    assert tot["Acme Drywall"] == Decimal("3900.00")
    assert d["low"] == "Bravo Interiors"
    LB.set_status(doc, pkg, "Acme Drywall", "2", LB.GREEN)
    assert LB.board(doc, pkg)["rows"][1]["cells"]["Acme Drywall"][
        "status"] == LB.GREEN
    got = LB.use_low(doc, pkg)
    assert got["bidder"] == "Bravo Interiors"
    assert EL.priced(doc) and sum(p["total"] for p in EL.priced(doc)) == \
        Decimal("3800.00")


def test_board_window(doc, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.estimating import levelboard_ui
    w = levelboard_ui.LevelBoard(doc)
    assert w.data is None
    sheet = w.new_from_trade("09", ask=False)
    assert w.package() == sheet["trade"] and w.table.rowCount() == 2
    LB.import_quote(doc, w.package(), parsed={
        "bidder": "Acme Drywall", "lines": [
            {"desc": "Gypsum board walls", "amount": 2400.0}],
        "exclusions": []})
    w.refresh()
    assert w.table.columnCount() == len(levelboard_ui.FIXED) + 1
    assert "(plug)" in w.table.item(1, 4).text()
    assert w.export_scope(str(tmp_path / "x.csv"))
    assert w.use_low()["bidder"] == "Acme Drywall"


def test_board_window_gaps_vs_takeoff_and_dropped_quotes(doc, tmp_path,
                                                         monkeypatch):
    """Dec 1 (Jon): sub quotes dropped on the board are checked against
    the whole takeoff - here a drywall quote that excludes the slab."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDropEvent
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import proposal_level
    from app.estimating import levelboard_ui
    w = levelboard_ui.LevelBoard(doc)
    w.new_from_trade("09", ask=False)
    assert "Add or drop in sub quotes" in w.gap_head.text()
    quote = tmp_path / "Acme Drywall quote.pdf"
    quote.write_bytes(b"%PDF-1.4 made up")
    monkeypatch.setattr(proposal_level, "parse", lambda path: {
        "bidder": "Acme Drywall", "path": str(path),
        "lines": [{"desc": "Gypsum board walls", "amount": 2400.0}],
        "exclusions": ["Concrete slab and acoustic ceiling"]})
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(str(quote))])
    ev = QDropEvent(QPointF(10, 10), Qt.CopyAction, md, Qt.LeftButton,
                    Qt.NoModifier)
    assert w._dropped(ev) == [str(quote)]
    w.dropEvent(ev)
    texts = [w.gap_list.item(i).text() for i in range(w.gap_list.count())]
    assert any(t.startswith("Acme Drywall excludes concrete slab and "
                            "acoustic ceiling - your takeoff has") and
               "Concrete slab 900 SF" in t for t in texts), texts
    assert "1 exclusion" in w.gap_head.text()
    # a file that isn't a quote is not taken
    md2 = QMimeData()
    md2.setUrls([QUrl.fromLocalFile(str(tmp_path / "notes.docx"))])
    assert w._dropped(QDropEvent(QPointF(1, 1), Qt.CopyAction, md2,
                                 Qt.LeftButton, Qt.NoModifier)) == []


def _use(doc, pkg, bidder=None):
    """Use Low: (what it says went in, what the estimate then holds, the
    bidder's total on the board)."""
    got = LB.use_low(doc, pkg, bidder)
    tot = {b["name"]: b["total"] for b in LB.board(doc, pkg)["bidders"]}
    return got["total"], EL.total(EL.priced(doc)), tot[got["bidder"]]


@pytest.mark.parametrize("quote, want", [
    # a total and no lines; a total whose lines match no scope row
    ({"total": 3000.0, "lines": []}, "3000.00"),
    ({"total": 3000.0, "lines": [{"desc": "Phase one", "amount": 2900.0}]},
     "3000.00"),
    # an excluded row is still plugged on top of the lump sum: + $1,600
    ({"total": 3000.0, "lines": [], "exclusions": ["Acoustic ceiling"]},
     "4600.00"),
    # some rows priced, one line outside the scope: 2,200 + 300 + 1,600
    ({"lines": [{"desc": "Gypsum board walls", "amount": 2200.0},
                {"desc": "Mobilization", "amount": 300.0}]}, "4100.00"),
])
def test_use_low_carries_everything_the_board_counts(doc, quote, want):
    """Dec 23: a $9,000 lump sum went into the estimate as our $4,100 of
    plugs."""
    pkg = LB.start_board(doc, LB.scope_sheet(doc, "09"))
    LB.import_quote(doc, pkg, parsed=dict({"bidder": "Delta",
                                           "exclusions": []}, **quote))
    assert _use(doc, pkg) == (Decimal(want),) * 3
    assert _use(doc, pkg) == (Decimal(want),) * 3       # again: no doubles
    assert bidday.applied_problems(doc) == [] or \
        {p[2] for p in bidday.applied_problems(doc)} == {"plug"}
    assert bidday.remove_quote(doc, pkg) and EL.read(doc) == []


def _lump_package(doc):
    """Delta: $3,000 and no lines. Echo: every row priced, $3,500."""
    pkg = LB.start_board(doc, LB.scope_sheet(doc, "09"))
    LB.import_quote(doc, pkg, parsed={"bidder": "Delta", "total": 3000.0,
                                      "lines": [], "exclusions": []})
    LB.import_quote(doc, pkg, parsed={
        "bidder": "Echo", "exclusions": [], "lines": [
            {"desc": "Gypsum board walls", "amount": 2000.0},
            {"desc": "Acoustic ceiling", "amount": 1500.0}]})
    return pkg


def test_bid_day_compares_a_lump_sum_as_the_board_does(doc, tmp_path):
    pkg = _lump_package(doc)
    r = bidday.compare(bidday.load(doc, pkg))
    by = {b["name"]: b for b in r["bidders"]}
    assert by["Delta"]["total"] == Decimal("3000.00")
    assert by["Delta"]["missing"] == [] and by["Delta"]["plugs"] == 0
    # leveled low, but not "complete": nothing shows what it covers
    assert r["lowest_leveled"] == "Delta" and not by["Delta"]["complete"]
    assert r["lowest_complete"] == "Echo"
    assert bidday.apply_quote(doc, pkg)["bidder"] == "Echo"
    text = open(bidday.export(r, str(tmp_path / "b.csv")),
                encoding="utf-8-sig").read()
    assert "in lump sum" in text and "MISSING" not in text
    assert "Lump sum (the quote's total)" in text and "3000.00" in text


def test_bid_day_page_puts_the_lump_sum_in(doc, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from app import settings
    from app.estimating import ui
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "_cache", {})
    monkeypatch.setattr(ui, "_ask", lambda *a, **k: True)
    pkg = _lump_package(doc)
    page = ui.BidDayPage(SimpleNamespace(mw=None, doc=doc))
    page.refresh()
    t = page.table
    shown = [[t.item(r, c).text() for c in range(t.columnCount())]
             for r in range(t.rowCount())]
    col = [t.horizontalHeaderItem(c).text()
           for c in range(t.columnCount())].index("Delta")
    assert [r[col] for r in shown[:2]] == ["in lump sum"] * 2
    assert "3,000.00" in shown[2][col] and "3,000.00" in shown[-1][col]
    page.bidder.setCurrentText("Delta")
    page.use_quote()
    assert "3,000.00" in page.msg.text() and "PLUG" not in page.msg.text()
    assert EL.total(EL.priced(doc)) == Decimal("3000.00")


def test_error_check_flags_an_estimate_made_before_the_fix(doc):
    """The old button left the lump sum out and kept its own total."""
    pkg = _lump_package(doc)
    bidday.apply_quote(doc, pkg, "Delta")
    assert bidday.applied_problems(doc) == []
    sheet = bidday.load(doc, pkg)
    sheet["applied"]["total"] = "4100.00"
    bidday.save(doc, sheet)
    assert [p[2] for p in bidday.applied_problems(doc)] == ["stale"]
