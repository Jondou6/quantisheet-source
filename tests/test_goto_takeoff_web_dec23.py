"""Go to and Take Off on the web (Dec 23): the desktop takeoff panel's Go to
and Take Off (takeoff_tree) on each line of the web takeoff totals. Go to
steps through that name's measurements, page by page; Take Off puts the name
back and picks its tool. The browser test is tools/web_test/goto_run.js
(4 sizes)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_both_have_it():
    tree = open(os.path.join(ROOT, "app", "takeoff_tree.py"), encoding="utf-8").read()
    assert 'm.addAction("Take Off"' in tree and 'm.addAction("Go to"' in tree
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    for bit in ("function goToGroup(", "function takeOffMore(", 'go.className = "qsGoTo"',
                'tk.className = "qsTakeOff"', "scrollPageIntoView({ pageNumber: m.page + 1"):
        assert bit in js, bit
