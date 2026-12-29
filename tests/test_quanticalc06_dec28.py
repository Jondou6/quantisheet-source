"""QuantiCalc 0.6 in QuantiSheet (Dec 28, chief's two messages; Jon: "YES"):
Stairs to the 2021/2024 IRC or IBC with landings and a drawing, Ramps
(ADA 405 / IBC 1012), Egress (IBC Ch. 10), Spacing & Balusters, Lumber &
Cut List and Retaining Walls; "How it's worked out" numbered steps; the
short disclaimer under every answer and on copied results, and the full
one in the Terms (section 4) and behind the calculators' Disclaimer link.
Every version: the desktop (Windows, Mac, Linux) runs the package itself,
the web build (iPhone, iPad, Android) runs it through webqt."""
import importlib.util
import json
import os
import pkgutil
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_webqt import _run                                  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEW = ("Spacing", "Lumber & Cut List", "Ramp (ADA)", "Egress", "Retaining Wall")


def _read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def test_pinned_to_quanticalc_06_everywhere():
    req = re.search(r"quanticalc @ \S+@([0-9a-f]{40})", _read("requirements.txt"))
    pyp = re.search(r"quanticalc @ \S+@([0-9a-f]{40})", _read("pyproject.toml"))
    assert req and pyp and req.group(1) == pyp.group(1)
    import quanticalc
    major, minor, patch = (int(x) for x in quanticalc.__version__.split(".")[:3])
    assert (major, minor, patch) >= (0, 6, 1)


@pytest.fixture
def dlg():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from app import calculators_ui as C
    return C.CalculatorDialog(None, None, 0)


def _tab_named(d, name):
    for i in range(d.tabs.count()):
        if d.tabs.tabText(i).replace("&&", "&") == name:
            d.tabs.setCurrentIndex(i)
            return d._tab()
    raise AssertionError(name)


def test_new_calculators_open_and_answer(dlg):
    for name in NEW:
        t = _tab_named(dlg, name)
        assert t.out.text(), name


def test_show_your_work_steps(dlg):
    for name in ("Concrete", "Stairs", "Ramp (ADA)", "Egress", "Retaining Wall"):
        t = _tab_named(dlg, name)
        assert t.work_lines(), name
        assert "How it's worked out" in t.out.text() and "<ol" in t.out.text(), name


def test_stairs_ramp_and_retaining_walls_draw(dlg):
    for name in ("Stairs", "Ramp (ADA)", "Retaining Wall"):
        svg = _tab_named(dlg, name).diagram()
        assert svg.lstrip().startswith("<svg") and "<script" not in svg, name


def test_disclaimer_under_every_answer_and_on_copies(dlg):
    from quanticalc.engine import disclaimer
    assert disclaimer.SHORT in dlg.disclaimer.text()
    _tab_named(dlg, "Concrete")
    assert dlg.copy().rstrip().endswith(disclaimer.SHORT)


def test_terms_have_the_calculators_disclaimer():
    from app import legal
    from quanticalc.engine import disclaimer
    t = legal.terms_html()
    # Dec 28: the website's Terms of Use, word for word; its section 5 is
    # the calculators' disclaimer, the same words QuantiCalc shows
    assert "<h3>5. Calculators, Code Checks &amp; Drawings Disclaimer</h3>" in t
    import html
    import re
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", t)).split())
    for p in disclaimer.full("QuantiSheet"):
        assert " ".join(p.split()) in text, p[:60]
    for n, title in ((10, "No warranty"), (11, "Limit of liability"),
                     (15, "Governing law"), (17, "Contact")):
        assert f"<h3>{n}. {title}" in t, n


def test_web_build_ships_every_calculator_module():
    """A module left off tools/web_modules.txt is missing in the browser."""
    import quanticalc
    listed = {ln.strip() for ln in _read("tools", "web_modules.txt").splitlines()
              if ln.strip() and not ln.startswith("#")}
    base = os.path.dirname(quanticalc.__file__)
    for sub in ("engine", "ui"):
        for m in pkgutil.iter_modules([os.path.join(base, sub)]):
            name = f"quanticalc.{sub}.{m.name}"
            assert name in listed, name
    assert importlib.util.find_spec("quanticalc.engine.disclaimer")


def test_web_page_draws_and_disclaims():
    js = _read("web_app", "web-calc.js")
    assert '"OL"' in js and '"LI"' in js                    # the steps
    assert "safeSvg(" in js and "drawSvg(st.svg)" in js     # the drawing
    for bad in ("script", "foreignObject", "image", "use", "a"):
        assert f'"{bad}"' not in js.split("const SVG_OK")[1].split(";")[0]
    assert "calc_disclaimer" in js and "class='disc'" in js


def test_web_runs_the_new_calculators_headless(tmp_path):
    got = _run("""
from app import webapi
call = lambda n, **a: json.loads(webapi.call(n, json.dumps(a)))
st = call("calc_open")
out = {"tabs": st["tabs"]}
i = st["tabs"].index("Stairs")
st = call("calc_tab", tab=i)
out["stairs_svg"] = st.get("svg", "")[:4]
out["stairs_steps"] = "<ol" in st["result"]
for name in ("Ramp (ADA)", "Egress", "Retaining Wall", "Spacing", "Lumber & Cut List"):
    s = call("calc_tab", tab=st["tabs"].index(name))
    out[name] = bool(s["result"])
out["disc"] = call("calc_disclaimer")
print(json.dumps(out))
""", tmp_path)
    for name in NEW:
        assert name in got["tabs"] and got.get(name, True), name
    assert got["stairs_svg"] == "<svg" and got["stairs_steps"]
    d = got["disc"]
    assert d["short"].startswith("Estimates only") and len(d["full"]) == 4
    assert "QUANTISHEET" in d["full"][-1]
