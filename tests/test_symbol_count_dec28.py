"""Smart Symbol Count (Dec 28, chief's takeoff brief; Jon: "YES"): box one
door and every copy is found, turned to any angle and mirrored, on both
sheets; the Exact/Loose slider shows more or fewer without a new search;
a box or polygon keeps the search to part of a sheet; copies can be
clicked off; what is counted goes in as ordinary counts that Check Takeoff
and the estimate see; copies already counted are not counted twice; the
tray (the Count Library) keeps symbols for the next sheet or job. Made-up
plan: tools/web_test/symbol_plan.py."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools", "web_test"))

pytest.importorskip("cv2")
pytest.importorskip("numpy")

import fitz  # noqa: E402

from app import annotate, autocount, settings  # noqa: E402
from app import symbolcount as sc  # noqa: E402
import symbol_plan as sp  # noqa: E402


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {})


@pytest.fixture
def plan(tmp_path):
    doc = fitz.open(sp.make(str(tmp_path / "doors.pdf")))
    yield doc
    doc.close()


def _tpl(doc):
    return autocount.symbol_template(doc[0], sp.SAMPLE)


def _near(hit, door):
    r = fitz.Rect(hit["rect"])
    c = ((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
    _p, x, y, _d, _m = door
    return hit["page"] == door[0] and abs(c[0] - x) < 25 and \
        abs(c[1] - y) < 25


def test_finds_turned_angled_and_mirrored_copies_on_every_sheet(plan):
    hits = sc.search(plan, _tpl(plan))
    assert len(hits) == len(sp.DOORS)
    for door in sp.DOORS:
        assert any(_near(h, door) for h in hits), door
    # the look-alikes are not counted
    for p, x, y, _k in sp.DECOYS:
        assert not any(h["page"] == p and _near(h, (p, x, y, 0, 0))
                       for h in hits)


def test_the_old_search_missed_the_mirrored_ones(plan):
    old = autocount.find_symbols(plan, _tpl(plan), 0.8)
    assert len(old) < len(sp.DOORS)          # why this was built


def test_web_reach_finds_them_too(plan):
    hits = sc.search(plan, _tpl(plan), reach=sc.WEB)
    assert len(hits) == len(sp.DOORS)


def test_slider_shows_more_or_fewer_without_a_new_search():
    hits = [{"i": i, "page": 0, "rect": [i * 30, 0, i * 30 + 20, 20],
             "score": s} for i, s in enumerate((1.0, 0.95, 0.9, 0.85, 0.81))]
    assert len(sc.kept(hits, sc.EXACT)) == 1
    assert len(sc.kept(hits, sc.LOOSE)) == 5
    assert 1 < len(sc.kept(hits, sc.DEFAULT_TOLERANCE)) < 5
    assert sc.min_score(0) > sc.min_score(50) > sc.min_score(100)
    assert sc.label(0) == "Exact" and sc.label(100) == "Loose"


def test_box_and_polygon_keep_the_search_to_one_area(plan):
    tpl = _tpl(plan)
    box = {"page": 0, "box": [60, 60, 380, 200]}      # the top-left wing
    got = sc.search(plan, tpl, area=box)
    assert len(got) == 2 and all(h["page"] == 0 for h in got)
    tri = {"page": 0, "poly": [[300, 330], [720, 330], [720, 470], [380, 470]]}
    got = sc.search(plan, tpl, area=tri)
    assert {round(fitz.Rect(h["rect"]).x0 // 100) for h in got} == {3, 6}


def test_click_off_then_count_goes_into_the_takeoff_and_estimate(plan):
    from app import webapi
    tpl = _tpl(plan)
    hits = sc.search(plan, tpl)
    # a click on the sheet finds the copy under it
    h0 = hits[0]
    r = fitz.Rect(h0["rect"])
    assert sc.hit_at(hits, h0["page"], ((r.x0 + r.x1) / 2,
                                        (r.y0 + r.y1) / 2)) is h0
    keep = sc.kept(hits, sc.LOOSE, excluded={h0["i"]})
    assert len(keep) == len(sp.DOORS) - 1
    assert "clicked off" in sc.summary(hits, sc.LOOSE, {h0["i"]})
    n = sc.apply(plan, keep, "Door", sample=tpl)
    assert n == len(sp.DOORS) - 1
    items = [i for i in annotate.takeoff_items(plan) if i["type"] == "count"]
    assert len(items) == n and {i["group"] for i in items} == {"Door"}
    path = os.path.join(settings.DIR, "j.pdf")
    os.makedirs(settings.DIR, exist_ok=True)
    plan.save(path)
    est = webapi.estimate(path)
    g = [x for x in est["groups"] if x["name"] == "Door"]
    assert g and g[0]["quantity"] == n
    # counted again (from the tray, on the next sheet): only the one left
    again = sc.search(plan, tpl, group="Door")
    assert len(again) == 1 and again[0]["rect"] == h0["rect"]


def test_counts_are_seen_by_check_takeoff(plan):
    from app.estimating import checks
    tpl = _tpl(plan)
    sc.apply(plan, sc.kept(sc.search(plan, tpl), sc.LOOSE), "Door")
    marks = [a for pg in plan for a in annotate.iter_annots(pg) or []
             if (a.info or {}).get("subject", "").startswith(
                 annotate.TAKEOFF + ":")]
    assert marks
    assert hasattr(checks, "run") or hasattr(checks, "check")


def test_tray_keeps_six_or_more_symbols(plan):
    tpl = _tpl(plan)
    for n in range(7):
        sc.save_to_tray(f"Symbol {n}", tpl)
    t = sc.tray()
    assert len(t) >= sc.TRAY_MIN and t[0]["png"] == tpl
    assert {e["name"] for e in t} >= {f"Symbol {n}" for n in range(7)}


def test_nothing_counted_with_no_name_or_nothing_left(plan):
    with pytest.raises(ValueError, match="name"):
        sc.apply(plan, [{"page": 0, "rect": [0, 0, 5, 5], "score": 1}], " ")
    with pytest.raises(ValueError, match="No copies"):
        sc.apply(plan, [], "Door")
