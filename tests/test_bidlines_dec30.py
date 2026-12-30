"""Gap 37 of the auto takeoff comparison (Dec 30): each line of the bid
form tagged by where its number comes from (from drawings, from spec, by a
sub, not ours), and the lines nobody tagged flagged (bidlines.py, its
window and its web calls)."""
import json
import os
import sys

import pytest

fitz = pytest.importorskip("fitz")
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from app import annotate, autocount, bidlines as BL  # noqa: E402

ROWS = [("1", "Mobilization per Section 01 50 00", "LS", "1"),
        ("2", "Duplex Receptacle", "EA", "40"),
        ("3", "Owner Allowance for Signage", "LS", "1"),
        ("4", "Fire Sprinkler System", "LS", "1"),
        ("5", "Concrete Sidewalk", "SF", "1200")]


def bid_form_page(doc):
    pg = doc.new_page()
    pg.insert_text((50, 50), "BID FORM - SCHEDULE OF PRICES", fontsize=12)
    cols = [50, 90, 330, 380, 430, 500, 570]
    heads = ["Item", "Description", "Unit", "Qty", "Unit Price", "Amount"]
    y0, h, n = 80, 22, len(ROWS) + 1
    for i in range(n + 1):
        pg.draw_line((cols[0], y0 + i * h), (cols[-1], y0 + i * h))
    for x in cols:
        pg.draw_line((x, y0), (x, y0 + n * h))
    for j, t in enumerate(heads):
        pg.insert_text((cols[j] + 3, y0 + 15), t, fontsize=8)
    for i, r in enumerate(ROWS, 1):
        for j, t in enumerate(r):
            pg.insert_text((cols[j] + 3, y0 + i * h + 15), t, fontsize=8)
    pg.insert_text((330, y0 + n * h + 20), "TOTAL BASE BID $ ________",
                   fontsize=9)
    return pg


def job(path=None):
    doc = fitz.open()
    bid_form_page(doc)
    doc.new_page(width=1224, height=792)
    hits = [{"page": 1, "rect": [100 + i * 30, 100, 110 + i * 30, 110]}
            for i in range(3)]
    for p, k, pl in autocount.count_marks(hits, "Duplex Receptacle", doc):
        annotate.apply_op(doc, annotate.new_op(k, p, **pl), fresh=True)
    if path:
        doc.save(path)
    return doc


def test_lines_read_from_the_form():
    lines = BL.read_lines(job())
    assert [(x["no"], x["desc"], x["unit"], x["qty"]) for x in lines] == [
        (n, d, u, float(q)) for n, d, u, q in ROWS]
    assert lines[1]["key"] == "no:2"


def test_suggestions_and_what_is_open():
    doc = job()
    rs = BL.rows(doc, BL.read_lines(doc))
    by = {r["no"]: r for r in rs}
    assert by["1"]["source"] == "spec" and by["1"]["suggested"]
    assert by["2"]["source"] == "drawings"
    assert by["2"]["item"] == "Duplex Receptacle"
    assert by["3"]["source"] == "not ours"
    assert by["4"]["source"] == "" and "not tagged" in by["4"]["problem"]
    assert all(r["problem"] for r in rs)          # nothing confirmed yet
    assert "not tagged or not confirmed" in BL.summary_text(rs)


def test_tags_confirmed_kept_and_cleared(tmp_path):
    p = str(tmp_path / "job.pdf")
    job(p)
    doc = fitz.open(p)
    lines = BL.read_lines(doc)
    BL.keep_lines(doc, lines)
    BL.set_tags(doc, {"no:4": {"source": "sub"},
                      "no:2": {"source": "drawings",
                               "item": "Duplex Receptacle"},
                      "no:5": {"source": "drawings", "item": "Sidewalk"}})
    doc.saveIncr()
    doc.close()
    doc = fitz.open(p)
    assert BL.read(doc)["lines"] == lines
    open_, summary = BL.check(doc, lines)
    probs = {r["no"]: r["problem"] for r in open_}
    assert "no sub named" in probs["4"]
    assert "no item 'Sidewalk'" in probs["5"]
    assert "2" not in probs
    assert summary["drawings"] == 2 and summary["sub"] == 1
    BL.set_tags(doc, {"no:4": {"source": "sub", "sub": "ABC Fire"},
                      "no:5": {"source": ""}})
    open_, _ = BL.check(doc, lines)
    probs = {r["no"]: r["problem"] for r in open_}
    assert "4" not in probs and "not tagged" in probs["5"]
    rows = BL.export_rows(BL.rows(doc, lines))
    assert rows[0][4] == "Comes from" and rows[4][4] == "By a sub"
    assert rows[1][4] == "From spec (suggested)"


def test_window(qtbot, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QWidget
    from app import bidlines_ui as UI

    class Win(QWidget):
        class _view:
            doc = job()
        edited = 0

        def _doc_edited(self):
            Win.edited += 1

    w = Win()
    qtbot.addWidget(w)
    dlg = UI.BidLinesDialog(w)
    qtbot.addWidget(dlg)
    assert dlg.table.rowCount() == 5 and Win.edited == 1
    dlg.table.cellWidget(3, 4).setCurrentIndex(
        dlg.table.cellWidget(3, 4).findData("sub"))
    dlg.table.item(3, 6).setText("ABC Fire")
    dlg.save()
    tags = BL.read(w._view.doc)["tags"]
    assert set(tags) == {"no:4"} and tags["no:4"]["sub"] == "ABC Fire"
    dlg.confirm_all()
    assert set(BL.read(w._view.doc)["tags"]) == {"no:1", "no:2", "no:3",
                                                  "no:4"}
    assert dlg.table.item(1, 8).text() == ""
    out = dlg.export(str(tmp_path / "lines.xlsx"))
    assert os.path.getsize(out) > 0
    form = fitz.open()
    bid_form_page(form)
    fp = str(tmp_path / "form.pdf")
    form.save(fp)
    assert len(dlg.read_file(fp)) == 5


def test_bid_form_autopilot_counts_untagged_lines(tmp_path):
    from app import bidform_auto
    doc = job()
    fp = str(tmp_path / "form.pdf")
    form = fitz.open()
    bid_form_page(form)
    form.save(fp)
    got = bidform_auto.run(doc, fp, str(tmp_path / "out.pdf"))
    msg = [m for ok, m in got["check"] if "bid form line" in m]
    assert msg and msg[0].startswith("5 of 5 bid form line(s) not tagged")


def _call(name, **kw):
    from app import webapi
    return json.loads(webapi.call(name, json.dumps(kw)))


def test_web_calls(tmp_path):
    p = str(tmp_path / "job.pdf")
    job(p)
    got = _call("lines_read", path=p)
    assert len(got["rows"]) == 5 and "Duplex Receptacle" in got["item_names"]
    out = str(tmp_path / "out.pdf")
    got = _call("lines_save", path=p, out=out, lines=got["lines"],
                tags={"no:3": {"source": "not ours", "note": "owner"}})
    assert got["rows"][2]["confirmed"] and "1 not ours" in got["summary"]
    assert BL.read(fitz.open(out))["tags"]["no:3"]["note"] == "owner"


def test_store_build_only():
    def mods(n):
        with open(os.path.join(ROOT, "tools", n)) as f:
            return {x.strip() for x in f if x.strip() and
                    not x.startswith("#")}
    assert "app.bidlines" in mods("web_modules_store.txt")
    assert "app.bidlines" not in mods("web_modules.txt")
