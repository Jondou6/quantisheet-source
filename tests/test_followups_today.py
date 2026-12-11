"""Follow-ups due today across every open bid package (made-up bidders;
mail is captured, nothing is sent)."""
import datetime as dt
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest                                                 # noqa: E402

from app import mail                                          # noqa: E402
from app.pm import actions, followups_today as ft             # noqa: E402

TODAY = dt.date(2026, 12, 9)


def _day(n):
    return (TODAY + dt.timedelta(days=n)).isoformat()


class Store:
    connected = False
    name = "Shelter Cove"
    data = {}

    def __init__(self, recs):
        self.recs = recs
        self.saved = []

    def list(self, coll):
        return list(self.recs) if coll == "bidpkg" else []

    def save_record(self, coll, rec):
        self.saved.append((coll, rec.get("title")))
        return rec

    def email_of(self, who):
        return ""


@pytest.fixture(autouse=True)
def _mail(monkeypatch, tmp_path):
    from app import bid_followup, settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {})
    monkeypatch.setattr(bid_followup, "DEFAULT_SENDER",
                        {"name": "Example Builders",
                         "email": "Bids@builder.example"})
    box = []
    monkeypatch.setattr(mail, "OUTBOX", box)
    return box


def _packages():
    return [
        {"title": "Site Utilities", "status": "Open", "due": _day(20),
         "bidders": [{"company": "Dig Co", "contact": "Steve",
                      "email": "est@dig.example", "invited": _day(-4)},
                     {"company": "Pipe Pros", "email": "bid@pipe.example",
                      "invited": _day(-4), "status": "Won't Bid"}]},
        {"title": "Electrical", "status": "Open", "due": _day(1),
         "bidders": [{"company": "Volt LLC", "email": "e@volt.example",
                      "phone": "555-0100", "invited": _day(-1)}]},
        {"title": "Paving", "status": "Closed", "due": _day(20),
         "bidders": [{"company": "Tar Inc", "email": "t@tar.example",
                      "invited": _day(-9)}]},
        {"title": "Painting", "status": "Open", "due": _day(30),
         "bidders": [{"company": "Brush Bros", "email": "b@b.example",
                      "invited": _day(-1)}]},
    ]


def test_scan_finds_what_is_due_in_open_packages_only():
    store = Store(_packages())
    rows = ft.scan(store, TODAY.isoformat())
    assert [x["title"] for x in rows] == ["Site Utilities", "Electrical"]
    assert [d["company"] for d in rows[0]["due"]] == ["Dig Co"]
    assert rows[1]["due"] == [] and rows[1]["calls"][0]["company"] == \
        "Volt LLC"
    assert ft.count(store, TODAY.isoformat()) == 1
    txt = ft.text(rows)
    assert "Email Dig Co: has not opened the invitation." in txt
    assert "Call Volt LLC at 555-0100" in txt
    assert "Only 0 bidding on Electrical." in txt
    assert ft.text([]) == "No follow-ups are due today."


def test_send_all_asks_per_package_and_sends_once(_mail):
    store = Store(_packages())
    asked = []

    def ask(title, options):
        asked.append(title)
        return options[0]
    ctx = actions.Ctx(store, ask=ask)
    assert ft.send_all(ctx, store, TODAY.isoformat()) == 1
    assert len(asked) == 1 and "Dig Co" in asked[0]
    (m,) = _mail
    assert m["to"] == ["est@dig.example"]
    assert m["send_as"] == "Bids@builder.example"
    assert store.saved == [("bidpkg", "Site Utilities")]
    # a second pass the same day sends nothing more
    assert ft.send_all(ctx, store, TODAY.isoformat()) == 0
    assert len(_mail) == 1 and ft.count(store, TODAY.isoformat()) == 0


def test_saying_no_sends_nothing(_mail):
    store = Store(_packages())
    ctx = actions.Ctx(store, ask=lambda title, options: "Cancel")
    assert ft.send_all(ctx, store, TODAY.isoformat()) == 0
    assert _mail == [] and store.saved == []
    assert ft.count(store, TODAY.isoformat()) == 1


def test_home_card_dialog(qtbot, _mail, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox, QWidget

    class Center(QWidget):
        home_dirty = False

        def toast(self, text):
            self.said = text
    c = Center()
    qtbot.addWidget(c)
    c.store = Store(_packages())
    seen = []
    assert ft.run(c, TODAY.isoformat(),
                  ask=lambda box: seen.append(box.informativeText())
                  or False) == 0
    assert "Nothing goes out by itself" in seen[0] and _mail == []
    monkeypatch.setattr(QInputDialog, "getItem",
                        lambda *a, **k: (a[3][0], True))
    assert ft.run(c, TODAY.isoformat(), ask=lambda box: True) == 1
    assert len(_mail) == 1 and c.home_dirty
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: said.append(a[2]))
    assert ft.run(c, TODAY.isoformat()) == 0
    assert "Call Volt LLC" in said[0]
