"""Read-only: where copies of QuantiSheet's own data might still be on
this PC (Dec 4: the data folder was emptied). Looks for the price
database, settings and service records by file name in the folder backups
and a few usual places. Names, sizes and times only. Changes nothing."""
import datetime
import glob
import os

home = os.path.expanduser("~")
NAMES = ("prices.db", "prices-backup.db", "settings.json", "service.db",
         "timelog.json", "toolchest.json")


def t(p):
    return datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime(
        "%Y-%m-%d %H:%M")


roots = sorted(glob.glob(os.path.join(home, "quantisheet-backup-*"))) + \
    sorted(glob.glob(os.path.join(home, ".quantisheet*"))) + \
    sorted(glob.glob(os.path.join(home, "OneDrive", ".quantisheet*"))) + \
    sorted(glob.glob(os.path.join(home, "AppData", "Local",
                                  "QuantiSheet*")))
print("places looked at:", len(roots))
for r in roots:
    hits = []
    if os.path.isfile(r):
        continue
    for n in os.listdir(r):
        p = os.path.join(r, n)
        if os.path.isfile(p) and (n in NAMES or n.endswith(".db")):
            hits.append(p)
    for sub in ("data", "backup", "backups"):
        for p in glob.glob(os.path.join(r, sub, "*")):
            if os.path.isfile(p) and (os.path.basename(p) in NAMES or
                                      p.endswith(".db")):
                hits.append(p)
    label = r.replace(home, "~")
    print(f"{label}: made {t(r)}")
    for p in hits:
        print(f"    {os.path.relpath(p, r):34} {os.path.getsize(p):>12,} "
              f"{t(p)}")
bin_ = os.path.join(os.environ.get("SystemDrive", "C:") + os.sep,
                    "$Recycle.Bin")
print("recycle bin folder readable:", os.path.isdir(bin_))
