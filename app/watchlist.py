"""Bid Prep watch list (Dec 15, chief's request, Jon: "Do the bid prep"):
say once what to look for - door hardware, warranty terms, liquidated
damages, bid bond %, alternates - and Bid Prep reads every page of the
spec book for it and lists each place it's stated, cited (section,
article, page and the sentence; a click opens the page with the sentence
highlighted).

Plain word matching, like the rest of Bid Prep: no AI, nothing leaves
the device. An entry is

    {"name": "Warranty terms",
     "words": ["warranty", "guarantee"],     any of these, as words
     "needs": "years",                       optional: the sentence must
                                             state a number / money /
                                             percent / days / years
     "also": ["contractor"],                 optional: and one of these
     "scope": "company" | "job"}             every job, or this book only

Kept as the company's list (every job) plus each book's own additions:

    {"version": 1, "company": [entries], "jobs": {fingerprint: [entries]}}

On a PC that is ~/.quantisheet/bidprep_watch.json; in the web build and
the iPhone / iPad / Android apps the browser keeps the same thing and
hands the list to read().

    STARTER                        the starter entries
    clean(entries) -> entries      what's usable, tidied
    for_book(store, fp) -> entries company list + this book's additions
    run(entries, flat, sections, where, toc_pages, no_text, n) -> items
    load() / save(store)           the PC's file
    export_text(entries) / import_text(text)   a file to share
"""
import json
import os
import re

from . import cite

FOUND, NOT_FOUND = "found", "not found"     # as bidprep's
MAX_HITS = 150                  # lines per entry (a word on every page
                                # isn't a watch, it's an index)
NEEDS = {
    "": "Any mention",
    "number": "A number",
    "money": "A dollar amount",
    "percent": "A percent",
    "days": "A number of days",
    "years": "A number of years",
}
_NUM_WORD = (r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
             r"twelve|fifteen|twenty|thirty|forty|forty-five|sixty|ninety|"
             r"hundred|\d[\d,]*)")
_NEED_RX = {
    "number": re.compile(r"\d[\d,]*(?:\.\d+)?"),
    "money": re.compile(r"\$\s?\d[\d,]*(?:\.\d{1,2})?"),
    "percent": re.compile(r"\d+(?:\.\d+)?\s*(?:%|percent\b|per\s*cent\b)|"
                          + _NUM_WORD + r"\s*(?:\(\s*\d+(?:\.\d+)?\s*%?\s*\)"
                          r"\s*)?(?:%|percent\b|per\s*cent\b)", re.I),
    "days": re.compile(_NUM_WORD + r"(?:\s*\(\s*\d+\s*\))?\s*(?:consecutive"
                       r"\s+)?(?:calendar\s+|working\s+|business\s+)?days?\b",
                       re.I),
    "years": re.compile(_NUM_WORD + r"(?:\s*\(\s*\d+\s*\))?[\s-]*(?:years?|"
                        r"yrs?)\b", re.I),
}

STARTER = [
    {"name": "Door hardware", "words": ["door hardware", "finish hardware",
                                        "08 71 00"], "needs": "", "also": []},
    {"name": "Warranty terms", "words": ["warranty", "warranties",
                                         "guarantee"], "needs": "years",
     "also": []},
    {"name": "Bid bond %", "words": ["bid bond", "bid security",
                                     "bid guaranty"], "needs": "percent",
     "also": []},
    {"name": "Retainage", "words": ["retainage", "retention"],
     "needs": "percent", "also": []},
    {"name": "Prevailing wage", "words": ["prevailing wage", "davis-bacon",
                                          "wage determination"],
     "needs": "", "also": []},
    {"name": "Testing paid by the contractor",
     "words": ["testing", "inspection", "inspections"], "needs": "",
     "also": ["contractor shall pay", "contractor's expense",
              "contractor’s expense", "paid by the contractor",
              "borne by the contractor", "at the expense of the contractor",
              "contractor shall bear"]},
]


def _words_list(v):
    if isinstance(v, str):
        v = re.split(r"[,;\n]", v)
    return [" ".join(str(w).split()) for w in (v or []) if str(w).strip()]


def clean(entries):
    """The usable entries, tidied: a name and at least one word; the
    name defaults to the first word."""
    out, seen = [], set()
    for e in entries or ():
        if not isinstance(e, dict):
            continue
        words = _words_list(e.get("words"))
        if not words:
            continue
        name = " ".join(str(e.get("name") or "").split()) or words[0]
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        needs = e.get("needs") or ""
        out.append({"name": name[:80], "words": words[:20],
                    "needs": needs if needs in NEEDS else "",
                    "also": _words_list(e.get("also"))[:20],
                    "scope": "job" if e.get("scope") == "job" else
                    "company"})
    return out


def _phrase(words):
    """One expression for the entry's words: whole words, any spacing or
    line break between them, any case."""
    alts = []
    for w in sorted(words, key=len, reverse=True):
        alts.append(r"\s+".join(re.escape(x) for x in w.split()))
    return re.compile(r"(?<!\w)(?:" + "|".join(alts) + r")(?!\w)", re.I)


def _prose(t):
    """How many ordinary lower-case words a line has: a sentence has
    several, a heading or a product list next to none."""
    return sum(1 for w in re.findall(r"[A-Za-z]+", t)
               if w.islower() and len(w) > 1)


_ENDS = re.compile(r"\b[a-z]{2,}[.;]\s*$")   # "3.1 Place concrete." is a
                                            # short sentence, not a heading


def _key(name):
    return "watch:" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def run(entries, flat, sections, where, toc_pages=(), no_text=(), n=None):
    """Bid Prep items for the watch list, one per entry, in Bid Prep's own
    item shape (so every window, the copied text and the packet show
    them): each value is one sentence that states it, cited."""
    entries = clean(entries)
    n = len(flat) if n is None else n
    items = []
    for e in entries:
        rx = _phrase(e["words"])
        need = _NEED_RX.get(e["needs"])
        also = [re.compile(r"(?<!\w)" + r"\s+".join(
            re.escape(x) for x in a.split()) + r"(?!\w)", re.I)
            for a in e["also"]]
        it = {"key": _key(e["name"]), "label": e["name"], "watch": True,
              "scope": e["scope"], "sections": [], "values": [],
              "mentions": [], "mentions_total": 0, "advice": []}
        seen, pages, total = set(), set(), 0
        for p, t in enumerate(flat):
            if p in toc_pages or not t:
                continue
            for m in rx.finditer(t):
                h = cite.heading_at(t, m.start())
                if h:
                    continue          # the section's title, not a term
                s, en = cite.sentence(t, m.start(), m.end())
                if (p, s) in seen or (p, -en) in seen:
                    continue          # one sentence, one line (its
                                      # heading's words too)
                sent = t[s:en]
                val = None
                if need is not None:
                    val = need.search(sent)
                    if not val:
                        continue
                if also and not any(a.search(sent) for a in also):
                    continue
                if _prose(sent) < (1 if val else 3) and not (
                        _prose(sent) and _ENDS.search(sent)):
                    continue          # a heading or a list's fragment
                                      # ("Wet Well Level", "Engineer
                                      # Approved Equal 2.3 PVC Force
                                      # Main"), not a sentence (chief,
                                      # Textile Court, Dec 15)
                seen.add((p, s))
                seen.add((p, -en))
                total += 1
                pages.add(p)
                if len(it["values"]) >= MAX_HITS:
                    continue
                q = cite.quote(t, m.start(), m.end())
                text = " ".join(val.group(0).split()).replace("$ ", "$") \
                    if val else (q if len(q) <= 110 else q[:107].rstrip() +
                                 "...")
                rec = {"text": text, "page": p, "where": where(p),
                       "quote": q, "at": [m.start(), m.end()]}
                cite.cite(rec, t, m.start(), m.end(), sections)
                it["values"].append(rec)
        scans = (f" {len(no_text)} scanned page(s) weren't read."
                 if no_text else "")
        if it["values"]:
            it["status"] = FOUND
            more = (f" (the first {MAX_HITS} listed)"
                    if total > len(it["values"]) else "")
            it["summary"] = (f"Found: {total} place(s) on {len(pages)} "
                             f"page(s){more}." + scans)
            if need is not None:
                counts = {}
                for v in it["values"]:
                    counts[v["text"]] = counts.get(v["text"], 0) + 1
                common = sorted(counts.items(), key=lambda x: -x[1])[:3]
                it["headline"] = ", ".join(
                    f"{k}" + (f" ({c}x)" if c > 1 else "")
                    for k, c in common)
            else:
                it["headline"] = ""
        else:
            it["status"] = NOT_FOUND
            it["headline"] = ""
            what = ", ".join(f"\"{w}\"" for w in e["words"][:4])
            cond = ""
            if e["needs"]:
                cond = f" stating {NEEDS[e['needs']].lower()}"
            if e["also"]:
                cond += " with " + " / ".join(e["also"][:2])
            it["summary"] = (f"NOT FOUND: {what}{cond} isn't on the "
                             f"{n - len(no_text)} page(s) read." + scans)
        it["pages_total"] = len(pages)
        it["found_total"] = total
        items.append(it)
    return items


# ---- keeping the list ------------------------------------------------------
def for_book(store, fingerprint=""):
    """The list Bid Prep runs on a book: the company's, then this book's
    own additions."""
    store = store or {}
    company = clean([dict(e, scope="company")
                     for e in store.get("company", [])])
    job = clean([dict(e, scope="job") for e in
                 (store.get("jobs") or {}).get(fingerprint or "", [])])
    names = {e["name"].lower() for e in company}
    return company + [e for e in job if e["name"].lower() not in names]


def set_book(store, fingerprint, entries):
    """Write an edited list back: company entries to the company list,
    the rest to this book's own."""
    store = dict(store or {})
    entries = clean(entries)
    store["version"] = 1
    store["company"] = [_bare(e) for e in entries if e["scope"] == "company"]
    jobs = dict(store.get("jobs") or {})
    job = [_bare(e) for e in entries if e["scope"] == "job"]
    if fingerprint:
        if job:
            jobs[fingerprint] = job
        else:
            jobs.pop(fingerprint, None)
    store["jobs"] = jobs
    return store


def _bare(e):
    return {"name": e["name"], "words": e["words"], "needs": e["needs"],
            "also": e["also"]}


def default_store():
    return {"version": 1, "company": [dict(e) for e in STARTER], "jobs": {}}


def path():
    from . import settings
    return os.path.join(settings.DIR, "bidprep_watch.json")


def load(file=None):
    """The PC's list; the starter list the first time."""
    try:
        with open(file or path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and "company" in data:
            return data
    except (OSError, ValueError):
        pass
    return default_store()


def save(store, file=None):
    file = file or path()
    os.makedirs(os.path.dirname(file), exist_ok=True)
    tmp = file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=1)
    os.replace(tmp, file)
    return file


def export_text(entries):
    """A watch list file to hand to the rest of the team."""
    return json.dumps({"quantisheet_watch_list": 1,
                       "entries": [_bare(e) for e in clean(entries)]},
                      indent=1)


def import_text(text):
    """Entries from a shared watch list file (or a plain list of them)."""
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("entries") or data.get("company") or []
    return clean(data)
