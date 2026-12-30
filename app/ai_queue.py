"""AI Takeoff as a queue of jobs, each with its own ticket and stop rules
(gaps 41 and 37, Dec 30 2026).

Instead of one run that does everything, the person picks the AI jobs -
walls, doors and windows, rooms, plumbing, HVAC, electrical, site,
structure, envelope and roof - and they run one after another, each
drawn as its own visible stage that can be corrected before the next,
and the queue ends with a review job (the second pass and the checks).

Each job has a ticket: the sheets it takes off, the measuring rule it
follows, what checks it, and when it stops to ask:

  - missing sheets: the set has no sheets for the job (no plumbing
    plans for Plumbing) - stop and ask, or skip it without asking;
  - a check figure more than LIMIT % off (15 by default): a cross-check
    of the job's own quantities (interior walls against the rooms,
    ceilings against floors), or a sheet whose scale check failed.

    JOBS                          the jobs, in queue order
    load() / save(cfg)            which jobs run, each one's limit and
                                  missing-sheet rule (settings)
    ticket(job_id, rows, cfg)     {job, title, sheets, rules, checker,
                                   limit, stop_missing, engines}
    job_rows(job_id, rows)        the rows for one job's run
    missing(ticket) -> stop|None  before the job runs
    after(ticket, res) -> [stop]  after it runs: figures over the limit
    report(done) -> [lines]       the queue's summary

A stop is {"job", "kind": "missing" | "off", "why"}. Nothing here
imports Qt, so the web build can use it.
"""
from . import aitakeoff as ait

LIMIT = 15.0
REVIEW = "review"

JOBS = [
    {"id": "walls", "title": "Walls", "engines": ["walls"],
     "needs": ("rooms",), "disciplines": None,
     "checker": "interior wall length against the rooms' perimeters"},
    {"id": "doors", "title": "Doors, windows and schedules",
     "engines": ["schedules"], "needs": ("schedules",), "disciplines": None,
     "checker": "each schedule's QTY against the tags counted on the plans"},
    {"id": "rooms", "title": "Rooms and finishes", "engines": ["rooms"],
     "needs": ("rooms",), "disciplines": None,
     "checker": "room floor area against the gross area; ceilings against "
                "floors"},
    {"id": "plumbing", "title": "Plumbing", "engines": ["pipes", "devices"],
     "needs": ("pipes", "devices"),
     "disciplines": ("plumbing", "fire protection", "process"),
     "checker": "fixture counts against the schedule; the second pass"},
    {"id": "hvac", "title": "HVAC", "engines": ["ducts", "pipes", "devices"],
     "needs": ("ducts", "pipes", "devices"), "disciplines": ("mechanical",),
     "checker": "the second pass"},
    {"id": "electrical", "title": "Electrical", "engines": ["devices"],
     "needs": ("devices",),
     "disciplines": ("electrical", "fire alarm", "telecom"),
     "checker": "device counts against the panel and fixture schedules; "
                "the second pass"},
    {"id": "site", "title": "Site and civil",
     "engines": ["civil", "site", "earthwork", "landscape"],
     "needs": ("civil",), "disciplines": ("civil", "process"),
     "checker": "pipe lengths against the plan and profile stations"},
    {"id": "structure", "title": "Structure", "engines": ["steel"],
     "needs": ("steel",), "disciplines": ("structural",),
     "checker": "member lengths against the steel schedule"},
    {"id": "envelope", "title": "Envelope and roof",
     "engines": ["walls", "envelope", "roof"], "needs": ("rooms",),
     "disciplines": None,
     "checker": "wall area against the elevations' heights"},
    {"id": REVIEW, "title": "Review takeoff", "engines": [], "needs": (),
     "disciplines": None,
     "checker": "the second pass, the sheets nothing was taken from and "
                "the counts across disciplines"},
]
_BY_ID = {j["id"]: j for j in JOBS}


def ids():
    return [j["id"] for j in JOBS]


def title(job_id):
    return _BY_ID[job_id]["title"]


def default_cfg():
    return {j["id"]: {"on": True, "limit": LIMIT, "stop_missing": True}
            for j in JOBS}


def load():
    """The queue as last set (settings 'ai_queue')."""
    from . import settings
    cfg = default_cfg()
    got = settings.get("ai_queue", None) or {}
    if isinstance(got, dict):
        for k, v in got.items():
            if k in cfg and isinstance(v, dict):
                cfg[k]["on"] = bool(v.get("on", True))
                cfg[k]["stop_missing"] = bool(v.get("stop_missing", True))
                try:
                    lim = float(v.get("limit", LIMIT))
                    cfg[k]["limit"] = lim if 1 <= lim <= 100 else LIMIT
                except (TypeError, ValueError):
                    pass
    cfg[REVIEW]["on"] = True            # the queue always ends with review
    return cfg


def save(cfg):
    from . import settings
    clean = {}
    for k, v in (cfg or {}).items():
        if k not in _BY_ID or not isinstance(v, dict):
            continue
        lim = float(v.get("limit", LIMIT))
        if not 1 <= lim <= 100:
            raise ValueError("A stop limit is 1 to 100 %.")
        clean[k] = {"on": bool(v.get("on", True)),
                    "limit": lim, "stop_missing": bool(v.get("stop_missing",
                                                             True))}
    settings.set("ai_queue", clean)
    return clean


def picked(cfg):
    """The jobs to run, in queue order, ending with the review."""
    out = [j["id"] for j in JOBS if j["id"] != REVIEW and
           (cfg.get(j["id"]) or {}).get("on")]
    return out + [REVIEW]


def job_rows(job_id, rows):
    """The plan rows for one job's run: rows of the job's disciplines keep
    their engines (the run is limited to the job's engines), the rest
    are left out."""
    j = _BY_ID[job_id]
    disc = j["disciplines"]
    out = []
    for r in rows:
        mine = (disc is None or (r.get("discipline") or "") in disc) and \
            any(e in (r.get("engines") or ()) for e in j["needs"])
        out.append(dict(r, engines=list(r.get("engines") or ())
                        if mine else []))
    return out


def sheets_of(job_id, rows):
    j = _BY_ID[job_id]
    if job_id == "walls" or job_id == "envelope":
        pages = set(ait.walls_pages(job_rows(job_id, rows))[0])
        return [r for r in rows if r["page"] in pages]
    return [r for r in job_rows(job_id, rows) if r["engines"]] \
        if j["needs"] else []


def _rules(job_id):
    from . import measure_rules as mr
    out = []
    for e in _BY_ID[job_id]["engines"]:
        for r in mr.RULES:
            if e in r["engines"] and r["title"] not in out:
                out.append(r["title"])
    return out


def ticket(job_id, rows, cfg=None):
    """What the job takes off, by which rules, who checks it and when it
    stops to ask."""
    cfg = cfg or load()
    j = _BY_ID[job_id]
    c = cfg.get(job_id) or default_cfg()[job_id]
    sh = sheets_of(job_id, rows) if job_id != REVIEW else []
    return {"job": job_id, "title": j["title"], "engines": j["engines"],
            "sheets": [r.get("number") or f"page {r['page'] + 1}"
                       for r in sh],
            "pages": [r["page"] for r in sh],
            "rules": _rules(job_id), "checker": j["checker"],
            "limit": float(c.get("limit", LIMIT)),
            "stop_missing": bool(c.get("stop_missing", True))}


def ticket_text(t):
    """The ticket in one paragraph."""
    if t["job"] == REVIEW:
        return f"{t['title']}: checks {t['checker']}."
    sh = ", ".join(t["sheets"][:8]) + (f" and {len(t['sheets']) - 8} more"
                                        if len(t["sheets"]) > 8 else "")
    return (f"{t['title']}: {sh or 'no sheets in this set'}. Rules: "
            f"{', '.join(t['rules']) or 'as found'}. Checked by "
            f"{t['checker']}. Stops to ask "
            + ("when it has no sheets, or " if t["stop_missing"] else "")
            + f"when a check figure is more than {t['limit']:g}% off.")


def missing(t):
    """A stop before the job runs: no sheets for it."""
    if t["job"] == REVIEW or t["sheets"]:
        return None
    return {"job": t["job"], "kind": "missing", "ask": t["stop_missing"],
            "why": f"{t['title']}: the set has no sheets for this job "
                   "(missing drawings?)"}


def after(t, res):
    """Stops after the job runs: check figures over the job's limit, and
    sheets whose scale check failed."""
    out = []
    lim = t["limit"] / 100.0
    for c in res.get("checks") or ():
        try:
            off = abs(float(c.get("off")))
        except (TypeError, ValueError):
            continue
        if not c.get("ok", True) and off > lim:
            out.append({"job": t["job"], "kind": "off", "ask": True,
                        "why": f"{t['title']}: {c['name']} is {off:.0%} off "
                               f"its check figure ({c.get('a', 0):,.0f} "
                               f"{c.get('unit', '')} from {c.get('a_from')}, "
                               f"{c.get('b', 0):,.0f} from {c.get('b_from')})"
                               f" - over the {t['limit']:g}% limit"})
    for sheet, g in (res.get("scale_grades") or {}).items():
        if sheet in t["sheets"] and g.get("grade") == "F":
            out.append({"job": t["job"], "kind": "off", "ask": True,
                        "why": f"{t['title']}: {sheet} was not taken off - "
                               f"its scale check failed ({g.get('why')})"})
    return out


def report(done):
    """The queue's summary: done = [{ticket, added, stops, skipped}]."""
    out = ["AI job queue:"]
    for d in done:
        t = d["ticket"]
        if d.get("skipped"):
            out.append(f"  - {t['title']}: skipped ({d['skipped']})")
            continue
        out.append(f"  - {t['title']}: "
                   + (f"{d.get('added', 0):,} measurement(s) on "
                      f"{len(t['sheets'])} sheet(s)" if t["job"] != REVIEW
                      else "done"))
        for s in d.get("stops") or ():
            out.append(f"      stopped to ask: {s['why']}"
                       + (f" - you chose to {s['choice']}"
                          if s.get("choice") else ""))
    return out
