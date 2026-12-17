"""AI takeoff accuracy on the benchmark plan set (Raleigh Fire Station No. 15;
Aiken and Colleton with --sets), against the last baseline.

    python tools/takeoff_bench.py                 # score what is there
    python tools/takeoff_bench.py --run           # run AI Takeoff first
    python tools/takeoff_bench.py --save-baseline # keep this as the baseline
    python tools/takeoff_bench.py --sets raleigh,aiken --worst 15

Each set is scored by tools/aiken_eval.py against its human takeoff
(its map: tools/<set>_map.json): it writes score_groups.csv in
%LOCALAPPDATA%\\QuantiSheetWork\\<set>\\out. This reads those files (with
--run it runs aiken_eval --set <set> first) and prints, per set and for
all sets together:

  * how many human takeoff groups AI Takeoff found, flagged for review or
    missed, and how many came in a unit it can't compare;
  * how many found groups are within 2 % and 5 % of the human quantity,
    and the median and mean absolute error %;
  * the worst groups by error % (the misses to fix first), each with its
    set, group, unit, human and AI quantity;
  * each number's change from the saved baseline, so a fix shows what it
    gained and a regression is seen at once.

The report goes to QuantiSheetWork\\bench\\report.md and bench.json; the
baseline is QuantiSheetWork\\bench\\baseline.json. Both stay on this
computer: the plan sets, their takeoffs and these numbers are the owners'
and are never written into the repository. No network.
"""
import argparse
import csv
import datetime as _dt
import json
import os
import statistics
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETS = ("raleigh",)   # the benchmark (Jon, Dec 17: Raleigh Fire Station in place of Aiken and Colleton)
KNOWN = ("aiken", "colleton", "raleigh")   # every set aiken_eval knows (MAPS); --sets picks others
STATUSES = ("FOUND", "FLAGGED", "MISSED", "UNIT_MISMATCH")


def work_root():
    base = os.environ.get("QS_BENCH_WORK") or os.environ.get("LOCALAPPDATA") \
        or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "QuantiSheetWork")


def groups_csv(name):
    return os.path.join(work_root(), name, "out", "score_groups.csv")


def _f(v):
    try:
        return None if v in (None, "", "None") else float(v)
    except ValueError:
        return None


def read_groups(path):
    """[{group, div, status, unit, human, ai, diff}] from aiken_eval's
    score_groups.csv; [] when it isn't there."""
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.append({"group": r.get("group", ""), "div": r.get("div", ""),
                        "status": (r.get("status") or "").upper(),
                        "unit": r.get("cmp_unit") or r.get("unit") or "",
                        "human": _f(r.get("cmp_human") or r.get("human")),
                        "ai": _f(r.get("ai")), "diff": _f(r.get("diff")),
                        "review": _f(r.get("review_qty")) or 0.0,
                        "desc": r.get("first_desc", "")})
    return out


def summarize(groups):
    """Counts and error figures for a list of groups."""
    n = len(groups)
    by = {s: sum(1 for g in groups if g["status"] == s) for s in STATUSES}
    errs = [abs(g["diff"]) for g in groups
            if g["status"] == "FOUND" and g["diff"] is not None]
    return {
        "groups": n,
        **{s.lower(): by[s] for s in STATUSES},
        "found_pct": round(100.0 * by["FOUND"] / n, 1) if n else 0.0,
        "within_2": sum(1 for e in errs if e <= 2.0),
        "within_5": sum(1 for e in errs if e <= 5.0),
        "median_err": round(statistics.median(errs), 1) if errs else None,
        "mean_err": round(statistics.fmean(errs), 1) if errs else None,
    }


def worst(per_set, k):
    """The k groups to fix first: missed ones (100 % off) and found ones
    by absolute error %, largest first."""
    rows = []
    for name, groups in per_set.items():
        for g in groups:
            if g["status"] == "MISSED":
                e = 100.0
            elif g["status"] == "FOUND" and g["diff"] is not None:
                e = abs(g["diff"])
            else:
                continue
            rows.append(dict(g, set=name, err=round(e, 1)))
    rows.sort(key=lambda r: (-r["err"], r["set"], r["group"]))
    return rows[:k]


def delta(now, base):
    """{key: change} for the numeric summary figures."""
    if not base:
        return {}
    out = {}
    for k, v in now.items():
        b = base.get(k)
        if isinstance(v, (int, float)) and isinstance(b, (int, float)):
            out[k] = round(v - b, 1)
    return out


def _sign(d, k, lower_better=False):
    v = d.get(k)
    if not v:
        return ""
    good = (v < 0) if lower_better else (v > 0)
    return f" ({'+' if v > 0 else ''}{v:g} {'better' if good else 'worse'})"


def _q(v):
    return "" if v is None else f"{v:,.1f}"


def report(per_set, base=None, k=10):
    """(markdown text, bench dict)."""
    base = base or {}
    sums = {n: summarize(g) for n, g in per_set.items()}
    allg = [g for gs in per_set.values() for g in gs]
    sums["all sets"] = summarize(allg)
    bad = worst(per_set, k)
    when = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    L = [f"# AI takeoff benchmark, {when}", ""]
    dates = {n: scored_at(n) for n in per_set}
    L += ["Scored: " + "; ".join(
        f"{n} {t:%Y-%m-%d %H:%M}" if t else f"{n} (no score)"
        for n, t in dates.items()), ""]
    if base.get("when"):
        L += [f"Compared with the baseline of {base['when']}.", ""]
    L += ["| Set | Groups | Found | Flagged | Missed | Unit | Within 2% | "
          "Within 5% | Median err % | Mean err % |",
          "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, s in sums.items():
        d = delta(s, (base.get("sets") or {}).get(name))
        L.append(
            f"| {name} | {s['groups']} | {s['found']} ({s['found_pct']}%)"
            f"{_sign(d, 'found')} | {s['flagged']} | {s['missed']}"
            f"{_sign(d, 'missed', True)} | {s['unit_mismatch']} | "
            f"{s['within_2']}{_sign(d, 'within_2')} | "
            f"{s['within_5']}{_sign(d, 'within_5')} | "
            f"{'-' if s['median_err'] is None else s['median_err']}"
            f"{_sign(d, 'median_err', True)} | "
            f"{'-' if s['mean_err'] is None else s['mean_err']}"
            f"{_sign(d, 'mean_err', True)} |")
    L += ["", f"## The {len(bad)} biggest misses (fix these first)", "",
          "| Set | Group | Status | Unit | Human | AI | Error % | What |",
          "| --- | --- | --- | --- | ---: | ---: | ---: | --- |"]
    for r in bad:
        L.append(f"| {r['set']} | {r['group']} | {r['status']} | {r['unit']}"
                 f" | {_q(r['human'])} | {_q(r['ai'])}"
                 f" | {r['err']:g} | {r['desc'][:60]} |")
    missing = [n for n, g in per_set.items() if not g]
    if missing:
        L += ["", "No score yet for: " + ", ".join(missing) +
              " (run with --run, or tools/aiken_eval.py --set NAME)."]
    bench = {"when": when, "sets": sums,
             "worst": [{k2: r[k2] for k2 in ("set", "group", "status",
                                               "unit", "human", "ai", "err")}
                       for r in bad]}
    return "\n".join(L) + "\n", bench


STALE_HOURS = 24


def scored_at(name):
    """When this set's score file was written (datetime), or None."""
    p = groups_csv(name)
    if not os.path.isfile(p):
        return None
    return _dt.datetime.fromtimestamp(os.path.getmtime(p))


def problems(names, started=None, failed=(), allow_old=False):
    """Why these sets' scores can't be trusted, one line each: a run that
    failed, a score file missing, written before this run started (a run
    that crashed leaves the last one), or older than STALE_HOURS."""
    out = [f"{n}: AI Takeoff run failed (see the error above)"
           for n in failed]
    now = _dt.datetime.now()
    for n in names:
        if n in failed:
            continue
        t = scored_at(n)
        if t is None:
            out.append(f"{n}: no score file at {groups_csv(n)}")
        elif started is not None and t < started:
            out.append(f"{n}: score file is from {t:%Y-%m-%d %H:%M}, "
                       "before this run started - the run did not write it")
        elif not allow_old and now - t > _dt.timedelta(hours=STALE_HOURS):
            out.append(f"{n}: score file is from {t:%Y-%m-%d %H:%M}, more "
                       f"than {STALE_HOURS} hours old")
    return out


def run_eval(name):
    """Run AI Takeoff and the scoring for one set (aiken_eval)."""
    cmd = [sys.executable, os.path.join(ROOT, "tools", "aiken_eval.py"),
           "--set", name]
    print("running:", " ".join(cmd), flush=True)
    return subprocess.call(cmd, cwd=ROOT)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sets", default=",".join(SETS))
    ap.add_argument("--run", action="store_true",
                    help="run AI Takeoff on each set first (slow)")
    ap.add_argument("--save-baseline", action="store_true")
    ap.add_argument("--worst", type=int, default=10)
    ap.add_argument("--allow-old", action="store_true",
                    help="report score files older than a day (never "
                         "with --save-baseline)")
    a = ap.parse_args(argv)
    names = [s.strip() for s in a.sets.split(",") if s.strip()]
    unknown = [n for n in names if n not in KNOWN]
    if unknown:
        print(f"unknown set(s): {', '.join(unknown)}; known: {', '.join(KNOWN)}", file=sys.stderr)
        return 2
    started, failed = None, []
    if a.run:
        # a set whose run fails must not be scored from its last good
        # output (Dec 16: a crash scored October's files and exited 0)
        started = _dt.datetime.now() - _dt.timedelta(seconds=2)
        for n in names:
            if run_eval(n) != 0:
                failed.append(n)
    bad = problems(names, started, failed,
                   allow_old=a.allow_old and not a.save_baseline)
    if bad:
        print("BENCHMARK NOT RUN - these sets have no fresh score:",
              file=sys.stderr)
        for b in bad:
            print("  " + b, file=sys.stderr)
        if a.save_baseline:
            print("No baseline saved.", file=sys.stderr)
        print("Fix the run (python tools/aiken_eval.py --set NAME), or pass "
              "--allow-old to look at old scores without a baseline.",
              file=sys.stderr)
        return 1
    per_set = {n: read_groups(groups_csv(n)) for n in names}
    out = os.path.join(work_root(), "bench")
    os.makedirs(out, exist_ok=True)
    bpath = os.path.join(out, "baseline.json")
    base = None
    if os.path.isfile(bpath):
        with open(bpath, encoding="utf-8") as f:
            base = json.load(f)
    text, bench = report(per_set, base, a.worst)
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(out, "bench.json"), "w", encoding="utf-8") as f:
        json.dump(bench, f, indent=1)
    if a.save_baseline:
        with open(bpath, "w", encoding="utf-8") as f:
            json.dump(bench, f, indent=1)
    print(text)
    print("report:", os.path.join(out, "report.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
