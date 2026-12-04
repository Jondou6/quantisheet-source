"""Automatic team updates (Dec 3, Jon: "Just do an automatic update. no
clicking"): the automatic check downloads a newer version in the
background, it installs by itself when QuantiSheet closes (a progress
bar, nothing reopens) or at the next start if it didn't (QuantiSheet opens
again). Made-up installer bytes; no network."""
import os
import sys

import pytest

from app import updatecheck
from test_updatecheck import (PAYLOAD, _Stream, expected_launch,  # noqa: F401
                              info, it, own_settings, team)


@pytest.fixture(autouse=True)
def fresh():
    updatecheck._launched = False
    yield
    updatecheck._launched = False


def _ready(tmp_path):
    p = updatecheck.download(info(), folder=str(tmp_path),
                             opener=lambda u: _Stream(PAYLOAD))
    updatecheck.keep_ready(info(), p)
    return p


def test_installs_on_close_without_reopening(team, tmp_path):
    p = _ready(tmp_path)
    ran = []
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="1.1.58") == "9.0.0"
    assert ran == expected_launch(p, updatecheck.CLOSE_SWITCHES)
    if sys.platform != "darwin":
        assert "/SILENT" in ran[0] and "/QSRELAUNCH" not in ran[0]
    # one setup per run: closing again starts nothing more
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="1.1.58") is None
    assert len(ran) == 1


def test_installs_at_start_and_reopens(team, tmp_path):
    p = _ready(tmp_path)
    ran = []
    assert updatecheck.install_ready("start", run=ran.append,
                                     local_version="1.1.58") == "9.0.0"
    assert ran == expected_launch(p, updatecheck.QUIET_SWITCHES)
    if sys.platform != "darwin":
        assert "/QSRELAUNCH" in ran[0]


def test_nothing_when_already_on_that_version(team, tmp_path):
    _ready(tmp_path)
    ran = []
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="9.0.0") is None
    assert ran == [] and updatecheck.ready_update("9.0.0") is None
    from app import settings
    assert settings.get(updatecheck.S_READY) is None     # forgotten


def test_changed_file_never_runs(team, tmp_path):
    p = _ready(tmp_path)
    with open(p, "r+b") as f:
        f.write(b"XX")
    ran = []
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="1.1.58") is None
    assert ran == []


def test_a_failing_setup_is_not_run_forever(team, tmp_path):
    _ready(tmp_path)
    ran = []
    for _ in range(4):
        updatecheck._launched = False      # each a new run of QuantiSheet
        updatecheck.install_ready("start", run=ran.append,
                                  local_version="1.1.58")
    assert len(ran) == updatecheck.MAX_TRIES


def test_turned_off_or_not_team_copy_installs_nothing(team, tmp_path, it):
    from app import settings
    _ready(tmp_path)
    ran = []
    updatecheck.set_enabled(False)
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="1.1.58") is None
    updatecheck.set_enabled(True)
    it(DisableUpdateCheck=True)
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="1.1.58") is None
    assert ran == [] and settings.get(updatecheck.S_READY)


def test_not_team_copy(tmp_path):
    _ready(tmp_path)
    ran = []
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="1.1.58") is None
    assert ran == []


def test_automatic_check_downloads_without_a_notice(qtbot, team, tmp_path,
                                                    monkeypatch):
    from PySide6.QtWidgets import QMainWindow, QWidget
    from app import updatecheck_ui
    w = QMainWindow()
    w.setCentralWidget(QWidget())
    qtbot.addWidget(w)
    # ready_update requires the platform installer name (QuantiSheet-Mac-
    # *.dmg on macOS). A hardcoded .exe never becomes "ready" there, so
    # waitUntil timed out (run 47397633361).
    p = updatecheck.installer_path(info(), str(tmp_path))
    with open(p, "wb") as f:
        f.write(PAYLOAD)
    monkeypatch.setattr(updatecheck, "ready_download", lambda i: None)
    monkeypatch.setattr(updatecheck, "download", lambda i, **k: p)
    updatecheck_ui._show(w, "available", info(), False)
    qtbot.waitUntil(lambda: updatecheck.ready_update("1.1.58") is not None,
                    timeout=5000)
    assert getattr(w, "_update_notice", None) is None     # nothing to click
    # asked by hand still shows the notice
    updatecheck_ui._show(w, "available", info(), True)
    assert w._update_notice is not None


def test_failed_download_tries_again_at_the_next_check(qtbot, team,
                                                       monkeypatch):
    from PySide6.QtWidgets import QMainWindow, QWidget
    from app import settings, updatecheck_ui
    w = QMainWindow()
    w.setCentralWidget(QWidget())
    qtbot.addWidget(w)
    settings.set(updatecheck.S_LAST, 12345.0)

    def boom(i, **k):
        raise OSError("offline")
    monkeypatch.setattr(updatecheck, "ready_download", lambda i: None)
    monkeypatch.setattr(updatecheck, "download", boom)
    updatecheck_ui._show(w, "available", info(), False)
    qtbot.waitUntil(lambda: settings.get(updatecheck.S_LAST) is None,
                    timeout=5000)
    assert updatecheck.due()


def test_previous_version_reinstall_blocks_the_automatic_one(team, tmp_path,
                                                             monkeypatch):
    from app import updatecheck_ui
    _ready(tmp_path)
    old = tmp_path / "old"
    old.mkdir()
    prev = old / "QuantiSheet-Team-Setup-1.1.57.exe"
    prev.write_bytes(b"MZ old")
    monkeypatch.setattr(updatecheck, "previous_installer", lambda: str(prev))
    ran = []
    assert updatecheck_ui.reinstall_previous(None, ask=lambda t: True,
                                             run=ran.append)
    assert updatecheck.install_ready("close", run=ran.append,
                                     local_version="1.1.58") is None
    assert ran == [[str(prev)]]
