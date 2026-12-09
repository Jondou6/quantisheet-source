"""Make Searchable (OCR) on the web (app/webapi_ocr.py, Dec 8): the PDF
side of web-ocr.js. Tesseract's part is played here by made-up TSV (what
tesseract.js hands back), so these run anywhere; the real engine is tried
in a browser by tools/web_test/ocr_run.js. What is saved is read back with
pypdf, which shares no code with PyMuPDF."""
import io
import os

import fitz
import pytest

from app import webapi, webapi_ocr as w

pypdf = pytest.importorskip("pypdf")
PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw          # noqa: E402

HEAD = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"


def tsv(words):
    """words: [(left, top, width, height, conf, text)] in tile pixels."""
    return HEAD + "".join(
        f"5\t1\t1\t1\t{k}\t1\t{a}\t{b}\t{c}\t{d}\t{conf}\t{t}\n"
        for k, (a, b, c, d, conf, t) in enumerate(words))


def scan_png(ink=True):
    img = Image.new("L", (850, 1100), 250)
    if ink:
        d = ImageDraw.Draw(img)
        for y in range(100, 600, 60):
            d.rectangle((100, y, 700, y + 18), fill=20)
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def made(tmp_path, rotate=0):
    """1 typed, 2 scan, 3 blank, 4 scan with a typed stamp."""
    doc = fitz.open()
    p = doc.new_page()
    for k in range(12):
        p.insert_text((72, 90 + 24 * k), "MADE-UP TYPED LINE %d of this page" % k, fontsize=14)
    p = doc.new_page()
    p.insert_image(p.rect, stream=scan_png())
    if rotate:
        p.set_rotation(rotate)
    doc.new_page()
    p = doc.new_page()
    p.insert_image(p.rect, stream=scan_png())
    p.insert_text((400, 760), "RECEIVED DEC 08", fontsize=12)
    path = str(tmp_path / "made-up.pdf")
    doc.save(path)
    doc.close()
    return path


@pytest.fixture(autouse=True)
def _tiles(tmp_path, monkeypatch):
    monkeypatch.setattr(w, "TILE_DIR", str(tmp_path / "tiles"))
    yield
    w.ocr_cancel()


GOOD = [(200, 300, 300, 50, 96, "MADE-UP"), (520, 300, 380, 50, 95, "ADDENDUM"),
        (200, 420, 220, 50, 93, "4000"), (440, 420, 120, 50, 91, "PSI"),
        (580, 420, 300, 50, 94, "concrete")]


def read_page(path, page, words):
    t = w.ocr_tiles(page)
    return t, w.ocr_add(page, [tsv(words)] + [HEAD] * (len(t["tiles"]) - 1))


def test_pages_are_sorted_and_real_text_is_never_read(tmp_path):
    path = made(tmp_path)
    got = w.ocr_begin(path)
    assert got["kinds"] == ["text", "scan", "blank", "mixed"]
    assert got["counts"] == {"text": 1, "scan": 1, "blank": 1, "mixed": 1}


def test_a_scan_gets_invisible_marked_words_and_nothing_else_changes(tmp_path):
    path = made(tmp_path)
    out = str(tmp_path / "out.pdf")
    w.ocr_begin(path)
    t, got = read_page(path, 1, GOOD + [(900, 900, 80, 40, 30, "zzqx"), (900, 1000, 40, 40, 95, "~~")])
    assert t["dpi"] == 300 and all(os.path.isfile(f["file"]) for f in t["tiles"])
    assert got["words"] == 5 and got["low"] == 1 and got["noise"] == 1
    fin = w.ocr_finish(out)
    assert fin["saved"]
    a, b = pypdf.PdfReader(path), pypdf.PdfReader(out)
    for i in (0, 2, 3):                       # untouched pages: same text, no mark
        assert a.pages[i].extract_text() == b.pages[i].extract_text()
        assert "/QSOCR" not in b.pages[i]
    text = b.pages[1].extract_text()
    assert "ADDENDUM" in text and "4000 PSI concrete" in text and "zzqx" not in text
    mark = b.pages[1]["/QSOCR"]
    assert int(mark["/Words"]) == 5 and "Tesseract" in mark["/Engine"]
    d = fitz.open(out)
    raw = d[1].read_contents()
    assert b"/QSOCR BMC" in raw and b"3 Tr" in raw       # invisible, marked
    src = fitz.open(path)
    assert w._same_look(src[1], d[1])
    assert w.page_kind(d, d[1]) == "ocr"                # not read twice


@pytest.mark.parametrize("rot", [90, 180, 270])
def test_a_turned_scan_gets_its_words_where_they_are_shown(tmp_path, rot):
    path = made(tmp_path, rotate=rot)
    out = str(tmp_path / "out.pdf")
    w.ocr_begin(path)
    t = w.ocr_tiles(1)
    zoom = t["dpi"] / 72.0
    _t, got = read_page(path, 1, GOOD)
    assert got["words"] == 5
    w.ocr_finish(out)
    d = fitz.open(out)
    p = d[1]
    hit = [r * p.rotation_matrix for r in p.search_for("ADDENDUM")]
    assert len(hit) == 1
    want = fitz.Rect(520 / zoom, 300 / zoom, 900 / zoom, 350 / zoom)
    # (the line is sized as a whole, so a word sits within a few points)
    assert abs(hit[0].x0 - want.x0) < 10 and abs(hit[0].y1 - want.y1) < 6
    assert hit[0].intersects(want)
    assert hit[0].width > hit[0].height                 # along its line


def test_a_typed_stamp_is_not_added_twice(tmp_path):
    path = made(tmp_path)
    out = str(tmp_path / "out.pdf")
    w.ocr_begin(path)
    z = 300 / 72.0
    stamp = [(int(400 * z), int(748 * z), int(60 * z), int(15 * z), 92, "RECEIVED")]
    words = [(a, b, c, d, conf, t) for a, b, c, d, conf, t in GOOD]
    t = w.ocr_tiles(3)
    # the stamp is in the tile that holds the bottom of the page
    feed = []
    for k, f in enumerate(t["tiles"]):
        clip = fitz.Rect(w._job["tiles"][3]["tiles"][k][0])
        mine = [(int(a - clip.x0 * z), int(b - clip.y0 * z), c, d, conf, tx)
                for a, b, c, d, conf, tx in words + stamp
                if clip.contains(fitz.Point((a + c / 2) / z, (b + d / 2) / z))]
        feed.append(tsv(mine))
    got = w.ocr_add(3, feed)
    assert got["words"] == 5 and got["already"] == 1
    w.ocr_finish(out)
    assert pypdf.PdfReader(out).pages[3].extract_text().count("RECEIVED") == 1


def test_junk_is_not_written_and_not_called_done(tmp_path):
    path = made(tmp_path)
    w.ocr_begin(path)
    junk = [(100 + 90 * k, 200, 40, 40, 70, t) for k, t in enumerate(["Q", "7", "Al", "N3", "AN", "J", "dv", "1X"])]
    _t, got = read_page(path, 1, junk)
    assert got["words"] == 0 and got["unsure"] == 8
    fin = w.ocr_finish(str(tmp_path / "out.pdf"))
    assert fin["saved"] is False and not os.path.exists(str(tmp_path / "out.pdf"))


def test_nothing_found_is_reported_not_marked(tmp_path):
    path = made(tmp_path)
    w.ocr_begin(path)
    _t, got = read_page(path, 1, [])
    assert got["words"] == 0 and "unsure" not in got
    assert w.ocr_finish(str(tmp_path / "o.pdf"))["saved"] is False


def test_the_wrong_number_of_tiles_adds_nothing(tmp_path):
    path = made(tmp_path)
    w.ocr_begin(path)
    t = w.ocr_tiles(1)
    with pytest.raises(ValueError, match="nothing was added"):
        w.ocr_add(1, [HEAD] * (len(t["tiles"]) + 1))


def test_a_changed_page_fails_the_check_and_the_file_is_removed(tmp_path, monkeypatch):
    path = made(tmp_path)
    out = str(tmp_path / "out.pdf")
    w.ocr_begin(path)
    read_page(path, 1, GOOD)
    # sabotage: a visible mark on a page that wasn't read
    w._job["doc"][0].insert_text((72, 700), "SNEAKED IN", fontsize=20)
    with pytest.raises(ValueError, match="page 1 changed"):
        w.ocr_finish(out)
    assert not os.path.exists(out)


def test_visible_ocr_text_fails_the_check(tmp_path, monkeypatch):
    path = made(tmp_path)
    out = str(tmp_path / "out.pdf")
    w.ocr_begin(path)
    real = fitz.Shape.insert_text

    def visible(self, *a, **k):
        k["render_mode"] = 0
        return real(self, *a, **k)
    monkeypatch.setattr(fitz.Shape, "insert_text", visible)
    read_page(path, 1, GOOD)
    with pytest.raises(ValueError, match="looks different"):
        w.ocr_finish(out)
    assert not os.path.exists(out)


def test_a_protected_pdf_is_refused(tmp_path):
    path = made(tmp_path)
    locked = str(tmp_path / "locked.pdf")
    d = fitz.open(path)
    d.save(locked, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="theirs", permissions=fitz.PDF_PERM_PRINT)
    with pytest.raises(ValueError, match="protected"):
        w.ocr_begin(locked)


def test_the_page_calls_reach_it_through_webapi(tmp_path):
    import json
    path = made(tmp_path)
    got = json.loads(webapi.call("ocr_begin", json.dumps({"path": path})))
    assert got["ok"] and got["pages"] == 4
    assert json.loads(webapi.call("ocr_cancel", "{}"))["ok"]
