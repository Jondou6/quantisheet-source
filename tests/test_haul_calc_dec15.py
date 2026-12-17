"""Haul in the Calculators window, and More Calculators (Dec 15, chief
for Jon: on a phone Haul looked like it never totals, because the Civil
Estimate showed its answer below twelve inputs under a "bid $0.00" line;
and four calculators were only reachable from Estimate with a PDF open).
The Haul tab needs no PDF and puts its answer first, on every platform:
Windows, Mac and Linux run this dialog, the web (iPhone, iPad, Android)
runs the same code headless."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _web(code, tmp_path):
    pre = ("import sys, json\nsys.path.insert(0, %r)\nfrom app import webqt\n"
           "assert webqt.install(force=True)\n" % ROOT)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QUANTISHEET_NO_AUTO_PRINTER="1",
               APPDATA=str(tmp_path), LOCALAPPDATA=str(tmp_path), HOME=str(tmp_path),
               USERPROFILE=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path))
    r = subprocess.run([sys.executable, "-c", pre + code], cwd=str(tmp_path),
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_haul_tab_on_the_web_totals_with_no_pdf_and_answer_first(tmp_path):
    got = _web("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
s = call("calc_open", tab=15)
out = {"ok": s["ok"], "tab": s["tab"], "name": s["tabs"][15], "first": s["result"],
       "labels": [r.get("label") for r in s["rows"]]}
miles = [r for r in s["rows"] if r.get("label") == "Haul distance, miles (one way)"][0]
s = call("calc_set", id=miles["id"], value=10)
out["ten"] = s["result"]
out["text"] = s["text"]
print(json.dumps(out))
""", tmp_path)
    assert got["ok"] and got["tab"] == 15 and got["name"] == "Haul"
    # the answer is the window's result box, drawn above the inputs
    assert "per bank CY" in got["first"] and "$22,750.00" in got["first"]
    assert "Bank cubic yards" in got["labels"] and "Trucks (0 = enough)" in got["labels"]
    assert "bid" not in got["first"].lower()
    assert got["ten"] != got["first"] and "per bank CY" in got["ten"]
    assert got["text"].startswith("Haul 5,000 bank CY, 10 mi")


def test_haul_tab_matches_the_civil_estimate_math():
    from app import heavy
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])   # noqa: F841
    from app.calculators_ui import CalculatorDialog
    d = CalculatorDialog(None, None, 15)
    assert d.tabs.tabText(15) == "Haul"
    t = d._tab()
    r = heavy.haul(t.inputs())
    assert f"${r['per_bank_cy']:,.2f} per bank CY" in t.out.text()
    # answer above the inputs on the desktop too
    assert t.v.indexOf(t.out) == 0
    rows = t.estimate_rows()
    assert rows[0][1] == 5000 and rows[0][2] == "CY"
    # More Calculators: Date and Time needs no PDF; Sheathing and Traced
    # Grades say "Open a PDF first" with none open
    names = [a.text() for a in d.more_btn.menu().actions()]
    assert names == ["Date and Time Calculators…", "Wood Sheathing Helper…",
                     "Earthwork From Traced Grades…"]
    assert d.more_actions["sheathing_helper"].toolTip() == "Open a PDF first"


def test_more_calculators_open_the_main_windows_own_dialogs():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QWidget
    app = QApplication.instance() or QApplication([])   # noqa: F841
    from app.calculators_ui import CalculatorDialog
    seen = []

    class Win(QWidget):
        def date_calculators(self):
            seen.append("date")
            return "d"

        def _doc_edited(self):
            pass
    w = Win()
    d = CalculatorDialog(w, None, 0)
    assert d.more_actions["date_calculators"].isEnabled()
    assert not d.more_actions["sheathing_helper"].isEnabled()
    d.more_actions["date_calculators"].trigger()
    assert seen == ["date"]


def test_web_calculators_window_lists_the_other_calculators():
    js = open(os.path.join(ROOT, "web_app", "web-calc.js"), encoding="utf-8").read()
    for name in ("datecalc", "sheathing", "grades"):
        assert f"'d:{name}'" in js or f'"d:{name}"' in js
    est = open(os.path.join(ROOT, "web_app", "web-estimate.js"), encoding="utf-8").read()
    # Estimate's Haul entries open the Haul calculator (answer first, no
    # $0.00 bid line, titled Haul)
    assert "value='calc:15'" in est and "Haul Calculator" in est
    assert "heavy:6'>Haul" not in est
