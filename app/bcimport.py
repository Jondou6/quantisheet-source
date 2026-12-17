"""Bid Network into the Bid Board (Dec 12).

Three ways in, all of them drafts or additions to our own Bid Board; nothing
is ever sent back to Bid Network:

- an invitation email from Bid Network (bidinvite.parse reads the
  "<GC> via Bid Network" sender and the opportunity link; see
  ``email_hints``),
- the Bid Board's own export (the paid Bid Board: Export to CSV or Excel),
  read by column name (``read_table``),
- Sync from Bid Network: the opportunities in the user's Bid Board
  Pro, through the same Model Cloud sign-in as Model Cloud Link
  (``fetch``; needs the Bid Network's paid Bid Board on the Bid Network
  side).

An opportunity already on our Bid Board (same Bid Network link, or
same project and GC) is updated, not added twice; our own estimator,
amount, notes and Go / No-Go answers are kept.

Pure Python, no Qt.
"""
import csv
import datetime as _dt
import os
import re

from . import bidboard, extnames

LINK = extnames.BID_NETWORK_LINK
_LINK_RE = re.compile(extnames.BID_NETWORK_LINK_RE +
                      r"([0-9a-fA-F]{24}|[\w-]{8,})", re.I)
SOURCE = "Bid Network"

# the export's column names (and ones people rename them to) -> our field
HEADERS = {
    "project": ("name", "project", "project name", "opportunity",
                "opportunity name", "bid package"),
    "gc": ("client", "company", "client company", "general contractor",
           "gc", "client name", "invited by company"),
    "trade": ("trade", "trade name", "trades", "scope", "bid package name"),
    "due": ("due date", "bid due date", "bids due", "due", "due at",
            "bid date"),
    "due_time": ("due time", "bid due time"),
    "job_walk": ("job walk", "job walk date", "pre-bid", "prebid",
                 "pre-bid meeting", "site visit"),
    "rfi_due": ("rfis due", "rfi due date", "rfi deadline", "rfis due date"),
    "address": ("address", "location", "project location", "street address",
                "full address"),
    "location": ("city, state", "city/state"),
    "city": ("city",),
    "state": ("state", "province"),
    "estimator": ("assigned to", "estimator", "owner", "lead estimator",
                  "members"),
    "amount": ("bid amount", "my bid", "bid value", "amount", "final value"),
    "status": ("status", "bid status", "stage", "workflow bucket",
               "outcome"),
    "link": ("link", "url", "opportunity link", "bidnet link"),
    "bc_id": ("id", "opportunity id"),
    "notes": ("notes", "description", "project information",
              "trade specific instructions"),
}

# Bid Network's stages and outcomes -> our statuses
_STATUS = (("won", "Won"), ("lost", "Lost"), ("declin", "Declined"),
           ("not bidding", "Declined"), ("submit", "Submitted"),
           ("pending", "Submitted"), ("accept", "Accepted"),
           ("bidding", "Accepted"), ("undecid", "Undecided"),
           ("invited", "Undecided"), ("new", "Undecided"))


def status_of(*words):
    """Our status for Bid Network's stage words ("WON",
    "SUBMITTED_ACTIVE", "Undecided"...): the first that says anything."""
    for w in words:
        w = str(w or "").lower().replace("_", " ")
        if not w or w in ("unknown", "none"):
            continue
        for key, status in _STATUS:
            if key in w:
                return status
    return "Undecided"


def bc_id(o):
    """The Bid Network opportunity id on one of ours, or ""."""
    m = _LINK_RE.search(str(o.get("plan_links") or ""))
    return m.group(1) if m else ""


# ------------------------------------------------------------------ email
def email_hints(subject, sender_name, sender_addr, text):
    """What a Bid Network invitation says that the general reader
    misses, or {} when it isn't one: the GC from "<GC> via
    Bid Network" / "<person> from <GC> invited you to bid", the
    project from "invited you to bid on <project>", and the opportunity
    link first."""
    blob = " ".join((sender_name or "", sender_addr or "", text or ""))
    if extnames.BID_NETWORK_MARK not in blob.lower():
        return {}
    out = {"source_note": SOURCE}
    m = re.match(r"\s*(.+?)\s+(?:via|through)\s+" +
                 re.escape(extnames.BID_NETWORK_SENDER),
                 sender_name or "", re.I)
    if m:
        out["gc"] = m.group(1).strip(" \"'")
    flat = " ".join((text or "").split())
    m = re.search(r"(?:from|at)\s+([A-Z][\w&.,' -]{1,80}?)\s+(?:has\s+)?"
                  r"invited\s+you", flat)
    if m and "gc" not in out:
        out["gc"] = m.group(1).strip(" ,")
    m = re.search(r"invited\s+you(?:r\s+company)?\s+to\s+(?:bid|submit\s+a"
                  r"\s+(?:bid|proposal))\s+on\s+[\"“]?(.+?)[\"”]?(?:\s+"
                  r"(?:for|by|from|with)\s|[.!\n]|$)", flat, re.I)
    if m:
        out["project"] = m.group(1).strip(" .")
    m = re.match(r"\s*(?:invitation\s+to\s+bid|bid\s+invitation|invited\s+"
                 r"to\s+bid)\s*[:\-–]\s*(.+)", subject or "", re.I)
    if m and "project" not in out:
        out["project"] = m.group(1).strip()
    m = _LINK_RE.search(text or "")
    if m:
        out["link"] = LINK + m.group(1)
    return out


# ------------------------------------------------------------------ table
def _norm(h):
    return " ".join(re.sub(r"[^a-z0-9/,-]+", " ", str(h or "").lower())
                    .split())


def _columns(header):
    """field -> column index for one header row."""
    cols = {}
    names = [_norm(h) for h in header]
    for field, aliases in HEADERS.items():
        for a in aliases:
            if a in names and field not in cols:
                cols[field] = names.index(a)
                break
    return cols


def _cell_text(v):
    if isinstance(v, _dt.datetime):
        return v.strftime("%Y-%m-%d %I:%M %p") if (v.hour or v.minute) \
            else v.strftime("%Y-%m-%d")
    if isinstance(v, _dt.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return "" if v is None else str(v).strip()


def _rows_of(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            return [[_cell_text(c) for c in r]
                    for r in wb.worksheets[0].iter_rows(values_only=True)]
        finally:
            wb.close()
    if ext in (".csv", ".txt"):
        with open(path, encoding="utf-8-sig", errors="replace",
                  newline="") as f:
            return [list(r) for r in csv.reader(f)]
    raise bidboard.BoardError(
        "Open the Bid Board export as a .csv or .xlsx file (in "
        "Bid Network's Bid Board: Export).")


def _split_due(v):
    """"2026-12-04 02:00 PM" / "12/4/2026 2:00 PM" -> (day, time)."""
    v = str(v or "").strip()
    m = re.search(r"(\d{1,2}:\d{2})\s*([ap]\.?m\.?)?", v, re.I)
    tm = ""
    if m:
        h, mi = m.group(1).split(":")
        ap = (m.group(2) or "").replace(".", "").upper()
        if not ap:
            hh = int(h)
            ap = "PM" if hh >= 12 else "AM"
            h = str(hh - 12 if hh > 12 else hh or 12)
        tm = f"{int(h)}:{mi} {ap}"
        v = v[:m.start()] + v[m.end():]
    v = re.sub(r"T.*$", "", v.strip()) if re.match(r"\d{4}-\d\d-\d\dT", v) \
        else v
    return bidboard.parse_day(v.strip(" ,")), tm


def drafts_from_rows(rows, source=""):
    """Bid Board drafts from a table whose first row (of the first ten)
    with a project-name column is the header. (drafts, skipped)."""
    head = None
    for i, r in enumerate(rows[:10]):
        cols = _columns(r)
        if "project" in cols and len(cols) >= 2:
            head = i
            break
    if head is None:
        raise bidboard.BoardError(
            "This file has no Name or Project column, so it doesn't look "
            "like a Bid Board export.")
    out, skipped = [], 0
    for r in rows[head + 1:]:
        def get(field, _r=r):
            i = cols.get(field)
            return _r[i].strip() if i is not None and i < len(_r) and \
                _r[i] else ""
        if not get("project"):
            skipped += 1 if any(str(c).strip() for c in r) else 0
            continue
        due, tm = _split_due(get("due"))
        jw_day, jw_tm = _split_due(get("job_walk"))
        loc = get("location") or ", ".join(
            x for x in (get("city"), get("state")) if x)
        link = get("link")
        if not _LINK_RE.search(link) and get("bc_id"):
            link = LINK + get("bc_id")
        out.append({
            "project": get("project"), "gc": get("gc"),
            "trade": get("trade"), "due": due,
            "due_time": get("due_time") or tm,
            "job_walk": (jw_day + (" " + jw_tm if jw_tm else ""))
            if jw_day else get("job_walk"),
            "rfi_due": _split_due(get("rfi_due"))[0],
            "address": get("address"), "location": loc,
            "estimator": get("estimator"), "amount": get("amount"),
            "status": status_of(get("status")),
            "plan_links": link, "notes": get("notes"),
            "source": source or SOURCE})
    return out, skipped


def read_table(path):
    """(drafts, skipped) from a Bid Board export (.csv or .xlsx)."""
    return drafts_from_rows(_rows_of(path),
                            f"{SOURCE} export ({os.path.basename(path)})")


# ------------------------------------------------------------------ API
API = extnames.BID_NETWORK_API


def _when(iso):
    """Bid Network's UTC time -> (local day, "2:00 PM")."""
    if not iso:
        return "", ""
    try:
        t = _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return bidboard.parse_day(str(iso)[:10]), ""
    if t.tzinfo:
        t = t.astimezone()
    tm = t.strftime("%I:%M %p").lstrip("0")
    return t.date().isoformat(), ("" if tm == "12:00 AM" else tm)


def draft_from_api(o):
    """One Bid Board draft from an opportunity of the v2 API."""
    client = o.get("client") or {}
    comp = (client.get("company") or {}).get("name") or ""
    loc = o.get("location") or {}
    street = " ".join(str(x) for x in (loc.get("streetNumber"),
                                        loc.get("streetName")) if x)
    city, state = loc.get("city") or "", loc.get("state") or ""
    addr = loc.get("complete") or ", ".join(
        x for x in (street, city, " ".join(
            x for x in (state, loc.get("zip") or "") if x)) if x)
    due, tm = _when(o.get("dueAt"))
    jw, jw_tm = _when(o.get("jobWalkAt"))
    lead = client.get("lead") or {}
    who = " ".join(x for x in (lead.get("firstName"), lead.get("lastName"))
                   if x)
    notes = []
    if who:
        notes.append(f"Invited by {who}"
                     + (f" ({lead['email']})" if lead.get("email") else ""))
    if o.get("projectInformation"):
        notes.append(str(o["projectInformation"]).strip())
    if o.get("tradeSpecificInstructions"):
        notes.append(str(o["tradeSpecificInstructions"]).strip())
    bid = o.get("bid") or {}
    amount = o.get("finalValue") or (bid.get("total") if isinstance(
        bid, dict) else "") or ""
    return {"project": o.get("name") or "", "gc": comp,
            "trade": o.get("tradeName") or "", "due": due, "due_time": tm,
            "job_walk": (jw + (" " + jw_tm if jw_tm else "")) if jw else "",
            "rfi_due": _when(o.get("rfisDueAt"))[0], "address": addr,
            "location": ", ".join(x for x in (city, state) if x),
            "amount": str(amount or ""),
            "status": status_of((o.get("outcome") or {}).get("state"),
                                o.get("workflowBucket"),
                                o.get("submissionState")),
            "plan_links": LINK + str(o.get("id") or ""),
            "notes": "\n".join(notes)[:2000], "source": SOURCE}


def fetch(limit=500, call=None):
    """The open (not archived) opportunities in the user's paid Bid Board,
    as drafts. Uses the Model Cloud sign-in of Model Cloud Link."""
    from . import mcloud
    call = call or mcloud.api
    out, url, params = [], API, {"limit": 100}
    while url and len(out) < limit:
        got = call("GET", url, params=params) or {}
        for o in got.get("results") or []:
            if o.get("isArchived") or o.get("isParent"):
                continue
            out.append(draft_from_api(o))
        nxt = (got.get("pagination") or {}).get("nextUrl") or ""
        url, params = (nxt if nxt.startswith("https://") else
                       (nxt or None)), None
    return out


# ------------------------------------------------------------------ merge
def _match(d, items):
    did = bc_id(d)
    for o in items:
        if did and bc_id(o) == did:
            return o
    for o in items:
        if bidboard._s(o.get("project")).lower() == \
                bidboard._s(d.get("project")).lower() and \
                bidboard._s(o.get("gc")).lower() == \
                bidboard._s(d.get("gc")).lower():
            return o
    return None


KEEP = ("estimator", "notes", "amount")


def merge(drafts, items=None, save=True):
    """Put drafts on the Bid Board: new ones added, ones already there
    brought up to date (dates, status from Bid Network; our own
    estimator, amount and notes kept when we have them). Returns
    {"added": n, "updated": n, "same": n}."""
    items = bidboard.load() if items is None else items
    done = {"added": 0, "updated": 0, "same": 0}
    for d in drafts:
        o = _match(d, items)
        if o is None:
            new = bidboard.clean(dict(d, status=d.get("status") or
                                      "Undecided"))
            if save:
                new = bidboard.save(new) or new
            items.append(new)
            done["added"] += 1
            continue
        changed = dict(o)
        for k, v in d.items():
            if not v or k == "source":
                continue
            if k in KEEP and o.get(k):
                continue
            if k == "plan_links":
                if v not in (o.get(k) or ""):
                    changed[k] = (v + "\n" + (o.get(k) or "")).strip()
                continue
            if k == "status" and (v == "Undecided" or
                                  o.get("status") in ("Won", "Lost")):
                continue          # our own decision outranks "not decided"
            changed[k] = v
        changed = bidboard.clean(changed)
        if changed != bidboard.clean(o):
            if save:
                bidboard.save(changed)
            o.clear()
            o.update(changed)
            done["updated"] += 1
        else:
            done["same"] += 1
    return done


def summary(done, skipped=0):
    bits = [f"{done['added']} added", f"{done['updated']} brought up to "
            "date"]
    if done["same"]:
        bits.append(f"{done['same']} already the same")
    if skipped:
        bits.append(f"{skipped} rows without a project name skipped")
    return "Bid Network: " + ", ".join(bits) + "."
