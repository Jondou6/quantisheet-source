"""Dec 29 gaps 11, 12, 17, 19, 20 and 21: line sources and the
assumptions list, the scope sweep, who supplies it, low / expected /
high, bill review and the job-walk memo. Made-up data only."""
from decimal import Decimal

import fitz
import pytest

from app import annotate, estimate, estimate_export, estimate_lines as EL
from app import proposal
from app.estimating import (billreview, jobwalk, linesource as LS, ranges,
                            scopesweep, supplyby)
from estimate_helpers import area


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    return tmp_path


def _doc(texts=()):
    d = fitz.open()
    for t in texts or ("",):
        p = d.new_page(width=1224, height=792)
        y = 700
        for line in t.splitlines():
            p.insert_text((800, y), line, fontsize=9)
            y += 12
    return d


def _length(doc, group, ft, page=0, y=300):
    annotate.apply_op(doc, annotate.new_op(
        "add_polyline", page, pts=[[60, y], [60 + ft * 10, y]],
        measure={"type": "length", "value": float(ft), "unit": "ft",
                 "group": group}))


def _job(cfg):
    d = _doc(["GENERAL NOTES\nPROVIDE (4) BOLLARDS AT DOCK\n"
              "RIPRAP - 45 SY AT OUTFALL\nBLOW-OFF ASSEMBLY AT END OF MAIN\n"
              "AHU-1 ROOFTOP UNIT\nFIRE DAMPER AT RATED WALL\n"
              "PROVIDE WOOD BLOCKING AS REQUIRED\n"
              "WALK-IN COOLER - OWNER FURNISHED, CONTRACTOR INSTALLED"])
    area(d, "Slab on Grade", 20, 10)
    estimate.set_price(d, "Slab on Grade", "area", "sq ft", unit_cost=8)
    EL.add(d, [EL.new_line("Allowance - signage", 1, "ls",
                           cost_type="Allowance", sub=2000),
               EL.new_line("Rough carpentry blocking", 100, "lf", mat=3),
               EL.new_line("Fire dampers", 4, "ea", mat=150),
               EL.new_line("Seismic bracing for nonexistent tank", 1, "ls",
                           mat=500)])
    return d


# ---- gap 11 -----------------------------------------------------------------

def test_every_line_has_a_source_and_status(cfg):
    d = _job(cfg)
    rows = {r["desc"]: r for r in LS.rows(d)}
    assert rows["Slab on Grade"]["basis"] == "measured"
    assert rows["Slab on Grade"]["status"] == "confirmed"
    assert rows["Slab on Grade"]["total"] == Decimal("1600.00")
    assert rows["Allowance - signage"]["basis"] == "allowance"
    assert rows["Allowance - signage"]["status"] == "assumed"
    assert rows["Rough carpentry blocking"]["basis"] == "typed"
    assert rows["Rough carpentry blocking"]["assumption"].startswith(
        "Rough carpentry blocking: 100 lf as typed")
    s = LS.summary(d)
    total = Decimal("1600") + 2000 + 300 + 600 + 500
    assert s["total"] == total
    assert s["allowance"] == Decimal("2000.00")
    assert s["allowance_share"] == (Decimal(2000) / total * 100).quantize(
        Decimal("0.1"))
    assert "Allowances are" in LS.share_text(s)


def test_what_a_person_sets_is_kept_and_goes_on_the_list(cfg):
    d = _job(cfg)
    key = LS.group_key("Slab on Grade", "area", "sq ft")
    LS.set_fields(d, key, status="assumed", rule="slab to inside face of "
                  "footing", assumption="Slab thickness 5 in per S-101.")
    LS.set_general(d, ["Normal working hours, no overtime."])
    r = next(x for x in LS.rows(d) if x["key"] == key)
    assert (r["status"], r["rule"]) == ("assumed", "slab to inside face of "
                                                   "footing")
    got = LS.assumptions(d)
    assert got[0] == "Normal working hours, no overtime."
    assert "Slab thickness 5 in per S-101." in got
    assert any(a.startswith("Allowance of $2,000.00") for a in got)
    assert got[-1].startswith("Allowances are")
    # cleared: back to what it works out
    LS.set_fields(d, key, status=None)
    assert next(x for x in LS.rows(d) if x["key"] == key)["status"] == \
        "confirmed"


def test_ai_takeoff_writes_the_rule(cfg):
    """The format agreed with the AI Takeoff thread."""
    d = _job(cfg)
    k = LS.group_key("Slab on Grade", "area", "sq ft")
    LS.set_fields(d, k, rule="rooms to inside wall faces", by="ai")
    r = next(x for x in LS.rows(d) if x["key"] == k)
    assert r["rule"] == "rooms to inside wall faces" and r["by"] == "ai"
    with pytest.raises(ValueError):
        LS.set_fields(d, k, nonsense=1)


def test_unpriced_takeoff_is_open(cfg):
    d = _doc()
    _length(d, "Curb", 50)
    rows = LS.rows(d)
    assert [(r["desc"], r["status"], r["total"]) for r in rows] == [
        ("Curb", "open", Decimal("0.00"))]
    assert "not priced yet" in LS.assumptions(d)[0]


def test_assumptions_go_on_the_proposal(cfg):
    d = _job(cfg)
    data = proposal.read(d)
    assert data["show_assumptions"] is True
    out, _spots = proposal.make_packet(d, data, {"name": "Made-up Co"})
    text = "".join(p.get_text() for p in out)
    assert "Assumptions" in text and "Allowance of $2,000.00" in text
    data["show_assumptions"] = False
    out, _spots = proposal.make_packet(d, data, {"name": "Made-up Co"})
    assert "Allowance of $2,000.00" not in "".join(p.get_text() for p in out)


# ---- gap 19 -----------------------------------------------------------------

def test_low_expected_high(cfg):
    d = _job(cfg)
    t = ranges.totals(d)
    assert t["expected"] == LS.summary(d)["total"]
    assert t["low"] < t["expected"] < t["high"]
    # slab confirmed: -3 / +5; allowance -10 / +30
    slab = next(r for r in t["rows"] if r["desc"] == "Slab on Grade")
    assert (slab["low"], slab["high"]) == (Decimal("1552.00"),
                                           Decimal("1680.00"))
    allow = next(r for r in t["rows"] if r["basis"] == "allowance")
    assert (allow["low"], allow["high"]) == (Decimal("1800.00"),
                                             Decimal("2600.00"))
    # a line's own range wins
    LS.set_fields(d, LS.group_key("Slab on Grade", "area", "sq ft"),
                  low_pct=0, high_pct=0)
    slab = next(r for r in ranges.totals(d)["rows"]
                if r["desc"] == "Slab on Grade")
    assert slab["low"] == slab["high"] == Decimal("1600.00")
    ranges.save_defaults({"assumed": (20, 40)})
    assert ranges.defaults()["assumed"] == (20.0, 40.0)
    assert "Expected" in ranges.text(t)


# ---- gap 12 -----------------------------------------------------------------

def test_scope_sweep_both_ways(cfg):
    d = _job(cfg)
    res = scopesweep.sweep(d)
    miss = {m["item"]: m for m in res["missing"]}
    assert miss["Bollard"]["qty"] == 4 and miss["Bollard"]["unit"] == "ea"
    assert miss["Riprap"]["qty"] == 45 and miss["Riprap"]["unit"] == "sy"
    assert "Blow-off assembly" in miss
    assert "Fire damper" not in miss           # the estimate has it
    assert "Blocking / backing" not in miss    # "blocking" line covers it
    unf = [u["item"] for u in res["unfound"]]
    assert unf == ["Seismic bracing for nonexistent tank"]
    # into the estimate, open, with the stated quantity
    ids = scopesweep.add_lines(d, [miss["Riprap"]])
    ln = EL.get(d, ids[0])
    assert (ln["desc"], ln["qty"], ln["unit"]) == ("Riprap", "45.0000", "sy")
    r = next(x for x in LS.rows(d) if x["key"] == LS.line_key(ids[0]))
    assert (r["basis"], r["status"]) == ("note", "open")
    assert "Riprap" not in {m["item"] for m in scopesweep.sweep(d)["missing"]}
    scopesweep.decide(d, miss["Bollard"]["key"], "not ours")
    after = {m["item"]: m for m in scopesweep.sweep(d)["missing"]}
    assert after["Bollard"]["decision"] == "not ours"


# ---- gap 17 -----------------------------------------------------------------

def test_who_supplies_it(cfg):
    d = _job(cfg)
    qs = supplyby.questions(d)
    owner = [q for q in qs if q["kind"] == "owner"]
    assert owner and "WALK-IN COOLER" in owner[0]["question"]
    withe = [q for q in qs if q["kind"] == "with equipment"]
    damp = next(q for q in withe if q["item"] == "dampers")
    assert damp["amount"] == Decimal("600.00")
    assert "Fire dampers" in damp["question"]
    # and in Find RFIs & Questions (no estimate there)
    from app.ai import rfi_finder
    found = rfi_finder.checks(rfi_finder.gather(d))
    assert any("WALK-IN COOLER" in f["question"] for f in found)


# ---- gap 20 -----------------------------------------------------------------

def test_bill_review_aids_and_short_names(cfg):
    d = _doc()
    area(d, "Slab on Grade", 20, 10)
    _length(d, "Perimeter check", 60)
    _length(d, "GWB", 40, y=400)
    rev = billreview.review(d)
    assert [a["name"] for a in rev["aids"]] == ["Perimeter check"]
    short = {s["desc"]: s for s in rev["short"]}
    assert short["GWB"]["suggest"].startswith("Gypsum wallboard")
    # left out: gone from every total, markup still on the sheet
    names = lambda: {g["name"] for g in estimate.lines(d)}   # noqa: E731
    assert "Perimeter check" in names()
    n = len(list(d[0].annots()))
    billreview.leave_out(d, "Perimeter check", "length", "ft")
    assert "Perimeter check" not in names()
    assert len(list(d[0].annots())) == n
    billreview.leave_out(d, "Perimeter check", "length", "ft", on=False)
    assert "Perimeter check" in names()
    # the fuller description reaches the bill, the group keeps its name
    estimate.set_price(d, "GWB", "length", "ft", unit_cost=2)
    billreview.use_description(d, short["GWB"])
    descs = [x["desc"] for x in estimate_export.collect(d)]
    assert any(x.startswith("Gypsum wallboard") for x in descs)
    assert "GWB" in names()


def test_short_added_line_is_renamed(cfg):
    d = _doc()
    EL.add(d, [EL.new_line("CMU", 10, "sf", code="04 22 00", mat=12)])
    s = billreview.review(d)["short"][0]
    billreview.use_description(d, s)
    assert EL.read(d)[0]["desc"].startswith("Concrete masonry units")


# ---- gap 21 -----------------------------------------------------------------

MEMO = ("Replace three windows in the back bedroom. About 400 square feet "
        "of deck. Water heater is 15 years old. Gutters on the front, 60 "
        "feet. Deck stairs need a 12 by 10 landing")


def test_memo_is_read():
    got = jobwalk.parse(MEMO)
    by = [(i["name"], i["qty"], i["unit"]) for i in got]
    assert by[0] == ("Windows", Decimal(3), "ea")
    assert by[1] == ("Deck", Decimal(400), "sf")
    assert by[2] == ("Water heater", Decimal(1), "ea")   # not 15
    assert by[3] == ("Gutters", Decimal(60), "lf")
    assert by[4] == ("Deck", Decimal(120), "sf")


def test_memo_to_good_better_best(cfg, tmp_path):
    from app.service import gbb, pricebook
    book = pricebook.blank()
    pricebook.add_task(book, "Water heater replace - standard", "1800", "",
                       tier="Good")
    pricebook.add_task(book, "Water heater replace - tankless", "4200", "",
                       tier="Best")
    items = jobwalk.price(jobwalk.parse(MEMO), book)
    wh = next(i for i in items if i["name"] == "Water heater")
    assert wh["good"] == Decimal("1800.00") and wh["best"] == \
        Decimal("4200.00")
    assert wh["better"] == Decimal("2430.00")           # 1800 x 1.35
    win = items[0]
    assert win["good"] is None
    jobwalk.set_good(win, "650")
    assert jobwalk.line_total(win, "Good") == Decimal("1950.00")
    path = str(tmp_path / "quotes.json")
    qid = jobwalk.make_quote(items, "Made-up Customer", "1 Test Lane",
                             path=path)
    q = gbb.get(gbb.load(path), qid)
    assert [c["name"] for c in q["choices"]] == ["Good", "Better", "Best"]
    good = q["choices"][0]
    assert good["total"] == "3750.00"                    # 1950 + 1800
    assert gbb.save_pdf(q, str(tmp_path / "q.pdf"))
    d = _doc()
    ids = jobwalk.add_to_estimate(d, items, "Better")
    assert len(ids) == 2
    r = next(x for x in LS.rows(d) if x["key"] == LS.line_key(ids[0]))
    assert r["status"] == "assumed" and "job walk" in r["assumption"]


# ---- the windows, on the desktop and as the web build hosts them -----------

def test_windows_open(cfg, qtbot):
    from app.estimating import sources_ui as UI
    d = _job(cfg)
    for cls in (UI.LineSourcesDialog, UI.RangesDialog, UI.ScopeSweepDialog,
                UI.SupplyByDialog, UI.BillReviewDialog, UI.JobWalkDialog):
        dlg = cls(d)
        qtbot.addWidget(dlg)
        assert dlg.windowTitle()
    dlg = UI.LineSourcesDialog(d)
    qtbot.addWidget(dlg)
    row = next(i for i, r in enumerate(dlg.rows)
               if r["desc"] == "Slab on Grade")
    dlg.table.cellWidget(row, 5).setCurrentIndex(1)      # Assumed
    r = next(x for x in LS.rows(d) if x["desc"] == "Slab on Grade")
    assert r["status"] == "assumed"
    jw = UI.JobWalkDialog(None)
    qtbot.addWidget(jw)
    jw.read(MEMO)
    assert jw.table.rowCount() == 5
    jw.table.item(0, 3).setText("500")
    assert jw.items[0]["good"] == Decimal("500.00")


def test_web_build_hosts_them(cfg, tmp_path):
    """iPhone, iPad, Android and the website run the same windows (the
    web build hosts the desktop dialogs): open each, change a status."""
    from test_webqt import _run
    d = _job(cfg)
    p = str(tmp_path / "job.pdf")
    d.save(p)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
for name in ("linesources", "ranges", "scopesweep", "supplyby",
             "billreview", "jobwalk"):
    s = call("dlg_open", name=name, path=%r)
    out[name] = [s.get("ok"), len(s.get("rows") or []),
                 [r["kind"] for r in s.get("rows") or []]]
s = call("dlg_open", name="linesources", path=%r)
t = [r for r in s["rows"] if r["kind"] == "table"][0]
out["heads"] = t["heads"]
row = [i for i, r in enumerate(t["rows"]) if r[0].get("text") == "Slab on Grade"][0]
combo = t["rows"][row][5]["widget"]
s = call("dlg_set", id=combo["id"], value=1)
out["changed"] = s.get("changed")
s = call("dlg_open", name="jobwalk")
out["jw"] = s.get("ok")
print(json.dumps(out))
""" % (p, p), tmp_path)
    for name in ("linesources", "ranges", "scopesweep", "supplyby",
                 "billreview", "jobwalk"):
        assert got[name][0] and got[name][1], (name, got)
    assert "table" in got["linesources"][2]
    assert got["heads"][:6] == ["Item", "Qty", "Amount", "Share", "Source",
                                "Status"], got
    assert "quantisheet_line_sources.json" in got["changed"], got
    assert got["jw"], got


# ---- chief's second pass ----------------------------------------------------

def test_held_lines_stay_out_of_the_total(cfg):
    d = _job(cfg)
    before = LS.summary(d)["total"]
    sig = next(r for r in LS.rows(d) if r["desc"] == "Allowance - signage")
    LS.hold(d, sig["key"], "Owner may buy signage direct")
    slab = next(r for r in LS.rows(d) if r["desc"] == "Slab on Grade")
    LS.hold(d, slab["key"])
    assert LS.summary(d)["total"] == before - 2000 - 1600
    keys = [r["key"] for r in estimate_export.collect(d)]
    assert sig["key"] not in keys and slab["key"] not in keys
    held = {h["desc"]: h for h in LS.held(d)}
    assert held["Allowance - signage"]["amount"] == Decimal("2000.00")
    assert held["Slab on Grade"]["amount"] == Decimal("1600.00")
    a = " ".join(LS.assumptions(d))
    assert "Not in the price: Allowance - signage" in a
    assert "Owner may buy signage direct" in a
    with pytest.raises(ValueError):
        LS.hold(d, LS.assembly_key("Nope"))
    LS.put_back(d, sig["key"])
    LS.put_back(d, slab["key"])
    assert LS.summary(d)["total"] == before
    assert not LS.held(d)


def test_share_of_the_total_biggest_first(cfg):
    d = _job(cfg)
    rows = LS.rows(d)
    share = {r["desc"]: r["share"] for r in rows}
    assert share["Allowance - signage"] == Decimal("40.0")   # 2000 of 5000
    assert [r["desc"] for r in LS.biggest(rows, 2)] == [
        "Allowance - signage", "Slab on Grade"]
    assert "Allowance - signage" in LS.biggest_text(rows)


def test_same_scope_under_two_names(cfg):
    d = _doc()
    EL.add(d, [EL.new_line("Master closet allowance", 1, "ls",
                           cost_type="Allowance", sub=1200),
               EL.new_line("Allowance - mstr closet shelving", 1, "ls",
                           cost_type="Allowance", sub=1200),
               EL.new_line("Paint walls", 1000, "sf", mat=1)])
    dupes = billreview.review(d)["dupes"]
    assert len(dupes) == 1, dupes
    assert {dupes[0]["a"], dupes[0]["b"]} == {
        "Master closet allowance", "Allowance - mstr closet shelving"}


def test_counted_items_ask_what_they_need(cfg):
    d = _doc(["CCTV PLAN"])
    EL.add(d, [EL.new_line("Security camera", 6, "ea", mat=400),
               EL.new_line("Camera mount", 6, "ea", mat=40)])
    prompts = scopesweep.needs(d)
    needs = {p["need"] for p in prompts if p["item"] == "Camera"}
    assert needs and not any("mount" in n for n in needs), needs
    assert any("test" in n for n in needs), needs
    p = prompts[0]
    scopesweep.decide(d, p["key"], "excluded", "Lift by owner")
    assert not any(x["key"] == p["key"] and x["decision"] == ""
                   for x in scopesweep.needs(d))
    assert any("Lift by owner" in a for a in LS.assumptions(d))
    q = scopesweep.needs(d)[1]
    ids = scopesweep.add_need_lines(d, [q])
    assert len(ids) == 1
    assert q["need"].lower() in EL.get(d, ids[0])["desc"].lower()


def test_easy_to_forget_items_and_zero_lines(cfg):
    d = _doc(["S-501 STEEL LINTEL L4X4 OVER OPENINGS\n"
              "PRECAST SILL AT ALL WINDOWS\nBOND BEAM AT TOP OF WALL"])
    EL.add(d, [EL.new_line("Special inspection / testing", 1, "ls"),
               EL.new_line("Layout survey", 1, "ls"),
               EL.new_line("Paint", 1, "ls", mat=100)])
    res = scopesweep.sweep(d)
    items = {m["item"] for m in res["missing"]}
    assert {"Lintel", "Sill"} <= items, items
    assert any("beam" in i.lower() for i in items), items
    zero = {z["item"] for z in res["zero"]}
    assert zero == {"Special inspection / testing", "Layout survey"}


def test_second_pass_windows(cfg, qtbot):
    from app.estimating import sources_ui as UI
    d = _job(cfg)
    EL.add(d, [EL.new_line("Security camera", 6, "ea", mat=400),
               EL.new_line("Survey", 1, "ls")])
    dlg = UI.LineSourcesDialog(d)
    qtbot.addWidget(dlg)
    dlg.big.setChecked(True)
    assert dlg.rows[0]["desc"] == "Security camera"
    row = next(i for i, r in enumerate(dlg.rows)
               if r["desc"] == "Allowance - signage")
    dlg.table.cellWidget(row, 9).click()
    assert dlg.held_t.rowCount() == 1
    dlg.held_t.item(0, 3).setText("Owner buys it")
    assert LS.held(d)[0]["reason"] == "Owner buys it"
    dlg.held_t.cellWidget(0, 4).click()
    assert dlg.held_t.rowCount() == 0
    sw = UI.ScopeSweepDialog(d)
    qtbot.addWidget(sw)
    assert sw.need_t.rowCount() and sw.zero_t.rowCount() == 1
    n = sw.need_t.rowCount()
    sw.need_t.item(0, 4).setText("By the owner's vendor")
    sw.need_t.cellWidget(0, 3).setCurrentIndex(3)            # Excluded
    assert sw.need_t.rowCount() == n - 1
    assert any("By the owner's vendor" in a for a in LS.assumptions(d))
    sw.zero_t.cellWidget(0, 1).setCurrentIndex(2)            # Remove
    assert sw.zero_t.rowCount() == 0
    br = UI.BillReviewDialog(d)
    qtbot.addWidget(br)
    assert br.dupes.rowCount() == 0


# ---- Dec 30: the video notes - not included, labor hours -------------------

WALL = 'Interior Wall - 2x4 @ 16" O.C.'


def _labor_job(tmp_path, monkeypatch):
    from app import assemblies
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    d = fitz.open()
    d.new_page(width=2592, height=1728)
    op = annotate.new_op
    annotate.apply_op(d, op("set_scale", 0, ppu=18, unit="ft"))
    annotate.apply_op(d, op("add_polyline", 0,
                            pts=[[100, 100], [100 + 18 * 40, 100]],
                            measure={"type": "length", "value": 40,
                                     "unit": "ft", "group": WALL}))
    EL.add(d, [EL.new_line("Clean-up labor", 2, "day", hours=8, lab=400),
               EL.new_line("Base trim", 1, "ft", hours=1.5, lab=75,
                           link={"name": WALL, "type": "length",
                                 "unit": "ft"})])
    return d


def test_not_included_and_why(cfg):
    d = _job(cfg)
    area(d, "Paint walls", 10, 10, y0=400)           # measured, no price
    sig = next(r for r in LS.rows(d) if r["desc"] == "Allowance - signage")
    LS.hold(d, sig["key"], "Owner buys signage")
    billreview.leave_out(d, "Slab on Grade", "area", "sq ft")
    scopesweep.decide(d, "missing:Riprap", "not ours")
    scopesweep.decide(d, "needs:Camera:lift", "excluded", "Owner's lift")
    got = {x["item"]: x for x in LS.not_included(d)}
    assert got["Allowance - signage"]["amount"] == Decimal("2000.00")
    assert got["Allowance - signage"]["why"] == "Owner buys signage"
    assert got["Paint walls"]["why"] == "no price yet"
    assert got["Slab on Grade"]["kind"] == "aid"
    assert got["Riprap"]["kind"] == "not ours"
    assert got["Lift for Camera"]["why"] == "Owner's lift"
    t = LS.not_included_text(LS.not_included(d))
    assert t.startswith("Not included: 5 item(s)") and "$2,000.00" in t


def test_labor_hours_open_their_place(cfg, tmp_path, monkeypatch):
    from app.estimating import laborhours
    d = _labor_job(tmp_path, monkeypatch)
    rws = laborhours.rows(d)
    wall = [r for r in rws if r["item"] == WALL]
    assert wall and all(r["refs"] and r["pages"] == [0] for r in wall)
    assert all("markup(s) of" in r["basis"] for r in wall)
    clean = next(r for r in rws if r["item"] == "Clean-up labor")
    assert clean["hours"] == 16 and not clean["refs"]
    assert clean["basis"].startswith("2 day x 8 hr/day = 16 hr")
    assert laborhours.target(clean) is None
    doors = next(r for r in rws if r["item"] == "Base trim")
    assert doors["refs"] and "from takeoff" in doors["basis"]
    assert doors["hours"] == 60                      # 40 ft x 1.5
    assert laborhours.total(rws) == pytest.approx(
        sum(r["hours"] for r in rws), abs=0.01)
    tgt = laborhours.target(wall[0])
    assert tgt["group"] == WALL and tgt["refs"]


def test_dec30_windows(cfg, qtbot, tmp_path, monkeypatch):
    from app.estimating import sources_ui as UI
    d = _labor_job(tmp_path, monkeypatch)
    shown = []
    dlg = UI.LaborHoursDialog(d, on_show=shown.append)
    qtbot.addWidget(dlg)
    row = next(i for i, r in enumerate(dlg.rows) if r["refs"])
    dlg.table.cellWidget(row, 8).click()
    assert shown and shown[0]["refs"]
    typed = next(i for i, r in enumerate(dlg.rows) if not r["refs"])
    assert dlg.table.item(typed, 8).text() == "typed"
    ls = UI.LineSourcesDialog(d)
    qtbot.addWidget(ls)
    assert ls.lower.count() == 2


def test_web_build_dec30(cfg, tmp_path, monkeypatch):
    from test_webqt import _run
    d = _labor_job(tmp_path, monkeypatch)
    p = str(tmp_path / "job.pdf")
    d.save(p)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
s = call("dlg_open", name="laborhours", path=%r)
t = [r for r in s["rows"] if r["kind"] == "table"][0]
btn = [c[8]["widget"] for c in t["rows"] if c[8].get("widget")][0]
s = call("dlg_set", id=btn["id"])
out["show"] = s.get("show")
e = call("estimate", path=%r)
out["notinc"] = e.get("not_included")
print(json.dumps(out))
""" % (p, p), tmp_path)
    assert got["show"]["page"] == 0 and got["show"]["rects"], got
    assert isinstance(got["notinc"], list), got


# ---- Dec 30: Bill Review also checks rates, missing items, and answers ----

def test_bill_review_rates_missing_and_questions(cfg):
    d = _job(cfg)
    EL.add(d, [EL.new_line("Gypsum board walls", 1000, "sf", mat=1.5),
               EL.new_line("Gypsum board ceilings", 400, "sf", mat=200),
               EL.new_line("Paint walls", 1000, "sf")])
    rates = billreview.rates(d)
    assert any(r["item"] == "Gypsum board ceilings" for r in rates), rates
    assert any(r["rule"] == "no_cost" for r in rates), rates
    miss = {m["item"] for m in billreview.missing(d)}
    assert {"Bollard", "Riprap"} <= miss, miss
    got = billreview.ask(d, "how much gypsum board?")
    assert [x["desc"] for x in got["lines"]] == [
        "Gypsum board walls", "Gypsum board ceilings"]
    assert "1,400 sf" in got["answer"] and "$81,500.00" in got["answer"]
    got = billreview.ask(d, "what are the biggest lines")
    assert got["lines"][0]["desc"] == "Gypsum board ceilings"
    got = billreview.ask(d, "what's not priced?")
    assert "Paint walls" in [x["desc"] for x in got["lines"]]
    got = billreview.ask(d, "allowances")
    assert [x["desc"] for x in got["lines"]] == ["Allowance - signage"]
    assert "No line in the bill" in billreview.ask(d, "elevator")["answer"]
    before = estimate_export.collect(d)
    billreview.ask(d, "concrete")
    billreview.rates(d)
    assert estimate_export.collect(d) == before          # suggestions only


def test_bill_review_window_new_tabs(cfg, qtbot):
    from app.estimating import sources_ui as UI
    d = _job(cfg)
    EL.add(d, [EL.new_line("Gypsum board walls", 1000, "sf", mat=1.5)])
    br = UI.BillReviewDialog(d)
    qtbot.addWidget(br)
    assert br.tabs.count() == 7
    assert br.find_missing()
    assert br.miss_t.rowCount() == len(br.missing)
    got = br.ask("gypsum")
    assert br.answer_t.rowCount() == 1 and "1 line(s)" in got["answer"]


def test_web_bill_review_ask(cfg, tmp_path):
    from test_webqt import _run
    d = _job(cfg)
    p = str(tmp_path / "job.pdf")
    d.save(p)
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
s = call("dlg_open", name="billreview", path=%r, tab=5)
kinds = [r["kind"] for r in s["rows"]]
box = [r for r in s["rows"] if r["kind"] == "text"][0]
call("dlg_set", id=box["id"], value="fire dampers")
ask = [r for r in s["rows"] if r["kind"] == "button" and r["text"] == "Ask"][0]
s = call("dlg_set", id=ask["id"])
print(json.dumps({"kinds": kinds, "labels": [r.get("text") for r in s["rows"]
                                             if r["kind"] == "label"]}))
""" % p, tmp_path)
    assert any("Fire dampers" in (t or "") or "1 line(s)" in (t or "")
               for t in got["labels"]), got
