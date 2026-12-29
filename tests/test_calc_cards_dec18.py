"""The friendly Calculators (Dec 18, chief for Jon: "fold these
calculators into QuantiSheet. The app looks so user friendly. try it"):
a card home with search, the answer first, Imperial / Metric, and new
Tiles & Flooring, Plaster & Stucco, Framing & Lumber, Steel & Rebar
Weight and Unit Converter calculators, plus Concrete's optional bagged and
site-mix lines. Windows, Mac and Linux run the dialog; the web (iPhone,
iPad, Android) runs the same code headless, tried at the end."""
import json
import math
import os
import subprocess
import sys

import pytest

from app import calchome, calcunits as cu, tradecalc as tc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- units
@pytest.mark.parametrize("typed, ft", [
    ("12' 6\"", 12.5), ("12.5", 12.5), ("150\"", 12.5), ("12'-6\"", 12.5),
    ("12 ft 6 in", 12.5), ("12'-6 1/2\"", 12 + 6.5 / 12), ("7/8\"", 0.875 / 12),
    ("", 0.0)])
def test_imperial_lengths_take_feet_inches(typed, ft):
    assert cu.parse_length(typed) == pytest.approx(ft)


def test_metric_lengths_and_small_sizes():
    assert cu.parse_length("3.81", cu.METRIC) == pytest.approx(12.5)
    assert cu.parse_length("3810 mm") == pytest.approx(12.5)
    assert cu.parse_length("381 cm") == pytest.approx(12.5)
    assert cu.parse_inches("25.4", cu.METRIC) == pytest.approx(1.0)
    assert cu.parse_inches("1-1/2") == pytest.approx(1.5)
    assert cu.parse_area("10", cu.METRIC) == pytest.approx(107.639, rel=1e-4)
    with pytest.raises(ValueError):
        cu.parse_length("twelve")


@pytest.mark.parametrize("ft", [0.0, 1.0, 12.5, 37.3125, 1234.56])
def test_metric_round_trip_does_not_drift(ft):
    m = ft * cu.FT_M
    assert cu.parse_length(f"{m!r}", cu.METRIC) == pytest.approx(ft, abs=1e-9)
    # the shown form goes back to the same feet (to the shown precision)
    from app.tradecalc_ui import _UnitTab
    shown = _UnitTab._fmt("len", ft, cu.METRIC)
    back = _UnitTab._fmt("len", _UnitTab._parse("len", shown, cu.METRIC),
                         cu.IMPERIAL)
    assert cu.parse_length(back) == pytest.approx(ft, abs=1 / 16 / 12 + 1e-9)


def test_converter_every_unit_at_once():
    got = dict((u, s) for u, _n, s in cu.convert("length", "12' 6\"", "ft-in"))
    assert got["ft"] == "12.5" and got["in"] == "150" and got["m"] == "3.81"
    vol = dict((u, s) for u, _n, s in cu.convert("volume", "1", "CY"))
    assert vol["CF"] == "27" and vol["m³"] == "0.7646"
    wt = dict((u, s) for u, _n, s in cu.convert("weight", "2000", "lb"))
    assert wt["tons"] == "1" and wt["kg"] == "907.1847"
    area = dict((u, s) for u, _n, s in cu.convert("area", "250", "SF"))
    assert area["squares"] == "2.5"
    with pytest.raises(ValueError):
        cu.convert("weight", "x", "lb")


def test_metric_beside_keeps_the_imperial_words():
    h = ("<b>5.19 cubic yards (CY)</b> with 5% waste (4.94 CY net, 133.3 "
         "cu ft)<br>$22,750.00 total, #4 bars, 16 in o.c., 14 CY/hr")
    m = cu.metric_beside(h)
    assert "5.19 cubic yards (CY) [3.97 m³]" in m
    assert "4.94 CY [3.78 m³]" in m and "133.3 cu ft [3.775 m³]" in m
    # money, bar sizes, rates and plain inches are left alone
    assert "$22,750.00 total" in m and "#4 bars" in m and "14 CY/hr" in m


# ------------------------------------------------------------ new math
def test_tiles():
    r = tc.tiles(200, 12, 12, 0.125, 10, 10, "tiles")
    assert r["net_sf"] == 200 and r["sf_with_waste"] == pytest.approx(220)
    cell = (12.125 * 12.125) / 144
    assert r["tiles"] == math.ceil(220 / cell) == 216
    assert r["boxes"] == 22 and r["adhesive_bags"] == 5 and r["grout_lb"] > 0
    lvp = tc.tiles(500, 48, 7, 0, 10, 20, "sf", grout=False)
    assert lvp["boxes"] == 28 and lvp["grout_lb"] == 0      # 550 / 20
    with pytest.raises(ValueError):
        tc.tiles(100, 0, 12)


def test_plaster_and_stucco():
    r = tc.plaster(500, 0.875, 1, 3, 10)
    wet = 500 * 0.875 / 12 * 1.1
    assert r["wet_cf"] == pytest.approx(wet)
    assert r["dry_cf"] == pytest.approx(wet * 1.3)
    assert r["cement_bags"] == math.ceil(wet * 1.3 / 4)          # 94 lb = 1 cf
    assert r["sand_cy"] == pytest.approx(wet * 1.3 * 3 / 4 / 27)
    assert r["sy"] == pytest.approx(500 / 9)
    metric = tc.plaster(500, 0.875, 1, 3, 10, metric_bags=True)
    assert metric["cement_bags"] < r["cement_bags"]               # 50 kg > 94 lb
    assert tc.parse_mix("1:3") == (1.0, 3.0)
    with pytest.raises(ValueError):
        tc.parse_mix("one to three")


def test_framing_and_lumber():
    w = tc.wood_wall(40, 8, 16, openings=2, corners=2, opening_ft=3,
                     waste_pct=0)
    # 40 ft at 16", 4 per opening (2 kings, 2 jacks: quanticalc 0.3.1)
    assert w["studs"] == 30 + 1 + 8 + 4
    assert w["plate_lf"] == pytest.approx(120)             # bottom + 2 top
    assert w["header_lf"] == pytest.approx(2 * 3.5 * 2)
    j = tc.wood_joists(14, 20, 16, waste_pct=0)
    assert j["joists"] == 16 and j["joist_lf"] == 224 and j["rim_lf"] == 40
    assert tc.board_feet(10, 2, 4, 8) == pytest.approx(53.333, rel=1e-4)
    assert tc.sheets(400, 4, 8, 10)["sheets"] == 14


def test_steel_and_rebar_weight_use_the_existing_math():
    from app import structcalc as sc
    p = tc.plate(0.5, 12, 10, 2)
    assert p["lb_ft"] == pytest.approx(sc.shape_lb_ft("PL1/2x12"))
    assert p["lb"] == pytest.approx(40.83 * 0.5 * 1 * 10 * 2, rel=1e-3)
    r = tc.rebar_weight(4, 20, 10)
    assert r["lb"] == pytest.approx(200 * sc.BARS[4][1])


def test_concrete_bag_line_and_site_mix():
    assert tc.concrete_bags(10, 80) == {"bags": 17, "bag": 80, "bag_cf": 0.6}
    assert tc.concrete_bags(10, 60)["bags"] == 23
    assert tc.concrete_bags(10, 40)["bags"] == 34
    assert tc.concrete_bags(0.6, 80)["bags"] == 1          # not 2
    assert 0.022 < tc.concrete_bags(1, "50kg")["bag_cf"] * cu.CF_M3 < 0.025
    m = tc.site_mix(27, "1:2:3")
    assert m["dry_cf"] == pytest.approx(27 * 1.54)
    assert m["cement_bags"] == math.ceil(27 * 1.54 / 6)
    assert m["stone_cy"] == pytest.approx(27 * 1.54 / 2 / 27)


# --------------------------------------------------------- the dialog
@pytest.fixture
def dlg_cls(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from app import settings
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "_cache", None)
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app.calculators_ui import CalculatorDialog
    return CalculatorDialog


def test_opens_on_the_cards_and_deep_links_still_go_straight(dlg_cls):
    d = dlg_cls(None, None)
    assert d.page == "home" and d.home.isVisibleTo(d) and \
        not d.tabs.isVisibleTo(d)
    titles = [c["title"] for c in d.home.cards]
    for t in ("Concrete", "Brick & Block", "Steel & Rebar", "Plaster & Stucco",
              "Tiles & Flooring", "Paint", "Drywall", "Roofing",
              "Earthwork & Haul", "Aggregate / Asphalt", "Framing & Lumber",
              "Structural", "MEP", "Unit Converter", "More"):
        assert t in titles
    d2 = dlg_cls(None, None, 3)
    assert d2.page == "calc" and d2.tabs.currentIndex() == 3
    assert d2.tabs.tabText(15) == "Haul" and d2.tabs.count() == 36   # + Calculator (Dec 19), + 4 and 5 more (Dec 23), + Spacing, Lumber, Ramp, Egress, Retaining Wall (QuantiCalc 0.6, Dec 28)


def test_every_existing_calculator_opens_from_a_card(dlg_cls):
    d = dlg_cls(None, None)
    reached = set()
    for c in d.home.cards:
        if c["tab"] is None:
            continue
        for t in c["tabs"]:
            d.show_home()
            d.home.buttons[c["key"]].click() if t == c["tab"] else None
            if t != c["tab"]:
                d.open_card(c)
                d.chips[c["tabs"].index(t)].click()
            assert d.page == "calc" and d.tabs.currentIndex() == t
            assert d._tab().out.text()               # an answer at once
            reached.add(t)
    assert reached == set(range(36))                 # all 16 old + 5 new + Calculator (Dec 19) + 4 (Dec 23) + 5 (Dec 28)


def test_cards_use_line_icons_not_emoji(dlg_cls):
    """Dec 18, Jon: "more modern and luxury. too cartoonish"."""
    for key in calchome.ICONS:
        svg = calchome.svg(key)
        assert svg.startswith("<svg") and "stroke=" in svg
    d = dlg_cls(None, None)
    for c in d.home.cards:
        assert c["svg"].startswith("<svg")
    from app.tradecalc_ui import materials
    assert "\U0001F4D0" not in materials("x", [("\U0001F4D0", "1", "a")])


def test_calculators_use_quantisheets_own_theme(dlg_cls):
    """Dec 18, Jon: the calculators in QuantiSheet's own theme colours,
    dark and light, not a separate brand."""
    from app import theme
    from app.calculators_ui import dialog_css
    from app.tradecalc_ui import home_css
    for t in (theme.LIGHT, theme.DARK):
        css = dialog_css(t) + home_css(t)
        for k in ("window", "surface", "text", "accent", "accent_text"):
            assert t[k] in css, k
        for old in ("#0f2b28", "#c9a96a", "#f7f5f0", "#e4ded2"):
            assert old not in css
    d = dlg_cls(None, None)
    assert d.add_btn.objectName() == "calcAdd"
    # the web page carries the same tokens, light and dark
    js = open(os.path.join(ROOT, "web_app", "web-calc.js"),
              encoding="utf-8").read()
    for t, q in ((theme.LIGHT, "--q-bg:"), (theme.DARK, "--q-bg:")):
        assert q + t["window"] in js
        assert "--q-acct:" + t["accent_text"] in js
        assert "--q-ink:" + t["text"] in js
    for old in ("#0f2b28", "#c9a96a", "#f7f5f0", "QUANTISHEET</div>"):
        assert old not in js, old


def test_search_filters_the_cards(dlg_cls):
    d = dlg_cls(None, None)
    d.home.search.setText("stucco")
    assert d.home.shown() == ["plaster"]
    d.home.search.setText("rebar")
    assert "steel" in d.home.shown()
    d.home.search.setText("zzz")
    assert d.home.shown() == []
    assert calchome.matches({"title": "Tiles & Flooring", "subtitle": "",
                             "words": "lvp"}, "LVP")


def test_answer_first_and_big_buttons(dlg_cls):
    d = dlg_cls(None, None, 0)
    for i in range(d.tabs.count()):
        t = d._tab_at(i)
        assert t.v.itemAt(0).widget() is t.out, d.titles[i]
    assert d.add_btn.minimumHeight() >= 44 and d.copy_btn.minimumHeight() >= 44
    assert not d.add_btn.isEnabled()                 # no drawing open
    assert "Copy Results works" in d.add_btn.toolTip()


def test_existing_results_unchanged_in_imperial(dlg_cls):
    d = dlg_cls(None, None, 0)
    # the same answer; since QuantiCalc 0.6 (Dec 28) it is followed by
    # "How it's worked out", each step with its numbers
    assert d.concrete.out.text().startswith(
        "<b>5.19 cubic yards (CY)</b> with 5% waste (4.94 CY net, 133.3 cu "
        "ft)<br>Order: <b>5.25 CY</b> - 1 truck(s) at 10 CY"
        "<br><b>How it's worked out</b><ol")
    assert len(d.concrete.estimate_rows()) == 1      # bags and mix off


def test_metric_is_remembered_and_shown(dlg_cls):
    d = dlg_cls(None, None, 0)
    assert d.units == cu.IMPERIAL
    d.units_box.setCurrentIndex(1)
    assert d.units == cu.METRIC and cu.get() == cu.METRIC
    assert "[3.97 m³]" in d.concrete.out.text()
    assert "[3.97 m³]" in d.copy()
    assert "m²" in d.tiles.out.text() and "mm" in \
        d.tiles.form.labelForField(d.tiles._typed["tile_l"][2]).text()
    # typed sizes convert, so the answer is the same quantity
    assert d.tiles.result()["tiles"] == 216
    d2 = dlg_cls(None, None, 16)                     # remembered
    assert d2.units == cu.METRIC
    d2.set_units(cu.IMPERIAL)
    assert d2.tiles._typed["tile_l"][2].text() == "12"
    assert d2.tiles.result()["tiles"] == 216


def test_concrete_bag_and_site_mix_lines(dlg_cls):
    d = dlg_cls(None, None, 0)
    d.concrete.bags.setCurrentIndex(d.concrete.bags.findData(80))
    t = d.concrete.out.text()
    assert "Bagged mix: <b>" in t and "80 lb" in t
    assert t.startswith("<b>5.19 cubic yards (CY)</b>")      # still first
    rows = d.concrete.estimate_rows()
    assert rows[0][2] == "cy" and rows[1][2] == "bag" and rows[1][1] == \
        math.ceil(5.19 * 27 / 0.6 - 0.2)
    d.concrete.site.setCurrentIndex(1)
    assert "Site mix 1:2:3" in d.concrete.out.text()
    assert [r[0] for r in d.concrete.estimate_rows()][2:] == [
        "Portland cement, site mix", "Concrete sand, site mix",
        "Coarse aggregate, site mix"]


def test_add_to_estimate_rows_for_each_new_calculator(dlg_cls):
    d = dlg_cls(None, None, 16)
    rows = d.tiles.estimate_rows()
    assert rows[0][2:] == ("sf", "09 30 00") and rows[0][1] == \
        pytest.approx(220)
    assert [r[0] for r in rows[1:]] == ["Thinset mortar, 50 lb bags",
                                        "Tile grout"]
    p = d.plaster.estimate_rows()
    assert [r[2:] for r in p] == [("sy", "09 24 00"), ("bag", "09 24 00"),
                                  ("ton", "09 24 00")]
    f = d.framing.estimate_rows()
    assert f[0][2:] == ("ea", "06 11 00") and f[0][1] == 48
    for i, code in ((1, "06 11 00"), (2, "06 10 00"), (3, "06 16 00")):
        d.framing.kind.setCurrentIndex(i)
        assert d.framing.estimate_rows()[0][3] == code
    w = d.weight.estimate_rows()
    assert w[0][2:] == ("lb", "05 50 00")
    d.weight.kind.setCurrentIndex(1)
    assert d.weight.estimate_rows()[0][2:] == ("lb", "03 21 00")
    assert not hasattr(d.convert, "estimate_rows")


def test_add_to_estimate_writes_the_lines(dlg_cls, tmp_path):
    import fitz
    doc = fitz.open()
    doc.new_page()
    d = dlg_cls(None, doc, 17)
    ids = d.add_to_estimate()
    assert len(ids) == 3
    from app import estimate_lines as el
    lines = el.read(doc)
    descs = [x.get("desc") or "" for x in lines]
    assert any("stucco" in t.lower() for t in descs), descs
    assert all(x.get("source") == "Calculators" for x in lines)


# ------------------------------------------------------------- the web
def _web(code, tmp_path):
    pre = ("import sys, json\nsys.path.insert(0, %r)\nfrom app import webqt\n"
           "assert webqt.install(force=True)\n" % ROOT)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               QUANTISHEET_NO_AUTO_PRINTER="1", APPDATA=str(tmp_path),
               LOCALAPPDATA=str(tmp_path), HOME=str(tmp_path),
               USERPROFILE=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path))
    r = subprocess.run([sys.executable, "-c", pre + code], cwd=str(tmp_path),
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_web_gets_the_cards_units_and_new_calculators(tmp_path):
    got = _web("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
out = {}
s = call("calc_open")
out["home"] = [s["ok"], s["page"], [c["title"] for c in s["cards"]], s["units"]]
s = call("calc_tab", tab=16)
out["tiles"] = [s["page"], s["result"], s["can_add"],
                [r.get("label") for r in s["rows"]]]
s = call("calc_units", units="metric")
out["metric"] = [s["units"], s["result"], [r.get("label") for r in s["rows"]]]
s = call("calc_tab", tab=0)
out["concrete"] = [s["result"], s["text"]]
s = call("calc_tab", tab=5)
out["chips"] = s["chips"]
s = call("calc_tab", tab=19)
out["conv"] = [s["can_add"], s["result"]]
s = call("calc_home")
out["back"] = s["page"]
s = call("calc_open", tab=15, units="imperial")
out["deep"] = [s["page"], s["tab"], s["units"]]
print(json.dumps(out))
""", tmp_path)
    ok, page, titles, units = got["home"]
    assert ok and page == "home" and units == "imperial" and len(titles) == 27   # + Calculator (Dec 19), + 6 cards (Dec 23), + 5 cards (Dec 28)
    assert got["tiles"][0] == "calc" and "216 tiles - 22 boxes" in got["tiles"][1]
    assert got["tiles"][2] and "Tile length (in)" in got["tiles"][3]
    assert got["metric"][0] == "metric" and "m²" in got["metric"][1]
    assert "Tile length (mm)" in got["metric"][2]
    assert "[3.97 m³]" in got["concrete"][0] and "[3.97 m³]" in got["concrete"][1]
    assert got["chips"] == [4, 5, 6, 7]
    assert got["conv"][0] is False and "3.81" in got["conv"][1]
    assert got["back"] == "home"
    assert got["deep"] == ["calc", 15, "imperial"]


def test_the_web_page_draws_cards_and_the_entry_points_open_them():
    js = open(os.path.join(ROOT, "web_app", "web-calc.js"),
              encoding="utf-8").read()
    for want in ("function drawHome(", "calc_home", "calc_units",
                 "qsCalcUnits", "grid-template-columns:1fr",
                 "image/svg+xml", "prefers-color-scheme: dark",
                 "var(--q-acct)",
                 "min-height:44px", "Search calculators"):
        assert want in js, want
    for f in ("web-estimate.js", "web-phone.js", "web-qs.js"):
        src = open(os.path.join(ROOT, "web_app", f), encoding="utf-8").read()
        assert "QSCalc.open(0)" not in src, f
    est = open(os.path.join(ROOT, "web_app", "web-estimate.js"),
               encoding="utf-8").read()
    for n in range(16, 21):
        assert f"value='calc:{n}'" in est


def test_the_web_gets_the_feet_inch_keypad_and_new_cards(tmp_path):
    """quanticalc 0.4.0 (Dec 23): Feet-Inch on the Calculator card, and the
    Stairs, Triangles & Rafters and Circles & Arcs cards."""
    got = _web("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
s = call("calc_open")
keys = [c["key"] for c in s["cards"]]
tabs = s["tabs"]
p = call("calc_ftin_open")
for k in ["1", "2", "ft", "6", "in", "3", "/", "8", "+", "4", "ft", "9", "in", "1", "/", "2", "="]:
    p = call("calc_ftin_press", key=k)
q = call("calc_ftin_set", expr="12' x 10'")
st = call("calc_tab", tab=tabs.index("Stairs"))
print(json.dumps([keys, p["expr"], p["value"], p["lines"][:1], q["value"],
                  st["result"]]))
""", tmp_path)
    keys, expr, value, lines, area, stairs = got
    assert {"stairs", "triangle", "circle"} <= set(keys)
    assert expr == "12' 6-3/8\" + 4' 9-1/2\"" and value == "17' 3-7/8\""
    assert lines == ["17.3229 ft"] and area == "120 sq ft"
    assert "14 risers of 7-5/8\"" in stairs
