"""Mac App Store copy (Dec 7): app/macstore.py, the sandbox-safe saves in
app/safeio.py, and the packaging for the sandboxed build."""
import os
import plistlib

import pytest

from app import macstore, safeio

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE = os.path.join(ROOT, "packaging", "macos", "appstore")


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setenv("QUANTISHEET_MAC_STORE", "1")


@pytest.fixture
def sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(macstore, "in_sandbox", lambda: True)
    tmp = tmp_path / "container-tmp"
    tmp.mkdir()
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    return tmp


def test_not_a_store_build_by_default(monkeypatch):
    monkeypatch.delenv("QUANTISHEET_MAC_STORE", raising=False)
    import sys
    if sys.platform != "darwin":
        assert not macstore.is_store_build()
    assert not os.path.exists(os.path.join(ROOT, "app", "data",
                                           macstore.MARKER)), \
        "the marker is written by the App Store workflow, never committed"


def test_store_flag_and_sandbox_detection(store, monkeypatch):
    assert macstore.is_store_build()
    monkeypatch.setattr(macstore.sys, "platform", "darwin")
    monkeypatch.delenv("APP_SANDBOX_CONTAINER_ID", raising=False)
    assert not macstore.in_sandbox()
    monkeypatch.setenv("APP_SANDBOX_CONTAINER_ID", "com.quantisheet.app")
    assert macstore.in_sandbox()
    monkeypatch.setattr(macstore.sys, "platform", "win32")
    assert not macstore.in_sandbox()


def test_remember_and_restore_do_nothing_off_the_mac(store, monkeypatch,
                                                     tmp_path):
    monkeypatch.setattr(macstore.sys, "platform", "linux")
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF")
    assert macstore.remember([str(p)]) == 0
    assert macstore.restore() == 0


def test_remember_keeps_bookmarks_and_restore_starts_them(
        store, monkeypatch, tmp_path):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "data"))
    monkeypatch.setattr(macstore.sys, "platform", "darwin")
    started = []

    class URL:
        def __init__(self, path):
            self.p = path

        def startAccessingSecurityScopedResource(self):
            started.append(self.p)
            return True

    monkeypatch.setattr(macstore, "make_bookmark",
                        lambda p: ("BM:" + p).encode())
    monkeypatch.setattr(macstore, "resolve_bookmark", lambda raw: (
        URL(raw.decode()[3:]), raw.decode()[3:], False))
    monkeypatch.setattr(macstore, "_active", {})
    a = tmp_path / "plan.pdf"
    a.write_bytes(b"%PDF")
    assert macstore.remember([str(a), "quantisheet://open?x", "rel.pdf"],
                             retry=False) == 1
    assert macstore.restore() == 1
    assert started == [str(a)]
    assert macstore.active_paths() == [str(a)]


def test_restore_drops_bookmarks_that_no_longer_resolve(
        store, monkeypatch, tmp_path):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "data"))
    monkeypatch.setattr(macstore.sys, "platform", "darwin")
    monkeypatch.setattr(macstore, "make_bookmark", lambda p: b"x")
    monkeypatch.setattr(macstore, "resolve_bookmark",
                        lambda raw: (None, None, False))
    a = tmp_path / "gone.pdf"
    a.write_bytes(b"%PDF")
    macstore.remember([str(a)], retry=False)
    assert macstore.restore() == 0
    assert macstore._load() == {}


def test_file_dialogs_hand_picked_files_to_macstore(store, monkeypatch):
    from app import filedialogs
    got = []
    monkeypatch.setattr(macstore, "remember", lambda ps: got.append(ps))
    filedialogs._bookmark((["/x/a.pdf", "/x/b.pdf"], "PDF (*.pdf)"))
    filedialogs._bookmark(("/x/c.xlsx", ""))
    filedialogs._bookmark(("", ""))
    assert got == [["/x/a.pdf", "/x/b.pdf"], ["/x/c.xlsx"], []]


def test_sandboxed_atomic_write_uses_the_container_temp(sandbox, tmp_path):
    out = tmp_path / "picked" / "notes.txt"
    out.parent.mkdir()
    assert os.path.dirname(safeio._tmp(str(out))) == str(sandbox)
    safeio.atomic_write(str(out), "hello")
    assert out.read_text() == "hello"
    assert os.listdir(out.parent) == ["notes.txt"]   # nothing beside it


def test_sandboxed_save_copies_when_the_rename_is_refused(
        sandbox, tmp_path, monkeypatch):
    import fitz
    out = tmp_path / "picked" / "plan.pdf"
    out.parent.mkdir()
    out.write_bytes(b"old")
    real = os.replace

    def refuse(a, b):
        if os.path.dirname(a) != os.path.dirname(b):
            raise PermissionError(1, "Operation not permitted")
        return real(a, b)
    monkeypatch.setattr(safeio.os, "replace", refuse)
    doc = fitz.open()
    doc.new_page()
    safeio.atomic_save(doc, str(out))
    assert out.read_bytes().startswith(b"%PDF")
    assert os.listdir(sandbox) == []                 # temp cleaned up
    assert os.listdir(out.parent) == ["plan.pdf"]


def test_unsandboxed_save_still_uses_a_temp_beside_the_file(tmp_path):
    p = str(tmp_path / "a.pdf")
    assert os.path.dirname(safeio._tmp(p)) == str(tmp_path)


def test_sandboxed_backup_goes_into_quantisheets_own_folder(
        sandbox, tmp_path, monkeypatch):
    from app import settings
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "data"))
    src = tmp_path / "picked.pdf"
    src.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(safeio, "_BACKED_UP", set())
    bak = safeio.backup_once(str(src))
    # 1.1.68: every copy goes into the data folder (safeio.backup_dir)
    assert bak and bak.startswith(str(tmp_path / "data"))
    assert open(bak, "rb").read() == b"%PDF-1.4"
    assert sorted(os.listdir(tmp_path)) == ["container-tmp", "data",
                                            "picked.pdf"]


def test_store_copy_runs_no_outside_programs(store):
    from app import ocr, pdfa
    assert ocr.find_tesseract() is None
    assert pdfa.ghostscript() is None
    msg = str(ocr.OCRUnavailable("Tesseract is not installed."))
    assert "Mac App Store version" in msg and "Tesseract" not in msg


def test_store_copy_never_runs_its_own_update_check(store, monkeypatch):
    from app import betalicense, updatecheck
    monkeypatch.setattr(updatecheck, "_frozen", lambda: True)
    monkeypatch.setattr(updatecheck, "_in_package", lambda: False)
    monkeypatch.setattr(betalicense, "edition", lambda: "tester")
    assert updatecheck.team_build() is False


def test_store_copy_says_the_app_store_updates_it(store):
    from app import legal
    assert "Mac App Store" in legal._updates_html()


def test_safari_bridge_uses_the_real_home_inside_the_sandbox(monkeypatch):
    from app import safaribridge
    monkeypatch.setattr(macstore, "in_sandbox", lambda: True)
    monkeypatch.setattr(macstore, "real_home", lambda: "/Users/roger")
    assert safaribridge.container_dir() == os.path.join(
        "/Users/roger", "Library", "Group Containers", safaribridge.APP_GROUP)


def _plist(name):
    with open(os.path.join(STORE, name), "rb") as f:
        return plistlib.load(f)


def test_app_store_entitlements():
    e = _plist("QuantiSheet.entitlements")
    assert e["com.apple.security.app-sandbox"] is True
    assert e["com.apple.application-identifier"] == \
        "U92FU2PF24.com.quantisheet.app"
    assert e["com.apple.developer.team-identifier"] == "U92FU2PF24"
    for k in ("network.client",
              "files.user-selected.read-write", "files.bookmarks.app-scope",
              "files.downloads.read-write", "print", "device.audio-input"):
        assert e["com.apple.security." + k] is True, k
    # Apple review, Dec 15 (2.4.5): no incoming connections in the store
    # copy (Start Relay and Google/OneDrive sign-in are off there)
    assert "com.apple.security.network.server" not in e
    assert "com.apple.security.network.server" not in \
        _plist("QuantiSheet-adhoc.entitlements")
    # the camera only when there is an in-app camera to use it
    assert "com.apple.security.device.camera" not in e
    # no App Group until the Safari extension joins the store copy
    assert "com.apple.security.application-groups" not in e
    # no temporary exceptions: App Review asks about every one
    assert not [k for k in e if "temporary-exception" in k]


def test_microphone_use_is_explained():
    """macOS stops a sandboxed app that asks for the microphone without
    NSMicrophoneUsageDescription (Record Voice Note on punch items)."""
    spec = open(os.path.join(ROOT, "quantisheet.spec"), encoding="utf-8").read()
    assert '"NSMicrophoneUsageDescription"' in spec
    assert "Record Voice Note" in spec


def test_adhoc_entitlements_are_the_same_sandbox_without_the_team():
    full, adhoc = _plist("QuantiSheet.entitlements"), \
        _plist("QuantiSheet-adhoc.entitlements")
    team = {"com.apple.application-identifier",
            "com.apple.developer.team-identifier"}
    assert set(adhoc) == set(full) - team
    inherit = _plist("inherit.entitlements")
    assert inherit == {"com.apple.security.app-sandbox": True,
                       "com.apple.security.inherit": True}


def test_spec_marks_the_store_build():
    spec = open(os.path.join(ROOT, "quantisheet.spec"),
                encoding="utf-8").read()
    assert '"ITSAppUsesNonExemptEncryption": False' in spec
    assert 'QS_MAC_STORE' in spec and 'QS_BUNDLE_VERSION' in spec
    assert '"QuantiSheet.entitlements"' in spec


def test_app_store_workflow_never_uploads_unless_asked():
    wf = open(os.path.join(ROOT, ".github", "workflows",
                           "macos-appstore.yml"), encoding="utf-8").read()
    assert "upload_to_app_store_connect" in wf
    assert "inputs.upload_to_app_store_connect == true" in wf
    assert "mac_store.txt" in wf


def test_helper_sits_beside_the_program():
    assert macstore.helper_executable(
        "/Applications/QuantiSheet.app/Contents/MacOS/QuantiSheet") == \
        "/Applications/QuantiSheet.app/Contents/MacOS/QuantiSheet Helper"


def test_setup_processes_only_in_the_sandboxed_store_copy(
        store, monkeypatch, tmp_path):
    import multiprocessing
    import sys
    monkeypatch.setattr(macstore, "in_sandbox", lambda: False)
    assert macstore.setup_processes() == []
    exe = tmp_path / "QuantiSheet"
    exe.write_bytes(b"")
    (tmp_path / macstore.HELPER_NAME).write_bytes(b"")
    monkeypatch.setattr(macstore, "in_sandbox", lambda: True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    got = []
    monkeypatch.setattr(multiprocessing, "set_executable", got.append)
    done = macstore.setup_processes()
    assert got == [str(tmp_path / macstore.HELPER_NAME)]
    assert "helper" in done
    if "certifi" in done:
        assert os.environ["SSL_CERT_FILE"].endswith(".pem")


def test_spec_makes_the_helper_for_the_store_build():
    spec = open(os.path.join(ROOT, "quantisheet.spec"),
                encoding="utf-8").read()
    assert '"QuantiSheet Helper"' in spec


def test_store_screenshots_are_the_mac_app_store_size():
    from app import storeshots
    assert storeshots.FINAL == (2880, 1800)          # 16:10, Retina
    assert storeshots.LOGICAL == (1440, 900)


def test_linked_bid_form_refills_inside_the_sandbox(sandbox, tmp_path,
                                                   monkeypatch):
    """Mac App Store copy: refilling a linked bid form after the
    spreadsheet is saved makes its temp file in the container, not beside
    the filled PDF (the sandbox refuses that)."""
    import sys
    import tempfile
    from app import bidform_fill as BF, bidform_link as BL
    sys.path.insert(0, os.path.dirname(__file__))
    from test_bidform_fill import make_form, make_sheet
    work = tmp_path / "job"
    work.mkdir()
    pdf = make_form(work / "form.pdf")
    sheet = make_sheet(work / "bid.xlsx")
    out = str(work / "filled.pdf")
    BF.run(pdf, sheet, out)
    dirs = []
    real = tempfile.mkstemp

    def spy(*a, **k):
        dirs.append(k.get("dir"))
        return real(*a, **k)
    monkeypatch.setattr(tempfile, "mkstemp", spy)
    before = set(os.listdir(work))
    BL.refill({"pdf": pdf, "sheet": sheet, "out": out, "pages": None})
    assert dirs and dirs[0] is None               # the container's temp
    assert set(os.listdir(work)) == before        # nothing left beside it
    assert open(out, "rb").read(5) == b"%PDF-"


def test_files_open_through_finder_inside_the_sandbox(sandbox, tmp_path,
                                                      monkeypatch):
    """1.1.62 opens workbooks and draft emails with the `open` tool on a
    Mac; the Mac App Store copy asks Finder through Qt instead."""
    from PySide6.QtGui import QDesktopServices
    from app import openfile
    asked, started = [], []
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        lambda url: asked.append(url.toLocalFile()) or True)
    monkeypatch.setattr(openfile.subprocess, "Popen",
                        lambda *a, **k: started.append(a))
    f = tmp_path / "bid.xlsx"
    f.write_bytes(b"x")
    assert openfile.open_file(str(f), platform="darwin")
    assert asked == [str(f)] and not started


def test_good_copy_is_restored_inside_the_sandbox(sandbox, tmp_path):
    """Restoring a good copy over a damaged PDF: the sandbox refuses a new
    "(damaged).pdf" beside it, so that copy goes to QuantiSheet's own
    backups folder and the PDF is written in place."""
    from app import openerrors, settings
    work = tmp_path / "job"
    work.mkdir()
    bad = work / "plan.pdf"
    bad.write_bytes(b"damaged")
    good = tmp_path / "good.pdf"
    good.write_bytes(b"%PDF-good")
    aside = openerrors.restore_copy(str(bad), str(good))
    assert os.listdir(work) == ["plan.pdf"]
    assert bad.read_bytes() == b"%PDF-good"
    assert os.path.dirname(aside) == os.path.join(settings.DIR, "backups")
    assert open(aside, "rb").read() == b"damaged"


def test_store_copy_has_no_dwg_converter(store, tmp_path, monkeypatch):
    """App Sandbox: no outside converter program, and the message says to
    use DXF instead of telling the person to install one."""
    from app import dwg
    monkeypatch.setattr(dwg.shutil, "which", lambda name: "/usr/bin/" + name)
    assert dwg.converter() is None
    f = tmp_path / "a.dwg"
    f.write_bytes(b"AC1027" + b"\0" * 200)
    with pytest.raises(dwg.DwgError) as e:
        dwg.to_dxf(str(f), str(tmp_path / "out"))
    assert "Mac App Store" in str(e.value) and "DXF" in str(e.value)


# ---- Apple's review of 1.1.63 build 24 (Dec 13): "when we attempt to open
# any PDF file the application will display an error" ----------------------
def _pdf(path):
    import fitz
    d = fitz.open()
    d.new_page()
    d.save(str(path))
    d.close()
    return str(path)


def test_ungranted_file_is_named_as_a_mac_access_problem(sandbox, tmp_path,
                                                         monkeypatch):
    from app import openerrors
    f = tmp_path / "AnnotatedBibExample.pdf"
    f.write_bytes(b"%PDF-1.4")
    assert openerrors.classify(PermissionError(1, "no"), str(f)) == \
        "mac_access"
    # what the reviewer's Mac did: MuPDF says "Failed to open file", and
    # reading the file to see why is refused too (was "internal")

    def refused(*a, **k):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(openerrors, "open", refused, raising=False)
    kind = openerrors.classify(RuntimeError(
        f"Failed to open file '{f}' as type pdf."), str(f))
    assert kind == "mac_access"
    head, step = openerrors.TEXT[kind]
    assert "macOS" in head and "File > Open" in step


def test_permission_outside_the_sandbox_is_unchanged(monkeypatch,
                                                     tmp_path):
    from app import openerrors
    monkeypatch.setattr(macstore, "in_sandbox", lambda: False)
    f = tmp_path / "a.pdf"
    f.write_bytes(b"%PDF-1.4")
    assert openerrors.classify(PermissionError(1, "no"), str(f)) == \
        "permission"


def test_ask_access_opens_the_mac_box_on_the_file(sandbox, store, tmp_path,
                                                  monkeypatch):
    monkeypatch.delenv("QUANTISHEET_SMOKE", raising=False)
    kept = []
    monkeypatch.setattr(macstore, "remember", lambda p: kept.extend(p))
    f = _pdf(tmp_path / "plans.pdf")
    other = _pdf(tmp_path / "specs.pdf")
    asked = []

    def panel(msg, pick=None, multiple=False):
        asked.append((msg, pick, multiple))
        return [f, other]
    assert macstore.ask_access([f], panel=panel) == [f, other]
    assert asked[0][1] == f and "plans.pdf" in asked[0][0]
    assert kept == [f, other]
    # Cancel: nothing to open
    assert macstore.ask_access([f], panel=lambda *a, **k: []) == []


def test_ask_access_shows_nothing_under_the_smoke_test(sandbox, tmp_path,
                                                       monkeypatch):
    monkeypatch.setenv("QUANTISHEET_SMOKE", "x")
    monkeypatch.setattr(macstore, "_panel_urls",
                        lambda *a, **k: pytest.fail("box shown"))
    assert macstore.ask_access([str(tmp_path / "gone.pdf")]) == []


def test_open_path_asks_macos_for_an_ungranted_pdf(qapp, sandbox, store,
                                                   tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.No))
    from app.main_window import MainWindow
    macstore.hook_window(MainWindow)      # app/main.py does this at start
    f = _pdf(tmp_path / "AnnotatedBibExample.pdf")
    monkeypatch.setattr(macstore, "can_read", lambda p: False)
    w = MainWindow()
    shown = []
    w._open_error_box = lambda head, step, details: shown.append(head)
    try:
        # the person cancels the Mac's box: a plain reason, not "a problem"
        monkeypatch.setattr(macstore, "ask_access", lambda paths: [])
        assert not w.open_path(f)
        assert shown and "macOS didn't give QuantiSheet access" in shown[0]
        # the person clicks Open: it opens
        shown.clear()
        monkeypatch.setattr(macstore, "ask_access", lambda paths: list(paths))
        assert w.open_path(f)
        assert not shown and w.tabs.count() >= 1
    finally:
        w.close()


def test_access_is_taken_back_from_qt_while_qfile_holds_it(sandbox, store,
                                                           tmp_path,
                                                           monkeypatch):
    """Qt 6.10+ keeps the access macOS gave with a file for QFile only;
    MuPDF needs it for the process. borrow_qt_access opens the file with
    QFile and, while Qt has access, starts our own (kept) access."""
    f = _pdf(tmp_path / "AnnotatedBibExample.pdf")
    state = {"ours": False, "qfile_open": False}
    from PySide6.QtCore import QFile
    real_open = QFile.open

    def qopen(self, mode):
        state["qfile_open"] = True
        return real_open(self, mode)
    monkeypatch.setattr(QFile, "open", qopen)

    class Url:
        def startAccessingSecurityScopedResource(self):
            assert state["qfile_open"], "must start while Qt has access"
            state["ours"] = True
            return True
    monkeypatch.setattr(macstore, "make_bookmark", lambda p: b"bm")
    monkeypatch.setattr(macstore, "resolve_bookmark",
                        lambda raw: (Url(), f, False))
    monkeypatch.setattr(macstore, "can_read", lambda p: state["ours"])
    kept = []
    monkeypatch.setattr(macstore, "remember", lambda p: kept.extend(p))
    monkeypatch.setattr(macstore, "_active", {})
    assert macstore.borrow_qt_access(f)
    assert os.path.abspath(f) in macstore._active and kept == [f]


def test_qt_access_not_borrowed_outside_the_sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(macstore, "in_sandbox", lambda: False)
    monkeypatch.setattr(macstore, "can_read", lambda p: False)
    monkeypatch.setattr(macstore, "make_bookmark",
                        lambda p: pytest.fail("no bookmark off the sandbox"))
    assert not macstore.borrow_qt_access(str(tmp_path / "x.pdf"))
