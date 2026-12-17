"""Estimating Link link (Dec 12): takeoff quantities as Job Cost
Estimating phase / item rows, kept up to date, with a way back from every
estimate line to the markups it came from.

A Job Cost partner integration works like this: a right-click in
the estimating program's spreadsheet asks the takeoff program for a quantity and
keeps a live link on the cell. That hook is only open to the job cost program's takeoff
partners, so QuantiSheet can't put a green triangle on a Job Cost cell. What it
does instead, with nothing installed in Job Cost and no account:

* Each takeoff item is mapped once to a Estimating Link phase and item
  (e.g. "Gyp board 5/8" -> phase 9250, item 100). The mapping is kept in
  the job (embedded file quantisheet_estlink.json, so it travels with the
  drawing to the web app and to the other estimators) and in QuantiSheet's
  company library (settings "estlink_items"), so the next job is already
  mapped; a group with a CSI code gets its phase filled in as a starting
  point.
* The quantities are written as one row per item per sheet (Location =
  the sheet, the WBS most Job Cost databases use for areas) to a workbook or
  CSV laid out the way Estimating Link users bring takeoff in - pasted into
  Item Takeoff, or read by an Excel-import add-on such as a spreadsheet add-on,
  with the columns mapped once.
* "Keep up to date": the file is rewritten every time a measurement
  changes (as Quantity Link does), so a re-import picks up revisions.
* Drill-down: every row has a QS ref (QS-7F3A2C) that goes in the Job Cost
  item's description, and an "Open in QuantiSheet" link. Clicking the link,
  or typing the ref in Takeoff > Find Estimate Line, opens the drawing at
  that sheet with the item's markups selected.

No Qt here (estlink_ui.py is the window); tested in
tests/test_estlink.py.
"""
import csv
import hashlib
import logging
import os
import re
import time
from urllib.parse import quote

from . import annotate, extnames, settings

log = logging.getLogger(__name__)

HEADERS = ["Phase", "Item", "Description", "Takeoff Quantity", "Unit",
           "Location", "Sheet", "QS Ref", "Open in QuantiSheet"]
LIBRARY = "estlink_items"          # settings: company mapping library
LINKS = "estlink_links"            # settings: drawing -> kept-up-to-date file
PENDING = "estlink_drill"          # settings: a drill-down link handed over
JOB_FILE = "quantisheet_estlink.json"   # the job's own mapping
REF_RE = re.compile(r"\bQS-([0-9A-F]{6})\b", re.I)
MAX_CODE = 30


# ---- the mapping library ----------------------------------------------------
def _norm(name):
    return " ".join(str(name or "").split()).lower()


def library():
    lib = settings.get(LIBRARY) or {}
    return lib if isinstance(lib, dict) else {}


def _code(v):
    return " ".join(str(v or "").split())[:MAX_CODE]


def job_map(doc):
    """The job's own mapping {normalised name: {phase, item, desc}}."""
    if doc is None:
        return {}
    try:
        names = doc.embfile_names()
        f = JOB_FILE if JOB_FILE in names else \
            extnames.ESTLINK_LEGACY_JOB_FILE    # saved before Dec 12
        if f in names:
            import json
            data = json.loads(doc.embfile_get(f).decode("utf-8"))
            if isinstance(data, dict):
                return {k: v for k, v in data.items()
                        if isinstance(k, str) and isinstance(v, dict)}
    except Exception:                                     # noqa: BLE001
        log.warning("could not read the Estimating Link mapping",
                    exc_info=True)
    return {}


def _entry(phase, item, desc):
    return {"phase": _code(phase), "item": _code(item),
            "desc": " ".join(str(desc or "").split())[:120]}


def set_mapping(group, phase, item, desc="", doc=None, company=True):
    """Remember that takeoff item `group` is Job Cost phase / item - in the job
    (when `doc` is given) and in the company library. Blank phase and item
    forget it."""
    k = _norm(group)
    if not k:
        return
    e = _entry(phase, item, desc)
    keep = bool(e["phase"] or e["item"])
    if company:
        lib = dict(library())
        if keep:
            lib[k] = e
        else:
            lib.pop(k, None)
        settings.set(LIBRARY, lib)
    if doc is not None:
        import json
        from . import embfiles
        jm = job_map(doc)
        if keep:
            jm[k] = e
        else:
            jm.pop(k, None)
        embfiles.put(doc, JOB_FILE, json.dumps(jm).encode("utf-8"),
                     "QuantiSheet Estimating Link mapping")


def suggest(group, csi_code="", doc=None):
    """{phase, item, desc} for `group`: the job's, else the company
    library's, else a phase made from the group's CSI code (03 30 00 ->
    3300), else blanks."""
    k = _norm(group)
    for src in (job_map(doc), library()):
        m = src.get(k)
        if isinstance(m, dict) and (m.get("phase") or m.get("item")):
            return {"phase": _code(m.get("phase")),
                    "item": _code(m.get("item")),
                    "desc": str(m.get("desc") or "")}
    phase = ""
    if csi_code:
        try:
            from . import csi
            p = csi.parse_code(csi_code)
            if p:
                div, a, _b = p.partition(".")[0].split()
                phase = f"{int(div)}{a}0"
        except Exception:                                 # noqa: BLE001
            phase = ""
    return {"phase": phase, "item": "", "desc": ""}


# ---- refs and drill-down links ------------------------------------------
def ref_for(group, unit, page):
    """A short, stable ref for one item on one sheet (page None: all
    sheets). The same takeoff gives the same ref every time."""
    key = f"{_norm(group)}|{_norm(unit)}|{'' if page is None else page}"
    return "QS-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:6].upper()


def drill_link(pdf_path, ref):
    """quantisheet://open?path=...&ref=QS-... (see weblink.py)."""
    if not pdf_path:
        return ""
    return ("quantisheet://open?path=" + quote(os.path.abspath(pdf_path),
                                               safe="") + "&ref=" + ref)


def sheet_label(doc, page):
    try:
        lab = doc[page].get_label()
    except Exception:                                     # noqa: BLE001
        lab = ""
    if not lab:
        try:
            from .overlay import sheet_number
            lab = sheet_number(doc[page])
        except Exception:                                 # noqa: BLE001
            lab = ""
    return lab or f"Page {page + 1}"


# ---- rows ------------------------------------------------------------------
def groups(doc, by_sheet=True):
    """Takeoff grouped by item (and sheet): [{group, type, unit, page,
    quantity, count, refs}] - refs are the markups, for drill-down."""
    out = {}
    for it in annotate.totals_items(doc):
        try:
            v = float(it.get("value") or 0)
        except (TypeError, ValueError):
            continue
        if v != v:
            continue
        typ = str(it.get("type") or "")
        name = str(it.get("group") or "") or typ.title()
        unit = "EA" if typ == "count" else str(it.get("unit") or "")
        page = it.get("page") if by_sheet else None
        k = (_norm(name), typ, unit, page)
        g = out.setdefault(k, {"group": name, "type": typ, "unit": unit,
                               "raw_unit": str(it.get("unit") or ""),
                               "page": page, "quantity": 0.0, "count": 0,
                               "refs": [], "csi": ""})
        g["count"] += 1
        g["quantity"] += 1 if typ == "count" else v
        ref = it.get("ref")
        if isinstance(ref, dict):
            g["refs"].append((it.get("page"), dict(ref)))
        if not g["csi"]:
            g["csi"] = str(it.get("csi") or it.get("cost_code") or "")
    try:                     # the cost code typed in the Estimate panel
        from . import estimate
        prices = estimate.read_prices(doc)
        for g in out.values():
            if not g["csi"]:
                p = prices.get(estimate.key_of(g["group"], g["type"],
                                              g["raw_unit"])) or {}
                g["csi"] = str(p.get("code") or "")
    except Exception:                                     # noqa: BLE001
        log.debug("no estimate codes", exc_info=True)
    return sorted(out.values(), key=lambda g: (
        _norm(g["group"]), g["unit"], -1 if g["page"] is None else
        g["page"]))


def rows(doc, pdf_path="", by_sheet=True, lib=None):
    """(rows, not_mapped): rows are dicts keyed by HEADERS; not_mapped the
    item names with no phase / item yet (left out of the rows, since Job Cost
    can't take a line without them)."""
    if lib is not None:
        get = (lambda g, c: lib.get(_norm(g)) or suggest(g, c, doc))
    else:
        get = (lambda g, c: suggest(g, c, doc))
    out, missing = [], []
    for g in groups(doc, by_sheet):
        m = get(g["group"], g["csi"]) or {}
        phase, item = _code(m.get("phase")), _code(m.get("item"))
        ref = ref_for(g["group"], g["unit"], g["page"])
        if not phase or not item:
            if g["group"] not in missing:
                missing.append(g["group"])
            continue
        desc = (m.get("desc") or g["group"]).strip()
        out.append({
            "Phase": phase, "Item": item,
            "Description": f"{desc} [{ref}]",
            "Takeoff Quantity": round(g["quantity"], 4),
            "Unit": g["unit"],
            "Location": "" if g["page"] is None else
            sheet_label(doc, g["page"]),
            "Sheet": "" if g["page"] is None else g["page"] + 1,
            "QS Ref": ref,
            "Open in QuantiSheet": drill_link(pdf_path, ref),
        })
    return out, missing


HOW_TO = [
    ["Bringing these quantities into Estimating Link"],
    [""],
    ["1. Each row is one Job Cost item: Phase + Item, with its Takeoff Quantity "
     "and Unit. Location is the sheet it was measured on."],
    ["2. Paste into Item Takeoff: select the Phase, Item and Takeoff "
     "Quantity cells of the rows you want, copy, and paste them into Job Cost "
     "Estimating's Item Takeoff grid. Or point your Excel-import add-on "
     "(for example a spreadsheet add-on) at this workbook and map the columns "
     "once."],
    ["3. Keep the [QS-xxxxxx] ref in the item description. In QuantiSheet, "
     "Takeoff > Estimating Link > Find Estimate Line takes that ref and "
     "opens the drawing with the markups selected. The Open in QuantiSheet "
     "link in this workbook does the same."],
    ["4. If this file is linked (Keep Up to Date), QuantiSheet rewrites it "
     "whenever the takeoff changes. Re-import to pick up revisions."],
]


def sheets(doc, pdf_path="", by_sheet=True):
    rs, missing = rows(doc, pdf_path, by_sheet)
    table = [HEADERS] + [[r[h] for h in HEADERS] for r in rs]
    out = [("Estimating Link", table)]
    if missing:
        out.append(("Not mapped yet", [["Takeoff item (map it in "
                                        "QuantiSheet to include it)"]] +
                    [[m] for m in missing]))
    out.append(("How to import", HOW_TO))
    return out


def write(path, doc, pdf_path="", by_sheet=True):
    """Write the rows to `path` (.xlsx or .csv) through a temp file.
    Returns (rows written, not mapped)."""
    rs, missing = rows(doc, pdf_path, by_sheet)
    tmp = path + ".tmp"
    if path.lower().endswith(".csv"):
        with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(HEADERS)
            for r in rs:
                w.writerow([_safe_cell(r[h]) for h in HEADERS])
    else:
        from . import pdfcore
        pdfcore.write_xlsx(tmp, [(n, [[_safe_cell(c) for c in row]
                                      for row in t])
                                 for n, t in sheets(doc, pdf_path,
                                                    by_sheet)])
    os.replace(tmp, path)
    return len(rs), missing


def _safe_cell(v):
    """Text that Excel would run as a formula (=, +, -, @) is kept as text:
    a takeoff name comes from any PDF."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") and \
            not v.startswith("quantisheet://"):
        return "'" + v
    return v


def paste_text(rs):
    """Tab-separated Phase / Item / Description / Takeoff Quantity / Unit /
    Location rows, for pasting into the job cost program's Item Takeoff grid or Excel."""
    cols = HEADERS[:6]
    lines = ["\t".join(cols)]
    for r in rs:
        lines.append("\t".join(str(r[c]).replace("\t", " ") for c in cols))
    return "\r\n".join(lines) + "\r\n"


# ---- kept up to date -------------------------------------------------------
def _key(pdf_path):
    return os.path.normcase(os.path.abspath(pdf_path)) if pdf_path else ""


def link_for(pdf_path):
    if not pdf_path:
        return None
    links = settings.get(LINKS) or {}
    return links.get(_key(pdf_path)) if isinstance(links, dict) else None


def set_link(pdf_path, out_path):
    links = dict(settings.get(LINKS) or {})
    if out_path:
        links[_key(pdf_path)] = out_path
    else:
        links.pop(_key(pdf_path), None)
    settings.set(LINKS, links)


def update(doc, pdf_path):
    """Rewrite the linked file, if this drawing has one. Returns None, or
    a message saying why it couldn't be written."""
    out = link_for(pdf_path)
    if not out:
        return None
    try:
        write(out, doc, pdf_path)
    except PermissionError:
        try:
            os.remove(out + ".tmp")
        except OSError:
            pass
        return (f"{os.path.basename(out)} is open in another program; the "
                "Estimating Link file will update when it's closed")
    except OSError as e:
        return f"Couldn't update {os.path.basename(out)}: {e}"
    return None


# ---- drill-down -----------------------------------------------------------
def parse_ref(text):
    """"QS-7F3A2C" from anything that has one in it (a Job Cost description, a
    link), upper-cased; "" if none."""
    m = REF_RE.search(str(text or ""))
    return ("QS-" + m.group(1).upper()) if m else ""


def find(doc, ref):
    """The item a ref names: {group, unit, page, refs, quantity} (page None
    for a whole-job row), or None."""
    ref = parse_ref(ref)
    if not ref:
        return None
    for by_sheet in (True, False):
        for g in groups(doc, by_sheet):
            if ref_for(g["group"], g["unit"], g["page"]) == ref:
                return g
    return None


def remember_drill(pdf_path, ref):
    """A quantisheet:// link with a ref was opened: keep it for the window
    that opens the file (this start, or the copy already running)."""
    ref = parse_ref(ref)
    if ref and pdf_path:
        settings.set(PENDING, {"path": _key(pdf_path), "ref": ref,
                               "at": time.time()})


def take_drill(pdf_path, max_age=180):
    """The ref waiting for `pdf_path` (and forget it), or ""."""
    p = settings.get(PENDING)
    if not isinstance(p, dict) or p.get("path") != _key(pdf_path):
        return ""
    settings.set(PENDING, None)
    try:
        fresh = time.time() - float(p.get("at") or 0) <= max_age
    except (TypeError, ValueError):
        fresh = False
    return parse_ref(p.get("ref")) if fresh else ""
