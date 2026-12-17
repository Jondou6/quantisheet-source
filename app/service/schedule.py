"""Dispatch calendar and route planning (Dec 12).

A work order on the dispatch board already has a technician and a day.
This adds the rest of an appointment and the day's drive:

  * a start time ("08:30"), a length in minutes and an arrival window
    the customer is told ("8 - 10 am");
  * where the site is (latitude, longitude), typed, pasted from a map
    link, taken from the tech's phone at the door, or - only when the
    office turns it on - looked up from the address on OpenStreetMap's
    free Nominatim service;
  * a week view (technician x day) for the drag-and-drop calendar;
  * a route for one technician's day: the shortest order the program
    can find from the shop (nearest stop first, then 2-opt swaps), drive
    miles and minutes by straight-line distance times a road factor, and
    a Google Maps link with the stops in that order - free, no key.

Straight-line miles times ROAD_FACTOR are an estimate, never a road
distance; the window says so. Nothing here makes a network call except
geocode(), and that only when the setting service_geocode is on.
"""
import datetime as dt
import math
import re
import urllib.parse

from . import files

ROAD_FACTOR = 1.3            # straight line to road miles, a rule of thumb
DEFAULT_MPH = 30             # town driving
DEFAULT_MINUTES = 60
DAY_START = "08:00"
WINDOW_MIN = 120             # the arrival window a customer is told
MAPS_STOPS = 10              # Google Maps: origin + 9 waypoints + destination


class ScheduleError(ValueError):
    pass


# ---- appointment times ------------------------------------------------------

def hhmm(v, what="Start time", blank_ok=True):
    """'8:30', '08:30', '830', '8:30 pm', '14' -> '08:30' / '20:30'."""
    s = str(v or "").strip().lower().replace(".", "")
    if not s:
        if blank_ok:
            return ""
        raise ScheduleError(f"{what}: type a time such as 8:30.")
    m = re.fullmatch(r"(\d{1,2})(?::?(\d{2}))?\s*(am|pm|a|p)?", s)
    if not m:
        raise ScheduleError(f"{what}: {v!r} isn't a time (8:30, 14:00).")
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap:
        if not 1 <= h <= 12:
            raise ScheduleError(f"{what}: {v!r} isn't a time.")
        h = h % 12 + (12 if ap.startswith("p") else 0)
    if h > 23 or mi > 59:
        raise ScheduleError(f"{what}: {v!r} isn't a time.")
    return f"{h:02d}:{mi:02d}"


def minutes_of(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def at(minutes):
    minutes = max(0, min(int(round(minutes)), 23 * 60 + 59))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def nice(t):
    """'13:30' -> '1:30 pm' (what a customer reads)."""
    if not t:
        return ""
    h, m = (int(x) for x in t.split(":"))
    ap = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {ap}" if m else f"{h12} {ap}"


def window_text(wo):
    """The arrival window a customer is told."""
    w = (wo.get("window") or "").strip()
    if w:
        return w
    if wo.get("start"):
        # a two-hour window from the half hour before (a route's 8:02 is
        # "between 8 and 10 am", never "8:02")
        m = minutes_of(wo["start"]) // 30 * 30
        if m + WINDOW_MIN > 23 * 60 + 30:
            return f"about {nice(wo['start'])}"
        a, b = at(m), at(m + WINDOW_MIN)
        if (m < 720) == (minutes_of(b) < 720):
            return f"between {nice(a)[:-3]} and {nice(b)}"
        return f"between {nice(a)} and {nice(b)}"
    return ""


def set_time(store, wo_id, start="", minutes=None, window=""):
    from . import workorder
    wo = workorder.get(store, wo_id)
    wo["start"] = hhmm(start)
    if minutes not in (None, ""):
        try:
            n = int(str(minutes).strip())
        except ValueError:
            raise ScheduleError("Length: type whole minutes (60).")
        if not 5 <= n <= 24 * 60:
            raise ScheduleError("Length: between 5 minutes and a day.")
        wo["minutes"] = n
    wo["window"] = files.txt(window, 40)
    return wo


def length(wo):
    try:
        return int(wo.get("minutes") or DEFAULT_MINUTES)
    except (TypeError, ValueError):
        return DEFAULT_MINUTES


def _sort_key(wo):
    return (wo.get("start") or "99:99", wo.get("route_stop") or 999,
            wo.get("number") or "")


# ---- where the site is ------------------------------------------------------

_PAIR = re.compile(r"(-?\d{1,3}\.\d+)\s*[, ]\s*(-?\d{1,3}\.\d+)")


def parse_latlon(text):
    """'41.08, -81.51', a Google Maps link (@41.08,-81.51 or ?q=41.08,-81.51)
    or an Apple Maps link (ll=41.08,-81.51) -> (lat, lon); None if blank."""
    s = urllib.parse.unquote(str(text or "")).strip()
    if not s:
        return None
    m = (re.search(r"@(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)", s) or
         re.search(r"[?&](?:q|ll|query|destination|daddr)=(-?\d{1,3}\.\d+),"
                   r"\s*(-?\d{1,3}\.\d+)", s) or _PAIR.search(s))
    if not m:
        raise ScheduleError("Location: paste latitude, longitude "
                            "(41.0814, -81.5190) or a map link.")
    lat, lon = float(m.group(1)), float(m.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ScheduleError("Location: that isn't a place on Earth.")
    return round(lat, 6), round(lon, 6)


def set_location(store, wo_id, text_or_pair, source="typed"):
    from . import workorder
    wo = workorder.get(store, wo_id)
    pair = (text_or_pair if isinstance(text_or_pair, (tuple, list))
            else parse_latlon(text_or_pair))
    if pair is None:
        wo.pop("lat", None)
        wo.pop("lon", None)
        wo.pop("loc_source", None)
        return wo
    lat, lon = float(pair[0]), float(pair[1])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ScheduleError("Location: that isn't a place on Earth.")
    wo["lat"], wo["lon"] = round(lat, 6), round(lon, 6)
    wo["loc_source"] = source
    # the next ticket at this site starts with the same spot
    loc = store.setdefault("locations", {})
    key = _site_key(wo)
    if key:
        loc[key] = [wo["lat"], wo["lon"]]
    return wo


def _site_key(wo):
    a = " ".join(str(wo.get("address") or wo.get("site") or "").lower().split())
    return a[:200]


def has_location(wo):
    return wo.get("lat") not in (None, "") and wo.get("lon") not in (None, "")


def remembered(store, wo):
    """A location kept from an earlier ticket at the same address."""
    got = (store.get("locations") or {}).get(_site_key(wo))
    return tuple(got) if got else None


def fill_known(store):
    """Tickets with no location take the one kept for their address."""
    n = 0
    for wo in store.get("orders", []):
        if not has_location(wo):
            got = remembered(store, wo)
            if got:
                wo["lat"], wo["lon"] = got
                wo["loc_source"] = "remembered"
                n += 1
    return n


def shop():
    """The shop's location (setting service_shop_location), or None."""
    from .. import settings
    try:
        return parse_latlon(settings.get("service_shop_location") or "")
    except ScheduleError:
        return None


def set_shop(text):
    from .. import settings
    pair = parse_latlon(text)
    settings.set("service_shop_location",
                 f"{pair[0]}, {pair[1]}" if pair else "")
    return pair


def geocode_on():
    from .. import settings
    return bool(settings.get("service_geocode", False))


NOMINATIM = "https://nominatim.openstreetmap.org/search"


def geocode(address, fetch=None):
    """(lat, lon) for an address from OpenStreetMap Nominatim - free, no
    key, at most one lookup a second (their rule). Only when the office
    turned it on (service_geocode); the address is sent to OpenStreetMap.
    `fetch(url, headers) -> bytes` is for tests."""
    import json
    import time
    if not geocode_on() and fetch is None:
        raise ScheduleError("Looking up addresses is off. Turn it on in "
                            "the Dispatch Calendar (it sends the address "
                            "to OpenStreetMap).")
    address = files.txt(address, 300)
    if not address:
        raise ScheduleError("Type the site's address first.")
    url = NOMINATIM + "?" + urllib.parse.urlencode(
        {"q": address, "format": "json", "limit": "1"})
    headers = {"User-Agent": "QuantiSheet-service-desk/1.0"}
    if fetch is None:
        from . import net
        wait = _last_lookup[0] + 1.05 - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_lookup[0] = time.monotonic()

        def fetch(u, h):
            return net.fetch(u, headers=h, timeout=15)
    try:
        rows = json.loads(fetch(url, headers) or b"[]")
    except Exception as e:                                # noqa: BLE001
        raise ScheduleError(f"Couldn't look up the address: {e}") from e
    if not rows:
        raise ScheduleError("OpenStreetMap didn't find that address. Paste "
                            "a map link instead.")
    return round(float(rows[0]["lat"]), 6), round(float(rows[0]["lon"]), 6)


_last_lookup = [0.0]


# ---- the week ---------------------------------------------------------------

def monday(day):
    d = dt.date.fromisoformat(files.iso_date(day, "Day", blank_ok=False))
    return d - dt.timedelta(days=d.weekday())


def week_days(day, days=7):
    start = monday(day)
    return [(start + dt.timedelta(days=i)).isoformat() for i in range(days)]


def week(store, day, days=7):
    """{"days": [...], "techs": [...], "cells": {tech: {day: [wo...]}},
    "unassigned": [wo...]} - each cell in start-time order."""
    ds = week_days(day, days)
    techs = list(store.get("techs") or [])
    cells = {t: {d: [] for d in ds} for t in techs}
    unassigned = []
    for wo in store.get("orders", []):
        tech, when = wo.get("tech"), wo.get("scheduled")
        if tech and when in ds:
            if tech not in cells:
                techs.append(tech)
                cells[tech] = {d: [] for d in ds}
            cells[tech][when].append(wo)
        elif wo.get("status") == "open" and (not tech or not when):
            unassigned.append(wo)
    for t in cells:
        for d in ds:
            cells[t][d].sort(key=_sort_key)
    return {"days": ds, "techs": techs, "cells": cells,
            "unassigned": unassigned}


def move(store, wo_id, tech, day, start=None):
    """Drop a ticket on a technician's day (the calendar's drag and drop,
    and its Move button). Empty tech: back to unassigned."""
    from . import dispatch
    wo = dispatch.assign(store, wo_id, tech, day if tech else "")
    if start is not None:
        wo["start"] = hhmm(start)
    if not tech:
        wo["start"] = ""
    wo.pop("route_stop", None)
    return wo


def label(wo):
    t = f"{wo['start']}  " if wo.get("start") else ""
    pin = "" if has_location(wo) else "  (no location)"
    return f"{t}{wo['number']}  {wo['customer']}{pin}"


# ---- the route --------------------------------------------------------------

def miles(a, b):
    """Great-circle miles between two (lat, lon)."""
    r = 3958.8
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((la2 - la1) / 2) ** 2 +
         math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 2 * r * math.asin(min(1.0, math.sqrt(h)))


def _road(a, b):
    return miles(a, b) * ROAD_FACTOR


def _length(order, pts, home, back):
    total, prev = 0.0, home
    for i in order:
        if prev is not None:
            total += _road(prev, pts[i])
        prev = pts[i]
    if back and home is not None and order:
        total += _road(pts[order[-1]], home)
    return total


def best_order(pts, home=None, back=True):
    """Indexes of `pts` in a short driving order: nearest stop first, then
    2-opt swaps until none helps. Exact for a handful of stops is not
    promised; a service day of 4-12 stops comes out right or very near."""
    n = len(pts)
    if n <= 1:
        return list(range(n))
    left = list(range(n))
    order = []
    prev = home
    if prev is None:                       # start from the westernmost stop
        first = min(left, key=lambda i: (pts[i][1], pts[i][0]))
        order.append(first)
        left.remove(first)
        prev = pts[first]
    while left:
        nxt = min(left, key=lambda i: _road(prev, pts[i]))
        order.append(nxt)
        left.remove(nxt)
        prev = pts[nxt]
    improved = True
    best = _length(order, pts, home, back)
    while improved:
        improved = False
        for i in range(0, n - 1):
            for j in range(i + 1, n):
                cand = order[:i] + order[i:j + 1][::-1] + order[j + 1:]
                c = _length(cand, pts, home, back)
                if c + 1e-9 < best:
                    order, best, improved = cand, c, True
    return order


def mph():
    from .. import settings
    try:
        v = float(settings.get("service_drive_mph") or DEFAULT_MPH)
    except (TypeError, ValueError):
        v = DEFAULT_MPH
    return v if 5 <= v <= 80 else DEFAULT_MPH


def plan(store, tech, day, home=None, back=True, keep_fixed=False):
    """The tech's day in driving order.

    Returns {"stops": [{wo, miles, drive_min, arrive}], "unplaced": [wo],
    "miles", "drive_min", "home", "url"}. Tickets without a location are
    left out of the order and listed in unplaced. Times are not changed:
    apply_plan() does that."""
    from . import dispatch
    info = dispatch.board(store, day)
    rows = [w for w in info["by_tech"].get(tech) or []]
    home = shop() if home is None else (tuple(home) if home else None)
    placed = [w for w in rows if has_location(w)]
    unplaced = [w for w in rows if not has_location(w)]
    pts = [(float(w["lat"]), float(w["lon"])) for w in placed]
    order = best_order(pts, home, back)
    speed = mph()
    clock = minutes_of(_day_start(placed))
    prev = home
    stops, total = [], 0.0
    for i in order:
        w = placed[i]
        leg = _road(prev, pts[i]) if prev is not None else 0.0
        drive = leg / speed * 60
        clock += drive
        stops.append({"wo": w, "miles": round(leg, 1),
                      "drive_min": int(round(drive)), "arrive": at(clock)})
        clock += length(w)
        total += leg
        prev = pts[i]
    if back and home is not None and stops:
        total += _road(prev, home)
    return {"stops": stops, "unplaced": unplaced, "miles": round(total, 1),
            "drive_min": int(round(total / speed * 60)), "home": home,
            "url": maps_url([s["wo"] for s in stops], home, back)}


def _day_start(rows):
    from .. import settings
    try:
        start = hhmm(settings.get("service_day_start") or DAY_START)
    except ScheduleError:
        start = DAY_START
    return start


def apply_plan(store, result):
    """Put the planned order and arrival times on the tickets."""
    for n, s in enumerate(result["stops"], start=1):
        s["wo"]["route_stop"] = n
        s["wo"]["start"] = s["arrive"]
    return len(result["stops"])


def maps_url(rows, home=None, back=True):
    """Google Maps directions through the stops in order (free, opens in
    the browser or the Maps app on a phone). Up to 9 stops between start
    and end; a longer day is split across links by the window."""
    pts = [f"{w['lat']},{w['lon']}" for w in rows if has_location(w)]
    if not pts:
        return ""
    origin = f"{home[0]},{home[1]}" if home else pts.pop(0)
    if home and back:
        dest = origin
    else:
        dest = pts.pop() if pts else origin
    pts = pts[:MAPS_STOPS - 1]
    q = {"api": "1", "origin": origin, "destination": dest,
         "travelmode": "driving"}
    if pts:
        q["waypoints"] = "|".join(pts)
    return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(q)


def nav_url(wo):
    """Directions to one site (the tech's Navigate button)."""
    if has_location(wo):
        dest = f"{wo['lat']},{wo['lon']}"
    else:
        dest = wo.get("address") or wo.get("site") or ""
    if not dest:
        return ""
    return ("https://www.google.com/maps/dir/?" +
            urllib.parse.urlencode({"api": "1", "destination": dest}))
