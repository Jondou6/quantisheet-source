"""Fill Bid Form from Excel: lookalikes of what Chief's real bid forms
(Dec 8 rerun) showed. The real forms and pricing stay out of the repo:
these are made-up forms, items and amounts with the same layout (see
tests/bidform_forms.py). Each test fails on the code before the fix."""
from decimal import Decimal

import fitz

import bidform_forms as F
from app import bidform_fill as BF


def _run(tmp_path, pdf, sheet, pages=None):
    return BF.run(pdf, sheet, str(tmp_path / "o.pdf"), pages=pages)


# A real EJCDC form: a tall row and a headings row no taller than
# the wrapped rows -------------------------------------------------------------------

def test_tall_rows_and_headings_row_as_tall_as_the_rest(tmp_path):
    items = F.tall_items()
    pdf = F.tall_form(tmp_path / "f.pdf", items)
    sheet = F.ejcdc_sheet(tmp_path / "b.xlsx", items, alts=[])
    res = _run(tmp_path, pdf, sheet)
    c = res["check"]
    assert c["ok"], c["problems"]
    assert len(c["lines"]) == 20
    assert [x["no"] for x in c["lines"]] == [str(k) for k in range(1, 21)]
    assert c["total_pdf"] == sum(F.ext(q, p) for *_a, q, p in items)
    # nothing on the headings row
    doc = fitz.open(str(tmp_path / "o.pdf"))
    for w in doc[0].widgets():
        assert w.rect.y0 >= 90 + 25 - 1, w.field_name


# A real EJCDC addendum: the table on the next page, then alternates tables
# with no Item heading, running on to the next page --------------------------------

def _alt_amounts():
    a = {no: F.ext(q, p) for no, _d, _u, q, p in F.ALT_ITEMS}
    return a, a["A1-1"] + a["A1-2"], a["A2-1"]


def test_alternates_below_the_total_fill_their_rows_and_totals(tmp_path):
    pdf = F.alt_tables_form(tmp_path / "f.pdf")
    sheet = F.alt_sheet(tmp_path / "b.xlsx")
    for pages in ([0, 1, 2], None):
        res = _run(tmp_path, pdf, sheet, pages)
        c = res["check"]
        assert c["ok"], c["problems"]
        assert len(c["lines"]) == 30 and res["form"]["pages"] == [0, 1, 2]
        base = sum(F.ext(q, p) for *_a, q, p in F.ejcdc_items(30))
        assert c["total_pdf"] == base
        a, alt1, alt2 = _alt_amounts()
        got = [(x["no"] or x["label"], x["amount_pdf"]) for x in c["after"]]
        assert got == [("A1-1", a["A1-1"]), ("A1-2", a["A1-2"]),
                       ("Total of Alternate Bid Item 1", alt1),
                       ("A2-1", a["A2-1"]),
                       ("Total of Alternate Bid Item 2", alt2)]
        # each alternate's unit price in its Unit Price box, clear of the
        # Total Price column's "$" (the heading's "Price" is on a third
        # line)
        doc = fitz.open(str(tmp_path / "o.pdf"))
        got = {}
        for page in doc:
            for w in page.widgets():
                if w.field_name.startswith("qs_alt_price_"):
                    got[w.field_name[13:]] = (BF.num(w.field_value), w.rect)
        doc.close()                 # Windows: o.pdf is made again next
        want = {no.replace("-", "_"): pr for no, _d, _u, _q, pr in
                F.ALT_ITEMS}
        assert {k: v for k, (v, _r) in got.items()} == want
        assert all(r.x0 >= 450 and r.x1 <= 515 for _v, r in got.values())


def test_alternates_listed_with_the_items_go_on_their_own_rows(tmp_path):
    pdf = F.alt_tables_form(tmp_path / "f.pdf")
    sheet = F.alt_sheet(tmp_path / "b.xlsx", inline=True)
    res = _run(tmp_path, pdf, sheet, [0, 1, 2])
    c = res["check"]
    assert c["ok"], c["problems"]
    base = sum(F.ext(q, p) for *_a, q, p in F.ejcdc_items(30))
    a, _alt1, _alt2 = _alt_amounts()
    assert c["total_pdf"] == base               # the form's Total: base bid
    assert [x["no"] for x in c["after"] if x["no"]] == ["A1-1", "A1-2", "A2-1"]
    assert any("includes the alternates" in n and
               BF.money(base + sum(a.values())) in n for n in c["notes"])


# WWTP: the rows under the subtotal are "$" boxes, not ruled rows ---------------------

def test_boxes_under_the_subtotal_get_markups_totals_and_alternate(tmp_path):
    pdf = F.boxes_form(tmp_path / "f.pdf")
    sheet = F.boxes_sheet(tmp_path / "b.xlsx")
    res = _run(tmp_path, pdf, sheet)
    c = res["check"]
    assert c["ok"], c["problems"]
    amt = F.boxes_amounts()
    assert len(c["lines"]) == 27
    assert c["total_pdf"] == amt["Base Bid Subtotal"]
    got = {x["label"]: x["amount_pdf"] for x in c["after"]}
    want = {k: v for k, v in amt.items() if k != "Base Bid Subtotal"}
    assert got == want


# A Cost-only sheet: "Total Bid Amount" in the No. column ------------------------------

def test_cost_sheet_total_in_the_number_column_is_the_total(tmp_path):
    sheet = BF.read_sheet(F.cost_total_sheet(tmp_path / "b.xlsx"))
    assert len(sheet["items"]) == len(F.LUMP)
    assert sheet["total"] == F.LUMP_TOTAL
    res = _run(tmp_path, F.lump_form(tmp_path / "f.pdf"),
               str(tmp_path / "b.xlsx"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert c["total_pdf"] == F.LUMP_TOTAL


# The built-in check: a wrong placement never passes --------------------------------

def test_check_refuses_a_line_on_the_headings_row_or_one_row_off(
        tmp_path, monkeypatch):
    pdf = F.boxes_form(tmp_path / "f.pdf")
    sheet = F.boxes_sheet(tmp_path / "b.xlsx")
    # the old reading: the headings row taken as the first item row, every
    # line one row down (Chief's WWTP rerun)
    real = BF.find_lines

    def off_by_one(doc, pages=None):
        form = real(doc, pages)
        first = form["lines"][0]
        h = first["rect_row"].height
        head = {k: (fitz.Rect(v.x0, v.y0 - h, v.x1, v.y1 - h)
                    if isinstance(v, fitz.Rect) else v)
                for k, v in first.items()}
        form["lines"] = [head] + form["lines"][:-1]
        return form
    monkeypatch.setattr(BF, "find_lines", off_by_one)
    res = _run(tmp_path, pdf, sheet)
    c = res["check"]
    assert not c["ok"]
    text = " ".join(c["problems"])
    assert "column headings row" in text
    assert "wrong row" in text


def test_check_refuses_a_total_on_a_row_that_is_not_a_total():
    form = {"total": {"label": "Made-up plant work 9", "page": 0,
                      "rect": fitz.Rect(0, 0, 10, 10)}}
    assert BF._total_row_words(form)
    for ok in ("Total $ ____", "Base Bid Subtotal $", "TOTAL BID AMOUNT",
               "Total of All Bid Prices", ""):
        form["total"]["label"] = ok
        assert not BF._total_row_words(form), ok



# Chief's Windows test (Dec 8, real Excel 16) ---------------------------------------

def test_excel_float_total_is_read_to_the_cent(tmp_path):
    # Excel saves a SUM of cents as a binary float: 8724717.129999999
    from openpyxl import load_workbook
    assert BF.num(8724717.129999999) == Decimal("8724717.13")
    assert BF.num(10.0575) == Decimal("10.0575")
    pdf = F.alt_tables_form(tmp_path / "f.pdf")
    sheet = F.alt_sheet(tmp_path / "b.xlsx", inline=True)
    wb = load_workbook(sheet)
    ws = wb.active
    row = next(r for r in ws.iter_rows() if r[1].value == "Total Bid Amount")
    total = sum(F.ext(q, p) for *_a, q, p in F.ejcdc_items(30) + F.ALT_ITEMS)
    noisy = float(total) - 1e-9
    assert str(noisy) != str(float(total))         # the noise is there
    row[5].value = noisy
    wb.save(sheet)
    c = _run(tmp_path, pdf, sheet, [0, 1, 2])["check"]
    assert c["ok"], c["problems"]
    assert any("includes the alternates" in n for n in c["notes"])


def test_bottom_line_is_the_base_bid_not_an_alternates_total(tmp_path):
    pdf = F.alt_tables_form(tmp_path / "f.pdf")
    sheet = F.alt_sheet(tmp_path / "b.xlsx")
    c = _run(tmp_path, pdf, sheet, [0, 1, 2])["check"]
    base = sum(F.ext(q, p) for *_a, q, p in F.ejcdc_items(30))
    assert BF.final_total(c) == base
    assert BF.final_words(c) == "base bid"
    # a grand total that takes the alternate in is still the bottom line
    pdf = F.boxes_form(tmp_path / "g.pdf")
    c = _run(tmp_path, pdf, F.boxes_sheet(tmp_path / "g.xlsx"))["check"]
    assert BF.final_total(c) == F.boxes_amounts()[
        "Total Including Bid Alternate"]
    assert BF.final_words(c) == "total"


def test_screen_says_base_bid_when_alternates_sit_under_the_total(tmp_path):
    pdf = F.alt_tables_form(tmp_path / "f.pdf")
    res = _run(tmp_path, pdf, F.alt_sheet(tmp_path / "b.xlsx"), [0, 1, 2])
    base = sum(F.ext(q, p) for *_a, q, p in F.ejcdc_items(30))
    s = BF.summary(res)
    assert f"Base bid {BF.money(base)}." in s and "Under the base bid:" in s
    # markups under the table (a mobilization %): the table's sum stays "Total"
    pdf = F.boxes_form(tmp_path / "g.pdf")
    res = _run(tmp_path, pdf, F.boxes_sheet(tmp_path / "g.xlsx"))
    assert ". Total $" in BF.summary(res)


def test_filling_a_filled_form_again_reads_it_as_blank(tmp_path):
    """Fill from Linked Excel on a form filled before: the earlier fill's
    amounts aren't words printed on the form, and its boxes don't pile up."""
    pdf = F.alt_tables_form(tmp_path / "f.pdf")
    sheet = F.alt_sheet(tmp_path / "b.xlsx")
    first = str(tmp_path / "1.pdf")
    BF.run(pdf, sheet, first, pages=[0, 1, 2])
    for n in (2, 3):
        out = str(tmp_path / f"{n}.pdf")
        c = BF.run(first, sheet, out, pages=[0, 1, 2])["check"]
        assert c["ok"], c["problems"]
        widgets = lambda f: sum(len(list(p.widgets())) for p in fitz.open(f))
        assert widgets(out) == widgets(first)
        first = out


def test_version_label_names_the_commit(monkeypatch):
    import app
    monkeypatch.setattr(app, "__build__", "")
    assert app.version_label() == app.__version__
    monkeypatch.setattr(app, "__build__", "78d163b")
    assert app.version_label() == f"{app.__version__} (78d163b)"
    from app import build_id
    assert build_id.BUILD == ""                    # only set during a build
