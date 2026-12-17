"""Count Symbol on the web (Dec 12, Jon: "build it all" -
automatic symbol detection): the calls web-count.js
makes (app/webapi_count.py), run here with the desktop's matcher. Made-up
power plan (tools/web_test/count_plan.py)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools", "web_test"))

pytest.importorskip("cv2")
pytest.importorskip("numpy")

import fitz  # noqa: E402

from app import annotate, settings, webapi  # noqa: E402
from app import webapi_count as wc  # noqa: E402
import count_plan  # noqa: E402


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {})


def _plan(tmp_path):
    p = str(tmp_path / "outlets.pdf")
    count_plan.make(p)
    return p


# the outlet at (100, 100) from the top left, in the PDF's own units (from
# the bottom left), as PDF.js reports a dragged box
BOX = [88, 612 - 112, 112, 612 - 88]


def test_finds_every_outlet_and_not_the_box(tmp_path):
    got = wc.count_find(_plan(tmp_path), 0, BOX)
    assert len(got["hits"]) == 5 and got["pages"] == 1
    assert all(h["band"] == "high" and h["thumb"] for h in got["hits"])


def test_count_goes_in_as_the_desktops_own(tmp_path):
    p = _plan(tmp_path)
    got = wc.count_find(p, 0, BOX)
    out = str(tmp_path / "out.pdf")
    keep = [h["i"] for h in got["hits"]][:4]
    r = wc.count_add(p, out, "Duplex Outlet", keep)
    assert r["added"] == 4 and r["group"] == "Duplex Outlet"
    doc = fitz.open(out)
    items = [i for i in annotate.takeoff_items(doc) if i["type"] == "count"]
    assert len(items) == 4 and {i["group"] for i in items} == {"Duplex Outlet"}
    doc.close()
    est = webapi.estimate(out)
    g = [x for x in est["groups"] if x["name"] == "Duplex Outlet"]
    assert g and g[0]["quantity"] == 4


def test_plain_answers(tmp_path):
    p = _plan(tmp_path)
    with pytest.raises(ValueError, match="too big"):
        wc.count_find(p, 0, [0, 0, 700, 500])
    with pytest.raises(ValueError, match="page"):
        wc.count_find(p, 3, BOX)
    wc.count_find(p, 0, BOX)
    with pytest.raises(ValueError, match="name"):
        wc.count_add(p, str(tmp_path / "o.pdf"), "  ")
    with pytest.raises(ValueError, match="ticked"):
        wc.count_add(p, str(tmp_path / "o.pdf"), "Outlet", [])
    settings._cache["picture_count"] = False
    with pytest.raises(ValueError, match="turned off"):
        wc.count_find(p, 0, BOX)


def test_shipped_on_the_web():
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read().split()
    for m in ("app.webapi_count", "app.autocount", "app.uncounted"):
        assert m in mods
    assert "count_find" in webapi.CALLS and "count_add" in webapi.CALLS
    src = open(os.path.join(ROOT, "tools", "build_web_app.py")).read()
    assert src.count('"web-count.js"') == 2
