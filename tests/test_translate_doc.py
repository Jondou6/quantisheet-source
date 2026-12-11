"""Translate a whole PDF (app/translate_doc.py, Dec 10): the words are
replaced in place and everything else on the page stays. The translator
here is a stand-in (each word made longer): what is tested is the page,
not the quality of a translation."""
import re

import fitz
import pytest

from app import translate_doc as td


def fake(texts):
    return [re.sub(r"[^\W\d_]{3,}", lambda m: m.group(0) + "o", t)
            for t in texts]


def _spec(path=None, rotate=0):
    """A made-up spec page: a heading, a wrapped paragraph, a list, a
    table with a ruled line, a dimension, vertical text, a markup."""
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 80), "SECTION 09 29 00 - GYPSUM BOARD", fontsize=13)
    p.insert_textbox(fitz.Rect(72, 100, 400, 160),
                     "The Contractor shall furnish all labor, materials "
                     "and equipment needed to complete the made-up work "
                     "shown on the drawings.", fontsize=10)
    p.insert_text((72, 190), "A.  Install gypsum board on metal studs.",
                  fontsize=10)
    p.insert_text((72, 204), "B.  Tape and finish all joints.", fontsize=10)
    p.insert_text((72, 260), "Item", fontsize=10)
    p.insert_text((300, 260), "Quantity", fontsize=10)
    p.insert_text((72, 280), "Gypsum board", fontsize=10)
    p.insert_text((300, 280), "1,250 SF", fontsize=10)
    p.draw_line((60, 266), (500, 266))
    p.draw_rect(fitz.Rect(60, 246, 500, 288))
    p.insert_text((72, 330), "3'-6\"", fontsize=10)
    p.insert_text((72, 350), "A-501", fontsize=10)
    p.insert_text((540, 500), "Vertical made-up note", fontsize=10,
                  rotate=90)
    p.add_text_annot((420, 100), "a made-up markup note")
    p.insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(72, 320, 120,
                                                             335),
                   "page": 0, "to": fitz.Point(0, 0)})
    if rotate:
        p.set_rotation(rotate)
    data = d.tobytes()
    if path:
        with open(path, "wb") as f:
            f.write(data)
    return data


def _words(doc, pno=0):
    return " ".join(doc[pno].get_text().split())


def test_words_change_and_everything_else_stays(tmp_path):
    out = str(tmp_path / "es.pdf")
    src = fitz.open(stream=_spec(), filetype="pdf")
    res = td.translate_file(_spec(), out, "Spanish", fake)
    d = fitz.open(out)
    text = _words(d)
    assert "SECTIONo 09 29 00 - GYPSUMo BOARDo" in text
    assert "Theo Contractoro shallo furnisho" in text
    assert "Verticalo" in text
    # numbers, dimensions and sheet numbers are exactly as they were
    for keep in ("3'-6\"", "A-501", "1,250 SF", "09 29 00"):
        assert keep in text, keep
    assert "Contractor shall" not in text            # the old words are gone
    # the line work, the markup and the link are untouched
    assert len(d[0].get_drawings()) == len(src[0].get_drawings())
    assert [a.info["content"] for a in d[0].annots()] == \
        ["a made-up markup note"]
    assert len(d[0].get_links()) == 1
    assert res["made"]["failed"] == 0 and res["made"]["written"] >= 8
    assert "Machine translation" in text or "Machineo" in text
    assert res["text"].startswith("Translated ")


def test_list_markers_and_table_cells_stay_apart():
    d = fitz.open(stream=_spec(), filetype="pdf")
    us = {u["text"]: u for u in td.units(d)["units"]}
    assert us["Install gypsum board on metal studs."]["head"].strip() == "A."
    assert us["Tape and finish all joints."]["head"].strip() == "B."
    assert "Item" in us and "Quantity" in us and "Gypsum board" in us
    para = [u for u in us.values() if u["text"].startswith("The Contractor")]
    assert len(para) == 1 and len(para[0]["lines"]) >= 2
    assert para[0]["text"].endswith("drawings.")
    assert not us["A-501"]["send"] and not us["3'-6\""]["send"]


def test_translation_sits_where_the_original_sat(tmp_path):
    out = str(tmp_path / "es.pdf")
    td.translate_file(_spec(), out, "Spanish", fake, mark=False)
    a = {u["text"][:8]: u for u in td.units(
        fitz.open(stream=_spec(), filetype="pdf"))["units"]}
    b = {u["text"][:8]: u for u in td.units(fitz.open(out))["units"]}
    for key, was in (("SECTION", a["SECTION "]), ("Gypsum", a["Gypsum b"])):
        now = next(u for k, u in b.items() if k.startswith(key))
        assert abs(now["rect"][0] - was["rect"][0]) < 2.5
        assert abs(now["rect"][1] - was["rect"][1]) < 2.5
        assert abs(now["size"] - was["size"]) < 0.2    # same size: it fits


@pytest.mark.parametrize("rotate", [90, 180, 270])
def test_turned_pages(tmp_path, rotate):
    out = str(tmp_path / "es.pdf")
    res = td.translate_file(_spec(rotate=rotate), out, "Spanish", fake)
    d = fitz.open(out)
    assert d[0].rotation == rotate
    assert "Theo Contractoro shallo" in _words(d)
    assert res["made"]["failed"] == 0
    # the heading is still where it was on the page as drawn
    a = td.units(fitz.open(stream=_spec(rotate=rotate), filetype="pdf"))
    b = td.units(d)
    was = next(u for u in a["units"] if u["text"].startswith("SECTION"))
    now = next(u for u in b["units"] if u["text"].startswith("SECTION"))
    assert abs(now["rect"][0] - was["rect"][0]) < 2.5
    assert abs(now["rect"][1] - was["rect"][1]) < 2.5


def test_long_translation_grows_into_empty_room_before_shrinking(tmp_path):
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Made-up heading", fontsize=12)
    out = str(tmp_path / "o.pdf")
    td.translate_file(d.tobytes(), out, "Spanish",
                      lambda ts: [t + " and a good deal more words after it"
                                  for t in ts], mark=False)
    u = td.units(fitz.open(out))["units"][0]
    assert abs(u["size"] - 12) < 0.2 and len(u["lines"]) == 1


def test_no_room_is_written_smaller_and_counted(tmp_path):
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Made-up cell", fontsize=12)
    p.draw_rect(fitz.Rect(70, 86, 150, 104))        # a tight box around it
    out = str(tmp_path / "o.pdf")
    res = td.translate_file(d.tobytes(), out, "Spanish",
                            lambda ts: [t + " with far too many words to "
                                        "fit inside its little box"
                                        for t in ts], mark=False)
    u = td.units(fitz.open(out))["units"][0]
    assert u["size"] < 12 * td.SMALL
    assert u["rect"][2] <= 151 and u["rect"][3] <= 106
    assert res["made"]["small"] == 1
    assert any("smaller" in w for w in res["warnings"])


def test_contents_row_keeps_its_dots_and_page_number(tmp_path):
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Made-up Summary ................ 12",
                  fontsize=11)
    out = str(tmp_path / "o.pdf")
    td.translate_file(d.tobytes(), out, "Spanish", fake, mark=False)
    text = _words(fitz.open(out))
    assert "Summaryo" in text and "................ 12" in text


def test_scanned_page_is_said_not_skipped_in_silence(tmp_path):
    d = fitz.open()
    p = d.new_page()
    pix = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 50, 50))
    pix.clear_with(200)
    p.insert_image(p.rect, pixmap=pix)
    with pytest.raises(ValueError, match="Make Searchable"):
        td.translate_file(d.tobytes(), str(tmp_path / "o.pdf"), "Spanish",
                          fake)
    q = d.new_page()
    q.insert_text((72, 100), "Made-up words here", fontsize=11)
    res = td.translate_file(d.tobytes(), str(tmp_path / "o.pdf"),
                            "Spanish", fake)
    assert res["info"]["scanned_pages"] == [1]
    assert any("page 1" in w and "OCR" in w for w in res["warnings"])


def test_searchable_scan_is_covered_and_rewritten(tmp_path):
    s = fitz.open()
    sp = s.new_page()
    sp.insert_text((72, 100), "Bidders shall visit the site.", fontsize=12)
    d = fitz.open()
    p = d.new_page()
    p.insert_image(p.rect, pixmap=sp.get_pixmap(dpi=100))
    p.insert_text((72, 100), "Bidders shall visit the site.", fontsize=12,
                  render_mode=3)                     # the hidden OCR words
    out = str(tmp_path / "o.pdf")
    res = td.translate_file(d.tobytes(), out, "Spanish", fake, mark=False)
    assert res["made"]["covered_pages"] == [1]
    o = fitz.open(out)
    assert "Bidderso shallo visito" in _words(o)
    # the picture's own words are covered: white where they were
    pix = o[0].get_pixmap(dpi=72, clip=fitz.Rect(300, 86, 400, 104))
    assert min(pix.samples) > 240


def test_text_the_page_does_not_show_is_left_alone(tmp_path):
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Made-up words that show", fontsize=11)
    p.insert_text((72, 300), "Covered made-up words", fontsize=11)
    p.draw_rect(fitz.Rect(60, 285, 300, 310), color=None, fill=(1, 1, 1))
    out = str(tmp_path / "o.pdf")
    res = td.translate_file(d.tobytes(), out, "Spanish", fake, mark=False)
    assert res["info"]["unseen"] == 1
    pix = fitz.open(out)[0].get_pixmap(dpi=72,
                                       clip=fitz.Rect(60, 285, 300, 310))
    assert min(pix.samples) > 240                    # still covered


def test_repeated_words_are_asked_once_and_batches_are_small():
    d = fitz.open()
    for _ in range(3):
        p = d.new_page()
        p.insert_text((72, 60), "Made-up Project Manual", fontsize=10)
        p.insert_text((72, 700), "Made-up footer line", fontsize=10)
    asked = []

    def tr(ts):
        asked.append(list(ts))
        return fake(ts)
    got = td.translate_units(td.units(d)["units"], tr, "Spanish",
                             notice=False)
    assert sum(len(a) for a in asked) == 2 and len(got["done"]) == 6
    assert td.batches(["x" * 3000, "y" * 3000, "z"]) == [[0], [1, 2]]
    assert len(td.batches(["a"] * 45)) == 3


def test_a_failure_part_way_keeps_what_was_done(tmp_path):
    d = fitz.open()
    for k in range(30):
        p = d.new_page()
        p.insert_text((72, 100), f"Made-up paragraph number {k} "
                      + "word " * (k + 1), fontsize=10)
    calls = []

    def tr(ts):
        calls.append(1)
        if len(calls) > 1:
            raise RuntimeError("the AI stopped answering")
        return fake(ts)
    res = td.translate_file(d.tobytes(), str(tmp_path / "o.pdf"),
                            "Spanish", tr)
    assert res["got"]["error"] == "the AI stopped answering"
    assert 0 < res["made"]["written"] < 30
    assert any("part way" in w for w in res["warnings"])

    def dead(ts):
        raise RuntimeError("no AI here")
    with pytest.raises(RuntimeError, match="no AI here"):
        td.translate_file(d.tobytes(), str(tmp_path / "o2.pdf"), "Spanish",
                          dead)


def test_cancel_before_anything_raises_stopped(tmp_path):
    d = fitz.open()
    d.new_page().insert_text((72, 100), "Made-up words", fontsize=10)
    with pytest.raises(td.Stopped):
        td.translate_file(d.tobytes(), str(tmp_path / "o.pdf"), "Spanish",
                          fake, cancelled=lambda: True)


def test_other_alphabets_are_written_and_read_back(tmp_path):
    d = fitz.open()
    d.new_page().insert_text((72, 100), "Made-up safety notice",
                             fontsize=11)
    for lang, text in (("Chinese (Simplified)", "承包商应提供所有劳动力"),
                       ("Korean", "계약자는 모든 노동력을 제공"),
                       ("Vietnamese", "Nhà thầu phải cung cấp nhân công"),
                       ("Polish", "Wykonawca dostarczy całą robociznę")):
        out = str(tmp_path / "o.pdf")
        td.translate_file(d.tobytes(), out, lang, lambda ts, t=text: [
            t for _ in ts], mark=False)
        assert text.replace(" ", "") in _words(fitz.open(out)).replace(
            " ", ""), lang


def test_page_list():
    assert td.page_list("1-3, 7", 10) == [0, 1, 2, 6]
    assert td.page_list(None, 3) == [0, 1, 2]
    assert td.page_list("5-4", 10) == [3, 4]
    for bad in ("0", "11", "a-b", ","):
        with pytest.raises(ValueError):
            td.page_list(bad, 10)


def test_only_the_picked_pages_change(tmp_path):
    d = fitz.open()
    for k in range(3):
        d.new_page().insert_text((72, 100), f"Made-up page words {k}",
                                 fontsize=10)
    out = str(tmp_path / "o.pdf")
    td.translate_file(d.tobytes(), out, "Spanish", fake, pages="2",
                      mark=False)
    o = fitz.open(out)
    assert "Made-up page words 0" in _words(o, 0)
    assert "Madeo-up pageo wordso 1" in _words(o, 1)
    assert "Made-up page words 2" in _words(o, 2)
