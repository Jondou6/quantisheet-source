"""Markups that show their cost (plan item 18, step 2): select takeoff and
the status bar gives its cost and bid price, the same numbers a change
order from that selection starts with. A made-up job."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, assemblies, markup_cost, money, proposal  # noqa: E402
from app import settings                                           # noqa: E402
from test_billing import DOOR, _takeoff_job                        # noqa: E402
from test_gui import ANSWERS, win, qapp                    # noqa: E402,F401


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _doors(d):
    return [it for it in annotate.takeoff_items(d) if it["group"] == DOOR]


def test_one_measurement_shows_its_cost_and_bid_price():
    d = _takeoff_job()
    data = proposal.read(d)
    data.update(overhead=10, profit=5)
    proposal.write(d, data)
    ref = _doors(d)[0]["ref"]
    got = markup_cost.selection_cost(d, [ref])
    cost = float(money.price_markups(d, [ref])[0])
    assert got["count"] == 1 and got["cost"] == pytest.approx(cost)
    assert got["markup_pct"] == pytest.approx(15.5)
    assert got["price"] == pytest.approx(cost * 1.155, abs=0.01)
    assert got["text"].startswith("1 measurement: $")
    assert "at bid price" in got["text"] and not got["unpriced"]


def test_several_add_up_and_unpriced_ones_are_counted():
    d = _takeoff_job()
    annotate.apply_op(d, annotate.new_op(
        "add_count", 0, pt=[300, 900], n=1,
        measure={"type": "count", "value": 1, "unit": "ea",
                 "group": "Example thing nobody priced"}))
    refs = [it["ref"] for it in annotate.takeoff_items(d)]
    got = markup_cost.selection_cost(d, refs)
    assert got["count"] == 4 and got["unpriced"] == 1
    assert got["cost"] == pytest.approx(
        float(assemblies.rollup(d, added=False)[1]["total"]), abs=0.01)
    assert "(1 not priced)" in got["text"]
    odd = [it["ref"] for it in annotate.takeoff_items(d)
           if it["group"].startswith("Example")]
    only = markup_cost.selection_cost(d, odd)
    assert only["unpriced"] == 1 and "not priced yet" in only["text"]


def test_nothing_selected_or_not_takeoff_shows_nothing():
    d = _takeoff_job()
    assert markup_cost.selection_cost(d, []) is None
    assert markup_cost.selection_cost(d, ["no-such-ref"]) is None


def test_status_bar_follows_the_selection_and_makes_the_change_order(
        qapp, win, tmp_path, monkeypatch):
    d = _takeoff_job()
    path = str(tmp_path / "j.pdf")
    d.save(path)
    win.open_path(path)
    v = win._view
    chip = win.cost_chip
    chip.watch()
    assert chip.refresh() is None and chip.isHidden()
    door = _doors(v.doc)[0]
    v.selected = {"ref": door["ref"], "rect": door["rect"],
                  "type": "Polygon"}             # as the viewer sets it
    info = chip.refresh()
    assert info and not chip.isHidden() and chip.text() == info["text"]
    called = []
    monkeypatch.setattr(win, "change_from_markup",
                        lambda: called.append(1) or True)
    chip.click()
    assert called == [1]
    v.selected = None
    assert chip.refresh() is None and chip.isHidden()
