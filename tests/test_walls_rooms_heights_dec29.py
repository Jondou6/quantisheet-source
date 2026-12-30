"""Automatic walls, rooms and heights (Dec 29, the auto takeoff gaps):
existing walls kept apart, painting as a line on each wall face, the
typed default wall height and room heights off the reflected ceiling
plan, the "unless noted otherwise" wall type, windows with no tag,
ceiling outlines by type, Find Similar from one room or wall, and wall
runs that stop at the door jambs with a net area per wall."""
import os
import subprocess
import sys

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_gui import win, qapp                               # noqa: E402,F401
from app import (aitakeoff as ait, annotate, autotakeoff,       # noqa: E402
                 autowalls, rcp, room_finishes, settings, similar,
                 wall_extras as wx)

PPU = 18.0                                   # 1/4" = 1'-0"
OX, OY = 60, 60
T8 = 8 / 12
T5 = 4.875 / 12
SC = {"ppu": PPU, "unit": "ft"}


@pytest.fixture
def opts():
    keys = ("existing_walls", "existing_wall_color", "ai_wall_height",
            "ai_paint_faces", "ai_untagged_windows", "ai_wall_net",
            "ai_wall_uno", "ai_rcp_ceilings")
    old = {k: settings.get(k) for k in keys}
    yield settings
    for k, v in old.items():
        settings.set(k, v)


def _f(x, y):
    return (OX + x * PPU, OY + y * PPU)


def walls_plan(partition_color=(0.55, 0.55, 0.55), all_grey=False,
               window=True, door=True, layer=None, note=None):
    """A 20' x 12' room with 8" walls: a 3' window (jambs, glass and sill
    lines) in the top wall from 8' to 11', a 3' door from 4' to 7' in the
    bottom wall, and a 5" partition at 10' drawn in `partition_color`
    (grey: existing) or on `layer`."""
    d = fitz.open()
    p = d.new_page(width=792, height=612)
    blk = (0.5, 0.5, 0.5) if all_grey else (0, 0, 0)
    sh = p.new_shape()

    def L(x0, y0, x1, y1, s=None):
        (s or sh).draw_line(_f(x0, y0), _f(x1, y1))
    if window:
        L(0, 0, 8, 0), L(11, 0, 20, 0), L(T8, T8, 8, T8), L(11, T8, 20 - T8, T8)
        L(8, 0, 8, T8), L(11, 0, 11, T8)
    else:
        L(0, 0, 20, 0), L(T8, T8, 20 - T8, T8)
    if door:
        L(0, 12, 4, 12), L(7, 12, 20, 12)
        L(T8, 12 - T8, 4, 12 - T8), L(7, 12 - T8, 20 - T8, 12 - T8)
        L(4, 12 - T8, 4, 12), L(7, 12 - T8, 7, 12)
    else:
        L(0, 12, 20, 12), L(T8, 12 - T8, 20 - T8, 12 - T8)
    L(0, 0, 0, 12), L(T8, T8, T8, 12 - T8)
    L(20, 0, 20, 12), L(20 - T8, T8, 20 - T8, 12 - T8)
    sh.finish(color=blk, width=0.7)
    sh.commit()
    if window:
        g = p.new_shape()
        for o in (0.1, T8 / 2, T8 - 0.1):
            L(8, o, 11, o, g)
        g.finish(color=(0, 0, 0), width=0.25)
        g.commit()
    if door:
        s3 = p.new_shape()
        cx, cy = _f(4, 12 - T8)
        r = 3 * PPU
        s3.draw_line((cx, cy), (cx, cy - r))
        s3.draw_curve((cx + r, cy), (cx + r, cy - r), (cx, cy - r))
        s3.finish(color=(0, 0, 0), width=0.5)
        s3.commit()
    s4 = p.new_shape()
    L(10, T8, 10, 12 - T8, s4), L(10 + T5, T8, 10 + T5, 12 - T8, s4)
    kw = {}
    if layer:
        kw["oc"] = d.add_ocg(layer, on=True)
    s4.finish(color=partition_color, width=0.7, **kw)
    s4.commit()
    if note:
        p.insert_text((400, 500), note, fontsize=6)
    annotate.apply_op(d, annotate.new_op("set_scale", 0, ppu=PPU, unit="ft"))
    return d


# ------------------------------------------------------------ existing
def test_grey_walls_are_existing_and_kept_as_their_own_item(opts):
    opts.set("existing_walls", "separate")
    d = walls_plan()
    ws = autowalls.walls(d[0], PPU, "ft")
    old = [w for w in ws if w.get("existing")]
    assert len(old) == 1 and old[0]["thickness"] < 6
    assert old[0]["existing"] == "existing"
    sm = autowalls.summary(ws, [])
    assert set(sm["walls"]) == {"Wall 8in", "Existing Wall 5in"}
    groups = {m[2]["measure"]["group"]
              for m in autowalls.marks(0, ws, [], SC)}
    assert "Existing Wall 5in" in groups


def test_existing_walls_left_out_or_included(opts):
    d = walls_plan()
    opts.set("existing_walls", "exclude")
    ws = autowalls.walls(d[0], PPU, "ft")
    assert set(autowalls.summary(ws, [])["walls"]) == {"Wall 8in"}
    t = autowalls.wall_types(d[0], PPU, "ft", ws=ws)
    assert t["existing"] and not any("5in" in k or '5"' in k
                                     for k in t["untagged"])
    opts.set("existing_walls", "include")
    ws = autowalls.walls(d[0], PPU, "ft")
    assert set(autowalls.summary(ws, [])["walls"]) == {"Wall 8in",
                                                       "Wall 5in"}


def test_a_sheet_drawn_all_in_grey_says_so(opts):
    opts.set("existing_walls", "separate")
    d = walls_plan(all_grey=True)
    info = {}
    ws = autowalls.walls(d[0], PPU, "ft", info=info)
    assert not any(w.get("existing") for w in ws)
    assert "drawn grey" in info["existing_note"]


def test_walls_on_an_exist_layer_and_a_picked_colour(opts):
    opts.set("existing_walls", "separate")
    d = walls_plan(partition_color=(0, 0, 0), layer="A-WALL-EXST")
    ws = autowalls.walls(d[0], PPU, "ft")
    assert [w["existing"] for w in ws if w.get("existing")] == ["existing"]
    d = walls_plan(partition_color=(0.9, 0.1, 0.1))
    ws = autowalls.walls(d[0], PPU, "ft")
    assert not any(w.get("existing") for w in ws)          # red: not grey
    opts.set("existing_wall_color", "#e61a1a")
    ws = autowalls.walls(d[0], PPU, "ft")
    assert sum(1 for w in ws if w.get("existing")) == 1
    opts.set("existing_wall_color", "auto")


# ------------------------------------------------------------ paint faces
def test_paint_faces_run_round_corners_and_stop_at_tees(opts):
    opts.set("existing_walls", "include")
    d = walls_plan(window=False, door=False, partition_color=(0, 0, 0))
    ws = autowalls.walls(d[0], PPU, "ft")
    fs = wx.faces(ws, PPU)
    # each wall's two faces; the top and bottom walls' inside faces are
    # broken where the partition meets them
    assert len(fs) == 2 * len(ws) + 2
    by_wall = {}
    for f in fs:
        by_wall.setdefault(f["wall"], []).append(round(f["length"] / PPU, 2))
    part = [i for i, w in enumerate(ws) if w["thickness"] < 6][0]
    # the partition: both faces from the inside face of the top wall to
    # the inside face of the bottom wall
    assert by_wall[part] == [pytest.approx(12 - 2 * T8, abs=0.05)] * 2
    tot = sum(f["length"] for f in fs) / PPU
    # outside faces 2 x (20 + 12), inside 2 x (18'-8" + 10'-8") less the
    # partition's 5" where it meets the top and bottom walls
    inside = 2 * (20 - 2 * T8 + 12 - 2 * T8) - 2 * T5
    assert tot == pytest.approx(64 + inside + 2 * (12 - 2 * T8), abs=0.3)


def test_paint_faces_stop_at_openings_and_exterior_faces():
    d = walls_plan(window=False, door=False, partition_color=(0, 0, 0))
    ws = autowalls.walls(d[0], PPU, "ft")
    top = [i for i, w in enumerate(ws) if abs(w["p0"][1] - w["p1"][1]) < 1
           and w["p0"][1] < OY + PPU][0]
    full = [f for f in wx.faces(ws, PPU) if f["wall"] == top]
    cut = [f for f in wx.faces(ws, PPU, openings={top: [(5 * PPU,
                                                          8 * PPU)]})
           if f["wall"] == top]
    assert len(cut) == len(full) + 2
    assert sum(f["length"] for f in full) - sum(f["length"] for f in cut) \
        == pytest.approx(6 * PPU, abs=1)
    outline = [_f(0, 0), _f(20, 0), _f(20, 12), _f(0, 12)]
    ext = [f for f in wx.faces(ws, PPU, outline=outline) if f["exterior"]]
    assert sum(f["length"] for f in ext) / PPU == pytest.approx(64, abs=0.3)
    marks = wx.face_marks(0, ws, ext, SC, 9)
    assert all(m[2]["measure"]["group"].endswith("exterior face")
               for m in marks)
    assert sum(m[2]["measure"]["value"] for m in marks) == \
        pytest.approx(64 * 9, abs=3)


# ------------------------------------------------------------ windows
def test_window_with_no_tag_is_counted_by_width():
    d = walls_plan()
    ws = autowalls.walls(d[0], PPU, "ft")
    ds = autowalls.doors(d[0], PPU, "ft", include_narrow=True)
    wins = wx.windows(d[0], PPU, "ft", ws=ws, ds=ds)
    assert len(wins) == 1
    assert wins[0]["width"] == pytest.approx(3, abs=0.05)
    assert wx.window_type(wins[0]["width"]) == "Window 3'-0\" (untagged)"
    x, y = wins[0]["pt"]
    assert x == pytest.approx(_f(9.5, 0)[0], abs=2)
    # a door opening and plain walls are no windows
    d = walls_plan(window=False)
    assert wx.windows(d[0], PPU, "ft") == []


# ------------------------------------------------------------ wall runs
def test_wall_runs_stop_at_the_jambs_with_net_area(opts):
    opts.set("existing_walls", "exclude")
    d = walls_plan()
    ws = [w for w in autowalls.walls(d[0], PPU, "ft")
          if not w.get("existing")]
    ds = autowalls.doors(d[0], PPU, "ft", include_narrow=True)
    wins = wx.windows(d[0], PPU, "ft", ws=ws, ds=ds)
    runs = wx.wall_runs(ws, PPU, "ft", ds=ds, wins=wins, height_ft=9)
    assert [q["no"] for q in runs] == [f"W{i}" for i in
                                       range(1, len(runs) + 1)]
    door_run = [q for q in runs if any(o["kind"] == "door"
                                       for o in q["openings"])][0]
    # 20'-8" of wall less the 3' door: the run stops at the jambs
    # centerline corner to corner (20' less 8") less the door
    assert door_run["lf"] == pytest.approx(20 - T8 - 3, abs=0.1)
    assert door_run["gross_sf"] == pytest.approx((door_run["lf"] + 3) * 9,
                                                 abs=0.5)
    assert door_run["net_sf"] == pytest.approx(door_run["gross_sf"] - 21,
                                               abs=0.5)
    win_run = [q for q in runs if any(o["kind"] == "window"
                                      for o in q["openings"])][0]
    assert win_run["net_sf"] == pytest.approx(win_run["gross_sf"] - 12,
                                              abs=0.5)
    assert any("W1:" in t for t in wx.runs_text(runs))


# ------------------------------------------------------------ UNO
def test_unless_noted_otherwise_note_is_read():
    assert wx.uno_type("1. ALL INTERIOR PARTITIONS SHALL BE TYPE F2 "
                       "UNLESS NOTED OTHERWISE.")[:3:2] == ("F2", True)
    assert wx.uno_type("ALL WALLS TYPE 3A U.N.O.")[0] == "3A"
    assert wx.uno_type("PARTITIONS ARE WALL TYPE B, TYPICAL UNO")[0] == "B"
    assert wx.uno_type("DOOR TYPE A UNLESS NOTED") is None
    assert wx.uno_type("SEE WALL TYPES ON A-501") is None


def test_untagged_walls_take_the_noted_type(opts):
    opts.set("existing_walls", "include")
    d = walls_plan(partition_color=(0, 0, 0))
    ws = autowalls.walls(d[0], PPU, "ft")
    t = autowalls.wall_types(d[0], PPU, "ft", ws=ws,
                             uno=("F2", "ALL PARTITIONS TYPE F2 UNO", True))
    # the partition is typed; the 8" walls are thicker than a partition
    assert list(t["by_type"]) == ["F2"]
    assert t["by_type"]["F2"]["lf_inferred"] == pytest.approx(12 - T8,
                                                              abs=0.7)
    assert any("from the note" in f for f in t["flags"])
    m = autowalls.type_marks(0, [w for w in ws if w.get("type")], SC)
    assert "unless-noted" in m[0][2]["measure"]["method"]
    t = autowalls.wall_types(d[0], PPU, "ft",
                             ws=autowalls.walls(d[0], PPU, "ft"),
                             uno=("F2", "ALL WALLS TYPE F2 UNO", False))
    assert t["untagged"] == {}


# ------------------------------------------------------------ RCP
def rcp_set(dx=30, dy=20, grid=True, same_rooms=False):
    """Page 0: a floor plan with OFFICE 101 (20' x 15') and STORAGE 102
    (12' x 15'); page 1: its reflected ceiling plan moved (dx, dy) on
    the sheet, a 2' x 2' grid and 'ACT-1 / 9'-0"' in the office, 'GYP BD
    / CLG 10'-0"' in the storage room."""
    d = fitz.open()
    for k, (ox, oy) in enumerate(((90, 90), (90 + dx, 90 + dy))):
        pg = d.new_page(width=900, height=600)

        def F(x, y):
            return fitz.Point(ox + x * 18, oy + y * 18)

        def W(x0, y0, x1, y1):
            pg.draw_rect(fitz.Rect(F(x0, y0), F(x1, y1)), color=(0, 0, 0),
                         fill=(0, 0, 0), width=0)
        W(0, 0, 33.5, 0.5), W(0, 15.5, 8, 16), W(11, 15.5, 33.5, 16)
        W(0, 0, 0.5, 16), W(33, 0, 33.5, 16)
        W(20.5, 0.5, 21, 6), W(20.5, 9, 21, 15.5)
        if k == 0:
            if same_rooms:
                W(10.5, 0.5, 11, 15.5)        # two 10' x 15' bedrooms
                pg.insert_text(F(3, 6), "BEDROOM 1\n150 SF", fontsize=8)
                pg.insert_text(F(13, 6), "BEDROOM 2\n150 SF", fontsize=8)
            else:
                pg.insert_text(F(8, 6), "OFFICE 101\n300 SF", fontsize=8)
            pg.insert_text(F(25, 6), "STORAGE 102\n180 SF", fontsize=8)
        else:
            pg.insert_text(F(8, 6), "OFFICE 101", fontsize=8)
            pg.insert_text(F(25, 6), "STORAGE 102", fontsize=8)
            pg.insert_text(F(8, 9), "ACT-1", fontsize=7)
            pg.insert_text(F(8, 10), "9'-0\"", fontsize=7)
            pg.insert_text(F(25, 9), "GYP BD", fontsize=7)
            pg.insert_text(F(25, 10), "CLG 10'-0\"", fontsize=7)
            if grid:
                for x in range(2, 20, 2):
                    pg.draw_line(F(x, 0.5), F(x, 15.5), color=(0, 0, 0),
                                 width=0.25)
                for y in range(2, 15, 2):
                    pg.draw_line(F(0.5, y), F(20.5, y), color=(0, 0, 0),
                                 width=0.25)
        annotate.apply_op(d, annotate.new_op("set_scale", k, ppu=18.0,
                                             unit="ft"))
    return d


def test_ceiling_heights_are_read():
    assert rcp.parse_height("9'-0\"") == 9
    assert rcp.parse_height("CLG @ 9'-6\" AFF") == 9.5
    assert rcp.parse_height("+10'-6\"") == 10.5
    assert rcp.parse_height("SILL 3'-0\"") is None
    assert rcp.parse_height("1/8\" = 1'-0\"") is None
    assert rcp.parse_height("HEAD 7'-0\"") is None


def test_ceiling_outlines_by_type_and_room_heights_off_the_rcp():
    d = rcp_set()
    found, _m = autotakeoff.all_rooms(d[0], SC)
    out = rcp.ceilings(d[1], SC, found, d[0])
    assert out["shift"] == pytest.approx((30, 20), abs=1)
    by = {c["number"]: c for c in out["rooms"]}
    assert by["101"]["kind"] == "ACT 2x2" and by["101"]["height_ft"] == 9
    assert by["102"]["kind"] == "Gypsum board"
    assert by["102"]["height_ft"] == 10
    assert not by["101"]["review"] and not by["102"]["review"]
    marks = rcp.marks(1, d[1], out, SC)
    groups = sorted(m[2]["measure"]["group"] for m in marks)
    assert groups == ["Ceiling - ACT 2x2", "Ceiling - Gypsum board"]
    xs = [p[0] for p in marks[0][2]["pts"]]
    # the outline sits on the RCP's room, not the floor plan's
    assert min(xs) > 90 + 30


def test_an_rcp_that_does_not_line_up_is_left_alone():
    d = rcp_set()
    found, _m = autotakeoff.all_rooms(d[0], SC)
    out = rcp.ceilings(d[1], {"ppu": 9.0, "unit": "ft"}, found, d[0], SC)
    assert out["rooms"] == [] and "another scale" in out["flags"][0]


def test_room_finishes_use_the_rcp_height_then_the_typed_one():
    rooms = [{"name": "OFFICE 101", "sqft": 300, "perimeter_lf": 70,
              "rcp_height": 9.0},
             {"name": "STORAGE 102", "sqft": 180, "perimeter_lf": 54}]
    sched = [{"room": "101", "floor": "CPT-1", "walls": "PT-1"},
             {"room": "102", "floor": "VCT-1", "walls": "PT-1"}]
    out = room_finishes.room_finishes(rooms, finish_schedule=sched,
                                      default_height=10)
    r1, r2 = out["rooms"]
    assert r1["wall_height_ft"] == 9 and r1["wall_sf"] == 630
    assert any("reflected ceiling plan" in f for f in r1["flags"])
    assert r2["wall_height_ft"] == 10
    assert any("default height typed" in f for f in r2["flags"])


def test_ai_takeoff_reads_ceilings_and_uses_the_default_height(opts):
    opts.set("ai_wall_height", 9.0)
    opts.set("ai_rcp_ceilings", True)
    d = rcp_set()
    rows = ait.plan_set(d)
    rows[0].update(number="A-101", title="FIRST FLOOR PLAN",
                   engines=["rooms"])
    rows[1].update(number="A-201",
                   title="FIRST FLOOR REFLECTED CEILING PLAN", engines=[])
    res = ait.run(d, rows)
    ceil = [m for m in res["marks"] if m[0] == 1]
    assert sorted(m[2]["measure"]["group"] for m in ceil) == \
        ["Ceiling - ACT 2x2", "Ceiling - Gypsum board"]
    ext = [q for q in res["quantities"]
           if q["name"] == "Exterior Walls wall area"]
    assert ext and ext[0]["qty"] == pytest.approx(99 * 9, abs=5)
    text = ait.summary_text(rows, res)
    assert "Ceilings (reflected ceiling plan)" in text
    assert "2 room height(s)" in text
    assert "wall runs numbered W1-" in text
    opts.set("ai_wall_height", 0)
    res = ait.run(d, rows)
    assert not [q for q in res["quantities"]
                if q["name"] == "Exterior Walls wall area"]


def test_ai_takeoff_net_wall_area_and_untagged_windows(opts):
    opts.set("existing_walls", "exclude")
    opts.set("ai_wall_height", 9.0)
    opts.set("ai_paint_faces", True)
    d = walls_plan(note="GENERAL NOTES: ALL PARTITIONS ARE TYPE F2 "
                        "UNLESS NOTED OTHERWISE.")
    res = {"marks": [], "review": [], "problems": [], "quantities": [],
           "sheets": {}, "existing": [], "walls": {}, "schedules": None}
    row = {"page": 0, "number": "A-101", "title": "FLOOR PLAN",
           "scale": ("1/4\"", PPU, "ft")}
    ait._walls_sheet(d, row, {}, [], res, {0: row}, exterior=False)
    wins = [m for m in res["marks"]
            if m[2]["measure"]["group"].startswith("Window")]
    assert len(wins) == 1
    assert res["existing"] and res["existing"][0]["name"].startswith(
        "Existing")
    paint = [m for m in res["marks"]
             if m[2]["measure"]["group"].startswith("Paint")]
    assert paint and all(m[2]["measure"]["unit"] == "sq ft" for m in paint)
    runs = res["walls"][0]["runs"]
    assert runs and all(q["height"] == 9 for q in runs)
    assert sum(len(q["openings"]) for q in runs) == 2


# ------------------------------------------------------------ similar
def test_find_similar_rooms_by_name_and_shape():
    d = rcp_set(same_rooms=True)
    sc = annotate.read_scales(d)[0]

    def F(x, y):
        return (90 + x * 18, 90 + y * 18)
    drawn = [F(0.5, 0.5), F(10.5, 0.5), F(10.5, 15.5), F(0.5, 15.5)]
    got = similar.similar_rooms(d[0], sc, drawn)
    assert [c["name"] for c in got] == ["BEDROOM 2"]
    assert got[0]["value"] == pytest.approx(9.5 * 15, rel=0.03)
    assert "same name" in got[0]["why"] and got[0]["conf"] >= 0.6
    with pytest.raises(similar.NothingSimilar):
        similar.similar_rooms(d[0], sc, drawn, measured=[got[0]["pts"]])


def test_find_similar_walls_of_the_same_thickness(opts):
    opts.set("existing_walls", "include")
    d = walls_plan(window=False, door=False, partition_color=(0, 0, 0))
    drawn = [_f(T8 / 2, 1), _f(T8 / 2, 11)]
    got = similar.similar_walls(d[0], SC, drawn)
    assert len(got) == 3                   # the other three 8" walls
    assert all('8"' in c["why"] for c in got)
    with pytest.raises(similar.NothingSimilar):
        similar.similar_walls(d[0], SC, [_f(5, 5), _f(6, 6)])


def test_find_similar_in_the_app(qapp, win, tmp_path, monkeypatch, opts):
    from PySide6.QtWidgets import QDialog
    from app import autotakeoff_review as atr, similar_ui
    opts.set("existing_walls", "include")
    path = str(tmp_path / "walls.pdf")
    walls_plan(window=False, door=False, partition_color=(0, 0, 0)).save(
        path)
    win.open_path(path)
    v = win._view
    v.apply_marks([(0, "add_line", {
        "pts": [list(_f(T8 / 2, 1)), list(_f(T8 / 2, 11))],
        "color": [0.2, 0.6, 0.2], "width": 3,
        "measure": {"type": "length", "value": 10.0, "unit": "ft",
                    "group": "Drywall 8in"}})])
    it = [i for i in annotate.takeoff_items(v.doc)
          if i["group"] == "Drywall 8in"][0]
    monkeypatch.setattr(v, "selected_refs", lambda: [it["ref"]])

    def accept_all(self):
        for c in self.items:
            c["state"] = "accepted"
        return QDialog.Accepted
    monkeypatch.setattr(atr.ReviewDialog, "exec", accept_all)
    assert win.find_similar() == 3
    items = [i for i in annotate.takeoff_items(v.doc)
             if i["group"] == "Drywall 8in"]
    assert len(items) == 4


def test_ai_takeoff_window_has_the_wall_choices(qapp, win, opts):
    from app.aitakeoff_ui import AITakeoffDialog
    dlg = AITakeoffDialog(win)
    dlg.wall_opts.height.setValue(10.5)
    assert settings.get("ai_wall_height") == 10.5
    dlg.wall_opts.existing.setCurrentIndex(1)
    assert settings.get("existing_walls") == "exclude"
    dlg.wall_opts.boxes["ai_paint_faces"].setChecked(True)
    assert ait.wall_options()["paint_faces"] is True
    assert ait.wall_options()["height"] == 10.5
    dlg.close()


def test_the_engines_load_without_qt():
    code = ("import sys; from app import wall_extras, rcp, similar; "
            "assert 'PySide6' not in sys.modules, 'Qt loaded'")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-c", code], cwd=root,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
