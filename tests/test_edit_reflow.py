"""Edit Text: a paragraph that gets longer pushes the text under it down,
or - when there is no room - the edit isn't made and says why (Dec 8,
chief's lien waiver test on 1.1.59: the 6th line of a 5-line paragraph
landed on the next paragraph). The page here is a made-up waiver, not
the real one."""
import os
from collections import Counter

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QMessageBox                    # noqa: E402

from app import annotate, editreflow, editunits              # noqa: E402
from test_gui import win, qapp                               # noqa: E402,F401

P0 = ("The undersigned, for and in consideration of the payment received, "
      "hereby waives and releases its lien and right to claim against the "
      "bond surety, if any, the Owner and any others against whom a claim "
      "is asserted for labor, services, equipment or materials furnished "
      "to the jobsite through the date shown.")
P1 = ("This release covers a progress payment for all labor, services, "
      "equipment or materials furnished through the date shown above only "
      "and does not cover any retention or items furnished after that "
      "date.")
P2 = ("Before any recipient of this document relies on it, that person "
      "should verify evidence of payment to the undersigned.")
LONGER = (" and all of its sureties, heirs, successors and assigns, "
          "jointly and severally, for all of the work done to date")
DEJAVU = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"


def _waiver(path, gap=6, font=None, tail=None, start=72, sign=True):
    """Three paragraphs close together, a signature line far below."""
    d = fitz.open()
    p = d.new_page()
    kw = {"fontname": "tiro"}
    if font:
        p.insert_font(fontname="F0", fontfile=font)
        kw = {"fontname": "F0"}
    p.insert_text((72, start - 12), "CONDITIONAL WAIVER AND RELEASE",
                  fontsize=12, **kw)
    y = start
    for t in (P0, P1, P2) if tail is None else tail:
        left = p.insert_textbox(fitz.Rect(72, y, 540, y + 200), t,
                                fontsize=10.5, lineheight=1.2, **kw)
        y += 200 - left + gap
    if sign:
        p.draw_line((72, 700), (300, 700))
        p.insert_text((72, 712), "Signature", fontsize=9, **kw)
    d.save(path)
    return path


def _lines(pg):
    return [ln for b in pg.get_text("dict")["blocks"]
            for ln in b.get("lines", [])
            if "".join(s["text"] for s in ln["spans"]).strip()]


def _overlaps(pg):
    """Lines whose letters run into each other."""
    ls = [editreflow._mid(ln["bbox"]) for ln in _lines(pg)]
    return [(a, b) for i, a in enumerate(ls) for b in ls[i + 1:]
            if editreflow._hits(a, b)]


def _words(pg):
    return Counter(w[4] for w in pg.get_text("words"))


def _paras(pg):
    us = [u for u in editunits.units(pg.get_text("dict"), tuple(pg.rect))
          if len(u["lines"]) > 1]
    return sorted(us, key=lambda u: u["bbox"][1])


def _html(text, size=10.5, fam="serif"):
    return ('<p style="margin:0;text-align:left"><span style="font-size:'
            f'{size:.2f}pt;font-family:{fam};color:#000000">{text}</span>'
            '</p>')


def _op(u, text, fam="serif"):
    info = editunits.info(u)
    return annotate.new_op(
        "replace_block", 0, rect=info["rect"], clear=info["clear"],
        text=text, html=_html(text, info["size"], fam), size=info["size"],
        color=[0, 0, 0], font=info["font"],
        line_height=info["line_height"])


def _edit_in_place(ctl, v, u, change):
    r = fitz.Rect(u["bbox"])
    ctl.open(annotate.from_page(v.pg, r).tl + (4, 4))
    assert ctl.editor is not None
    ctl.editor.setPlainText(change(ctl.editor.toPlainText()))
    return ctl.commit()


def test_chief_steps_no_line_lands_on_another(qapp, win, tmp_path):
    """Largest paragraph first, the middle word -> CHANGEDWORD, commit:
    every other word is still there and no two lines overlap."""
    win.open_path(_waiver(str(tmp_path / "w.pdf")))
    v = win._view
    v.set_tool("edit_text")
    ctl = v.editctl
    want = _words(v.pg)
    for k in range(3):
        u = sorted(_paras(v.pg), key=lambda u: -len(u["lines"]))[k]

        def mid(t):
            w = t.split(" ")
            want[w[len(w) // 2]] -= 1
            want["CHANGEDWORD"] += 1
            w[len(w) // 2] = "CHANGEDWORD"
            return " ".join(w)
        assert _edit_in_place(ctl, v, u, mid)
        assert not _overlaps(v.pg), k
    assert _words(v.pg) == +want                # nothing lost


def test_longer_paragraph_pushes_the_rest_down(qapp, win, tmp_path):
    win.open_path(_waiver(str(tmp_path / "w.pdf")))
    v = win._view
    v.set_tool("edit_text")
    ctl = v.editctl
    p0, p1, p2 = _paras(v.pg)
    n0 = len(p0["lines"])
    sig = [w for w in v.pg.get_text("words") if w[4] == "Signature"][0]
    rule = v.pg.get_drawings()[0]["rect"]
    before = _words(v.pg)
    extra = " and all of its sureties, heirs, successors and assigns, " \
        "jointly and severally"
    assert _edit_in_place(ctl, v, p0, lambda t: t.replace(
        "jobsite", "jobsite" + extra))
    q0, q1, q2 = _paras(v.pg)
    assert len(q0["lines"]) > n0                    # it did get longer
    grew = q0["bbox"][3] - p0["bbox"][3]
    assert grew > 8
    # the next two paragraphs moved down by as much, unchanged
    assert abs((q1["bbox"][1] - p1["bbox"][1]) - grew) < 2.5
    assert abs((q2["bbox"][1] - p2["bbox"][1]) - grew) < 2.5
    assert editunits.info(q1)["text"] == editunits.info(p1)["text"]
    assert editunits.info(q2)["text"] == editunits.info(p2)["text"]
    assert q1["bbox"][1] > q0["bbox"][3]
    assert not _overlaps(v.pg)
    # the white space above the signature took up the push
    assert [w for w in v.pg.get_text("words") if w[4] == "Signature"][0][:4] \
        == pytest.approx(sig[:4], abs=0.01)
    assert v.pg.get_drawings()[0]["rect"] == rule
    after = _words(v.pg)
    for w, n in before.items():
        assert after[w] >= n, w
    win.undo()
    assert _words(v.pg) == before


def test_no_room_keeps_the_box_open_and_says_so(qapp, win, tmp_path,
                                                monkeypatch):
    """The paragraph under it sits right on a signature line: it can't
    move, so the edit isn't made, the typing stays, and a warning says
    why. Shortened, it goes in."""
    path = str(tmp_path / "w.pdf")
    d = fitz.open()
    p = d.new_page()
    p.insert_textbox(fitz.Rect(72, 100, 540, 300), P1, fontsize=10.5,
                     fontname="tiro", lineheight=1.2)
    p.insert_text((72, 150), "Signed by the undersigned claimant",
                  fontsize=10.5, fontname="tiro")
    p.draw_line((72, 153), (300, 153))
    d.save(path)
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(
        lambda *a, **k: warned.append(a[2]) or 0))
    win.open_path(path)
    v = win._view
    v.set_tool("edit_text")
    ctl = v.editctl
    before = v.pg.get_text()
    u = _paras(v.pg)[0]
    longer = " (and any retention released with it)"
    assert _edit_in_place(ctl, v, u, lambda t: t + longer) == 0
    assert ctl.refused and ctl.editor is not None
    assert longer in ctl.editor.toPlainText()          # typing kept
    assert v.pg.get_text() == before                   # page untouched
    assert warned and "no room" in warned[0] and "line" in warned[0]
    # clicking elsewhere doesn't throw it away either
    ctl.finish()
    assert ctl.editor is not None and v.tool == "edit_text"
    # shorter: fits its own lines, goes in
    ctl.editor.setPlainText(ctl.editor.toPlainText().replace(
        longer, "").replace("retention", "holdback"))
    assert ctl.commit()
    assert not ctl.refused and ctl.editor is None
    assert "holdback" in v.pg.get_text()
    assert "Signed by the undersigned claimant" in v.pg.get_text()
    # leaving Edit Text with a refused edit: told, and nothing changes
    u = _paras(v.pg)[0]
    _edit_in_place(ctl, v, u, lambda t: t + longer)
    n = len(warned)
    now = v.pg.get_text()
    v.set_tool(None)
    assert len(warned) == n + 1 and "not made" in warned[-1]
    assert v.pg.get_text() == now


def test_no_room_at_the_bottom_of_the_page(tmp_path):
    d = fitz.open(_waiver(str(tmp_path / "w.pdf"), start=800, tail=[P1],
                    sign=False))
    pg = d[0]
    u = _paras(pg)[0]
    text = editunits.info(u)["text"] + LONGER
    before = pg.get_text()
    op = _op(u, text)
    plan = annotate.html_edit_plan(d, pg, fitz.Rect(op["payload"]["rect"]),
                                   op["payload"])
    assert not plan["ok"] and plan["reason"] == "page_end"
    # a replay of the op (undo/redo, a shared session) doesn't force it
    assert not annotate.apply_op(d, op)
    assert pg.get_text() == before


def test_moved_lines_keep_their_own_font(tmp_path):
    if not os.path.exists(DEJAVU):
        pytest.skip("no DejaVu Serif here")
    d = fitz.open(_waiver(str(tmp_path / "w.pdf"), font=DEJAVU))
    pg = d[0]
    p0, p1, _p2 = _paras(pg)
    text = editunits.info(p0)["text"] + LONGER + LONGER
    assert annotate.apply_op(d, _op(p0, text, fam="psorig"))
    q0, q1, _q2 = _paras(pg)
    assert q1["bbox"][1] - p1["bbox"][1] > 8          # it moved
    fonts = {s["font"] for ln in q1["lines"] for s in ln["spans"]}
    assert fonts and all("DejaVuSerif" in f for f in fonts)
    assert editunits.info(q1)["text"] == editunits.info(p1)["text"]
    assert not _overlaps(pg)


def test_text_in_a_box_does_not_leave_it(tmp_path):
    """Paragraphs in a bordered box: the box would have to grow, so it's
    refused rather than text spilling out of it."""
    path = str(tmp_path / "w.pdf")
    d = fitz.open()
    p = d.new_page()
    y = 100
    for t in (P1, P2):
        left = p.insert_textbox(fitz.Rect(80, y, 500, y + 200), t,
                                fontsize=10.5, fontname="tiro",
                                lineheight=1.2)
        y += 200 - left + 6
    p.draw_rect(fitz.Rect(74, 94, 506, y - 2))
    d.save(path)
    d = fitz.open(path)
    pg = d[0]
    u = _paras(pg)[0]
    text = editunits.info(u)["text"] + LONGER
    op = _op(u, text)
    plan = annotate.html_edit_plan(d, pg, fitz.Rect(op["payload"]["rect"]),
                                   op["payload"])
    assert not plan["ok"] and plan["reason"] == "box"


def test_same_length_edit_moves_nothing(tmp_path):
    d = fitz.open(_waiver(str(tmp_path / "w.pdf")))
    pg = d[0]
    p0, p1, _ = _paras(pg)
    text = editunits.info(p0)["text"].replace("Owner", "owner")
    op = _op(p0, text)
    plan = annotate.html_edit_plan(d, pg, fitz.Rect(op["payload"]["rect"]),
                                   op["payload"])
    assert plan["ok"] and not plan["moves"]
    assert annotate.apply_op(d, op)
    assert _paras(pg)[1]["bbox"] == pytest.approx(p1["bbox"], abs=0.01)


def test_scanned_page_is_never_pushed(tmp_path):
    path = str(tmp_path / "w.pdf")
    d = fitz.open()
    p = d.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 80), False)
    pix.set_rect(pix.irect, (250, 250, 245))
    p.insert_image(p.rect, stream=pix.tobytes("png"))
    y = 100
    for t in (P1, P2):
        left = p.insert_textbox(fitz.Rect(72, y, 540, y + 200), t,
                                fontsize=10.5, fontname="tiro",
                                lineheight=1.2)
        y += 200 - left + 6
    d.save(path)
    d = fitz.open(path)
    pg = d[0]
    u = _paras(pg)[0]
    op = _op(u, editunits.info(u)["text"] + LONGER)
    plan = annotate.html_edit_plan(d, pg, fitz.Rect(op["payload"]["rect"]),
                                   op["payload"])
    assert not plan["ok"] and plan["reason"] == "scan"
