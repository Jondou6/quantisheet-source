"""Read-only: is there a shared price database file ("QuantiSheet
Prices.db") somewhere usual on this PC? Names, sizes, times only."""
import datetime
import os

home = os.path.expanduser("~")
SKIP = {"AppData", "node_modules", ".venv", ".git", "__pycache__",
        "site-packages", "$Recycle.Bin"}
found = []
for top in (home,):
    for root, dirs, names in os.walk(top):
        depth = root[len(top):].count(os.sep)
        dirs[:] = [d for d in dirs if d not in SKIP and
                   not d.startswith("quantisheet-backup-")] \
            if depth < 5 else []
        for n in names:
            if n.lower() in ("quantisheet prices.db", "pdfstudio prices.db"):
                found.append(os.path.join(root, n))
print("found:", len(found))
for p in found:
    print("  ", p.replace(home, "~"), f"{os.path.getsize(p):,}",
          datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime(
              "%Y-%m-%d %H:%M"))
