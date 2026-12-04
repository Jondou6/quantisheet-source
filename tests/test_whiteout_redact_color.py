"""White-out and redaction colours (Dec 2, Jon: "where is the whiteout in
the desktop software", "need an option to use different colors besides
black"). Made-up drawings only."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import annotate, redaction, settings                     # noqa: E402

WORDS = "Made up note 123"


@pytest.fixture(autouse=True)
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)


def _doc():
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), WORDS, fontsize=12)
    p.insert_text((72, 200), "Keep this line", fontsize=12)
    return d


def _box(page):
    r = page.search_for(WORDS)[0]
    return [r.x0 - 2, r.y0 - 2, r.x1 + 2, r.y1 + 2]


def _fills(page):
    return [tuple(round(c, 2) for c in d["fill"]) for d in page.get_drawings()
            if d.get("fill") is not None]


def test_fill_color_defaults_and_memory():
    assert redaction.fill_color() == (0, 0, 0)
    assert redaction.fill_color([1, 0, 0]) == (1.0, 0.0, 0.0)
    assert redaction.fill_color("junk") == (0, 0, 0)
    assert redaction.fill_color([2, 0, 0]) == (0, 0, 0)       # not a colour
    settings.set("redact_fill", [0.1, 0.25, 0.75])
    assert redaction.fill_color() == (0.1, 0.25, 0.75)


@pytest.mark.parametrize("fill", [(0, 0, 0), (1, 1, 1), (0.85, 0.1, 0.1),
                                  (1.0, 0.85, 0.0)])
def test_redact_in_any_colour_removes_text_and_passes_proof(fill):
    d = _doc()
    pg = d[0]
    assert annotate.apply_op(d, annotate.new_op(
        "add_redact", 0, rect=_box(pg), fill=list(fill)))
    assert WORDS not in pg.get_text()
    assert "Keep this line" in pg.get_text()
    assert tuple(round(c, 2) for c in fill) in _fills(pg)


def test_redact_without_fill_uses_last_pick():
    settings.set("redact_fill", [0.85, 0.1, 0.1])
    d = _doc()
    annotate.apply_op(d, annotate.new_op("add_redact", 0, rect=_box(d[0])))
    assert (0.85, 0.1, 0.1) in _fills(d[0])


def test_whiteout_is_a_white_borderless_markup():
    d = _doc()
    pg = d[0]
    assert annotate.apply_op(d, annotate.new_op(
        "add_rect", 0, rect=_box(pg), whiteout=True, color=[1, 0, 0]))
    a = list(pg.annots())
    assert len(a) == 1 and a[0].type[1] == "Square"
    assert a[0].colors["fill"] == pytest.approx((1, 1, 1))
    assert a[0].colors["stroke"] == pytest.approx((1, 1, 1))
    assert a[0].border.get("width", 0) == 0
    assert a[0].opacity in (-1, 1)                 # fully covers
    assert a[0].info.get("subject") == "White-out"
    assert WORDS in pg.get_text()                  # a markup, not a removal


# ---- desktop wiring ---------------------------------------------------------

QtWidgets = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_redact_box_colour_list_starts_from_picker(qapp):
    from app import redact_color
    d = redact_color.RedactDialog(None, (0.85, 0.1, 0.1))
    assert d.color.currentText() == "Red"
    d = redact_color.RedactDialog(None, (0.3, 0.6, 0.9))      # not in list
    assert d.color.itemText(0) == "Markup colour"
    assert d.fill() == pytest.approx((0.3, 0.6, 0.9))
    settings.set("redact_fill", [1, 1, 1])
    d = redact_color.RedactDialog(None, None)
    assert d.color.currentText() == "White"
    names = [d.color.itemText(i) for i in range(d.color.count())]
    assert names[:2] == ["Black", "White"] and "Yellow" in names


def test_ask_redact_remembers(qapp, monkeypatch):
    from app import redact_color

    def fake_exec(self):
        self.color.setCurrentIndex(self.color.findText("Blue"))
        return 1
    monkeypatch.setattr(redact_color.RedactDialog, "exec", fake_exec)
    assert redact_color.ask_redact() == pytest.approx((0.1, 0.25, 0.75))
    assert redaction.fill_color() == pytest.approx((0.1, 0.25, 0.75))
    monkeypatch.setattr(redact_color.RedactDialog, "exec", lambda self: 0)
    assert redact_color.ask_redact() is None


def test_search_redact_uses_colour(qapp):
    from app.acrobat_dialogs import RedactDialog
    d = _doc()
    dlg = RedactDialog(d, None, picker=(1.0, 0.85, 0.0))
    assert dlg.color.currentText() == "Yellow"
    dlg.text.setText("Made up")
    marks = dlg.marks()
    assert marks and marks[0][2]["fill"] == pytest.approx([1.0, 0.85, 0.0])
    assert redaction.fill_color() == pytest.approx((1.0, 0.85, 0.0))


def test_whiteout_in_toolbar_edit_menu_and_right_click():
    from app import main_window, quickaccess, viewer
    assert viewer.TOOLS["whiteout"] == ("White-out", "rect")
    assert ("Markup", "White-out", "whiteout", None, True) in \
        main_window.TOOL_MENU
    src = open(os.path.join(os.path.dirname(main_window.__file__),
                            "mw_menus.py")).read()
    assert '"White-out"' in src and 'set_tool("whiteout")' in src
    qsrc = open(quickaccess.__file__).read()
    assert 'cmd("White-out Area", "White-out")' in qsrc
    from app import icons
    assert "whiteout" in icons._P
