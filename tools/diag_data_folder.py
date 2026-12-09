"""Read-only: is QuantiSheet's own data folder intact? Prints how many
files it holds, the oldest and newest file times, and the main files'
sizes and times (names only; nothing is opened). Also lists the folder
backups on this PC. Changes nothing."""
import datetime
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import settings                                 # noqa: E402


def t(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def look(d, label):
    print(f"{label}: {d}", "" if os.path.isdir(d) else "MISSING")
    if not os.path.isdir(d):
        return
    files = []
    for root, _dirs, names in os.walk(d):
        for n in names:
            p = os.path.join(root, n)
            try:
                files.append((os.path.getmtime(p), os.path.getsize(p), p))
            except OSError:
                pass
    if not files:
        print("   empty")
        return
    print(f"   {len(files)} files, {sum(f[1] for f in files):,} bytes, "
          f"oldest {t(min(files)[0])}, newest {t(max(files)[0])}")
    try:
        print(f"   folder made {t(os.path.getctime(d))}")
    except OSError:
        pass
    top = sorted(os.listdir(d))
    for n in top[:60]:
        p = os.path.join(d, n)
        kind = "dir " if os.path.isdir(p) else "file"
        size = "" if os.path.isdir(p) else f"{os.path.getsize(p):,}"
        print(f"   {kind} {n:38} {size:>14} {t(os.path.getmtime(p))}")


look(settings.DIR, "data folder")
home = os.path.expanduser("~")
for p in sorted(glob.glob(os.path.join(home, "quantisheet-backup-*")))[-4:]:
    print("backup:", os.path.basename(p))
    for sub in (".quantisheet", "data", "home"):
        q = os.path.join(p, sub)
        if os.path.isdir(q):
            print("   has", sub, len(os.listdir(q)), "entries")
    print("   top:", sorted(os.listdir(p))[:12])
