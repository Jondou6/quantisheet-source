"""A script font and text colour (Dec 22, a customer's request).

The script font (Dancing Script, app/scriptfont.py) on Edit Text, and on
Text Box, Callout and Fill Text markups through Font in Properties; the
words' colour through Color (shown as Text color for words)."""
import os

import fitz

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, scriptfont                         # noqa: E402
from test_gui import win, qapp                               # noqa: E402,F401


def _fonts(page):
    return " ".join(f[3] for f in page.get_fonts())


def _markups(doc):
    d = fitz.open()
    d.new_page().insert_text((72, 60), "Page text", fontsize=12)
    for kind, kw in (
            ("add_textbox", dict(rect=[72, 100, 330, 170], size=18,
                                 border=True, font="Script Bold",
                                 text="Thank you for your business")),
            ("add_callout", dict(rect=[200, 300, 380, 350], tip=[100, 420],
                                 size=14, font="Script",
                                 text="Callout words")),
            ("add_text", dict(pt=[72, 500], size=16, font="Script",
                              text="Typed words")),
            ("add_textbox", dict(rect=[72, 550, 330, 600], size=12,
                                 text="Standard box"))):
        assert annotate.apply_op(d, annotate.new_op(
            kind, 0, color=[0.7, 0, 0.1], **kw))
    return d


def test_font_files_ship_with_their_licence():
    for bold in (False, True):
        assert scriptfont.path(bold) and scriptfont.fitz_font(bold)
    lic = os.path.join(scriptfont.DIR, "DancingScript-OFL.txt")
    with open(lic, encoding="utf-8") as f:
        assert "SIL Open Font License" in f.read()


def test_text_markups_in_the_script_font(tmp_path):
    d = _markups(None)
    fonts = [annotate.text_font_of(d, a) for a in d[0].annots()]
    assert fonts == ["Script Bold", "Script", "Script", ""]
    out = str(tmp_path / "m.pdf")
    d.save(out, garbage=3, deflate=True)
    d = fitz.open(out)
    page = d[0]
    # the words are still words (search, copy) and the font is embedded
    t = page.get_text()
    for w in ("Thank you", "Callout words", "Typed words", "Standard box"):
        assert w in t
    assert "Dancing Script" in _fonts(page)
    # the script words are drawn in the markups' own drawings
    ap = [d.xref_stream(int(d.xref_get_key(a.xref, "AP/N")[1].split()[0]))
          for a in page.annots()]
    assert b"/QSScriptB" in ap[0] and b"/QSScript " in ap[1]
    assert b"/QSScript" not in ap[3] and b"/Helv" in ap[3]
    # coloured as asked
    assert b"0.7 0 0.1 rg" in ap[0]


def test_script_font_survives_colour_text_and_font_changes(tmp_path):
    d = _markups(None)
    page = d[0]
    a = list(page.annots())[0]
    assert annotate.apply_op(d, annotate.new_op(
        "set_annot", 0, **annotate.ref(a), color=[0, 0, 1]))
    a = list(page.annots())[0]
    assert annotate.apply_op(d, annotate.new_op(
        "set_annot", 0, **annotate.ref(a), text="Changed words"))
    a = list(page.annots())[0]
    assert annotate.apply_op(d, annotate.new_op(
        "set_annot", 0, **annotate.ref(a), rect=[80, 110, 340, 180]))
    a = list(page.annots())[0]
    ap = d.xref_stream(int(d.xref_get_key(a.xref, "AP/N")[1].split()[0]))
    assert b"/QSScriptB" in ap and b"0 0 1 rg" in ap
    assert "Changed words" in page.get_text()
    # the standard box to Script, the first back to standard
    std = list(page.annots())[3]
    assert annotate.apply_op(d, annotate.new_op(
        "set_annot", 0, **annotate.ref(std), font="Script"))
    assert annotate.text_font_of(d, list(page.annots())[3]) == "Script"
    a = list(page.annots())[0]
    assert annotate.apply_op(d, annotate.new_op(
        "set_annot", 0, **annotate.ref(a), font=""))
    a = list(page.annots())[0]
    assert annotate.text_font_of(d, a) == ""
    ap = d.xref_stream(int(d.xref_get_key(a.xref, "AP/N")[1].split()[0]))
    assert b"/QSScript" not in ap


def test_script_font_on_a_turned_page():
    d = fitz.open()
    page = d.new_page()
    page.set_rotation(90)
    assert annotate.apply_op(d, annotate.new_op(
        "add_textbox", 0, rect=[100, 100, 160, 350], text="Turned words",
        size=14, color=[0, 0, 0], font="Script"))
    a = page.first_annot
    ap = d.xref_stream(int(d.xref_get_key(a.xref, "AP/N")[1].split()[0]))
    assert b"0 1 -1 0" in ap and b"/QSScript" in ap
    assert "Turned words" in page.get_text()


def test_edit_text_writes_the_script_font():
    d = fitz.open()
    p = d.new_page()
    html = ('<p style="margin:0;text-align:left"><span style="font-size:'
            '20.00pt;font-family:script;color:#b00020">Sincerely, </span>'
            '<span style="font-size:20.00pt;font-family:script;'
            'font-weight:bold;color:#1030a0">the Team</span></p>')
    assert annotate.apply_op(d, annotate.new_op(
        "replace_block", 0, rect=[72, 100, 500, 140],
        text="Sincerely, the Team", html=html, size=20, color=[0, 0, 0],
        font="Helvetica", new=True, align="left"))
    assert "Sincerely, the Team" in p.get_text()
    fonts = _fonts(p)
    assert "Dancing Script Regular" in fonts and \
        "Dancing Script Bold" in fonts
    spans = [s for b in p.get_text("dict")["blocks"] for ln in b["lines"]
             for s in ln["spans"] if s["text"].strip()]
    assert any(s["color"] == 0xb00020 for s in spans)


def test_edit_text_bar_offers_script(qapp, win, tmp_path):
    v = win._view
    v.set_tool("edit_text")
    ctl = v.editctl
    ctl.open(fitz.Point(80, 700), new=True)
    labels = [ctl.bar.family.itemText(i)
              for i in range(ctl.bar.family.count())]
    assert "Script" in labels
    ctl.bar.family.setCurrentIndex(labels.index("Script"))
    ctl.set_family(ctl.bar.family.currentData())
    ctl.editor.setPlainText("Signed in script")
    ctl.set_family(ctl.bar.family.currentData())
    assert ctl.commit()
    assert "Signed in script" in v.pg.get_text()
    assert "Dancing Script" in _fonts(v.pg)


def test_properties_font_for_text_tools_and_selection(win):
    v = win._view
    p = win.properties
    win.set_tool("add_ellipse")
    p.refresh()
    assert not p.font_box.isVisibleTo(p)
    win.set_tool("add_textbox")
    p.refresh()
    assert p.font_box.isVisibleTo(p)
    assert p._form.labelForField(p.color).text() == "Text color"
    p._set("font", "Script")
    p._set("color", [0.6, 0, 0.6])
    assert v.commit_rect("add_textbox", fitz.Rect(400, 620, 560, 660))
    a = [a for a in v.pg.annots() if a.type[1] == "FreeText"][-1]
    assert annotate.text_font_of(v.doc, a) == "Script"
    # selected: Font shows its font and changes it
    win.set_tool(None)
    v.select(v.annot_at(fitz.Point(400, 640)))
    p.refresh()
    assert p.font_box.isVisibleTo(p) and p.font_box.currentData() == "Script"
    p._set("font", "Script Bold")
    a = [a for a in v.pg.annots() if a.type[1] == "FreeText"][-1]
    assert annotate.text_font_of(v.doc, a) == "Script Bold"
