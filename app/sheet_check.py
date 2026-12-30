"""Sheets nothing was taken from, and counts checked across disciplines
(gap 13, Dec 29 2026).

An electrical takeoff in one of the December videos missed six fixtures
because the mezzanine sheet was never opened; another counted 27 F3
fixture tags on the electrical plans and 23 on the architectural
reflected ceiling plan, because some fixtures were tagged at both ends.
Both are cheap to catch once the run is over.

    untouched(rows, res, doc=None) -> [{page, sheet, title, discipline,
                                        why, level}]
        plan sheets with no measurement, quantity, review item or count
        from this run. level "warn": a plan of a discipline the run took
        off elsewhere (the mezzanine case); "info": a plan left out on
        purpose (no scale, unticked, a kind with no automatic takeoff).
    cross_counts(doc, rows, res) -> [{key, name, kind, by: {discipline:
                                      (n, [sheets])}, counted, why}]
        every key a schedule line counted (F3, D-1, P-2...), its tags
        counted on the plan sheets of every discipline; listed when two
        disciplines both show it and disagree, or when the run counted a
        number neither discipline shows.
    report(rows, res, doc=None) -> [text]   both, for the summary

Nothing here imports Qt.
"""
import re

_PLAN = re.compile(r"\bPLANS?\b|\bR\.?C\.?P\b", re.I)


def _sheet(r):
    return r.get("number") or f"page {r['page'] + 1}"


def _pages_with_work(res):
    have = set()
    for p, _k, pl in res.get("marks") or ():
        if isinstance(pl, dict) and isinstance(pl.get("measure"), dict):
            have.add(p)
    for key in ("quantities", "review", "existing", "unfinished"):
        for x in res.get(key) or ():
            if isinstance(x, dict) and isinstance(x.get("page"), int):
                have.add(x["page"])
    for p, sh in (res.get("sheets") or {}).items():
        if any(v for v in (sh or {}).values()):
            have.add(p)
    return have


def _drawn_on(doc):
    """Pages with any takeoff measurement already on the drawing (the
    person's own or an earlier run's)."""
    if doc is None:
        return set()
    from . import annotate
    out = set()
    for pno in range(doc.page_count):
        for a in annotate.iter_annots(doc[pno]):
            if str((a.info or {}).get("subject", "")).startswith(
                    annotate.TAKEOFF + ":"):
                out.add(pno)
                break
    return out


def untouched(rows, res, doc=None):
    """Plan sheets the run took nothing from (see the module notes)."""
    worked = _pages_with_work(res)
    drawn = _drawn_on(doc)
    done_disc = {r.get("discipline") for r in rows
                 if r["page"] in worked and r.get("kind") == "plan"}
    out = []
    for r in rows:
        p = r["page"]
        if p in worked or p in drawn:
            continue
        if r.get("kind") == "superseded":
            continue
        is_plan = r.get("kind") == "plan" or (
            r.get("kind") != "raster" and _PLAN.search(r.get("title") or "")
            and not re.search(r"\b(KEY\s+PLAN|SITE\s+LOCATION)\b",
                              r.get("title") or "", re.I))
        if not is_plan and r.get("kind") != "raster":
            continue
        disc = r.get("discipline") or ""
        eng = [e for e in r.get("engines") or () if e != "schedules"]
        want = [e for e in r.get("wanted") or () if e != "schedules"]
        if eng:
            why = "taken off, but nothing was found on it"
            level = "warn"
        elif want:
            why = r.get("note") or "unticked - left out of this run"
            level = "warn" if disc in done_disc else "info"
        elif r.get("kind") == "raster":
            why = r.get("note") or "a scan - measure it by hand"
            level = "warn" if disc in done_disc else "info"
        else:
            why = r.get("note") or "no automatic takeoff for this sheet"
            level = "warn" if (disc in done_disc and
                               r.get("kind") == "plan") else "info"
        if disc in done_disc and level == "warn":
            why += (f" - other {disc} plans were taken off, so this one "
                    "may hold work that is missing (a mezzanine, an "
                    "enlarged plan, a phase)")
        out.append({"page": p, "sheet": _sheet(r),
                     "title": r.get("title") or "", "discipline": disc,
                     "why": why, "level": level})
    out.sort(key=lambda x: (x["level"] != "warn", x["page"]))
    return out


# --------------------------------------------------------- cross counts
def _keys(res):
    """{normalised key: (key, name, kind, counted)} from the schedule
    lines the run read."""
    from . import schedules
    sres = res.get("schedules") or {}
    out = {}
    for ln in sres.get("lines") or ():
        key = str(ln.get("key") or "").strip()
        kind = ln.get("kind") or ""
        if not key or kind in ("door", "hardware", "panel") or \
                len(key) > 8 or key.lower() in ("doors",):
            continue
        out.setdefault((kind, schedules.norm_key(key, kind)),
                       (key, ln.get("name") or key, kind, ln.get("qty")))
    return out


def cross_counts(doc, rows, res, cache=None):
    """Keys whose tags disagree between disciplines (see the notes)."""
    from . import schedules
    keys = _keys(res)
    if not keys or doc is None:
        return []
    plans = [r for r in rows if r.get("kind") == "plan" and
             not r.get("raster") and r.get("discipline")]
    if len(plans) < 2:
        return []
    cache = {} if cache is None else cache
    by_kind = {}
    for (kind, nk), v in keys.items():
        by_kind.setdefault(kind, {})[nk] = v[0]
    tally = {}                  # (kind, key) -> {disc: [n, [sheets]]}
    for r in plans:
        try:
            info = schedules.sheet_info(doc[r["page"]], cache)
            excl = schedules.plan_exclusions(info)
        except Exception:                                # noqa: BLE001
            continue
        for kind, kmap in by_kind.items():
            try:
                got = schedules.count_tags(info, kmap, kind, excl)
            except Exception:                            # noqa: BLE001
                continue
            for key, hits in (got.get("main") or {}).items():
                n = sum(int(h.get("n") or 1) for h in hits)
                if not n:
                    continue
                d = tally.setdefault((kind, key), {}).setdefault(
                    r["discipline"], [0, []])
                d[0] += n
                d[1].append(_sheet(r))
    out = []
    for (kind, nk), (key, name, _k, counted) in keys.items():
        by = tally.get((kind, key)) or {}
        if len(by) < 2:
            continue
        ns = sorted({v[0] for v in by.values()})
        if len(ns) == 1 and (counted is None or counted == ns[0]):
            continue
        parts = [f"{n} on {d} ({', '.join(s[:4])}"
                 f"{' and more' if len(s) > 4 else ''})"
                 for d, (n, s) in sorted(by.items(), key=lambda x: -x[1][0])]
        why = (f"{key}: " + ", ".join(parts) +
               (f"; the takeoff counted {counted}" if counted is not None
                else "") +
               ". Some may be tagged twice (at both ends of a run, or on "
               "two plans of the same room), or a sheet is missing tags - "
               "check before you price it.")
        out.append({"key": key, "name": name, "kind": kind,
                    "by": {d: (v[0], list(v[1])) for d, v in by.items()},
                    "counted": counted, "why": why})
    return out


def report(rows, res, doc=None, cross=None):
    """Lines for the AI Takeoff summary; also kept in res["coverage"]."""
    miss = untouched(rows, res, doc)
    if cross is None:
        try:
            cross = cross_counts(doc, rows, res)
        except Exception:                                # noqa: BLE001
            cross = []
    res["coverage"] = {"untouched": miss, "cross": cross}
    out = []
    warn = [m for m in miss if m["level"] == "warn"]
    info = [m for m in miss if m["level"] != "warn"]
    if warn:
        out.append(f"Sheets nothing was taken from ({len(warn)}) - check "
                   "them:")
        out += [f"  ! {m['sheet']} {m['title']}: {m['why']}" for m in warn]
    if info:
        out.append(f"Plan sheets left out ({len(info)}):")
        out += [f"  - {m['sheet']} {m['title']}: {m['why']}"
                for m in info[:20]]
        if len(info) > 20:
            out.append(f"  - and {len(info) - 20} more")
    if cross:
        out.append(f"Counts that differ between disciplines ({len(cross)}):")
        out += [f"  ! {c['why']}" for c in cross]
    try:                     # the scale checked against doors (item 7)
        from . import door_scale
        out += door_scale.lines(res.get("scale_grades"))
    except Exception:                                    # noqa: BLE001
        pass
    return out
