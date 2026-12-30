"""Gaps 28 to 30 of the auto takeoff comparison (Dec 29):

28 the takeoff split into the base bid and the bid form's alternates
   (bidparts.py): read, found on the drawings, priced, kept out of the base
29 the letters at a counted symbol (symbol_mods.py): WP / GFCI as their
   own items, J and S counted as junction boxes and switches
30 the bar bending schedule (barbending.py): shapes, cut lengths, laps and
   links counted zone by zone

and their web calls (webapi_parts.py, the store apps only)."""
import json
import os
import sys

import pytest

fitz = pytest.importorskip("fitz")
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from app import annotate, autocount, barbending as BB  # noqa: E402
from app import bidparts as BP, estimate, symbol_mods as SM  # noqa: E402


def _apply(doc, marks):
    for p, k, pl in marks:
        annotate.apply_op(doc, annotate.new_op(k, p, **pl), fresh=True)


# ---- gap 28 ------------------------------------------------------------------------

def _alt_set(path=None):
    doc = fitz.open()
    spec = doc.new_page()
    spec.insert_textbox(fitz.Rect(50, 50, 550, 400),
                        "SECTION 01 23 00 ALTERNATES. Alternate No. 1 - Add "
                        "standing seam metal roof in lieu of shingles. "
                        "Deduct Alternate No. 2: Omit the site lighting at "
                        "the north lot. ADD ALTERNATE NO. 3 - CANOPY AT "
                        "ENTRY.", fontsize=10)
    plan = doc.new_page(width=1224, height=792)
    plan.draw_rect(fitz.Rect(600, 300, 900, 500))
    plan.insert_text((620, 320), "ADD ALTERNATE #3 - CANOPY", fontsize=8)
    plan.insert_text((900, 760), "FLOOR PLAN", fontsize=14)
    site = doc.new_page(width=1224, height=792)
    site.insert_text((600, 760), "DEDUCT ALTERNATE NO. 2 - SITE LIGHTING "
                     "PLAN", fontsize=14)
    if path:
        doc.save(path)
    return doc


def _counts(doc):
    h = [{"page": 1, "rect": [650 + i * 30, 400, 660 + i * 30, 410]}
         for i in range(3)]
    h += [{"page": 1, "rect": [100 + i * 30, 100, 110 + i * 30, 110]}
          for i in range(2)]
    _apply(doc, autocount.count_marks(h, "Light fixture", doc))
    h = [{"page": 2, "rect": [100 + i * 30, 100, 110 + i * 30, 110]}
         for i in range(4)]
    _apply(doc, autocount.count_marks(h, "Light fixture", doc))
    estimate.write_prices(doc, {estimate.key_of("Light fixture", "count",
                                                "ea"): {"unit_cost": 100}})


def test_alternates_read_from_the_spec_wording():
    alts = BP.read_alternates(_alt_set())
    assert [(a["no"], a["kind"]) for a in alts] == [
        ("1", "add"), ("2", "deduct"), ("3", "add")]
    assert alts[2]["desc"] == "CANOPY AT ENTRY"      # the spec's, not the plan's
    assert "standing seam" in alts[0]["desc"]


def test_found_on_drawings_priced_and_kept_out_of_the_base():
    doc = _alt_set()
    d = BP.read(doc)
    d["alternates"] = BP.read_alternates(doc)
    BP.write(doc, d)
    hits = BP.find_on_drawings(doc)
    kinds = {(h["page"], h["no"]): h["kind"] for h in hits}
    assert kinds == {(1, "3"): "area", (2, "2"): "sheet"}
    marks, sheets = BP.suggestion_marks(doc, hits)
    assert marks[0][2]["takeoff_area"] == "Add Alternate 3"
    assert marks[0][2]["rect"] == [600, 300, 900, 500]
    _apply(doc, marks)
    BP.save_tags(doc, sheets=sheets)
    _counts(doc)
    parts, lines = BP.table(doc)
    assert [n for _no, n in parts] == ["Base bid", "Add Alternate 1",
                                       "Deduct Alternate 2",
                                       "Add Alternate 3"]
    by = lines[0]["by"]
    # 2 in the base, 3 in the canopy (add), 4 on the deduct sheet (also
    # in the base: it's the base bid's work the deduct takes off)
    assert by == {"base": 6.0, "3": 3.0, "2": 4.0}
    cs = BP.costs(doc)
    assert cs["3"]["cost"] == 300.0 and cs["2"]["cost"] == -400.0
    # the estimate is the base bid
    assert [(g["name"], g["quantity"]) for g in estimate.lines(doc)] == [
        ("Light fixture", 6.0)]
    assert len(annotate.totals_items(doc, all_parts=True)) == 9
    d = BP.read(doc)
    d["keep_out"] = False
    BP.write(doc, d)
    assert estimate.lines(doc)[0]["quantity"] == 9.0


def test_prices_go_to_the_proposal_and_bid_form():
    from app import proposal
    doc = _alt_set()
    d = BP.read(doc)
    d["alternates"] = BP.read_alternates(doc)
    BP.write(doc, d)
    BP.save_tags(doc, sheets={2: "2"}, items={})
    _apply(doc, [BP.suggestion_marks(doc, BP.find_on_drawings(doc))[0][0]])
    _counts(doc)
    p = proposal.read(doc)
    p["alternates"] = [{"desc": "My own alternate", "cost": 50, "on": True}]
    proposal.write(doc, p)
    alts = BP.to_proposal(doc)
    assert [a.get("bidpart") for a in alts] == ["1", "2", "3", None]
    assert alts[2]["cost"] == 300.0 and alts[3]["desc"] == "My own alternate"
    amounts = BP.bid_form_amounts(doc)
    # unpriced alternate 1 left blank; deduct 2 as a positive amount
    assert set(amounts) == {2, 3}
    assert amounts[2] > 400 and amounts[3] > 300
    # sent again: updated, not doubled
    assert len(BP.to_proposal(doc)) == 4


def test_a_takeoff_area_named_like_an_alternate_and_a_tagged_markup():
    doc = _alt_set()
    d = BP.read(doc)
    d["alternates"] = [{"no": "1", "kind": "add", "desc": "Roof"}]
    BP.write(doc, d)
    from app import takeoffareas
    _apply(doc, [takeoffareas.mark(1, [0, 0, 300, 300], "Alt. #1")])
    _counts(doc)
    parts, lines = BP.table(doc)
    assert lines[0]["by"] == {"1": 2.0, "base": 7.0}
    it = next(i for i in annotate.totals_items(doc, all_parts=True)
              if i["page"] == 2)
    BP.save_tags(doc, marks={BP.mark_key(2, it["ref"]): "1"})
    assert BP.table(doc)[1][0]["by"] == {"1": 3.0, "base": 6.0}


# ---- gap 29 ------------------------------------------------------------------------

def _symbols():
    doc = fitz.open()
    pg = doc.new_page(width=792, height=612)

    def sym(x, y, inner=None, beside=None):
        pg.draw_circle((x + 6, y + 6), 6)
        pg.draw_line((x, y + 6), (x + 12, y + 6))
        if inner:
            pg.insert_text((x + 3.5, y + 9), inner, fontsize=6)
        if beside:
            pg.insert_text((x + 14, y + 10), beside, fontsize=6)
        return {"page": 0, "rect": [x, y, x + 12, y + 12]}
    hits = [sym(100, 100), sym(200, 100, beside="WP/GFCI"),
            sym(300, 100, inner="J"), sym(400, 100, beside="GFCI"),
            sym(500, 100, beside="1,3"), sym(600, 100, beside="USBC"),
            sym(100, 200, inner="S3")]
    pg.insert_text((50, 400), "ELECTRICAL LEGEND", fontsize=8)
    pg.insert_text((50, 412), "USBC USB-C CHARGING RECEPTACLE", fontsize=6)
    return doc, hits


def test_letters_split_hits_before_they_are_added():
    doc, hits = _symbols()
    got = {k: len(v) for k, v in
           SM.split_hits(doc, "DUPLEX RECEPTACLE", hits).items()}
    assert got == {"DUPLEX RECEPTACLE": 2,            # plain and "1,3"
                   "DUPLEX RECEPTACLE - GFCI, weatherproof": 1,
                   "Junction box": 1, "DUPLEX RECEPTACLE - GFCI": 1,
                   "DUPLEX RECEPTACLE - USB": 1,      # the legend's USBC
                   "Switch, three-way": 1}


def test_letters_move_counts_already_on_the_drawings():
    doc, hits = _symbols()
    _apply(doc, autocount.count_marks(hits, "DUPLEX RECEPTACLE", doc))
    rows = SM.plan(doc)
    moves = {(m["old"], m["new"]): m["n"] for m in SM.summary(rows)}
    assert moves[("DUPLEX RECEPTACLE", "Junction box")] == 1
    assert len(moves) == 5
    _apply(doc, SM.marks(rows, {("DUPLEX RECEPTACLE", "Junction box")}))
    names = {g["name"]: g["quantity"] for g in estimate.lines(doc)}
    assert names == {"DUPLEX RECEPTACLE": 6.0, "Junction box": 1.0}


def test_a_switch_letter_on_a_switch_names_the_kind():
    assert SM.classify("SWITCH", [("S3", True)])[0] == "Switch, three-way"
    assert SM.classify("SWITCH", [("S", True)])[0] is None
    # a lone J beside (not in) a receptacle may be the next symbol's
    assert SM.classify("DUPLEX RECEPTACLE", [("J", False)])[0] is None
    assert SM.classify("DUPLEX RECEPTACLE", [('+48"', False)])[0] == \
        'DUPLEX RECEPTACLE - at 48"'


def test_legend_counts_are_split_when_found():
    doc, hits = _symbols()
    found = SM.split_found(doc, [{"name": "DUPLEX RECEPTACLE",
                                  "hits": hits, "page": 0}])
    assert {f["name"] for f in found if f.get("split_from")} >= {
        "Junction box", "DUPLEX RECEPTACLE - GFCI"}
    assert sum(len(f["hits"]) for f in found) == len(hits)


# ---- gap 30 ------------------------------------------------------------------------

def test_links_counted_zone_by_zone():
    z = BB.link_zones(4000, [(1000, 100)], 150, 50)
    # 50..950 at each end: 10 + 10; the middle at 150 or less between
    # 950 and 3050: 2100 / 150 = 14 gaps, 13 links
    assert [(r["zone"], r["links"]) for r in z] == [
        ("end zone 1 (each end)", 20), ("middle", 13)]
    assert BB.link_zones(240, [], 8, 2)[0]["links"] == 31
    # end zones that meet in the middle count the centre link once
    z = BB.link_zones(100, [(60, 10)], None, 0)
    assert sum(r["links"] for r in z) == 11


def test_notation_read_as_written():
    lk = BB.parse_links("8Φ @ 100 C/C UPTO 1000 FROM FACE, REST @ 150 C/C")
    assert (lk["size"], lk["system"], lk["zones"], lk["rest"]) == (
        8, "metric", [(1000.0, 100.0)], 150.0)
    lk = BB.parse_links('#3 TIES @ 4" FOR 24" EACH END, REST @ 8"')
    assert (lk["size"], lk["zones"], lk["rest"]) == (3, [(24.0, 4.0)], 8.0)
    assert BB.parse_links("2L-8 @ 100 FOR L/4 EACH END, @ 150 IN MIDDLE")[
        "zones"] == [("L/4", 100.0)]
    assert BB.parse_links("T8-150")["rest"] == 150.0
    assert [(b["n"], b["size"], b["where"]) for b in BB.parse_bars(
        "2-16Φ TOP, 3-16Φ BOT")] == [(2, 16, "top"), (3, 16, "bottom")]
    assert [(b["n"], b["size"]) for b in BB.parse_bars(
        '(4) #6 #3 TIES @ 8"')] == [(4, 6)]
    rows = BB.read_rows(["B1 230x450 2-16 TOP 3-16 BOT 8Φ @ 100 C/C UPTO "
                         "1000 FROM FACE, REST @ 150 C/C", "BEAM SCHEDULE",
                         "F1 6x6 (7) #5 EW"])
    assert [r["mark"] for r in rows] == ["B1", "F1"]
    assert rows[0]["width"] == 230 and rows[1]["length"] == 72


def test_schedule_shapes_cut_lengths_and_weights():
    m = BB.from_texts({"mark": "B1", "kind": "beam", "count": "4",
                       "length": "5.2 m", "width": "230", "depth": "450",
                       "bars_text": "2-16 TOP 3-16 BOT",
                       "links_text": "8Φ @ 100 C/C UPTO 1000 FROM FACE, "
                                     "REST @ 150 C/C"})
    s = BB.schedule([m])
    by = {b["mark"]: b for b in s["bars"]}
    assert by["B1-1"]["cut"] == 5150.0 and by["B1-1"]["number"] == 8
    # a closed link 180 x 400 inside the cover, 8 mm: 2(180+400) + 2 x 80
    # less 3 x 2d and 2 x 3d = 1224 mm
    assert by["B1-L"]["shape"] == "51" and by["B1-L"]["cut"] == 1224.0
    assert by["B1-L"]["number"] == 4 * sum(z["links"] for z in
                                          BB.link_zones(5200, [(1000, 100)],
                                                        150, 50))
    w16 = next(x for x in s["sizes"] if x["size"] == 16)
    assert w16["weight"] == pytest.approx(20 * 5.15 * 16 ** 2 / 162, abs=0.2)


def test_us_bars_hooks_and_laps():
    m = BB.from_texts({"mark": "GB1", "kind": "beam", "length": "30",
                       "width": "12", "depth": "24",
                       "bars_text": "3 #6 BOT",
                       "links_text": '#3 @ 6" FOR 2d EACH END, REST @ 10"',
                       "ends": "hook"})
    s = BB.schedule([m])
    b = s["bars"][0]
    # 30 ft less 1.5" cover each end = 357", hooks 12 db = 9" each:
    # 375" > 240" stock: one lap of 40 x 0.75 = 30"
    assert b["shape"] == "21" and b["laps"] == 3 and b["cut"] == 405.0
    assert s["laps"][-1]["lap_len"] == 30.0
    tie = s["bars"][1]
    assert tie["cut"] == 2 * (9 + 21) + 2 * 3
    assert s["zones"][0]["to"] == 48.0               # 2d = 48"


def test_slab_mesh_each_way():
    m = BB.from_texts({"mark": "S1", "kind": "slab", "length": "20'",
                       "width": "12'", "depth": '6"',
                       "links_text": '#4 @ 12" E.W.'})
    s = BB.schedule([m])
    assert [(b["each"], b["cut"]) for b in s["bars"]] == [(12, 238.5),
                                                          (20, 142.5)]


def test_schedule_saved_and_lengths_from_takeoff(tmp_path):
    doc = fitz.open()
    doc.new_page()
    BB.write(doc, {"members": [{"mark": "B1", "bars_text": "3 #5 BOT"}],
                   "rules": {"lap_db": 48}})
    assert BB.read(doc)["rules"]["lap_db"] == 48
    assert BB.rules("us", {"lap_db": 48})["lap_db"] == 48.0
    lines = BB.estimate_lines(BB.schedule([BB.from_texts(
        {"mark": "B1", "length": "20", "width": "12", "depth": "18",
         "bars_text": "3 #5 BOT"})]))
    assert lines[0]["unit"] == "lb" and float(lines[0]["qty"]) > 0


# ---- the web calls (store apps) --------------------------------------------------

def _call(name, **kw):
    from app import webapi
    got = json.loads(webapi.call(name, json.dumps(kw)))
    assert got.get("ok", True) is not False, got
    return got.get("result", got)


def test_web_calls(tmp_path):
    path = str(tmp_path / "job.pdf")
    doc = _alt_set()
    _counts(doc)
    doc.save(path)
    out = str(tmp_path / "out.pdf")
    found = _call("parts_read_alternates", path=path)["found"]
    got = _call("parts_save", path=path, out=out, alternates=found,
                keep_out=True)
    assert [p["no"] for p in got["parts"]] == ["base", "1", "2", "3"]
    hits = _call("parts_find", path=out)["hits"]
    out2 = str(tmp_path / "out2.pdf")
    got = _call("parts_apply", path=out, out=out2, hits=hits)
    assert got["areas"] == 1 and got["sheets"] == 1
    st = _call("parts_read", path=out2)
    assert st["costs"]["3"]["cost"] == 300.0
    out3 = str(tmp_path / "out3.pdf")
    got = _call("parts_send", path=out2, out=out3)
    assert got["sent"] == 3 and "3" in got["amounts"]
    assert _call("parts_export", path=out3)["rows"][0][2] == "Base bid"
    got = _call("bbs_run", path=out3, out=out, members=[{
        "mark": "B1", "kind": "beam", "length": "20", "width": "12",
        "depth": "18", "bars_text": "3 #5 BOT",
        "links_text": '#3 @ 8"'}], rules={}, add_estimate=True)
    assert got["added"] == 2 and got["schedule"]["bars"]
    assert _call("bbs_read", path=out)["members"][0]["mark"] == "B1"
    assert _call("letters_plan", path=out)["moves"] == []


def test_store_build_ships_them_and_the_public_build_only_bidparts(
        monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "build_web_app", os.path.join(ROOT, "tools", "build_web_app.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.delenv("QS_WEB_TARGET", raising=False)
    pub = tool.web_modules()
    assert "app.bidparts" in pub                # the base bid's totals
    for m in ("app.webapi_parts", "app.symbol_mods", "app.barbending"):
        assert m not in pub
    assert "web-parts.js" not in tool.scripts()
    monkeypatch.setenv("QS_WEB_TARGET", "store")
    store = tool.web_modules()
    for m in ("app.webapi_parts", "app.symbol_mods", "app.barbending",
              "app.bidparts", "app.estimate_lines", "app.estlink"):
        assert m in store
    assert "web-parts.js" in tool.scripts()
