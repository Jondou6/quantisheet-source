"""The made-up files for tools/web_test/sync_run.js (the same job and
workbook as tests/test_stack_gaps_dec12.py), and the PC's side after:

    python3 tools/web_test/sync_made_up.py make OUT_DIR
    python3 tools/web_test/sync_made_up.py check OUT_DIR

make: OUT_DIR/job.pdf (Slab and Carpet, priced), OUT_DIR/bid.xlsx and
OUT_DIR/OneDrive/QuantiSheet Sync with a "PC" that has bid Test Pier.
check: the PC syncs the folder (as the browser left it) and prints what
it sees, as JSON.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "tests"), ROOT]

from app import settings                                  # noqa: E402


def as_pc(out):
    d = os.path.join(out, "pc-settings")
    os.makedirs(d, exist_ok=True)
    settings.DIR = d
    settings.PATH = os.path.join(d, "settings.json")
    settings._cache = None
    from app import syncfolder
    settings.set(syncfolder.NAME_KEY, "PC")
    syncfolder.set_folder(os.path.join(out, "OneDrive"))
    return syncfolder


def make(out):
    import test_stack_gaps_dec12 as t
    from app import bidboard
    os.makedirs(os.path.join(out, "OneDrive"), exist_ok=True)
    t._job().save(os.path.join(out, "job.pdf"))
    t._book(os.path.join(out, "bid.xlsx"))
    sf = as_pc(out)
    bidboard.save({"project": "Test Pier", "gc": "Test GC"})
    sf.sync()
    sf.write_bundle()
    print(json.dumps({"ok": True}))


def check(out):
    import openpyxl
    from app import bidboard
    sf = as_pc(out)
    sf.write_bundle()                     # takes in a phone's saved sync file
    r = sf.sync()
    got = {"bids": sorted(o["project"] for o in bidboard.load()),
           "devices": sorted(d["name"] for d in sf.devices()),
           "changed": r["changed"]}
    p = os.path.join(out, "bid-after.xlsx")
    if os.path.isfile(p):
        wb = openpyxl.load_workbook(p)
        got["sheets"] = wb.sheetnames
        ws = wb["QuantiSheet"] if "QuantiSheet" in wb.sheetnames else None
        got["rows"] = [ws.cell(r, 2).value for r in range(4, 6)] if ws else []
        got["kept"] = wb["Notes"]["A1"].value
    print(json.dumps(got))


if __name__ == "__main__":
    tempfile.tempdir = None
    {"make": make, "check": check}[sys.argv[1]](sys.argv[2])
