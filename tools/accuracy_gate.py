"""Takeoff accuracy check on the real test jobs (Nov 25 optimization list:
"Takeoff accuracy check on real jobs after every build").

    python tools/accuracy_gate.py            check against the last good run
    python tools/accuracy_gate.py --accept   make this run the new baseline
    python tools/accuracy_gate.py --report   also write the numbers as a
                                             page you can publish
                                             (.run\\accuracy_report.md)

On this PC's test plan sets in _incoming\\plans (they never leave the PC):
- Auto Takeoff Rooms on the HMB set's A101 against truth.csv's room areas
  (tools/truth_rooms.py), and
- Auto Scale on every sheet of the HMB and Dillon sets.
It compares with .run\\accuracy_baseline.json (kept on this PC only, never
in the repository) and prints REGRESSION for a room that passed and now
fails, or a sheet whose scale was found and now isn't, or changed. Exit 1
on a regression. tools/build_installer.py runs it after every build and
puts the result line in the build log. Quantities only.

--report (plan item 10) writes the same numbers as a short page: rooms
within tolerance, the typical and worst miss, and scales read per set. The
sets are called "Set A", "Set B": no job, owner, sheet or room names are
in it, so the page can be shown to anyone. It stays in .run until you
decide to publish it."""
import contextlib
import glob
import io
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PLANS = os.path.join(ROOT, "_incoming", "plans")
BASE = os.path.join(ROOT, ".run", "accuracy_baseline.json")
SCALE_SETS = {"hmb": "harbor_springs_hmb_bid_drawings.pdf",
              "dillon": os.path.join("Dillon", "Bid Drawings.pdf")}


WHY = {}       # set name -> {sheet: why no scale ('nts', 'as_shown', '')}


def rooms():
    import truth_rooms
    quiet = io.StringIO()
    with contextlib.redirect_stdout(quiet):
        r = truth_rooms.run("hmb")
    return r


def scales(name):
    import fitz
    from app import acrobat, aitakeoff as ait, autoscale
    path = os.path.join(PLANS, SCALE_SETS[name])
    doc = fitz.open(path)                 # read-only: nothing is saved
    need = ait.ocr_needed(doc)
    if need:
        acrobat.make_searchable(doc, sorted(need), vertical=True)
    rows = autoscale.detect(doc, use_ocr=True)
    doc.close()
    WHY[name] = {str(r["page"] + 1): r.get("why") or "" for r in rows
                 if r["status"] == "none"}
    return {str(r["page"] + 1): [r["status"], r.get("label")] for r in rows}


def measure():
    out = {"rooms": None, "scales": {}, "seconds": {}}
    if os.path.isfile(os.path.join(PLANS, "truth.csv")):
        t = time.time()
        out["rooms"] = rooms()
        out["seconds"]["rooms"] = round(time.time() - t)
    for name, rel in SCALE_SETS.items():
        if os.path.isfile(os.path.join(PLANS, rel)):
            t = time.time()
            out["scales"][name] = scales(name)
            out["seconds"][name] = round(time.time() - t)
    return out


def compare(base, now):
    """[problem lines] - empty when nothing got worse."""
    bad = []
    if base.get("rooms") and now.get("rooms"):
        for no, b in base["rooms"]["rooms"].items():
            n = now["rooms"]["rooms"].get(no)
            if b["ok"] and not (n and n["ok"]):
                bad.append(f"room {no}: was within tolerance "
                           f"({b['err']:+.1f}%), now "
                           + (f"{n['err']:+.1f}%" if n and n["err"] is not
                              None else "not traced"))
    for name, b in (base.get("scales") or {}).items():
        n = (now.get("scales") or {}).get(name)
        if n is None:
            continue
        for page, (st, label) in b.items():
            st2, label2 = n.get(page, ["none", None])
            if st != "none" and (st2 == "none" or label2 != label):
                bad.append(f"{name} sheet {page}: scale was {label} "
                           f"({st}), now {label2} ({st2})")
    return bad


def summary(now):
    parts = []
    if now.get("rooms"):
        parts.append(f"rooms {now['rooms']['ok']}/{now['rooms']['n']}")
    for name, rows in (now.get("scales") or {}).items():
        found = sum(st != "none" for st, _l in rows.values())
        part = f"{name} scales {found}/{len(rows)}"
        why = WHY.get(name)
        if why is not None:
            # Dec 4: a sheet that says it isn't to scale, or has no scaled
            # view, isn't a miss - only the rest are
            nts = sum(w == "nts" for w in why.values())
            shown = sum(w == "as_shown" for w in why.values())
            part += (f" ({nts} not to scale, {shown} with no scaled view, "
                     f"{len(why) - nts - shown} unread)")
        parts.append(part)
    return ", ".join(parts) or "no test plan sets on this PC"


REPORT = os.path.join(ROOT, ".run", "accuracy_report.md")


def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def report(now, why=None, day=None, version=""):
    """The run as a page for publishing (Markdown). Sets are lettered in
    the order they were measured; nothing from the drawings is named."""
    import datetime
    why = WHY if why is None else why
    day = day or datetime.date.today().strftime("%B %d, %Y").replace(
        " 0", " ")
    out = [f"# QuantiSheet takeoff accuracy, {day}", ""]
    out.append("Measured by `tools/accuracy_gate.py` on real bid drawing "
               "sets" + (f", QuantiSheet {version}" if version else "") +
               ". The drawings stay on the estimator's PC, so the sets "
               "are lettered and no job, sheet or room is named.")
    out.append("")
    r = now.get("rooms")
    out.append("## Room areas (Auto Takeoff Rooms)")
    out.append("")
    if r and r.get("n"):
        errs = [abs(x["err"]) for x in r["rooms"].values()
                if x.get("err") is not None]
        missed = sum(x.get("err") is None for x in r["rooms"].values())
        pct = 100.0 * r["ok"] / r["n"]
        out.append("One floor plan, each room's area checked against an "
                   "area measured by hand.")
        out.append("")
        out.append("| | |")
        out.append("| --- | --- |")
        out.append(f"| Rooms checked | {r['n']} |")
        out.append(f"| Within the allowed difference | {r['ok']} "
                   f"({pct:.0f}%) |")
        if errs:
            out.append(f"| Typical difference (median) | "
                       f"{_median(errs):.1f}% |")
            out.append(f"| Largest difference | {max(errs):.1f}% |")
        out.append(f"| Rooms not traced | {missed} |")
    else:
        out.append("Not measured in this run (no hand-measured room list "
                   "on this PC).")
    out.append("")
    out.append("## Drawing scales (Auto Scale)")
    out.append("")
    sets = now.get("scales") or {}
    if sets:
        out.append("Every sheet of each set. A sheet marked not to scale, "
                   "or with no scaled view on it, has no scale to read, "
                   "so it isn't counted as a miss.")
        out.append("")
        out.append("| Set | Sheets | Scale read | No scale to read | "
                   "Missed | Read, of the sheets that have one |")
        out.append("| --- | --- | --- | --- | --- | --- |")
        for i, (name, rows) in enumerate(sets.items()):
            found = sum(st != "none" for st, _l in rows.values())
            w = why.get(name) or {}
            none = sum(x in ("nts", "as_shown") for x in w.values())
            missed = len(rows) - found - none
            can = len(rows) - none
            rate = f"{100.0 * found / can:.0f}%" if can else "n/a"
            out.append(f"| Set {chr(65 + i)} | {len(rows)} | {found} | "
                       f"{none} | {missed} | {rate} |")
    else:
        out.append("Not measured in this run (no test plan sets on this "
                   "PC).")
    out.append("")
    out.append("## How to read this")
    out.append("")
    out.append("- These are two real sets, not a survey of every kind of "
               "drawing. Scanned or unusual sheets can do worse.")
    out.append("- A scale QuantiSheet reads is shown for you to confirm "
               "before it is used.")
    out.append("- The same check runs after every build, and a build "
               "that does worse than the last one is flagged.")
    return "\n".join(out) + "\n"


def write_report(now, path_=None, version=""):
    path_ = path_ or REPORT
    os.makedirs(os.path.dirname(path_), exist_ok=True)
    with open(path_, "w", encoding="utf-8") as f:
        f.write(report(now, version=version))
    return path_


def _version():
    try:
        import app
        return str(getattr(app, "__version__", "") or "")
    except Exception:                                     # noqa: BLE001
        return ""


def main(argv):
    now = measure()
    if "--report" in argv:
        if now.get("rooms") or now.get("scales"):
            print("report:", write_report(now, version=_version()))
        else:
            print("report: not written - no test plan sets on this PC")
    line = "accuracy: " + summary(now)
    try:
        with open(BASE) as f:
            base = json.load(f)
    except (OSError, ValueError):
        base = None
    if "--accept" in argv or base is None:
        os.makedirs(os.path.dirname(BASE), exist_ok=True)
        with open(BASE, "w") as f:
            json.dump(now, f, indent=1)
        print(line, "- saved as the baseline")
        return 0
    bad = compare(base, now)
    better = []
    if base.get("rooms") and now.get("rooms") and \
            now["rooms"]["ok"] > base["rooms"]["ok"]:
        better.append(f"rooms {base['rooms']['ok']} -> {now['rooms']['ok']}")
    print(line + (f" - REGRESSION ({len(bad)})" if bad else
                  " - nothing worse than the baseline") +
          (f"; better: {', '.join(better)}" if better else ""))
    for b in bad:
        print("  REGRESSION", b)
    if not bad and better:
        print("  (run with --accept to keep the better result as the "
              "baseline)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
