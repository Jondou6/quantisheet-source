"""Cited source links in Bid Prep (Dec 15, chief's request; Jon: "Do the
bid prep"): every line says where it came from - the spec section, the
article above it, the page and the sentence - and carries the sentence's
boxes on the page, so a click opens the page with it highlighted. A
watch list, said once, is read on every page. Find Bid Terms and the
Spec Book Risk Scanner cite the same way."""
import json
import os
import sys

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import bidprep, cite, watchlist                      # noqa: E402
from test_bidprep import spec_book                            # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "home"))
    return tmp_path / "home"


def book():
    """The made-up spec book, plus a door hardware section with its
    warranty, a sentence over two lines and a hyphenated word."""
    d = spec_book()
    p = d.new_page(width=612, height=792)
    y = 72
    for ln in ["SECTION 08 71 00 - DOOR HARDWARE", "PART 1 - GENERAL",
               "1.6 WARRANTY", "A. Special Warranty: Manufacturer agrees to "
               "repair or replace components", "of door hardware that fail "
               "in materials or workmanship within", "ten (10) years from "
               "date of Substantial Completion.",
               "B. Electrified hardware: two years.",
               "Retainage of 5 percent will be withheld from each payment.",
               "END OF SECTION 08 71 00"]:
        p.insert_text((72, y), ln, fontsize=10)
        y += 16
    return d


@pytest.fixture(scope="module")
def rep():
    return bidprep.read(book(), watch=watchlist.STARTER)


# ---- the sentence, the article, the boxes ---------------------------------
def test_sentence_around_a_match():
    t = ("1.6 WARRANTY A. Special Warranty: Manufacturer agrees to repair "
         "components within ten (10) years from date of Substantial "
         "Completion. B. Electrified hardware: two years.")
    a = t.index("ten (10)")
    s, e = cite.sentence(t, a, a + 8)
    assert t[s:e] == ("Special Warranty: Manufacturer agrees to repair "
                      "components within ten (10) years from date of "
                      "Substantial Completion.")
    assert cite.article(t, a) == "1.6 WARRANTY"
    # "No. 1" doesn't end a sentence; a form's blank does
    t2 = ("Add Alternate No. 1 - Provide metal roof. $________ Deduct "
          "Alternate No. 2 - Delete site lighting. $________")
    a = t2.index("Deduct")
    assert t2[slice(*cite.sentence(t2, a, a + 6))].startswith(
        "Deduct Alternate No. 2 - Delete site lighting.")
    a = t2.index("Provide")
    assert t2[slice(*cite.sentence(t2, a, a + 7))].startswith(
        "Add Alternate No. 1 - Provide metal roof.")


def test_long_run_on_is_cut_around_the_match():
    t = " ".join(["word"] * 400) + " LIQUIDATED " + " ".join(["more"] * 400)
    a = t.index("LIQUIDATED")
    q = cite.quote(t, a, a + 10)
    assert "LIQUIDATED" in q and len(q) <= cite.SENTENCE_MAX + 6
    assert q.startswith("...") and q.endswith("...")


def test_section_heading_is_not_the_sentence():
    t = "SECTION 00 43 13 - BID SECURITY FORM Bid bond in the amount of 5 percent."
    a = t.index("Bid bond")
    assert t[slice(*cite.sentence(t, a, a + 8))] == \
        "Bid bond in the amount of 5 percent."
    assert cite.heading_at(t, t.index("SECURITY"))
    assert not cite.heading_at(t, a)


def test_locate_finds_the_lines_and_never_guesses():
    d = book()
    w = cite.Words(d[d.page_count - 1])
    r = w.locate("Special Warranty: Manufacturer agrees to repair or replace "
                 "components of door hardware that fail in materials or "
                 "workmanship within ten (10) years from date of Substantial "
                 "Completion.")
    assert len(r) == 3 and all(len(x) == 4 for x in r)
    assert r[0][1] < r[1][1] < r[2][1]               # top to bottom
    assert w.locate("This sentence is in some other book entirely.") == []
    # a word changed (OCR, a re-save): most of the sentence still finds it
    assert len(w.locate("of door hardware that fail in materials or "
                        "workmanshp within ten (10) years")) >= 1


# ---- Bid Prep's lines --------------------------------------------------------
def test_every_value_is_cited(rep):
    ld = next(i for i in rep["items"] if i["key"] == "ld")
    v = ld["values"][0]
    assert v["text"] == "$1,500.00 per calendar day"
    assert v["section"] == "00 52 13 Agreement Form"
    assert v["sentence"].startswith("Owner and Contractor agree that "
                                    "liquidated damages shall be assessed")
    assert len(v["rects"]) == 3
    assert cite.label(v) == "Section 00 52 13 Agreement Form, page 9"
    for it in rep["items"]:
        for rec in it["values"] + it["mentions"]:
            assert rec["sentence"], (it["key"], rec)
            assert "rects" in rec and "section" in rec


def test_article_heading_on_a_value(rep):
    al = next(i for i in rep["items"] if i["key"] == "allowances")
    v = al["values"][0]
    assert v["article"] == "1.1 SCHEDULE OF ALLOWANCES"
    assert v["sentence"] == "Allowance No. 1: Include the sum of $25,000 " \
        "for signage."


def test_book_fingerprint_follows_the_words():
    a, b = book(), book()
    assert cite.fingerprint(a) == cite.fingerprint(b)
    c = spec_book()
    assert cite.fingerprint(c) != cite.fingerprint(a)


def test_copied_text_has_the_sentences(rep):
    t = bidprep.text(rep)
    assert "$1,500.00 per calendar day - Section 00 52 13 Agreement Form, " \
        "page 9" in t
    assert '"Owner and Contractor agree that liquidated damages' in t


# ---- the watch list -------------------------------------------------------------
def test_watch_list_read_on_every_page(rep):
    w = {i["label"]: i for i in rep["items"] if i.get("watch")}
    assert list(w) == [e["name"] for e in watchlist.STARTER]
    door = w["Door hardware"]
    assert door["status"] == bidprep.FOUND
    assert all(v["section"] == "08 71 00 Door Hardware" for v in
               door["values"])
    war = w["Warranty terms"]
    assert war["values"][0]["text"] == "ten (10) years"
    assert war["values"][0]["article"] == "1.6 WARRANTY"
    assert len(war["values"][0]["rects"]) == 3
    assert w["Bid bond %"]["headline"] == "5 percent"
    assert w["Retainage"]["values"][0]["text"] == "5 percent"
    # needs a sentence with the words AND the contractor paying
    assert w["Testing paid by the contractor"]["status"] == bidprep.NOT_FOUND
    assert "isn't on the" in w["Prevailing wage"]["summary"]


def test_watch_list_also_words_and_needs():
    flat = ["Testing will be paid by the Owner.",
            "All testing shall be at the Contractor's expense.",
            "Retainage: none. Retention of 10 percent applies."]
    items = watchlist.run(watchlist.STARTER, flat, [], lambda p: "")
    w = {i["label"]: i for i in items}
    t = w["Testing paid by the contractor"]
    assert [v["page"] for v in t["values"]] == [1]
    r = w["Retainage"]
    assert [v["text"] for v in r["values"]] == ["10 percent"]


def test_watch_list_kept_company_and_book():
    st = watchlist.default_store()
    got = watchlist.for_book(st, "abc")
    assert [e["name"] for e in got] == [e["name"] for e in watchlist.STARTER]
    entries = got + [{"name": "Concrete", "words": "concrete, cast-in-place",
                      "scope": "job"}]
    st = watchlist.set_book(st, "abc", entries)
    assert st["jobs"]["abc"][0]["words"] == ["concrete", "cast-in-place"]
    assert [e["name"] for e in watchlist.for_book(st, "abc")][-1] == \
        "Concrete"
    assert "Concrete" not in [e["name"] for e in
                              watchlist.for_book(st, "other")]
    # nothing to look for is left out; a name defaults to the first word
    assert watchlist.clean([{"name": "x", "words": ""},
                            {"words": "elevator"}]) == [
        {"name": "elevator", "words": ["elevator"], "needs": "",
         "also": [], "scope": "company"}]
    back = watchlist.import_text(watchlist.export_text(entries))
    assert [e["name"] for e in back] == [e["name"] for e in
                                         watchlist.clean(entries)]


def test_watch_list_file(home):
    assert watchlist.load()["company"][0]["name"] == "Door hardware"
    st = watchlist.set_book(watchlist.load(), "fp", [
        {"name": "Elevator", "words": ["elevator"]}])
    watchlist.save(st)
    assert watchlist.for_book(watchlist.load(), "fp")[0]["name"] == \
        "Elevator"


# ---- the packet and Mark It -----------------------------------------------------
def test_packet_highlights_the_cited_sentences(rep, tmp_path):
    d = book()
    path = bidprep.packet_pdf(d, rep, str(tmp_path / "bp.pdf"), "School")
    out = fitz.open(path)
    marks = []
    for i in range(out.page_count):
        pg = out[i]
        marks += [(a.info["title"], a.info["content"]) for a in pg.annots()
                  if a.type[1] == "Highlight"]
    assert marks and all(t == "Bid Prep" for t, _c in marks)
    assert any("Liquidated damages: $1,500.00" in c for _t, c in marks)


def test_mark_it_in_the_book(rep):
    d = book()
    v = next(i for i in rep["items"] if i["key"] == "ld")["values"][0]
    assert cite.mark(d, v["page"], v["rects"], "Bid Prep: LD")
    pg = d[v["page"]]
    an = list(pg.annots())[-1]
    assert an.type[1] == "Highlight" and an.info["title"] == "Bid Prep"
    assert cite.mark(d, v["page"], [], "x") is None


# ---- the web ------------------------------------------------------------------------
def test_web_read_with_the_browsers_list_and_mark(tmp_path):
    from app import webapi
    p = tmp_path / "book.pdf"
    book().save(str(p))
    st = watchlist.set_book({}, "", [{"name": "Concrete",
                                      "words": ["concrete"]}])
    got = json.loads(webapi.call("bidprep_read", json.dumps(
        {"path": str(p), "watch_store": st})))
    assert got["ok"]
    r = got["result"] if "result" in got else got
    names = [i["label"] for i in r["items"] if i.get("watch")]
    assert names == ["Concrete"]
    assert r["book"] and r["watch_starter"] and r["watch_needs"]
    ld = next(i for i in r["items"] if i["key"] == "ld")["values"][0]
    assert ld["rects"] and ld["section"]
    out = tmp_path / "marked.pdf"
    got = json.loads(webapi.call("bidprep_mark", json.dumps(
        {"path": str(p), "out": str(out), "page": ld["page"],
         "rects": ld["rects"], "note": "Bid Prep: LD"})))
    assert got["ok"]
    d = fitz.open(str(out))
    pg = d[ld["page"]]
    assert [a.info["title"] for a in pg.annots()] == ["Bid Prep"]
    # no list kept in the browser yet: the starter list
    got = json.loads(webapi.call("bidprep_read", json.dumps(
        {"path": str(p)})))
    r = got["result"] if "result" in got else got
    assert [i["label"] for i in r["items"] if i.get("watch")] == \
        [e["name"] for e in watchlist.STARTER]


def test_web_wiring():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt")).read().split()
    assert "app.cite" in mods and "app.watchlist" in mods
    js = open(os.path.join(root, "web_app", "web-bidprep.js"),
              encoding="utf-8").read()
    for s in ('"bidprep_mark"', "watch_store", "qsCiteHl", "qsCiteStrip",
              "Mark It in the Book", "Back to Bid Prep", "Watch List",
              "convertToViewportRectangle"):
        assert s in js


# ---- Find Bid Terms and the Risk Scanner ------------------------------------------
def test_bid_terms_and_risk_scanner_carry_the_sentence():
    from app import bidterms, specrisk
    d = book()
    f = {x["key"]: x for x in bidterms.find(d)}
    assert f["bid_bond"]["sentence"].endswith(
        "Bid bond in the amount of 5 percent of the bid.")
    rows = specrisk.scan(d)
    ld = [r for r in rows if r["kind"] == "ld"]
    assert ld[0]["sentence"].startswith("Owner and Contractor agree that "
                                        "liquidated damages")


# ---- the desktop -------------------------------------------------------------------
from test_gui import win, qapp                               # noqa: E402,F401


def test_desktop_highlight_mark_watch_and_cache(qapp, win, tmp_path, home,
                                                monkeypatch):
    from app import bidprep_ui
    from app.watchlist_ui import WatchListDialog
    p = tmp_path / "manual.pdf"
    book().save(str(p))
    win.open_path(str(p))
    dlg = win.bid_prep(show=False)
    # read before: the next open doesn't read the book again
    with monkeypatch.context() as m:
        m.setattr(bidprep, "read", lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("read again")))
        again = win.bid_prep(show=False)
        assert again.report["book"] == dlg.fp and bidprep_ui.CACHE_VERSION
        assert again.tree.topLevelItemCount() == dlg.tree.topLevelItemCount()
    tops = [dlg.tree.topLevelItem(i) for i in
            range(dlg.tree.topLevelItemCount())]
    ld = tops[2].child(0)
    dlg.go(ld)
    assert len(win._view.search_hits) == 3
    dlg.tree.setCurrentItem(ld)
    n0 = len(list(win._view.doc[8].annots()))
    assert dlg.mark() is not None
    assert len(list(win._view.doc[8].annots())) == n0 + 1
    # the watch list: Door hardware's warranty line opens highlighted
    names = [t.text(0) for t in tops]
    door = tops[names.index("Door hardware")]
    assert door.child(0).text(2).startswith("Section 08 71 00 Door Hardware")
    # edit the list: add an entry for this book only, save, read again
    wl = WatchListDialog(dlg, dlg.fp)
    r = wl.add({"name": "Concrete", "words": ["concrete"], "scope": "job"})
    assert wl.entries()[r]["scope"] == "job"
    wl.accept()
    got = dlg.edit_watch(dialog=wl)
    assert "Concrete" in [i["label"] for i in got["items"] if i.get("watch")]
    st = json.load(open(watchlist.path()))
    assert st["jobs"][dlg.fp][0]["name"] == "Concrete"
    export = tmp_path / "list.json"
    wl.export_file(str(export))
    wl2 = WatchListDialog(None, "", store=watchlist.default_store(),
                          file=str(tmp_path / "other.json"))
    assert wl2.import_file(str(export)) == 1         # Concrete is new there


def test_find_bid_terms_double_click_highlights(qapp, win, tmp_path):
    from app.bidterms_ui import BidTermsDialog
    p = tmp_path / "manual.pdf"
    book().save(str(p))
    win.open_path(str(p))
    dlg = BidTermsDialog(win)
    row = [f["key"] for f in dlg.found].index("bid_bond")
    assert dlg.go(row) == 6
    assert len(win._view.search_hits) >= 1


# ---- chief's Textile Court check (Dec 15) ------------------------------------------
def tc_book():
    """A section with no printed end (00 69 00 Contractor's Affidavit)
    followed by EJCDC General Conditions pages with a running footer and
    "Page N of 5" - as Textile Court is bound."""
    d=fitz.open()
    def page(body, foot=None, head=None):
        p=d.new_page(width=612,height=792); y=90
        if head: p.insert_text((72,50),head,fontsize=9)
        for l in body: p.insert_text((72,y),l,fontsize=10); y+=15
        if foot:
            for i,f in enumerate(foot): p.insert_text((72,740+i*12),f,fontsize=8)
    page(["SECTION 00 69 00","CONTRACTOR'S AFFIDAVIT","The undersigned contractor states that all bills are paid.","Signature: ________"])
    for i in range(1,6):
        body=[f"ARTICLE {i} - GENERAL PROVISIONS {i}", f"{i}.01 Duties", "A. The Contractor shall perform the Work as stated herein and in the Contract."]
        if i==3: body+=["ARTICLE 6 - BONDS AND INSURANCE","6.04 Builder's Risk","A. The Owner shall purchase and maintain builder's risk insurance on the","Work at the Site, with a deductible not to exceed $10,000 per occurrence.","B. Commercial General Liability: $2,000,000 general aggregate."]
        if i==4: body+=["2.04 WARRANTY","A. Contractor warrants the Work for one (1) year after Substantial Completion.","Wet Well Level","c. Pump Off"]
        page(body, foot=["EJCDC C-700, Standard General Conditions of the Construction Contract.", f"Page {i} of 5"])
    page(["SECTION 01 21 00 - ALLOWANCES","PART 1 - GENERAL","1.1 SCHEDULE OF ALLOWANCES","A. Allowance No. 1: Include the sum of $25,000 for signage.","END OF SECTION 01 21 00"])
    return d


def test_section_with_no_end_doesnt_run_over_the_conditions():
    from app import specrisk
    r = bidprep.read(tc_book(), watch=watchlist.STARTER)
    br = next(i for i in r["items"] if i["key"] == "builders_risk")
    assert br["values"]
    for v in br["values"]:
        assert v["section"] == ("Standard General Conditions of the "
                                "Construction Contract")
        assert v["article"] == "6.04 Builder's Risk"
    rows = specrisk.scan(tc_book())
    assert rows and all("00 69 00" not in x["section"] for x in rows
                        if x["page"] > 0)


def test_title_case_keeps_the_apostrophe():
    from app import specs
    assert specs._clean_title("CONTRACTOR'S AFFIDAVIT") == \
        "Contractor's Affidavit"
    assert specs._clean_title("OWNER'S INSTRUCTIONS TO BIDDERS") == \
        "Owner's Instructions To Bidders"
    assert specs._clean_title("CAST-IN-PLACE CONCRETE") == \
        "Cast-In-Place Concrete"


def test_running_headers_and_footers_left_out_of_sentences():
    r = bidprep.read(tc_book())
    for it in r["items"]:
        for v in it["values"] + it["mentions"]:
            assert "Page " not in v["sentence"], v["sentence"]
            assert "EJCDC" not in v["sentence"], v["sentence"]
    t = "end of it. Page 7 of 15 ARTICLE 6 - BONDS AND INSURANCE 6.01 " \
        "Performance Bond A. Contractor shall furnish a bond."
    a = t.index("Contractor shall")
    assert cite.quote(t, a, a + 5) == "Contractor shall furnish a bond."
    t = "The bond is required. Page 7 of 15 The Owner pays."
    a = t.index("bond")
    assert cite.quote(t, a, a + 4) == "The bond is required."


def test_watch_list_skips_headings_and_list_fragments():
    flat = ["2.3 PVC FORCE MAIN A. Manufacturers: Ductile Iron Pipe Co. or "
            "Engineer Approved Equal 2.3 PVC Force Main: A. Pipe shall be "
            "PVC.", "Wet Well Level c. Pump Off d. The wet well shall be "
            "cleaned by the contractor before startup."]
    items = watchlist.run([{"name": "Force main", "words": ["force main"]},
                           {"name": "Wet well", "words": ["wet well"]}],
                          flat, [], lambda p: "")
    fm, ww = items
    assert fm["values"] == []
    assert [v["sentence"] for v in ww["values"]] == [
        "The wet well shall be cleaned by the contractor before startup."]


def test_bid_terms_retainage_needs_payment_and_skips_blank_template():
    from app import bidterms
    d = fitz.open()
    for lines in (["A mandatory pre-bid conference will be held on [day, "
                   "date] at [time] at the site."],
                  ["Backfill behind retaining walls shall be compacted to 95 "
                   "percent of the", "maximum dry density."],
                  ["A mandatory pre-bid meeting will be held on January 5, "
                   "2027 at 10:00 AM."],
                  ["Owner will retain 5 percent of each progress payment."]):
        p = d.new_page()
        y = 72
        for ln in lines:
            p.insert_text((72, y), ln, fontsize=10)
            y += 14
    f = {x["key"]: x for x in bidterms.find(d)}
    assert f["retainage"]["value"] == "5%" and f["retainage"]["page"] == 3
    assert f["prebid"]["page"] == 2 and "January 5" in f["prebid"]["value"]


# ---- chief's second Textile Court check (Dec 15) ----

def _pages(*bodies):
    d = fitz.open()
    for body in bodies:
        p = d.new_page(width=612, height=792)
        y = 90
        for l in body:
            p.insert_text((72, y), l, fontsize=10)
            y += 15
    return d


def test_pre_bid_reports_the_chosen_none_not_an_unchosen_option():
    from app import bidterms
    d = _pages(
        ["ADVERTISEMENT FOR BIDS", "A pre-bid meeting will not be held."],
        ["ARTICLE 4 - PRE-BID CONFERENCE",
         "4.01 A pre-bid conference will not be conducted for this Project.",
         "4.02 A non-mandatory pre-bid conference will be held at [time] on",
         "[day, date] at [location].",
         "4.03 A mandatory pre-bid conference will be held on March 3, 2027."])
    r = {x["key"]: x for x in bidterms.find(d)}
    assert r["prebid"]["value"].startswith("none")
    # the choice is on a later page than an option: still none
    d = _pages(["4.02 A non-mandatory pre-bid conference will be held on",
                "March 3, 2027 at 10:00 a.m."],
               ["A pre-bid conference will not be conducted."])
    r = {x["key"]: x for x in bidterms.find(d)}
    assert r["prebid"]["value"].startswith("none")
    # a real one still reads
    d = _pages(["A mandatory pre-bid meeting will be held on March 3, 2027",
                "at 10:00 a.m. at the site."])
    r = {x["key"]: x for x in bidterms.find(d)}
    assert r["prebid"]["value"].startswith("mandatory")


def test_a_heading_that_is_the_line_s_subject_stays_in_the_sentence():
    t = ("The limits shall be as follows. 6.03 COMMERCIAL GENERAL LIABILITY "
         "General Aggregate $2,000,000")
    a = t.index("$2,000,000")
    q = cite.quote(t, a, a + 10)
    assert "COMMERCIAL GENERAL LIABILITY" in q and q.endswith("$2,000,000")
    # a heading over a real sentence is still left out
    t = "end of it. 6.01 PERFORMANCE BOND A. Contractor shall furnish a bond."
    a = t.index("Contractor")
    assert cite.quote(t, a, a + 5) == "Contractor shall furnish a bond."


def test_section_list_has_the_cut_back_end():
    r = bidprep.read(tc_book())
    s = next(x for x in r["sections"] if x["number"].replace(" ", "")
             == "006900")
    assert s["end"] == s["start"]


# ---- chief's PR 148 check (Dec 15) ----

def test_words_the_next_page_repeats_at_its_top_are_not_a_running_header():
    d = fitz.open()
    def page(body, top=None, foot=None):
        p = d.new_page(width=612, height=792)
        if top:
            p.insert_text((72, 50), top, fontsize=9)
        y = 120
        for l in body:
            p.insert_text((72, y), l, fontsize=10); y += 15
        if foot:
            for i, f in enumerate(foot):
                p.insert_text((72, 700 + i * 14), f, fontsize=10)
    page(["SC-6.03 The limits of insurance shall be as follows."],
         top="SUPPLEMENTARY CONDITIONS",
         foot=["Contractor shall carry this insurance:",
               "Commercial General Liability"])
    page(["General Aggregate $2,000,000",
          "Each Occurrence $1,000,000"],
         top="Commercial General Liability")
    page(["The Owner shall be an additional insured."],
         top="SUPPLEMENTARY CONDITIONS")
    flat = [cite.flat(pg.get_text()) for pg in d]
    lines = [bidprep._spec_lines(pg) for pg in d]
    bare = bidprep._without_running(flat, lines)
    assert "Commercial General Liability" in bare[0]
    assert "Commercial General Liability" in bare[1]


def test_a_section_that_prints_its_end_keeps_its_pages():
    d = fitz.open()
    def page(body, foot=None):
        p = d.new_page(width=612, height=792); y = 90
        for l in body:
            p.insert_text((72, y), l, fontsize=10); y += 15
        if foot:
            p.insert_text((72, 740), foot, fontsize=8)
    page(["SECTION 01 01 90", "CONTRACT CONSIDERATIONS", "PART 1 - GENERAL",
          "1.1 A. Unit prices are listed in the bid form."])
    for i in (1, 2):
        page(["1.2 Schedule of values form.", "A. Fill in each line."],
             foot="Schedule of Values Form - Contract Considerations")
    d[2].insert_text((72, 300), "END OF SECTION 01 01 90", fontsize=10)
    page(["SECTION 01 21 00 - ALLOWANCES", "PART 1 - GENERAL",
          "1.1 A. Allowance No. 1: $25,000.", "END OF SECTION 01 21 00"])
    r = bidprep.read(d)
    s = next(x for x in r["sections"]
             if x["number"].replace(" ", "") == "010190")
    assert (s["start"], s["end"]) == (0, 2)


def test_a_section_s_own_running_title_isn_t_a_document_inside_it():
    # no END OF SECTION read, but its later pages carry its own title
    d = fitz.open()
    def page(body, foot=None, y=90):
        p = d.new_page(width=612, height=792)
        for l in body:
            p.insert_text((72, y), l, fontsize=10); y += 15
        if foot:
            p.insert_text((72, 740), foot, fontsize=8)
    page(["SECTION 01 01 90", "CONTRACT CONSIDERATIONS", "PART 1 - GENERAL",
          "1.1 A. Unit prices are listed in the bid form."], y=200)
    for i in (1, 2):
        page(["1.2 Schedule of values.", "A. Fill in each line."],
             foot="CONTRACT CONSIDERATIONS")
    page(["SECTION 01 21 00 - ALLOWANCES", "PART 1 - GENERAL",
          "1.1 A. Allowance No. 1: $25,000.", "END OF SECTION 01 21 00"])
    r = bidprep.read(d)
    s = next(x for x in r["sections"]
             if x["number"].replace(" ", "") == "010190")
    assert (s["start"], s["end"]) == (0, 2)
