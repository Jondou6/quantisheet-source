"""Bid facts (Dec 11, Chief's fix list P0): one answer per item, with its
page, the same for Bid Prep, Ask the Project, the Question Sets and the
packet. The books are made up (tests/bidfacts_books.py) in the wording of
the real front ends, with their traps; the table below is Chief's truth
table for the three real books, row for row, on the made-up twins.
"""
import re

import pytest

from app import bidfacts, bidprep
from app.bidfacts import ANSWERED, BLANK, CHECK, MISSING

import bidfacts_books as books


def _read(make):
    d, at = make()
    rep = bidprep.read(d)
    return rep, rep["facts"]["facts"], at


@pytest.fixture(scope="module")
def aia():
    return _read(books.aia_book)


@pytest.fixture(scope="module")
def ejcdc():
    return _read(books.ejcdc_book)


@pytest.fixture(scope="module")
def hud():
    return _read(books.hud_book)


@pytest.fixture(scope="module")
def template():
    return _read(books.template_book)


def _page(f):
    return None if f["page"] is None else f["page"] + 1


# ---- the AIA / MasterSpec front end (rows 1-8) ------------------------------
def test_row1_days_are_a_blank_the_bidder_fills(aia):
    _rep, f, at = aia
    t = f["contract_time"]
    assert t["status"] == BLANK and _page(t) == at["contract_time"]
    assert "You fill in the calendar days" in t["answer"]
    assert "Notice to Proceed" in t["answer"]
    assert not re.search(r"\d", t["answer"])        # never the 60 or the 10


def test_row2_forfeited_bid_security_is_not_the_damages(aia):
    _rep, f, at = aia
    ld = f["ld"]
    assert ld["status"] in (CHECK, MISSING)
    assert "5" not in ld["answer"].replace("page 5", "").replace(
        "pages 3, 5", "") and "%" not in ld["answer"]
    assert ld["value"] == ""
    assert "Agreement, which is not in this book" in ld["where"]
    assert {s["page"] + 1 for s in ld["sources"]} == {3, 5}   # as context


def test_row3_bid_security(aia):
    _rep, f, at = aia
    b = f["bid_bond"]
    assert b["status"] == ANSWERED and b["answer"] == "5% of the base bid."
    assert _page(b) == at["bid_bond"]


def test_row4_bid_date_is_not_the_sixty_days(aia):
    _rep, f, _at = aia
    b = f["bid_date"]
    assert b["status"] == MISSING and "60" not in b["answer"]
    assert "Invitation to Bid" in b["where"]


def test_row5_allowances_once_each_with_the_total(aia):
    _rep, f, at = aia
    a = f["allowances"]
    assert a["status"] == ANSWERED and _page(a) == at["allowances"]
    assert a["answer"] == ("3 allowances, $14,000 in total ($1,500, $5,000, "
                           "$7,500).")


def test_row6_one_alternate(aia):
    _rep, f, at = aia
    a = f["alternates"]
    assert a["status"] == ANSWERED and a["answer"].startswith("1 alternate")
    assert "solar photovoltaic" in a["answer"]
    assert "END OF SECTION" not in a["answer"]


def test_row7_no_unit_prices(aia):
    _rep, f, _at = aia
    u = f["unit_prices"]
    assert not u["answer"].startswith("Yes")
    assert u["answer"].startswith("None")


def test_row8_not_in_this_book(aia):
    _rep, f, at = aia
    for key in ("builders_risk", "retainage", "prebid"):
        assert f[key]["status"] == MISSING, key
        assert f[key]["page"] is None and f[key]["where"]
    ins = f["insurance"]
    assert ins["status"] == CHECK and "A201" in ins["answer"]
    assert "not in this book" in ins["answer"]
    assert _page(ins) == at["insurance"]


def test_scanned_report_at_the_back_hides_no_bid_fact(aia):
    rep, f, at = aia
    scans = rep["scans"]
    assert [(r["start"] + 1, r["end"] + 1) for r in scans] == [
        (at["scan_from"], at["scan_to"])]
    assert scans[0]["name"] == "02 10 00 Geotechnical Report"
    assert rep["facts"]["front_scans"] == []
    # said once, in the note - not on every item
    assert "02 10 00 Geotechnical Report" in rep["warning"]
    for x in f.values():
        assert "scanned" not in x["where"], x["key"]
    # and the contents page no longer calls it "not in this file"
    assert rep["toc"]["unlinked"] == []
    e = next(e for e in rep["toc"]["entries"] if e["number"] == "02 10 00")
    assert e["target"] == at["scan_from"] - 1 and e["how"] == "scanned"


def test_front_end_only(aia):
    rep, _f, _at = aia
    front = rep["facts"]["front"]
    assert rep["pages"] - 1 not in front           # the concrete section
    assert 1 not in front                          # the contents page


# ---- the EJCDC book (rows 9-18) ---------------------------------------------
def test_row9_substantial_and_final(ejcdc):
    _rep, f, at = ejcdc
    t = f["contract_time"]
    assert t["status"] == ANSWERED and _page(t) == at["contract_time"]
    assert t["answer"] == ("370 days to Substantial Completion, 400 days to "
                           "final completion.")


def test_row10_damages_per_day(ejcdc):
    _rep, f, at = ejcdc
    assert f["ld"]["answer"] == "$1,000 per day."
    assert _page(f["ld"]) == at["ld"]


def test_row11_bids_due(ejcdc):
    _rep, f, at = ejcdc
    b = f["bid_date"]
    assert b["status"] == ANSWERED and _page(b) == at["bid_date"]
    assert b["answer"] == ("2:00 PM, March 12, 2025, at Marlow Town Hall, "
                           "5983 Lartigue Street.")


def test_row12_prebid(ejcdc):
    _rep, f, at = ejcdc
    p = f["prebid"]
    assert p["status"] == ANSWERED and _page(p) == at["prebid"]
    assert p["answer"] == "Non-mandatory, 2:00 PM, February 27, 2025."


def test_row13_retainage_is_what_is_kept(ejcdc):
    _rep, f, at = ejcdc
    r = f["retainage"]
    assert r["status"] == ANSWERED and _page(r) == at["retainage"]
    assert r["value"] == "10%" and r["answer"].startswith("10%.")
    assert "90" not in r["answer"]
    assert "May stop after 50% complete." in r["answer"]
    assert "98% at Substantial Completion" in r["answer"]


def test_row14_insurance(ejcdc):
    _rep, f, at = ejcdc
    i = f["insurance"]
    assert i["status"] == ANSWERED and _page(i) == at["insurance"]
    assert i["answer"] == "CGL $500k / $1M, auto $500k, OCP $500k / $1M."


def test_row15_builders_risk(ejcdc):
    _rep, f, at = ejcdc
    b = f["builders_risk"]
    assert b["status"] == ANSWERED and b["value"] == "Contractor"
    assert _page(b) == at["builders_risk"]


def test_row16_a_cash_allowances_clause_lists_nothing(ejcdc):
    _rep, f, _at = ejcdc
    a = f["allowances"]
    assert a["status"] == MISSING and a["answer"] == "None listed in this " \
                                                     "book."


def test_row17_two_deductive_alternates(ejcdc):
    _rep, f, at = ejcdc
    a = f["alternates"]
    assert a["answer"].startswith("2 deductive alternates")
    assert _page(a) == at["alternates"]


def test_row18_lump_sum(ejcdc):
    _rep, f, at = ejcdc
    u = f["unit_prices"]
    assert u["answer"] == "None: it is a lump-sum bid."
    assert _page(u) == at["unit_prices"]


# ---- the federally funded book (rows 19-27) --------------------------------
def test_row19_days(hud):
    _rep, f, at = hud
    t = f["contract_time"]
    assert t["answer"] == ("180 consecutive calendar days from Notice to "
                           "Proceed.")
    assert _page(t) == at["contract_time"]


def test_row20_damages_not_the_forfeit_nor_the_wage_act(hud):
    _rep, f, at = hud
    ld = f["ld"]
    assert ld["status"] == ANSWERED and ld["answer"] == "$500 per day."
    assert _page(ld) == at["ld"]
    assert all("$10 " not in s["value"] for s in ld["sources"])


def test_row21_bids_due(hud):
    _rep, f, at = hud
    assert f["bid_date"]["answer"] == ("2:00 PM, December 17, 2026, at City "
                                       "Hall, 401 West Main Street.")
    assert _page(f["bid_date"]) == at["bid_date"]


def test_row22_preconstruction_conference_is_not_a_prebid(hud):
    _rep, f, _at = hud
    p = f["prebid"]
    assert p["status"] == MISSING and p["answer"] == "None stated in this " \
                                                     "book."
    assert "2027" not in p["answer"]


def test_row23_retainage(hud):
    _rep, f, at = hud
    assert f["retainage"]["answer"] == "Up to 10%."
    assert _page(f["retainage"]) == at["retainage"]


def test_row24_insurance(hud):
    _rep, f, at = hud
    assert f["insurance"]["answer"] == ("CGL $1M / $2M, auto $1M, excess "
                                        "$2M, EL $500k.")
    assert _page(f["insurance"]) == at["insurance"]


def test_row25_no_allowances(hud):
    _rep, f, _at = hud
    assert f["allowances"]["status"] == MISSING


def test_row26_four_additive_alternates(hud):
    _rep, f, at = hud
    a = f["alternates"]
    assert a["answer"].startswith("4 additive alternates")
    assert _page(a) == at["alternates"]


def test_row27_bond_risk_unit_prices(hud):
    _rep, f, at = hud
    assert f["bid_bond"]["answer"] == "5% of the total bid."
    assert _page(f["bid_bond"]) == at["bid_bond"]
    assert f["builders_risk"]["value"] == "Contractor"
    assert _page(f["builders_risk"]) == at["builders_risk"]
    u = f["unit_prices"]
    assert u["status"] == ANSWERED and u["answer"].startswith("Yes")
    assert _page(u) == at["unit_prices"]


# ---- the half-edited template (the hold-out book's targets) ----------------
def test_template_book_targets(template):
    _rep, f, at = template
    assert f["contract_time"]["answer"] == "170 days."
    assert _page(f["contract_time"]) == at["contract_time"]
    assert f["ld"]["answer"] == ("$200 per day until Substantial Completion; "
                                 "$100 per day until final completion.")
    assert _page(f["ld"]) == at["ld"]
    assert f["bid_date"]["answer"] == (
        "2:00 PM, November 12, 2026, at County Administration Building, "
        "506 Bettis Academy Road.")
    assert _page(f["bid_date"]) == at["bid_date"]
    assert f["retainage"]["answer"] == "5%."
    assert _page(f["retainage"]) == at["retainage"]
    assert f["bid_bond"]["value"] == "5%"
    assert _page(f["bid_bond"]) == at["bid_bond"]
    p = f["prebid"]
    assert p["status"] == CHECK and _page(p) == at["prebid"]
    assert "contradicts itself" in p["answer"]


# ---- every fact, every book: the shape, and nothing made up -----------------
@pytest.mark.parametrize("which", ["aia", "ejcdc", "hud", "template"])
def test_every_fact_is_whole_and_from_the_page(which, request):
    rep, f, _at = request.getfixturevalue(which)
    assert list(f) == [k for k, _l in bidfacts.KEYS]
    assert sum(rep["facts"]["counts"].values()) == len(bidfacts.KEYS)
    for key, x in f.items():
        assert x["status"] in bidfacts.BADGE and x["answer"], key
        assert x["confidence"] in ("high", "low")
        if x["status"] in (ANSWERED, BLANK):
            # the trust anchor: an answer always has its page
            assert x["page"] is not None and x["sources"], key
        if x["status"] == MISSING:
            assert x["page"] is None and x["where"], key
        # no line of underscores in a quote
        for s in x["sources"]:
            assert not re.search(r"_{5,}", s["quote"]), (key, s["quote"])
            assert 0 <= s["page"] < rep["pages"]
        # a number on the card is a number on its pages
        if x["status"] == ANSWERED and key in ("contract_time", "ld",
                                               "bid_bond"):
            flat = " ".join(" ".join(t.split()) for t in (
                s["quote"] for s in x["sources"]))
            for n in re.findall(r"\d[\d,]*", x["value"]):
                assert n in flat, (key, n)
    bidprep.plain(rep)                              # the web gets it whole
    import json
    json.dumps(bidprep.plain(rep))


# ---- the traps, one at a time (page text only) ------------------------------
def _facts(*pages):
    return bidfacts.facts(list(pages))["facts"]


def test_spelled_out_days():
    f = _facts("AGREEMENT\nThe Contractor shall substantially complete the "
               "Work within one hundred eighty (180) consecutive calendar "
               "days after the date of the Notice to Proceed.")
    assert f["contract_time"]["answer"] == ("180 consecutive calendar days "
                                            "from Notice to Proceed.")
    f = _facts("AGREEMENT\nThe Work shall be completed within ninety "
               "calendar days.")
    assert f["contract_time"]["value"] == "90 calendar days"


def test_template_placeholders_are_blanks():
    for blank in ("[Bidder inserts number]", "[number]", "________"):
        f = _facts("BID FORM\nBidder agrees that the Work will be "
                   f"substantially complete within {blank} calendar days "
                   "after the Contract Times commence to run.")
        assert f["contract_time"]["status"] == BLANK, blank
        assert "You fill in" in f["contract_time"]["answer"]


def test_days_that_are_not_the_time_to_build():
    f = _facts("INSTRUCTIONS TO BIDDERS\nBids shall remain open for 60 days "
               "after the bid opening. The successful Bidder shall execute "
               "the Agreement within 10 days after the Notice of Award. The "
               "Contractor warrants the Work for 365 days after Substantial "
               "Completion. Complete the punch list within 30 days.")
    assert f["contract_time"]["status"] in (MISSING, CHECK)
    assert f["contract_time"]["value"] == ""


def test_two_different_times_need_a_check():
    f = _facts("BID FORM\nThe Work will be substantially complete within "
               "180 calendar days.",
               "AGREEMENT\nThe Work will be substantially complete within "
               "210 calendar days.")
    t = f["contract_time"]
    assert t["status"] == CHECK and t["value"] == ""
    assert "180" in t["answer"] and "210" in t["answer"]


def test_wage_act_alone_is_not_the_damages():
    f = _facts("GENERAL CONDITIONS\nLiquidated damages shall be computed "
               "with respect to each individual laborer or mechanic in the "
               "sum of $10 for each calendar day on which such individual "
               "was required to work in excess of the standard workweek.")
    assert f["ld"]["status"] != ANSWERED and f["ld"]["value"] == ""


def test_blank_damages_need_a_check():
    f = _facts("AGREEMENT\nLiquidated damages: Contractor shall pay Owner "
               "$________ for each day that expires after the time "
               "specified for Substantial Completion.")
    assert f["ld"]["status"] == CHECK and "blank" in f["ld"]["answer"]


def test_addendum_changes_the_damages():
    f = _facts("AGREEMENT\nLiquidated damages: Contractor shall pay Owner "
               "$500 for each day that expires after the time specified for "
               "Substantial Completion.",
               "ADDENDUM NO. 2\nAgreement, liquidated damages: Contractor "
               "shall pay Owner $750 for each day that expires after the "
               "time specified for Substantial Completion.")
    ld = f["ld"]
    assert ld["status"] == ANSWERED and ld["value"] == "$750 per day"
    assert ld["changed"] == {"by": "Addendum 2", "was": "$500 per day"}
    assert ld["answer"] == "$750 per day."        # the card says the rest


def test_no_bid_security_required():
    f = _facts("INSTRUCTIONS TO BIDDERS\nBid security is not required for "
               "this Project.")
    assert f["bid_bond"]["answer"] == "No bid security is required."


def test_performance_bond_percent_is_not_the_bid_security():
    f = _facts("INSTRUCTIONS TO BIDDERS\nA Bid bond is required. The "
               "successful Bidder shall furnish a performance bond in the "
               "amount of 100 percent of the Contract Price.")
    assert f["bid_bond"]["value"] == ""
    assert f["bid_bond"]["status"] == CHECK


def test_retainage_never_the_share_that_is_paid():
    f = _facts("AGREEMENT\nProgress payments will be made in an amount "
               "equal to 90 percent of Work completed.")
    assert f["retainage"]["value"] == ""
    f = _facts("AGREEMENT\nThe Owner shall retain five percent (5%) of each "
               "progress payment as retainage.")
    assert f["retainage"]["answer"] == "5%."


def test_bid_date_not_the_question_deadline():
    f = _facts("ADVERTISEMENT FOR BIDS\nQuestions must be received by March "
               "3, 2027. Addenda will be issued by March 5, 2027.")
    assert f["bid_date"]["status"] == MISSING


def test_mandatory_prebid():
    f = _facts("INVITATION TO BID\nA mandatory pre-bid meeting will be held "
               "on April 6, 2027 at 10:00 a.m. at the project site.")
    assert f["prebid"]["answer"] == "Mandatory, 10:00 AM, April 6, 2027."


def test_the_words_alone_are_not_a_unit_price_schedule():
    f = _facts("GENERAL CONDITIONS\nUnit Price Work: where the Contract "
               "Documents provide that part of the Work is Unit Price Work, "
               "the Contract Price includes the unit prices.")
    assert not f["unit_prices"]["answer"].startswith("Yes")


def test_pages_that_could_not_be_read_are_not_not_in_the_book():
    rep = bidprep.read_pages([], [], [], [], expected=3)
    for x in rep["facts"]["facts"].values():
        assert x["status"] != MISSING
        assert x["answer"].startswith("Not read")


# ---- which fact a question is about (both wordings) --------------------------
@pytest.mark.parametrize("q,key", [
    ("What is the contract duration?", "contract_time"),
    ("How many days do we have to finish?", "contract_time"),
    ("how long do we have to build it", "contract_time"),
    ("when does the job have to be done", "contract_time"),
    ("What are the liquidated damages?", "ld"),
    ("what's the penalty per day if we're late", "ld"),
    ("LDs?", "ld"),
    ("Is a bid bond required?", "bid_bond"),
    ("how much is the bid security", "bid_bond"),
    ("When are bids due?", "bid_date"),
    ("where do we turn in the bid", "bid_date"),
    ("what time is the bid opening", "bid_date"),
    ("Is there a pre-bid meeting?", "prebid"),
    ("is the site visit mandatory", "prebid"),
    ("What is the retainage?", "retainage"),
    ("how much do they hold back", "retainage"),
    ("What insurance do we need?", "insurance"),
    ("what are the liability limits", "insurance"),
    ("Who carries builder's risk?", "builders_risk"),
    ("Are there any allowances?", "allowances"),
    ("how many alternates", "alternates"),
    ("Are there unit prices?", "unit_prices"),
    ("which forms go in with the bid", "bid_forms"),
])
def test_question_to_fact(q, key):
    assert bidfacts.for_question(q) == key


@pytest.mark.parametrize("q", [
    "What paint is specified for the doors?",
    "concrete strength for the slab",
    "who is the architect",
    "how many days to cure the concrete",
    "what is the warranty on the roof",
])
def test_other_questions_are_not_facts(q):
    assert bidfacts.for_question(q) is None


def test_spoken_is_the_answer_never_a_passage(ejcdc):
    _rep, f, at = ejcdc
    assert bidfacts.spoken(f["ld"]) == (
        f"Liquidated damages: $1,000 per day. Page {at['ld']}.")
    assert bidfacts.spoken(f["allowances"]).startswith(
        "Allowances: not in this book.")


# ---- Ask the Project gives the answer Bid Prep gives ------------------------
def _ask(q, make):
    from app import askproject as ap
    d, _at = make()
    rep = bidprep.read(d)
    chunks = ap.sources(d, None, "Book.pdf")
    return ap.answer(q, chunks, use_ai=False,
                     facts=rep["facts"]["facts"]), rep["facts"]["facts"]


@pytest.mark.parametrize("make,q,key", [
    (books.aia_book, "What is the contract duration?", "contract_time"),
    (books.aia_book, "How many days do we have to finish?", "contract_time"),
    (books.aia_book, "What are the liquidated damages?", "ld"),
    (books.aia_book, "Is a bid bond required?", "bid_bond"),
    (books.aia_book, "When are bids due?", "bid_date"),
    (books.ejcdc_book, "How many days do we have to finish?",
     "contract_time"),
    (books.ejcdc_book, "what's the penalty per day if we're late", "ld"),
    (books.ejcdc_book, "how much do they hold back", "retainage"),
    (books.ejcdc_book, "Is there a pre-bid meeting?", "prebid"),
    (books.hud_book, "What are the liquidated damages?", "ld"),
    (books.hud_book, "where do we turn in the bid", "bid_date"),
    (books.hud_book, "Are there unit prices?", "unit_prices"),
    (books.template_book, "Is the pre-bid mandatory?", "prebid"),
])
def test_ask_and_bid_prep_give_the_same_answer(make, q, key):
    from app import askproject as ap
    res, facts = _ask(q, make)
    d, f = res["direct"], facts[key]
    assert d["fact"] == key and d["label"] == f["label"]
    assert d["headline"] == f["answer"].rstrip(".")
    assert d["badge"] == bidfacts.BADGE[f["status"]]
    if f["page"] is not None:
        assert d["ref"] == ("page", f["page"])        # the page chip
        assert d["where"] == f"Book.pdf p. {f['page'] + 1}"
        assert d["quote"] == f["quote"]
    else:
        assert d["ref"] is None and d["detail"] == f["where"]
    line = ap.direct_text(d)
    assert line.startswith(f["label"] + ": " + f["answer"].rstrip("."))


def test_ask_never_gives_the_forfeit_or_the_hold_period():
    res, _f = _ask("What are the liquidated damages?", books.aia_book)
    d = res["direct"]
    assert d["kind"] == "check" and "5%" not in d["headline"]
    assert "Agreement, which is not in this book" in d["detail"]
    res, _f = _ask("When are bids due?", books.aia_book)
    d = res["direct"]
    assert d["kind"] == "missing" and d["headline"] == "Not in this book"
    assert "60" not in d["headline"] and "Invitation to Bid" in d["detail"]


def test_ask_how_many_days_is_never_the_curing_days():
    res, _f = _ask("How many days do we have to finish?", books.ejcdc_book)
    assert res["direct"]["headline"].startswith("370 days")
    assert "Cure concrete" not in res["direct"]["quote"]


def test_ask_two_facts_in_one_question():
    res, f = _ask("Are there alternates or allowances?", books.aia_book)
    d = res["direct"]
    assert d["fact"] == "alternates"
    assert [m["fact"] for m in d["more"] if m["kind"] != "also"] == [
        "allowances"]
    assert d["more"][0]["value"] == "Allowances: " + f["allowances"]["answer"]


def test_ask_not_found_instead_of_passages_that_share_a_word():
    from app import askproject as ap
    res, _f = _ask("Where is the helicopter landing pad?", books.ejcdc_book)
    assert res["hits"] == [] and res["direct"] is None
    assert res["answer"] == ap.NOT_FOUND == "Not found in these documents."
    # a real match still comes back
    res, _f = _ask("standby generator", books.ejcdc_book)
    assert res["hits"] and "standby generator" in res["hits"][0]["text"]


def test_ai_text_with_a_number_not_in_the_quote_is_dropped():
    from app import askproject as ap
    d, _at = books.ejcdc_book()
    facts = bidprep.read(d)["facts"]["facts"]
    chunks = ap.sources(d, None, "Book.pdf")
    q = "What are the liquidated damages?"
    good = ap.answer(q, chunks, ask=lambda p: "It is $1,000 for each day "
                     "[1].", facts=facts)
    assert good["ai"] and "$1,000" in good["answer"]
    bad = ap.answer(q, chunks, ask=lambda p: "It is $1,500 per day [1].",
                    facts=facts)
    assert not bad["ai"] and bad["answer"] == ""
    assert bad["direct"]["headline"] == "$1,000 per day"


def test_question_set_report_shows_answer_page_badge():
    from app import askproject as ap, askroutines as ar
    d, at = books.ejcdc_book()
    facts = bidprep.read(d)["facts"]["facts"]
    chunks = ap.sources(d, None, "Book.pdf")
    res = ar.run(ar.BUILT_IN["Bid day check"], chunks, use_ai=False,
                 facts=facts)
    text = ar.report_text("Bid day check", res)
    assert (f"   $1,000 per day. · Book.pdf p. {at['ld']} · Answered"
            in text)
    assert "   Allowances: None listed in this book. · Not in this book" \
        in text
    c = ar.counts(res)
    assert c["answered"] >= 7 and sum(c.values()) == len(res)
    assert "found something" not in text
    # read aloud: the answer sentence, never a raw passage
    said = ar.spoken(res[3])
    assert said == f"Liquidated damages, $1,000 per day (Book.pdf p. " \
                   f"{at['ld']})."


# ---- round 8: what the real books got wrong (made-up twins of the pages) ----
def test_alternates_listed_on_a_unit_price_bid_form():
    # item, quantity, unit, words, blanks - under "Additive Alternate Bid
    # Items" at the foot of the schedule
    f = _facts(
        "BID FORM - UNIT PRICE\n00311-4\nRiver Road Force Main\n"
        "1.\n239\nLF\n6\" PVC Force Main\n________\n________\n$______\n"
        "$______\n2.\n20\nLF\n6\" Gravity Sewer\n________\n________\n"
        "$______\n$______\n3.\n1\nEA\n4\" Cap\n________\n________\n$______\n"
        "$______\n4.\n2\nEA\n6\" Plug Valve\n________\n________\n"
        "$______\n$______\n5.\n30\nLF\nAsphalt Drive\n________\n"
        "________\n$______\n$______\nTOTAL OF BID: $__________\n"
        "Additive Alternate Bid Items\nThe following bid items will be "
        "utilized at the discretion of the Owner. These costs SHOULD NOT "
        "be included as part of the total Base Bid.\n"
        "1.\n1\nLS\nElm St. Pump Station\nWetwell Lining\n_________\n"
        "_________\n$_____\n$_____\n2.\n1\nLS\nElm St. Pump Station\n"
        "Polymer Wetwell\n_________\n_________\n$_____\n$_____\n"
        "3.\n1\nLS\nOak St. Pump\nStation Wetwell Lining\n_________\n"
        "_________\n$_____\n$_____\nTOTAL OF ALTERNATES: $__________")
    a = f["alternates"]
    assert a["status"] == ANSWERED and a["value"] == "3 alternates"
    assert a["answer"].startswith("3 additive alternates: 1: Elm St. Pump "
                                  "Station Wetwell Lining")
    assert a["page"] == 0
    assert f["unit_prices"]["status"] == ANSWERED
    assert f["unit_prices"]["answer"].startswith("Yes")


def test_alternates_as_headings_on_the_bid_form():
    f = _facts(
        "SECTION 00300\nBID FORM\nBID SCHEDULE\nTotal Lump Sum Base Bid\n"
        "$ ____________\nDEDUCTIVE ALTERNATES\nThe award shall be "
        "determined using the Total Amount Base Bid in combination with "
        "either Deductive Alternate No. 1 or Deductive Alternate No. 2 as "
        "chosen by the OWNER.",
        "SECTION 00300\nBID FORM\n \nDEDUCTIVE ALTERNATE NO. 1 \n(Required) "
        "\n1. \nRemove the following work:  All labor necessary for the "
        "demolition of drying beds #2 and #3 pertaining to Deductive \n"
        "Alternate No. 1 as specified. \n \nDeduct Amount $ ____________ \n"
        " \nDEDUCTIVE  ALTERNATE NO. 2 \n(Required) \n1. \nAll work "
        "included in Deductive Alternate No. 1 plus the following: Remove "
        "the new digesters. \n \nDeduct Amount $ ____________ \n")
    a = f["alternates"]
    assert a["status"] == ANSWERED
    assert a["answer"].startswith("2 deductive alternates")
    assert a["page"] == 1
    texts = [s["value"] for s in a["sources"]]
    assert any("drying beds" in x for x in texts)
    assert any("digesters" in x for x in texts)
    # the sentence that wrapped ("...Deductive / Alternate No. 1 as
    # specified") is not a third heading
    assert len(a["sources"]) == 2


def test_no_alternates_is_still_none():
    f = _facts("BID FORM\nBase Bid: $________\nNo alternates are "
               "requested for this project. The Owner may consider an "
               "alternate method of shoring.")
    assert f["alternates"]["status"] == MISSING


def test_blank_on_the_bid_form_beats_day_counts_elsewhere():
    f = _facts(
        "BID FORM\n1.5 The undersigned Bidder agrees to commence work on "
        "the date of the Notice to Proceed and shall fully complete the "
        "Work within ________ (Bidder to insert) calendar days.",
        "SECTION 01 77 00 CLOSEOUT PROCEDURES\nSubmit a written request "
        "for inspection a minimum of 5 days before the date the Work will "
        "be completed.",
        "SECTION 01 79 00 DEMONSTRATION AND TRAINING\nSchedule training "
        "at least 10 days before Substantial Completion of the Work.")
    t = f["contract_time"]
    assert t["status"] == BLANK and t["page"] == 0
    assert "You fill in" in t["answer"]


def test_the_agreements_time_is_not_buried_in_other_day_counts():
    f = _facts(
        "AGREEMENT\n4.03 The Work will be substantially complete within "
        "170 days after the date when the Contract Times commence to run, "
        "and completed and ready for final payment within 180 days after "
        "the date when the Contract Times commence to run.",
        "GENERAL CONDITIONS\nContractor shall submit the schedule within "
        "15 days after the stated scheduled date of completion of each "
        "activity. Engineer will review within 30 days after completion "
        "of the submittal. Complete corrective work within 14 days.")
    t = f["contract_time"]
    assert t["status"] == ANSWERED
    assert t["answer"].startswith("170 days to Substantial Completion, "
                                  "180 days to final completion")
    assert {s["page"] for s in t["sources"]} == {0}


def test_bid_security_not_the_two_percent_of_a_revised_bid():
    f = _facts(
        "INVITATION FOR BIDS\nEach Bid must be accompanied by a Bid Bond "
        "in an amount of five percent (5%) of the total Bid.",
        "INSTRUCTIONS TO BIDDERS\nBid security shall be a bid bond in the "
        "amount of 5% of the Bid.",
        "INSTRUCTIONS TO BIDDERS\nRevised Bids which result in an increase "
        "in excess of two percent (2%) of the original Bid must have the "
        "Bid guaranty adjusted accordingly.")
    b = f["bid_bond"]
    assert b["status"] == ANSWERED and b["value"] == "5%"


def test_retainage_not_the_states_tax_withholding():
    f = _facts(
        "AGREEMENT\nProgress payments: the Owner shall retain ten percent "
        "(10%) of each progress payment as retainage until the Work is "
        "complete.",
        "SUPPLEMENTARY CONDITIONS\nThe State Tax Commission requires the "
        "Owner to withhold 2% of each payment to a nonresident contractor, "
        "over and above the retainage.",
        "SPECIAL PROVISIONS\nWithholding on payments to nonresident "
        "taxpayers: the Owner shall withhold 7% of payments to "
        "corporations and 5% to individuals.")
    r = f["retainage"]
    assert r["status"] == ANSWERED and r["value"] == "10%", r["answer"]


def test_builders_risk_named_a_paragraph_before_the_words():
    f = _facts(
        "GENERAL CONDITIONS\nProperty Insurance: 5.6. Unless otherwise "
        "provided in the Supplementary Conditions, CONTRACTOR shall "
        "purchase and maintain property insurance upon the Work at the "
        "site in the amount of the full replacement cost thereof. This "
        "insurance shall: 5.6.1. include the interests of OWNER and "
        "CONTRACTOR; 5.6.2. be written on a Builder's Risk \"all-risk\" "
        "policy form.",
        "SUPPLEMENTARY CONDITIONS\nAutomobile Liability: $500,000. "
        "Builder's Risk or All Risk Insurance: Full Contract Value of the "
        "insurable portions of the Work Flood Insurance: as required.")
    b = f["builders_risk"]
    assert b["status"] == ANSWERED and b["value"] == "Contractor"
    assert "full Contract Value of the insurable portions of the Work" in \
        b["answer"]


def test_unit_price_schedule_past_the_first_page_of_the_form():
    f = _facts(
        "BID FORM\nARTICLE 3 - BASIS OF BID\n3.01 Lump Sum Bids: Bidder "
        "will complete the Work for the following lump sum price, "
        "together with any Unit Prices indicated in Paragraph 3.02: "
        "$__________",
        "3.02 Unit Price Bids\nBidder will perform the following Work at "
        "the indicated unit prices:\nItem No. Description Unit Estimated "
        "Quantity Bid Unit Price Bid Amount\n1 Mobilization LS 1 $ $\n"
        "2 Silt fence LF 400 $ $\n3 Rock excavation CY 50 $ $\n"
        "4 Topsoil SY 900 $ $\nTotal of All Unit Price Bid Items $")
    u = f["unit_prices"]
    assert u["status"] == ANSWERED and u["answer"].startswith("Yes"), \
        u["answer"]
