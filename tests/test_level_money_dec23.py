"""Dec 23: four money errors a real job's 74 sub quotes turned up on the
Leveling Board. Made-up companies and prices."""
from decimal import Decimal

import fitz
import pytest

from app import estimate_lines as EL
from app import proposal_level, proposal_rows as R
from app.estimating import bidday, levelboard as LB

SCOPE = [{"id": "1", "desc": "Mass excavation", "unit": "ls", "qty": "1"},
         {"id": "2", "desc": "Stone base", "unit": "ls", "qty": "1"},
         {"id": "3", "desc": "Sales tax", "unit": "ls", "qty": "1"}]


@pytest.fixture
def doc():
    d = fitz.open()
    d.new_page()
    return d


def _sheet(doc, bidders, scope=SCOPE):
    bidday.save(doc, bidday.new_sheet("Earthwork", scope, bidders))
    return "Earthwork"


def _estimate_total(doc):
    return sum((Decimal(str(p["total"])) for p in EL.priced(doc)),
               Decimal("0.00"))


# ---- A: the stated total is the bid, not the lines added up ---------------

def test_lines_short_of_the_stated_total(doc):
    pkg = _sheet(doc, [
        {"name": "Alpha Sitework", "prices": {"1": "17000.00",
                                              "2": "0.00", "3": "0.00"},
         "stated_total": "100000.00"},
        {"name": "Bravo Grading", "prices": {"1": "60000.00",
                                             "2": "30000.00", "3": "5000.00"},
         "stated_total": "95000.00"}])
    b = LB.board(doc, pkg)
    tot = {t["name"]: t["total"] for t in b["bidders"]}
    assert tot == {"Alpha Sitework": Decimal("100000.00"),
                   "Bravo Grading": Decimal("95000.00")}
    assert b["low"] == "Bravo Grading"
    rest = next(r for r in b["rows"] if r["id"] == "__stated")
    assert rest["cells"]["Alpha Sitework"]["amount"] == Decimal("83000.00")
    assert rest["cells"]["Bravo Grading"].get("none")
    LB.use_low(doc, pkg, "Alpha Sitework")
    assert _estimate_total(doc) == Decimal("100000.00")
    got = LB.award_to_proposal(doc, pkg, "Alpha Sitework", found=[])
    assert got["total"] == Decimal("100000.00")
    # nothing reads as stale afterward
    assert not [p for p in bidday.applied_problems(doc) if p[2] == "stale"]


def test_lines_over_the_stated_total(doc):
    pkg = _sheet(doc, [{"name": "Alpha Sitework",
                        "prices": {"1": "70000.00", "2": "40000.00",
                                   "3": "0.00"},
                        "stated_total": "100000.00"}])
    assert LB.board(doc, pkg)["bidders"][0]["total"] == Decimal("100000.00")
    LB.use_low(doc, pkg)
    assert _estimate_total(doc) == Decimal("100000.00")


def test_lines_that_add_up_get_no_extra_row(doc):
    pkg = _sheet(doc, [{"name": "Alpha Sitework",
                        "prices": {"1": "60000.00", "2": "30000.00",
                                   "3": "5000.00"},
                        "stated_total": "95000.00"}])
    b = LB.board(doc, pkg)
    assert not [r for r in b["rows"] if r["id"] == "__stated"]
    assert b["bidders"][0]["total"] == Decimal("95000.00")


# ---- B: two quotes from one company both stay on the board ----------------

def test_two_quotes_from_one_company(doc, tmp_path):
    pkg = _sheet(doc, [], scope=[
        {"id": "1", "desc": "Lockers", "unit": "ls", "qty": "1"},
        {"id": "2", "desc": "Toilet accessories", "unit": "ls", "qty": "1"}])
    a, b, c = (str(tmp_path / f) for f in ("lockers.pdf", "accessories.pdf",
                                           "signs.pdf"))
    r1 = LB.import_quote(doc, pkg, parsed={
        "bidder": "Charlie Specialties", "path": a, "total": 12000.0,
        "lines": [{"desc": "Lockers", "amount": 12000.0}]})
    r2 = LB.import_quote(doc, pkg, parsed={
        "bidder": "Charlie Specialties", "path": b, "total": 4000.0,
        "lines": [{"desc": "Toilet accessories", "amount": 4000.0}]})
    r3 = LB.import_quote(doc, pkg, parsed={
        "bidder": "Charlie Specialties", "path": c, "total": 900.0,
        "lines": [{"desc": "Toilet accessories", "amount": 900.0}]})
    assert r1["bidder"] == "Charlie Specialties"
    assert r2["bidder"] == "Charlie Specialties (accessories)"
    assert r3["bidder"] == "Charlie Specialties (signs)"
    names = [t["name"] for t in LB.board(doc, pkg)["bidders"]]
    assert len(names) == 3
    # the same file again replaces itself, under the name it came in as
    again = LB.import_quote(doc, pkg, parsed={
        "bidder": "Charlie Specialties", "path": b, "total": 4100.0,
        "lines": [{"desc": "Toilet accessories", "amount": 4100.0}]})
    assert again["bidder"] == "Charlie Specialties (accessories)"
    assert len(LB.board(doc, pkg)["bidders"]) == 3
    # quotes typed in with no file still replace by name
    LB.import_quote(doc, pkg, parsed={"bidder": "Delta", "lines": [
        {"desc": "Lockers", "amount": 1.0}]})
    LB.import_quote(doc, pkg, parsed={"bidder": "Delta", "lines": [
        {"desc": "Lockers", "amount": 2.0}]})
    assert len(LB.board(doc, pkg)["bidders"]) == 4


# ---- C: a gap the board shows unpriced isn't priced in the estimate -------

def test_lump_sum_gets_no_hidden_plug(doc):
    pkg = _sheet(doc, [
        {"name": "Echo Awnings", "prices": {}, "excluded": ["3"],
         "stated_total": "20000.00"},
        {"name": "Foxtrot Signs", "prices": {"1": "15000.00",
                                             "2": "6000.00", "3": "1500.00"}}])
    b = LB.board(doc, pkg)
    tax = next(r for r in b["rows"] if r["id"] == "3")
    assert tax["cells"]["Echo Awnings"]["amount"] is None      # unpriced gap
    LB.use_low(doc, pkg, "Echo Awnings")
    lines = EL.priced(doc)
    assert _estimate_total(doc) == Decimal("20000.00")
    assert not any("PLUG" in (ln.get("note") or "") for ln in EL.read(doc))
    assert any("MISSING" in (ln.get("note") or "") for ln in EL.read(doc))
    assert lines
    # the bid-day comparison itself still offers the median when asked
    full = bidday.compare(bidday.load(doc, pkg))
    echo = next(x for x in full["bidders"] if x["name"] == "Echo Awnings")
    assert echo["plug_amount"] == Decimal("1500.00")


def test_our_own_plug_is_still_used(doc):
    scope = [dict(s) for s in SCOPE]
    scope[2]["plug"] = "700.00"
    pkg = _sheet(doc, [{"name": "Echo Awnings", "prices": {},
                        "excluded": ["3"], "stated_total": "20000.00"}],
                 scope=scope)
    LB.use_low(doc, pkg)
    assert _estimate_total(doc) == Decimal("20700.00")


# ---- D: "Base Total" is the stone base section, not the bid ---------------

def test_base_total_is_a_section_subtotal():
    t = R.total_on("Base Total $10,250.00")
    assert t["rank"] == R.SUBTOTAL
    assert R.total_on("Base Bid Total $10,250.00")["rank"] == R.BASE
    assert R.total_on("Total Base Bid $10,250.00")["rank"] == R.BASE


def test_quote_with_sections_levels_at_its_grand_total(tmp_path):
    pdf = fitz.open()
    pg = pdf.new_page()
    y = 60
    for row in ("Golf Sitework LLC", "Proposal - Fire Station",
                "Clearing and grubbing $8,000.00",
                "Mass excavation $12,750.00",
                "Stone base 6 in. $10,250.00",
                "Base Total $10,250.00",
                "Erosion control $7,900.00",
                "TOTAL $38,900.00"):
        pg.insert_text((50, y), row, fontsize=11)
        y += 18
    f = str(tmp_path / "golf.pdf")
    pdf.save(f)
    p = proposal_level.parse(f)
    assert p["total"] == pytest.approx(38900.0)


def test_base_total_with_its_amount_below(tmp_path):
    """The real layout: each section's "X TOTAL" label with its amount on
    the next line, "Base Total" one of them, and the grand "Total" with
    "Notes:" between it and its amount."""
    pdf = fitz.open()
    pg = pdf.new_page()
    y = 60
    rows = ["Hotel Sitework LLC", "Sitework estimate", "9. Base",
            '6" Base under Curb   LS', "Base Total", "$10,250.00",
            "10. Survey, Staking & Asbuilts", "SURVEY TOTAL", "$2,000.00",
            "Total", "Notes:", "$39,000.00", "$"]
    for row in rows:
        pg.insert_text((300 if row.startswith("$") or "TOTAL" in row
                        or row in ("Base Total", "Total", "Notes:") else 50, y),
                       row, fontsize=11)
        y += 18
    f = str(tmp_path / "hotel.pdf")
    pdf.save(f)
    assert R.total_on("Base Total")["rank"] == R.SUBTOTAL
    p = proposal_level.parse(f)
    assert p["total"] == pytest.approx(39000.0)


OFFSET = 7          # points the amount sits above the label


def test_grand_total_a_little_above_its_label(tmp_path):
    """The real quote's last line: "Total" at the left and its amount at
    the right, the amount's box starting higher, so the rows split."""
    pdf = fitz.open()
    pg = pdf.new_page()
    y = 60
    for row in ("India Sitework LLC", "Sitework estimate", "9. Base",
                '6" Base under Curb   LS'):
        pg.insert_text((50, y), row, fontsize=11)
        y += 18
    pg.insert_text((150, y), "Base Total", fontsize=11)
    pg.insert_text((460, y), "$10,250.00", fontsize=11)
    y += 30
    pg.insert_text((150, y), "SURVEY TOTAL", fontsize=11)
    pg.insert_text((460, y), "$2,000.00", fontsize=11)
    y += 30
    pg.insert_text((460, y - OFFSET), "$39,000.00", fontsize=14)
    pg.insert_text((150, y), "Total", fontsize=11)
    pg.insert_text((150, y + 18), "Notes:", fontsize=11)
    f = str(tmp_path / "india.pdf")
    pdf.save(f)
    p = proposal_level.parse(f)
    assert p["total"] == pytest.approx(39000.0)
