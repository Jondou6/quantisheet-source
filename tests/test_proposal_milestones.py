"""Dec 23: payment milestones on a proposal, and alternates. Made-up data."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import assemblies, proposal                       # noqa: E402
from test_gui import win, qapp                              # noqa: E402,F401
from test_assembly_jobs import _job, WALL                       # noqa: E402
from test_proposal import COMP, _data, _own_settings       # noqa: E402,F401


def _m(*shares):
    return [{"label": f"Step {i}", "pct_or_amount": s,
             "trigger": f"When step {i} is done"}
            for i, s in enumerate(shares, 1)]


def _text(pdf):
    return "\n".join(pg.get_text() for pg in pdf)


def test_standard_schedule_prints_and_adds_up():
    d = _job()
    data = _data(d, milestones=proposal.STANDARD_MILESTONES)
    total = proposal.price(d, data)["total"]
    plan = proposal.milestone_plan(data["milestones"], total)
    assert plan["ok"] and "100%" in plan["message"]
    assert plan["sum"] == total
    assert round(sum(r["amount"] for r in plan["rows"]), 2) == total
    text = _text(proposal.make_pdf(d, data, COMP))
    assert "Payment Schedule" in text and "WHEN DUE" in text
    for m, r in zip(proposal.STANDARD_MILESTONES, plan["rows"]):
        assert m["label"] in text and m["trigger"] in text
        assert m["pct_or_amount"] in text
        assert proposal._money(r["amount"]) in text


def test_no_milestones_no_table():
    d = _job()
    assert proposal.milestone_plan([], 100)["ok"]
    assert "Payment Schedule" not in _text(
        proposal.make_pdf(d, _data(d), COMP))


@pytest.mark.parametrize("total", [100.01, 0.07, 99999.99, 1234567.89])
def test_thirds_split_to_the_cent(total):
    plan = proposal.milestone_plan(_m("33.33%", "33.33%", "33.34%"), total)
    assert plan["ok"]
    assert round(sum(r["amount"] for r in plan["rows"]), 2) == total


@pytest.mark.parametrize("shares, ok, said", [
    (("400", "$600.00"), True, "100%"),
    (("$250", "75%"), True, "100%"),
    (("10%", "40%", "40%"), False, "90%, not 100% of the contract (10% short)"),
    (("60%", "50%"), False, "(10% over)"),
    (("400", "500"), False, "($100.00 short)"),
    (("$1,000.01",), False, "($0.01 over)"),
    (("$250", "74.99%"), False, "short)"),
    (("100%", "soon"), False, "can't read 'soon'"),
    (("110%", "-10%"), False, "more than zero"),
    (("100%", ""), False, "Step 2"),
    (("nan%", "100%"), False, "Step 1"),
])
def test_validation(shares, ok, said):
    plan = proposal.milestone_plan(_m(*shares), 1000)
    assert plan["ok"] is ok and said in plan["message"]


def test_a_schedule_that_does_not_add_up_is_never_printed():
    d = _job()
    with pytest.raises(proposal.MilestoneError, match="90%"):
        proposal.make_pdf(d, _data(d, milestones=_m("50%", "40%")), COMP)


def test_fixed_amounts_are_caught_when_the_bid_changes():
    d = _job()
    data = _data(d)
    total = proposal.price(d, data)["total"]
    data["milestones"] = _m(f"{total:.2f}")
    proposal.make_pdf(d, data, COMP)
    data["profit"] = 12
    with pytest.raises(proposal.MilestoneError, match="short"):
        proposal.make_pdf(d, data, COMP)


def test_milestones_follow_the_location_adjusted_total(monkeypatch):
    d = _job()
    monkeypatch.setattr(proposal, "_location", lambda *a: [
        ("Base estimate", 1000.0), ("Location adjustment", 100.0),
        ("Grand total", 1100.0)])
    text = _text(proposal.make_pdf(d, _data(d, milestones=_m("50%", "50%")),
                                   COMP))
    assert text.count("$550.00") == 2


def test_long_schedule_keeps_its_heads_and_total_with_rows():
    d = _job()
    ms = _m(*["2%"] * 50)
    pdf = proposal.make_pdf(d, _data(d, milestones=ms), COMP)
    pages = [pg.get_text() for pg in pdf if "When step" in pg.get_text()]
    assert len(pages) > 1 and all("WHEN DUE" in t for t in pages)
    assert "Contract total" in pages[-1]
    assert _text(pdf).count("When step") == 50


def test_alternates_carry_the_markups_and_stay_out_of_the_total():
    d = _job()
    data = _data(d, alternates=[
        {"desc": "Upgrade to Level 5 finish", "cost": "1000", "on": True},
        {"desc": "Delete corner guards", "cost": "-200", "on": True},
        {"desc": "Not offered", "cost": "50", "on": False}])
    base = proposal.price(d, _data(d))["total"]
    assert proposal.price(d, data)["total"] == base
    text = _text(proposal.make_pdf(d, data, COMP))
    assert "Add $1,210.00" in text and "Deduct $242.00" in text  # 10% x 10%
    assert "Not offered" not in text


def test_dialog_tab_checks_as_you_type(win, monkeypatch):          # noqa: F811
    from PySide6.QtWidgets import QDialog, QMessageBox
    from app import annotate
    from app.proposal_ui import ProposalDialog
    v = win._view
    annotate.apply_op(v.doc, annotate.new_op("set_scale", 0, ppu=18,
                                             unit="ft"))
    annotate.apply_op(v.doc, annotate.new_op(
        "add_polyline", 0, pts=[[100, 100], [550, 100]],
        measure={"type": "length", "value": 25, "unit": "ft",
                 "group": WALL}))
    dlg = ProposalDialog(v.doc, win)
    assert dlg.milestone_values() == []
    dlg.standard_milestones()
    assert "Adds up to 100%" in dlg.mile_note.text()
    assert dlg.miles.item(0, 2).text().startswith("$")
    dlg.miles.item(3, 1).setText("5")                 # a bare 5 is 5%
    assert dlg.miles.item(3, 1).text() == "5%"
    assert "5% short" in dlg.mile_note.text()
    warned = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: warned.append(a[2])))
    dlg.accept()
    assert warned and "95%" in warned[0]
    assert dlg.result() != QDialog.Accepted
    assert dlg.tabs.currentIndex() == dlg.pay_tab
    dlg.miles.item(3, 1).setText("10%")
    dlg.accept()
    assert dlg.result() == QDialog.Accepted
    assert [m["pct_or_amount"] for m in dlg.result_data["milestones"]] == \
        ["10%", "40%", "40%", "10%"]
    v.dirty = False
