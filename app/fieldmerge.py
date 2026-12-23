"""Merge field work from another copy of the job's PDF (Dec 22): when the
superintendent's phone and the office both changed the PDF (two copies in
a Sync Folder, "job (conflicted copy).pdf", or a copy emailed back), the
punch items, daily logs, and their photos and voice notes of the other
copy are brought into this one, item by item. Nothing is overwritten:

- a punch item only in the other copy is added, with its pin on the same
  spot (a new number when its number is taken here);
- a punch item in both takes the other copy's status and details only
  when the other copy changed it later, and the change is written in the
  item's history; replies, photos, voice notes and history are joined;
- a daily log only in the other copy is added; a day in both is joined:
  crews, delays, deliveries, visitors and equipment lines added, text the
  two copies wrote differently kept both ways (marked "From the other
  copy"), weather filled where this copy left it blank, photos and voice
  notes joined; Submitted stays Submitted.

The same code runs on the desktop (Project > Merge Field Work From
Another Copy) and in the web build (Field > Merge Another Copy).
"""
import copy as _copy
import logging

from . import embfiles, fielddaily, fieldpins, qa

log = logging.getLogger(__name__)

PUNCH_FIELDS = ("status", "description", "location", "trade", "assignee",
                "due", "priority", "closed")
OTHER = "From the other copy"


class MergeError(ValueError):
    pass


def _media(doc, other, refs):
    """Copy each photo or voice note the refs point at; how many came."""
    n = 0
    have = set(embfiles.names(doc))
    for r in refs or []:
        sha = r.get("sha")
        if not sha or fieldpins.PREFIX + sha in have:
            continue
        try:
            data = fieldpins.get_media(other, sha)
        except Exception:                                 # noqa: BLE001
            continue
        fieldpins.put_media(doc, data, "QuantiSheet field media")
        have.add(fieldpins.PREFIX + sha)
        n += 1
    return n


def _join(mine, theirs, key):
    out = list(mine or [])
    seen = {key(x) for x in out}
    for x in theirs or []:
        if key(x) not in seen:
            out.append(x)
            seen.add(key(x))
    return out


def _last(p):
    return max([h.get("when", "") for h in p.get("history") or []] or [""])


# ---- punch items ------------------------------------------------------------------

def _pkey(p):
    return (p.get("id"), p.get("raised", ""),
            (p.get("description") or "").strip().lower())


def _pin_point(other, p):
    pno = p.get("page")
    if pno is None or not p.get("ref") or not 0 <= pno < other.page_count:
        return None
    from . import annotate
    page = other[pno]               # kept: an annot dies with its page
    try:
        found = annotate.find_annots(page, p["ref"])
    except Exception:                                     # noqa: BLE001
        found = []
    if not found:
        return None
    r = found[0].rect * page.derotation_matrix
    return (min(r.x0, r.x1), min(r.y0, r.y1))


def merge_punch(doc, other, report):
    mine = qa.read(doc)
    theirs = qa.read(other)["punch"]
    by_key = {_pkey(p): p for p in mine["punch"]}
    by_text = {((p.get("description") or "").strip().lower(), p.get("page"),
                (p.get("location") or "").strip().lower()): p
               for p in mine["punch"]}
    ids = {p["id"] for p in mine["punch"]}
    pins = []
    for t in theirs:
        m = by_key.get(_pkey(t)) or by_text.get((
            (t.get("description") or "").strip().lower(), t.get("page"),
            (t.get("location") or "").strip().lower()))
        refs = (t.get("photos") or []) + (t.get("voice") or []) + [
            x for r in t.get("replies") or [] for x in r.get("photos") or []]
        report["media"] += _media(doc, other, refs)
        if m is None:
            new = _copy.deepcopy(t)
            if new["id"] in ids:
                new["id"] = qa._next(mine, "P")
            else:
                # keep the counter past every number used
                num = int(new["id"].split("-")[-1]) if \
                    new["id"].split("-")[-1].isdigit() else 0
                mine["counter"]["P"] = max(int(mine["counter"].get("P", 0)),
                                           num)
            ids.add(new["id"])
            pt = _pin_point(other, t)
            new["ref"] = None
            qa._hist(new, "merged from another copy" +
                     (f" (it was {t['id']} there)" if new["id"] != t["id"]
                      else ""))
            mine["punch"].append(new)
            if pt is not None and new.get("page") is not None and \
                    0 <= new["page"] < doc.page_count:
                pins.append((new["id"], new["page"], pt))
            report["punch"]["added"].append(
                new["id"] + (f" ({t['id']} in the other copy)"
                             if new["id"] != t["id"] else ""))
            continue
        changed = []
        if _last(t) > _last(m):
            for k in PUNCH_FIELDS:
                if t.get(k, "") != m.get(k, "") and t.get(k) is not None:
                    changed.append(f"{k}: {m.get(k, '')!s} -> {t.get(k)!s}")
                    m[k] = t[k]
        before = (len(m.get("photos") or []), len(m.get("voice") or []),
                  len(m.get("replies") or []))
        m["photos"] = _join(m.get("photos"), t.get("photos"),
                            lambda x: x.get("sha"))
        m["voice"] = _join(m.get("voice"), t.get("voice"),
                           lambda x: x.get("sha"))
        m["replies"] = _join(m.get("replies"), t.get("replies"),
                             lambda x: (x.get("at"), x.get("who"),
                                        x.get("note")))
        m["history"] = sorted(_join(m.get("history"), t.get("history"),
                                    lambda x: (x.get("when"), x.get("action"),
                                               x.get("note"))),
                              key=lambda x: x.get("when", ""))
        grew = (len(m["photos"]), len(m["voice"]), len(m["replies"])) != \
            before
        if changed or grew:
            if changed:
                qa._hist(m, "merged from another copy", "; ".join(changed))
            report["punch"]["updated"].append(m["id"])
            report["_recolor"].append(m["id"])
        else:
            report["punch"]["same"] += 1
    qa.write(doc, mine)
    for pid, pno, pt in pins:
        try:
            qa.pin(doc, pid, pno, pt)
        except Exception:                                 # noqa: BLE001
            log.warning("pin for %s not placed", pid, exc_info=True)
    data = qa.read(doc)
    for pid in report.pop("_recolor"):
        for p in data["punch"]:
            if p["id"] == pid:
                qa._recolor(doc, p)


# ---- daily logs -------------------------------------------------------------------

def _row(x):
    return tuple(sorted((k, str(v).strip().lower()) for k, v in x.items()))


def merge_daily(doc, other, report):
    mine = fielddaily.read(doc)
    theirs = fielddaily.read(other)["days"]
    by_date = {d.get("date"): d for d in mine["days"]}
    ids = {d["id"] for d in mine["days"]}
    for t in theirs:
        report["media"] += _media(doc, other, (t.get("photos") or []) +
                                  (t.get("voice") or []))
        m = by_date.get(t.get("date"))
        if m is None:
            new = _copy.deepcopy(t)
            new["copied"] = None
            if new["id"] in ids:
                mine["counter"] += 1
                new["id"] = f"DL-{mine['counter']:03d}"
            else:
                num = new["id"].split("-")[-1]
                if num.isdigit():
                    mine["counter"] = max(mine["counter"], int(num))
            ids.add(new["id"])
            mine["days"].append(new)
            by_date[new.get("date")] = new
            report["daily"]["added"].append(f"{new['id']} ({new['date']})")
            continue
        before = _copy.deepcopy(m)
        for k in fielddaily.LINES:
            m[k] = _join(m.get(k), t.get(k), _row)
        for k in ("work", "safety", "inspections_note", "notes"):
            a, b = (m.get(k) or "").strip(), (t.get(k) or "").strip()
            if not b or b in a:
                continue
            if a in b:
                m[k] = b
            else:
                m[k] = f"{a}\n\n{OTHER}:\n{b}" if a else b
        w, tw = dict(m.get("weather") or {}), t.get("weather") or {}
        for k in fielddaily.WEATHER_KEYS:
            if not w.get(k) and tw.get(k):
                w[k] = tw[k]
        m["weather"] = w
        m["photos"] = _join(m.get("photos"), t.get("photos"),
                            lambda x: x.get("sha"))
        m["voice"] = _join(m.get("voice"), t.get("voice"),
                           lambda x: x.get("sha"))
        if t.get("status") == "Submitted" and m.get("status") != "Submitted":
            m["status"] = "Submitted"
            m["submitted"] = t.get("submitted", "")
        if m != before:
            m["changed"] = fieldpins._now()
            report["daily"]["merged"].append(f"{m['id']} ({m['date']})")
        else:
            report["daily"]["same"] += 1
    fielddaily.write(doc, mine)


def merge(doc, other):
    """The other copy's punch items and daily logs into `doc` (both open
    fitz documents). Returns what came, for the person:
    {"punch": {"added", "updated", "same"}, "daily": {"added", "merged",
    "same"}, "media": n}."""
    if other.page_count != doc.page_count:
        raise MergeError(
            f"The other copy has {other.page_count} page(s) and this one "
            f"{doc.page_count}: it doesn't look like the same job PDF.")
    report = {"punch": {"added": [], "updated": [], "same": 0},
              "daily": {"added": [], "merged": [], "same": 0},
              "media": 0, "_recolor": []}
    merge_punch(doc, other, report)
    merge_daily(doc, other, report)
    return report


def summary(report):
    """One line for the person."""
    p, d = report["punch"], report["daily"]
    bits = []
    if p["added"]:
        bits.append(f"{len(p['added'])} punch item(s) added")
    if p["updated"]:
        bits.append(f"{len(p['updated'])} punch item(s) brought up to date")
    if d["added"]:
        bits.append(f"{len(d['added'])} daily log(s) added")
    if d["merged"]:
        bits.append(f"{len(d['merged'])} daily log(s) joined")
    if report["media"]:
        bits.append(f"{report['media']} photo(s) and voice note(s)")
    return (", ".join(bits) + ".") if bits else \
        "Nothing new: this copy already has everything the other one has."
