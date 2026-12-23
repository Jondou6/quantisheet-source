"""Level a whole bid folder at once: one Excel file per trade (Dec 21).

Chief's test on a real bid package: a folder with a subfolder per trade
("03 Concrete", "23 HVAC", ...), each holding that trade's sub quotes and
whatever else came with them (shop drawings, product data, a surcharge
letter, a bond sheet). Leveling meant opening every trade by hand.

level(root) reads every subfolder of `root` as one trade (a folder with
quotes and no subfolders is one trade), parses each quote
(proposal_level.parse), leaves out what isn't a quote, levels the rest
(leveling.run) and writes "<trade> - Bid Leveling.xlsx" into the output
folder: the usual Leveling, Matrix and Scope Gaps tabs, plus Exclusions,
Alternates, and Files (every file, what it was read as, and why one was
left out). A trade with fewer than two readable quotes still gets its
file, with the Files tab saying why it couldn't be leveled.

Nothing is guessed: a total the quote states two ways is left blank and
the Files tab says to check it; that quote is then not leveled.

From the command line:
    QuantiSheet level-folder "C:\\Bids\\Fire Station" [--out FOLDER] [--json]
    python -m app.level_folder ROOT [--out FOLDER] [--json]

Pure Python, no Qt (the window's Level a Folder button calls level()).
"""
import argparse
import json
import os
import re
import sys

from . import exclusions, leveling, proposal_level as pl
from . import proposal_rows as R
from .dmoney import c2 as _c2

QUOTE_EXT = (".pdf",) + pl.IMAGE_EXT
OUT_NAME = "Bid Leveling"            # the output folder made inside root


def _safe(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip(" .") or "Trade"


def trades(root, out_dir=None):
    """[(trade name, [file paths])], in folder order. Files in nested
    folders count for their top folder's trade. The output folder is
    skipped."""
    root = os.path.abspath(root)
    skip = {os.path.abspath(out_dir)} if out_dir else set()
    skip.add(os.path.join(root, OUT_NAME))

    def files_under(d):
        got = []
        for base, dirs, names in os.walk(d):
            dirs[:] = sorted(x for x in dirs
                             if os.path.join(base, x) not in skip
                             and not x.startswith("."))
            for n in sorted(names):
                if not n.startswith(("~$", ".")):
                    got.append(os.path.join(base, n))
        return got

    subs = [os.path.join(root, d) for d in sorted(os.listdir(root))
            if os.path.isdir(os.path.join(root, d))
            and os.path.join(root, d) not in skip and not d.startswith(".")]
    out = [(os.path.basename(d), files_under(d)) for d in subs]
    out = [(n, f) for n, f in out if f]
    loose = [os.path.join(root, n) for n in sorted(os.listdir(root))
             if os.path.isfile(os.path.join(root, n))
             and not n.startswith(("~$", "."))]
    if loose and any(f.lower().endswith(QUOTE_EXT) for f in loose):
        out.insert(0, (os.path.basename(root) or "Quotes", loose))
    return out


def _read(f):
    """The parsed quote, or the exception text when it can't be opened."""
    try:
        return pl.parse(f)
    except Exception as e:                           # noqa: BLE001
        return str(e)


def _someone_elses(read):
    """Quotes are addressed to the same contractor for the same project: a
    bidder's name that two or more other quotes give as their customer or
    project is read again without it."""
    given = {f: p.get("addressed") or [] for f, p in read.items()
             if isinstance(p, dict)}
    for f in given:
        p = read[f]
        k = R._key(p["bidder"])
        if p.get("bidder_from") == "from" or len(k) < 5:
            continue
        hits = [[a for a in names if len(R._key(R._LEGAL.sub("", a))) >= 5
                 and (R._key(R._LEGAL.sub("", a)) in k or k in R._key(a))]
                for g, names in given.items() if g != f]
        hits = [h for h in hits if h]
        names = {a for h in hits for a in h} if len(hits) > 1 else set()
        # a file name's words that other files share, on a quote that shows
        # another company, are the project
        own = R._tokens(p["bidder"])
        if "the quote shows" in p.get("bidder_note", "") and own and sum(
                own <= R._tokens(os.path.splitext(os.path.basename(g))[0])
                for g in read) >= 3:
            names.add(p["bidder"])
        if not names:
            continue
        again = pl.parse(f, customers=sorted(names))
        again["trade"] = p["trade"]
        read[f] = again


def _not_the_customer(read):
    """A name read as the bidder in three or more trades is the contractor
    the quotes were sent to: those quotes go by their file names. `read`:
    {path: parsed quote or text}, `read[path]["trade"]` its trade."""
    words = [R._tokens(os.path.splitext(os.path.basename(f))[0])
             for f in read]
    for p in read.values():
        if not isinstance(p, dict) or R._LEGAL.search(p["bidder"]):
            continue
        # a name made of words many of the files carry is the project
        own = R._tokens(p["bidder"])
        if own and sum(own <= w for w in words) >= max(4, len(words) // 4):
            name = " ".join(
                w for w in pl.file_name_bidder(p["path"]).split()
                if not R._tokens(w) & own)
            if R._tokens(name):
                p["bidder"], p["bidder_from"] = name, "file name"
                p["bidder_sure"] = False
    seen = {}
    for p in read.values():
        if isinstance(p, dict) and p.get("bidder_sure") is not True:
            k = re.sub(r"[^a-z0-9]", "", p["bidder"].lower())
            seen.setdefault(k, []).append(p)
    for ps in seen.values():
        if len({p["trade"] for p in ps}) < 3:
            continue
        for p in ps:
            who = p["bidder"]
            p["bidder"], p["bidder_from"] = pl.file_name_bidder(
                p["path"]), "file name"
            p["bidder_note"] = f"{who} is on quotes in several trades, so " \
                "it was taken as the customer - check the bidder's name."
            p["check"] = pl.check(p)


def level_trade(name, files, out_dir, options=None, read=None):
    """Read, level and write one trade (`read`: {path: parsed quote} when
    the files are read already). Returns its report:
    {"trade", "xlsx", "leveled", "quotes", "files": [...], "notes",
     "low"}."""
    options = options or {}
    rows, props, notes = [], [], []
    for f in files:
        base = os.path.basename(f)
        if not f.lower().endswith(QUOTE_EXT):
            rows.append({"file": base, "read_as": "not a PDF", "bidder": "",
                         "total": None, "lines": 0, "used": False,
                         "why": "not a PDF or picture - left out"})
            continue
        p = (read or {}).get(f) or _read(f)
        if isinstance(p, str):
            rows.append({"file": base, "read_as": "unreadable", "bidder": "",
                         "total": None, "lines": 0, "used": False,
                         "why": f"couldn't open it ({p})"})
            continue
        ok, why = pl.readable(p)
        row = {"file": base, "read_as": p.get("kind", "quote"),
               "bidder": p["bidder"], "total": p.get("total"),
               "lines": len(p.get("lines") or []), "used": ok, "why": why,
               "p": p}
        rows.append(row)
        if ok:
            props.append(p)
    notes += pl.distinct_bidders(props)
    for r in rows:
        if r.get("p"):
            r["bidder"] = r["p"]["bidder"]
    res = None
    if len(props) >= 2:
        bids = pl.to_bids(props, notes)
        try:
            res = leveling.run(bids, **options)
        except ValueError as e:
            notes.append(str(e))
    else:
        notes.append(f"{len(props)} readable quote(s) - leveling needs 2 or "
                     "more, so only the Files tab is filled in.")
    files_tab = [["File", "Read as", "Bidder", "Bidder name from",
                  "Total", "Total to check", "Line items", "Leveled",
                  "Notes"]]
    for r in rows:
        p = r.get("p") or {}
        files_tab.append([
            r["file"], r["read_as"], r["bidder"], p.get("bidder_from", ""),
            _c2(r["total"]) if r["total"] is not None else
            _c2(sum(x["amount"] for x in p["lines"])) if r["used"] else "",
            p.get("total_doubt", ""),
            r["lines"] if r["lines"] else ("lump sum" if p.get("lump_sum")
                                           else 0),
            "yes" if r["used"] else "no",
            r["why"] or p.get("check", "")])
    if notes:
        files_tab += [[]] + [[n] for n in notes]
    alts = [["Bidder", "Alternate", "Description", "Amount"]]
    for p in props:
        for a in p.get("alternates") or []:
            alts.append([p["bidder"], a.get("no", ""), a.get("desc", ""),
                         _c2(a["amount"])])
    ex_tab = exclusions.table(exclusions.from_proposals(props)) \
        if props else [["Exclusion"]]
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{_safe(name)} - Bid Leveling.xlsx")
    extra = [("Exclusions", ex_tab), ("Alternates", alts),
             ("Files", files_tab)]
    if res is not None:
        leveling.export_xlsx(res, path, extra=extra)
    else:
        from . import pdfcore
        pdfcore.write_xlsx(path, [("Files", files_tab), ("Exclusions",
                                                          ex_tab),
                                  ("Alternates", alts)])
    for r in rows:
        r.pop("p", None)
    return {"trade": name, "xlsx": path, "leveled": res is not None,
            "quotes": len(props), "files": rows, "notes": notes,
            "low": res["results"][0]["bidder"] if res else "",
            "risk": res["risk"] if res else ""}


def level(root, out_dir=None, progress=None, options=None):
    """Level every trade under `root`; write one .xlsx per trade into
    `out_dir` (default: a "Bid Leveling" folder inside root). `progress`
    (trade name, i, n) is called before each trade. Returns
    {"out", "trades": [level_trade reports]}."""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise ValueError(f"{root} is not a folder")
    out_dir = os.path.abspath(out_dir or os.path.join(root, OUT_NAME))
    work = trades(root, out_dir)
    if not work:
        raise ValueError(f"No quotes (PDFs) found in {root}")
    read = {}
    for i, (name, files) in enumerate(work):
        if progress:
            progress(name, i, len(work))
        for f in files:
            if f.lower().endswith(QUOTE_EXT):
                read[f] = _read(f)
                if isinstance(read[f], dict):
                    read[f]["trade"] = name
    _someone_elses(read)
    _not_the_customer(read)
    reps = [level_trade(name, files, out_dir, options, read)
            for name, files in work]
    return {"out": out_dir, "trades": reps}


def summary_text(rep):
    lines = [f"Wrote to {rep['out']}"]
    for t in rep["trades"]:
        used = sum(1 for f in t["files"] if f["used"])
        skipped = len(t["files"]) - used
        head = (f"{t['trade']}: {used} quote(s) leveled, low leveled "
                f"{t['low']}" if t["leveled"] else
                f"{t['trade']}: NOT leveled ({used} readable quote(s))")
        lines.append(head + (f"; {skipped} file(s) left out" if skipped
                             else ""))
        for f in t["files"]:
            if not f["used"]:
                lines.append(f"    - {f['file']}: {f['why']}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="level-folder", description="Level every trade's sub quotes "
        "in a bid folder; one Excel file per trade.")
    ap.add_argument("root", help="the bid folder (a subfolder per trade)")
    ap.add_argument("--out", help=f"where the Excel files go (default: a "
                    f"'{OUT_NAME}' folder inside the bid folder)")
    ap.add_argument("--json", action="store_true",
                    help="print the report as JSON")
    a = ap.parse_args(argv)
    try:
        rep = level(a.root, a.out, progress=None if a.json else (
            lambda n, i, k: print(f"[{i + 1}/{k}] {n}", file=sys.stderr)))
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(rep, indent=2, default=str) if a.json
          else summary_text(rep))
    return 0 if any(t["leveled"] for t in rep["trades"]) else 3


if __name__ == "__main__":
    sys.exit(main())
