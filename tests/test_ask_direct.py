"""Ask the Project answers the question itself, with no AI (Dec 11, Jon:
asked a real spec book's contract duration several ways - "days to
completion" among them - and got six walls of text and a confusing line
about the AI). Made-up project and text only, shaped like a bid packet
and a project manual."""
import os
import sys

import fitz
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import askproject as ap, askroutines as ar  # noqa: E402

try:
    from test_gui import win, qapp  # noqa: F401,E402
except Exception:                                         # noqa: BLE001
    pass

# the pages a Bid Prep packet holds: the bid form leaves the time blank
PACKET = [
    "MADE-UP BRANCH LIBRARY\nBID PREP\nSummary of what was found.",
    "BID FORM 00 41 00 - 1\n1.2 BASE BID\nA. Base Bid, Single-Prime "
    "Contract: ______ Dollars ($______).\n1.3 BID GUARANTEE\nA. The "
    "undersigned Bidder agrees to execute a contract for this Work in the "
    "above amount and to furnish surety as specified within 10 days after "
    "a written Notice of Award, if offered within 60 days after receipt "
    "of bids, and on failure to do so agrees to forfeit to Owner the "
    "attached cash, cashier's check, certified check, U.S. money order, "
    "or bid bond, as liquidated damages for such failure, in the "
    "following amount constituting five percent (5%) of the Base Bid "
    "amount above:\n1. ______________ Dollars ($________).\nB.",
    "1.4 SUBCONTRACTORS AND SUPPLIERS\nA. The following companies shall "
    "execute subcontracts for the portions of the Work indicated:\n"
    "1. Concrete Work: ______________.\n11. Electrical Work: "
    "______________.\n1.5 TIME OF COMPLETION\nA. The undersigned Bidder "
    "proposes and agrees hereby to commence the Work of the Contract "
    "Documents on a date specified in a written Notice to Proceed to be "
    "issued by Architect and shall fully complete the Work within "
    "________ (Bidder to insert) calendar days.\n1.6 ACKNOWLEDGEMENT OF "
    "ADDENDA\nA. The undersigned Bidder acknowledges receipt of and use "
    "of the following Addenda in the preparation of this Bid:\n"
    "1. Addendum No. 1, dated ________.\n2. Addendum No. 2, dated "
    "________.",
    "PAYMENT PROCEDURES 01 2900 - 2\nInitial Application for Payment, "
    "Application for Payment at time of Substantial Completion, and final "
    "Application for Payment involve additional requirements.\nB. Payment "
    "Application Times: The date for each progress payment is indicated "
    "in the Agreement between Owner and Contractor. The period of "
    "construction work covered by each Application for Payment is the "
    "period indicated in the Agreement.\nC. Submit Application for "
    "Payment to Architect by the 25th of the month.",
    "ALTERNATES 01 2300\nD. The Bidder shall be responsible for "
    "determining from the Contract Documents the effects of each "
    "alternate on the Contract Time and the Contract Sum.\nE. Owner "
    "reserves the right to accept or reject any alternate, in any order, "
    "and to award or amend the Contract accordingly within [60] days of "
    "the Notice of Award unless otherwise indicated in the Contract "
    "Documents.",
    "ALTERNATES FORM 004323 - 2\nB. 1. ADD___ DEDUCT___ NO CHANGE___ NOT "
    "APPLICABLE___.\n2. ______________ Dollars ($________).\n3. ADD___ "
    "DEDUCT___ calendar days to adjust the Contract Time for this "
    "alternate.",
]
# the rest of the book says it
FULL = PACKET[1:] + [
    "SUPPLEMENTARY CONDITIONS 00 73 00 - 3\nARTICLE 8 TIME\n8.1.1 The "
    "Contractor shall achieve Substantial Completion of the entire Work "
    "not later than three hundred sixty-five (365) consecutive calendar "
    "days after the date of commencement stated in the Notice to Proceed. "
    "Final completion shall be achieved within thirty (30) calendar days "
    "after the date of Substantial Completion.\n8.3 LIQUIDATED DAMAGES\n"
    "The Contractor shall pay the Owner as liquidated damages, and not as "
    "a penalty, the sum of Five Hundred Dollars ($500.00) for each "
    "calendar day that Substantial Completion is delayed.",
    "INSTRUCTIONS TO BIDDERS\nSealed bids will be received until 2:00 PM "
    "local time on Thursday, January 14, 2027, at the office of the "
    "Made-Up County Purchasing Agent. A pre-bid conference will be held "
    "on December 28, 2026 at 10:00 AM at the site; attendance is not "
    "mandatory.\nRetainage: The Owner will retain ten percent (10%) of "
    "each progress payment.\nSECTION 07 54 23 ROOFING 1.6 WARRANTY A. "
    "Manufacturer's warranty: twenty (20) years for the roofing system.",
]
PACKET_NAME = "Made-Up Library Specifications VOLUME 1 - Bid Prep.pdf"
FULL_NAME = "Made-Up Library Specifications VOLUME 1.pdf"

ASKED = ["contract duration", "days to completion", "contract time",
         "how long do we have to build it", "substantial completion",
         "What is the time of completion?", "when does the job have to "
         "be done", "how many calendar days", "completion date",
         "How many days are allowed to complete the work?"]


def book(pages, path=None):
    d = fitz.open()
    for t in pages:
        d.new_page().insert_textbox(fitz.Rect(54, 54, 558, 738), t,
                                    fontsize=9)
    if path:
        d.save(str(path))
        d.close()
        return fitz.open(str(path))
    return d


def chunks(pages, name="book.pdf"):
    return ap.sources(book(pages), None, name)


@pytest.mark.parametrize("q", ASKED)
def test_a_blank_on_the_bid_form_is_said_plainly(q):
    """Jon's case: the packet's bid form leaves the days for the bidder."""
    res = ap.answer(q, chunks(PACKET, PACKET_NAME), use_ai=False)
    d = res["direct"]
    assert d["kind"] == "blank" and d["label"] == "Contract time"
    assert d["headline"] == "left blank for the bidder to fill in"
    assert d["ref"] == ("page", 2) and "p. 3" in d["where"]
    assert "TIME OF COMPLETION" in d["quote"]
    a, b = d["value_mark"]
    assert d["quote"][a:b] == "________ (Bidder to insert) calendar days"
    # the right page first; the alternates form's "___ calendar days" and
    # "[60] days of the Notice of Award" are not the contract time
    assert res["hits"][0]["ref"] == ("page", 2)
    assert not d["more"]
    assert len(res["hits"]) <= 4


@pytest.mark.parametrize("q", ASKED)
def test_the_stated_time_wins_over_the_blank(q):
    res = ap.answer(q, chunks(FULL, FULL_NAME), use_ai=False)
    d = res["direct"]
    assert d["kind"] == "value"
    assert d["headline"] == ("365 consecutive calendar days to substantial "
                             "completion")
    assert d["ref"] == ("page", 5)
    a, b = d["value_mark"]
    assert d["quote"][a:b] == ("three hundred sixty-five (365) consecutive "
                               "calendar days")
    also = [(m["kind"], m["value"]) for m in d["more"]]
    assert ("value", "30 calendar days") in also      # final completion
    assert any(k == "blank" for k, _ in also)         # the bid form
    assert "More than one figure" in d["detail"]


def test_other_bid_day_questions():
    ch = chunks(FULL, FULL_NAME)

    def got(q):
        d = ap.answer(q, ch, use_ai=False)["direct"]
        return d["kind"], d["label"], d["headline"], d["ref"]
    assert got("What are the liquidated damages?") == (
        "value", "Liquidated damages", "$500.00 for each calendar day",
        ("page", 5))
    assert got("how much is the bid bond") == (
        "value", "Bid security", "5%", ("page", 0))
    assert got("retainage") == ("value", "Retainage", "10%", ("page", 6))
    assert got("When and where are bids due?") == (
        "value", "Bids due", "Thursday, January 14, 2027", ("page", 6))
    assert got("is there a pre-bid meeting") == (
        "value", "Pre-bid meeting", "December 28, 2026 at 10:00 AM",
        ("page", 6))
    assert got("roofing warranty") == (
        "value", "Warranty", "20 years", ("page", 6))


def test_not_stated_and_not_a_known_question():
    ch = chunks(PACKET, PACKET_NAME)
    # the bid guarantee says "as liquidated damages for such failure":
    # that is not the daily amount, and no figure is made up
    d = ap.answer("liquidated damages", ch, use_ai=False)["direct"]
    assert d["kind"] == "missing"
    assert d["headline"] == "not stated in what was searched"
    assert "addendum" in d["detail"]
    # not a bid-day topic: the best sentence, called what it is
    d = ap.answer("who does the electrical work", ch,
                  use_ai=False)["direct"]
    assert d["kind"] == "closest" and "Electrical Work" in d["quote"]
    none = ap.answer("zzzz qqqq", ch, use_ai=False)
    assert none["direct"] is None and none["answer"] == ap.NOT_FOUND


@pytest.mark.parametrize("text,want", [
    ("4.02 Days to Achieve Substantial Completion and Final Payment A. The "
     "Work will be substantially completed within 270 days after the date "
     "when the Contract Times commence to run, and completed and ready "
     "for final payment within 300 days after the date when the Contract "
     "Times commence to run.", ["270 days", "300 days"]),
    ("The Contractor shall achieve Substantial Completion of the entire "
     "Work: Not later than Four Hundred Twenty ( 420 ) calendar days from "
     "the date of commencement of the Work.",
     ["Four Hundred Twenty ( 420 ) calendar days"]),
    ("CONTRACT TIME: 240 calendar days.", ["240 calendar days"]),
    ("All work shall be substantially complete on or before June 30, "
     "2027.", ["June 30, 2027"]),
    ("The Bidder agrees to begin work within 10 days after the Notice to "
     "Proceed and to complete the work within 120 working days "
     "thereafter.", ["120 working days"]),
    ("The Contract Time shall be 14 months from Notice to Proceed.",
     ["14 months"]),
    ("Contractor shall submit closeout documents within 30 days after "
     "Substantial Completion.", []),
    ("Notify Architect 7 days prior to requesting inspection for "
     "Substantial Completion.", []),
    ("The Owner may withhold payment for 45 days after completion of the "
     "Work.", []),
    ("Warranty period is 365 days from Substantial Completion.", []),
    ("Bids may not be withdrawn for 60 days after the bid opening.", []),
    ("3. ADD___ DEDUCT___ calendar days to adjust the Contract Time for "
     "this alternate.", []),
    ("Number of calendar days to complete the Work: ________",
     ["________"]),
])
def test_what_counts_as_the_contract_time(text, want):
    t = ap.topic("contract duration")
    assert [c["value"] for c in ap._candidates(t, text)] == want


def test_what_was_searched_is_said():
    ch = chunks(PACKET, PACKET_NAME)
    s = ap.searched(ch, 6, PACKET_NAME)
    assert s["text"] == f"Searched {PACKET_NAME} (6 pages)."
    assert "Bid Prep packet" in s["warn"] and "whole spec book" in s["warn"]
    s = ap.searched(chunks(FULL, FULL_NAME), 7, FULL_NAME)
    assert s["warn"] == ""
    # scanned pages can't be searched, and that is said
    s = ap.searched(ch[:2], 40, "scan.pdf")
    assert "have no text" in s["warn"] and "Make Searchable" in s["warn"]


def test_words_are_marked_and_plain_data():
    res = ap.answer("days to completion", chunks(PACKET, PACKET_NAME),
                    use_ai=False)
    h = res["hits"][0]
    marked = [h["quote"][a:b] for a, b in h["marks"]]
    assert "TIME OF COMPLETION" in marked and "days" in marked
    assert len(h["quote"]) < len(h["text"])           # the sentence only
    import json
    p = ap.plain(res, ap.searched([], 6, PACKET_NAME))
    json.dumps(p)
    assert p["direct"]["kind"] == "blank" and p["direct"]["page"] == 2
    assert p["hits"][0]["page"] == 2
    assert p["text"].startswith("Contract time: left blank for the bidder")
    assert ap.direct_text(ap.answer(
        "contract time", chunks(FULL, FULL_NAME), use_ai=False)["direct"]) \
        .startswith("Contract time: 365 consecutive calendar days to "
                    f"substantial completion ({FULL_NAME} p. 6). Also 30 "
                    "calendar days")


def test_question_set_report_and_speech_use_the_answer():
    ch = chunks(FULL, FULL_NAME)
    res = ar.run(["How many days are allowed to complete the work?",
                  "What are the liquidated damages?"], ch, use_ai=False)
    rep = ar.report_text("Bid day check", res)
    assert "   Contract time: 365 consecutive calendar days" in rep
    assert "   Liquidated damages: $500.00 for each calendar day" in rep
    assert ar.spoken(res[1]).startswith("Liquidated damages, $500.00 for "
                                        "each calendar day")


def test_a_big_book_is_still_quick():
    import time
    filler = ("SECTION 09 91 23 INTERIOR PAINTING. Apply two finish coats "
              "over primer. Submit product data within 14 days. Protect "
              "adjacent work during completion of each coat. ") * 6
    pages = [filler + f" Page marker {i}." for i in range(500)]
    pages[311] = FULL[5]
    d = fitz.open()
    for t in pages:
        d.new_page().insert_textbox(fitz.Rect(54, 54, 558, 738), t,
                                    fontsize=8)
    ch = ap.sources(d, None, "big.pdf")
    t0 = time.time()
    got = ap.answer("days to completion", ch, use_ai=False)["direct"]
    assert got["headline"].startswith("365 consecutive calendar days")
    assert got["ref"] == ("page", 311)
    assert time.time() - t0 < 8


def test_window_shows_the_answer_first(win, tmp_path, monkeypatch):
    from app import askproject_ui as ui
    doc = book(PACKET, tmp_path / PACKET_NAME)
    dlg = ui.AskDialog(win, doc, None)
    assert "TRY ASKING" in dlg.side.toPlainText()     # the side panel
    assert "Contract time" in dlg.side.toPlainText()
    assert "WHAT'S SEARCHED" in dlg.side.toPlainText()
    went = []
    monkeypatch.setattr(win, "_go_page", went.append, raising=False)

    def down(prompt):
        raise OSError("Can't reach the local AI runtime (the draft above is complete "
                      "without it).")
    res = dlg.ask("days to completion", ask=down, wait=True)
    assert res["direct"]["kind"] == "blank"
    shown = dlg.text()
    # the answer Bid Prep gives for it (bidfacts), with its badge
    assert res["direct"]["fact"] == "contract_time"
    assert shown.index("CONTRACT TIME") < shown.index(
        "You fill in the calendar days on the bid form")
    assert "YOU FILL IN" in shown and "Page 3" in shown
    assert "(Bidder to insert) calendar days" in shown
    # the AI being off is said once, plainly, with what to do - and never
    # the old "(the draft above is complete without it)"
    assert "isn't running, so there is no AI-written summary" in shown
    assert "doesn't need the AI" in shown and "Set up the local AI" in shown
    assert "draft above" not in shown
    # which file, how many pages, and that a packet is not the whole book
    assert f"Searched {PACKET_NAME} (6 pages)." in shown
    assert "Bid Prep packet" in shown
    # the long file name is said once, not on every row
    assert shown.count(PACKET_NAME) == 1
    assert dlg.open_link("d:0") == 2 and went == [2]
    # a question to try is asked when clicked
    assert dlg.open_link("q:bid bond")["direct"]["headline"].startswith("5%")
    assert "BID SECURITY" in dlg.text()
    # a conversation: both questions stay, each in its bubble, newest last
    shown = dlg.view.toPlainText()
    assert shown.index("days to completion") < shown.index("bid bond")
    assert len(dlg.turns) == 2
    # the passages are behind "Show sources", folded until asked for
    assert "Show sources" in shown and "WHERE ELSE IT COMES UP" not in shown
    assert dlg.open_link("1~s:0") is True
    assert "Hide sources" in dlg.view.toPlainText()
    assert dlg.open_link("1~s:0") is False
    # a page chip in an earlier answer still opens that answer's page
    went.clear()
    assert dlg.open_link("0~d:0") == 2 and went == [2]
    # with an AI: its summary sits under the answer, marked as the AI's
    full = ui.AskDialog(win, book(FULL, tmp_path / FULL_NAME), None)
    res = full.ask("contract duration", wait=True,
                   ask=lambda p: "365 calendar days [1].")
    shown = full.text()
    assert shown.index("365 consecutive calendar days to Substantial "
                       "Completion, final completion 30 calendar days "
                       "after that") < shown.index("Summary written by")
    assert "365 calendar days [1]." in shown
    assert full.open_link("d:0") == 5
    for d in (dlg, full):
        d.close()


# ---- the web version ---------------------------------------------------------

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_web_call(tmp_path):
    """The web version's call (app/webapi.py): the same answer as plain
    data, and the pages' text kept between questions about one file."""
    import json
    from app import webapi
    path = str(tmp_path / "job.pdf")
    book(PACKET, path).close()
    got = json.loads(webapi.call("ask_project", json.dumps(
        {"path": path, "question": "days to completion",
         "name": PACKET_NAME})))
    r = got.get("result", got)
    d = r["direct"]
    assert d["kind"] == "blank" and d["page"] == 2
    assert d["headline"].startswith("You fill in the calendar days on the "
                                    "bid form")
    assert d["badge"] == "You fill in" and d["fact"] == "contract_time"
    a, b = d["value_mark"]
    assert d["quote"][a:b] == "____ (Bidder to insert) calendar days"
    assert r["searched"]["text"] == f"Searched {PACKET_NAME} (6 pages)."
    # no job folder to add on the web, so it isn't offered
    assert "Bid Prep packet" in r["searched"]["warn"]
    assert "folder" not in r["searched"]["warn"]
    assert r["ai"] is False and r["hits"][0]["page"] == 2
    kept = webapi._ASK["chunks"]
    webapi.ask_project(path, "bid bond", PACKET_NAME)
    assert webapi._ASK["chunks"] is kept
    book(FULL, path).close()
    r = webapi.ask_project(path, "contract duration", FULL_NAME)
    assert r["direct"]["headline"].startswith("365 consecutive calendar")
    assert webapi._ASK["chunks"] is not kept


def test_web_wiring():
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read().split()
    assert "app.askproject" in mods
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_web_app
    from app import webapi
    assert "web-ask.js" in build_web_app.SCRIPTS
    assert "ask_project" in webapi.CALLS
    js = open(os.path.join(ROOT, "web_app", "web-ask.js"),
              encoding="utf-8").read()
    assert '"ask_project"' in js
    # no AI and no upload on the web: the page says so
    assert "nothing was uploaded" in js
    # the iPhone's More tools sheet and the iPad's >> menu carry it
    phone = open(os.path.join(ROOT, "web_app", "web-phone.js"),
                 encoding="utf-8").read()
    assert '"qsWebAsk"' in phone and "qsWebAsk: SVG(" in phone
    assert "qsAskMenu" in js and "secondaryToolbarButtonContainer" in js
    icons = open(os.path.join(ROOT, "web_app", "web-qs.js"),
                 encoding="utf-8").read()
    assert "qsAskMenu:" in icons
    # the engine is plain Python the web can load: no Qt, no AI import
    # until an AI is asked for
    src = open(os.path.join(ROOT, "app", "askproject.py"),
               encoding="utf-8").read()
    assert "PySide6" not in src


# --- Dec 11: running headers and other words for the same thing ----------

def _headed_book():
    import fitz
    d = fitz.open()
    bodies = ["Section 01 10 00 Summary. Work covers the new library.",
              "Section 07 50 00. The roofing manufacturer shall provide a "
              "twenty (20) year guarantee against leaks.",
              "Section 09 90 00 Painting. Two finish coats on all walls.",
              "Section 26 00 00. Conduit shall be EMT in dry locations.",
              "Section 31 00 00 Earthwork. Strip topsoil to six inches.",
              "Section 32 10 00 Paving. Asphalt in two lifts."]
    for i, b in enumerate(bodies):
        pg = d.new_page()
        pg.insert_text((72, 40), "ROOFING REPLACEMENT AT MADE-UP LIBRARY")
        pg.insert_textbox(fitz.Rect(72, 110, 540, 600), b, fontsize=11)
        pg.insert_text((72, 760), f"Roofing Replacement    Page {i + 1}")
    return d


def test_running_headers_are_not_searched():
    d = _headed_book()
    chunks = ap.sources(d, None, "book.pdf")
    assert not any("ROOFING REPLACEMENT AT" in c["text"] for c in chunks)
    assert not any("Page 3" in c["text"] for c in chunks)
    # the page that is about roofing is the one found, not all six
    hits = ap.search("roofing", chunks)
    assert [h["ref"][1] for h in hits] == [1]


def test_strip_running_leaves_short_and_plain_books_alone():
    assert ap._strip_running(["a\nb", "a\nc"]) == ["a\nb", "a\nc"]
    same = ["HEAD\nonly"] * 2 + ["HEAD"] * 4
    out = ap._strip_running(same)
    assert out[5] == "HEAD"            # a page is never emptied


def test_another_word_for_it_finds_the_passage():
    d = _headed_book()
    chunks = ap.sources(d, None, "book.pdf")
    res = ap.answer("roof warranty", chunks, use_ai=False)
    assert res["hits"] and res["hits"][0]["ref"] == ("page", 1)
    assert "guarantee" in res["hits"][0]["quote"]
    # and words nothing in the book is about still find nothing
    assert ap.answer("elevator pit sump", chunks,
                     use_ai=False)["answer"] == ap.NOT_FOUND


def test_long_fill_in_lines_are_one_blank():
    assert ap._split("Bid: " + "_" * 60 + " dollars") == [
        "Bid: " + "_" * 12 + " dollars"]


def test_bonds_equal_to_the_contract_price():
    import fitz
    d = fitz.open()
    pg = d.new_page()
    pg.insert_textbox(
        fitz.Rect(72, 110, 540, 700),
        "GENERAL CONDITIONS\n6.01 Performance, Payment, and Other Bonds\n"
        "A. Contractor shall furnish a performance bond and a payment "
        "bond, each in an amount at least equal to the Contract Price, as "
        "security for the faithful performance and payment of all of "
        "Contractor's obligations under the Contract.", fontsize=11)
    res = ap.answer("Are performance and payment bonds required?",
                    ap.sources(d, None, "b.pdf"), use_ai=False)
    assert res["direct"]["kind"] == "value"
    assert res["direct"]["headline"] == "at least equal to the Contract Price"
