"""Jon, Dec 29: four Calculators were open after clicking Calculators
while QuantiSheet was busy. Each click that arrives while the box is open
(or still being built) now brings that one box to the front instead."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

try:
    from test_gui import win, qapp  # noqa: F401,E402
except Exception:                                         # noqa: BLE001
    pass


def _clicks_while_open(win, monkeypatch, open_it):
    built = []
    real_exec = QDialog.exec

    def exec_(dlg):
        built.append(dlg)
        if len(built) == 1:
            # three more clicks land while the first box is open
            for _ in range(3):
                QTimer.singleShot(0, open_it)
            QTimer.singleShot(50, dlg.reject)
            return real_exec(dlg)
        dlg.reject()
        return 0
    monkeypatch.setattr(QDialog, "exec", exec_)
    open_it()
    QApplication.processEvents()
    return built


def test_four_clicks_one_calculators_box(win, monkeypatch):
    built = _clicks_while_open(win, monkeypatch, lambda: win.calculators())
    assert len(built) == 1
    # closed: the next click opens it again
    built2 = []
    monkeypatch.setattr(QDialog, "exec",
                        lambda d: (built2.append(d), d.reject(), 0)[-1])
    win.calculators(2)
    assert len(built2) == 1
    assert built2[0].tabs.currentIndex() == 2


def test_four_clicks_one_date_calculators_box(win, monkeypatch):
    built = _clicks_while_open(win, monkeypatch,
                               lambda: win.date_calculators())
    assert len(built) == 1


def test_click_while_open_switches_tab(win, monkeypatch):
    seen = []

    def exec_(dlg):
        win.calculators(3)          # Estimate > Beam while it is open
        seen.append((dlg.tabs.currentIndex(), dlg.page))
        return 0
    monkeypatch.setattr(QDialog, "exec", exec_)
    win.calculators()
    assert seen == [(3, "calc")]


def test_show_false_still_builds_fresh(win):
    a = win.calculators(0, show=False)
    b = win.calculators(0, show=False)
    assert a is not b


def test_opens_with_one_calculator_built_and_names_the_rest(win):
    """The freeze itself (1.1.75, 11 s): the window no longer builds all
    36 calculators before it shows; one opened later still gets its
    controls named for screen readers."""
    d = win.calculators("home", show=False)
    assert len(d._lazy) == d.tabs.count() - 1
    i = d.titles.index("Fence")
    d.open_card({"tab": i})
    unnamed = [w for w in __import__("app.a11y", fromlist=["x"])._controls(
        d.fence) if not w.accessibleName()
        and not getattr(w, "text", lambda: "")()]
    assert d.fence is d._tab() and not unnamed
