"""Read-only: what happened to QuantiSheet's installs today (Dec 4: both
copies went missing during a Store-copy test). Prints the log lines that
show a start, a version, an update, an uninstall or a crash, the settings
that bear on it, and the install folders' file times. Changes nothing."""
import datetime
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import branding, settings                       # noqa: E402

day = sys.argv[1] if len(sys.argv) > 1 else \
    datetime.date.today().isoformat()
log = os.path.join(settings.DIR, "quantisheet.log")
PAT = re.compile(r"starting|update|unins|remove|packaged|Store|install|"
                 r"Traceback|ERROR|CRITICAL|fatal|exit|closing|quit", re.I)
print("log:", log, os.path.getsize(log) if os.path.isfile(log) else "none")
if os.path.isfile(log):
    n = 0
    with open(log, encoding="utf-8", errors="replace") as f:
        for ln in f:
            if ln.startswith(day) and PAT.search(ln):
                n += 1
                if n <= 120:
                    print("  ", re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+",
                                       "<email>", ln.rstrip()[:200]))
    print("  lines shown/matched:", min(n, 120), n)
try:
    s = json.load(open(settings.PATH, encoding="utf-8"))
except Exception as e:                                    # noqa: BLE001
    s = {}
    print("settings unreadable:", e)
for k in ("msix_old_install_asked", "update_ready", "update_waiting",
          "update_seen_version", "update_last_check", "update_skip_version",
          "update_check_enabled"):
    v = s.get(k)
    if isinstance(v, dict):
        v = {a: b for a, b in v.items() if a in ("version", "tries", "path")}
    print(f"setting {k}: {v}")


def t(p):
    return datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime(
        "%Y-%m-%d %H:%M:%S")


exe = branding.installed_exe()
d = os.path.dirname(exe)
print("install folder:", d, "exists" if os.path.isdir(d) else "MISSING")
for p in sorted(glob.glob(os.path.join(d, "*.exe")) +
                glob.glob(os.path.join(d, "unins*"))):
    print(f"   {os.path.basename(p):22} {t(p)}")
tmp = os.environ.get("TEMP", "")
for p in sorted(glob.glob(os.path.join(tmp, "Setup Log*.txt")),
                key=os.path.getmtime)[-6:]:
    print("setup log:", os.path.basename(p), t(p))
dl = os.path.join(os.environ.get("LOCALAPPDATA", ""), "QuantiSheet")
for root in (dl, os.path.join(dl, "updates")):
    for p in sorted(glob.glob(os.path.join(root, "*Setup*.exe"))):
        print("download:", os.path.basename(p), t(p))
