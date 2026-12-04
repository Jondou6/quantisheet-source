"""The Store (MSIX) version: packaged detection, an older setup copy is
never removed from the program, and the print helper's sign-in entry left to
Windows' Startup settings. No real package or uninstall is touched."""
from app import packaged, printer_setup, settings


def _cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "cfg" / "s.json"))
    monkeypatch.setattr(settings, "_cache", {})


def test_not_packaged_in_tests():
    packaged._CACHE.clear()
    assert packaged.is_packaged() is False
    packaged._CACHE.clear()


def test_store_copy_never_removes_the_setup_copy():
    """Dec 4 (Jon): the Store copy asked "Remove it now?" and ran the setup
    copy's uninstaller, which then offered to delete the data both copies
    share - a data folder was emptied that way. No offer, no uninstaller
    run from the program, anywhere."""
    import os
    assert not hasattr(packaged, "offer_remove_old")
    app = os.path.dirname(packaged.__file__)
    for name in ("packaged.py", "main.py"):
        src = open(os.path.join(app, name), encoding="utf-8").read()
        code = "\n".join(ln for ln in src.splitlines()
                         if not ln.lstrip().startswith("#"))
        assert "offer_remove_old(" not in code
        assert "Popen" not in code or name == "main.py"
    assert "unins" not in open(os.path.join(app, "main.py"),
                               encoding="utf-8").read()


def test_packaged_print_helper_uses_startup_settings(monkeypatch):
    monkeypatch.setattr(packaged, "is_packaged", lambda: True)
    opened, wrote = [], []
    monkeypatch.setattr(packaged, "open_startup_settings",
                        lambda: opened.append(1) or True)
    monkeypatch.setattr(printer_setup, "_set_run",
                        lambda *a: wrote.append(a))
    monkeypatch.setattr(printer_setup.ph, "ensure_running", lambda: None)
    monkeypatch.setattr(printer_setup, "status", lambda: [])
    said = []
    printer_setup.user_on(log=said.append)
    printer_setup.user_off(log=said.append)
    assert wrote == [] and len(opened) == 2
    assert "Settings > Apps > Startup" in said[0]
