"""Edit Text edits one paragraph or one line of a form, never a whole form
at once (Dec 4, Contracting: clicking a value in a signature block opened
every label piled on top of each other). Made-up forms only."""
import os

import pytest

from app import editunits

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def L(text, x0, y, w, size=10.0, flags=0):
    return {"bbox": [x0, y, x0 + w, y + size * 1.2], "dir": (1.0, 0.0),
            "spans": [{"text": text, "size": size, "flags": flags,
                       "font": "Helvetica", "color": 0}]}


FORM = {"blocks": [{"type": 0, "bbox": [72, 100, 520, 200], "lines": [
    L("Sworn to and subscribed before me this", 72, 100, 190),
    L("day of", 380, 100, 30),
    L("COUNTY OF", 72, 130, 58),
    L("STATE OF", 72, 144, 52),
    L("Company Name", 400, 144, 70),
    L("Trade Contractor/Subcontractor/Supplier", 300, 170, 200, flags=16),
    L("Application for Payment No.", 72, 170, 130),
]}]}


def test_a_form_block_is_one_unit_per_label():
    us = editunits.units(FORM, (0, 0, 612, 792))
    assert len(us) == 7 and all(len(u["lines"]) == 1 for u in us)
    by = {editunits.info(u)["text"]: editunits.info(u) for u in us}
    assert by["Trade Contractor/Subcontractor/Supplier"]["bold"]
    assert not by["STATE OF"]["bold"]            # its own look, not the
    assert by["STATE OF"]["line_height"] is None  # block's longest span
    # a line grows to the right as far as the page edge: it never wraps
    # by itself
    sworn = by["Sworn to and subscribed before me this"]
    assert sworn["grow"] and sworn["rect"][2] == pytest.approx(606)
    assert sworn["own"][2] == 262
    assert by["day of"]["rect"][2] == pytest.approx(606)
    # and only its own line is taken away
    assert by["STATE OF"]["clear"] == [[71.5, 147.0, 124.5, 153.0]]


def test_one_line_with_wide_gaps_is_several_pieces():
    def S(text, x0, w):
        return {"text": text, "size": 10.0, "flags": 0, "font": "Helvetica",
                "color": 0, "bbox": [x0, 100, x0 + w, 112]}
    row = {"blocks": [{"type": 0, "bbox": [72, 100, 520, 112], "lines": [
        {"bbox": [72, 100, 520, 112], "dir": (1.0, 0.0), "spans": [
            S("Sworn to and subscribed ", 72, 120), S("before me this", 192, 70),
            S("day of", 380, 30), S("  ", 410, 6), S(",", 500, 4)]}]}]}
    us = editunits.units(row, (0, 0, 612, 792))
    assert [editunits.info(u)["text"] for u in us] == [
        "Sworn to and subscribed before me this", "day of", ","]
    assert editunits.info(us[1])["clear"][0][0] == pytest.approx(379.5)


def test_wrapped_text_is_still_one_paragraph():
    para = {"blocks": [{"type": 0, "bbox": [72, 300, 540, 350], "lines": [
        L("The undersigned further agrees that the making and receipt of",
          72, 300, 468),
        L("payment and execution of this Waiver shall in no way release",
          72, 312, 466),
        L("the undersigned from its obligations.", 72, 324, 200)]}]}
    us = editunits.units(para, (0, 0, 612, 792))
    assert len(us) == 1
    i = editunits.info(us[0])
    assert i["lines"] == 3 and not i["grow"]
    assert i["line_height"] == pytest.approx(12)
    assert i["rect"] == [72, 300, 540, 336]
    assert i["text"].startswith("The undersigned further agrees")
    assert "\n" not in i["rich_text"]


def test_lines_that_end_early_are_their_own_units():
    letter = {"blocks": [{"type": 0, "bbox": [72, 100, 400, 150], "lines": [
        L("Made-up Builders, Inc.", 72, 100, 110),
        L("100 Example Street, Suite 200, Sampletown", 72, 112, 210),
        L("Attention: Accounts", 72, 124, 95)]}]}
    us = editunits.units(letter, (0, 0, 612, 792))
    # the short first line is its own piece; a full line with a short one
    # under it reads as a two-line paragraph
    assert [len(u["lines"]) for u in us] == [1, 2]


def test_point_picks_the_smallest_unit():
    us = editunits.units(FORM, (0, 0, 612, 792))
    u = editunits.at(us, 390, 105)
    assert editunits.info(u)["text"] == "day of"
    assert editunits.at(us, 300, 500) is None


def test_stacked_lines_too_close_don_t_pile_up():
    """Line spacing never comes out smaller than the text."""
    tight = {"blocks": [{"type": 0, "bbox": [72, 100, 540, 130], "lines": [
        L("This is a long line of wrapped text that runs to the edge of it",
          72, 100, 468),
        L("and this is the second line of the same paragraph right here ok",
          72, 107, 468),
        L("and a third.", 72, 114, 60)]}]}
    for u in editunits.units(tight, (0, 0, 612, 792)):
        lh = editunits.info(u)["line_height"]
        assert lh is None or lh >= 9


# ---- on a real page --------------------------------------------------------
fitz = pytest.importorskip("fitz")


def _form():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 110), "Sworn to and subscribed before me this",
                  fontsize=10)
    p.insert_text((380, 110), "day of", fontsize=10)
    p.insert_text((72, 140), "COUNTY OF", fontsize=10)
    p.insert_text((72, 152), "STATE OF", fontsize=10)
    p.insert_text((400, 152), "Company Name", fontsize=10)
    p.insert_text((72, 180), "Application for Payment No.", fontsize=10)
    p.insert_text((230, 180), "26.X.000-INV0000", fontsize=10)
    return d, p


def test_editing_one_value_leaves_the_rest_of_the_form():
    from app import annotate
    d, p = _form()
    us = editunits.units(p.get_text("dict"), tuple(p.rect))
    u = next(u for u in us
             if editunits.info(u)["text"] == "26.X.000-INV0000")
    i = editunits.info(u)
    assert i["grow"] and i["rect"][2] > 500      # room to type a longer one
    assert annotate.apply_op(d, annotate.new_op(
        "replace_block", 0, rect=i["rect"], clear=i["clear"],
        text="26.X.000-INV0000-REVISED-AND-LONGER", size=10, font="Helvetica",
        color=[0, 0, 0], align="left"))
    text = p.get_text()
    for keep in ("Sworn to and subscribed before me this", "day of",
                 "COUNTY OF", "STATE OF", "Company Name",
                 "Application for Payment No."):
        assert keep in text
    assert "26.X.000-INV0000-REVISED-AND-LONGER" in text    # on one line
    assert text.count("26.X.000-INV0000") == 1


def test_editing_a_label_keeps_the_line_right_under_it():
    from app import annotate
    d, p = _form()
    us = editunits.units(p.get_text("dict"), tuple(p.rect))
    i = editunits.info(next(u for u in us
                            if editunits.info(u)["text"] == "COUNTY OF"))
    annotate.apply_op(d, annotate.new_op(
        "replace_block", 0, rect=i["rect"], clear=i["clear"],
        text="PARISH OF", size=10, font="Helvetica", color=[0, 0, 0]))
    text = p.get_text()
    assert "PARISH OF" in text and "COUNTY OF" not in text
    assert "STATE OF" in text


def test_bad_clear_boxes_fall_back_to_the_whole_box():
    from app import annotate
    r = fitz.Rect(10, 10, 50, 20)
    assert annotate._clear_rects(r, {"clear": "junk"}) == [r]
    assert annotate._clear_rects(r, {"clear": [[1, 2, 3]]}) == [r]
    assert annotate._clear_rects(r, {"clear": [[5, 5, 1, 1]]}) == [r]
    assert annotate._clear_rects(r, {}) == [r]
    assert annotate._clear_rects(r, {"clear": [[1, 2, 30, 40]]}) == \
        [fitz.Rect(1, 2, 30, 40)]


from test_gui import win, qapp                              # noqa: E402,F401


def test_editor_opens_one_value_and_grows_as_you_type(qapp, win, tmp_path):
    d, _p = _form()
    path = str(tmp_path / "form.pdf")
    d.save(path)
    win.open_path(path)
    v = win._view
    blk = v.block_at(fitz.Point(240, 177))
    assert blk and blk["text"] == "26.X.000-INV0000" and blk["lines"] == 1
    assert v.block_at(fitz.Point(300, 600)) is None
    v.set_tool("edit_text")
    ctl = v.editctl
    # one outline per label, not one box round the form
    assert sum(b["kind"] == "text" for b in ctl.blocks) == 7
    ctl.open(fitz.Point(240, 177))
    ed = ctl.editor
    assert ed.toPlainText() == "26.X.000-INV0000"     # only what was clicked
    w0 = ed.width()
    ed.setPlainText("26.X.000-INV0000-REVISED-AND-MUCH-LONGER")
    assert ed.width() > w0                            # the box follows
    assert ed.document().lineCount() == 1             # and doesn't wrap
    assert ctl.commit()
    text = v.pg.get_text()
    assert "26.X.000-INV0000-REVISED-AND-MUCH-LONGER" in text
    for keep in ("Sworn to and subscribed before me this", "day of",
                 "COUNTY OF", "STATE OF", "Company Name",
                 "Application for Payment No."):
        assert keep in text
    win.undo()
    assert "REVISED" not in v.pg.get_text()
    v.set_tool(None)


# ---- fillable fields -------------------------------------------------------
def test_a_fields_own_value_is_not_page_text():
    u = {"bbox": [102, 101, 160, 111], "lines": []}
    assert editunits.in_field(u, [(100, 98, 300, 114)])
    assert not editunits.in_field(u, [(150, 98, 300, 114)])   # a label by it
    assert not editunits.in_field(u, [])


def _fillable(tmp_path):
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 110), "Owner:", fontsize=10)
    w = fitz.Widget()
    w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    w.field_name = "Owner"
    w.rect = fitz.Rect(120, 98, 400, 114)
    w.field_value = "Made-up Owner LLC"
    p.add_widget(w)
    path = str(tmp_path / "fill.pdf")
    d.save(path)
    return path


def test_edit_text_fills_a_field_instead_of_writing_over_it(qapp, win,
                                                            tmp_path):
    from PySide6.QtCore import QPointF, Qt
    win.open_path(_fillable(tmp_path))
    v = win._view
    inside = fitz.Point(200, 106)
    assert v.block_at(inside) is None          # the value isn't page text
    assert v.block_at(fitz.Point(80, 106))["text"] == "Owner:"
    v.set_tool("edit_text")
    ctl = v.editctl
    kinds = sorted(b["kind"] for b in ctl.blocks)
    assert kinds == ["field", "text"]
    assert ctl._hit(inside)["kind"] == "field"

    class Click:
        def position(self):
            return QPointF(inside.x * v.zoom, inside.y * v.zoom)

        def globalPosition(self):
            return self.position()

        def button(self):
            return Qt.LeftButton

        def modifiers(self):
            return Qt.NoModifier
    assert ctl._press(Click()) is True
    assert ctl.editor is None                  # no text editor on the page
    ed, name, old, _page = v._field_edit       # the field itself opened
    assert name == "Owner" and old == "Made-up Owner LLC"
    ed.setText("Another Made-up Owner")
    assert v.close_field_editor(keep=True)
    w = next(iter(v.pg.widgets()))
    assert w.field_value == "Another Made-up Owner"
    assert "Owner:" in v.pg.get_text()
    v.set_tool(None)
