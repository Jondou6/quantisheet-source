"""Links, your own stamps, bookmark editing, tags and alt text, page
clean-up, word count, new form fields and squiggly underline (Dec 7):
the engines (no Qt), the web calls, and the desktop windows."""
import base64
import json
import os
import sys

import fitz
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import (a11y_tags, annotate, bookmark_tools, pageclean,  # noqa: E402
                 pdflinks, stampkit)


@pytest.fixture
def home(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def _doc(n=3, w=612, h=792):
    d = fitz.open()
    for _ in range(n):
        d.new_page(width=w, height=h)
    return d


def _reopen(doc):
    return fitz.open("pdf", doc.tobytes(garbage=3))


# ---- links -----------------------------------------------------------------------

def test_autolink_finds_web_addresses_and_emails_once():
    d = _doc()
    d[0].insert_text((50, 60), "Specs at www.acme.com or bids@acme.com, "
                     "model plans.acme.co/m ok, sheet A5.01 and 1.5.2")
    made = pdflinks.autolink(d)
    assert sorted(m["target"] for m in made) == [
        "https://plans.acme.co/m", "https://www.acme.com",
        "mailto:bids@acme.com"]
    assert pdflinks.autolink(d) == []                 # nothing twice
    kinds = sorted(ln["kind"] for ln in pdflinks.links(_reopen(d)))
    assert kinds == ["email", "web", "web"]


def test_links_on_a_rotated_page_land_on_the_words():
    d = _doc(1, 600, 400)
    d[0].insert_text((50, 50), "visit www.acme.com today")
    d[0].set_rotation(90)
    pdflinks.autolink(d)
    ln = pdflinks.links(d)[0]
    word = [w for w in d[0].get_text("words") if "acme" in w[4]][0]
    assert fitz.Rect(ln["rect"]).contains(fitz.Rect(word[:4]).tl + (1, 1))
    assert ln["words"] == "www.acme.com"


def test_add_change_delete_and_check():
    d = _doc()
    i = pdflinks.add(d, 0, (10, 10, 100, 40), url="example.org/specs")
    assert pdflinks.links(d)[i]["target"] == "https://example.org/specs"
    pdflinks.change(d, 0, i, page=2)
    ln = pdflinks.links(d, [0])[0]
    assert (ln["kind"], ln["target"]) == ("page", "Page 3")
    pdflinks.add(d, 1, (10, 10, 100, 40), file="other.pdf")
    bad = pdflinks.check(d, doc_path=str(os.path.abspath("nowhere/x.pdf")))
    assert [b["problem"] for b in bad] == ["The PDF it opens isn't there."]
    pdflinks.delete(d, 0, 0)
    assert [ln["page"] for ln in pdflinks.links(d)] == [1]
    with pytest.raises(pdflinks.LinkError):
        pdflinks.add(d, 0, (10, 10, 11, 11), url="x.com")    # too small
    with pytest.raises(pdflinks.LinkError):
        pdflinks.add(d, 0, (10, 10, 90, 40), page=9)


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "file:///c:/x.pdf",
                                 "ftp://x", "", "http://"])
def test_only_web_and_email_links_are_made(bad):
    with pytest.raises(pdflinks.LinkError):
        pdflinks.clean_url(bad)


def test_network_files_are_refused():
    for bad in ("\\\\server\\share\\a.pdf", "//server/a.pdf",
                "http://x/a.pdf", "plans.dwg"):
        with pytest.raises(pdflinks.LinkError):
            pdflinks.clean_file(bad)


def test_link_words_everywhere_but_its_own_page():
    d = _doc(4)
    for p in (0, 1, 3):
        d[p].insert_text((50, 60), "SEE A-501 FOR DETAILS")
    assert pdflinks.link_text(d, "SEE A-501", page=3) == 2
    assert pdflinks.link_text(d, "SEE A-501", page=3) == 0   # already
    assert sorted(ln["page"] for ln in pdflinks.links(d)) == [0, 1]


def test_remove_web_links_keeps_page_links():
    d = _doc()
    d[0].insert_text((50, 60), "www.acme.com and SEE A-501")
    pdflinks.autolink(d)
    pdflinks.link_text(d, "SEE A-501", page=1)
    assert pdflinks.remove_web_links(d) == 1
    assert [ln["kind"] for ln in pdflinks.links(_reopen(d))] == ["page"]


def test_qr_codes_become_links_and_a_qr_code_can_be_added(tmp_path):
    d = _doc(2)
    png = pdflinks.qr_png("https://acme.com/model")
    d[0].insert_image(fitz.Rect(100, 100, 220, 220), stream=png)
    d[0].insert_image(fitz.Rect(300, 100, 420, 220),
                      stream=pdflinks.qr_png("PART 12-345"))
    got = pdflinks.from_codes(d)
    assert [g["target"] for g in got["linked"]] == ["https://acme.com/model"]
    assert [o["text"] for o in got["other"]] == ["PART 12-345"]
    r = fitz.Rect(got["linked"][0]["rect"])
    assert r.intersects(fitz.Rect(100, 100, 220, 220))
    sq = pdflinks.add_qr(d, 1, (400, 600, 500, 716), "acme.com/x", "Scan me")
    assert pdflinks.links(d, [1])[0]["target"] == "https://acme.com/x"
    assert fitz.Rect(sq).width == pytest.approx(100)
    pg = d[1]
    assert "Scan me" in pg.get_text()


def test_links_csv(tmp_path):
    d = _doc()
    pdflinks.add(d, 1, (10, 10, 90, 40), url="https://a.com")
    p = tmp_path / "l.csv"
    pdflinks.to_csv(d, str(p))
    rows = p.read_text(encoding="utf-8-sig").splitlines()
    assert rows[0].startswith("Page,Kind,Goes to")
    assert rows[1].startswith("2,Web,https://a.com")


# ---- stamps -----------------------------------------------------------------------

def test_starter_stamps_and_word_stamp_fill_in(home):
    lib = stampkit.library()
    assert "Received" in [s["name"] for s in lib]
    s = stampkit.add_text("Got It", "GOT IT\n{date}\n{name} p{page}", "Blue")
    assert s["color"] == "#1E4FB0"
    import datetime
    when = datetime.datetime(2026, 3, 4, 9, 5)
    assert stampkit.fill(s["text"], name="Pat", when=when, page=3) == \
        "GOT IT\nMar 4, 2026\nPat p3"
    with pytest.raises(stampkit.StampError):
        stampkit.add_text("got it", "again")          # same name
    with pytest.raises(stampkit.StampError):
        stampkit.add_text("Empty", "  ")


def test_place_word_picture_area_and_standard_stamps(home):
    d = _doc()
    d[0].insert_text((100, 100), "LOGO", fontsize=30)
    word = stampkit.add_text("Rec", "RECEIVED\n{date}", "Red")
    pic = stampkit.add_picture("QR", pdflinks.qr_png("x"))
    area = stampkit.add_area("Logo", d, 0, (90, 70, 220, 110))
    for s in (word, pic, area, stampkit.standard()[2]):
        assert stampkit.place(d, 1, (100, 100, 101, 101), s, author="Pat")
    d2 = _reopen(d)
    pg = d2[1]
    st = list(pg.annots(types=[fitz.PDF_ANNOT_STAMP]))
    assert sorted(a.info["subject"] for a in st) == ["Draft", "Logo", "QR",
                                                     "Rec"]
    assert all(a.info["title"] == "Pat" for a in st)
    # the custom stamps draw their picture (not the default APPROVED)
    rec = [a for a in st if a.info["subject"] == "Rec"][0]
    pix = pg.get_pixmap(clip=rec.rect, dpi=72)
    red = sum(1 for i in range(0, len(pix.samples), 3)
              if pix.samples[i] > 150 and pix.samples[i + 1] < 90)
    assert red > 20
    assert stampkit.remove(pic["id"])
    assert pic["id"] not in [s["id"] for s in stampkit.library()]


def test_click_places_stamp_at_its_own_size_drag_fits_the_box(home):
    s = stampkit.add_text("Voided", "VOIDED", "Red")
    _png, w, h = stampkit.picture(s)
    r = stampkit.fit_rect((300, 300, 301, 301), w, h)
    assert r.width == pytest.approx(w) and r.height == pytest.approx(h)
    r2 = stampkit.fit_rect((0, 0, 400, 40), w, h)
    assert r2.height == pytest.approx(40)
    assert r2.width == pytest.approx(w * 40 / h)


def test_stamp_op_refuses_what_isnt_a_picture():
    d = _doc(1)
    op = annotate.new_op("add_stamp", 0, rect=[10, 10, 100, 60],
                         image=base64.b64encode(b"not a picture").decode())
    assert annotate.apply_op(d, op)               # falls back to standard
    pg = d[0]
    a = list(pg.annots())[0]
    assert a.type[0] == fitz.PDF_ANNOT_STAMP


# ---- bookmarks ----------------------------------------------------------------------

TOC = [[1, "Arch", 1], [2, "A-101", 2], [2, "A-102", 3], [1, "Struct", 5],
       [2, "S-101", 6], [1, "MEP", 8]]


def test_move_branches_up_and_down():
    t, i = bookmark_tools.move_down(TOC, 0)
    assert [e[1] for e in t] == ["Struct", "S-101", "Arch", "A-101", "A-102",
                                 "MEP"] and i == 2
    t, i = bookmark_tools.move_up(t, 2)
    assert [e[1] for e in t] == [e[1] for e in TOC] and i == 0
    t, i = bookmark_tools.move_up(TOC, 1)            # first child: stays
    assert t == TOC and i == 1


def test_indent_and_outdent():
    t, _ = bookmark_tools.indent(TOC, 2)             # A-102 under A-101
    assert t[2][0] == 3
    t, i = bookmark_tools.outdent(TOC, 1)            # A-101 out of Arch
    assert [(e[0], e[1]) for e in t][:4] == [(1, "Arch"), (2, "A-102"),
                                            (1, "A-101"), (1, "Struct")]
    assert i == 2
    t, i = bookmark_tools.indent(TOC, 0)             # nothing above
    assert t == TOC


def test_add_sort_every_n_and_save():
    d = _doc(10)
    t, i = bookmark_tools.add(TOC, "Civil", 4)
    assert t[i][1] == "Civil" and t[i - 1][1] == "A-102"
    t, j = bookmark_tools.add(t, "A-101 detail", 2, after=1, child=True)
    assert t[j] == [3, "A-101 detail", 2]
    jumbled = [[1, "C", 9], [1, "A", 2], [2, "a2", 4], [2, "a1", 3],
               [1, "B", 5]]
    assert [e[1] for e in bookmark_tools.sort_by_page(jumbled)] == \
        ["A", "a1", "a2", "B", "C"]
    assert bookmark_tools.every_n(10, 4) == [[1, "Page 1", 1],
                                             [1, "Page 5", 5],
                                             [1, "Page 9", 9]]
    bookmark_tools.save(d, t + [[1, "Too far", 40]])
    assert d.get_toc()[-1] == [1, "Too far", 10]      # clamped


def test_point_at_a_spot_survives_save():
    d = _doc(6)
    d.set_toc(TOC[:4])
    t = bookmark_tools.set_page(bookmark_tools.load(d), 0, 4, y=200)
    bookmark_tools.save(d, t)
    e = _reopen(d).get_toc(simple=False)[0]
    assert e[2] == 4 and abs(e[3]["to"].y - 200) < 1


def test_text_file_round_trip_and_problems():
    text = bookmark_tools.to_text(TOC)
    back, problems = bookmark_tools.from_text(text, 10)
    assert back == TOC and problems == []
    t, problems = bookmark_tools.from_text(
        "Arch\t1\n  A-101 .... 2\n    A-101a 3\nNo page\nLast  99\n", 10)
    assert [e[:3] for e in t] == [[1, "Arch", 1], [2, "A-101", 2],
                                  [3, "A-101a", 3], [1, "No page", 3],
                                  [1, "Last", 10]]
    assert len(problems) == 2


def test_tidy_titles():
    t, n = bookmark_tools.find_replace(TOC, "a-", "ARCH ")
    assert n == 2 and t[1][1] == "ARCH 101"
    assert bookmark_tools.change_case([[1, "floor PLAN", 1]], "title") == \
        [[1, "Floor Plan", 1]]
    assert bookmark_tools.add_text([[1, "101", 1]], "A-", "")[0][1] == "A-101"
    t, n = bookmark_tools.merge_duplicates(
        [[1, "A", 1], [2, "x", 1], [1, "a", 1], [2, "y", 2], [1, "B", 3]])
    assert n == 1 and t == [[1, "A", 1], [2, "x", 1], [2, "y", 2],
                            [1, "B", 3]]
    assert "<li>A-101" in bookmark_tools.to_html(TOC)


def test_bookmarks_from_highlights():
    d = _doc(2)
    d[1].insert_text((72, 300), "Liquidated damages apply")
    r = d[1].search_for("Liquidated damages")[0]
    d[1].add_highlight_annot(r)
    got = bookmark_tools.from_highlights(d)
    assert got[0][1] == "Liquidated damages" and got[0][2] == 2


# ---- tags and alt text ---------------------------------------------------------------

def _tagged():
    from app import autotag
    d = _doc(1)
    p = d[0]
    p.insert_text((50, 60), "Floor Plan Title", fontsize=22)
    p.insert_text((50, 100), "Some body text here.", fontsize=10)
    p.insert_image(fitz.Rect(50, 150, 150, 250),
                   stream=pdflinks.qr_png("x"))
    autotag.tag(d)
    return _reopen(d)


def test_untagged_pdf_says_so():
    d = _doc(1)
    assert a11y_tags.elements(d) == [] and not a11y_tags.info(d)["tagged"]


def test_tags_in_reading_order_with_words_and_figure_picture():
    d = _tagged()
    els = a11y_tags.elements(d)
    assert [e["role"] for e in els] == ["H1", "P", "Figure"] or \
        [e["role"] for e in els][1:] == ["P", "Figure"]
    assert els[0]["text"] == "Floor Plan Title"
    fig = a11y_tags.figures(d)[0]
    assert fig["bbox"] and a11y_tags.figure_png(d, fig)[:4] == b"\x89PNG"
    assert a11y_tags.info(d)["figures_without_text"] == 1


def test_alt_text_role_order_title_and_language_are_saved():
    d = _tagged()
    fig = a11y_tags.figures(d)[0]
    a11y_tags.set_alt(d, fig["xref"], "QR code for the model")
    assert a11y_tags.move(d, fig["xref"], -1)
    first = a11y_tags.elements(d)[0]
    a11y_tags.set_role(d, first["xref"], "H1")
    a11y_tags.set_info(d, "Smith Residence", "es-US")
    d2 = _reopen(d)
    els = a11y_tags.elements(d2)
    assert [e["role"] for e in els] == ["H1", "Figure", "P"]
    assert els[1]["alt"] == "QR code for the model"
    inf = a11y_tags.info(d2)
    assert inf == {"title": "Smith Residence", "language": "es-US",
                   "shows_title": True, "tagged": True,
                   "figures_without_text": 0}
    with pytest.raises(a11y_tags.TagError):
        a11y_tags.set_info(d2, None, "not a language!")
    with pytest.raises(a11y_tags.TagError):
        a11y_tags.set_role(d2, els[0]["xref"], "Bogus")


# ---- page clean-up -------------------------------------------------------------------

def test_blank_pages_ignore_specks_but_not_markups():
    d = _doc(4)
    d[0].insert_text((72, 72), "Cover")
    d[2].add_text_annot((100, 100), "a note")
    d[3].draw_circle((300, 400), 0.4, color=(0, 0, 0))     # a speck
    assert pageclean.blank_pages(d) == [1, 3]
    assert pageclean.delete_pages(d, [1, 3]) == 2 and d.page_count == 2


def test_trim_white_margins_on_plain_and_rotated_pages():
    d = _doc(3, 600, 400)
    d[0].draw_rect(fitz.Rect(200, 150, 300, 250), color=(0, 0, 0), width=2)
    d[1].insert_text((300, 300), "Other", fontsize=30)
    d[1].set_rotation(90)
    assert pageclean.crop_white(d, margin=9) == [0, 1]       # 2 is blank
    assert d[0].cropbox.contains(fitz.Rect(200, 150, 300, 250))
    assert d[0].cropbox.width < 140
    box = pageclean.content_box(d[1])
    assert fitz.Rect(d[1].cropbox).contains(box)
    assert pageclean.crop_white(d, margin=9) == []           # done already


def test_duplicates_reverse_and_word_count():
    d = _doc(4)
    for p, t in ((0, "Plan A"), (1, "Plan B"), (2, "Plan A"), (3, "x y z")):
        d[p].insert_text((72, 72), t)
    assert pageclean.duplicates(d) == [[0, 2]]
    # chief's find: page 1 copied at the end, same words, picture a bit
    # different (a cloud drawn on the copy) - still a duplicate
    d.fullcopy_page(0)
    d[4].draw_circle((300, 400), 25, color=(1, 0, 0))
    assert pageclean.duplicates(d) == [[0, 2, 4]]
    d.delete_page(4)
    pageclean.reverse(d)
    assert d[0].get_text().strip() == "x y z"
    wc = pageclean.word_count(d)
    assert wc["words"] == 9 and wc["no_text"] == []


def test_scanned_duplicates_allow_small_differences_but_not_a_new_number():
    d = fitz.open()

    def scan(label, speck=False):
        src = fitz.open()
        p = src.new_page(width=612, height=792)
        p.draw_rect((60, 60, 550, 700), color=(0, 0, 0), width=3)
        p.draw_line((60, 300), (550, 300), width=2)
        p.insert_text((420, 680), label, fontsize=28)
        if speck:
            p.draw_circle((200, 200), 2, color=(0, 0, 0), fill=(0, 0, 0))
        pix = p.get_pixmap(dpi=60)
        q = d.new_page(width=612, height=792)
        q.insert_image(q.rect, pixmap=pix)        # a picture: no words

    scan("A-101")
    scan("A-102")
    scan("A-101", speck=True)
    assert pageclean.duplicates(d) == [[0, 2]]


# ---- form fields and squiggly --------------------------------------------------------

def test_radio_buttons_are_one_group():
    d = _doc(1)
    assert annotate.apply_op(d, annotate.new_op(
        "add_field", 0, rect=[50, 50, 150, 120], ftype="radio",
        name="Inspection", choices=["Pass", "Fail", "N/A"]))
    d2 = _reopen(d)
    pg = d2[0]
    ws = list(pg.widgets())
    assert [w.field_name for w in ws] == ["Inspection"] * 3
    assert [w.on_state() for w in ws] == ["Pass", "Fail", "N_A"]
    w = ws[1]
    w.field_value = w.on_state()
    w.update()
    d3 = _reopen(d2)
    pg3 = d3[0]
    assert [w.field_value for w in pg3.widgets()] == ["Off", "Fail", "Off"]
    assert "Pass" in pg3.get_text() and "N/A" in pg3.get_text()


def test_list_box_and_signature_field():
    d = _doc(1)
    for p in (dict(ftype="list", name="Trade", choices=["Elec", "Mech"]),
              dict(ftype="signature", name="Sign here")):
        assert annotate.apply_op(d, annotate.new_op(
            "add_field", 0, rect=[50, 200, 250, 260], **p))
    pg = _reopen(d)[0]
    kinds = sorted(w.field_type_string for w in pg.widgets())
    assert kinds == ["ListBox", "Signature"]


def test_squiggly_underline():
    d = _doc(1)
    assert annotate.apply_op(d, annotate.new_op("add_squiggly", 0,
                                                rect=[50, 50, 150, 64]))
    pg = _reopen(d)[0]
    a = list(pg.annots())[0]
    assert a.type[0] == fitz.PDF_ANNOT_SQUIGGLY
    assert a.info["subject"] == "Squiggly"


# ---- the web calls -----------------------------------------------------------------

def test_web_calls_do_what_the_desktop_does(home, tmp_path):
    from app import webapi
    d = _doc(4)
    d[0].insert_text((50, 50), "see www.acme.com")
    d.set_toc([[1, "One", 1], [1, "Two", 2]])
    p = str(tmp_path / "job.pdf")
    o = str(tmp_path / "out.pdf")
    d.save(p)

    def c(call_name, **a):
        r = json.loads(webapi.call(call_name, json.dumps(a)))
        assert r["ok"], r
        if "out" in a:
            os.replace(o, p)
        return r
    assert c("links_auto", path=p, out=o)["count"] == 1
    assert c("links_list", path=p)["links"][0]["kind"] == "web"
    sid = c("stamp_add_text", name="Got", text="GOT {date}")["id"]
    c("stamp_place", path=p, out=o, id=sid, page=0, where="Bottom left")
    assert c("bm_op", path=p, out=o, op="indent", index=1)["selected"] == 1
    assert c("bm_get", path=p)["bookmarks"] == [[1, "One", 1], [2, "Two", 2]]
    assert c("pages_blank", path=p)["pages"] == [1, 2, 3]
    assert c("pages_delete", path=p, out=o, pages=[2, 3])["count"] == 2
    assert c("word_count", path=p)["words"] >= 2
    c("tags_set", path=p, out=o, autotag=True, title="Job",
      language="en-US")
    assert c("tags_get", path=p)["info"]["title"] == "Job"
    r = json.loads(webapi.call("stamp_place", json.dumps(
        {"path": p, "out": o, "id": "nope", "page": 0})))
    assert not r["ok"] and "isn't in the library" in r["error"]
    # a box dragged on the page (PDF units, from the bottom left)
    c("link_add", path=p, out=o, page=0, pdf_rect=[100, 600, 200, 650],
      to_page=1)
    got = [ln for ln in c("links_list", path=p)["links"]
           if ln["kind"] == "page"][0]
    assert got["rect"] == pytest.approx([100, 142, 200, 192], abs=0.5)
    c("qr_add", path=p, out=o, page=1, url="acme.com/x", caption="Scan me",
      where="Bottom right")
    assert any(ln["target"] == "https://acme.com/x"
               for ln in c("links_list", path=p)["links"])


@pytest.mark.parametrize("rot", [90, 270])
def test_a_qr_code_reads_upright_on_a_turned_page(rot):
    d = fitz.open()
    pg = d.new_page(width=600, height=400)
    pg.set_rotation(rot)
    seen = fitz.Rect(100, 100, 220, 236)
    pdflinks.add_qr(d, 0, (seen * pg.derotation_matrix).normalize(),
                    "acme.com/x", "Scan me")
    pg = d[0]
    w = next(x for x in pg.get_text("words") if x[4] == "Scan")
    w = (fitz.Rect(w[:4]) * pg.rotation_matrix).normalize()     # as seen
    code = (fitz.Rect(pdflinks.links(d, [0])[0]["rect"])).normalize()
    assert code.width == pytest.approx(120, abs=1)
    assert w.y0 > 215 and 100 < w.x0 < 220     # the words under the code
    assert w.width > w.height                   # and lying flat
    png = pg.get_pixmap(dpi=200).tobytes("png")          # a phone reads it
    assert [t for t, _r in pdflinks._decode(png)] == ["https://acme.com/x"]


def test_web_tools_are_shipped():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt")).read()
    for m in ("app.pdflinks", "app.stampkit", "app.bookmark_tools",
              "app.pageclean", "app.a11y_tags", "app.webapi_pdf",
              "app.autotag", "app.pagetools"):
        assert m in mods.split()
    sys.path.insert(0, os.path.join(root, "tools"))
    import build_web_app
    assert "web-pdf.js" in build_web_app.SCRIPTS
    js = open(os.path.join(root, "web_app", "web-pdf.js"),
              encoding="utf-8").read()
    from app import webapi
    for name in ("links_auto", "stamp_place", "bm_op", "pages_trim",
                 "tags_set", "tag_picture", "links_codes", "link_add",
                 "qr_add"):
        assert f'"{name}"' in js and name in webapi.CALLS


# ---- the desktop windows -------------------------------------------------------------

from test_gui import win, qapp  # noqa: F401,E402


def _texts(menu):
    out = []
    for a in menu.actions():
        out.append(a.text().replace("&&", "\0").replace("&", "")
                   .replace("\0", "&"))
        if a.menu():
            out += _texts(a.menu())
    return out


def test_menus_have_the_new_commands(win):
    t = _texts(win.menuBar())
    for want in ("All Links…", "Draw a Link", "Link Words…",
                 "Make Web Addresses Clickable",
                 "Links From QR Codes & Barcodes", "Add a QR Code…",
                 "Remove All Web Links…", "Tags, Reading Order & Alt Text…",
                 "Word Count…", "Delete Blank Pages…", "Trim White Margins…",
                 "Find Duplicate Pages…", "Reverse Page Order",
                 "My Stamps…", "Squiggly", "Link", "Add List Box",
                 "Add Radio Buttons", "Add Signature Field"):
        assert want in t, want


def test_delete_blank_pages_and_undo(win):
    v = win._view
    n = v.doc.page_count
    v.doc.new_page()
    win._page_change(lambda: None, "added")
    assert win.delete_blank_pages() is not None
    assert v.doc.page_count == n
    win.undo()
    assert v.doc.page_count == n + 1


def test_link_tool_window_and_undo(win, monkeypatch):
    from app import pdftools_ui
    v = win._view

    def fake_exec(self):
        self.result_kw = {"url": "www.acme.com"}
        from PySide6.QtWidgets import QDialog
        return QDialog.Accepted
    monkeypatch.setattr(pdftools_ui.LinkTargetDialog, "exec", fake_exec)
    assert win.add_link_at(v.page, fitz.Rect(50, 50, 200, 80)) == 1
    assert pdflinks.links(v.doc, [v.page])[0]["target"] == \
        "https://www.acme.com"
    w = win.links_window()
    assert len(w.rows) == 1 and w.table.rowCount() == 1
    w.table.selectRow(0)
    w._delete()
    assert w.rows == []
    win.undo()
    assert len(pdflinks.links(v.doc)) == 1
    w.close()


def test_stamp_click_places_a_custom_stamp(win, monkeypatch):
    from app import stampkit_ui
    s = stampkit.add_text("Checked", "CHECKED\n{date}", "Green")

    def fake_exec(self):
        self.chosen = s
        from PySide6.QtWidgets import QDialog
        return QDialog.Accepted
    monkeypatch.setattr(stampkit_ui.StampPicker, "exec", fake_exec)
    v = win._view
    before = len(list(v.pg.annots(types=[fitz.PDF_ANNOT_STAMP])))
    assert v.commit_rect("add_stamp", fitz.Rect(200, 200, 200, 200))
    pg = v.doc[v.page]
    st = list(pg.annots(types=[fitz.PDF_ANNOT_STAMP]))
    assert len(st) == before + 1
    assert st[-1].info["subject"] == "Checked"


def test_stamp_picker_lists_your_stamps_with_pictures(win):
    from app import stampkit_ui
    stampkit.add_text("Mine", "MINE", "Blue")
    dlg = stampkit_ui.StampPicker(win)
    names = [dlg.list.item(i).text() for i in range(dlg.list.count())]
    # the construction stamps first; the standard ones behind More
    assert names[0] == "Received" and "Mine" in names
    assert not any("(standard)" in n for n in names)
    assert not dlg.list.item(0).icon().isNull()
    dlg.more.setChecked(True)
    names = [dlg.list.item(i).text() for i in range(dlg.list.count())]
    assert "Draft  (standard)" in names and names[0] == "Received"
    dlg.close()


def test_bookmark_panel_moves_and_nests(win):
    v = win._view
    v.doc.set_toc([[1, "One", 1], [1, "Two", 1], [1, "Three", 1]])
    bp = win.bookmarks
    bp.set_doc(v.doc)
    bp._select_index(2)
    bp._step("move_up")
    assert [e[1] for e in v.doc.get_toc()] == ["One", "Three", "Two"]
    bp._select_index(1)
    bp._step("indent")
    assert v.doc.get_toc()[1][:2] == [2, "Three"]
    win.undo()
    assert v.doc.get_toc()[1][:2] == [1, "Three"]


def test_tags_window_tags_and_describes(win):
    from app import pdftools_ui
    w = pdftools_ui.TagsWindow(win)
    if not a11y_tags.is_tagged(win._view.doc):
        w._tag()
    assert a11y_tags.is_tagged(win._view.doc) and w.rows
    w.title.setText("Sample Plan")
    w._save_info()
    assert a11y_tags.info(win._view.doc)["title"] == "Sample Plan"
    # chief's find: 832 tags for 3 sheets - narrow the list
    every = len(w.rows)
    w.show_kind.setCurrentIndex(w.show_kind.findData("headings"))
    assert w.rows and all(a11y_tags.kind(e) == "headings" for e in w.rows)
    w.show_kind.setCurrentIndex(0)
    w.show_page.setCurrentIndex(w.show_page.findData(1))
    assert len(w.rows) < every and all(e["page"] == 1 for e in w.rows)
    assert w.status.text().startswith(f"{len(w.all_rows)} tags")
    w.close()


def test_tag_list_kinds_and_summary():
    rows = [{"role": "Figure", "alt": "", "page": 0},
            {"role": "Figure", "alt": "Site plan", "page": 1},
            {"role": "P", "alt": "", "page": 0},
            {"role": "H1", "alt": "", "page": 0},
            {"role": "TD", "alt": "", "page": 1}]
    assert len(a11y_tags.pick(rows, "figures")) == 2
    assert len(a11y_tags.pick(rows, "figures_todo")) == 1
    assert len(a11y_tags.pick(rows, "all", 1)) == 2
    assert a11y_tags.summary(rows) == ("5 tags: 2 pictures (1 without a "
                                       "description), 1 text, 1 headings, "
                                       "1 table parts")


def test_squiggly_and_radio_tools(win):
    v = win._view
    n = len(list(v.doc[v.page].annots()))
    assert v.commit_rect("add_squiggly", fitz.Rect(60, 60, 260, 80))
    assert len(list(v.doc[v.page].annots())) == n + 1
    assert v.commit_rect("field_radio", fitz.Rect(300, 300, 380, 360))
    names = {w.field_name for w in v.doc[v.page].widgets()}
    assert any(nm.startswith("Hello") for nm in names)


def test_word_count_window(win):
    got = win.word_count(show=False)
    assert got["words"] > 0


@pytest.mark.parametrize("rot", [90, 180, 270])
def test_stamps_follow_a_turned_page_and_keep_their_size(rot):
    """Chief's find: on a page turned 270 degrees a stamp came out
    sideways and tiny. It reads the right way up, at its normal size."""
    def red_box(r):
        d = fitz.open()
        pg = d.new_page(width=1224, height=792)
        pg.set_rotation(r)
        s = next(x for x in stampkit.library() if x["name"] == "Received")
        c = fitz.Point(400, 300) * pg.derotation_matrix     # a click
        stampkit.place(d, 0, fitz.Rect(c, c), s, author="A. Tester")
        pg = d[0]
        pix = pg.get_pixmap(dpi=72)
        xs, ys = [], []
        for y in range(0, pix.height, 2):
            for x in range(0, pix.width, 2):
                p = pix.pixel(x, y)
                if p[0] > 120 and p[1] < 90 and p[2] < 90:
                    xs.append(x)
                    ys.append(y)
        mid = (max(ys) + min(ys)) / 2
        # the big word is at the top: more ink above the middle
        top_heavy = sum(1 for y in ys if y < mid) > sum(1 for y in ys
                                                       if y > mid)
        return max(xs) - min(xs), max(ys) - min(ys), top_heavy

    w0, h0, up0 = red_box(0)
    w, h, up = red_box(rot)
    assert w0 > h0                      # a stamp is wider than tall
    assert up0 and up                   # and reads the right way up
    assert w == pytest.approx(w0, abs=4) and h == pytest.approx(h0, abs=4)


@pytest.mark.parametrize("rot", [90, 270])
def test_standard_stamps_lie_flat_on_a_turned_page(rot):
    sizes = []
    for r in (0, rot):
        d = fitz.open()
        pg = d.new_page(width=600, height=400)
        pg.set_rotation(r)
        seen = fitz.Rect(100, 100, 300, 160)           # dragged on screen
        stampkit.place(d, 0, (seen * pg.derotation_matrix).normalize(),
                       stampkit.standard()[0])
        pg = d[0]
        a = next(iter(pg.annots()))
        box = (a.rect * pg.rotation_matrix).normalize()
        assert a.info.get("name") == "Approved"
        sizes.append((round(box.width), round(box.height)))
    (w0, h0), (w, h) = sizes
    assert w == pytest.approx(w0, rel=0.15) and h == pytest.approx(h0, rel=0.15)
    assert w > h
