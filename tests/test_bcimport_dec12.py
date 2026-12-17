"""Bid Network into the Bid Board (Dec 12, Jon: "build it all"):
invitation emails, the Bid Board export
file, and Sync with the Model Cloud sign-in. Made-up projects and companies."""
import csv
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import bcimport, bidboard as B, bidinvite, extnames, settings  # noqa: E402

OPP = "5f1e2d3c4b5a69788796a5b4"


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {})


EMAIL = f"""Hi,

Pat Lee from Example Builders invited you to bid on Riverside Clinic
Addition.

Trade: Drywall & Framing
Bids Due: December 18, 2026 2:00 PM EST
Job Walk: December 9, 2026 10:00 AM
Location: 100 Sample St, Exampleville, SC 29000

View the opportunity:
{extnames.BID_NETWORK_LINK}{OPP}/info

Download files: https://example.com/files/abc
"""


def test_invitation_email_from_bidnet():
    d, found = bidinvite.parse(
        "Invitation to Bid: Riverside Clinic Addition",
        f"Example Builders via {extnames.BID_NETWORK_SENDER}",
        "no-reply@" + extnames.BID_NETWORK_LINK.split("/")[2].split(".", 1)[1], EMAIL)
    assert d["project"] == "Riverside Clinic Addition"
    assert d["gc"] == "Example Builders"
    assert d["due"] == "2026-12-18" and d["due_time"].startswith("2:00")
    assert d["trade"].startswith("Drywall")
    assert d["location"] == "Exampleville, SC"
    assert d["plan_links"].splitlines()[0] == bcimport.LINK + OPP
    assert "example.com/files" in d["plan_links"]
    assert d["notes"].startswith("Bid Network invitation")
    assert {"project", "gc", "due"} <= set(found)


def test_other_emails_are_left_alone():
    assert bcimport.email_hints("ITB: School", "Pat", "pat@gc.com",
                                "Bids due Dec 4") == {}


def test_status_words():
    s = bcimport.status_of
    assert s("WON") == "Won" and s("LOST") == "Lost"
    assert s("UNKNOWN", "SUBMITTED_ACTIVE") == "Submitted"
    assert s("UNDECIDED_ACTIVE_ORPHAN") == "Undecided"
    assert s("Declined") == "Declined" and s("Bidding") == "Accepted"
    assert s("") == "Undecided"


def _csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    return str(path)


HEAD = ["Name", "Client", "Trade", "Due Date", "Status", "City", "State",
        "Assigned To", "Opportunity ID"]


def test_export_file_imported_and_merged(tmp_path):
    p = _csv(tmp_path / "bb.csv", [
        ["Bid Board export"], HEAD,
        ["Riverside Clinic Addition", "Example Builders", "Drywall",
         "12/18/2026 2:00 PM", "Undecided", "Exampleville", "SC", "Sam",
         OPP],
        ["Harbor Fire Station", "Sample Construction", "Framing",
         "2026-12-22", "Submitted", "Sampletown", "NC", "", ""],
        ["", "", "", "", "", "", "", "", ""],
        ["", "orphan row", "", "", "", "", "", "", ""]])
    drafts, skipped = bcimport.read_table(p)
    assert skipped == 1 and len(drafts) == 2
    a = drafts[0]
    assert a["due"] == "2026-12-18" and a["due_time"] == "2:00 PM"
    assert a["location"] == "Exampleville, SC"
    assert a["plan_links"] == bcimport.LINK + OPP
    assert drafts[1]["status"] == "Submitted"
    done = bcimport.merge(drafts)
    assert done == {"added": 2, "updated": 0, "same": 0}
    items = B.load()
    assert len(items) == 2
    # our own work on it is kept; a later export updates the dates only
    o = next(i for i in items if i["project"].startswith("Riverside"))
    o["amount"] = "125000"
    o["status"] = "Accepted"
    B.save(o)
    drafts[0]["due"] = "2026-12-19"
    drafts[0]["amount"] = "1"
    done = bcimport.merge(drafts)
    assert done == {"added": 0, "updated": 1, "same": 1}
    o = next(i for i in B.load() if i["project"].startswith("Riverside"))
    assert o["due"] == "2026-12-19" and o["amount"] == "125000.00"
    assert o["status"] == "Accepted"            # "Undecided" doesn't undo it
    assert "1 brought up to date" in bcimport.summary(done)


def test_excel_export(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    import datetime as dt
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(HEAD)
    ws.append(["Mill Lofts", "Example Builders", "Paint",
               dt.datetime(2027, 1, 7, 14, 0), "Won", "Exampleville", "SC",
               "", ""])
    p = str(tmp_path / "bb.xlsx")
    wb.save(p)
    drafts, _s = bcimport.read_table(p)
    assert drafts[0]["due"] == "2027-01-07"
    assert drafts[0]["due_time"] == "02:00 PM" or \
        drafts[0]["due_time"] == "2:00 PM"
    assert drafts[0]["status"] == "Won"


def test_not_a_bid_board_file(tmp_path):
    p = _csv(tmp_path / "x.csv", [["a", "b"], ["1", "2"]])
    with pytest.raises(B.BoardError):
        bcimport.read_table(p)
    with pytest.raises(B.BoardError):
        bcimport.read_table(str(tmp_path / "x.pdf"))


def test_sync_reads_the_api_pages():
    pages = [
        {"results": [
            {"id": OPP, "name": "Riverside Clinic Addition",
             "client": {"company": {"name": "Example Builders"},
                        "lead": {"firstName": "Pat", "lastName": "Lee"}},
             "dueAt": "2026-12-18T19:00:00.000Z", "tradeName": "Drywall",
             "location": {"streetNumber": "100", "streetName": "Sample St",
                          "city": "Exampleville", "state": "SC",
                          "zip": "29000"},
             "workflowBucket": "UNDECIDED_ACTIVE_ORPHAN",
             "outcome": {"state": "UNKNOWN"}},
            {"id": "x", "name": "Old", "isArchived": True}],
         "pagination": {"nextUrl": extnames.MODEL_CLOUD_API +
                        extnames.BID_NETWORK_API +
                        "?cursorState=abc"}},
        {"results": [{"id": "6a" * 12, "name": "Harbor Fire Station",
                      "client": {"company": {"name": "Sample Co"}},
                      "outcome": {"state": "WON"}}],
         "pagination": {}}]
    calls = []

    def call(method, url, params=None):
        calls.append((method, url, params))
        return pages[len(calls) - 1]
    drafts = bcimport.fetch(call=call)
    assert len(calls) == 2 and calls[0][1] == bcimport.API
    assert calls[1][1].endswith("cursorState=abc")
    assert [d["project"] for d in drafts] == ["Riverside Clinic Addition",
                                              "Harbor Fire Station"]
    a = drafts[0]
    assert a["gc"] == "Example Builders" and a["trade"] == "Drywall"
    assert a["address"] == "100 Sample St, Exampleville, SC 29000"
    assert a["due"] in ("2026-12-18", "2026-12-19")
    assert "Invited by Pat Lee" in a["notes"]
    assert drafts[1]["status"] == "Won"
    assert bcimport.merge(drafts)["added"] == 2
    # synced again: same opportunity found by its link, nothing doubled
    assert bcimport.merge(drafts)["added"] == 0
    assert len(B.load()) == 2


def test_bid_board_window_button(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    said = []
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(
            lambda *a, **k: said.append(a[2]) or 0))
    from app import bidboard_ui
    w = bidboard_ui.BidBoard()
    p = _csv(tmp_path / "bb.csv", [HEAD, [
        "Riverside Clinic Addition", "Example Builders", "Drywall",
        "12/18/2026", "Undecided", "Exampleville", "SC", "", OPP]])
    done = w.from_bc("file", p, show=False)
    assert done["added"] == 1 and w.table.rowCount() == 1
    assert "1 added" in w.note.text()
    # sync without an Model Cloud sign-in says what to do
    assert w.from_bc("sync") is None
    assert "Model Cloud Link" in said[-1]
