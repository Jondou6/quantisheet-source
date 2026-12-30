"""A sheet's scale checked against its door swings (chief's item 7,
Dec 30): a 3'-0" door is the known object."""
import fitz

from app import door_scale

PPU = 18.0                                     # 1/4" = 1'-0"


def _plan(widths_ft, ppu=PPU):
    d = fitz.open()
    p = d.new_page(width=2592, height=1728)
    sh = p.new_shape()
    for k, w in enumerate(widths_ft):
        cx, cy, r = 100 + k * 150, 300, w * ppu
        sh.draw_line((cx, cy), (cx, cy + r))
        sh.draw_curve((cx + r, cy), (cx + r, cy + r), (cx, cy + r))
    sh.finish(color=(0, 0, 0), width=0.5)
    sh.commit()
    return d


def test_three_foot_doors_verify_the_scale():
    d = _plan([3, 3, 3, 3, 2.5])
    got = door_scale.check(d[0], PPU)
    assert got["verdict"] == "verified" and got["n"] == 4
    assert "3'-0\"" in got["why"]


def test_half_size_print_is_caught():
    d = _plan([3, 3, 3, 3])
    got = door_scale.check(d[0], PPU / 2)      # the scale read for a full print
    assert got["verdict"] == "off" and got["far"]
    assert "6'-0\"" in got["why"] and "2.0x too long" in got["why"]


def test_other_door_widths_are_ok():
    d = _plan([2 + 10 / 12] * 4)
    assert door_scale.check(d[0], PPU)["verdict"] == "ok"


def test_too_few_doors_no_verdict():
    d = _plan([3, 3])
    assert door_scale.check(d[0], PPU)["verdict"] is None


def test_summary_lines():
    lines = door_scale.lines({"A-101": {"doors": door_scale.judge(3.0, 5)},
                              "A-102": {"doors": door_scale.judge(6.0, 5)},
                              "A-103": {"doors": door_scale.judge(None, 0)}})
    assert lines[0] == "Scale checked against doors:"
    assert len(lines) == 3 and "A-102" in lines[2] and "failed" in lines[2]


def test_ai_takeoff_stops_a_sheet_whose_doors_say_the_scale_is_off():
    from app import aitakeoff as ait
    d = _plan([3, 3, 3, 3])
    res = {"unfinished": [], "problems": []}
    rows = [{"page": 0, "number": "A-101", "scale": ("1/8", PPU / 2, "ft"),
             "engines": ["rooms", "walls"], "discipline": "architectural"}]
    ait._grade_scales(d, rows, res)
    assert res["scale_grades"]["A-101"]["doors"]["verdict"] == "off"
    assert rows[0]["engines"] == []                 # not taken off
    assert "doors measure 6'-0\"" in res["unfinished"][0]["why"]
    rows[0].update(scale=("1/4", PPU, "ft"), engines=["rooms", "walls"])
    res = {"unfinished": [], "problems": []}
    ait._grade_scales(d, rows, res)
    assert res["scale_grades"]["A-101"]["doors"]["verdict"] == "verified"
    assert rows[0]["engines"] == ["rooms", "walls"]
