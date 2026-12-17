"""The Mac App Store copy of QuantiSheet (Dec 7).

The Mac App Store build is the same program as the direct-download Mac
app, built with the marker file app/data/mac_store.txt (the App Store
workflow, .github/workflows/macos-appstore.yml, writes it) and signed
with the App Sandbox turned on. Inside the sandbox:

  * QuantiSheet only reaches files and folders the person picked in an
    Open / Save box, dropped on it, or opened from the Finder. To open
    them again after QuantiSheet restarts (recent files, a linked Excel
    sheet, a project folder) it keeps a "security-scoped bookmark" for
    each one and turns them back on at start-up (remember() / restore()).
  * It can't make a temp file beside the file it saves, so safe saves
    go through a temp file in its own container (app/safeio.py).
  * The App Store does the updates: QuantiSheet's own update check is
    off, and nothing outside the app bundle (Homebrew's Tesseract or
    Ghostscript) is run.

Everything here is a no-op off macOS, and in the direct-download Mac
app apart from is_store_build() / in_sandbox() answering False.
"""
import base64
import json
import logging
import os
import sys
import threading

log = logging.getLogger("quantisheet")

MARKER = "mac_store.txt"
BOOKMARKS_NAME = "mac_bookmarks.json"
MAX_BOOKMARKS = 400

# NSURLBookmarkCreationWithSecurityScope / ResolutionWithSecurityScope
_CREATE_SCOPE = 1 << 11
_RESOLVE_SCOPE = 1 << 10
_RESOLVE_NO_UI = 1 << 8

STORE_NOTE = ("This isn't part of the Mac App Store version of "
              "QuantiSheet, which can only use what is inside the app. "
              "The direct-download Mac version has it.")

_lock = threading.Lock()
_active = {}          # path -> NSURL we called startAccessing... on


def _data_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def is_store_build():
    """True in the Mac App Store copy (macOS, with the build's marker).
    QUANTISHEET_MAC_STORE=1 forces it, for tests."""
    if os.environ.get("QUANTISHEET_MAC_STORE") == "1":
        return True
    if sys.platform != "darwin":
        return False
    return os.path.isfile(os.path.join(_data_dir(), MARKER))


def in_sandbox():
    """True when macOS runs this process in the App Sandbox."""
    return sys.platform == "darwin" and \
        bool(os.environ.get("APP_SANDBOX_CONTAINER_ID"))


def real_home():
    """The person's own home folder, also inside the sandbox (where ~ is
    the app's container, ~/Library/Containers/com.quantisheet.app/Data)."""
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_dir
    except Exception:                                     # noqa: BLE001
        return os.path.expanduser("~")


HELPER_NAME = "QuantiSheet Helper"


def helper_executable(exe=None):
    """Contents/MacOS/QuantiSheet Helper: a copy of the program signed
    with only the sandbox + "inherit" entitlements. Inside the sandbox a
    child process can't be the app's own program again (macOS stops a
    process that is already sandboxed from taking on a new sandbox), so
    the separate drawing / reading processes start this copy instead."""
    exe = exe or sys.executable
    return os.path.join(os.path.dirname(os.path.abspath(exe)), HELPER_NAME)


def setup_processes():
    """Before any second process starts (app/main.py): in the sandboxed
    App Store copy, multiprocessing starts the helper, and Python checks
    web certificates against its own bundled list (the system OpenSSL
    path it was built with, e.g. /opt/homebrew, is outside the sandbox).
    Returns what it changed."""
    done = []
    if not (is_store_build() and in_sandbox()):
        return done
    if getattr(sys, "frozen", False):
        helper = helper_executable()
        if os.path.isfile(helper):
            import multiprocessing
            multiprocessing.set_executable(helper)
            done.append("helper")
        else:
            log.warning("App Store copy without %s: separate drawing "
                        "processes won't start", HELPER_NAME)
    if not os.environ.get("SSL_CERT_FILE"):
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
            done.append("certifi")
        except Exception:                                 # noqa: BLE001
            log.debug("certifi not available", exc_info=True)
    return done


# ---- security-scoped bookmarks -------------------------------------------
def _store_path():
    from . import settings
    return os.path.join(settings.DIR, BOOKMARKS_NAME)


def _load():
    try:
        with open(_store_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data):
    from . import safeio
    path = _store_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    safeio.atomic_write(path, json.dumps(data, indent=0))


def _foundation():
    from Foundation import NSURL  # pyobjc-framework-Cocoa (macOS only)
    return NSURL


def make_bookmark(path):
    """Security-scoped bookmark bytes for `path`, or None."""
    NSURL = _foundation()
    url = NSURL.fileURLWithPath_(os.path.abspath(path))
    data, err = url.bookmarkDataWithOptions_includingResourceValuesForKeys_relativeToURL_error_(  # noqa: E501
        _CREATE_SCOPE, None, None, None)
    if data is None:
        log.debug("no bookmark for %s: %s", path, err)
        return None
    return bytes(data)


def resolve_bookmark(raw):
    """(NSURL, path, stale) for bookmark bytes, or (None, None, False)."""
    NSURL = _foundation()
    from Foundation import NSData
    nd = NSData.dataWithBytes_length_(raw, len(raw))
    url, stale, err = NSURL.URLByResolvingBookmarkData_options_relativeToURL_bookmarkDataIsStale_error_(  # noqa: E501
        nd, _RESOLVE_SCOPE | _RESOLVE_NO_UI, None, None, None)
    if url is None:
        log.debug("bookmark didn't resolve: %s", err)
        return None, None, False
    return url, str(url.path()), bool(stale)


def _start(url, path):
    if path in _active:
        return True
    try:
        ok = bool(url.startAccessingSecurityScopedResource())
    except Exception:                                     # noqa: BLE001
        ok = False
    if ok:
        _active[path] = url
    return ok


def active_paths():
    return sorted(_active)


def remember(paths, retry=True):
    """Keep a bookmark for each picked file or folder, so the sandboxed
    copy can open it again after a restart. Paths that don't exist yet
    (a Save box's new file) are tried again a little later."""
    if not (is_store_build() and sys.platform == "darwin"):
        return 0
    if isinstance(paths, str):
        paths = [paths]
    done, later = 0, []
    with _lock:
        data = _load()
        for p in paths:
            if not isinstance(p, str) or not os.path.isabs(p):
                continue                # links and relative names: no
            p = os.path.abspath(p)
            if not os.path.exists(p):
                later.append(p)
                continue
            try:
                raw = make_bookmark(p)
            except Exception:                             # noqa: BLE001
                log.debug("bookmark failed for %s", p, exc_info=True)
                raw = None
            if not raw:
                continue
            data.pop(p, None)
            data[p] = base64.b64encode(raw).decode("ascii")
            done += 1
        if done:
            while len(data) > MAX_BOOKMARKS:          # oldest first out
                data.pop(next(iter(data)))
            try:
                _save(data)
            except Exception:                             # noqa: BLE001
                log.warning("couldn't keep file bookmarks", exc_info=True)
    if later and retry:
        t = threading.Timer(4.0, lambda: remember(later, retry=False))
        t.daemon = True
        t.start()
    return done


def restore():
    """At start-up: turn back on access to every file and folder kept in
    a bookmark. Stale bookmarks are renewed; ones that no longer resolve
    are dropped. Returns the number of places reachable again."""
    if not (is_store_build() and sys.platform == "darwin"):
        return 0
    n, changed = 0, False
    with _lock:
        data = _load()
        for p, b64 in list(data.items()):
            try:
                url, path, stale = resolve_bookmark(base64.b64decode(b64))
            except Exception:                             # noqa: BLE001
                log.debug("bookmark for %s unreadable", p, exc_info=True)
                url = path = None
                stale = False
            if url is None:
                data.pop(p, None)
                changed = True
                continue
            if _start(url, path):
                n += 1
            if stale or path != p:
                try:
                    raw = make_bookmark(path)
                    if raw:
                        data.pop(p, None)
                        data[path] = base64.b64encode(raw).decode("ascii")
                        changed = True
                except Exception:                         # noqa: BLE001
                    log.debug("renewing bookmark failed", exc_info=True)
        if changed:
            try:
                _save(data)
            except Exception:                             # noqa: BLE001
                log.debug("couldn't save bookmarks", exc_info=True)
    log.info("App Store copy: %d remembered file(s)/folder(s) reachable", n)
    return n


def forget_all():
    with _lock:
        for url in _active.values():
            try:
                url.stopAccessingSecurityScopedResource()
            except Exception:                             # noqa: BLE001
                pass
        _active.clear()


# ---- asking macOS for a file it didn't hand over (Dec 13) -------------------
# Apple's review of 1.1.63 build 24: "when we attempt to open any PDF file
# the application will display an error". A sandboxed app reads a file
# outside its container only when macOS has handed it over (the Open box,
# a Finder open, a drag). When a path arrives without that (macOS 27.2 on
# the reviewer's Mac), the store copy now shows the Mac's own Open box on
# that file, which hands it over, instead of failing.

def can_read(path):
    """True when this process can read the file's first byte."""
    try:
        with open(path, "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def borrow_qt_access(path, create=False):
    """The cause of Apple's rejection (Dec 13). Qt 6.10+ takes the access
    macOS hands over with a file (Finder open, Open box, drag), keeps it
    for its own QFile only, and gives the rest up (qtbase's
    qdarwinsecurityscopedfileengine.mm: "We release the last access
    here"). MuPDF reads with plain C calls, so it was refused. While a
    QFile holds the file open, Qt has access again: in that moment make
    our own security-scoped bookmark and start access on it, which we
    keep. True when the file is readable afterwards."""
    path = os.path.abspath(path)
    exists = os.path.exists(path)
    if exists and can_read(path):
        return True
    if not in_sandbox() or not (exists or create):
        return False
    try:
        from PySide6.QtCore import QDirIterator, QFile, QIODevice
        if os.path.isdir(path):
            # a folder (Choose Folder boxes): Qt holds access while an
            # iterator over it lives
            f = QDirIterator(path)
            f.close = lambda: None
        else:
            f = QFile(path)
            # a Save box's new file: Qt may create it (empty) now; the
            # save that follows writes it
            mode = QIODevice.OpenModeFlag.ReadOnly if exists else \
                QIODevice.OpenModeFlag.ReadWrite
            if not f.open(mode):
                return False
        try:
            raw = make_bookmark(path)
            if raw:
                url, _p, _stale = resolve_bookmark(raw)
                if url is not None:
                    with _lock:
                        _active.pop(path, None)
                        _start(url, path)
        finally:
            f.close()
    except Exception:                                     # noqa: BLE001
        log.debug("borrowing Qt's access failed for %s", path,
                  exc_info=True)
        return False
    ok = can_read(path)
    if ok:
        remember([path])
    return ok


def _panel_urls(message, start_dir=None, pick=None, multiple=True,
                types=None, files=True, folders=False):
    """The Mac's own Open box (NSOpenPanel). Returns the NSURLs picked
    (each already started for access), or []. Runs only on a Mac."""
    from AppKit import NSApplication, NSModalResponseOK, NSOpenPanel
    from Foundation import NSURL
    panel = NSOpenPanel.openPanel()
    panel.setCanChooseFiles_(files)
    panel.setCanChooseDirectories_(folders)
    panel.setAllowsMultipleSelection_(multiple)
    panel.setResolvesAliases_(True)
    if message:
        panel.setMessage_(message)
    if types:
        try:
            panel.setAllowedFileTypes_(list(types))
        except Exception:                                 # noqa: BLE001
            pass
    if pick:
        panel.setDirectoryURL_(NSURL.fileURLWithPath_(pick))
    elif start_dir and os.path.isdir(start_dir):
        panel.setDirectoryURL_(NSURL.fileURLWithPath_(start_dir))
    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    if panel.runModal() != NSModalResponseOK:
        return []
    out = []
    for url in panel.URLs():
        _start(url, os.path.abspath(str(url.path())))
        out.append(url)
    return out


def ask_access(paths, panel=None):
    """For files this sandboxed copy can't read: the Mac's Open box,
    pointed at the first one, so the person can hand them over with one
    click. Returns the paths that are readable afterwards. `panel` stands
    in for the box in tests."""
    paths = [os.path.abspath(p) for p in paths if p]
    if not paths or not (in_sandbox() or panel):
        return [p for p in paths if can_read(p)]
    if os.environ.get("QUANTISHEET_SMOKE") and panel is None:
        return [p for p in paths if can_read(p)]     # nobody to click
    names = ", ".join(os.path.basename(p) for p in paths[:3])
    msg = (f"macOS needs your OK for QuantiSheet to open {names}. "
           "Select it and click Open.")
    try:
        urls = (panel or _panel_urls)(msg, pick=paths[0],
                                      multiple=len(paths) > 1)
    except Exception:                                     # noqa: BLE001
        log.warning("couldn't show the Open box", exc_info=True)
        urls = []
    picked = []
    for u in urls:
        picked.append(os.path.abspath(str(u.path()) if hasattr(u, "path")
                                      else str(u)))
    remember(picked)
    want = {os.path.realpath(p) for p in paths}
    got = [p for p in picked if os.path.realpath(p) in want and can_read(p)]
    # the person may have picked other files too: open them as well
    got += [p for p in picked if p not in got and can_read(p)]
    return got


def open_files_box(caption, start_dir="", types=("pdf", "zip", "eml", "msg")):
    """File > Open in the store copy: the Mac's own Open box, straight from
    AppKit, so each picked file is handed over and started for access
    before QuantiSheet reads it (no Qt in between). Returns paths."""
    try:
        urls = _panel_urls(caption, start_dir=start_dir, multiple=True,
                           types=types)
    except Exception:                                     # noqa: BLE001
        log.warning("the Mac's Open box failed; using Qt's", exc_info=True)
        return None
    paths = [os.path.abspath(str(u.path())) for u in urls]
    remember(paths)
    return paths


# ---- the window's hooks (kept here so main_window.py stays small) ---------
def open_pdfs_box():
    """File > Open in the sandboxed copy: the Mac's own Open box (Dec 13).
    None elsewhere, or if it failed (the caller then uses Qt's)."""
    if not in_sandbox() or os.environ.get("QUANTISHEET_SMOKE"):
        return None
    try:
        from . import settings
        paths = open_files_box("Open PDF", settings.last_dir())
        if paths:
            settings.set("last_dir", os.path.dirname(paths[0]))
        return paths
    except Exception:                                     # noqa: BLE001
        log.warning("Mac Open box", exc_info=True)
        return None


def reach(win, path):
    """Before the window opens `path` in the sandboxed copy: take the
    access macOS handed over back from Qt, or ask with the Mac's Open box
    (Apple review, Dec 13). None to go on opening `path`; otherwise the
    result open_path should return."""
    try:
        if not (in_sandbox() and os.path.isfile(path)) or \
                borrow_qt_access(path):
            return None
        got = ask_access([path])
        if not got:
            return win._open_failed(
                path, PermissionError(1, "macOS did not hand this file to "
                                      "QuantiSheet", path), "mac_access")
        if os.path.realpath(got[0]) != os.path.realpath(path):
            return any([win.open_path(p) for p in got])
        from PySide6.QtCore import QTimer
        for extra in got[1:]:
            QTimer.singleShot(0, lambda p=extra: win.open_path(p))
    except Exception:                                     # noqa: BLE001
        log.debug("sandbox access check", exc_info=True)
    return None


def no_relay(win):
    """Tools > Start Relay in the store copy, which may not accept
    incoming connections (Apple review, Dec 15, 2.4.5): say so. True
    when it is the store copy."""
    if not is_store_build():
        return False
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.information(
        win, "Relay", "Hosting a relay on this Mac isn't part of the Mac "
        "App Store version of QuantiSheet, which may not accept incoming "
        "connections. The direct-download Mac version has it. Live "
        "Collaboration through QuantiSheet's review server works here.")
    return True


def hook_window(cls):
    """Wrap the window's File > Open, open_path and Start Relay with the
    hooks above. They do nothing outside the Mac App Store copy."""
    if getattr(cls, "_macstore_hooked", False):
        return
    open_file, open_path, start_relay = (cls.open_file, cls.open_path,
                                         cls.start_relay)

    def open_file_(self):
        paths = open_pdfs_box()
        if paths is None:
            return open_file(self)
        for p in paths:
            self.open_path(p)

    def open_path_(self, path, *a, **k):
        got = reach(self, path)
        return got if got is not None else open_path(self, path, *a, **k)

    def start_relay_(self, *a, **k):
        if not no_relay(self):
            return start_relay(self, *a, **k)

    for name, fn, orig in (("open_file", open_file_, open_file),
                           ("open_path", open_path_, open_path),
                           ("start_relay", start_relay_, start_relay)):
        fn.__name__, fn.__doc__ = name, orig.__doc__
        setattr(cls, name, fn)
    cls._macstore_hooked = True
