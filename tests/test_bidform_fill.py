"""Fill Bid Form from Excel (Dec 7): the spreadsheet's prices on the
owner's bid form - typed, scanned, with or without its own boxes - the
form's own math, the check read back from the saved PDF, the bid form
pages as their own file, and the local AI only as a helper. Made-up forms
and made-up companies only."""
import json
import threading
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import fitz
import pytest

from app import bidform_fill as BF

ITEMS = [  # no, desc, qty, unit, price
    ("B-01", "Mobilization and Demobilization", 1, "LS", 52000),
    ("B-02", "Chain Link Fence", 420, "LF", 38.5),
    ("B-03", "Concrete Sidewalk", 1250, "SF", 9.25),
    ("B-04", "Storm Pipe 18 inch", 340, "LF", 72),
    ("B-05", "Topsoil and Seeding", 85, "CY", 41),
    ("B-06", "Gate Valve 8 inch", 6, "EA", 2150),
    ("B-07", "Traffic Control", 1, "LS", 18500),
]
COLS = [40, 90, 330, 380, 420, 500, 580]   # item|desc|qty|unit|price|ext


def _ext(q, p):
    return (Decimal(str(q)) * Decimal(str(p))).quantize(Decimal("0.01"))


TOTAL = sum(_ext(q, p) for _, _, q, _, p in ITEMS)


def _schedule_page(doc, items, fields=False, printed=None, text=True,
                   row_h=20, total=True, prefix="Text"):
    """One page of a bid schedule: ruled table, column headings, one row
    per item and (total) a total row with a merged label cell."""
    p = doc.new_page(width=612, height=792)
    p.insert_text((230, 60), "BID SCHEDULE", fontsize=14)
    top, x0, x1 = 80, COLS[0], COLS[-1]
    ys = [top, top + 30] + [top + 30 + row_h * (k + 1)
                            for k in range(len(items))]
    ys.append(ys[-1] + 24)                                # the total row
    for y in ys if total else ys[:-1]:
        p.draw_line((x0, y), (x1, y), width=1)
    for x in COLS:
        p.draw_line((x, ys[0]), (x, ys[-2]), width=1)
    if total:
        p.draw_line((x0, ys[-2]), (x0, ys[-1]), width=1)
        p.draw_line((COLS[-2], ys[-2]), (COLS[-2], ys[-1]), width=1)
        p.draw_line((x1, ys[-2]), (x1, ys[-1]), width=1)
    if text:
        for x, h in zip(COLS, ("Item", "Description", "Quantity", "Unit",
                               "Unit Price", "Extended Amount")):
            p.insert_text((x + 3, top + 18), h, fontsize=8)
        for k, (no, desc, q, u, _pr) in enumerate(items):
            y = ys[k + 1] + 13
            p.insert_text((COLS[0] + 3, y), no, fontsize=8)
            p.insert_text((COLS[1] + 3, y), desc, fontsize=8)
            p.insert_text((COLS[2] + 3, y), f"{q:,}", fontsize=8)
            p.insert_text((COLS[3] + 3, y), u, fontsize=8)
        if total:
            p.insert_text((150, ys[-2] + 15), "Total Base Bid (sum of the "
                          "extended amounts)", fontsize=8)
    for k, amt in (printed or {}).items():
        y = ys[k + 1] + 13
        p.insert_text((COLS[4] + 8, y), f"${amt:,.2f}", fontsize=8)
        p.insert_text((COLS[5] + 8, y), f"${amt:,.2f}", fontsize=8)
    if fields:
        n = 0
        for k in range(len(items)):
            if printed and k in printed:
                continue
            for c in (4, 5):
                n += 1
                w = fitz.Widget()
                w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
                w.field_name = f"{prefix}{n}"
                w.rect = fitz.Rect(COLS[c] + 1, ys[k + 1] + 1,
                                   COLS[c + 1] - 1, ys[k + 2] - 1)
                p.add_widget(w)
        if total:
            w = fitz.Widget()
            w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            w.field_name = "TotalBox"
            w.rect = fitz.Rect(COLS[5] + 1, ys[-2] + 1, COLS[6] - 1,
                               ys[-1] - 1)
            p.add_widget(w)
    return p


def _front(doc, before):
    for i in range(before):
        p = doc.new_page(width=612, height=792)
        p.insert_text((72, 90), f"SECTION 01 10 0{i} - SUMMARY OF WORK",
                      fontsize=11)
        p.insert_text((72, 120), "The Work includes the made-up items.",
                      fontsize=10)


def make_form(path, items=ITEMS, fields=False, printed=None, before=0,
              text=True, row_h=20, scan=False):
    """A bid schedule page. printed: {row: amount} already printed in the
    price and extended cells. before: other pages first (a spec book).
    scan: the pages as pictures (no text, no boxes)."""
    doc = fitz.open()
    _front(doc, before)
    _schedule_page(doc, items, fields, printed, text, row_h)
    if scan:
        flat = fitz.open()
        for pg in doc:
            pix = pg.get_pixmap(dpi=150)
            np_ = flat.new_page(width=612, height=792)
            np_.insert_image(np_.rect, pixmap=pix)
        doc = flat
    doc.save(str(path))
    return str(path)


def make_two_page_form(path, items=ITEMS, split=4, before=0, listed=False):
    """A bid schedule over two pages, as owners' forms usually are (the
    Metropolitan one: 27 lines on page 13, the rest and the total on 14),
    with its own boxes on both pages and the total box on the second."""
    doc = fitz.open()
    _front(doc, before)
    _schedule_page(doc, items[:split], fields=True, total=False)
    _schedule_page(doc, items[split:], fields=True, prefix="P2Text")
    if not listed:
        # as on the Metropolitan scan: boxes on the pages but the form's
        # field list empty, and each page's box list its own object
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", "[]")
        for p in doc:
            a = doc.xref_get_key(p.xref, "Annots")
            if a[0] == "array":
                x = doc.get_new_xref()
                doc.update_object(x, a[1])
                doc.xref_set_key(p.xref, "Annots", f"{x} 0 R")
    doc.save(str(path))
    return str(path)


def make_sheet(path, items=ITEMS, total=True, bad_ext=None, bad_total=None,
               formulas=True, extra=()):
    """The estimator's workbook: a title block, the header a few rows down,
    a section heading row, the items, the total row."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Bid Form"
    ws["A1"] = "Bid Summary"
    ws["A2"], ws["B2"] = "Project:", "Made-Up Pump Station"
    ws.append([])
    ws.append(["Item No.", "Pay Item", "Item Description", "Estimated "
               "Quantity", "Unit", "Unit Price", "Extended Amount"])
    ws.append(["Items in Base Bid"])
    first = ws.max_row + 1
    for k, (no, desc, q, u, pr) in enumerate(list(items) + list(extra)):
        r = ws.max_row + 1
        ext = f"=D{r}*F{r}" if formulas else float(_ext(q, pr))
        if bad_ext and no == bad_ext[0]:
            ext = bad_ext[1]
        ws.append([no, chr(65 + k), desc, q, u, pr, ext])
    last = ws.max_row
    if total:
        ws.append(["Total Base Bid Items Amount", None, None, None, None,
                   None, bad_total if bad_total is not None else
                   f"=SUM(G{first}:G{last})"])
    wb.save(str(path))
    return str(path)


# ---- the spreadsheet --------------------------------------------------------------

def test_read_sheet_finds_the_schedule_under_a_title_block(tmp_path):
    s = BF.read_sheet(make_sheet(tmp_path / "b.xlsx"))
    assert [i["no"] for i in s["items"]] == [i[0] for i in ITEMS]
    assert s["items"][1]["qty"] == 420 and s["items"][1]["price"] == \
        Decimal("38.5")
    # formulas Excel never saved a result for are worked out here
    assert s["items"][2]["ext"] == Decimal("11562.50")
    assert s["total"] == TOTAL
    assert s["items"][0]["unit"] == "LS"


def test_read_sheet_csv_and_money_text(tmp_path):
    p = tmp_path / "b.csv"
    p.write_text("Item,Description,Qty,Unit,Unit Price,Total\n"
                 'B-01,Mobilization,1,LS,"$1,200.00","$1,200.00"\n'
                 "B-02,Fence,10,LF,5,50\n,,,,Total,\"$1,250.00\"\n",
                 encoding="utf-8")
    s = BF.read_sheet(str(p))
    assert [i["ext"] for i in s["items"]] == [Decimal("1200.00"),
                                              Decimal("50")]
    assert s["total"] == Decimal("1250.00")


def test_read_sheet_says_what_is_missing(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(["Name", "Phone"])
    p = tmp_path / "x.xlsx"
    wb.save(str(p))
    with pytest.raises(BF.FillError, match="Unit Price"):
        BF.read_sheet(str(p))
    with pytest.raises(BF.FillError, match="xlsx"):
        BF.read_sheet(str(tmp_path / "old.xls"))


# ---- finding the form's lines -----------------------------------------------------

@pytest.mark.parametrize("scan", [False, True])
def test_page_table_finds_rows_columns_and_total(tmp_path, scan):
    doc = fitz.open(make_form(tmp_path / "f.pdf", scan=scan))
    t = BF.page_table(doc[0])
    assert len(t["rows"]) == len(ITEMS)
    assert t["total"] is not None
    assert [round(x) for x in t["cols"]] == pytest.approx(COLS, abs=2)
    assert t["head"] is not None              # the column headings skipped


def test_guess_and_form_pages_in_a_spec_book(tmp_path):
    doc = fitz.open(make_form(tmp_path / "f.pdf", before=3))
    assert BF.guess_form_pages(doc, len(ITEMS)) == [3]
    pages, how = BF.form_pages(doc, len(ITEMS))
    assert pages == [3] and "heading" in how


# ---- filling, the PDF's math, the check -------------------------------------------

def _field_values(path):
    doc = fitz.open(path)
    out = {}
    for p in doc:
        for w in p.widgets() or []:
            out[w.field_name] = (BF.num(doc.xref_get_key(w.xref, "V")[1]),
                                 w.script_calc or "")
    return out


@pytest.mark.parametrize("fields,scan", [(False, False), (True, False),
                                         (False, True)])
def test_fill_and_check_all_kinds_of_forms(tmp_path, fields, scan):
    pdf = make_form(tmp_path / "f.pdf", fields=fields, scan=scan)
    res = BF.run(pdf, make_sheet(tmp_path / "b.xlsx"), str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert c["total_pdf"] == TOTAL == c["total_sum"] == c["total_sheet"]
    vals = _field_values(tmp_path / "o.pdf")
    if fields:                        # the form's own boxes, none added
        assert not [n for n in vals if n.startswith("qs_")]
        assert vals["TotalBox"][0] == TOTAL
        assert vals["Text2"][0] == Decimal("52000.00")
    else:
        assert vals["qs_price_B_02"][0] == Decimal("38.50")
        assert vals["qs_ext_B_02"][0] == Decimal("16170.00")
        assert vals["qs_total"][0] == TOTAL
    assert "summary" not in res and "Math checked" in BF.summary(res)


def test_the_pdf_does_its_own_math(tmp_path):
    pdf = make_form(tmp_path / "f.pdf")
    BF.run(pdf, make_sheet(tmp_path / "b.xlsx"), str(tmp_path / "o.pdf"))
    vals = _field_values(tmp_path / "o.pdf")
    calc = vals["qs_ext_B_02"][1]
    assert "var q = 420" in calc and 'getField("qs_price_B_02")' in calc
    tot = vals["qs_total"][1]
    assert all(f'"qs_ext_{n.replace("-", "_")}"' in tot for n, *_ in ITEMS)
    doc = fitz.open(str(tmp_path / "o.pdf"))
    co = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/CO")[1]
    assert co.count(" R") == len(ITEMS) + 1            # every calculation
    # shown as money where no script runs; the value stays a number
    w = next(w for w in doc[0].widgets() if w.field_name == "qs_ext_B_02")
    assert "16,170.00" in doc.xref_stream(
        int(doc.xref_get_key(w.xref, "AP/N")[1].split()[0])).decode("latin1")
    assert doc.xref_get_key(w.xref, "Q")[1] == "2"         # right-aligned


def test_amount_already_printed_is_left_alone_and_counted(tmp_path):
    last = len(ITEMS) - 1
    pdf = make_form(tmp_path / "f.pdf", fields=True,
                    printed={last: ITEMS[last][4]})
    res = BF.run(pdf, make_sheet(tmp_path / "b.xlsx"), str(tmp_path / "o.pdf"))
    c = res["check"]
    assert c["ok"], c["problems"]
    assert c["lines"][-1]["printed"] and not c["lines"][0]["printed"]
    assert c["total_pdf"] == TOTAL
    assert "var s = 18500.00" in _field_values(tmp_path / "o.pdf")[
        "TotalBox"][1]


def test_math_errors_in_the_spreadsheet_are_flagged(tmp_path):
    pdf = make_form(tmp_path / "f.pdf")
    sheet = make_sheet(tmp_path / "b.xlsx", bad_ext=("B-03", 11000),
                       bad_total=999)
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"))
    c = res["check"]
    assert not c["ok"]
    assert any("B-03" in p and "$11,000.00" in p for p in c["problems"])
    assert any("$999.00" in p for p in c["problems"])
    # the form itself carries the right math
    assert c["total_pdf"] == TOTAL
    assert "Check these" in BF.summary(res)


def test_extra_spreadsheet_line_matched_by_description(tmp_path):
    pdf = make_form(tmp_path / "f.pdf")
    sheet = make_sheet(tmp_path / "b.xlsx", extra=[
        ("B-08", "Bond Premium", 1, "LS", 9000)])
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"))
    c = res["check"]
    assert any("Not on the form" in p and "B-08" in p for p in c["problems"])
    assert len(c["lines"]) == len(ITEMS) and c["total_pdf"] == TOTAL


def test_ai_only_when_the_lines_dont_line_up(tmp_path):
    words = [(n, "Line " + chr(75 + k) + " work", q, u, p)
             for k, (n, _d, q, u, p) in enumerate(ITEMS)]
    pdf = make_form(tmp_path / "f.pdf", items=words)
    # the spreadsheet calls them something else, and has one line more
    sheet = make_sheet(tmp_path / "b.xlsx", extra=[
        ("B-08", "Bond Premium", 1, "LS", 9000)])
    with pytest.raises(BF.FillError, match="couldn't tell"):
        BF.run(pdf, sheet, str(tmp_path / "x.pdf"))
    asked = []

    def ai(prompt):
        asked.append(prompt)
        return json.dumps({"pairs": [[f"S{k}", f"F{k}"]
                                     for k in range(len(ITEMS))]})
    res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"), ai=ai)
    assert len(asked) == 1 and "Bond Premium" in asked[0]
    assert any("AI matched" in p for p in res["check"]["problems"])
    assert res["check"]["total_pdf"] == TOTAL
    # forms that line up never ask
    asked.clear()
    BF.run(make_form(tmp_path / "g.pdf"), make_sheet(tmp_path / "c.xlsx"),
           str(tmp_path / "p.pdf"), ai=ai)
    assert asked == []


class _FakeOllama(BaseHTTPRequestHandler):
    """A stand-in for the local AI on this computer (Ollama's own API)."""
    seen = []

    def do_POST(self):                                    # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeOllama.seen.append(body)
        reply = {"response": json.dumps({"pairs": [[f"S{k}", f"F{k}"] for k
                                                   in range(len(ITEMS))]})}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def test_through_the_local_ai_connection(tmp_path, monkeypatch):
    """The real local-AI path (app/ai/review.py: this computer only, no
    proxy) to an Ollama-shaped server on localhost."""
    from app.ai import review
    srv = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(review, "HOST",
                            f"http://127.0.0.1:{srv.server_port}")
        try:            # the Mac branch has no online AI (app/ai/cloud.py)
            from app.ai import cloud
            monkeypatch.setattr(cloud, "enabled", lambda: False)
        except ImportError:
            pass
        monkeypatch.setattr(review._ollama, "__defaults__",
                            (review.MODEL, review.HOST, False))
        words = [(n, "Line " + chr(75 + k) + " work", q, u, p)
                 for k, (n, _d, q, u, p) in enumerate(ITEMS)]
        pdf = make_form(tmp_path / "f.pdf", items=words)
        sheet = make_sheet(tmp_path / "b.xlsx", extra=[
            ("B-08", "Bond Premium", 1, "LS", 9000)])
        _FakeOllama.seen.clear()
        res = BF.run(pdf, sheet, str(tmp_path / "o.pdf"), ai=BF.local_ai())
        assert len(_FakeOllama.seen) == 1
        assert _FakeOllama.seen[0]["format"] == "json"
        assert res["check"]["total_pdf"] == TOTAL
    finally:
        srv.shutdown()


# ---- the bid form pages as their own file -----------------------------------------

def test_extract_keeps_the_form_boxes_and_fills_after(tmp_path):
    spec = make_form(tmp_path / "spec.pdf", fields=True, before=2)
    doc = fitz.open(spec)
    pages, _how = BF.form_pages(doc, len(ITEMS))
    out = BF.extract(spec, pages, str(tmp_path / "form.pdf"))
    part = fitz.open(out)
    assert part.page_count == 1 and part.is_form_pdf
    res = BF.run(out, make_sheet(tmp_path / "b.xlsx"), str(tmp_path / "o.pdf"))
    assert res["check"]["ok"] and res["form"]["pages"] == [0]
    # or fill the whole spec book and keep only the form's pages
    res = BF.run(spec, make_sheet(tmp_path / "b.xlsx"),
                 str(tmp_path / "o2.pdf"), only_form=True)
    assert fitz.open(str(tmp_path / "o2.pdf")).page_count == 1
    assert res["check"]["ok"], res["check"]["problems"]


def test_form_pages_as_own_file_keep_every_page_s_boxes(tmp_path):
    """Chief, Dec 7: saving only the form pages lost page 2's price,
    extended and total boxes (and with them the PDF's math there)."""
    for listed in (False, True):
        _own_file(tmp_path / str(listed), listed)


def _own_file(tmp_path, listed):
    tmp_path.mkdir()
    spec = make_two_page_form(tmp_path / "spec.pdf", before=2, listed=listed)
    sheet = make_sheet(tmp_path / "b.xlsx")
    doc = fitz.open(spec)
    assert [len(list(p.widgets() or [])) for p in doc][2:] == [8, 7]
    pages, _how = BF.form_pages(doc, len(ITEMS))
    assert pages == [2, 3]
    # the bid form as issued, pulled out before it's filled
    blank = fitz.open(BF.extract(spec, pages, str(tmp_path / "blank.pdf")))
    assert [len(list(x.widgets())) for x in blank] == [8, 7]
    assert blank.is_form_pdf == 15
    for only in (False, True):
        out = str(tmp_path / f"o{only}.pdf")
        res = BF.run(spec, sheet, out, only_form=only)
        assert res["check"]["ok"], res["check"]["problems"]
        o = fitz.open(out)
        last = o[o.page_count - 1]
        assert len(list(last.widgets())) == 7
        assert o.is_form_pdf == 15
        co = o.xref_get_key(o.pdf_catalog(), "AcroForm/CO")[1]
        assert co.count(" R") == len(ITEMS) + 1          # every calculation
        assert res["check"]["total_pdf"] == TOTAL
    # extract the filled pages, then fill the extracted file again
    filled = str(tmp_path / "oFalse.pdf")
    part = BF.extract(filled, [2, 3], str(tmp_path / "part.pdf"))
    p = fitz.open(part)
    assert [len(list(x.widgets())) for x in p] == [8, 7]
    tot = [p.xref_get_key(w.xref, "V")[1] for w in p[1].widgets()
           if w.field_name == "TotalBox"]
    assert BF.num(tot[0]) == TOTAL
    res = BF.run(part, sheet, str(tmp_path / "again.pdf"))
    assert res["check"]["ok"] and res["form"]["pages"] == [0, 1]
    # pages that aren't next to each other keep their boxes too
    p = fitz.open(BF.extract(filled, [0, 3], str(tmp_path / "gap.pdf")))
    assert [len(list(x.widgets())) for x in p] == [0, 7]


def test_swapped_spreadsheet_rows_go_on_the_right_lines(tmp_path):
    """Chief, Dec 7: two rows swapped in the spreadsheet put their prices
    on each other's lines and the check still passed."""
    swapped = list(ITEMS)
    swapped[1], swapped[2] = swapped[2], swapped[1]
    sheet = make_sheet(tmp_path / "b.xlsx", items=swapped)
    for scan in (False, True):          # words on the form, or a picture
        pdf = make_form(tmp_path / f"f{scan}.pdf", scan=scan)
        res = BF.run(pdf, sheet, str(tmp_path / f"o{scan}.pdf"))
        c = res["check"]
        assert [x["no"] for x in c["lines"]] == [i[0] for i in ITEMS]
        assert c["lines"][1]["price"] == Decimal("38.50")      # B-02's own
        # Chief, Dec 7 retest: a harmless reorder is said, but isn't a
        # failed check (no "Save anyway?" with no red lines)
        assert c["ok"] and not c["problems"], c["problems"]
        assert any("check those lines" in n for n in c["notes"])
        assert "Good to know" in BF.summary(res)
        assert c["total_pdf"] == TOTAL
    # no item numbers: the form's words place them
    nonum = [("", d, q, u, p) for _n, d, q, u, p in swapped]
    sheet = make_sheet(tmp_path / "c.xlsx", items=nonum)
    res = BF.run(make_form(tmp_path / "g.pdf"), sheet, str(tmp_path / "p.pdf"))
    c = res["check"]
    assert [x["desc"] for x in c["lines"]] == [i[1] for i in ITEMS]
    assert c["ok"] and any("form's lines say" in n for n in c["notes"])
    # a line whose words don't match is still a problem
    odd = list(nonum)
    odd[3] = ("", "Traffic Signal Mast Arm", *odd[3][2:])
    res = BF.run(make_form(tmp_path / "h.pdf"), make_sheet(
        tmp_path / "d.xlsx", items=odd), str(tmp_path / "q.pdf"))
    assert not res["check"]["ok"] and any(
        "don't match" in p for p in res["check"]["problems"])


def test_ai_box_says_where_the_text_goes(monkeypatch):
    from app.ai import review
    if hasattr(review, "privacy_note"):      # the shared wording (PR 29)
        assert BF.ai_words() == (review.short_name(), review.privacy_note())
        return
    try:
        from app.ai import cloud
    except ImportError:        # the Mac branch: only the local AI exists
        assert BF.ai_words() == ("Local AI", "Nothing leaves this PC.")
        return
    monkeypatch.setattr(cloud, "enabled", lambda: False)
    assert BF.ai_words() == ("Local AI", "Nothing leaves this PC.")
    monkeypatch.setattr(cloud, "enabled", lambda: True)
    name, note = BF.ai_words()
    assert name == "Claude" and "over the internet" in note


def test_parse_pages():
    assert BF.parse_pages("13-14, 16", 20) == [12, 13, 15]
    with pytest.raises(BF.FillError, match="did you mean 13-14"):
        BF.parse_pages("14-13", 20)              # Chief: was taken silently
    with pytest.raises(BF.FillError):
        BF.parse_pages("30", 20)
    with pytest.raises(BF.FillError):
        BF.parse_pages("a-b", 20)


# ---- the web version's calls ------------------------------------------------------

def test_web_calls(tmp_path):
    from app import webapi
    pdf = make_form(tmp_path / "f.pdf", before=1)
    sheet = make_sheet(tmp_path / "b.xlsx")
    got = json.loads(webapi.call("bidform_pages", json.dumps(
        {"path": pdf, "sheet": sheet})))
    assert got["ok"] and got["pages"] == [2]
    got = json.loads(webapi.call("bidform_fill", json.dumps(
        {"path": pdf, "out": str(tmp_path / "o.pdf"), "sheet": sheet,
         "pages": "2"})))
    assert got["ok"] and got["math_ok"], got
    assert Decimal(got["total_pdf"]) == TOTAL and got["pages"] == [2]
    got = json.loads(webapi.call("bidform_extract", json.dumps(
        {"path": pdf, "out": str(tmp_path / "e.pdf"), "pages": "2"})))
    assert got["ok"] and fitz.open(str(tmp_path / "e.pdf")).page_count == 1


def test_ai_helper_goes_to_the_picked_ai_not_the_local_one(monkeypatch):
    # Chief, Dec 7 (read from the code): with Claude picked, does the bid
    # form's AI helper still call the local AI? It goes through
    # review._ollama, which hands the prompt to the picked AI. Only where
    # the online AI choices exist (PR 29; not on the Mac branch).
    cloud = pytest.importorskip("app.ai.cloud")
    from app.ai import review
    sent = []
    monkeypatch.setattr(cloud, "enabled", lambda: True)
    monkeypatch.setattr(cloud, "complete", lambda p, json_mode=False:
                        sent.append(json_mode) or '{"pairs": []}')

    def no_local(*a, **k):
        raise AssertionError("the local AI was called")
    monkeypatch.setattr(review, "_send", no_local)
    assert BF.local_ai()("pair these") == '{"pairs": []}'
    assert sent == [True]
