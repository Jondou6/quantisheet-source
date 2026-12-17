"""Linked bid forms (Dec 7): a bid form PDF linked to its spreadsheet once
is filled again, and its math checked, every time the spreadsheet is
saved. Made-up forms and companies only."""
import json
import os
from decimal import Decimal

import fitz
import pytest

from app import bidform_fill as BF
from app import bidform_link as BL
from test_bidform_fill import (ITEMS, TOTAL, make_form, make_sheet,
                               make_two_page_form)


@pytest.fixture(autouse=True)
def _own_settings(monkeypatch):
    from app import settings
    store = {}
    monkeypatch.setattr(settings, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(settings, "set", lambda k, v: store.__setitem__(
        k, json.loads(json.dumps(v))))
    return store


def _price(path, item, price):
    """The estimator changes a unit price and saves (Excel's way: the
    result of the formula isn't kept by this writer, so QuantiSheet works
    it out)."""
    from openpyxl import load_workbook
    wb = load_workbook(str(path))
    ws = wb["Bid Form"]
    for r in ws.iter_rows():
        if r[0].value == item:
            r[5].value = price
    wb.save(str(path))


def _linked(tmp_path, fields=False):
    pdf = make_form(tmp_path / "form.pdf", fields=fields)
    sheet = make_sheet(tmp_path / "bid.xlsx")
    out = str(tmp_path / "form - filled.pdf")
    res = BF.run(pdf, sheet, out)
    link = BL.add(pdf, sheet, out, pages=res["form"]["pages"])
    BL.embed(out, link)
    return pdf, sheet, out, link


def _total(path):
    doc = fitz.open(path)
    for p in doc:
        for w in p.widgets() or []:
            if w.field_name in ("qs_total", "TotalBox"):
                return BF.num(doc.xref_get_key(w.xref, "V")[1])
    return None


def test_link_is_kept_and_written_into_the_filled_pdf(tmp_path):
    pdf, sheet, out, link = _linked(tmp_path)
    assert [x["id"] for x in BL.links()] == [link["id"]]
    assert BL.embedded(fitz.open(out)) == {"sheet": "bid.xlsx", "pages": [0],
                                           "only_form": False,
                                           "pdf": "form.pdf"}
    # the same filled PDF linked again replaces the link
    BL.add(pdf, sheet, out)
    assert len(BL.links()) == 1
    assert BL.remove(BL.links()[0]["id"]) and BL.links() == []


def test_the_bid_form_as_issued_is_never_the_one_written(tmp_path):
    pdf = make_form(tmp_path / "form.pdf")
    sheet = make_sheet(tmp_path / "bid.xlsx")
    with pytest.raises(BL.LinkError, match="new file"):
        BL.add(pdf, sheet, pdf)


def test_saving_the_spreadsheet_fills_the_pdf_again(tmp_path):
    pdf, sheet, out, link = _linked(tmp_path)
    before = open(pdf, "rb").read()
    assert BL.changed(link) is None and _total(out) == TOTAL
    _price(sheet, "B-02", 40)                     # was 38.50 on 420 LF
    assert BL.changed(link) is not None
    res = BL.refill(link)
    new_total = TOTAL + Decimal("630.00")
    assert res["check"]["ok"], res["check"]["problems"]
    assert _total(out) == new_total
    assert "updated from bid.xlsx" in res["message"] and \
        "$" + f"{new_total:,.2f}" in res["message"]
    assert open(pdf, "rb").read() == before        # the issued form untouched
    assert BL.changed(link) is None                # this save is filled
    assert BL.embedded(fitz.open(out))["sheet"] == "bid.xlsx"
    assert link["last"]["ok"] and link["last"]["total"] == str(new_total)


def test_a_mismatch_comes_back_as_the_red_list(tmp_path):
    from openpyxl import load_workbook
    pdf, sheet, out, link = _linked(tmp_path)
    wb = load_workbook(sheet)
    ws = wb["Bid Form"]
    ws.cell(row=ws.max_row, column=7).value = 12345     # a typed-over total
    wb.save(sheet)
    res = BL.refill(link)
    assert not res["check"]["ok"]
    assert "check these" in res["message"] and "$12,345.00" in res["message"]


def test_filled_pdf_open_elsewhere_is_said_plainly(tmp_path, monkeypatch):
    pdf, sheet, out, link = _linked(tmp_path)
    _price(sheet, "B-02", 40)

    def locked(a, b):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(BL.os, "replace", locked)
    with pytest.raises(BL.LinkError, match="open in another program"):
        BL.refill(link)
    assert _total(out) == TOTAL
    assert not [n for n in os.listdir(tmp_path) if n.startswith(".qs-refill")]


def test_watch_waits_for_the_save_to_settle(tmp_path):
    pdf, sheet, out, link = _linked(tmp_path)
    w = BL.Watch(settle=1.5)
    assert w.poll(0.0, [link]) == []
    _price(sheet, "B-02", 40)
    assert w.poll(10.0, [link]) == []               # just seen: wait
    assert w.poll(10.5, [link]) == []
    assert [x["id"] for x in w.poll(11.6, [link])] == [link["id"]]
    BL.refill(link)
    assert w.poll(20.0, [link]) == []               # nothing new since


def test_desktop_watcher_fills_on_save(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import bidform_link_ui
    pdf, sheet, out, link = _linked(tmp_path)
    told, now = [], [0.0]
    w = bidform_link_ui.BidFormWatcher(None, lambda t, ok: told.append(
        (t, ok)), clock=lambda: now[0])
    assert w.timer.isActive() and sheet in w.fs.files()
    assert w.tick() == []
    _price(sheet, "B-02", 40)
    now[0] = 5.0
    assert w.tick() == []
    now[0] = 7.0
    got = w.tick()
    assert len(got) == 1 and got[0][1] is True
    assert "updated from bid.xlsx" in told[-1][0]
    assert _total(out) == TOTAL + Decimal("630.00")
    assert BL.links()[0]["last"]["ok"] is True      # kept for next time
    w.timer.stop()


def test_web_remembers_the_link_and_fills_again_in_place(tmp_path):
    from app import webapi
    pdf = make_form(tmp_path / "f.pdf", before=1)
    sheet = make_sheet(tmp_path / "b.xlsx")
    job1 = str(tmp_path / "job1.pdf")
    got = json.loads(webapi.call("bidform_fill", json.dumps(
        {"path": pdf, "out": job1, "sheet": sheet, "remember": True,
         "sheet_name": "Our Bid.xlsx"})))
    assert got["ok"] and got["math_ok"]
    got = json.loads(webapi.call("bidform_link_get", json.dumps(
        {"path": job1})))
    assert got["link"]["sheet"] == "Our Bid.xlsx" and \
        got["link"]["pages"] == [2]
    # Fill from Linked Excel: the job as it is (already filled) again
    _price(sheet, "B-02", 40)
    job2 = str(tmp_path / "job2.pdf")
    got = json.loads(webapi.call("bidform_fill", json.dumps(
        {"path": job1, "out": job2, "sheet": sheet, "pages": "2",
         "remember": True, "sheet_name": "Our Bid.xlsx"})))
    assert got["ok"] and got["math_ok"], got
    assert Decimal(got["total_pdf"]) == TOTAL + Decimal("630.00")
    doc = fitz.open(job2)
    names = [w.field_name for w in doc[1].widgets()]
    assert len(names) == len(set(names)) == len(ITEMS) * 2 + 1   # no doubles
    # a job never linked says so
    got = json.loads(webapi.call("bidform_link_get", json.dumps(
        {"path": pdf})))
    assert got["ok"] and got["link"] is None


def test_last_filled_is_shown_right_after_linking(tmp_path):
    pdf, sheet, out, link = _linked(tmp_path)
    assert BL.links()[0]["last"]["when"]


def test_linked_refill_with_only_the_form_pages_keeps_page_two(tmp_path):
    # Chief, Dec 7: "Save only the bid form pages" + "keep it up to date"
    # lost the second page's boxes on every refill (the form lists no
    # fields, like the Metropolitan scan)
    spec = make_two_page_form(tmp_path / "spec.pdf", before=2)
    sheet = make_sheet(tmp_path / "bid.xlsx")
    out = str(tmp_path / "Bid Form - filled.pdf")
    res = BF.run(spec, sheet, out, only_form=True)
    assert res["check"]["ok"], res["check"]["problems"]
    link = BL.add(spec, sheet, out, pages=res["form"]["pages"],
                  only_form=True)
    BL.embed(out, link)
    for price in (40, 41):
        _price(sheet, "B-02", price)
        got = BL.refill(link)
        assert got["check"]["ok"], got["check"]["problems"]
        doc = fitz.open(out)
        assert doc.page_count == 2
        assert all(len(list(p.widgets())) > 1 for p in doc)
        doc.close()
    assert _total(out) == TOTAL + Decimal("1050.00")     # 420 LF x $2.50


def _watcher(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import bidform_link_ui
    pdf, sheet, out, link = _linked(tmp_path)
    told, now = [], [0.0]
    w = bidform_link_ui.BidFormWatcher(None, lambda t, ok: told.append(
        (t, ok)), clock=lambda: now[0])
    w.timer.stop()
    return w, sheet, out, told, now


def test_a_locked_pdf_is_said_once_and_tried_again_later(tmp_path,
                                                         monkeypatch):
    # Chief, Dec 7: the filled PDF open in a PDF reader brought up a new warning
    # every ~4 seconds (6 in 25 seconds)
    w, sheet, out, told, now = _watcher(tmp_path, monkeypatch)
    real = BL.os.replace
    tries = []

    def locked(a, b):
        tries.append(1)
        raise PermissionError(13, "in use")
    monkeypatch.setattr(BL.os, "replace", locked)
    _price(sheet, "B-02", 40)
    t = 0.0
    while t <= 60:
        now[0] = t
        w.tick()
        t += 2.0
    bad = [x for x in told if not x[1]]
    assert len(bad) == 1, told
    assert "open in another program" in bad[0][0]
    assert "keeps trying" in bad[0][0] and "next save" not in bad[0][0]
    assert 2 <= len(tries) <= 6, tries          # backing off, not every tick
    # closed in the reader: the next try works and the notice is cleared
    monkeypatch.setattr(BL.os, "replace", real)
    while t <= 200 and not (told and told[-1][1]):
        now[0] = t
        w.tick()
        t += 2.0
    assert told[-1][1] is True and "updated" in told[-1][0]
    assert not w.failing
    assert _total(out) == TOTAL + Decimal("630.00")


def test_a_new_save_while_locked_is_tried_at_once_and_said_once(
        tmp_path, monkeypatch):
    w, sheet, out, told, now = _watcher(tmp_path, monkeypatch)
    monkeypatch.setattr(BL.os, "replace", lambda a, b: (_ for _ in ()).throw(
        PermissionError(13, "in use")))
    _price(sheet, "B-02", 40)
    for t in (0.0, 2.0):
        now[0] = t
        w.tick()
    assert len(w.failing) == 1
    first = w.failing[next(iter(w.failing))]["tries"]
    _price(sheet, "B-02", 41)                   # saved again: no waiting
    for t in (3.0, 5.0):
        now[0] = t
        w.tick()
    assert w.failing[next(iter(w.failing))]["tries"] == first + 1
    assert len([x for x in told if not x[1]]) == 1


def test_reopened_on_the_same_page_even_page_one(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import bidform_link_ui
    pdf, sheet, out, link = _linked(tmp_path)

    class View:
        dirty = False
        page = 0

    class Tab:
        def __init__(self):
            self.path, self.view = out, View()

    class Tabs:
        def __init__(self):
            self.t = [Tab()]

        def count(self):
            return len(self.t)

        def widget(self, i):
            return self.t[i]

    went = []

    class Win:
        tabs = Tabs()

        def close_tab(self, i):
            self.tabs.t.pop(i)

        def open_path(self, p):
            self.tabs.t.append(Tab())

        def _go_page(self, i):
            went.append(i)

    w = bidform_link_ui.BidFormWatcher(None, lambda t, ok: None)
    w.timer.stop()
    w.win = Win()
    _price(sheet, "B-02", 40)
    text, ok = w.fill(BL.links()[0])
    assert ok, text
    assert went == [0]


def test_a_missing_spreadsheet_is_said_once_and_marked(tmp_path, monkeypatch):
    # Chief, Dec 7 retest: a deleted, moved or renamed spreadsheet was
    # silent in the background
    from app import bidform_link_ui
    w, sheet, out, told, now = _watcher(tmp_path, monkeypatch)
    before = open(out, "rb").read()
    away = str(tmp_path / "moved.xlsx")
    os.replace(sheet, away)
    t = 0.0
    while t <= 60:
        now[0] = t
        w.tick()
        t += 2.0
    bad = [x for x in told if not x[1]]
    assert len(bad) == 1, told
    assert "isn't there any more" in bad[0][0] and "moved, renamed" in \
        bad[0][0]
    assert open(out, "rb").read() == before            # PDF left alone
    lst = bidform_link_ui.LinkedBidForms(None, watcher=w)
    assert lst.table.item(0, 4).text() == "SPREADSHEET NOT FOUND"
    # back as it was: the notice clears, nothing to fill
    os.replace(away, sheet)
    now[0] = t
    w.tick()
    assert told[-1][1] is True and "is back" in told[-1][0]
    assert not w.failing
    lst.load()
    assert lst.table.item(0, 4).text() != "SPREADSHEET NOT FOUND"
    # gone again, then back changed: filled from it
    os.replace(sheet, away)
    now[0] = t + 100
    w.tick()
    _price(away, "B-02", 40)
    os.replace(away, sheet)
    for dt in (102, 104, 106):
        now[0] = t + dt
        w.tick()
    assert told[-1][1] is True and "updated" in told[-1][0]
    assert _total(out) == TOTAL + Decimal("630.00")
