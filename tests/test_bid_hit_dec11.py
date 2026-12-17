"""Dec 11 (Jon's bid-hit ratio e-book): hit rate by public / private,
state and trade, why we lost, client meeting notes on a bid, and the Why
Us section of the proposal."""
import json
import os

import fitz
import pytest

from app import bidboard as B
from app import dashboard as db
from app import proposal, settings, whyus


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def _board():
    rows = [
        ("Test School A", "Test GC One", "Public", "Aiken, SC", "Drywall",
         "Won", "100000", "", "2026-10-02"),
        ("Test School B", "Test GC One", "Public", "Columbia, SC",
         "Drywall", "Lost", "200000", "Price", "2026-10-20"),
        ("Test Clinic", "Test GC Two", "Private", "Augusta, GA", "Paint",
         "Lost", "50000", "Schedule", "2026-11-03"),
        ("Test Office", "Test GC Two", "Private", "Augusta, GA", "Paint",
         "Won", "75000", "", "2026-11-10"),
        ("Test Bank", "Test GC Two", "private", "", "Paint", "Lost",
         "1500000", "price", "2026-11-12"),
        ("Test Depot", "Test GC One", "", "Aiken, SC", "", "Submitted",
         "90000", "", "2026-12-01"),
        ("Test Annex", "Test GC One", "Public", "Aiken, SC", "Drywall",
         "Declined", "", "", "2026-12-02")]
    for p, gc, sec, loc, tr, st, amt, why, due in rows:
        B.save({"project": p, "gc": gc, "sector": sec, "location": loc,
                "trade": tr, "status": st, "amount": amt,
                "lost_reason": why, "due": due})
    return B.load()


def test_sector_and_lost_reason_are_cleaned(home):
    o = B.clean({"project": "Test", "sector": "PUBLIC work",
                 "status": "Lost", "lost_reason": "price",
                 "lost_note": " 4% over "})
    assert (o["sector"], o["lost_reason"], o["lost_note"]) == \
        ("Public", "Price", "4% over")
    # a reason belongs to a lost bid only; an unknown one is dropped
    o = B.clean({"project": "Test", "status": "Won", "lost_reason": "Price",
                 "lost_note": "x", "sector": "who knows"})
    assert (o["sector"], o["lost_reason"], o["lost_note"]) == ("", "", "")
    assert B.clean({"project": "T", "status": "Lost",
                    "lost_reason": "the dog"})["lost_reason"] == ""


def test_an_old_board_file_still_loads(home):
    with open(B.path(), "w", encoding="utf-8") as f:
        json.dump({"version": 1, "items": [
            {"id": "a1", "project": "Test Old", "gc": "Test GC",
             "status": "Lost", "amount": "10.00"}]}, f)
    o = B.load()[0]
    assert o["sector"] == "" and o["lost_reason"] == "" and \
        "meeting" not in o
    assert B.hit_rate(by="sector")[0]["label"] == "(not set)"
    assert B.lost_reasons()[0]["reason"] == "(no reason given)"


def test_board_hit_rate_by_sector_state_trade_size(home):
    items = _board()
    sec = {r["label"]: r for r in B.hit_rate(items, "sector")}
    assert (sec["Public"]["won"], sec["Public"]["lost"],
            sec["Public"]["rate"], sec["Public"]["declined"]) == \
        (1, 1, 50.0, 1)
    assert (sec["Private"]["won"], sec["Private"]["lost"]) == (1, 2)
    assert sec["Private"]["rate"] == 33.3
    assert sec["(not set)"]["pending"] == 1 and \
        sec["(not set)"]["rate"] is None
    allrow = B.hit_rate(items, "sector")[-1]
    assert allrow["label"] == "All bids" and allrow["rate"] == 40.0
    assert allrow["won_amount"] == "175000.00"
    st = {r["label"]: r for r in B.hit_rate(items, "state")}
    assert st["SC"]["won"] == 1 and st["SC"]["lost"] == 1
    assert st["GA"]["rate"] == 50.0 and st["(not set)"]["lost"] == 1
    tr = {r["label"]: r for r in B.hit_rate(items, "trade")}
    assert tr["Paint"]["rate"] == 33.3 and tr["Drywall"]["rate"] == 50.0
    size = [r["label"] for r in B.hit_rate(items, "size")]
    assert size == ["Under $250K", "$1M - $5M", "(not set)", "All bids"]
    months = [r["label"] for r in B.hit_rate(items, "month")]
    assert months[:3] == ["2026-10", "2026-11", "2026-12"]
    with pytest.raises(B.BoardError):
        B.hit_rate(items, "shoe size")
    assert B.hit_rate([], "gc") == []


def test_why_we_lost(home):
    rows = B.lost_reasons(_board())
    assert [(r["reason"], r["n"], r["pct"]) for r in rows] == \
        [("Price", 2, 66.7), ("Schedule", 1, 33.3)]
    assert rows[0]["amount"] == "1700000.00"
    assert B.lost_reasons([]) == []


def test_set_status_lost_keeps_the_reason_and_winning_clears_it(home):
    o = B.save({"project": "Test Job", "status": "Submitted"})
    got = B.set_status(o["id"], "Lost", None, "Relationship", "new GC PM")
    assert (got["lost_reason"], got["lost_note"]) == \
        ("Relationship", "new GC PM")
    got = B.set_status(o["id"], "Won")
    assert got["lost_reason"] == "" and got["lost_note"] == ""


def test_meeting_notes_are_kept_with_the_bid(home):
    o = B.save({"project": "Test Job", "meeting": {
        "with": "Test Person, owner's rep", "date": "12/4/2026",
        "important": "Open by the school year",
        "criteria": "Price, then schedule", "bid_list": "Three others",
        "stand_out": "A named superintendent", "junk": "dropped"}})
    m = B.get(o["id"])["meeting"]
    assert m["date"] == "2026-12-04" and "junk" not in m
    assert m["important"] == "Open by the school year"
    text = B.meeting_text(B.get(o["id"]))
    assert "What are they judging the bids on? Price, then schedule" in text
    # an empty meeting isn't kept
    o["meeting"] = {k: " " for k, _q in B.MEETING}
    assert "meeting" not in B.save(o)
    assert B.meeting_text({}) == ""


def test_dashboard_hit_rate_by_sector_state_trade_and_lost_reasons(home):
    _board()
    jobs = [db._new_job(j.pop("key"), **j) for j in B.dashboard_jobs()]
    assert {"sector", "state", "trade"} <= set(db.HIT_BY)
    assert all(k in db.BY_LABEL and k in db.NO_GROUP for k in db.HIT_BY)
    sec = {g["label"]: g for g in db.hit_rate(jobs, "sector")}
    assert (sec["Public"]["won"], sec["Public"]["lost"],
            sec["Public"]["no_bid"]) == (1, 1, 1)
    assert str(sec["Private"]["rate"]) == "33.3"
    assert sec["(public / private not set)"]["pending"] == 1
    st = {g["label"]: g for g in db.hit_rate(jobs, "state")}
    assert st["GA"]["won"] == 1 and st["SC"]["lost"] == 1
    tr = {g["label"]: g for g in db.hit_rate(jobs, "trade")}
    assert tr["Paint"]["lost"] == 2
    why = db.lost_reasons(jobs)
    assert [(r["reason"], r["n"], str(r["pct"])) for r in why] == \
        [("Price", 2, "66.7"), ("Schedule", 1, "33.3")]
    assert len(why[0]["jobs"]) == 2
    rep = db.build({"jobs": jobs, "tab_jobs": [], "bids": [], "index": {
        j["key"]: j for j in jobs}, "skipped": [], "warnings": []})
    assert rep["lost_reasons"] == why
    names = [t[0] for t in db.pdf_tables(rep)]
    assert "Why we lost" in names and "Hit rate by state" in names


def test_dashboard_excel_has_why_we_lost(home, tmp_path):
    import openpyxl
    _board()
    jobs = [db._new_job(j.pop("key"), **j) for j in B.dashboard_jobs()]
    rep = db.build({"jobs": jobs, "tab_jobs": [], "bids": [], "index": {
        j["key"]: j for j in jobs}, "skipped": [], "warnings": []})
    out = str(tmp_path / "d.xlsx")
    db.export_xlsx(rep, out)
    ws = openpyxl.load_workbook(out)["Hit Rate"]
    col = [c.value for c in ws["A"]]
    assert "Public / private" in col and "Why we lost" in col
    r = col.index("Why we lost") + 2
    assert (ws[f"A{r}"].value, ws[f"B{r}"].value) == ("Price", 2)


def test_project_setting_sector_reaches_the_dashboard():
    job = db._new_job("pf:x")
    db._apply_project(job, "/nowhere/Test Job", {
        "name": "Test Job", "settings": {
            "sector": "public", "lost_reason": "Price",
            "bid_result": "Lost"}}, [])
    assert (job["sector"], job["lost_reason"], job["result"]) == \
        ("Public", "Price", "Lost")


# ------------------------------------------------------------------ Why Us
def _png(path, w=1800, h=1200):
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, w, h), False)
    pix.clear_with(120)
    pix.save(str(path))
    return str(path)


def _profile(home):
    name = whyus.store_photo(_png(home / "p.png"))
    return whyus.save_profile({
        "intro": "Test Builders has built schools since 1998.",
        "certifications": "Test license CG-000\nTest safety program",
        "awards": "Test award 2025",
        "quotes": [{"text": "They finished two weeks early.",
                    "who": "Test Person, Test Owner"}, {"text": " "}],
        "projects": [{"name": "Test Elementary addition",
                      "description": "A 12-classroom wing, on time.",
                      "photo": name},
                     {"name": "", "description": "", "photo": ""}]})


def test_profile_is_cleaned_and_photos_are_shrunk(home):
    p = _profile(home)
    assert len(p["quotes"]) == 1 and len(p["projects"]) == 1
    path = whyus.photo_path(p["projects"][0]["photo"])
    pix = fitz.Pixmap(path)
    assert max(pix.width, pix.height) <= whyus.MAX_PHOTO
    assert whyus.has_content() and whyus.profile() == p
    # a photo no project uses is removed on the next save
    extra = whyus.store_photo(_png(home / "q.png", 300, 200))
    assert whyus.photo_path(extra)
    whyus.save_profile(p)
    assert not whyus.photo_path(extra) and whyus.photo_path(
        p["projects"][0]["photo"])
    with pytest.raises(ValueError):
        whyus.store_photo(b"not a picture")
    assert whyus.photo_path("../settings.json") == ""


def test_photo_with_transparency_is_kept(home):
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 40), True)
    pix.clear_with(0)
    name = whyus.store_photo(pix.tobytes("png"))
    assert fitz.Pixmap(whyus.photo_path(name)).n == 3


def _proposal_text(data):
    doc = fitz.open()
    doc.new_page()
    try:
        d = proposal.defaults(doc)
        d.update(data)
        pdf = proposal.make_pdf(doc, d, {"name": "Test Builders"})
        text = "\n".join(pg.get_text() for pg in pdf)
        imgs = sum(len(pg.get_images()) for pg in pdf)
        pdf.close()
        return text, imgs
    finally:
        doc.close()


def test_proposal_has_why_us_before_the_acceptance(home):
    _profile(home)
    text, imgs = _proposal_text({"why_us": "You asked for a named "
                                           "superintendent: it is Test."})
    for want in ("Why Test Builders", "named superintendent",
                 "built schools since 1998", "Certifications and licenses",
                 "Test license CG-000", "Awards", "Test award 2025",
                 "What our customers say", "finished two weeks early",
                 "- Test Person, Test Owner", "Work like this",
                 "Test Elementary addition", "12-classroom wing"):
        assert want in text, want
    assert imgs == 1
    assert text.index("Why Test Builders") < text.index("Acceptance")


def test_proposal_without_a_profile_is_unchanged(home):
    text, imgs = _proposal_text({})
    assert "Why" not in text and imgs == 0 and "Acceptance" in text


def test_why_us_can_be_switched_off_for_a_job(home):
    _profile(home)
    text, imgs = _proposal_text({"show_whyus": False, "why_us": "words"})
    assert "Why Test Builders" not in text and imgs == 0


def test_a_missing_photo_file_does_not_stop_the_proposal(home):
    p = _profile(home)
    os.remove(whyus.photo_path(p["projects"][0]["photo"]))
    text, imgs = _proposal_text({})
    assert "Test Elementary addition" in text and imgs == 0


def test_a_long_profile_flows_onto_more_pages(home):
    whyus.save_profile({"projects": [
        {"name": f"Test project {i}", "description": "Words. " * 60}
        for i in range(12)]})
    doc = fitz.open()
    doc.new_page()
    pdf = proposal.make_pdf(doc, proposal.defaults(doc), {"name": "T"})
    assert pdf.page_count >= 2
    text = "\n".join(pg.get_text() for pg in pdf)
    assert "Test project 11" in text and "Acceptance" in text
    for pg in pdf:                      # nothing runs off the page
        for b in pg.get_text("blocks"):
            assert b[3] <= pg.rect.height - 20, b


# ------------------------------------------------------------------ windows
def test_board_window_lost_reason_meeting_and_hit_tab(qtbot, home):
    from app import bidboard_ui as U
    _board()
    w = U.BidBoard()
    qtbot.addWidget(w)
    w.filter.setCurrentText("Everything")
    row = next(r for r, o in enumerate(w.shown)
               if o["project"] == "Test Depot")
    w.table.selectRow(row)
    got = w.set_status("Lost", None, "Scope", "we left out the canopy")
    assert got["lost_reason"] == "Scope"
    w.table.selectRow(next(r for r, o in enumerate(w.shown)
                           if o["project"] == "Test Depot"))
    status_col = [c[0] for c in U.COLS].index("status")
    assert w.table.item(w.table.currentRow(), status_col).text() == \
        "Lost (scope)"
    w.hit_by.setCurrentIndex(w.hit_by.findData("sector"))
    labels = [w.hit_t.item(r, 0).text() for r in range(w.hit_t.rowCount())]
    assert labels[-1] == "All bids" and "Public" in labels
    reasons = [w.lost_t.item(r, 0).text()
               for r in range(w.lost_t.rowCount())]
    assert reasons == ["Price", "Schedule", "Scope"]
    dlg = w.meeting(show=False)
    dlg.w["with"].setText("Test Person")
    dlg.w["important"].setPlainText("Done by August")
    assert "Done by August" in dlg.copy()
    saved = dlg.save()
    assert saved["meeting"]["important"] == "Done by August"
    w.refresh(saved["id"])
    met_col = [c[0] for c in U.COLS].index("_met")
    assert w.table.item(w.table.currentRow(), met_col).text() == "Yes"


def test_opportunity_window_has_sector_and_lost_reason(qtbot, home):
    from app import bidboard_ui as U
    dlg = U.OpportunityDialog(None, {"project": "Test Job",
                                     "status": "Submitted"}, None, [])
    qtbot.addWidget(dlg)
    assert not dlg.lost_reason.isEnabled()
    dlg.sector.setCurrentText("Public")
    dlg.status.setCurrentText("Lost")
    assert dlg.lost_reason.isEnabled()
    dlg.lost_reason.setCurrentText("Price")
    dlg.lost_note.setText("3% over")
    o = dlg.save()
    assert (o["sector"], o["lost_reason"], o["lost_note"]) == \
        ("Public", "Price", "3% over")


def test_proposal_window_why_us_tab(qtbot, home):
    from app.proposal_ui import ProposalDialog
    B.save({"project": "Test Job", "gc": "Test GC", "meeting": {
        "important": "Done by August", "bid_list": "Test Rival Inc"}})
    doc = fitz.open()
    doc.new_page()
    dlg = ProposalDialog(doc)
    qtbot.addWidget(dlg)
    dlg.why["intro"].setPlainText("Test Builders builds schools.")
    dlg.why_quotes.setPlainText("Great work. | Test Person\nNo name here")
    r = dlg._why_add()
    dlg.why_projects.item(r, 0).setText("Test Gym")
    assert dlg.why_photo(_png(home / "g.png", 400, 300))
    dlg.why_job.setPlainText("Your gym, done by August.")
    notes = dlg.meeting_notes(B.load()[0])
    # the notes are shown to write from - never put on the proposal
    assert "Test Rival Inc" in notes
    assert "Test Rival" not in dlg.values()["why_us"]
    vals = dlg.why_us_values()
    assert vals["quotes"] == [{"text": "Great work.", "who": "Test Person"},
                              {"text": "No name here", "who": ""}]
    assert vals["projects"][0]["name"] == "Test Gym" and \
        vals["projects"][0]["photo"]
    data = dlg.values()
    assert data["show_whyus"] is True and "August" in data["why_us"]
    whyus.save_profile(vals)
    assert whyus.profile()["intro"] == "Test Builders builds schools."
    doc.close()


# ------------------------------------------------------------------ the web
def _web(name, **args):
    from app import webapi
    got = json.loads(webapi.call(name, json.dumps(args)))
    assert got["ok"], got
    return got


def test_web_board_calls(home):
    got = _web("board_list")
    assert got["items"] == [] and got["lost_reasons"][0] == "Price"
    assert ["sector", "Public / private"] in got["by"]
    o = _web("board_save", item={"project": "Test Web Bid", "gc": "Test GC",
                                 "sector": "public", "location": "Aiken, SC",
                                 "status": "Submitted", "amount": "$1,000",
                                 "meeting": {"important": "Speed"}})["item"]
    assert o["sector"] == "Public" and o["state"] == "SC" and \
        o["amount"] == "1000.00" and o["meeting"]["important"] == "Speed"
    o = _web("board_status", id=o["id"], status="Lost",
             lost_reason="Price", lost_note="2% over")["item"]
    assert o["lost_reason"] == "Price"
    hit = _web("board_hit", by="sector")
    assert hit["rows"][0]["label"] == "Public" and hit["rows"][0]["lost"] == 1
    assert hit["lost"][0]["reason"] == "Price"
    bad = json.loads(__import__("app.webapi", fromlist=["call"]).call(
        "board_save", json.dumps({"item": {"project": ""}})))
    assert not bad["ok"] and "name" in bad["error"]
    _web("board_remove", id=o["id"])
    assert _web("board_list")["items"] == []


def test_web_why_us_calls_and_proposal(home, tmp_path):
    pick = _png(tmp_path / "pick.png", 500, 300)
    name = _web("whyus_photo", path=pick)["photo"]
    assert not os.path.exists(pick) and whyus.photo_path(name)
    _web("whyus_set", profile={"intro": "Test Builders.", "projects": [
        {"name": "Test Gym", "description": "On time.", "photo": name}]})
    got = _web("whyus_get")["profile"]
    assert got["intro"] == "Test Builders." and \
        got["projects"][0]["has_photo"]
    src = tmp_path / "job.pdf"
    d = fitz.open()
    d.new_page()
    d.save(str(src))
    _web("proposal_set", path=str(src), out=str(tmp_path / "j2.pdf"),
         fields={"why_us": "Your gym by August.", "show_whyus": True})
    f = _web("proposal_get", path=str(tmp_path / "j2.pdf"))["fields"]
    assert f["why_us"] == "Your gym by August." and f["show_whyus"] is True
    _web("proposal_pdf", path=str(tmp_path / "j2.pdf"),
         out=str(tmp_path / "p.pdf"))
    text = "".join(p.get_text() for p in fitz.open(str(tmp_path / "p.pdf")))
    assert "Your gym by August." in text and "Test Gym" in text
    _web("proposal_set", path=str(tmp_path / "j2.pdf"),
         out=str(tmp_path / "j3.pdf"), fields={"show_whyus": False})
    _web("proposal_pdf", path=str(tmp_path / "j3.pdf"),
         out=str(tmp_path / "p3.pdf"))
    text = "".join(p.get_text() for p in fitz.open(str(tmp_path / "p3.pdf")))
    assert "Test Gym" not in text


def test_web_wiring():
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt")).read().split()
    for m in ("app.bidboard", "app.dashboard", "app.whyus",
              "app.webapi_bidboard", "app.csi", "app.safecell",
              "app.dmoney", "app.settings"):
        assert m in mods, m
    sys.path.insert(0, os.path.join(root, "tools"))
    import build_web_app
    assert "web-bidboard.js" in build_web_app.SCRIPTS
    js = open(os.path.join(root, "web_app", "web-bidboard.js"),
              encoding="utf-8").read()
    from app import webapi
    for name in ("board_list", "board_save", "board_remove", "board_hit",
                 "whyus_get", "whyus_set", "whyus_photo"):
        assert f'"{name}"' in js and name in webapi.CALLS, name
    assert "board_status" in webapi.CALLS
    # the first screen, the iPhone's More tools sheet and the iPad's >>
    # menu carry it
    for w in ("qsWebBidBoardBig", "qsWelcomeTools", "qsBidBoardMenu",
              "qsWebBidBoard2"):
        assert w in js
    phone = open(os.path.join(root, "web_app", "web-phone.js"),
                 encoding="utf-8").read()
    assert '"qsWebBidBoard"' in phone and "qsWebBidBoard: SVG(" in phone
    est = open(os.path.join(root, "web_app", "web-estimate.js"),
               encoding="utf-8").read()
    assert '"show_whyus"' in est and '"why_us"' in est
