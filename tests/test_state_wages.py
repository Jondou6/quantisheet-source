"""Add My State: labor rates for a state the starter book doesn't price,
from BLS wages. The wages here are made up; the BLS service is never
called."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import (assemblies, costbook, pricedb, settings,  # noqa: E402
                 statewages)

BOOK = "QuantiSheet Starter 2026"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(assemblies, "LIBRARY_PATH",
                        str(tmp_path / "assemblies.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    # the starter book as it was before it priced every state (Dec 12):
    # these tests add a state it doesn't have
    import json
    src = os.path.join(costbook.SHIPPED, BOOK + ".json")
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    keep = {"Florida", "Georgia", "New Jersey", "North Carolina",
            "Pennsylvania", "South Carolina", "Tennessee", "Virginia",
            "national"}
    for k in ("rates", "index", "materials_index"):
        if isinstance(data.get(k), dict):
            data[k] = {n: v for n, v in data[k].items() if n in keep}
    if isinstance(data.get("regions"), dict):
        data["regions"] = {n: v for n, v in data["regions"].items()
                           if n in keep}
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / (BOOK + ".json")).write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(costbook, "SHIPPED", str(shipped))


def fake_post(level=0.9, drop=(), odd=None, calls=None):
    """A stand-in for the BLS request: US median $30 for every trade,
    the state's at `level` x that; `drop` SOCs unpublished for the state,
    `odd` {soc: wage}."""
    def post(ids):
        if calls is not None:
            calls.append(list(ids))
        assert len(ids) <= 25
        series = []
        for i in ids:
            soc = i[-8:-2]
            if i.startswith("OEUN"):
                v = "30.00"
            elif soc in drop:
                v = "-"
            elif odd and soc in odd:
                v = str(odd[soc])
            else:
                v = f"{30 * level:.2f}"
            series.append({"seriesID": i, "data": [
                {"year": "2025", "period": "A01", "value": v}]})
        return statewages.parse({"status": "REQUEST_SUCCEEDED",
                                 "Results": {"series": series}})
    return post


def test_series_ids_and_states():
    assert statewages.series_id("472031", "Texas") == \
        "OEUS480000000000047203108"
    assert statewages.series_id("472031") == "OEUN000000000000047203108"
    assert len(statewages.series_id("472031", "Ohio")) == 25
    assert len(statewages.FIPS) == 51
    assert statewages.state_name("tx") == "Texas"
    assert statewages.state_name("ohio") == "Ohio"
    assert statewages.state_name("Narnia") is None


def test_every_trade_in_the_starter_book_has_an_occupation():
    costbook.install_shipped()
    b = costbook.find(BOOK)
    assert set(b.rates["national"]) <= set(statewages.SOC)
    assert "Texas" in statewages.missing_states(b)
    assert "Florida" not in statewages.missing_states(b)


def test_rates_scale_from_the_national_ones():
    costbook.install_shipped()
    b = costbook.find(BOOK)
    calls = []
    region = statewages.build(b, statewages.fetch(
        "TX", post=fake_post(0.9, calls=calls)))
    assert len(calls) == 3                     # 74 series, 25 a request
    nat = b.rates["national"]
    assert region["state"] == "Texas"
    assert region["rates"]["Carpenter"] == pytest.approx(
        nat["Carpenter"] * 0.9, abs=0.01)
    assert set(region["rates"]) == set(nat)
    assert region["info"]["wage_level_vs_us"] == 0.9
    assert region["info"]["flags"] == []
    assert "May 2025" in region["info"]["source"]
    assert "Texas" not in b.rates              # build saves nothing


def test_unpublished_and_small_sample_trades_are_flagged():
    costbook.install_shipped()
    b = costbook.find(BOOK)
    post = fake_post(0.9, drop={"472072"}, odd={"472082": 60.0})
    region = statewages.build(b, statewages.fetch("Ohio", post=post))
    nat = b.rates["national"]
    flags = region["info"]["flags"]
    assert "Pile Driver estimated (not published for the state)" in flags
    assert region["rates"]["Pile Driver"] == pytest.approx(
        nat["Pile Driver"] * 0.9, abs=0.01)
    assert "Taper blended (small BLS sample)" in flags
    assert region["rates"]["Taper"] == pytest.approx(
        nat["Taper"] * (2.0 + 0.9) / 2, abs=0.01)
    assert len(flags) == 2


def test_add_state_saves_and_prices_the_region():
    costbook.install_shipped()
    b = costbook.find(BOOK)
    region = statewages.add_state(b, "Texas", post=fake_post(0.8))
    b2 = costbook.find(BOOK)
    assert "Texas" in b2.region_names()
    assert b2.resolve_region("TX") == "Texas"
    assert b2.labor_rates("Texas", b2.effective)["Electrician"] == \
        region["rates"]["Electrician"]
    assert b2.index["Texas"] == 1.0            # materials at national
    assert "Texas" in statewages.summary(region)
    assert "Texas" not in statewages.missing_states(b2)
    # the eight shipped states are untouched
    assert b2.rates["Florida"] == costbook.load(os.path.join(
        costbook.SHIPPED, BOOK + ".json")).rates["Florida"]


def test_added_state_survives_a_newer_starter_book():
    costbook.install_shipped()
    statewages.add_state(costbook.find(BOOK), "Texas", post=fake_post(0.8))
    # adding a state is not an "edit": a newer shipped version still lands
    marks = pricedb.meta("shipped")
    marks[BOOK + ".json"]["version"] = "old"
    pricedb.set_meta("shipped", marks)
    assert costbook.install_shipped() == [BOOK + ".json"]
    b = costbook.find(BOOK)
    assert "Texas" in b.rates
    assert b.rates["Texas"]["Carpenter"] == pytest.approx(
        b.rates["national"]["Carpenter"] * 0.8, abs=0.01)
    # and the book still counts as unedited afterwards
    marks = pricedb.meta("shipped")
    assert marks[BOOK + ".json"]["hash"] == pricedb.content_hash(
        pricedb.load_book(BOOK))


def test_your_own_price_edits_still_block_the_update():
    costbook.install_shipped()
    b = costbook.find(BOOK)
    b.set("A-03-SOG-4.4", "cy", material=999)
    costbook.save(b)
    statewages.add_state(costbook.find(BOOK), "Ohio", post=fake_post(1.1))
    marks = pricedb.meta("shipped")
    marks[BOOK + ".json"]["version"] = "old"
    pricedb.set_meta("shipped", marks)
    assert costbook.install_shipped() == []
    b = costbook.find(BOOK)
    assert b.get("A-03-SOG-4.4")["material"] == 999 and "Ohio" in b.rates


def test_failures_say_so_and_change_nothing():
    costbook.install_shipped()
    b = costbook.find(BOOK)

    def down(ids):
        raise OSError("no route to host")
    with pytest.raises(statewages.WageError, match="internet"):
        statewages.add_state(b, "Texas", post=down)
    with pytest.raises(statewages.WageError, match="50 states"):
        statewages.fetch("Narnia", post=fake_post())
    with pytest.raises(statewages.WageError, match="didn't answer"):
        statewages.parse({"status": "REQUEST_NOT_PROCESSED",
                          "message": ["daily threshold reached"]})
    with pytest.raises(statewages.WageError, match="No wages"):
        statewages.fetch("Texas", post=lambda ids: {})
    assert "Texas" not in costbook.find(BOOK).rates


def test_dialog_adds_the_state(qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QWidget
    from app import statewages_ui
    said = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a: said.append(a[2]))
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a: said.append("WARN " + a[2]))
    costbook.install_shipped()
    w = QWidget()
    qtbot.addWidget(w)
    r = statewages_ui.add_state(w, costbook.find(BOOK), state="Ohio",
                                post=fake_post(1.05))
    assert r["state"] == "Ohio" and "105%" in said[-1]

    def down(ids):
        raise OSError("offline")
    assert statewages_ui.add_state(w, costbook.find(BOOK), state="Texas",
                                   post=down) is None
    assert said[-1].startswith("WARN") and "nothing was changed" in said[-1]
