"""Rename an item on the web (Dec 23): the desktop takeoff panel's Rename
(takeoff_tree.rename_item) on each line of the web takeoff totals. A desktop
measurement renamed on the web counts as changed, so Save Job writes it back
under the new name (web-jobs.js unchanged()). The browser test is
tools/web_test/rename_run.js (4 sizes)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_both_have_it():
    tree = open(os.path.join(ROOT, "app", "takeoff_tree.py"), encoding="utf-8").read()
    assert "def rename_item(" in tree
    js = open(os.path.join(ROOT, "browser_extension", "takeoff.js"), encoding="utf-8").read()
    assert "function renameGroup(" in js and 'rn.className = "qsRename"' in js
    jobs = open(os.path.join(ROOT, "web_app", "web-jobs.js"), encoding="utf-8").read()
    assert "{ deskGroup: m.group" in jobs and '(m.group || "") === (m.deskGroup || "")' in jobs
