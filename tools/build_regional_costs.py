"""Build the Regional Cost Database and bake its states into the starter
cost book:

    python tools/build_regional_costs.py

Reads data/regional_sources/*.csv (see SOURCES.md there), writes
app/data/regional_costs.json, and adds every state the starter book
doesn't price yet to app/data/costbooks/QuantiSheet Starter 2026.json -
labor through app/statewages.py's own method (the book's national rate x
the state's median wage / the US median, per trade), materials and
equipment from BEA's goods index. States already in the book are left
exactly as they are (estimates priced from them don't move)."""
import csv
import datetime as _dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import costbook, regionaldb, statewages  # noqa: E402

VERSION = "2026.12.1"
SRC = os.path.join(ROOT, "data", "regional_sources")
BOOK = os.path.join(costbook.SHIPPED, "QuantiSheet Starter 2026.json")
BOOK_VERSION = "2026.5"
YEAR = 2025


def _csv(name):
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def wages():
    """{state: {"year", "state", "wages": {soc: (state, US)}}} in
    statewages.fetch()'s shape."""
    us, by = {}, {}
    for r in _csv("oews_may2025_state_median_hourly.csv"):
        v = float(r["median_hourly"])
        if r["area"] == "United States":
            us[r["soc"]] = v
        else:
            by.setdefault(r["area"], {})[r["soc"]] = v
    socs = sorted(set(statewages.SOC.values()))
    out = {}
    for st in statewages.FIPS:
        got = by.get(st, {})
        out[st] = {"state": st, "year": YEAR,
                   "wages": {s: (got.get(s), us.get(s)) for s in socs}}
    return out


def build():
    goods = {r["state"]: float(r["rpp_goods"]) / 100
             for r in _csv("bea_rpp_goods_2025_state.csv")}
    w = wages()
    abbr = {v: k for k, v in costbook.US_STATES.items()}
    states = {}
    for st in sorted(statewages.FIPS):
        rs, avg, flags = statewages.ratios(w[st])
        g = round(goods[st], 4)
        states[st] = {"abbr": abbr[st], "materials": g,
                      "labor": round(avg, 4), "equipment": g,
                      "trades": {t: round(v, 4) for t, v in sorted(
                          rs.items())},
                      "flags": flags}
    metros = []
    for r in _csv("bea_rpp_goods_2025_metro.csv"):
        cities, sts = regionaldb.metro_parts(r["metro"])
        first = costbook.US_STATES.get(sts[0]) if sts else None
        lab = states[first]["labor"] if first in states else 1.0
        g = round(float(r["rpp_goods"]) / 100, 4)
        metros.append({"name": r["metro"], "states": sts, "cities": cities,
                       "materials": g, "labor": lab, "equipment": g})
    data = {
        "format": regionaldb.FORMAT,
        "name": "QuantiSheet Regional Cost Database",
        "version": VERSION,
        "published": _dt.date.today().isoformat(),
        "national": {"materials": 1.0, "labor": 1.0, "equipment": 1.0},
        "sources": {
            "materials": "U.S. Bureau of Economic Analysis, Regional Price "
                         "Parities, goods, 2025 (released Dec 2026), "
                         "states and metro areas, US = 1.00 "
                         "(fred.stlouisfed.org series {ST}RPPGOOD)",
            "equipment": "Same as materials (BEA goods index)",
            "labor": "U.S. Bureau of Labor Statistics, Occupational "
                     "Employment and Wage Statistics, May 2025: each "
                     "state's median hourly wage for 17 construction "
                     "occupations against the US median; the state's "
                     "labor factor is the middle ratio. A metro area "
                     "takes its state's labor factor.",
            "note": "Free public data. Bare cost factors against "
                    "national = 1.00; no licensed cost guide data.",
        },
        "states": states,
        "metros": metros,
    }
    regionaldb.validate(data)
    out = regionaldb.SHIPPED
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    print(f"{out}: {len(states)} states, {len(metros)} metro areas")
    return data, w, goods


def bake(w, goods):
    with open(BOOK, encoding="utf-8") as f:
        raw = json.load(f)
    book = costbook.Book(raw)
    added = []
    for st in statewages.missing_states(book):
        region = statewages.build(book, w[st])
        info = dict(region["info"])
        info.pop("added", None)
        g = round(goods[st], 4)
        info["materials_index"] = g
        info["source"] = (
            f"Labor: BLS OEWS May {YEAR} state median hourly wage for "
            "each trade vs the US median, times the book's national rate "
            "(a trade without a state figure takes the state's middle "
            "ratio). Materials and equipment: BEA Regional Price Parities, "
            f"goods, {YEAR} ({g:.4f}).")
        raw.setdefault("rates", {})[st] = region["rates"]
        raw.setdefault("regions", {})[st] = info
        raw.setdefault("index", {})[st] = g
        added.append(st)
    if added:
        raw["index"] = dict(sorted(raw["index"].items(),
                                   key=lambda kv: (kv[0] == "national",
                                                   kv[0])))
        raw["rates"] = dict(sorted(raw["rates"].items()))
        raw["regions"] = dict(sorted(raw["regions"].items()))
        raw["version"] = BOOK_VERSION
        note = (f"\n{BOOK_VERSION}: every state and DC priced "
                f"({len(added)} added): labor from BLS OEWS May {YEAR} "
                "state wages vs the US for each trade, times the national "
                "rates; materials and equipment from BEA Regional Price "
                f"Parities, goods, {YEAR}. The first 8 states are "
                "unchanged.")
        if note.strip() not in raw.get("notes", ""):
            raw["notes"] = raw.get("notes", "") + note
        with open(BOOK, "w", encoding="utf-8") as f:
            f.write(json.dumps(raw, indent=1))
    print(f"{BOOK}: added {len(added)} states")
    return added


if __name__ == "__main__":
    _data, _w, _g = build()
    bake(_w, _g)
