"""Change Color and Delete an item on the web (Dec 23): the desktop takeoff
panel's Change Color… and Delete (takeoff_tree) on each line of the web
takeoff totals. A recoloured desktop measurement counts as changed, so Save
Job writes it back with its colour (web-jobs.js unchanged()); a deleted one is
erased like any erased desktop measurement. The browser test is
tools/web_test/coldel_run.js (4 sizes)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()


def test_both_have_it():
    tree = _read("app", "takeoff_tree.py")
    assert "def recolor_item(" in tree and "def delete_item(" in tree
    js = _read("browser_extension", "takeoff.js")
    for bit in ("function recolorGroup(", "function deleteGroup(", 'col.className = "qsColor"',
                'del.className = "qsDelete"', 'yes.id = "qsDeleteOk"'):
        assert bit in js, bit
    jobs = _read("web_app", "web-jobs.js")
    assert "deskColor: null" in jobs and "JSON.stringify(m.deskColor)" in jobs


def test_a_saved_colour_goes_back_to_the_desktop():
    from app import webmarks
    src = _read("app", "webmarks.py")
    assert 'm.get("color")' in src and hasattr(webmarks, "color_for")
