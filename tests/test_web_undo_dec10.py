"""Undo and Redo for edits in QuantiSheet on the web (Dec 10: the phone and
tablet had none; other PDF programs' phone apps do). tools/web_test/undo_run.js
plays it in a browser at desktop, phone and tablet size; these check the
parts are in place without one."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_the_edit_bar_and_fill_and_sign_have_undo_and_redo():
    edit = _read("web_app", "web-edit.js")
    for need in ('"qsEditUndo"', '"qsEditRedo"', "QSEdit.undo", "QSEdit.redo",
                 "QSEdit.canUndo", "QSEdit.canRedo"):
        assert need in edit, need
    sign = _read("web_app", "web-sign.js")
    assert '"qsSignUndo"' in sign and '"qsSignRedo"' in sign


def test_the_phone_and_tablet_layouts_give_them_icons():
    phone = _read("web_app", "web-phone.js")
    assert "qsEditUndo: SVG(" in phone and "qsEditRedo: SVG(" in phone
    for name in ("web-phone.js", "web-tablet.js"):
        assert re.search(r'"qsEditDelete", "qsEditUndo", "qsEditRedo"', _read("web_app", name)), name


def test_a_page_change_keeps_the_takeoff_as_it_was_for_undo():
    """Pages' Apply and a dragged thumbnail move the takeoff to the new
    pages before the PDF is loaded again; Undo needs it as it was before."""
    edit = _read("web_app", "web-edit.js")
    assert edit.count("const tk = takeoffNow();") == 2
    assert 'reload(out, "the page changes", false, tk)' in edit
    assert 'reload(out, "the moved page", false, tk)' in edit
    takeoff = _read("browser_extension", "takeoff.js")
    assert "snapshot: () =>" in takeoff and "restore: (text) =>" in takeoff


def test_the_guide_says_so_and_marks_it_next_update():
    ios = _read("docs", "guide", "guide_src_ios.txt")
    assert "**Undo** and **Redo** for edits" in ios
    assert "store<w6x" in ios
    tool = _read("tools", "build_web_app.py")
    stage = re.search(r'^WEB_STAGE = "(w\d+[a-z]+)"', tool, re.M).group(1)
    assert stage >= "w6x"
