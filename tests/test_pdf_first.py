"""PDF-first mode (plan item 9): Just PDFs is the first choice, hides the
takeoff and estimating tabs, and brings them back in one click. The
default-PDF-app helper only ever opens Windows' own page. Made-up files."""
import os

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtWidgets import QApplication, QMessageBox           # noqa: E402

from app import pdffirst, quickaccess as QA, settings             # noqa: E402

KEEP = {"Home", "PDF Management", "Markup", "Review", "Tools", "Help"}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")       # no background jobs
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1300, 900)
    w.show()
    doc = fitz.open()
    doc.new_page(width=612, height=792).insert_text((72, 72), "Example letter")
    doc.save(str(tmp_path / "letter.pdf"))
    assert w.open_path(str(tmp_path / "letter.pdf"))
    yield w
    w._dirty = False
    w.close()


def _showing(w):
    return {n for n, p in w.ribbon.pages.items() if p.tab_button.isVisible()}


def test_just_pdfs_is_the_first_choice():
    assert list(QA.ROLES)[0] == pdffirst.KEY
    assert QA.ROLES[pdffirst.KEY]["label"] == "Just PDFs"


def test_just_pdfs_shows_only_the_pdf_tabs(win):
    w = win
    QA.apply_role(w, pdffirst.KEY)
    assert _showing(w) == KEEP & set(w.ribbon.pages)
    assert w.quick_bar.names()[:3] == ["Open", "Save", "Print"]
    assert pdffirst.MORE in w.quick_bar.names()
    assert not w.command(pdffirst.MORE).isChecked()


def test_takeoff_and_estimating_is_one_click_away_and_back(win):
    w = win
    QA.apply_role(w, pdffirst.KEY)
    a = w.command(pdffirst.MORE)
    a.trigger()
    assert {"Takeoff", "Estimate"} <= _showing(w)
    assert w.ribbon.current() == "Takeoff" and a.isChecked()
    a.trigger()                                  # and back, from Takeoff
    assert _showing(w) == KEEP & set(w.ribbon.pages)
    assert w.ribbon.current() == "Home" and not a.isChecked()


def test_other_roles_keep_their_tabs_and_the_button_just_goes_there(win):
    w = win
    QA.apply_role(w, pdffirst.KEY)
    w.command(pdffirst.MORE).trigger()
    QA.apply_role(w, "estimator")
    assert not settings.get(pdffirst.S_MORE)     # a new role starts clean
    assert {"Takeoff", "Estimate"} <= _showing(w)
    a = w.command(pdffirst.MORE)
    assert a.isChecked()
    a.trigger()
    assert a.isChecked() and w.ribbon.current() == "Takeoff"
    assert {"Takeoff", "Estimate"} <= _showing(w)


def test_default_app_opens_windows_own_page_and_changes_nothing(win):
    w = win
    opened = []
    got = pdffirst.make_default(w, show=False, platform="win32",
                                read=lambda: "SomeOther.Document",
                                start=opened.append)
    assert got == "opened" and opened == ["ms-settings:defaultapps"]
    opened.clear()
    got = pdffirst.make_default(w, show=False, platform="win32",
                                read=lambda: "QuantiSheet.pdf",
                                start=opened.append)
    assert got == "already" and not opened
    assert pdffirst.make_default(w, show=False, platform="darwin",
                                 start=opened.append) == "other"
    assert not opened

    def boom(_):
        raise OSError("no settings app")
    assert pdffirst.make_default(w, show=False, platform="win32",
                                 read=lambda: "", start=boom) == "failed"


def test_default_app_reads_as_not_ours_when_unreadable():
    def boom():
        raise OSError("no key")
    assert pdffirst.default_pdf_app(boom) == ""
    assert not pdffirst.is_default(boom)
    assert pdffirst.is_default(lambda: "QuantiSheet.Server.pdf")


def test_welcome_lists_just_pdfs_first(win):
    from PySide6.QtWidgets import QPushButton
    dlg = QA.WelcomeDialog(win)
    first = dlg.findChildren(QPushButton)[0]
    assert first.text().startswith("Just PDFs")
    dlg.pick(pdffirst.KEY)
    assert settings.get(QA.S_ROLE) == pdffirst.KEY
    assert "Takeoff" not in _showing(win)


def test_left_bar_follows_the_role_too(win):
    from app.ribbon import clean
    w = win
    QA.apply_role(w, pdffirst.KEY)
    names = [clean(a.text()) for a in w.layouts.rail_actions]
    assert "Edit Text" in names and "Length" not in names
