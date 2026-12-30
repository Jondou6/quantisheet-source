import logging
import os
import sys
import threading
import time
from .dmoney import c2 as _c2

_T0 = time.perf_counter()
_MARKS = []


def _onboard():
    """The sign-in module, or None in a source checkout without it.
    app/onboard.py holds private data and is never in the repository
    (.gitignore), so a clean clone skips the sign-in; a built copy
    without it is broken and refuses to start."""
    import importlib
    name = __package__ + ".onboard"
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name != name:
            raise
        from . import betalicense
        if betalicense.is_linux() or sys.platform == "darwin":
            return None      # built from the public source, which has
                             # no sign-in at all
        if getattr(sys, "frozen", False):
            raise
        logging.getLogger("quantisheet").warning(
            "app/onboard.py is missing (a source checkout): sign-in skipped")
        return None


def _mark(name):
    """Start-up timing: seconds since the program began, per step (in the
    log, and written out for tools/time_launch.py)."""
    _MARKS.append((name, _c2(time.perf_counter() - _T0)))

from PySide6.QtWidgets import QApplication, QSplashScreen
# MainWindow (and everything it pulls in) is imported in run(), after the
# splash is up, so the splash appears as soon as Qt is ready.


def log_folder():
    """Each user's own folder, or the IT department's LogDirectory (one
    sub-folder per user, so people on a Remote Desktop server don't write
    into the same file)."""
    from . import policy, settings
    if getattr(_setup_logging, "fallback", False):
        return settings.DIR          # IT's folder couldn't be written
    it = policy.get("LogDirectory")
    if it:
        user = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
        return os.path.join(os.path.expandvars(it), user)
    return settings.DIR


def _setup_logging():
    """Log to ~/.quantisheet/quantisheet.log. With pythonw there is no console,
    so without this an error or crash leaves no trace."""
    from . import settings
    handlers = [logging.StreamHandler()] if sys.stderr else []
    try:
        log_dir = log_folder()
        try:                         # IT's LogDirectory must be writable
            os.makedirs(log_dir, exist_ok=True)
            probe = os.path.join(log_dir, ".write-test")
            with open(probe, "w") as f:
                f.write("ok")
            os.remove(probe)
        except OSError:              # review M3: else no log at all
            log_dir = settings.DIR
            os.makedirs(log_dir, exist_ok=True)
            _setup_logging.fallback = True
        path = os.path.join(log_dir, settings.LOG_NAME)
        if os.path.exists(path) and os.path.getsize(path) > 2_000_000:
            os.replace(path, path + ".old")
        handlers.append(logging.FileHandler(path, encoding="utf-8"))
        import faulthandler
        if getattr(_setup_logging, "crash_file", None) is None:
            crash = os.path.join(log_dir, "crash.log")
            if os.path.exists(crash) and os.path.getsize(crash) > 2_000_000:
                os.replace(crash, crash + ".old")      # same limit as the log
            _setup_logging.crash_file = open(crash, "a", encoding="utf-8")
            try:                    # date and build each crash (0.12.30 N5)
                import datetime
                from . import __version__
                _setup_logging.crash_file.write(
                    f"--- {datetime.datetime.now().isoformat(timespec='seconds')}"
                    f" QuantiSheet {__version__} pid {os.getpid()} ---\n")
                _setup_logging.crash_file.flush()
            except Exception:                             # noqa: BLE001
                pass
            try:                    # where this run's faults start (Dec 29)
                from . import crashreport
                crashreport.session_start[0] = os.fstat(
                    _setup_logging.crash_file.fileno()).st_size
            except Exception:                             # noqa: BLE001
                pass
            faulthandler.enable(_setup_logging.crash_file)   # hard crashes
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    if not handlers:                   # no console and no log file: say
        handlers = [logging.NullHandler()]     # nothing, but don't break
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: "
                               "%(message)s")
    if getattr(_setup_logging, "fallback", False):
        logging.getLogger("quantisheet").warning(
            "the IT log folder (LogDirectory) can't be written - logging "
            "to %s instead", settings.DIR)

    def hook(kind, value, tb):
        logging.getLogger("quantisheet").error("Unhandled error",
                                             exc_info=(kind, value, tb))
        try:                         # a report on this PC (0.12.24)
            from . import crashreport
            crashreport.from_exception(kind, value, tb)
        except Exception:                                 # noqa: BLE001
            pass
    sys.excepthook = hook            # keep running instead of quitting


def run(argv=None):
    argv = sys.argv if argv is None else argv
    _mark("python and imports")
    from . import settings
    if os.environ.get("QUANTISHEET_SMOKE") or \
            os.environ.get("QUANTISHEET_STORE_SHOTS"):
        _private_settings()        # the build check never touches yours
    _setup_logging()
    _mark("logging")
    if not os.environ.get("QUANTISHEET_SMOKE"):
        try:            # the shared copy: open this person's own one (Nov 3)
            from . import owncopy
            if owncopy.redirect(argv):
                logging.getLogger("quantisheet").info(
                    "shared copy: opened this person's own copy instead")
                return 0
        except Exception:                                 # noqa: BLE001
            logging.getLogger(__name__).debug("ignored", exc_info=True)
    _mark("shared-copy check")
    from . import oldnames         # files saved under the old name
    oldnames.install()             # convert as they open (once each)
    _mark("old names")
    try:                                     # which build (0.12.30 N4)
        import fitz
        from PySide6 import __version__ as qt_v
        from . import __version__
        logging.getLogger("quantisheet").info(
            "QuantiSheet %s starting (%s; Python %s; PyMuPDF %s; Qt %s)",
            __version__, "installed" if getattr(sys, "frozen", False)
            else "source", sys.version.split()[0],
            getattr(fitz, "VersionBind", "?"), qt_v)
    except Exception:                                     # noqa: BLE001
        logging.getLogger("quantisheet").info("QuantiSheet starting")
    _mark("PDF engine")
    if sys.platform == "darwin":    # Finder "open documents" events
        from .macopen import MacApplication
        app = MacApplication(argv)
    else:
        app = QApplication(argv)
    _mark("Qt started")
    try:            # Dec 16: a normal close is noted first, so a fault or a
        from . import crashreport     # slow shut-down after it isn't
        app.aboutToQuit.connect(      # "closed unexpectedly" next time
            lambda: crashreport.mark_closing(
                getattr(_setup_logging, "crash_file", None)))
    except Exception:                                     # noqa: BLE001
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    try:                                    # review #18: screen-reader names
        from . import a11y
        a11y.install(app)
    except Exception:                                     # noqa: BLE001
        logging.getLogger("quantisheet").warning("a11y names off",
                                                 exc_info=True)
    from . import shellverbs                # Nov 3: Explorer right-click
    verb = shellverbs.parse(argv)
    if verb and verb[0] == shellverbs.REDUCE:
        from PySide6.QtWidgets import QMessageBox
        from . import betalicense
        if betalicense.required() and not betalicense.current():
            # chief's audit (Dec 11): the Explorer "Reduce Size" ran before
            # the license check, so it wrote files with saving turned off
            QMessageBox.information(None, "Reduce Size",
                                    betalicense.READ_ONLY_MESSAGE)
            return 0
        try:
            out, a, b = shellverbs.reduce(verb[1])
            QMessageBox.information(
                None, "Reduce Size",
                f"Saved {os.path.basename(out)}\n{shellverbs.size_text(a)} "
                f"-> {shellverbs.size_text(b)}" +
                ("" if b < a else "\n(It couldn't be made smaller.)"))
        except Exception as e:                    # noqa: BLE001
            QMessageBox.warning(None, "Reduce Size",
                                f"{os.path.basename(verb[1])}: {e}")
        return 0
    try:                # Dec 21/22: the screens in Spanish or French
        from . import uilang
        uilang.install(app)
    except Exception:                                     # noqa: BLE001
        logging.getLogger("quantisheet").warning("translated screens off",
                                                 exc_info=True)
    _mark("screen-reader names")
    from . import startfiles
    files = startfiles.pick(argv[1:])
    try:                    # quantisheet://open links (the browser add-on)
        from . import weblink
        files += [f for f in weblink.files(argv) if f not in files]
        # Team Chat's buttons: quantisheet://item?... (handed over as is)
        chat_links = weblink.item_links(argv)
    except Exception:                                     # noqa: BLE001
        chat_links = []
        logging.getLogger(__name__).debug("ignored", exc_info=True)
    new_window = "--new-window" in argv
    if not os.environ.get("QUANTISHEET_SMOKE") and not verb and \
            not new_window:
        try:                # already running (or starting): it comes forward
            from . import singleinstance
            first = singleinstance.claim()
            # a file, or another copy running or starting: hand over.
            # With one running, keep trying for a while - a busy window
            # (rendering a big sheet) can be slow to answer (Nov 5).
            if (files or chat_links or not first) and \
                    singleinstance.bring_forward(
                        files + chat_links, wait_s=0.0 if first else 45.0):
                logging.getLogger("quantisheet").info(
                    "handed %d file(s) to the running QuantiSheet; it came "
                    "forward", len(files))
                return 0
        except Exception:
            logging.getLogger(__name__).debug("ignored error", exc_info=True)
    _mark("already-running check")
    app.setApplicationName("QuantiSheet")
    _set_icon(app)
    _mark("icon")
    try:                    # Mac App Store copy: files picked earlier
        from . import macstore
        macstore.setup_processes()
        macstore.restore()
    except Exception:                                     # noqa: BLE001
        logging.getLogger("quantisheet").warning(
            "remembered files not restored", exc_info=True)
    from . import filedialogs
    filedialogs.install()
    from . import betalicense
    _mark("file dialogs")
    # the splash goes up first thing - unless a license prompt is coming,
    # which it must never cover
    splash = None if betalicense.required() else _show_splash(app)
    _mark("window system")
    from . import theme
    theme.apply(app)
    theme.follow_system(app)
    try:                       # every dialog fits the screen (Oct 22)
        from . import dialog_fit
        dialog_fit.install(app)
    except Exception:                                     # noqa: BLE001
        logging.getLogger(__name__).debug("dialog fit", exc_info=True)
    _mark("theme")
    # Dec 4: the data folder was emptied or made new and an automatic copy
    # of the old one exists - offer it back before anything else reads or
    # writes the folder
    if not os.environ.get("QUANTISHEET_SMOKE") and not verb:
        try:
            from . import databackup
            if databackup.emptied():
                if splash is not None:
                    splash.close()
                    splash = None
                if databackup.startup_check() == "restored":
                    theme.apply(app)
        except Exception:                                 # noqa: BLE001
            logging.getLogger("quantisheet").warning(
                "data backup check failed", exc_info=True)
    try:
        from . import costbook
        costbook.install_shipped()
    except Exception:
        logging.getLogger("quantisheet").warning("cost books not installed",
                                               exc_info=True)
    _mark("cost books")
    if os.environ.get("QUANTISHEET_SMOKE"):
        return _smoke(app, os.environ["QUANTISHEET_SMOKE"])
    if os.environ.get("QUANTISHEET_STORE_SHOTS"):   # Mac App Store pictures
        from . import storeshots
        for p in storeshots.run(app, os.environ["QUANTISHEET_STORE_SHOTS"]):
            logging.getLogger("quantisheet").info("store screenshot %s", p)
        return 0
    if not betalicense.gate():
        return 0
    onboard = _onboard()
    if onboard is not None and not onboard.signed_in():
        if splash is not None:          # the splash stays on top: close it
            splash.close()
            splash = None
        if not onboard.gate():
            return 0
    if splash is None:
        splash = _show_splash(app)
    _beta_warn = betalicense.current() if betalicense.required() else None
    _mark("license")
    from .main_window import MainWindow
    from . import macstore            # Mac App Store copy only (Dec 13-15)
    macstore.hook_window(MainWindow)
    _mark("program code loaded")
    w = MainWindow()
    _mark("main window built")
    w.show_restored()
    if splash is not None:
        splash.finish(w)
    app.processEvents()
    try:        # Spanish / French: every command's name (Ctrl+K, tool tips)
        from . import uilang
        if uilang.language() != "en":
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, lambda: uilang.translate_window(w))
    except Exception:                                     # noqa: BLE001
        logging.getLogger(__name__).debug("ignored", exc_info=True)
    _mark("window shown")
    logging.getLogger("quantisheet").info(
        "start-up: " + ", ".join(f"{n} {s}s" for n, s in _MARKS))
    out = os.environ.get("QUANTISHEET_TIMING")
    if out:                         # tools/time_launch.py: report and quit
        import json
        with open(out, "w", encoding="utf-8") as f:
            json.dump(_MARKS, f)
        w.close()
        return 0
    try:                            # a hard crash last time: say so, once
        from . import crashreport
        cf = getattr(_setup_logging, "crash_file", None)
        prev = crashreport.check_previous_run(cf.name) if cf else None
        if prev:
            crashreport._notify(prev, previous=True,
                                kind=crashreport.last_kind[0])
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    if not os.environ.get("QUANTISHEET_SMOKE"):
        try:                        # Dec 17: crash reports and usage stats,
            from . import telemetry_ui          # once the person has chosen
            telemetry_ui.schedule(w)
        except Exception:
            logging.getLogger(__name__).debug("ignored error", exc_info=True)
    try:                            # Nov 3: active time per job and sheet
        from . import timelog
        timelog.install(app, w)
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    try:                            # a frozen window says what it was doing
        from . import freeze_watch
        freeze_watch.install(app, getattr(_setup_logging, "crash_file", None))
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    if betalicense.read_only():
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(w, "QuantiSheet License",
                                betalicense.READ_ONLY_MESSAGE)
    elif _beta_warn and betalicense.days_left(_beta_warn) <= \
            betalicense.WARN_DAYS:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(
            w, "QuantiSheet License",
            f"Your beta license ends in "
            f"{max(0, betalicense.days_left(_beta_warn))} day(s), on "
            f"{_beta_warn['x']}. Ask for a new key to keep testing.")
    for f in files:
        w.open_path(f)
        _jobcost_drill(w, f)
    if chat_links:          # a Team Chat button started QuantiSheet
        from PySide6.QtCore import QTimer
        from . import weblink
        for link in chat_links:
            QTimer.singleShot(800, lambda link=link: w.open_chat_link(
                weblink.item_from(link)))
    if verb:
        shellverbs.run_in_window(w, *verb)
    if not os.environ.get("QUANTISHEET_SMOKE"):
        try:                # the weekly copy of QuantiSheet's data (QS-006)
            from . import databackup

            def _weekly():
                try:
                    databackup.weekly()
                except Exception:                         # noqa: BLE001
                    logging.getLogger("quantisheet").warning(
                        "weekly data backup failed", exc_info=True)
            t = threading.Timer(90, _weekly)
            t.daemon = True
            t.start()
            warn = databackup.data_location_warning()
            if warn:
                logging.getLogger("quantisheet").warning(warn)
        except Exception:
            logging.getLogger(__name__).debug("ignored error", exc_info=True)
    if not verb and not os.environ.get("QUANTISHEET_SMOKE"):
        try:                # first run: who uses this copy, then the tour;
            # after an update: the one-time "ribbon changed" card (even when
            # QuantiSheet was opened from a file)
            from PySide6.QtCore import QTimer
            from . import quickaccess
            quickaccess.note_first_version()
            if quickaccess.needs_upgrade_card() or \
                    (not files and quickaccess.needs_welcome()):
                QTimer.singleShot(1200, lambda: quickaccess.first_run(w))
        except Exception:
            logging.getLogger(__name__).debug("ignored error", exc_info=True)
    take = None
    try:                            # later files open in this window
        from . import singleinstance

        def take(paths, w=w):
            from . import weblink
            for p in paths:
                item = weblink.item_from(p) if p.startswith(
                    "quantisheet:") else None
                if item is not None:
                    w.open_chat_link(item)
                else:
                    w.open_path(p)
                    _jobcost_drill(w, p)
            w.showNormal() if w.isMinimized() else None
            w.raise_()
            w.activateWindow()
        w._single_instance = singleinstance.listen(take)
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    _chk = os.environ.get("QUANTISHEET_FINDER_CHECK") or _finder_request()
    if _chk:
        _finder_check(app, w, _chk)
    if take is not None and hasattr(app, "set_file_handler"):
        try:                # macOS: files opened from the Finder
            app.set_file_handler(take)
        except Exception:                                 # noqa: BLE001
            logging.getLogger(__name__).debug("ignored error", exc_info=True)
    if take is not None and sys.platform == "darwin":
        try:                # Safari Web Extension -> Unix socket -> this window
            from PySide6.QtCore import QObject, Qt, Signal
            from . import safaribridge

            class _SafariPoster(QObject):
                got = Signal(list)

            poster = _SafariPoster(w)
            poster.got.connect(take, Qt.ConnectionType.QueuedConnection)
            w._safari_poster = poster

            def _safari_deliver(path, poster=poster):
                poster.got.emit([path])

            w._safari_bridge = safaribridge.start(deliver=_safari_deliver)
        except Exception:                                 # noqa: BLE001
            logging.getLogger(__name__).debug("ignored error", exc_info=True)
    try:                    # the printer's helper, if you have it turned on
        from . import printhelper
        threading.Thread(target=printhelper.ensure_running,
                         daemon=True).start()
    except Exception:                                     # noqa: BLE001
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    return app.exec()


def _jobcost_drill(w, path):
    """A Estimating Link line's "Open in QuantiSheet" link: select the
    line's markups once the drawing is open (Dec 12)."""
    try:
        from . import estlink_ui
        estlink_ui.drill_after_open(w, path)
    except Exception:                                     # noqa: BLE001
        logging.getLogger(__name__).debug("ignored", exc_info=True)


_SMOKE_DIRS = []        # the build check's throwaway folders, removed at exit


def _remove_smoke_dirs():
    """Delete the build check's temp folders when it quits (each check
    used to leave one behind). Logs are closed first so Windows lets go."""
    import shutil
    logging.shutdown()
    f = getattr(_setup_logging, "crash_file", None)
    if f is not None:
        try:
            f.close()
        except OSError:
            pass
    for d in _SMOKE_DIRS:
        shutil.rmtree(d, ignore_errors=True)


def _private_settings():
    """Settings, recent files and the price database in a throwaway
    folder (the installer's build check opened a practice drawing with
    the real settings, so "smoke.pdf" showed up in everyone's Recent)."""
    import tempfile
    from . import settings
    tmp = tempfile.mkdtemp(prefix="quantisheet-smoke-")
    _SMOKE_DIRS.append(tmp)
    settings.DIR = os.path.join(tmp, "cfg")
    settings.PATH = os.path.join(settings.DIR, "settings.json")
    settings._cache = None
    os.makedirs(settings.DIR, exist_ok=True)


def _smoke(app, out_path):
    """Installer build check: load every heavy library, open a drawing in
    the real window, write what happened to `out_path`, and quit."""
    import json
    import tempfile
    import time
    import traceback
    res = {"frozen": bool(getattr(sys, "frozen", False)), "checks": {}}

    def step(name, fn):
        t = time.time()
        try:
            v = fn()
            res["checks"][name] = {"ok": True, "value": v,
                                   "s": _c2(time.time() - t)}
        except Exception:
            res["checks"][name] = {"ok": False,
                                   "error": traceback.format_exc()[-800:]}
    for mod in ("fitz", "numpy", "cv2", "pyhanko.sign", "ezdxf",
                "websockets", "PIL.Image",
                "cryptography.hazmat.primitives.asymmetric.ed25519"):
        step("import " + mod, lambda m=mod: bool(__import__(m)))
    from . import betalicense

    def sign_in_module():
        # 1.1.73 for Windows shipped without app/onboard.py and crashed
        # before its window opened; this check runs before that import
        # otherwise would, so it imports it here (Dec 29)
        m = _onboard()
        return "present" if m is not None else "not used here"
    step("sign-in module", sign_in_module)
    step("license required", betalicense.required)
    step("public key present", lambda: len(betalicense.public_key_text()))
    step("license dialog builds",
         lambda: bool(betalicense.LicenseDialog().close() is not None))
    holder = {}

    def window():
        from .main_window import MainWindow
        from . import macstore
        macstore.hook_window(MainWindow)
        w = MainWindow()
        w.show()
        holder["w"] = w
        return w.windowTitle()
    step("main window", window)

    def open_plan():
        from . import practice
        path = practice.make(os.path.join(tempfile.mkdtemp(prefix="quantisheet-smoke-"),
                                          "smoke.pdf"))
        _SMOKE_DIRS.append(os.path.dirname(path))
        holder["w"].open_path(path)
        for _ in range(20):
            app.processEvents()
            time.sleep(0.05)
        v = holder["w"]._view
        return {"pages": v.doc.page_count}
    step("open practice drawings", open_plan)

    def autorooms():
        from . import autotakeoff
        v = holder["w"]._view
        found, _ = autotakeoff.all_rooms(v.doc[0], {"ppu": 18.0,
                                                     "unit": "ft"})
        return len(found)
    step("auto rooms", autorooms)

    def drawing_process():
        """The Stage 4 drawing process starts inside the built program and
        draws a page (a frozen exe needs freeze_support for this)."""
        from . import render_worker
        v = holder["w"]._view
        got = {}
        rid = render_worker.get().render(
            v._path, 0, 1.0, None, True, None,
            lambda m: got.setdefault("m", m))
        if rid is None:
            raise RuntimeError("drawing process did not start")
        end = time.time() + 30
        while "m" not in got and time.time() < end:
            app.processEvents()
            time.sleep(0.02)
        m = got.get("m")
        if not m or m[0] != "img" or not m[5]:
            raise RuntimeError(f"no picture back: {m and m[:3]}")
        return f"{m[5]}x{m[6]} px"
    step("drawing process", drawing_process)

    def generate_set():
        """Generate Set builds its ten sheets with Modulor inside the
        built program."""
        from . import genset_ui
        out = os.path.join(tempfile.mkdtemp(prefix="quantisheet-smoke-"),
                           "smoke_genset.pdf")
        r = genset_ui.generate({"brief": "3 bed 2 bath house 1600 sf",
                                "form": {"name": "Smoke"}}, out,
                               use_ai=False)
        return f"{r['pages']} sheets, Modulor {r['modulor']}"
    step("generate set", generate_set)
    try:
        from . import macstore
        if macstore.is_store_build():
            _smoke_sandbox(step, holder)
    except Exception:                                     # noqa: BLE001
        res["checks"]["mac app store checks"] = {
            "ok": False, "error": traceback.format_exc()[-800:]}
    res["ok"] = all(c["ok"] for c in res["checks"].values())
    import atexit
    atexit.register(_remove_smoke_dirs)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, default=str)
    try:
        holder["w"]._view.dirty = False
        holder["w"].close()
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    return 0 if res["ok"] else 1





def _finder_request():
    """The build check can't pass settings through a double-click: in the
    sandboxed copy, a finder-check.request file in the app's own container
    home asks for the check (macos-appstore.yml writes it; nobody else
    can). Returns the result path, or None."""
    if not os.environ.get("APP_SANDBOX_CONTAINER_ID"):
        return None
    req = os.path.join(os.path.expanduser("~"), "finder-check.request")
    try:
        with open(req, encoding="utf-8") as f:
            out = f.read().strip()
        os.remove(req)
        return out or None
    except OSError:
        return None


def _finder_check(app, w, out):
    """Mac App Store build check (macos-appstore.yml, Apple's review of
    Dec 13): this run was started with `open -a QuantiSheet file.pdf`
    on the real Mac screen, so the PDF arrives as the Finder sends it.
    Writes what opened, and any error box, to `out`, then quits."""
    import json
    import time as _t
    from PySide6.QtCore import QTimer
    shown, seen = [], []
    w._open_error_box = lambda head, step_, details: shown.append(
        [head, step_, str(details)[-600:]])
    orig = w.open_path

    def open_path(p, *a, **k):
        seen.append(p)
        return orig(p, *a, **k)
    w.open_path = open_path
    t0 = _t.time()

    def done():
        tabs = []
        for i in range(w.tabs.count()):
            t = w.tabs.widget(i)
            tabs.append([getattr(t, "path", None),
                         getattr(getattr(t, "doc", None), "page_count", None)])
        import platform
        try:
            from PySide6 import __version__ as pyside
            from PySide6.QtCore import qVersion
            qt = [pyside, qVersion()]
        except Exception:                                 # noqa: BLE001
            qt = None
        res = {"asked": seen, "tabs": tabs, "errors": shown,
               "readable": {p: os.access(p, os.R_OK) for p in seen},
               "mac": platform.mac_ver()[0], "qt": qt,
               "seconds": round(_t.time() - t0, 1),
               "sandbox": bool(os.environ.get("APP_SANDBOX_CONTAINER_ID"))}
        res["ok"] = bool(seen) and not shown and any(
            t[0] and os.path.basename(t[0]) in
            [os.path.basename(s) for s in seen] for t in tabs)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
        os._exit(0)
    QTimer.singleShot(15000, done)

def _smoke_sandbox(step, holder):
    """Mac App Store build check (macos-appstore.yml): it really runs in
    the App Sandbox, and what QuantiSheet needs still works there."""
    import socket
    import tempfile
    from PySide6.QtWidgets import QApplication
    from . import macstore, safeio, settings

    def sandbox_on():
        if not macstore.in_sandbox():
            raise RuntimeError("not running in the App Sandbox")
        return os.environ.get("APP_SANDBOX_CONTAINER_ID")
    step("sandbox: on", sandbox_on)

    def outside_blocked():
        """The sandbox is enforced: the person's own Desktop can't be
        listed without them picking it."""
        d = os.path.join(macstore.real_home(), "Desktop")
        try:
            os.listdir(d)
        except PermissionError:
            return "blocked, as it should be"
        raise RuntimeError(f"{d} was readable: sandbox not enforced")
    step("sandbox: enforced", outside_blocked)

    def settings_write():
        settings.set("smoke_sandbox", 1)
        p = os.path.join(settings.DIR, "smoke-sandbox.txt")
        safeio.atomic_write(p, "ok")
        with open(p, encoding="utf-8") as f:
            return [settings.DIR, f.read()]
    step("sandbox: settings and atomic write", settings_write)

    def safe_save():
        import fitz
        d = tempfile.mkdtemp(prefix="quantisheet-smoke-")
        _SMOKE_DIRS.append(d)
        out = os.path.join(d, "saved.pdf")
        doc = fitz.open()
        doc.new_page()
        safeio.atomic_save(doc, out)
        safeio.atomic_save(doc, out)          # replace an existing file
        bak = safeio.backup_once(out)
        return [os.path.getsize(out), bool(bak and os.path.isfile(bak))]
    step("sandbox: safe save", safe_save)

    def bookmark():
        d = tempfile.mkdtemp(prefix="quantisheet-smoke-")
        _SMOKE_DIRS.append(d)
        p = os.path.join(d, "picked.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4\n")
        raw = macstore.make_bookmark(p)
        if not raw:
            raise RuntimeError("no bookmark made")
        url, path, _stale = macstore.resolve_bookmark(raw)
        if url is None:
            raise RuntimeError("bookmark didn't resolve")
        return [len(raw), os.path.realpath(path) == os.path.realpath(p)]
    step("sandbox: file bookmarks", bookmark)

    def guide():
        """Help > Features & How-To Guide opens the Mac guide in a tab
        (Jon, Dec 10: it didn't open in the TestFlight copy)."""
        from . import helpcenter
        src = helpcenter.guide_source()
        w = holder["w"]
        path = w.open_guide(show=False)
        if not path:
            raise RuntimeError(f"guide not opened (in the app: {src}, "
                               f"there: {os.path.isfile(src)})")
        v = w._view
        if os.path.realpath(v._path) != os.path.realpath(path):
            raise RuntimeError(f"guide copied to {path} but not shown")
        return [os.path.basename(src), v.doc.page_count,
                oct(os.stat(src).st_mode & 0o777),
                getattr(os.stat(src), "st_flags", None)]
    step("sandbox: features guide opens", guide)

    def finder_open():
        """A PDF outside the container, opened the way the Finder opens it
        (an open-documents event; macos-appstore.yml starts this run with
        `open -a`). Apple's review, Dec 13: "when we attempt to open any
        PDF file the application will display an error"."""
        import time as _t
        want = os.environ.get("QUANTISHEET_SMOKE_FINDER")
        if not want:
            return "not asked for"
        app = QApplication.instance()
        end = _t.time() + 20
        while not getattr(app, "_pending", None) and _t.time() < end:
            app.processEvents()
            _t.sleep(0.1)
        got = list(getattr(app, "_pending", []) or [])
        w = holder["w"]
        shown = []
        w._open_error_box = lambda head, step_, details: shown.append(
            [head, step_, details])
        res = {"events": got, "readable": os.access(want, os.R_OK)}
        for p in got or [want]:
            res[p] = bool(w.open_path(p))
        res["errors"] = shown
        # offscreen Qt gets no open-documents events (run 49185959978):
        # the real-screen check after this run tests the Finder's route
        if got and (shown or not all(res[p] for p in got)):
            raise RuntimeError(str(res)[:1500])
        return res
    step("sandbox: PDF opened from the Finder", finder_open)

    def outside_file():
        """What a PDF outside the container that macOS did NOT grant looks
        like (the case behind Apple's error), and what the window says."""
        from . import openerrors
        want = os.environ.get("QUANTISHEET_SMOKE_DENIED")
        if not want:
            return "not asked for"
        import fitz
        try:
            fitz.open(want).close()
            mu = "opened (not denied)"
        except Exception as e:                            # noqa: BLE001
            mu = f"{type(e).__name__}: {e}"
        kind = None
        try:
            fitz.open(want)
        except Exception as e:                            # noqa: BLE001
            kind = openerrors.classify(e, want)
        w = holder["w"]
        shown = []
        w._open_error_box = lambda head, step_, details: shown.append(
            [head, step_, details])
        w.open_path(want)
        res = {"mupdf": mu, "kind": kind, "shown": shown,
               "exists": os.path.exists(want),
               "isfile": os.path.isfile(want)}
        # not granted: it says so in words (not "hit a problem"), and
        # nothing waits for a click under the smoke test
        if mu.startswith("opened"):
            return res
        if kind != "mac_access" or len(shown) != 1 or \
                "macOS didn't give QuantiSheet access" not in shown[0][0]:
            raise RuntimeError(str(res)[:1500])
        return res
    step("sandbox: PDF macOS did not grant", outside_file)

    def voice():
        """View > Read Aloud has a voice: Qt's speech part and the Mac's
        own voices are in the build."""
        from PySide6.QtTextToSpeech import QTextToSpeech
        names = [n for n in QTextToSpeech.availableEngines() if n != "mock"]
        if not names:
            raise RuntimeError("no speech engine in the build")
        tts = QTextToSpeech(names[0])
        if tts.state() == QTextToSpeech.State.Error:
            raise RuntimeError(f"{names[0]}: {tts.errorString()}")
        return [names, len(tts.availableVoices())]
    step("sandbox: read aloud voice", voice)

    def ocr_builtin():
        """1.1.68: OCR is built in (MuPDF's Tesseract with the shipped
        English data), so the store copy reads scans too."""
        import tempfile
        import fitz
        from . import ocr_engine
        if ocr_engine.engine() != "builtin":
            raise RuntimeError(f"OCR engine: {ocr_engine.engine()}")
        d = fitz.open()
        pg = d.new_page(width=400, height=120)
        pg.insert_text((20, 70), "QUANTISHEET TAKEOFF", fontsize=28)
        img = os.path.join(tempfile.mkdtemp(), "tile.png")
        pg.get_pixmap(dpi=200, colorspace=fitz.csGRAY).save(img)
        text = " ".join(w[4] for ln in ocr_engine.builtin_lines(img, dpi=200)
                        for w in ln)
        if "QUANTISHEET" not in text.upper():
            raise RuntimeError(f"read: {text!r}")
        return text[:60]
    step("sandbox: OCR built in", ocr_builtin)

    def lily():
        """1.1.68: Read Aloud's own voice (Kokoro on onnxruntime, espeak-ng
        inside the app) makes sound inside the sandbox."""
        from . import readaloud_lily
        why = readaloud_lily.why_not()
        if why:
            raise RuntimeError(why)
        pcm, rate = readaloud_lily.speak("Takeoff saved.")
        if len(pcm) < rate:            # under half a second of sound
            raise RuntimeError(f"{len(pcm)} bytes at {rate}")
        return [len(pcm), rate]
    step("sandbox: Lily voice", lily)

    def local_server():
        """Apple review, Dec 15 (2.4.5): the store copy has no
        network.server entitlement, so listening must be refused, and
        the features that listened say they're off."""
        s = socket.socket()
        try:
            try:
                s.bind(("0.0.0.0", 0))
                s.listen(1)
            except OSError as e:
                refused = f"refused: {e}"
            else:
                raise RuntimeError("listening was allowed: is "
                                   "network.server back in the entitlements?")
        finally:
            s.close()
        from . import clouddrive
        try:
            clouddrive.begin_sign_in("microsoft")
            raise RuntimeError("cloud drive sign-in still starts")
        except clouddrive.CloudError as e:
            if "Mac App Store version" not in str(e):
                raise
        return refused
    step("sandbox: no listening (store copy)", local_server)

    def outgoing():
        import urllib.request
        try:
            with urllib.request.urlopen("https://www.apple.com/",
                                        timeout=15) as r:
                return [r.status, os.environ.get("SSL_CERT_FILE", "")]
        except Exception as e:                            # noqa: BLE001
            # only a sandbox refusal or a certificate problem is a
            # failure; the runner's own network may be down
            import ssl
            if isinstance(e, (PermissionError, ssl.SSLError)) or \
                    "CERTIFICATE" in str(e) or "Operation not " \
                    "permitted" in str(e):
                raise
            return f"no answer ({e.__class__.__name__}), not the sandbox"
    step("sandbox: outgoing HTTPS", outgoing)

    def helper():
        import multiprocessing.spawn as sp
        exe = os.fsdecode(sp.get_executable())
        if os.path.basename(exe) != macstore.HELPER_NAME:
            raise RuntimeError(f"second processes start {exe}")
        return exe
    step("sandbox: second processes use the helper", helper)

    def no_outside_tools():
        from . import ocr, pdfa, updatecheck
        if ocr.find_tesseract() or pdfa.ghostscript():
            raise RuntimeError("an outside program would be run")
        if updatecheck.team_build():
            raise RuntimeError("own update check is on")
        return "none"
    step("store: no outside programs, no own updates", no_outside_tools)


def splash_version_text():
    from . import __version__
    return f"Version {__version__}"


def _stamp_version(pm):
    """Write the version under the tagline on the splash (Jon, Oct 19).
    Placed and sized as a share of the picture, so it lands in the same
    spot at any resolution."""
    from PySide6.QtGui import QColor, QFont, QPainter
    w, h = pm.width(), pm.height()
    p = QPainter(pm)
    try:
        p.setRenderHint(QPainter.TextAntialiasing, True)
        f = QFont("Segoe UI")
        f.setPixelSize(max(10, round(h * 0.024)))
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor("#5f6470"))
        p.drawText(round(w * 0.065), round(h * 0.662), splash_version_text())
    finally:
        p.end()
    return pm


def splash_company():
    """(name, logo path or "") of the company saved on this computer for
    proposals. Not drawn on the splash any more (Jon, Nov 24)."""
    try:
        from . import settings
        c = settings.get("company") or {}
    except Exception:
        return "", ""
    name = str(c.get("name", "") or "").strip()[:60]
    logo = str(c.get("logo", "") or "").strip()
    if logo and not os.path.isfile(logo):
        logo = ""
    return name, logo


def _show_splash(app):
    """Startup splash (splash.png next to the app, or bundled)."""
    from PySide6.QtGui import QPixmap
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, "splash.png")
    if not os.path.isfile(path):
        return None
    pm = QPixmap(path)
    if pm.isNull():
        return None
    try:
        _stamp_version(pm)
    except Exception:
        logging.getLogger(__name__).debug("ignored error", exc_info=True)
    # no company name or logo on the splash (Jon, Nov 24); the company
    # details stay in Settings for proposals
    splash = QSplashScreen(pm)
    splash.show()
    app.processEvents()
    return splash

def _set_icon(app):
    """Window and taskbar icon (icon.png next to the app, or bundled)."""
    import os
    import sys
    from PySide6.QtGui import QIcon
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    # the .ico holds hand-made 16-256 px images, which stay sharp on the
    # taskbar; the 1024 px PNG is the fallback
    icon = QIcon()
    for name in ("icon.ico", "icon.png"):
        path = os.path.join(base, name)
        if os.path.exists(path):
            icon = QIcon(path)
            if not icon.isNull():
                break
    if not icon.isNull():
        app.setWindowIcon(icon)
        for w in app.topLevelWidgets():
            w.setWindowIcon(icon)
    if sys.platform.startswith("linux"):
        # the desktop matches the window to its launcher (name, icon,
        # pinning) by this id: packaging/linux/*.desktop
        app.setDesktopFileName("com.quantisheet.QuantiSheet")
    if sys.platform == "win32":
        try:      # own taskbar button/icon instead of python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "QuantiSheet.App")
        except Exception:
            logging.getLogger(__name__).debug("ignored error", exc_info=True)


if __name__ == "__main__":
    sys.exit(run())
