"""Fill Bid Form from Excel on the kinds of forms Chief's 8-form test
(Dec 8) found missed. Each test fails on the code before the fix. Made-up
forms and companies only (tests/bidform_forms.py)."""
from decimal import Decimal

import fitz
import pytest

import bidform_forms as F
from app import bidform_fill as BF
from test_bidform_fill import make_form, make_sheet


def _vals(path):
    doc = fitz.open(path)
    out = {}
    for p in doc:
        for w in p.widgets() or []:
            out[w.field_name] = (BF.num(doc.xref_get_key(w.xref, "V")[1]),
                                 p.number, fitz.Rect(w.rect))
    return out


# 1. rows with no ruled lines between them ------------------------------------------

@pytest.mark.parametrize("ruled,dollars", [(False, True), (False, False),
                                           (True, True)])
def test_form_without_row_lines_gets_every_line_total_and_alternates(
        tmp_path, ruled, dollars):
    pdf = F.ejcdc_form(tmp_path / "f.pdf", ruled=ruled, dollars=dollars)
    sheet = F.ejcdc_sheet(tmp_path / "b.xlsx")
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    items = F.ejcdc_items()
    assert len(c["lines"]) == 31 and res["form"]["pages"] == [0, 1]
    assert all(x["ext_pdf"] is not None for x in c["lines"])
    total = sum(F.ext(q, p) for *_a, q, p in items)
    assert c["total_pdf"] == total
    assert [a["no"] for a in c["after"]] == ["A1-1", "A1-2", "A2-1"]
    assert [a["amount_pdf"] for a in c["after"]] == [
        F.ext(q, p) for *_a, q, p in F.EJCDC_ALTS]
    # each amount sits in its own row, in the right column
    v = _vals(tmp_path / "o.pdf")
    p20, pg, r = v["qs_price_20"]
    assert pg == 1 and F.X[4] < r.x0 < F.X[5] and p20 == items[19][4]
    e20 = v["qs_ext_20"]
    assert F.X[5] < e20[2].x0 < F.X[6]
    assert abs(e20[2].y0 - r.y0) < 1          # same row as its unit price


def test_form_pages_found_without_ruled_rows(tmp_path):
    pdf = F.ejcdc_form(tmp_path / "f.pdf")
    doc = fitz.open(pdf)
    assert BF.guess_form_pages(doc, 31) == [0, 1]


# 2. one money column, lump sum -----------------------------------------------------

@pytest.mark.parametrize("scan", [False, True])
def test_lump_sum_form_fills_only_the_cost_column_and_its_total(tmp_path,
                                                                scan):
    pdf = F.lump_form(tmp_path / "f.pdf", scan=scan)
    # a sheet with unit price and extended columns, as Chief's run had
    items = [(n, d, 1, u, float(c)) for n, d, u, c in F.LUMP]
    sheet = make_sheet(tmp_path / "b.xlsx", items=items)
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert c["total_pdf"] == F.LUMP_TOTAL
    v = _vals(tmp_path / "o.pdf")
    assert not [n for n in v if n.startswith("qs_price")]   # nothing on "LS"
    for name, (_val, _p, r) in v.items():
        assert r.x0 >= F.LX[3] - 1, name          # every box in Cost
    assert v["qs_total"][0] == F.LUMP_TOTAL


def test_a_box_over_printed_words_fails_the_check(tmp_path):
    # the old reading: the two right-hand columns taken as unit price and
    # amount - the unit price box lands on "LS"
    pdf = F.lump_form(tmp_path / "f.pdf")
    sheet = F.lump_sheet(tmp_path / "b.xlsx")
    doc = fitz.open(pdf)
    form = BF.find_lines(doc)
    for ln in form["lines"]:
        ln["rect_price"] = fitz.Rect(F.LX[2], ln["rect_ext"].y0, F.LX[3],
                                     ln["rect_ext"].y1)
    s = BF.read_sheet(sheet)
    pairs, _n = BF.match(doc, form, s)
    plan = BF.fill(doc, s, pairs, form)
    c = BF.check(doc, s, plan)
    assert not c["ok"]
    assert any("over words printed" in p for p in c["problems"])


def test_a_box_out_of_its_column_fails_the_check(tmp_path):
    pdf = make_form(tmp_path / "f.pdf")
    sheet = make_sheet(tmp_path / "b.xlsx")
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"))
    assert res["check"]["ok"]
    doc = fitz.open(str(tmp_path / "o.pdf"))
    for w in doc[0].widgets():
        if w.field_name == "qs_ext_B_03":
            w.rect = fitz.Rect(w.rect) + (-160, 0, -160, 0)
            w.update()
    c = BF.check(doc, BF.read_sheet(sheet), res["fill"])
    assert any("isn't in its column" in p for p in c["problems"])


# 3. unit prices with more than 2 decimals ------------------------------------------

def test_unit_price_with_four_decimals_is_printed_in_full(tmp_path):
    items = [("B-01", "Mobilization", 1, "LS", 5000),
             ("B-02", "Made-up pipe", 82, "LF", 10.0575),
             ("B-03", "Made-up valve", 3, "EA", 1200)]
    pdf = make_form(tmp_path / "f.pdf", items=items)
    res = BF.run(pdf, make_sheet(tmp_path / "b.xlsx", items=items),
                 str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    line = c["lines"][1]
    assert line["price"] == Decimal("10.0575")
    assert line["ext_pdf"] == Decimal("824.72")        # 824.715, half up
    doc = fitz.open(str(tmp_path / "o.pdf"))
    w = [w for w in doc[0].widgets() if w.field_name == "qs_price_B_02"][0]
    ap = doc.xref_get_key(w.xref, "AP/N")[1].split()[0]
    assert b"$10.0575" in doc.xref_stream(int(ap))      # what's drawn
    assert w.field_value == "10.0575"                    # what's computed
    assert "AFNumber_Format(4" in (w.script_format or "")
    ext = [w for w in doc[0].widgets() if w.field_name == "qs_ext_B_02"][0]
    assert "qsr(" in ext.script_calc        # rounds 824.71499.. up to .72
    assert BF.money(Decimal("10.0575"), BF._dp(Decimal("10.0575"))) == \
        "$10.0575"


# 4. subtotal, markups, contingency, alternate, grand total -------------------------

@pytest.mark.parametrize("formulas,subtotal_full,scan", [
    (True, True, False), (False, True, False), (True, False, False),
    (True, True, True)])
def test_rows_under_the_items_are_filled_to_the_cent(tmp_path, formulas,
                                                     subtotal_full, scan):
    pdf = F.wwtp_form(tmp_path / "f.pdf", subtotal_full=subtotal_full,
                      scan=scan)
    sheet = F.wwtp_sheet(tmp_path / "b.xlsx", formulas=formulas)
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert len(c["lines"]) == 27
    assert c["total_pdf"] == F.WWTP["subtotal"]
    got = [a["amount_pdf"] for a in c["after"]]
    assert got == [F.WWTP[k] for k in ("mob", "base", "cont", "with_cont",
                                       "alt", "grand")]
    assert BF.final_total(c) == F.WWTP["grand"]
    assert "Grand Total" in BF.summary(res)


def test_sheet_reads_rows_under_the_total(tmp_path):
    s = BF.read_sheet(F.wwtp_sheet(tmp_path / "b.xlsx", formulas=False))
    assert len(s["items"]) == 27 and s["total"] == F.WWTP["subtotal"]
    assert [(a["kind"], a.get("pct")) for a in s["after"]] == [
        ("markup", "3.5"), ("total", None), ("markup", "10"),
        ("total", None), ("alt", None), ("total", None)]


def test_a_spreadsheet_total_that_does_not_add_up_is_flagged(tmp_path):
    from openpyxl import load_workbook
    sheet = F.wwtp_sheet(tmp_path / "b.xlsx", formulas=False)
    wb = load_workbook(sheet)
    ws = wb.active
    for row in ws.iter_rows():
        if row[1].value == "Base Bid Total":
            row[5].value = 1277000          # typed over
    wb.save(sheet)
    res = BF.run(F.wwtp_form(tmp_path / "f.pdf"), sheet,
                 str(tmp_path / "o.pdf"))
    assert not res["check"]["ok"]
    assert any("Base Bid Total" in p and "$1,277,000.00" in p
               for p in res["check"]["problems"])


# 5. a sheet with only a Cost column ------------------------------------------------

def test_sheet_with_only_a_cost_column(tmp_path):
    s = BF.read_sheet(F.lump_sheet(tmp_path / "b.xlsx"))
    assert len(s["items"]) == 9 and s["total"] == F.LUMP_TOTAL
    assert s["items"][2]["price"] == Decimal("288750.5")
    res = BF.run(F.lump_form(tmp_path / "f.pdf"), str(tmp_path / "b.xlsx"),
                 str(tmp_path / "o.pdf"))
    assert res["check"]["ok"], res["check"]["problems"]
    assert res["check"]["total_pdf"] == F.LUMP_TOTAL


# ---- Chief's rerun on 783b783 (Dec 8) -----------------------------------------------

@pytest.mark.parametrize("desc", ["Owner's Allowance for unforeseen work",
                                  "Allowance (Total, printed by the Owner)"])
@pytest.mark.parametrize("fields", [False, True])
def test_a_printed_allowance_line_is_a_line_not_the_total(tmp_path, desc,
                                                          fields):
    # the Metropolitan Addendum regression: A-33 (printed $100,000.00) was
    # taken as the total row and the total written over it
    from test_bidform_fill import ITEMS, TOTAL
    items = list(ITEMS) + [("B-08", desc, 1, "LS", 100000)]
    pdf = make_form(tmp_path / "f.pdf", items=items, printed={7: 100000},
                    fields=fields)
    res = BF.run(pdf, make_sheet(tmp_path / "b.xlsx", items=items),
                 str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert len(c["lines"]) == 8 and c["lines"][-1]["printed"]
    assert c["total_pdf"] == TOTAL + 100000
    v = _vals(tmp_path / "o.pdf")
    total = v.get("TotalBox") or v["qs_total"]
    assert total[2].y0 > 80 + 30 + 20 * 8           # under the A-33 row


@pytest.mark.parametrize("first", [18, 22])
def test_table_running_on_without_headings_and_article_paragraphs(tmp_path,
                                                                  first):
    # Textile-Court-type form: items on the next page without the headings
    # again, numbered paragraphs (4.01, 6.01) not taken as rows
    pdf = F.ejcdc_real_form(tmp_path / "f.pdf", first=first)
    res = BF.run(pdf, F.ejcdc_sheet(tmp_path / "b.xlsx"),
                 str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert [x["no"] for x in c["lines"]] == [str(k) for k in range(1, 32)]
    assert [a["no"] for a in c["after"]] == ["A1-1", "A1-2", "A2-1"]
    assert all(a["amount_pdf"] is not None for a in c["after"])


@pytest.mark.parametrize("item_col", ["Item", None, "desc"])
def test_descriptions_that_start_with_digits_keep_their_lines(tmp_path,
                                                              item_col):
    # Metro WWTP: 1" Pump Suction read as item 1 and sorted; Excel's "$ -"
    # in the blank form's money cells
    items = F.wwtp_items(numbered=False)
    pdf = F.wwtp_form(tmp_path / "f.pdf", items=items, placeholders=True)
    sheet = F.wwtp_sheet(tmp_path / "b.xlsx", items=items, formulas=False,
                         item_col=item_col)
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert [x["desc"] for x in c["lines"]][1:6] == F.DIGITS
    assert not any(x["printed"] for x in c["lines"])
    assert all(x["ext_pdf"] is not None for x in c["lines"])
    assert [a["amount_pdf"] for a in c["after"]] == [
        F.WWTP[k] for k in ("mob", "base", "cont", "with_cont", "alt",
                            "grand")]


def test_a_second_total_with_the_same_amount_is_not_left_off(tmp_path):
    # Georgetown Cost ($): "Not on the form (left off): Total Bid Amount"
    from openpyxl import load_workbook
    sheet = F.lump_sheet(tmp_path / "b.xlsx")
    wb = load_workbook(sheet)
    ws = wb.active
    ws.append(["", "Total Bid Amount", "", float(F.LUMP_TOTAL)])
    wb.save(sheet)
    res = BF.run(F.lump_form(tmp_path / "f.pdf"), sheet,
                 str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert c["total_pdf"] == F.LUMP_TOTAL


def test_scan_specks_are_not_printed_words():
    import numpy as np
    dark = np.zeros((200, 400), dtype=bool)
    dark[40:60, 100:104] = True                  # a broken "I" on a scan
    assert not BF._marks(dark, (40, 15, 200, 35))
    dark[40:60, 100:150] = True                  # "LS"
    assert BF._marks(dark, (40, 15, 200, 35))
    assert BF._placeholder("$ -") and BF._placeholder("0.00")
    assert not BF._placeholder("$100,000.00") and not BF._placeholder("LS")
