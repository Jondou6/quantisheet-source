"""Compare Revisions for the web build (Dec 10): webapi_pdf.compare_overlay
on two made-up issues of a set."""
import os
import sys

import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("cv2")

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools", "web_test"))

from app import webapi_pdf  # noqa: E402
import compare_made_up  # noqa: E402


def test_overlay_of_two_issues(tmp_path):
    old, new = compare_made_up.make(str(tmp_path))
    out = str(tmp_path / "out.pdf")
    r = webapi_pdf.compare_overlay(new, old, out, open_is_newer=True)
    rows = {x["sheet"]: x for x in r["rows"]}
    assert list(rows) == ["A-101", "A-102", "A-103"]
    assert rows["A-101"]["changes"] >= 1
    assert rows["A-102"]["what"] == "no change found"
    assert rows["A-103"]["what"] == "added sheet"
    assert r["changed"] == 2 and r["pages"] == 3 and not r["left_out"]
    doc = fitz.open(out)
    assert doc.page_count == 3
    clouds = [a for a in doc[0].annots() or []
              if a.type[1] == "Square"]     # Dec 29: + numbers and summary
    assert len(clouds) == rows["A-101"]["changes"]
    # the plot moved 9 points between issues: lined up, so the clouds are
    # on the added room and the removed door, not the whole sheet
    assert rows["A-101"]["pct"] < 25
    assert not list(doc[1].annots() or [])
    assert [t[1].split(" - ")[0] for t in doc.get_toc() if t[0] == 1] == \
        ["A-101", "A-102", "A-103"]
    # the two issues themselves were only read
    assert fitz.open(old).page_count == 2 and fitz.open(new).page_count == 3


def test_the_other_way_round(tmp_path):
    old, new = compare_made_up.make(str(tmp_path))
    out = str(tmp_path / "out.pdf")
    r = webapi_pdf.compare_overlay(old, new, out, open_is_newer=False)
    assert [x["what"] for x in r["rows"]][1:] == ["no change found",
                                                  "added sheet"]


def test_long_sets_are_cut_off_and_said(tmp_path):
    old, new = compare_made_up.make(str(tmp_path))
    out = str(tmp_path / "out.pdf")
    r = webapi_pdf.compare_overlay(new, old, out, max_pages=2)
    assert len(r["rows"]) == 2 and r["left_out"] == 1


def test_no_other_file(tmp_path):
    old, _new = compare_made_up.make(str(tmp_path))
    with pytest.raises(ValueError):
        webapi_pdf.compare_overlay(old, str(tmp_path / "none.pdf"),
                                   str(tmp_path / "o.pdf"))
