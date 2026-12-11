"""Bid Prep (Dec 8, Roger): bid forms, insurance, liquidated damages,
builder's risk, allowances, alternates and unit prices found in a spec
book with their pages; the table of contents made clickable; scans and
addenda said plainly."""
import json
import os
import sys

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import bidprep                                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def spec_book():
    d = fitz.open()
    def page(lines, start=72, size=10, x=72):
        p = d.new_page(width=612, height=792)
        y = start
        for ln in lines:
            if isinstance(ln, tuple):
                for xx, t in ln:
                    p.insert_text((xx, y), t, fontsize=size)
            else:
                p.insert_text((x, y), ln, fontsize=size)
            y += size + 6
        return p
    page(["PROJECT MANUAL", "NEW MIDDLE SCHOOL", "Bid Set"], 300, 20)
    secs = [("00 11 13","INVITATION TO BID"),("00 21 13","INSTRUCTIONS TO BIDDERS"),("00 41 13","BID FORM"),
            ("00 43 13","BID SECURITY FORM"),("00 45 19","NON-COLLUSION AFFIDAVIT"),("00 52 13","AGREEMENT FORM"),
            ("00 72 00","GENERAL CONDITIONS"),("00 73 16","INSURANCE REQUIREMENTS"),("01 21 00","ALLOWANCES"),
            ("01 22 00","UNIT PRICES"),("01 23 00","ALTERNATES"),("03 30 00","CAST-IN-PLACE CONCRETE"),
            ("09 91 23","INTERIOR PAINTING"),("22 11 16","DOMESTIC WATER PIPING")]
    toc = ["TABLE OF CONTENTS", "DIVISION 00 - PROCUREMENT AND CONTRACTING REQUIREMENTS"]
    rows=[]
    for n,t in secs:
        rows.append(((72, n), (150, t + " " + "."*30), (520, "1")))
    page(toc + rows[:9])
    page(["TABLE OF CONTENTS (continued)", "DIVISION 01 - GENERAL REQUIREMENTS"] + rows[9:] + [((72,"26 05 19"),(150,"LOW-VOLTAGE CONDUCTORS ......."),(520,"1"))])
    body = {
     "00 11 13": ["Sealed bids will be received until 2:00 PM.", "The Work consists of a new middle school.",
                  "Liquidated damages will be assessed as stated in the Agreement.", "A mandatory pre-bid meeting will be held."],
     "00 21 13": ["Bids shall be submitted on the Bid Form provided.", "Alternates will be accepted in the order listed."],
     "00 41 13": ["BIDDER: ____________________", "BASE BID: $____________________",
                  "ALTERNATES:", "Add Alternate No. 1 - Provide metal roof in lieu of membrane roof. $________",
                  "Deduct Alternate No. 2 - Delete site lighting. $________",
                  "UNIT PRICES:", "Unit Price No. 1 - Rock excavation, per cubic yard. $________",
                  "Unit Price No. 2 - Unsuitable soil removal and replacement, per cubic yard. $________",
                  "The Base Bid includes the allowances listed in Section 01 21 00.", "Signature: ______________"],
     "00 43 13": ["Bid bond in the amount of 5 percent of the bid.", "Surety: _____________"],
     "00 45 19": ["The undersigned bidder states the bid is not collusive.", "Signature ____________"],
     "00 52 13": ["Substantial Completion within 300 calendar days.",
                  "Owner and Contractor agree that liquidated damages shall be",
                  "assessed in the amount of $1,500.00 per calendar day for each day",
                  "the Work is not substantially complete."],
     "00 72 00": ["ARTICLE 10 PROTECTION OF PERSONS AND PROPERTY", "10.1 Safety precautions.",
                  "ARTICLE 11 INSURANCE AND BONDS", "11.1 Contractor's liability insurance per Section 00 73 16.",
                  "11.2 The Owner shall purchase and maintain builder's risk insurance on a",
                  "special causes of loss form. The deductible shall not exceed $10,000 per occurrence.",
                  "ARTICLE 12 UNCOVERING AND CORRECTION OF WORK"],
     "00 73 16": ["Commercial General Liability: $1,000,000 each occurrence; $2,000,000 general aggregate.",
                  "Umbrella liability $5,000,000.", "Workers' compensation: statutory.",
                  "Certificates of insurance shall name the Owner as additional insured."],
     "01 21 00": ["PART 1 - GENERAL", "1.1 SCHEDULE OF ALLOWANCES",
                  "A. Allowance No. 1: Include the sum of $25,000 for signage.",
                  "B. Allowance No. 2: Include $50,000 for owner contingency.", "END OF SECTION"],
     "01 22 00": ["PART 1 - GENERAL", "1.4 SCHEDULE OF UNIT PRICES",
                  "A. Unit Price No. 1: Rock excavation. Unit of measure: cubic yard.",
                  "B. Unit Price No. 2: Unsuitable soil removal. Unit of measure: cubic yard."],
     "01 23 00": ["PART 1 - GENERAL", "1.4 SCHEDULE OF ALTERNATES",
                  "A. Alternate No. 1: Metal roof. Base Bid: membrane roof.",
                  "B. Alternate No. 2: Delete site lighting."],
     "03 30 00": ["PART 1 - GENERAL", "1.2 RELATED SECTIONS", "A. Section 01 22 00 Unit Prices for rock excavation.", "PART 2 - PRODUCTS"],
     "09 91 23": ["PART 1 - GENERAL", "A. Paint per schedule."],
     "22 11 16": ["PART 1 - GENERAL", "A. Copper pipe."],
    }
    for n,t in secs:
        page([f"SECTION {n} - {t}"] + body[n] + ["", f"END OF SECTION {n}"])
        if n == "03 30 00":
            page(["PART 3 - EXECUTION", "3.1 Place concrete."])
    # a scanned page: an image only
    p = d.new_page(width=612, height=792)
    pm = fitz.Pixmap(fitz.csRGB, fitz.IRect(0,0,50,50), 0); pm.clear_with(200)
    p.insert_image(fitz.Rect(72,72,500,700), pixmap=pm)
    page(["ADDENDUM NO. 1", "Item 1: Liquidated damages are revised to $2,000.00 per calendar day.",
          "Item 2: Add Alternate No. 3 - Provide emergency generator."])
    return d


def _item(rep, key):
    return next(i for i in rep["items"] if i["key"] == key)


def _texts(it):
    return [v["text"] for v in it["values"]]


@pytest.fixture(scope="module")
def rep():
    return bidprep.read(spec_book())


def test_every_item_found_with_its_pages(rep):
    assert [i["key"] for i in rep["items"]] == [k for k, _l in bidprep.ITEMS]
    bf = _item(rep, "bid_forms")
    assert bf["status"] == bidprep.FOUND
    assert [(s["number"], s["start"]) for s in bf["sections"]] == [
        ("00 41 13", 5), ("00 43 13", 6), ("00 45 19", 7)]
    ins = _item(rep, "insurance")
    assert ("00 73 16", 10) in [(s["number"], s["start"])
                                for s in ins["sections"]]
    assert any(s["title"].startswith("Insurance article - 00 72 00")
               for s in ins["sections"])
    assert "Commercial General Liability: $1,000,000 each occurrence" in _texts(ins)
    assert "Commercial General Liability: $2,000,000 general aggregate" in _texts(ins)
    # the builder's risk deductible is not an insurance limit
    assert not any("10,000" in t for t in _texts(ins))
    ld = _item(rep, "ld")
    assert [(v["text"], v["page"]) for v in ld["values"]] == [
        ("$1,500.00 per calendar day", 8), ("$2,000.00 per calendar day", 19)]
    br = _item(rep, "builders_risk")
    assert "Owner provides builder's risk" in _texts(br)
    assert "Deductible $10,000" in _texts(br)
    al = _item(rep, "allowances")
    assert al["sections"][0]["number"] == "01 21 00"
    assert any(t.startswith("Allowance 1:") and "$25,000" in t
               for t in _texts(al))
    alt = _item(rep, "alternates")
    assert alt["sections"][0]["number"] == "01 23 00"
    assert "Alternate 1: Metal roof" in _texts(alt)
    assert "Alternate 2: Delete site lighting" in _texts(alt)
    up = _item(rep, "unit_prices")
    assert up["sections"][0]["number"] == "01 22 00"
    assert "Unit Price 1: Rock excavation" in _texts(up)


def test_addendum_named_on_its_hits(rep):
    assert rep["addenda"] == [{"label": "Addendum 1", "start": 19,
                               "end": 19}]
    ld = _item(rep, "ld")
    assert ld["values"][1]["where"] == "Addendum 1"
    # an addendum's alternate isn't hidden behind the book's numbering
    alt = _item(rep, "alternates")
    a3 = [v for v in alt["values"] if v["text"].startswith("Add Alternate 3")]
    assert a3 and a3[0]["where"] == "Addendum 1"


def test_scanned_page_said_plainly(rep):
    assert rep["no_text"] == [18]
    assert "1 of 20 pages have no text" in rep["warning"]
    assert "page 19" in rep["warning"]


def test_not_found_is_red_not_silent():
    d = fitz.open()
    d.new_page().insert_text((72, 72), "SECTION 09 91 23 - PAINTING")
    d.new_page().insert_text((72, 72), "Paint walls.")
    r = bidprep.read(d)
    assert all(i["status"] == bidprep.NOT_FOUND for i in r["items"])
    assert all(i["summary"].startswith("NOT FOUND") for i in r["items"])
    assert not r["warning"]
    t = bidprep.text(r)
    # the text leads with the twelve bid facts, each with its badge
    assert t.count("(Not in this book)") == 12 and "NOT FOUND" not in t
    # a book that is all scans: nothing was read, and it says so
    s = fitz.open()
    pm = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 20, 20), 0)
    s.new_page().insert_image(fitz.Rect(72, 72, 400, 400), pixmap=pm)
    r = bidprep.read(s)
    assert "None of this PDF's pages has text" in r["warning"]
    assert "scanned page(s) weren't read" in r["items"][0]["summary"]


def test_mentioned_only_is_not_found_and_not_certain():
    d = fitz.open()
    d.new_page().insert_text((72, 72), "Builder's risk insurance as "
                             "required by the Owner.")
    d.new_page().insert_text((72, 72), "Liquidated damages may apply.")
    r = bidprep.read(d)
    assert _item(r, "builders_risk")["status"] == bidprep.MENTIONED
    ld = _item(r, "ld")
    assert ld["status"] == bidprep.MENTIONED
    assert [m["page"] for m in ld["mentions"]] == [1]


def test_overtime_penalty_is_not_the_ld():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 72), "Liquidated damages: $10 per day for each "
                  "laborer or mechanic in violation of overtime.")
    assert _item(bidprep.read(d), "ld")["values"] == []


def test_toc_rows_and_links(rep):
    toc = rep["toc"]
    assert toc["pages"] == [1, 2]
    by = {e["number"]: e for e in toc["entries"]}
    assert by["03 30 00"]["target"] == 14
    assert by["00 41 13"]["target"] == 5
    assert by["03 30 00"]["title"] == "CAST-IN-PLACE CONCRETE"
    assert [e["number"] for e in toc["unlinked"]] == ["26 05 19"]
    d = spec_book()
    got = bidprep.toc_links(d)
    assert got["added"] == 14 and len(got["unlinked"]) == 1
    links = [ln for p in (1, 2) for ln in d[p].get_links()]
    assert len(links) == 14
    assert {ln["page"] for ln in links} >= {5, 14, 17}
    # again: the links are replaced, not doubled
    assert bidprep.toc_links(d)["added"] == 14
    assert sum(len(d[p].get_links()) for p in (1, 2)) == 14
    # kept when the PDF is saved
    d2 = fitz.open("pdf", d.tobytes())
    assert sum(len(d2[p].get_links()) for p in (1, 2)) == 14
    assert bidprep.remove_toc_links(d2) == 14
    assert sum(len(d2[p].get_links()) for p in (1, 2)) == 0


def test_toc_five_digit_and_footer_target():
    """A 1995-numbered contents (03300) finds 03 30 00; a section whose
    heading is an image is found by its footer "04 20 00 - 1"."""
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 60), "TABLE OF CONTENTS")
    rows = [("01010", "SUMMARY OF WORK"), ("03300", "CAST-IN-PLACE CONCRETE"),
            ("04200", "UNIT MASONRY"), ("05120", "STRUCTURAL STEEL"),
            ("09900", "PAINTING")]
    for k, (n, t) in enumerate(rows):
        p.insert_text((72, 100 + 18 * k), n, fontsize=10)
        p.insert_text((140, 100 + 18 * k), t, fontsize=10)
    for n, t in rows:
        q = d.new_page()
        if n == "04200":
            q.insert_text((72, 700), "UNIT MASONRY 04 20 00 - 1", fontsize=8)
            q.insert_text((72, 300), "Lay brick.")
            continue
        q.insert_text((72, 72), f"SECTION {n} - {t}")
        q.insert_text((72, 100), "PART 1 - GENERAL")
    r = bidprep.read(d)
    by = {e["number"]: e for e in r["toc"]["entries"]}
    assert by["03 30 00"]["target"] == 2
    assert by["04 20 00"]["target"] == 3 and by["04 20 00"]["how"] == "footer"
    assert not r["toc"]["unlinked"]


def test_related_sections_list_is_not_a_toc():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 72), "SECTION 03 30 00 - CAST-IN-PLACE CONCRETE")
    p.insert_text((72, 90), "PART 1 - GENERAL")
    y = 110
    for k in range(30):
        p.insert_text((72, y), f"A. Paragraph {k} of the concrete work that "
                      "goes on and on.", fontsize=8)
        y += 11
    for n in ("03 10 00", "03 20 00", "03 35 00", "07 92 00", "31 20 00"):
        p.insert_text((72, y), f"{n} Related work", fontsize=8)
        y += 11
    assert bidprep.read(d)["toc"]["pages"] == []


def test_packet_pdf(rep, tmp_path):
    d = spec_book()
    path = bidprep.packet_pdf(d, rep, str(tmp_path / "bp.pdf"), "School")
    out = fitz.open(path)
    first = out[0].get_text()
    assert "BID PREP SUMMARY" in first and "School" in first
    assert "Liquidated damages" in out[0].get_text() + out[1].get_text()
    toc = out.get_toc()
    assert toc[0][1] == "Bid Prep summary"
    marks = [t[1] for t in toc if t[0] == 1]
    assert marks[1] == "The answers"
    # the pages of each answered fact follow, bookmarked by its name
    assert marks[2:] == ["Contract time", "Liquidated damages",
                         "Pre-bid meeting", "Bid security", "Insurance",
                         "Builder's risk", "Allowances", "Alternates",
                         "Unit prices", "Bid forms"]
    # the cover is one page: the table of the twelve, with their badges
    for word in ("AT A GLANCE", "ITEM", "ANSWER", "STATUS", "Retainage",
                 "Not in this book", "$2,000 per day"):
        assert word in first, word
    assert "Summary page 1 of" in first
    assert "$1,500.00" in out.get_text() if hasattr(out, "get_text") else \
        any("$1,500.00" in pg.get_text() for pg in out)


def test_web_calls(tmp_path):
    from app import webapi
    src = tmp_path / "job.pdf"
    spec_book().save(str(src))
    got = json.loads(webapi.call("bidprep_read", json.dumps(
        {"path": str(src)})))
    assert got["ok"], got
    assert [i["status"] for i in got["items"]] == [bidprep.FOUND] * 7
    assert got["rows"] and got["toc"]["pages"] == [1, 2]
    out = tmp_path / "next.pdf"
    got = json.loads(webapi.call("bidprep_toc", json.dumps(
        {"path": str(src), "out": str(out)})))
    assert got["ok"] and got["added"] == 14
    d = fitz.open(str(out))
    assert sum(len(d[p].get_links()) for p in (1, 2)) == 14
    got = json.loads(webapi.call("bidprep_untoc", json.dumps(
        {"path": str(out), "out": str(tmp_path / "n2.pdf")})))
    assert got["ok"] and got["removed"] == 14
    got = json.loads(webapi.call("bidprep_packet", json.dumps(
        {"path": str(src), "out": str(tmp_path / "p.pdf"),
         "project": "School"})))
    assert got["ok"] and fitz.open(got["out"]).page_count > 1


def test_web_wiring():
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read().split()
    for m in ("app.bidprep", "app.specs", "app.specrisk", "app.bidform_xl",
              "app.csi"):
        assert m in mods
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_web_app
    assert "web-bidprep.js" in build_web_app.SCRIPTS
    js = open(os.path.join(ROOT, "web_app", "web-bidprep.js"),
              encoding="utf-8").read()
    from app import webapi
    for name in ("bidprep_read", "bidprep_toc", "bidprep_untoc",
                 "bidprep_packet"):
        assert f'"{name}"' in js and name in webapi.CALLS
    # the iPhone's More tools sheet and the iPad's >> menu carry it
    phone = open(os.path.join(ROOT, "web_app", "web-phone.js"),
                 encoding="utf-8").read()
    assert '"qsWebBidPrep"' in phone and "qsWebBidPrep: SVG(" in phone
    assert "qsBidPrepMenu" in js and "secondaryToolbarButtonContainer" in js


# ---- the desktop window ----------------------------------------------------------
from test_gui import win, qapp                               # noqa: E402,F401


def test_desktop_window(qapp, win, tmp_path):
    from app import bidfacts
    p = tmp_path / "manual.pdf"
    spec_book().save(str(p))
    win.open_path(str(p))
    dlg = win.bid_prep(show=False)
    # a card for each fact the book answers, in order; the rest folded
    assert list(dlg.cards) == [
        "contract_time", "ld", "prebid", "bid_bond", "insurance",
        "builders_risk", "allowances", "alternates", "unit_prices",
        "bid_forms"]
    ld = dlg.cards["ld"]
    assert ld.label.text() == "LIQUIDATED DAMAGES"
    assert ld.badge.text() == "Answered"
    assert ld.answer.text() == "$2,000 per day."
    assert "Changed by Addendum 1" in ld.changed.text()
    assert "$1,500 per day" in ld.changed.text()
    assert [c.page for c in ld.chips][:2] == [19, 8]
    went = []
    win._go_page = went.append
    ld.chips[1].click()                       # one click opens the page
    assert went == [8]
    assert "NOT IN THIS BOOK (2)" in dlg.text()
    assert dlg.fold.line.text() == "Bids due  ·  Retainage"
    assert not dlg.fold.rest.isVisibleTo(dlg.fold)
    assert dlg.fold.flip() and "Invitation to Bid" in dlg.text()
    assert dlg.counts[bidfacts.ANSWERED] == 9
    assert "1 of 20 pages" in dlg.head.text()
    assert dlg.b_ocr.isVisibleTo(dlg)
    assert dlg.summary.text().startswith("Contract time: 300 calendar days.")
    res = dlg.make_toc_links()
    assert res["added"] == 14
    assert sum(len(win._view.doc[i].get_links()) for i in (1, 2)) == 14
    assert dlg.remove_toc_links() == 14
    t = dlg.copy()
    assert t.startswith("BID PREP - manual")
    pk = dlg.packet(str(tmp_path / "packet.pdf"))
    assert fitz.open(pk).page_count > 2
    # on the menus and the Project Analysis tab
    assert win.command("Bid Prep") is not None
    g = win.ribbon.page("Project Analysis").group("Project Analysis")
    assert "Bid Prep…" in {b.defaultAction().text() for b in g.buttons
                           if b.defaultAction() is not None}


@pytest.mark.parametrize("words,want", [
    ("Liquidated damages in the amount of Five Hundred Dollars ($500.00) "
     "per calendar day will be assessed.", "$500.00 per calendar day"),
    ("The Contractor shall pay liquidated damages of $1,000 (one thousand "
     "dollars) for each and every calendar day of delay.",
     "$1,000 (one thousand dollars) per calendar day"),
    ("Owner may withhold $750.00 per day as liquidated damages.",
     "$750.00 per day"),
    ("LIQUIDATED DAMAGES: $2,500 per working day beyond Substantial "
     "Completion.", "$2,500 per working day"),
])
def test_ld_wordings(words, want):
    r = bidprep.read_pages([words], [[(0.1, words)]])
    assert _texts(_item(r, "ld")) == [want]


# ---- Dec 8, second re-test: wordings from real manuals, made up here ----
def _pages(*pages):
    """read_pages from [(y, text), ...] per page (no real book)."""
    lines = [list(p) for p in pages]
    texts = ["\n".join(t for _y, t in p) for p in pages]
    return bidprep.read_pages(texts, lines, None)


def _item(rep, key):
    return next(i for i in rep["items"] if i["key"] == key)


FILL = [(0.5 + i * 0.02, "The Work shall be done as the Contract Documents "
         "say, and every part of it checked.") for i in range(3)]


def test_run_in_and_label_headings_are_own_places():
    rep = _pages(
        [(0.2, "35. STATED ALLOWANCES. The Contractor shall include in the "
          "Contract Sum the allowances stated below.")] + FILL,
        [(0.2, "Cash Allowances: 11.8"), (0.25, "Add the following.")] + FILL,
        [(0.3, "c. Builder's Risk or All Risk Insurance: Full Contract "
          "Value")] + FILL,
        [(0.3, "11. ALTERNATE BIDS. Bidders shall price each alternate on "
          "the Bid Form.")] + FILL)
    al = _item(rep, "allowances")
    assert [(s["start"], s["title"]) for s in al["sections"]] == [
        (0, "35. STATED ALLOWANCES"), (1, "Cash Allowances: 11.8")]
    assert al["status"] == bidprep.FOUND
    br = _item(rep, "builders_risk")
    assert [s["start"] for s in br["sections"]] == [2]
    assert br["status"] == bidprep.FOUND
    alt = _item(rep, "alternates")
    assert [(s["start"], s["title"]) for s in alt["sections"]] == [
        (3, "11. ALTERNATE BIDS")]


def test_change_order_and_award_forms_are_left_out():
    rep = _pages(
        [(0.1, "CHANGE ORDER"), (0.3, "Is proposed change an alternate "
                                "bid? Yes No"),
         (0.35, "Does the change affect insurance requirements or "
                "commercial general liability? Yes No")] + FILL,
        [(0.1, "NOTICE OF INTENT TO AWARD"),
         (0.3, "Your bid including Alternate No. 2 - Roof was accepted.")]
        + FILL,
        [(0.2, "1.3 ALTERNATES"), (0.3, "Alternate No. 1 - Add canopy.")]
        + FILL)
    alt = _item(rep, "alternates")
    assert {m["page"] for m in alt["mentions"]} | \
        {v["page"] for v in alt["values"]} | \
        {s["start"] for s in alt["sections"]} == {2}
    assert not _item(rep, "insurance")["mentions"]


def test_measurement_and_payment_with_no_payment_is_not_a_unit_price():
    rep = _pages(
        [(0.2, "1.4 MEASUREMENT AND PAYMENT"),
         (0.25, "A. No separate payment will be made for this Work.")] + FILL,
        [(0.2, "1.5 MEASUREMENT AND PAYMENT"),
         (0.25, "A. Payment will be made at the unit price bid per linear "
                "foot of pipe.")] + FILL)
    up = _item(rep, "unit_prices")
    assert [s["start"] for s in up["sections"]] == [1]


def test_insurance_amounts_named_by_coverage():
    rep = _pages([(0.2, "SUPPLEMENTAL CONDITIONS - INSURANCE"),
                  (0.3, "Automobile Liability: $1,000,000 combined"),
                  (0.33, "Workers' Compensation: Statutory."),
                  (0.36, "Employer's Liability: $500,000"),
                  (0.39, "Owner's Protective Liability: $2,000,000"),
                  (0.42, "Builder's risk deductible not over $5,000")] + FILL)
    got = {v["text"] for v in _item(rep, "insurance")["values"]}
    assert {"Automobile Liability $1,000,000", "Employer's Liability "
            "$500,000", "Owner's Protective Liability $2,000,000"} <= got
    assert not any("5,000" in v for v in got)


def test_insurance_heading_in_the_instructions_is_not_the_requirement():
    lines = [[(0.2, "ARTICLE 19-BONDS AND INSURANCE")] + FILL,
             [(0.2, "ARTICLE 6-BONDS AND INSURANCE")] + FILL,
             [(0.2, "C. Property Insurance for Substantially Complete "
                    "Facilities: Promptly after Substantial Completion")]
             + FILL]
    part_of = {0: {"title": "Instructions to Bidders for Construction"},
               1: {"title": "General Conditions"},
               2: {"title": "General Conditions"}}
    got = bidprep._headings("insurance", lines, set(), set(), part_of)
    assert [h["start"] for h in got] == [1]


def test_form_bound_in_the_bid_form_goes_in_with_the_bid():
    lines = [[(0.15, "BID FORM"), (0.3, "Bidder: ________"),
              (0.4, "Total Base Bid $ ________")] + FILL,
             [(0.1, "CERTIFICATION OF NONSEGREGATED FACILITIES"),
              (0.3, "The bidder certifies that it does not maintain "
                    "segregated facilities.")] + FILL]
    texts = ["\n".join(t for _y, t in p) for p in lines]
    rep = bidprep.read_pages(texts, lines, None)
    secs = _item(rep, "bid_forms")["sections"]
    assert [(s["start"], s["how"]) for s in secs] == [
        (0, "page heading"), (1, "with bid")]


def _row(y, text):
    return {"y": y, "text": text, "rect": (72, y * 792, 400, y * 792 + 10),
            "first": text}


def test_contents_footer_not_linked_and_cover_linked():
    rows = [[_row(0.4, "PROJECT MANUAL")],
            [_row(0.08, "TABLE OF CONTENTS"), _row(0.15, "Cover Page ..... 1"),
             _row(0.2, "Advertisement for Bids ..... 3"),
             _row(0.25, "Instructions to Bidders ..... 4"),
             _row(0.3, "Bid Form ..... 5"),
             _row(0.35, "Change Order ..... 6"),
             _row(0.4, "Request for Information ..... 7"),
             _row(0.93, "SMITH CONSULTANTS, INC. 2")],
            [_row(0.1, "Advertisement for Bids")],
            [_row(0.1, "INSTRUCTIONS TO BIDDERS")],
            [_row(0.1, "BID FORM")],
            [_row(0.1, "Contract Change Order")],
            [_row(0.1, "SMITH CONSULTANTS, INC."),
             _row(0.15, "REQUEST FOR INFORMATION")]]
    lines = [[(r["y"], r["text"]) for r in rs] for rs in rows]
    texts = ["\n".join(r["text"] for r in rs) for rs in rows]
    rep = bidprep.read_pages(texts, lines, rows)
    got = {e["title"]: e["target"] for e in rep["toc"]["entries"]}
    assert got["Cover Page"] == 0
    assert got["Advertisement for Bids"] == 2
    assert got["Change Order"] == 5
    assert got["Request for Information"] == 6
    assert not any("CONSULTANTS" in t for t in got)


def test_amounts_carry_their_coverage_and_award_sentence():
    rep = _pages(
        [(0.2, "SUPPLEMENTAL GENERAL CONDITIONS - INSURANCE"),
         (0.3, "c. Automobile Liability Insurance:"),
         (0.32, "Bodily Injury and Property Damage"),
         (0.34, "Any One Accident or Loss $1,000,000.00"),
         (0.4, "g. OWNER'S Protective Liability Insurance: The Contractor "
               "shall procure a policy in the name of the Owner."),
         (0.44, "Each Occurrence $2,000,000.00"),
         (0.5, "Employer's Liability Each accident $500,000 Each employee "
               "$500,000")] + FILL,
        [(0.2, "4.  Alternate Bids        No alternative bids will be "
               "considered unless requested."),
         (0.4, "If at the time this contract is to be awarded, the lowest "
               "base bid plus any selected alternates is within the funds")]
        + FILL)
    got = [v["text"] for v in _item(rep, "insurance")["values"]]
    assert got == ["Automobile Liability: Any one accident or loss "
                   "$1,000,000.00", "OWNER'S Protective Liability: Each "
                   "occurrence $2,000,000.00", "Employer's Liability: Each "
                   "accident $500,000", "Employer's Liability: Each "
                   "employee $500,000"]
    alt = _item(rep, "alternates")
    assert [s["title"] for s in alt["sections"]] == ["4. Alternate Bids"]
    assert [v["text"] for v in alt["values"]] == [
        "How alternates count in the award: lowest base bid plus any "
        "selected alternates"]


def test_number_on_its_own_line_and_no_measurement_payment():
    rep = _pages(
        [(0.2, "35."), (0.2, "STATED ALLOWANCES.  The Contractor shall "
                            "include in his proposal the cash allowances.")]
        + FILL,
        [(0.2, "1.4 MEASUREMENT AND PAYMENT"),
         (0.25, "A. No separate measurement or direct payment will be made "
                "for work under this Section; include it in the unit price.")]
        + FILL)
    assert [s["title"] for s in _item(rep, "allowances")["sections"]] == [
        "35. STATED ALLOWANCES"]
    assert not _item(rep, "unit_prices")["sections"]


def test_drawing_list_labels_not_linked():
    rows = [[_row(0.08, "TABLE OF CONTENTS"),
             _row(0.15, "00020 Advertisement for Bids"),
             _row(0.2, "00001 Cover Page"),
             _row(0.25, "00100 Instructions to Bidders"),
             _row(0.3, "00300 Bid Form"), _row(0.35, "00500 Agreement"),
             _row(0.4, "DRAWINGS"), _row(0.45, "General"),
             _row(0.5, "Structural"), _row(0.55, "END OF SECTION")],
            [_row(0.1, "ADVERTISEMENT FOR BIDS"), _row(0.5, "00020-1")],
            [_row(0.1, "GENERAL"), _row(0.2, "STRUCTURAL")]]
    rows.insert(0, [_row(0.4, "CONTRACT DOCUMENTS AND SPECIFICATIONS")])
    lines = [[(r["y"], r["text"]) for r in rs] for rs in rows]
    texts = ["\n".join(r["text"] for r in rs) for rs in rows]
    rep = bidprep.read_pages(texts, lines, rows)
    got = {e["title"]: e["target"] for e in rep["toc"]["entries"]}
    assert got["Advertisement for Bids"] == 2
    assert got["Cover Page"] == 0
    for t in ("General", "Structural", "END OF SECTION"):
        assert got.get(t) is None


def test_list_items_and_article_lists_are_not_headings():
    arts = [(0.15 + i * 0.02, f"{i + 1}. {t}") for i, t in enumerate(
        ["Definitions", "Contract Documents", "Materials", "Inspection",
         "Changes", "Claims", "Time", "Allowances", "Liquidated Damages",
         "Payments", "Insurance", "Termination"])]
    rep = _pages([(0.1, "GENERAL CONDITIONS")] + arts,
                 [(0.2, "Closeout submittals:"), (0.25, "2. Unit prices."),
                  (0.3, "3. Alternate methods other than those shown are not "
                        "allowed")] + FILL,
                 [(0.1, "City of Springfield"), (0.13, "Main Street"),
                  (0.16, "NOTICE OF INTENT TO AWARD"),
                  (0.3, "ALTERNATE(S) ACCEPTED: #")] + FILL)
    for key in ("allowances", "ld", "unit_prices", "alternates"):
        assert not _item(rep, key)["sections"], key
    assert not _item(rep, "alternates")["mentions"]


def test_contents_number_and_title_on_separate_lines():
    rows = [[_row(0.4, "CONTRACT DOCUMENTS")],
            [_row(0.05, "TABLE OF CONTENTS")] +
            [_row(0.1 + i * 0.02, t) for i, t in enumerate(
                ["00010", "Cover Page", "00030", "Advertisement for Bids",
                 "00100", "Instructions to Bidders", "00300", "Bid Form",
                 "00500", "Agreement", "00700", "General Conditions"])],
            [_row(0.1, "ADVERTISEMENT FOR BIDS"), _row(0.12, "00030-1")]]
    lines = [[(r["y"], r["text"]) for r in rs] for rs in rows]
    texts = ["\n".join(r["text"] for r in rs) for rs in rows]
    rep = bidprep.read_pages(texts, lines, rows)
    got = {e["title"]: e["target"] for e in rep["toc"]["entries"]}
    assert got["Cover Page"] == 0 and got["Advertisement for Bids"] == 2


def test_unit_price_heading_that_pays_nothing_and_cover_over_a_page():
    rep = _pages(
        [(0.5, "1.3"), (0.5, "UNIT PRICE - MEASUREMENT AND PAYMENT"),
         (0.53, "A."), (0.53, "No direct payment will be made for the work "
                              "under this Section.")] + FILL,
        FILL[:1] + [(0.8, "b."), (0.8, "Business Auto Liability Insurance:"),
                    (0.83, "The combined single limit shall not be less "
                           "than the following:")],
        [(0.08, "Any One Accident or Loss"), (0.08, "$1,000,000.00")] + FILL)
    assert not _item(rep, "unit_prices")["sections"]
    assert "Business Auto Liability: Any one accident or loss $1,000,000.00" \
        in [v["text"] for v in _item(rep, "insurance")["values"]]


def test_two_column_article_list_and_contents_title_block():
    col = []
    for i in range(10):
        col += [(0.3 + i * 0.03, f"{i + 1}."), (0.3 + i * 0.03, "Some Title"),
                (0.3 + i * 0.03, f"{i + 21}."),
                (0.3 + i * 0.03, "Liquidated Damages" if i == 3 else "Other")]
    rep = _pages([(0.1, "GENERAL CONDITIONS"), (0.25, "Contents")] + col)
    assert not _item(rep, "ld")["sections"]
    rows = [[_row(0.4, "SPRINGFIELD WELL")],
            [_row(0.07, "TABLE OF CONTENTS"), _row(0.11, "SPRINGFIELD WELL"),
             _row(0.13, "PUMP STATION"), _row(0.2, "00010 Cover Page")] +
            [_row(0.22 + i * 0.02, f"00{i + 2}00 Part {t}")
             for i, t in enumerate("ABCDE")],
            [_row(0.1, "SPRINGFIELD WELL"), _row(0.13, "PUMP STATION"),
             _row(0.2, "BID FORM")]]
    lines = [[(r["y"], r["text"]) for r in rs] for rs in rows]
    texts = ["\n".join(r["text"] for r in rs) for rs in rows]
    rep = bidprep.read_pages(texts, lines, rows)
    got = {e["title"]: e["target"] for e in rep["toc"]["entries"]}
    assert got.get("SPRINGFIELD WELL") is None and got["Cover Page"] == 0


def test_basis_of_measurement_no_payment_and_lettered_list_item():
    rep = _pages(
        [(0.5, "1.3"), (0.5, "UNIT PRICE - BASIS OF MEASUREMENT"),
         (0.53, "A."), (0.53, "No separate payment will be made for work "
                              "performed under this Section.")] + FILL,
        [(0.15, "15."), (0.15, "NOTICE OF SPECIAL CONDITIONS"),
         (0.2, "(a)"), (0.2, "Testing of materials"),
         (0.22, "(b)"), (0.22, "Stated allowances")] + FILL,
        [(0.3, "Additive Alternate Bid Items"),
         (0.35, "TOTAL OF ALTERNATES: $__________")] + FILL)
    assert not _item(rep, "unit_prices")["sections"]
    assert not _item(rep, "allowances")["sections"]
    assert [s["start"] for s in _item(rep, "alternates")["sections"]] == [2]


# ---- a second made-up book: a library, MasterSpec style (Dec 11, Jon) -----
# Its liquidated damages, insurance and builder's risk are in the scanned
# Agreement and General Conditions; its allowances are stated once but
# were listed twice; related-section lines read as places of their own.
def library_book(scans=3):
    d = fitz.open()

    def page(lines, start=72, size=10, x=72):
        p = d.new_page(width=612, height=792)
        y = start
        for ln in lines:
            if isinstance(ln, tuple):
                for xx, t in ln:
                    p.insert_text((xx, y), t, fontsize=size)
            else:
                p.insert_text((x, y), ln, fontsize=size)
            y += size + 6
        return p
    page(["PROJECT MANUAL", "RIVERBEND BRANCH LIBRARY", "Volume 1"], 300, 20)
    secs = [("00 41 13", "BID FORM - STIPULATED SUM (SINGLE-PRIME CONTRACT)"),
            ("00 43 21", "ALLOWANCE FORM"), ("00 43 23", "ALTERNATES FORM"),
            ("01 21 00", "ALLOWANCES"), ("01 23 00", "ALTERNATES"),
            ("01 29 00", "PAYMENT PROCEDURES"),
            ("01 78 39", "PROJECT RECORD DOCUMENTS"),
            ("08 71 00", "DOOR HARDWARE")]
    missing = [("02 10 00", "GEOTECHNICAL REPORT"),
               ("21 05 00", "COMMON WORK RESULTS FOR FIRE SUPPRESSION"),
               ("21 13 00", "FIRE-SUPPRESSION SPRINKLER SYSTEMS"),
               ("22 05 00", "GENERAL PLUMBING REQUIREMENTS"),
               ("22 05 53", "IDENTIFICATION FOR PLUMBING PIPING AND EQUIPMENT"),
               ("22 40 00", "PLUMBING FIXTURES"),
               ("23 05 00", "GENERAL HVAC REQUIREMENTS"),
               ("23 05 29", "HANGERS AND SUPPORTS FOR HVAC PIPING AND EQUIPMENT")]
    rows = [((72, n), (150, t + " " + "." * 12), (520, "1"))
            for n, t in secs + missing]
    page(["TABLE OF CONTENTS",
          "DIVISION 00 - PROCUREMENT AND CONTRACTING REQUIREMENTS"] + rows)
    body = {
        "00 41 13": ["1.1 BID INFORMATION", "A. Bidder: ____________________",
                     "1.3 BASE BID: $____________________",
                     "1.5 TIME OF COMPLETION",
                     "A. The undersigned Bidder agrees that liquidated damages "
                     "apply as stated in the Agreement.",
                     "1.6 The Base Bid includes the allowances in Division 01 "
                     "Section \"Allowances\".",
                     "1.7 Unit prices: none are requested for this Project.",
                     "Certificates of insurance will be furnished on award.",
                     "Signature: ______________"],
        "00 43 21": ["1.1 BID INFORMATION", "A. Bidder: ____________________",
                     "1.2 BID FORM SUPPLEMENT",
                     "A. The undersigned certifies that the Base Bid includes "
                     "the allowances described in the Contract Documents."],
        "00 43 23": ["1.1 BID INFORMATION", "A. Bidder: ____________________",
                     "1.2 SCHEDULE OF ALTERNATES",
                     "A. Alternate No. 1: Add reading garden paving. ADD "
                     "$__________",
                     "B. Alternate No. 2: Delete book drop canopy. DEDUCT "
                     "$__________"],
        "01 21 00": ["PART 3 - EXECUTION", "3.3 SCHEDULE OF ALLOWANCES",
                     "A. Allowance No. 1: Lump-Sum Allowance: Include the sum "
                     "of $1,500 for building plaque.",
                     "B. Allowance No. 2: Lump-Sum Allowance: Include the sum "
                     "of $5,000 for ornamental metal emblem.",
                     "C. Allowance No. 3: Lump-Sum Allowance: Include the sum "
                     "of $7,500 for primary identification sign."],
        "01 23 00": ["PART 3 - EXECUTION", "3.1 SCHEDULE OF ALTERNATES",
                     "A. Alternate No. 1: Reading garden paving.",
                     "B. Alternate No. 2: Book drop canopy."],
        "01 29 00": ["PART 1 - GENERAL", "1.3 SCHEDULE OF VALUES",
                     "A. Coordinate the schedule of values with the schedule.",
                     "Allowances: Provide a separate line item in the schedule "
                     "of values for each allowance."],
        "01 78 39": ["PART 1 - GENERAL", "1.4 RECORD DRAWINGS",
                     "4. Note Construction Change Directive numbers, alternate "
                     "numbers, Change Order",
                     "numbers, and similar identification."],
        "08 71 00": ["PART 1 - GENERAL", "1.2 RELATED REQUIREMENTS",
                     "1. Division 01 Section “Product Allowances”.",
                     "2. Division 01 Section “Alternates”."],
    }
    for n, t in secs:
        page([f"SECTION {n} - {t}"] + body[n] + ["", f"END OF SECTION {n}"])
        if n == "00 43 23":
            # the Agreement and the General Conditions, bound in as scans
            pm = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 50, 50), 0)
            pm.clear_with(200)
            for _ in range(scans):
                p = d.new_page(width=612, height=792)
                p.insert_image(fitz.Rect(72, 72, 500, 700), pixmap=pm)
    return d


@pytest.fixture(scope="module")
def lib():
    return bidprep.read(library_book())


def test_library_no_false_places_no_repeats(lib):
    al = _item(lib, "allowances")
    # the allowance schedule once: not again as "Allowance amount $1,500"
    assert [v["text"][:11] for v in al["values"]] == [
        "Allowance 1", "Allowance 2", "Allowance 3"]
    # a Related Requirements line and an instruction are not its places
    assert [s["title"] for s in al["sections"]] == ["Allowance Form",
                                                    "Allowances"]
    assert al["headline"] == "3 allowances, $14,000 in total"
    alt = _item(lib, "alternates")
    assert [s["title"] for s in alt["sections"]] == ["Alternates Form",
                                                     "Alternates"]
    assert alt["headline"] == "2 alternates"
    # those pages are still listed, as mentions, each once
    assert [m["page"] for m in al["mentions"]] == [2, 10, 12]
    assert [m["page"] for m in alt["mentions"]] == [11, 12]
    # the bid form's supplements go in with the bid, by name
    bf = _item(lib, "bid_forms")
    assert [(s["title"], s.get("how")) for s in bf["sections"]][1:] == [
        ("Allowance Form", "with bid"), ("Alternates Form", "with bid")]
    assert bf["headline"].startswith("Bid form on page 3; 2 more form(s)")


def test_library_next_steps(lib):
    ld = _item(lib, "ld")
    assert ld["status"] == bidprep.MENTIONED and not ld["headline"]
    # the page says where it is, and that document isn't in the pages read
    assert ld["advice"][0]["text"].startswith(
        "Page 3 says it is in the Agreement, which wasn't found")
    assert "scanned pages" in ld["advice"][0]["text"]
    br = _item(lib, "builders_risk")
    assert br["status"] == bidprep.NOT_FOUND
    assert "General Conditions" in br["advice"][0]["text"]
    # an item with its answer has no next step
    assert not _item(lib, "allowances")["advice"]
    t = bidprep.text(lib)
    assert ("Liquidated damages: Mentioned on page 3, but no amount per day "
            "is stated in this book. (Needs your check, page 3)") in t
    assert "Page 3 says it is in the Agreement, which is not in this book." \
        in t
    # the Agreement is among the scanned pages: said where it matters
    assert "Pages 6-8 are scanned and weren't read: it may be there." in t
    assert "3 allowances, $14,000 in total" in t


def test_answers_in_a_line(rep):
    assert _item(rep, "ld")["headline"] == (
        "$1,500.00 per calendar day; $2,000.00 per calendar day "
        "(Addendum 1)")
    assert _item(rep, "builders_risk")["headline"] == (
        "Owner provides builder's risk; deductible $10,000")
    assert _item(rep, "allowances")["headline"] == (
        "2 allowances, $75,000 in total")
    assert _item(rep, "unit_prices")["headline"] == "2 unit prices"
    assert all(not i["advice"] for i in rep["items"])


def test_points_to_a_document_in_the_file():
    d = fitz.open()
    d.new_page().insert_text((72, 72), "SECTION 00 21 13 - INSTRUCTIONS TO "
                             "BIDDERS")
    d[0].insert_text((72, 100), "Liquidated damages will be assessed as "
                     "stated in the Agreement.")
    d.new_page().insert_text((72, 72), "SECTION 00 52 13 - AGREEMENT")
    d[1].insert_text((72, 100), "The Contract Sum is stated here.")
    r = bidprep.read(d)
    ld = _item(r, "ld")
    assert ld["advice"][0] == {
        "text": "Page 1 says it is in the Agreement: page 2 of this file.",
        "page": 1}


def test_packet_cover_stays_on_the_page(lib, tmp_path):
    d = library_book()
    # the book's curly quotes and dashes (they printed as dots)
    lib = json.loads(json.dumps(lib))
    al = next(c for c in lib["facts"]["cards"] if c["key"] == "allowances")
    al["rows"][0]["text"] = "Allowance 1: “Building plaque” – $1,500"
    path = bidprep.packet_pdf(d, lib, str(tmp_path / "bp.pdf"),
                              "Riverbend Branch Library Specifications "
                              "Volume 1", today=__import__("datetime").date(
                                  2026, 12, 11))
    out = fitz.open(path)
    pages = [pg for pg in out if "Summary page" in pg.get_text()]
    # the cover is ONE page: the job, at a glance, the table of the twelve
    cover = pages[0].get_text()
    assert "Summary page 1 of 4" in cover and "December 11, 2026" in cover
    flat = " ".join(cover.split())
    for word in ("BID PREP SUMMARY", "AT A GLANCE", "ITEM", "ANSWER", "PAGE",
                 "STATUS", "Contract time", "Bid forms", "Answered",
                 "Needs your check", "Not in this book",
                 "3 allowances, $14,000 in total"):
        assert word in flat, word
    assert "NOT FOUND" not in flat and "Also mentioned" not in flat
    words = " ".join(pg.get_text() for pg in pages)
    assert 'Allowance 1: "Building plaque" - $1,500' in words
    assert "·" not in words and "?" not in words
    assert "Also mentioned on page" not in words
    # every word inside the margins (the contents list ran off the page)
    for pg in pages:
        for x0, y0, x1, y1, *_ in pg.get_text("words"):
            assert 40 <= x0 and x1 <= 572 and 30 <= y0 and y1 <= 772
    # the book's contents as a table, by division; a section bound
    # somewhere else is "Other volume", not an error
    toc = " ".join(pages[-1].get_text().split())
    for word in ("SPEC BOOK CONTENTS", "SECTION", "TITLE", "DIVISION 00",
                 "DIVISION 01", "01 21 00", "Allowances", "Other volume",
                 "22 40 00 Plumbing Fixtures"):
        assert word in toc, word
    assert "not in this file" not in toc
    # a page number on the cover opens that page in the packet
    links = [(i, ln) for i, pg in enumerate(pages) for ln in pg.get_links()]
    assert links and all(ln["kind"] == fitz.LINK_GOTO for _i, ln in links)
    first = min(links, key=lambda x: (x[0], x[1]["from"].y0))[1]
    assert "BID FORM" in out[first["page"]].get_text()
    # the pages a "needs your check" fact was read on come along too
    marks = {t[1]: t[2] for t in out.get_toc() if t[0] == 1}
    assert "Liquidated damages" in marks and "Builder's risk" not in marks


def test_desktop_window_new_look(qapp, win, tmp_path):
    from app import bidfacts, bidprep_ui, theme
    p = tmp_path / "library.pdf"
    library_book().save(str(p))
    win.open_path(str(p))
    for mode in ("dark", "light"):
        theme.apply(qapp, mode)
        dlg = win.bid_prep(show=False)
        dlg.resize(1200, 760)
        dlg.show()
        qapp.processEvents()
        assert "3 of 13 pages" in dlg.head.text()
        assert dlg.banner.isVisible() and dlg.b_ocr.isVisible()
        assert dlg.b_pdf.isDefault() and not dlg.b_toc.isDefault()
        assert dlg.counts[bidfacts.ANSWERED] == 4
        assert dlg.counts[bidfacts.CHECK] == 3
        assert dlg.columns == 2                    # side by side when wide
        al = dlg.cards["allowances"]
        assert al.answer.text() == ("3 allowances, $14,000 in total "
                                    "($1,500, $5,000, $7,500).")
        assert al.badge.text() == "Answered" and len(al.rows) == 3
        ld = dlg.cards["ld"]
        assert ld.badge.text() == "Needs your check"
        assert "Agreement, which is not in this book" in ld.where.text()
        # where else it is mentioned: behind a link, folded at first
        bf = dlg.cards["bid_forms"]
        if bf.also is not None:
            assert not bf.also.isVisible()
            assert bf.more.text().startswith("Show where else it's mentioned")
            assert bf.show_also() and bf.also.isVisible()
        # every heading reads: 4.5 to 1 or better on its own background
        c = dlg.colours()
        for fg, bg in [(c["text"], c["card"]), (c["muted"], c["card"]),
                       (c["accent"], c["card"]),
                       (c["note_fg"], c["note_bg"]),
                       (c["text"], c["window"])] + [
                (c["badge_fg_" + s], c["badge_bg_" + s])
                for s in bidfacts.BADGE]:
            assert bidprep_ui.contrast(fg, bg) >= 4.5, (mode, fg.name(),
                                                        bg.name())
        # the cards are the theme's own surface, not pale ones under
        # white words (the dark theme's bands were unreadable)
        img = al.grab().toImage()
        got = img.pixelColor(img.width() // 2, 6)
        want = bidprep_ui.QColor(theme.tokens()["surface"])
        assert abs(got.lightness() - want.lightness()) < 12
        # narrow: one column
        dlg.resize(700, 760)
        qapp.processEvents()
        assert dlg.columns == 1
        dlg.close()
    theme.apply(qapp, "light")
