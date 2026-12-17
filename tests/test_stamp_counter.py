"""Stamps that count up by themselves (Dec 10: other PDF programs have them):
{number} and {letter} in a word stamp go 1, 2, 3 and A, B, C each time the
stamp is placed. Made-up stamps and blank pages only."""
import datetime
import json
import os
import sys

import fitz
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import stampkit, webapi, webapi_pdf  # noqa: E402,F401


@pytest.fixture
def home(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def _doc(n=3):
    d = fitz.open()
    for _ in range(n):
        d.new_page(width=612, height=792)
    return d


def test_number_and_letter_are_filled_in():
    when = datetime.datetime(2026, 12, 10, 9, 5)
    f = stampkit.fill
    assert f("RFI-{number}", number=7) == "RFI-7"
    assert f("RFI-{number:3}", number=7) == "RFI-007"
    assert f("Detail {LETTER}", number=3) == "Detail C"
    assert f("{letter}{number} {date}", number=27, when=when) == \
        "AA27 Dec 10, 2026"
    # a stamp with neither is filled as before
    assert f("RECEIVED {date}", when=when) == "RECEIVED Dec 10, 2026"


def test_letters_count_like_spreadsheet_columns():
    assert [stampkit.letters(n) for n in (1, 2, 26, 27, 52, 53, 702, 703)] == \
        ["A", "B", "Z", "AA", "AZ", "BA", "ZZ", "AAA"]
    assert all(stampkit.number_of(stampkit.letters(n)) == n
               for n in range(1, 800))


def test_each_placing_counts_one_up_and_the_library_remembers(home):
    s = stampkit.add_text("Photo No", "PHOTO {number}\n{date}", "Blue")
    plain = stampkit.add_text("Seen", "SEEN\n{date}", "Red")
    assert stampkit.counts(s) and not stampkit.counts(plain)
    assert stampkit.next_number(s) == 1
    d = _doc()
    seen = []
    real = stampkit.text_png
    try:
        stampkit.text_png = lambda text, *a, **k: (seen.append(text),
                                                   real(text, *a, **k))[1]
        for pno in (0, 0, 1):
            # the same (old) copy of the stamp each time, as "keep using
            # this stamp" passes it
            assert stampkit.place(d, pno, fitz.Rect(100, 100, 101, 101), s)
    finally:
        stampkit.text_png = real
    assert [t.splitlines()[0] for t in seen] == ["PHOTO 1", "PHOTO 2",
                                                 "PHOTO 3"]
    assert stampkit.next_number(stampkit.find(s["id"])) == 4
    assert sum(1 for p in d for _a in p.annots()) == 3
    # a preview does not use up a number
    stampkit.preview_png(stampkit.find(s["id"]))
    stampkit.picture(stampkit.find(s["id"]))
    assert stampkit.next_number(stampkit.find(s["id"])) == 4
    # a stamp that does not count keeps no count
    stampkit.place(d, 2, fitz.Rect(100, 100, 101, 101), plain)
    assert "next" not in stampkit.find(plain["id"])
    # the count is in the saved library file
    with open(os.path.join(stampkit.folder(), "stamps.json"),
              encoding="utf-8") as f:
        kept = {x["name"]: x for x in json.load(f)}
    assert kept["Photo No"]["next"] == 4


def test_next_number_can_be_set_by_number_or_letter(home):
    s = stampkit.add_text("Detail", "DETAIL {letter}", "Green")
    assert stampkit.next_number(stampkit.set_next(s["id"], "12")) == 12
    assert stampkit.next_number(stampkit.set_next(s["id"], "D")) == 4
    assert stampkit.next_number(stampkit.set_next(s["id"], 1)) == 1
    for bad in ("", "soon", "0", "-3", str(stampkit.MAX_NEXT + 1)):
        with pytest.raises(stampkit.StampError):
            stampkit.set_next(s["id"], bad)
    plain = stampkit.add_text("Seen", "SEEN", "Red")
    with pytest.raises(stampkit.StampError):
        stampkit.set_next(plain["id"], 5)
    # changing the words keeps the count
    stampkit.set_next(s["id"], 9)
    stampkit.change_text(s["id"], "DETAIL {letter}\n{date}")
    assert stampkit.next_number(stampkit.find(s["id"])) == 9


def test_the_web_version_counts_too(home, tmp_path):
    def call(fn, **args):
        got = json.loads(webapi.call(fn, json.dumps(args)))
        assert got["ok"], got
        return got
    sid = call("stamp_add_text", name="RFI No", text="RFI-{number:3}",
               color="Red")["id"]
    row = next(x for x in call("stamps_list")["stamps"] if x["id"] == sid)
    assert row["next"] == 1
    assert all(x["next"] is None for x in call("stamps_list")["stamps"]
               if x["id"] != sid)
    src = str(tmp_path / "in.pdf")
    _doc().save(src)
    for i in range(2):
        out = str(tmp_path / f"out{i}.pdf")
        call("stamp_place", path=src, out=out, id=sid, page=0)
        src = out
    row = next(x for x in call("stamps_list")["stamps"] if x["id"] == sid)
    assert row["next"] == 3
    assert call("stamp_set_next", id=sid, next="10")["next"] == 10
    assert len(list(fitz.open(src)[0].annots())) == 2
    js = open(os.path.join(os.path.dirname(__file__), "..", "web_app",
                           "web-pdf.js"), encoding="utf-8").read()
    assert '"stamp_set_next"' in js and "{number}" in js


# ---- the desktop ---------------------------------------------------------------

from test_gui import ANSWERS, win, qapp  # noqa: F401,E402


def test_the_stamp_window_shows_the_count_and_sets_it(win):
    from app import stampkit_ui
    s = stampkit.add_text("Photo No", "PHOTO {number}", "Blue")
    stampkit.set_next(s["id"], 5)
    dlg = stampkit_ui.StampPicker(win)
    names = [dlg.list.item(i).text() for i in range(dlg.list.count())]
    assert "Photo No  (next: 5)" in names
    dlg.list.setCurrentRow(names.index("Photo No  (next: 5)"))
    assert dlg.next_btn.isEnabled()
    ANSWERS["text"] = "40"
    dlg._next()
    assert stampkit.next_number(stampkit.find(s["id"])) == 40
    dlg.list.setCurrentRow(0)                # a starter stamp: no count
    assert not dlg.next_btn.isEnabled()
    word = stampkit_ui.WordStampDialog(win)
    word.text.setPlainText("")
    labels = [b.text() for b in word.findChildren(type(dlg.next_btn))]
    assert "Number (1, 2, 3)" in labels and "Letter (A, B, C)" in labels
