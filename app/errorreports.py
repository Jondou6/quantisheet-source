"""Send error reports automatically (Jon, Nov 25: "Send reports
automatically"; receiver on Cloudflare, private; switch on the Help menu).

Dec 17 (chief's Sentry account): every installed copy - Windows, Mac and
Linux, Store or not - sends its crash reports to QuantiSheet's Sentry
project (SENTRY_DSN), once the person has seen what is sent: the
first-start notice (telemetry_ui.py) or Help > Send Error Reports
Automatically. Until then, and whenever it is unticked, nothing is sent.
The team (tester) copy also keeps sending to its own receiver
(REPORT_URL), as before. A source run never sends (shipped()).

When QuantiSheet saves a crash report (crashreport.write), the report's
first part - what happened, the version, the system's version and the
error's code trace - is sent over https. Never sent: the log, drawings,
job files, file and folder names, email addresses, prices, the computer's
name or the user's name. Paths, file names and money amounts in the error
text are replaced before it leaves (scrub). At most PER_DAY reports a day.
IT turns it off with DisableErrorReports (or OfflineMode). A failure to
send is silent: a report must never cause another error."""
import json
import logging
import platform
import re
import sys
import threading
import time
import urllib.request
import uuid
from urllib.parse import urlparse

log = logging.getLogger("quantisheet")

REPORT_URL = "https://reports.quantisheet.com/v1/report"
REPORT_HOST = urlparse(REPORT_URL).hostname
# Sentry (org allstate-services-llc, project QuantiSheet). A DSN's key is
# public by design: it can only add events to this one project.
SENTRY_DSN = ("https://15bdfe5a8de9bd7615bb5fbb2fe085ae@o4512614465404928"
              ".ingest.us.sentry.io/4512614467371008")
_DSN = urlparse(SENTRY_DSN)
SENTRY_HOST = _DSN.hostname
SENTRY_KEY = _DSN.username
SENTRY_URL = (f"https://{SENTRY_HOST}/api/{_DSN.path.strip('/')}"
              "/envelope/")
S_ON = "error_reports_auto"
S_DAY = "error_reports_day"          # [YYYY-MM-DD, count]
PER_DAY = 5
MAX_CHARS = 40_000
LOG_MARK = "--- last lines of the log ---"
MENU_TEXT = "Send Error Reports Automatically"
EXPLAIN = (
    "When QuantiSheet hits an error or closes unexpectedly, it will send "
    "a short report to the QuantiSheet team by itself: what happened, the "
    "QuantiSheet and system versions, and where in the program the error "
    "was.\n\nNever sent: drawings, job files, file or folder names, "
    "prices, email addresses, your name or the log.\n\nTurn it off here "
    "at any time.")

# code frames keep the program's own file (app\x.py); every other path,
# quoted file name and money amount is replaced
_FRAME = re.compile(r'File "[^"\n]*?[\\/]((?:app|quantisheet_\w+)[\\/]'
                    r'[^"\n]+)"')
_OTHER_FRAME = re.compile(r'File "[^"\n]*?[\\/]([^"\\/\n]+)"')
_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:Users|home|mnt)/)"
                   r"[^\n\"'<>|*?]*")
_FILE = re.compile(r"[^\s\"'\\/:]+\.(?:pdf|xlsx?|xlsm|csv|dwg|dxf|docx?|zip|"
                   r"json|txt|png|jpe?g|tiff?|qs\w*)\b", re.I)
_QUOTED_FILE = re.compile(r"(['\"])[^'\"\n]*\.(?:pdf|xlsx?|xlsm|csv|dwg|dxf|"
                          r"docx?|zip|json|txt|png|jpe?g|tiff?|qs\w*)\1",
                          re.I)
_MONEY = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def scrub(text):
    """The report text with nothing of the user's in it."""
    keep = []

    def frame(m):
        keep.append(m.group(1).replace("\\", "/"))
        return f'File "\x00{len(keep) - 1}\x00"'
    t = _FRAME.sub(frame, text)
    t = _OTHER_FRAME.sub(frame, t)        # libraries: the file's name only
    t = _QUOTED_FILE.sub(r"\1[file]\1", t)
    t = _PATH.sub("[path]", t)
    t = _FILE.sub("[file]", t)
    t = _MONEY.sub("$[amount]", t)
    t = _EMAIL.sub("[email removed]", t)
    # an error message that named a file or folder goes altogether (words
    # of a file name with spaces would be left beside the marker)
    out = []
    for line in t.split("\n"):
        if ("[file]" in line or "[path]" in line) and \
                not line.lstrip().startswith("File "):
            line = line.split(": ", 1)[0] + \
                ": [message removed: it named a file]"
        out.append(line)
    t = "\n".join(out)
    return re.sub("\x00(\\d+)\x00", lambda m: keep[int(m.group(1))], t)


def body_of(report_text):
    """What is sent of a saved crash report: everything above the log."""
    head = report_text.split(LOG_MARK, 1)[0].rstrip()
    return scrub(head)[:MAX_CHARS]


def shipped():
    """An installed copy (frozen), not a run from the source: a developer's
    own errors aren't reported."""
    return bool(getattr(sys, "frozen", False))


def team_copy():
    try:
        from . import updatecheck
        return bool(updatecheck.team_build())
    except Exception:                                     # noqa: BLE001
        return False


def available():
    """The Help menu item exists: an installed copy (any edition, on any
    system), a real receiver, and IT hasn't turned it off."""
    try:
        from . import policy
        return bool(SENTRY_HOST and SENTRY_KEY) and \
            ".invalid" not in SENTRY_HOST and \
            (shipped() or team_copy()) and policy.allowed("errorreports")
    except Exception:                                     # noqa: BLE001
        return False


def is_on():
    from . import settings
    return settings.get(S_ON, False) is True


def asked():
    """The person has made a choice (the first-start notice or the Help
    menu): before that the setting is missing and nothing is sent."""
    from . import settings
    return settings.get(S_ON) is not None


def set_on(on):
    from . import settings
    settings.set(S_ON, bool(on))


def _under_limit(today=None):
    from . import settings
    today = today or time.strftime("%Y-%m-%d")
    day = settings.get(S_DAY) or ["", 0]
    try:
        n = int(day[1]) if day[0] == today else 0
    except (TypeError, ValueError, IndexError):
        n = 0
    if n >= PER_DAY:
        return False
    settings.set(S_DAY, [today, n + 1])
    return True


def _post(payload, opener=None, timeout=20):
    from . import policy
    policy.check("errorreports", REPORT_URL)
    req = urllib.request.Request(
        REPORT_URL, data=json.dumps(payload).encode("utf-8"), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-QuantiSheet-Report", "1")
    # Cloudflare refuses Python's default agent name (HTTP 403)
    req.add_header("User-Agent", "QuantiSheet/" + payload.get("version", ""))
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return r.status


def edition():
    """Which copy this is, for the report's tags: team, store, linux, mac
    or windows."""
    if team_copy():
        return "team"
    try:
        from . import betalicense
        if betalicense.is_store():
            return "store"
        if betalicense.is_linux():
            return "linux"
    except Exception:                                     # noqa: BLE001
        pass
    return "mac" if sys.platform == "darwin" else (
        "linux" if sys.platform.startswith("linux") else "windows")


def system_name():
    return {"darwin": "macOS", "win32": "Windows"}.get(
        sys.platform, "Linux" if sys.platform.startswith("linux")
        else sys.platform)


_TB_FRAME = re.compile(r'^\s*File "([^"\n]+)", line (\d+), in (.+)$', re.M)
_EXC_LINE = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|"
                       r"Interrupt|Warning|Fault)\w*)(?::\s?(.*))?$", re.M)
_WHAT = re.compile(r"^What: (.+)$", re.M)


def sentry_event(body, kind=""):
    """A Sentry event made from a scrubbed report body (body_of): the
    error's type, its message (already scrubbed) and the program's own code
    frames. No user, no computer name, no IP address field, no log."""
    from . import __version__
    frames = [{"filename": f, "lineno": int(n), "function": fn.strip(),
               "in_app": f.startswith(("app/", "quantisheet_"))}
              for f, n, fn in _TB_FRAME.findall(body)]
    exc = None
    for m in _EXC_LINE.finditer(body):
        exc = m                                 # the last one is the error
    what = _WHAT.search(body)
    kind = kind or (what.group(1) if what else "error")
    etype = exc.group(1) if exc else kind.split(":")[-1].strip() or "Error"
    value = (exc.group(2) or "") if exc else ""
    level = "error" if kind.startswith("error") else "fatal"
    return {
        "event_id": uuid.uuid4().hex,
        "timestamp": time.time(),
        "platform": "python",
        "level": level,
        "logger": "quantisheet",
        "release": f"quantisheet@{__version__}",
        "environment": "team" if team_copy() else "production",
        "server_name": "",                      # never the computer's name
        "tags": {"edition": edition(), "os": system_name(),
                 "kind": kind.split(":")[0]},
        "contexts": {"os": {"name": system_name(),
                            "version": platform.release()},
                     "runtime": {"name": "CPython",
                                 "version": platform.python_version()}},
        "exception": {"values": [{
            "type": etype, "value": value[:2000],
            "stacktrace": {"frames": frames[-50:]} if frames else None}]},
        "extra": {"report": body[:8000]},
    }


def _post_sentry(event, opener=None, timeout=20):
    """POST one event to Sentry as an envelope."""
    from . import __version__, policy
    policy.check("errorreports", SENTRY_URL)
    head = {"event_id": event["event_id"],
            "sent_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    item = json.dumps(event).encode("utf-8")
    data = (json.dumps(head) + "\n" +
            json.dumps({"type": "event", "length": len(item)}) +
            "\n").encode("utf-8") + item + b"\n"
    req = urllib.request.Request(SENTRY_URL, data=data, method="POST")
    req.add_header("Content-Type", "application/x-sentry-envelope")
    req.add_header("X-Sentry-Auth",
                   f"Sentry sentry_version=7, sentry_key={SENTRY_KEY}, "
                   f"sentry_client=quantisheet/{__version__}")
    req.add_header("User-Agent", "QuantiSheet/" + __version__)
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return r.status


def maybe_send(path, opener=None, wait=False):
    """Send the report at `path` if this copy may and the person said so:
    to Sentry, and from the team copy to its own receiver too. Returns the
    thread (or with wait the HTTP status: the team receiver's in the team
    copy, Sentry's in the others), None when nothing is sent. Never
    raises."""
    try:
        if not (available() and is_on()):
            return None
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        from . import __version__
        payload = {"app": "quantisheet", "version": __version__,
                   "report": body_of(text)}
        if not payload["report"] or not _under_limit():
            return None
        team = team_copy()

        def work():
            got = None
            try:
                got = _post_sentry(sentry_event(payload["report"]), opener)
            except Exception as e:                        # noqa: BLE001
                log.info("error report not sent to Sentry: %s",
                         type(e).__name__)
            if team:
                try:
                    got = _post(payload, opener)
                except Exception as e:                    # noqa: BLE001
                    log.info("error report not sent: %s", type(e).__name__)
                    got = None
            return got
        if wait:
            return work()
        t = threading.Thread(target=work, daemon=True,
                             name="error-report")
        t.start()
        return t
    except Exception:                                     # noqa: BLE001
        return None


def install(win, menu, before=None):
    """Help > Send Error Reports Automatically (a tick; every installed
    copy). Turning it on shows what is sent first."""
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
