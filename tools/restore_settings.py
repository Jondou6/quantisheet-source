"""Put QuantiSheet's settings and saved data back from an automatic backup,
keeping the price database that is there now (Dec 4, Jon said yes: the
data folder was emptied; the Dec 3 backup has the settings, and the price
database was already restored from a newer copy).

    python tools/restore_settings.py <backup .zip or its date>         look only
    python tools/restore_settings.py <backup .zip or its date> --go    restore

Refuses while QuantiSheet is running. What is in the folder now is saved
first (a zip beside the backup). Every file in the backup's data-folder
part goes back except prices.db. Prints file names and counts only -
nothing from inside the files."""
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import databackup, settings                     # noqa: E402

KEEP_NOW = {"prices.db"}


def running():
    try:
        out = subprocess.run(["tasklist", "/FI",
                              "IMAGENAME eq QuantiSheet.exe", "/NH"],
                             capture_output=True, text=True,
                             timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return "QuantiSheet.exe" in out


def main(a):
    src = os.path.abspath(a[0])
    if not os.path.isfile(src):          # a date: the automatic copy of it
        src = os.path.join(databackup.default_dir(),
                           f"QuantiSheet data {a[0]}.zip")
    meta = databackup.contents(src)
    print("backup made:", meta.get("made"), "| by QuantiSheet",
          meta.get("app"), "|", meta["count"], "files")
    with zipfile.ZipFile(src) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()
                 and i.filename.startswith("quantisheet/")]
        left = z.read("LEFT OUT.txt").decode("utf-8", "replace") \
            if "LEFT OUT.txt" in z.namelist() else ""
    rels = [n[len("quantisheet/"):] for n in names]
    put = [r for r in rels if r not in KEEP_NOW]
    print("to put back:", len(put), "files:",
          sorted({r.split("/")[0] for r in put}))
    print("kept as it is now:", sorted(KEEP_NOW & set(rels)))
    if left:
        print("not in this backup (it had no password):",
              [ln for ln in left.splitlines()[1:] if ln.strip()])
    if "--go" not in a:
        print("looked only (add --go to restore)")
        return
    r = running()
    if r is None:
        sys.exit("couldn't tell whether QuantiSheet is running - "
                 "nothing changed")
    if r:
        sys.exit("QuantiSheet is running - close it first; nothing changed")
    import datetime
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H%M%S")
    safety = os.path.join(os.path.dirname(src),
                          f"QuantiSheet data before restore {stamp}.zip")
    s = databackup.make(safety, [("quantisheet", settings.DIR)])
    print("what was there is saved:", os.path.basename(safety),
          s["files"], "files")
    root = os.path.normpath(settings.DIR)
    n = 0
    with zipfile.ZipFile(src) as z:
        for rel in put:
            dest = os.path.normpath(os.path.join(root, rel))
            if not dest.startswith(root + os.sep):
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open("quantisheet/" + rel) as f, \
                    open(dest + ".restoring", "wb") as out:
                shutil.copyfileobj(f, out)
            os.replace(dest + ".restoring", dest)
            n += 1
    print("put back:", n, "files")
    have = sum(len(fs) for _d, _s, fs in os.walk(root))
    print("the data folder now holds", have, "files")


if __name__ == "__main__":
    main(sys.argv[1:])
