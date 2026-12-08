"""Dec 5 stress test, follow-up: callouts and legends on rotated sheets
read upright and stay on the sheet."""
import fitz
import pytest

from app import annotate, legend


def _seen(page, a):
    return fitz.Rect(a.rect) * page.rotation_matrix


def _rot_of(doc, a):
    t, v = doc.xref_get_key(a.xref, "Rotate")
    return int(v) % 360 if t == "int" else 0


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_callout_text_reads_upright(rot):
    d = fitz.open()
    pg = d.new_page(width=800, height=600)
    pg.set_rotation(rot)
    # the box the person drew, wide as they see it, in page space
    seen_box = fitz.Rect(200, 150, 360, 190)
    box = seen_box * pg.derotation_matrix
    assert annotate.apply_op(d, annotate.new_op(
        "add_callout", 0, rect=list(box), text="Check this", tip=[100, 100]))
    pg = d[0]
    a = [x for x in pg.annots() if x.type[0] == fitz.PDF_ANNOT_FREE_TEXT][0]
    assert _rot_of(d, a) == rot


@pytest.mark.parametrize("rot", [0, 90, 270])
@pytest.mark.parametrize("style", [None, "takeoff"])
def test_legend_reads_upright_and_fits_the_sheet(rot, style):
    d = fitz.open()
    d.new_page(width=1224, height=792)
    d[0].set_rotation(rot)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=10, unit="ft"))
    annotate.apply_op(d, annotate.new_op(
        "add_polyline", 0, pts=[[100, 100], [300, 100]],
        measure={"type": "length", "value": 20.0, "unit": "ft",
                 "group": "Wall"}))
    annotate.apply_op(d, annotate.new_op(
        "add_count", 0, pt=[400, 300], n=1,
        measure={"type": "count", "value": 1, "unit": "ea",
                 "group": "Doors"}))
    rows = legend.rows(d, 0)
    pg = d[0]
    seen = fitz.Rect(40, 40, 200, 60)            # where they drew it
    p = {"rect": list(seen * pg.derotation_matrix), "title": "Legend",
         "rows": rows}
    if style:
        p["style"] = style
    assert annotate.apply_op(d, annotate.new_op("add_legend", 0, **p))
    pg = d[0]
    frame = [a for a in pg.annots() if annotate.is_legend(d, a)][0]
    fr = _seen(pg, frame)
    assert fr.width > fr.height                  # a wide table, as seen
    assert pg.rect.contains(fr)                  # on the sheet
    assert abs(fr.x0 - 40) < 2 and abs(fr.y0 - 40) < 2   # where drawn
    tag = annotate.tag_of(frame)
    texts = [a for a in pg.annots() if annotate.tag_of(a) == tag and
             a.type[0] == fitz.PDF_ANNOT_FREE_TEXT]
    assert texts
    for a in texts:
        assert _rot_of(d, a) == rot
        assert fr.contains(_seen(pg, a))
