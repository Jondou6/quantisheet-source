"""Redaction on the web (web, iPad and iPhone), Dec 8: the desktop's
redaction run by the browser's PDF engine (app/webredact.py), keeping the
rest of the page as text. Only what is under a box may go; it must really
be gone from the saved file, read back by other PDF readers than the one
that wrote it; and anything short of that must stop the save."""
import io
import time

import fitz
import pytest

from app import acrobat, redaction, webredact

SECRET = "48250"


def _plan(path, rot=0, offset=None):
    """A made-up price sheet: a price to redact, a line to keep, a phone
    number and an email, a small table with grid lines."""
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    if offset:
        d.xref_set_key(p.xref, "MediaBox", "[%d %d %d %d]" % offset)
        p = d[0]
    p.insert_text((72, 100), f"UNIT PRICE {SECRET} DOLLARS", fontsize=12)
    p.insert_text((72, 130), "KEEP THIS LINE VISIBLE", fontsize=12)
    p.insert_text((72, 160), "Call 555-123-4567 or bob@example.com",
                  fontsize=12)
    for y in (200, 220, 240):
        p.draw_line((72, y), (500, y))
    for x in (72, 300, 500):
        p.draw_line((x, 200), (x, 240))
    p.insert_text((80, 215), "Concrete", fontsize=10)
    p.insert_text((310, 215), "PRICE9876", fontsize=10)
    p.insert_text((80, 235), "Rebar", fontsize=10)
    if rot:
        d[0].set_rotation(rot)
    d.save(path)
    return path


def _boxes(path, **q):
    return [dict(h, fill=[0, 0, 0]) for h in webredact.find(path, **q)["hits"]]


def _texts(path):
    """The saved file's text as three readers see it: PyMuPDF (which wrote
    it), and two that had no part in it (pypdf, pdfminer) when installed."""
    out = {"mupdf": "".join(pg.get_text() for pg in fitz.open(path))}
    try:
        from pypdf import PdfReader
        out["pypdf"] = "".join(pg.extract_text() or ""
                               for pg in PdfReader(path).pages)
    except ImportError:
        pass
    try:
        from pdfminer.high_level import extract_text
        out["pdfminer"] = extract_text(path)
    except ImportError:
        pass
    return {k: "".join(v.split()) for k, v in out.items()}   # turned text


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_only_the_words_under_the_boxes_go_on_every_rotation(tmp_path, rot):
    src = _plan(str(tmp_path / "in.pdf"), rot)
    boxes = (_boxes(src, text=SECRET) + _boxes(src, kind="Phone numbers") +
             _boxes(src, text="PRICE9876"))
    assert len(boxes) == 3
    out = str(tmp_path / "out.pdf")
    got = webredact.apply(src, out, boxes)
    assert got["proof"] == "PASS" and got["boxes"] == 3
    texts = _texts(out)
    for reader, text in texts.items():
        for gone in (SECRET, "555-123-4567", "9876"):
            assert gone not in text, (reader, gone)
    # (pdfminer reads turned text letter by letter and moves some letters:
    # it is asked only whether the redacted words can be got out)
    for reader in ("mupdf", "pypdf"):
        for kept in ("UNITPRICE", "DOLLARS", "KEEPTHISLINEVISIBLE",
                     "bob@example.com", "Concrete", "Rebar"):
            assert kept in texts.get(reader, kept), (reader, kept)
    assert SECRET.encode() not in open(out, "rb").read()
    # still a text page, not a picture
    d = fitz.open(out)
    assert not d[0].get_images() and d[0].rotation == rot
    # the table's grid lines the boxes don't touch are all still there
    lines = [dr for dr in d[0].get_drawings() if dr["type"] == "s"]
    assert len(lines) == 6


def test_search_boxes_sit_on_the_words_on_a_rotated_page():
    """The desktop's Search & Redact turned the boxes a second time on a
    rotated page: they landed beside the words, and its proof (which looks
    in the boxes) still passed."""
    for rot in (90, 180, 270):
        d = fitz.open()
        p = d.new_page(width=600, height=400)
        p.insert_text((100, 200), "HELLO SECRET", fontsize=20)
        d[0].set_rotation(rot)
        word = d[0].search_for("SECRET")[0]
        (pno, r), = acrobat.find_for_redaction(d, text="SECRET")
        assert pno == 0 and r.contains(fitz.Point((word.x0 + word.x1) / 2,
                                                  (word.y0 + word.y1) / 2))


def test_a_page_whose_mediabox_does_not_start_at_zero(tmp_path):
    src = _plan(str(tmp_path / "in.pdf"), 90, offset=(100, 50, 712, 842))
    out = str(tmp_path / "out.pdf")
    webredact.apply(src, out, _boxes(src, text=SECRET))
    t = _texts(out)
    assert all(SECRET not in v for v in t.values()), t
    assert "KEEPTHIS" in t["mupdf"] and "KEEPTHIS" in t.get("pypdf", "KEEPTHIS")


def test_the_box_coordinates_are_pdf_space(tmp_path):
    """The editor's boxes are PDF user space (y up), like pdf-lib's."""
    src = _plan(str(tmp_path / "in.pdf"))
    (hit,) = webredact.find(src, text=SECRET)["hits"]
    x0, y0, x1, y1 = hit["rect"]
    # the word's baseline is 100 pt from the top of a 792 pt page
    assert y0 < 792 - 100 < y1 and x0 > 72 and y1 - y0 < 20


def test_patterns_are_the_desktops(tmp_path):
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.insert_text((72, 100), "Call 555-123-4567 or mail bob@example.com")
    p.insert_text((72, 130), "SSN 123-45-6789 on 12/31/2026")
    p.insert_text((72, 160), "Card 4111 1111 1111 1111 not 1234 5678 9012 3456")
    src = str(tmp_path / "p.pdf")
    d.save(src)
    n = {k: len(webredact.find(src, kind=k)["hits"])
         for k in acrobat.PATTERNS}
    assert n == {"Phone numbers": 1, "Email addresses": 1, "SSNs": 1,
                 "Credit card numbers": 1, "Dates": 1}
    assert webredact.KINDS[0] == "Words or phrases"
    assert webredact.KINDS[-1] == "Regular expression"
    assert len(webredact.find(src, kind="Regular expression",
                              text=r"\d{3}-\d{2}-\d{4}")["hits"]) == 1
    with pytest.raises(ValueError, match="regular expression"):
        webredact.find(src, kind="Regular expression", text="([")
    # whole words and case
    assert len(webredact.find(src, text="card")["hits"]) == 1
    assert len(webredact.find(src, text="card", case=True)["hits"]) == 0
    assert len(webredact.find(src, text="mai", whole_word=True)["hits"]) == 0


def test_a_locked_pdf_is_refused_and_nothing_is_written(tmp_path):
    for user_pw in ("usr", ""):           # needs a password / owner's lock
        d = fitz.open()
        d.new_page(width=612, height=792).insert_text((72, 72), f"PRICE {SECRET}")
        src = str(tmp_path / f"locked{bool(user_pw)}.pdf")
        d.save(src, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="own",
               user_pw=user_pw)
        out = tmp_path / "out.pdf"
        with pytest.raises(webredact.Locked, match="Nothing was saved"):
            webredact.apply(str(src), str(out),
                            [{"page": 0, "rect": [60, 700, 300, 730]}])
        assert not out.exists()
        with pytest.raises(webredact.Locked, match="locked"):
            webredact.find(src, text=SECRET)


def test_form_fields_markups_and_links_over_a_box_go(tmp_path):
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.insert_text((72, 100), "BID TOTAL")
    w = fitz.Widget()
    w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    w.field_name = "total"
    w.field_value = "SECRETVALUE"
    w.rect = fitz.Rect(200, 85, 350, 105)
    p.add_widget(w)
    p.add_freetext_annot(fitz.Rect(200, 120, 350, 140), "NOTEWORDS")
    p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(200, 150, 350, 165),
                   "uri": "https://example.com/secretlink"})
    p.add_text_annot((500, 500), "far away note")
    src = str(tmp_path / "f.pdf")
    d.save(src)
    out = str(tmp_path / "o.pdf")
    # one box over the field, the free text and the link (PDF space)
    got = webredact.apply(src, out, [{"page": 0, "rect": [190, 792 - 170, 360, 792 - 80]}])
    assert got["markups_removed"] >= 2
    # their words are among those the checks looked for
    assert {"SECRETVALUE", "NOTEWORDS"} <= set(got["words"])
    raw = open(out, "rb").read()
    for gone in (b"SECRETVALUE", b"NOTEWORDS", b"secretlink"):
        assert gone not in raw
    s = fitz.open(out)[0]
    assert not list(s.widgets())
    assert [a.info["content"] for a in s.annots()] == ["far away note"]
    assert "BID TOTAL" in s.get_text()


def test_image_pixels_under_a_box_are_blanked(tmp_path):
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 100, 100), 0)
    for x in range(100):
        for y in range(100):
            pix.set_pixel(x, y, ((x * 7) % 256, (y * 5) % 256, 90))
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.insert_image(fitz.Rect(100, 100, 300, 300), pixmap=pix)
    src = str(tmp_path / "img.pdf")
    d.save(src)
    out = str(tmp_path / "o.pdf")
    got = webredact.apply(src, out, [{"page": 0, "rect": [150, 792 - 250, 250, 792 - 150]}])
    assert got["proof"] == "PASS" and got["pictures"]
    s = fitz.open(out)
    info = s[0].get_image_info(xrefs=True)
    assert info                                   # the picture is kept
    img = fitz.Pixmap(s, info[0]["xref"])
    # inside the box: one flat value; outside it: the picture as it was
    assert img.pixel(img.width // 2, img.height // 2) == img.pixel(
        img.width // 2 + 5, img.height // 2 + 5)
    assert img.pixel(3, 3) != img.pixel(3, 60)


def test_an_earlier_revision_with_the_words_is_not_kept(tmp_path):
    """A PDF saved with an incremental update keeps the old page inside
    it; the redacted file is written in full."""
    src = str(tmp_path / "rev.pdf")
    d = fitz.open()
    d.new_page(width=612, height=792).insert_text((72, 100), f"OLD {SECRET}")
    d.save(src)
    d = fitz.open(src)
    d[0].insert_text((72, 300), "NEWER LINE")
    d.save(src, incremental=True, encryption=0)
    out = str(tmp_path / "o.pdf")
    webredact.apply(src, out, _boxes(src, text=SECRET))
    assert SECRET.encode() not in open(out, "rb").read()
    assert open(out, "rb").read().count(b"%%EOF") == 1


def test_nothing_is_reported_done_unless_it_is_proven(tmp_path):
    src = _plan(str(tmp_path / "in.pdf"))
    (hit,) = webredact.find(src, text=SECRET)["hits"]
    page = fitz.open(src)[0]
    area = webredact.to_op(page, hit["rect"])
    # the file was never redacted: the proof finds the text in the box
    with pytest.raises(ValueError, match="nothing was saved"):
        webredact.prove(src, [(0, area)], {SECRET})
    # the words hidden somewhere else in the file: the leak check finds them
    d = fitz.open()
    d.new_page(width=612, height=792)
    d.set_metadata({"subject": f"price {SECRET}"})
    other = str(tmp_path / "meta.pdf")
    d.save(other)
    with pytest.raises(ValueError, match="document properties"):
        webredact.prove(other, [], {SECRET})


def test_pdf_syntax_is_not_a_leak(tmp_path):
    """The desktop's after-save check matches bare substrings ("CODE" in
    /FlateDecode); here a find stops the save, so words match whole and
    only where text can be."""
    d = fitz.open()
    d.new_page(width=612, height=792).insert_text((72, 100), "SECRET CODE 12345 Length")
    src = str(tmp_path / "s.pdf")
    d.save(src, deflate=True)
    out = str(tmp_path / "o.pdf")
    got = webredact.apply(src, out, [{"page": 0, "rect": [60, 680, 400, 700]}])
    assert got["proof"] == "PASS"
    assert set(got["words"]) == {"SECRET", "CODE", "12345", "Length"}
    # kerned pieces and hex strings are still found
    assert "SECRET" in webredact.strings_in(b"[(SEC) -20 (RET)] TJ")
    assert "AB" in webredact.strings_in(b"<FEFF00410042> Tj")
    assert not webredact.leaks(out, {"CODE", "Length", "12345"})


def test_words_still_showing_elsewhere_are_reported(tmp_path):
    src = _plan(str(tmp_path / "in.pdf"))
    d = fitz.open(src)
    d[0].insert_text((72, 700), f"SEE ALSO {SECRET}")
    d.saveIncr()
    boxes = [b for b in _boxes(src, text=SECRET) if b["rect"][1] > 600]
    got = webredact.apply(src, str(tmp_path / "o.pdf"), boxes)
    assert got["elsewhere"] == [SECRET]


def test_through_the_web_entry_point(tmp_path):
    import json
    from app import webapi
    src = _plan(str(tmp_path / "in.pdf"))
    out = str(tmp_path / "o.pdf")
    hits = json.loads(webapi.call("redact_find", json.dumps(
        {"path": src, "kind": "Email addresses"})))
    assert hits["ok"] and len(hits["hits"]) == 1
    got = json.loads(webapi.call("redact_apply", json.dumps(
        {"path": src, "out": out, "boxes": hits["hits"]})))
    assert got["ok"] and got["proof"] == "PASS"
    assert "bob@example.com" not in fitz.open(out)[0].get_text()
    bad = json.loads(webapi.call("redact_apply", json.dumps(
        {"path": src, "out": str(tmp_path / "x.pdf"),
         "boxes": [{"page": 7, "rect": [0, 0, 10, 10]}]})))
    assert not bad["ok"] and "Nothing was saved" in bad["error"]


def test_a_big_spec_book(tmp_path):
    """A 400-page book, a phone number on every page: found and redacted
    in one pass, each page still text."""
    d = fitz.open()
    for i in range(400):
        p = d.new_page(width=612, height=792)
        p.insert_text((72, 72), f"SECTION {i:03d} - Contact 555-010-{i:04d}")
        p.insert_text((72, 100), "Spec text that stays searchable.")
    src = str(tmp_path / "book.pdf")
    d.save(src)
    t = time.time()
    boxes = _boxes(src, kind="Phone numbers")
    assert len(boxes) == 400
    out = str(tmp_path / "o.pdf")
    got = webredact.apply(src, out, boxes)
    assert got["proof"] == "PASS" and got["pages"] == 400
    assert time.time() - t < 240
    s = fitz.open(out)
    assert s.page_count == 400
    assert "555-010" not in "".join(pg.get_text() for pg in s)
    assert "SECTION 399" in s[399].get_text()
