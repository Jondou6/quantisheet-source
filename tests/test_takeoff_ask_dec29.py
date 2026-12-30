"""AI Takeoff asks and double-checks (Dec 29 2026, gaps 8, 13, 14, 15 of
the auto takeoff comparison):

8.  the plan before anything is drawn, questions about unsure spaces
    while it draws (name it, keep, skip, add / skip all the rest), each
    sheet's kind of takeoff its own Undo step, Undo This Run, and never
    drawing over the person's own takeoff;
13. sheets nothing was taken from, and tag counts that differ between
    disciplines;
14. a second, independent pass and the list of disagreements (Review
    Queue, RFI findings, Excel);
15. measuring rules the person can see and change, written on every
    line and in the Measurement Audit.
All drawings here are made up."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import (aitakeoff as ait, annotate, audit, measure_rules as mr,  # noqa: E402,E501
                 practice, sheet_check, takeoff_ask as ta, two_pass as tp)
from test_gui import win, qapp  # noqa: E402,F401
from test_v3_rerun import SQ, _poly, _line, _count, _shift  # noqa: E402
from test_aitakeoff_phase2 import plumbing_set, sheet, put  # noqa: E402


def _doc():
    d = fitz.open()
    d.new_page(width=800, height=600)
    return d


def _mine(d, kind, **pl):
    """A person's own measurement on page 0."""
    annotate.apply_op(d, annotate.new_op(kind, 0, **pl))


def _res(marks, review=None):
    return {"scales": [], "marks": [(p, k, dict(pl, measure=dict(
        pl["measure"]))) for p, k, pl in marks], "assemblies": {},
        "review": list(review or []), "problems": [], "sheets": {},
        "quantities": []}


# ---- 15: measuring rules ------------------------------------------------------
def test_rules_are_stamped_on_marks_and_lines():
    res = _res([_poly(SQ, "OFFICE 101"), _line([0, 0], [100, 0])])
    res["quantities"] = [{"engine": "pipe drops", "name": "2\" CW drops",
                          "qty": 14, "unit": "LF"},
                         {"engine": "civil", "name": "Manhole", "qty": 2,
                          "unit": "ea"}]
    assert mr.stamp(res) == 4
    rules = [pl["measure"]["rule"] for _p, _k, pl in res["marks"]]
    assert rules[0].startswith("Room areas: traced to the inside faces")
    assert rules[1].startswith("Wall lengths: on the wall's centreline")
    assert res["quantities"][0]["rule"].startswith("Pipe drops")
    assert res["quantities"][1]["rule"].startswith("Manholes and structures")
    titles = [t for t, _w in res["rules"]]
    assert "Room areas" in titles and "Footing concrete" not in titles
    assert any("Measured by these rules" in x for x in mr.summary_lines(res))


def test_a_rule_with_a_switch_changes_the_setting_and_its_words():
    from app import settings
    was = settings.get("rooms_use_tag_area", True)
    try:
        assert "always" in mr.set_choice("room_area", False)
        assert settings.get("rooms_use_tag_area") is False
        assert mr.set_choice("pipe_drop", 5) == "5 ft per drop"
        assert settings.get("pipe_drop_ft") == 5.0
        with pytest.raises(ValueError):
            mr.set_choice("pipe_drop", 40)
        with pytest.raises(ValueError):
            mr.set_choice("wall_length", 1)
    finally:
        settings.set("rooms_use_tag_area", was)
        settings.set("pipe_drop_ft", 7.0)


def test_the_rule_is_in_the_measurement_audit():
    d = _doc()
    res = _res([_poly(SQ, "OFFICE 101")])
    mr.stamp(res)
    p, k, pl = res["marks"][0]
    annotate.apply_op(d, annotate.new_op(k, p, **pl))
    rows = audit.trail(d)
    assert rows and rows[0]["rule"].startswith("Room areas:")


# ---- 8: never over your own takeoff -----------------------------------------
def test_ai_marks_on_your_own_takeoff_are_held_back():
    d = _doc()
    _mine(d, "add_polygon", pts=SQ, label="MY OFFICE",
          measure={"type": "area", "value": 100, "unit": "sq ft",
                   "group": "MY OFFICE"})
    _mine(d, "add_line", pts=[[200, 400], [500, 400]],
          measure={"type": "length", "value": 30, "unit": "ft",
                   "group": "My wall"})
    _mine(d, "add_count", pt=[600, 100], n=1,
          measure={"type": "count", "value": 1, "unit": "ea",
                   "group": "My doors"})
    over = _poly(_shift(SQ, 40, 0), "OFFICE 101")        # 60% on mine
    along = _line([220, 402], [480, 402])               # along my wall
    near = _count([603, 101], "Doors")
    away = [_poly(_shift(SQ, 400, 300), "OFFICE 102"),
            _line([200, 100], [400, 100]), _count([700, 500], "Doors")]
    kept, held = ta.guard_own(d, [over, along, near] + away)
    assert kept == away
    assert {h["over"] for h in held} == {"MY OFFICE", "My wall", "My doors"}
    assert "land on your own takeoff" in ta.held_text(held)


# ---- 8: the plan and the questions --------------------------------------------
def _run_marks():
    return [_poly(SQ, "OFFICE 101", review=False),
            _poly(_shift(SQ, 200, 0), "Room", 90.0, review=False),
            _poly(_shift(SQ, 400, 0), "STORAGE 103", 80.0, review=True),
            _line([100, 400], [300, 400]), _count([600, 500], "Doors"),
            _count([650, 500], "Doors")]


def test_the_plan_lists_what_was_found_by_sheet_and_kind():
    rows = [{"page": 0, "number": "A-101"}]
    steps = ta.plan(_run_marks(), rows)
    kinds = [s["kind"] for s in steps]
    assert kinds == ["rooms", "unnamed rooms", "walls", "symbols"]
    rooms = steps[0]
    assert rooms["sheet"] == "A-101" and rooms["n"] == 2
    assert rooms["unsure"] == 1 and "STORAGE 103" in rooms["what"]
    assert steps[1]["what"].startswith("1 room with no name")
    assert steps[3]["qty"] == 2 and steps[3]["what"].startswith("2 counts")


def test_questions_least_sure_first_and_answers():
    steps = ta.plan(_run_marks())
    qs = ta.questions(steps)
    assert [q["group"] for q in qs] == ["STORAGE 103", "Room"]
    ta.answer(qs[1], "name", "COPY 102")
    assert qs[1]["mark"][2]["measure"]["group"] == "COPY 102"
    assert qs[1]["mark"][2]["label"].startswith("COPY 102: ")
    with pytest.raises(ValueError):
        ta.answer(qs[0], "name", "  ")
    assert ta.answer_rest(qs, "skip") == 1
    chosen = {s["key"] for s in steps if s["kind"] != "symbols"}
    todo = ta.draw_list(steps, chosen, qs)
    assert [lab.split(" on ")[0] for lab, _m in todo] == [
        "AI Takeoff: rooms", "AI Takeoff: unnamed rooms",
        "AI Takeoff: walls"]
    assert len(todo[0][1]) == 1                # STORAGE 103 skipped


@pytest.fixture
def dlg(win, monkeypatch):
    monkeypatch.setattr(ait, "summary_text", lambda *a, **k: "summary")
    d = win.ai_takeoff(show=False)
    return d


def test_window_draws_step_by_step_and_asks(dlg, win, qapp):
    doc = win._view.doc
    seen = {}

    def plan(steps, held):
        seen["steps"] = [s["kind"] for s in steps]
        return {s["key"] for s in steps}
    dlg.confirm_plan = plan
    dlg.show()
    qapp.processEvents()
    h = win._view.history
    start = h.pos
    dlg._apply([], _res(_run_marks()))
    assert seen["steps"] == ["rooms", "unnamed rooms", "walls", "symbols"]
    # rooms are drawn, then it waits: STORAGE 103 isn't sure
    assert dlg.ask_panel.isVisible()
    assert "STORAGE 103" in dlg.ask_panel.text.text()
    dlg.answer("skip")
    # next: the unnamed room, drawn as its own step
    assert "Room" in dlg.ask_panel.text.text()
    dlg.answer("name", "COPY 102")
    assert not dlg.ask_panel.isVisible()
    groups = sorted(it["group"] for it in annotate.takeoff_items(doc)
                    if it["type"] == "area")
    assert groups == ["COPY 102", "OFFICE 101"]
    labels = [e.label for e in h.stack[start + 1:h.pos + 1]]
    assert any("rooms on page 1" in x for x in labels)
    assert any("skipped STORAGE 103" in x for x in labels)
    assert any("walls on page 1" in x for x in labels)
    assert "Spaces asked about" in dlg.summary.toPlainText()
    # one button takes the whole run off again
    n = h.pos - start
    assert dlg.undo_run() == n and h.pos == start
    assert not annotate.takeoff_items(doc)
    dlg.hide()


def test_drawing_nothing_leaves_the_drawing_alone(dlg, win):
    doc = win._view.doc
    dlg.confirm_plan = lambda steps, held: None
    assert dlg._apply([], _res(_run_marks())) is None
    assert not annotate.takeoff_items(doc)


def test_undo_run_refused_after_another_edit(dlg, win):
    dlg._apply([], _res([_poly(SQ, "OFFICE 101", review=False)]))
    win._view.apply_marks([(0, "add_count", {
        "pt": [700, 500], "n": 1, "measure": {
            "type": "count", "value": 1, "unit": "ea", "group": "Mine"}})])
    assert dlg.undo_run() == 0
    assert "changed since" in dlg.status.text()


# ---- 13: sheets and counts across disciplines --------------------------------
def test_a_plan_sheet_nothing_was_taken_from_is_flagged():
    rows = [{"page": 0, "number": "E-101", "title": "LIGHTING PLAN",
             "discipline": "electrical", "kind": "plan",
             "engines": ["devices"], "wanted": ["devices"], "note": ""},
            {"page": 1, "number": "E-102", "title": "MEZZANINE LIGHTING "
             "PLAN", "discipline": "electrical", "kind": "plan",
             "engines": ["devices"], "wanted": ["devices"], "note": ""},
            {"page": 2, "number": "A-501", "title": "DETAILS",
             "discipline": "architectural", "kind": "detail",
             "engines": [], "wanted": [], "note": "detail"},
            {"page": 3, "number": "M-101", "title": "HVAC PLAN",
             "discipline": "mechanical", "kind": "plan", "engines": [],
             "wanted": ["ducts"], "scale": None,
             "note": "no scale found - set it, then run again"}]
    res = _res([_count([10, 10], "F3")])
    miss = sheet_check.untouched(rows, res)
    assert [m["sheet"] for m in miss] == ["E-102", "M-101"]
    assert miss[0]["level"] == "warn" and "mezzanine" in miss[0]["why"]
    assert miss[1]["level"] == "info" and "no scale" in miss[1]["why"]
    lines = sheet_check.report(rows, res, None, cross=[])
    assert any(x.startswith("Sheets nothing was taken from (1)")
               for x in lines)


def test_tags_counted_on_two_disciplines_that_disagree():
    d = plumbing_set()                     # P-1 x2, P-2 x2, P-3 x1 on P-101
    a = sheet(d, "A-101", "FLOOR PLAN")
    for x in (200, 300, 400):
        put(a, x, 300, "P-1")              # the architect tagged three
    rows = []
    for i, (num, title) in enumerate((("P-101", "PLUMBING PLAN"),
                                      ("P-301", "PLUMBING SCHEDULES"),
                                      ("A-101", "FLOOR PLAN"))):
        rows.append({"page": i, "number": num, "title": title,
                     "discipline": ait.discipline(num, title),
                     "kind": "detail" if "SCHED" in title else "plan",
                     "raster": False})
    res = {"schedules": {"lines": [
        {"kind": "plumbing fixtures", "key": "P-1",
         "name": "P-1 WALL HUNG LAVATORY", "qty": 2},
        {"kind": "plumbing fixtures", "key": "P-2",
         "name": "P-2 WATER CLOSET", "qty": 2}]}}
    out = sheet_check.cross_counts(d, rows, res)
    assert [c["key"] for c in out] == ["P-1"]
    c = out[0]
    assert c["by"]["plumbing"][0] == 2 and c["by"]["architectural"][0] == 3
    assert "tagged twice" in c["why"] and "counted 2" in c["why"]


# ---- 14: two passes -------------------------------------------------------------
def test_compare_lists_disagreements_and_agreements():
    a = _res([_poly(SQ, "OFFICE 101", 100.0),
              _poly(_shift(SQ, 200, 0), "OFFICE 102", 100.0),
              _poly(_shift(SQ, 400, 0), "OFFICE 103", 100.0)])
    a["schedules"] = {"lines": [
        {"name": "P-1 LAV", "page": 0,
         "basis": "3 tag(s) on the plans, schedule QTY 2"},
        {"name": "P-2 WC", "page": 0,
         "basis": "2 tag(s) on the plans, schedule QTY 2"}]}
    a["checks"] = [{"name": "Interior wall length", "a": 300, "b": 200,
                    "unit": "LF", "ok": False, "a_from": "wall tags",
                    "b_from": "room perimeters"}]
    b = _res([_poly(_shift(SQ, 1, 1), "OFFICE 101", 102.0),     # agrees
              _poly(_shift(SQ, 200, 0), "OFFICE 102", 80.0),    # differs
              _poly(_shift(SQ, 400, 300), "Room", 60.0)])       # only B
    cmp_ = tp.compare(a, b, sheets={0: "A-101"})
    assert cmp_["agree"] == 2                 # OFFICE 101 and P-2
    kinds = sorted(x["kind"] for x in cmp_["differ"])
    assert kinds == ["check", "count", "room", "room", "room"]
    q = {x["item"]: x for x in cmp_["differ"]}
    assert q["OFFICE 102"]["b"] == 80.0 and "Which is right" in \
        q["OFFICE 102"]["question"]
    assert "found no room there" in q["OFFICE 103"]["question"]
    assert "first pass didn't take off" in q["Room"]["question"]
    assert q["P-1 LAV"]["a"] == 3 and q["P-1 LAV"]["b"] == 2
    # each value says the sheet and its text it came from
    assert q["OFFICE 102"]["quote"] == 'A-101: "OFFICE 102: 100 sq ft"'
    assert "schedule QTY 2" in q["P-1 LAV"]["quote"]
    # into the Review Queue once (adding only: an accepted line is never
    # changed or blanked by the check), and as RFI findings
    a["quantities"] = [{"name": "OFFICE 102", "qty": 100, "unit": "SF",
                        "status": "accepted", "page": 0}]
    import copy
    kept = copy.deepcopy(a["quantities"])
    assert tp.to_review(a, cmp_["differ"]) == 5
    assert a["quantities"] == kept
    assert tp.to_review(a, cmp_["differ"]) == 0
    f = tp.rfi_findings(cmp_["differ"])
    assert f[0]["source"] == "check" and f[0]["question"]


def test_second_pass_traces_the_practice_plan_from_its_picture(tmp_path):
    d = fitz.open()
    practice.floor_plan(d)
    practice.mep_plan(d)                   # legend devices on P-101
    rows = ait.plan_set(d)
    res = ait.run(d, rows)
    pic = tp.picture_copy(d, [0])
    assert not pic[0].get_drawings() and pic[0].get_images()
    assert "LOBBY" in pic[0].get_text()
    res_b = tp.second_pass(d, rows)
    assert res_b["device_pass"] == "vector shapes and tags only"
    cmp_ = tp.compare(res, res_b)
    assert cmp_["agree"] >= 5, cmp_
    # the practice sheet's symbols are found only by their pictures: no
    # second count, said once, not listed as disagreements
    assert cmp_["one_way"] == 2 and not cmp_["differ"]
    assert "counted only one way" in tp.summary_lines(cmp_)[1]
    path = tp.write_xlsx(str(tmp_path / "two.xlsx"), cmp_)
    assert os.path.getsize(path) > 0
