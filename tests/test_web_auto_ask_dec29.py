"""AI Takeoff's plan, questions, steps, second pass and measuring rules in
the iPhone, iPad and Android apps (Dec 29 2026; app/webapi_auto_ask.py,
web_app/web-auto.js), through the same one entry the page uses, on the
made-up set of test_web_auto.py."""
import os

import pytest

from test_web_auto import Job, _tool, ROOT  # noqa: E402

pytest.importorskip("fitz")


def test_plan_first_then_draw_in_steps_and_take_one_off(tmp_path):
    j = Job(tmp_path, scale=False)
    j.call("auto_ai_read")
    before = j.items()
    got = j.call("auto_ai_plan", pages=[0, 1, 2, 3])
    assert j.items() == before                    # nothing written yet
    kinds = {r["kind"] for r in got["plan"]}
    assert {"rooms", "symbols", "lines"} <= kinds, got["plan"]
    for q in got["questions"]:
        assert q["img"] and q["outline"] and q["why"]
    rooms = next(r for r in got["plan"] if r["kind"] == "rooms")
    chosen = [r["key"] for r in got["plan"] if r["kind"] != "lines"]
    answers = [{"i": q["i"], "answer": "skip"} for q in got["questions"]]
    drawn = j.write("auto_ai_draw", chosen=chosen, answers=answers)
    assert drawn["added"] > 0 and len(drawn["steps"]) == len(chosen)
    assert "Measured by these rules" in drawn["summary"]
    groups = {i[2] for i in j.items()}
    assert '2" CW' not in groups                  # lines left unticked
    assert "OFFICE" in groups
    rules = {r["rule"] for r in j.audit() if r["group"] == "OFFICE"}
    assert any(x.startswith("Room areas:") for x in rules)
    # one step off again
    step = next(s for s in drawn["steps"] if s["key"] == rooms["key"])
    off = j.write("auto_ai_undo_step", key=step["key"])
    assert off["removed"] == step["n"]
    assert "OFFICE" not in {i[2] for i in j.items()}
    assert "isn't on the drawing" in j.fails("auto_ai_undo_step", out=j.out,
                                             key=step["key"])


def test_second_pass_and_rules_on_the_phone(tmp_path):
    j = Job(tmp_path, scale=False)
    j.call("auto_ai_read")
    j.call("auto_ai_plan", pages=[0, 1, 2, 3])
    j.write("auto_ai_draw")
    s2 = j.call("auto_ai_second")
    assert s2["agree"] >= 1 and isinstance(s2["differ"], list)
    assert s2["lines"][0].startswith("Second pass:")
    rules = j.call("auto_ai_rules")["rules"]
    room = next(r for r in rules if r["id"] == "room_area")
    assert len(room["choices"]) == 2 and room["current"] is True
    from app import settings
    try:
        got = j.call("auto_ai_rule_set", rule="room_area", value=False)
        assert "always" in got["text"]
    finally:
        settings.set("rooms_use_tag_area", True)


def test_the_store_app_ships_the_new_modules_and_page_calls(monkeypatch):
    monkeypatch.setenv("QS_WEB_TARGET", "store")
    mods = _tool().web_modules()
    for m in ("app.webapi_auto_ask", "app.takeoff_ask", "app.sheet_check",
              "app.two_pass", "app.measure_rules"):
        assert m in mods, m
    monkeypatch.delenv("QS_WEB_TARGET", raising=False)
    mods = _tool().web_modules()
    for m in ("app.webapi_auto_ask", "app.two_pass"):
        assert m not in mods, m
    with open(os.path.join(ROOT, "web_app", "web-auto.js"),
              encoding="utf-8") as f:
        js = f.read()
    for call in ("auto_ai_plan", "auto_ai_draw", "auto_ai_undo_step",
                 "auto_ai_second", "auto_ai_rules", "auto_ai_rule_set"):
        assert '"' + call + '"' in js, call
