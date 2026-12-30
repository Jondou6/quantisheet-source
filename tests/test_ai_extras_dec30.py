"""AI Takeoff extras (gap 8, Dec 30): questions on or off, a rehearsal
run that draws nothing, and a possible cost on each open question."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import aitakeoff as ait, annotate, qcost, two_pass  # noqa: E402
from test_gui import win, qapp  # noqa: E402,F401
from test_takeoff_ask_dec29 import _res, _run_marks  # noqa: E402


@pytest.fixture
def dlg(win, monkeypatch):
    monkeypatch.setattr(ait, "summary_text", lambda *a, **k: "summary")
    d = win.ai_takeoff(show=False)
    d.confirm_plan = lambda steps, held: {s["key"] for s in steps}
    return d


def test_rehearsal_draws_nothing_and_says_what_a_run_would_add(dlg, win):
    doc = win._view.doc
    dlg.rehearse_box.setChecked(True)
    start = win._view.history.pos
    got = dlg._apply([], _res(_run_marks()))
    assert got["rehearsal"]
    assert not annotate.takeoff_items(doc)
    assert win._view.history.pos == start
    text = dlg.summary.toPlainText()
    assert text.startswith("Rehearsal - nothing was drawn")
    assert "no AI language model" in text
    assert "A run would add 6 measurement(s) in 4 step(s)" in text
    assert "It would ask about 2 space(s)" in text
    dlg.rehearse_box.setChecked(False)


def test_questions_off_is_kept_and_draws_without_asking(dlg, win, qapp):
    from app import settings
    dlg.ask_box.setChecked(False)
    assert settings.get("ai_ask_questions") is False
    assert win.ai_takeoff(show=False).ask_unsure is False
    dlg.show()
    qapp.processEvents()
    dlg._apply([], _res(_run_marks()))
    assert not dlg.ask_panel.isVisible()
    groups = sorted(it["group"] for it in annotate.takeoff_items(
        win._view.doc) if it["type"] == "area")
    assert groups == ["OFFICE 101", "Room", "STORAGE 103"]
    dlg.ask_box.setChecked(True)
    assert settings.get("ai_ask_questions") is True
    dlg.hide()


def test_costs_from_the_estimates_rates(monkeypatch):
    monkeypatch.setattr(qcost, "rates", lambda doc: {"Room": (12.5, "sf")})
    qs = [{"group": "Room", "value": 100}, {"group": "Nothing", "value": 50}]
    assert qcost.price_questions(None, qs) == 1
    assert qs[0]["cost"] == pytest.approx(1250) and "cost" not in qs[1]
    assert qcost.cost_text(1250) == "possible cost $1,250"
    diffs = [{"item": "Room", "a": 100, "b": 80, "question": "Q?",
              "quote": "", "sheet": "A-101", "page": 0, "unit": "sf"}]
    assert qcost.price_differ(None, diffs) == 1
    assert diffs[0]["cost"] == pytest.approx(250)
    lines = two_pass.summary_lines({"agree": 1, "differ": diffs})
    assert any("possible cost $250" in x for x in lines)
    res = {"review": []}
    two_pass.to_review(res, diffs)
    assert "possible cost $250" in res["review"][0]["why"]


def test_rates_come_from_the_rollup(monkeypatch):
    from app import assemblies
    monkeypatch.setattr(assemblies, "rollup", lambda doc, **k: (
        [{"name": "Carpet", "quantity": 200, "unit": "sf", "total": 900},
         {"name": "Free", "quantity": 10, "unit": "ea", "total": 0}], {}, []))
    assert qcost.rates(None) == {"Carpet": (4.5, "sf")}


def test_the_question_shows_its_cost(dlg, win, qapp, monkeypatch):
    monkeypatch.setattr(qcost, "rates", lambda doc: {"STORAGE 103": (10.0,
                                                                     "sf")})
    dlg.show()
    qapp.processEvents()
    dlg._apply([], _res(_run_marks()))
    assert "possible cost $" in dlg.ask_panel.text.text()
    dlg.answer("keep")
    dlg.answer("keep")
    dlg.hide()
