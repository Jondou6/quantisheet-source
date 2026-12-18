"""Screen readers can read a box a ribbon command opens (Chief, Dec 18:
UI Automation saw only the title bar of Count's "What are you counting?"
box and of the first-run card).

With an assistive tool connected, a command runs just after the press
returns, so the box isn't waiting inside the screen reader's press.
Without one, commands run at once, as before. Made-up data only."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtGui import QAction                                 # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox           # noqa: E402

from app import a11y, settings                                    # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_runs_at_once_without_a_screen_reader(qapp, monkeypatch):
    monkeypatch.setattr(a11y, "assistive_tool_on", lambda: False)
    ran = []
    assert a11y.run_command(lambda: ran.append(1)) is False
    assert ran == [1]


def test_put_off_while_a_screen_reader_is_on(qapp, monkeypatch):
    monkeypatch.setattr(a11y, "assistive_tool_on", lambda: True)
    ran = []
    assert a11y.run_command(lambda: ran.append(1)) is True
    assert ran == []                    # not inside the press
    qapp.processEvents()
    assert ran == [1]                   # a moment later


def test_assistive_tool_on_is_a_plain_bool(qapp):
    assert a11y.assistive_tool_on() in (True, False)


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", None)
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    monkeypatch.setenv("QUANTISHEET_SMOKE", "1")
    from app.main_window import MainWindow
    w = MainWindow()
    yield w
    w.close()
    w.deleteLater()
    qapp.processEvents()


def test_ribbon_command_waits_for_the_press_to_return(win, qapp,
                                                      monkeypatch):
    """A command made like every ribbon / menu command (_act) runs after
    the press when a screen reader is on, at once when not."""
    ran = []
    a = win._act(win.menuBar(), "Probe Command", None,
                 lambda: ran.append("ran"), needs_doc=False)
    assert isinstance(a, QAction)
    monkeypatch.setattr(a11y, "assistive_tool_on", lambda: True)
    a.trigger()
    assert ran == []
    qapp.processEvents()
    assert ran == ["ran"]
    monkeypatch.setattr(a11y, "assistive_tool_on", lambda: False)
    a.trigger()
    assert ran == ["ran", "ran"]


def test_count_tool_goes_through_it(win, qapp, monkeypatch):
    """Count is one of those commands, so its question opens after the
    press returns."""
    calls = []
    monkeypatch.setattr(type(win), "set_tool",
                        lambda self, t, ask=True: calls.append(t))
    monkeypatch.setattr(a11y, "assistive_tool_on", lambda: True)
    act = win._tool_actions["count"]
    act.setEnabled(True)                # no PDF open in the test
    act.trigger()
    assert calls == []
    qapp.processEvents()
    assert calls == ["count"]
