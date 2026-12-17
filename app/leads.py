"""Leads (Dec 12, Jon: "build all" - the homeowner side of a contractor's
sales): the people who might hire us, from the first call to a signed job.

One lead is one person (or couple) and one job they want done:

    name, phone, email, address, source, project_type, value (what the
    job might be worth), stage, next_date + next_what (the next follow-up),
    notes, lost_reason, activity [{at, what}], created, won_at, packet
    (the homeowner packet made from it, homeowner.py)

Stage: New -> Contacted -> Site visit -> Estimate sent -> Won / Lost.

Follow-ups instead of an email drip: moving a lead to a stage sets its
next follow-up a few days out (FOLLOW_UP) when none is set, Due shows
every follow-up due or late, and Follow-up Email opens a ready-written
email in the user's own email program. Nothing is sent by QuantiSheet,
and there is no server: the list is kept on this computer (or in the
browser's own storage on the web) in the settings folder (leads.json).

Pure Python, no Qt: the same code runs on Windows, Mac, Linux and in the
web build.
"""
import csv
import datetime as _dt
import io
import json
import os
import re
import uuid
from urllib.parse import quote

from . import settings
from .dmoney import c2

FILE = "leads.json"
STAGES = ("New", "Contacted", "Site visit", "Estimate sent", "Won", "Lost")
OPEN = ("New", "Contacted", "Site visit", "Estimate sent")
SOURCES = ("Referral", "Repeat client", "Website", "Search", "Social media",
           "Yard sign", "Home show", "Ad", "Other")
LOST_REASONS = ("Price", "Went with someone else", "Timing",
                "Decided not to build", "No answer", "Other")
FIELDS = ("name", "phone", "email", "address", "source", "project_type",
          "value", "stage", "next_date", "next_what", "notes",
          "lost_reason")
# days to the next follow-up when a lead reaches a stage, and what it is
FOLLOW_UP = {"New": (1, "Call back"),
             "Contacted": (3, "Book the site visit"),
             "Site visit": (2, "Send the estimate"),
             "Estimate sent": (5, "Check in on the estimate")}
MAX_LEADS = 5000
MAX_ACTIVITY = 200

# ready-written follow-up emails, by stage ({first}, {project},
# {company}, {me} are filled in; the user reads and sends it themselves)
EMAILS = {
    "New": ("Your {project} project",
            "Hi {first},\n\nThanks for reaching out about your {project} "
            "project. I'd like to hear more about what you have in mind. "
            "What's a good time for a quick call this week?\n\n{me}\n"
            "{company}"),
    "Contacted": ("Setting up a visit for your {project}",
                  "Hi {first},\n\nGood talking with you. The next step is "
                  "a visit to see the space and take measurements, so the "
                  "estimate is right. Which day works best for you?\n\n"
                  "{me}\n{company}"),
    "Site visit": ("Thanks for having us out",
                   "Hi {first},\n\nThank you for showing us around. I'm "
                   "putting the estimate for your {project} together and "
                   "will have it to you shortly. If anything else comes to "
                   "mind, just reply here.\n\n{me}\n{company}"),
    "Estimate sent": ("Any questions on the estimate?",
                      "Hi {first},\n\nI wanted to check in on the estimate "
                      "for your {project}. I'm happy to walk through it, "
                      "change the scope or answer any questions. When you're "
                      "ready, we can hold a spot on our schedule.\n\n{me}\n"
                      "{company}"),
    "Won": ("Next steps for your {project}",
            "Hi {first},\n\nThank you for choosing us. I'll send your "
            "homeowner packet with the selections to make, the schedule "
            "and anything that needs your signature.\n\n{me}\n{company}"),
    "Lost": ("Thank you",
             "Hi {first},\n\nThank you for considering us for your "
             "{project}. If anything changes, or you have another project "
             "down the road, we'd be glad to help.\n\n{me}\n{company}"),
}


class LeadError(ValueError):
    pass


def path():
    return os.path.join(settings.DIR, FILE)


def _read():
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "items": []}


def _write(data):
    os.makedirs(settings.DIR, exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path())


def _s(v, most=400):
    return " ".join(str(v or "").split())[:most]


def _today(today=None):
    return today or _dt.date.today()


def parse_day(v):
    """A typed date ("2026-12-14", "12/14/2026", "12/14", "Dec 14, 2026")
    as ISO text, "" when blank. LeadError when it can't be read."""
    t = _s(v)
    if not t:
        return ""
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d, %Y",
                "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return _dt.datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})", t)
    if m:
        try:
            return _dt.date(_dt.date.today().year, int(m.group(1)),
                            int(m.group(2))).isoformat()
        except ValueError:
            pass
    raise LeadError(f"\"{t}\" isn't a date. Type it like 2026-12-14 or "
                    "12/14/2026.")


def parse_amount(v):
    """"$45,000", "45k", "45000.50" -> 45000.5; "" -> None."""
    t = str(v if v is not None else "").strip().lower().replace(",", "")
    t = t.replace("$", "").strip()
    if not t:
        return None
    k = 1000 if t.endswith("k") else 1
    t = t.rstrip("k").strip()
    try:
        n = float(t) * k
    except ValueError:
        raise LeadError(f"\"{v}\" isn't an amount.") from None
    if n < 0 or n > 1e10:
        raise LeadError("The job's value must be between $0 and "
                        "$10,000,000,000.")
    return c2(n)


def load():
    return [clean(o) for o in _read()["items"] if isinstance(o, dict)]


def clean(o):
    """A lead with known fields and fixed types (also for what the web
    page sends)."""
    out = {"id": re.sub(r"[^a-z0-9]", "", str(o.get("id") or "").lower())
           [:16] or uuid.uuid4().hex[:12]}
    for k in FIELDS:
        out[k] = str(o.get(k) or "").strip()
    out["notes"] = str(o.get("notes") or "").replace("\r\n", "\n")[:8000]
    for k in ("name", "phone", "email", "address", "project_type",
              "next_what", "source"):
        out[k] = _s(out[k], 300)
    if out["stage"] not in STAGES:
        out["stage"] = "New"
    try:
        v = parse_amount(o.get("value"))
    except LeadError:
        v = None
    out["value"] = v
    for k in ("next_date",):
        try:
            out[k] = parse_day(out[k])
        except LeadError:
            out[k] = ""
    act = []
    for a in (o.get("activity") or [])[-MAX_ACTIVITY:]:
        if isinstance(a, dict) and _s(a.get("what")):
            act.append({"at": _s(a.get("at"), 40),
                        "what": _s(a.get("what"), 1000)})
    out["activity"] = act
    out["created"] = _s(o.get("created"), 40) or \
        _dt.date.today().isoformat()
    out["won_at"] = _s(o.get("won_at"), 40)
    out["lost_at"] = _s(o.get("lost_at"), 40)
    out["packet"] = re.sub(r"[^a-z0-9]", "",
                           str(o.get("packet") or "").lower())[:16]
    return out


def _now():
    return _dt.datetime.now().replace(microsecond=0).isoformat(sep=" ")


def _log(o, what):
    o.setdefault("activity", []).append({"at": _now(), "what": what})
    o["activity"] = o["activity"][-MAX_ACTIVITY:]


def save(item, today=None):
    """Add or change one lead (checked first). Returns it as kept."""
    if not isinstance(item, dict):
        raise LeadError("A lead must be a set of fields.")
    if not _s(item.get("name")):
        raise LeadError("Type the person's name.")
    for k in ("next_date",):
        parse_day(item.get(k))              # says which date is wrong
    parse_amount(item.get("value"))
    email = _s(item.get("email"))
    if email and not re.fullmatch(r"[^\s@<>\"']+@[^\s@<>\"']+\.[^\s@<>\"']+",
                                  email):
        raise LeadError(f"\"{email}\" isn't an email address.")
    data = _read()
    items = data["items"]
    old = next((x for x in items if x.get("id") == item.get("id")), None)
    o = clean(dict(old or {}, **item))
    if old is None:
        if len(items) >= MAX_LEADS:
            raise LeadError(f"The list holds up to {MAX_LEADS} leads. "
                            "Remove old ones first.")
        o["created"] = _today(today).isoformat()
        _log(o, "Added" + (f" ({o['source']})" if o["source"] else ""))
        _arrive(o, None, today)
        items.append(o)
    else:
        _arrive(o, clean(old), today)
        items[items.index(old)] = o
    _write(data)
    return o


def _arrive(o, old, today=None):
    """What happens when a lead reaches a stage: the activity line, the
    won / lost date and the next follow-up (unless one was typed in)."""
    st = o["stage"]
    was = old.get("stage") if old else None
    if old is not None and was == st:
        return
    if old is not None:
        _log(o, f"{was} \u2192 {st}" + (f" ({o['lost_reason']})"
                                        if st == "Lost" and o["lost_reason"]
                                        else ""))
    d = _today(today)
    if st == "Won":
        o["won_at"] = o["won_at"] or d.isoformat()
        o["next_date"], o["next_what"] = "", ""
    elif st == "Lost":
        o["lost_at"] = o["lost_at"] or d.isoformat()
        o["next_date"], o["next_what"] = "", ""
    else:
        typed = o["next_date"] and (old is None or
                                    o["next_date"] != old.get("next_date"))
        if not typed:
            days, what = FOLLOW_UP[st]
            o["next_date"] = (d + _dt.timedelta(days=days)).isoformat()
            o["next_what"] = what if not (old is None and o["next_what"]) \
                else o["next_what"]


def set_stage(id, stage, lost_reason="", today=None):       # noqa: A002
    if stage not in STAGES:
        raise LeadError(f"\"{stage}\" isn't a stage.")
    o = get(id)
    o["stage"] = stage
    if stage == "Lost":
        o["lost_reason"] = lost_reason or o.get("lost_reason") or ""
    return save(o, today)


def note(id, what):                                         # noqa: A002
    """Add a line to a lead's activity (a call, a visit, an email sent)."""
    if not _s(what):
        raise LeadError("Type what happened.")
    data = _read()
    for i, x in enumerate(data["items"]):
        if x.get("id") == id:
            o = clean(x)
            _log(o, _s(what, 1000))
            data["items"][i] = o
            _write(data)
            return o
    raise LeadError("That lead is no longer on the list.")


def done_follow_up(id, what="", today=None):               # noqa: A002
    """The follow-up was made: log it and set the next one from the
    stage's own gap."""
    o = get(id)
    _log(o, "Followed up" + (f": {_s(what, 900)}" if _s(what) else
                             (f": {o['next_what']}" if o["next_what"] else "")))
    if o["stage"] in FOLLOW_UP:
        days, nxt = FOLLOW_UP[o["stage"]]
        o["next_date"] = (_today(today) + _dt.timedelta(days=days)
                          ).isoformat()
        o["next_what"] = nxt
    data = _read()
    data["items"] = [o if x.get("id") == id else x for x in data["items"]]
    _write(data)
    return o


def get(id):                                                # noqa: A002
    for o in load():
        if o["id"] == id:
            return o
    raise LeadError("That lead is no longer on the list.")


def remove(id):                                             # noqa: A002
    data = _read()
    data["items"] = [x for x in data["items"] if x.get("id") != id]
    _write(data)


def link_packet(id, packet_id):                             # noqa: A002
    o = get(id)
    o["packet"] = packet_id
    _log(o, "Homeowner packet started")
    data = _read()
    data["items"] = [o if x.get("id") == id else x for x in data["items"]]
    _write(data)
    return o


def sort_key(o):
    """Open leads first, the soonest follow-up first; then the rest,
    newest first."""
    is_open = o["stage"] in OPEN
    return (0 if is_open else 1,
            (o["next_date"] or "9999") if is_open else "",
            "" if is_open else "".join(chr(0x10FFFF - ord(c))
                                       for c in (o["won_at"] or o["lost_at"]
                                                 or o["created"])))


def due(items=None, today=None):
    """Open leads whose follow-up is today or late: [(lead, days late)]."""
    d = _today(today).isoformat()
    out = []
    for o in items if items is not None else load():
        if o["stage"] in OPEN and o["next_date"] and o["next_date"] <= d:
            late = (_today(today) - _dt.date.fromisoformat(o["next_date"])
                    ).days
            out.append((o, late))
    out.sort(key=lambda x: (-x[1], x[0]["name"].lower()))
    return out


def summary(items=None, today=None):
    """The pipeline: per stage the count and value, the open value, win
    rate (won / (won + lost)) overall and by source, and the average days
    from added to won."""
    items = load() if items is None else items
    stages = []
    for st in STAGES:
        xs = [o for o in items if o["stage"] == st]
        stages.append({"stage": st, "n": len(xs),
                       "value": c2(sum(o["value"] or 0 for o in xs))})
    by = {}
    for o in items:
        src = o["source"] or "Not recorded"
        r = by.setdefault(src, {"source": src, "leads": 0, "won": 0,
                                "lost": 0, "open": 0, "won_value": 0.0})
        r["leads"] += 1
        if o["stage"] == "Won":
            r["won"] += 1
            r["won_value"] += o["value"] or 0
        elif o["stage"] == "Lost":
            r["lost"] += 1
        else:
            r["open"] += 1
    rows = sorted(by.values(), key=lambda r: (-r["leads"], r["source"]))
    for r in rows:
        r["rate"] = _rate(r["won"], r["lost"])
        r["won_value"] = c2(r["won_value"])
    won = [o for o in items if o["stage"] == "Won"]
    lost = [o for o in items if o["stage"] == "Lost"]
    days = []
    for o in won:
        try:
            days.append((_dt.date.fromisoformat(o["won_at"][:10])
                         - _dt.date.fromisoformat(o["created"][:10])).days)
        except ValueError:
            pass
    reasons = {}
    for o in lost:
        k = o["lost_reason"] or "Not recorded"
        reasons[k] = reasons.get(k, 0) + 1
    return {"stages": stages, "sources": rows,
            "open": sum(1 for o in items if o["stage"] in OPEN),
            "open_value": c2(sum(o["value"] or 0 for o in items
                                    if o["stage"] in OPEN)),
            "won": len(won), "lost": len(lost),
            "rate": _rate(len(won), len(lost)),
            "days_to_win": round(sum(days) / len(days)) if days else None,
            "due": len(due(items, today)),
            "lost_reasons": sorted(reasons.items(), key=lambda x: -x[1])}


def _rate(won, lost):
    return round(100.0 * won / (won + lost), 1) if won + lost else None


def follow_up_email(o, company=None, me=""):
    """(subject, body, mailto link) for the lead's stage. The user's own
    email program opens it; nothing is sent from here."""
    c = company or {}
    first = (o.get("name") or "").split()[0] if o.get("name") else "there"
    first = first if first.lower() not in ("mr", "mrs", "ms", "dr",
                                           "mr.", "mrs.", "ms.", "dr.") \
        else o["name"]
    subject, body = EMAILS.get(o.get("stage"), EMAILS["New"])
    vals = {"first": first, "project": o.get("project_type") or "home",
            "company": c.get("name") or "", "me": me or ""}
    subject = subject.format(**vals)
    body = re.sub(r"\n{3,}", "\n\n", body.format(**vals)).strip() + "\n"
    to = o.get("email") or ""
    link = ("mailto:" + quote(to, safe="@") + "?subject=" + quote(subject)
            + "&body=" + quote(body))
    return subject, body, link


# ---- CSV in and out (a website form's export, a spreadsheet) ------------

HEAD = ["Name", "Phone", "Email", "Address", "Source", "Project",
        "Value", "Stage", "Next follow-up", "Next step", "Notes", "Added",
        "Won", "Lost", "Lost reason"]
_IN = {"name": ("name", "full name", "client", "customer", "contact"),
       "phone": ("phone", "phone number", "mobile", "cell", "telephone"),
       "email": ("email", "e-mail", "email address"),
       "address": ("address", "street", "project address", "location"),
       "source": ("source", "lead source", "how did you hear about us",
                  "referral source", "how did you hear"),
       "project_type": ("project", "project type", "job", "service",
                        "type of work", "what can we help with"),
       "value": ("value", "budget", "estimated value", "amount"),
       "stage": ("stage", "status"),
       "next_date": ("next follow-up", "follow up", "follow-up date",
                     "next date"),
       "next_what": ("next step",),
       "notes": ("notes", "message", "comments", "details")}


def to_csv(items=None):
    items = load() if items is None else items
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(HEAD)
    for o in sorted(items, key=sort_key):
        w.writerow([_cell(x) for x in (
            o["name"], o["phone"], o["email"], o["address"], o["source"],
            o["project_type"], "" if o["value"] is None else o["value"],
            o["stage"], o["next_date"], o["next_what"], o["notes"],
            o["created"], o["won_at"], o["lost_at"], o["lost_reason"])])
    return buf.getvalue()


def _cell(v):
    t = str(v)
    return "'" + t if t[:1] in ("=", "+", "-", "@") and not \
        re.fullmatch(r"-?\d+(\.\d+)?", t) else t


def from_csv(text, today=None):
    """Add the leads in a CSV (a website form's export, a spreadsheet).
    Headings are matched by name. A row whose name and email or phone are
    already on the list is skipped. Returns {added, skipped, problems}."""
    rows = list(csv.reader(io.StringIO(str(text or "").lstrip("﻿"))))
    if not rows:
        raise LeadError("That file has no rows.")
    head = [re.sub(r"[^a-z0-9 -]", "", h.strip().lower()) for h in rows[0]]
    col = {}
    for k, names in _IN.items():
        for i, h in enumerate(head):
            if h in names and k not in col:
                col[k] = i
    if "name" not in col:
        first = [i for i, h in enumerate(head) if h in ("first name",
                                                        "first")]
        last = [i for i, h in enumerate(head) if h in ("last name", "last")]
        if not first:
            raise LeadError("The first row must have a Name column (or "
                            "First name and Last name).")
        col["_first"], col["_last"] = first[0], (last[0] if last else None)
    have = load()
    seen = {(o["name"].lower(), (o["email"] or o["phone"]).lower())
            for o in have}
    added, skipped, problems = 0, 0, []
    for n, r in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in r):
            continue

        def cell(k):
            i = col.get(k)
            return r[i].strip() if i is not None and i < len(r) else ""
        item = {k: cell(k) for k in _IN}
        if "_first" in col:
            item["name"] = " ".join(x for x in (
                cell("_first"), cell("_last") if col["_last"] is not None
                else "") if x)
        if not item["name"]:
            problems.append(f"Row {n}: no name")
            continue
        key = (item["name"].lower(),
               (item["email"] or item["phone"]).lower())
        if key in seen:
            skipped += 1
            continue
        if item["stage"] not in STAGES:
            item["stage"] = "New"
        for k in ("value", "next_date"):
            try:
                (parse_amount if k == "value" else parse_day)(item[k])
            except LeadError:
                problems.append(f"Row {n}: {k.replace('_', ' ')} "
                                f"\"{item[k]}\" left out")
                item[k] = ""
        try:
            save(item, today)
        except LeadError as e:
            problems.append(f"Row {n}: {e}")
            continue
        seen.add(key)
        added += 1
    return {"added": added, "skipped": skipped, "problems": problems}
