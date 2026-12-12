"""Edit Text keeps the paragraph's look when its font is only a subset
(Dec 11, deeper font matching).

A PDF usually carries only the letters it used. An edit that needs a new
letter used to fall back to Helvetica, Times or Courier. Now the same font
installed on the computer is used, else one with the same letter widths
(Calibri -> Carlito, Arial -> Liberation Sans ...), so the edited line
looks and wraps like the rest of the paragraph."""
import glob
import os

import pytest

fitz = pytest.importorskip("fitz")

from app import annotate, fontmatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHIPPED = os.path.join(ROOT, "app", "data", "fonts")


@pytest.mark.parametrize("name,fam,bold,italic", [
    ("ABCDEF+Calibri-BoldItalic", "calibri", True, True),
    ("Arial,Bold", "arial", True, False),
    ("ArialMT", "arial", False, False),
    ("TimesNewRomanPS-BoldMT", "timesnewroman", True, False),
    ("TimesNewRomanPSMT", "timesnewroman", False, False),
    ("CourierNewPSMT", "couriernew", False, False),
    ("Helvetica-Oblique", "helvetica", False, True),
    ("Times-Roman", "times", False, False),
])
def test_pdf_font_names_are_read(name, fam, bold, italic):
    assert fontmatch.split_name(name) == (fam, bold, italic)


def _fake_fonts(tmp_path, *files):
    d = tmp_path / "fonts"
    d.mkdir()
    for f in files:
        src = os.path.join(SHIPPED, f)
        (d / f).write_bytes(open(src, "rb").read())
    return str(d)


def test_installed_then_metric_then_nothing(tmp_path):
    d = _fake_fonts(tmp_path, "LiberationSans-Regular.ttf",
                    "LiberationSans-Bold.ttf")
    # the font itself is installed
    p, how = fontmatch.match("XYZABC+LiberationSans", text="Quartz",
                             dirs=[d])
    assert p and how in ("installed", "shipped")
    # Arial isn't, but a font with Arial's letter widths is
    p, how = fontmatch.match("Arial-BoldMT", text="Quartz", dirs=[d])
    assert p.endswith("LiberationSans-Bold.ttf") and how in ("metric",
                                                              "shipped")
    # nothing like Garamond: the standard font, as before
    assert fontmatch.match("Garamond", text="Quartz", dirs=[d]) == \
        (None, None)


def _subset_pdf(tmp_path, fontfile):
    """A paragraph in a subset of `fontfile`, as most PDFs carry it."""
    d = fitz.open()
    pg = d.new_page()
    pg.insert_font(fontname="F1", fontfile=fontfile)
    pg.insert_text((72, 100), "Abc def", fontname="F1", fontsize=12)
    d.subset_fonts()
    out = str(tmp_path / "subset.pdf")
    d.save(out)
    return fitz.open(out)


def test_an_edit_needing_new_letters_uses_the_matching_font(tmp_path):
    reg = os.path.join(SHIPPED, "LiberationSans-Regular.ttf")
    d = _subset_pdf(tmp_path, reg)
    pg = d[0]
    name = pg.get_text("dict")["blocks"][0]["lines"][0]["spans"][0]["font"]
    assert "+" in name or "Liberation" in name
    # the subset lacks Q, z and x: the paragraph's own font can't be used
    assert annotate._embedded_font(d, pg, name, "Quartz xylo") is None
    blk = pg.get_text("dict")["blocks"][0]
    r = fitz.Rect(blk["bbox"])
    html = ('<p style="text-align:left"><span style="font-size:12pt;'
            'font-family:psorig;color:#000000">Quartz xylo</span></p>')
    assert annotate.apply_op(d, annotate.new_op(
        "replace_block", 0, rect=list(r + (0, 0, 120, 0)), text="Quartz xylo",
        html=html, size=12, color=[0, 0, 0], font=name))
    fonts = {s["font"] for b in d[0].get_text("dict")["blocks"]
             for ln in b.get("lines", []) for s in ln["spans"]
             if "Quartz" in s["text"]}
    assert fonts and all("Liberation" in f for f in fonts), fonts


def test_plain_text_edit_uses_the_matching_font_too(tmp_path):
    reg = os.path.join(SHIPPED, "LiberationSans-Regular.ttf")
    d = _subset_pdf(tmp_path, reg)
    name = d[0].get_text("dict")["blocks"][0]["lines"][0]["spans"][0]["font"]
    r = fitz.Rect(d[0].get_text("dict")["blocks"][0]["bbox"])
    assert annotate.apply_op(d, annotate.new_op(
        "replace_block", 0, rect=list(r + (0, 0, 120, 0)),
        text="Quartz xylo", size=12, color=[0, 0, 0], font=name))
    fonts = {s["font"] for b in d[0].get_text("dict")["blocks"]
             for ln in b.get("lines", []) for s in ln["spans"]
             if "Quartz" in s["text"]}
    assert fonts and all("Liberation" in f for f in fonts), fonts


def test_big_fonts_are_not_copied_into_the_pdf(tmp_path, monkeypatch):
    d = _fake_fonts(tmp_path, "LiberationSans-Regular.ttf")
    monkeypatch.setattr(fontmatch, "MAX_BYTES", 10)
    monkeypatch.setattr(fontmatch, "_shipped_dir", lambda: str(tmp_path))
    assert fontmatch.match("LiberationSans", dirs=[d]) == (None, None)


@pytest.mark.skipif(not glob.glob("/usr/share/fonts/**/Carlito-*.ttf",
                                  recursive=True),
                    reason="needs Carlito installed")
def test_calibri_becomes_carlito_when_calibri_is_missing():
    p, how = fontmatch.match("ABCDEF+Calibri-Bold", text="Total due")
    assert "Carlito-Bold" in p and how == "metric"
