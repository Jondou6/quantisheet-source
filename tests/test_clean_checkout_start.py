"""Dec 5 (Chief, PR 19): app/onboard.py is private and never in the
repository (.gitignore), so a clean clone must still start."""
import sys

import pytest


def _hide_onboard(monkeypatch):
    import importlib
    real = importlib.import_module

    def fake(name, *a, **k):
        if name == "app.onboard":
            raise ModuleNotFoundError("No module named 'app.onboard'",
                                      name="app.onboard")
        return real(name, *a, **k)
    monkeypatch.setattr(importlib, "import_module", fake)


def test_clean_checkout_starts_without_onboard(monkeypatch):
    from app import main                          # the entry point imports
    _hide_onboard(monkeypatch)
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert main._onboard() is None                # sign-in skipped


def test_built_copy_without_onboard_refuses(monkeypatch):
    from app import main
    _hide_onboard(monkeypatch)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    with pytest.raises(ModuleNotFoundError):
        main._onboard()


def test_onboard_is_still_kept_out_of_the_repository():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, ".gitignore"), encoding="utf-8") as f:
        assert "app/onboard.py" in f.read().split()
