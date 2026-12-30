"""The wall choices and Find Similar on the web (Dec 29): the calls the
store apps' Auto Takeoff makes, through webapi.call as the page does."""
import json

import pytest

from app import settings, webapi
from test_web_auto import Job


@pytest.fixture
def keep():
    keys = ("ai_wall_height", "existing_walls", "ai_paint_faces",
            "ai_untagged_windows", "ai_wall_net", "ai_wall_uno",
            "ai_rcp_ceilings")
    old = {k: settings.get(k) for k in keys}
    yield
    for k, v in old.items():
        settings.set(k, v)


def _call(name, **args):
    return json.loads(webapi.call(name, json.dumps(args)))


def test_wall_choices_are_kept(keep):
    got = _call("auto_wall_options", path="x",
                options={"height": 9.5, "existing": "exclude",
                         "paint_faces": True, "windows": False})
    assert got["ok"]
    assert got["height"] == 9.5 and got["existing"] == "exclude"
    assert got["paint_faces"] is True and got["windows"] is False
    from app import aitakeoff
    assert aitakeoff.wall_options()["height"] == 9.5
    bad = _call("auto_wall_options", options={"height": 99})
    assert not bad["ok"] and "3 to 40" in bad["error"]
    bad = _call("auto_wall_options", options={"existing": "maybe"})
    assert not bad["ok"]
    got = _call("auto_wall_options", options={"height": 0})
    assert got["height"] == 0


def test_find_similar_walls_on_the_web(tmp_path):
    j = Job(tmp_path)
    # draw one wall the way the page adds a measurement: through the
    # rooms tab's walls, then find the ones like the first
    got = j.call("auto_rooms", page=1, types=["walls"])
    walls = [r for r in got["rows"] if r["type"] == "walls"]
    # a wall whose kind has others like it on the sheet
    first = [r for r in walls
             if sum(1 for q in walls if q["group"] == r["group"]) > 2][:1]
    j.write("auto_rooms_add", picks=[{"id": first[0]["id"],
                                      "group": "Drywall A"}])
    items = j.call("auto_similar_items", page=1)["rows"]
    mine = [r for r in items if r["group"] == "Drywall A"]
    assert len(mine) == 1 and mine[0]["type"] == "length"
    found = j.call("auto_similar", page=1, i=mine[0]["i"])
    assert found["rows"] and all(r["group"] == "Drywall A"
                                 for r in found["rows"])
    assert all(r["rect"] for r in found["rows"])
    got = j.write("auto_similar_add",
                  picks=[{"id": r["id"]} for r in found["rows"]])
    assert got["added"] == len(found["rows"])
    assert sum(1 for i in j.items() if i[2] == "Drywall A") == \
        1 + len(found["rows"])
    # with all of them measured, nothing more is offered, and it says why
    # (a message, not a failure)
    again = j.call("auto_similar", page=1, i=mine[0]["i"])
    assert again["rows"] == [] and again["none"]


def test_find_similar_lists_no_paint_lines(tmp_path):
    j = Job(tmp_path)
    got = j.call("auto_rooms", page=1, types=["walls", "paint"], wall_height=9)
    paint = [r for r in got["rows"] if r["type"] == "paint"]
    assert paint
    j.write("auto_rooms_add", picks=[{"id": r["id"]} for r in paint])
    items = j.call("auto_similar_items", page=1)["rows"]
    assert not any(r["group"].startswith("Paint") for r in items)


def test_find_similar_says_why_not(tmp_path):
    j = Job(tmp_path)
    assert "Pick one" in j.fails("auto_similar", page=1, i=999)
    assert "Nothing was found" in j.fails("auto_similar_add", out=j.out,
                                          picks=[{"id": 0}])
