"""Sub quote gaps against our takeoff (Dec 1, Jon: "electrical quote
excludes fire alarm"). Made-up bidders, items and costs only."""
from decimal import Decimal

import pytest

from app.estimating import bidday, subgaps


def _items():
    def it(name, qty, unit, code="", uc="0"):
        return {"name": name, "qty": qty, "unit": unit, "code": code,
                "division": code[:2], "unit_cost": Decimal(uc)}
    return [it("Smoke Detector", 14, "ea", "283100", "100"),
            it("Horn/Strobe", 9, "ea", "283100", "50"),
            it("Pull Station", 3, "ea", "283100"),
            it("Duplex Receptacle", 42, "ea", "262726", "20"),
            it("Light Fixture Type A", 30, "ea", "265100", "150"),
            it("Batt Insulation", 2000, "sq ft", "072100", "1"),
            it("Bond Beam", 120, "ft", "042200", "10"),
            it("Data Outlet", 25, "ea", "", "40")]


def _sheet(bidders):
    scope = [{"id": "1", "desc": "Duplex Receptacle", "unit": "ea",
              "qty": "42", "group": {"name": "Duplex Receptacle"}},
             {"id": "2", "desc": "Light Fixture Type A", "unit": "ea",
              "qty": "30", "group": {"name": "Light Fixture Type A"}},
             {"id": "3", "desc": "Panelboards", "unit": "ls", "qty": ""}]
    return {"package": "Electrical", "scope": scope, "bidders": bidders}


@pytest.fixture
def board(monkeypatch):
    held = {}
    monkeypatch.setattr(bidday, "load", lambda doc, p: held.get(p))
    return held


def test_the_electrical_quote_that_excludes_fire_alarm(board):
    board["Electrical"] = _sheet([{
        "name": "Sparky Electric", "prices": {"1": "900.00", "2": "5000.00"},
        "excluded": [], "exclusions": ["Fire alarm system by others"],
        "inclusions": []}])
    found = subgaps.gaps(None, "Electrical", _items())
    assert len(found) == 1
    f = found[0]
    assert f["kind"] == subgaps.EXCLUDED and f["about"] == "fire alarm"
    assert [i["name"] for i in f["items"]] == \
        ["Smoke Detector", "Horn/Strobe", "Pull Station"]
    # 14 x 100 + 9 x 50; the pull stations aren't priced
    assert f["cost"] == Decimal("1850.00") and not f["cost_all"]
    assert subgaps.text(f) == (
        "Sparky Electric excludes fire alarm - your takeoff has Smoke "
        "Detector 14 EA, Horn/Strobe 9 EA, Pull Station 3 EA; about "
        "$1,850 at our cost (part not priced) (\"Fire alarm system by "
        "others\")")


def test_a_row_the_quote_never_mentions_is_a_gap(board):
    board["Electrical"] = _sheet([{
        "name": "Volt Co", "prices": {"1": "800.00"}, "excluded": [],
        "exclusions": [], "inclusions": []}])
    found = subgaps.gaps(None, "Electrical", _items())
    assert [(f["kind"], f["about"]) for f in found] == \
        [(subgaps.NOT_QUOTED, "Light Fixture Type A")]
    assert subgaps.text(found[0]) == (
        "Volt Co's quote doesn't mention Light Fixture Type A (30 EA); "
        "about $4,500 at our cost")
    # a spec line with no takeoff behind it (Panelboards) isn't ours to
    # count - the board shows it red already


def test_an_exclusion_we_took_nothing_off_for_is_still_listed(board):
    board["Electrical"] = _sheet([{
        "name": "Sparky Electric", "prices": {"1": "1", "2": "1"},
        "excluded": [], "exclusions": ["Permits and fees"],
        "inclusions": []}])
    f = subgaps.gaps(None, "Electrical", _items())[0]
    assert f["kind"] == subgaps.NOT_IN_TAKEOFF
    assert subgaps.text(f) == ("Sparky Electric excludes permits - "
                               "nothing in your takeoff for it "
                               "(\"Permits and fees\")")


def test_loose_words_do_not_flag_another_trades_items(board):
    board["Electrical"] = _sheet([{
        "name": "Pipe Co", "prices": {"1": "1", "2": "1"}, "excluded": [],
        "exclusions": ["Pipe insulation", "Payment and performance bonds"],
        "inclusions": []}])
    found = subgaps.gaps(None, "Electrical", _items())
    names = [i["name"] for f in found for i in f["items"]]
    assert "Batt Insulation" not in names and "Bond Beam" not in names
    assert all(f["kind"] == subgaps.NOT_IN_TAKEOFF for f in found)


def test_an_inclusion_that_says_it_after_all_wins(board):
    board["Electrical"] = _sheet([{
        "name": "Sparky Electric", "prices": {"1": "1", "2": "1"},
        "excluded": [], "exclusions": ["Fire alarm devices"],
        "inclusions": ["Fire alarm rough-in and devices"]}])
    assert subgaps.gaps(None, "Electrical", _items()) == []


def test_biggest_money_first_and_the_summary(board):
    board["Electrical"] = _sheet([
        {"name": "A Electric", "prices": {"1": "1"}, "excluded": [],
         "exclusions": ["Low voltage / data cabling"], "inclusions": []},
        {"name": "B Electric", "prices": {"1": "1", "2": "1"},
         "excluded": [], "exclusions": ["Fire alarm"], "inclusions": []}])
    found = subgaps.gaps(None, "Electrical", _items())
    kinds = [(f["bidder"], f["kind"]) for f in found]
    assert kinds == [("B Electric", subgaps.EXCLUDED),
                     ("A Electric", subgaps.EXCLUDED),
                     ("A Electric", subgaps.NOT_QUOTED)]
    assert found[1]["items"][0]["name"] == "Data Outlet"
    assert subgaps.summary(found) == (
        "2 exclusions and 1 item not quoted against your takeoff - about "
        "$7,350 at our cost.")
    assert subgaps.summary([]) == ("No gaps against your takeoff in the "
                                   "quotes on this board.")


def test_families():
    assert subgaps.families_of("FACP and devices by others") == \
        ["fire alarm"]
    assert "low voltage" in subgaps.families_of("All Cat6 cabling")
    assert subgaps.families_of("Overtime") == []


def test_an_uncoded_item_is_matched_by_its_own_family_only(board):
    """Chief's B4 (Dec 1): an uncoded 'Batt Insulation' is building
    insulation, so a plumber's 'Pipe insulation by plumber' is not about
    it; an uncoded 'Pipe Insulation' still is."""
    items = [{"name": "Batt Insulation", "qty": 2000, "unit": "sq ft",
              "code": "", "division": "", "unit_cost": Decimal(0)},
             {"name": "Pipe Insulation", "qty": 300, "unit": "ft",
              "code": "", "division": "", "unit_cost": Decimal(0)}]
    board["Electrical"] = _sheet([{
        "name": "Pipe Co", "prices": {"1": "1", "2": "1"}, "excluded": [],
        "exclusions": ["Pipe insulation by plumber"], "inclusions": []}])
    found = subgaps.gaps(None, "Electrical", items)
    assert [i["name"] for f in found for i in f["items"]] == \
        ["Pipe Insulation"]
    assert subgaps.families_of("Batt Insulation", specific=True) == \
        ["building insulation"]
    assert set(subgaps.families_of("Batt Insulation")) == \
        {"insulation", "building insulation"}
