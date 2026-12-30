"""Where each bid-form line comes from (Dec 30, gap 37 of the auto takeoff
comparison): every line of the owner's bid form or BOQ tagged "from
drawings", "from spec", "by a sub" or "not ours", and the untagged lines
flagged before the bid goes out.

Bid Prep reads the bid form, and the bid form gets filled, but nothing
said where each line's number comes from - so a line nobody owned could
go out at zero, or a line a sub covers could be taken off twice. Here:

* The lines are the form's own rows (bidform_fill.find_lines: item, words,
  unit and quantity), in the open PDF or another bid form PDF.
* Each gets a suggested source: a line whose words match a takeoff item
  is "from drawings" (and names the item); allowances, owner-furnished
  and NIC lines "not ours"; bonds, mobilization, insurance, permits and
  general conditions "from spec". A suggestion is only a suggestion until
  it is confirmed or changed.
* A person can tag any line, with who covers it (the sub) and a note.
  Tags are kept in the job (quantisheet_bidlines.json) by the line's item
  number, else its words, so a re-read form keeps them.
* check() lists what is open: untagged lines, suggestions not confirmed,
  "from drawings" lines with no takeoff item, "by a sub" lines with no
  sub named.

The stop rules for AI takeoff jobs are in AI Takeoff (measure_rules.py),
not here. No Qt (bidlines_ui.py; the web: app/webapi_parts.py). Nothing
is sent anywhere.
"""
import json
import logging
import re

from . import embfiles

log = logging.getLogger(__name__)
FILE = "quantisheet_bidlines.json"
SOURCES = ("drawings", "spec", "sub", "not ours")
NAMES = {"drawings": "From drawings", "spec": "From spec",
         "sub": "By a sub", "not ours": "Not ours", "": "Not tagged"}

_NOT_OURS = re.compile(r"\ballowance|\bcontingenc|\bby\s+(?:the\s+)?owner\b|"
                       r"owner[\s-]+(?:furnished|supplied|provided)|\bO\.?F\.?"
                       r"C\.?I\.?\b|\bN\.?I\.?C\.?\b|not\s+in\s+contract|"
                       r"\bby\s+others\b", re.I)
_SPEC = re.compile(r"\bbonds?\b|mobiliz|demobiliz|\binsurance\b|\bpermits?\b|"
                   r"general\s+conditions|general\s+requirements|"
                   r"\bsupervision\b|\bclean[\s-]?up\b|\btesting\b|"
                   r"\bclose[\s-]?out\b|\bsubmittals?\b|\bwarrant", re.I)
_UNIT = re.compile(r"\b(L\.?S\.?|EA|EACH|L\.?F\.?|S\.?Y\.?|S\.?F\.?|C\.?Y\.?|"
                   r"TONS?|GAL|HR|M2|M3|LM|NO\.?)\b", re.I)
_QTY = re.compile(r"(?<![\w.$])(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w%])")
_STOP = {"the", "and", "of", "for", "to", "in", "a", "an", "with", "at", "on",
         "all", "per", "including", "complete", "install", "furnish",
         "provide", "new", "item", "lump", "sum", "ls", "ea", "lf", "sf",
         "sy", "cy"}


def _words(t):
    return {w for w in re.findall(r"[a-z]{3,}", str(t or "").lower())
            if w not in _STOP}


def _clean(t):
    return " ".join(str(t or "").split())


def key_of(line):
    """The tag's key: the item number ("A-01" and "a01" alike), else the
    line's words."""
    no = re.findall(r"[a-z]+|\d+", str(line.get("no") or "").lower())
    if no:
        return "no:" + "-".join(no)
    return "desc:" + " ".join(sorted(_words(line.get("desc"))))[:120]


# ------------------------------------------------------------- reading
def read_lines(doc, pages=None):
    """The bid form's lines: [{"page", "no", "desc", "unit", "qty",
    "key"}], in order."""
    from . import bidform_fill as BF
    try:
        got = BF.find_lines(doc, pages)
    except Exception:                                     # noqa: BLE001
        log.warning("bid form lines not read", exc_info=True)
        return []
    out, seen = [], set()
    for ln in got.get("lines") or []:
        page = doc[ln["page"]]
        try:
            desc = _clean(BF._row_text(doc, ln)) if ln.get("rect_desc") \
                is not None else ""
            no = _clean(BF._item_text(doc, ln))
            row = _clean(page.get_textbox(ln["rect_row"]))
        except Exception:                                 # noqa: BLE001
            continue
        if not desc:
            desc = row
        if no and desc.startswith(no):
            desc = desc[len(no):].strip()
        if len(re.sub(r"[^A-Za-z]", "", desc)) < 3:
            continue
        rest = row.replace(desc, " ").replace(no, " ", 1) if no else \
            row.replace(desc, " ")
        um = _UNIT.search(rest)
        qm = None
        for m in _QTY.finditer(rest):
            qm = m
            break
        line = {"page": ln["page"], "no": no[:12], "desc": desc[:160],
                "unit": um.group(1).upper().replace(".", "") if um else "",
                "qty": float(qm.group(0).replace(",", "")) if qm else None}
        line["key"] = key_of(line)
        if line["key"] in seen:
            continue
        seen.add(line["key"])
        out.append(line)
    return out


# ------------------------------------------------------------- suggesting
def suggest(line, item_names):
    """(source, takeoff item or "", why) suggested for one line."""
    d = line.get("desc") or ""
    if _NOT_OURS.search(d):
        return "not ours", "", "an allowance, owner-furnished or NIC line"
    best, score = "", 0.0
    lw = _words(d)
    for n in item_names:
        iw = _words(n)
        if not iw or not lw:
            continue
        s = len(lw & iw) / len(iw)
        if s > score:
            best, score = n, s
    if score >= 0.5:
        return "drawings", best, f"its words match the takeoff item '{best}'"
    if _SPEC.search(d):
        return "spec", "", "bonds, mobilization, insurance and the like " \
                           "come from the spec's front end"
    return "", "", ""


def _item_names(doc):
    from . import annotate
    try:
        return sorted({it.get("group") or it["type"].title()
                       for it in annotate.totals_items(doc, all_parts=True)})
    except Exception:                                     # noqa: BLE001
        return []


# ------------------------------------------------------------- saving
def read(doc):
    """{"tags": {key: {"source", "item", "sub", "note", "confirmed"}}}."""
    try:
        if FILE in embfiles.names(doc):
            d = json.loads(embfiles.get(doc, FILE).decode("utf-8"))
            if isinstance(d, dict) and isinstance(d.get("tags"), dict):
                return {"tags": {str(k): _tag(v) for k, v in
                                 d["tags"].items() if isinstance(v, dict)},
                        "lines": [_line(x) for x in d.get("lines") or []
                                  if isinstance(x, dict)][:400]}
    except Exception:                                     # noqa: BLE001
        log.warning("bid form line tags not read", exc_info=True)
    return {"tags": {}, "lines": []}


def _line(x):
    """A form line as kept with the job (the form may be another PDF)."""
    q = x.get("qty")
    ln = {"page": int(x.get("page") or 0), "no": _clean(x.get("no"))[:12],
          "desc": _clean(x.get("desc"))[:160],
          "unit": _clean(x.get("unit"))[:8],
          "qty": float(q) if isinstance(q, (int, float)) else None}
    ln["key"] = key_of(ln)
    return ln


def _tag(v):
    src = str(v.get("source") or "")
    return {"source": src if src in SOURCES else "",
            "item": _clean(v.get("item"))[:60],
            "sub": _clean(v.get("sub"))[:60],
            "note": _clean(v.get("note"))[:200],
            "confirmed": bool(v.get("confirmed"))}


def write(doc, data):
    tags = {str(k): _tag(v) for k, v in (data.get("tags") or {}).items()}
    lines = [_line(x) for x in data.get("lines") or []][:400]
    embfiles.put(doc, FILE, json.dumps({"tags": tags, "lines": lines})
                 .encode("utf-8"),
                 "QuantiSheet bid form line sources")


def keep_lines(doc, lines):
    """Keep the form's lines with the job (read from another PDF)."""
    data = read(doc)
    data["lines"] = lines
    write(doc, data)
    return data


def set_tags(doc, tags):
    """Save tags {key: {"source", "item", "sub", "note"}} (confirmed: a
    person set them). A source of "" clears the line's tag."""
    data = read(doc)
    for k, v in (tags or {}).items():
        t = _tag(dict(v, confirmed=True))
        if not t["source"] and not t["note"]:
            data["tags"].pop(str(k), None)
        else:
            data["tags"][str(k)] = t
    write(doc, data)
    return data


# ------------------------------------------------------------- the list
def rows(doc, lines, data=None):
    """Each line with its tag, or the suggestion when it has none:
    [line + {"source", "item", "sub", "note", "confirmed", "suggested",
    "why", "problem"}]."""
    data = data or read(doc)
    names = _item_names(doc)
    out = []
    for ln in lines:
        t = data["tags"].get(ln["key"])
        r = dict(ln)
        if t and t["source"]:
            r.update(t, suggested=False, why="")
        else:
            src, item, why = suggest(ln, names)
            r.update({"source": src, "item": item, "sub": "",
                      "note": (t or {}).get("note", ""),
                      "confirmed": False, "suggested": bool(src),
                      "why": why})
        r["problem"] = problem(r, names)
        out.append(r)
    return out


def problem(r, names=()):
    if not r["source"]:
        return "not tagged: say where its number comes from"
    if not r["confirmed"]:
        return "suggested, not confirmed"
    if r["source"] == "drawings" and not r["item"]:
        return "from drawings, but no takeoff item named"
    if r["source"] == "drawings" and names and r["item"] not in names:
        return f"the takeoff has no item '{r['item']}'"
    if r["source"] == "sub" and not r["sub"]:
        return "by a sub, but no sub named"
    return ""


def check(doc, lines, data=None):
    """(rows, summary): the open lines and the count by source."""
    rs = rows(doc, lines, data)
    summary = {s: 0 for s in SOURCES + ("",)}
    for r in rs:
        summary[r["source"] if r["confirmed"] else ""] += 1
    return [r for r in rs if r["problem"]], summary


def summary_text(rs):
    by = {}
    for r in rs:
        k = r["source"] if r["confirmed"] else ""
        by[k] = by.get(k, 0) + 1
    parts = [f"{by[s]} {NAMES[s].lower()}" for s in SOURCES if by.get(s)]
    if by.get(""):
        parts.append(f"{by['']} not tagged or not confirmed")
    return f"{len(rs)} line(s): " + ", ".join(parts) if rs else \
        "No bid form lines found."


def export_rows(rs):
    out = [["Item", "Description", "Unit", "Quantity", "Comes from",
            "Takeoff item", "Sub", "Note", "To do"]]
    for r in rs:
        out.append([r["no"], r["desc"], r["unit"],
                    "" if r["qty"] is None else r["qty"],
                    NAMES[r["source"]] + ("" if r["confirmed"] or not
                                          r["source"] else " (suggested)"),
                    r["item"], r["sub"], r["note"], r["problem"]])
    return out
