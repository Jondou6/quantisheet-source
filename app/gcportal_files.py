"""Files in and out of the GC Portal, for jobs where the owner or GC
requires it. No GC Portal account or sign-in is used here: these are the
files the GC Portal's own Import and Export buttons read and write.

Out: the estimate as a GC Portal budget import (Budget tool > Import). The
columns are the GC Portal's template: Cost Code, Cost Type, Description, Manual
Calculation, Unit Qty, UOM, Unit Cost, Budget Amount (see "Import a
Budget" in the GC Portal's support pages). GC Portal takes .xlsx only, at most 500
lines an import, one line per cost code and cost type, and the cost codes
must match the project's own list. Pick the template you downloaded from
your GC Portal project and its first sheet is filled in (its other sheets
are left alone); with no template a plain workbook with the same
headings is written. More than 500 lines are split into numbered files.

In: an RFI or Submittal list exported from GC Portal (CSV or Excel) into
the Project Center. Headings are matched by name ("Subject", "Due Date",
"Ball In Court"...), an item already brought in (same GC Portal number) is
updated, not added twice.
"""
import datetime as _dt
import os
import re
from decimal import Decimal

from . import extnames, jobcost_export
from .dmoney import c2 as _c2

BUDGET_HEADERS = ["Cost Code", "Cost Type", "Description",
                  "Manual Calculation", "Unit Qty", "UOM", "Unit Cost",
                  "Budget Amount"]
MAX_LINES = 500
# where an imported RFI or submittal came from; records brought in before
# Dec 16 carry the old word, and are matched (and updated) the same
SOURCE = "GC Portal"
SOURCES = (SOURCE, extnames.GC_PORTAL_LEGACY_SOURCE)
# the GC Portal's default cost types by the job cost category letter
COST_TYPES = {"L": "L", "M": "M", "E": "E", "S": "S", "O": "O"}
CODE_FORMAT = "{div}-{a}{b}"            # CSI "03 30 00" -> "03-3000"


# ---- budget out ----------------------------------------------------------

def budget_rows(lines, code_format=CODE_FORMAT, phase_from="csi",
                cost_types=None):
    """(rows, problems): one row per cost code and cost type, keyed by
    BUDGET_HEADERS. Lines that can't go in are listed in problems, never
    exported (see jobcost_export.job_cost_rows)."""
    types = dict(COST_TYPES, **(cost_types or {}))
    src, problems = jobcost_export.job_cost_rows(
        lines, phase_from=phase_from, code_format=code_format)
    rows = []
    for r in src:
        qty, amt = Decimal(r["Units"]), Decimal(r["Amount"])
        rows.append({
            "Cost Code": r["Cost Code"],
            "Cost Type": types.get(r["Category"], r["Category"]),
            "Description": r["Description"],
            # the amount is ours to the cent; GC Portal is told not to
            # recompute it from quantity x unit cost
            "Manual Calculation": "TRUE",
            "Unit Qty": float(qty),
            "UOM": r["Unit of Measure"],
            "Unit Cost": float((amt / qty).quantize(Decimal("0.0001")))
            if qty else 0.0,
            "Budget Amount": float(_c2(amt))})
    return rows, problems


def _norm(h):
    return re.sub(r"[^a-z0-9]+", " ", str(h or "").lower()).strip()


def _header_row(ws):
    """(row number, {normalized heading: column}) of the sheet's heading
    row: the first of the top 15 rows with Cost Code and Cost Type."""
    for r in range(1, min(ws.max_row, 15) + 1):
        heads = {_norm(c.value): c.column for c in ws[r] if c.value}
        if "cost code" in heads and "cost type" in heads:
            return r, heads
    return None, {}


def _fill(ws, first_row, cols, rows):
    from . import safecell
    for i, r in enumerate(rows):
        for h in BUDGET_HEADERS:
            c = cols.get(_norm(h))
            if not c:
                continue
            v = r[h]
            if isinstance(v, str):
                v = jobcost_export._no_formula(v)
                if safecell.risky(v):
                    v = ""
            ws.cell(row=first_row + i, column=c, value=v)


def write_budget(path, rows, template=None):
    """Write the budget import workbook(s). Returns the paths written
    (more than one when there are over 500 lines)."""
    import openpyxl
    if not str(path).lower().endswith(".xlsx"):
        path = str(path) + ".xlsx"
    if not rows:
        raise ValueError("There are no budget lines to write.")
    parts = [rows[i:i + MAX_LINES] for i in range(0, len(rows), MAX_LINES)]
    out = []
    for n, part in enumerate(parts, 1):
        p = path if len(parts) == 1 else \
            f"{os.path.splitext(path)[0]} (part {n} of {len(parts)}).xlsx"
        if template:
            wb = openpyxl.load_workbook(template)
            ws = wb.worksheets[0]
            hr, cols = _header_row(ws)
            if not hr:
                raise ValueError(
                    "That workbook isn't a GC Portal budget import template: "
                    "its first sheet has no Cost Code and Cost Type "
                    "headings. Download the template from your project's "
                    "Budget tool (Import) and pick that file.")
            missing = [h for h in ("Manual Calculation", "Budget Amount")
                       if _norm(h) not in cols]
            if missing:
                raise ValueError("The template has no "
                                 + " or ".join(missing) + " column.")
            # clear any sample rows under the headings
            for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row):
                for c in row:
                    if c.column in cols.values():
                        c.value = None
            _fill(ws, hr + 1, cols, part)
        else:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Budget"
            ws.append(BUDGET_HEADERS)
            _fill(ws, 2, {_norm(h): i for i, h in
                          enumerate(BUDGET_HEADERS, 1)}, part)
            for i, w in enumerate((14, 10, 44, 18, 12, 8, 12, 16), 1):
                ws.column_dimensions[
                    openpyxl.utils.get_column_letter(i)].width = w
        wb.save(p)
        out.append(p)
    return out


def budget_summary(rows, problems):
    total = sum((Decimal(str(r["Budget Amount"])) for r in rows),
                Decimal(0))
    return {"lines": len(rows), "total": _c2(total),
            "left_out": len(problems),
            "files": max(1, -(-len(rows) // MAX_LINES))}


# ---- RFI and submittal lists in -----------------------------------------

# our field -> headings the GC Portal's list exports use (lower case, plain)
RFI_MAP = {
    "ext_no": ["number", "rfi number", "no", "rfi"],
    "subject": ["subject"],
    "question": ["question", "question body", "description"],
    "status": ["status"],
    "to": ["ball in court", "assignees", "assignee", "assigned to"],
    "from": ["received from"],
    "company": ["responsible contractor"],
    "due": ["due date", "date due", "due"],
    "sent": ["date initiated", "created at", "date created", "initiated"],
    "answer": ["official response", "official responses", "response",
               "answer"],
    "answered": ["closed date", "date closed", "closed"],
    "location": ["location"],
    "spec": ["spec section", "specification section"],
    "drawing": ["drawing number", "drawing"],
    "cost_impact": ["cost impact"],
    "schedule_impact": ["schedule impact"],
}
SUBMITTAL_MAP = {
    "ext_no": ["number", "submittal number", "no"],
    "title": ["title"],
    "spec": ["spec section", "specification section", "spec"],
    "status": ["status"],
    "type": ["type", "submittal type"],
    "company": ["responsible contractor"],
    "to": ["ball in court", "approvers", "submittal manager"],
    "due": ["final due date", "due date", "date due"],
    "required": ["required on site date", "required on site"],
    "sent": ["issue date", "date issued", "submit by", "created at"],
}
MAPS = {"rfi": RFI_MAP, "submittal": SUBMITTAL_MAP}
STATUS = {"rfi": {"draft": "Draft", "open": "Open", "closed": "Closed",
                  "closed draft": "Closed"},
          "submittal": {"draft": "Draft", "open": "In Review",
                        "closed": "Closed"}}
_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d-%b-%Y",
                 "%b %d, %Y", "%Y/%m/%d", "%m-%d-%Y")


def _date(v):
    t = str(v or "").strip()
    if not t:
        return ""
    t = re.split(r"\s+(?:at\s+)?\d{1,2}:\d{2}", t)[0].strip().split("T")[0]
    for f in _DATE_FORMATS:
        try:
            return _dt.datetime.strptime(t, f).date().isoformat()
        except ValueError:
            continue
    return ""


def read_log(path, kind="rfi"):
    """(records, notes) from a GC Portal RFI or Submittal list export.
    Each record has our field names plus "ext_no" (the GC Portal's number)."""
    from . import costbook
    if kind not in MAPS:
        raise ValueError("kind must be 'rfi' or 'submittal'")
    head, rows = costbook.read_sheet(path)
    low = [_norm(h) for h in head]
    cols = {}
    for field, names in MAPS[kind].items():
        for nm in names:
            if nm in low:
                cols[field] = low.index(nm)
                break
    title = "subject" if kind == "rfi" else "title"
    if title not in cols or "ext_no" not in cols:
        raise ValueError(
            "This doesn't look like a GC Portal "
            f"{'RFI' if kind == 'rfi' else 'Submittal'} list: it needs a "
            f"Number column and a {title.capitalize()} column. Export the "
            "list from GC Portal (Export > CSV) and pick that file.")
    recs, notes = [], []
    for row in rows:
        def cell(f):
            i = cols.get(f)
            return str(row[i]).strip() if i is not None and i < len(row) \
                and row[i] is not None else ""
        if not cell(title) and not cell("ext_no"):
            continue
        if not cell(title):
            notes.append(f"Number {cell('ext_no')}: no {title}; skipped.")
            continue
        rec = {"source": SOURCE}
        for f in cols:
            v = cell(f)
            if f in ("due", "sent", "answered", "required"):
                d = _date(v)
                if v and not d:
                    notes.append(f"Number {cell('ext_no')}: date \"{v}\" "
                                 "not understood; left blank.")
                v = d
            elif f == "status":
                v = STATUS[kind].get(v.lower(), "Open" if kind == "rfi"
                                     else v)
            if v:
                rec[f] = v
        recs.append(rec)
    return recs, notes


def import_log(store, recs, kind="rfi"):
    """Add the records to the Project Center (update one brought in
    before, matched by GC Portal number). Returns (added, updated)."""
    have = {str(r.get("ext_no")): r for r in store.list(kind)
            if r.get("source") in SOURCES and r.get("ext_no")}
    added = updated = 0
    for rec in recs:
        old = have.get(str(rec.get("ext_no")))
        if old is not None:
            new = dict(old)
            new.update({k: v for k, v in rec.items() if v})
            if new != old:
                store.save_record(kind, new)
                updated += 1
            continue
        if kind == "rfi":
            rec.setdefault("question", rec.get("subject", ""))
        store.save_record(kind, dict(rec))
        added += 1
    return added, updated
