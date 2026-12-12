"""Sealed Markup History (plan item 18, step 5): a tamper-evident record
of who changed the markups and takeoff, kept inside the PDF.

Each record says when, who, and which markups were added, changed or
removed since the record before. Every record carries a code worked out
from its own contents AND the record before it, so the records form a
chain: change, drop or reorder an old record and every code after it
stops matching.

    record(doc, by)   add a record if the markups changed since the last
    verify(doc)       {"ok", "problems": [...], "since": {...}}
    seal(doc)         the last record's code - keep it somewhere else

What it can and can't show (say this plainly to the person):
* It shows when a record was altered, removed or reordered, and when the
  markups were changed without a record (for example in another program).
* It cannot stop someone from throwing the whole history away and
  starting a new one. The seal code is the answer to that: write the
  code on a transmittal or email it, and a history rebuilt later will
  not end in that code.

Off until turned on for a drawing set. With "record on every save" on,
a record is added at each save (reading every page's markups takes a
moment on a very large set).
"""
import datetime
import hashlib
import json
import logging

from . import embfiles

log = logging.getLogger(__name__)

FILE = "quantisheet_markup_history.json"
VERSION = 1
LISTED = 40                     # markups named per record; the rest counted


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def read(doc):
    try:
        if FILE in embfiles.names(doc):
            d = json.loads(bytes(embfiles.get(doc, FILE)).decode("utf-8"))
            if isinstance(d, dict) and isinstance(d.get("records"), list):
                d.setdefault("state", {})
                d.setdefault("auto", False)
                return d
    except Exception:                                     # noqa: BLE001
        log.warning("markup history can't be read", exc_info=True)
        return {"records": [], "state": {}, "auto": False, "damaged": True}
    return {"records": [], "state": {}, "auto": False}


def _write(doc, data):
    data = {k: v for k, v in data.items() if k != "damaged"}
    data["version"] = VERSION
    embfiles.put(doc, FILE, _canon(data).encode("utf-8"),
                 "QuantiSheet sealed markup history")


def is_on(doc):
    try:
        return FILE in embfiles.names(doc)
    except Exception:                                     # noqa: BLE001
        return False


def auto(doc):
    return is_on(doc) and bool(read(doc).get("auto"))


def set_auto(doc, on):
    d = read(doc)
    d["auto"] = bool(on)
    _write(doc, d)
    return d["auto"]


# ---- the markups as they are now ------------------------------------------------

def _label(annot, info):
    kind = annot.type[1] if annot.type else "Markup"
    text = (info.get("content") or info.get("subject") or "").strip()
    text = text.splitlines()[0][:40] if text else ""
    return f"{kind}: {text}" if text else kind


def state(doc):
    """{markup key: [page, fingerprint, label]} for every markup and
    takeoff measurement in the document."""
    from . import annotate
    out = {}
    for pno, page in annotate.pages_of(doc):
        for a in annotate.iter_annots(page):
            info = a.info or {}
            key = annotate.tag_of(a) or f"p{pno}x{a.xref}"
            try:
                verts = a.vertices
            except Exception:                             # noqa: BLE001
                verts = None
            body = [a.type[0] if a.type else -1,
                    [round(x, 1) for x in a.rect],
                    info.get("content") or "", info.get("title") or "",
                    info.get("subject") or "",
                    [[round(p[0], 1), round(p[1], 1)] for p in verts]
                    if verts else []]
            out[key] = [pno, _sha(_canon(body))[:24], _label(a, info)]
    return out


def diff(old, new):
    """{"added", "changed", "removed"}: lists of [key, page, label]."""
    added = [[k, v[0], v[2]] for k, v in new.items() if k not in old]
    removed = [[k, v[0], v[2]] for k, v in old.items() if k not in new]
    changed = [[k, v[0], v[2]] for k, v in new.items()
               if k in old and old[k][1] != v[1]]
    key = lambda r: (r[1], r[2], r[0])                    # noqa: E731
    return {"added": sorted(added, key=key),
            "changed": sorted(changed, key=key),
            "removed": sorted(removed, key=key)}


def _digest(st):
    return _sha(_canon({k: v[:2] for k, v in st.items()}))


def _code(rec, prev):
    body = {k: v for k, v in rec.items() if k != "code"}
    return _sha(prev + _canon(body))


# ---- records ---------------------------------------------------------------------

def record(doc, by="", note="", now=None, force=False):
    """Add a record when the markups differ from the last record (or
    `force`, for the first one). Returns the record, or None when nothing
    changed."""
    d = read(doc)
    if d.get("damaged"):
        raise ValueError("The markup history in this file can't be read, "
                         "so nothing was added to it.")
    now_state = state(doc)
    ch = diff(d["state"], now_state)
    n = sum(len(v) for v in ch.values())
    if not n and d["records"] and not force:
        return None
    prev = d["records"][-1]["code"] if d["records"] else ""
    when = now or datetime.datetime.now().astimezone().isoformat(
        timespec="seconds")
    rec = {"n": len(d["records"]) + 1, "at": when, "by": str(by or ""),
           "note": str(note or "")[:200], "markups": len(now_state),
           "counts": {k: len(v) for k, v in ch.items()},
           "added": [r[1:] for r in ch["added"][:LISTED]],
           "changed": [r[1:] for r in ch["changed"][:LISTED]],
           "removed": [r[1:] for r in ch["removed"][:LISTED]],
           "digest": _digest(now_state), "prev": prev}
    rec["code"] = _code(rec, prev)
    d["records"].append(rec)
    d["state"] = now_state
    _write(doc, d)
    return rec


def seal(doc):
    """The last record's code, in a form to read out or type:
    'A1B2-C3D4-E5F6-0718' ('' with no records)."""
    recs = read(doc)["records"]
    if not recs:
        return ""
    c = str(recs[-1].get("code") or "").upper()[:16]
    return "-".join(c[i:i + 4] for i in range(0, 16, 4))


def verify(doc, expect_seal=""):
    """Check the chain and the markups against it.
    {"ok", "records", "problems": [text], "since": diff of the markups
    against the last record, "seal"}."""
    d = read(doc)
    problems = []
    if d.get("damaged"):
        return {"ok": False, "records": 0, "seal": "", "since": None,
                "problems": ["The history in this file can't be read. It "
                             "was damaged or changed by hand."]}
    prev = ""
    for i, rec in enumerate(d["records"]):
        if not isinstance(rec, dict):
            problems.append(f"Record {i + 1} is not a record.")
            break
        if rec.get("n") != i + 1:
            problems.append(f"Record {i + 1} is out of order or a record "
                            "before it was removed.")
        if rec.get("prev") != prev:
            problems.append(f"Record {i + 1} doesn't follow the record "
                            "before it: a record was removed, added or "
                            "reordered.")
        if rec.get("code") != _code(rec, rec.get("prev") or ""):
            problems.append(f"Record {i + 1} ({rec.get('at', '')}, "
                            f"{rec.get('by', '') or 'no name'}) was "
                            "changed after it was written.")
        prev = rec.get("code") or ""
    since = None
    if d["records"]:
        if _digest(d["state"]) != d["records"][-1].get("digest"):
            problems.append("The saved list of markups doesn't match the "
                            "last record.")
        since = diff(d["state"], state(doc))
    got = seal(doc)
    if expect_seal and d["records"]:
        want = "".join(ch for ch in expect_seal.upper() if ch.isalnum())
        if want != got.replace("-", ""):
            problems.append("The seal code doesn't match the one you "
                            "kept: this is not the history you sealed.")
    return {"ok": not problems, "records": len(d["records"]),
            "problems": problems, "since": since, "seal": got}


def _n(n, word):
    return f"{n} {word}" if n else ""


def line(rec):
    """One record in words."""
    c = rec.get("counts") or {}
    bits = [b for b in (_n(c.get("added"), "added"),
                        _n(c.get("changed"), "changed"),
                        _n(c.get("removed"), "removed")) if b]
    what = ", ".join(bits) if bits else "no change (first record)"
    return (f"{rec.get('n')}. {str(rec.get('at', ''))[:16].replace('T', ' ')}"
            f"  {rec.get('by') or 'no name'}: {what}"
            + (f"  - {rec['note']}" if rec.get("note") else ""))


def summary(result):
    """verify()'s answer in a sentence or two."""
    if not result["records"] and not result["problems"]:
        return "No sealed history is kept for this file yet."
    if result["problems"]:
        return "NOT INTACT. " + " ".join(result["problems"])
    s = result["since"] or {}
    n = sum(len(v) for v in s.values())
    text = f"Intact: all {result['records']} records follow one another " \
           "and none was changed."
    if n:
        text += (f" {n} markup change{'s' if n != 1 else ''} since the "
                 "last record "
                 f"({len(s['added'])} added, {len(s['changed'])} changed, "
                 f"{len(s['removed'])} removed) - not recorded yet, or "
                 "made outside QuantiSheet.")
    else:
        text += " The markups match the last record."
    return text


def before_save(doc, by=""):
    """Called just before a save: adds a record when this file keeps a
    history with 'record on every save' on. Never raises."""
    try:
        if auto(doc):
            return record(doc, by)
    except Exception:                                     # noqa: BLE001
        log.warning("markup history not recorded at save", exc_info=True)
    return None
