"""Count From a Typed List (made-up sheets)."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, autocount, typed_count as tc       # noqa: E402
from test_gui import ANSWERS, qapp, win                       # noqa: E402,F401

WORDS = [("WC", 60, 100), ("WC", 140, 100), ("WC-2", 220, 100),
         ("LAV", 300, 100), ("EXIT", 380, 100), ("EXIT", 60, 200),
         ("FD", 140, 200), ("FD-1", 220, 200), ("P-1", 300, 200),
         ("P-2", 380, 200), ("P-10", 460, 200), ("WC", 460, 420)]


def _doc(pages=1):
    d = fitz.open()
    for _ in range(pages):
        pg = d.new_page(width=612, height=500)
        for t, x, y in WORDS:
            pg.insert_text((x, y), t, fontsize=9)
    return d


@pytest.fixture(autouse=True)
def _plan(monkeypatch):
    # the bottom strip stands in for a schedule
    monkeypatch.setattr(autocount, "_in_plan_area",
                        lambda page, rects: [r for r in rects if r[1] < 300])


def test_parse_lines():
    rows, bad = tc.parse("Water closets: WC, WC-#\n"
                         "Exit signs = EXIT\n"
                         "- P-#\n"
                         "2. floor drains\n"
                         "Toilet\n"
                         "LAV, SK\n"
                         "water closets: again\n"
                         "::\n\n")
    assert [(r["name"], r["labels"], r["guessed"]) for r in rows] == [
        ("Water closets", ["WC", "WC-#"], False),
        ("Exit signs", ["EXIT"], False),
        ("P-#", ["P-#"], False),
        ("floor drains", ["FD", "FD-#"], True),
        ("Toilet", ["WC", "WC-#"], True),
        ("LAV", ["LAV", "SK"], False)]
    assert bad == ["::"]
    assert tc.parse("")[0] == []


def test_find_counts_each_line_once():
    rows, _ = tc.parse("Water closets: WC, WC-#\nExit signs = EXIT\n"
                       "P-#\nfloor drains\nToilet\nUrinals: UR")
    rows, info = tc.find(_doc(), rows)
    got = {r["name"]: len(r["hits"]) for r in rows}
    assert got == {"Water closets": 3, "Exit signs": 2, "P-#": 3,
                   "floor drains": 2, "Toilet": 0, "Urinals": 0}
    wc = rows[0]
    assert wc["left_out"] == 1                     # the one in the schedule
    assert wc["by_label"] == {"WC": 2, "WC-#": 1}
    # "Toilet" looks for the same labels: those places are already counted
    assert rows[4]["by_label"] == {"WC": 0, "WC-#": 0}
    said = tc.lines(rows)
    assert said[0] == ("Water closets: 3, 1 more in schedules or notes "
                       "left out")
    assert said[3] == "floor drains: 2 (looked for FD, FD-#)"


def test_marks_one_item_a_line_across_pages():
    doc = _doc(2)
    rows, _ = tc.parse("Water closets: WC, WC-#\nExit signs = EXIT\nUR")
    rows, _ = tc.find(doc, rows)
    made = tc.marks(doc, rows)
    for pno, kind, payload in made:
        annotate.apply_op(doc, annotate.new_op(kind, pno, **payload))
    names = {}
    for it in annotate.takeoff_items(doc):
        names[it["group"]] = names.get(it["group"], 0) + it["value"]
    assert names == {"Water closets": 6, "Exit signs": 4}
    one, _ = tc.find(doc, tc.parse("EXIT")[0], pages=[1])
    assert len(one[0]["hits"]) == 2


def test_stop(monkeypatch):
    rows, _ = tc.parse("WC\nEXIT\nFD")
    rows, info = tc.find(_doc(), rows, progress=lambda i, n, r: i < 1)
    assert info.get("stopped") and "hits" not in rows[1]
    assert tc.marks(_doc(), rows)


def test_dialog(win, tmp_path, monkeypatch):
    from app import typed_count_ui as ui
    from PySide6.QtCore import Qt
    path = str(tmp_path / "typed-list.pdf")
    _doc().save(path)
    win.open_path(path)
    d = ui.open_dialog(win, show=False,
                       text="Water closets: WC, WC-#\nExit signs = EXIT\nUR")
    assert d.find() == 5
    assert d.table.rowCount() == 3 and d.count_btn.isEnabled()
    assert "Nothing found for: UR" in d.summary.text()
    assert d.table.item(2, 0).checkState() == Qt.Unchecked
    d.table.item(1, 0).setCheckState(Qt.Unchecked)        # skip exit signs
    assert "3 to count in 1 item" in d.summary.text()
    assert d.count() == 3
    items = annotate.takeoff_items(win._view.doc)
    assert {it["group"] for it in items} == {"Water closets"}
    assert len(items) == 3
    win.undo()
    assert not annotate.takeoff_items(win._view.doc)
