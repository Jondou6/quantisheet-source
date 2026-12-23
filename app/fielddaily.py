"""Daily logs kept inside the PDF (Dec 22): the day's weather, crews,
work done, equipment, deliveries, visitors, safety, delays and
inspections, with photos and voice notes, written on a phone in the field
with no server and no account.

They live in the job's PDF as one embedded file (quantisheet_daily.json)
beside the punch list (app/qa.py), and their photos and voice notes are
the same embedded media the punch pins use (app/fieldpins.py). Save the
PDF to a Sync Folder (OneDrive, Dropbox, iCloud Drive, Google Drive) and
the office opens the same file on the desktop, where Daily Log > Copy to
Project Center turns each day into a Project Center daily log record
(the same fields as app/pm/schema.py's "daily" tool).
"""
import datetime as _dt
import json
import logging
import re

from . import embfiles, fieldpins
from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

FILE = "quantisheet_daily.json"
STATUSES = ("Draft", "Submitted")
DELAY_CAUSES = ("Weather", "Owner", "Design", "Sub", "Material",
                "Inspection", "Other")
WEATHER_KEYS = ("high", "low", "precip", "sky", "wind")
TEXT_KEYS = ("work", "safety", "inspections_note", "notes")
LINES = {
    "manpower": ("company", "trade", "workers", "hours", "location", "notes"),
    "equipment": ("item", "hours", "idle", "notes"),
    "deliveries": ("time", "supplier", "contents", "received_by"),
    "visitors": ("name", "company", "purpose", "time"),
    "delays": ("cause", "hours", "description"),
}
NUMBERS = {"workers", "hours", "idle"}
MAX_LINES = 60
MAX_TEXT = 8000


class DailyError(ValueError):
    pass


def _today():
    return _dt.date.today().isoformat()


def _date(v):
    s = str(v or "").strip()[:10]
    try:
        return _dt.date.fromisoformat(s).isoformat()
    except ValueError:
        raise DailyError("Give the day as a date (YYYY-MM-DD).")


def _num(v):
    if v in (None, ""):
        return ""
    m = re.search(r"-?\d+(?:\.\d+)?", str(v))
    if not m:
        return ""
    f = float(m.group(0))
    return int(f) if f.is_integer() else _c2(f)


# ---- reading and writing ------------------------------------------------------

def blank():
    return {"days": [], "counter": 0}


def read(doc):
    data = blank()
    try:
        if FILE in embfiles.names(doc):
            saved = json.loads(bytes(embfiles.get(doc, FILE)).decode("utf-8"))
            if isinstance(saved, dict):
                data["days"] = [d for d in saved.get("days") or []
                                if isinstance(d, dict) and d.get("id")]
                data["counter"] = int(saved.get("counter") or 0)
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the daily logs", exc_info=True)
    return data


def write(doc, data):
    embfiles.put(doc, FILE, json.dumps(data).encode("utf-8"),
                 "QuantiSheet daily logs")


def days(doc):
    """Every day, newest first."""
    return sorted(read(doc)["days"], key=lambda d: (d.get("date", ""),
                                                   d["id"]), reverse=True)


def get(doc, did):
    for d in read(doc)["days"]:
        if d["id"] == did:
            return d
    raise DailyError(f"No daily log {did} in this PDF.")


def _find(data, did):
    for d in data["days"]:
        if d["id"] == did:
            return d
    raise DailyError(f"No daily log {did} in this PDF.")


# ---- cleaning what the page sends -----------------------------------------------

def _clean_lines(key, rows):
    cols = LINES[key]
    out = []
    for r in (rows or [])[:MAX_LINES]:
        if not isinstance(r, dict):
            continue
        row = {}
        for c in cols:
            v = r.get(c, "")
            row[c] = _num(v) if c in NUMBERS else str(v or "").strip()[:500]
        if key == "delays" and row["cause"] not in DELAY_CAUSES:
            row["cause"] = "Other" if row["cause"] else ""
        if any(row[c] not in ("", 0) for c in cols if c != "cause") or \
                (key != "delays" and any(row.values())):
            out.append(row)
    return out


def clean(fields):
    """Only the daily log's own parts, trimmed; numbers as numbers."""
    f = fields or {}
    out = {}
    if "date" in f:
        out["date"] = _date(f["date"])
    if "weather" in f:
        w = f.get("weather") or {}
        out["weather"] = {k: (str(w.get(k) or "").strip()[:40])
                          for k in WEATHER_KEYS}
    for k in TEXT_KEYS:
        if k in f:
            out[k] = str(f.get(k) or "").strip()[:MAX_TEXT]
    for k in LINES:
        if k in f:
            out[k] = _clean_lines(k, f.get(k))
    if "author" in f:
        out["author"] = str(f.get("author") or "").strip()[:80]
    return out


def _new_day(data, date):
    data["counter"] += 1
    return {"id": f"DL-{data['counter']:03d}", "date": date,
            "weather": {k: "" for k in WEATHER_KEYS},
            "manpower": [], "work": "", "equipment": [], "deliveries": [],
            "visitors": [], "safety": "", "delays": [],
            "inspections_note": "", "notes": "", "photos": [], "voice": [],
            "status": "Draft", "author": fieldpins._who(),
            "at": fieldpins._now(), "by": fieldpins._who(), "changed": "",
            "copied": None}


def save_day(doc, fields, did=None):
    """A new day (did None) or changes to one. One log per date: a second
    log for a date that has one is refused. A submitted log is locked
    until it is reopened."""
    data = read(doc)
    f = clean(fields)
    if did:
        d = _find(data, did)
        if d.get("status") == "Submitted":
            raise DailyError(f"{did} is submitted. Reopen it to change it.")
    else:
        d = None
    date = f.get("date") or (d or {}).get("date") or _today()
    other = [x for x in data["days"] if x.get("date") == date and x is not d]
    if other:
        raise DailyError(f"There's already a daily log for {date} "
                         f"({other[0]['id']}). Open that one.")
    if d is None:
        d = _new_day(data, date)
        data["days"].append(d)
    d.update(f)
    d["date"] = date
    d["changed"] = fieldpins._now()
    write(doc, data)
    return d


def set_status(doc, did, status):
    if status not in STATUSES:
        raise DailyError("Status must be Draft or Submitted.")
    data = read(doc)
    d = _find(data, did)
    d["status"] = status
    d["changed"] = fieldpins._now()
    if status == "Submitted":
        d["submitted"] = fieldpins._now()
    write(doc, data)
    return d


def remove_day(doc, did):
    data = read(doc)
    d = _find(data, did)
    if d.get("status") == "Submitted":
        raise DailyError(f"{did} is submitted. Reopen it to delete it.")
    data["days"].remove(d)
    write(doc, data)
    fieldpins.prune(doc)


# ---- photos and voice notes -------------------------------------------------------

def _open_for_media(data, did):
    d = _find(data, did)
    if d.get("status") == "Submitted":
        raise DailyError(f"{did} is submitted. Reopen it to change it.")
    return d


def add_photo(doc, did, data_bytes, name="", caption=""):
    data = read(doc)
    d = _open_for_media(data, did)
    if len(d["photos"]) >= 60:
        raise DailyError("A day holds up to 60 photos.")
    ref = fieldpins.photo_ref(doc, data_bytes, name)
    ref["caption"] = str(caption or "")[:300]
    d["photos"].append(ref)
    d["changed"] = fieldpins._now()
    write(doc, data)
    return ref


def add_voice(doc, did, data_bytes, mime="", secs=0, text=""):
    data = read(doc)
    d = _open_for_media(data, did)
    if len(d["voice"]) >= 12:
        raise DailyError("A day holds up to 12 voice notes.")
    ref = fieldpins.voice_ref(doc, data_bytes, mime, secs, text)
    d["voice"].append(ref)
    d["changed"] = fieldpins._now()
    write(doc, data)
    return ref


def remove_media(doc, did, sha):
    data = read(doc)
    d = _open_for_media(data, did)
    n = len(d["photos"]) + len(d["voice"])
    d["photos"] = [p for p in d["photos"] if p.get("sha") != sha]
    d["voice"] = [v for v in d["voice"] if v.get("sha") != sha]
    if len(d["photos"]) + len(d["voice"]) == n:
        raise DailyError("That photo or voice note isn't on this day.")
    write(doc, data)
    fieldpins.prune(doc)


def media_shas(doc):
    used = set()
    for d in read(doc)["days"]:
        for x in (d.get("photos") or []) + (d.get("voice") or []):
            used.add(x.get("sha"))
    return used


# ---- Draft from notes -------------------------------------------------------------

def draft(notes, date=None):
    """Field notes, one per line ("Acme Drywall 6 guys hanging L2",
    "Rain stopped work 2 hrs", "Delivered: rebar from Nucor 9am"), sorted
    into the day's parts - the desktop's own Draft from Notes
    (app/pmassist.py)."""
    from . import pmassist
    rec = pmassist.draft_daily(notes or "", date or _today())
    return clean(rec)


def merge_draft(day, got):
    """Draft from notes added to what the day already says: lines are
    added, text is appended; nothing typed is lost."""
    out = {}
    for k in LINES:
        if not got.get(k):
            continue
        rows = [dict(r) for r in day.get(k) or []]
        for r in got[k]:
            if k == "manpower":
                # a crew already on the day is not counted twice
                same = [m for m in rows if (m.get("company") or "").lower()
                        == (r.get("company") or "").lower()]
                if same:
                    if not same[0].get("notes"):
                        same[0]["notes"] = r.get("notes", "")
                    continue
            elif r in rows:
                continue
            rows.append(r)
        out[k] = rows
    for k in ("work", "safety", "inspections_note"):
        if got.get(k):
            have = (day.get(k) or "").strip()
            if got[k] in have:
                continue
            out[k] = (have + "\n" + got[k]).strip() if have else got[k]
    return out


# ---- summaries ---------------------------------------------------------------------

def workers(d):
    return sum(_num(m.get("workers")) or 0 for m in d.get("manpower") or [])


def man_hours(d):
    return round(sum((_num(m.get("workers")) or 0) *
                     (_num(m.get("hours")) if m.get("hours") not in
                      (None, "") else 8)
                     for m in d.get("manpower") or []), 1)


def hours_lost(d):
    return round(sum(_num(x.get("hours")) or 0
                     for x in d.get("delays") or []), 1)


def weather_text(w):
    w = w or {}
    bits = []
    if w.get("sky"):
        bits.append(str(w["sky"]))
    if w.get("high") or w.get("low"):
        bits.append(f"{w.get('high') or '?'}°/{w.get('low') or '?'}°F")
    if w.get("precip"):
        bits.append(f"rain {w['precip']} in")
    if w.get("wind"):
        bits.append(f"wind {w['wind']} mph")
    return ", ".join(bits)


def weekday(d):
    try:
        return _dt.date.fromisoformat(d.get("date", "")).strftime("%a")
    except ValueError:
        return ""


def day_out(d):
    """A day as the web's list shows it (no bytes)."""
    out = {k: d.get(k) for k in ("id", "date", "weather", "manpower", "work",
                                 "equipment", "deliveries", "visitors",
                                 "safety", "delays", "inspections_note",
                                 "notes", "status", "author", "copied")}
    out.update(
        weekday=weekday(d), workers=workers(d), man_hours=man_hours(d),
        hours_lost=hours_lost(d), weather_text=weather_text(d.get("weather")),
        photos=[{k: x.get(k) for k in ("sha", "mime", "w", "h", "taken",
                                       "name", "caption")}
                for x in d.get("photos") or []],
        voice=[{k: x.get(k) for k in ("sha", "mime", "secs", "text")}
               for x in d.get("voice") or []])
    return out


def known(doc):
    """Companies, trades and equipment already used, for the page to offer."""
    comp, trades, equip = set(), set(), set()
    for d in read(doc)["days"]:
        for m in d.get("manpower") or []:
            if m.get("company"):
                comp.add(m["company"])
            if m.get("trade"):
                trades.add(m["trade"])
        for e in d.get("equipment") or []:
            if e.get("item"):
                equip.add(e["item"])
    try:
        from . import qa
        for p in qa.read(doc)["punch"]:
            if p.get("assignee"):
                comp.add(p["assignee"])
            if p.get("trade"):
                trades.add(p["trade"])
    except Exception:                                     # noqa: BLE001
        pass
    return {"companies": sorted(comp), "trades": sorted(trades),
            "equipment": sorted(equip)}


def last_crew(doc, before=None):
    """The crews on the most recent earlier day (Same crew as last time)."""
    for d in days(doc):
        if before and d.get("date", "") >= before:
            continue
        if d.get("manpower"):
            return [dict(m, notes="") for m in d["manpower"]]
    return []


# ---- reports ------------------------------------------------------------------------

def _pick(doc, ids):
    all_days = sorted(read(doc)["days"], key=lambda d: d.get("date", ""))
    if ids:
        want = set(ids)
        all_days = [d for d in all_days if d["id"] in want]
    return all_days


def report_pdf(doc, path, ids=None, project="", photos=True):
    """Each day on its own page(s): weather, manpower, work, equipment,
    deliveries, visitors, safety, delays and inspections, then its photos
    and a signature line."""
    from . import forms
    import fitz
    chosen = _pick(doc, ids)
    if not chosen:
        raise DailyError("There are no daily logs to put in the report.")
    f = forms.Form("Daily Log", project)
    first = True
    for d in chosen:
        if not first:
            f._new()
        first = False
        f.heading(f"{d['id']}  {weekday(d)} {d.get('date', '')}")
        f.fields([("Status", d.get("status", "")),
                  ("Author", d.get("author", "")),
                  ("Weather", weather_text(d.get("weather"))),
                  ("Workers", f"{workers(d)} ({man_hours(d)} man-hours)")],
                 cols=2)
        if d.get("manpower"):
            f.heading("Manpower")
            f.table(["Company", "Trade", "Workers", "Hours each", "Location",
                     "Work done"],
                    [[m.get("company", ""), m.get("trade", ""),
                      str(m.get("workers", "")), str(m.get("hours", "")),
                      m.get("location", ""), m.get("notes", "")]
                     for m in d["manpower"]],
                    [2, 1.3, 0.8, 0.8, 1.4, 3], ["l", "l", "r", "r", "l", "l"])
        for key, title in (("work", "Work performed"),):
            if d.get(key):
                f.heading(title)
                f.para(d[key])
        if d.get("equipment"):
            f.heading("Equipment")
            f.table(["Equipment", "Hours", "Idle hours", "Notes"],
                    [[e.get("item", ""), str(e.get("hours", "")),
                      str(e.get("idle", "")), e.get("notes", "")]
                     for e in d["equipment"]], [2.5, 0.8, 0.8, 3.5],
                    ["l", "r", "r", "l"])
        if d.get("deliveries"):
            f.heading("Deliveries")
            f.table(["Time", "Supplier", "Contents", "Received by"],
                    [[x.get("time", ""), x.get("supplier", ""),
                      x.get("contents", ""), x.get("received_by", "")]
                     for x in d["deliveries"]], [0.8, 1.8, 3.5, 1.4])
        if d.get("visitors"):
            f.heading("Visitors")
            f.table(["Name", "Company", "Purpose", "Time"],
                    [[x.get("name", ""), x.get("company", ""),
                      x.get("purpose", ""), x.get("time", "")]
                     for x in d["visitors"]], [1.6, 1.6, 3.5, 0.8])
        if d.get("safety"):
            f.heading("Safety and incidents")
            f.para(d["safety"])
        if d.get("delays"):
            f.heading("Delays")
            f.table(["Cause", "Hours lost", "Description"],
                    [[x.get("cause", ""), str(x.get("hours", "")),
                      x.get("description", "")] for x in d["delays"]],
                    [1.2, 0.8, 5], ["l", "r", "l"])
        if d.get("inspections_note"):
            f.heading("Inspections today")
            f.para(d["inspections_note"])
        notes = [v.get("text") for v in d.get("voice") or [] if v.get("text")]
        if d.get("voice"):
            f.heading("Voice notes")
            f.para(f"{len(d['voice'])} voice note(s) kept in the PDF."
                   + ("\n" + "\n".join(notes) if notes else ""))
        if photos and d.get("photos"):
            f.heading(f"Photos ({len(d['photos'])})")
            colw = (f.R - f.L - 12) / 2
            col, row_h = 0, 0
            for p in d["photos"]:
                try:
                    data = fieldpins.get_media(doc, p["sha"])
                except Exception:                         # noqa: BLE001
                    continue
                w, h = float(p.get("w") or 4), float(p.get("h") or 3)
                ph = min(colw * h / w, 230)
                if col == 0 and f.need(230 + 18):
                    row_h = 0
                x = f.L + col * (colw + 12)
                f.page.insert_image(fitz.Rect(x, f.y, x + colw, f.y + ph),
                                    stream=data, keep_proportion=True)
                cap = " ".join(filter(None, [p.get("caption"),
                                             (p.get("taken") or "")
                                             .replace("T", " ")[:16]]))
                if cap:
                    forms.write_box(f.page, (x, f.y + ph + 2, x + colw,
                                             f.y + ph + 14), cap, 7)
                row_h = max(row_h, ph + 18)
                if col == 1:
                    f.y += row_h
                    row_h = 0
                col = 1 - col
            f.y += row_h
        f.signatures(["Superintendent", "Date"])
    return f.save(path)


def report_xlsx(doc, path, ids=None):
    """One sheet of days, and sheets of crews and delays (one row each)."""
    from . import pdfcore
    chosen = _pick(doc, ids)
    days_rows = [["Log", "Date", "Day", "Status", "Author", "Weather",
                  "High", "Low", "Rain in", "Wind mph", "Workers",
                  "Man-hours", "Hours lost", "Work performed", "Safety",
                  "Inspections", "Photos", "Voice notes"]]
    crew = [["Log", "Date", "Company", "Trade", "Workers", "Hours each",
             "Location", "Work done"]]
    delays = [["Log", "Date", "Cause", "Hours lost", "Description"]]
    other = [["Log", "Date", "Kind", "What", "Detail", "Time / hours",
              "Received by / idle"]]
    for d in chosen:
        w = d.get("weather") or {}
        days_rows.append([d["id"], d.get("date", ""), weekday(d),
                          d.get("status", ""), d.get("author", ""),
                          w.get("sky", ""), _num(w.get("high")),
                          _num(w.get("low")), _num(w.get("precip")),
                          _num(w.get("wind")), workers(d), man_hours(d),
                          hours_lost(d), d.get("work", ""),
                          d.get("safety", ""), d.get("inspections_note", ""),
                          len(d.get("photos") or []),
                          len(d.get("voice") or [])])
        for m in d.get("manpower") or []:
            crew.append([d["id"], d.get("date", ""), m.get("company", ""),
                         m.get("trade", ""), m.get("workers", ""),
                         m.get("hours", ""), m.get("location", ""),
                         m.get("notes", "")])
        for x in d.get("delays") or []:
            delays.append([d["id"], d.get("date", ""), x.get("cause", ""),
                           x.get("hours", ""), x.get("description", "")])
        for e in d.get("equipment") or []:
            other.append([d["id"], d.get("date", ""), "Equipment",
                          e.get("item", ""), e.get("notes", ""),
                          e.get("hours", ""), e.get("idle", "")])
        for x in d.get("deliveries") or []:
            other.append([d["id"], d.get("date", ""), "Delivery",
                          x.get("supplier", ""), x.get("contents", ""),
                          x.get("time", ""), x.get("received_by", "")])
        for x in d.get("visitors") or []:
            other.append([d["id"], d.get("date", ""), "Visitor",
                          x.get("name", ""), " - ".join(filter(None, [
                              x.get("company", ""), x.get("purpose", "")])),
                          x.get("time", ""), ""])
    pdfcore.write_xlsx(path, [("Daily Logs", days_rows), ("Manpower", crew),
                              ("Delays", delays),
                              ("Equipment and visitors", other)])
    return path


# ---- the desktop: into Project Center ----------------------------------------------

def to_record(d):
    """The Project Center daily log fields (app/pm/schema.py "daily")."""
    work = d.get("work", "")
    if d.get("notes"):
        work = (work + "\n\nField notes:\n" + d["notes"]).strip()
    voice = [v.get("text") for v in d.get("voice") or [] if v.get("text")]
    if voice:
        work = (work + "\n\nVoice notes:\n" + "\n".join(voice)).strip()
    return {"date": d.get("date", ""),
            "weather": dict(d.get("weather") or {}),
            "manpower": [dict(m) for m in d.get("manpower") or []],
            "work": work,
            "equipment": [dict(e) for e in d.get("equipment") or []],
            "deliveries": [dict(x) for x in d.get("deliveries") or []],
            "visitors": [dict(x) for x in d.get("visitors") or []],
            "safety": d.get("safety", ""),
            "delays": [dict(x) for x in d.get("delays") or []],
            "inspections_note": d.get("inspections_note", ""),
            "status": "Draft",
            "author": d.get("author", "")}


def copy_to_store(doc, store, ids=None, tmpdir=None):
    """Each chosen day into Project Center as a Draft daily log record,
    with its photos attached. A day copied before updates its record while
    that record is still a Draft; a day whose date already has a record in
    Project Center (written there by hand) is skipped and named.
    Returns {"added": [...], "updated": [...], "skipped": [...]}."""
    import os
    import tempfile
    data = read(doc)
    want = set(ids) if ids else None
    have = {r.get("_id"): r for r in store.list("daily")}
    by_date = {}
    for r in have.values():
        by_date.setdefault(r.get("date"), r)
    got = {"added": [], "updated": [], "skipped": []}
    tmp = tmpdir or tempfile.mkdtemp(prefix="qs_daily_")
    for d in sorted(data["days"], key=lambda x: x.get("date", "")):
        if want is not None and d["id"] not in want:
            continue
        rec = to_record(d)
        old = have.get((d.get("copied") or {}).get("rid"))
        if old is None and by_date.get(d.get("date")) is not None:
            r = by_date[d.get("date")]
            got["skipped"].append(f"{d['id']} ({d.get('date')}): Project "
                                  f"Center already has {r.get('_no', '')} "
                                  "for that day")
            continue
        if old is not None and old.get("status") == "Submitted":
            got["skipped"].append(f"{d['id']} ({d.get('date')}): "
                                  f"{old.get('_no', '')} is submitted")
            continue
        photos = []
        for i, p in enumerate(d.get("photos") or []):
            try:
                raw = fieldpins.get_media(doc, p["sha"])
            except Exception:                             # noqa: BLE001
                continue
            ext = ".png" if p.get("mime") == "image/png" else ".jpg"
            name = re.sub(r"[^\w.-]+", "_", os.path.splitext(
                p.get("name") or f"photo{i + 1}")[0])[:60] or "photo"
            fp = os.path.join(tmp, f"{d['date']}_{i + 1:02d}_{name}{ext}")
            with open(fp, "wb") as fh:
                fh.write(raw)
            try:
                photos.append(store.attach(fp, defer=True))
            except Exception:                             # noqa: BLE001
                log.warning("photo not attached", exc_info=True)
        rec["photos"] = photos
        if old is not None:
            rec["_id"] = old["_id"]
            saved = store.save_record("daily", rec)
            got["updated"].append(saved.get("_no", ""))
        else:
            saved = store.save_record("daily", rec)
            got["added"].append(saved.get("_no", ""))
        d["copied"] = {"rid": saved.get("_id"), "no": saved.get("_no", ""),
                       "at": fieldpins._now()}
    write(doc, data)
    return got
