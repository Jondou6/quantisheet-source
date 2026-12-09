"""Put a backed-up price database back (Dec 4, Jon said yes: the data
folder was emptied and yesterday's backup has the real one).

    python tools/restore_prices.py <backup .db>          look only
    python tools/restore_prices.py <backup .db> --go     restore

Refuses while QuantiSheet is running. Checks the backup opens and is
whole, keeps the database that is there now beside it as
prices-before-restore-<time>.db, copies the backup in (through SQLite, so
a half-written file can't result), then checks the result. Prints counts
only - no names, no prices."""
import datetime
import os
import sqlite3
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import settings                                 # noqa: E402


def counts(p):
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        ok = con.execute("pragma integrity_check").fetchone()[0]
        out = {}
        for (name,) in con.execute(
                "select name from sqlite_master where type='table' "
                "and name not like 'sqlite_%' order by name"):
            out[name] = con.execute(
                f'select count(*) from "{name}"').fetchone()[0]
        return ok, out
    finally:
        con.close()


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
    dst = os.path.join(settings.DIR, "prices.db")
    ok, c = counts(src)
    print("backup:", os.path.getsize(src), "bytes, check:", ok,
          "| rows:", c)
    if os.path.isfile(dst):
        ok2, c2 = counts(dst)
        print("there now:", os.path.getsize(dst), "bytes, check:", ok2,
              "| rows:", c2)
    if ok != "ok":
        sys.exit("the backup doesn't pass its check - nothing changed")
    if "--go" not in a:
        print("looked only (add --go to restore)")
        return
    r = running()
    if r is None:
        sys.exit("couldn't tell whether QuantiSheet is running - "
                 "nothing changed")
    if r:
        sys.exit("QuantiSheet is running - close it first; nothing changed")
    os.makedirs(settings.DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    if os.path.isfile(dst):
        keep = os.path.join(settings.DIR,
                            f"prices-before-restore-{stamp}.db")
        a_, b_ = sqlite3.connect(dst), sqlite3.connect(keep)
        with b_:
            a_.backup(b_)
        a_.close()
        b_.close()
        print("kept what was there as:", os.path.basename(keep))
    tmp = dst + ".restoring"
    for p in (tmp,):
        if os.path.exists(p):
            sys.exit(f"{p} is in the way - nothing changed")
    s_, t_ = sqlite3.connect(f"file:{src}?mode=ro", uri=True), \
        sqlite3.connect(tmp)
    with t_:
        s_.backup(t_)
    s_.close()
    t_.close()
    ok3, c3 = counts(tmp)
    if ok3 != "ok" or c3 != c:
        sys.exit("the copy doesn't match the backup - nothing changed "
                 f"(left {tmp})")
    os.replace(tmp, dst)
    for ext in ("-wal", "-shm"):          # the old file's side files
        if os.path.exists(dst + ext):
            os.replace(dst + ext, dst + ext + f".old-{stamp}")
    ok4, c4 = counts(dst)
    print("restored:", os.path.getsize(dst), "bytes, check:", ok4,
          "| rows:", c4, "| same as the backup:", c4 == c)


if __name__ == "__main__":
    main(sys.argv[1:])
