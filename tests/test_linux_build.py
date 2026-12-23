"""The Linux copy (AppImage, .deb, snap - tools/build_linux.py): its
edition needs no key and no sign-in, only on Linux; files open through
the desktop; the package descriptions are complete."""
import json
import os
import subprocess
import sys

import pytest

from app import betalicense, openfile, pdffirst

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "packaging", "linux")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_linux                                        # noqa: E402


@pytest.fixture
def stamp(tmp_path, monkeypatch):
    """app/data with a build.json of our choosing."""
    data = tmp_path / "app" / "data"
    data.mkdir(parents=True)
    monkeypatch.setattr(betalicense, "__file__",
                        str(tmp_path / "app" / "betalicense.py"))

    def write(body):
        (data / "build.json").write_text(json.dumps(body), encoding="utf-8")
    return write


def test_linux_copy_needs_no_key(stamp, monkeypatch):
    stamp({"edition": "linux", "version": "1.1.61"})
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delenv("QUANTISHEET_BETA", raising=False)
    assert betalicense.edition() == "linux"
    assert betalicense.is_linux() and not betalicense.is_store()
    assert betalicense.required() is False
    assert betalicense.label() == ""


def test_a_windows_build_cannot_be_marked_linux(stamp, monkeypatch):
    """Writing "linux" into a Windows public build's build.json must not
    switch its key off."""
    stamp({"edition": "linux"})
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(betalicense, "store_package_name", lambda: "")
    monkeypatch.delenv("QUANTISHEET_BETA", raising=False)
    assert betalicense.edition() == "public"
    assert not betalicense.is_linux()
    assert betalicense.required() is True


def test_unmarked_linux_build_is_still_public(stamp, monkeypatch):
    stamp({})
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert betalicense.edition() == "public"


def test_linux_copy_starts_without_the_sign_in(monkeypatch):
    """The public source has no app/onboard.py; the built Linux copy
    starts anyway, where any other built copy refuses."""
    import importlib
    from app import main
    real = importlib.import_module

    def no_onboard(name, *a, **k):
        if name == "app.onboard":
            raise ModuleNotFoundError("No module named 'app.onboard'",
                                      name="app.onboard")
        return real(name, *a, **k)
    monkeypatch.setattr(importlib, "import_module", no_onboard)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(betalicense, "is_linux", lambda: True)
    assert main._onboard() is None
    monkeypatch.setattr(betalicense, "is_linux", lambda: False)
    with pytest.raises(ModuleNotFoundError):
        main._onboard()


def test_help_text_says_how_the_linux_copy_updates(monkeypatch):
    from app import legal
    monkeypatch.setattr(betalicense, "is_linux", lambda: True)
    monkeypatch.setattr(betalicense, "is_store", lambda: False)
    text = legal._updates_html()
    assert "AppImage" in text and ".deb" in text
    assert "Microsoft" not in text
    assert "quantisheet.com" in legal._no_contact()


def test_open_file_uses_the_desktop():
    assert openfile.command("/x/a.xlsx", "linux",
                            which=lambda t: "/usr/bin/" + t) == \
        ["/usr/bin/xdg-open", "/x/a.xlsx"]
    assert openfile.command("/x/a.xlsx", "linux", which=lambda t: (
        "/usr/bin/gio" if t == "gio" else None)) == \
        ["/usr/bin/gio", "open", "/x/a.xlsx"]
    assert openfile.command("/x/a.xlsx", "darwin") == ["open", "/x/a.xlsx"]
    assert openfile.command("/x/a", "linux", which=lambda t: None) is None
    ran = []
    assert openfile.open_file("/x/a.eml", "linux",
                              run=lambda cmd, **k: ran.append(cmd)) in (
        True, False)                     # False only with no xdg-open/gio
    started = []
    assert openfile.open_file("C:\\a.eml", "win32", start=started.append)
    assert started == ["C:\\a.eml"]

    def broken(_p):
        raise OSError("no program for this file")
    assert openfile.open_file("C:\\a.eml", "win32", start=broken) is False


def test_default_pdf_app_on_linux():
    calls = []

    class Ok:
        returncode = 0

    def run(cmd, **k):
        calls.append(cmd)
        return Ok()
    assert pdffirst.make_default(None, show=False, platform="linux",
                                 start=run) == "set"
    assert calls[0][1:] == ["default", pdffirst.DESKTOP_FILE,
                            "application/pdf"]

    class No:
        returncode = 3
    assert pdffirst.make_default(None, show=False, platform="linux",
                                 start=lambda cmd, **k: No()) == "other"
    assert os.path.isfile(os.path.join(PKG, pdffirst.DESKTOP_FILE))


def test_launcher_opens_pdfs_and_links():
    with open(os.path.join(PKG, build_linux.APP_ID + ".desktop"),
              encoding="utf-8") as f:
        text = f.read()
    assert "Exec=quantisheet %U" in text
    assert "application/pdf" in text
    assert "x-scheme-handler/quantisheet" in text     # the browser add-on
    assert f"Icon={build_linux.APP_ID}\n" in text


def test_package_descriptions_carry_the_version():
    from app import __version__
    assert build_linux.version() == __version__
    xml = build_linux.metainfo("9.8.7", "2026-12-09")
    assert '<release version="9.8.7" date="2026-12-09"/>' in xml
    assert "@VERSION@" not in xml and "@DATE@" not in xml
    assert "<project_license>AGPL-3.0-only</project_license>" in xml
    ctl = build_linux.deb_control("9.8.7", 1234, "2.39")
    assert "Version: 9.8.7\n" in ctl and "Architecture: amd64\n" in ctl
    assert "libc6 (>= 2.39)" in ctl and ctl.endswith("\n")
    assert "Maintainer: Allstate Services LLC <support@quantisheet.com>" \
        in ctl
    assert "<name>Allstate Services LLC</name>" in xml
    with open(os.path.join(PKG, "snap.yaml"), encoding="utf-8") as f:
        snap = f.read()
    assert 'version: "@VERSION@"' in snap and "confinement: strict" in snap
    # Read Aloud (1.1.68): Lily needs sound in the snap and the .deb
    assert "- audio-playback" in snap
    # the store's review refuses these in meta/snap.yaml (Dec 19)
    assert "\ncontact:" not in snap and "\nwebsite:" not in snap
    assert "libpulse0" in ctl and "speech-dispatcher" in ctl
    # nothing from Google in the Linux packaging (Jon, Dec 9)
    for name in os.listdir(PKG):
        with open(os.path.join(PKG, name), encoding="utf-8") as f:
            assert "google" not in f.read().lower(), name


def test_private_files_stop_the_linux_build(tmp_path):
    data = tmp_path / "_internal" / "app" / "data"
    data.mkdir(parents=True)
    (data / "beta_pubkey.txt").write_text("k")
    build_linux.stamp_linux(str(tmp_path), "1.2.3")
    assert json.loads((data / "build.json").read_text()) == {
        "edition": "linux", "version": "1.2.3"}
    (data / "contacts.sealed").write_text("x")
    with pytest.raises(RuntimeError):
        build_linux.stamp_linux(str(tmp_path), "1.2.3")


@pytest.mark.skipif(not sys.platform.startswith("linux"),
                    reason="the validators are Linux tools")
def test_launcher_file_is_valid():
    import shutil
    exe = shutil.which("desktop-file-validate")
    if not exe:
        pytest.skip("desktop-file-validate is not installed")
    r = subprocess.run([exe, os.path.join(
        PKG, build_linux.APP_ID + ".desktop")], capture_output=True,
        text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_build_computers_gtk_is_left_out():
    """A copy of one distro's GTK 3 inside the AppImage crashes on
    another distro."""
    from test_installer_size_nov25 import _spec_keep
    keep = _spec_keep()
    for name in ("libgtk-3.so.0", "libgdk-3.so.0", os.path.join(
            "PySide6", "Qt", "plugins", "platformthemes", "libqgtk3.so")):
        assert not keep((name, "", "BINARY")), name
    assert keep((os.path.join("PySide6", "Qt", "plugins", "platforms",
                              "libqxcb.so"), "", "BINARY"))


def test_open_and_save_work_without_a_desktop_portal():
    """Chief's snap test (Dec 9): with no portal on the bus the snap's
    Open and Save boxes failed. QuantiSheet then uses Qt's own."""
    from app import filedialogs as fd
    done = []
    sw = lambda **k: fd.use_own_boxes_without_portal(            # noqa: E731
        set_attribute=lambda: done.append(1), **k)
    assert sw(platform="linux", wanted=lambda: True,
              there=lambda: False) is True and done == [1]
    # a portal is there, the portal isn't used, or it isn't Linux: as before
    assert sw(platform="linux", wanted=lambda: True,
              there=lambda: True) is False
    assert sw(platform="linux", wanted=lambda: False,
              there=lambda: False) is False
    assert sw(platform="win32", wanted=lambda: True,
              there=lambda: False) is False
    assert done == [1]
    assert fd.portal_wanted({"SNAP": "/snap/quantisheet/1"})
    assert fd.portal_wanted({"QT_QPA_PLATFORMTHEME": "xdgdesktopportal"})
    if not os.path.exists("/.flatpak-info"):
        assert not fd.portal_wanted({})
    assert fd.portal_there() in (True, False)            # never raises


def test_snap_carries_the_system_libraries_it_needs(tmp_path, monkeypatch):
    """Chief's snap test (Dec 9): ImportError, libGL.so.1. A snap can't
    use the computer's libraries, so the build copies in every one the
    program loads from outside, and stops if one is left."""
    root = tmp_path / "snap"
    (root / "app" / "_internal").mkdir(parents=True)
    host = tmp_path / "host"
    host.mkdir()
    (host / "libGL.so.1").write_text("gl")
    (host / "libGLdispatch.so.0").write_text("dispatch")
    calls = []

    def fake(folder, extra=()):
        calls.append(1)
        have = set(os.listdir(os.path.join(folder, "lib")))
        want = {"libGL.so.1": str(host / "libGL.so.1")}
        if "libGL.so.1" in have:          # libGL needs one more
            want["libGLdispatch.so.0"] = str(host / "libGLdispatch.so.0")
        return {n: p for n, p in want.items() if n not in have}
    monkeypatch.setattr(build_linux, "outside_libs", fake)
    assert build_linux.stage_system_libs(str(root)) == [
        "libGL.so.1", "libGLdispatch.so.0"]

    # one this computer doesn't have either: the build stops
    monkeypatch.setattr(build_linux, "outside_libs",
                        lambda folder, extra=(): {"libmissing.so.9": None})
    with pytest.raises(RuntimeError, match="libmissing.so.9"):
        build_linux.stage_system_libs(str(tmp_path / "snap2"))

    with open(os.path.join(PKG, "snap-launcher.sh"), encoding="utf-8") as f:
        sh = f.read()
    assert 'LD_LIBRARY_PATH="$SNAP/lib' in sh
    # the C library is the base's own, never copied
    assert "libc.so.6" in build_linux.GLIBC


def test_snap_is_not_built_on_a_newer_system(tmp_path, monkeypatch):
    """Libraries from a system newer than the snap's base (Ubuntu 24.04)
    don't load there."""
    monkeypatch.setattr(build_linux.shutil, "which", lambda t: "/usr/bin/" + t)
    monkeypatch.setattr(build_linux.platform, "libc_ver",
                        lambda: ("glibc", "2.41"))
    out, why = build_linux.make_snap("1.2.3", str(tmp_path))
    assert out is None and "Ubuntu 24.04" in why
