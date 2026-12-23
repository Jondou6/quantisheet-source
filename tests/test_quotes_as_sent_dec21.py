"""Sub quotes as subs really send them (Dec 21).

Chief ran 1.1.65's bid leveling on a real package of 62 sub quotes in 10
trades: none gave a priced line, so no trade leveled. These are made-up
quotes with the same patterns (tests/quote_samples.py), one test per
problem Chief listed, plus Whole Bid Folder.
"""
import os

import pytest

from app import leveling, level_folder as LF, proposal_level as pl
from tests import quote_samples as qs


def _p(tmp_path, kind):
    return pl.parse(qs.ALL[kind](str(tmp_path / f"{kind}.pdf")))


# 1. table rows split into pieces; a lump-sum letter -----------------------

def test_table_rows_stored_cell_by_cell_are_read(tmp_path):
    p = _p(tmp_path, "split_table")
    assert [(r["desc"], r["qty"], r["unit"], r["price"], r["amount"])
            for r in p["lines"]] == [
        ("Spread footings", 120, "CY", 310.0, 37200.0),
        ('Slab on grade, 5"', 8000, "SF", 6.5, 52000.0),
        ("Foundation walls and pilasters, formed both sides", 85, "CY",
         520.0, 44200.0),
        ("Pump truck", 1, "LS", 4800.0, 4800.0)]
    assert p["total"] == pytest.approx(138200)
    assert p["check"] == ""                         # lines add up
    # each value still points at its words on the page
    assert all(r["src"] and r["src_amount"] for r in p["lines"])


def test_lump_sum_letter_reads_the_written_out_total(tmp_path):
    p = _p(tmp_path, "lump_letter")
    assert p["total"] == pytest.approx(212000)
    assert p["lines"] == [] and p["lump_sum"]
    assert not p["unread"]


# 2. a total and no line items levels as one lump sum ---------------------

def test_lump_sum_quote_levels_as_one_line(tmp_path):
    a, b = _p(tmp_path, "lump_letter"), _p(tmp_path, "bid_total")
    assert pl.readable(a) == (True, "") and pl.readable(b) == (True, "")
    bids = pl.to_bids([a, b])
    assert [r["price"] for r in bids[a["bidder"]]] == [212000.0]
    assert bids[a["bidder"]][0]["desc"] == pl.LUMP_DESC
    res = leveling.run(bids)
    assert res["results"][0]["bidder"] == b["bidder"]
    assert res["results"][0]["leveled"] == pytest.approx(96450)


def test_itemized_against_lump_sum_levels_on_totals(tmp_path):
    """An itemized quote set against a lump sum would show its items as
    left out of the lump sum, and the medians would count them twice."""
    a, b = _p(tmp_path, "split_table"), _p(tmp_path, "lump_letter")
    notes = []
    bids = pl.to_bids([a, b], notes)
    assert [r["price"] for r in bids[a["bidder"]]] == [138200.0]
    assert "Leveled on totals" in notes[0]
    res = leveling.run(bids)
    assert all(r["omissions"] == 0 for r in res["results"])
    # two itemized quotes still level line by line
    assert len(pl.to_bids([a, a | {"bidder": "Other"}])["Other"]) == 4


# 3. the total wordings ---------------------------------------------------

@pytest.mark.parametrize("kind,total", [
    ("split_table", 138200),          # Total base bid amount: $X
    ("bid_total", 96450),             # BID TOTAL: $X
    ("lump_letter", 212000),          # TOTAL SUM OF ... ($X)
    ("base_bid_paren", 184700),       # base bid of $ (X)
    ("price_dots", 143980),           # PRICE.......$X
    ("no_dollar", 77315),             # TOTAL BID PRICE X (no $)
    ("project_total", 166500),        # Project Total
    ("split_label", 58240),           # label / "$" / amount on 3 lines
])
def test_total_wordings(tmp_path, kind, total):
    p = _p(tmp_path, kind)
    assert p["total"] == pytest.approx(total)
    assert p["total_doubt"] == ""
    assert pl.readable(p)[0]


def test_two_different_totals_are_flagged_not_guessed(tmp_path):
    p = _p(tmp_path, "two_totals")
    assert p["total"] is None and p["lines"] == []
    assert "41,200.00" in p["total_doubt"] and "18,900.00" in \
        p["total_doubt"] and "check" in p["total_doubt"]
    assert p["total_doubt"] in p["check"]
    ok, why = pl.readable(p)
    assert not ok and "check" in why


def test_section_totals_and_their_grand_total(tmp_path):
    p = pl.parse(qs.cells(str(tmp_path / "s.pdf"), [
        "Oakridge Painting Co.", "Interior  Total: $41,200.00",
        "Exterior  Total: $18,900.00", "Grand Total: $60,100.00"]))
    assert p["total"] == pytest.approx(60100) and p["total_doubt"] == ""


def test_breakdown_lines_kept_only_when_they_add_up(tmp_path):
    p = _p(tmp_path, "project_total")
    assert [r["amount"] for r in p["lines"]] == [61000, 83500, 22000]
    q = pl.parse(qs.cells(str(tmp_path / "q.pdf"), [
        "Brightline Electric, Inc.", "Service  $61,000.00",
        "Lighting  $80,000.00", "Project Total  $166,500.00"]))
    # they don't add up: the total levels, the lines are left to check
    assert q["lines"] == [] and q["lump_sum"] and len(q["unread"]) == 2


def test_rates_and_surcharges_are_not_totals(tmp_path):
    p = pl.parse(qs.cells(str(tmp_path / "r.pdf"), [
        "Delta Hauling LLC", "Price per load $350.00",
        "Unit price $12.00 per CY", "Sales tax total $1,200.00"]))
    assert p["total"] is None


# 4. the bidder's name ----------------------------------------------------

@pytest.mark.parametrize("kind,name", [
    ("split_table", "NORTHFIELD CONCRETE WORKS, INC."),   # under labels
    ("lump_letter", "Ridgeline Mechanical Contractors"),  # trade name
    ("bid_total", "Bluewater Plumbing Co."),              # after Customer
    ("base_bid_paren", "Summit Steel Erectors Ltd."),     # after Contact:
    ("price_dots", "Keystone Drywall Corp"),              # after Client:
    ("no_dollar", "Granite State Roofing LLC"),           # after Sub Total
    ("split_label", "Cardinal Glass & Glazing Company"),  # after Valid until
])
def test_bidder_is_the_letterhead(tmp_path, kind, name):
    p = _p(tmp_path, kind)
    assert p["bidder"] == name and p["bidder_from"] == "letterhead"


def test_bidder_falls_back_to_the_file_name(tmp_path):
    f = qs.cells(str(tmp_path / "Clearview_Quote_2026-12-10 rev2.pdf"),
                 ["Phone: 555-010-1111", "Proposal", "BID TOTAL: $61,900.00"])
    p = pl.parse(f)
    assert p["bidder"] == "Clearview" and p["bidder_from"] == "file name"


def test_same_name_twice_takes_the_file_names(tmp_path):
    a = qs.cells(str(tmp_path / "Alpha bid.pdf"),
                 ["Valid until: 01/02/2027", "Harbor Point Builders LLC",
                  "Total: $10,000.00"])
    b = qs.cells(str(tmp_path / "Beta bid.pdf"),
                 ["Harbor Point Builders LLC", "Total: $12,000.00"])
    ps = [pl.parse(a), pl.parse(b)]
    notes = pl.distinct_bidders(ps)
    assert [p["bidder"] for p in ps] == ["Alpha", "Beta"]
    assert len(notes) == 2 and "check the bidder" in notes[0]


# 5. alternates -----------------------------------------------------------

@pytest.mark.parametrize("kind,alt", [
    ("lump_letter", {"no": "", "desc": "a second ERV in the apparatus bay",
                     "amount": 6400.0}),                    # *Add $X for
    ("bid_total", {"no": "1", "desc": "Tankless water heaters",
                   "amount": 3900.0}),                      # ADD ALTERNATE
    ("base_bid_paren", {"no": "2", "desc": "Galvanized lintels",
                        "amount": 2250.0}),                 # ALTERNATE ADD
    ("price_dots", {"no": "A1", "desc": "Level 5 finish at lobby",
                    "amount": 4100.0}),                     # Item A1
    ("no_dollar", {"no": "1", "desc": "omit walkway pads",
                   "amount": -1200.0}),                     # Deduct Alt
])
def test_alternates(tmp_path, kind, alt):
    p = _p(tmp_path, kind)
    assert p["alternates"] == [alt]
    # an alternate is never taken for the total
    assert p["total"] != abs(alt["amount"])


# 6. exclusions without catalog lines and page footers --------------------

def test_exclusions_leave_out_footers_and_catalog_lines(tmp_path):
    assert _p(tmp_path, "split_table")["exclusions"] == [
        "Winter protection", "Testing and inspections"]
    assert _p(tmp_path, "bid_total")["exclusions"] == ["Fixtures by owner"]


# 7. drawings, spec sheets, surcharge letters -----------------------------

@pytest.mark.parametrize("kind,what", [
    ("drawing", "drawing"), ("spec_sheet", "spec sheet"),
    ("surcharge", "surcharge letter")])
def test_supporting_documents_are_left_out(tmp_path, kind, what):
    p = _p(tmp_path, kind)
    assert p["kind"] == what
    ok, why = pl.readable(p)
    assert not ok and what in why
    assert pl.priced_lines(p) == []


def test_a_quote_is_never_called_a_spec_sheet(tmp_path):
    p = pl.parse(qs.cells(str(tmp_path / "q.pdf"), [
        "Cardinal Glass & Glazing Company", "Product data per submittal",
        "Meets ASTM E283 and ASTM E331", "BID TOTAL: $58,240.00"]))
    assert p["kind"] == "quote" and p["total"] == pytest.approx(58240)


# 8. Whole Bid Folder -----------------------------------------------------

def _package(root):
    os.makedirs(root / "03 Concrete")
    os.makedirs(root / "08 Glazing")
    os.makedirs(root / "09 Finishes")
    qs.split_table(str(root / "03 Concrete" / "northfield.pdf"))
    qs.surcharge(str(root / "03 Concrete" / "northfield fuel.pdf"))
    qs.cells(str(root / "03 Concrete" / "millstone.pdf"), [
        "Millstone Concrete LLC",
        "Spread footings  120 CY  $295.00  $35,400.00",
        "Total: $35,400.00"])
    qs.split_label(str(root / "08 Glazing" / "cardinal.pdf"))
    qs.bid_total(str(root / "08 Glazing" / "bluewater.pdf"))
    qs.drawing(str(root / "08 Glazing" / "SF-3.pdf"))
    qs.two_totals(str(root / "09 Finishes" / "pinecrest.pdf"))
    (root / "09 Finishes" / "bond.xlsx").write_bytes(b"x")


def test_whole_bid_folder_one_excel_per_trade(tmp_path):
    root = tmp_path / "Job"
    _package(root)
    rep = LF.level(str(root))
    assert rep["out"] == str(root / "Bid Leveling")
    names = sorted(os.listdir(rep["out"]))
    assert names == ["03 Concrete - Bid Leveling.xlsx",
                     "08 Glazing - Bid Leveling.xlsx",
                     "09 Finishes - Bid Leveling.xlsx"]
    by = {t["trade"]: t for t in rep["trades"]}
    assert by["03 Concrete"]["leveled"] and by["08 Glazing"]["leveled"]
    assert not by["09 Finishes"]["leveled"]           # nothing guessed
    left = {f["file"]: f["why"] for t in rep["trades"] for f in t["files"]
            if not f["used"]}
    assert "surcharge letter" in left["northfield fuel.pdf"]
    assert "drawing" in left["SF-3.pdf"]
    assert "check" in left["pinecrest.pdf"]
    assert "not a PDF" in left["bond.xlsx"]
    import openpyxl
    wb = openpyxl.load_workbook(by["08 Glazing"]["xlsx"])
    assert wb.sheetnames == ["Leveling", "Matrix", "Scope Gaps",
                             "Exclusions", "Alternates", "Files"]
    lev = [r for r in wb["Leveling"].iter_rows(values_only=True)][1:]
    assert {r[0]: r[5] for r in lev} == {
        "Cardinal Glass & Glazing Company": 58240,
        "Bluewater Plumbing Co.": 96450}
    wb = openpyxl.load_workbook(by["09 Finishes"]["xlsx"])
    assert wb.sheetnames[0] == "Files"
    # running again doesn't read its own output folder as a trade
    assert len(LF.level(str(root))["trades"]) == 3


def test_command_line(tmp_path, capsys):
    from app import cli
    root = tmp_path / "Job"
    _package(root)
    out = tmp_path / "out"
    assert cli.main(["level-folder", str(root), "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "03 Concrete: 2 quote(s) leveled" in text
    assert "09 Finishes: NOT leveled" in text
    assert len(os.listdir(out)) == 3
    assert cli.main(["level-folder", str(tmp_path / "nowhere")]) == 1


def test_web_build_ships_it():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt"),
                encoding="utf-8").read().split()
    for m in ("app.level_folder", "app.leveling", "app.level_core",
              "app.exclusions", "app.proposal_level"):
        assert m in mods, m
    from app import webapi
    assert "level_folder" in webapi.CALLS
    js = open(os.path.join(root, "web_app", "web-bid.js"),
              encoding="utf-8").read()
    assert "Whole Bid Folder" in js and "webkitdirectory" in js


def test_window_button(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import leveling_ui
    said = []
    monkeypatch.setattr(leveling_ui.QMessageBox, "information",
                        lambda *a, **k: said.append(a[2]))
    w = leveling_ui.LevelingDialog()
    root = tmp_path / "Job"
    _package(root)
    rep = w.level_folder(str(root), show=False)
    assert len(rep["trades"]) == 3
    # Sub Proposals (PDF) takes a lump sum quote and a drawing is named
    w.use_proposals([qs.lump_letter(str(tmp_path / "a.pdf")),
                     qs.bid_total(str(tmp_path / "b.pdf"))])
    assert w.res is not None and len(w.proposals) == 2
    assert "leveled as one lump sum at $212,000.00" in said[-1]
