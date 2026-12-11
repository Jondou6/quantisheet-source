"""Labor rates for a state the starter cost book doesn't price yet.

The starter book ships burdened labor rates for a handful of states; a
job anywhere else was priced at the national rates. This adds a state
from public data: the Bureau of Labor Statistics' Occupational Employment
and Wage Statistics (OEWS), the state's median hourly wage for each trade
against the same trade's US median. Each of the book's national rates is
multiplied by that ratio, so the burden and the escalation already in the
national rate carry over:

    state rate = book's national rate x (state median / US median)

A trade the state doesn't publish takes the state's average ratio and is
flagged "estimated"; a ratio far from the state's average (a small
sample) is blended half and half with it and flagged "blended". Materials
and equipment stay at national prices (index 1.00) until you set your own
in Location Factors, and the region says so.

The wages come from the BLS public API (no account, no key, 25 requests a
day); nothing about the job is sent, only the series numbers. Added
states are remembered in the price database and put back when a newer
starter book is installed.

    python -m app.statewages Texas            # show the rates, save nothing
    python -m app.statewages --bake all       # into the shipped starter book
"""
import datetime as _dt
import json
import logging
import urllib.request

from .dmoney import c2 as _c2

log = logging.getLogger(__name__)

API = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
META = "state_wages"
PER_REQUEST = 25
LOW, HIGH = 0.75, 1.30          # a trade's ratio vs the state's average

# the closest OEWS occupation (SOC 2018) for each trade in the book
SOC = {
    "Abatement Worker": "474041", "Apprentice": "473012",
    "Carpenter": "472031", "Cement Finisher": "472051",
    "Drywall Hanger": "472081", "Electrician": "472111",
    "Elevator Constructor": "474021", "Fence Erector": "474031",
    "Floor Layer": "472042", "Glazier": "472121", "HVAC Mechanic": "499021",
    "Helper": "473019", "Insulator": "472131", "Ironworker": "472221",
    "Laborer": "472061", "Landscaper": "373011",
    "Low Voltage Tech": "492098", "Mason": "472021",
    "Mason Tender": "473011", "Millwright": "499044", "Operator": "472073",
    "Painter": "472141", "Paving Operator": "472071",
    "Pile Driver": "472072", "Pipelayer": "472151", "Plumber": "472152",
    "Plumber Helper": "473015", "Project Manager": "119021",
    "Rodman": "472171", "Roofer": "472181", "Sheet Metal Worker": "472211",
    "Sprinkler Fitter": "472152", "Superintendent": "471011",
    "Taper": "472082", "Telecom Tech": "492022", "Tile Setter": "472044",
    "Truck Driver": "533032", "Welder": "514121",
}

FIPS = {
    "Alabama": "01", "Alaska": "02", "Arizona": "04", "Arkansas": "05",
    "California": "06", "Colorado": "08", "Connecticut": "09",
    "Delaware": "10", "District of Columbia": "11", "Florida": "12",
    "Georgia": "13", "Hawaii": "15", "Idaho": "16", "Illinois": "17",
    "Indiana": "18", "Iowa": "19", "Kansas": "20", "Kentucky": "21",
    "Louisiana": "22", "Maine": "23", "Maryland": "24",
    "Massachusetts": "25", "Michigan": "26", "Minnesota": "27",
    "Mississippi": "28", "Missouri": "29", "Montana": "30",
    "Nebraska": "31", "Nevada": "32", "New Hampshire": "33",
    "New Jersey": "34", "New Mexico": "35", "New York": "36",
    "North Carolina": "37", "North Dakota": "38", "Ohio": "39",
    "Oklahoma": "40", "Oregon": "41", "Pennsylvania": "42",
    "Rhode Island": "44", "South Carolina": "45", "South Dakota": "46",
    "Tennessee": "47", "Texas": "48", "Utah": "49", "Vermont": "50",
    "Virginia": "51", "Washington": "53", "West Virginia": "54",
    "Wisconsin": "55", "Wyoming": "56",
}


class WageError(Exception):
    """The wages couldn't be read (said in plain words)."""


def state_name(text):
    """The state's full name from a name or a 2-letter code, or None."""
    from .costbook import US_STATES
    t = str(text or "").strip()
    if t.upper() in US_STATES:
        t = US_STATES[t.upper()]
    for n in FIPS:
        if n.lower() == t.lower():
            return n
    return None


def missing_states(book):
    """The states the book has no labor rates for."""
    have = {r.lower() for r in book.rates}
    return [s for s in sorted(FIPS) if s.lower() not in have]


def series_id(soc, state=None):
    """The OEWS series for an occupation's median hourly wage, all
    industries: a state's, or the US one."""
    if state:
        return f"OEUS{FIPS[state]}00000000000{soc}08"
    return f"OEUN0000000000000{soc}08"


def _post(ids, year=None):
    """One request to the BLS API: {series id: (year, value)} with the
    latest year's figure of each series that has one."""
    from . import policy
    policy.check("rates", API)
    year = year or _dt.date.today().year
    body = {"seriesid": list(ids), "startyear": str(year - 2),
            "endyear": str(year)}
    import sys
    if sys.platform == "emscripten":
        # in the browser (iPhone, iPad, Android): the browser's own request
        import js
        xhr = js.XMLHttpRequest.new()
        xhr.open("POST", API, False)
        xhr.setRequestHeader("Content-Type", "application/json")
        xhr.send(json.dumps(body))
        if int(xhr.status) != 200:
            raise OSError(f"HTTP {xhr.status}")
        return parse(json.loads(str(xhr.responseText)))
    req = urllib.request.Request(
        API, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=45) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return parse(payload)


def parse(payload):
    """{series id: (year, $/hr)} from a BLS API answer."""
    if payload.get("status") != "REQUEST_SUCCEEDED":
        msg = "; ".join(str(m) for m in payload.get("message") or [])
        raise WageError("The Bureau of Labor Statistics didn't answer the "
                        f"request ({payload.get('status')}). {msg}".strip())
    out = {}
    for s in (payload.get("Results") or {}).get("series") or []:
        best = None
        for e in s.get("data") or []:
            try:
                v = float(str(e.get("value", "")).replace(",", ""))
                y = int(e.get("year"))
            except (TypeError, ValueError):
                continue                    # "-": not published
            if v > 0 and (best is None or y > best[0]):
                best = (y, v)
        if best:
            out[s.get("seriesID")] = best
    return out


def fetch(state, post=None):
    """{"year": 2025, "wages": {soc: (state $/hr or None, US $/hr or
    None)}} for the state, from the BLS API (`post` stands in for the
    request in tests)."""
    state = state_name(state)
    if not state:
        raise WageError("Pick one of the 50 states or the District of "
                        "Columbia.")
    post = post or _post
    socs = sorted(set(SOC.values()))
    ids = [series_id(s, state) for s in socs] + [series_id(s) for s in socs]
    got = {}
    try:
        for i in range(0, len(ids), PER_REQUEST):
            got.update(post(ids[i:i + PER_REQUEST]))
    except WageError:
        raise
    except Exception as e:                                # noqa: BLE001
        raise WageError(
            "The wages couldn't be downloaded from the Bureau of Labor "
            f"Statistics ({e}). Check the internet connection and try "
            "again; nothing was changed.") from e
    wages, years = {}, []
    for s in socs:
        a, b = got.get(series_id(s, state)), got.get(series_id(s))
        wages[s] = (a[1] if a else None, b[1] if b else None)
        years += [x[0] for x in (a, b) if x]
    if not any(a and b for a, b in wages.values()):
        raise WageError(f"No wages came back for {state}. Nothing was "
                        "changed.")
    return {"state": state, "year": max(years), "wages": wages}


def ratios(data):
    """({trade: ratio}, average ratio, flags) from fetch()'s answer."""
    wages = data["wages"]
    raw = {}
    for trade, soc in SOC.items():
        a, b = wages.get(soc) or (None, None)
        if a and b:
            raw[trade] = a / b
    if not raw:
        raise WageError("No trade has both a state and a US wage.")
    vals = sorted(raw.values())
    avg = vals[len(vals) // 2] if len(vals) % 2 else \
        (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
    out, flags = {}, []
    for trade in SOC:
        r = raw.get(trade)
        if r is None:
            out[trade] = avg
            flags.append(f"{trade} estimated (not published for the state)")
        elif not LOW <= r / avg <= HIGH:
            out[trade] = (r + avg) / 2
            flags.append(f"{trade} blended (small BLS sample)")
        else:
            out[trade] = r
    return out, avg, flags


def build(book, data):
    """The region for `book` from fetch()'s answer: {"state", "rates":
    {trade: $/hr}, "info": {...}} (nothing saved)."""
    national = book.rates.get("national") or {}
    if not national:
        raise WageError("This cost book has no national labor rates to "
                        "work from. Use the QuantiSheet starter book.")
    rs, avg, flags = ratios(data)
    rates = {t: float(_c2(v * rs.get(t, avg)))
             for t, v in national.items()}
    flags += [f"{t} estimated (state average)" for t in national
              if t not in rs]
    nat = (book.regions.get("national") or {})
    info = {"burden": nat.get("burden"), "flags": flags,
            "materials_index": 1.0, "wage_level_vs_us": round(avg, 3),
            "area_cost_factor_dod": None,
            "added": _dt.date.today().isoformat(),
            "source": (f"BLS OEWS May {data['year']} state median hourly "
                       "wage for each trade vs the US median, times the "
                       "book's national rate. Materials and equipment at "
                       "national prices: set your own in Location "
                       "Factors.")}
    return {"state": data["state"], "rates": rates, "info": info}


def apply(book, region):
    """Put build()'s region into the book (in memory)."""
    st = region["state"]
    book.rates[st] = dict(region["rates"])
    book.regions[st] = dict(region["info"])
    book.index.setdefault(st, float(region["info"].get("materials_index")
                                    or 1.0))
    return book


def _is_stock(book):
    """True when the book in the database is the shipped one, unedited."""
    from . import pricedb
    marks = pricedb.meta("shipped") or {}
    cur = pricedb.load_book(book.name)
    if cur is None or not isinstance(marks, dict):
        return None
    h = pricedb.content_hash(cur)
    return next((n for n, m in marks.items()
                 if isinstance(m, dict) and m.get("hash") == h), None)


def add_state(book, state, post=None):
    """Download the state's wages, add the region to the book and save
    it. Returns the region (see build)."""
    from . import costbook, pricedb
    region = build(book, fetch(state, post=post))
    stock = _is_stock(book) if str(book.path or "").startswith("db:") \
        else None
    apply(book, region)
    costbook.save(book, note=f"Labor rates for {region['state']} (BLS)")
    kept = pricedb.meta(META) or {}
    if not isinstance(kept, dict):
        kept = {}
    kept.setdefault(book.name, {})[region["state"]] = dict(
        region, national=dict(book.rates.get("national") or {}))
    pricedb.set_meta(META, kept)
    if stock:
        # still the shipped book as far as updates go: a newer starter
        # book replaces it, and reapply() puts the added states back
        marks = pricedb.meta("shipped") or {}
        marks[stock]["hash"] = pricedb.content_hash(
            pricedb.load_book(book.name))
        pricedb.set_meta("shipped", marks)
    return region


def reapply():
    """Put remembered states back into books that lost them (a newer
    starter book was installed). Returns [(book, state)]."""
    from . import costbook, pricedb
    kept = pricedb.meta(META) or {}
    done = []
    if not isinstance(kept, dict):
        return done
    marks = pricedb.meta("shipped") or {}
    for name, states in kept.items():
        book = costbook.find(name)
        if book is None or not isinstance(states, dict):
            continue
        lost = [r for s, r in states.items() if s not in book.rates]
        if not lost:
            continue
        stock = _is_stock(book)
        national = book.rates.get("national") or {}
        for r in lost:
            old = r.get("rates") or {}
            # the new book's national rates may have moved: keep each
            # trade's state-to-national ratio, not the old dollars
            base = r.get("national") or {}
            if base:
                r = dict(r, rates={t: float(_c2(national.get(t, base[t]) *
                                                old[t] / base[t]))
                                   for t in old if base.get(t)})
            apply(book, r)
            done.append((name, r["state"]))
        costbook.save(book, note="Added states kept")
        if stock and isinstance(marks, dict):
            marks[stock]["hash"] = pricedb.content_hash(
                pricedb.load_book(name))
            pricedb.set_meta("shipped", marks)
    return done


def summary(region):
    """A few plain lines about an added region."""
    r, info = region["rates"], region["info"]
    show = [t for t in ("Carpenter", "Laborer", "Electrician", "Plumber",
                        "Operator", "Mason") if t in r]
    lines = [f"{region['state']}: {len(r)} trades, wages "
             f"{info['wage_level_vs_us'] * 100:.0f}% of the US level.",
             "Burdened $/hr: " + ", ".join(f"{t} ${_c2(r[t]):,.2f}"
                                           for t in show) + "."]
    n = len(info.get("flags") or [])
    if n:
        lines.append(f"{n} trade(s) had no solid state figure and were "
                     "estimated from the state's average.")
    lines.append("Materials and equipment stay at national prices. "
                 "Check the rates against what you pay before bidding.")
    return "\n".join(lines)


def main(argv=None):
    import argparse
    import os
    import sys
    from . import costbook
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("state", nargs="*", help="state name or code, or all")
    ap.add_argument("--bake", action="store_true",
                    help="write into the shipped starter book file")
    a = ap.parse_args(argv)
    names = sorted(n for n in os.listdir(costbook.SHIPPED)
                   if n.startswith(costbook.STARTER) and n.endswith(".json"))
    path = os.path.join(costbook.SHIPPED, names[-1])
    book = costbook.load(path)
    states = missing_states(book) if a.state == ["all"] else \
        [state_name(s) or s for s in a.state]
    for st in states:
        try:
            region = build(book, fetch(st))
        except WageError as e:
            print(f"{st}: {e}", file=sys.stderr)
            continue
        print(summary(region))
        if a.bake:
            apply(book, region)
    if a.bake:
        costbook.save(book, path=path)
        print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
