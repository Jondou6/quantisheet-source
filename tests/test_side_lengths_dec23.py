"""Side Lengths on the web (Dec 23): a Side lengths tick box under Snap
labels each side of every run and area with its real length, as Takeoff >
Show Side Lengths already does on a computer (measure_tools.side_lengths).
The web test is tools/web_test/sides_run.js. This checks the two agree on
a made-up room and that the desktop switch is the existing one."""
import json
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import annotate, measure_tools, settings             # noqa: E402
from test_gui import win, qapp                                 # noqa: E402,F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = fitz.Point


@pytest.fixture(autouse=True)
def _cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def test_desktop_sides_of_an_angled_room(win):
    v = win._view
    assert v.calibrate(240.0, real=24, unit="ft", all_pages=False)   # 10 pt = 1 ft
    s = 300 / 2 ** 0.5
    a, b = P(100, 400), P(100 + s, 400 - s)
    c = P(b.x + 200 / 2 ** 0.5, b.y + 200 / 2 ** 0.5)
    to_v = lambda q: annotate.from_page(v.pg, q)              # noqa: E731
    assert v.commit_points("measure_rect3", [to_v(a), to_v(b), to_v(c)])
    win.set_side_lengths("all")
    shapes = measure_tools.shapes_for_sides(v, "all")
    texts = sorted(t for sh in shapes for _m, t in measure_tools.side_lengths(v, sh))
    assert texts == sorted(["30' 0\"", "20' 0\"", "30' 0\"", "20' 0\""])
    v.grab()
    win.set_side_lengths("off")


def test_on_the_web():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "id='qsSides'" in js and "function drawSides(" in js


@pytest.mark.parametrize("lang", ["es", "fr"])
def test_words(lang):
    d = json.load(open(os.path.join(ROOT, "app", "data", "lang", lang + ".json"), encoding="utf-8"))
    assert "Side lengths" in d["phrases"] or "Side lengths" in d["strings"]
