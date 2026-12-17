"""The technician's day (Dec 12).

What a tech does from the truck, on a phone (the web app on iPhone or
Android) or on a laptop:

  * sees the day's stops in route order, with directions to each;
  * clocks in on arrival and out on leaving. On a phone the clock-in
    carries where the phone was (GPS, with its accuracy); a punch far
    from the site is flagged for the office, never refused. Clocking out
    puts the hours on the work order as time;
  * fills the maintenance checklist and the notes.

The office and the truck keep their own files (QuantiSheet is local-first).
They meet through two small files that go by email, text, AirDrop or a
shared cloud folder:

  office  "Send day to tech"     ->  <tech> <day>.qsday   (the stops)
  truck   "Send back to office"  ->  <tech> <day>.qsdone  (punches,
                                      hours, checklists, notes, spots)

Bringing either file in twice changes nothing the second time. No network
calls here.
"""
import datetime as dt
import json
from decimal import ROUND_HALF_UP, Decimal

from . import files, schedule

PACK_KIND = "qs_tech_day"
DONE_KIND = "qs_tech_done"
AWAY_MILES = 0.25            # a punch farther than this from the site is flagged
GOOD_FIX_M = 150             # a fix this good may set a site's location


class TechDayError(ValueError):
    pass


def _now(now=None):
    return (now or dt.datetime.now()).replace(microsecond=0)


def stops(store, tech, day):
    """The tech's tickets that day, in route order (then start time)."""
    from . import dispatch
    info = dispatch.board(store, day)
    rows = list(info["by_tech"].get(tech) or [])
    rows.sort(key=lambda w: (w.get("route_stop") or 999,
                             w.get("start") or "99:99", w.get("number")))
    return rows


def state(wo, tech):
    """'not started', 'on site' (clocked in) or 'done' (clocked out)."""
    punches = [p for p in wo.get("clock") or [] if p.get("tech") == tech]
    if not punches:
        return "not started"
    return "on site" if not punches[-1].get("out") else "done"


def _gps(gps):
    """{'lat', 'lon', 'acc'} from the phone, checked; None without one."""
    if not gps:
        return None
    try:
        lat, lon = float(gps["lat"]), float(gps["lon"])
        acc = float(gps.get("acc") or 0)
    except (KeyError, TypeError, ValueError):
        raise TechDayError("The phone's location didn't come through.")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise TechDayError("The phone's location didn't come through.")
    return {"lat": round(lat, 6), "lon": round(lon, 6),
            "acc": int(round(max(acc, 0)))}


def _away(wo, gps):
    if not gps or not schedule.has_location(wo):
        return None
    d = schedule.miles((gps["lat"], gps["lon"]),
                       (float(wo["lat"]), float(wo["lon"])))
    return float(Decimal(str(d)).quantize(Decimal("0.01"),
                                          rounding=ROUND_HALF_UP))


def clock_in(store, wo_id, tech, gps=None, now=None):
    from . import workorder
    wo = workorder.get(store, wo_id)
    if wo["status"] != "open":
        raise TechDayError(f"{wo['number']} is closed.")
    tech = files.txt(tech)
    if not tech:
        raise TechDayError("Pick who you are first.")
    if state(wo, tech) == "on site":
        raise TechDayError(f"You're already clocked in on {wo['number']}.")
    for other in store["orders"]:
        if other is not wo and state(other, tech) == "on site":
            raise TechDayError(f"Clock out of {other['number']} first.")
    g = _gps(gps)
    punch = {"id": files.new_id(), "tech": tech,
             "in": _now(now).isoformat(), "out": "", "in_gps": g,
             "out_gps": None}
    away = _away(wo, g)
    if away is not None:
        punch["in_miles"] = away
        if away > AWAY_MILES:
            punch["flag"] = f"Clocked in {away} mi from the site."
    elif g and g["acc"] <= GOOD_FIX_M and not schedule.has_location(wo):
        # the tech is standing at the site: the route planner learns it
        schedule.set_location(store, wo_id, (g["lat"], g["lon"]),
                              source="tech at the door")
    wo.setdefault("clock", []).append(punch)
    return punch


def clock_out(store, wo_id, tech, gps=None, now=None, note=""):
    """Close the open punch and put its hours on the work order."""
    from . import workorder
    wo = workorder.get(store, wo_id)
    tech = files.txt(tech)
    open_ = [p for p in wo.get("clock") or []
             if p.get("tech") == tech and not p.get("out")]
    if not open_:
        raise TechDayError("You aren't clocked in on this ticket.")
    p = open_[-1]
    end = _now(now)
    start = dt.datetime.fromisoformat(p["in"])
    if end < start:
        raise TechDayError("The phone's clock is behind the clock-in time.")
    p["out"] = end.isoformat()
    p["out_gps"] = _gps(gps)
    away = _away(wo, p["out_gps"])
    if away is not None and away > AWAY_MILES and not p.get("flag"):
        p["flag"] = f"Clocked out {away} mi from the site."
    # hours to the hundredth, half up (Decimal: no float rounding)
    hours = (Decimal(int((end - start).total_seconds())) / 3600).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    if hours > 0 and wo["status"] == "open":
        row = workorder.add_time(store, wo_id, tech, format(hours, "f"),
                                 when=start.date(),
                                 note=files.txt(note, 300) or "Clocked on site")
        p["time_id"] = row["id"]
    p["hours"] = format(hours, "f")
    return p


def set_notes(store, wo_id, notes):
    from . import workorder
    return workorder.set_notes(store, wo_id, notes)


def flags(store, since="", until=""):
    """Punches the office should look at (far from the site)."""
    out = []
    for wo in store.get("orders", []):
        for p in wo.get("clock") or []:
            d = (p.get("in") or "")[:10]
            if p.get("flag") and (not since or d >= since) and \
                    (not until or d <= until):
                out.append({"number": wo["number"], "customer": wo["customer"],
                            "tech": p["tech"], "when": p["in"],
                            "flag": p["flag"]})
    return out


# ---- the office -> truck file -----------------------------------------------

def pack(store, tech, day, comp_name="", tpls=None):
    """The day's stops for one tech, as a .qsday file's contents."""
    from . import checklists
    rows = stops(store, tech, day)
    if not rows:
        raise TechDayError(f"Nothing is scheduled for {tech} on {day}.")
    return {"kind": PACK_KIND, "version": 1, "tech": tech, "day": day,
            "made": _now().isoformat(), "company": comp_name,
            "orders": [json.loads(json.dumps(w)) for w in rows],
            "templates": tpls if tpls is not None else checklists.templates()}


PROGRESS = ("clock", "time", "parts", "parts_recorded", "photos", "notes")


def take_pack(store, data):
    """Bring the office's .qsday into this device's work orders. A ticket
    already here keeps the tech's progress on it (punches, time, notes)."""
    if not isinstance(data, dict) or data.get("kind") != PACK_KIND:
        raise TechDayError("That isn't a day file from the office.")
    have = {w["id"]: w for w in store["orders"]}
    added = updated = 0
    for wo in data.get("orders") or []:
        if not isinstance(wo, dict) or not wo.get("id"):
            continue
        mine = have.get(wo["id"])
        if mine is None:
            wo = dict(wo)
            wo.setdefault("clock", [])
            store["orders"].append(wo)
            added += 1
            continue
        keep = {k: mine.get(k) for k in PROGRESS if mine.get(k)}
        mine.update(wo)
        mine.update(keep)
        updated += 1
    tech = files.txt(data.get("tech"))
    if tech and tech not in store["techs"]:
        store["techs"].append(tech)
    store["my_tech"] = tech or store.get("my_tech", "")
    return {"tech": tech, "day": data.get("day", ""), "added": added,
            "updated": updated}


# ---- the truck -> office file -----------------------------------------------

def results(store, cl_store, tech, day):
    """What the tech did that day, as a .qsdone file's contents."""
    from . import checklists
    out = []
    for wo in stops(store, tech, day):
        out.append({
            "id": wo["id"], "number": wo["number"],
            "clock": [p for p in wo.get("clock") or []
                      if p.get("tech") == tech],
            "time": [t for t in wo.get("time") or []
                     if t.get("tech") == tech],
            "notes": wo.get("notes") or "",
            "parts": wo.get("parts") or [],
            "parts_recorded": bool(wo.get("parts_recorded")),
            "lat": wo.get("lat"), "lon": wo.get("lon"),
            "loc_source": wo.get("loc_source", ""),
            "checklists": checklists.for_work_order(cl_store, wo["id"])})
    if not any(o["clock"] or o["time"] or o["checklists"] or o["notes"]
               for o in out):
        raise TechDayError("Nothing was done on that day's tickets yet.")
    return {"kind": DONE_KIND, "version": 1, "tech": tech, "day": day,
            "made": _now().isoformat(), "orders": out}


def take_results(store, cl_store, data):
    """Bring a tech's .qsdone into the office's work orders. Only what
    isn't there yet comes in; a closed ticket is left alone and named."""
    if not isinstance(data, dict) or data.get("kind") != DONE_KIND:
        raise TechDayError("That isn't a file a tech sent back.")
    have = {w["id"]: w for w in store["orders"]}
    got = {"punches": 0, "hours": 0, "checklists": 0, "notes": 0,
           "places": 0, "closed": [], "missing": [], "flags": []}
    for o in data.get("orders") or []:
        wo = have.get(o.get("id"))
        if wo is None:
            got["missing"].append(o.get("number") or "?")
            continue
        if wo["status"] != "open":
            got["closed"].append(wo["number"])
            continue
        ids = {p.get("id") for p in wo.get("clock") or []}
        for p in o.get("clock") or []:
            if p.get("id") and p["id"] not in ids:
                wo.setdefault("clock", []).append(p)
                got["punches"] += 1
                if p.get("flag"):
                    got["flags"].append(f"{wo['number']}: {p['flag']}")
        tids = {t.get("id") for t in wo.get("time") or []}
        for t in o.get("time") or []:
            if t.get("id") and t["id"] not in tids:
                wo["time"].append(t)
                got["hours"] += 1
        if o.get("parts") and not wo.get("parts"):
            wo["parts"] = o["parts"]
        if o.get("parts_recorded"):
            wo["parts_recorded"] = True
        n = (o.get("notes") or "").strip()
        if n and n not in (wo.get("notes") or ""):
            wo["notes"] = ((wo.get("notes") or "").rstrip() + "\n" + n
                           if wo.get("notes") else n)[:4000]
            got["notes"] += 1
        if o.get("lat") not in (None, "") and not schedule.has_location(wo):
            schedule.set_location(store, wo["id"], (o["lat"], o["lon"]),
                                  source=o.get("loc_source") or "tech")
            got["places"] += 1
        cids = {c.get("id") for c in cl_store["done"]}
        for c in o.get("checklists") or []:
            if c.get("id") and c["id"] not in cids:
                cl_store["done"].append(c)
                got["checklists"] += 1
    return got


def write(data, path):
    """A .qsday / .qsdone file (plain JSON), written whole or not at all."""
    import os
    path = os.path.abspath(os.path.expanduser(str(path)))
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(files.plain(data), f, indent=1)
    os.replace(tmp, path)
    return path


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise TechDayError(f"Can't read that file: {e}") from e


def file_name(tech, day, done=False):
    safe = "".join(c for c in tech if c.isalnum() or c in " -_").strip()
    return f"{safe or 'Tech'} {day}.{'qsdone' if done else 'qsday'}"
