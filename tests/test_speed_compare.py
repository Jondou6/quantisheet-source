"""tools/speed_compare.py: the side-by-side speed page (made-up times)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import speed_compare as sc                                    # noqa: E402

TIMINGS = {"open in QuantiSheet (window ready)": 0.42,
           "jump to a sheet until drawn, median": 0.004,
           "Find one word on all 1000 sheets (app, listed)": 2.9,
           "zoom to 600 % and pan 12 screens, per screen": 0.002}


def test_template_then_page(tmp_path):
    t = sc.template(str(tmp_path / "stopwatch.csv"))
    text = open(t, encoding="utf-8-sig").read()
    assert "Bluebeam Revu (seconds)" in text
    assert text.count("\n") == 1 + len(sc.STEPS)
    # someone types the stopwatch times in; one cell left blank
    lines = text.splitlines()
    lines[1] = lines[1].split(",")[0] + ",6.5,9,Revu 21"
    lines[2] = lines[2].split(",")[0] + ",0.3,1.2,"
    lines[3] = lines[3].split(",")[0] + ",2.5,,"
    open(t, "w", encoding="utf-8-sig").write("\n".join(lines) + "\n")
    sw, _ = sc.read_stopwatch(t)
    assert sw[sc.STEPS[0][0]] == {"Bluebeam Revu": 6.5, "Adobe Acrobat": 9.0}
    assert sw[sc.STEPS[2][0]] == {"Bluebeam Revu": 2.5}
    md = sc.page(TIMINGS, sw, sheets=1000, when="2026-12-09")
    assert "| Step | QuantiSheet | Bluebeam Revu | Adobe Acrobat |" in md
    assert "| Open the file until the first sheet shows | 0.4 s | 6.5 s " \
           "| 9.0 s |" in md
    assert "| Find one word on every sheet | 2.9 s | 2.5 s | not timed |" \
        in md
    assert "(1000 sheets)" in md and "stopwatch" in md
    # 0.4 s apart on Find is a tie, not a loss
    assert "Against Bluebeam Revu: faster on 1 step(s), slower on 0" in md
    assert "Against Adobe Acrobat: faster on 2 step(s), slower on 0" in md


def test_no_rival_times_says_so_and_main_writes_the_page(tmp_path):
    j = tmp_path / "bigset.json"
    j.write_text(json.dumps(TIMINGS), encoding="utf-8")
    t = sc.template(str(tmp_path / "s.csv"))
    assert sc.main([str(j), t]) == 0
    md = (tmp_path / "speed_compare.md").read_text(encoding="utf-8")
    assert "No other program was timed." in md
    assert "| Step | QuantiSheet |\n" in md and "Bluebeam" not in md
    assert "(1000 sheets)" in md
    assert sc.main([]) == 2
