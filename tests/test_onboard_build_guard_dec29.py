"""1.1.73 for Windows shipped without the private app/onboard.py and
crashed before its window opened (Dec 29). The build now stops without
it, the built program's own check imports it, and a normal start must
reach the main window."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import build_installer  # noqa: E402


def test_build_stops_without_the_private_files(tmp_path, monkeypatch):
    ob, sealed = tmp_path / "onboard.py", tmp_path / "contacts.sealed"
    monkeypatch.setattr(build_installer, "PRIVATE_REQUIRED",
                        (str(ob), str(sealed)))
    monkeypatch.setattr(build_installer, "PRIVATE_OPTIONAL", ())
    with pytest.raises(RuntimeError,
                       match="onboard.py, contacts.sealed are missing"):
        build_installer.require_onboard()
    ob.write_text("")
    with pytest.raises(RuntimeError, match="contacts.sealed is missing"):
        build_installer.require_onboard()
    sealed.write_text("")
    build_installer.require_onboard()


def test_the_team_build_needs_onboard_and_the_contact_list():
    names = [os.path.basename(f) for f in build_installer.PRIVATE_REQUIRED]
    assert names == ["onboard.py", "contacts.sealed"]


def test_build_runs_the_guard_and_the_launch_check():
    src = open(build_installer.__file__, encoding="utf-8").read()
    run = src[src.index("def run("):]
    assert "require_onboard()" in run
    assert run.index("smoke(exe)") < run.index("launch_check(exe)") \
        < run.index("4/5 built program starts")


def test_launch_check_needs_the_window(tmp_path, monkeypatch):
    monkeypatch.setattr(build_installer, "BUILD", str(tmp_path))
    monkeypatch.setattr(build_installer, "sh", lambda *a, **k: (0, ""))
    with pytest.raises(RuntimeError, match="didn't reach its main window"):
        build_installer.launch_check("QuantiSheet.exe")


def test_frozen_windows_copy_without_onboard_raises(monkeypatch):
    from app import main, betalicense
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(betalicense, "is_linux", lambda: False)
    monkeypatch.setattr(sys, "platform", "win32")
    import importlib
    real = importlib.import_module

    def fake(name, *a, **k):
        if name == "app.onboard":
            e = ModuleNotFoundError("No module named 'app.onboard'")
            e.name = name
            raise e
        return real(name, *a, **k)
    monkeypatch.setattr(importlib, "import_module", fake)
    with pytest.raises(ModuleNotFoundError):
        main._onboard()


def test_smoke_checks_the_sign_in_module():
    src = open(os.path.join(os.path.dirname(__file__), "..", "app",
                            "main.py"), encoding="utf-8").read()
    smoke = src[src.index("def _smoke("):]
    assert 'step("sign-in module", sign_in_module)' in smoke
    assert "_onboard()" in smoke[:smoke.index('step("sign-in module"')]
