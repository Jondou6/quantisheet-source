"""Chief's rerun of the real 62-quote package on main (Dec 22): a
liability cap read as the price, seven quotes lost, unit-price and option
quotes, spec sheets called drawings, bidder names, terms in exclusions.
Made-up quotes with the same patterns; no real file, name or price."""
import pytest

from app import proposal_level as pl
from tests import quote_samples as qs


def _q(tmp_path, rows, name="q.pdf"):
    return pl.parse(qs.cells(str(tmp_path / name), rows))


HEAD = ["Ridgeway Pest Control LLC", "18 Elm Court, Dover, DE 19900"]


# the wrong total ---------------------------------------------------------

def test_a_liability_cap_is_not_the_price(tmp_path):
    p = _q(tmp_path, HEAD + [
        "Treatment of 7,400 sq ft at a set price of 1,850.00",
        "Contractor's liability for repairs is limited to a total sum of",
        "300,000.00 for the life of this agreement."])
    assert p["total"] == pytest.approx(1850)
    p = _q(tmp_path, HEAD + [
        "Annual renewal fee applies.",
        "Repair liability shall not exceed a total of 300,000.00"], "b.pdf")
    assert p["total"] is None              # never the cap


# the seven quotes that were lost -----------------------------------------

def test_client_total_on_a_row_with_a_subtotal(tmp_path):
    p = _q(tmp_path, HEAD + [
        [(50, "Thank you for your business"), (380, "Subtotal"),
         (500, "8,120.00")],
        [(50, "Terms: net 30"), (380, "Client Total"), (500, "8,120.00")]])
    assert p["total"] == pytest.approx(8120)


def test_proposal_letter_in_the_amount_of(tmp_path):
    p = _q(tmp_path, HEAD + [
        "Re: storefront details, wall sections and elevations",
        "We submit our proposal in the amount of Fifty-Two Thousand Three",
        "Hundred Dollars ($52,300.00) for the work described above."])
    assert p["kind"] == "quote" and p["total"] == pytest.approx(52300)


def test_amount_due_with_a_footer_on_the_same_row(tmp_path):
    p = _q(tmp_path, HEAD + [
        [(400, "Subtotal"), (500, "46,000.00")],
        [(400, "S&H Charges"), (500, "910.00")],
        [(50, "Please remit to 12 Main St"), (400, "Amount Due"),
         (500, "46,910.00")]])
    assert p["total"] == pytest.approx(46910)


@pytest.mark.parametrize("rows,total", [
    (["Total Net Price (excluding sales tax) ........ $131,400.00"], 131400),
    (["We will perform the work for the sum of", "30,250.00", "Dollars $"],
     30250),
    (["30,250.00", "for the sum of Thirty Thousand Two Hundred Fifty "
      "Dollars $"], 30250),
    (["Amount: $1,650.00 Base pricing includes TWO mobilizations."], 1650),
])
def test_totals_that_were_lost(tmp_path, rows, total):
    p = _q(tmp_path, HEAD + rows)
    assert p["total"] == pytest.approx(total) and p["total_doubt"] == ""


def test_ocr_row_with_a_tax_sentence(tmp_path):
    p = pl.parse(str(tmp_path / "scan.pdf"), lines=HEAD + [
        "Sales tax will be added at the time of invoice, Total Price $ "
        "21,340.60"])
    assert p["total"] == pytest.approx(21340.60)


# quotes that can't be leveled as they stand are named --------------------

def test_unit_price_only_quote_is_named(tmp_path):
    p = _q(tmp_path, HEAD + ["Surface mix (Unit Price): $131.00 per ton",
                             "Base course (Unit Price): $118.50 per ton"])
    assert p["kind"] == "quote" and p["total"] is None
    ok, why = pl.readable(p)
    assert not ok and "only unit prices" in why


def test_two_options_are_named_not_guessed(tmp_path):
    p = _q(tmp_path, HEAD + [
        "Option #1 - one treatment of the crawl space 1,150.00",
        "Option #2 - crawl space and perimeter 1,450.00"])
    assert p["total"] is None
    ok, why = pl.readable(p)
    assert not ok and "option 1 at $1,150.00" in why and "option 2" in why


# what the file is --------------------------------------------------------

def test_spec_sheets_and_manuals_are_not_drawings(tmp_path):
    p = _q(tmp_path, ["Series 9 Door Closer", "Specifications",
                      "Dimensions", "Features", "Finishes"])
    assert p["kind"] == "spec sheet"
    p = _q(tmp_path, ["Assembly Instructions", "Parts list", "Step 1",
                      "Step 2", "Detail A"], "m.pdf")
    assert p["kind"] == "spec sheet"


# bidder names ------------------------------------------------------------

@pytest.mark.parametrize("rows,name", [
    (["Proposal Submitted To:", "Lakeside Builders LLC",
      "Ridgeway Electric Co.", "Total: $9,000.00"], "Ridgeway Electric Co."),
    (["PROPOSAL FOR:", "Contractors", "Ridgeway Electric Co.",
      "Total: $9,000.00"], "Ridgeway Electric Co."),
    (["Sales Tax Exempt Co (0.0%)", "Ridgeway Electric Co.",
      "Total: $9,000.00"], "Ridgeway Electric Co."),
    (["NORTHERN STATES", "ELECTRICAL CONTRACTORS, INC.",
      "Total: $9,000.00"], "NORTHERN STATES ELECTRICAL CONTRACTORS, INC."),
    (["Terms at www.example.test/CONSTRUCTION", "CONSTRUCTION",
      "Total: $9,000.00"], "Riverside"),
])
def test_bidder_names(tmp_path, rows, name):
    p = _q(tmp_path, rows, "P-24118 Riverside.pdf")
    assert p["bidder"] == name


def test_proposal_numbers_leave_the_file_name():
    assert pl.file_name_bidder("Q2026-031_Harbor Glass_rev2.pdf") == \
        "Harbor Glass"
    assert pl.file_name_bidder("Proposal #4471 Delta Paving.pdf") == \
        "Delta Paving"


# exclusions and alternates -----------------------------------------------

def test_exclusions_stop_at_terms(tmp_path):
    p = _q(tmp_path, HEAD + [
        "Total: $9,000.00", "Exclusions:", "- Permits", "- Warranty beyond "
        "one year", "- Technicians are NICET certified", "PAYMENT TERMS",
        "- Net 30 days of invoice", "FORCE MAJEURE", "- Acts of God"])
    assert p["exclusions"] == ["Permits", "Warranty beyond one year"]


def test_alternates_in_a_sentence(tmp_path):
    p = _q(tmp_path, HEAD + [
        "Total: $9,000.00",
        "Includes two coats - add $650.00 for a third coat",
        "For a five-year warranty please add $1,200.00"])
    assert [(a["desc"], a["amount"]) for a in p["alternates"]] == [
        ("a third coat", 650.0), ("For a five-year warranty", 1200.0)]
    assert p["total"] == pytest.approx(9000)


# rows in other orders (from the other Dec 21 branch) ---------------------

@pytest.mark.parametrize("row,want", [
    ("2 EA Exhaust fan EF-1 $500.00 $1,000.00",
     ("Exhaust fan EF-1", 2, "EA", 500, 1000)),
    ("Exhaust fan 2 500.00 1,000.00", ("Exhaust fan", 2, "EA", 500, 1000)),
    ("Duct wrap, 3,400 SQ FT @ $1.255/SF = $4,267.00",
     ("Duct wrap", 3400, "SF", 1.255, 4267))])
def test_rows_in_other_orders(row, want):
    p = pl.parse("x.pdf", lines=["Acme Air Co.", row])
    (r,) = p["lines"]
    assert (r["desc"], r["qty"], r["unit"], r["price"], r["amount"]) == want


@pytest.mark.parametrize("row", ["Exhaust fan 2 EA $500.00 $1,100.00",
                                 "Bldg 3 Room 12 area 400"])
def test_rows_that_dont_multiply_out(row):
    assert pl.parse("x.pdf", lines=["Acme Air Co.", row])["lines"] == []
