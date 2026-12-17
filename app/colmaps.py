"""Saved column mappings for spreadsheet imports (Dec 16, gap release
phase 2): map a price list's or cost data export's columns once, Save
Mapping, and the next file with the same columns comes in mapped.

A mapping is kept by the columns' header words, not their positions, so a
file whose columns moved, or that has extra columns, still matches:

    {"kind": "priceimport", "name": "Distributor quote sheet",
     "columns": {"code": "Item #", "desc": "Description", ...},
     "head": ["Item #", "Description", ...], "saved": "2026-12-16"}

They live in the settings file (key "column_mappings"), per import kind
("priceimport", "supplier_prices", ...). No prices are kept here, only
header words. Pure Python: the same on the desktop and in the web build.
"""
import datetime as _dt

from . import settings

KEY = "column_mappings"
MAX_PER_KIND = 40


def _norm(h):
    return " ".join(str(h or "").strip().lower().split())


def _all():
    data = settings.get(KEY) or {}
    return data if isinstance(data, dict) else {}


def saved(kind):
    """The saved mappings of one kind, newest first."""
    rows = [m for m in _all().get(kind) or [] if isinstance(m, dict)]
    return sorted(rows, key=lambda m: m.get("saved", ""), reverse=True)


def to_columns(head, mapping):
    """{field: header words} from {field: column index}."""
    out = {}
    for f, i in (mapping or {}).items():
        if isinstance(i, int) and 0 <= i < len(head) and _norm(head[i]):
            out[f] = str(head[i]).strip()
    return out


def to_indexes(head, columns):
    """{field: column index} of a saved mapping on this header, or None
    when one of its columns isn't in the file."""
    low = [_norm(h) for h in head]
    out = {}
    for f, words in (columns or {}).items():
        w = _norm(words)
        if w not in low:
            return None
        out[f] = low.index(w)
    return out


def save(kind, name, head, mapping):
    """Keep the mapping (by header words) under `name`; one of the same
    name is replaced. Returns the saved entry."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("Give the mapping a name.")
    cols = to_columns(head, mapping)
    if not cols:
        raise ValueError("Map at least one column first.")
    entry = {"kind": kind, "name": name, "columns": cols,
             "head": [str(h or "").strip() for h in head],
             "saved": _dt.datetime.now().isoformat(timespec="seconds")}
    data = _all()
    rows = [m for m in data.get(kind) or [] if isinstance(m, dict)
            and _norm(m.get("name")) != _norm(name)]
    data[kind] = ([entry] + rows)[:MAX_PER_KIND]
    settings.set(KEY, data)
    return entry


def delete(kind, name):
    data = _all()
    before = data.get(kind) or []
    data[kind] = [m for m in before
                  if _norm(m.get("name")) != _norm(name)]
    settings.set(KEY, data)
    return len(before) != len(data[kind])


def find(kind, head):
    """(entry, {field: column index}) of the best saved mapping for this
    header: one saved from exactly the same columns first, else the newest
    whose columns are all in the file and maps the most fields; (None,
    None) when none fits."""
    low = [_norm(h) for h in head]
    best = None
    for m in saved(kind):
        idx = to_indexes(head, m.get("columns"))
        if idx is None:
            continue
        same = [_norm(h) for h in m.get("head") or []] == low
        score = (same, len(idx))
        if best is None or score > best[0]:
            best = (score, m, idx)
    return (best[1], best[2]) if best else (None, None)
