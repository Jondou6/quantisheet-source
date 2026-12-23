"""Dec 21 (Jon): exported estimating and takeoff PDFs carry the
QuantiSheet mark - a light tiled watermark drawn into the page, a footer
with the quantisheet.com link and the Free Edition notice, and the notice
in the file's rights properties - all behind one switch
(qs_mark.MARK_ON / set_enabled) for a paid version later. Made-up data."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import (assemblies, bidpackage, estimate_export,  # noqa: E402
                 estimate_lines as EL, proposal as P, qs_mark, settings)
from app.estimating import quotes                            # noqa: E402
from estimate_helpers import blank_doc                       # noqa: E402

COMP = {"name": "Test Builders LLC", "signer": "Test Signer"}
DATA = {"project": "Test Project", "client": "Test Client",
        "number": "T-0001", "date": "2026-10-01"}


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setattr(qs_mark, "MARK_ON", True)


def _job():
    d = blank_doc()
    EL.add(d, [EL.new_line("Test drywall", 1250, "sf", mat=1.5)])
    return d


def _marked(pdf):
    """Every page has the watermark, footer and notice in its text; the
    footer links to quantisheet.com; the rights are in the properties."""
    assert pdf.page_count
    pdf = fitz.open("pdf", pdf.tobytes())      # as written to disk
    for pg in pdf:
        text = pg.get_text()
        assert qs_mark.WATERMARK in text
        assert "Measured with QuantiSheet" in text
        assert "Free PDF Takeoff (quantisheet.com)" in text
        assert "QuantiSheet Free Edition" in text
        assert "Allstate Services LLC" in text
        assert any(lk.get("uri") == qs_mark.URL for lk in pg.get_links()), \
            (pg.number, pdf.page_count, pg.get_links())
        # drawn into the page, not an annotation, in one content stream
        assert not any(a.info.get("content", "").startswith("QuantiSheet")
                       for a in pg.annots())
        assert len(pg.get_contents()) == 1
    xmp = pdf.get_xml_metadata()
    assert "xmpRights:Marked>True" in xmp
    assert "Allstate Services LLC" in xmp
    assert qs_mark.RIGHTS in pdf.metadata["keywords"]
    return True


def test_words_in_one_place():
    assert qs_mark.FOOTER == ("Measured with QuantiSheet \u2014 Free PDF "
                              "Takeoff (quantisheet.com)")
    assert "Free Edition" in qs_mark.NOTICE
    assert "Free Edition" in qs_mark.RIGHTS


def test_proposal_marked():
    out = P.make_pdf(_job(), dict(DATA), COMP)
    assert _marked(out)


def test_estimate_summary_marked():
    d = _job()
    out = estimate_export.make_pdf(estimate_export.summary(d), "Test",
                                   COMP)
    assert _marked(out)


def test_quote_marked():
    d = _job()
    out = quotes.make_pdf(d, quotes.blank(), COMP, dict(DATA))
    assert _marked(out)


def test_takeoff_sheets_marked(tmp_path, monkeypatch):
    d = _job()
    monkeypatch.setattr(bidpackage, "takeoff_pages", lambda doc: [0])
    path = str(tmp_path / "sheets.pdf")
    assert bidpackage.sheets_pdf(d, path) == 1
    with fitz.open(path) as out:
        assert _marked(out)


def test_rotated_and_big_pages():
    d = fitz.open()
    for rot in (0, 90, 180, 270):
        d.new_page(width=612, height=792).set_rotation(rot)
    d.new_page(width=2592, height=1728)            # a 36x24 plan sheet
    qs_mark.apply(d)
    for pg in d:
        words = pg.get_text("words")
        foot = [w for w in words if w[4] == "Measured"]
        assert foot, pg.number
        # the footer reads level along the bottom edge as the page is seen
        r = fitz.Rect(foot[0][:4]) * pg.rotation_matrix
        assert r.y0 > pg.rect.height * 0.9, (pg.number, r)
        assert r.width > r.height


def test_switch_turns_it_all_off():
    qs_mark.set_enabled(False)
    try:
        assert not qs_mark.enabled()
        out = P.make_pdf(_job(), dict(DATA), COMP)
        for pg in out:
            assert "QuantiSheet Free Edition" not in pg.get_text()
            assert not pg.get_links()
        assert "Allstate" not in (out.get_xml_metadata() or "")
    finally:
        qs_mark.set_enabled(True)


def test_bid_forms_are_not_marked():
    """A filled official bid form must stay exactly as the owner made it."""
    import glob
    here = os.path.join(os.path.dirname(__file__), "..", "app")
    for f in glob.glob(os.path.join(here, "bidform_*.py")):
        with open(f, encoding="utf-8") as fh:
            assert "qs_mark" not in fh.read(), f
