"""Side-by-side speed page: QuantiSheet's own timings beside stopwatch
times for other PDF programs on the same file.

    python tools/bigset.py --pdf SET.pdf --json .run/bigset.json
    python tools/speed_compare.py --template .run/stopwatch.csv
        (time each step in the other programs by stopwatch and type the
         seconds into the CSV; leave a cell blank if you didn't time it)
    python tools/speed_compare.py .run/bigset.json .run/stopwatch.csv
        -> .run/speed_compare.md

The page never names the file or the job: the set is called "the test
set" with its sheet count. The other programs' numbers are yours, by
stopwatch, and the page says so. A program with no times is left off.
"""
import csv
import datetime
import json
import os
import sys

# stopwatch steps a person can time, and the bigset rows they compare to
# (first row whose label starts with one of these, lower case)
STEPS = [
    ("Open the file until the first sheet shows", ("open in", "open ")),
    ("Jump to a sheet until it is drawn", ("jump to a sheet",)),
    ("Find one word on every sheet", ("find one word",)),
    ("Zoom to 600 % and pan one screen", ("zoom to 600",)),
]
# column headings; type the programs' own names over them in the CSV
PROGRAMS = ["Program A", "Program B"]


def template(path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Step"] + [f"{p} (seconds)" for p in PROGRAMS] +
                   ["Version or note"])
        for step, _ in STEPS:
            w.writerow([step, "", "", ""])
    return path


def _num(v):
    try:
        x = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return x if x >= 0 else None


def read_stopwatch(path):
    """{step: {program: seconds}} and {program: note}."""
    out, notes = {}, {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if not rows:
        return out, notes
    head = [h.strip() for h in rows[0]]
    progs = {i: h.replace("(seconds)", "").strip()
             for i, h in enumerate(head)
             if i and "note" not in h.lower() and h}
    for r in rows[1:]:
        if not r or not r[0].strip():
            continue
        out[r[0].strip()] = {p: _num(r[i]) for i, p in progs.items()
                             if i < len(r) and _num(r[i]) is not None}
    return out, notes


def ours(timings, starts):
    for label, secs in timings.items():
        if label.lower().startswith(starts):
            return float(secs)
    return None


def _fmt(s):
    if s is None:
        return "not timed"
    if s < 0.1:
        return f"{s * 1000:.0f} ms"
    return f"{s:.1f} s"


def page(timings, stopwatch, sheets=None, when=None):
    """The markdown page."""
    when = when or datetime.date.today().isoformat()
    progs = [p for p in dict.fromkeys(
        q for d in stopwatch.values() for q in d)]
    lines = ["# Speed on the same drawing set", "",
             f"Measured {when} on one PC, on the test set"
             + (f" ({sheets} sheets)" if sheets else "") + ".",
             "QuantiSheet's times are measured by the program itself "
             "(tools/bigset.py)."]
    if progs:
        lines.append("The other programs were timed by hand with a "
                     "stopwatch, so treat differences under half a second "
                     "as a tie.")
    else:
        lines.append("No other program was timed.")
    lines += ["", "| " + " | ".join(["Step", "QuantiSheet"] + progs) + " |",
              "| --- | --- |" + " --- |" * len(progs)]
    for step, starts in STEPS:
        mine = ours(timings, starts)
        row = [step, _fmt(mine)]
        for p in progs:
            row.append(_fmt((stopwatch.get(step) or {}).get(p)))
        lines.append("| " + " | ".join(row) + " |")
    faster = []
    for p in progs:
        won = lost = 0
        for step, starts in STEPS:
            mine, theirs = ours(timings, starts), \
                (stopwatch.get(step) or {}).get(p)
            if mine is None or theirs is None or abs(mine - theirs) < 0.5:
                continue
            if mine < theirs:
                won += 1
            else:
                lost += 1
        faster.append(f"Against {p}: faster on {won} step(s), slower on "
                      f"{lost}, the rest a tie or not timed.")
    return "\n".join(lines + [""] + faster) + "\n"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--template" in argv:
        print("Wrote", template(argv[argv.index("--template") + 1]))
        return 0
    if len(argv) < 2:
        print(__doc__)
        return 2
    with open(argv[0], encoding="utf-8") as f:
        timings = json.load(f)
    stopwatch, _ = read_stopwatch(argv[1])
    sheets = None
    for label in timings:
        toks = label.split()
        for a, b in zip(toks, toks[1:]):
            if a.isdigit() and b.startswith("sheet"):
                sheets = int(a)
    out = argv[2] if len(argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(argv[0])), "speed_compare.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page(timings, stopwatch, sheets))
    print("Wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
