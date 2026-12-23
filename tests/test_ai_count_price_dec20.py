"""The AI does the work, not just answers (Dec 20; the Dec 15 feature
list's #1): from one typed request it counts every tag or every copy of a
symbol across the sheets and puts priced lines on the estimate, each
result waiting for a person to accept, logged and undoable like the rest
of app/aichange.py. Every "AI" here is a fixed reply; no model is called."""
import json

import pytest

fitz = pytest.importorskip("fitz")

from app import aichange as ac, annotate, estimate_lines as el  # noqa: E402

SPOTS = [(150, 150), (260, 210), (330, 330), (420, 180)]


def _symbol(page, x, y):
    page.draw_circle((x, y), 6, color=(0, 0, 0), width=1)
    page.draw_line((x - 6, y), (x + 6, y), color=(0, 0, 0), width=1)
    page.draw_line((x, y - 6), (x, y + 6), color=(0, 0, 0), width=1)


def _job(path, pages=3):
    d = fitz.open()
    for i in range(pages):
        p = d.new_page(width=792, height=612)
        for x, y in SPOTS[: 2 + i]:
            _symbol(p, x, y)
            p.insert_text((x + 9, y + 4), "WP", fontsize=7)
        p.insert_text((560, 560), f"E-10{i} POWER PLAN", fontsize=10)
    d.save(str(path))
    d.close()
    return str(path)


@pytest.fixture
def home(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "home"))
    return tmp_path


def _counts(d, group):
    return [t for t in annotate.takeoff_items(d)
            if t["type"] == "count" and t["group"] == group]


def test_count_label_across_pages_waits_for_review(tmp_path, home):
    d = fitz.open(_job(tmp_path / "e.pdf"))
    items = ac.resolve(d, [{"do": "count_label", "label": "WP",
                            "subject": "Weatherproof receptacles"}], "AI")
    assert items[0]["ok"], items[0]["error"]
    assert items[0]["text"].startswith("Count 9 “Weatherproof receptacles”")
    assert "3 pages" in items[0]["text"]
    step = ac.apply(d, items, "count the WP outlets", "AI")
    got = _counts(d, "Weatherproof receptacles")
    assert len(got) == 9 and all(t.get("pending") for t in got)
    assert annotate.totals_items(d) == []          # in no total until accepted
    assert ac.undo(d, json.loads(json.dumps(step)))["undone"]
    assert _counts(d, "Weatherproof receptacles") == []


def test_count_label_on_named_pages_and_not_found(tmp_path, home):
    d = fitz.open(_job(tmp_path / "e.pdf"))
    ok, missing, bad = ac.resolve(d, [
        {"do": "count_label", "label": "WP", "pages": [1, 2]},
        {"do": "count_label", "label": "GFCI"},
        {"do": "count_label", "label": "WP", "pages": [9]}], "AI")
    assert ok["ok"] and ok["text"].startswith("Count 5 “WP”")
    assert not missing["ok"] and "No “GFCI” was found" in missing["error"]
    assert not bad["ok"] and "no page 9" in bad["error"]


def test_count_like_finds_every_copy_of_the_symbol(tmp_path, home):
    pytest.importorskip("cv2")
    d = fitz.open(_job(tmp_path / "e.pdf"))
    x, y = SPOTS[0]
    items = ac.resolve(d, [{"do": "count_like", "page": 1,
                            "rect": [x - 8, y - 8, x + 8, y + 8],
                            "subject": "Duplex receptacles"}], "AI")
    assert items[0]["ok"], items[0]["error"]
    ac.apply(d, items, "count the outlets", "AI")
    assert len(_counts(d, "Duplex receptacles")) == 9


def test_count_like_refuses_a_page_sized_box(tmp_path):
    d = fitz.open(_job(tmp_path / "e.pdf"))
    it = ac.resolve(d, [{"do": "count_like", "page": 1,
                         "rect": [0, 0, 700, 600]}], "AI")[0]
    assert not it["ok"] and "too big" in it["error"]


def test_count_then_price_in_one_request(tmp_path, home):
    d = fitz.open(_job(tmp_path / "e.pdf"))
    items = ac.resolve(d, [
        {"do": "count_label", "label": "WP", "subject": "WP receptacles"},
        {"do": "add_estimate_line", "desc": "WP receptacle, 20A GFCI",
         "quantity_of": "WP receptacles", "mat": 22.5, "lab": 31.25,
         "code": "26 27 26"},
        {"do": "add_estimate_line", "desc": "Mobilization", "qty": 1,
         "unit": "ls", "sub": 500},
        {"do": "add_estimate_line", "desc": "Ghost", "quantity_of": "Nope"},
    ], "AI (Assistant)")
    assert [i["ok"] for i in items] == [True, True, True, False]
    assert "$53.75/ea" in items[1]["text"]
    assert "counts once you accept them" in items[1]["text"]
    assert "no takeoff group “Nope”" in items[3]["error"]
    step = ac.apply(d, items, "count and price the WP outlets", "AI")
    lines = el.read(d)
    assert [x["desc"] for x in lines] == ["WP receptacle, 20A GFCI",
                                          "Mobilization"]
    wp = lines[0]
    assert wp["link"] == {"name": "WP receptacles", "type": "count",
                          "unit": "ea"}
    assert (wp["mat"], wp["lab"], wp["source"]) == ("22.5000", "31.2500",
                                                    "AI")
    assert len(step["changes"]) == 3
    res = ac.undo(d, json.loads(json.dumps(step)))
    assert res["undone"], res
    assert el.read(d) == [] and _counts(d, "WP receptacles") == []


def test_price_line_links_to_a_group_already_on_the_job(tmp_path, home):
    d = fitz.open(_job(tmp_path / "e.pdf"))
    ac.apply(d, ac.resolve(d, [{"do": "add_measurement", "page": 1,
                                "type": "count", "points": [[100, 100]],
                                "subject": "Panels"}], "AI"), "", "AI")
    it = ac.resolve(d, [{"do": "add_estimate_line", "desc": "Panelboard",
                         "quantity_of": "Panels", "sub": 1800}], "AI")[0]
    assert it["ok"], it["error"]
    assert "counts once" not in it["text"]
    bad = ac.resolve(d, [{"do": "add_estimate_line", "desc": "X"},
                         {"do": "add_estimate_line", "desc": "X", "qty": 1,
                          "mat": -4},
                         {"do": "add_estimate_line", "desc": "X", "qty": 1,
                          "price_from": "web"}], "AI")
    assert [b["ok"] for b in bad] == [False, False, False]


def test_price_from_book(tmp_path, home, monkeypatch):
    d = fitz.open(_job(tmp_path / "e.pdf"))
    monkeypatch.setattr(ac, "_book_price", lambda q: {
        "mat": 3.1, "lab": 12, "eqp": 0, "sub": 0, "unit": "ea",
        "code": "26 27 26.10", "source": "RS 2026 Duplex receptacle"}
        if "duplex" in q.lower() else None)
    a, b = ac.resolve(d, [
        {"do": "add_estimate_line", "desc": "Duplex receptacle", "qty": 12,
         "price_from": "book"},
        {"do": "add_estimate_line", "desc": "Floor box", "qty": 2,
         "price_from": "book"}], "AI")
    assert a["ok"] and "priced from your price database" in a["text"]
    assert "$15.10/ea" in a["text"]
    assert b["ok"] and "no match in your price database" in b["text"]
    ac.apply(d, [a, b], "", "AI")
    duplex = el.read(d)[0]
    assert duplex["code"] == "26 27 26.10"
    assert duplex["source"].startswith("Price book: RS 2026")


def test_vocabulary_and_unknown_list_name_the_new_changes():
    for word in ("count_label", "count_like", "add_estimate_line"):
        assert word in ac.VOCABULARY
    d = fitz.open()
    d.new_page()
    it = ac.resolve(d, [{"do": "fly"}], "AI")[0]
    assert "add_estimate_line" in it["error"]
