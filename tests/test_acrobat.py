"""Tests for the PDF tools."""
import os
import re
import zipfile

import fitz
import pytest

from app import acrobat, annotate


def _doc(text="Hello world", pages=1):
    d = fitz.open()
    for i in range(pages):
        d.new_page(width=612, height=792).insert_text((72, 100),
                                                      f"{text} {i + 1}")
    return d


def _table_doc():
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    rows = [["Item", "Qty", "Cost"], ["Door", "4", "1200"],
            ["Window", "6", "900"]]
    x0, y0, cw, rh = 72, 100, 120, 24
    for r in range(len(rows) + 1):
        p.draw_line((x0, y0 + r * rh), (x0 + 3 * cw, y0 + r * rh))
    for c in range(4):
        p.draw_line((x0 + c * cw, y0), (x0 + c * cw, y0 + len(rows) * rh))
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            p.insert_text((x0 + c * cw + 6, y0 + r * rh + 16), val,
                          fontsize=11)
    return d


def test_export_text_and_images(tmp_path):
    d = _doc(pages=2)
    t = acrobat.export_text(d, str(tmp_path / "a.txt"))
    assert "Hello world 2" in open(t, encoding="utf-8").read()
    imgs = acrobat.export_images(d, str(tmp_path / "img"), "jpg", dpi=50)
    assert len(imgs) == 2 and all(os.path.getsize(i) > 0 for i in imgs)


def test_export_word(tmp_path):
    d = _table_doc()
    d[0].insert_text((72, 400), "Bold heading", fontname="hebo", fontsize=16)
    path = acrobat.export_word(d, str(tmp_path / "a.docx"))
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode()
        assert "[Content_Types].xml" in z.namelist()
    assert "Bold heading" in xml and "<w:b/>" in xml
    assert "<w:tbl>" in xml and "Window" in xml


def test_export_excel_tables(tmp_path):
    d = _table_doc()
    n = acrobat.export_excel(d, str(tmp_path / "t.xlsx"))
    assert n >= 1
    with zipfile.ZipFile(tmp_path / "t.xlsx") as z:
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
    assert "Window" in sheet and "<v>1200</v>" in sheet


def test_export_excel_text_fallback(tmp_path):
    n = acrobat.export_excel(_doc(), str(tmp_path / "t.xlsx"))
    assert n == 1
    with zipfile.ZipFile(tmp_path / "t.xlsx") as z:
        assert "Hello world 1" in z.read("xl/worksheets/sheet1.xml").decode()


def test_combine_pdfs_and_images(tmp_path):
    a, b = str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")
    _doc("A", 2).save(a)
    _doc("B", 1).save(b)
    png = str(tmp_path / "c.png")
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 50, 40), False)
    pix.clear_with(255)
    pix.save(png)
    out = acrobat.combine([a, b, png])
    assert out.page_count == 4
    assert [t[1] for t in out.get_toc()] == ["a", "b", "c"]
    assert out[3].get_images()


def test_password_protect(tmp_path):
    path = str(tmp_path / "p.pdf")
    acrobat.save_protected(_doc(), path, open_password="s3cret",
                           owner_password="owner", allow_copy=False)
    d = fitz.open(path)
    assert d.needs_pass
    assert not d.authenticate("wrong")
    assert d.authenticate("s3cret")
    assert "Hello world 1" in d[0].get_text()
    out = str(tmp_path / "u.pdf")
    acrobat.save_unprotected(d, out)
    assert not fitz.open(out).needs_pass
    with pytest.raises(ValueError):
        acrobat.save_protected(_doc(), path)


def test_header_footer_page_numbers():
    d = _doc(pages=3)
    d[1].set_rotation(90)
    acrobat.header_footer(d, {"bottom_center": "Page {page} of {pages}",
                              "top_right": "PROJECT X"})
    assert "Page 1 of 3" in d[0].get_text()
    assert "Page 2 of 3" in d[1].get_text()
    assert "PROJECT X" in d[2].get_text()
    hit = d[0].search_for("Page 1 of 3")[0]
    assert hit.y0 > 700                                 # bottom of the page
    top = d[0].search_for("PROJECT X")[0]
    assert top.y1 < 60 and top.x1 > 500                 # top right


def test_search_and_redact_patterns():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Call 555-123-4567 or mail bob@example.com")
    p.insert_text((72, 130), "SSN 123-45-6789. Secret word: banana")
    phone = acrobat.find_for_redaction(d, pattern=acrobat.PATTERNS[
        "Phone numbers"])
    email = acrobat.find_for_redaction(d, pattern=acrobat.PATTERNS[
        "Email addresses"])
    ssn = acrobat.find_for_redaction(d, pattern=acrobat.PATTERNS["SSNs"])
    word = acrobat.find_for_redaction(d, text="BANANA", whole_word=True)
    assert len(phone) == 1 and len(email) == 1 and len(ssn) == 1
    assert len(word) == 1
    assert acrobat.find_for_redaction(d, text="BANANA", case=True) == []
    for pno, r in phone + email + ssn + word:
        annotate.apply_op(d, annotate.new_op("add_redact", pno, rect=list(r)))
    t = d[0].get_text()
    assert "555-123-4567" not in t and "bob@example.com" not in t
    assert "123-45-6789" not in t and "banana" not in t
    assert "Call" in t and "Secret word" in t


def test_detect_form_fields():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Name: ____________________")
    p.insert_text((72, 140), "Date:")
    p.draw_line((110, 142), (300, 142))
    marks = acrobat.detect_fields(d)
    names = [m[2]["name"] for m in marks]
    assert len(marks) == 2
    assert any("Name" in n for n in names) and any("Date" in n for n in names)
    for m in marks:
        annotate.apply_op(d, annotate.new_op(m[1], m[0], **m[2]))
    assert len(list(d[0].widgets())) == 2
    assert acrobat.detect_fields(d) == []               # not added twice


def test_flatten_and_crop_and_reduce(tmp_path):
    d = _doc()
    annotate.apply_op(d, annotate.new_op("add_rect", 0, rect=[100, 100, 200,
                                                              200]))
    acrobat.flatten(d)
    assert d[0].first_annot is None
    acrobat.crop(d, [0], [50, 50, 400, 400])
    assert d[0].cropbox == fitz.Rect(50, 50, 400, 400)
    size = acrobat.reduce_size(d, str(tmp_path / "small.pdf"))
    assert size > 0


def test_stamp():
    d = _doc()
    annotate.apply_op(d, annotate.new_op("add_stamp", 0, rect=[100, 100, 300,
                                                               160],
                                         stamp=0, subject="Approved"))
    page = d[0]
    a = page.first_annot
    assert a.type[1] == "Stamp" and a.info["subject"] == "Approved"


@pytest.mark.skipif(acrobat.tessdata_dir() is None,
                    reason="Tesseract is not installed")
def test_ocr_makes_scans_searchable():
    src = fitz.open()
    src.new_page(width=612, height=300).insert_text(
        (72, 150), "QUANTITY TAKEOFF", fontsize=36)
    pix = src[0].get_pixmap(dpi=150)
    scan = fitz.open()
    page = scan.new_page(width=612, height=300)
    page.insert_image(page.rect, pixmap=pix)            # image only
    assert acrobat.pages_needing_ocr(scan) == [0]
    assert acrobat.make_searchable(scan) == 1
    assert "TAKEOFF" in scan[0].get_text().upper()
    assert acrobat.pages_needing_ocr(scan) == []


def test_text_check_is_quick_and_right():
    """OCR and Accessibility Check no longer read every word of every sheet
    to see whether pages have text (8 s frozen on the plant set)."""
    d = fitz.open()
    d.new_page()                                           # no fonts
    d.new_page().insert_text((72, 72), "GENERAL NOTES AND LEGEND",
                             fontsize=12)
    d.new_page().insert_text((72, 72), "A1", fontsize=12)  # fonts, 2 chars
    heavy = d.new_page()
    heavy.insert_text((72, 72), "SITE PLAN", fontsize=12)
    import random
    rnd = random.Random(7)
    shape = heavy.new_shape()
    for _ in range(6000):                    # a busy drawing: varied lines
        shape.draw_line((rnd.uniform(10, 600), rnd.uniform(90, 780)),
                        (rnd.uniform(10, 600), rnd.uniform(90, 780)))
    shape.finish(width=0.2)
    shape.commit()
    blank, typed, stamp, heavy = d[0], d[1], d[2], d[3]
    assert not acrobat.page_has_text(blank)
    assert acrobat.page_has_text(typed)
    assert not acrobat.page_has_text(stamp)                # under 10 chars
    assert acrobat.page_has_text(stamp, min_chars=1)
    assert acrobat.page_has_text(heavy)
    assert acrobat.pages_needing_ocr(d) == [0, 2]


# ---- Export To > Excel: a report without ruled lines (Dec 11) -----------------
# A check register printed to PDF came out one word per row in a single
# column. The text now lands in the rows and columns it has on the page.

def _register_doc(pages=2, per=30, void_at=(1, 4), rotate=0):
    """A made-up check register: no lines, right-aligned amounts, a
    Voided mark on one row only, a totals row on the last page."""
    d = fitz.open()
    ref = 501

    def right(p, x, y, t):
        p.insert_text((x - fitz.get_text_length(t, "helv", 9), y), t,
                      fontsize=9)
    for pn in range(pages):
        p = d.new_page(width=612, height=792)
        p.insert_text((36, 40), "Sample Builders", fontsize=9)
        p.insert_text((260, 40), "Check Register", fontsize=12)
        p.insert_text((500, 40), f"Page {pn + 1}", fontsize=9)
        p.insert_text((36, 76), "Bank:  OP - Operating Account (0000)",
                      fontsize=9)
        for x, t in ((36, "Reference"), (100, "Date"), (160, "Status"),
                     (215, "Description")):
            p.insert_text((x, 104), t, fontsize=9)
        right(p, 480, 104, "Amount")
        p.insert_text((520, 104), "Void Date", fontsize=9)
        y = 120
        for i in range(per):
            void = (pn, i) == tuple(void_at)
            p.insert_text((36, y), str(ref), fontsize=9)
            if void:
                p.insert_text((84, y), "X", fontsize=9)
            p.insert_text((100, y), "12-11-2026", fontsize=9)
            p.insert_text((160, y), "Open", fontsize=9)
            p.insert_text((215, y), f"Vendor {ref} Supply & Rental, Inc.",
                          fontsize=9)
            right(p, 480, y, ".00" if void else f"{1000 + ref * 3.25:,.2f}")
            if void:
                p.insert_text((520, y), "12-11-2026", fontsize=9)
            ref += 1
            y += 14
        if pn == pages - 1:
            p.insert_text((215, y + 6), "Bank Totals:", fontsize=9)
            right(p, 480, y + 6, "1,234,567.89")
        if rotate:
            p.set_rotation(rotate)
    return d


def _sheet_rows(path, sheet=1):
    """[{column letter: (value, type, style)}] for a sheet of the file."""
    with zipfile.ZipFile(path) as z:
        xml = z.read(f"xl/worksheets/sheet{sheet}.xml").decode()
    rows = []
    for row in re.findall(r"<row [^>]*>(.*?)</row>", xml, re.S):
        cells = {}
        for ref, attrs, body in re.findall(
                r'<c r="([A-Z]+)\d+"([^>]*)>(.*?)</c>', row, re.S):
            m = re.search(r"<v>(.*?)</v>|<t [^>]*>(.*?)</t>", body, re.S)
            st = re.search(r's="(\d+)"', attrs)
            cells[ref] = (m.group(1) or m.group(2),
                          "s" if "inlineStr" in attrs else "n",
                          st.group(1) if st else "0")
        rows.append(cells)
    return rows


@pytest.mark.parametrize("rotate", [0, 90])
def test_export_excel_report_without_lines_keeps_rows_and_columns(
        tmp_path, rotate):
    out = str(tmp_path / "r.xlsx")
    n = acrobat.export_excel(_register_doc(rotate=rotate), out)
    assert n == 1 and not n.scanned
    rows = _sheet_rows(out)
    checks = [r for r in rows if r.get("A", ("",))[0].isdigit()
              and r["A"][1] == "n"]
    assert len(checks) == 60                 # every check on its own row
    first = checks[0]
    # Reference | (Voided) | Date | Status | Description | Amount | Void date
    assert first["A"] == ("501", "n", "0")
    assert "B" not in first
    assert first["C"][1:] == ("n", "2")      # a real date, shown 12-11-2026
    assert first["D"][0] == "Open"
    assert first["E"][0] == "Vendor 501 Supply &amp; Rental, Inc."
    assert first["F"] == ("2628.25", "n", "1")   # a number, shown 2,628.25
    # the one voided check, on page 2: its X and void date get their own
    # columns, and page 1's rows line up with them
    void = [r for r in checks if "B" in r]
    assert len(void) == 1 and void[0]["B"][0] == "X"
    assert void[0]["F"][:2] == ("0.00", "n") and void[0]["G"][1] == "n"
    assert all(set(r) == {"A", "C", "D", "E", "F"}
               for r in checks if r is not void[0])
    total = rows[-1]
    assert total["E"][0] == "Bank Totals:" and total["F"][0] == "1234567.89"
    # the heading sits over its column
    head = next(r for r in rows if r.get("A", ("",))[0] == "Reference")
    assert head["E"][0] == "Description" and head["F"][0] == "Amount"


def test_export_excel_opens_as_a_real_workbook(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    import datetime
    out = str(tmp_path / "r.xlsx")
    acrobat.export_excel(_register_doc(pages=1, per=6, void_at=(0, 2)), out)
    ws = openpyxl.load_workbook(out).active
    row = [c for c in ws.iter_rows() if c[0].value == 501][0]
    assert row[2].value == datetime.datetime(2026, 12, 11)
    assert row[2].number_format == "mm\\-dd\\-yyyy"
    assert row[5].value == 2628.25 and row[5].number_format == "#,##0.00"
    assert ws.column_dimensions["E"].width >= 30


def test_export_excel_plain_text_stays_a_line_per_row(tmp_path):
    d = fitz.open()
    for i in range(2):
        p = d.new_page(width=612, height=792)
        for k in range(20):
            p.insert_text((72, 100 + 14 * k),
                          f"Page {i + 1} line {k + 1} of an ordinary "
                          "paragraph of words.")
    out = str(tmp_path / "t.xlsx")
    assert acrobat.export_excel(d, out) == 1
    rows = _sheet_rows(out)
    assert rows[0]["A"][0] == "Page" and rows[0]["B"][0] == "Text"
    assert len(rows) == 41 and all(set(r) == {"A", "B"} for r in rows)
    assert rows[21]["A"][0] == "2"


def test_export_excel_says_which_pages_are_scans(tmp_path):
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 200, 260))
    pix.clear_with(230)
    d = _register_doc(pages=1, per=5)
    d.new_page(width=612, height=792).insert_image(
        fitz.Rect(0, 0, 612, 792), pixmap=pix)
    n = acrobat.export_excel(d, str(tmp_path / "a.xlsx"))
    assert n.scanned == (2,)
    assert "Page 2 is a scan" in acrobat.scan_note(n.scanned, 2)
    # every page a scan: the one sheet says so instead of being empty
    s = fitz.open()
    s.new_page(width=612, height=792).insert_image(
        fitz.Rect(0, 0, 612, 792), pixmap=pix)
    out = str(tmp_path / "s.xlsx")
    n = acrobat.export_excel(s, out)
    assert n.scanned == (1,)
    assert any("Make Searchable (OCR)" in c[0]
               for r in _sheet_rows(out) for c in r.values())


def test_xlsx_numbers_and_characters():
    xml = acrobat._xlsx_sheet([[".00", "(1,234.50)", "$12.00", "1,2,3",
                                "(6743)", "12-11-2026", "bad\x0bchar",
                                "-.5", "12345678901234567890"]])
    assert '<c r="A1" s="1"><v>0.00</v></c>' in xml
    assert '<c r="B1" s="1"><v>-1234.50</v></c>' in xml
    assert '<c r="C1" s="1"><v>12.00</v></c>' in xml
    assert ">1,2,3</t>" in xml and ">(6743)</t>" in xml
    assert ">12-11-2026</t>" in xml          # a date only when asked
    assert ">badchar</t>" in xml             # no character Excel rejects
    assert "<v>-0.5</v>" in xml
    assert ">12345678901234567890</t>" in xml    # too long for a number
    dated = acrobat._xlsx_sheet([["12-11-2026", "2/30/2026", "1/5/2027"]],
                                dates=True)
    assert '<c r="A1" s="2"><v>46367</v></c>' in dated
    assert ">2/30/2026</t>" in dated and '<c r="C1" s="3">' in dated
