"""Dec 16 blind buyer test, P0 items (phase 2): each test fails on the
code before the fix."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _two_lines(monkeypatch):
    from app import estimate
    monkeypatch.setattr(estimate, "lines", lambda d, page=None: [
        {"name": "Gypsum board walls", "unit": "sf", "type": "area",
         "quantity": 1000, "code": "09 21 16", "unit_cost": 2.5},
        {"name": "Acoustic ceiling", "unit": "sf", "type": "area",
         "quantity": 400, "code": "09 51 13", "unit_cost": 4.0}])


def test_leveling_board_shows_a_lump_sum_quote_not_zero_and_no_plug(
        monkeypatch):
    """P0-4: a quote whose lines match no scope line showed $0.00 and
    NO PLUG; its total is the bid and the scope lines are in it."""
    import fitz
    from app.estimating import levelboard as LB
    from app import variance as V
    _two_lines(monkeypatch)
    doc = fitz.open()
    doc.new_page()
    pkg = LB.start_board(doc, LB.scope_sheet(doc, "09"))
    LB.import_quote(doc, pkg, parsed={
        "bidder": "Lump Interiors", "total": 5150.0, "lines": [
            {"desc": "Furnish and install interior finishes per plans",
             "amount": 5150.0}]})
    LB.import_quote(doc, pkg, parsed={
        "bidder": "Line Drywall", "total": 4100.0, "lines": [
            {"desc": "Gypsum board walls", "amount": 2400.0},
            {"desc": "Mobilization", "amount": 100.0}]})
    d = LB.board(doc, pkg)
    by = {b["name"]: b for b in d["bidders"]}
    assert float(by["Lump Interiors"]["total"]) == 5150.0
    scope = [r for r in d["rows"] if not r.get("extra")]
    for r in scope:
        c = r["cells"]["Lump Interiors"]
        assert c.get("lump") and not c["plugged"]
    other = next(r for r in d["rows"] if r["id"] == "__other")
    assert float(other["cells"]["Line Drywall"]["amount"]) == 100.0
    # the mobilization line is counted; the ceiling is still plugged
    ceil = next(r for r in scope if "ceiling" in r["desc"].lower())
    assert ceil["cells"]["Line Drywall"]["plugged"]
    rows, names = V.from_board(d)            # the variance view still reads it
    assert rows and "Lump Interiors" in names


def test_leveling_window_shows_in_lump_sum(monkeypatch, tmp_path):
    pytest.importorskip("PySide6.QtWidgets")
    import fitz
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {})
    from app.estimating import levelboard as LB, levelboard_ui
    _two_lines(monkeypatch)
    doc = fitz.open()
    doc.new_page()
    w = levelboard_ui.LevelBoard(doc)
    w.new_from_trade("09", ask=False)
    LB.import_quote(doc, w.package(), parsed={
        "bidder": "Lump Interiors", "total": 5150.0, "lines": [
            {"desc": "Interior finishes per plans", "amount": 5150.0}]})
    w.refresh()
    col = w.table.columnCount() - 1
    texts = [w.table.item(r, col).text() for r in range(w.table.rowCount())
             if w.table.item(r, col)]
    assert "in lump sum" in texts and "$5,150.00" in texts
    assert not any("NO PLUG" in t for t in texts)


from test_gui import win, qapp, ANSWERS                        # noqa: E402,F401


# ---- P0-1 a scale change asks; P0 desktop Erase (chief's Windows test) ------

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _area_value(doc):
    from app import annotate
    return [round(it["value"], 2) for it in annotate.takeoff_items(doc)
            if it["type"] == "area"]


def _draw_area(win):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    v = win._view
    win.set_tool("measure_area", ask=False)
    for x, y in ((100, 100), (300, 100), (300, 300), (100, 300)):
        QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        QTest.qWait(450)
    v.setFocus()
    QTest.keyClick(v, Qt.Key_Return)
    win.set_tool(None, ask=False)


def _undo(win):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    v = win._view
    v.setFocus()
    QTest.keyClick(v, Qt.Key_Z, Qt.ControlModifier)


def test_desktop_scale_change_asks_and_keep_or_rescale(qapp, win, monkeypatch):
    from app import viewer
    win.show()
    v = win._view
    v.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    _draw_area(win)
    was = _area_value(v.doc)
    assert len(was) == 1 and was[0] > 0
    asked = []
    monkeypatch.setattr(viewer.PdfView, "ask_rescale",
                        lambda self, n: asked.append(n) or "keep")
    v.apply_marks([(0, "set_scale", {"ppu": 5.0, "unit": "ft"})])
    assert asked == [1]                              # it asked first
    assert _area_value(v.doc) == was                 # Keep: unchanged
    monkeypatch.setattr(viewer.PdfView, "ask_rescale",
                        lambda self, n: "rescale")
    v.apply_marks([(0, "set_scale", {"ppu": 2.5, "unit": "ft"})])
    assert abs(_area_value(v.doc)[0] - was[0] * 16) < 0.05   # (10/2.5)^2
    _undo(win)                                       # scale and area back
    assert _area_value(v.doc) == was
    monkeypatch.setattr(viewer.PdfView, "ask_rescale", lambda self, n: None)
    assert v.apply_marks([(0, "set_scale", {"ppu": 1.0, "unit": "ft"})]) == 0


def test_desktop_erase_takes_a_clicked_measurement(qapp, win):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    win.show()
    v = win._view
    v.apply_marks([(0, "set_scale", {"ppu": 10.0, "unit": "ft"})])
    _draw_area(win)
    assert len(_area_value(v.doc)) == 1
    win.set_tool("erase", ask=False)
    assert v.tool == "erase"
    QTest.mouseMove(v, QPoint(200, 101))
    qapp.processEvents()
    assert v._erase_hover is not None               # lit before the click
    QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, QPoint(200, 101))
    qapp.processEvents()
    assert _area_value(v.doc) == []
    _undo(win)
    assert len(_area_value(v.doc)) == 1
    QTest.mouseMove(v, QPoint(600, 600))
    qapp.processEvents()
    assert v._erase_hover is None


def test_a_hand_set_scale_is_checked_against_the_printed_one():
    """Chief's Windows test: A-101 printed 1/4" = 1'-0", the scale was set
    by hand to 1/8", and AI Takeoff scored the hand scale 100/100."""
    import fitz
    from app import scale_evidence as se
    doc = fitz.open()
    page = doc.new_page(width=1224, height=792)
    page.insert_text((900, 760), "FLOOR PLAN   SCALE: 1/4\" = 1'-0\"",
                     fontsize=10)
    wrong = se.evidence(page, ("1/8\" = 1'-0\"", 9.0, "ft"), user=True)
    assert wrong["score"] < 60 and wrong["review"]
    assert "1/4" in wrong["reasons"][0] and wrong["printed"].startswith("1/4")
    right = se.evidence(page, ("1/4\" = 1'-0\"", 18.0, "ft"), user=True)
    assert right["score"] == 100 and not right["review"]
    blank = fitz.open().new_page()
    assert se.evidence(blank, ("1/8\" = 1'-0\"", 9.0, "ft"),
                       user=True)["score"] == 100


def test_compare_lists_the_takeoff_a_change_runs_through(tmp_path, qapp,
                                                          win):
    """Chief's Windows and Linux tests: Compare found the removed wall but
    listed no quantity it touches."""
    from app import annotate, overlay
    from test_overlay import _sets
    po, pn = _sets(tmp_path)
    doc, new = fitz_open(po), fitz_open(pn)
    annotate.apply_op(doc, annotate.new_op("set_scale", 0, ppu=18,
                                           unit="ft"))
    for pts, v in (([[60, 300], [290, 300]], 12.8),       # the removed wall
                   ([[60, 100], [440, 100]], 21.1)):      # unchanged
        annotate.apply_op(doc, annotate.new_op(
            "add_polyline", 0, pts=pts, measure={
                "type": "length", "value": v, "unit": "ft",
                "group": "Interior wall"}))
    res = overlay.compare(doc, new)
    got = overlay.affected_takeoff(doc, res, "old")
    assert len(got) == 1 and got[0]["name"] == "Interior wall"
    assert abs(got[0]["value"] - 12.8) < 0.01 and got[0]["sheet"] == "A-101"
    assert "Interior wall (length) 12.80 ft - A-101" in \
        overlay.affected_text(got)
    # the window says so
    doc.save(str(tmp_path / "with_takeoff.pdf"))
    win.open_path(str(tmp_path / "with_takeoff.pdf"))
    dlg = win.compare_revisions(pn)
    dlg.run()
    assert "Takeoff on changed areas (1)" in dlg.summary.text()
    assert "Interior wall (length) 12.80 ft" in dlg.summary.text()


def fitz_open(p):
    import fitz
    return fitz.open(p)


def test_web_compare_lists_the_takeoff_too(tmp_path):
    from app import annotate, webapi_pdf
    from test_overlay import _sets
    po, pn = _sets(tmp_path)
    doc = fitz_open(po)
    annotate.apply_op(doc, annotate.new_op("set_scale", 0, ppu=18,
                                           unit="ft"))
    annotate.apply_op(doc, annotate.new_op(
        "add_polyline", 0, pts=[[60, 300], [290, 300]], measure={
            "type": "length", "value": 12.8, "unit": "ft",
            "group": "Interior wall"}))
    mine = str(tmp_path / "older_with_takeoff.pdf")
    doc.save(mine)
    r = webapi_pdf.compare_overlay(mine, pn, str(tmp_path / "out.pdf"),
                                   open_is_newer=False)
    assert [a["name"] for a in r["affected"]] == ["Interior wall"]


def test_compare_sees_a_whited_out_wall_and_not_markups(tmp_path):
    """Chief's Linux test: a removed wall gave 0 changes; item 13: a file
    against itself showed changes because of its markups."""
    from app import annotate, overlay
    from test_overlay import _sheet
    old = fitz_open_new()
    _sheet(old, "A-101", [(50, 100, 450, 100), (50, 300, 300, 300)])
    same = fitz_open_new()
    _sheet(same, "A-101", [(50, 100, 450, 100), (50, 300, 300, 300)])
    for op in (annotate.new_op("add_cloud", 0, rect=[100, 150, 250, 250]),
               annotate.new_op("add_note", 0, pt=[200, 200], text="check")):
        annotate.apply_op(same, op)
    r = overlay.compare(old, same)
    assert r[0]["changes"] == [] and not r[0].get("failed")
    annotate.apply_op(same, annotate.new_op(
        "add_rect", 0, rect=[40, 290, 310, 310], whiteout=True))
    r = overlay.compare(old, same)
    assert r[0]["changes"] and any(c.y0 < 300 < c.y1 for c in r[0]["changes"])


def test_a_sheet_that_fails_to_compare_says_so(monkeypatch):
    from app import overlay
    from test_overlay import _sheet
    a, b = fitz_open_new(), fitz_open_new()
    _sheet(a, "A-101", [])
    _sheet(b, "A-101", [])

    def boom(*_a, **_k):
        raise RuntimeError("no OpenCV")
    monkeypatch.setattr(overlay, "changes", boom)
    r = overlay.compare(a, b)
    assert r[0]["failed"] == "no OpenCV"


def fitz_open_new():
    import fitz
    return fitz.open()


def test_redacting_a_word_that_is_also_in_the_title_saves(tmp_path):
    """Item 9: a drawn box plus Find & Redact on the practice drawing
    wouldn't save - the redacted words were also in the PDF's title."""
    import fitz
    from app import webredact
    d = fitz.open()
    p = d.new_page(width=792, height=612)
    p.insert_text((72, 100), "PRACTICE DRAWING - MADE UP", fontsize=12)
    p.insert_text((72, 200), "BEDROOM 16'-0\" x 12'-0\"", fontsize=12)
    d.set_metadata({"title": "Practice drawing (made up)"})
    src = str(tmp_path / "in.pdf")
    d.save(src)
    hits = webredact.find(src, text="BEDROOM")["hits"]
    H = 612
    draw = {"page": 0, "rect": [60, H - 110, 260, H - 85], "fill": [0, 0, 0]}
    got = webredact.apply(src, str(tmp_path / "out.pdf"),
                          [draw] + [dict(h, fill=[0, 0, 0]) for h in hits])
    assert got["proof"] == "PASS"
    assert "PRACTICE" in got["elsewhere"] or "DRAWING" in got["elsewhere"]
    out = fitz.open(str(tmp_path / "out.pdf"))[0].get_text()
    assert "BEDROOM" not in out and "PRACTICE" not in out


def test_web_edit_text_takes_the_old_words_out(tmp_path):
    """Item 8: Edit text on the web left the old words in the file under a
    white box when the editor couldn't take them out itself."""
    import fitz
    from app import webredact
    d = fitz.open()
    p = d.new_page(width=612, height=792)
    p.insert_text((72, 100), "Door hardware by OWNER", fontsize=12)
    p.insert_text((72, 140), "Keep this line", fontsize=12)
    p.draw_line((60, 105), (400, 105))
    src = str(tmp_path / "in.pdf")
    d.save(src)
    w = [x for x in fitz.open(src)[0].get_text("words") if x[4] == "OWNER"][0]
    H = 792
    rect = [w[0] - 1, H - w[3] - 1, w[2] + 1, H - w[1] + 1]   # PDF space
    got = webredact.strip_text(src, str(tmp_path / "out.pdf"),
                               [{"page": 0, "rect": rect}])
    assert got["stripped"] == [0] and got["left"] == []
    page = fitz.open(str(tmp_path / "out.pdf"))[0]
    text = page.get_text()
    assert "OWNER" not in text and "Door hardware" in text and "Keep" in text
    assert page.get_drawings()                       # the line stays


def test_thumbnails_show_the_sheet_number(qapp):
    """Item 20: page thumbnails had no sheet names."""
    import fitz
    from app.panels import ThumbList
    d = fitz.open()
    p = d.new_page(width=1224, height=792)
    p.insert_text((60, 80), "FIRST FLOOR PLAN", fontsize=14)
    p.insert_text((1120, 760), "A-101", fontsize=20)
    t = ThumbList()
    t.set_doc(d)
    t._name(0)
    assert t.item(0).text() == "1  A-101"


def test_web_tab_title_and_sheet_names_and_mouse():
    t = _read_js("web_app/web-qs.js")
    assert "function tidyTitle" in t and "watchTitle();" in t
    s = _read_js("web_app/web-space.js")
    assert "thumbNames(app);" in s and "mouseMore(app);" in s
    assert "e.button !== 1" in s and "qs-wheel-zooms" in s


def test_web_top_row_fits_with_more():
    s = _read_js("web_app/web-space.js")
    assert "moreMenu();" in s and '"qsWebMore"' in s and '"qsWebPdf"' in s
    t = _read_js("web_app/web-tablet.js")
    assert "qsTablet.qsSigning #qsTakeoffPanel" in t
    g = _read_js("docs/guide/guide_src_ios.txt")
    assert "**More** lists PDF Tools" in g


def _read_js(rel):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


# ---- 14: zoomed out, snap takes the wall's corner, not a dimension tick -------

def test_desktop_snap_zoomed_out_prefers_the_wall_corner_to_a_tick():
    import fitz
    from app import snap
    wall = [((100, 100), (400, 100)), ((100, 100), (100, 300))]
    tick = [((90, 104), (96, 98))]                  # a dimension's slash
    idx = snap.SnapIndex(wall + tick)
    near_tick = fitz.Point(95, 99)
    # close up (a small reach): the tick's end, the nearest, as before
    hit = idx.snap(near_tick, 2.0)
    assert (round(hit[0].x), round(hit[0].y)) == (96, 98)
    # zoomed out (10 px is 30 pt of paper): the wall's corner
    hit = idx.snap(near_tick, 30.0)
    assert (round(hit[0].x), round(hit[0].y)) == (100, 100)


def test_web_snap_zoomed_out_prefers_the_heavy_long_line():
    import subprocess, json as _j
    js = r"""
const t = require(process.argv[1]);
const OPS = { save: 10, restore: 11, transform: 12, moveTo: 13, lineTo: 14,
  curveTo: 15, curveTo2: 16, curveTo3: 17, closePath: 18, rectangle: 19,
  setLineWidth: 2, setGState: 9,
  paintFormXObjectBegin: 74, paintFormXObjectEnd: 75, constructPath: 91 };
// a wall drawn 3 pt wide; then a dimension 0.25 pt wide: its line and a
// short slash at its end, near the wall's corner
const ops = [2, 91, 10, 9, 91, 91, 11];
const args = [[3], [[13, 14, 14], [400, 100, 100, 100, 100, 300]], null,
  [[["LW", 0.25]]], [[13, 14], [96, 60, 96, 98]], [[13, 14], [90, 104, 96, 98]], null];
const ends = t.lineEnds(ops, args, OPS);
const g = t.gridOf(ends);
console.log(JSON.stringify({
  w: ends.map((e) => e.w), near: t.nearestDrawn(g, [95, 99], 4), far: t.nearestDrawn(g, [95, 99], 30) }));
"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run(["node", "-e", js, os.path.join(root, "browser_extension", "takeoff.js")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = _j.loads(r.stdout)
    assert out["w"][:3] == [3, 3, 3] and out["w"][3] == 0.25
    assert out["near"] == [96, 98]          # close up: the nearest, as before
    assert out["far"] == [100, 100]         # zoomed out: the wall's corner


# ---- 10: small symbols: near misses go amber, not counted --------------------

def _downlight_plan():
    import fitz
    d = fitz.open()
    p = d.new_page(width=1200, height=900)
    for i in range(12):                      # downlights: a circle and a dot
        x, y = 100 + (i % 4) * 100, 100 + (i // 4) * 100
        p.draw_circle((x, y), 4.5, color=(0, 0, 0), width=0.6)
        p.draw_circle((x, y), 1.2, color=(0, 0, 0), fill=(0, 0, 0), width=0)
    for i in range(8):                       # smoke detectors: a circle and a cross
        x, y = 700 + (i % 4) * 100, 100 + (i // 4) * 100
        p.draw_circle((x, y), 4.5, color=(0, 0, 0), width=0.6)
        p.draw_line((x - 4.5, y), (x + 4.5, y), width=0.6)
        p.draw_line((x, y - 4.5), (x, y + 4.5), width=0.6)
    for i in range(6):                       # troffers: a 2x4 with two lines
        x, y = 100 + i * 60, 600
        p.draw_rect(fitz.Rect(x, y, x + 24, y + 48), color=(0, 0, 0), width=0.6)
        p.draw_line((x + 8, y), (x + 8, y + 48), width=0.4)
        p.draw_line((x + 16, y), (x + 16, y + 48), width=0.4)
    return d


def test_small_symbol_count_ticks_only_the_real_ones():
    import fitz
    from app import autocount as ac
    d = _downlight_plan()
    tpl = ac.symbol_template(d[0], fitz.Rect(94, 94, 106, 106))
    hits = ac.find(d, tpl, pages={0})
    sure = [h for h in hits if h["band"] == "high"]
    assert len(sure) == 12                                  # every downlight
    assert all(h["rect"][0] < 600 and h["rect"][1] < 400 for h in sure)
    # the smoke detectors and troffer corners, if found, are amber only
    assert all(h["score"] < ac.HIGH for h in hits if h not in sure)
    # a big symbol is still found whole
    tpl = ac.symbol_template(d[0], fitz.Rect(98, 598, 126, 650))
    big = ac.find(d, tpl, pages={0})
    assert len([h for h in big if h["band"] == "high"]) == 6


def test_count_review_accepts_at_the_chosen_certainty(qapp):
    from app import autocount as ac
    d = _downlight_plan()
    hits = [{"page": 0, "rect": [90, 90, 110, 110], "score": s,
             "band": "high" if s >= ac.HIGH else "review"}
            for s in (0.97, 0.92, 0.88, 0.83)]
    dlg = ac.CountReviewDialog(d, hits)
    assert len(dlg.accepted()) == 2                         # 90% and up
    dlg.sure.setCurrentIndex(3)                             # 80% and up
    assert len(dlg.accepted()) == 4
    dlg.sure.setCurrentIndex(0)                             # 95% and up
    assert len(dlg.accepted()) == 1
    w = _read_js("web_app/web-count.js")
    assert "data-k='sure'" in w and "function retick()" in w


# ---- 19: summary text keeps its line breaks and gaps on the web ----------------

def test_web_summaries_keep_their_breaks_and_gaps():
    c = _read_js("web_app/web-calc.js")
    assert 'sp.style.whiteSpace = "pre-wrap"' in c
    assert 'r.label.replace(/:\\s*$/, "")' in c
    assert '=== "Close") b.hidden = true' in c
    b = _read_js("web_app/web-bid.js")
    assert "#qsBid .msg{padding:0 12px 6px;color:#4d5f5c;font-size:13px;min-height:18px;white-space:pre-line}" in b


def test_web_estimate_more_tools_lists_each_tool_once():
    import re
    s = _read_js("web_app/web-estimate.js")
    sel = s[s.index("data-x='more'"):s.index("</select>", s.index("data-x='more'"))]
    names = re.findall(r"<option value='[^']+'>([^<]+)<", sel)
    assert len(names) == len(set(names)), [n for n in names if names.count(n) > 1]
    assert "Haul Calculator…" in names and "Wood Sheathing Helper…" in names


# ---- 15: markups on the web: clouds, callouts, notes, a Markups List -------
# (tools/web_test/markups_run.js draws them in a browser and reads the saved
# PDF back; these check the pieces are wired in)

def test_web_edit_saves_shapes_as_markups_with_cloud_callout_and_note():
    s = _read_js("web_app/web-edit.js")
    assert ('["cloud", "Cloud",' in s and '["callout", "Callout",' in s
            and '["note", "Note",' in s)
    for k in ('rect: "Square"', 'ellipse: "Circle"', 'arrow: "Line"',
              'cloud: "Square"', 'callout: "FreeText"', 'note: "Text"'):
        assert k in s
    assert 'fields.BE = { S: "C", I: 1 }' in s
    assert 'fields.IT = "FreeTextCallout"' in s
    assert "if (MARKUP_KIND[s.kind] && addMarkup(doc, page, s, color, w)) continue;" in s
    # one function per name: a second textWidth once hid the first
    import re
    names = re.findall(r"^  function (\w+)\(", s, re.M)
    assert len(names) == len(set(names)), [n for n in names if names.count(n) > 1]


def test_web_markups_list_is_built_in_and_reachable_everywhere():
    b = open(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "tools", "build_web_app.py"),
        encoding="utf-8").read()
    assert b.count('"web-markups.js"') == 2       # loaded and copied
    m = _read_js("web_app/web-markups.js")
    assert 'b.id = "qsWebMarkups"' in m and 'm.id = "qsMarkupsMenu"' in m
    assert '"Cloud"' in m and '"Callout"' in m and 'data-x=\'csv\'' in m
    assert '"qsWebMarkups"' in _read_js("web_app/web-space.js")
    p = _read_js("web_app/web-phone.js")
    assert '"qsWebPdf", "qsWebMarkups"' in p and "qsWebMarkups: SVG(" in p
    for f in ("web_app/web-phone.js", "web_app/web-tablet.js"):
        # polygon and polyline joined the shapes on Dec 22 (PR 230)
        js = _read_js(f)
        assert '"arrow", "polygon", "polyline", "cloud", "callout", "note"]' in js


def test_web_has_one_text_tool():
    assert "#editorFreeTextButton{display:none!important}" in _read_js(
        "web_app/web-qs.js")


# ---- 20: the estimating engine loads before the first Calculators click ----

def test_web_engine_warms_up_after_a_pdf_opens_but_not_on_a_phone():
    s = _read_js("web_app/web-py.js")
    assert 'a.eventBus.on("documentloaded", warmLater)' in s
    assert 'matchMedia("(max-width: 699px)").matches) return;' in s
    assert "if (c.saveData) return false;" in s and 'c.type === "cellular"' in s
    assert '"#qsWebEstimate,#qsWebCalc,#qsWebBid,#qsWebService"' in s
    # a click during the warm-up hears its progress too
    assert "if (loading && said) progress(said);" in s


# ---- 11: right-click is more than the field's rows ------------------------

def test_web_right_click_menu_has_measurement_takeoff_and_view_rows():
    s = _read_js("web_app/web-rfipin.js")
    for t in ('"Delete This Measurement"', '"Measure Length"', '"Measure Area"',
              '"Count"', '"Zoom In"', '"Zoom Out"', '"Fit Width"',
              '"New RFI Here…"'):
        assert t in s
    assert s.index('"Measure Length"') < s.index('"New RFI Here…"')
    t = open(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "browser_extension", "takeoff.js"),
        encoding="utf-8").read()
    assert "markNear: (page, p) =>" in t and "removeMark: (i) =>" in t
    assert "if (e.defaultPrevented) return;" in t


# ---- chief's retest of 1.1.67 (Dec 17) -------------------------------------

def test_web_edit_bar_fits_one_row_at_1440():
    s = _read_js("web_app/web-edit.js")
    assert '"#qsEditBar button{height:28px;padding:0 7px;' in s
    assert '"#qsEditNote:empty{display:none}"' in s


def test_web_telemetry_bar_leaves_room_under_the_takeoff_column():
    s = _read_js("web_app/web-telemetry.js")
    assert "room(b);" in s
    assert "#qsTakeoffPanel\" +\n        \"{padding-bottom:var(--qsTelemetryH,72px)!important}" in s
    assert 'document.body.classList.remove("qsTelemetryAsk")' in s
