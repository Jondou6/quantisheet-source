"""Dec 12: the Estimating Link link - takeoff items mapped
to Job Cost phase / item, rows per sheet with a QS ref, the file kept up to
date, and the way back from a Job Cost line to the markups."""
import csv
import os

import pytest

fitz = pytest.importorskip("fitz")

from app import annotate, settings, weblink                      # noqa: E402
from app import estlink as SE                            # noqa: E402
from tests.estimate_helpers import area, blank_doc               # noqa: E402


@pytest.fixture(autouse=True)
def _home(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(settings, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(settings, "set", lambda k, v: store.__setitem__(k, v))
    yield store


def _job():
    d = blank_doc()
    d.new_page(width=1224, height=792)
    area(d, "Gyp board 5/8", 10, 12)                    # 120 sf, sheet 1
    area(d, "Gyp board 5/8", 5, 4, x0=300)              # 20 sf, sheet 1
    area(d, "Gyp board 5/8", 10, 10, page=1)            # 100 sf, sheet 2
    area(d, "Slab on grade", 20, 30, page=1, x0=400)    # 600 sf
    return d


def test_unmapped_items_are_listed_not_exported():
    rows, missing = SE.rows(_job())
    assert rows == [] and missing == ["Gyp board 5/8", "Slab on grade"]


def test_rows_per_sheet_with_refs_and_links(tmp_path):
    d = _job()
    SE.set_mapping("Gyp board 5/8", "9250", "100", "5/8 type X gyp",
                   doc=d)
    pdf = str(tmp_path / "Job 12.pdf")
    rows, missing = SE.rows(d, pdf)
    assert missing == ["Slab on grade"]
    assert [(r["Phase"], r["Item"], r["Takeoff Quantity"], r["Sheet"])
            for r in rows] == [("9250", "100", 140.0, 1),
                               ("9250", "100", 100.0, 2)]
    r = rows[0]
    assert r["Unit"] == "sq ft"
    assert r["QS Ref"] == SE.ref_for("Gyp board 5/8", "sq ft", 0)
    assert r["Description"] == f"5/8 type X gyp [{r['QS Ref']}]"
    assert r["Open in QuantiSheet"].startswith("quantisheet://open?path=")
    assert r["Open in QuantiSheet"].endswith("&ref=" + r["QS Ref"])
    # whole job: one row
    rows, _ = SE.rows(d, pdf, by_sheet=False)
    assert [r["Takeoff Quantity"] for r in rows] == [240.0]
    assert rows[0]["Location"] == "" and rows[0]["Sheet"] == ""


def test_mapping_lives_in_the_job_and_the_company_library(_home):
    d = _job()
    SE.set_mapping("Slab on grade", "3300", "200", doc=d)
    # the job carries it (another PC, the web app)
    data = d.tobytes()
    d2 = fitz.open("pdf", data)
    _home.clear()
    assert SE.suggest("slab  on GRADE", doc=d2)["item"] == "200"
    # and a new job on this PC gets it from the library
    SE.set_mapping("Slab on grade", "3300", "200", doc=d)
    assert SE.suggest("Slab on grade")["phase"] == "3300"
    # blanks forget it
    SE.set_mapping("Slab on grade", "", "", doc=d)
    assert SE.suggest("Slab on grade", doc=d) == {"phase": "", "item": "",
                                                  "desc": ""}


def test_csi_code_suggests_a_phase():
    assert SE.suggest("Footings", "03 30 00")["phase"] == "3300"
    assert SE.suggest("Gyp", "092116")["phase"] == "9210"
    assert SE.suggest("Mystery", "nope")["phase"] == ""


def test_refs_are_stable_and_found():
    d = _job()
    ref = SE.ref_for("Gyp board 5/8", "sq ft", 1)
    assert ref == SE.ref_for("gyp  board 5/8", "SQ FT", 1)
    assert ref != SE.ref_for("Gyp board 5/8", "sq ft", 0)
    g = SE.find(d, f"5/8 type X gyp [{ref.lower()}]")
    assert g["page"] == 1 and len(g["refs"]) == 1
    whole = SE.find(d, SE.ref_for("Gyp board 5/8", "sq ft", None))
    assert whole["page"] is None and len(whole["refs"]) == 3
    assert SE.find(d, "QS-000000") is None and SE.find(d, "hello") is None


def test_write_xlsx_and_csv(tmp_path):
    d = _job()
    SE.set_mapping("Gyp board 5/8", "9250", "100", doc=d)
    SE.set_mapping("=HYPERLINK(\"x\")", "1", "1", doc=d)
    out = str(tmp_path / "jobcost.csv")
    n, missing = SE.write(out, d, str(tmp_path / "j.pdf"))
    assert n == 2 and missing == ["Slab on grade"]
    with open(out, encoding="utf-8-sig") as f:
        got = list(csv.reader(f))
    assert got[0] == SE.HEADERS and got[1][:2] == ["9250", "100"]
    xl = str(tmp_path / "jobcost.xlsx")
    SE.write(xl, d)
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(xl)
    assert wb.sheetnames == ["Estimating Link", "Not mapped yet",
                             "How to import"]
    ws = wb["Estimating Link"]
    assert [c.value for c in ws[1]] == SE.HEADERS
    assert ws.max_row == 3


def test_formula_text_is_kept_as_text():
    assert SE._safe_cell("=1+1") == "'=1+1"
    assert SE._safe_cell("@x") == "'@x"
    assert SE._safe_cell("quantisheet://open?x") == "quantisheet://open?x"
    assert SE._safe_cell(5) == 5


def test_kept_up_to_date(tmp_path):
    d = _job()
    SE.set_mapping("Slab on grade", "3300", "200", doc=d)
    pdf, out = str(tmp_path / "j.pdf"), str(tmp_path / "live.csv")
    assert SE.update(d, pdf) is None and not os.path.exists(out)
    SE.set_link(pdf, out)
    assert SE.link_for(pdf) == out
    assert SE.update(d, pdf) is None
    first = open(out, encoding="utf-8-sig").read()
    assert ",600.0," in first
    area(d, "Slab on grade", 10, 10, page=1, x0=900)    # revised
    assert SE.update(d, pdf) is None
    assert ",700.0," in open(out, encoding="utf-8-sig").read()
    SE.set_link(pdf, None)
    assert SE.link_for(pdf) is None


def test_paste_text():
    d = _job()
    SE.set_mapping("Slab on grade", "3300", "200", doc=d)
    rows, _ = SE.rows(d)
    t = SE.paste_text(rows)
    lines = t.strip().split("\r\n")
    assert lines[0].split("\t") == SE.HEADERS[:6]
    assert lines[1].split("\t")[:4][:2] == ["3300", "200"]


def test_drill_down_link_round_trip(tmp_path, _home):
    pdf = tmp_path / "Job.pdf"
    _job().save(str(pdf))
    ref = SE.ref_for("Gyp board 5/8", "sq ft", 1)
    link = SE.drill_link(str(pdf), ref)
    assert weblink.path_from(link) == os.path.normpath(str(pdf))
    assert weblink.ref_from(link) == ref
    assert weblink.files(["qs", link]) == [os.path.normpath(str(pdf))]
    assert SE.take_drill(str(pdf)) == ref          # handed to the window
    assert SE.take_drill(str(pdf)) == ""           # once
    SE.remember_drill(str(pdf), ref)
    _home[SE.PENDING]["at"] -= 3600                # an old one is ignored
    assert SE.take_drill(str(pdf)) == ""
    assert weblink.ref_from("quantisheet://open?path=x&ref=nonsense") == ""


def test_counts_are_each():
    d = blank_doc()
    for x in (100, 200, 300):
        annotate.apply_op(d, annotate.new_op(
            "add_count", 0, pt=[x, 100], n=1, group="Duplex outlet",
            measure={"type": "count", "value": 1, "unit": "ea",
                     "group": "Duplex outlet"}))
    SE.set_mapping("Duplex outlet", "16100", "10", doc=d)
    rows, missing = SE.rows(d)
    assert not missing
    assert [(r["Takeoff Quantity"], r["Unit"]) for r in rows] == [(3, "EA")]


def test_web_engine_calls(tmp_path):
    """The web app's Estimate > Estimating Link runs these (web-estimate.js)."""
    from app import webapi
    job, nxt = str(tmp_path / "job.pdf"), str(tmp_path / "next.pdf")
    _job().save(job)
    got = webapi.estlink(job)
    assert [i["group"] for i in got["items"]] == ["Gyp board 5/8",
                                                  "Slab on grade"]
    assert got["rows"] == [] and len(got["missing"]) == 2
    webapi.estlink_map(job, nxt, [{"group": "Slab on grade",
                                    "phase": "3300", "item": "200"}])
    got = webapi.estlink(nxt)
    assert [(r["Phase"], r["Item"]) for r in got["rows"]] == [("3300",
                                                               "200")]
    assert "Open in QuantiSheet" not in got["rows"][0]
    out = str(tmp_path / "s.xlsx")
    assert webapi.estlink_file(nxt, out)["rows"] == 1
    f = webapi.estlink_find(nxt, got["rows"][0]["QS Ref"])
    assert f["found"] and f["page"] == 1 and len(f["rects"]) == 1
    assert webapi.estlink_find(nxt, "QS-ABCDEF")["found"] is False
