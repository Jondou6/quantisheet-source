"""The Regional Cost Database (Dec 12, Jon: close STACK's cost-database
gap with free public data, user-editable and updatable).

What ships (app/data/regional_costs.json, made by
tools/build_regional_costs.py from data/regional_sources/):

* every state and DC: a materials factor (BEA Regional Price Parities,
  goods, 2025), a labor factor (BLS OEWS May 2025: the state's median
  wage against the US median, the middle of 17 construction occupations)
  and each trade's own wage ratio;
* 365 metro areas: BEA's goods index for the metro (materials and
  equipment) and its state's labor factor.

Factors are against national = 1.00, the level the starter cost book's
national prices are written at. The starter book prices labor in every
state from the same wages (its added states are baked by the build tool),
and the Location Factors table shows every state and metro as starter
rows you can override - your edits win and are logged (locfactors.py).

Updating: Check for Update downloads a newer database from
quantisheet.com (setting "regional_costs_url"; nothing about the job is
sent), shows what changed and installs it only when you say so. An update
file can also be imported by hand (an office with no internet, or IT
handing one out). The installed copy lives in the data folder
(regional_costs.json) and is used only while it is newer than the one that
shipped with the program.

Pure Python, no Qt (it runs in the browser too).
"""
import csv
import datetime as _dt
import json
import logging
import os
import re

log = logging.getLogger(__name__)

FILE = "regional_costs.json"
SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                       FILE)
URL = "https://quantisheet.com/data/regional-costs.json"
FORMAT = 1
KINDS = ("materials", "labor", "equipment")
LOW, HIGH = 0.3, 3.0            # a factor outside this is a broken file
_CACHE = {}


class RegionalError(ValueError):
    pass


def _settings():
    from . import settings
    return settings


def installed_path():
    return os.path.join(_settings().DIR, FILE)


def _ver(v):
    """'2026.12.1' -> (2026, 12, 1) for comparing; junk sorts first."""
    out = []
    for p in str(v or "").split("."):
        try:
            out.append(int(p))
        except ValueError:
            out.append(-1)
    return tuple(out) or (-1,)


def _read(path):
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    hit = _CACHE.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        with open(path, encoding="utf-8") as f:
            data = validate(json.load(f))
    except (OSError, ValueError) as e:
        log.warning("regional cost database %s unreadable: %s", path, e)
        return None
    _CACHE[path] = (mtime, data)
    return data


def shipped():
    return _read(SHIPPED)


def load():
    """The database in use: an installed update when it is newer than the
    shipped one, else the shipped one ({} when neither can be read)."""
    a, b = shipped(), _read(installed_path())
    if b and (not a or _ver(b.get("version")) > _ver(a.get("version"))):
        return b
    return a or {}


def version():
    return str(load().get("version") or "")


def _factor(v, what):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise RegionalError(f"{what} isn't a number: {v!r}") from None
    if not LOW <= f <= HIGH:
        raise RegionalError(f"{what} is out of range: {f}")
    return round(f, 4)


def validate(data):
    """The database with every factor checked; RegionalError if it isn't
    one (a wrong file, a broken download)."""
    if not isinstance(data, dict) or data.get("format") != FORMAT or \
            not isinstance(data.get("states"), dict):
        raise RegionalError("This isn't a QuantiSheet regional cost "
                            "database file.")
    if not str(data.get("version") or "").strip():
        raise RegionalError("The file has no version.")
    states = {}
    for name, s in data["states"].items():
        if not isinstance(s, dict):
            raise RegionalError(f"{name}: not a region")
        row = {k: _factor(s.get(k), f"{name} {k}") for k in KINDS}
        row["abbr"] = str(s.get("abbr") or "")[:2].upper()
        trades = s.get("trades") or {}
        if not isinstance(trades, dict):
            raise RegionalError(f"{name}: trades")
        row["trades"] = {str(t): _factor(v, f"{name} {t}")
                         for t, v in trades.items()}
        row["flags"] = [str(x) for x in s.get("flags") or []][:60]
        states[str(name)] = row
    metros = []
    for m in data.get("metros") or []:
        if not isinstance(m, dict) or not m.get("name"):
            raise RegionalError("A metro area has no name.")
        row = {k: _factor(m.get(k), f"{m['name']} {k}") for k in KINDS}
        row["name"] = str(m["name"])[:120]
        row["states"] = [str(x)[:2].upper() for x in m.get("states") or []]
        row["cities"] = [str(x)[:60] for x in m.get("cities") or []]
        metros.append(row)
    out = dict(data)
    out["states"], out["metros"] = states, metros
    return out


# ---- reading it ----------------------------------------------------------------

def metro_parts(name):
    """'Albany-Schenectady-Troy, NY' -> (['Albany', 'Schenectady', 'Troy'],
    ['NY'])."""
    head, _c, tail = str(name).rpartition(",")
    if not head:
        head, tail = str(name), ""
    cities = [c.strip() for c in re.split(r"[-/]+", head) if c.strip()]
    states = [s.strip() for s in tail.split("-") if s.strip()]
    return cities, states


def states(data=None):
    return dict((data or load()).get("states") or {})


def metros(data=None):
    return list((data or load()).get("metros") or [])


def sources(data=None):
    return dict((data or load()).get("sources") or {})


def state(name, data=None):
    from .statewages import state_name
    st = state_name(name)
    return states(data).get(st) if st else None


def search(text, data=None):
    """Regions whose name, city or state matches `text`: [{"region",
    "kind" ("state" or "metro"), "state", materials, labor, equipment}],
    states first. Blank text: everything."""
    from .costbook import US_STATES
    data = data or load()
    t = " ".join(str(text or "").lower().split())
    out = []
    for name, s in sorted(states(data).items()):
        if not t or t in name.lower() or t == s["abbr"].lower():
            out.append(dict({k: s[k] for k in KINDS}, region=name,
                            kind="state", state=s["abbr"]))
    for m in metros(data):
        names = [US_STATES.get(a, "").lower() for a in m["states"]]
        if not t or t in m["name"].lower() or \
                any(t == a.lower() for a in m["states"]) or \
                any(t and t == n for n in names):
            out.append(dict({k: m[k] for k in KINDS}, region=m["name"],
                            kind="metro",
                            state=m["states"][0] if m["states"] else ""))
    return out


def location_rows(data=None):
    """The metro areas as Location Factors starter rows (the states come
    from the starter cost book's own regions)."""
    data = data or load()
    if not data:
        return []
    ver = data.get("version", "")
    out = []
    for m in metros(data):
        st = m["states"][0] if m["states"] else ""
        out.append({"region": m["name"], "state": st,
                    "cities": ", ".join(m["cities"]), "zips": "",
                    "materials": m["materials"], "labor": m["labor"],
                    "equipment": m["equipment"],
                    "source": (f"QuantiSheet Regional Cost Database {ver}: "
                               "materials and equipment = BEA Regional "
                               "Price Parities, goods, 2025 for the metro "
                               "area; labor = the state's wage level vs "
                               "the US (BLS OEWS May 2025)"),
                    "origin": "starter"})
    return out


def _shipped_starter():
    """The starter book as shipped (before the price database has it)."""
    import glob
    import json as _json
    from . import costbook
    for p in sorted(glob.glob(os.path.join(os.path.dirname(SHIPPED),
                                           "costbooks", "QuantiSheet Starter*.json")),
                    reverse=True):
        try:
            with open(p, encoding="utf-8") as f:
                return costbook.Book(_json.load(f), path=p)
        except Exception:                                 # noqa: BLE001
            continue
    return None


def trade_rates(region, book=None):
    """{trade: burdened $/hr} for a state from the default cost book (the
    starter book prices every state); {} when it has none."""
    from . import costbook
    from .statewages import state_name
    if book is None:
        d = _settings().get("default_costbook") or {}
        try:
            book = costbook.find(d.get("name")) if d.get("name") else None
        except Exception:                                 # noqa: BLE001
            book = None
        if book is None:
            name = next((b for b in costbook.list_books()
                         if b.startswith(costbook.STARTER)), None)
            book = costbook.find(name) if name else None
    if book is None:
        book = _shipped_starter()
    if book is None:
        return {}
    st = state_name(region) or region
    return dict(book.rates.get(st) or {})


# ---- updating ------------------------------------------------------------------

def compare(old, new):
    """What an update changes: {"version": (old, new), "states": [(name,
    kind, old, new)], "metros_added": [...], "metros_removed": [...],
    "metros_changed": n}."""
    old, new = old or {}, new or {}
    ch = []
    os_, ns = states(old), states(new)
    for name in sorted(set(os_) | set(ns)):
        a, b = os_.get(name) or {}, ns.get(name) or {}
        for k in KINDS:
            if a.get(k) != b.get(k):
                ch.append((name, k, a.get(k), b.get(k)))
    om = {m["name"]: m for m in metros(old)}
    nm = {m["name"]: m for m in metros(new)}
    changed = sum(1 for n in set(om) & set(nm)
                  if any(om[n][k] != nm[n][k] for k in KINDS))
    return {"version": (old.get("version"), new.get("version")),
            "states": ch, "metros_added": sorted(set(nm) - set(om)),
            "metros_removed": sorted(set(om) - set(nm)),
            "metros_changed": changed}


def describe(diff):
    a, b = diff["version"]
    lines = [f"Version {a or '(none)'} -> {b}."]
    if diff["states"]:
        st = sorted({x[0] for x in diff["states"]})
        lines.append(f"{len(st)} state(s) with new factors: " +
                     ", ".join(st[:8]) + (" ..." if len(st) > 8 else "") +
                     ".")
    if diff["metros_added"]:
        lines.append(f"{len(diff['metros_added'])} metro area(s) added.")
    if diff["metros_removed"]:
        lines.append(f"{len(diff['metros_removed'])} metro area(s) "
                     "removed.")
    if diff["metros_changed"]:
        lines.append(f"{diff['metros_changed']} metro area(s) with new "
                     "factors.")
    if len(lines) == 1:
        lines.append("Nothing in it is different.")
    lines.append("Factors you typed yourself in Location Factors are kept.")
    return "\n".join(lines)


def _get(url):
    import sys
    if sys.platform == "emscripten":
        import js                   # the browser's own request (web build)
        xhr = js.XMLHttpRequest.new()
        xhr.open("GET", url, False)
        xhr.send()
        if int(xhr.status) != 200:
            raise OSError(f"HTTP {xhr.status}")
        return str(xhr.responseText)
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "QuantiSheet"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(5 * 1024 * 1024).decode("utf-8")


def check_update(get=None):
    """Download the published database: (data, diff, newer). Nothing is
    installed. `get` stands in for the download in tests."""
    from . import policy
    url = str(_settings().get("regional_costs_url") or URL)
    policy.check("rates", url)
    try:
        data = validate(json.loads((get or _get)(url)))
    except RegionalError:
        raise
    except Exception as e:                                # noqa: BLE001
        raise RegionalError(
            f"The update couldn't be downloaded ({e}). Check the internet "
            "connection and try again; nothing was changed.") from e
    cur = load()
    newer = _ver(data.get("version")) > _ver(cur.get("version"))
    return data, compare(cur, data), newer


def read_file(path):
    """An update file picked by hand (validated, not installed)."""
    try:
        with open(path, encoding="utf-8") as f:
            return validate(json.load(f))
    except RegionalError:
        raise
    except (OSError, ValueError) as e:
        raise RegionalError(f"The file couldn't be read: {e}") from e


def install(data):
    """Keep `data` as this computer's database (when it is newer than the
    shipped one it is used from now on). Returns the path."""
    data = validate(data)
    p = installed_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    data = dict(data, installed=_dt.datetime.now().isoformat(
        timespec="seconds"))
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, p)
    _CACHE.pop(p, None)
    try:
        from . import locfactors
        locfactors._STARTER.clear()
    except Exception:                                     # noqa: BLE001
        pass
    return p


# ---- spreadsheet out -----------------------------------------------------------

def export_csv(path, data=None):
    """Every state and metro with its factors (and each state's trade
    wage ratios) as a CSV anyone can open in Excel."""
    data = data or load()
    trades = sorted({t for s in states(data).values() for t in s["trades"]})
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Region", "Kind", "State", "Cities", "Materials",
                    "Labor", "Equipment"] + [f"{t} wage vs US"
                                             for t in trades])
        for name, s in sorted(states(data).items()):
            w.writerow([name, "state", s["abbr"], ""] +
                       [s[k] for k in KINDS] +
                       [s["trades"].get(t, "") for t in trades])
        for m in metros(data):
            w.writerow([m["name"], "metro", "-".join(m["states"]),
                        ", ".join(m["cities"])] + [m[k] for k in KINDS])
    return path
