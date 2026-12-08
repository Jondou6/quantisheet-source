"""Company Directory (plan item 23): search that forgives typos, word
order, trade names and phone formats; changing several companies at once.
Made-up companies and people."""
import os

import pytest

from app import settings, subdir

PEOPLE = [
    {"company": "Example Electric Co", "contact": "Pat Sample",
     "trade": "Electrical", "division": "26", "city": "Columbia",
     "state": "SC", "phone": "(803) 555-0100", "email": "pat@example.com"},
    {"company": "Sample Mechanical LLC", "contact": "Lee Tester",
     "trade": "Mechanical", "division": "23", "city": "Charlotte",
     "state": "NC", "phone": "704.555.0111", "email": "lee@example.org"},
    {"company": "Made-Up Interiors", "contact": "Sam Placeholder",
     "trade": "Drywall and ceilings", "division": "09", "city": "Columbia",
     "state": "SC", "phone": "803-555-0122", "email": ""},
    {"company": "Test Site Works", "contact": "Jo Example",
     "trade": "Grading", "division": "31", "city": "Greenville",
     "state": "SC", "phone": "8645550133", "email": "jo@example.net",
     "certs": "DBE"},
]


@pytest.fixture
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    for p in PEOPLE:
        subdir.upsert(dict(p))
    return subdir.load()


def names(rows):
    return [c["company"] for c in rows]


def test_exact_search_still_works(book):
    assert names(subdir.search("electric")) == ["Example Electric Co"]
    assert names(subdir.search("Example Electric")) == ["Example Electric Co"]
    assert names(subdir.search("")) == sorted(c["company"] for c in PEOPLE)
    assert subdir.search("zzzzqq") == []
    assert subdir.did_you_mean("electric") == ""


def test_a_typo_still_finds_it_and_says_what_it_used(book):
    assert names(subdir.search("electricle")) == ["Example Electric Co"]
    assert names(subdir.search("mechancal")) == ["Sample Mechanical LLC"]
    assert names(subdir.search("Colombia drywal")) == ["Made-Up Interiors"]
    assert "for 'electricle'" in subdir.did_you_mean("electricle")


def test_words_in_any_order(book):
    assert names(subdir.search("columbia electric")) == \
        ["Example Electric Co"]
    assert names(subdir.search("sc pat")) == ["Example Electric Co"]


def test_a_trade_by_its_other_names(book):
    assert names(subdir.search("hvac")) == ["Sample Mechanical LLC"]
    assert names(subdir.search("sheetrock")) == ["Made-Up Interiors"]
    assert names(subdir.search("excavation")) == ["Test Site Works"]


def test_phone_typed_any_way(book):
    assert names(subdir.search("803-555-0100")) == ["Example Electric Co"]
    assert names(subdir.search("(704) 555 0111")) == \
        ["Sample Mechanical LLC"]
    assert names(subdir.search("864 555 0133")) == ["Test Site Works"]


def test_exact_matches_come_before_close_ones(book):
    subdir.upsert({"company": "Another Sample", "trade": "Electrician"})
    got = names(subdir.search("electrical"))
    assert got[0] == "Example Electric Co" and "Another Sample" in got


def test_filters_still_apply_with_text(book):
    assert names(subdir.search("columbia", division="26")) == \
        ["Example Electric Co"]
    assert subdir.search("electricle", state="NC") == []


def test_change_several_at_once(book):
    ids = [c["id"] for c in book if c["state"] == "SC"]
    n = subdir.update_many(ids, {"state": "north carolina",
                                 "division": "9", "favorite": True},
                           add_certs=["DBE", "MBE"])
    assert n == 3
    after = {c["company"]: c for c in subdir.load()}
    assert after["Example Electric Co"]["state"] == "NC"
    assert after["Example Electric Co"]["division"] == "09"
    assert after["Example Electric Co"]["favorite"] is True
    assert after["Test Site Works"]["certs"] == "DBE, MBE"       # no double
    assert after["Sample Mechanical LLC"]["division"] == "23"   # untouched
    assert after["Example Electric Co"]["phone"] == "(803) 555-0100"
    assert subdir.update_many(ids, {"state": "NC"}) == 0        # no change


def test_only_the_safe_fields_change_in_bulk(book):
    with pytest.raises(ValueError):
        subdir.update_many([book[0]["id"]], {"email": "x@example.com"})
    assert subdir.load()[0]["email"] == "pat@example.com"


def test_delete_several(book):
    ids = [c["id"] for c in book[:2]]
    assert subdir.remove_many(ids) == 2
    assert len(subdir.load()) == 2
    assert subdir.remove_many(ids) == 0


def test_window_selects_several_and_edits_them(book, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    _app = QApplication.instance() or QApplication([])
    from app.subdir_ui import BulkDialog, DirectoryWidget
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.Yes))
    w = DirectoryWidget()
    assert w.edit_many({"city": "Nowhere"}) == 0         # nothing selected
    w.text.setText("colombia")
    w.refresh()
    assert w.table.rowCount() == 2 and "columbia" in w.note.text()
    w.table.selectAll()
    assert len(w.selected_ids()) == 2
    assert w.edit_many({"city": "Lexington"}, []) == 2
    assert sorted(c["city"] for c in subdir.load()).count("Lexington") == 2
    d = BulkDialog(w, 2)
    assert d.values() == ({}, [])
    d.rows["state"][0].setChecked(True)
    d.rows["state"][1].setText("ga")
    d.rows["certs"][0].setChecked(True)
    assert d.values() == ({"state": "ga"}, ["MBE"])
    w.text.setText("lexington")
    w.refresh()
    w.table.selectAll()
    assert w.favorite() is True
    assert sum(1 for c in subdir.load() if c.get("favorite")) == 2
    assert w.delete() == 2 and len(subdir.load()) == 2
