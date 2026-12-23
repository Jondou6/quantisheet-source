"""Electrical (voltage drop, wire size, conduit fill) and ductwork
calculators (Dec 12).
The expected numbers are worked by hand from the NEC tables."""
import os
import sys

import fitz
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import estimate_lines as el, mepcalc as mep  # noqa: E402

try:
    from test_gui import win, qapp  # noqa: F401,E402
except Exception:                                         # noqa: BLE001
    pass


def test_voltage_drop_single_and_three_phase():
    # 16 A on #12 copper, 100 ft, 120 V: 2 x 12.9 x 16 x 100 / 6530
    r = mep.voltage_drop("12", "copper", 16, 100, 120, 1)
    assert r["volts"] == pytest.approx(6.3216, abs=1e-3)
    assert r["pct"] == pytest.approx(5.268, abs=1e-3)
    assert r["ampacity"] == 20 and r["ok_ampacity"]       # 240.4(D)
    # three phase uses 1.732, aluminum K = 21.2, two sets halve it
    t = mep.voltage_drop("4/0", "aluminum", 200, 300, 480, 3, sets=2)
    assert t["volts"] == pytest.approx(3 ** .5 * 21.2 * 200 * 300 /
                                       (211600 * 2))
    assert t["ampacity"] == 360
    assert not mep.voltage_drop("14", "copper", 20, 50, 120)["ok_ampacity"]
    with pytest.raises(ValueError):
        mep.voltage_drop("13", "copper", 20, 50, 120)
    with pytest.raises(ValueError):
        mep.voltage_drop("12", "copper", -1, 50, 120)


def test_wire_size_by_ampacity_and_by_drop():
    short = mep.wire_for_load(40, 20, 240, 1, "copper", 3)
    assert short["size"] == "8" and short["by"] == "ampacity"
    long_ = mep.wire_for_load(20, 250, 120, 1, "copper", 3)
    assert long_["size"] == "4" and long_["by"] == "voltage drop"
    assert long_["smallest_for_amps"] == "12"
    assert long_["drop"]["pct"] <= 3
    # 100 A: 60 C terminations unless listed for 75 C (NEC 110.14(C);
    # quanticalc 0.3.1)
    assert mep.wire_for_load(100, 10, 240, 1, "aluminum")["size"] == "1/0"
    assert mep.wire_for_load(100, 10, 240, 1, "aluminum",
                             terminals="75")["size"] == "1"
    with pytest.raises(ValueError, match="parallel"):
        mep.wire_for_load(800, 10, 480, 3)


def test_conduit_fill():
    # three 4/0 and a #4 ground: 1.0535 sq in, 40% of 2" EMT (3.356) fits
    r = mep.conduit_fill("EMT", [("4/0", 3), ("4", 1)])
    assert r["trade_size"] == "2" and r["ok"] and r["limit_pct"] == 40
    assert r["wire_area"] == pytest.approx(3 * 0.3237 + 0.0824)
    over = mep.conduit_fill("EMT", [("4/0", 3), ("4", 1)], "1-1/2")
    assert not over["ok"] and over["pct"] > 40
    assert mep.conduit_fill("PVC Schedule 40", [("12", 1)])["limit_pct"] \
        == 53
    assert mep.conduit_fill("EMT", [("10", 2)])["limit_pct"] == 31
    with pytest.raises(ValueError):
        mep.conduit_fill("EMT", [("750", 30)])
    with pytest.raises(ValueError):
        mep.conduit_fill("EMT", [])


def test_duct_sheet_metal():
    r = mep.duct(24, 12, 100, seams_pct=0)
    assert r["sf"] == pytest.approx(600) and r["gauge"] == 24
    assert r["lb"] == pytest.approx(600 * 1.156) and r["joints"] == 20
    big = mep.duct(60, 30, 10, liner=True, wrap=True)
    assert big["gauge"] == 20 and big["liner_sf"] == pytest.approx(150)
    assert big["wrap_sf"] == pytest.approx((15 + 1) * 10)
    rnd = mep.duct(12, 0, 10, "round", seams_pct=0)
    assert rnd["gauge"] == 26 and rnd["sf"] == pytest.approx(3.14159 * 10,
                                                            abs=1e-3)


def test_tabs_add_to_estimate(win, tmp_path):
    dd = fitz.open()
    dd.new_page()
    path = tmp_path / "job.pdf"
    dd.save(path)
    dd.close()
    assert win.open_path(str(path))
    d = win.calculators(13, show=False)
    assert d.tabs.tabText(13) == "Electrical"
    assert d.tabs.tabText(14) == "Ductwork"
    e = d.electrical
    assert "V drop" in e.out.text()
    e.kind.setCurrentIndex(e.kind.findData("size"))
    e.amps.setValue(20)
    e.length.setValue(250)
    assert e.out.text().startswith("<b>4 copper</b>")
    e.kind.setCurrentIndex(e.kind.findData("fill"))
    e.wires.setText("3 x 4/0, 1 x #4")
    assert "2\" EMT</b> fits" in e.out.text()
    ids = d.add_to_estimate()
    rows = [el.get(win._view.doc, i) for i in ids]
    assert [r["code"] for r in rows] == ["26 05 33", "26 05 19", "26 05 19"]
    e.wires.setText("three x 12")
    assert "count x size" in e.out.text()
    d.tabs.setCurrentIndex(14)
    assert "24 ga galvanized" in d.duct.out.text()
    assert len(d.add_to_estimate()) == 1
    assert d.copy().startswith("Ductwork (24x12 duct) - ")


def test_the_web_version_ships_the_new_calculators():
    """The web, iPhone, iPad and Android build ships only the modules in
    tools/web_modules.txt; the Calculators there are the desktop's own."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mods = open(os.path.join(root, "tools", "web_modules.txt")).read().split()
    assert "app.mepcalc" in mods and "app.calculators_ui" in mods
