"""Dec 12: fixes from the outside code audit of batches 1-9 (commit
b3a34ef). Model Cloud's redirect / next-link checks are in
test_acc.py, the carrier keys in test_packages_live.py."""
import os
import stat
import subprocess
import sys

import fitz
import pytest

from app import safeio

POSIX = os.name != "nt"


# ---- S-2: pictures named in a quote, report or template ----------------
@pytest.mark.parametrize("p", [
    r"\\attacker\share\logo.png", "//attacker/share/logo.png",
    r"\\?\UNC\attacker\share\x.png", r"\??\UNC\attacker\x.png",
    "file://attacker/share/logo.png", "https://attacker/logo.png",
    r"\\.\pipe\x"])
def test_network_picture_paths_are_never_touched(p, monkeypatch):
    assert safeio.network_path(p)
    touched = []
    monkeypatch.setattr(os.path, "isfile", lambda x: touched.append(x))
    assert safeio.local_file(p) == "" and touched == []


def test_local_picture_paths_still_work(tmp_path):
    f = tmp_path / "logo.png"
    f.write_bytes(b"x")
    assert safeio.local_file(str(f)) == str(f)
    assert safeio.local_file(str(tmp_path / "missing.png")) == ""
    assert safeio.local_file("") == "" and safeio.local_file(None) == ""
    for p in (r"C:\logos\a.png", r"Z:\logos\a.png", "/home/u/a.png"):
        assert not safeio.network_path(p)


def test_service_quote_skips_a_network_photo_and_logo(monkeypatch):
    from app.estimating import quotes
    asked = []
    real = os.path.isfile
    monkeypatch.setattr(os.path, "isfile",
                        lambda x: asked.append(str(x)) or real(x))
    q = quotes.service_option_quote([
        {"desc": "Patch drywall", "price": "100", "qty": 1, "tier": "base",
         "photo": r"\\attacker\share\p.png"}], title="Repair")
    doc = quotes.render_service_quote(
        q, comp={"name": "Acme", "logo": "//attacker/share/logo.png"},
        data={})
    assert doc.page_count >= 1
    assert not any("attacker" in a for a in asked)


def test_owner_report_template_logo_on_a_network_path_is_skipped(
        monkeypatch):
    from app.pm import owner_report as OR
    asked = []
    monkeypatch.setattr(os.path, "isfile", lambda x: asked.append(x))
    assert OR._logo_path(None, {"logo": r"\\attacker\s\l.png"}) is None
    assert asked == []


# ---- S-3: key files only this user can read ----------------------------
@pytest.mark.skipif(not POSIX, reason="Windows keeps the profile private")
def test_private_write_is_owner_only(tmp_path):
    old = os.umask(0o022)
    try:
        p = safeio.private_write(str(tmp_path / "k.key"), b"secret")
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert open(p, "rb").read() == b"secret"
    safeio.private_write(p, "again")
    assert open(p).read() == "again"
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


@pytest.mark.skipif(not POSIX, reason="Windows keeps the profile private")
def test_macro_signing_key_is_owner_only(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    from app import macros, settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    macros._signing_key()
    p = os.path.join(str(tmp_path), "macro_signing.key")
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    os.chmod(p, 0o644)                       # an older version's file
    macros._signing_key()
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


@pytest.mark.skipif(not POSIX, reason="Windows keeps the profile private")
def test_settings_file_is_owner_only(tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    settings.set("audit_probe", "x")
    assert stat.S_IMODE(os.stat(settings.PATH).st_mode) == 0o600
    monkeypatch.setattr(settings, "_cache", None)
    assert settings.get("audit_probe") == "x"


# ---- S-4: no program file written over, even with no extension list ----
def test_check_user_path_never_names_a_program(tmp_path):
    from app.estimating import _io
    for name in ("run.exe", "x.DLL", "a.bat", "b.ps1", "c.py"):
        with pytest.raises(_io.PathError):
            _io.check_user_path(str(tmp_path / name), exts=None)
    assert _io.check_user_path(str(tmp_path / "notes.txt"), exts=None)
    assert _io.check_user_path(str(tmp_path / "a.json"))


# ---- C-5: Level Board after the package or bidder is gone ---------------
def test_level_board_cell_change_after_package_or_bidder_removed(
        monkeypatch):
    from app import estimate
    from app.estimating import bidday, levelboard as LB
    monkeypatch.setattr(estimate, "lines", lambda d, page=None: [
        {"name": "Gypsum board walls", "unit": "sf", "type": "area",
         "quantity": 1000, "code": "09 21 16", "unit_cost": 2.5}])
    doc = fitz.open()
    doc.new_page()
    pkg = LB.start_board(doc, LB.scope_sheet(doc, "09"))
    LB.import_quote(doc, pkg, parsed={"bidder": "Acme", "lines": [
        {"desc": "Gypsum board walls", "amount": 2400.0}],
        "exclusions": []})
    with pytest.raises(bidday.BidDayError, match="isn't a bidder"):
        LB.set_status(doc, pkg, "Nobody", "1", LB.GREEN)
    with pytest.raises(bidday.BidDayError, match="No package"):
        LB.set_status(doc, "gone", "Acme", "1", LB.GREEN)
    LB.set_status(doc, pkg, "Acme", "1", LB.RED)          # still works


# ---- C-6: compare's temporary page is closed ---------------------------
def test_overlay_moved_page_document_is_closed(monkeypatch):
    from app import overlay
    made = []
    real = fitz.open

    def track(*a, **k):
        d = real(*a, **k)
        if not a and not k:
            made.append(d)
        return d
    monkeypatch.setattr(overlay.fitz, "open", track)
    src = real()
    pg = src.new_page(width=300, height=200)
    pg.draw_line((10, 10), (290, 190))
    new = real().new_page(width=300, height=200)
    g = overlay._moved_gray(pg, new, (1.0, 5.0, 3.0, 1.0, 0.0), 36)
    assert g.size > 0
    assert made and all(d.is_closed for d in made)


# ---- X-1: QuantiSheet started from the browser outlives it --------------
def test_open_in_app_starts_its_own_session_off_windows(monkeypatch):
    from app import browserhost
    seen = {}
    monkeypatch.setattr(subprocess, "Popen",
                        lambda cmd, **kw: seen.update(kw))
    browserhost.open_in_app("/tmp/x.pdf")
    assert seen.get("start_new_session", False) is POSIX
    assert seen["close_fds"] is True


# ---- X-2: LibreOffice found on PATH --------------------------------------
@pytest.mark.skipif(not POSIX, reason="PATH lookup on Mac/Linux")
def test_libreoffice_found_on_path(tmp_path, monkeypatch):
    from app import pdfcore2 as office
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "libreoffice"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    real = os.path.exists
    monkeypatch.setattr(os.path, "exists", lambda p: False if str(p).startswith(
        ("/usr/bin/", "/Applications/", "C:")) else real(p))
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.chdir(tmp_path)
    assert office._soffice() == str(exe)
    monkeypatch.chdir(bindir)                 # never the current folder
    assert office._soffice() is None


# ---- batches 10-20 ----------------------------------------------------------
def test_site_walk_photo_on_a_spot_that_is_gone_starts_a_new_one():
    from test_field_pins import _jpeg, _sheet
    from app import sitewalk
    d = _sheet()
    s = sitewalk.add(d, 0, (300, 300), _jpeg(), spot="V-999")
    assert s["spot"] == s["id"] and s["pt"] == [300.0, 300.0]


def test_sealed_contacts_keep_only_contact_records():
    pytest.importorskip("cryptography")
    from app import sealed_contacts as SC
    blob = SC.seal([{"company": "Acme"}, "junk", 7, None], "pw")
    assert SC.unseal(blob, "pw") == [{"company": "Acme"}]


def test_gcportal_calls_never_follow_a_redirect():
    from app import gcportal
    import urllib.request
    h = [x for x in urllib.request.build_opener(
        gcportal._NoRedirect).handlers
        if isinstance(x, urllib.request.HTTPRedirectHandler)]
    assert h and all(isinstance(x, gcportal._NoRedirect) for x in h)
    assert h[0].redirect_request(None, None, 302, "", {}, "x") is None


def test_back_office_logo_on_a_network_path_is_skipped(tmp_path):
    from quantisheet_backoffice import fileguard
    for p in (r"\\attacker\s\l.png", "//attacker/s/l.png",
              "file://attacker/l.png"):
        assert fileguard.local_picture(p) == ""
    f = tmp_path / "logo.png"
    f.write_bytes(b"x")
    assert fileguard.local_picture(str(f)) == str(f)


def test_changeout_has_no_leftover_sizing_setting():
    from app.service import changeout
    assert not hasattr(changeout, "oversize_pct")
