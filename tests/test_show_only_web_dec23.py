"""Show Only This Item on the web (Dec 23): the desktop's Show Only This Item
(viewer.isolate_selected) as an Only button on each line of the web takeoff
totals, with Show All. The browser test is tools/web_test/showonly_run.js
(4 sizes)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_web_has_it():
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert 'eye.className = "qsOnly"' in js and 'all.id = "qsShowAll"' in js
    assert '(m.group || "") === state.only' in js
    guide = open(os.path.join(ROOT, "docs", "guide", "guide_src_ios.txt"), encoding="utf-8").read()
    assert "**Only** (beside each line of the totals)" in guide


def test_the_desktop_has_it():
    src = open(os.path.join(ROOT, "app", "viewer.py"), encoding="utf-8").read()
    assert "def isolate_selected(self):" in src
