"""Review Copy (no unit prices), Dec 29 (gap 32): the takeoff and estimate
for a GC or owner with every unit price taken out of the file, checked
after saving; and External Issue no longer keeps a markup's unit cost
(PSFields), scope (PSScope) or audit record (PSAudit)."""
import os

import fitz
import pytest

from app import annotate, estimate, estimate_lines, pdfcore2, reviewcopy

COMP = {"name": "Made Up Builders"}


def _job(note=None, drawn=None):
    d = fitz.open()
    for name in ("A1.1", "A2.1"):
        d.new_page(width=1728, height=1152).insert_text((72, 100), name,
                                                         fontsize=28)
    if drawn:
        d[1].insert_text((72, 400), drawn, fontsize=20)
    annotate.apply_op(d, annotate.new_op(
        "add_polygon", 0, pts=[[200, 300], [800, 300], [800, 900],
                               [200, 900]],
        measure={"type": "area", "value": "1200", "unit": "sq ft",
                 "group": "Slab"},
        fields={"Unit Cost": 7.35, "Product": "4in slab"},
        label="Slab 1,200 SF"))
    annotate.apply_op(d, annotate.new_op(
        "add_line", 1, pts=[[100, 100], [600, 100]],
        measure={"type": "length", "value": "50", "unit": "ft",
                 "group": "Curb"}))
    if note:
        annotate.apply_op(d, annotate.new_op(
            "add_textbox", 1, rect=[100, 300, 600, 360], text=note))
    estimate.set_price(d, "Slab", "area", "sq ft", unit_cost=7.35,
                       code="03 30 00")
    estimate.set_price(d, "Curb", "length", "ft", unit_cost=1250)
    return d


def _blob(path):
    d = fitz.open(path)
    out = []
    for x in range(1, d.xref_length()):
        out.append(d.xref_object(x) or "")
        if d.xref_is_stream(x):
            out.append((d.xref_stream(x) or b"").decode("latin-1"))
    return "".join(out)


def test_rows_have_quantities_and_no_money():
    rows = reviewcopy.rows(_job())
    assert [(r["desc"], float(r["qty"]), r["unit"]) for r in rows] == [
        ("Slab", 1200.0, "sq ft"), ("Curb", 50.0, "ft")]
    assert rows[0]["label"] == "Division 03 - Concrete"
    assert all("cost" not in k and "total" not in k for k in rows[0])


def test_unit_prices_found_everywhere():
    got = [float(p) for p in reviewcopy.unit_prices(_job())]
    assert got == [7.35, 1250.0]


def test_review_copy_has_no_unit_price(tmp_path):
    d = _job()
    out = str(tmp_path / "job - review copy.pdf")
    r = reviewcopy.make(d, out, allow_unprotected=True, comp=COMP)
    assert not r["bad"], r["rows"]
    assert r["lines"] == 2 and r["prices"] == 2
    assert "estimate and prices" in r["left_out"]
    o = fitz.open(out)
    assert o.page_count == 3                  # 2 drawings, then the list
    assert o.embfile_names() == []
    text = o[2].get_text()
    assert "TAKEOFF FOR REVIEW" in text and "1,200.00" in text
    assert "Slab" in text and "Curb" in text and "$" not in text
    # the takeoff markup is kept, its price field isn't
    a = next(a for a in o[0].annots()
             if (a.info.get("subject") or "").startswith("Takeoff:area"))
    for k in pdfcore2.MARKUP_PRIVATE_KEYS:
        assert o.xref_get_key(a.xref, k)[0] == "null"
    blob = _blob(out)
    for leak in ("7.35", "1,250", "1250.00", "Unit Cost", "unit_cost"):
        assert leak not in blob, leak
    # the job itself isn't changed
    assert annotate.fields_of(d, next(d[0].annots())).get("Unit Cost") == 7.35
    assert "quantisheet_estimate.json" in d.embfile_names()


def test_a_note_showing_a_price_is_left_out(tmp_path):
    d = _job(note="Curb priced @ $1,250.00 per run")
    out = str(tmp_path / "rc.pdf")
    r = reviewcopy.make(d, out, allow_unprotected=True, comp=COMP)
    assert not r["bad"], r["rows"]
    assert len(r["dropped"]) == 1 and r["dropped"][0][0] == 2
    assert "Left out 1 markup" in reviewcopy.message(r, "rc.pdf")
    assert "1,250" not in _blob(out)


def test_a_price_left_in_the_drawing_fails_and_deletes_the_copy(tmp_path):
    d = _job(drawn="Allowance $7.35/SF")
    out = str(tmp_path / "rc.pdf")
    r = reviewcopy.make(d, out, allow_unprotected=True, comp=COMP)
    assert r["bad"] and not os.path.exists(out)
    bad = [x for x in r["rows"] if x[0] == "FAIL"]
    assert any("page 2" in x[2] for x in bad)
    assert "wasn't saved" in reviewcopy.message(r, "rc.pdf")


def test_list_only(tmp_path):
    out = str(tmp_path / "list.pdf")
    r = reviewcopy.make(_job(), out, drawings=False, comp=COMP)
    assert not r["bad"], r["rows"]
    o = fitz.open(out)
    assert o.page_count == 1
    assert not any((a.info.get("subject") or "").startswith("Takeoff")
                   for a in o[0].annots())
    assert "7.35" not in _blob(out)


def test_added_line_prices_are_searched_for(tmp_path):
    d = _job()
    estimate_lines.write(d, [{"desc": "Mobilization", "qty": 1,
                              "unit": "LS", "sub": 4321.5}])
    assert 4321.5 in [float(p) for p in reviewcopy.unit_prices(d)]
    rows = reviewcopy.rows(d)
    assert "Mobilization" in [r["desc"] for r in rows]
    out = str(tmp_path / "rc.pdf")
    assert not reviewcopy.make(d, out, allow_unprotected=True,
                               comp=COMP)["bad"]
    assert "4,321.50" not in _blob(out) and "4321.5" not in _blob(out)


def test_external_issue_drops_markup_price_fields(tmp_path):
    d = _job()
    out = str(tmp_path / "ext.pdf")
    pdfcore2.external_issue(d, out, allow_unprotected=True)
    blob = _blob(out)
    assert "Unit Cost" not in blob and "7.35" not in blob
    o = fitz.open(out)
    a = next(o[0].annots())
    assert o.xref_get_key(a.xref, "PSAudit")[0] == "null"


# ---- desktop: File > Export > Review Copy (no unit prices) ---------------------

from test_gui import ANSWERS, win, qapp                    # noqa: E402,F401


def test_desktop_menu_saves_a_checked_copy(win, tmp_path):
    path = str(tmp_path / "job.pdf")
    _job().save(path)
    win.open_path(path)
    acts = [a.text() for a in win.findChildren(
        type(win.menuBar().actions()[0]))]
    assert any("Review Copy (no unit prices)" in t for t in acts)
    out = str(tmp_path / "job - review copy.pdf")
    r = win.export_review_copy(out, drawings=True, ask=False)
    assert r and not r["bad"] and fitz.open(out).page_count == 3
    assert "7.35" not in _blob(out)
    assert win.export_review_copy(path, drawings=True, ask=False) is None
