"""Labor costs from Gusto payroll, from a report file (Dec 12).

Gusto's own API is open only to apps Gusto has approved as partners, so a
company can't connect its own account the way it connects Books Online or
Xero. What every Gusto account can do is save a payroll report as a CSV
file (Reports > Payroll Journal, or a labor cost by project report when
Gusto's time tracking puts hours on projects). This reads that file and
brings the labor into the job's Direct Costs as Labor, one cost per
employee per pay date (per project, when the file has projects):

  * the date (Check date / Pay date / Payday), the employee, the hours
    and the cost (Gross pay / Gross earnings / Total labor cost);
  * employer taxes and company-paid benefits added to the cost when the
    file has them and the box is ticked (the true cost of the hour);
  * a Project / Job / Department column, when there is one, picks the
    rows for this job; without one the whole file is this job's.

Bringing the same file (or a later one) in again updates, never doubles:
each cost is known by the employee, the date and the project. Social
security numbers, bank and pay rate columns are never read.

Pure Python, no Qt (acct_link_ui.py is the window); the file is read on
this computer and nothing is sent anywhere.
"""
import csv
import hashlib
import io
import re
from decimal import Decimal, InvalidOperation

NAME = "Gusto"
MAX_BYTES = 20_000_000
SENSITIVE = re.compile(r"ssn|social|tax ?id|\btin\b|bank|routing|account|"
                       r"rate|birth|\bdob\b", re.I)
COLS = {
    "date": ("check date", "pay date", "payday", "payroll date", "date",
             "pay period end", "period end"),
    "employee": ("employee", "employee name", "name", "team member"),
    "first": ("first name", "employee first name"),
    "last": ("last name", "employee last name"),
    "hours": ("total hours", "hours", "hours worked", "regular hours"),
    "cost": ("total labor cost", "labor cost", "total cost", "gross pay",
             "gross earnings", "gross", "total gross pay", "amount"),
    "taxes": ("employer taxes", "total employer taxes", "company taxes",
              "employer tax"),
    "benefits": ("employer benefits", "company contributions",
                 "company benefits", "employer contributions",
                 "total company contributions"),
    "project": ("project", "job", "project name", "job name", "department",
                "class", "location"),
}


class GustoError(ValueError):
    """Said to the user in plain words."""


def _norm(h):
    return re.sub(r"[^a-z0-9 ]+", " ", str(h or "").lower()).strip()


def _money(v):
    t = str(v or "").strip().replace("$", "").replace(",", "")
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    if not t:
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return -d if neg else d


def _date(v):
    t = str(v or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2}).*", t)
    if m:
        y, mo, d = m.groups()
    else:
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", t)
        if not m:
            return ""
        mo, d, y = m.groups()
        y = ("20" + y) if len(y) == 2 else y
    try:
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    except ValueError:
        return ""


def read(text):
    """The report's text -> {"head", "rows", "col", "projects",
    "ignored"}. GustoError when it isn't a payroll report."""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8-sig", "replace")
    if len(text) > MAX_BYTES:
        raise GustoError("That file is too large for a payroll report.")
    rows = [r for r in csv.reader(io.StringIO(text.lstrip("﻿")))]
    # a report may start with a title and blank lines: the heading row is
    # the first one with a date and a cost column
    for i, r in enumerate(rows[:30]):
        heads = [_norm(h) for h in r]
        col = {}
        for k, names in COLS.items():
            for n in names:
                if n in heads and k not in col:
                    col[k] = heads.index(n)
        if "date" in col and "cost" in col and \
                ("employee" in col or "first" in col):
            ignored = [h for h in r if SENSITIVE.search(h) and
                       _norm(h) not in sum(COLS.values(), ())]
            body = [x for x in rows[i + 1:] if any(c.strip() for c in x)]
            projects = sorted({x[col["project"]].strip() for x in body
                               if "project" in col and
                               col["project"] < len(x) and
                               x[col["project"]].strip()})
            return {"head": r, "rows": body, "col": col,
                    "projects": projects, "ignored": ignored}
    raise GustoError("That file doesn't look like a Gusto payroll report: "
                     "it needs a date column (Check date or Pay date), an "
                     "employee column and a cost column (Gross pay or Total "
                     "labor cost). In Gusto, Reports > Payroll Journal > "
                     "Export CSV.")


def cost_rows(report, project="", cost_code="Labor", employer=True):
    """(rows in acctlink.HEAD order, notes) for one project of the file
    ("" for every row), employee and date added up."""
    col, out, notes = report["col"], {}, []
    skipped = 0

    def cell(r, k):
        i = col.get(k)
        return r[i].strip() if i is not None and i < len(r) else ""
    for r in report["rows"]:
        if project and cell(r, "project").lower() != project.lower():
            continue
        who = cell(r, "employee") or " ".join(
            x for x in (cell(r, "first"), cell(r, "last")) if x)
        day = _date(cell(r, "date"))
        cost = _money(cell(r, "cost"))
        if not who or who.lower() in ("total", "totals", "grand total") \
                or not day or cost is None:
            if any(c.strip() for c in r) and not who.lower().startswith(
                    "total"):
                skipped += 1
            continue
        if employer:
            for k in ("taxes", "benefits"):
                cost += _money(cell(r, k)) or Decimal(0)
        hours = _money(cell(r, "hours")) or Decimal(0)
        proj = cell(r, "project")
        key = (who, day, proj)
        o = out.setdefault(key, [Decimal(0), Decimal(0)])
        o[0] += cost
        o[1] += hours
    rows = []
    for (who, day, proj), (cost, hours) in sorted(out.items(),
                                                  key=lambda x: x[0][1]):
        if cost == 0:
            continue
        k = hashlib.sha1(f"{who}|{day}|{proj}".lower().encode()).hexdigest()
        desc = f"Payroll {day}" + (f" ({proj})" if proj else "") + \
            (" incl. employer taxes and benefits" if employer and
             ("taxes" in col or "benefits" in col) else "")
        rows.append([day, who, cost_code or "Labor", "Labor",
                     str(cost.quantize(Decimal("0.01"))), desc, "",
                     str(hours.normalize()) if hours else "",
                     "HR" if hours else "", f"gusto:{k[:20]}"])
    if skipped:
        notes.append(f"{skipped} row(s) had no employee, date or cost and "
                     "were left out.")
    if report["ignored"]:
        notes.append("Not read (personal or pay-rate columns): "
                     + ", ".join(report["ignored"][:6]) + ".")
    if employer and not ("taxes" in col or "benefits" in col):
        notes.append("The file has no employer taxes or benefits columns, "
                     "so the costs are the gross pay only.")
    return rows, notes
