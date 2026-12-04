"""macOS port (Dec 4): the Mac branches, checked on any system by
pretending to be macOS (monkeypatch sys.platform). Windows behaviour is
checked to be unchanged where it matters."""
import base64
import json
import os
import sys

import pytest

from app import (brand_paths, browserhost, mackeychain, pdfa, secretstore,
                 sigstore, updatecheck)


class FakeKeychain:
    """Stands in for /usr/bin/security: an in-memory Keychain."""

    def __init__(self):
        self.items = {}
        self.calls = []

    def __call__(self, args, stdin=None):
        self.calls.append(list(args))

        class R:
            returncode = 0
            stdout = ""
            stderr = ""
        r = R()
        key = (args[args.index("-s") + 1], args[args.index("-a") + 1]) \
            if "-s" in args else None
        if args[0] == "find-generic-password":
            if key in self.items:
                r.stdout = self.items[key] + "\n"
            else:
                r.returncode = 44
        elif args == ["-i"] and "add-generic-password" in (stdin or ""):
            import shlex
            parts = shlex.split(stdin)
            key = (parts[parts.index("-s") + 1],
                   parts[parts.index("-a") + 1])
            self.items[key] = parts[parts.index("-X") + 1]   # hex
        return r


@pytest.fixture
def keychain(monkeypatch):
    fake = FakeKeychain()
    monkeypatch.setattr(mackeychain, "_run", fake)
    monkeypatch.setattr(mackeychain, "_key_cache", None)
    return fake


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


# ---- Keychain ---------------------------------------------------------------
def test_keychain_key_made_once_and_kept(keychain):
    k1 = mackeychain.key()
    assert len(k1) == 32
    monkeypatch_cache = mackeychain._key_cache
    mackeychain._key_cache = None
    assert mackeychain.key() == k1           # read back, not made again
    adds = [c for c in keychain.calls if c == ["-i"]]   # security -i
    assert len(adds) == 1
    assert monkeypatch_cache == k1


def test_keychain_roundtrip(keychain):
    blob = mackeychain.protect(b"hello", aad=b"x")
    assert blob.startswith(b"QSKC1") and b"hello" not in blob
    assert mackeychain.unprotect(blob, aad=b"x") == b"hello"
    with pytest.raises(Exception):
        mackeychain.unprotect(blob, aad=b"other")


def test_secretstore_mac_uses_keychain(monkeypatch, mac, keychain, tmp_path):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    assert secretstore.available()
    secretstore.set_secret("tok", "s3cret")
    stored = settings.get("tok")
    assert stored.startswith("keychain:") and "s3cret" not in stored
    assert secretstore.get_secret("tok") == "s3cret"


def test_secretstore_linux_still_plain(monkeypatch, tmp_path):
    from app import settings
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    assert not secretstore.available()
    secretstore.set_secret("tok", "plain")
    assert settings.get("tok") == "plain"


def test_secretstore_windows_prefix_unchanged(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert secretstore.prefix() == "dpapi:"


def test_sigstore_mac_encrypted_with_own_magic(monkeypatch, mac, keychain,
                                               tmp_path):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    data = {"strokes": [[[0, 0], [1, 1]]]}
    sigstore.save("signature", data)
    body = open(sigstore.path("signature"), "rb").read()
    assert body.startswith(sigstore.MAGIC_KEYCHAIN)
    assert b"strokes" not in base64.b64decode(body[len(
        sigstore.MAGIC_KEYCHAIN):])
    assert sigstore.load("signature") == data


def test_sigstore_linux_plain(monkeypatch, tmp_path):
    from app import settings
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    sigstore.save("initials", {"strokes": [[[0, 0], [2, 2]]]})
    assert open(sigstore.path("initials"), "rb").read().startswith(
        sigstore.MAGIC_PLAIN)


# ---- folders ----------------------------------------------------------------
def test_brand_paths_mac(monkeypatch, mac):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    assert brand_paths.local_dir() == os.path.join(
        os.path.expanduser("~"), "Library", "Application Support",
        "QuantiSheet")


def test_brand_paths_windows_unchanged(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\x\AppData\Local")
    assert brand_paths.local_dir() == os.path.join(
        r"C:\Users\x\AppData\Local", "QuantiSheet")


# ---- updates ----------------------------------------------------------------
def test_update_names_mac(monkeypatch, mac):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    p = updatecheck.installer_path({"version": "1.2.0"}, "/dl")
    assert p == os.path.join("/dl", "QuantiSheet-Mac-1.2.0.dmg")
    assert updatecheck.download_dir().endswith(os.path.join(
        "Library", "Caches", "QuantiSheet", "updates"))


def test_update_names_windows_unchanged(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert updatecheck.installer_path({"version": "1.2.0"}, "/dl") == \
        os.path.join("/dl", "QuantiSheet-Team-Setup-1.2.0.exe")


def _manifest(**extra):
    m = {"channel": updatecheck.CHANNEL, "version": "9.9.9",
         "url": f"https://{updatecheck.UPDATE_HOST}/team/QuantiSheet-Team-"
                "Setup-9.9.9.exe",
         "sha256": "a" * 64, "size": 1000}
    m.update(extra)
    return m


def _signed(m):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import \
        Ed25519PrivateKey
    from app.betalicense import _b64e
    k = Ed25519PrivateKey.generate()
    pub = _b64e(k.public_key().public_bytes_raw())
    sig = _b64e(k.sign(updatecheck.signed_bytes(m)))
    return json.dumps({"manifest": m, "sig": sig}).encode(), pub


def test_update_mac_needs_mac_asset(monkeypatch, mac):
    raw, pub = _signed(_manifest())
    with pytest.raises(updatecheck.UpdateError):
        updatecheck.parse_manifest(raw, pub)


def test_update_mac_picks_dmg(monkeypatch, mac):
    mac_url = f"https://{updatecheck.UPDATE_HOST}/team/QuantiSheet-9.9.9.dmg"
    raw, pub = _signed(_manifest(mac={"url": mac_url, "sha256": "b" * 64,
                                      "size": 2000}))
    info = updatecheck.parse_manifest(raw, pub)
    assert info["url"] == mac_url and info["sha256"] == "b" * 64
    assert info["size"] == 2000


def test_update_windows_ignores_mac_asset(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    mac_url = f"https://{updatecheck.UPDATE_HOST}/team/QuantiSheet-9.9.9.dmg"
    raw, pub = _signed(_manifest(mac={"url": mac_url, "sha256": "b" * 64,
                                      "size": 2000}))
    info = updatecheck.parse_manifest(raw, pub)
    assert info["url"].endswith(".exe")


def test_update_mac_opens_dmg(monkeypatch, mac, tmp_path):
    p = tmp_path / "QuantiSheet-Mac-9.9.9.dmg"
    p.write_bytes(b"dmg")
    import hashlib
    info = {"version": "9.9.9", "size": 3,
            "sha256": hashlib.sha256(b"dmg").hexdigest()}
    ran = []
    monkeypatch.setattr(updatecheck, "_launched", False)
    updatecheck.launch_installer(str(p), info, run=ran.append)
    assert ran == [["/usr/bin/open", str(p)]]


# ---- Ghostscript ------------------------------------------------------------
def test_pdfa_mac_homebrew_gs(monkeypatch, mac, tmp_path):
    gs = tmp_path / "gs"
    gs.write_text("#!/bin/sh\n")
    gs.chmod(0o755)
    real = os.path.isfile
    monkeypatch.setattr(pdfa.os.path, "isfile",
                        lambda p: True if p == "/opt/homebrew/bin/gs"
                        else real(p))
    monkeypatch.setattr(pdfa.os, "access", lambda p, m: True)
    assert pdfa.ghostscript() == "/opt/homebrew/bin/gs"


# ---- browser add-on host ----------------------------------------------------
def test_browserhost_mac_paths(tmp_path):
    paths = browserhost.mac_host_manifest_paths(str(tmp_path))
    assert paths["chrome"] == os.path.join(
        str(tmp_path), "Library", "Application Support", "Google", "Chrome",
        "NativeMessagingHosts", "com.quantisheet.open.json")
    assert "brave" in paths and "edge" in paths


def test_browserhost_mac_install_only_installed_browsers(tmp_path):
    os.makedirs(tmp_path / "Library" / "Application Support" / "BraveSoftware"
                / "Brave-Browser")
    written = browserhost.install_mac_hosts(exe="/Applications/QuantiSheet"
                                            ".app/Contents/MacOS/QuantiSheet",
                                            home=str(tmp_path))
    assert len(written) == 1 and "Brave-Browser" in written[0]
    m = json.load(open(written[0]))
    assert os.path.isabs(m["path"]) and m["type"] == "stdio"
    assert m["allowed_origins"] and all(
        o.startswith("chrome-extension://") for o in m["allowed_origins"])


# ---- Finder open ------------------------------------------------------------
def test_macopen_collects_then_delivers(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QFileOpenEvent
    from app import macopen
    app = QApplication_instance()
    a = app if isinstance(app, macopen.MacApplication) else \
        macopen.MacApplication(sys.argv[:1])
    pdf = tmp_path / "plan.pdf"
    import fitz
    d = fitz.open()
    d.new_page()
    d.save(str(pdf))
    d.close()
    QCoreApplication.sendEvent(a, QFileOpenEvent(str(pdf)))
    assert a.pending() == [str(pdf)]
    got = []
    a.set_file_handler(got.append)
    assert got == [[str(pdf)]] and a.pending() == []
    QCoreApplication.sendEvent(a, QFileOpenEvent(str(pdf)))
    assert got == [[str(pdf)], [str(pdf)]]


def QApplication_instance():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance()


# ---- opening files with the system -----------------------------------------
def test_bidform_open_with_system_non_windows(monkeypatch, tmp_path):
    from app import bidform_xl_ui
    if hasattr(os, "startfile"):
        pytest.skip("Windows: os.startfile is used")
    seen = []
    from PySide6.QtGui import QDesktopServices
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        staticmethod(lambda u: seen.append(u.toLocalFile())
                                     or True))
    f = tmp_path / "bid.xlsx"
    f.write_bytes(b"x")
    bidform_xl_ui.open_with_system(str(f))
    assert seen and os.path.basename(seen[0]) == "bid.xlsx"
