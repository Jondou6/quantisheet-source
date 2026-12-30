"""Automatic takeoff on the web (app/webapi_auto.py, web_app/web-auto.js,
Dec 10): the calls the web page makes, run here through the same one
entry (webapi.call, JSON in and out) on a made-up 4-sheet set with known
answers (tools/web_test/auto_made_up.py). The browser run of the same set
is tools/web_test/auto_run.js."""
import importlib.util
import json
import os
import shutil

import fitz
import pytest

from app import annotate, webapi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _made():
    spec = importlib.util.spec_from_file_location(
        "auto_made_up", os.path.join(ROOT, "tools", "web_test",
                                     "auto_made_up.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MADE = _made()
PPF = MADE.PPF


class Job:
    """A job file the way the page hands it over: `path` is read, `out`
    is written, and the page reloads with `out`."""

    def __init__(self, tmp_path, scale=True, web_scale=None):
        self.path = str(tmp_path / "job.pdf")
        self.out = str(tmp_path / "next.pdf")
        d = MADE.made(scale=scale)
        if web_scale:
            # a scale set in the browser travels inside the PDF
            d.embfile_add("quantisheet_webmarks.json", json.dumps(
                {"v": 1, "scales": web_scale, "marks": []}).encode())
        d.save(self.path)
        d.close()

    def call(self, _n, **args):
        got = json.loads(webapi.call(_n, json.dumps(dict(args,
                                                           path=self.path))))
        assert got["ok"], got.get("error", "") + "\n" + got.get("trace", "")
        return got

    def fails(self, _n, **args):
        got = json.loads(webapi.call(_n, json.dumps(dict(args,
                                                           path=self.path))))
        assert not got["ok"]
        return got["error"]

    def write(self, _n, **args):
        got = self.call(_n, out=self.out, **args)
        shutil.copy(self.out, self.path)
        return got

    def items(self):
        d = fitz.open(self.path)
        try:
            return [(i["page"], i["type"], i["group"], i["value"], i["unit"])
                    for i in annotate.takeoff_items(d)]
        finally:
            d.close()

    def audit(self):
        from app import audit
        d = fitz.open(self.path)
        try:
            return audit.trail(d)
        finally:
            d.close()


def _web(x, y, h=792):
    """A page point as the browser reports it (PDF space, y up)."""
    return [x, h - y]


def _tool():
    spec = importlib.util.spec_from_file_location(
        "build_web_app", os.path.join(ROOT, "tools", "build_web_app.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


ENGINES = ("app.webapi_auto", "app.autoscale", "app.autotakeoff",
           "app.autowalls", "app.tradetakeoff", "app.aitakeoff",
           "app.review_queue")


def test_the_calls_are_registered():
    for name in ("auto_info", "auto_scale", "auto_count_begin",
                 "auto_count_page", "auto_count_label", "auto_count_add",
                 "auto_rooms", "auto_rooms_add", "auto_room_at",
                 "auto_trade", "auto_trade_add", "auto_ai_read",
                 "auto_ai_run", "auto_ai_queue", "auto_ai_decide"):
        assert name in webapi.CALLS, name


def test_the_public_web_build_never_ships_the_engines(monkeypatch):
    # Jon, Dec 10 2026: no takeoff code in the public web files
    monkeypatch.delenv("QS_WEB_TARGET", raising=False)
    tool = _tool()
    mods = tool.web_modules()
    for m in ENGINES:
        assert m not in mods, m
    assert "web-auto.js" not in tool.scripts()
    assert "web-auto.js" not in tool.new_lines("x")


def test_the_store_app_build_ships_them(monkeypatch):
    # the copy inside the iPhone, iPad and Android apps (--store-app)
    monkeypatch.setenv("QS_WEB_TARGET", "store")
    tool = _tool()
    mods = tool.web_modules()
    for m in ENGINES + ("app.autocount",):
        assert m in mods, m
    # every app module an engine imports is there too
    import ast
    missing = set()
    for m in mods:
        if not m.startswith("app."):
            continue
        src, _arc = tool._module_file(m)
        with open(src, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                names = ([node.module] if node.module else
                         [a.name for a in node.names])
                for n in names:
                    full = "app." + n.split(".")[0]
                    if os.path.isfile(os.path.join(ROOT, *full.split("."))
                                      + ".py") and full not in mods:
                        missing.add((m, full))
    assert not [x for x in missing if x[0] in ENGINES], sorted(missing)
    # the desktop window and the AI connections never ship
    assert "app.aitakeoff_ui" not in mods
    assert not [m for m in mods if m == "app.ai" or m.startswith("app.ai.")]
    assert "web-auto.js" in tool.scripts()
    assert any(n.startswith("shapely-") for n in tool.PYODIDE_OPTIONAL)


def test_auto_scale_reads_every_sheet_and_sets_nothing(tmp_path):
    j = Job(tmp_path, scale=False)
    got = j.call("auto_scale", pages=[0, 1, 2, 3])
    assert [r["page"] for r in got["rows"]] == [0, 1, 2, 3]
    for r in got["rows"]:
        assert r["ppu"] == pytest.approx(PPF) and r["unit"] == "ft"
        assert r["status"] == "ok" and r["source"] == "text"
        assert r["existing"] is None
    assert ['1/4" = 1\'-0"', PPF, "ft"] in got["presets"]
    # nothing was set: the page sets what the person ticks
    assert j.call("auto_info")["scales"] == {}


def test_a_scale_set_in_the_browser_is_the_pages_scale(tmp_path):
    j = Job(tmp_path, scale=False, web_scale=[
        {"page": 0, "ppu": PPF, "unit": "ft", "name": "", "all": True}])
    info = j.call("auto_info")
    assert set(info["scales"]) == {"0", "1", "2", "3"}
    assert info["scales"]["2"]["ppu"] == pytest.approx(PPF)
    rows = j.call("auto_rooms", page=0, types=["rooms"])["rows"]
    assert {r["group"] for r in rows} >= {"OFFICE", "STORAGE"}


def test_no_scale_is_said_plainly(tmp_path):
    j = Job(tmp_path, scale=False)
    assert "scale" in j.fails("auto_rooms", page=0, types=["rooms"]).lower()
    assert "scale" in j.fails("auto_trade", page=2, kind="pipes").lower()


def test_rooms_are_listed_then_only_the_ticked_ones_are_written(tmp_path):
    j = Job(tmp_path)
    got = j.call("auto_rooms", page=0, types=["rooms"])
    by = {r["group"]: r for r in got["rows"]}
    assert by["OFFICE"]["value"] == pytest.approx(300, rel=0.03)
    assert by["STORAGE"]["value"] == pytest.approx(180, rel=0.03)
    assert by["OFFICE"]["conf"] >= 0.9
    # the box to show it at is in the browser's coordinates (y up)
    x0, y0, x1, y1 = by["OFFICE"]["rect"]
    assert x0 < 90 + 10 * PPF < x1 and y0 < 792 - (90 + 8 * PPF) < y1
    assert j.items() == []                       # nothing written yet
    got = j.write("auto_rooms_add", picks=[
        {"id": by["OFFICE"]["id"], "group": "Office Carpet"}])
    assert got["added"] == 1
    items = j.items()
    assert [(i[0], i[1], i[2]) for i in items] == [(0, "area",
                                                    "Office Carpet")]
    assert items[0][3] == pytest.approx(300, rel=0.03)
    # written the way the desktop's review writes it
    rec = j.audit()[0]
    assert rec["method"].startswith("auto takeoff (reviewed)")
    assert rec["confidence"] == pytest.approx(by["OFFICE"]["conf"])
    # the find was used up: adding again needs a new find
    assert "found" in j.fails("auto_rooms_add", out=j.out, picks=[
        {"id": 0}]).lower()


def test_walls_doors_and_wall_paint(tmp_path):
    j = Job(tmp_path)
    assert "height" in j.fails("auto_rooms", page=1, types=["paint"]).lower()
    got = j.call("auto_rooms", page=1, types=["walls", "doors", "paint"],
                 wall_height=9, paint_sides=2)
    rows = got["rows"]
    walls = sum(r["value"] for r in rows if r["type"] == "walls")
    paint = sum(r["value"] for r in rows if r["type"] == "paint")
    assert walls == pytest.approx(61.33 + 11.33, abs=1.0)
    # a line on each wall face (Dec 29), as on the desktop: corners,
    # the partition's tees and the door opening taken off
    faces = 64 + 2 * (18.667 + 10.667) - 2 * 4.875 / 12 + 2 * 10.667 - 6
    assert paint == pytest.approx(faces * 9, rel=0.005)
    assert any(r["type"] == "doors" and "3'-0\"" in r["group"]
               for r in rows)
    got = j.write("auto_rooms_add", picks=[{"id": r["id"]} for r in rows])
    assert got["added"] == len(rows)
    kinds = {(i[1], i[2].split(" (")[0]) for i in j.items()}
    assert ("length", "Wall 8in") in kinds and ("length", "Wall 5in") in kinds
    assert ("count", "Door 3'-0\"") in kinds


def test_auto_area_traces_the_room_tapped(tmp_path):
    j = Job(tmp_path)
    got = j.write("auto_room_at", page=0,
                  pt=_web(90 + 14 * PPF, 90 + 11 * PPF))
    assert got["added"] == 1 and got["name"] == "OFFICE"
    assert got["value"] == pytest.approx(300, rel=0.03)
    assert got["tag_sf"] == 300
    assert j.audit()[0]["method"] == "auto area"
    # the same spot again: said plainly, nothing added
    err = j.fails("auto_room_at", out=j.out, page=0,
                  pt=_web(90 + 14 * PPF, 90 + 11 * PPF))
    assert "already measured" in err
    assert len(j.items()) == 1


def test_count_symbol_one_sheet_at_a_time(tmp_path):
    j = Job(tmp_path)
    cx, cy = 90 + 26 * PPF, 90 + 3 * PPF
    a, b = _web(cx - 9, cy + 9), _web(cx + 9, cy - 9)
    got = j.call("auto_count_begin", page=0, rect=[a[0], a[1], b[0], b[1]])
    assert got["sample"].startswith("data:image/png;base64,")
    hits = []
    for p in range(4):                  # the page calls a sheet at a time
        hits += j.call("auto_count_page", page=p)["hits"]
    assert len(hits) == len(MADE.DIFFUSERS) == 6
    assert {h["page"] for h in hits} == {0}
    assert all(h["band"] == "high" and h["img"] for h in hits)
    assert [h["i"] for h in hits] == list(range(6))
    # five of the six ticked
    got = j.write("auto_count_add", name="Diffuser", picks=[0, 1, 2, 3, 4])
    assert got["added"] == 5
    items = j.items()
    assert len(items) == 5 and {i[2] for i in items} == {"Diffuser"}
    assert all(r["method"] == "auto count (reviewed)" for r in j.audit())


def test_count_symbol_refuses_a_box_that_is_no_symbol(tmp_path):
    j = Job(tmp_path)
    assert "small" in j.fails("auto_count_begin", page=0,
                              rect=[10, 10, 11, 11])
    assert "most of the sheet" in j.fails("auto_count_begin", page=0,
                                          rect=[0, 0, 1224, 792])
    assert "Box a sample" in j.fails("auto_count_page", page=0)


def test_count_by_label(tmp_path):
    j = Job(tmp_path)
    got = j.call("auto_count_label", label="WC-1")
    assert len(got["hits"]) == len(MADE.WC) == 3 and got["no_text"] == 0
    got = j.write("auto_count_add", name="WC-1", picks=[0, 1, 2])
    assert got["added"] == 3
    assert [(i[1], i[2]) for i in j.items()] == [("count", "WC-1")] * 3


def test_trade_takeoff_pipe_runs_and_legend_symbols(tmp_path):
    j = Job(tmp_path)
    got = j.call("auto_trade", page=2, kind="pipes")
    by = {r["name"]: r for r in got["rows"]}
    assert by['2" CW']["on"] and by['2" CW']["cols"][1] == "48.0 ft"
    assert by['1" HW']["on"] and by['1" HW']["cols"][1] == "30.0 ft"
    assert not [r for r in got["rows"] if r["on"] and r["name"] not in
                ('2" CW', '1" HW')]
    got = j.write("auto_trade_add", kind="pipes", picks=[
        {"i": by['2" CW']["i"]}, {"i": by['1" HW']["i"], "name": "Hot"}])
    assert got["rows"] == 2
    tot = {}
    for _p, kind, group, value, _u in j.items():
        tot[group] = tot.get(group, 0) + value
    assert tot['2" CW'] == pytest.approx(48, abs=0.5)
    assert tot["Hot"] == pytest.approx(30, abs=0.5)
    got = j.call("auto_trade", page=3, kind="legend")
    assert [(r["name"], r["cols"][0]) for r in got["rows"]] == [
        ("DUPLEX RECEPTACLE", "5"), ("JUNCTION BOX", "3")]
    got = j.write("auto_trade_add", kind="legend", picks=[{"i": 0},
                                                          {"i": 1}])
    assert got["added"] == 8
    assert "found" in j.fails("auto_trade_add", out=j.out, kind="legend",
                              picks=[{"i": 0}]).lower()


def test_ai_takeoff_reads_runs_reviews_and_does_not_add_twice(tmp_path):
    j = Job(tmp_path, scale=False)
    rows = j.call("auto_ai_read")["rows"]
    by = {r["number"]: r for r in rows if r["number"]}
    assert by["P-101"]["discipline"] == "plumbing"
    assert "pipes" in by["P-101"]["engines"]
    assert by["E-101"]["engines"] == ["devices"]
    assert all(r["scale"] == '1/4" = 1\'-0"' for r in rows)
    assert "sheet" in j.fails("auto_ai_run", out=j.out, pages=[]).lower()
    got = j.write("auto_ai_run", pages=[0, 1, 2, 3])
    assert got["added"] > 10 and got["scales"] == 4 and not got["stopped"]
    assert "Rooms: 2 rooms" in got["summary"]
    assert '2" CW: 48 ft' in got["summary"]
    assert "DUPLEX RECEPTACLE: 5" in got["summary"]
    tot = {}
    for _p, kind, group, value, _u in j.items():
        tot[(kind, group)] = tot.get((kind, group), 0) + value
    assert tot[("area", "OFFICE")] == pytest.approx(300, rel=0.03)
    assert tot[("count", "JUNCTION BOX")] == 3
    assert tot[("length", '2" CW')] == pytest.approx(48, abs=0.5)
    # the scales it read are on the drawing
    assert len(j.call("auto_info")["scales"]) == 4
    # AI measurements are AI takeoff, waiting to be accepted
    assert all(str(r["method"]).startswith("AI takeoff")
               for r in j.audit())
    q = j.call("auto_ai_queue")["rows"]
    assert got["waiting"] == len(q) > 10
    assert [e["score"] for e in q] == sorted(e["score"] for e in q)
    room = next(e for e in q if e["name"] == "OFFICE")
    pipe = next(e for e in q if e["name"] == '1" HW')
    no_qty = next(e for e in q if e["qty"] is None)
    done = j.write("auto_ai_decide", decisions=[
        {"i": room["i"], "key": room["key"], "accept": True},
        {"i": pipe["i"], "key": pipe["key"], "accept": False},
        # one with no quantity can't be accepted until one is typed
        {"i": no_qty["i"], "key": no_qty["key"], "accept": True},
        # a line that isn't where the page thinks it is: never guessed
        {"i": room["i"], "key": "moved", "accept": False}])
    assert (done["accepted"], done["denied"], done["skipped"]) == (1, 1, 2)
    assert done["left"] == len(q) - 2
    groups = [i[2] for i in j.items()]
    assert '1" HW' not in groups and "OFFICE" in groups
    accepted = [r for r in j.audit() if r["group"] == "OFFICE"]
    assert accepted[0]["status"] == "Accepted"
    # a second run: nothing already on the drawing is added again, and
    # the denied pipe run is offered again as new
    again = j.write("auto_ai_run", pages=[0, 1, 2, 3])
    assert again["repeats"] >= got["added"] - 1
    assert again["added"] == 1
    assert [i[2] for i in j.items()].count("OFFICE") == 1


def test_the_page_script_ships_and_sends_nothing():
    with open(os.path.join(ROOT, "web_app", "web-auto.js"),
              encoding="utf-8") as f:
        js = f.read()
    # nothing leaves the device: no fetch but the build's own version file
    assert js.count("fetch(") == 1 and "version.json" in js
    for word in ("XMLHttpRequest", "WebSocket", "sendBeacon", "http://",
                 "https://"):
        assert word not in js, word
    # what the web can't do is said in the window
    assert "In the desktop app only" in js
    for call in ("auto_scale", "auto_count_begin", "auto_count_page",
                 "auto_count_label", "auto_count_add", "auto_rooms",
                 "auto_rooms_add", "auto_room_at", "auto_trade",
                 "auto_trade_add", "auto_ai_read", "auto_ai_run",
                 "auto_ai_queue", "auto_ai_decide"):
        assert '"' + call + '"' in js, call
        assert call in webapi.CALLS
