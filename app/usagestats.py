"""Anonymous usage statistics (Dec 17, chief's PostHog account).

Which parts of QuantiSheet get used, so the work goes where people are:
"app opened" once a start (version, edition, system) and "feature used"
with the name of the menu command clicked (main_window._act), each
command counted at most once a start. Sent to QuantiSheet's PostHog
project (US cloud) in one batch every FLUSH_EVERY seconds and when
QuantiSheet closes.

Only once the person has seen what is sent (the first-start notice,
telemetry_ui.py, or Help > Share Anonymous Usage Statistics) and left it
on. Never sent: drawings, file or folder names, anything typed, prices,
email addresses, names, the computer's name or a license key. Each copy
has a random id (S_ID) made for this and nothing else - not tied to the
license, the sign-in or the computer - and PostHog is told not to look up
a place from the internet address ($geoip_disable) nor make a person
profile ($process_person_profile). A source run never sends. IT turns it
off with DisableUsageStats (or OfflineMode). A failure to send is silent."""
import json
import logging
import platform
import re
import sys
import threading
import time
import urllib.request
import uuid

log = logging.getLogger("quantisheet")

# PostHog project 823896 (QuantiSheet and QuantiLink share it; "app" tells
# them apart). The project key is public by design: it can only add events.
POSTHOG_HOST = "us.i.posthog.com"
POSTHOG_KEY = "phc_zZ77f5Uj85DKP2fAzHXkSCDkTj5nJSSwWNNsbDnLNtWc"
BATCH_URL = f"https://{POSTHOG_HOST}/batch/"
S_ON = "usage_stats"
S_ID = "usage_stats_id"
MENU_TEXT = "Share Anonymous Usage Statistics"
EXPLAIN = (
    "QuantiSheet will send the QuantiSheet team anonymous counts of which "
    "commands are used - the command's name, the QuantiSheet and system "
    "versions, and a random number made for this copy - so the work goes "
    "where people need it.\n\nNever sent: drawings, job files, file or "
    "folder names, anything you type, prices, email addresses or your name."
    "\n\nTurn it off here at any time.")
FLUSH_EVERY = 600               # seconds
MAX_QUEUE = 300
_queue = []
_seen = set()
_lock = threading.Lock()
_timer = [None]
# a command name that could hold the user's words (a recent file, a
# saved view, a company) is never sent
_UNSAFE = re.compile(r"[\\/:@$]|\.\w{2,4}\b|\d{3,}")


def available():
    """An installed copy and IT allows it."""
    try:
        from . import errorreports, policy
        return (errorreports.shipped() or errorreports.team_copy()) and \
            policy.allowed("usagestats")
    except Exception:                                     # noqa: BLE001
        return False


def is_on():
    from . import settings
    return settings.get(S_ON, False) is True


def asked():
    from . import settings
    return settings.get(S_ON) is not None


def set_on(on):
    from . import settings
    settings.set(S_ON, bool(on))
    if not on:
        with _lock:
            _queue.clear()


def install_id():
    """This copy's random id for the statistics (made the first time)."""
    from . import settings
    v = settings.get(S_ID)
    if not isinstance(v, str) or len(v) != 32:
        v = uuid.uuid4().hex
        settings.set(S_ID, v)
    return v


def _base():
    from . import __version__, errorreports
    return {"app": "quantisheet", "platform": "desktop",
            "version": __version__, "edition": errorreports.edition(),
            "os": errorreports.system_name(), "os_version": platform.release(),
            "$geoip_disable": True, "$process_person_profile": False,
            "$lib": "quantisheet"}


def clean_name(text):
    """A menu command's name as sent, or None when it might hold the
    user's own words."""
    t = (text or "").replace("&&", "\x00").replace("&", "").replace(
        "\x00", "&").replace("\u2026", "").replace("...", "").strip()
    if not t or len(t) > 60 or _UNSAFE.search(t):
        return None
    return t


def track(event, props=None):
    """Queue one event (nothing when it is off). Never raises."""
    try:
        if not (available() and is_on()):
            return False
        p = _base()
        p.update(props or {})
        with _lock:
            if len(_queue) >= MAX_QUEUE:
                return False
            _queue.append({"event": event, "properties": p,
                           "timestamp": time.strftime(
                               "%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        _arm()
        return True
    except Exception:                                     # noqa: BLE001
        return False


def feature(text):
    """A menu command was used: counted once a start."""
    name = clean_name(text)
    if not name or name in _seen:
        return False
    _seen.add(name)
    return track("feature used", {"feature": name})


def _arm():
    if _timer[0] is None:
        t = threading.Timer(FLUSH_EVERY, _tick)
        t.daemon = True
        _timer[0] = t
        t.start()


def _tick():
    _timer[0] = None
    flush()


def _post(batch, opener=None, timeout=15):
    from . import __version__, policy
    policy.check("usagestats", BATCH_URL)
    req = urllib.request.Request(
        BATCH_URL, data=json.dumps({"api_key": POSTHOG_KEY,
                                    "batch": batch}).encode("utf-8"),
        method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "QuantiSheet/" + __version__)
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return r.status


def flush(opener=None, timeout=15):
    """Send what is queued. Returns the HTTP status, None when nothing was
    sent. Never raises."""
    try:
        with _lock:
            batch = list(_queue)
            _queue.clear()
        if not batch or not (available() and is_on()):
            return None
        did = install_id()
        for e in batch:
            e["distinct_id"] = did
        return _post(batch, opener, timeout)
    except Exception as e:                                # noqa: BLE001
        log.info("usage statistics not sent: %s", type(e).__name__)
        return None


def started():
    """QuantiSheet opened: one "app opened" event, sent soon after."""
    if track("app opened"):
        t = threading.Timer(30, flush)
        t.daemon = True
        t.start()


def closing():
    """QuantiSheet is quitting: send what is left, briefly."""
    flush(timeout=3)


def install(win, menu, before=None):
    """Help > Share Anonymous Usage Statistics (a tick). Turning it on
    shows what is sent first."""
    if not available():
        return None
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QMessageBox
    a = QAction(MENU_TEXT, win)
    a.setCheckable(True)
    a.setChecked(is_on())

    def toggled(on):
        if on:
            box = QMessageBox(QMessageBox.Question, MENU_TEXT, EXPLAIN,
                              QMessageBox.Ok | QMessageBox.Cancel, win)
            box.button(QMessageBox.Ok).setText("Turn On")
            if box.exec() != QMessageBox.Ok:
                a.blockSignals(True)
                a.setChecked(False)
                a.blockSignals(False)
                return
        set_on(on)
    a.toggled.connect(toggled)
    if before is not None:
        menu.insertAction(before, a)
    else:
        menu.addAction(a)
    return a


if sys.platform == "emscripten":         # the web build has its own (JS)
    available = lambda: False            # noqa: E731
