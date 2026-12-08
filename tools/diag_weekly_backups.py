"""Read-only: the weekly QuantiSheet data backups on this PC (names, sizes,
times, and how many files each holds - nothing is opened or changed)."""
import datetime
import glob
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import databackup                               # noqa: E402

home = os.path.expanduser("~")
places = {databackup.default_dir()}
for base in (home, os.path.join(home, "OneDrive")):
    places.add(os.path.join(base, "Documents", "QuantiSheet Backups"))
for d in sorted(places):
    print("folder:", d.replace(home, "~"),
          "" if os.path.isdir(d) else "(not there)")
    for p in sorted(glob.glob(os.path.join(d, "*"))):
        t = datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime(
            "%Y-%m-%d %H:%M")
        extra = ""
        if p.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(p) as z:
                    names = z.namelist()
                tops = sorted({n.split("/")[0] for n in names})
                has = [k for k in ("settings.json", "toolchest.json",
                                   "assemblies.json", "prices.db")
                       if any(n.endswith("/" + k) or n == k for n in names)]
                extra = f" | {len(names)} files | top: {tops[:6]} | has: {has}"
            except Exception as e:                        # noqa: BLE001
                extra = f" | unreadable: {e}"
        print(f"   {os.path.basename(p):44} {os.path.getsize(p):>12,} {t}"
              f"{extra}")
