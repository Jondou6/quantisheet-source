"""Word export that keeps the page's layout (Dec 11): columns as real
Word columns in reading order, pictures, fonts, page size, tables in
place without their text repeated."""
import re
import zipfile

import fitz

from app import acrobat, docx_export


def _two_columns(tmp_path):
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.insert_textbox(fitz.Rect(72, 60, 540, 100), "Quarterly Site Report",
                     fontsize=20, fontname="hebo")
    left = " ".join(f"Left {i} concrete pour." for i in range(30))
    right = " ".join(f"Right {i} steel delivery." for i in range(30))
    p.insert_textbox(fitz.Rect(72, 110, 296, 500), left, fontsize=10)
    p.insert_textbox(fitz.Rect(316, 110, 540, 500), right, fontsize=10)
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 40), 0)
    pix.clear_with(200)
    p.insert_image(fitz.Rect(72, 520, 252, 640), pixmap=pix)
    p.insert_textbox(fitz.Rect(72, 660, 540, 700),
                     "Closing paragraph after the picture.", fontsize=11)
    return d


def _xml(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_two_columns_become_word_columns_in_reading_order(tmp_path):
    out = acrobat.export_word(_two_columns(tmp_path),
                              str(tmp_path / "a.docx"))
    parts = _xml(out)
    doc = parts["word/document.xml"].decode()
    assert 'w:cols w:num="2"' in doc
    assert 'w:type w:val="continuous"' in doc
    # the whole left column comes before the right one
    assert doc.index("Left 29") < doc.index("Right 0")
    assert doc.index("Quarterly Site Report") < doc.index("Left 0")
    assert doc.index("Right 29") < doc.index("Closing paragraph")
    # the right column opens with the column break, not an empty line
    assert re.search(r'<w:br w:type="column"/></w:r><w:r><w:rPr>.*?'
                     r'Right 0', doc)
    # page size of the PDF page (Letter) in twips
    assert 'w:w="12240" w:h="15840"' in doc
    # heading keeps bold and its size
    assert "<w:b/>" in doc and '<w:sz w:val="40"/>' in doc


def test_pictures_come_along(tmp_path):
    out = acrobat.export_word(_two_columns(tmp_path),
                              str(tmp_path / "a.docx"))
    parts = _xml(out)
    media = [n for n in parts if n.startswith("word/media/")]
    assert len(media) == 1
    rels = parts["word/_rels/document.xml.rels"].decode()
    assert media[0].split("/", 1)[1] in rels
    doc = parts["word/document.xml"].decode()
    assert "<wp:inline" in doc and 'r:embed="rIdImg1"' in doc
    ext = media[0].rsplit(".", 1)[1]
    assert f'Extension="{ext}"' in parts["[Content_Types].xml"].decode()
    # at its size on the page: 180 x 120 pt
    assert f'cx="{180 * 12700}" cy="{120 * 12700}"' in doc


def test_watermark_behind_text_is_left_out(tmp_path):
    d = fitz.open()
    p = d.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 50, 50), 0)
    pix.clear_with(230)
    p.insert_image(fitz.Rect(150, 200, 450, 500), pixmap=pix)
    p.insert_text((160, 300), "Text over the watermark", fontsize=12)
    out = acrobat.export_word(d, str(tmp_path / "w.docx"))
    parts = _xml(out)
    assert not [n for n in parts if n.startswith("word/media/")]
    assert "Text over the watermark" in parts["word/document.xml"].decode()


def test_table_in_place_without_its_text_twice(tmp_path):
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 80), "Before the table", fontsize=12)
    x = [72, 200, 330, 460]
    y = [100, 125, 150, 175]
    for xx in x:
        p.draw_line((xx, y[0]), (xx, y[-1]))
    for yy in y:
        p.draw_line((x[0], yy), (x[-1], yy))
    for r, row in enumerate([("Item", "Qty", "Cost"), ("Door", "4", "1200"),
                             ("Window", "12", "900")]):
        for c, txt in enumerate(row):
            p.insert_text((x[c] + 4, y[r] + 17), txt, fontsize=10)
    p.insert_text((72, 220), "After the table", fontsize=12)
    out = acrobat.export_word(d, str(tmp_path / "t.docx"))
    doc = _xml(out)["word/document.xml"].decode()
    assert doc.count("<w:tbl>") == 1
    assert doc.count("Window") == 1
    assert doc.index("Before the table") < doc.index("<w:tbl>") < \
        doc.index("After the table")


def test_bands():
    def blk(x0, y0, x1, y1, n=3):
        return {"type": 0, "bbox": (x0, y0, x1, y1),
                "lines": [{"spans": [{"text": "x"}]}] * n}
    page = fitz.open().new_page()
    head = blk(72, 60, 540, 80, 1)
    a, b = blk(72, 100, 290, 400), blk(320, 100, 540, 380)
    foot = blk(72, 420, 540, 440, 1)
    out = docx_export.bands(page, [b, foot, head, a])
    assert [c for c, _g in out] == [1, 2, 1]
    assert out[1][1] == [[a], [b]]
    # two one-line labels side by side are not two columns
    l1, l2 = blk(72, 100, 200, 112, 1), blk(320, 100, 450, 112, 1)
    assert [c for c, _g in docx_export.bands(page, [l1, l2])] == [1]


def test_opens_in_python_docx(tmp_path):
    import pytest
    docx = pytest.importorskip("docx")
    out = acrobat.export_word(_two_columns(tmp_path),
                              str(tmp_path / "a.docx"))
    d = docx.Document(out)
    assert len(d.sections) == 3
    assert len(d.inline_shapes) == 1


# ---- the web, iPhone, iPad and Android ----------------------------------------

def test_web_call_makes_the_word_file(tmp_path):
    import json
    from app import webapi
    p, o = str(tmp_path / "job.pdf"), str(tmp_path / "out.docx")
    _two_columns(tmp_path).save(p)
    r = json.loads(webapi.call("word_export", json.dumps(
        {"path": p, "out": o})))
    assert r["pages"] == 1
    assert 'w:cols w:num="2"' in _xml(o)["word/document.xml"].decode()


def test_web_tools_offer_save_as_word():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "web_app", "web-pdf.js"),
              encoding="utf-8") as f:
        js = f.read()
    assert js.count('on(top, "word"') == 1
    assert 'btn("Save as Word", { a: "word" })' in js
    assert 'call("word_export"' in js
    with open(os.path.join(root, "tools", "web_modules.txt"),
              encoding="utf-8") as f:
        assert "app.docx_export" in f.read().split()
