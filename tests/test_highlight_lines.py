"""Dec 8: dragging Highlight over several lines of an emailed invoice
made one big yellow oval. The line rects must stay one line tall and
apart, so each highlight hugs its own line."""
import pytest

fitz = pytest.importorskip("fitz")
from app import annotate  # noqa: E402


def _page():
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    y = 100
    for i in range(8):
        page.insert_text((72, y), f"10/2{i}/26  JFP  Review and respond to "
                                  f"e-mail number {i}", fontsize=11)
        y += 16
    return doc, page


def test_lines_found_and_do_not_overlap():
    doc, page = _page()
    box = fitz.Rect(40, 80, 560, 240)
    rects = sorted(annotate.text_rects(page, box), key=lambda r: r.y0)
    assert len(rects) == 8
    for a, b in zip(rects, rects[1:]):
        assert a.y1 <= b.y0 + 0.5            # stacked, not merged
    assert all(r.height < 16 for r in rects)
    doc.close()


def test_glyph_height_switch_put_back():
    doc, page = _page()
    before = fitz.TOOLS.set_small_glyph_heights()
    annotate.text_rects(page, fitz.Rect(40, 80, 560, 240))
    assert fitz.TOOLS.set_small_glyph_heights() == before
    doc.close()


def test_word_counted_when_its_middle_is_in_the_box():
    doc, page = _page()
    word = page.get_text("words")[0]
    r = fitz.Rect(word[:4])
    box = fitz.Rect(r.x0 - 2, (r.y0 + r.y1) / 2 - 1, r.x1 + 2, r.y1 + 2)
    assert annotate.text_rects(page, box)
    doc.close()
