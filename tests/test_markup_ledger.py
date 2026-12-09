"""Sealed Markup History (plan item 18, step 5): records chain together,
and a changed, removed or reordered record, or markups changed without a
record, is caught. A made-up sheet and made-up names."""
import json

import fitz
import pytest

from app import embfiles, markup_ledger as L


def _sheet():
    d = fitz.open()
    p = d.new_page(width=800, height=600)
    a = p.add_rect_annot(fitz.Rect(100, 100, 300, 200))
    a.set_info(content="Example note one", title="Pat Sample")
    a.update()
    return d


def _add(d, x=400, text="Example note two"):
    p = d[0]
    a = p.add_rect_annot(fitz.Rect(x, 100, x + 80, 180))
    a.set_info(content=text, title="Lee Tester")
    a.update()


def _three(d):
    L.record(d, "Pat Sample", now="2026-12-01T08:00:00+00:00")
    _add(d)
    L.record(d, "Lee Tester", now="2026-12-02T09:00:00+00:00")
    p = d[0]
    first = next(p.annots())
    first.set_info(content="Example note one, reworded")
    first.update()
    L.record(d, "Pat Sample", "after the meeting",
             now="2026-12-03T10:00:00+00:00")


def _tamper(d, fn):
    data = json.loads(bytes(embfiles.get(d, L.FILE)).decode())
    fn(data)
    embfiles.put(d, L.FILE, json.dumps(data).encode(), "x")


def test_off_until_the_first_record():
    d = _sheet()
    assert not L.is_on(d) and not L.auto(d) and L.seal(d) == ""
    assert L.summary(L.verify(d)).startswith("No sealed history")
    assert L.before_save(d, "Pat Sample") is None and not L.is_on(d)


def test_records_say_who_and_what_and_chain():
    d = _sheet()
    _three(d)
    recs = L.read(d)["records"]
    assert [r["by"] for r in recs] == ["Pat Sample", "Lee Tester",
                                       "Pat Sample"]
    assert recs[0]["counts"] == {"added": 1, "changed": 0, "removed": 0}
    assert recs[1]["counts"] == {"added": 1, "changed": 0, "removed": 0}
    assert recs[2]["counts"] == {"added": 0, "changed": 1, "removed": 0}
    assert recs[1]["prev"] == recs[0]["code"] and recs[0]["prev"] == ""
    assert "Lee Tester: 1 added" in L.line(recs[1])
    assert L.line(recs[2]).endswith("after the meeting")
    v = L.verify(d)
    assert v["ok"] and v["records"] == 3
    assert "Intact" in L.summary(v) and "match the last record" in \
        L.summary(v)
    assert L.record(d, "Pat Sample") is None          # nothing changed
    assert len(L.seal(d)) == 19 and L.seal(d).count("-") == 3


@pytest.mark.parametrize("what", ["reword", "rename", "drop", "swap",
                                  "drop_last_keep_state"])
def test_a_changed_removed_or_reordered_record_is_caught(what):
    d = _sheet()
    _three(d)

    def fn(data):
        r = data["records"]
        if what == "reword":
            r[1]["counts"]["added"] = 0
        elif what == "rename":
            r[0]["by"] = "Someone Else"
        elif what == "drop":
            del r[1]
        elif what == "swap":
            r[0], r[1] = r[1], r[0]
        else:
            del r[2]
    _tamper(d, fn)
    v = L.verify(d)
    assert not v["ok"] and L.summary(v).startswith("NOT INTACT")


def test_markups_changed_without_a_record_are_listed():
    d = _sheet()
    _three(d)
    _add(d, 600, "Slipped in elsewhere")
    v = L.verify(d)
    assert v["ok"]                                    # the chain is fine
    assert [r[2] for r in v["since"]["added"]] == \
        ["Square: Slipped in elsewhere"]
    assert "1 markup change since the last record" in L.summary(v)


def test_a_rebuilt_history_does_not_end_in_the_seal_you_kept():
    d = _sheet()
    _three(d)
    kept = L.seal(d)
    assert L.verify(d, kept)["ok"]
    assert L.verify(d, kept.lower().replace("-", " "))["ok"]
    embfiles.delete(d, L.FILE)                        # thrown away...
    L.record(d, "Someone Else", now="2026-12-04T00:00:00+00:00")
    assert L.verify(d)["ok"]                          # ...looks fine alone
    v = L.verify(d, kept)
    assert not v["ok"] and "seal code doesn't match" in v["problems"][0]


def test_record_on_every_save_and_it_survives_a_reopen(tmp_path):
    d = _sheet()
    L.record(d, "Pat Sample", force=True)
    L.set_auto(d, True)
    _add(d)
    rec = L.before_save(d, "Lee Tester")
    assert rec["n"] == 2 and rec["by"] == "Lee Tester"
    assert L.before_save(d, "Lee Tester") is None     # no change, no record
    f = str(tmp_path / "s.pdf")
    d.save(f)
    e = fitz.open(f)
    v = L.verify(e)
    assert v["ok"] and v["records"] == 2 and L.auto(e)
    assert not any(v["since"].values())


def test_a_damaged_history_is_reported_and_never_added_to():
    d = _sheet()
    L.record(d, "Pat Sample")
    embfiles.put(d, L.FILE, b"{not json", "x")
    v = L.verify(d)
    assert not v["ok"] and "can't be read" in v["problems"][0]
    with pytest.raises(ValueError):
        L.record(d, "Pat Sample")
    assert L.before_save(d) is None


def test_window_and_a_record_at_each_save(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QMessageBox
    _app = QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    settings.set("author", "Pat Sample")
    from app.main_window import MainWindow
    from app import annotate
    w = MainWindow()
    f = str(tmp_path / "Example sheet.pdf")
    _sheet().save(f)
    assert w.open_path(f)
    assert w.command("Sealed Markup History") is not None
    from app.markup_ledger_ui import open_dialog
    dlg = open_dialog(w, show=False)
    assert "Press Record Now" in dlg.seal.text() and not dlg.auto.isEnabled()
    rec = dlg.record_now("issued for pricing")
    assert rec["by"] == "Pat Sample" and dlg.list.count() == 1
    assert dlg.record_now("") is None
    assert "Nothing changed" in dlg.status.text()
    dlg.auto.setChecked(True)
    doc = w._view.doc
    annotate.apply_op(doc, annotate.new_op(
        "add_rect", 0, rect=[400, 300, 500, 380]))
    w._view.dirty = True
    assert w.save_file()
    doc = w._view.doc
    recs = L.read(doc)["records"]
    assert len(recs) == 2 and recs[1]["counts"]["added"] == 1
    again = L.verify(fitz.open(f), L.seal(doc))
    assert again["ok"] and not any(again["since"].values())
    w._view.dirty = False
    w.close()
