"""Dec 21: sub quotes in the shapes real ones come in (a test on 62 real
quotes read no prices). Every company, address and number here is made
up; no real bid document is in the repository."""
import json
import os

import fitz
import openpyxl
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import exclusions, leveling, level_folder             # noqa: E402
from app import proposal_level as pl, proposal_rows as R       # noqa: E402

HEAD = ["Summit Ridge Plumbing LLC", "4410 Mill Road, Tampa, FL 33602",
        "Phone: 813-555-0100", "Date: 3/4/2026",
        "To: Big Harbor Builders Inc", "Project: Lakeview Clinic"]


def _draw(path, items, size=(612, 792)):
    """items: (x, y, text[, size])."""
    d = fitz.open()
    pg = d.new_page(width=size[0], height=size[1])
    for it in items:
        pg.insert_text(it[:2], it[2], fontsize=it[3] if len(it) > 3 else 10)
    path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(path))
    return str(path)


def _pdf(path, lines):
    return _draw(path, [(50, 60 + i * 15, t) for i, t in enumerate(lines)])


def _table(path, who="CORAL BAY MECHANICAL, INC."):
    """A quote whose table is written a column at a time, the way many
    programs make them."""
    rows = [("1", "Water heater 80 gal", "2", "EA", "$4,500.00",
             "$9,000.00"),
            ("2", "Copper pipe type L", "1,200", "LF", "$18.25",
             "$21,900.00"),
            ("3", "Floor drains", "14", "EA", "$310.00", "$4,340.00")]
    xs = [50, 80, 300, 350, 400, 490]
    heads = ("Item", "Description", "Qty", "Unit", "Unit Price", "Total")
    out = [(50, 50, who, 16), (400, 50, "QUOTE"), (400, 65, "Date: 3/4/2026"),
           (50, 70, "12 Shore Dr, Mobile, AL 36602"), (50, 100, "Bill To:"),
           (50, 113, "Big Harbor Builders Inc"), (50, 126, "900 Main St"),
           (300, 100, "Ship To:"), (300, 113, "Lakeview Clinic")]
    for c, x in enumerate(xs):
        out.append((x, 160, heads[c]))
        out += [(x, 180 + r * 16, row[c]) for r, row in enumerate(rows)]
    out += [(400, 240, "Subtotal"), (490, 240, "$35,240.00"),
            (400, 255, "Tax"), (490, 255, "$2,114.40"),
            (400, 270, "Total"), (490, 270, "$37,354.40"),
            (50, 300, "Inclusions:"), (300, 300, "Exclusions:"),
            (50, 315, "- Permits"), (300, 315, "- Core drilling"),
            (50, 330, "- Startup"), (300, 330, "- Patching and"),
            (306, 343, "painting"), (50, 700, "Continued on Next Page **")]
    return _draw(path, out)


# ---- 1. rows put back together ------------------------------------------------

def test_a_table_written_by_columns_is_read_by_rows(tmp_path):
    p = pl.parse(_table(tmp_path / "t.pdf"))
    assert [(r["desc"], r["qty"], r["unit"], r["price"], r["amount"])
            for r in p["lines"]] == [
        ("Water heater 80 gal", 2, "EA", 4500.0, 9000.0),
        ("Copper pipe type L", 1200, "LF", 18.25, 21900.0),
        ("Floor drains", 14, "EA", 310.0, 4340.0),
        ("Tax", 1, "LS", 2114.4, 2114.4)]
    assert p["total"] == 37354.4 and p["check"] == ""
    assert p["bidder"] == "CORAL BAY MECHANICAL, INC."
    # the places still point at the right words
    from app import source_view
    assert source_view.words_at(pl.source_of(p, "amount", 1)) == "$21,900.00"
    # lists side by side stay apart, a wrapped line is one exclusion
    assert p["exclusions"] == ["Core drilling", "Patching and painting"]
    assert p["inclusions"] == ["Permits", "Startup"]


@pytest.mark.parametrize("row, want", [
    ("2 EA Exhaust fan EF-1 $500.00 $1,000.00",
     ("Exhaust fan EF-1", 2, "EA", 500, 1000)),
    ("Exhaust fan 2 500.00 1,000.00", ("Exhaust fan", 2, "EA", 500, 1000)),
    ("Duct wrap, 3,400 SQ FT @ $1.255/SF = $4,267.00",
     ("Duct wrap", 3400, "SF", 1.255, 4267)),
    ("8 in PVC sewer 100 LF $45.00 $4,500.00",
     ("8 in PVC sewer", 100, "LF", 45, 4500))])
def test_priced_rows_in_other_orders(row, want):
    r = R.item(row)
    assert (r["desc"], r["qty"], r["unit"], r["price"], r["amount"]) == want


@pytest.mark.parametrize("row", [
    "Exhaust fan 2 EA $500.00 $1,100.00",             # doesn't multiply out
    "Extra labor $95.00 per hour", "Bldg 3 Room 12 area 400"])
def test_a_row_that_does_not_multiply_out_is_not_a_price(row):
    assert R.item(row) is None


def test_plain_priced_rows_count_only_when_they_make_the_total(tmp_path):
    rows = ["Mobilization ....... $5,000.00", "Rough-in ..... $60,000.00",
            "Trim $35,000.00"]
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + rows +
                      ["Total $100,000.00"]))
    assert [r["amount"] for r in p["lines"]] == [5000, 60000, 35000]
    assert p["check"] == "" and p["unread"] == []
    p = pl.parse(_pdf(tmp_path / "b.pdf", HEAD + rows +
                      ["Total $112,000.00"]))
    assert p["lump_sum"] and p["lines"] == []
    assert p["total"] == 112000 and len(p["unread"]) == 3
    assert "3 line(s) with prices weren't read" in p["check"]


# ---- 2 and 3. totals, lump sums ------------------------------------------------

@pytest.mark.parametrize("words", [
    ["Total base bid amount: $145,200.00"], ["BID TOTAL: $145,200.00"],
    ["TOTAL SUM OF ($145,200.00)"],
    ["We propose to do this work for a base bid of $ (145,200.00)"],
    ["TOTAL BID PRICE 145,200.00"], ["Project Total   $ 145,200.00"],
    ["Lump Sum Price: $145,200.00"],
    ["Total price for all labor, materials and equipment: $145,200.00"],
    ["Total (excluding tax): $145,200.00"],
    ["Total Base Bid", "$145,200.00"], ["TOTAL BID PRICE:", "$",
                                        "145,200.00"],
    ["for the sum of", "One hundred forty-five thousand two hundred dollars "
     "($145,200.00)"]])
def test_total_wordings_make_a_lump_sum_bid(tmp_path, words):
    for p in (pl.parse(_pdf(tmp_path / "q.pdf", HEAD + words)),
              pl.parse("typed.pdf", lines=HEAD + words)):
        assert p["total"] == 145200 and p["total_doubt"] == ""
        assert p["bidder"] == "Summit Ridge Plumbing LLC"
        assert p["lump_sum"] and p["lines"] == [] and p["check"] == ""
        (r,) = pl.priced_lines(p)
        assert r["unit"] == "LS" and r["amount"] == 145200


@pytest.mark.parametrize("words, why", [
    (["Service upgrade Price: $145,200.00"], '"Service upgrade Price"'),
    (["Total", "$", "145,200.00"], "on a separate line"),
    (["$145,200.00"], "the only price in the quote"),
    (["Subtotal $145,200.00"], "only a subtotal")])
def test_a_guessed_total_says_so(tmp_path, words, why):
    p = pl.parse(_pdf(tmp_path / "q.pdf", ["Proposal"] + HEAD + words))
    assert p["total"] == 145200 and why in p["total_doubt"]
    assert "best guess" in p["check"] and why in p["check"]


@pytest.mark.parametrize("words", [
    "Price does not include permit fee of $500.00",
    "Total deposit due $5,000.00", "Total tax $900.00",
    "Rate: $95.00 per hour", "Price per SF $4.50",
    "Total $145,200.00/year", "Total with alternates $150,000.00",
    "Insurance limit $1,000,000.00", "Total SF 12,000", "Total $0.00"])
def test_these_are_not_the_bid(tmp_path, words):
    p = pl.parse(_pdf(tmp_path / "q.pdf", ["Proposal"] + HEAD + [words]))
    assert p["total"] is None and p["lines"] == []
    assert not pl.readable(p)[0]


def test_a_table_heading_is_not_a_total(tmp_path):
    p = pl.parse(_pdf(tmp_path / "q.pdf", ["Proposal"] + HEAD + [
        "Description", "Qty", "Total", "$945.00"]))
    assert p["total"] is None or p["total_doubt"]


def test_base_bid_comes_before_a_bigger_total_and_both_are_named(tmp_path):
    p = pl.parse(_pdf(tmp_path / "q.pdf", HEAD + [
        "Base Bid: $100,000.00", "Grand Total $110,000.00"]))
    assert p["total"] == 100000 and "$110,000.00" in p["check"]
    # section totals under a grand total need no flag
    p = pl.parse(_pdf(tmp_path / "r.pdf", HEAD + [
        "Total Building A: $50,000.00", "Total Building B: $70,000.00",
        "Grand Total: $120,000.00"]))
    assert p["total"] == 120000 and p["total_doubt"] == ""


# ---- 4. who sent it -------------------------------------------------------------

@pytest.mark.parametrize("lines, name", [
    (["Valid until: 4/1/2026", "Customer", "Big Harbor Builders Inc",
      "Item", "BID TOTAL: $9,000.00"], "Gulfline Electric"),
    (["Client: Big Harbor Builders Inc", "Phone:", "Contact:", "Sub Total",
      "3/4/2026", "Total $9,000.00"], "Gulfline Electric"),
    (["Estimate", "Bay Breeze Painting, Inc.", "Total $9,000.00"],
     "Bay Breeze Painting, Inc."),
    (["Quotation", "To: Big Harbor Builders Inc",
      "From: Pinnacle Tile Co", "Total $9,000.00"], "Pinnacle Tile Co")])
def test_bidder_is_the_sender_or_the_file_name(tmp_path, lines, name):
    p = pl.parse(_pdf(tmp_path / "2026-03-04_Gulfline Electric_Quote.pdf",
                      lines))
    assert p["bidder"] == name
    assert ("the file is named" in p["check"]) == (
        name == "Bay Breeze Painting, Inc.")


def test_two_files_never_add_up_as_one_bid(tmp_path):
    site = ["www.summitridge.example"]     # the letterhead is theirs
    a = pl.parse(_pdf(tmp_path / "first.pdf", HEAD + site +
                      ["Total $90,000.00"]))
    b = pl.parse(_pdf(tmp_path / "second.pdf", HEAD + site +
                      ["Total $80,000.00"]))
    notes = []
    bids = pl.to_bids([a, b], notes)
    assert sorted(bids) == ["Summit Ridge Plumbing LLC (first)",
                            "Summit Ridge Plumbing LLC (second)"]
    assert "two quotes" in notes[0]
    res = leveling.run(bids)
    assert [r["base"] for r in res["results"]] == [80000, 90000]


# ---- 5. alternates --------------------------------------------------------------

def test_alternate_wordings(tmp_path):
    p = pl.parse(_pdf(tmp_path / "q.pdf", HEAD + [
        "Total Base Bid $210,000.00",
        "Add $2,400.00 for generator pad",
        "*Add EV charger rough-in $3,150.00",
        "ADD ALTERNATE #2: Lighting controls $7,800.00",
        "ALTERNATE ADD - Fire alarm devices $4,000.00",
        "Item A1 Site lighting ..... $12,500.00",
        "Deduct Alternate 3: VE fixtures $1,500.00",
        "Alternate 4: Snow melt", "$6,000.00"]))
    assert [(a["no"], a["amount"]) for a in p["alternates"]] == [
        ("", 2400), ("", 3150), ("2", 7800), ("", 4000), ("A1", 12500),
        ("3", -1500), ("4", 6000)]
    assert "generator pad" in p["alternates"][0]["desc"]
    assert p["alternates"][4]["desc"] == "Site lighting"
    assert p["total"] == 210000 and p["total_doubt"] == ""
    assert p["lump_sum"]                          # none is in the base bid


def test_rows_under_an_alternates_heading(tmp_path):
    p = pl.parse(_pdf(tmp_path / "q.pdf", HEAD + [
        "Total Base Bid $210,000.00", "Alternates:",
        "Epoxy floor $9,000.00", "Skylights 2 EA $2,000.00 $4,000.00"]))
    assert [a["amount"] for a in p["alternates"]] == [9000, 4000]
    assert p["total"] == 210000 and p["lump_sum"]


# ---- 6. exclusions --------------------------------------------------------------

def test_exclusions_leave_out_catalog_lines_and_page_furniture(tmp_path):
    p = pl.parse(_pdf(tmp_path / "q.pdf", HEAD + [
        "Total $9,000.00", "Exclusions:", "- Permits and fees",
        "- 3/4\" conduit body T27-CG200 2 EA", "** Continued on Next Page **",
        "* NIBCO 58570 ball valve $45.00", "- Page 1 of 3",
        "- Core drilling", "Payment terms net 30"]))
    assert p["exclusions"] == ["Permits and fees", "Core drilling"]


def test_exclusions_without_bullets(tmp_path):
    p = pl.parse(_pdf(tmp_path / "q.pdf", HEAD + [
        "Total $9,000.00", "Exclusions", "Permits", "Temporary power",
        "Thank you for the opportunity"]))
    assert p["exclusions"] == ["Permits", "Temporary power"]


# ---- 7. files that aren't quotes ------------------------------------------------

def _letter(path):
    return _pdf(path, ["Ironline Steel Supply Inc", "Dear Valued Customer,",
                       "Fuel surcharge notice effective April 1, 2026",
                       "A surcharge of $35.00 per ton applies."])


def _drawing(path):
    return _draw(path, [(100, 100, "FLOOR PLAN"), (2000, 1500, "DRAWN BY: J"),
                        (2000, 1520, "SCALE: 1/4\"=1'")], (2592, 1728))


def test_drawings_spec_sheets_and_letters_are_told_apart(tmp_path):
    spec = _pdf(tmp_path / "s.pdf", ["HX-20 Technical Data Sheet", "Features",
                                     "Dimensions 20 x 30", "ASTM C150"])
    for f, kind in ((_letter(tmp_path / "l.pdf"), R.LETTER),
                    (_drawing(tmp_path / "A101.pdf"), R.DRAWING),
                    (spec, R.SPEC)):
        p = pl.parse(f)
        assert p["kind"] == kind and p["lines"] == [] and p["total"] is None
        assert "left out of the leveling" in p["check"]
    # a stated total makes it a quote, whatever else it says
    p = pl.parse(_pdf(tmp_path / "q.pdf", [
        "Ironline Steel Supply Inc", "Price increase effective April 1",
        "Total Bid: $45,000.00"]))
    assert p["kind"] == R.QUOTE and p["total"] == 45000


# ---- leveling lump sums with itemized quotes --------------------------------------

def test_the_bid_is_the_stated_total_when_lines_are_missing(tmp_path):
    q = _pdf(tmp_path / "q.pdf", HEAD + [
        "Floor drains 14 EA $310.00 $4,340.00",
        "Water heaters as listed, call it $9,000 or so",
        "Total Bid $50,000.00"])
    props = [pl.parse(q), pl.parse(_table(tmp_path / "a.pdf"))]
    res = leveling.run(pl.to_bids(props))
    r = next(x for x in res["results"] if x["bidder"].startswith("Summit"))
    assert r["base"] == pytest.approx(50000) and "they differ" in r["check"]
    assert r["leveled"] == pytest.approx(50000)
    out = leveling.export_xlsx(res, str(tmp_path / "o.xlsx"))
    rows = list(openpyxl.load_workbook(out)["Leveling"].values)
    assert rows[0][-1] == "Check in the quote"
    assert any("they differ" in str(x[-1]) for x in rows[1:])


def test_accepting_ai_lines_replaces_the_lump_sum(tmp_path):
    from app import proposal_ai as ai
    p = pl.parse(_pdf(tmp_path / "q.pdf", HEAD + [
        "Rooftop units at $30,000.00 as drawn", "Total $30,000.00"]))
    assert p["lump_sum"] and ai.needs_ai(p)
    got = ai.read(p, ask=lambda _p: json.dumps({"lines": [
        {"row": 6, "desc": "Rooftop units", "amount": 30000}]}))
    q = ai.accept(p, got["offers"])
    assert [r["desc"] for r in q["lines"]] == ["Rooftop units"]
    assert not q["lump_sum"] and pl.priced_lines(q) == q["lines"]


def test_the_window_levels_lump_sums_and_says_what_it_skipped(
        tmp_path, qapp, monkeypatch):
    from app import leveling_ui
    said = []
    monkeypatch.setattr(leveling_ui.QMessageBox, "information",
                        lambda *a, **k: said.append(a[2]))
    w = leveling_ui.LevelingDialog()
    res = w.use_proposals([
        _table(tmp_path / "a.pdf"), _letter(tmp_path / "letter.pdf"),
        _pdf(tmp_path / "c.pdf", HEAD + ["Total $41,000.00"])])
    assert res and len(res["results"]) == 2
    assert "surcharge letter" in said[-1]


# ---- 8. a folder of trades ---------------------------------------------------------

def test_the_contractor_on_every_quote_is_not_the_bidder(tmp_path):
    for trade, n in (("03", "Keel"), ("04", "Mast"), ("05", "Helm")):
        _pdf(tmp_path / trade / f"{n} quote.pdf", [
            "Big Harbor Builders Inc", "Quotation", "Total $9,000.00"])
    res = level_folder.level(str(tmp_path))
    assert [t["files"][0]["bidder"] for t in res["trades"]] == [
        "Keel", "Mast", "Helm"]


def test_exclusion_table_from_the_new_reader(tmp_path):
    p = pl.parse(_table(tmp_path / "t.pdf"))
    t = exclusions.table(exclusions.from_proposals([p]))
    assert {r[0] for r in t[1:]} == {"Core drilling",
                                     "Patching and painting"}


# ---- second run on the real quotes (Dec 21) ---------------------------------------

CAP = ["The contractor's liability is limited to the contract price, up",
       "to a maximum amount of $300,000.00 for any and all claims."]


def test_a_liability_cap_is_never_the_bid(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + CAP))
    assert p["total"] is None and p["lines"] == []
    assert not pl.readable(p)[0]
    p = pl.parse(_pdf(tmp_path / "b.pdf", HEAD + ["Total $41,000.00"] + CAP))
    assert p["total"] == 41000 and p["total_doubt"] == ""


@pytest.mark.parametrize("words", [
    ["Total liability shall not exceed the sum of $300,000.00"],
    ["Insurance is carried up to a total price of $2,000,000.00"],
    ["Repairs under warranty are covered for", "a total sum of $5,000.00"],
    ["Total coverage $1,000,000.00"]])
def test_limits_in_the_terms_are_not_the_bid(tmp_path, words):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + words))
    assert p["total"] is None and not pl.readable(p)[0]


def test_a_bid_sentence_beside_insurance_words_is_still_the_bid(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Our insurance and warranty are included. We propose to do this",
        "work for the lump sum of $145,200.00 and all claims are covered."]))
    assert p["total"] == 145200


@pytest.mark.parametrize("dy", [0, -7, 7])
def test_a_price_typed_over_a_forms_blank(tmp_path, dy):
    """The amount is typed over the blank, a little off its line, with no
    "$" and its digits in pieces."""
    f = _draw(tmp_path / f"f{dy}.pdf", [
        (50, 60, "Gulf Fence Co."),
        (50, 200, "Set Price $ ____________ for approximate square footage "
                  "______"),
        (112, 200 + dy, "1,8"), (126, 200 + dy, "50.00"),
        (50, 400, CAP[0]), (50, 415, CAP[1])])
    p = pl.parse(f)
    assert p["total"] == 1850
    if dy:                                # not on the label's own line
        assert "blank" in p["total_doubt"] and "best guess" in p["check"]


def test_an_empty_form_has_no_bid(tmp_path):
    p = pl.parse(_pdf(tmp_path / "f.pdf", [
        "Gulf Fence Co.", "Set Price $ ____________ for approximate square "
        "footage ______"] + CAP))
    assert p["total"] is None and not pl.readable(p)[0]


def test_section_totals_without_a_grand_total_are_not_guessed(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Partitions", "TOTAL.....$10,000.00", "Lockers",
        "TOTAL.....$7,000.00", "Signs", "TOTAL.....$3,000.00"]))
    assert p["total"] is None and not pl.readable(p)[0]
    assert "$20,000.00" in p["check"]                # what they add up to


def test_a_combined_total_comes_before_the_block_totals(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Combined Total Cost: $17,000.00", "Block A", "Total: $10,000.00",
        "Block B", "Total: $6,500.00"]))
    assert p["total"] == 17000


def test_subtotals_alone_are_not_the_bid(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "WC-1", "Subtotal: $10,000.00", "LAV-1", "Subtotal: $4,000.00"]))
    assert p["total"] is None and "2 subtotals" in p["check"]
    assert "$14,000.00" in p["check"]


def test_the_base_bid_is_the_printed_amounts(tmp_path):
    """A quote rounds its unit prices: 1,435 SY x $7.67 is not the
    $11,013.00 it prints."""
    rows = ["Subgrade 1,435 SY $7.67 $11,013.00",
            "Base course 1,000 SY $4.33 $4,333.33"]
    a = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + rows + [
        "Total $15,346.33"]))
    b = pl.parse(_table(tmp_path / "b.pdf"))
    assert len(a["lines"]) == 2 and a["check"] == ""
    res = leveling.run(pl.to_bids([a, b]))
    base = {r["bidder"]: r["base"] for r in res["results"]}
    assert base[a["bidder"]] == pytest.approx(15346.33, abs=0.005)


def test_unit_prices_are_not_a_bid_and_say_so(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Binder mix (Unit Price): $1,310.00 per ton, plus tax",
        "Surface mix (Unit Price): $1,425.50 per ton, plus tax"]))
    assert [(u["desc"], u["price"], u["unit"]) for u in p["unit_prices"]] \
        == [("Binder mix", 1310.0, "TON"), ("Surface mix", 1425.5, "TON")]
    ok, why = pl.readable(p)
    assert not ok and "only unit prices (2)" in why


def test_options_without_a_base_bid_are_listed(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Investment:",
        "Option #1-The initial cost for the soil treatment services will be",
        "$1,150.00 with a renewal each year.",
        "Option #2- The initial cost for the bait services will be $1,450.00",
        "with a renewal each year."]))
    assert [a["amount"] for a in p["alternates"]] == [1150, 1450]
    ok, why = pl.readable(p)
    assert not ok and "option 1 at $1,150.00" in why


def test_a_price_named_after_the_scope_is_a_best_guess(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Fire Alarm Price: $ 28,450.00", "Site Survey: 100% $ 3,100.00"]))
    assert p["total"] == 28450 and "best guess" in p["check"]


@pytest.mark.parametrize("lines, name", [
    # the customer's address block, then a scope title
    (["March 4, 2026", "Big Harbor Builders Inc", "900 Main St",
      "Attn: Pat", "Lakeview Clinic HVAC Upgrade"], "Gulfline Electric"),
    (["Proposal prepared for Big Harbor Builders Inc", "FROM: Pat Doe",
      "Air handling unit", "Fire Alarm Devices"], "Gulfline Electric"),
    (["A Northstar Holdings Company",
      "Confidential property of Tidemark Systems Inc"], "Gulfline Electric"),
    (["Big Harbor Builders Inc", "Electrical Renovation Proposal",
      "sales@gulflineelectric.example", "Gulfline Electric"],
     "Gulfline Electric")])
def test_these_are_not_the_bidder(tmp_path, lines, name):
    p = pl.parse(_pdf(tmp_path / "Gulfline Electric quote.pdf",
                      lines + ["Total $9,000.00"]))
    assert p["bidder"] == name


def test_a_short_letterhead_on_two_lines(tmp_path):
    p = pl.parse(_pdf(tmp_path / "q.pdf", [
        "The Dependable Pest", "Control Company", "Total $9,000.00"]))
    assert p["bidder"] == "The Dependable Pest Control Company"


def test_a_letterhead_on_two_lines(tmp_path):
    f = _draw(tmp_path / "q.pdf", [
        (50, 50, "GULF COAST", 18), (50, 70, "MECHANICAL, INC.", 18),
        (50, 100, "12 Shore Dr, Mobile, AL 36602"), (50, 130, "Proposal"),
        (50, 160, "Total $9,000.00"), (50, 180, "Net 30 days"),
        (50, 200, "Good for 30 days")])
    assert pl.parse(f)["bidder"] == "GULF COAST MECHANICAL, INC."


@pytest.mark.parametrize("name, want", [
    ("Final Touch Painting quote.pdf", "Final Touch Painting"),
    ("Acme Doors Inc hollow metal and hardware.pdf", "Acme Doors Inc"),
    ("2026-03-04 Quote - Bay Tile final.pdf", "Bay Tile"),
    ("Elm Street - Northfield Concrete.pdf", "Northfield Concrete"),
    ("Acme Specialties wood lockers.pdf", "Acme Specialties"),
    ("22 Plumbing - Acme.pdf", "Acme")])
def test_bidder_from_the_file_name(name, want):
    assert R.file_name_bidder(name) == want


def test_one_sections_lines_do_not_make_its_total_the_bid(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Floor drains 14 EA $310.00 $4,340.00", "Total $4,340.00",
        "Water heaters as listed", "Total $9,000.00"]))
    assert p["total"] is None and "$9,000.00" in p["total_doubt"]
    assert not pl.readable(p)[0]          # nor is $4,340 leveled as the bid


# ---- third run on the real quotes (Dec 22) ----------------------------------------

def test_the_grand_total_wins_over_totals_for_the_items_above(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Total Price for above 2.0 OFFSITE Demo Items: $44,000.00",
        "Total Price for above 1.0 SITE Items: $760,000.00",
        "Total Bid Price: $830,000.00"]))
    assert p["total"] == 830000 and p["total_doubt"] == ""


def test_amount_due_wins_over_repeated_subtotals(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "WC-1", "Subtotal 30000.00", "LAV-1", "Subtotal 9860.00",
        "Subtotal 39860.00", "S&H Charges 0.00", "Amount Due 39860.00"]))
    assert p["total"] == 39860


def test_a_forms_price_beside_its_rate_and_area(tmp_path):
    for n, row in enumerate(([(300, 214, "5,875"), (120, 214, "1,850.00"),
                              (400, 214, ".25")],
                             [(260, 200, "5,875"), (330, 200, "1,850.00"),
                              (400, 200, ".25")])):
        p = pl.parse(_draw(tmp_path / f"f{n}.pdf", [
            (50, 60, "Gulf Fence Co."),
            (50, 200, "Set Price $ for approximate square feet")] + row + [
            (50, 400, CAP[0]), (50, 415, CAP[1])]))
        assert p["total"] == 1850 and "best guess" in p["total_doubt"]


def test_letters_printed_twice_are_read_once(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Total $9,000.00", "AAlltteerrnnaattee 11:: WWoooodd $$665500..0000"]))
    assert [(a["desc"], a["amount"]) for a in p["alternates"]] == [
        ("Wood", 650.0)]


@pytest.mark.parametrize("lines", [
    ["Department of Public Works", "Project: Oak Fire Alarm Upgrade",
     "Oak Fire Alarm"], ["Demo Existing Asphalt"],
    ["No Underground. START of work is by others. NO FIRE WATCH"]])
def test_owners_projects_and_scope_are_not_the_bidder(tmp_path, lines):
    p = pl.parse(_pdf(tmp_path / "Delta quote.pdf",
                      lines + ["Total $9,000.00"]))
    assert p["bidder"] == "Delta"


def test_a_file_named_only_quote_takes_the_web_address(tmp_path):
    p = pl.parse(_pdf(tmp_path / "2026-12-16_Quote.pdf", [
        "Quote", "sales@deltapaving.example", "Total $9,000.00"]))
    assert p["bidder"] == "deltapaving" and "web or email" in p["check"]


def test_a_project_name_in_many_file_names_is_not_a_bidder(tmp_path):
    for n in ("Keel", "Mast", "Helm", "Stern"):
        _pdf(tmp_path / n / f"Oak Alarm {n}.pdf", [
            "Oak Alarm", "Total $9,000.00"])
    res = level_folder.level(str(tmp_path))
    assert sorted(t["files"][0]["bidder"] for t in res["trades"]) == [
        "Helm", "Keel", "Mast", "Stern"]


# ---- fourth run on the real quotes (Dec 22) ---------------------------------------

@pytest.mark.parametrize("shown", [True, False])
@pytest.mark.parametrize("dy", [0, 4])
@pytest.mark.parametrize("mark", ["", "4 "])       # a tick box reads "4"
def test_the_price_in_a_fillable_form(tmp_path, shown, dy, mark):
    d = fitz.open()
    pg = d.new_page()
    for x, y, t, s in (
            (50, 50, "Gulf Pest Control Inc", 9),
            (50, 200, "Price per square foot    $", 9),
            (230, 200, "(final total is based on site measurements)", 7),
            (50, 214, mark + "Set Price    $", 9),
            (170, 214, "for approximate square footage", 9),
            (370, 211, "(If square footage is greater than the amount", 6),
            (370, 219, "quoted to Gulf, the price will be adjusted.)", 6),
            (50, 400, CAP[0], 9), (50, 415, CAP[1], 9)):
        pg.insert_text((x, y), t, fontsize=s)
    for n, v, r in (("rate", ".40", (165, 190, 225, 203)),
                    ("price", "2,385.00", (115, 204 + dy, 165, 217 + dy)),
                    ("area", "7,240", (310, 204 + dy, 360, 217 + dy))):
        w = fitz.Widget()
        w.field_name, w.field_value = n, v
        w.field_type, w.rect = fitz.PDF_WIDGET_TYPE_TEXT, fitz.Rect(r)
        w.text_fontsize = 9
        pg.add_widget(w)
    if not shown:                      # the value is only in the field
        for w in pg.widgets():
            d.xref_set_key(w.xref, "Ff", "0")
            d.xref_set_key(w.xref, "F", "2")
    f = str(tmp_path / "form.pdf")
    d.save(f)
    assert pl.parse(f)["total"] == 2385


def test_bold_made_of_overlapping_pieces_is_read_once(tmp_path):
    d = fitz.open()
    pg = d.new_page()
    font = fitz.Font("helv")
    y, line = 100, "ADD ALTERNATE - MANUFACTURED BENCHES $650.00"
    for i, t in enumerate(HEAD + ["Total $9,000.00"]):
        pg.insert_text((50, 200 + 15 * i), t, fontsize=10)
    for off in (0, 0.4):
        x = 50 + off
        for k in range(0, len(line), 4 if off else 5):
            t = line[k:k + (4 if off else 5)]
            pg.insert_text((x, y), t, fontsize=10)
            x += font.text_length(t, 10)
    f = str(tmp_path / "bold.pdf")
    d.save(f)
    p = pl.parse(f)
    assert [(a["desc"], a["amount"]) for a in p["alternates"]] == [
        ("MANUFACTURED BENCHES", 650.0)]
    assert p["total"] == 9000


def test_a_price_lists_add_ons_are_not_alternates(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Amount Due 39860.00", "Options - add as required:",
        "4 in gate valve NRS (for OS&Y add $219.00) $1,234.00",
        "6 in gate valve NRS (for OS&Y add $310.00) $1,890.00"]))
    assert p["alternates"] == [] and p["total"] == 39860


def test_the_re_block_is_the_project(tmp_path):
    p = pl.parse(_pdf(tmp_path / "Delta quote.pdf", [
        "RE:", "Oak Fire Alarm", "12 Elm Street", "Total $9,000.00"]))
    assert p["bidder"] == "Delta"
    p = pl.parse(_pdf(tmp_path / "Echo quote.pdf", [
        "Re: Oak Alarm", "Echo Fire Alarm LLC", "Total $9,000.00"]))
    assert p["bidder"] == "Echo Fire Alarm LLC"


def test_a_letterheads_first_word_on_its_own_line(tmp_path):
    p = pl.parse(_draw(tmp_path / "q.pdf", [
        (50, 50, "Bayline", 24), (90, 70, "Specialty Products Inc", 11),
        (50, 100, "www.baylinespecialty.example"),
        (50, 160, "Total $9,000.00")]))
    assert p["bidder"] == "Bayline Specialty Products Inc"


def test_scope_at_the_end_of_the_file_name(tmp_path):
    assert R.file_name_bidder("Voltline - Fire Alarm Tieins.pdf") == \
        "Voltline"
    p = pl.parse(_pdf(tmp_path / "Voltline - Site Alarm Controls.pdf", [
        "Voltline Power Inc", "Total $9,000.00"]))
    assert p["bidder"] == "Voltline Power Inc" and p["bidder_note"] == ""


def test_the_customer_on_other_quotes_is_not_a_bidder(tmp_path):
    to = ["To: Big Harbor Builders Inc", "Project: Lakeview Commons"]
    for n in ("Keel", "Mast"):
        _pdf(tmp_path / "10" / f"{n} quote.pdf",
             [f"{n} Interiors LLC"] + to + ["Total $9,000.00"])
    _pdf(tmp_path / "10" / "Helm quote.pdf",
         ["Big Harbor Builders Inc", "Total $9,000.00"])
    _pdf(tmp_path / "10" / "Lakeview Commons Stern.pdf",
         ["Lakeview Commons Interiors", "Total $9,000.00"])
    res = level_folder.level(str(tmp_path))
    assert {f["file"]: f["bidder"] for f in res["trades"][0]["files"]} == {
        "Keel quote.pdf": "Keel Interiors LLC",
        "Mast quote.pdf": "Mast Interiors LLC", "Helm quote.pdf": "Helm",
        "Lakeview Commons Stern.pdf": "Stern"}


def test_a_quote_with_no_company_name_says_so(tmp_path):
    p = pl.parse(_pdf(tmp_path / "2026-12-16_Quote.pdf", [
        "Quote", "Total $9,000.00"]))
    assert "no company name was found" in p["check"]


# ---- fifth run on the real quotes (Dec 22) ----------------------------------------

def test_ordinary_double_letters_and_spaces_stay(tmp_path):
    """Doubled bold elsewhere on the page doesn't touch other rows, even
    in small type set tight."""
    d = fitz.open()
    pg = d.new_page()
    for off in (0, 0.4):
        pg.insert_text((50 + off, 100), "WOOD LOCKERS ALL COLORS",
                       fontsize=10)
    small = "We will fully install all walls annually"
    pg.insert_text((50, 140), small, fontsize=4.5)
    pg.insert_text((50, 160), "Exclusions: full walls, all fees",
                   fontsize=10, morph=(fitz.Point(50, 160),
                                       fitz.Matrix(0.5, 1)))
    f = str(tmp_path / "a.pdf")
    d.save(f)
    text = [x["text"] for x in pl.located_lines(f, ocr=False)]
    assert text == ["WOOD LOCKERS ALL COLORS", small,
                    "Exclusions: full walls, all fees"]


def test_a_form_whose_labels_are_a_picture(tmp_path):
    from app import ocr
    if not ocr.find_tesseract():
        pytest.skip("needs Tesseract")
    form = fitz.open()
    pg = form.new_page()
    for y, t in ((200, "Price per square foot    $"),
                 (230, "Set Price    $                          for "
                  "approximate square footage")):
        pg.insert_text((50, y), t, fontsize=11)
    pix = pg.get_pixmap(dpi=200)
    d = fitz.open()
    pg = d.new_page()
    pg.insert_image(pg.rect, pixmap=pix)
    for x, y, t in ((50, 50, "Gulf Pest Control Inc"), (190, 200, ".40"),
                    (125, 230, "2,385.00"), (400, 230, "7,240"),
                    (50, 400, CAP[0]), (50, 415, CAP[1])):
        pg.insert_text((x, y), t, fontsize=10)
    f = str(tmp_path / "form.pdf")
    d.save(f)
    p = pl.parse(f)
    assert p["total"] == 2385 and "best guess" in p["check"]
    assert "OCR" in p["check"]


def test_add_alternates_and_the_ends_of_price_list_notes(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Total $39,860.00",
        "Staking $4,500.00 (add $1,500.00 for established GPS control)",
        "4 in gate valve NRS (for", "OS&Y ADD $108.00)",
        "NRS ADD $392.00", "ADD $1,440.00)"]))
    assert [(a["desc"], a["amount"]) for a in p["alternates"]] == [
        ("established GPS control", 1500.0)]


def test_an_alternate_that_repeats_its_amount(tmp_path):
    p = pl.parse(_pdf(tmp_path / "a.pdf", HEAD + [
        "Total $9,000.00", "Alternate 1: Wood benches $650.00 $650.00"]))
    assert [a["desc"] for a in p["alternates"]] == ["Wood benches"]


@pytest.mark.parametrize("lines", [
    ["Fire Extinguisher 10 lb, Tagged"],
    [" ".join(("Trane Air Systems Company", "2", "$4,500.00"))]])
def test_items_are_not_the_bidder(tmp_path, lines):
    p = pl.parse(_pdf(tmp_path / "Delta quote.pdf",
                      lines + ["Total $9,000.00"]))
    assert p["bidder"] == "Delta"


def test_a_large_first_word_above_the_letterhead(tmp_path):
    p = pl.parse(_draw(tmp_path / "q.pdf", [
        (50, 60, "SUNVALE", 26), (52, 84, "AWNINGS AND SIGNS, INC", 11),
        (50, 160, "Total $9,000.00")]))
    assert p["bidder"] == "SUNVALE AWNINGS AND SIGNS, INC"


def test_files_named_for_the_project_take_the_company_shown(tmp_path):
    for n, who in (("a", "Keel"), ("b", "Mast"), ("c", "Helm")):
        _pdf(tmp_path / "10" / f"Oak Alarm Annex {n}.pdf", [
            "Quote", "Date", "Terms", "Net 30", "Valid 30 days", "Ref",
            "Page", "Phone", "Fax", f"{who} LLC", "Total $9,000.00"])
    res = level_folder.level(str(tmp_path))
    assert [f["bidder"] for f in res["trades"][0]["files"]] == [
        "Keel LLC", "Mast LLC", "Helm LLC"]


# ---- sixth run on the real quotes (Dec 22) ----------------------------------------

def test_a_set_price_whose_dollar_sign_is_lost(tmp_path):
    p = pl.parse("form.pdf", lines=[
        "Gulf Pest Control Inc", ".40", "Price per square foot $ (final "
        "price is based on site measurements)", "2,385.00 7,240",
        "Set Price for approximate square footage (If square footage is",
        "greater, the price will be adjusted.)",
        "The annual renewal fee is based on the completion date."] + CAP)
    assert p["total"] == 2385 and "best guess" in p["check"]


def test_a_piece_of_a_bold_word_over_its_end(tmp_path):
    d = fitz.open()
    pg = d.new_page()
    pg.insert_text((50, 50), "Delta Paving LLC and all its people")
    pg.insert_text((400, 80), "TOTAL")
    pg.insert_text((400.4 + fitz.get_text_length("TOT", "helv", 11), 80),
                   "AL")
    f = str(tmp_path / "a.pdf")
    d.save(f)
    assert [x["text"] for x in pl.located_lines(f, ocr=False)] == [
        "Delta Paving LLC and all its people", "TOTAL"]


def test_the_largest_type_at_the_top_is_the_company(tmp_path):
    """Named for the project, with the document's title beside a name that
    has no "Inc" or trade word in it."""
    for n, title in (("a", "Quote"), ("b", "Washroom Items Quote"),
                     ("c", "Estimate # 1,204")):
        _draw(tmp_path / "10" / f"Oak Alarm Annex - {n} wing.pdf", [
            (90, 50, "Harwell & Pike", 16), (420, 50, title, 10),
            (90, 66, "12 Shore Dr, Mobile, AL 36602", 8),
            (50, 110, "TO:"), (50, 124, "Our Valued Customer"),
            (320, 110, "Ship To"), (320, 124, "Oak Alarm Annex"),
            (50, 160, "Qty"), (100, 160, "Item"), (200, 160, "Description"),
            (50, 176, "4"), (200, 176, "Fire Extinguisher Cabinets, Tagged"),
            (50, 220, "Total $9,000.00")])
    res = level_folder.level(str(tmp_path))
    assert all("Harwell & Pike" in f["bidder"]
               for f in res["trades"][0]["files"])


def test_a_count_of_items_is_not_a_company(tmp_path):
    p = pl.parse(_pdf(tmp_path / "Delta Controls quote.pdf", [
        "PROJECT: Oak Annex", "12 Drop Wireless Controls System",
        "Package Includes:", "PRICE .... $9,000.00"]))
    assert p["bidder"] == "Delta Controls"


@pytest.mark.parametrize("n", ["Twelve", "Twelve (12)", "Twenty-Four"])
def test_a_spelled_out_count_of_items_is_not_a_company(tmp_path, n):
    p = pl.parse(_pdf(tmp_path / "Delta Controls quote.pdf", [
        "PROJECT: Oak Annex", n + " Drop Wireless Controls System",
        "Package Includes:", "PRICE .... $9,000.00"]))
    assert p["bidder"] == "Delta Controls" and p["bidder_note"]


def test_a_company_whose_name_starts_with_a_number_word(tmp_path):
    for k, name in enumerate(("Four Seasons Roofing LLC",
                              "Seven Oaks Paving")):
        p = pl.parse(_pdf(tmp_path / f"Seven Oaks quote {k}.pdf", [
            name, "Proposal", "Total $9,000.00"]))
        assert p["bidder"] == name


def test_a_number_word_company_in_the_largest_type(tmp_path):
    _draw(tmp_path / "Oak Annex.pdf", [
        (50, 50, "Four Seasons Roofing", 18), (50, 70, "Proposal", 10),
        (50, 90, "Remove and replace the roof as shown", 10),
        (50, 120, "Total $9,000.00", 10)])
    assert pl.parse(str(tmp_path / "Oak Annex.pdf"))["bidder"] == \
        "Four Seasons Roofing"


@pytest.mark.parametrize("n", ["Twelve", "Twelve (12)", "12"])
def test_a_count_of_the_product_the_file_is_named_for(tmp_path, n):
    """The file's one word is the product in the middle of the item."""
    p = pl.parse(_pdf(tmp_path / "Zentra.pdf", [
        "DATE: 12/01/2026", "PROPOSAL FOR: Jane Roe", "PROJECT: Oak Annex",
        "PROJECT SCOPE: Provide the system shown",
        "EQUIPMENT, MATERIAL AND LABOR PRICE:", "Server Building:", "Main",
        n + " Drop Zentra Fire Alarm System", "Package Includes:",
        "Control panel", "PRICE .... $9,000.00"]))
    assert "Drop" not in p["bidder"]
    assert p["bidder"] == "Zentra" and p["bidder_note"]
