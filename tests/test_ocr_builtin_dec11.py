"""OCR built in, with nothing to install (Dec 11, the Acrobat gaps).

Gemini's comparison: "OCR: included via free local Tesseract add-on" for
QuantiSheet against "built in out of the box, with cleaner font-matched
text layers" for Acrobat. Now the Tesseract inside PyMuPDF reads scans
with the English data shipped in app/data/tessdata when the Tesseract
program isn't installed (and always in the Mac App Store app), and every
OCR'd word is written on its own box, so selections and Find hits cover
the word on the scan from the first word of a line to the last."""
import hashlib
import os

import pytest

fitz = pytest.importorskip("fitz")

from app import acrobat, ocr, ocr_engine  # noqa: E402


def _scan(text_lines, size=20, dpi=200, width=612, height=400, grid=False):
    src = fitz.open()
    p = src.new_page(width=width, height=height)
    y = 60
    for t in text_lines:
        p.insert_text((60, y), t, fontsize=size)
        y += size * 2
    if grid:                                  # a form's boxes round each line
        for k in range(len(text_lines) + 1):
            yy = 60 - size * 1.4 + k * size * 2
            p.draw_line((40, yy), (width - 40, yy), width=1.2)
        for x in (40, width - 40):
            p.draw_line((x, 60 - size * 1.4), (x, yy), width=1.2)
    pix = p.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    scan = fitz.open()
    q = scan.new_page(width=width, height=height)
    q.insert_image(q.rect, pixmap=pix)
    return scan


@pytest.fixture
def builtin(monkeypatch):
    monkeypatch.setenv("QS_OCR_ENGINE", "builtin")
    assert ocr_engine.engine() == "builtin"


def test_the_english_data_ships_with_the_program():
    d = ocr_engine.builtin_tessdata()
    assert d and d.replace("\\", "/").endswith("app/data/tessdata")
    with open(os.path.join(d, "eng.traineddata"), "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == \
            ocr_engine.TESSDATA_SHA256
    assert os.path.isfile(os.path.join(d, "README.txt"))   # its license
    assert ocr_engine.builtin_available()


def test_built_in_reader_makes_a_scan_searchable(builtin):
    scan = _scan(["QUANTITY TAKEOFF SUMMARY", "Concrete footing 24 inch"])
    assert acrobat.pages_needing_ocr(scan) == [0]
    assert acrobat.make_searchable(scan) == 1
    text = scan[0].get_text().upper()
    assert "QUANTITY TAKEOFF" in text and "FOOTING" in text
    assert acrobat.pages_needing_ocr(scan) == []


def test_no_tesseract_program_means_the_built_in_reader(monkeypatch):
    monkeypatch.delenv("QS_OCR_ENGINE", raising=False)
    monkeypatch.setattr(ocr, "find_tesseract", lambda: None)
    assert ocr_engine.engine() == "builtin"
    assert acrobat.tessdata_dir() == ocr_engine.builtin_tessdata()
    assert "built in" in ocr_engine.label()


def test_mac_app_store_never_starts_the_tesseract_program(monkeypatch):
    monkeypatch.delenv("QS_OCR_ENGINE", raising=False)
    monkeypatch.setattr(ocr, "find_tesseract", lambda: "/opt/homebrew/bin/t")
    monkeypatch.setattr(ocr_engine.sys, "platform", "darwin")
    monkeypatch.setenv("APP_SANDBOX_CONTAINER_ID", "com.quantisheet")
    assert ocr_engine.program() is None
    assert ocr_engine.engine() == "builtin"


def test_nothing_at_all_says_so(monkeypatch):
    monkeypatch.setattr(ocr_engine, "engine", lambda: None)
    with pytest.raises(ocr.OCRUnavailable) as e:
        acrobat.make_searchable(_scan(["A"]))
    assert "Reinstall" in str(e.value)


def test_a_forms_boxes_are_not_read_as_letters(builtin):
    """Ruling lines read as | I l _ junk; they are taken off first."""
    scan = _scan(["Mobilization Demobilization 1 LS",
                  "Pump Station Signage 24 EA",
                  "Clearing and Grubbing 185 SY"], size=14, grid=True)
    acrobat.make_searchable(scan)
    text = scan[0].get_text()
    assert "Signage" in text and "Grubbing" in text
    assert "|" not in text


def test_big_title_letters_are_kept(builtin):
    scan = _scan(["TAKEOFF"], size=60, height=200)
    acrobat.make_searchable(scan)
    assert "TAKEOFF" in scan[0].get_text().upper()


def test_ocr_page_and_words_without_the_program(builtin):
    scan = _scan(["Rebar each way", "Footing schedule"])
    words = [w["text"] for w in ocr.ocr_words(scan[0])]
    assert "Footing" in words and "Rebar" in words
    lines = ocr.ocr_page_lines(scan[0])
    assert any(ln["text"].startswith("Rebar") for ln in lines)
    assert "schedule" in ocr.ocr_page(scan[0])


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_each_word_lands_on_its_own_box(rot):
    """The font-matched layer: one size per line, each word stretched to
    its own width, on rotated sheets too."""
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.set_rotation(rot)
    words = [(fitz.Rect(72, 100, 150, 114), "Concrete"),
             (fitz.Rect(158, 100, 230, 114), "footing"),
             (fitz.Rect(238, 100, 262, 114), "24"),
             (fitz.Rect(72, 140, 400, 160), "WIDEWORD")]
    assert acrobat.add_words(p, words) == 2           # two printed lines
    got = {g[4]: fitz.Rect(g[:4]) * p.rotation_matrix
           for g in p.get_text("words")}
    for r, t in words:
        assert abs(got[t].x0 - r.x0) < 0.5 and abs(got[t].x1 - r.x1) < 0.5
        assert got[t].y0 < r.y1 and got[t].y1 > r.y0
    assert p.get_text().split("\n")[0] == "Concrete footing 24"
    # invisible: the page looks the same
    assert b"3 Tr" in b"".join(d.xref_stream(x) for x in p.get_contents())
