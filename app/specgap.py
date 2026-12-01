"""Bid-Day Spec Checklist (Dec 1, Jon: "a bid-day checklist that reads the
spec book and lists the required items your takeoff never counted").

The spec book says what the work includes; the takeoff says what was
counted. On bid day the question is what's in the first and not in the
second. For every CSI section of the book (specs.find_sections) this
reads what the section requires -

* the items under "SECTION INCLUDES" / "SUMMARY" / "WORK INCLUDED" in
  Part 1 ("A. Gypsum board walls.", "B. Sound attenuation blankets."),
* the product articles of Part 2 ("2.3 ACOUSTICAL JOINT SEALANT"), less
  the ones that are about the work rather than a thing (manufacturers,
  performance requirements, quality control, fabrication...),

and looks for each in our takeoff and estimate: the takeoff groups, the
estimate lines, and the parts inside each assembly (a "curing compound"
part of the slab assembly counts the curing compound). A required item
whose words, or whose scope family (subgaps.FAMILIES: smoke detectors
count "fire alarm"), turn up there is counted; one that doesn't is on the
checklist. A whole section with nothing of its division in the takeoff
is called out first.

Each item not counted is decided on bid day - in another item, by a sub,
not needed, or sent as an RFI - with a note; the decisions are kept in
the PDF (quantisheet_specgap.json) so the checklist picks up where it
was left. Every line shows its section and page, and opens there.

No AI; pattern based. Divisions 00 and 01 (bidding and general
requirements) are left out unless asked for.

    read_book(spec_doc) -> [item]          what the book requires
    vocabulary(doc) -> [entry]             what the takeoff counted
    check(items, vocab) -> [row]           each item, counted or not
    checklist(doc, spec_doc) -> report
"""
import datetime
import json
import logging
import re

log = logging.getLogger(__name__)

FILE = "quantisheet_specgap.json"
PAGES_PER_SECTION = 30
DECISIONS = ("in another item", "by a sub", "not needed", "RFI sent")

_PART = re.compile(r"^\s*PART\s+([1-3])\b", re.I)
_ARTICLE = re.compile(r"^\s*([1-3])\.(\d{1,2})\s+(.{3,90}?)\s*$")
_INCLUDES = re.compile(r"^(SECTION INCLUDES|SUMMARY|WORK INCLUDED|SCOPE"
                       r"(?: OF WORK)?|DESCRIPTION OF WORK)\b", re.I)
_ITEM = re.compile(r"^\s*([A-Z]|\d{1,2})\.\s+(.{3,200})$")
# Part 2 articles about the work, not a thing to count
_NOT_A_THING = re.compile(
    r"^(MANUFACTURERS?|PRODUCTS?|MATERIALS?|GENERAL|SYSTEM DESCRIPTION|"
    r"PERFORMANCE REQUIREMENTS?|DESIGN REQUIREMENTS?|SOURCE LIMITATIONS?|"
    r"SOURCE QUALITY CONTROL|QUALITY ASSURANCE|FABRICATION|FINISHES|"
    r"FINISH|MIXES|MIXING|REGULATORY REQUIREMENTS|COMPONENTS|"
    r"ACCESSORIES|MISCELLANEOUS MATERIALS|AUXILIARY MATERIALS|"
    r"SCHEDULE|SCHEDULES|DESCRIPTION|DEFINITIONS|SUBMITTALS|WARRANTY|"
    r"BASIS[- ]OF[- ]DESIGN.*|MANUFACTURED UNITS|SUBSTITUTIONS|"
    r"PRODUCT OPTIONS|COORDINATION|FIELD QUALITY CONTROL|PERFORMANCE|"
    r"APPROVED "
    r"MANUFACTURERS?|ACCEPTABLE MANUFACTURERS?|DESIGN|DESIGN CRITERIA|"
    r"REFERENCES?|REFERENCE STANDARDS)\b", re.I)
# a reference to a standard, not a thing to build
_STANDARD = re.compile(r"^(NFPA|UL|ASTM|ANSI|CSA|FCC|IEEE|NEMA|AWWA|ACI|"
                       r"ASME|ISO|OSHA|NEC|IBC|AASHTO|SSPC|AWS|ASCE|NSF)"
                       r"(?=[\s\d:.-])|^(applicable|reference) standards", re.I)
_LEAD = re.compile(r"^(?:(?:work included|section includes|includes)\s*:\s*)?"
                   r"(?:(?:furnish(?:ing)?(?: and install(?:ing)?)?|"
                   r"provide|install(?:ation of)?)\s+)?"
                   r"(?:(?:an?|the|all)\s+)?", re.I)
_PROSE = re.compile(r"\b(shall|will|must|is to|are to|this section|"
                    r"labor|incidentals|not necessarily|not limited to|"
                    r"obtain|pay|submit|coordinate|comply)\b", re.I)
_NOT_USED = re.compile(r"\bnot used\b", re.I)
# an "includes" item that refers elsewhere, not scope
_REFERS = re.compile(r"^(related|section|division|refer|see|requirements "
                     r"of|drawings and general)\b", re.I)
_STOP = set("""a an the and or of for to in on at by with without from as
into per all any each other such this that these those be is are was
including include includes included work works system systems assembly
assemblies product products material materials item items type types
related required requirement requirements installation install installed
new existing complete provide provided furnish furnished general
miscellaneous accessories components unit units section""".split())


def _words(t):
    out = []
    for w in re.sub(r"[^a-z0-9 ]", " ", str(t or "").lower()).split():
        if w in _STOP or len(w) < 3 or w.isdigit():
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def _clean(t):
    t = " ".join(str(t or "").split()).strip(" .;:,")
    return re.sub(r"\s*[:.]\s*$", "", t)


def norm_key(section, text):
    return f"{section}|{' '.join(_words(text))}"


# ---- what the book requires --------------------------------------------------

def section_items(lines, section=None):
    """The required items of one section, from its lines [(text, page,
    rect)]: [{"section", "title", "text", "kind", "page", "rect"}]. kind
    is "includes" (Part 1 Section Includes) or "product" (a Part 2
    article)."""
    section = section or {}
    out, seen = [], set()
    part, inc = None, False
    for text, page, rect in _joined(lines):
        t = " ".join(str(text).split())
        if not t:
            continue
        m = _PART.match(t)
        if m:
            part, inc = m.group(1), False
            continue
        m = _ARTICLE.match(t)
        if m:
            title = _clean(m.group(3))
            inc = part in (None, "1") and bool(_INCLUDES.match(title))
            if m.group(1) == "2" or part == "2":
                if not _NOT_A_THING.match(title) and _words(title) and \
                        not _NOT_USED.search(title):
                    _add(out, seen, section,
                         title.title() if title.isupper() else title,
                         "product", page, rect)
            continue
        if inc:
            m = _ITEM.match(t)
            if m:
                body = _clean(m.group(2))
                if _REFERS.match(body) or _STANDARD.match(body) or \
                        _PROSE.search(body) or \
                        len(body.split()) > INCLUDES_WORDS:
                    continue
                body = _LEAD.sub("", body)
                if body:
                    _add(out, seen, section, body[:1].upper() + body[1:],
                         "includes", page, rect)
    return out


_LABEL_ONLY = re.compile(r"^\s*(?:[1-3]\.\d{1,2}|[A-Z]\.|\d{1,2}\.)\s*$")
INCLUDES_WORDS = 14          # a longer "includes" paragraph is prose


def _joined(lines):
    """Lines with a number or letter standing alone ("1.01", "E.") joined
    to the line after it, as many books print them."""
    out, held = [], None
    for text, page, rect in lines:
        t = " ".join(str(text).split())
        if held is not None:
            out.append((held[0] + " " + t, held[1], held[2]))
            held = None
            continue
        if _LABEL_ONLY.match(t):
            held = (t, page, rect)
            continue
        out.append((t, page, rect))
    if held is not None:
        out.append(held)
    return out


def _add(out, seen, section, text, kind, page, rect):
    if len(text) > 140:
        text = text[:137].rstrip() + "..."
    k = " ".join(_words(text))
    if not k or k in seen:
        return
    seen.add(k)
    out.append({"section": section.get("number", ""),
                "title": section.get("title", ""),
                "division": section.get("division", ""),
                "text": text, "kind": kind, "page": page, "rect": rect})


def page_lines(page):
    """[(text, rect)] of a PyMuPDF page, top to bottom."""
    out = []
    for b in page.get_text("dict").get("blocks", []):
        for ln in b.get("lines", []):
            t = "".join(s.get("text", "") for s in ln.get("spans", []))
            if t.strip():
                out.append((t, tuple(round(v, 1) for v in ln["bbox"])))
    out.sort(key=lambda x: (round(x[1][1] / 3), x[1][0]))
    return out


def read_book(spec_doc, sections=None, front_end=False, progress=None):
    """Every required item in the book, section by section."""
    from . import specs
    secs = sections if sections is not None else \
        specs.find_sections(spec_doc)
    items = []
    for k, s in enumerate(secs):
        if not front_end and s.get("division") in ("00", "01"):
            continue
        if progress and progress(k, len(secs), s.get("number", "")):
            break
        lines = []
        last = min(s["end"], s["start"] + PAGES_PER_SECTION - 1)
        for pno in range(s["start"], last + 1):
            lines += [(t, pno, r) for t, r in page_lines(spec_doc[pno])]
        items += section_items(lines, s)
    return items, secs


# ---- what the takeoff counted ---------------------------------------------------

def vocabulary(doc):
    """What the takeoff and estimate count: [{"name", "words", "division",
    "families", "via"}] - each takeoff group and estimate line, and each
    part inside an assembly or line (via = the item it is part of)."""
    from .estimating import subgaps
    out = []

    def add(name, code, via=""):
        name = str(name or "").strip()
        if not name:
            return
        code = re.sub(r"\D", "", str(code or ""))
        out.append({"name": name, "words": set(_words(name)),
                    "division": code[:2], "families":
                    set(subgaps.families_of(name)), "via": via})

    try:
        from . import estimate
        for g in estimate.lines(doc):
            if float(g.get("quantity") or 0):
                add(g["name"], g.get("code"))
    except Exception:                                     # noqa: BLE001
        log.warning("takeoff groups unavailable", exc_info=True)
    try:
        from .estimating import items as EI
        for it in EI.collect(doc)["items"]:
            add(it["desc"], it.get("code"))
            for m in it.get("materials") or []:
                if m.get("desc") and m["desc"] != it["desc"]:
                    add(m["desc"], m.get("code") or it.get("code"),
                        it["desc"])
    except Exception:                                     # noqa: BLE001
        log.warning("estimate unavailable", exc_info=True)
    try:
        from . import ai_quantities
        for r in ai_quantities.rows(doc):
            if float(r.get("qty") or 0):
                add(r["name"], r.get("csi"))
    except Exception:                                     # noqa: BLE001
        pass
    return out


def covered_by(item, vocab):
    """(the takeoff entry that counts a required item, how) or (None, "").

    how is "words": the item's words turn up in one entry (one word for a
    one- or two-word item, two for longer) and so does its last word -
    what the item is ("Fire alarm control PANEL" is not counted by "Fire
    alarm wire"). Or how is "family": nothing names it, but an entry of
    the same scope family is in the takeoff (horn/strobes for a fire alarm
    panel) - only a maybe, shown to be checked, never counted (Chief's
    B1, Dec 1). A coded entry of another division doesn't count."""
    from .estimating import subgaps
    text = re.sub(r"\([^)]*\)", " ", item["text"])
    order = _words(text) or _words(item["text"])
    words = set(order)
    if not words:
        return None, ""
    head = order[-1]
    need = 1 if len(words) <= 2 else 2
    fams = set(subgaps.families_of(item["text"], specific=True))
    best, score, kin = None, 0, None
    for v in vocab:
        if v["division"] and item.get("division") and \
                v["division"] != item["division"]:
            continue
        hit = len(words & v["words"])
        if hit >= need and head in v["words"]:
            if hit > score:
                best, score = v, hit
        elif kin is None and fams & v["families"]:
            kin = v
    if best is not None:
        return best, "words"
    if kin is not None:
        return kin, "family"
    return None, ""


def check(items, vocab):
    """Each required item with what counts it: adds "counted" (bool),
    "maybe" (only an entry of the same scope family was found) and "by"
    (the takeoff entry's name, "<part> in <item>" for a part)."""
    rows = []
    for it in items:
        v, how = covered_by(it, vocab)
        by = "" if v is None else (
            f"{v['name']} in {v['via']}" if v["via"] else v["name"])
        rows.append(dict(it, counted=how == "words", maybe=how == "family",
                         by=by))
    return rows


def empty_sections(secs, vocab, front_end=False):
    """Sections of a division nothing in the takeoff is coded to (only
    when the takeoff is coded at all)."""
    have = {v["division"] for v in vocab if v["division"]}
    if not have:
        return []
    return [s for s in secs
            if (front_end or s.get("division") not in ("00", "01"))
            and s.get("division") not in have]


# ---- decisions kept in the PDF -------------------------------------------------

def read(doc):
    try:
        if FILE in doc.embfile_names():
            data = json.loads(doc.embfile_get(FILE).decode("utf-8"))
            if isinstance(data, dict):
                data.setdefault("decisions", {})
                return data
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the spec checklist", exc_info=True)
    return {"decisions": {}, "spec": ""}


def write(doc, data):
    from . import embfiles
    embfiles.put(doc, FILE, json.dumps(data).encode("utf-8"),
                 "QuantiSheet bid-day spec checklist")


def decide(doc, item, decision, note=""):
    """Record a bid-day decision and its note. With decision "" the
    decision is cleared; a note typed before any decision is kept on its
    own (Chief's B2, Dec 1), and with no note either nothing is kept."""
    if decision and decision not in DECISIONS:
        raise ValueError(f"not a decision: {decision!r}")
    data = read(doc)
    k = norm_key(item["section"], item["text"])
    note = str(note or "").strip()
    if not decision and not note:
        data["decisions"].pop(k, None)
    else:
        who = ""
        try:
            from . import settings
            who = settings.author()
        except Exception:                                 # noqa: BLE001
            pass
        data["decisions"][k] = {
            "decision": decision, "note": str(note)[:300], "who": who,
            "when": datetime.datetime.now().isoformat(timespec="seconds"),
            "item": item["text"][:140]}
    write(doc, data)
    return data


def checklist(doc, spec_doc=None, items=None, secs=None, vocab=None,
              front_end=False):
    """{"rows": [row + "decision", "note"], "empty": [section],
    "counted", "open", "decided", "total"} - rows not counted first, in
    book order."""
    if items is None:
        items, secs = read_book(spec_doc, front_end=front_end)
    vocab = vocabulary(doc) if vocab is None else vocab
    rows = check(items, vocab)
    dec = read(doc)["decisions"] if doc is not None else {}
    for r in rows:
        d = dec.get(norm_key(r["section"], r["text"])) or {}
        r["decision"] = d.get("decision", "")
        r["note"] = d.get("note", "")
    rows.sort(key=lambda r: r["counted"])        # stable: book order kept
    return {"rows": rows,
            "empty": empty_sections(secs or [], vocab, front_end),
            "counted": sum(1 for r in rows if r["counted"]),
            "open": sum(1 for r in rows
                        if not r["counted"] and not r["decision"]),
            "decided": sum(1 for r in rows
                           if not r["counted"] and r["decision"]),
            "total": len(rows)}


def summary(rep):
    n = rep["total"] - rep["counted"]
    s = (f"{rep['total']} required items read from the spec book: "
         f"{rep['counted']} counted in the takeoff, {n} not counted")
    if n:
        s += f" ({rep['open']} still open, {rep['decided']} decided)"
    maybe = sum(1 for r in rep["rows"] if r.get("maybe"))
    if maybe:
        s += (f"; {maybe} of them only have something of the same kind in "
              "the takeoff - check them")
    if rep["empty"]:
        s += (f". {len(rep['empty'])} section"
              f"{'s' if len(rep['empty']) != 1 else ''} with nothing of "
              "their division in the takeoff")
    return s + "."


def export_xlsx(rep, path):
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Spec checklist"
    ws.append([summary(rep)])
    ws.append([])
    ws.append(["Section", "Section title", "Required item", "From", "Page",
               "In the takeoff", "Counted by", "Decision", "Note"])
    for c in ws[3]:
        c.font = Font(bold=True)

    def safe(v):
        s = str(v or "")
        return "'" + s if s[:1] in "=+-@" else s

    for s in rep["empty"]:
        ws.append([safe(s["number"]), safe(s["title"]),
                   "Nothing of this division in the takeoff", "section",
                   s["start"] + 1, "no"])
    for r in rep["rows"]:
        ws.append([safe(r["section"]), safe(r["title"]), safe(r["text"]),
                   "Section Includes" if r["kind"] == "includes" else
                   "Part 2", r["page"] + 1,
                   "yes" if r["counted"] else
                   "check - same scope family" if r.get("maybe") else "NO",
                   safe(r["by"]),
                   r["decision"], safe(r["note"])])
    for col, w in zip("ABCDEFGHI", (12, 30, 44, 16, 6, 12, 30, 16, 30)):
        ws.column_dimensions[col].width = w
    wb.save(path)
    return path
