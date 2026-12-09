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


class FakeStore:
    """In-memory stand-in for the login Keychain."""

    def __init__(self):
        self.item = None
        self.writes = 0

    def read(self):
        return self.item

    def write(self, k):
        self.item = k
        self.writes += 1


@pytest.fixture
def keychain(monkeypatch):
    store = FakeStore()
    monkeypatch.setattr(mackeychain, "_key_cache", None)
    monkeypatch.setattr(mackeychain, "_read_key", store.read)
    monkeypatch.setattr(mackeychain, "_write_key", store.write)
    return store


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


# ---- Keychain ---------------------------------------------------------------
def test_fake_keychain_env_never_calls_security(monkeypatch):
    """QUANTISHEET_FAKE_KEYCHAIN=1 must not reach Security.framework."""
    monkeypatch.setenv("QUANTISHEET_FAKE_KEYCHAIN", "1")
    monkeypatch.setattr(mackeychain, "_key_cache", None)
    monkeypatch.setattr(mackeychain, "_mem_key", None)

    def boom(*_a, **_k):
        raise AssertionError("must not reach Security.framework")

    monkeypatch.setattr(mackeychain, "_security", boom)
    monkeypatch.setattr(mackeychain, "_kc_find", boom)
    monkeypatch.setattr(mackeychain, "_kc_delete", boom)
    blob = mackeychain.protect(b"hello")
    assert blob.startswith(b"QSKC1")
    assert mackeychain.unprotect(blob) == b"hello"


def test_keychain_key_made_once_and_kept(keychain):
    k1 = mackeychain.key()
    assert len(k1) == 32
    monkeypatch_cache = mackeychain._key_cache
    mackeychain._key_cache = None
    assert mackeychain.key() == k1           # read back, not made again
    assert keychain.writes == 1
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
    # a Linux PC with no keyring running (on the Mac runner the keyring
    # package would otherwise reach for the real Keychain and wait)
    monkeypatch.setattr(secretstore, "_keyring_cache", [None])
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
    """The delivery protocol, without building a second QApplication
    (the rest of the suite may already have one; PySide forbids two)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFileOpenEvent
    from PySide6.QtWidgets import QApplication
    from app import macopen
    if QApplication.instance() is None:
        QApplication(sys.argv[:1])
    pdf = tmp_path / "plan.pdf"
    import fitz
    d = fitz.open()
    d.new_page()
    d.save(str(pdf))
    d.close()
    ev = QFileOpenEvent(str(pdf))
    assert macopen.event_target(ev) == str(pdf)
    assert macopen.to_paths([str(pdf)]) == [str(pdf)]

    class Queue:
        def __init__(self):
            self._pending = []
            self._handler = None
        pending = macopen.MacApplication.pending
        set_file_handler = macopen.MacApplication.set_file_handler
        _deliver = macopen.MacApplication._deliver
    a = Queue()
    a._pending.append(str(pdf))
    got = []
    a.set_file_handler(got.append)
    assert got == [[str(pdf)]] and a.pending() == []
    a._deliver([str(pdf)])
    assert got == [[str(pdf)], [str(pdf)]]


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


def test_mac_bundle_offers_quantisheet_as_pdf_editor():
    """The Mac app declares PDFs as an Editor with rank Default, so it can
    be chosen in Finder's Get Info > Open with > Change All (Dec 7)."""
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "quantisheet.spec"), encoding="utf-8") as f:
        spec = f.read()
    block = re.search(r'\{[^{}]*"com\.adobe\.pdf"[^{}]*\}', spec)
    assert block, "no PDF document type in quantisheet.spec"
    assert '"CFBundleTypeRole": "Editor"' in block.group(0)
    assert '"LSHandlerRank": "Default"' in block.group(0)


def test_source_tag_from_build_file(tmp_path, monkeypatch):
    """A CI build's own source tag (app/data/build_tag.txt, the Mac build's
    v<version>-mac.<run>) wins over the release tag in About (Dec 7)."""
    import importlib
    legal = importlib.import_module("app.legal")
    from app import __version__
    data = tmp_path / "app" / "data"
    data.mkdir(parents=True)
    monkeypatch.setattr(legal.sys, "_MEIPASS", str(tmp_path), raising=False)
    real_dir = os.path.dirname(legal.__file__)
    if not os.path.exists(os.path.join(real_dir, "data", "build_tag.txt")):
        assert legal.source_tag() == f"v{__version__}"
        (data / "build_tag.txt").write_text("v1.1.58-mac.15\n", encoding="utf-8")
        assert legal.source_tag() == "v1.1.58-mac.15"
        assert "/tree/v1.1.58-mac.15" in legal.source_line()
        (data / "build_tag.txt").write_text("bad tag; rm -rf\n", encoding="utf-8")
        assert legal.source_tag() == f"v{__version__}"
